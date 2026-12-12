---
license: cc-by-4.0
language:
- en
task_categories:
- text-generation
pretty_name: Qwen 3.5 4B Distilled — SFT Corpus v1
size_categories:
- 1K<n<10K
tags:
- code
- software-engineering
- debugging
- reasoning
- sft
- qwen
- deepseek
---

# Qwen 3.5 4B Distilled — SFT Corpus v1

A **5,800-record**, one-shot supervised fine-tuning corpus for distilling
**DeepSeek-V4.1-Flash-1017** into **Qwen 3.5 4B**. It covers coding, software
engineering, debugging, algorithms, math, architecture, security, repository
reasoning, and a small behavior pilot. It is the first stage of a four-stage
curriculum: v1 → v2 → v3 → v4.

## Composition at a glance

| Metric | Value |
|---|---:|
| Records | **5,800** |
| Unique user prompts | **5,800** |
| Total visible characters | **39,465,671** |
| Average characters per record | **6,804** |
| Shortest record | **1,070 chars** |
| Longest record | **30,014 chars** |
| Qwen3.5 training tokens | **9,998,520** |
| Average tokens per record | **1,724** |
| p90 tokens per record | **3,095** |
| Shortest / longest token record | **339 / 7,302** |
| Categories | **18** |
| Gate evidence | 4,991 format-only / 551 executed-pass / 258 explanation-only |

Character counts cover visible conversation text: the user prompt plus the
assistant response. Metadata and JSON punctuation are excluded. Token counts use
the Qwen3.5 tokenizer and the Qwen3.5 chat template.

### By category

| Category | Records |
|---|---:|
| python-coding | 756 |
| software-engineering | 642 |
| algorithmic-reasoning | 549 |
| math | 488 |
| debugging | 476 |
| architecture-design | 472 |
| security-reasoning | 470 |
| testing-qa | 365 |
| error-diagnosis | 351 |
| code-explanation | 334 |
| refactoring | 306 |
| repo-reasoning | 299 |
| agent-tooling-coding | 246 |
| metacognitive-control | 10 |
| instruction-following | 10 |
| terminal-operations | 10 |
| agentic-orchestration | 10 |
| verification-critique | 6 |

### By difficulty

| Difficulty | Records |
|---|---:|
| easy | 124 |
| medium | 282 |
| hard | 2,503 |
| expert | 2,891 |

### By gate evidence

| Evidence | Records | Meaning |
|---|---:|---|
| `format_only` | 4,991 | format/provenance gate only |
| `executed_pass` | 551 | the pytest fence was executed and passed |
| `explanation_only` | 258 | explanation-style record; no executable fence required |

## Why this corpus is different

This is not a raw API dump. Each batch was composed under strict fencing and
rejection rules:

1. **Batch and slot plan first.** Sixty-five authoring batches (`B01`–`B65`) were
   assigned category and difficulty quotas before writing.
2. **Strict code fence.** Every code-bearing response ends with a self-contained
   pytest suite under `## A runnable check`. The fence was executed for 551
   records and passed; the rest passed the format/provenance/fence-structure
   gate or are explanation-only.
3. **Build-time checks.** Exact record counts, nine-field schema and field order,
   one self-contained fence per code response, fabrication-claim scan,
   non-placeholder URL scan, JSON round-trip, and length bands.
4. **Only survivors are released.** The 65 source batches contain 6,346 records;
   **546 were rejected or superseded**. The release contains exactly the 5,800
   that passed.
5. **Deduplication.** Exact-prompt dedup against every prior batch and an
   8-word-shingle scan; duplicate or near-duplicate prompts are rejected.
6. **Hard/expert-heavy by design.** 5,394 of 5,800 records are hard or expert,
   forcing long, structured answers rather than short generic prose.

The result is a deliberately composed foundation corpus, not a bulk generation
run. It is still synthetic teacher data: only 551 records have an executed fence,
so do not describe it as human-verified.

## AI agents and generation cost

The project used four coding-agent tools:

| Agent | Role |
|---|---|
| **WorkBuddy** | authoring workspace, orchestration and batch generation |
| **ZCode** | authoring, validation, repair and release engineering |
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
repairs and audits; it is not v1's share alone.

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
| Records | **5,800** |
| Schema | one user prompt → one assistant response |
| Teacher | `DeepSeek-V4.1-Flash-1017` |
| Source | `Tokenrouter` |
| `human_approved` | `false` for every record |
| `verification_status` | `unverified` for every record |
| Gate evidence | 4,991 `format_only`, 551 `executed_pass`, 258 `explanation_only` |

This corpus was format-, provenance-, dedup- and fabrication-gated, not
human-approved. Only 551 records carry an `executed_pass` gate result. The
remaining 5,249 are format-only or explanation-only. Treat the answers as
synthetic teacher data that still needs evaluation.

## Release scope

The release contains the 5,800 records that passed the legacy gate. The private
source batches contain 6,346 records; the 546 rejected or superseded records are
not published. IDs are stable batch-qualified IDs such as `B01#002`; the
`source_batch` field records `B01`–`B65`.

## Files

| File | Contents |
|---|---|
| `train.jsonl` | 5,800 records, canonical fields, one JSON object per line |
| `train.parquet` | The same records plus a `messages` column for chat training |
| `stats.json` | Counts by category, difficulty and gate evidence |
| `dataset_info.json` | LLaMA-Factory field mapping |
| `checksums.sha256` | SHA-256 for each file above |
| `LICENSE` | CC BY 4.0 for the dataset |

## Record schema

| Field | Type | Meaning |
|---|---|---|
| `id` | string | Stable corpus id, e.g. `B01#002` |
| `schema_version` | string | `corpus-v1` |
| `user_prompt` | string | The single user request |
| `assistant_response` | string | The teacher answer, including code fences where relevant |
| `teacher_model` | string | `DeepSeek-V4.1-Flash-1017` |
| `source_type` | string | `Tokenrouter` |
| `task_category` | string | One of the 18 categories above |
| `difficulty` | string | `easy`, `medium`, `hard`, `expert` |
| `human_approved` | bool | Always `false` in this release |
| `verification_status` | string | Always `unverified` in this release |
| `tags` | string[] | 3–5 short tags |
| `gate_evidence` | string | `format_only`, `executed_pass`, or `explanation_only` |
| `source_batch` | string | Authoring batch, `B01`–`B65` |

`train.parquet` additionally contains `messages` as
`[{role: "user", content: ...}, {role: "assistant", content: ...}]`.

## Usage

### Hugging Face `datasets`

```python
from datasets import load_dataset

ds = load_dataset(
    "Muhammedzubair10/DeepSeek-V4.1-Flash-1017-v1-5800ex",
    split="train",
)
print(ds[0]["task_category"], ds[0]["difficulty"])
```

The parquet file auto-detects as the default config. For the chat format:

```python
ds = load_dataset(
    "Muhammedzubair10/DeepSeek-V4.1-Flash-1017-v1-5800ex",
    split="train",
)
print(ds[0]["messages"])
```

### LLaMA-Factory

Copy `dataset_info.json` next to your dataset and point `dataset_dir` at this
folder. The declared dataset name is `qwen35_v1`.

### TRL / Unsloth

Use `messages` from the parquet column with the model’s chat template, or apply
the template to `user_prompt` / `assistant_response`. The notebook in the parent
repository uses QLoRA on a Colab T4.

## Provenance and integrity

- Source: 65 authoring batches (`B01`–`B65`), built with deterministic category
  and difficulty quotas.
- The release contains only the 5,800 records that passed the legacy gate. The
  source batches contain 6,346 records; the 546 non-shipped records failed the
  gate or were superseded.
- All 5,800 `id` values resolve to the exact `user_prompt` in their source batch;
  all 5,800 prompts are unique.
- Every code-bearing response contains a self-contained fenced pytest suite.
- No exact duplicate prompts are present.
- Checksums are in `checksums.sha256`; verify with `sha256sum -c`.

## Limitations

- **Synthetic data.** Teacher answers can be wrong, incomplete, or stylistically
  overconfident. Evaluate before and after fine-tuning.
- **No human approval.** `human_approved` is `false`; the gate is automated.
- **Uneven execution verification.** Only 551 records have `executed_pass`.
- **Not a full agentic corpus.** v1 is one-shot; multi-turn tool behavior starts
  in v2.
- **English-only.**
- **No safety alignment guarantee.** Security and refusal examples exist, but
  this is not a safety dataset.
- **Upstream terms.** The teacher and student models have their own licenses and
  acceptable-use terms. This dataset does not grant rights to model weights.

## License

The dataset is released under **Creative Commons Attribution 4.0 International
(CC BY 4.0)**. See `LICENSE`. Code in the parent repository is Apache-2.0.
