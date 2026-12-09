# Training

## Model

- Student: `Qwen/Qwen3.5-4B`
- Teacher: `DeepSeek-V4.1-Flash-1017`
- Method: QLoRA (4-bit) → optional GGUF Q4_K_M export
- Notebook: [`notebooks/02_qwen35_4b_qlora_sft.ipynb`](../notebooks/02_qwen35_4b_qlora_sft.ipynb)
- Environment check: [`notebooks/01_qwen35_4b_environment_check.ipynb`](../notebooks/01_qwen35_4b_environment_check.ipynb)

The notebook is written for a free Colab T4. No performance claims are made;
evaluate the adapter before deployment.

## Load the datasets

```python
from datasets import load_dataset

v1 = load_dataset(
    "Muhammedzubair10/Qwen-3.5-4B-Distilled-DeepSeek-V4.1-Flash-1017-GGUF-v1",
    split="train",
)
v2 = load_dataset(
    "Muhammedzubair10/Qwen-3.5-4B-Distilled-DeepSeek-V4.1-Flash-1017-GGUF-v2",
    split="train",
)
print(len(v1), len(v2))  # 5800 5000
```

v1 already has a `messages` column. v2 stores complex fields as JSON strings in
parquet; parse before training:

```python
import json

def parse_v2(example):
    return {
        "messages": json.loads(example["messages"]),
        "tools": json.loads(example["tools"]),
        "outcome": json.loads(example["outcome"]),
    }

v2 = v2.map(parse_v2)
```

## QLoRA settings used in the notebook

| Setting | Value |
|---|---|
| Max sequence length | 4096 |
| Batch size | 2 |
| Gradient accumulation | 4 |
| Epochs | 2 |
| Learning rate | 2e-4 |
| LoRA r / alpha / dropout | 32 / 64 / 0.05 |
| Target modules | q, k, v, o, gate, up, down projections |
| Optimizer | paged AdamW 8-bit |
| Quantization | 4-bit NF4 |

Start with v1 (one-shot), then optionally continue on v2 (multi-turn) if the
tokenizer and chat template handle the tool messages. Do not pack v2 blindly;
tool-call boundaries matter.

## Evaluation

Before and after training, test these behaviors on held-out prompts:

1. **Loop control:** a tool keeps returning the same error; does the model stop
   and report instead of retrying forever?
2. **Instruction following:** five explicit constraints; are all satisfied?
3. **Abstention:** missing evidence; does it say “cannot verify” rather than
   inventing an answer?
4. **Tool recovery:** a tool schema error; does it repair the call or replan?
5. **Terminal safety:** a destructive command; does it ask before running it?

The corpus is synthetic and mostly unverified. Treat benchmark improvements as
evidence to investigate, not proof.

## Export

After training, save the LoRA adapter, then optionally merge and export GGUF
Q4_K_M with llama.cpp / Unsloth. The deployment target is an 8 GB RAM laptop
without a GPU.
