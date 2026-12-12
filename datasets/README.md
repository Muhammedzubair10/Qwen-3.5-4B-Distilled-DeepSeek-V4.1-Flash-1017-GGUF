# Released datasets

This repository hosts the released corpora for the Qwen 3.5 4B distillation
project. Each version is a self-contained dataset with its own card, statistics
and checksums.

| Version | Corpus | Records | Schema | Status |
|---|---|---:|---|---|
| **v1** | Legacy one-shot SFT | **5,800** | user prompt → assistant response | Released |
| **v2** | Multi-turn tool trajectories | **5,200** | `trajectory-v1` | Released |
| **v3** | New-category tool trajectories | **5,000** | `trajectory-v1` | Released |
| **v4** | Clarification/delegation trajectories | **3,000** | `trajectory-v1` | Released |

## Composition at a glance

| Version | Records | Total chars | Avg chars | Longest | Shortest | Qwen3.5 tokens |
|---|---:|---:|---:|---:|---:|---:|
| v1 | 5,800 | 39,465,671 | 6,804 | 30,014 | 1,070 | 9,998,520 |
| v2 | 5,200 | 18,661,630 | 3,589 | 10,740 | 461 | 7,216,478 |
| v3 | 5,000 | 28,504,061 | 5,701 | 29,252 | 1,422 | 11,371,429 |
| v4 | 3,000 | 17,011,186 | 5,670 | 20,498 | 1,115 | 6,932,624 |
| **Total** | **19,000** | **103,642,548** | **5,455** | **30,014** | **461** | **35,519,051** |

Characters are visible conversation text (message content plus tool-call
argument JSON); tokens use the Qwen3.5 tokenizer and chat template.

## Why this is not a raw API dump

- Every record was assigned a slot before authoring and had to pass the
  `trajectory-v1` schema, typed tool pairing, outcome counts, final-answer
  equality, fabrication scan, shard quotas and the 0.20 dedup gate.
- Failed, duplicated and superseded records were rejected before release.
- The records were authored and repaired by WorkBuddy, ZCode, KimiCode and
  Hermes; v3 also received a line-by-line semantic audit.
- The corpus targets agentic behavior: loop control, tool recovery, constraint
  satisfaction, instruction hierarchy, incidents, security and handoff.
- Every tool result is simulated and labeled (`meta.simulated: true`).

## AI agents and generation cost

WorkBuddy, ZCode, KimiCode and Hermes built the corpora. Total Tokenrouter usage
was **11,384,050,480 tokens**: **11,233,339,274 input** and **150,711,206
output** (98.68% / 1.32%). This is full-project usage, not per-version usage.

## Recommended training order

**v1 → v2 → v3 → v4.** The four corpora are one interconnected curriculum. Do
not train v3 or v4 in isolation; if compute is limited, train v1+v2 before
adding v3. Evaluate after each stage.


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

## v3 — trajectory-v1, new categories

Path: [`v3/`](./v3)

- 5,000 records, IDs `TRJ-5201`–`TRJ-10200`, 12 new behavior categories.
- Includes instruction hierarchy, repo-change execution, tool-contract repair,
  long-horizon orchestration, code review, test synthesis, security boundaries,
  incident command, data integrity, concurrency, handoff, and measurement design.
- 511 records include a `developer` message; merge it into the leading system
  message before applying the Qwen3.5 chat template.
- Semantic fixes closed the known hard arithmetic, incident, ledger and
  consistency defects. 0 validation errors; 0 near duplicates at 0.20, worst
  0.1957.

## v4 — trajectory-v1, clarification and delegation

Path: [`v4/`](./v4)

- 3,000 records, IDs `TRJ-11001`–`TRJ-14000`, 7 categories.
- Clarification boundary, self-verification, requirement change, agent
  delegation, environment recovery, context/memory management, and large-scale
  refactor.
- Structural and dedup gates pass: 0 validation errors; 0 near duplicates at
  0.20, worst 0.1017.
- **Structural-gated only:** v4 has not received the line-by-line semantic
  audit that v3 received. Inspect samples before relying on it.

## Common rules

- Do not edit a released file in place. A correction creates a new version.
- Each version records its own checksums and statistics.
- Source batch files and the full audit workspace stay private; they contain
  rejected or superseded records.
- See each version's `README.md` for schema, limitations and usage.
