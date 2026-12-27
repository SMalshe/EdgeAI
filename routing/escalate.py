"""A small model that can hand a stuck step to a bigger one.

A drop-in for harness.llm.LLM. The harness already keeps all of a run's state
itself - conversation, receipts, tools, budget - so switching models is only a
matter of who answers the next call; each server applies its own model's chat
template. agent.py calls on_state() with the same StateView the router gets.

Tools before models: injection's fallback widens the tool set at two stalled
replies, and this waits for a third, so a missing tool is not mistaken for a
model that is too small.

  step            the bigger model answers one call, then control returns
  until_progress  it keeps going until something new comes back
  permanent       it finishes the run

These are rules to be measured. outcome.py is what would replace them.
"""
from collections import Counter
from dataclasses import dataclass



@dataclass(frozen=True)
class Rules:
    """When to hand over to the bigger model, and when to hand back."""
    mode: str = "until_progress"
    stall: int = 3
    max_switches: int = 4                # changes of model per run, each way counted

    def __post_init__(self):
        if self.mode not in ("step", "until_progress", "permanent"):
            raise ValueError(f"unknown mode {self.mode!r}")


class Escalator:
    """Looks like one model to the agent loop, and switches between two underneath."""

    def __init__(self, small, big, rules=None):
        self.small, self.big, self.rules = small, big, rules or Rules()
        self.active = small
        self.switches = []               # [{"step", "to", "why"}]
        self.by_model = Counter()
        self._asked = 0                  # big-model calls since it took over

    model = property(lambda self: self.small.model)
    calls = property(lambda self: self.small.calls + self.big.calls)
    prompt_tokens = property(lambda self: self.small.prompt_tokens + self.big.prompt_tokens)
    output_tokens = property(lambda self: self.small.output_tokens + self.big.output_tokens)
    wall = property(lambda self: self.small.wall + self.big.wall)
    last_timing = property(lambda self: getattr(self.active, "last_timing", None))

    def on_state(self, view):
        """Before each step: switch up if the run is stalled, or back if it is time."""
        if self.active is self.small:
            # A switch up is only allowed if there is one left to come back with.
            room = len(self.switches) + (self.rules.mode != "permanent") < self.rules.max_switches
            if view.stalled >= self.rules.stall and room:
                self._switch(self.big, view, f"stalled {view.stalled}")
        elif self.rules.mode == "step" and self._asked >= 1:
            self._switch(self.small, view, "one step done")
        elif self.rules.mode == "until_progress" and self._asked and view.stalled == 0:
            self._switch(self.small, view, "progress")

    def _switch(self, to, view, why):
        """Change model, and record when and why."""
        self.active, self._asked = to, 0
        self.switches.append({"step": view.step, "to": to.model, "why": why})

    def _count(self):
        """Count a call against the model that is active."""
        self.by_model[self.active.model] += 1
        self._asked += self.active is self.big

    def chat(self, messages, **kw):
        self._count()
        return self.active.chat(messages, **kw)

    def chat_tools(self, messages, tools, **kw):
        self._count()
        return self.active.chat_tools(messages, tools, **kw)

    def resident_bytes(self):
        return self.active.resident_bytes() if hasattr(self.active, "resident_bytes") else None
