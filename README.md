# Qwen-3.5-4B-Distilled-DeepSeek-V4.1-Flash-1017-GGUF

**Qwen3.5-4B Coding + Reasoning**

> ⚠️ **Status: Experimental / Under active development.**
> This is a research project. Training has not started yet, and nothing here is production-ready.
> No performance claims are made — the resulting model is **not** claimed to outperform Claude, Qwen3.8-27B, DeepSeek, or any other model.

A research project focused on fine-tuning **Qwen3.5-4B** for coding, software-engineering problem solving, debugging, and reasoning.

## Overview

| Role | Model |
|---|---|
| **Teacher** | DeepSeek-V4.1-Flash-1017 |
| **Student** | Qwen3.5-4B |

## Released datasets

| Version | Corpus | Records | Status |
|---|---|---:|---|
| **v1** | Legacy one-shot SFT | **5,800** | Released — [`datasets/v1/`](./datasets/v1/) |
| **v2** | Multi-turn tool trajectories (`trajectory-v1`) | **5,200** | Released — [`datasets/v2/`](./datasets/v2/) |
| **v3** | New-category tool trajectories (`trajectory-v1`) | **5,000** | Released — [`datasets/v3/`](./datasets/v3/) |
| **v4** | Clarification/delegation trajectories (`trajectory-v1`) | **3,000** | Released — [`datasets/v4/`](./datasets/v4/) |

Each version has its own dataset card, statistics and checksums. v1 is
format/provenance-gated and **not** human-approved; read its card before
training. v2/v3/v4 share the `trajectory-v1` schema but are separate Hugging
Face dataset repos and are not mixed automatically. v3 received a semantic
audit and fixes; v4 is structural-gated only. See
[`datasets/README.md`](./datasets/README.md).

Hugging Face: [v1](https://huggingface.co/datasets/Muhammedzubair10/DeepSeek-V4.1-Flash-1017-v1-5800ex) · [v2](https://huggingface.co/datasets/Muhammedzubair10/DeepSeek-V4.1-Flash-1017-v2-5200ex) · [v3](https://huggingface.co/datasets/Muhammedzubair10/DeepSeek-V4.1-Flash-1017-v3-5000ex) · [v4](https://huggingface.co/datasets/Muhammedzubair10/DeepSeek-V4.1-Flash-1017-v4-3000ex)

Collection: [Qwen 3.5 4B Distilled Corpora](https://huggingface.co/collections/Muhammedzubair10/qwen-35-4b-distilled-corpora-6b1d31540a6b14db7fc97455)

## Composition at a glance

| Version | Records | Total chars | Avg chars | Longest chars | Shortest chars | Qwen3.5 tokens |
|---|---:|---:|---:|---:|---:|---:|
| v1 | 5,800 | 39,465,671 | 6,804 | 30,014 | 1,070 | 9,998,520 |
| v2 | 5,200 | 18,661,630 | 3,589 | 10,740 | 461 | 7,216,478 |
| v3 | 5,000 | 28,504,061 | 5,701 | 29,252 | 1,422 | 11,371,429 |
| v4 | 3,000 | 17,011,186 | 5,670 | 20,498 | 1,115 | 6,932,624 |
| **Total** | **19,000** | **103,642,548** | **5,455** | **30,014** | **461** | **35,519,051** |

Character counts are visible conversation text: message `content` plus tool-call
argument JSON. Metadata and JSON punctuation outside the messages are excluded.
Token counts use the Qwen3.5 tokenizer and chat template.

## Why this corpus is different

- **Structured authoring, not an API dump.** Every record was assigned a slot
  (ID, category, difficulty, shard, shape, behavior target) before writing.
- **Strict fences and gates.** Records must pass the 17-field schema, typed
  tool pairing, role order, outcome counts, final-answer equality, fabrication
  scan, shard quotas and the 0.20 eight-word-shingle dedup gate.
- **Only survivors are released.** Failed, duplicated and superseded records are
  rejected; they do not enter the public corpus.
- **Agent-authored and repaired.** WorkBuddy, ZCode, KimiCode and Hermes built
  distinct shards; v3 also received a line-by-line semantic audit and repair
  pass.
- **Designed for agentic behavior.** The records target loop control, tool
  recovery, constraint satisfaction, instruction hierarchy, incident command,
  security boundaries and handoff decisions, not just prose imitation.
- **Simulated tools are labeled.** Every tool result carries
  `meta.simulated: true`, `meta.trust: "untrusted"` and an integer `exit_code`.

## AI agents and generation cost

The project used four coding-agent tools: **WorkBuddy**, **ZCode**,
**KimiCode** and **Hermes**.

| Usage block | Total tokens | Input tokens | Output tokens |
|---|---:|---:|---:|
| 1 | 872,693,119 | 865,286,135 | 7,406,984 |
| 2 | 913,396,631 | 909,156,332 | 4,240,299 |
| 3 | 2,414,157,596 | 2,393,753,743 | 20,403,853 |
| 4 | 5,823,312,764 | 5,738,942,767 | 84,369,997 |
| 5 | 1,360,490,370 | 1,326,200,297 | 34,290,073 |
| **Total** | **11,384,050,480** | **11,233,339,274** | **150,711,206** |

Total Tokenrouter usage: **11.38B tokens**, of which **11.23B input** and
**150.7M output** (98.68% / 1.32%). This covers the full project, including
authoring, repairs and audits; it is not per-version usage.

## Recommended training order

**v1 → v2 → v3 → v4.**

The four corpora are one interconnected curriculum, not four unrelated
datasets. v1 establishes one-shot coding and reasoning; v2 adds basic multi-turn
tool use; v3 adds instruction hierarchy and long-horizon agentic behavior; v4
adds clarification, requirement changes and delegation.

**Do not train v3 or v4 in isolation.** A model trained only on v3 misses the
foundations and basic tool patterns that v3 assumes. If compute is limited,
train v1+v2 before adding v3; never start at v3. Evaluate after each stage.


## Training

- **4B QLoRA:** Google Colab + [Unsloth](https://github.com/unslothai/unsloth);
  [`notebooks/02_qwen35_4b_qlora_sft.ipynb`](./notebooks/02_qwen35_4b_qlora_sft.ipynb).
- **0.8B full-FT pilot:** Kaggle T4;
  [`notebooks/03_qwen35_08b_fullft_pilot_200.ipynb`](./notebooks/03_qwen35_08b_fullft_pilot_200.ipynb).
- Guide: [`docs/TRAINING.md`](./docs/TRAINING.md)
- The 4B run checkpoints to Google Drive every 50 steps. The 0.8B pilot writes
  to `/kaggle/working` and downloads the final model zip to local `D:`.
- Model artifacts, when trained, will be published as
  `Qwen-3.5-4B-Distilled-DeepSeek-V4.1-Flash-1017-GGUF-v1` and
  `...-GGUF-v2`.

## Final deployment target

- **GGUF Q4_K_M** quantization, for local inference on an **8 GB RAM laptop without a GPU**.

## Documentation

| Document | Contents |
|---|---|
| [`docs/DATASETS.md`](./docs/DATASETS.md) | v1–v4 overview, composition, links and folder layout |
| [`docs/SCHEMA.md`](./docs/SCHEMA.md) | `corpus-v1` and `trajectory-v1` field contracts |
| [`docs/TRAINING.md`](./docs/TRAINING.md) | dataset loading, QLoRA settings, checkpoint/resume, DPO, evaluation |
| [`docs/PROVENANCE.md`](./docs/PROVENANCE.md) | source, gate evidence, duplicates, limitations |
| [`docs/VERIFICATION.md`](./docs/VERIFICATION.md) | testing, fencing, gating and dedup pipeline |
| [`verification/`](./verification/) | executable verification tooling and mirror of the authoring checks |
| [`archive/phase2-human-pipeline/`](./archive/phase2-human-pipeline/) | old pilot design, kept for history only |

## Phase 1 result — environment validation: PASS

Validated in Google Colab on a free **Tesla T4** (14.56 GB VRAM, CUDA 12.8):

- Python 3.13.15 · PyTorch 2.8.0+cu128 · Torchvision 0.23.0+cu128
- Unsloth 2026.9.7 · Transformers 5.2.0
- `Qwen/Qwen3.5-4B` loaded via Unsloth (`FastVisionModel`, 4-bit); `Qwen3VLProcessor` loaded
- Chat template renders; minimal coding/reasoning generation completed with non-empty output

Notebook: [`notebooks/01_qwen35_4b_environment_check.ipynb`](./notebooks/01_qwen35_4b_environment_check.ipynb) (diagnostics only — no training artifacts).

## License

Project code is released under the [Apache License 2.0](./LICENSE). Third-party model weights (teacher and student) remain subject to their own licenses.
