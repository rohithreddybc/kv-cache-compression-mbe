"""Passkey-retrieval task and per-configuration evaluation loop (real stored compression)."""
from __future__ import annotations
import math
import random
import re
import torch
from .compress import MethodSpec, compress_cache
from .hfcache import to_legacy, from_legacy

DEPTHS = (0.1, 0.5, 0.9)
LENGTHS = (45, 90, 200)       # number of filler sentences (about 450, 900 and 2000 tokens)
FILLER = "The grass is green and the sky is blue."
GEN_TOKENS = 8                # total answer tokens, including the first one


def make_sample(seed: int, i: int):
    """Deterministic sample: 5-digit passkey from (seed, i); depth and length cycle over a grid."""
    rng = random.Random(seed * 100003 + i)
    key = rng.randint(10000, 99999)
    cells = [(n, d) for n in LENGTHS for d in DEPTHS]
    n_fill, depth = cells[i % len(cells)]
    cut = int(round(depth * n_fill))
    before = " ".join([FILLER] * cut)
    after = " ".join([FILLER] * (n_fill - cut))
    ctx = f"{before} The secret passkey is {key}. Remember it. {after}"
    msg = [{"role": "user",
            "content": ctx + "\n\nWhat is the secret passkey? Answer with the number only."}]
    return key, msg, n_fill, depth


def score_answer(text: str, key) -> bool:
    """Correct iff the first run of digits in the answer equals the passkey exactly."""
    m = re.search(r"\d+", text)
    return bool(m) and m.group() == str(key)


def _eos_ids(model, tok) -> set:
    ids = set()
    e = getattr(getattr(model, "generation_config", None), "eos_token_id", None)
    if isinstance(e, int):
        ids.add(e)
    elif e:
        ids.update(int(x) for x in e)
    if tok.eos_token_id is not None:
        ids.add(int(tok.eos_token_id))
    return ids


def _check_finite(logits, where: str):
    if not torch.isfinite(logits).all():
        raise FloatingPointError(f"non-finite logits in {where}")


def _prefill_with_importance(model, pre, needs_attention: bool):
    """Prefill; if needed, accumulate attention mass per key token via forward hooks (no output_attentions)."""
    layers = model.model.layers
    seq = pre.shape[1]
    imp, calls, handles = None, [0], []
    if needs_attention:
        imp = torch.zeros(seq)

        def hook(_mod, _inp, out):
            w = out[1]
            assert w is not None, "attention module returned no weights (need attn_implementation='eager')"
            imp.add_(w.detach()[0].float().sum(dim=(0, 1))[:seq].cpu())
            calls[0] += 1
        handles = [l.self_attn.register_forward_hook(hook) for l in layers]
    try:
        out = model(pre, use_cache=True, logits_to_keep=1)
    finally:
        for h in handles:
            h.remove()
    if needs_attention:
        assert calls[0] == len(layers), f"hook calls {calls[0]} != layers {len(layers)}"
    _check_finite(out.logits, "prefill")
    return out, imp


@torch.no_grad()
def run_sample(model, tok, spec: MethodSpec, seed: int, i: int) -> dict:
    """One passkey sample. The last prompt token is held out of the compressed prefix and fed after compression."""
    dev = model.device
    dtype = next(model.parameters()).dtype
    key, msg, n_fill, depth = make_sample(seed, i)
    ids = tok.apply_chat_template(msg, add_generation_prompt=True, return_tensors="pt",
                                  return_dict=True)["input_ids"].to(dev)
    L = ids.shape[1]
    pre = ids[:, :-1]
    seq = L - 1
    out, imp = _prefill_with_importance(model, pre, spec.needs_attention)
    legacy = list(to_legacy(out.past_key_values))
    del out
    stores, rep = compress_cache(spec, legacy, imp)
    del legacy
    cache = from_legacy([s.materialize(dtype, dev) for s in stores])
    del stores
    eos = _eos_ids(model, tok)
    gen, nxt, pos = [], ids[:, -1:], seq
    while True:
        o = model(nxt, past_key_values=cache, use_cache=True, logits_to_keep=1,
                  position_ids=torch.tensor([[pos]], device=dev))
        _check_finite(o.logits, f"decode step {len(gen)}")
        cache = o.past_key_values
        nxt = o.logits[:, -1].argmax(-1, keepdim=True)
        t = int(nxt.item())
        if t in eos:
            break
        gen.append(t)
        pos += 1
        if len(gen) >= GEN_TOKENS:
            break
    text = tok.decode(gen, skip_special_tokens=True)
    return {"seed": seed, "i": i, "sample_id": f"{seed}-{i}", "seq_len": L, "prefill_len": seq,
            "filler": n_fill, "depth": depth, "answer": text, "correct": score_answer(text, key),
            "report": rep.to_dict()}


def wilson(k: int, n: int, z: float = 1.96):
    if n == 0:
        return 0.0, 0.0
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, c - h), min(1.0, c + h)


def aggregate(spec: MethodSpec, seeds, rows: list) -> dict:
    n = len(rows)
    mean = lambda xs: sum(xs) / len(xs)
    reps = [r["report"] for r in rows]
    cats = reps[0]["breakdown"].keys()
    breakdown_frac = {c: mean([r["breakdown"][c] / r["reference_bytes"] for r in reps]) for c in cats}
    by_cell = {}
    for r in rows:
        by_cell.setdefault(f"len{r['filler']}_depth{r['depth']}", []).append(r["correct"])
    k = sum(r["correct"] for r in rows)
    lo, hi = wilson(k, n)
    return {
        "method": spec.label, "kind": spec.kind, "bits": spec.bits if spec.kind == "kivi" else None,
        "group": spec.group if spec.kind == "kivi" else None,
        "target": spec.target, "nominal": mean([r["nominal"] for r in reps]),
        "achieved": mean([r["achieved"] for r in reps]),
        "target_met_all_samples": all(r["target_met"] for r in reps),
        "achieved_breakdown_fraction_of_fp16": breakdown_frac,
        "accuracy": k / n, "ci_low": lo, "ci_high": hi, "n_samples": n,
        "accuracy_by_cell": {c: sum(v) / len(v) for c, v in by_cell.items()},
        "seeds": list(seeds), "samples": rows,
    }


def evaluate(model, tok, spec: MethodSpec, seeds, per_seed: int, log=None, done_rows=None,
             on_row=None, indices=None):
    """Result dict: accuracy (+Wilson CI), mean byte report, per-cell accuracy, per-sample rows.

    done_rows: rows finished earlier (skipped by sample_id). on_row(row) is called after each new sample.
    """
    rows = list(done_rows or [])
    seen = {r["sample_id"] for r in rows}
    idx = list(indices) if indices is not None else list(range(per_seed))
    for seed in seeds:
        for i in idx:
            sid = f"{seed}-{i}"
            if sid in seen:
                continue
            row = run_sample(model, tok, spec, seed, i)
            rows.append(row)
            seen.add(sid)
            if on_row:
                on_row(row)
            if log:
                log(f"    seed={seed} sample {idx.index(i) + 1}/{len(idx)} (grid index {i}) len={row['seq_len']} "
                    f"{'ok' if row['correct'] else 'miss'} ans={row['answer'][:20]!r}")
    return aggregate(spec, seeds, rows)
