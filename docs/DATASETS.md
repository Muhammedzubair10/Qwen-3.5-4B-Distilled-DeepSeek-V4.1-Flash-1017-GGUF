# Datasets

This repository publishes two separate SFT corpora for distilling
**DeepSeek-V4.1-Flash-1017** into **Qwen 3.5 4B**. They use different schemas and
should not be mixed blindly.

| Version | Directory | Hugging Face | Records | Status |
|---|---|---|---:|---|
| **v1** | [`datasets/v1/`](../datasets/v1) | [`...-1017-GGUF-v1`](https://huggingface.co/datasets/Muhammedzubair10/DeepSeek-V4.1-Flash-1017-v1-5800ex) | **5,800** | Released |
| **v2** | [`datasets/v2/`](../datasets/v2) | [`...-1017-GGUF-v2`](https://huggingface.co/datasets/Muhammedzubair10/DeepSeek-V4.1-Flash-1017-v2-5200ex) | **5,200** | Released |

## v1 — legacy one-shot SFT

- One `user_prompt` → one `assistant_response`.
- 18 categories; hard/expert-heavy.
- Format/provenance-gated, **not human-approved**, every record
  `verification_status: "unverified"`.
- Gate evidence: 4,991 `format_only`, 551 `executed_pass`, 258
  `explanation_only`.
- Files: `train.jsonl`, `train.parquet` (adds a `messages` column),
  `stats.json`, `dataset_info.json`, `checksums.sha256`, `README.md`, `LICENSE`.

## v2 — trajectory-v1

- Multi-turn, tool-using trajectories with typed tools, paired tool results,
  outcomes, and verification blocks.
- 12 behavior categories: terminal, instruction following, metacognition,
  agentic planning, codebase scale, evidence debugging, data/SQL, quantitative,
  specification ambiguity, calibration/abstention, incidents, security.
- All 5,200 records are `unverified` and `verification.status: "not_executed"`;
  tool results are simulated (`meta.simulated: true`).
- The corpus is complete: Kimi completed W10-S02/W10-S03, and Hermes completed
  the final W11-S01/W11-S02 shards.
- Files: `train.jsonl`, `train.parquet` (complex fields JSON-serialized),
  `stats.json`, `dataset_info.json`, `checksums.sha256`, `README.md`, `LICENSE`.

## Repository layout

```
datasets/
├── README.md
├── v1/          # released legacy SFT
└── v2/          # released trajectory-v1
docs/
├── DATASETS.md  # this file
├── SCHEMA.md
├── TRAINING.md
└── PROVENANCE.md
notebooks/
├── 01_...environment_check.ipynb
└── 02_...qlora_sft.ipynb
scripts/
├── release_build_v1.py
├── release_build_v2.py
└── validate_release.py
archive/
└── phase2-human-pipeline/   # old, unused pilot design
```

## Integrity

- Every release ships `checksums.sha256`; verify from the version directory with
  `sha256sum -c checksums.sha256`.
- v1 has 5,800 unique IDs and 5,800 unique prompts.
- v2 has 5,200 unique IDs and 5,200 unique prompts; the full-corpus duplicate
  scan is clean at the 0.20 shingle threshold.
- `scripts/validate_release.py` checks counts, IDs, required fields, teacher
  name and checksums without a GPU.
