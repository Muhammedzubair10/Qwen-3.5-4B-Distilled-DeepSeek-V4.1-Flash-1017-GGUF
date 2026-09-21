# Dataset

Human-supervised SFT dataset for the Qwen3.5-4B distillation project.

| Directory | Contents |
|---|---|
| `raw/` | Unreviewed teacher-session captures — `approval_status: raw` |
| `reviewed/` | Human-reviewed but not usable yet — `rejected` / `needs_revision` |
| `approved/` | Human-approved + verified records — the only training input |
| `splits/` | Generated `train/validation/test.jsonl`, `split_manifest.json`, `test.lock` |
| `schemas/` | `dataset_schema.json` — the versioned record contract (source of truth) |

**Rules**

- Only `approved` records may enter `splits/`. The validator enforces
  approval/verification consistency, schema enums, message structure, duplicate
  IDs, and train/eval leakage.
- No record is created or deleted automatically. Duplicates are reported for
  human review.
- Full contract, category/difficulty definitions, quality bar, duplicate and
  split policy: see [`docs/dataset-design.md`](../docs/dataset-design.md).

**Quick start**

```bash
# ingest ONE human-approved WorkBuddy example (see dataset/templates/ingest_template.json)
python scripts/ingest_approved.py <input.json> [--dry-run]

python scripts/validate_dataset.py     # validate raw + reviewed + approved + splits
python scripts/dataset_stats.py        # statistics (no model/GPU needed)
python scripts/check_duplicates.py     # report-only duplicate scan
```

Workflow & rules: [`docs/teacher-data-workflow.md`](../docs/teacher-data-workflow.md).
