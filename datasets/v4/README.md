---
license: cc-by-4.0
language:
- en
task_categories:
- text-generation
pretty_name: Qwen 3.5 4B Distilled — Trajectory v4 Corpus
size_categories:
- 1K<n<10K
tags:
- code
- agentic
- tool-use
- sft
- qwen
- deepseek
- clarification
---

# Qwen 3.5 4B Distilled — Trajectory v4 Corpus

A **3,000-record** multi-turn, tool-using corpus for distilling
**DeepSeek-V4.1-Flash-1017** into **Qwen 3.5 4B**. This is the `trajectory-v1`
schema: typed tools, paired tool calls and results, outcomes, and verification
blocks. It is a separate corpus from v1 (legacy one-shot, 5,800 records), v2
(trajectory, 5,200 records), and v3 (trajectory, 5,000 records).

## Status — read this before training

| Property | Value |
|---|---|
| Records | **3,000** |
| IDs | `TRJ-11001`–`TRJ-14000` |
| Schema | `trajectory-v1` — multi-turn, tool-using |
| Teacher | `DeepSeek-V4.1-Flash-1017` |
| Source | `Tokenrouter` |
| `human_approved` | `false` for every record |
| `verification_status` | `unverified` for every record |
| `verification` | `{"status": "not_executed", "checks": []}` for every record |

This corpus passed the **structural, provenance, dedup, fabrication and tool
metadata gates**, but it has **not received the same line-by-line semantic audit
as v3**. Treat it as synthetic, unverified teacher data. Every tool result is
simulated: `meta.simulated: true`, `meta.trust: "untrusted"`, and an integer
`exit_code`. No tool was actually executed.

Validation reports **0 errors / 3,000 records**; the official 8-word user-prompt
scan reports **0 near duplicates at 0.20**, worst **0.1017**
(`TRJ-12092` vs `TRJ-12643`).

## Release scope

This is the complete 3,000-record v4 corpus: 30 shards across 6 waves, IDs
`TRJ-11001`–`TRJ-14000`. Ownership: Hermes W01/W03/W05 (1,500 records), Kimi
W02/W04/W06 (1,500 records).

## Files

| File | Contents |
|---|---|
| `train.jsonl` | 3,000 records, full schema, one JSON object per line |
| `train.parquet` | The same records, complex fields JSON-serialized |
| `stats.json` | Counts by category, difficulty, shape, verification |
| `dataset_info.json` | LLaMA-Factory field mapping |
| `checksums.sha256` | SHA-256 for each file above |
| `LICENSE` | CC BY 4.0 for the dataset |

## Record schema

Every record is one JSONL line with the `trajectory-v1` fields:

| Field | Type | Meaning |
|---|---|---|
| `id` | string | `TRJ-11001`–`TRJ-14000` |
| `schema_version` | string | `trajectory-v1` |
| `record_type` | string | `trajectory` |
| `task_category` | string | One of the 7 categories below |
| `difficulty` | string | `easy`, `medium`, `hard`, `expert` |
| `record_shape` | string | `tool_trajectory`, `multi_turn`, `verification` |
| `source_type` | string | `Tokenrouter` |
| `teacher_model` | string | `DeepSeek-V4.1-Flash-1017` |
| `human_approved` | bool | Always `false` |
| `verification_status` | string | Always `unverified` |
| `verification` | object | `{"status": "not_executed", "checks": []}` |
| `tags` | string[] | 3–6 short tags |
| `environment` | object | `{"image", "workdir", "network", "seed"}` |
| `tools` | object[] | Typed function declarations |
| `constraints` | string[] | Machine-readable task constraints |
| `messages` | object[] | Conversation: system → user → (assistant/tool)* → assistant |
| `outcome` | object | `{"status", "termination_reason", "steps", "tool_calls", "final_answer"}` |

In `train.parquet`, `tags`, `environment`, `tools`, `constraints`, `messages`,
`outcome`, and `verification` are JSON strings. Parse them with `json.loads()`.

## Composition

### By category

| Category | Records |
|---|---:|
| clarification-boundary | 540 |
| self-verification | 540 |
| requirement-change | 450 |
| agent-delegation | 390 |
| environment-recovery | 390 |
| context-and-memory-management | 360 |
| large-scale-refactor | 330 |

### By difficulty

| Difficulty | Records |
|---|---:|
| easy | 150 |
| medium | 600 |
| hard | 1,350 |
| expert | 900 |

### By shape

| Shape | Records |
|---|---:|
| multi_turn | 1,290 |
| tool_trajectory | 1,170 |
| verification | 540 |

### By verification

| Status | Records |
|---|---:|
| unverified | 3,000 |

## Usage

### Hugging Face `datasets`

```python
from datasets import load_dataset

ds = load_dataset(
    "Muhammedzubair10/DeepSeek-V4.1-Flash-1017-v4-3000ex",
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

## Provenance and integrity

- 30 authoring shards across 6 waves, built with deterministic category and
  difficulty quotas.
- 3,000 unique IDs and 3,000 unique user prompts; every record has exactly one
  user message.
- 0 validation errors; 0 exact duplicate prompts.
- 0 near duplicates at the 0.20 eight-word-shingle threshold; worst 0.1017.
- Every tool result carries `meta.simulated: true`, `meta.trust: "untrusted"`,
  and an integer `exit_code`.
- Every `verification` block is `{"status": "not_executed", "checks": []}`.
- Checksums are in `checksums.sha256`; verify with `sha256sum -c`.
- The v4 completion report records repairs made during authoring: one rewritten
  near-duplicate prompt (`TRJ-13276`), two banned-token prose replacements
  (`TRJ-13136`, `TRJ-13304`), and three requirement-change records converted to
  a single user turn.

## Limitations

- **Synthetic data.** Teacher answers can be wrong, incomplete, or stylistically
  overconfident. Evaluate before and after fine-tuning.
- **No human approval.** `human_approved` is `false`.
- **No execution verification.** All 3,000 records are unverified; no tool was
  actually executed.
- **No full semantic audit.** v4 passed structural and dedup gates; it has not
  been subjected to the line-by-line semantic audit that v3 received. Inspect
  samples before relying on it.
- **Simulated tool results.** Every result is authored, not executed.
- **English-only.**
- **No safety alignment guarantee.** Security and refusal examples exist, but
  this is not a safety dataset.
- **Upstream terms.** The teacher and student models have their own licenses and
  acceptable-use terms. This dataset does not grant rights to model weights.

## License

The dataset is released under **Creative Commons Attribution 4.0 International
(CC BY 4.0)**. See `LICENSE`. Code in the parent repository is Apache-2.0.
