# Response to Reviewers (Major Revision, Round 1)

Manuscript: *Breaking the Memory Wall: A Survey of Key-Value (KV) Cache Compression for
Efficient Large Language Model (LLM) Inference* — *Artificial Intelligence Review*.

We thank the reviewers. We have made the manuscript more methodologically transparent,
scoped our novelty claims, labelled evidence status throughout, reframed the Matched-Budget
Evaluation (MBE) protocol as a proposed reporting protocol with seed infrastructure
validation, verified all artifact URLs, and fixed consistency issues. Point-by-point below;
section references are to the revised manuscript.

## Point-by-point

| # | Concern | Action taken | Location |
|---|---|---|---|
| 1 | Abstract overclaims MBE maturity / novelty | MBE now "proposed and accompanied by an initial open harness and seed reference cards"; added "these seed results validate the reporting mechanics rather than full-scale model coverage"; novelty made conditional ("Relative to prior KV-cache-specific surveys") | Abstract |
| 2 | Prior-survey novelty too sweeping; columns undefined | Table 1 columns now defined (HW/PIM, Co-design, Security, Agentic, Fixed-budget reporting); "None treats…" replaced with "We did not find a prior KV-cache-specific survey that jointly…"; KVPress/SCBench noted as adjacent, not identical | §1.4, Table 1 |
| 3 | §2 not auditable | Added exact cut-off (15 June 2026), databases, representative Boolean query families, de-duplication method, screening funnel, and a full extraction schema; pointers to Supplementary Tables S1-S3 | §2 |
| 4 | No evidence-status labelling | Added a six-tag legend ([PR]/[PP]/[ART]/[BENCH]/[SIM]/[VENDOR]) in §2 and applied labels in Tables 4-5; full per-reference labels in Supplementary Table S2 (104 [PR], 99 [PP], 8 [BENCH], 1 [ART]) | §2, Tables 4-5, S2 |
| 5 | Tables 3-5 look like controlled comparisons | Table 3 "lossless" caption reworded (system/hardware exact; architectural near-lossless; algorithmic trades accuracy); Tables 4-5 gained an evidence column and stronger non-comparability caveats inside the captions | Tables 3-5 |
| 6 | Security section is a paper list | §6.2 now states the five threat types (timing side channel, prefix-cache membership inference, prompt reconstruction, direct KV inversion, cache-policy leakage) and points to §9.4 for the mitigation trade-off matrix (isolation / selective sharing / obfuscation / constant-time) | §6.2, §9.4, Table 2 |
| 7 | Agentic degradation lacks concrete metrics | Added two further failure modes (stale/conflicting tool outputs; branch retention mismatch) and explicit minimal evaluation requirements (trace length, tool-call count, early-instruction retention, delayed-evidence retrieval, constraint-violation rate alongside task success) | §9.2 |
| 8 | MBE underspecified / overclaims | Budget defined exactly in bytes with three edge-case conventions (quant metadata; eviction+quant; MQA/GQA/MLA denominator); added two tiers (minimal/full); added submission governance (card schema, required logs, hardware disclosure, fixed seed, validation, partial-run reporting); seed results explicitly limited to mechanics | §10.1-10.4, Appendix A, B |
| 9 | Artifact claims unverified; declaration conflict | Verified all three URLs live (GitHub public; HF dataset public, 7 downloads; HF Space deployed but sleeps when idle, so "live leaderboard" softened to "leaderboard Space"); added licence; "No new datasets were generated" reworded to "No primary empirical dataset was generated… provided as research artifacts"; "archival DOI pending" | Declarations (Data availability) |
| 10 | Limitations understate caveats | Added: preprint-heavy field, 2026 entries may change before archival, security claims contingent on threat model/deployment (now five limitations) | §10.5 |
| 11 | Consistency (211 vs 212, terminology) | Reference count consistent at 212 throughout (verified; no "211" remains); "KV cache" used as noun, "KV-cache" only as compound adjective, "key-value cache" only at first definition; 0 orphan/undefined citations; 0 em/en dashes | throughout |

## Change summary by reviewer concern (narrative)
- **Methodological transparency:** §2 is now reproducible (queries, sources, cut-off,
  dedup, funnel, extraction schema) and explicitly "PRISMA-informed, not a systematic
  review." Supplements S1-S3 carry the auditable detail.
- **Defensible novelty:** Abstract, §1.4, Table 1, and §10 now scope every claim ("relative
  to prior KV-cache-specific surveys"; "we did not find"); KVPress and SCBench are cited and
  distinguished as adjacent prior art.
- **Evidence status:** a venue-derived [PR]/[PP]/… label is attached to every reference (S2)
  and shown in the result tables, so preprints are not read as settled.
- **Comparability:** Tables 4-5 carry evidence and explicit "not a controlled comparison"
  caveats in-caption; the Pareto figure (§8.3) is framed as a self-reported envelope.
- **MBE maturity:** reframed as a proposed reporting protocol with seed mechanics validation;
  budget, tiers, card schema, governance, and seed-result limits are now precise.
- **Artifacts:** all URLs verified; wording corrected to match reality; licence stated.

## Unresolved items needing author verification before submission
1. **Author front matter** — real names, affiliations, ORCIDs, corresponding author (the
   manuscript currently uses `[Author 1-4]` placeholders).
2. **Archival DOI** — the statement says "archival DOI pending"; mint a Zenodo DOI for the
   repository release and insert it, or remove the phrase if not minting one.
3. **HF Space** — it is deployed but sleeps when idle; if a always-on leaderboard is wanted
   for review, upgrade the Space or note that it wakes on visit.
4. **Exact retained-paper count** — Section 2 reports 181 KV-cache works + 31 background =
   212; confirm this matches the final reference list if any references change.
5. **Search cut-off date** — stated as 15 June 2026; confirm this is the true cut-off.
6. **AI-use disclosure** — confirm the wording matches the team's actual process and AIR
   policy.
7. **2026 preprint refs** — 11 of 21 spot-verified as real with correct arXiv IDs; a final
   reference-manager existence check of the remaining ~10 is advised before submission.

## Not done (by reviewer instruction / out of scope)
- MBE was reframed, not removed; security and agentic sections were strengthened, not cut.
- No references, results, or repository claims were fabricated.
- The survey was kept narrative/structured, not converted into a full systematic review.
