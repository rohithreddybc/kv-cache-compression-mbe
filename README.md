# MBE — Matched-Budget Evaluation for KV Cache Compression

**A standardized reporting protocol and open harness for evaluating KV cache compression methods at fixed memory budgets.**

MBE is **not a new benchmark.** It is a thin reporting layer that consumes existing
task suites (LongBench, RULER, SCBench, GSM8K, and a multi-turn/agentic trace) and
fixes the axes along which their results are compared, so that numbers from different
papers can finally be placed on a single picture.

> Companion to the survey *"Breaking the Memory Wall: A Survey of Key-Value (KV) Cache
> Compression for Efficient Large Language Model (LLM) Inference"* (Artificial
> Intelligence Review, under review), which **introduces the MBE protocol in Section 10**.

---

## Why MBE

Published KV cache compression results are not comparable: method A reports
"near-lossless at a 50% budget," method B reports "8× compression" at lower quality,
on a different model and task, with no system metrics. They cannot be ranked.

**MBE's one rule:** compare every method at the **same retained-KV-memory budgets**,
report the **same task grid** and the **same system metrics**, and package the result
as one **KV Compression Card**.

## The matched-budget ladder

Budget = fraction of the full-cache footprint retained (computed from
`M_KV = 2 · B · T · L · H_kv · D_head · P`). Report at:

| Budget | Retained KV |
|-------:|:------------|
| B50    | 50%         |
| B25    | 25%         |
| B12    | 12.5%       |
| B06    | 6.25% (optional, aggressive) |

## The reporting suite

| Axis   | Required dimension        | Specified values |
|--------|---------------------------|------------------|
| Model  | scale + attention type    | 7–8B GQA model · a 7–14B model · one ≥70B model |
| Task   | retrieval                 | long-doc QA (LongBench / SCBench tasks) |
| Task   | aggregation / tracing     | multi-hop + aggregation (RULER) |
| Task   | instruction following     | multi-instruction prompts |
| Task   | reasoning                 | chain-of-thought arithmetic (GSM8K) |
| Task   | agentic / multi-turn      | ≥1 long-horizon trace |
| System | memory + latency          | peak KV memory · decode throughput · TTFT · max batch before OOM · hardware tier |
| Method | deployment prerequisite   | training-free / calibration / pre-training; composability |

## Quickstart

```bash
pip install -r requirements.txt
# 1. describe your method + run config in a YAML (see configs/example_method.yaml)
python run_mbe.py --config configs/example_method.yaml --out cards/mymethod_llama3.1-8b.json
# 2. render the standardized card
python render_card.py cards/mymethod_llama3.1-8b.json > cards/mymethod_llama3.1-8b.md
# 3. submit cards/ via pull request to appear on the LEADERBOARD
```

The harness is **adapter-based**: implement one `KVCompressor` interface
(`methods/base.py`) and MBE handles the budget sweep, task running, and metric
collection. `methods/base.py` defines the adapter interface and the KIVI adapter there is a stub. Simplified KIVI-style (packed 8/4/2-bit), StreamingLLM and H2O versions are in `mbe/` and run through `run_jobs.py` or `eval/run_seed.py`; each run reports target, nominal and achieved bytes (see `IMPLEMENTED_VS_PROPOSED.md`). Cards made before release v1.1-air-r1 used simulated 4-bit quantization at both budgets and are superseded.

## Contributing a result

Open a PR adding `cards/<method>_<model>.json`. CI re-renders the card and updates
[`LEADERBOARD.md`](LEADERBOARD.md). Every merged card is a reproducible, citable,
third-party data point.

## Dataset
Evaluation manifest + result cards: https://huggingface.co/datasets/Rohithreddybc/kv-cache-compression-mbe
Live leaderboard (Space): https://huggingface.co/spaces/Rohithreddybc/kv-cache-compression-leaderboard

## Cite

If you evaluate under MBE, please cite the survey (see [`CITATION.cff`](CITATION.cff)).

```bibtex
@misc{singh2026kvcache,
  title        = {Breaking the Memory Wall: A Survey of Key-Value (KV) Cache Compression for Efficient Large Language Model (LLM) Inference},
  author       = {Singh, Manpreet and Jajoo, Yash and Bellibatlu, Rohith Reddy},
  year         = {2026},
  howpublished = {SSRN 7273098},
  doi          = {10.2139/ssrn.7273098}
}
```

## License

Code: Apache-2.0. Protocol specification and cards: CC-BY-4.0.

## Evaluate your method in one click

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/rohithreddybc/kv-cache-compression-mbe/blob/main/colab/MBE_seed_run.ipynb)

Run **your** KV cache compression method under MBE on a free Colab GPU and get a citable KV Compression Card: open the notebook, paste one `compress()` function, run all. The notebook installs `transformers==5.27.1`, clones the repo at tag `v1.1-air-r1`, and runs on Qwen2.5-0.5B or 3B Instruct on a free T4 (Qwen2.5-7B-Instruct needs a GPU with at least 24 GB in BF16/FP16; 4-bit weights are not supported). The full cache and the built-in baselines (KIVI-style quantization, StreamingLLM, H2O) run alongside your method, and the card at `cards/user_<model>.json` reports target, nominal and achieved budgets. The notebook prints the BibTeX to cite. Submit your card to appear on the [leaderboard](https://huggingface.co/spaces/Rohithreddybc/kv-cache-compression-leaderboard).

## Running the MBE pilot (`run_jobs.py`)

```bash
pip install -r requirements.txt
python run_jobs.py --prefetch                 # download both models at the pinned revisions
python run_jobs.py --smoke --out smoke_out    # small-model checks plus a 3B long-prompt preflight
python run_jobs.py --out run_out              # full queue: 2 models x 10 configurations x 54 samples
```

Each sample is checkpointed, so a stopped run resumes by running the same command again. A result is reused only if
its fingerprint (code, library versions, device, dtype, model revision, settings) matches; otherwise it moves to
`results/stale/` and reruns. The run ends with `results.zip`, `summary.csv` and `manifest.json` under `--out`.
Exit code 0 means every expected job has a valid result; 2 means some job failed (see `manifest.json`).
`MBE_DTYPE=float32|bfloat16|float16` overrides the compute dtype (default: CUDA bfloat16 or float16, MPS bfloat16, CPU float32).
