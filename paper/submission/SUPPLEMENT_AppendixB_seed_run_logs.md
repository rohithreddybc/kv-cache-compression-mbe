# Supplementary Appendix B: Harness validation seed-run logs

Companion to Section 10.4. These are the released seed reference cards. They validate the
harness and card mechanics across two model scales; they are NOT a model-scale, multi-task
leaderboard. Single-needle passkey retrieval; budgets are matched fractions of the full
fp16 cache. Cards are in the repository under `cards/`.

## Run 1 — 0.5B, CPU, float32 (minimal tier)
Model: `Qwen/Qwen2.5-0.5B-Instruct`; n=12-20; hardware: cpu / float32.

| method | kv budget | passkey acc |
|---|---|---|
| full | 100% | 1.0 |
| kivi-4bit | 25% / 12.5% | 1.0 |
| streaming | 25% / 12.5% | 0.0 |
| h2o | 25% / 12.5% | 0.0 |

## Run 2 — 3B, GPU, fp16 weights (minimal tier, clean KV-quant test)
Model: `Qwen/Qwen2.5-3B-Instruct`; n=20; hardware: cuda / fp16.

| method | kv budget | passkey acc |
|---|---|---|
| full | 100% | 1.0 |
| kivi-4bit | 25% / 12.5% | 1.0 |
| streaming | 25% / 12.5% | 0.0 |
| h2o | 25% / 12.5% | 0.0 |

## Run 3 — 7B, GPU, 4-bit weights (negative control, NOT a clean test)
Model: `Qwen/Qwen2.5-7B-Instruct`; n=20; hardware: cuda / 4-bit weights.

| method | kv budget | passkey acc |
|---|---|---|
| full | 100% | 1.0 |
| kivi-4bit | 25% / 12.5% | 0.0 |
| streaming | 25% / 12.5% | 0.0 |
| h2o | 25% / 12.5% | 0.0 |

**Interpretation.** With fp16 weights (Runs 1-2), 4-bit KIVI-style quantization is lossless
on this probe (1.0) while budget-constrained eviction drops the mid-context needle (0.0),
consistent with the known weakness of accumulated-attention eviction on exact retrieval.
Run 3 is a documented confound: loading the 7B model itself in 4-bit (to fit a 16 GB
accelerator) so that BOTH weights and cache are quantized compounds the error and collapses
all compressed configurations. A clean half-precision test at 7-8B needs a larger-memory
(for example 40 GB) accelerator and is left to community submissions. The eviction adapters
here are deliberately simplified reference implementations; the 0.0 results measure the
harness, not the published StreamingLLM/H2O methods.
