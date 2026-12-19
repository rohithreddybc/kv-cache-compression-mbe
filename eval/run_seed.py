#!/usr/bin/env python3
"""MBE seed run: budget sweep over KIVI-style quantization, StreamingLLM and H2O eviction.

Uses the packed-storage code in mbe/ (real stored bytes, target / nominal / achieved reported).
Writes cards/seed_sweep_<model>.json. Environment variables:
  MBE_MODEL   model id (default Qwen/Qwen2.5-0.5B-Instruct)
  MBE_SEEDS   comma separated seeds (default 11,22,33)
  MBE_N       samples per seed (default 12)
Superseded earlier cards (mbe-0.1.0 / 0.2.0) used simulated quantization; see IMPLEMENTED_VS_PROPOSED.md.
"""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import torch
from mbe import __version__, jobs as J
from mbe.passkey import evaluate

MODEL = os.environ.get("MBE_MODEL", "Qwen/Qwen2.5-0.5B-Instruct")
SEEDS = tuple(int(x) for x in os.environ.get("MBE_SEEDS", ",".join(map(str, J.SEEDS))).split(","))
N = int(os.environ.get("MBE_N", str(J.PER_SEED)))


def main():
    from transformers import AutoModelForCausalLM, AutoTokenizer
    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32
    rev = {v: J.REVISIONS[k] for k, v in J.MODELS.items()}.get(MODEL)   # pinned revision for known models
    tok = AutoTokenizer.from_pretrained(MODEL, revision=rev)
    model = AutoModelForCausalLM.from_pretrained(MODEL, revision=rev, dtype=dtype, attn_implementation="eager").to(device).eval()
    rows = []
    for spec in J.specs():
        r = evaluate(model, tok, spec, SEEDS, N)
        r.pop("samples")
        rows.append(r)
        print(f"{r['method']:16s} target={r['target']:.3f} nominal={r['nominal']:.3f} "
              f"achieved={r['achieved']:.3f} acc={r['accuracy']:.3f}", flush=True)
    card = {"harness_version": f"mbe-{__version__}", "model": MODEL, "task": "passkey retrieval (synthetic)",
            "hardware": f"{device} / compute {dtype} / reference FP16",
            "seeds": list(SEEDS), "samples_per_seed": N, "results": rows}
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cards",
                       f"seed_sweep_{MODEL.split('/')[-1].lower()}.json")
    json.dump(card, open(out, "w"), indent=2)
    print("Wrote", out)


if __name__ == "__main__":
    main()
