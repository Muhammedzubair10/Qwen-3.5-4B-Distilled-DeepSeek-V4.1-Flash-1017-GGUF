# Teacher Data Workflow — Human-Approved Ingestion (Phase 3)

Status: **workflow tooling complete; no teacher data collected yet.**

> **OpenCode does not generate or approve teacher examples.**
> OpenCode (the engineering agent and this repository's tooling) builds and
> validates the pipeline only. It never calls DeepSeek, never calls WorkBuddy,
> never generates synthetic examples, never executes teacher code, and never
> marks a record approved. Every approval is a human decision recorded in the
> input file.

---

## 1. Roles

| Role | What they do | What they must NOT do |
|---|---|---|
| **DeepSeek-V4.1-Flash-1017** (teacher) | Drafts answers inside WorkBuddy sessions | Nothing autonomous — it only ever responds to the human |
| **WorkBuddy** | Interface where the human converses with the teacher | — |
| **Human (project owner)** | Chooses problems, refines teacher drafts, decides correctness, records verification, explicitly approves, prepares the ingestion JSON | Cannot bypass the approval gate (no CLI flag exists for that) |
| **OpenCode / repo tooling** | Validates input, converts to canonical schema, enforces duplicates, writes `dataset/approved/<id>.jsonl` | Generate answers, judge correctness with an LLM, auto-approve, rewrite content, make network calls, execute teacher code |

**"Teacher-generated" does NOT mean "automatically trusted."** DeepSeek drafts
are raw material. A record becomes training data only after the human has
reviewed it, recorded a verification status, and explicitly set the approval.

## 2. End-to-end workflow

```
WorkBuddy / DeepSeek-V4.1-Flash-1017
        ↓
Human interaction and refinement (human drives; teacher drafts)
        ↓
Final teacher response (human has polished/accepted it)
        ↓
Human reviews the response (correctness, edge cases, no hallucinated APIs)
        ↓
Human explicitly approves  (mental record — will be encoded in the JSON)
        ↓
Human prepares ingestion JSON from the TEMPLATE (verbatim content)
        ↓
Ingestion: python scripts/ingest_approved.py <file.json>
        ↓
   (tool: structure check → approval gate → enum checks →
    canonical schema validation → duplicate safety)
        ↓
Verification status recorded by the human (syntax_checked / executed / human_verified)
        ↓
dataset/approved/<id>.jsonl   (enters the Phase 2 pipeline)
        ↓
python scripts/validate_dataset.py && python scripts/dataset_stats.py
```

Rejection at any gate stops the flow with a clear reason. **Nothing is ever
written on rejection**, and nothing is deleted automatically.

## 3. Ingestion format

One JSON file per example, based on the template
[`dataset/templates/ingest_template.json`](../dataset/templates/ingest_template.json)
(**the template is NOT a training example** — it contains only `REPLACE_ME`
placeholders and is rejected if submitted unchanged: approval gate `false`
+ unknown field `_READ_ME` + placeholder/length checks).

| Field | Required | Notes |
|---|---|---|
| `user_prompt` | ✔ | Exact user text, copied verbatim |
| `assistant_response` | ✔ | Final teacher response, copied **verbatim** (no fixing/summarizing) |
| `system_instruction` | — | Optional system message (first message) |
| `teacher_model` | ✔ | e.g. `deepseek-v4.1-flash` — preserved as provenance |
| `source_type` | ✔ | `workbuddy_session` (normal case) or `manual` |
| `source_ref` | — | Optional provenance pointer (session/date/note). Never put credentials here |
| `task_category` | ✔ | One of the 12 Phase 2 categories |
| `difficulty` | ✔ | `easy` \| `medium` \| `hard` \| `expert` |
| `tags` | — | List of short lowercase tags (default `[]`) |
| `human_approved` | ✔ | Must be the JSON boolean `true`. Anything else → **rejected** |
| `verification_status` | ✔ | `syntax_checked` \| `executed` \| `human_verified` (approved + `unverified` is rejected) |
| `id` | — | Optional; auto-generated `prefix-yyyymmdd-hash8` if omitted |
| `created_at` | — | Optional ISO 8601 (defaults to ingestion time, UTC) |

Unknown fields are rejected. Content is stored **byte-for-byte verbatim**.

## 4. Approval gate (hard-coded)

The gate is inside `scripts/ingest_approved.py`; there is **no** bypass flag
(`--force-approve` does not exist, and a behavioral test asserts argparse
rejects it):

- `human_approved: true` → proceeds (must be JSON boolean `true`)
- `human_approved: false` / missing / `"true"` string → **REJECTED**
- Result in canonical record: `approval_status: "approved"`,
  `human_approved: true` — consistent with the Phase 2 schema, and only
  `approved` records may ever live in `dataset/approved/`.

## 5. Verification (human-controlled)

The tool never judges correctness and **never executes teacher code**.
The human decides what they actually verified and sets:

- `syntax_checked` — e.g. ran `python -m py_compile` locally on the answer's code
- `executed` — ran the code against concrete inputs and observed the output
- `human_verified` — human reviewed correctness end-to-end
- (`unverified` — never valid for an approved record; the tool rejects it)

## 6. Provenance

The canonical record preserves exactly what the human supplied:

- `source.type = "workbuddy_session"` (+ optional `source.ref`) — marks WorkBuddy origin
- `teacher_model` — the teacher that drafted the answer
- `created_at` — human-supplied, or UTC ingestion time (never fabricated)

## 7. Duplicate handling

Before anything is written, the tool scans `dataset/raw`, `dataset/reviewed`,
`dataset/approved`, `dataset/splits/*` and the target directory:

| Case | Behavior |
|---|---|
| Same `id` exists | **REJECT** (nothing written) |
| Identical record (canonical hash) exists | **REJECT** (nothing written) |
| Same normalized prompt exists (near-duplicate) | **WARNING** on stderr; record is ingested and stays in the normal review/validation workflow (`check_duplicates.py` reports it; nothing is auto-deleted) |

## 8. Commands

```bash
# 1) copy the template and fill it in (human step)
cp dataset/templates/ingest_template.json /tmp/my-example.json
#    ... edit /tmp/my-example.json ...

# 2) preview without writing anything
python scripts/ingest_approved.py /tmp/my-example.json --dry-run

# 3) ingest into dataset/approved/ (writes <id>.jsonl)
python scripts/ingest_approved.py /tmp/my-example.json

# 4) inspect the result
cat dataset/approved/<id>.jsonl

# 5) validate + stats (canonical Phase 2 tooling)
python scripts/validate_dataset.py
python scripts/dataset_stats.py
python scripts/check_duplicates.py
```

Exit codes: `0` = ingested (or dry-run OK) · `1` = rejected (reason printed) ·
`2` = usage/parse error.

## 9. Security notes

- No network access anywhere in the tooling (stdlib only; asserted by tests).
- Teacher content is treated as untrusted input: stored verbatim, never
  executed, never interpreted.
- The tooling never logs or stores credentials; don't put tokens/cookies in
  `source_ref` or tags.
- Colab/Git credentials, cookies and runtime outputs must never be committed.
