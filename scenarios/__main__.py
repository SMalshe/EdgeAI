"""python3 -m scenarios <command>   (run from the repository root, no model needed)

  audit [--per-family N]   prove every family is solvable, strict and repeatable
  splits                   which families train, tune, calibrate and test
  show FAMILY [SEED]       one scenario: request, inbox, outcomes, reference steps
"""
import argparse
import json
import os
import sys

from .audit import AUDIT, audit, source_hash
from .core import FAMILIES, make
from .splits import manifest, split_of


def main(argv=None):
    p = argparse.ArgumentParser(prog="python3 -m scenarios", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["audit", "splits", "show"])
    p.add_argument("family", nargs="?")
    p.add_argument("seed", nargs="?", type=int, default=0)
    p.add_argument("--per-family", type=int, default=6)
    p.add_argument("--workers", type=int, default=max(1, min(6, (os.cpu_count() or 2) - 2)))
    a = p.parse_args(argv)
    if a.command == "splits":
        print(json.dumps(manifest(), indent=1))
    elif a.command == "show":
        if a.family not in FAMILIES:
            raise SystemExit(f"families: {', '.join(sorted(FAMILIES))}")
        t = make(a.family, a.seed, split_of()[a.family])
        print(json.dumps(t.spec(), indent=1, default=str))
    else:
        r = audit(a.per_family, a.workers)
        for tid, what, why in r["problems"]:
            print(f"{tid}: {what}: {why}")
        with open(AUDIT, "w", encoding="utf-8") as f:
            json.dump({**r, "problems": len(r["problems"]), "source": source_hash()}, f, indent=1)
        print(f"{r['scenarios']} scenarios from {r['families']} families, {r['sabotaged_runs']} "
              f"sabotaged runs, {len(r['problems'])} problem(s)")
        return 1 if r["problems"] else 0


if __name__ == "__main__":
    sys.exit(main() or 0)
