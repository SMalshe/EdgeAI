"""What a run will cost, worked out without a model.

A scripted agent that always makes the right call plays one task per family
through each condition, and every request it would have sent is counted. That
is a floor: a real model takes wrong turns. SLACK scales it to something
closer to what to expect, and is a guess until real runs replace it (every
run records its own calls and tokens).

Tokens are characters / 4, the usual rough rate for English and JSON.
"""
import functools
import json

from . import conditions
from .tasks import family_of, suite

SLACK = 1.5
THINKING = 150          # output tokens a reasoning model spends per call at low effort: a guess


class Player:
    """The oracle, speaking through whichever interface a condition uses."""

    def __init__(self, script, answer):
        self.script = list(script) + [("done", {"summary": answer})]
        self.i = 0
        self.calls = self.prompt_tokens = self.output_tokens = 0
        self.wall = 0.0

    def _count(self, sent, reply):
        """Add one call to the totals, at about four characters a token."""
        self.calls += 1
        self.prompt_tokens += len(json.dumps(sent, ensure_ascii=False)) // 4
        self.output_tokens += len(reply) // 4
        return reply

    def _step(self, advance=True):
        """The next scripted tool call; the last one repeats."""
        step = self.script[min(self.i, len(self.script) - 1)]
        self.i += advance
        return step

    def chat(self, messages, force_json=False, num_predict=700, role=None,
             keep_alive=None, schema=None):
        """Answer as a perfect agent would, in whatever shape was asked for."""
        props = (schema or {}).get("properties") or {}
        if role == "router":
            reply = {"steps": [{"tool": t, "what": "the next step"} for t, _ in self.script]}
        elif role == "verifier":
            reply = {"complete": True, "missing": "", "unrequested": "", "requested": True,
                     "reason": "asked for"}
        elif schema is not None and "anyOf" not in schema and "tool" not in props:
            reply = self._step()[1]                          # two_step: the arguments
        elif "tool" in props and "args" not in props:
            reply = {"thought": "the next step", "tool": self._step(advance=False)[0]}
        else:
            tool, args = self._step()
            reply = {"thought": "the next step", "tool": tool, "args": args}
        return self._count(messages, json.dumps(reply, ensure_ascii=False))

    def chat_tools(self, messages, tools, num_predict=700, role=None, keep_alive=None):
        """The same, for loops that use the tool-calling API."""
        tool, args = self._step()
        self._count([messages, tools], json.dumps([tool, args]))
        return {"content": "", "tool_calls": [{"function": {"name": tool, "arguments": args}}]}


@functools.lru_cache(maxsize=None)
def per_run(condition, model, split="dev"):
    """(calls, prompt tokens, output tokens) of one run, slack included."""
    from .runner import run_one
    tasks = {}
    for t in suite(split):
        tasks.setdefault(t.family, t)
    # shipped-embed differs from shipped only in which tools it shows, and
    # setting it up would need the embedding model.
    cond = conditions.get("shipped" if condition == "shipped-embed" else condition)
    totals = [0, 0, 0]
    for t in tasks.values():
        llm = Player(*family_of(t).oracle(t))
        run_one(t, cond, model, 20, llm)
        for i, v in enumerate((llm.calls, llm.prompt_tokens,
                               llm.output_tokens + THINKING * llm.calls)):
            totals[i] += v
    return tuple(SLACK * v / len(tasks) for v in totals)
