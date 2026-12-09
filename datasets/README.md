# Released datasets

This repository hosts the released corpora for the Qwen 3.5 4B distillation
project. Each version is a self-contained dataset with its own card, statistics
and checksums.

| Version | Corpus | Records | Schema | Status |
|---|---|---:|---|---|
| **v1** | Legacy one-shot SFT | **5,800** | user prompt → assistant response | Released |
| **v2** | Multi-turn tool trajectories | **5,200** | `trajectory-v1` | Released |

## v1 — legacy SFT

Path: [`v1/`](./v1)

- 5,800 one-shot records, teacher `DeepSeek-V4.1-Flash-1017`.
- 18 categories, hard/expert-heavy.
- Format/provenance-gated; not human-approved; `verification_status` is
  `unverified`. See the v1 card for the exact evidence mix.
- Files: `train.jsonl`, `train.parquet`, `stats.json`, `dataset_info.json`,
  `checksums.sha256`, `README.md`, `LICENSE`.

## v2 — trajectory-v1

Path: [`v2/`](./v2)

- 5,200 multi-turn, tool-using trajectories; the corpus is complete.
- Kimi completed the W10-S02/W10-S03 shards; Hermes completed the final
  W11-S01/W11-S02 shards.
- 12 behavior categories, including metacognitive control, instruction
  following, terminal operations, agentic planning, verification, and abstention.
- Separate schema and separate Hugging Face dataset repo. It is not mixed into
  v1.

## Common rules

- Do not edit a released file in place. A correction creates a new version.
- Each version records its own checksums and statistics.
- Source batch files and the full audit workspace stay private; they contain
  rejected or superseded records.
- See each version's `README.md` for schema, limitations and usage.
