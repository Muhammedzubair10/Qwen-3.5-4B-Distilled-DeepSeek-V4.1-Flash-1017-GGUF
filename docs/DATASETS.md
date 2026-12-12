# Datasets

This repository publishes four separate SFT corpora for distilling
**DeepSeek-V4.1-Flash-1017** into **Qwen 3.5 4B**. They use different schemas and
should not be mixed blindly.

| Version | Directory | Hugging Face | Records | Status |
|---|---|---|---:|---|
| **v1** | [`datasets/v1/`](../datasets/v1) | [`...-v1-5800ex`](https://huggingface.co/datasets/Muhammedzubair10/DeepSeek-V4.1-Flash-1017-v1-5800ex) | **5,800** | Released |
| **v2** | [`datasets/v2/`](../datasets/v2) | [`...-v2-5200ex`](https://huggingface.co/datasets/Muhammedzubair10/DeepSeek-V4.1-Flash-1017-v2-5200ex) | **5,200** | Released |
| **v3** | [`datasets/v3/`](../datasets/v3) | [`...-v3-5000ex`](https://huggingface.co/datasets/Muhammedzubair10/DeepSeek-V4.1-Flash-1017-v3-5000ex) | **5,000** | Released |
| **v4** | [`datasets/v4/`](../datasets/v4) | [`...-v4-3000ex`](https://huggingface.co/datasets/Muhammedzubair10/DeepSeek-V4.1-Flash-1017-v4-3000ex) | **3,000** | Released |

Hugging Face collection: [https://huggingface.co/collections/Muhammedzubair10/qwen-35-4b-distilled-corpora-6b1d31540a6b14db7fc97455](https://huggingface.co/collections/Muhammedzubair10/qwen-35-4b-distilled-corpora-6b1d31540a6b14db7fc97455)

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

## v3 — trajectory-v1, new categories

- 5,000 records, IDs `TRJ-5201`–`TRJ-10200`.
- 12 categories: instruction hierarchy, repo-change execution, tool-contract
  repair, long-horizon orchestration, code review, test synthesis, security
  boundary, incident command, data integrity, concurrency, handoff, measurement
  design.
- 511 records contain a `developer` message. Merge it into the leading system
  message before applying the Qwen3.5 chat template.
- Known hard semantic defects were repaired and re-checked on 2026-12-12.
  0 validation errors; 0 near duplicates at 0.20, worst 0.1957.
- All records are `unverified`; tool results are simulated.

## v4 — trajectory-v1, clarification and delegation

- 3,000 records, IDs `TRJ-11001`–`TRJ-14000`.
- 7 categories: clarification boundary, self-verification, requirement change,
  agent delegation, environment recovery, context/memory management, large-scale
  refactor.
- Structural, provenance, dedup and fabrication gates pass: 0 validation
  errors; 0 near duplicates at 0.20, worst 0.1017.
- **Structural-gated only:** no line-by-line semantic audit has been run on v4.
- All records are `unverified`; tool results are simulated.

## Repository layout

```
datasets/
├── README.md
├── v1/          # released legacy SFT
├── v2/          # released trajectory-v1
├── v3/          # released trajectory-v1, new categories
└── v4/          # released trajectory-v1, clarification/delegation
docs/
├── DATASETS.md  # this file
├── SCHEMA.md
├── TRAINING.md
└── PROVENANCE.md
notebooks/
├── 01_...environment_check.ipynb
├── 02_...qlora_sft.ipynb
└── 03_...fullft_pilot_200.ipynb
scripts/
├── release_build_v1.py
├── release_build_v2.py
├── release_build_trajectory.py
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
- v3 has 5,000 unique IDs and prompts; 0 validation errors; worst duplicate
  overlap 0.1957.
- v4 has 3,000 unique IDs and prompts; 0 validation errors; worst duplicate
  overlap 0.1017.
- `scripts/validate_release.py` checks counts, IDs, required fields, teacher
  name and checksums without a GPU.
