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
| [`docs/DATASETS.md`](./docs/DATASETS.md) | v1/v2 overview, counts, links and folder layout |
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
