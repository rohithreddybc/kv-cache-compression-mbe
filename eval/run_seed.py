#!/usr/bin/env python3
"""MBE seed run: full cache, KIVI-style quantization, StreamingLLM and H2O at 50 / 25 / 12.5 percent,
plus an optional user method.

Uses the packed-storage code in mbe/ (real stored bytes; target / nominal / achieved reported).
Writes cards/user_<model>.json (card format of tools/make_cards.py). Environment variables:
  MBE_MODEL        model id (default Qwen/Qwen2.5-0.5B-Instruct)
  MBE_SEEDS        comma separated seeds (default 11,22,33)
  MBE_N            samples per seed (default 18)
  MBE_USER_METHOD  path to a .py file defining
                     compress(legacy, seqlen, budget, attn_importance) -> tuple of (k, v) per layer
                   k and v shaped [batch, kv_heads, kept, head_dim]; budget is the target fraction
  MBE_USER_NAME    label for the user method (default "user")
  MBE_DTYPE        optional compute dtype override (float32 | bfloat16 | float16)
Weights load in BF16/FP16 (FP32 on CPU). 4-bit weights are not supported.

User-method bytes: the returned K/V counted as FP16, plus an int32 position index (4 bytes per kept
token per layer) whenever fewer than all tokens are kept. nominal = kept / seqlen.
"""
import importlib.util, json, os, sys
from dataclasses import dataclass, field
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
import torch
from mbe import __version__, jobs as J, passkey as P
from mbe.compress import MethodSpec, INDEX_BYTES
from mbe.accounting import fp16_reference_bytes, make_report, tensor_bytes, CATEGORIES
from mbe.passkey import evaluate
import run_jobs
from tools.make_cards import build_card

MODEL = os.environ.get("MBE_MODEL", "Qwen/Qwen2.5-0.5B-Instruct")
SEEDS = tuple(int(x) for x in os.environ.get("MBE_SEEDS", ",".join(map(str, J.SEEDS))).split(","))
N = int(os.environ.get("MBE_N", str(J.PER_SEED)))
TARGETS = J.LADDER[1:]


@dataclass(frozen=True)
class UserSpec(MethodSpec):
    name: str = "user"
    fn: object = field(default=None, compare=False, repr=False)

    @property
    def label(self) -> str:
        return self.name

    @property
    def needs_attention(self) -> bool:
        return True


class UserStore:
    """Layer returned by a user method: kept K/V as FP16 plus an int32 position index when tokens were dropped."""
    def __init__(self, k, v, seqlen):
        self.k = k.detach().to("cpu", torch.float16).contiguous().clone()
        self.v = v.detach().to("cpu", torch.float16).contiguous().clone()
        self.kept = int(self.k.shape[2])
        self.indexed = self.kept < seqlen

    def byte_breakdown(self):
        out = {c: 0 for c in CATEGORIES}
        out["fp16_tokens"] = tensor_bytes(self.k) + tensor_bytes(self.v)
        if self.indexed:
            out["index_metadata"] = INDEX_BYTES * self.kept
        return out

    def materialize(self, dtype, device):
        return self.k.to(device, dtype), self.v.to(device, dtype)


def _user_compress(spec, legacy, importance):
    k0 = legacy[0][0]
    b, h, seq, d = k0.shape
    ref = fp16_reference_bytes(len(legacy), h, seq, d, batch=b)
    out = spec.fn(tuple(legacy), seq, spec.target, importance)
    out = tuple(out)
    if len(out) != len(legacy):
        raise ValueError(f"user compress() returned {len(out)} layers, expected {len(legacy)}")
    stores = []
    for li, (k, v) in enumerate(out):
        if k.dim() != 4 or v.dim() != 4 or k.shape != v.shape or k.shape[0] != b or k.shape[1] != h or k.shape[3] != d:
            raise ValueError(f"layer {li}: k/v must be [{b}, {h}, kept, {d}], got {tuple(k.shape)} / {tuple(v.shape)}")
        if k.shape[2] > seq:
            raise ValueError(f"layer {li}: kept {k.shape[2]} > seqlen {seq}")
        stores.append(UserStore(k, v, seq))
    nominal = sum(s.kept for s in stores) / (len(stores) * seq)
    return stores, make_report(spec.label, spec.target, nominal, stores, ref)


_builtin_compress = P.compress_cache


def compress_cache(spec, legacy, importance=None):
    if isinstance(spec, UserSpec):
        return _user_compress(spec, legacy, importance)
    return _builtin_compress(spec, legacy, importance)


P.compress_cache = compress_cache      # run_sample looks the name up in mbe.passkey at call time


def load_user_method():
    path = os.environ.get("MBE_USER_METHOD", "").strip()
    if not path:
        return None, None
    spec = importlib.util.spec_from_file_location("mbe_user_method", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not callable(getattr(mod, "compress", None)):
        sys.exit(f"{path} must define compress(legacy, seqlen, budget, attn_importance)")
    return mod.compress, os.environ.get("MBE_USER_NAME", "").strip() or "user"


def main():
    from transformers import AutoModelForCausalLM, AutoTokenizer
    if os.environ.get("MBE_LOAD_4BIT"):
        print("WARNING: MBE_LOAD_4BIT is ignored; 4-bit weights are not supported (BF16/FP16 only).", flush=True)
    fn, name = load_user_method()
    device = run_jobs.pick_device()
    dtype_name = run_jobs.pick_dtype(device)
    dtype = getattr(torch, dtype_name)
    rev = {v: J.REVISIONS[k] for k, v in J.MODELS.items()}.get(MODEL)   # pinned revision for known models
    tok = AutoTokenizer.from_pretrained(MODEL, revision=rev)
    model = AutoModelForCausalLM.from_pretrained(MODEL, revision=rev, dtype=dtype,
                                                 attn_implementation="eager").to(device).eval()
    specs = list(J.specs())
    if fn is not None:
        specs += [UserSpec("user", t, name=name, fn=fn) for t in TARGETS]
    rows = []
    for spec in specs:
        r = evaluate(model, tok, spec, SEEDS, N)
        r.pop("samples")
        if isinstance(spec, UserSpec):
            r["kind"] = "user"
        rows.append(r)
        print(f"{r['method']:16s} target={r['target']:.3f} nominal={r['nominal']:.3f} "
              f"achieved={r['achieved']:.3f} acc={r['accuracy']:.3f}", flush=True)
    card = build_card(__version__, run_jobs.CODE_HASH, MODEL, rev, device, dtype_name, SEEDS,
                      len(SEEDS) * N, rows)
    out = os.path.normpath(os.path.join(ROOT, "cards", f"user_{MODEL.split('/')[-1].lower()}.json"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(card, open(out, "w", encoding="utf-8"), indent=2)
    print("Card:", out)
    print(f"{'method':18s}{'target':>8s}{'achieved':>10s}{'met':>6s}{'acc':>7s}")
    for x in card["results"]:
        print(f"{x['method']:18s}{x['target']:8.3f}{x['achieved']:10.3f}{str(x['target_met']):>6s}{x['accuracy']:7.3f}")


if __name__ == "__main__":
    main()
