# Qwen-3.5-4B-Distilled-DeepSeek-V4.1-Flash-1017-GGUF

**Qwen3.5-4B Coding + Reasoning**

> ⚠️ **Status: Experimental / Under active development.**
> This is a research project. Training has not started yet, and nothing here is production-ready.
> No performance claims are made — the resulting model is **not** claimed to outperform Claude, Qwen3.8-27B, DeepSeek, or any other model.

A research project focused on fine-tuning **Qwen3.5-4B** for coding, software-engineering problem solving, debugging, and reasoning.

## Overview

| Role | Model |
|---|---|
| **Teacher** | DeepSeek-V4.1-Flash |
| **Student** | Qwen3.5-4B |

## Released datasets

| Version | Corpus | Records | Status |
|---|---|---:|---|
| **v1** | Legacy one-shot SFT | **5,800** | Released — [`datasets/v1/`](./datasets/v1/) |
| **v2** | Multi-turn tool trajectories (`trajectory-v1`) | **5,200** target; **5,000** released | 5,000 released; final 200 in progress by Hermes — [`datasets/v2/`](./datasets/v2/) |

Each version has its own dataset card, statistics and checksums. v1 is
format/provenance-gated and **not** human-approved; read its card before
training. v2 is a separate schema and a separate Hugging Face dataset repo.
See [`datasets/README.md`](./datasets/README.md).

Hugging Face: [v1](https://huggingface.co/datasets/Muhammedzubair10/Qwen-3.5-4B-Distilled-DeepSeek-V4.1-Flash-1017-GGUF-v1) · [v2](https://huggingface.co/datasets/Muhammedzubair10/Qwen-3.5-4B-Distilled-DeepSeek-V4.1-Flash-1017-GGUF-v2)

## Training

- Platform: **Google Colab + [Unsloth](https://github.com/unslothai/unsloth)**

## Final deployment target

- **GGUF Q4_K_M** quantization, for local inference on an **8 GB RAM laptop without a GPU**.

## Human-supervised pipeline (separate from released v1/v2)

This is the future human-approval pipeline, not the source of the released
corpora. Human-supervised SFT pipeline with a versioned JSONL schema,
deterministic validation, duplicate detection, and reproducible splits. Teacher
examples are ingested only after explicit human approval
(`scripts/ingest_approved.py` — see
[`docs/teacher-data-workflow.md`](./docs/teacher-data-workflow.md)). See
[`dataset/README.md`](./dataset/README.md) and
[`docs/dataset-design.md`](./docs/dataset-design.md).

## Phase 1 result — environment validation: PASS

Validated in Google Colab on a free **Tesla T4** (14.56 GB VRAM, CUDA 12.8):

- Python 3.13.15 · PyTorch 2.8.0+cu128 · Torchvision 0.23.0+cu128
- Unsloth 2026.9.7 · Transformers 5.2.0
- `Qwen/Qwen3.5-4B` loaded via Unsloth (`FastVisionModel`, 4-bit); `Qwen3VLProcessor` loaded
- Chat template renders; minimal coding/reasoning generation completed with non-empty output

Notebook: [`notebooks/01_qwen35_4b_environment_check.ipynb`](./notebooks/01_qwen35_4b_environment_check.ipynb) (diagnostics only — no training artifacts).

## License

Project code is released under the [Apache License 2.0](./LICENSE). Third-party model weights (teacher and student) remain subject to their own licenses.
