#!/usr/bin/env python3
"""Convert a run_jobs.py output folder (results/*.json + environment.json) into one card per model.

  python tools/make_cards.py cards/seed_sweep_mbe-0.4.0            writes cards/mbe-0.4.0_<model>.json
  python tools/make_cards.py <run folder> --out <cards folder>

Card keys: harness_version, code_hash, model, revision, task, hardware, seeds, samples_per_config,
run_type, results (list of method rows with target / nominal / achieved reported separately).
"""
import argparse, glob, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
TASK = "passkey retrieval (synthetic, ~500-2000 tokens, depths 0.1/0.5/0.9)"
FAMILY = {"full": "full", "kivi": "quantization", "streaming": "eviction", "h2o": "eviction", "user": "user"}


def result_row(r: dict) -> dict:
    """One card row from an aggregated result (run_jobs result file or mbe.passkey.aggregate output)."""
    return {"method": r["method"], "family": FAMILY.get(r.get("kind"), "user"),
            "target": r["target"], "nominal": r["nominal"], "achieved": r["achieved"],
            "target_met": bool(r["target_met_all_samples"]), "accuracy": r["accuracy"],
            "ci_low": r["ci_low"], "ci_high": r["ci_high"], "n": r["n_samples"]}


def build_card(version, code_hash, model, revision, device, dtype, seeds, per_config, rows, run_type="seed"):
    return {"harness_version": f"mbe-{version}", "code_hash": code_hash, "model": model, "revision": revision,
            "task": TASK, "hardware": f"{device} / compute {dtype} / reference FP16",
            "seeds": list(seeds), "samples_per_config": per_config, "run_type": run_type,
            "results": [result_row(r) for r in rows]}


def _order(r):
    return (-r["target"], r["method"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir", help="run_jobs.py output folder (contains results/ and environment.json)")
    ap.add_argument("--out", default=os.path.join(HERE, "..", "cards"), help="cards folder (default: repo cards/)")
    a = ap.parse_args()
    env = json.load(open(os.path.join(a.run_dir, "environment.json"), encoding="utf-8"))
    groups = {}
    for p in sorted(glob.glob(os.path.join(a.run_dir, "results", "*.json"))):
        r = json.load(open(p, encoding="utf-8"))
        groups.setdefault((r["model"], r["revision"]), []).append(r)
    if not groups:
        sys.exit(f"no results/*.json under {a.run_dir}")
    os.makedirs(a.out, exist_ok=True)
    for (model, rev), rs in groups.items():
        rs.sort(key=_order)
        ns = {r["n_samples"] for r in rs}
        seeds = sorted({s for r in rs for s in r["seeds"]})
        devs = {(r["device"], r["compute_dtype"]) for r in rs}
        if len(devs) != 1:
            sys.exit(f"{model}: mixed device/dtype {devs}")
        device, dtype = devs.pop()
        card = build_card(env["mbe_version"], env["code_hash"], model, rev, device, dtype, seeds,
                          ns.pop() if len(ns) == 1 else sorted(ns), rs)
        out = os.path.join(a.out, f"mbe-{env['mbe_version']}_{model.split('/')[-1].lower()}.json")
        json.dump(card, open(out, "w", encoding="utf-8"), indent=2)
        print("Wrote", os.path.normpath(out), f"({len(rs)} rows)")


if __name__ == "__main__":
    main()
