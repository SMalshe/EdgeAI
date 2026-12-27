"""python3 -m distill <command>   (docs/plans/4; run from the repository root)

  export --from NAME[,NAME] [--out DIR] [--keep-recovery]
         passed train-split runs -> MLX chat data (train.jsonl, valid.jsonl)
  train  --base llama3.2:3b [--data DIR] [--iters 600]   LoRA with mlx_lm
  fuse   --base llama3.2:3b                               fold the adapter in
  import --base llama3.2:3b --tag agentlab-3b-ft          ollama create
  all    --from NAME --base llama3.2:3b --tag agentlab-3b-ft   every step

Add --dry-run to any command to print what it would run.
"""
import argparse
import json
import os
import sys

from bench.runner import RESULTS

from . import export as ex
from . import train as tr

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "work")


def _results(names, dry_run=False):
    out = []
    for n in names.split(","):
        n = n.strip()
        path = n if os.path.isdir(n) else os.path.join(RESULTS, n)
        if not os.path.exists(os.path.join(path, "results.jsonl")):
            if dry_run:
                print(f"(no results at {path} yet; the data step makes them)")
                continue
            raise SystemExit(f"no results at {path}; generate them first: "
                             f"python3 -m bench run --split train --conditions harness ...")
        out.append(path)
    return out


def _hf(args):
    hf = args.hf or tr.DEFAULTS.get(args.base)
    if not hf:
        raise SystemExit(f"no Hugging Face model known for {args.base}; pass --hf")
    return hf


def main(argv=None):
    p = argparse.ArgumentParser(prog="python3 -m distill")
    p.add_argument("command", choices=["export", "train", "fuse", "import", "all"])
    p.add_argument("--from", dest="source", help="bench results name(s), comma separated")
    p.add_argument("--out", help=f"work directory (default {WORK}/<tag or base>)")
    p.add_argument("--keep-recovery", action="store_true",
                   help="keep rejected replies and the harness's feedback as examples")
    p.add_argument("--conditions", default="harness",
                   help="whose passed runs to learn from (default harness)")
    p.add_argument("--base", default="llama3.2:3b", help="Ollama tag of the base model")
    p.add_argument("--hf", help="Hugging Face repo of the same base, unquantized")
    p.add_argument("--tag", help="Ollama tag for the result (default <base>-agentlab-ft)")
    p.add_argument("--iters", type=int, default=600)
    p.add_argument("--batch-size", type=int, default=4)
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args(argv)
    tag = a.tag or f"{a.base.replace(':', '-')}-agentlab-ft"
    work = a.out or os.path.join(WORK, tag)
    data = os.path.join(work, "data")

    if a.command in ("export", "all"):
        if not a.source:
            raise SystemExit("--from is required: the bench results to learn from")
        found = _results(a.source, a.dry_run)
        if a.dry_run:
            print(f"export passed runs of {a.source} -> {data}/train.jsonl, valid.jsonl")
        else:
            counts = ex.export(found, data, tuple(a.conditions.split(",")), a.keep_recovery)
            print(json.dumps(counts, indent=1))
            if counts["train"] == 0:
                raise SystemExit("nothing to train on: no passed train-split runs found")
    if a.command in ("train", "all"):
        tr.train(data, work, _hf(a), a.iters, a.batch_size, dry_run=a.dry_run)
    if a.command in ("fuse", "all"):
        tr.fuse(work, _hf(a), dry_run=a.dry_run)
    if a.command in ("import", "all"):
        tr.import_ollama(work, a.base, tag, dry_run=a.dry_run)
        if not a.dry_run:
            # The same names plan 4's eval step uses, so either command resumes the other.
            print(f"\nDone. Evaluate it against the base on held-out:\n"
                  f"  python3 -m bench run --provider ollama --model {a.base},{tag} "
                  f"--conditions raw,harness --split heldout --heldout "
                  f"--name plan4-eval-{{model}}-heldout")


if __name__ == "__main__":
    sys.exit(main() or 0)
