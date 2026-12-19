"""Job list for the budget sweep: each method over 100 / 50 / 25 / 12.5 percent targets."""
from __future__ import annotations
from .compress import MethodSpec

MODELS = {"small": "Qwen/Qwen2.5-0.5B-Instruct", "medium": "Qwen/Qwen2.5-3B-Instruct"}
REVISIONS = {"small": "7ae557604adf67be50417f59c2c2f167def9a775",
             "medium": "aa8e72537993ba99e69dfaafa59ed015b17504d1"}
SEEDS = (11, 22, 33)
PER_SEED = 18      # 2 samples per grid cell per seed; 54 per configuration
LADDER = (1.0, 0.5, 0.25, 0.125)
KIVI_BITS = {0.5: 8, 0.25: 4, 0.125: 2}
GROUP = 64


def specs():
    out = [MethodSpec("full", 1.0)]
    for t in LADDER[1:]:
        out.append(MethodSpec("kivi", t, bits=KIVI_BITS[t], group=GROUP))
    for kind in ("streaming", "h2o"):
        for t in LADDER[1:]:
            out.append(MethodSpec(kind, t))
    return out


def job_name(model_key: str, spec: MethodSpec) -> str:
    return f"{model_key}_{spec.label}_t{spec.target * 100:g}"


def display_name(model_key: str, spec: MethodSpec) -> str:
    return f"{model_key} model, {spec.label}, target {spec.target * 100:g}%"


def all_jobs(model_keys=("small", "medium")):
    return [(m, s) for m in model_keys for s in specs()]
