# Implemented vs proposed

Status of every function and interface named by the MBE protocol (code version 0.4.0).
"Implemented" means it exists in this repository and is exercised by `tests/` or `run_jobs.py`.
"Proposed" means only the interface or specification exists; there is no working code behind it.

## Budget terms

| Term | Meaning |
|---|---|
| target | retained fraction the configuration is asked to meet (1, 0.5, 0.25, 0.125) |
| nominal | what the bit-width or token count implies, ignoring overheads (bits/16, or kept tokens / tokens) |
| achieved | measured stored bytes / FP16 reference bytes, including quantization metadata (FP16 scale and zero point per group), full-precision sink and recent-window tokens, and eviction index tensors |

The reference is always FP16 (2 bytes per element, K and V, all layers, all tokens), whatever the compute dtype.
CPU runs compute in FP32 and Apple-GPU (MPS) runs in BF16 (FP16 if BF16 is unavailable), but every run stores the cache in FP16 or packed codes, so the denominator and numerator are both byte counts of stored tensors.
Quantized configurations cannot reach their target: metadata and the residual window always push achieved above nominal (for example 4-bit, group 64: nominal 0.25, achieved 0.344, 0.314 and 0.296 at prompts of about 500, 1,000 and 2,000 tokens in `cards/seed_sweep_mbe-0.4.0`). Eviction configurations are sized so achieved is at or below target.

## Functions

| Function / interface | File | Status |
|---|---|---|
| Packed 2/4/8-bit storage (`pack`, `unpack`, `quantize`, `dequantize`) | `mbe/quant.py` | Implemented, unit-tested |
| Byte accountant (`make_report`, `fp16_reference_bytes`, target / nominal / achieved) | `mbe/accounting.py` | Implemented, unit-tested |
| Stored layers (`FullStore`, `QuantStore`, `EvictStore`) | `mbe/stores.py` | Implemented, unit-tested |
| Method application (`compress_cache`, `evict_keep`, `select_indices`) | `mbe/compress.py` | Implemented, unit-tested |
| KIVI-style quantization with FP16 sink and recent residual | `mbe/compress.py` | Implemented (own implementation, not the authors' kernels) |
| StreamingLLM-style sink + window eviction | `mbe/compress.py` | Implemented (one-shot sink + recent window after prefill; not updated during decode) |
| H2O-style heavy-hitter eviction | `mbe/compress.py` | Implemented as a simplification: ONE global token index is selected once after prefill from attention mass summed over all layers, heads and queries, and shared by all layers and heads. It is not updated during decode (per-head online H2O is not implemented) |
| Passkey retrieval task, per-configuration evaluation | `mbe/passkey.py` | Implemented |
| Budget sweep over 100 / 50 / 25 / 12.5 percent, quality vs achieved bytes | `mbe/jobs.py`, `run_jobs.py` | Implemented |
| Result card from a sweep (`eval/run_seed.py`) | `eval/run_seed.py` | Implemented (rewritten on the same code) |
| `KVCompressor` adapter (`set_budget`, `wrap`) | `methods/base.py` | Proposed interface only; `methods/kivi.py` is a stub |
| Adapters for SnapKV, PyramidKV, H2O, StreamingLLM named in README | `methods/` | Proposed (not present) |
| `run_mbe.py` config-driven harness and `configs/example_method.yaml` | `run_mbe.py` | Skeleton only: the entry point and an example config exist, but the task runners (`tasks/longbench.py` is a TODO stub) and serving hooks are not implemented |
| `render_card.py` card renderer | README | Proposed (not present) |
| Long-document QA (LongBench / SCBench), multi-hop (RULER), instruction following, GSM8K, agentic traces | protocol suite | Proposed (no task runner) |
| System measurement: peak KV memory | protocol suite | Partly implemented: stored KV bytes are measured exactly; allocator peak memory is not measured |
| System measurement: decode throughput, time to first token, max batch before OOM | protocol suite | Proposed (not measured) |
| Validation of the protocol itself (rank stability across models, tasks, seeds) | protocol suite | Proposed; the pilot uses 2 Qwen2.5 models, 1 task, 3 seeds, 54 samples per configuration |
| Fused kernels that attend on packed data | none | Not implemented: codes are unpacked to the compute dtype before attention, so savings are storage savings, not compute savings |

## Passkey protocol (0.4.0)

- Prompt lengths: 45, 90 and 200 filler sentences (about 450, 900 and 2000 tokens) at depths 0.1, 0.5 and 0.9: 9 cells, sample `i` uses cell `i % 9`. 18 samples per seed (2 per cell), 3 seeds, 54 samples per configuration.
- Held-out last token: the prompt is prefilled without its last token, the cache is compressed, and the last prompt token is then fed through the compressed cache (position id = prefix length). Its logits give answer token 1; decoding continues at the following positions. The answer is at most 8 tokens including the first, and stops at an EOS token (excluded).
- Answer rule: the first run of digits in the decoded answer must equal the passkey exactly. A passkey embedded in a longer number does not count.
- Seeds select different passkey samples under greedy decoding. They are not run-to-run noise; confidence intervals are Wilson 95 percent intervals over samples.
- Compute dtype: CUDA bfloat16 if supported, otherwise float16; MPS bfloat16; CPU float32. `MBE_DTYPE` overrides it. The compute dtype is recorded in each result and in its fingerprint. The byte reference stays FP16.
- Pinned model revisions: Qwen/Qwen2.5-0.5B-Instruct at 7ae557604adf67be50417f59c2c2f167def9a775; Qwen/Qwen2.5-3B-Instruct at aa8e72537993ba99e69dfaafa59ed015b17504d1.
- H2O importance is read with forward hooks on each attention module (eager attention), not `output_attentions`.
- Savings are storage savings only: attention runs on dequantized or materialized tensors, and tokens generated during decode are appended uncompressed.
- `run_jobs.py` checkpoints every sample to `results/<job>.partial.jsonl`. A result is valid only if its fingerprint (code hash, library versions, device, dtype, model revision, seeds, protocol constants) matches; otherwise it is moved to `results/stale/` and rerun.

## Earlier pilot cards

Cards in `cards/` created before 0.3.0 (`mbe-0.1.0`, `mbe-0.2.0`) used simulated quantization: values were rounded and then kept in floating point, and the 25 percent and 12.5 percent rows of `kivi-4bit` both ran the same 4-bit routine. Their budget columns are nominal only. They are superseded by cards from `run_jobs.py` and should not be read as achieved budgets.
