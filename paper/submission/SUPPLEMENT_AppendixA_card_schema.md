# Supplementary Appendix A: MBE KV Compression Card schema

Companion to Section 10.3. A card is a JSON record submitted against this schema; the
harness validates schema conformance and budget arithmetic before a card is accepted.
The live schema and validator are in the repository
(github.com/rohithreddybc/kv-cache-compression-mbe).

## Required fields
| Field | Type | Description |
|---|---|---|
| `harness_version` | string | MBE harness version that produced the card (e.g. `mbe-0.2.0`) |
| `method` / `families` | string | method name and technique family(ies) |
| `model` | string | exact model checkpoint (e.g. `Qwen/Qwen2.5-3B-Instruct`) |
| `task` | string | task / benchmark and subset |
| `n_samples` | int | number of evaluation samples |
| `hardware` | string | accelerator + precision (e.g. `cuda / fp16`, `cuda / 4-bit weights`, `cpu / float32`) |
| `tier` | enum | `minimal` (small-model functionality check) or `full` (7-8B / 7-14B / >=70B) |
| `seed` | int | fixed random seed |
| `results` | list | per-(method, budget) rows; each `{method, kv_budget, <task metrics>}` |
| `budget_definition` | string | retained KV bytes / full fp16 KV bytes (incl. quantization metadata) |
| `system_metrics` | object | peak KV memory, decode throughput, time-to-first-token, max batch before OOM |
| `partial` | object/null | if a run is partial, which budgets/tasks were not completed |
| `note` | string | caveats (e.g. negative-control conditions) |

## Example card (3B fp16 seed run, abridged)
```json
{
  "harness_version": "mbe-0.2.0",
  "model": "Qwen/Qwen2.5-3B-Instruct",
  "task": "passkey retrieval (synthetic, single needle)",
  "n_samples": 20,
  "hardware": "cuda / fp16",
  "tier": "minimal",
  "seed": 0,
  "families": "quantization (KIVI) + eviction (StreamingLLM, H2O)",
  "results": [
    {"method": "full",      "kv_budget": "100%",  "passkey_acc": 1.0},
    {"method": "kivi-4bit", "kv_budget": "25.0%", "passkey_acc": 1.0},
    {"method": "kivi-4bit", "kv_budget": "12.5%", "passkey_acc": 1.0},
    {"method": "streaming", "kv_budget": "25.0%", "passkey_acc": 0.0},
    {"method": "h2o",       "kv_budget": "12.5%", "passkey_acc": 0.0}
  ]
}
```

## Validation rules
1. Every `kv_budget` must be reproducible from the byte-budget definition (Section 10.1).
2. `hardware` and `seed` are mandatory; runs without them are rejected.
3. Determinism: a fixed seed is required; minor GPU non-determinism (non-associative
   reductions in half precision) is permitted and should be noted.
4. Partial runs must declare incomplete budgets/tasks in `partial` rather than omit them.
5. Submissions must attach the logs that regenerate the reported numbers.
