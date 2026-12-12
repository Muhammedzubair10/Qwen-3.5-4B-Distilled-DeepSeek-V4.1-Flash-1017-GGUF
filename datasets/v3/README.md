---
license: cc-by-4.0
language:
- en
task_categories:
- text-generation
pretty_name: Qwen 3.5 4B Distilled — Trajectory v3 Corpus
size_categories:
- 1K<n<10K
tags:
- code
- agentic
- tool-use
- sft
- qwen
- deepseek
- instruction-hierarchy
---

# Qwen 3.5 4B Distilled — Trajectory v3 Corpus

A **5,000-record** multi-turn, tool-using corpus for distilling
**DeepSeek-V4.1-Flash-1017** into **Qwen 3.5 4B**. This is the `trajectory-v1`
schema: typed tools, paired tool calls and results, outcomes, and verification
blocks. It is a separate corpus from v1 (legacy one-shot, 5,800 records), v2
(trajectory, 5,200 records), and v4 (trajectory, 3,000 records).

## Status — read this before training

| Property | Value |
|---|---|
| Records | **5,000** |
| IDs | `TRJ-5201`–`TRJ-10200` |
| Schema | `trajectory-v1` — multi-turn, tool-using |
| Teacher | `DeepSeek-V4.1-Flash-1017` |
| Source | `Tokenrouter` |
| `human_approved` | `false` for every record |
| `verification_status` | `unverified` for every record |
| `verification` | `{"status": "not_executed", "checks": []}` for every record |

This corpus is **format-, provenance-, dedup-, fabrication- and
semantic-audited**, but **not human-approved**. Every tool result is simulated:
`meta.simulated: true`, `meta.trust: "untrusted"`, and an integer `exit_code`.
No tool was actually executed.

The 2026-12-12 semantic re-check closed the known hard defects: arithmetic and
reconciliation (`TRJ-9580`, `TRJ-8702`, `TRJ-9522`), incident fix-forward
branches (`TRJ-6011`, `TRJ-9554`), ledger restatements, missing constraints,
literal escape artefacts, assistant `meta` blocks, and the missing user message
in `TRJ-9410`. Validation reports **0 errors / 5,000 records**; the official
8-word user-prompt scan reports **0 near duplicates at 0.20**, worst **0.1957**
(`TRJ-9003` vs `TRJ-9706`).

## Release scope

This is the complete 5,000-record v3 corpus: 50 shards across 10 waves, IDs
`TRJ-5201`–`TRJ-10200`.

## Files

| File | Contents |
|---|---|
| `train.jsonl` | 5,000 records, full schema, one JSON object per line |
| `train.parquet` | The same records, complex fields JSON-serialized |
| `stats.json` | Counts by category, difficulty, shape, verification |
| `dataset_info.json` | LLaMA-Factory field mapping |
| `checksums.sha256` | SHA-256 for each file above |
| `LICENSE` | CC BY 4.0 for the dataset |

## Record schema

Every record is one JSONL line with the `trajectory-v1` fields:

| Field | Type | Meaning |
|---|---|---|
| `id` | string | `TRJ-5201`–`TRJ-10200` |
| `schema_version` | string | `trajectory-v1` |
| `record_type` | string | `trajectory` |
| `task_category` | string | One of the 12 categories below |
| `difficulty` | string | `easy`, `medium`, `hard`, `expert` |
| `record_shape` | string | `tool_trajectory`, `multi_turn` |
| `source_type` | string | `Tokenrouter` |
| `teacher_model` | string | `DeepSeek-V4.1-Flash-1017` |
| `human_approved` | bool | Always `false` |
| `verification_status` | string | Always `unverified` |
| `verification` | object | `{"status": "not_executed", "checks": []}` |
| `tags` | string[] | 3–6 short tags |
| `environment` | object | `{"image", "workdir", "network", "seed"}` |
| `tools` | object[] | Typed function declarations |
| `constraints` | string[] | Machine-readable task constraints |
| `messages` | object[] | Conversation: system → (developer) → user → (assistant/tool)* → assistant |
| `outcome` | object | `{"status", "termination_reason", "steps", "tool_calls", "final_answer"}` |

In `train.parquet`, `tags`, `environment`, `tools`, `constraints`, `messages`,
`outcome`, and `verification` are JSON strings. Parse them with `json.loads()`.

### `developer` messages

**511 v3 records contain a `developer` message.** The Qwen3.5 chat template
accepts only `system`, `user`, `assistant`, and `tool`. Before applying that
template, merge the `developer` content into the leading `system` message; do
not drop it. The training notebook in the parent repository does this.

## Composition

### By category

| Category | Records |
|---|---:|
| instruction-hierarchy | 600 |
| repo-change-execution | 550 |
| tool-contract-repair | 500 |
| long-horizon-orchestration | 450 |
| code-review-audit | 400 |
| test-synthesis | 400 |
| security-boundary | 400 |
| incident-command | 350 |
| data-integrity | 350 |
| concurrency-reasoning | 350 |
| handoff-escalation | 350 |
| measurement-design | 300 |

### By difficulty

| Difficulty | Records |
|---|---:|
| easy | 500 |
| medium | 1,250 |
| hard | 2,000 |
| expert | 1,250 |

### By shape

| Shape | Records |
|---|---:|
| tool_trajectory | 4,250 |
| multi_turn | 750 |

### By verification

| Status | Records |
|---|---:|
| unverified | 5,000 |

## Usage

### Hugging Face `datasets`

```python
from datasets import load_dataset

ds = load_dataset(
    "Muhammedzubair10/DeepSeek-V4.1-Flash-1017-v3-5000ex",
    split="train",
)
print(ds[0]["task_category"], ds[0]["difficulty"])
print(ds[0]["record_shape"])
```

The parquet is the default config. Complex fields are JSON strings:

```python
import json
record = ds[0]
messages = json.loads(record["messages"])
tools = json.loads(record["tools"])
outcome = json.loads(record["outcome"])
```

### TRL / Unsloth

```python
import json

def parse_record(example):
    return {
        "messages": json.loads(example["messages"]),
        "tools": json.loads(example["tools"]),
        "outcome": json.loads(example["outcome"]),
    }

ds = ds.map(parse_record)
```

Merge `developer` messages into the leading system message before rendering.

## Provenance and integrity

- 50 authoring shards across 10 waves, built with deterministic category and
  difficulty quotas.
- 5,000 unique IDs and 5,000 unique user prompts.
- 0 validation errors; 0 exact duplicate prompts.
- 0 near duplicates at the 0.20 eight-word-shingle threshold; worst 0.1957.
- Every tool result carries `meta.simulated: true`, `meta.trust: "untrusted"`,
  and an integer `exit_code`.
- Every `verification` block is `{"status": "not_executed", "checks": []}`.
- Checksums are in `checksums.sha256`; verify with `sha256sum -c`.

## Limitations

- **Synthetic data.** Teacher answers can be wrong, incomplete, or stylistically
  overconfident. Evaluate before and after fine-tuning.
- **No human approval.** `human_approved` is `false`.
- **No execution verification.** All 5,000 records are unverified; no tool was
  actually executed.
- **Simulated tool results.** Every result is authored, not executed.
- **`developer` role.** Requires a merge into `system` for Qwen3.5 training.
- **English-only.**
- **No safety alignment guarantee.** Security and refusal examples exist, but
  this is not a safety dataset.
- **Upstream terms.** The teacher and student models have their own licenses and
  acceptable-use terms. This dataset does not grant rights to model weights.

## License

The dataset is released under **Creative Commons Attribution 4.0 International
(CC BY 4.0)**. See `LICENSE`. Code in the parent repository is Apache-2.0.
