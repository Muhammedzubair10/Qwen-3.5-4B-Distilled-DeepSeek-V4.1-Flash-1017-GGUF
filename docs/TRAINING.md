# Training

## Model

- Student: `Qwen/Qwen3.5-4B`
- Teacher: `DeepSeek-V4.1-Flash-1017`
- Method: QLoRA (4-bit) → optional GGUF Q4_K_M export
- Notebook: [`notebooks/02_qwen35_4b_qlora_sft.ipynb`](../notebooks/02_qwen35_4b_qlora_sft.ipynb)
- 0.8B full-FT pilot: [`notebooks/03_qwen35_08b_fullft_pilot_200.ipynb`](../notebooks/03_qwen35_08b_fullft_pilot_200.ipynb)
- Environment check: [`notebooks/01_qwen35_4b_environment_check.ipynb`](../notebooks/01_qwen35_4b_environment_check.ipynb)

Qwen3.5-4B is a multimodal `ConditionalGeneration` checkpoint. The notebook uses
`FastVisionModel` and sets `finetune_vision_layers=False`, so the vision tower is
frozen and only the language layers receive LoRA adapters. This is text-only SFT
on a multimodal base, not vision fine-tuning.

The 4B notebook is written for a free Colab T4. The 0.8B pilot is written for
Kaggle T4; it saves to `/kaggle/working` and downloads the final model to local
`D:`. No performance claims are made; evaluate the adapter before deployment.

## Load the datasets

```python
from datasets import load_dataset

v1 = load_dataset(
    "Muhammedzubair10/DeepSeek-V4.1-Flash-1017-v1-5800ex",
    split="train",
)
v2 = load_dataset(
    "Muhammedzubair10/DeepSeek-V4.1-Flash-1017-v2-5200ex",
    split="train",
)
print(len(v1), len(v2))  # 5800 5200
```

The v1 parquet has a `messages` column; the v1 JSONL stores `user_prompt` and
`assistant_response` and must be converted to two chat messages. v2 stores
complex fields as JSON strings in parquet; the notebook parses them before
applying the chat template. If you load
v2 manually, parse `messages` and `tools` the same way:

```python
import json

def parse_v2(example):
    return {
        "messages": json.loads(example["messages"]),
        "tools": json.loads(example["tools"]),
    }

v2 = v2.map(parse_v2)
```

The notebook keeps every tool-call `arguments` value as an object. The Qwen3.5
chat template iterates those arguments as key/value pairs; a JSON-string
argument is parsed back to an object before rendering. Records longer than the
configured context are dropped, not truncated, so the final assistant answer is
never cut off.

Measured with the Qwen3.5 tokenizer at 6,144 tokens: **24 of 5,800 v1 records
(0.4%)** and **0 of 5,200 v2 records** exceed the limit. At 8,192 tokens, no v1
record is dropped. The notebook reports the actual drop count at runtime.

Actual token budget for the full 16,000-record mix:

| Corpus | Records | Mean tokens | p90 | Total tokens |
|---|---:|---:|---:|---:|
| v1 legacy | 5,800 | 1,724 | 3,095 | 9,998,520 |
| v2 trajectories | 5,200 | 1,388 | 2,186 | 7,216,478 |
| v3 trajectories | 5,000 | ~2,274 | 3,505 | ~11,370,000 |
| **Total** | **16,000** | **~1,787** | — | **~28,585,000** |

Two epochs are about **57.2M training tokens**. This is 3.5× the 16.4M estimate
you get from a 512-token average. Use these numbers for time and cost planning,
not a per-example guess.

Context-length trade-off across all 16,000 records: 2,048 drops **29.7%**, 4,096
drops **2.7%**, 6,144 drops **0.2%**, and 8,192 drops **0.02%**. 4,096 is the
minimum practical context; use 6,144 if memory allows.

v3 adds three packaging constraints:

- **511 `developer` messages.** Qwen3.5 supports only `system`, `user`,
  `assistant`, and `tool`. The notebook merges `developer` content into the
  leading system message at render time. Do not rewrite the records for this.
- **`TRJ-9410` has no `user` message.** The chat template cannot render it. It is
  assigned to Kimi in the v3 fix handover and must be fixed before v3 training.
- **Longest record is 13,677 tokens.** At 6,144, 15 v3 records are dropped; at
  8,192, 3 are dropped. The final answer is never truncated.

## QLoRA settings used in the notebook

| Setting | Value |
|---|---|
| Max sequence length | 6144 |
| Batch size | 1 |
| Gradient accumulation | 8 (effective batch 8) |
| Epochs | 2 |
| Learning rate | 2e-4 |
| LoRA r / alpha / dropout | 32 / 64 / 0.05 |
| Target modules | language attention and MLP layers; vision tower frozen |
| Optimizer | paged AdamW 8-bit |
| Quantization | 4-bit NF4 |
| Checkpoint interval | every 50 steps, 3 kept |
| Checkpoint location | Google Drive |

Run the corpora in order: **v1 → v2 → v3 → v4**. They are one interconnected
curriculum; do not train v3 or v4 in isolation. If compute is limited, train
v1+v2 before adding v3, and keep each stage adapter separate.

To continue a stage from the previous adapter, set `ADAPTER_DIR` to the previous
stage output; leave it empty to train from the base model.

## Loss masking

The 0.8B pilot uses a completion-only collator for v1 one-shot records: prompt
tokens are masked and only the assistant answer contributes to the loss.

The current 4B notebook trains on full text. Before the 16k run, replace that
with an assistant-only mask that keeps every assistant turn and masks all
`system`, `user`, and `tool` tokens. Training on tool results teaches the model
to invent observations, which is the failure this corpus is meant to prevent.

For v2/v3 multi-turn records, the v1 completion-only collator is not sufficient;
it would train only the final assistant message. Use a message-boundary mask.

## Checkpoint and resume

`OUTPUT_DIR` is on Google Drive, not `/content`. That is what makes resume work
after a Colab disconnect: `/content` is destroyed, Drive is not.

The trainer writes `checkpoint-50`, `checkpoint-100`, and so on, and keeps the
three most recent. On restart, run the notebook from the top. The config cell
recomputes `OUTPUT_DIR`, and the training cell calls `get_last_checkpoint()` and
then `trainer.train(resume_from_checkpoint=...)`. If no checkpoint exists, it
starts from step 0.

Do not change `MAX_SEQ_LENGTH`, `BATCH_SIZE`, or `GRAD_ACCUM` in the middle of a
run; the optimizer and scheduler state in the checkpoint assume the old values.

## Why QLoRA rather than LoRA

A 16-bit LoRA run needs the full 4B base in memory. At 6,144 tokens, a free T4
does not have enough headroom for that plus activations. QLoRA stores the frozen
base in 4-bit NF4 and trains 16-bit LoRA adapters, which fits the T4 and keeps
the adapter portable. The trade-off is quantization noise in the frozen base;
evaluate the adapter against the same prompts before and after training.

## DPO after SFT

DPO is a separate stage after SFT, not a replacement for it. The SFT adapter
teaches the desired behavior; DPO then shifts probability toward preferred
answers and away from rejected ones.

No API key is required to build the preference pairs. They can be derived
deterministically from the released corpus: chosen = the gold assistant answer,
rejected = a controlled corruption such as a truncated final answer, a removed
tool result, a missing ledger, or an unsupported completion claim. Generating
new rejected answers with a teacher model would require an API key, but that is
optional.

DPO needs `(prompt, chosen, rejected)` triples. The prompt is the system/user
prefix; chosen and rejected are two candidate assistant answers. For v1 this is
one-shot. For v2, keep the tool-call prefix identical and vary only the final
answer so the preference signal is about the decision, not about tool syntax.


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
