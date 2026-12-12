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

A 5,800-record, one-shot supervised fine-tuning corpus for distilling
**DeepSeek-V4.1-Flash-1017** into **Qwen 3.5 4B**. It covers coding, software
engineering, debugging, algorithms, math, architecture, security, repository
reasoning, and a small behavior pilot.

This is the **v1 / legacy** corpus. The multi-turn tool-trajectory corpus is a
separate release (`v2`) and is not mixed into this dataset.

## Training order

These corpora are one interconnected four-stage curriculum: **v1 → v2 → v3 → v4**.
v1 is the one-shot foundation; v2 adds multi-turn tool trajectories; v3 adds
instruction hierarchy and long-horizon agentic behavior; v4 adds clarification,
requirement changes and delegation. **Do not train v3 or v4 without v1/v2** —
they assume the foundations and tool patterns introduced earlier. Evaluate after
each stage.

## Status — read this before training

| Property | Value |
|---|---|
| Records | 5,800 |
| Schema | one user prompt → one assistant response |
| Teacher | `DeepSeek-V4.1-Flash-1017` |
| Source | `Tokenrouter` |
| `human_approved` | `false` for every record |
| `verification_status` | `unverified` for every record |
| Gate evidence | 4,991 `format_only`, 551 `executed_pass`, 258 `explanation_only` |

This corpus was **format-, provenance-, dedup- and fabrication-gated**, not
human-approved. Only 551 records carry an `executed_pass` gate result. The
remaining 5,249 are either format-only or explanation-only. Treat the answers as
synthetic teacher data that still needs evaluation; do not describe the dataset
as “human-verified.”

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
| `task_category` | string | One of the categories below |
| `difficulty` | string | `easy`, `medium`, `hard`, `expert` |
| `human_approved` | bool | Always `false` in this release |
| `verification_status` | string | Always `unverified` in this release |
| `tags` | string[] | 3–5 short tags |
| `gate_evidence` | string | `format_only`, `executed_pass`, or `explanation_only` |
| `source_batch` | string | Authoring batch, `B01`–`B65` |

`train.parquet` additionally contains `messages` as
`[{role: "user", content: ...}, {role: "assistant", content: ...}]`.

## Composition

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

The distribution is deliberately hard/expert-heavy. Average response length is
6,513 characters; the longest is 28,940.

## Usage

### Hugging Face `datasets`

```python
from datasets import load_dataset

ds = load_dataset("Muhammedzubair10/DeepSeek-V4.1-Flash-1017-v1-5800ex", split="train")
print(ds[0]["task_category"], ds[0]["difficulty"])
```

The parquet file auto-detects as the default config. For the chat format:

```python
ds = load_dataset("Muhammedzubair10/DeepSeek-V4.1-Flash-1017-v1-5800ex", split="train")
print(ds[0]["messages"])
```

### LLaMA-Factory

Copy `dataset_info.json` next to your dataset and point `dataset_dir` at this
folder. The declared dataset name is `qwen35_v1`.

### TRL / Unsloth

Use `messages` from the parquet column with the model’s chat template, or apply
the template to `user_prompt` / `assistant_response`. The notebook in this
repository (`notebooks/`) uses QLoRA on a Colab T4.

## Provenance and integrity

- Source: 65 authoring batches (`B01`–`B65`), built with deterministic category
  and difficulty quotas.
- The release contains only the 5,800 records that passed the legacy gate. The
  source batch files contain 6,300 records; the 546 non-shipped records are not
  published because they failed the gate or were superseded.
- All 5,800 `id` values resolve to the exact `user_prompt` in their source batch;
  all 5,800 prompts are unique.
- Every response contains at least one fenced code block where the category calls
  for code. No exact duplicate prompts are present.
- Checksums are in `checksums.sha256`; verify with `sha256sum -c`.

## Limitations

- **Synthetic data.** Teacher answers can be wrong, incomplete, or stylistically
  overconfident. Evaluate before and after fine-tuning.
- **No human approval.** `human_approved` is `false`; the gate is automated.
- **Uneven execution verification.** Only 551 records have `executed_pass`.
- **English-only.** The corpus is written in English.
- **No safety alignment guarantee.** Security and refusal examples exist, but this
  is not a safety dataset.
- **Upstream terms.** The teacher and student models have their own licenses and
  acceptable-use terms. This dataset does not grant rights to model weights.

## License

The dataset is released under **Creative Commons Attribution 4.0 International
(CC BY 4.0)**. See `LICENSE`. Code in the parent repository is Apache-2.0.
