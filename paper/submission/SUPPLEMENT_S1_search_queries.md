# Supplementary Table S1: Search queries and databases

Companion to Section 2 (Review Methodology and Scope). This survey is a structured,
PRISMA-informed search, not a full systematic review; counts are approximate because
preprint and archival versions of the same work overlap and are collapsed to one entry.

## Search cut-off
15 June 2026.

## Sources / channels
1. Keyword and semantic search of scholarly aggregators indexing **Semantic Scholar,
   arXiv, and Scopus**.
2. A **full-text peer-reviewed corpus** (publisher and library full-text search).
3. **Forward and backward citation tracing** from the most-cited methods and from the
   competing surveys in Table 1.

## Representative Boolean query families
The concept set combined: KV cache, attention cache, quantization, eviction, sparsity,
paged attention, latent attention, state-space models, processing-in-memory, and
long-context inference. Representative Boolean strings:

- `("KV cache" OR "key-value cache") AND (compression OR quantization OR eviction OR "low rank" OR merging)`
- `"key-value cache" AND (paged OR offload OR "prefix sharing" OR serving OR scheduling)`
- `attention AND ("state space" OR "linear attention" OR "multi-query" OR "grouped-query" OR "latent attention")`
- `("KV cache" OR "attention cache") AND (side channel OR "prompt leakage" OR isolation OR multi-tenant)`
- `(LLM OR "language model") AND (agent OR "long horizon" OR "tool use") AND (memory OR "context" OR cache)`
- `("KV cache" OR attention) AND ("processing-in-memory" OR PIM OR accelerator OR FPGA OR kernel OR FlashAttention)`

## Venue prioritisation
NeurIPS, ICML, ICLR, ACL, EMNLP, NAACL, MLSys, OSDI, SOSP, ASPLOS, ISCA, HPCA, USENIX
ATC, and peer-reviewed journals (e.g. IEEE Micro), supplemented by influential preprints
that introduced widely adopted methods.

## De-duplication
Records from the three channels were merged and de-duplicated by **title** and **arXiv
identifier**; preprint and later archival versions of the same work were collapsed to a
single entry, keeping the most authoritative venue.

## Screening funnel (approximate)
| Stage | Count (approx.) |
|---|---|
| Identified (all channels) | ~612 |
| After de-duplication + title screening | ~318 |
| Full-text assessed for eligibility / venue quality | ~206 |
| Retained for detailed analysis (KV-cache works) | 181 |
| + Seminal / background / competing-survey references | 31 |
| **Total references** | **212** |

Counts are approximate; the retained-work list with evidence labels is Supplementary
Table S2.
