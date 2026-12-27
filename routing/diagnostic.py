"""The oracle experiment: is showing fewer tools worth anything at all?

These routers read the reference policy and the simulator, which no deployable
router can. They exist to answer one question before any training is paid for:
with the BEST possible selection, does a model do better than with everything?

  oracle  exactly the tools that move the task forward from the current world
  random  the same NUMBER of tools, chosen at random. If this does as well as
          the oracle, the benefit was a shorter prompt, not a better choice.

They need a scenario (scenarios/), whose reference policy still works after the
model has gone off the expected path. bench.runner binds them to each run.
"""
import random

from scenarios.core import Reference


class _Diagnostic:
    """Base for routers that peek at the answer. For experiments only, never the app."""
    probabilistic = False
    diagnostic = True

    def __init__(self):
        self.ref = self.world = None

    def bind(self, task, world):
        """Attach the task and its live office; scenario tasks only."""
        if "steps" not in task.expect:
            raise ValueError(f"{task.id} has no reference policy; the oracle conditions run on the "
                             f"scenario splits only (--split sc-val)")
        self.ref, self.world, self.task = Reference(task), world, task

    def useful(self, names):
        """The tools that would really help from here."""
        f = self.ref.frontier(self.world)
        return [n for n in f.tools if n in names]


class Oracle(_Diagnostic):
    """Shows exactly the useful tools: the best any router could do."""
    kind = "oracle"

    def scores(self, view, names):
        useful = self.useful(names)
        # Nothing left to do, or nothing can help: no domain tool, only the
        # controls. One zero score keeps the result valid and shows nothing.
        return {n: float(n in useful) for n in names}


class MatchedRandom(_Diagnostic):
    """Shows as many tools as the oracle, at random: is it the choice that helps, or only the
    shorter list?"""
    kind = "random"

    def scores(self, view, names):
        k = len(self.useful(names))
        rng = random.Random(f"{self.task.id}:{view.step}")
        chosen = set(rng.sample(sorted(names), k))
        return {n: float(n in chosen) for n in names}
