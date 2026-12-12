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

A **5,000-record**, multi-turn, tool-using corpus for distilling
**DeepSeek-V4.1-Flash-1017** into **Qwen 3.5 4B**. It is part of a four-stage
curriculum: v1 → v2 → v3 → v4.

## Composition at a glance

| Metric | Value |
|---|---:|
| Records | **5,000** |
| Unique user prompts | **5,000** |
| Total visible characters | **28,504,061** |
| Average characters per record | **5,701** |
| Shortest record | **1,422 chars** |
| Longest record | **29,252 chars** |
| Qwen3.5 training tokens | **11,371,429** |
| Average tokens per record | **2,274** |
| p90 tokens per record | **3,505** |
| Shortest / longest token record | **708 / 13,677** |
| Categories | **12** |
| Record shapes | **2** |

Character counts cover visible conversation text: every message `content` plus
the JSON of tool-call arguments. They exclude record metadata and JSON
punctuation outside the messages. Token counts use the Qwen3.5 tokenizer and the
Qwen3.5 chat template, with `developer` content merged into `system`.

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

## Why this corpus is different

This is not a raw API dump. Each record was authored through a structured
pipeline and had to survive multiple rejection gates:

1. **Slot plan first.** Every record was assigned an ID, category, difficulty,
   shard, shape and behavior target before authoring.
2. **Agent authoring, not one-shot API generation.** WorkBuddy, ZCode,
   KimiCode and Hermes wrote and repaired the records across separate shards.
3. **Strict schema fence.** Every record must satisfy the 17-field
   `trajectory-v1` contract: typed tools, paired tool calls/results, role order,
   outcome counts, and a final answer that matches `outcome.final_answer`.
4. **Quality and fabrication scan.** Records claiming execution in an
   unexecuted corpus are rejected.
5. **Shard gate and dedup.** Every 100-record shard must have the required
   category/difficulty quotas, 0 validation errors and 0 near duplicates at the
   0.20 eight-word-shingle threshold.
6. **Semantic audit and repair.** v3 received an additional line-by-line audit
   for arithmetic, reconciliation, incident branching, ledger state, instruction
   hierarchy and consistency. Defects were repaired, re-gated and re-checked.
7. **Only survivors are released.** Rejected, duplicated or superseded records
   never enter this dataset.

The result is a deliberately composed agentic curriculum, not a bulk generation
run. Every tool result is simulated and flagged: `meta.simulated: true`,
`meta.trust: "untrusted"`, and an integer `exit_code`.

## AI agents and generation cost

The project used four coding-agent tools:

| Agent | Role |
|---|---|
| **WorkBuddy** | authoring workspace, orchestration and batch generation |
| **ZCode** | trajectory authoring, validation, repair and release engineering |
| **KimiCode** | assigned shard generation and repairs |
| **Hermes** | assigned shard generation and repairs |

Total Tokenrouter usage reported for the project:

| Usage block | Total tokens | Input tokens | Output tokens |
|---|---:|---:|---:|
| 1 | 872,693,119 | 865,286,135 | 7,406,984 |
| 2 | 913,396,631 | 909,156,332 | 4,240,299 |
| 3 | 2,414,157,596 | 2,393,753,743 | 20,403,853 |
| 4 | 5,823,312,764 | 5,738,942,767 | 84,369,997 |
| 5 | 1,360,490,370 | 1,326,200,297 | 34,290,073 |
| **Total** | **11,384,050,480** | **11,233,339,274** | **150,711,206** |

That is **11.38B total tokens**, **11.23B input** and **150.7M output**
(98.68% input, 1.32% output). This is the full project usage across authoring,
repairs and audits; it is not v3's share alone.

## Recommended training order

**Train in this order: v1 → v2 → v3 → v4.**

Do **not** train v3 in isolation. The corpora are one interconnected curriculum:

- **v1** establishes one-shot coding, reasoning, diagnosis and instruction
  following.
- **v2** introduces multi-turn tool trajectories, tool-call/result pairing and
  terminal, debugging and SQL workflows.
- **v3** adds instruction hierarchy, repo-change execution, long-horizon
  orchestration, incident command, security boundaries and data integrity.
- **v4** adds clarification boundaries, requirement changes, self-verification,
  delegation, environment recovery and context/memory management.

A model trained only on v3 misses the foundations and basic tool patterns that
v3 assumes. Evaluate after each stage and keep the stage adapters separate.

## Status — read this before training

| Property | Value |
|---|---|
| Records | **5,000** |
| IDs | `TRJ-5201`–`TRJ-10200` |
| Schema | `trajectory-v1` |
| Teacher | `DeepSeek-V4.1-Flash-1017` |
| Source | `Tokenrouter` |
| `human_approved` | `false` for every record |
| `verification_status` | `unverified` for every record |
| `verification` | `{"status": "not_executed", "checks": []}` for every record |

This corpus is format-, provenance-, dedup-, fabrication- and semantic-audited,
but **not human-approved**. No tool was actually executed; every tool result is
an authored simulation.

The 2026-12-12 semantic re-check closed the known hard defects: arithmetic and
reconciliation (`TRJ-9580`, `TRJ-8702`, `TRJ-9522`), incident fix-forward
branches (`TRJ-6011`, `TRJ-9554`), ledger restatements, missing constraints,
literal escape artifacts, assistant `meta` blocks, and the missing user message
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
| `task_category` | string | One of the 12 categories above |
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
| `messages` | object[] | system → (developer) → user → (assistant/tool)* → assistant |
| `outcome` | object | `{"status", "termination_reason", "steps", "tool_calls", "final_answer"}` |

In `train.parquet`, `tags`, `environment`, `tools`, `constraints`, `messages`,
`outcome`, and `verification` are JSON strings. Parse them with `json.loads()`.

### `developer` messages

**511 v3 records contain a `developer` message.** The Qwen3.5 chat template
accepts only `system`, `user`, `assistant`, and `tool`. Before applying that
template, merge the `developer` content into the leading `system` message; do
not drop it. The training notebook in the parent repository does this.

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
