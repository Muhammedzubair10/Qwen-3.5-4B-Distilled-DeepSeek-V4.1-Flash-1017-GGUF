# Verification workspace

This directory is a **read-only mirror of the verification tooling** used to
build, test, fence, deduplicate and gate the released corpora. It is here so the
method is auditable and reusable, not just described.

The private source batches (`data/sft_batch_*.json`, `data/trajectory_batches/`)
are deliberately **not** published: they contain rejected/superseded records and
probe artifacts. The only data file included is the 12-record trajectory schema
pilot (`authoring/tests/fixtures/pilot01.jsonl`).

## Layout

```
verification/authoring/
├── scripts/
│   ├── build_sft_batch.py        # legacy builder: quotas, schema, exact + shingle dedup, fabrication/URL scans
│   ├── verify_batch29_part.py    # per-part fence verifier: imports part, runs each ```python fence in pytest
│   ├── verify_batch_fences.py    # bulk fence runner over built batches
│   ├── verify_batches.py         # legacy canonical-batch validator (B01–B14 era)
│   ├── check_examples.py         # static/structural checks
│   └── update_ship_manifest.py   # recompute ship-set manifest from JSONL
├── audit/
│   ├── v2/tools/gate_batch.py    # legacy gate: format, provenance, denylist; appends passing records
│   └── tools/
│       ├── novelty.py            # shingle/near-duplicate scan
│       ├── novelty_pairs.py      # pair-level duplicate report
│       ├── novelty_clusters.py   # cluster report
│       ├── mutation_check.py     # mutation-based test sensitivity
│       ├── check_truncation.py   # response truncation audit
│       └── verify_corpus_unchanged.py
├── trajgen/
│   ├── schema.py                 # trajectory-v1 structural validator
│   ├── cli.py                    # validate / quality / stats / plan / smoke
│   ├── gate.py                   # merge + duplicate scan + manifest
│   ├── slots.py                  # per-shard SLOTS.md generator
│   ├── taxonomy.py               # 12 categories, 10 waves × 5 shards
│   └── plan.json                 # 5,000-slot ID/category/difficulty map
└── tests/
    ├── test_trajgen.py           # schema + gate tests, runs on the 12-record fixture
    └── fixtures/pilot01.jsonl
```

## Running the current tests

```bash
cd verification/authoring
python -m unittest tests.test_trajgen -v
```

Expected: 8 tests pass.

From the repository root:

```bash
python scripts/validate_release.py
pytest tests/test_release_validation.py -q
```

Expected: v1 PASS (5,800), v2 PASS (5,000), 1 test passed.

## Trajectory schema check on the fixture

```bash
cd verification/authoring
python -m trajgen.cli validate tests/fixtures/pilot01.jsonl
python -m trajgen.cli quality  tests/fixtures/pilot01.jsonl
```

The pilot validates structurally. Its quality scan reports the known pilot
execution-claim warnings; the pilot is **not** production data. Production shards
were required to report 0 unverified execution claims at the gate.

## Legacy tools

The legacy scripts expect the authoring workspace layout:

- `scripts/build_sft_batch.py` reads `sft_parts/batchNN/partNN.py` and writes
  `data/sft_batch_NN.json`.
- `scripts/verify_batch29_part.py` takes one part file and executes every code
  fence.
- `audit/v2/tools/gate_batch.py` reads `data/sft_batch_NN.json` and the private
  audit result files, then appends passing records to `data/ship_set.jsonl`.

Those private inputs are not shipped, so the scripts document the algorithm
rather than reproducing the 5,800-record run from this repository alone. The
released records and their checksums are in `datasets/`.

## What each stage did

| Stage | Tool | What it checked |
|---|---|---|
| Fencing | `verify_batch29_part.py`, `verify_batch_fences.py` | each response has exactly one self-contained pytest fence; the fence is executed; deterministic/stdlib only |
| Build | `build_sft_batch.py` | 9-field schema, exact category/difficulty quotas, length bands, fabrication claims, non-placeholder URLs, JSON round-trip |
| Dedup | `build_sft_batch.py`, `trajgen.gate._dedup`, `audit/tools/novelty*.py` | exact prompt duplicates and 8-word shingle overlap; v2 gate at 0.20 |
| Gate | `audit/v2/tools/gate_batch.py`, `trajgen.gate` | format, provenance, denylist; trajectory schema/quality/plan conformance |
| Manifest | `update_ship_manifest.py`, `trajgen.gate` | counts, per-batch totals, execution sample, merged SHA-256 |
| Release check | `scripts/validate_release.py` | released counts, unique IDs, teacher name, verification fields, checksums, parquet parity |

See [`../docs/VERIFICATION.md`](../docs/VERIFICATION.md) for the full narrative.
