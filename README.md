# Qwen-3.5-4B-Distilled-DeepSeek-V4.1-Flash-GGUF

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

## Training

- Platform: **Google Colab + [Unsloth](https://github.com/unslothai/unsloth)**

## Final deployment target

- **GGUF Q4_K_M** quantization, for local inference on an **8 GB RAM laptop without a GPU**.

## License

Project code is released under the [Apache License 2.0](./LICENSE). Third-party model weights (teacher and student) remain subject to their own licenses.
