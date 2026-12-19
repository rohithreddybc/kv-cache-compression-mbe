"""Protocol tests on a tiny random Qwen2 model (no download)."""
import json
import os
import sys
import pytest
import torch
from transformers import Qwen2Config, Qwen2ForCausalLM

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import run_jobs as R
from mbe import jobs as J
from mbe.compress import MethodSpec
from mbe.hfcache import to_legacy, from_legacy
from mbe.stores import EvictStore, FullStore, QuantStore
from mbe.passkey import score_answer, _prefill_with_importance, aggregate


@pytest.fixture(scope="module")
def tiny():
    torch.manual_seed(0)
    cfg = Qwen2Config(hidden_size=64, intermediate_size=128, num_hidden_layers=2, num_attention_heads=4,
                      num_key_value_heads=2, vocab_size=512, max_position_embeddings=256)
    cfg._attn_implementation = "eager"
    m = Qwen2ForCausalLM(cfg).float().eval()
    return m


def test_hook_importance_equals_output_attentions(tiny):
    ids = torch.randint(0, 512, (1, 40))
    with torch.no_grad():
        out = tiny(ids, use_cache=True, output_attentions=True)
    ref = torch.zeros(40)
    for a in out.attentions:
        ref += a[0].float().sum(dim=(0, 1))[:40]
    with torch.no_grad():
        _, imp = _prefill_with_importance(tiny, ids, True)
    assert torch.allclose(imp, ref, atol=1e-4)


def test_sparse_eviction_matches_masked_full_cache(tiny):
    seq = 30
    ids = torch.randint(0, 512, (1, seq + 1))
    with torch.no_grad():
        out = tiny(ids[:, :seq], use_cache=True)
        legacy = to_legacy(out.past_key_values)
        keep = torch.tensor([0, 1, 2, 3, 7, 8, 15, 21, 22, 28, 29])
        evicted = sorted(set(range(seq)) - set(keep.tolist()))
        cache = from_legacy([EvictStore(k, v, keep).materialize(torch.float32, "cpu") for k, v in legacy])
        a = tiny(ids[:, -1:], past_key_values=cache, use_cache=True, position_ids=torch.tensor([[seq]])).logits
        full = from_legacy(legacy)
        mask = torch.ones(1, seq + 1, dtype=torch.long)
        mask[0, evicted] = 0
        b = tiny(ids[:, -1:], past_key_values=full, use_cache=True, attention_mask=mask,
                 position_ids=torch.tensor([[seq]])).logits
    assert torch.allclose(a, b, atol=1e-4)


def test_all_kept_evict_store_reproduces_full_outputs(tiny):
    seq = 20
    ids = torch.randint(0, 512, (1, seq + 1))
    with torch.no_grad():
        ref = tiny(ids).logits[:, -1]
        out = tiny(ids[:, :seq], use_cache=True)
        legacy = to_legacy(out.past_key_values)
        cache = from_legacy([EvictStore(k, v, torch.arange(seq)).materialize(torch.float32, "cpu")
                             for k, v in legacy])
        a = tiny(ids[:, -1:], past_key_values=cache, use_cache=True, position_ids=torch.tensor([[seq]])).logits[:, -1]
    assert torch.allclose(a, ref, atol=1e-3)


def test_stores_own_their_memory():
    big = torch.randn(1, 2, 100, 16).half()
    for st in (FullStore(big, big), QuantStore(big, big, 4, 16, 4, 8), EvictStore(big, big, torch.arange(0, 100, 3))):
        ts = [t for t in vars(st).values() if isinstance(t, torch.Tensor)]
        for v in vars(st).values():
            if isinstance(v, tuple):
                ts += list(v)
        for t in ts:
            if t.dtype == torch.float16:
                assert t.untyped_storage().data_ptr() != big.untyped_storage().data_ptr()
                assert t.untyped_storage().nbytes() == t.numel() * 2


@pytest.mark.parametrize("text,key,ok", [
    ("12345", 12345, True), ("The passkey is 12345.", 12345, True), ("123456", 12345, False),
    ("112345", 12345, False), ("no digits here", 12345, False), ("", 12345, False),
    ("12345 and 99999", 12345, True), ("99999 12345", 12345, False)])
def test_score_answer(text, key, ok):
    assert score_answer(text, key) is ok


# ---- checkpoint / fingerprint ----

def _row(i, fp_id=None, seed=11):
    r = {"seed": seed, "i": i, "sample_id": f"{seed}-{i}", "correct": True}
    if fp_id:
        r["fp_id"] = fp_id
    return r


def test_load_partial_ignores_torn_duplicate_and_foreign(tmp_path):
    p = tmp_path / "j.partial.jsonl"
    lines = [json.dumps(_row(0, "A")), json.dumps(_row(1, "B")), json.dumps(_row(0, "A")),
             json.dumps(_row(2, "A")), '{"sample_id": "11-3", "fp_id": "A", "corr']
    p.write_text("\n".join(lines), encoding="utf-8")
    rows = R.load_partial(str(p), "A")
    assert [r["sample_id"] for r in rows] == ["11-0", "11-2"]
    assert all("fp_id" not in r for r in rows)


def _fake_evaluate(calls):
    def ev(model, tok, spec, seeds, per_seed, log=None, done_rows=None, on_row=None, indices=None):
        rows = list(done_rows or [])
        seen = {r["sample_id"] for r in rows}
        for seed in seeds:
            for i in (indices if indices is not None else range(per_seed)):
                if f"{seed}-{i}" in seen:
                    continue
                if len(calls) >= ev.fail_after:
                    raise RuntimeError("boom")
                calls.append((seed, i))
                row = {"seed": seed, "i": i, "sample_id": f"{seed}-{i}", "seq_len": 10, "prefill_len": 9,
                       "filler": 45, "depth": 0.1, "answer": "1", "correct": i % 2 == 0,
                       "report": {"nominal": 1.0, "achieved": 1.0, "target_met": True,
                                  "breakdown": {"fp16_tokens": 10}, "reference_bytes": 10}}
                rows.append(row)
                on_row(row)
        return aggregate(spec, seeds, rows)
    ev.fail_after = 10 ** 9
    return ev


def _job(per_seed=6):
    return R.make_job("small", MethodSpec("full", 1.0), (11,), per_seed)


def test_resume_finishes_remaining_samples(tmp_path):
    job = _job()
    fp, fid = R.make_fingerprint(job, "cpu", "float32")
    calls = []
    ev = _fake_evaluate(calls)
    ev.fail_after = 4
    with pytest.raises(RuntimeError):
        R.process_job(job, str(tmp_path), fp, fid, None, None, ev, lambda m: None)
    part = tmp_path / (job["name"] + ".partial.jsonl")
    assert len(R.load_partial(str(part), fid)) == 4
    with open(part, "a") as f:                       # simulate a torn write at kill time
        f.write('{"sample_id": "11-4", "fp_id"')
    ev.fail_after = 10 ** 9
    res = R.process_job(job, str(tmp_path), fp, fid, None, None, ev, lambda m: None)
    assert res["n_samples"] == 6 and len({r["sample_id"] for r in res["samples"]}) == 6
    assert len(calls) == 6                           # 4 before the failure, only 2 after the resume
    assert not part.exists()
    assert R.valid_result(str(tmp_path), job["name"], fid)["fp_id"] == fid


def test_fingerprint_mismatch_moves_result_to_stale(tmp_path):
    job = _job()
    fp, fid = R.make_fingerprint(job, "cpu", "float32")
    R.process_job(job, str(tmp_path), fp, fid, None, None, _fake_evaluate([]), lambda m: None)
    fp2, fid2 = R.make_fingerprint(job, "cpu", "float32", code_hash="0" * 64)
    assert fid2 != fid
    assert R.valid_result(str(tmp_path), job["name"], fid2) is None
    assert R.move_stale(str(tmp_path), job["name"]) is True
    assert not (tmp_path / (job["name"] + ".json")).exists()
    assert len(list((tmp_path / "stale").glob("*.json"))) == 1
    assert R.valid_result(str(tmp_path), job["name"], fid) is None


def test_fingerprint_changes_with_dtype_and_device():
    job = _job()
    ids = {R.make_fingerprint(job, d, t)[1] for d, t in [("cpu", "float32"), ("mps", "bfloat16"), ("cpu", "bfloat16")]}
    assert len(ids) == 3


def test_protocol_constants():
    from mbe.passkey import LENGTHS, make_sample, GEN_TOKENS
    assert LENGTHS == (45, 90, 200) and GEN_TOKENS == 8 and J.PER_SEED == 18
    cells = {(make_sample(11, i)[2], make_sample(11, i)[3]) for i in range(9)}
    assert len(cells) == 9


def test_two_interruptions_after_torn_line_keep_every_finished_sample(tmp_path):
    job = _job(per_seed=8)
    fp, fid = R.make_fingerprint(job, "cpu", "float32")
    calls = []
    ev = _fake_evaluate(calls)
    part = tmp_path / (job["name"] + ".partial.jsonl")
    ev.fail_after = 3                                # first interruption after 3 samples
    with pytest.raises(RuntimeError):
        R.process_job(job, str(tmp_path), fp, fid, None, None, ev, lambda m: None)
    with open(part, "a") as f:                       # torn write at kill time
        f.write('{"sample_id": "11-3", "fp_id"')
    ev.fail_after = 5                                # second interruption after 2 more samples
    with pytest.raises(RuntimeError):
        R.process_job(job, str(tmp_path), fp, fid, None, None, ev, lambda m: None)
    assert [r["sample_id"] for r in R.load_partial(str(part), fid)] == [f"11-{i}" for i in range(5)]
    ev.fail_after = 10 ** 9
    res = R.process_job(job, str(tmp_path), fp, fid, None, None, ev, lambda m: None)
    assert res["n_samples"] == 8 and len(calls) == 8
