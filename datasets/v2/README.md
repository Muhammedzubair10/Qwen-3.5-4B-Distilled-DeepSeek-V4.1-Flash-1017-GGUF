---
license: cc-by-4.0
language:
- en
task_categories:
- text-generation
pretty_name: Qwen 3.5 4B Distilled — Trajectory v1 Corpus v2
size_categories:
- 1K<n<10K
tags:
- code
- agentic
- tool-use
- sft
- qwen
- deepseek
---

# Qwen 3.5 4B Distilled — Trajectory v1 Corpus v2

A **5,200-record**, multi-turn, tool-using corpus for distilling
**DeepSeek-V4.1-Flash-1017** into **Qwen 3.5 4B**. It is the second stage of a
four-stage curriculum: v1 → v2 → v3 → v4.

## Composition at a glance

| Metric | Value |
|---|---:|
| Records | **5,200** |
| Unique user prompts | **5,200** |
| Total visible characters | **18,661,630** |
| Average characters per record | **3,589** |
| Shortest record | **461 chars** |
| Longest record | **10,740 chars** |
| Qwen3.5 training tokens | **7,216,478** |
| Average tokens per record | **1,388** |
| p90 tokens per record | **2,186** |
| Longest token record | **4,173** |
| Categories | **12** |
| Record shapes | **3** |

Character counts cover visible conversation text: every message `content` plus
the JSON of tool-call arguments. Metadata and JSON punctuation outside the
messages are excluded. Token counts use the Qwen3.5 tokenizer and chat template.

### By category

| Category | Records |
|---|---:|
| terminal-environment | 728 |
| instruction-following | 728 |
| metacognitive-control | 676 |
| agentic-planning-tool | 624 |
| codebase-scale | 520 |
| evidence-based-debugging | 468 |
| quantitative-reasoning | 312 |
| specification-ambiguity | 312 |
| data-analysis-sql | 312 |
| calibration-abstention | 260 |
| incident-reliability | 156 |
| security-judgment | 104 |

### By difficulty

| Difficulty | Records |
|---|---:|
| easy | 520 |
| medium | 1,300 |
| hard | 2,080 |
| expert | 1,300 |

### By shape

| Shape | Records |
|---|---:|
| tool_trajectory | 3,484 |
| single_turn | 1,300 |
| multi_turn | 416 |

## Why this corpus is different

This is not a raw API dump. Each record was authored through a structured
trajectory pipeline and had to survive multiple rejection gates:

1. **Slot plan first.** Every record was assigned an ID, category, difficulty,
   shard and shape before authoring.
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
6. **Only survivors are released.** Rejected, duplicated or superseded records
   never enter this dataset.

The result is a deliberately composed tool-use curriculum, not a bulk generation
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
(98.68% input, 1.32% output). This is full-project usage across authoring,
repairs and audits; it is not v2's share alone.

## Recommended training order

**Train in this order: v1 → v2 → v3 → v4.**

These corpora are one interconnected curriculum, not four unrelated datasets.
v1 establishes one-shot coding, reasoning, diagnosis and instruction following;
v2 adds multi-turn tool trajectories; v3 adds instruction hierarchy and
long-horizon agentic behavior; v4 adds clarification, requirement changes and
delegation.

**Do not train v3 or v4 without v1/v2.** If compute is limited, train v1+v2
before adding v3; never start at v3. Evaluate after each stage and keep the stage
adapters separate.

## Status — read this before training

| Property | Value |
|---|---|
| Records | **5,200** |
| IDs | `TRJ-0001`–`TRJ-5200` |
| Schema | `trajectory-v1` — multi-turn, tool-using |
| Teacher | `DeepSeek-V4.1-Flash-1017` |
| Source | `Tokenrouter` |
| `human_approved` | `false` for every record |
| `verification_status` | `unverified` for every record |
| `verification` | `{"status": "not_executed", "checks": []}` for every record |

This corpus was format-, provenance-, dedup- and fabrication-gated, not
human-approved. Every record is unverified and `not_executed`; no tool was
actually executed. Every tool result carries `meta.simulated: true`. Treat the
answers as synthetic teacher data that teaches tool-use patterns, not verified
execution.

Validation reports **0 errors / 5,200 records**; the official 8-word user-prompt
scan reports **0 near duplicates at 0.20**, worst **0.1944**.

## Release scope

This release contains the complete 5,200-record v2 corpus: the original
50-shard plan plus Hermes’s two additional shards (W11-S01 and W11-S02).

## Files

| File | Contents |
|---|---|
| `train.jsonl` | 5,200 records, full schema, one JSON object per line |
| `train.parquet` | The same records, complex fields JSON-serialized |
| `stats.json` | Counts by category, difficulty, shape, verification |
| `dataset_info.json` | LLaMA-Factory field mapping |
| `checksums.sha256` | SHA-256 for each file above |
| `LICENSE` | CC BY 4.0 for the dataset |

## Record schema

Every record is one JSONL line with the `trajectory-v1` fields:

| Field | Type | Meaning |
|---|---|---|
| `id` | string | `TRJ-0001`–`TRJ-5200` |
| `schema_version` | string | `trajectory-v1` |
| `record_type` | string | `trajectory` |
| `task_category` | string | One of the 12 categories above |
| `difficulty` | string | `easy`, `medium`, `hard`, `expert` |
| `record_shape` | string | `tool_trajectory`, `multi_turn`, `single_turn`, `verification` |
| `source_type` | string | `Tokenrouter` |
| `teacher_model` | string | `DeepSeek-V4.1-Flash-1017` |
| `human_approved` | bool | Always `false` |
| `verification_status` | string | Always `unverified` |
| `verification` | object | `{"status": "not_executed", "checks": []}` |
| `tags` | string[] | 3–6 short tags |
| `environment` | object | `{"image", "workdir", "network", "seed"}` |
| `tools` | object[] | Typed function declarations |
| `constraints` | string[] | Optional machine-readable constraints |
| `messages` | object[] | system → user → (assistant/tool)* → assistant |
| `outcome` | object | `{"status", "termination_reason", "steps", "tool_calls", "final_answer"}` |

In `train.parquet`, `tags`, `environment`, `tools`, `constraints`, `messages`,
`outcome`, and `verification` are JSON strings. Parse them with `json.loads()`.

## Usage

### Hugging Face `datasets`

```python
from datasets import load_dataset

ds = load_dataset(
    "Muhammedzubair10/DeepSeek-V4.1-Flash-1017-v2-5200ex",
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

### LLaMA-Factory

Copy `dataset_info.json` next to your dataset and point `dataset_dir` at this
folder. The declared dataset name is `qwen35_v2`.

### TRL / Unsloth

Parse the JSON fields before feeding them to your trainer:

```python
import json
from datasets import load_dataset

ds = load_dataset(
    "Muhammedzubair10/DeepSeek-V4.1-Flash-1017-v2-5200ex",
    split="train",
)

def parse_record(example):
    return {
        "messages": json.loads(example["messages"]),
        "tools": json.loads(example["tools"]),
        "outcome": json.loads(example["outcome"]),
    }

ds = ds.map(parse_record)
```

## Provenance and integrity

- Source: 50 authoring shards across 10 waves, built with deterministic category
  and difficulty quotas.
- 5,200 unique IDs and 5,200 unique user prompts.
- 0 validation errors; 0 exact duplicate prompts.
- 0 near duplicates at the 0.20 eight-word-shingle threshold; worst 0.1944.
- Every tool result carries `meta.simulated: true`, `meta.trust: "untrusted"`,
  and an integer `exit_code`.
- Every `verification` block is `{"status": "not_executed", "checks": []}`.
- Checksums are in `checksums.sha256`; verify with `sha256sum -c`.

## Limitations

- **Synthetic data.** Teacher answers can be wrong, incomplete, or stylistically
  overconfident. Evaluate before and after fine-tuning.
- **No human approval.** `human_approved` is `false`; the gate is automated.
- **No execution verification.** All 5,200 records are unverified; no tool was
  actually executed.
- **Simulated tool results.** Every result is authored, not executed. The
  `meta.simulated: true` flag is mandatory.
- **English-only.**
- **No safety alignment guarantee.** Security and refusal examples exist, but
  this is not a safety dataset.
- **Upstream terms.** The teacher and student models have their own licenses and
  acceptable-use terms. This dataset does not grant rights to model weights.

## License

The dataset is released under **Creative Commons Attribution 4.0 International
(CC BY 4.0)**. See `LICENSE`. Code in the parent repository is Apache-2.0.
