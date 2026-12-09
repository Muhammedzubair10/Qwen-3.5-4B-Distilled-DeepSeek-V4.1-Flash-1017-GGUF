# Dataset Collection Protocol (Phase 4)

Status: **protocol documented; collection not started.**
This document defines the reproducible methodology the human follows to
collect, verify, and approve DeepSeek-V4.1-Flash-1017 teacher demonstrations for
fine-tuning Qwen3.5-4B. It builds on the Phase 2 schema
(`dataset/schemas/dataset_schema.json`), the Phase 3 ingestion workflow
(`docs/teacher-data-workflow.md`, `scripts/ingest_approved.py`), and the
validation tooling (`scripts/validate_dataset.py`, `scripts/check_duplicates.py`,
`scripts/dataset_stats.py`). It introduces **no new schema fields and no new
tooling requirements**.

> **Ground-truth rule:** teacher output is **not** automatically ground truth.
> DeepSeek-V4.1-Flash-1017 drafts are raw material. The dataset consists of
> **human-reviewed teacher demonstrations**: a record exists only after a human
> has reviewed, verified where practical, and explicitly approved it. OpenCode
> (engineering agent) does not generate, judge, or approve teacher examples.

---

## 1. Purpose

Produce a human-approved SFT dataset (pilot **500–1,000** examples, long-term
**~5,000–15,000**) that measurably improves Qwen3.5-4B on coding,
software-engineering problem solving, debugging, and reasoning — with a
reproducible, auditable collection process that can scale without degrading
quality.

## 2. Role separation

| Role | Responsibility | Hard boundary |
|---|---|---|
| **Human + WorkBuddy** (with DeepSeek-V4.1-Flash-1017) | Creates/selects tasks, drives the teacher, challenges weak answers, verifies, approves/rejects, ingests via the Phase 3 tool | Only the human approves; only human-supplied tasks go to the teacher |
| **DeepSeek-V4.1-Flash-1017** | Drafts answers when prompted by the human in WorkBuddy | Drafts are never auto-trusted, auto-collected, or auto-approved |
| **OpenCode (engineering agent)** | Schema, tooling, validation, stats, docs, release | Must NOT generate teacher examples, must NOT access WorkBuddy, must NOT automate DeepSeek, must NOT create fake records |

## 3. Dataset targets

| Stage | Size | Gate |
|---|---|---|
| Calibration set | **first 100** approved | per-category plan (§13); reviewed before scaling |
| Pilot | **500–1,000** approved | full protocol adherence; post-pilot evaluation |
| Production | **~5,000–15,000** approved | scale only categories that proved useful (§14) |

Quality always dominates quantity: a smaller, verified, diverse approved set is
worth more than a larger noisy one. Every target below is a **collection
target, not a rigid requirement** — the final distribution follows the actual
approved dataset (reported by `scripts/dataset_stats.py`).

## 4. Task taxonomy

The canonical recording unit is the Phase 2 schema `task_category` enum.
Mapping from the collection taxonomy to the schema:

| # | Collection bucket | Canonical `task_category` | Notes |
|---|---|---|---|
| 1 | Python coding | `python-coding` | |
| 2 | Debugging / bug fixing | `debugging` | use `error-diagnosis` when the task centers on diagnosing errors from symptoms/logs/metrics |
| 3 | Algorithmic reasoning | `algorithmic-reasoning` | |
| 4 | Code explanation | `code-explanation` | |
| 5 | Refactoring / code quality | `refactoring` | |
| 6 | Software engineering | `software-engineering` | |
| 7 | Architecture / system design | `architecture-design` | |
| 8 | Testing / QA | `testing-qa` | |
| 9 | Security reasoning | `security-reasoning` | |
| 10 | Repository / codebase reasoning | `repo-reasoning` | |
| 11 | Agent / tool-use reasoning | `agent-tooling-coding` | |
| 12 | Complex mixed tasks | **dominant skill's category** + tag `complex-mixed` | see §4.1 |

### 4.1 Recording "Complex mixed tasks"

The schema (v1.0.0) has no `complex-mixed` enum value, and Phase 4 is a
documentation phase: no schema change is made. A genuinely multi-part task
(design + implement + test + diagnose) is recorded under the **dominant
skill's** `task_category` with the tag **`complex-mixed`** added. Counting:
`python scripts/dataset_stats.py --json` reports categories; the
`complex-mixed` bucket is counted from the tag (e.g. a one-line JSON filter).
If the pilot shows substantial complex-mixed volume, promoting it to a
first-class enum value is a deliberate, versioned schema change (v1.1.0) —
proposed separately, never done ad hoc.

## 5. Difficulty distribution

Schema `difficulty` enum: `easy | medium | hard | expert`
(definitions in `docs/dataset-design.md` §6).

| Difficulty | Collection target |
|---|---|
| easy | ~10% |
| medium | ~30% |
| hard | ~40% |
| expert | ~20% |

Preference order: `hard` ≥ `expert` > `medium` ≫ `easy`. `easy` exists mainly
for calibration of format/length; do not pad with it.

| Stage-level guidance | easy | medium | hard | expert |
|---|---|---|---|---|
| First 100 | 10 | 30 | 40 | 20 |
| Pilot (500–1,000) | ~10% | ~30% | ~40% | ~20% |

## 6. Human-teacher workflow

The canonical, tool-supported workflow (tooling details:
`docs/teacher-data-workflow.md`):

1. **Human creates/selects a technical task** — a realistic problem matching
   the target category and difficulty, with clear requirements and (where
   relevant) concrete inputs/context.
2. **Human gives the task to DeepSeek-V4.1-Flash-1017 in WorkBuddy.**
3. **Human reviews the response** — correctness, completeness, reasoning
   quality, hallucinated APIs, edge cases.
4. **If necessary, the human challenges** errors, omissions, ambiguities, or
   weak reasoning (multi-turn refinement inside WorkBuddy).
5. **DeepSeek produces a revised response.**
6. **Human verifies the final response** (see §7 verification policy).
7. **Human approves or rejects it** — this decision is the human's alone.
8. **Only approved examples proceed.** Rejected material is discarded (or
   logged privately by the human); it never enters the dataset directories.
9. **Phase 3 ingestion** — the human fills the template
   (`dataset/templates/ingest_template.json`) and runs
   `python scripts/ingest_approved.py <file.json>`; the record lands in
   `dataset/approved/<id>.jsonl` and passes canonical validation.

Keep the original WorkBuddy session reference in `source_ref` so any example
can be traced back to its conversation.

## 7. Verification policy

Record the honest outcome in `verification_status`
(`unverified` is never valid for an approved record). Minimum bar:
`syntax_checked` for anything containing code; prefer `executed`.

**Code** (`python-coding`, `refactoring`, parts of others):
- syntax correctness (e.g. `python -m py_compile` locally) → at least
  `syntax_checked`
- execution when practical: run the code on the stated inputs → `executed`
- expected-output verification: assert actual vs. expected behavior,
  including at least the mentioned edge cases

**Algorithms** (`algorithmic-reasoning`):
- correctness argument (invariants / counterexample-free reasoning)
- complexity claim (time/space) sanity-checked by hand or measurement
- edge cases enumerated and actually handled (empty, single, duplicates,
  extremes)

**Debugging** (`debugging`, `error-diagnosis`):
- root cause identified and consistent with the reported symptoms
- correctness of the proposed fix (ideally executed → `executed`)
- regression implications: does the fix break anything else? is it the
  minimal correct change?

**Architecture** (`architecture-design`, parts of `software-engineering`):
- requirements restated and addressed
- explicit trade-offs (alternatives considered, why this one)
- failure modes identified
- security and scalability considerations present where relevant

**Security** (`security-reasoning`):
- no speculative claims; verify technical claims where practical
- do not train unsupported vulnerability claims (reproduce or cite concretely)
- no dangerous operational guidance presented as instruction without context;
  defensive framing preferred

If verification is impossible for a given example, do not approve it unless
the human is confident enough to set `human_verified` honestly; otherwise
reject.

## 8. Approval policy

- Approval is a **human decision recorded in the ingestion JSON**
  (`human_approved: true`) — never a tool decision.
- The Phase 3 approval gate rejects anything else; no bypass flag exists.
- Approved ⇒ `verification_status != "unverified"` (validator-enforced).
- The tooling copies teacher content **verbatim**; if the human wants an
  edited answer, they edit it in WorkBuddy or in the ingestion JSON *before*
  ingesting — the tool never rewrites content.

## 9. Rejection criteria

Reject (do not ingest) an example when any of the following holds:

1. **Incorrect final answer** — the conclusion, fix, or output is wrong.
2. **Non-working code without acceptable correction** — code that fails and
   whose failure the human could not (or did not) correct during review.
3. **Hallucinated APIs or documentation** — invented functions, parameters,
   libraries, or docs.
4. **Fabricated facts** — made-up versions, benchmarks, quotes, or behaviors.
5. **Unsupported technical claims** — performance/security claims that cannot
   be reproduced or reasoned through concretely.
6. **Excessive irrelevant content** — padding that dilutes the training signal.
7. **Ambiguous task producing unreliable supervision** — the answer is one of
   several defensible interpretations and the human cannot select the intended
   one; (prefer re-writing the task and re-running, rather than approving).
8. **Boilerplate / low training signal** — trivial Q&A, generic filler.
9. **Duplicate or near-duplicate task** — see §11.
10. **Benchmark/test-set contamination** — derived from public eval sets
    (HumanEval, MBPP, GSM8K, etc.) or their trivial rewordings.
11. **Copied solutions without permitted provenance** — material lifted from
    third parties where the license/permission for use as training data is not
    established; record provenance (`source_ref`) where applicable.
12. **Unsafe or misleading security guidance** — wrong threat models,
    exploitative instructions without defensive context.
13. **Repeated teacher failure to produce a reliable answer** — after honest
    refinement attempts, retire the task instead of forcing a bad example.

Rejection is silent by design: rejected drafts are simply not ingested (the
human may keep private notes); only approved records enter the pipeline.

## 10. Prompt diversity

The prompt set must span multiple **task formulations**, not just topics.
Across every ~50 examples, ensure coverage of:

- direct implementation ("write X that does Y")
- debugging ("this code fails with Z — find and fix")
- constraint-based tasks ("implement X under constraints A, B")
- comparative reasoning ("A vs B for use case C — justify")
- architecture / design ("design a system for X; discuss trade-offs")
- code review ("review this diff / find issues in this code")
- optimization ("this is slow — make it faster; measure")
- algorithmic reasoning ("prove/derive; analyze complexity; handle edge cases")
- testing ("write tests for X; what's missing in this suite?")
- security analysis ("identify and fix the vulnerability in X")
- repository reasoning ("given this structure, where/how should X change?")
- multi-step analysis → design → implementation → testing chains

Additional diversity levers: vary problem framing (snippet-first vs.
requirements-first vs. failure-first), vary language/register, vary solution
shapes (function vs. module vs. diff), include Chinese/English mixed contexts
only if the human intends the model to operate there (keep `messages`
consistent with the intended deployment).

## 11. Duplicate policy

Enforced by existing tooling; behavior at ingestion (`scripts/ingest_approved.py`):

- **Exact duplicate** (same canonical record or same `id`) → **rejected by the
  tool**; nothing is written or overwritten.
- **Near-duplicate prompt** (same normalized prompt) → tool warns; the example
  still enters the review workflow — the human decides whether the variation is
  meaningfully different (different angle/constraints) or should be dropped.
- **Same underlying task repeated excessively** → diversify: change the
  framing/constraints, or reject the redundant one during review.
  `python scripts/check_duplicates.py --fuzzy` reports near-duplicate groups
  (report-only; nothing is ever deleted automatically).

Rule of thumb: two examples whose *user prompts* a reviewer cannot
distinguish at a glance are duplicates.

## 12. Contamination policy

- **No benchmark items**: do not collect, reword, or adapt tasks from public
  benchmarks/evals (HumanEval, MBPP, GSM8K, SWE-bench, etc.) or their
  trivial variants. If a task is recognized as benchmark-derived, reject it.
- **No copied benchmark answers** or leaderboard solutions.
- **Provenance**: record where each task came from in `source_ref`
  (session reference; original-work notes where applicable). Do not ingest
  material whose use as training data isn't permitted.
- The Phase 2 validator additionally flags cross-split near-duplicates
  (containment ≥ 0.85) so any accidental leakage is caught before training.

## 13. First-100 calibration procedure

The first **100 approved examples** are a calibration set collected with the
following plan (same schema, same gates):

| # | Bucket | Canonical category | Count |
|---|---|---|---|
| 1 | Python coding | `python-coding` | 15 |
| 2 | Debugging | `debugging` (+ `error-diagnosis` where apt) | 12 |
| 3 | Algorithmic reasoning | `algorithmic-reasoning` | 10 |
| 4 | Code explanation | `code-explanation` | 8 |
| 5 | Refactoring | `refactoring` | 8 |
| 6 | Software engineering | `software-engineering` | 10 |
| 7 | Architecture | `architecture-design` | 8 |
| 8 | Testing / QA | `testing-qa` | 8 |
| 9 | Security | `security-reasoning` | 7 |
| 10 | Repository reasoning | `repo-reasoning` | 5 |
| 11 | Agent / tool reasoning | `agent-tooling-coding` | 4 |
| 12 | Complex mixed | dominant + tag `complex-mixed` | 5 |

Difficulty across the 100: 10 easy / 30 medium / 40 hard / 20 expert.

After the 100th approval, the human reviews the calibration report before
continuing:

| Metric | Source |
|---|---|
| correctness rate (approved on first review) | human log |
| correction/revision rate (how often WorkBuddy refinement was needed) | human log |
| category distribution vs. plan | `scripts/dataset_stats.py` (+ tag count for `complex-mixed`) |
| difficulty distribution vs. plan | `scripts/dataset_stats.py` |
| duplication rate | `scripts/check_duplicates.py` (+ `--fuzzy`) |
| execution/verification rate | `scripts/dataset_stats.py --json` → `by_verification_status` |
| average token length | `scripts/dataset_stats.py` (`approx_tokens_per_record`) |
| hallucination rate | human log (rejected/repaired drafts) |
| weak categories (where the teacher needed most help) | human log |
| benchmark contamination risk | human log + §12 checks |

Decision: continue to the pilot (adjusting category/difficulty mix per §5
targets), tighten verification, or re-plan. Document the calibration verdict
in a commit message or note.

## 14. Scaling (100 → 500 → 1,000 → 5,000+)

1. **100 (calibration)** → run §13 review; fix the process, not just the data.
2. **500 (pilot)** → same gates; weekly self-check with
   `validate_dataset.py` + `dataset_stats.py` + `check_duplicates.py`.
3. **1,000** → post-pilot evaluation: verify the data actually yields the
   intended training signal before scaling further (Phase 5+ decides the
   evaluation method).
4. **5,000–15,000** → scale the categories that demonstrated value; relax
   nothing else — the approval gate, verification bar, dedup, and
   contamination rules are identical at every scale. Consider batching
   ingestion (`raw/` → reviewed → approved) and re-running the split with the
   same seeded procedure; lock the test set only when the dataset is declared
   final for a training run.

## 15. Quality-control checklist (per example)

Before ingesting, confirm every line:

- [ ] Task is realistic, clearly specified, and matches a target category/difficulty
- [ ] Teacher response reviewed in full; errors challenged and fixed (§6.4–6.5)
- [ ] Final answer is **correct** — I would accept this from a competent engineer
- [ ] Code: syntax-checked locally; executed where practical; expected outputs match
- [ ] Algorithms: correctness, complexity, and edge cases actually hold
- [ ] Debugging: root cause is right; fix is correct; regressions considered
- [ ] Architecture: requirements, trade-offs, failure modes, security/scalability covered
- [ ] Security: claims verified; no speculative or unsafe guidance
- [ ] No hallucinated APIs / fabricated facts / unsupported claims
- [ ] No boilerplate padding; reasoning is useful, not rambling
- [ ] Not a duplicate/near-duplicate of an existing example (`check_duplicates.py`)
- [ ] No benchmark contamination; provenance recorded (`source_ref`)
- [ ] I explicitly approve → `human_approved: true` in the ingestion JSON
- [ ] Honest `verification_status` recorded (never `unverified` for approved)
- [ ] Ingestion succeeded → `python scripts/validate_dataset.py` is green
