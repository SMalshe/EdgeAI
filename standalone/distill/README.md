# distill

Fine-tunes a small model on the harness's own passed runs
([future plan 4](../../future%20plans/4%20-%20Distil%20the%20harness%20into%20the%20model.md)).
The plan runs all of it; these are the pieces. Nothing here has been run yet.

```bash
cd standalone
python3 -m bench plan 4 --dry-run             # everything, with what is missing
python3 -m bench plan 4 --step data           # 1. make the training runs
python3 -m bench plan 4 --step train          # 2. export, train, fuse, import
python3 -m bench plan 4 --step eval           # 3. test on held-out tasks
python3 -m bench plan 4 --step summary        # 4. one table
```

## What it needs

- A Mac with Apple silicon. MLX trains on nothing else.
- `python3 -m pip install mlx-lm`, into the same Python that runs `bench`.
- A recent Ollama, running, with `llama3.2:3b` and `llama3.1:8b` pulled. The import
  uses `ollama create` on a folder of safetensors with `--quantize`.
- About 22 GB of free disk: 6.4 GB for the base model
  (`mlx-community/Llama-3.2-3B-Instruct-bf16`, downloaded from Hugging Face the
  first time, no account needed), as much again for the fused copy, and Ollama's
  own copies while it imports.
- Memory and time are not known yet. `mlx_lm` prints both within the first
  minute. If it runs out of memory, use `distill train --batch-size 2` or 1.

## The steps

| Command | What it does | Writes |
|---|---|---|
| `distill export --from NAME` | Keeps runs the grader passed, from the train split only. Drops the model's mistakes and the harness's corrections (`--keep-recovery` keeps them) | `data/train.jsonl`, `data/valid.jsonl` |
| `distill train` | LoRA with `mlx_lm.lora`, 600 iterations, loss on the replies only | `adapters/` |
| `distill fuse` | Folds the adapter into the base weights | `fused/` |
| `distill import` | `ollama create` with the base tag's own template, quantized to q4_K_M | `Modelfile`, and the Ollama tag |
| `distill all --from NAME` | All four | |

Outputs go to `distill/work/<tag>/`, which git ignores. Once the tag is imported,
`fused/` can be deleted. `--dry-run` on any command prints what it would run.

Run alone, give every step the same `--tag` as plan 4
(`--tag llama3.2-3b-agentlab-ft`) so they share a folder. `--base` and `--hf`
choose another model.

## Whose runs it learns from

The model named in the `data` step: gpt-oss-20b on Groq (the default), or
`llama3.1:8b` with `--provider ollama`. That changes what the result means. With
gpt-oss-20b the 3B is learning from a bigger model as well as from the harness.

Check the Llama licence before publishing any weights.
