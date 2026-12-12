# Verification and gating

This document explains how the released corpora were tested, fenced, gated and
deduplicated. The executable tools are in [`verification/`](../verification/);
the private source data is not published.

## Legacy SFT (v1, 5,800 records)

### 1. Authoring parts

Each batch was authored as ten Python part files, ten records each. A record has
exactly nine fields:

`user_prompt`, `assistant_response`, `teacher_model`, `source_type`,
`task_category`, `difficulty`, `human_approved`, `verification_status`, `tags`.

### 2. Fencing

Every response ends with one fenced `python` block under `## A runnable check`.
The fence is a self-contained pytest suite.

- `verification/authoring/scripts/verify_batch29_part.py <part.py>` imports the
  part, walks every record, extracts the final fence, writes it to a temporary
  file, and runs it with pytest.
- It also checks the length band: easy 1000–2000, medium 3000–5000, hard
  6000–10000, expert 10000–16000 characters.
- Parts were accepted only at `PASS`; a failure was repaired and re-run.

`verify_batch_fences.py` is the bulk version over built batch JSONs.

### 3. Build and static checks

`build_sft_batch.py --batch NN` loads `sft_parts/batchNN/partNN.py` and enforces:

- exact record count and category/difficulty quotas from the batch registry;
- the nine-field schema and field order;
- one self-contained code fence per response where the category requires code;
- fabrication-claim scan (no “I ran / tests passed / benchmarked” claims);
- non-placeholder URL scan;
- JSON round-trip and length bands.

It writes `data/sft_batch_NN.json` as the canonical build artifact.

### 4. Deduplication

Two layers:

- **Exact prompt dedup** against every prior built batch and the ship set.
- **8-word shingle scan** against every prior batch; a new batch fails if a pair
  exceeds the configured overlap.

The same 8-word shingle metric is used in the v2 gate and in the public release
check. For v2, the full-corpus scan’s worst remaining pair is **0.1944**, below
the 0.20 bar.

### 5. Gate

`audit/v2/tools/gate_batch.py --batch NN` applies, per record:

- non-empty prompt/response and balanced fences;
- no template-leak tokens;
- response length under the token cap;
- code presence for coding categories;
- allowed provenance;
- denylist of refs previously proved broken.

Passing records are appended to `data/ship_set.jsonl`; the manifest is rebuilt
with `update_ship_manifest.py`.

The 5,800 shipped records carry three evidence classes:

| Evidence | Records | Meaning |
|---|---:|---|
| `format_only` | 4,991 | format/provenance gate only |
| `executed_pass` | 551 | the fence was executed and passed |
| `explanation_only` | 258 | explanation-style record; no executable fence required |

This is why the card says **not human-approved** and
`verification_status: "unverified"`: only 551 v1 records have an execution pass.

## Trajectory-v1 (v2, 5,200 released)

### Schema and plan

`trajgen/schema.py` validates the 17-field `trajectory-v1` contract: typed tools,
paired calls/results, outcome counts, shape/category rules, no secrets, and
`verification: not_executed` consistency.

`trajgen/plan.json` assigns every ID, category, difficulty and shard before
authoring. `trajgen/slots.py` writes a human-readable `SLOTS.md` per shard.

### Per-part validation

Each shard is ten parts of ten records. Every part is checked with:

```bash
python -m trajgen.cli validate <part.jsonl>
python -m trajgen.cli quality  <part.jsonl>
```

`validate` must report 0 errors. `quality` must report 0 unverified execution
claims. A shard is not gated until all ten parts pass.

### Gate and dedup

`trajgen.gate --threshold 0.20` merges the ten parts, validates the full shard,
runs the 8-word shingle dedup, and writes the merged JSONL + manifest. A shard
must have:

- 100 records, 10 easy / 25 medium / 40 hard / 25 expert;
- 0 validation errors, 0 execution claims;
- 0 exact and 0 near duplicates at 0.20.

`scripts/run_trajectory_shard.py` wraps this: it checks plan conformance (exact
ID/category/difficulty against `plan.json`), validates every part, gates, and
updates the production ledger.

The final full-corpus scan used the same official `trajgen.gate._dedup` metric:

- 5,200 records, 5,200 unique IDs;
- 0 pairs at or above 0.20;
- worst remaining pair 0.1944.

## Release check

`scripts/validate_release.py` re-checks the published artifacts:

- v1: 5,800 records, unique IDs and prompts, nine fields, teacher
  `DeepSeek-V4.1-Flash-1017`, `human_approved: false`,
  `verification_status: "unverified"`;
- v2: 5,200 records, unique IDs, 17 fields, `verification.status:
  "not_executed"`, clean `verification.checks`;
- both: parquet row parity and every SHA-256 in `checksums.sha256`.

Current result:

```
v1: PASS (5800 records, teacher DeepSeek-V4.1-Flash-1017)
v2: PASS (5200 records, teacher DeepSeek-V4.1-Flash-1017)
v3: PASS (5000 records, teacher DeepSeek-V4.1-Flash-1017)
v4: PASS (3000 records, teacher DeepSeek-V4.1-Flash-1017)
```

`pytest tests/test_release_validation.py -q` → 1 passed.

## v3 and v4 release gates

Both use the same `trajectory-v1` gate as v2 and were validated from the merged
batch files:

| Check | v3 | v4 |
|---|---:|---:|
| Records | 5,000 | 3,000 |
| Unique IDs / prompts | 5,000 / 5,000 | 3,000 / 3,000 |
| Schema/validation errors | 0 | 0 |
| Exact duplicate prompts | 0 | 0 |
| Near duplicates at 0.20 | 0 | 0 |
| Worst 8-word overlap | 0.1957 | 0.1017 |
| Unverified execution claims | 0 | 0 |
| Bad tool metadata | 0 | 0 |

v3 also received a semantic audit and a 2026-12-12 re-check of the known hard
defects: arithmetic/reconciliation, incident fix-forward branches, ledger
restatements, missing constraints, escape artefacts, assistant `meta` blocks,
and the missing user message in `TRJ-9410`. v3 remains unverified and
not human-approved.

v4 passed the structural, provenance, dedup and fabrication gates but has **not**
received the same line-by-line semantic audit. Its card says so explicitly.

## What is not published

- The private source batches and trajectory shards.
- The per-record audit result files, adjudication queues and denylists used by
  the legacy gate.
- The 546 legacy source records that did not enter the ship set.
- The private per-shard source files for the 52 trajectory shards.

The tools are published so the checks can be inspected and reused. They are not
a one-command reproduction of the private run because the inputs are withheld.
