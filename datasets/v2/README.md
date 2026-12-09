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

A 5,000-record multi-turn, tool-using training corpus for distilling
**DeepSeek-V4.1-Flash-1017** into **Qwen 3.5 4B**. The v2 target is 5,200 records;
the final 200 are in progress by Hermes and will be published as a v2 update.
This is the `trajectory-v1` schema: multi-turn conversations with typed tool
calls, paired tool results, outcomes, and verification blocks. It is a separate
corpus from the legacy one-shot SFT v1 (5,800 records) and is **not** mixed into
it.

## Status — read this before training

| Property | Value |
|---|---|
| Records | 5,000 published (5,200 target; final 200 in progress by Hermes) |
| IDs | `TRJ-0001`–`TRJ-5000` in this release |
| Schema | `trajectory-v1` — multi-turn, tool-using |
| Teacher | `DeepSeek-V4.1-Flash-1017` |
| Source | `workbuddy_deepseek` |
| `human_approved` | `false` for every record |
| `verification_status` | `unverified` for every record |
| `verification` | `{"status": "not_executed", "checks": []}` for every record |

This corpus was **format-, provenance-, dedup-, and fabrication-gated**, not
human-approved. Every record has `verification_status: "unverified"` and
`verification.status: "not_executed"`. No tool was actually executed; every
tool result carries `meta.simulated: true`. Treat the answers as synthetic
teacher data that teaches tool-use patterns, not verified execution.

## Release scope

This release contains the 5,000 records from the completed 50-shard plan.
Hermes is generating two additional shards (200 records) to reach the 5,200 v2
target. Those will be added as a v2 update; this release does not claim them.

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

Every record is one JSONL line with exactly these fields:

| Field | Type | Meaning |
|---|---|---|
| `id` | string | `TRJ-0001`–`TRJ-5000` in this release; `TRJ-5001`–`TRJ-5200` reserved for the pending 200 |
| `schema_version` | string | `trajectory-v1` |
| `record_type` | string | `trajectory` |
| `task_category` | string | One of the 12 categories below |
| `difficulty` | string | `easy`, `medium`, `hard`, `expert` |
| `record_shape` | string | `tool_trajectory`, `multi_turn`, `single_turn`, `verification` |
| `source_type` | string | `workbuddy_deepseek` |
| `teacher_model` | string | `DeepSeek-V4.1-Flash-1017` |
| `human_approved` | bool | Always `false` |
| `verification_status` | string | Always `unverified` |
| `verification` | object | `{"status": "not_executed", "checks": []}` |
| `tags` | string[] | 3–6 short tags |
| `environment` | object | `{"image", "workdir", "network", "seed"}` (JSON string in parquet) |
| `tools` | object[] | Typed function declarations (JSON string in parquet) |
| `constraints` | string[] | Optional machine-readable constraints (JSON string in parquet) |
| `messages` | object[] | Conversation: system → user → (assistant|tool)* → assistant (JSON string in parquet) |
| `outcome` | object | `{"status", "termination_reason", "steps", "tool_calls", "final_answer"}` (JSON string in parquet) |
| `verification` | object | `{"status": "not_executed", "checks": []}` (JSON string in parquet) |

Complex fields (`tags`, `environment`, `tools`, `constraints`, `messages`, `outcome`, `verification`) are JSON-serialized strings in the parquet file and native JSON in the JSONL file.

## Composition

### By category

| Category | Records |
|---|---:|
| terminal-environment | 700 |
| instruction-following | 700 |
| metacognitive-control | 650 |
| agentic-planning-tool | 600 |
| codebase-scale | 500 |
| evidence-based-debugging | 450 |
| quantitative-reasoning | 300 |
| specification-ambiguity | 300 |
| data-analysis-sql | 300 |
| calibration-abstention | 250 |
| incident-reliability | 150 |
| security-judgment | 100 |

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
| tool_trajectory | 3,350 |
| single_turn | 1,250 |
| multi_turn | 400 |

### By verification

| Status | Records |
|---|---:|
| unverified | 5,000 |

## Usage

### Hugging Face `datasets`

```python
from datasets import load_dataset

ds = load_dataset("Muhammedzubair10/Qwen-3.5-4B-Distilled-DeepSeek-V4.1-Flash-1017-GGUF-v2", split="train")
print(ds[0]["task_category"], ds[0]["difficulty"])
print(ds[0]["record_shape"])
```

The parquet file auto-detects as the default config. Complex fields are JSON strings; parse with `json.loads()`:

```python
import json
ds = load_dataset("Muhammedzubair10/Qwen-3.5-4B-Distilled-DeepSeek-V4.1-Flash-1017-GGUF-v2", split="train")
record = ds[0]
messages = json.loads(record["messages"])
tools = json.loads(record["tools"])
outcome = json.loads(record["outcome"])
```

### LLaMA-Factory

Copy `dataset_info.json` next to your dataset and point `dataset_dir` at this folder. The declared dataset name is `qwen35_v2`.

### TRL / Unsloth

Parse the JSON fields before feeding to your trainer:

```python
import json
from datasets import load_dataset

ds = load_dataset("Muhammedzubair10/Qwen-3.5-4B-Distilled-DeepSeek-V4.1-Flash-1017-GGUF-v2", split="train")

def parse_record(example):
    return {
        "messages": json.loads(example["messages"]),
        "tools": json.loads(example["tools"]),
        "outcome": json.loads(example["outcome"]),
    }

ds = ds.map(parse_record)
```

## Provenance and integrity

- Source: 50 authoring shards across 10 waves, built with deterministic category and difficulty quotas.
- All 5,000 `id` values resolve to the exact `messages[1].content` in their source shard; all 5,000 prompts are unique.
- Every response contains at least one fenced code block where the category calls for code.
- No exact duplicate prompts are present.
- Every tool result carries `meta: {exit_code, truncated, trust: "untrusted", simulated: true}`.
- Every `verification` block is `{"status": "not_executed", "checks": []}`; no execution claims appear in content.
- Every tool result has `meta.simulated: true`, `meta.trust: "untrusted"`, and an integer `exit_code`.
- Checksums are in `checksums.sha256`; verify with `sha256sum -c`.

## Limitations

- **Synthetic data.** Teacher answers can be wrong, incomplete, or stylistically overconfident. Evaluate before and after fine-tuning.
- **No human approval.** `human_approved` is `false`; the gate is automated.
- **No execution verification.** All 5,000 records are `verification_status: unverified`. No tool was actually executed.
- **Simulated tool results.** Every tool result is authored, not executed. The `meta.simulated: true` flag is mandatory.
- **English-only.** The corpus is written in English.
- **No safety alignment guarantee.** Security and refusal examples exist, but this is not a safety dataset.
- **Upstream terms.** The teacher and student models have their own licenses and acceptable-use terms. This dataset does not grant rights to model weights.

## License

The dataset is released under **Creative Commons Attribution 4.0 International (CC BY 4.0)**. See `LICENSE`. Code in the parent repository is Apache-2.0.
