"""The graded baselines must not move while things are built next to them.

Scripted models play one task per family (and, in a second pass, make a mess of
it) under `raw` and `harness`; every request either would send, and every
outcome, is hashed and compared with baseline_frozen.json. If this fails, an
edit changed what the baseline model sees, and every earlier number stops being
comparable. If that was the intention, say so and freeze again:

  python3 -m tests.test_baseline_frozen --freeze
"""
import hashlib
import json
import os
import sys
import unittest

from bench import conditions
from bench.runner import run_one
from bench.tasks import FAMILIES, suite

if __name__ == "__main__" and not __package__:
    from scripted import fingerprint_player
else:
    from .scripted import fingerprint_player

FROZEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "baseline_frozen.json")
CONDITIONS = ("raw", "harness")


def fingerprint():
    out = {}
    for task in [t for t in suite("all") if t.seed in (0, 100)]:
        for name in CONDITIONS:
            h = hashlib.sha256()
            for messy in (False, True):
                llm = fingerprint_player(*FAMILIES[task.family].oracle(task), messy)
                rec, _ = run_one(task, conditions.get(name), "llama3.1:8b", 20, llm)
                h.update(json.dumps([llm.h.hexdigest(), rec["passed"], rec["calls"], rec["fired"], rec["reasons"]],
                                    sort_keys=True).encode())
            out[f"{task.id} {name}"] = h.hexdigest()[:20]
    return out


class TestBaselineFrozen(unittest.TestCase):
    def test_every_request_is_what_it_was(self):
        with open(FROZEN, encoding="utf-8") as f:
            was = json.load(f)
        now = fingerprint()
        self.assertEqual(set(was), set(now))
        moved = [k for k in was if was[k] != now[k]]
        self.assertEqual(moved, [], "the baseline changed; see the top of this file")


if __name__ == "__main__":
    if "--freeze" in sys.argv:
        with open(FROZEN, "w", encoding="utf-8") as f:
            json.dump(fingerprint(), f, indent=0, sort_keys=True)
        print(f"froze {FROZEN}")
    else:
        unittest.main()
