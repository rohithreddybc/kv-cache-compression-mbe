#!/usr/bin/env python3
"""Run the budget-sweep job queue.

  python run_jobs.py            full queue (resumes: finished jobs have a result file)
  python run_jobs.py --smoke    tiny subset plus a medium-model preflight, separate output folder
  python run_jobs.py --prefetch download both models, then exit

Each job writes <out>/results/<job>.json when done, after checkpointing every sample to
<job>.partial.jsonl (a restart resumes from it). A result is valid only if its fingerprint (code hash,
versions, device, dtype, model revision, settings) matches; otherwise it moves to results/stale/ and reruns.
A failing job writes <job>.failed.txt, the queue continues, and failed jobs get one retry pass.
At the end results.zip, summary.csv and manifest.json are written under --out.
Exit code: 0 all jobs valid, 2 otherwise (--smoke: 1 on any failure). Env MBE_DTYPE overrides the dtype.
"""
import argparse, csv, glob, hashlib, json, os, platform, sys, time, traceback, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mbe import __version__
from mbe.compress import MethodSpec
from mbe import jobs as J


def fmt_elapsed(sec):
    h, rem = divmod(int(sec), 3600)
    return f"{h}h{rem // 60:02d}m"


def pick_device():
    import torch
    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def pick_dtype(device):
    """Compute dtype name: cuda bf16 if supported else fp16; mps bf16; cpu fp32. MBE_DTYPE overrides."""
    import torch
    env = os.environ.get("MBE_DTYPE", "").strip().lower()
    if env:
        if env not in ("float32", "bfloat16", "float16"):
            raise ValueError(f"MBE_DTYPE must be float32, bfloat16 or float16, got {env!r}")
        return env
    if device == "cuda":
        return "bfloat16" if torch.cuda.is_bf16_supported() else "float16"
    if device == "mps":
        try:  # bf16 on MPS needs a recent macOS; fall back to fp16 where it is missing
            x = torch.ones(8, 8, device="mps", dtype=torch.bfloat16)
            torch.softmax(x @ x, dim=-1).sum().item()
            return "bfloat16"
        except Exception:
            return "float16"
    return "float32"


def free_memory():
    import gc
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        mps = getattr(torch, "mps", None)
        if mps is not None and getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            mps.empty_cache()
    except Exception:
        pass


def load_model(mkey, device, dtype_name):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    mid, rev = J.MODELS[mkey], J.REVISIONS[mkey]
    tok = AutoTokenizer.from_pretrained(mid, revision=rev)
    dtype = getattr(torch, dtype_name)
    try:
        model = AutoModelForCausalLM.from_pretrained(mid, revision=rev, dtype=dtype, attn_implementation="eager")
    except TypeError:
        model = AutoModelForCausalLM.from_pretrained(mid, revision=rev, torch_dtype=dtype,
                                                     attn_implementation="eager")
    model.to(device).eval()
    return model, tok


def prefetch():
    """Download model files at the pinned revisions. Both models are required (nonzero exit if either fails)."""
    from huggingface_hub import snapshot_download
    rc = 0
    for key, mid in J.MODELS.items():
        try:
            print(f"Downloading {mid} @ {J.REVISIONS[key]} ...", flush=True)
            snapshot_download(mid, revision=J.REVISIONS[key])
        except Exception as e:
            print(f"Download failed for {mid}: {e}", flush=True)
            rc = 1
    return rc


def write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


# ---- fingerprint, checkpoint, stale handling -------------------------------------------------

HERE = os.path.dirname(os.path.abspath(__file__))


def compute_code_hash(root=HERE):
    """sha256 over sorted mbe/*.py and run_jobs.py, line endings normalized to LF."""
    files = sorted(glob.glob(os.path.join(root, "mbe", "*.py"))) + [os.path.join(root, "run_jobs.py")]
    h = hashlib.sha256()
    for p in files:
        rel = os.path.relpath(p, root).replace(os.sep, "/")
        data = open(p, "rb").read().replace(b"\r\n", b"\n")
        h.update(rel.encode() + b"\0" + data + b"\0")
    return h.hexdigest()


CODE_HASH = compute_code_hash()


def make_fingerprint(job, device, dtype_name, code_hash=None):
    import torch, transformers
    from mbe.passkey import LENGTHS, DEPTHS, GEN_TOKENS
    fp = {"code_hash": code_hash or CODE_HASH, "mbe_version": __version__, "torch": torch.__version__,
          "transformers": transformers.__version__, "device": device, "compute_dtype": dtype_name,
          "model": J.MODELS[job["mkey"]], "revision": J.REVISIONS[job["mkey"]],
          "method": job["spec"].label, "target": job["spec"].target,
          "seeds": list(job["seeds"]), "per_seed": job["per_seed"],
          "indices": list(job["indices"]) if job["indices"] is not None else None,
          "lengths": list(LENGTHS), "depths": list(DEPTHS), "gen_tokens": GEN_TOKENS}
    return fp, fp_id_of(fp)


def fp_id_of(fp):
    return hashlib.sha256(json.dumps(fp, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


def load_partial(path, fp_id):
    """Rows of the checkpoint file. Torn lines, rows of another fingerprint and duplicates are ignored."""
    rows, seen = [], set()
    if not os.path.exists(path):
        return rows
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                r = json.loads(line)
            except Exception:
                continue
            if not isinstance(r, dict) or r.get("fp_id") != fp_id or "sample_id" not in r:
                continue
            if r["sample_id"] in seen:
                continue
            seen.add(r["sample_id"])
            r.pop("fp_id", None)
            rows.append(r)
    return rows


def append_partial(f, row, fp_id):
    f.write(json.dumps(dict(row, fp_id=fp_id)) + "\n")
    f.flush()
    os.fsync(f.fileno())


def move_stale(results_dir, name):
    """Move a job's result and checkpoint into results/stale/. Returns True if something moved."""
    stale = os.path.join(results_dir, "stale")
    moved = False
    if not os.path.exists(os.path.join(results_dir, name + ".json")):
        return False          # no finished result: a checkpoint is filtered row by row instead
    for suffix in (".json", ".partial.jsonl"):
        p = os.path.join(results_dir, name + suffix)
        if os.path.exists(p):
            os.makedirs(stale, exist_ok=True)
            os.replace(p, os.path.join(stale, f"{name}.{int(time.time())}{suffix}"))
            moved = True
    return moved


def valid_result(results_dir, name, fp_id):
    p = os.path.join(results_dir, name + ".json")
    if not os.path.exists(p):
        return None
    try:
        r = json.load(open(p, encoding="utf-8"))
    except Exception:
        return None
    return r if r.get("fp_id") == fp_id else None


def process_job(job, results_dir, fp, fp_id, model, tok, evaluate_fn, log, extra=None):
    """Run one job with per-sample checkpointing. Writes <job>.json atomically, then deletes the checkpoint."""
    name = job["name"]
    part_p = os.path.join(results_dir, name + ".partial.jsonl")
    done_rows = load_partial(part_p, fp_id)
    if done_rows:
        log(f"    resuming {name}: {len(done_rows)} samples already done")
    if os.path.exists(part_p) and os.path.getsize(part_p) > 0:
        with open(part_p, "rb") as f:
            f.seek(-1, os.SEEK_END)
            torn = f.read(1) != b"\n"
        if torn:  # terminate a torn last line so the next row starts on its own line
            with open(part_p, "ab") as f:
                f.write(b"\n")
    t_job = time.time()
    with open(part_p, "a", encoding="utf-8") as pf:
        res = evaluate_fn(model, tok, job["spec"], job["seeds"], job["per_seed"], log=log,
                          done_rows=done_rows, on_row=lambda r: append_partial(pf, r, fp_id),
                          indices=job["indices"])
    res.update({"model_key": job["mkey"], "model": J.MODELS[job["mkey"]], "revision": J.REVISIONS[job["mkey"]],
                "device": fp["device"], "compute_dtype": fp["compute_dtype"], "reference_dtype": "float16",
                "fp_id": fp_id, "fingerprint": fp,
                "job_sec_this_run": round(time.time() - t_job, 1)})
    res.update(extra or {})
    write_json(os.path.join(results_dir, name + ".json"), res)
    try:
        os.remove(part_p)
    except OSError:
        pass
    return res


# ---- queue -----------------------------------------------------------------------------------

def make_job(mkey, spec, seeds, per_seed, indices=None):
    return {"mkey": mkey, "spec": spec, "seeds": tuple(seeds), "per_seed": per_seed,
            "indices": tuple(indices) if indices is not None else None, "name": J.job_name(mkey, spec)}


def full_queue():
    return [make_job(m, s, J.SEEDS, J.PER_SEED) for m, s in J.all_jobs()]


def smoke_queue():
    """Small model on 3 configs (one short, one 2k sample), then a medium-model preflight at the longest length."""
    keep = {("full", 1.0), ("kivi", 0.25), ("h2o", 0.25)}
    jobs = [make_job("small", s, (11,), J.PER_SEED, indices=(0, 7)) for s in J.specs() if (s.kind, s.target) in keep]
    pre = {("full", 1.0), ("h2o", 0.125)}
    jobs += [make_job("medium", s, (11,), J.PER_SEED, indices=(8,)) for s in J.specs() if (s.kind, s.target) in pre]
    return jobs


def display(job):
    return J.display_name(job["mkey"], job["spec"])


def summarize(results_dir, out_dir, valid_names):
    rows = []
    for name in valid_names:
        p = os.path.join(results_dir, name + ".json")
        if os.path.exists(p):
            rows.append(json.load(open(p, encoding="utf-8")))
    cols = ["model", "method", "target", "nominal", "achieved", "target_met_all_samples", "accuracy",
            "ci_low", "ci_high", "n_samples", "device", "compute_dtype"]
    with open(os.path.join(out_dir, "summary.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(cols)
        for r in sorted(rows, key=lambda r: (r["model_key"], r["method"], -r["target"])):
            w.writerow([r["model_key"], r["method"], r["target"], round(r["nominal"], 4),
                        round(r["achieved"], 4), r["target_met_all_samples"], round(r["accuracy"], 3),
                        round(r["ci_low"], 3), round(r["ci_high"], 3), r["n_samples"],
                        r["device"], r["compute_dtype"]])
    return len(rows)


def make_zip(out_dir, zip_path):
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for sub in ("results", "logs"):
            d = os.path.join(out_dir, sub)
            for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
                fp = os.path.join(d, fn)
                if os.path.isfile(fp) and not fn.endswith((".partial.jsonl", ".tmp")):
                    z.write(fp, f"{sub}/{fn}")
        for fn in ("summary.csv", "environment.json", "manifest.json"):
            p = os.path.join(out_dir, fn)
            if os.path.exists(p):
                z.write(p, fn)


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--out", default=None)
    ap.add_argument("--max-jobs", type=int, default=None)
    ap.add_argument("--prefetch", action="store_true")
    a = ap.parse_args()
    import warnings
    warnings.filterwarnings("ignore")
    os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
    if a.prefetch:
        sys.exit(prefetch())

    out_dir = a.out or os.path.join(HERE, "smoke_out" if a.smoke else "run_out")
    results_dir = os.path.join(out_dir, "results")
    logs_dir = os.path.join(out_dir, "logs")
    os.makedirs(results_dir, exist_ok=True); os.makedirs(logs_dir, exist_ok=True)
    zip_p = os.path.join(out_dir, "results.zip")
    if os.path.exists(zip_p):
        os.remove(zip_p)
    log_f = open(os.path.join(logs_dir, "run.log"), "a", encoding="utf-8")

    def log(msg):
        print(msg, flush=True)
        log_f.write(msg + "\n"); log_f.flush()

    queue = smoke_queue() if a.smoke else full_queue()
    if a.max_jobs:
        queue = queue[:a.max_jobs]

    import torch, transformers
    transformers.utils.logging.disable_progress_bar()
    from mbe.passkey import evaluate
    device = pick_device()
    dtype_name = pick_dtype(device)
    seeds = sorted({s for j in queue for s in j["seeds"]})
    env = {"mbe_version": __version__, "code_hash": CODE_HASH, "torch": torch.__version__,
           "transformers": transformers.__version__, "python": platform.python_version(),
           "platform": platform.platform(), "device": device, "compute_dtype": dtype_name,
           "reference_dtype": "float16", "seeds": seeds,
           "models": {k: {"id": v, "revision": J.REVISIONS[k]} for k, v in J.MODELS.items()}, "smoke": a.smoke}
    write_json(os.path.join(out_dir, "environment.json"), env)
    log(f"device={device} dtype={dtype_name} jobs={len(queue)} seeds={seeds} per_seed={J.PER_SEED} "
        f"code_hash={CODE_HASH[:12]}")

    t0, total = time.time(), len(queue)
    started = time.strftime("%Y-%m-%dT%H:%M:%S")
    fps = {j["name"]: make_fingerprint(j, device, dtype_name) for j in queue}
    errors = {}
    state = {"key": None, "model": None, "tok": None}

    def drop_model():
        state.update(key=None, model=None, tok=None)
        free_memory()

    def attempt(n, job, label):
        name = job["name"]
        fp, fp_id = fps[name]
        fail_p = os.path.join(results_dir, name + ".failed.txt")
        pct = int(100 * n / total)
        if valid_result(results_dir, name, fp_id) is not None:
            log(f"[{n}/{total}] {pct}%  Done earlier: {display(job)}")
            try:
                os.remove(os.path.join(results_dir, name + ".partial.jsonl"))
            except OSError:
                pass
            return True
        if move_stale(results_dir, name):
            log(f"[{n}/{total}] {pct}%  Stale result (code or settings changed) moved to results/stale: {name}")
        log(f"[{n}/{total}] {pct}%  {label}: {display(job)}  (elapsed {fmt_elapsed(time.time() - t0)})")
        try:
            if state["key"] != job["mkey"]:
                drop_model()
                state["model"], state["tok"] = load_model(job["mkey"], device, dtype_name)
                state["key"] = job["mkey"]
            res = process_job(job, results_dir, fp, fp_id, state["model"], state["tok"], evaluate, log)
            if os.path.exists(fail_p):
                os.remove(fail_p)
            errors.pop(name, None)
            log(f"    accuracy={res['accuracy']:.3f} [{res['ci_low']:.3f},{res['ci_high']:.3f}] "
                f"target={job['spec'].target:.3f} nominal={res['nominal']:.3f} achieved={res['achieved']:.3f}")
            return True
        except Exception:
            err = traceback.format_exc()
            open(fail_p, "w", encoding="utf-8").write(err)
            errors[name] = err.strip().splitlines()[-1]
            log(f"    FAILED {name}: {errors[name]}")
            drop_model()
            return False

    attempts = {}
    for n, job in enumerate(queue, 1):
        attempts[job["name"]] = 1
        attempt(n, job, "Running")
    # retry pass: jobs that failed in this invocation, max 2 attempts per job
    retry = [(n, j) for n, j in enumerate(queue, 1) if j["name"] in errors and attempts[j["name"]] < 2]
    if retry:
        log(f"retrying {len(retry)} failed job(s)")
    for n, job in retry:
        attempts[job["name"]] += 1
        attempt(n, job, "Retrying")

    valid = [j["name"] for j in queue if valid_result(results_dir, j["name"], fps[j["name"]][1]) is not None]
    failed = {j["name"]: errors.get(j["name"], "no valid result") for j in queue if j["name"] not in valid}
    n_ok = summarize(results_dir, out_dir, valid)
    manifest = {"expected": [j["name"] for j in queue], "done": valid, "failed": failed,
                "fp_id": {n: fps[n][1] for n in fps}, "code_hash": CODE_HASH, "started": started,
                "finished": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "elapsed_sec": round(time.time() - t0, 1)}
    write_json(os.path.join(out_dir, "manifest.json"), manifest)
    log(f"finished: {n_ok} jobs ok, {len(failed)} failed, elapsed {fmt_elapsed(time.time() - t0)}")
    log_f.close()
    make_zip(out_dir, zip_p)
    if failed:
        sys.exit(1 if a.smoke else 2)
    sys.exit(0)


if __name__ == "__main__":
    main()
