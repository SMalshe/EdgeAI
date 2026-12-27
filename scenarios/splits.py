"""Which families train, tune, calibrate and test. Decided here, before any
trajectory exists, so nothing derived from a scenario - a repetition, a
paraphrase, a cloned state, a recovery - can end up on both sides.

  sc-train   60% of families, and all of families_train.py: router training, teacher runs, recovery
  sc-val     15%               early stopping, model choice, live development runs
  sc-cal     10%               temperature and threshold only
  sc-seen    training families, seeds never used for training: familiar work
  sc-test    15%               families nothing has ever been fitted to: novel work

sc-seen and sc-test are final: a live run needs --heldout and is logged.
"""
import random

from .core import FAMILIES, GENERATOR_VERSION, make
from . import families as _families, families_train as _more  # noqa: F401  (they register themselves)

SHARES = (("sc-val", 0.15), ("sc-cal", 0.10), ("sc-test", 0.15))
FINAL = ("sc-seen", "sc-test")
SEEN_FROM = 5000                 # training never goes this high

# How many seeds per family suite() hands to a LIVE run. Offline data
# generation takes as many as it is asked for.
LIVE_SEEDS = {"sc-train": 40, "sc-val": 12, "sc-cal": 12, "sc-seen": 3, "sc-test": 12}


def tools_of(name, seeds=12):
    """Every tool a family's reference can call, over its branches."""
    out = set()
    for s in range(seeds):
        for st in make(name, s).expect["steps"]:
            out |= {st["tool"]} | {a["tool"] for a in st["alts"]}
    return out


def assign():
    """{family: split}. A seeded shuffle, retried until the training families
    cover every tool any family uses and every final split has a multi-domain
    family: a router cannot be asked about a class it never saw, and a test
    without long tasks tests little."""
    # Families written later only train, and take no part in the draw, so adding
    # one can never move another between splits.
    extra = {n: "sc-train" for n, f in FAMILIES.items() if f.train_only}
    names = sorted(set(FAMILIES) - set(extra))
    tools = {n: tools_of(n) for n in names}
    every = set().union(*tools.values())
    for attempt in range(10_000):
        order = random.Random(f"split:{GENERATOR_VERSION}:{attempt}").sample(names, len(names))
        out = {}
        for split, share in SHARES:
            for _ in range(max(3, round(share * len(names)))):
                out[order.pop()] = split
        train = set().union(*(tools[n] for n in order))
        mixed = all(any(FAMILIES[n].domain == "cross" for n, s in out.items() if s == split)
                    for split, _ in SHARES)
        if train == every and mixed:
            return {**{n: "sc-train" for n in order}, **out, **extra}
    raise RuntimeError("no assignment covers every tool in training")


_ASSIGNED = None


def split_of():
    global _ASSIGNED
    if _ASSIGNED is None:
        _ASSIGNED = assign()
    return dict(_ASSIGNED)


def scenarios(split, per_family, start=0):
    """Seed-major, so taking the first N takes every family alike."""
    pool = "sc-train" if split == "sc-seen" else split
    base = SEEN_FROM if split == "sc-seen" else 0
    names = sorted(n for n, s in split_of().items() if s == pool)
    if not names:
        raise KeyError(f"unknown scenario split {split!r}")
    if split == "sc-train" and start + per_family > SEEN_FROM:
        raise ValueError(f"training seeds must stay below {SEEN_FROM}")
    return [make(n, base + s, split) for s in range(start, start + per_family) for n in names]


def suite(split):
    return scenarios(split, LIVE_SEEDS[split])


def manifest():
    by = {}
    for name, split in sorted(split_of().items()):
        by.setdefault(split, []).append(name)
    return {"generator_version": GENERATOR_VERSION, "families": by, "seen_from": SEEN_FROM}
