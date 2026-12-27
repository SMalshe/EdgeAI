"""LoRA fine-tuning with MLX on Apple silicon, and import into Ollama.

Three steps, each a plain command so it can be run, inspected or rerun alone:

  train     mlx_lm.lora on the exported data, loss on the replies only
  fuse      fold the adapter into the base weights
  import    `ollama create` a new tag from the fused weights, with the base
            tag's own chat template and parameters, quantized to q4_K_M

The base must be an unquantized Hugging Face model (fusing into 4-bit weights
loses the adapter's precision); the Ollama import quantizes at the end. Ollama
loads adapters at model creation, not per request, so the result ships as its
own tag - which is what model_router's "adapter" slot expects.

Every command is printed before it runs; dry_run prints only.
"""
import importlib.util
import os
import shlex
import subprocess
import sys

DEFAULTS = {
    "llama3.2:3b": "mlx-community/Llama-3.2-3B-Instruct-bf16",
    "llama3.1:8b": "mlx-community/Meta-Llama-3.1-8B-Instruct-bf16",
    "llama3.2:1b": "mlx-community/Llama-3.2-1B-Instruct-bf16",
}


def _run(cmd, dry_run, **kw):
    print("$ " + " ".join(shlex.quote(c) for c in cmd), flush=True)
    if dry_run:
        return ""
    return subprocess.run(cmd, check=True, text=True, **kw).stdout


# mlx_lm cuts an example at 2048 tokens by default, and cuts the end off: that is
# the reply, the only part the loss is on. The harness's system prompt and tool
# docs alone are over 1000, so a few tool results would lose it.
MAX_SEQ_LENGTH = 4096


def train(data_dir, out_dir, hf_model, iters=600, batch_size=4, lr=1e-5, layers=16,
          dry_run=False):
    if not dry_run and importlib.util.find_spec("mlx_lm") is None:
        raise SystemExit(f"mlx-lm is not installed in this Python. Install it with:\n"
                         f"  {sys.executable} -m pip install mlx-lm")
    return _run([sys.executable, "-m", "mlx_lm.lora", "--model", hf_model, "--train",
                 "--data", data_dir, "--iters", str(iters), "--batch-size", str(batch_size),
                 "--learning-rate", str(lr), "--num-layers", str(layers), "--mask-prompt",
                 "--max-seq-length", str(MAX_SEQ_LENGTH),
                 "--adapter-path", os.path.join(out_dir, "adapters")], dry_run)


def fuse(out_dir, hf_model, dry_run=False):
    return _run([sys.executable, "-m", "mlx_lm.fuse", "--model", hf_model,
                 "--adapter-path", os.path.join(out_dir, "adapters"),
                 "--save-path", os.path.join(out_dir, "fused")], dry_run)


def modelfile(base_modelfile, fused_dir):
    """The base tag's Modelfile with its weights swapped for the fused ones:
    same template, same stop tokens, same parameters."""
    lines = [f"FROM {os.path.abspath(fused_dir)}"]
    lines += [line for line in base_modelfile.splitlines()
              if not line.startswith("FROM ") and not line.startswith("#")]
    return "\n".join(lines) + "\n"


def import_ollama(out_dir, base_tag, new_tag, quantize="q4_K_M", dry_run=False):
    base = _run(["ollama", "show", "--modelfile", base_tag], dry_run, capture_output=True)
    path = os.path.join(out_dir, "Modelfile")
    if not dry_run:
        with open(path, "w", encoding="utf-8") as f:
            f.write(modelfile(base, os.path.join(out_dir, "fused")))
    return _run(["ollama", "create", new_tag, "-f", path, "--quantize", quantize], dry_run)
