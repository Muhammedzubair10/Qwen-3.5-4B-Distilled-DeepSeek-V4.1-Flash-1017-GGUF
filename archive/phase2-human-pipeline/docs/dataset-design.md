# Dataset Design — Qwen3.5-4B Distillation (Phase 2)

Status: **design & tooling complete; data collection not started.**
The pilot target is **500–1,000 human-approved teacher examples**; scaling to
5,000–15,000 happens only after the pilot is evaluated (see [Scaling](#scaling)).

---

## 1. Purpose

Build a supervised fine-tuning (SFT) dataset that makes the **student**
(`Qwen/Qwen3.5-4B`) better at **coding, software-engineering problem solving,
debugging, and reasoning**, using **human-supervised** teacher material.

The dataset is a *quality-gated* pipeline, not a scraping pipeline: every
example is human-approved before training, and tooling enforces the contract
deterministically.

## 2. Roles

| Role | System | Responsibility | Hard boundary |
|---|---|---|---|
| **Teacher** | DeepSeek-V4.1-Flash-1017 (via WorkBuddy) | Drafts answers to human-chosen problems | Drafts are never trusted; never auto-collected |
| **Human reviewer** | The project owner | Selects problems, refines/corrects drafts, approves or rejects examples | The only path by which an example becomes `approved` |
| **Engineering agent** | This repository's tooling | Schema, validation, dedup, splits, stats, docs | MUST NOT generate teacher examples, call WorkBuddy/DeepSeek, or fabricate records |
| **Architecture reviewer** | External LLM (methodology/review) | Reviews pipeline design & sample quality signals | Advisory only |

Nothing in `scripts/` contacts a network or a model. The teacher is driven
**only** by the human, inside WorkBuddy.

## 3. Human approval workflow

```
WorkBuddy session (human + DeepSeek-V4.1-Flash-1017)
        │  human copies refined Q/A into dataset/raw/<batch>.jsonl
        ▼
   [raw]  ── human review ──►  approved            (enter dataset/approved/)
     │                              ▲
     ├──► rejected (terminal)       │
     └──► needs_revision ── fix ────┘   (fix in reviewed/, then approve)
```

- `approval_status`: `raw` → `approved | needs_revision | rejected`.
  `needs_revision` examples are fixed by the human and re-reviewed; only then
  `approved`.
- `human_approved` must be `true` **iff** `approval_status == "approved"`.
  The validator enforces both directions.
- **Only `approved` records may enter `dataset/approved/` and the splits.**
- An approved record must also have `verification_status != "unverified"`
  (minimum: the code parses). The validator enforces this.

Directory lifecycle:

| Directory | Meaning |
|---|---|
| `dataset/raw/` | Unreviewed teacher-session captures (`raw`) |
| `dataset/reviewed/` | Human-rejected (`rejected`), fix-in-progress (`needs_revision`) |
| `dataset/approved/` | Human-approved, verification-checked records |
| `dataset/splits/` | Generated `train/validation/test.jsonl` + manifest + test lock |
| `dataset/templates/` | The ingestion JSON **template** (not a data file) |

The exact human-approved ingestion procedure (WorkBuddy → human review →
explicit approval → `scripts/ingest_approved.py`) is specified in
[`docs/teacher-data-workflow.md`](./teacher-data-workflow.md). The
collection methodology — task taxonomy and distributions, verification and
rejection criteria, prompt diversity, contamination policy, the first-100
calibration stage, and scaling — is specified in
[`docs/dataset-collection-protocol.md`](./dataset-collection-protocol.md).
OpenCode does not generate or approve teacher examples.

## 4. Schema (v1.0.0)

Canonical definition: [`dataset/schemas/dataset_schema.json`](../dataset/schemas/dataset_schema.json)
(JSON Schema draft 2020-12; `additionalProperties: false`). All tooling reads
its enums/requirements from this file, so there is one source of truth.

Every record is one JSONL line with exactly these fields:

| Field | Type / enum | Purpose |
|---|---|---|
| `id` | string, `^[A-Za-z0-9][A-Za-z0-9._-]{7,63}$` | Globally unique, stable ID (recommended `<category>-<yyyymmdd>-<seq>`) |
| `schema_version` | `"1.0.0"` | Contract version; validator rejects other values |
| `task_category` | one of 12 categories (below) | Primary category; secondary aspects go in `tags` |
| `difficulty` | `easy \| medium \| hard \| expert` |see §6; pipeline prefers `hard`/`expert` |
| `messages` | array (≥2) | Qwen3.5 chat-template conversation; see rules below |
| `teacher_model` | string | Model that drafted the answer (e.g. `deepseek-v4.1-flash`) |
| `approval_status` | `raw \| rejected \| needs_revision \| approved` | Human-approval state |
| `human_approved` | bool | Must be true iff status is `approved` |
| `verification_status` | `unverified \| syntax_checked \| executed \| human_verified` | How the answer was checked |
| `source` | `{type: workbuddy_session \| manual, ref?: string}` | Provenance |
| `tags` | string[] (unique) | Filtering/stats (e.g. `asyncio`, `sql`, `edge-cases`) |
| `created_at` | ISO 8601 (UTC `Z` recommended) | When the record was finalized |

**Messages rules** (enforced by the validator):

- ≥ 2 messages; roles from `system | user | assistant`.
- First message: `system` or `user`. Last message: `assistant`.
- At most one `system` message, and only in first position.
- No two consecutive messages with the same role.
- Every `content` is a **non-empty plain string** — v1 is text-only SFT;
  multimodal part-arrays are rejected.
- The assistant answer exists **only** inside `messages` — no duplicated
  answer fields elsewhere. Fields are added only with a concrete downstream
  purpose.

Illustrative shape (documentation only — not a data file):

```json
{
  "id": "debug-20260920-0001",
  "schema_version": "1.0.0",
  "task_category": "debugging",
  "difficulty": "hard",
  "messages": [
    {"role": "user", "content": "<problem: failing code, traceback, environment>"},
    {"role": "assistant", "content": "<diagnosis, root cause, corrected code, verification>"}
  ],
  "teacher_model": "deepseek-v4.1-flash",
  "approval_status": "approved",
  "human_approved": true,
  "verification_status": "executed",
  "source": {"type": "workbuddy_session", "ref": "session-2026-09-20"},
  "tags": ["traceback-analysis", "off-by-one"],
  "created_at": "2026-09-20T10:00:00Z"
}
```

## 5. Task categories (12)

| Category | Definition |
|---|---|
| `python-coding` | Implementing Python functionality from requirements |
| `debugging` | Diagnosing failures from symptoms (tracebacks, wrong output, hangs) |
| `code-explanation` | Explaining existing code: behavior, complexity, intent |
| `algorithmic-reasoning` | Deriving/analyzing algorithms: correctness, complexity, invariants |
| `software-engineering` | Realistic engineering scenarios: versioning, deps, packaging, CI, migrations |
| `repo-reasoning` | Navigating/understanding a multi-file codebase, not memorizing one repo |
| `architecture-design` | Trade-off reasoning: layering, data flow, coupling, scalability |
| `testing-qa` | Test design, coverage reasoning, flakiness, QA process |
| `security-reasoning` | Threats, secure coding, vuln analysis, safe defaults |
| `agent-tooling-coding` | Building/using tools & agents: function calling, schemas, orchestration |
| `refactoring` | Restructuring code while preserving behavior |
| `error-diagnosis` | Reading errors/logs/metrics and forming a causal diagnosis |

Distribution is **measured, never forced**: no artificial equalization; the
approved dataset's real distribution (reported by `dataset_stats.py`) drives
further collection priorities.

## 6. Difficulty definitions

- **easy** — single-step, short answer (rare; kept only for calibration)
- **medium** — multi-step reasoning or moderate implementation
- **hard** — multi-step with edge cases, concrete failure modes, or non-obvious bugs
- **expert** — system-level design, deep security analysis, or complex algorithms

Preference order: `hard` ≥ `expert` > `medium` ≫ `easy`.

## 7. Quality requirements

Prefer: difficult, realistic problems; multi-step reasoning; correct and
**executable** code; clear requirements; edge-case awareness; debugging with
concrete failures; architectural trade-offs; security implications where
appropriate; verified solutions; diverse formulations.

Reject: trivial syntax questions; near-duplicate prompts; chit-chat; bravado
or unsupported claims; hallucinated APIs; unverifiable code; rambling answers
without useful reasoning; examples that memorize a specific repository;
**contaminated benchmark/test items** (never include examples derived from
public eval sets such as HumanEval/MBPP/GSM8K or their trivial variants).

## 8. Verification requirements

| Status | Meaning | Who/what |
|---|---|---|
| `unverified` | Only read, nothing checked | — |
| `syntax_checked` | Parses/compiles (e.g. `py_compile`/AST) or equivalent static check | tooling |
| `executed` | Run against concrete inputs; output observed | human (locally) |
| `human_verified` | Human confirmed correctness end-to-end | human |

Policy: **`approved` ⇒ at least `syntax_checked`** (validator-enforced).
For coding answers, `executed` or `human_verified` is strongly preferred.

## 9. Duplicate policy

Three layers (see `scripts/check_duplicates.py`):

1. **Exact** — canonical-JSON hash of the whole record.
2. **Normalized prompt** — NFKC + casefold + whitespace collapse + fence-marker
   stripping (code kept) on user content.
3. **Fuzzy (optional, `--fuzzy`)** — token 5-gram shingle Jaccard ≥ threshold
   (default 0.85). Deterministic and reproducible (sorted iteration, fixed k).

Policy: **report-only.** Nothing is ever deleted automatically; a human
decides keep/drop. Duplicates across `raw`/`reviewed`/`approved` are expected
during promotion — dedup decisions matter inside `approved/` and for splits.

## 10. Split policy

`scripts/split_dataset.py` (run only when an approved dataset exists):

- **Input**: only records with `approval_status == "approved"` (anything else
  is skipped and reported).
- **Determinism**: stable sort by `id` → cluster grouping → seeded shuffle
  (`--seed`, default 1337) → greedy largest-deficit cluster assignment.
  Same seed + same input ⇒ byte-identical splits (manifest stores sha256).
- **Ratios**: default 0.8 / 0.1 / 0.1 (`--train/--validation/--test`).
- **Clustering**: records with the same normalized prompt (and, with
  `--fuzzy`, shingle-similar prompts) are assigned to the **same** split, so
  related items never straddle train/eval.
- **Manifest**: `dataset/splits/split_manifest.json` (seed, ratios, counts, sha256s).
- **Test lock**: `--lock-test` writes `dataset/splits/test.lock` (sha256 of
  `test.jsonl`); afterwards `split_dataset.py` refuses to run unless
  `--unlock-test` is passed deliberately. The validator warns if a locked
  `test.jsonl` no longer matches its lock hash.

## 11. Data leakage policy

- `test` is never used for training; `validation` is never used for training.
- The validator reports, for existing split files:
  - **ERROR** — the same `id` in two splits;
  - **WARNING** — identical normalized prompts in two splits;
  - **WARNING** — near-duplicate prompts across splits (containment ≥ 0.85,
    token 5-gram shingles, deterministic);
  - **WARNING** — `test.lock` hash mismatch.
- Contamination (benchmark-derived items) is a collection-time rule (§7);
  the split tooling additionally ensures a prompt family never leaks across splits.

## 12. Scaling (500–1,000 → 5,000–15,000)

1. **Pilot first**: 500–1,000 approved examples, human-reviewed at high scrutiny.
2. Evaluate the pilot (post-Phase-3): does the tuned model actually improve on
   the targeted behaviors? Measure against a held-out slice that was never trained on.
3. Scale **only the categories that showed benefit**, keeping the
   hard/expert preference and the same approval/verification gates.
4. Introduce light-weight pre-review assists (auto-syntax check → `syntax_checked`,
   auto-dedup reports) but keep the human gate; add stricter near-dup thresholds
   as volume grows.
5. Re-split from scratch (same seed policy) after any dataset change;
   re-lock the test set once it's finalized.

## 13. Commands

```bash
# validate everything (default: raw, reviewed, approved, splits)
python scripts/validate_dataset.py

# validate one file, machine-readable
python scripts/validate_dataset.py dataset/approved/batch1.jsonl --json

# duplicates (add --fuzzy for near-dup scan)
python scripts/check_duplicates.py
python scripts/check_duplicates.py dataset/approved --fuzzy --report dup_report.md

# statistics
python scripts/dataset_stats.py
python scripts/dataset_stats.py dataset/approved --json

# create splits (only when approved data exists!)
python scripts/split_dataset.py --input dataset/approved --fuzzy --lock-test

# tool tests (fixtures are generated in temp dirs, never committed)
python -m unittest discover -s tests
```
