# Supplementary Table S3: Extraction schema and coded values

Companion to Section 2. Each included method was coded along the fields below; the same
fields structure the comparative synthesis (Section 8) and Tables 3-5.

## Extraction fields
| Field | Description | Example coded values |
|---|---|---|
| method_family | taxonomy bucket | quantization / eviction / merging / low-rank / learned / architecture / system / hardware |
| method_name | canonical name | KIVI, H2O, MLA, PagedAttention |
| model(s) | models evaluated | LLaMA-2-7B, Mistral-7B, LLaMA-3-70B |
| task(s)/benchmark | evaluation task | LongBench, RULER, GSM8K, passkey/NIAH, perplexity |
| kv_budget_definition | how budget is measured | retained bytes / full fp16 bytes; tokens retained; bit width |
| precision | numeric precision | fp16, 4-bit, 2-bit, INT8 |
| reported_memory_reduction | author-reported | 2x, 4x, >90%, O(1) |
| reported_accuracy_metric | author-reported | accuracy, F1, perplexity, exact-match, retention % |
| latency_throughput | author-reported | tokens/s, TTFT, x speedup |
| hardware | reported hardware | A100, H100, T4, CPU |
| evidence_status | venue-derived tag | [PR] / [PP] / [ART] / [BENCH] / [SIM] / [VENDOR] |

## Evidence-status legend
- **[PR]** peer-reviewed or accepted archival publication
- **[PP]** preprint (e.g. arXiv, OpenReview, not yet archival)
- **[ART]** open-source artifact or system repository
- **[BENCH]** benchmark paper or resource
- **[SIM]** simulation or architecture proposal
- **[VENDOR]** vendor or tooling report

## Coded-value notes
- `kv_budget_definition` is heterogeneous across the source literature; this heterogeneity
  is precisely what MBE (Section 10) standardises to "retained KV bytes / full fp16 KV bytes".
- Where a paper reports several operating points, Tables 4-5 record a single
  frequently-cited point; this is a self-reported best case, not a controlled comparison.
- Evidence labels for all 212 references are in Supplementary Table S2 (distribution:
  104 [PR], 99 [PP], 8 [BENCH], 1 [ART]).
