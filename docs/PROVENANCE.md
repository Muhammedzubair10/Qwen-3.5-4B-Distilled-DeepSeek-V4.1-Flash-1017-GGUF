# Provenance and limitations

## Source

All four corpora are synthetic teacher data produced by
**DeepSeek-V4.1-Flash-1017** in authoring sessions. The student is
**Qwen 3.5 4B**. The source batch files
and the full audit workspace are kept private because they contain rejected or
superseded records.

| Release | Source | Gate |
|---|---|---|
| v1 | 65 authoring batches (`B01`–`B65`) | format, provenance, exact dedup, fabrication and URL scans |
| v2 | 50 trajectory shards across 10 waves | `trajectory-v1` schema, quality, plan conformance, 0.20 shingle gate |
| v3 | 50 trajectory shards across 10 waves | v2 gates plus a semantic audit and 2026-12-12 hard-defect re-check |
| v4 | 30 trajectory shards across 6 waves | `trajectory-v1` schema, quality, fabrication, tool metadata and 0.20 shingle gate |

## Gate evidence

v1 has three evidence classes:

| Evidence | Records |
|---|---:|
| `format_only` | 4,991 |
| `executed_pass` | 551 |
| `explanation_only` | 258 |

Only the `executed_pass` subset was actually executed. v1 is **not**
human-approved; every record has `human_approved: false` and
`verification_status: "unverified"`.

v2/v3/v4 are stricter about claims but weaker about execution: every record is
`verification_status: "unverified"`, every `verification.status` is
`not_executed`, and every tool result is simulated. The gate is format,
provenance, duplication, fabrication and plan conformance — not execution. v3
adds a semantic audit; v4 does not yet have one.

## Duplicate policy

- v1: 5,800 unique prompts; exact-prompt dedup against all prior batches.
- v2: 5,200 unique prompts; 52/52 shard gates and a full-corpus 8-word shingle
  scan. The official gate metric found **0 pairs at or above 0.20**, with the
  worst remaining pair at **0.1944**.
- v3: 5,000 unique prompts; 0 pairs at or above 0.20, worst **0.1957**.
- v4: 3,000 unique prompts; 0 pairs at or above 0.20, worst **0.1017**.

## Integrity

- v1 resolves all 5,800 IDs to the exact source `user_prompt`; 0 mismatches.
- v2 has 0 part-to-merge drift across all 52 shards and 5,200 unique IDs.
- v3 has 5,000 unique IDs; 0 validation errors; 0 near duplicates at 0.20.
- v4 has 3,000 unique IDs; 0 validation errors; 0 near duplicates at 0.20.
- All releases ship SHA-256 checksums and per-version stats.
- The teacher name is normalized to `DeepSeek-V4.1-Flash-1017` in the released
  records. Private source batches retain the historical name; release builders
  override it.

## Known limitations

- Synthetic answers can be wrong, incomplete, or overconfident.
- Not human-approved; no safety or factuality guarantee.
- v1 is execution-verified for only 551 records.
- v2/v3/v4 tool results are authored simulations, not real executions.
- v3 has a semantic audit; v4 is structural-gated only.
- v3 contains `developer` messages that must be merged into `system` for the
  Qwen3.5 chat template.
- English-only.
- Upstream teacher/student terms still apply; the dataset license does not grant
  model-weight rights.

## Completion

- v2 is complete at 5,200 records. Kimi completed W10-S02/W10-S03; Hermes
  completed the final W11-S01/W11-S02 shards.
- v3 is complete at 5,000 records. The known hard semantic defects were repaired
  and re-checked on 2026-12-12.
- v4 is complete at 3,000 records: 30 shards, Hermes W01/W03/W05 and Kimi
  W02/W04/W06.

## License

- Dataset files: **CC BY 4.0** (see each version’s `LICENSE`).
- Project code: **Apache-2.0** (root `LICENSE`).
