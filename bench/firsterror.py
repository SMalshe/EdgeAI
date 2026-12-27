"""What went wrong first, and stuck.

Most failed runs contain several errors, and most errors are recovered from.
The one worth fixing is the first that the run never got past, so this finds
the last moment the run made progress and classifies what happened next.

  infrastructure  the run crashed; says nothing about the model
  side_effect     it changed something nobody asked for and could not undo
  premature       it said it was finished with work left
  syntax          a reply that was not a usable call
  missing_tool    it called a real tool that injection had hidden
  wrong_tool      a tool that does not exist, or one that could not help
  arguments       the right sort of call with invalid or wrong arguments
  looping         repeating itself against an unchanged world
  recovery        it hit an error, tried other things, and never got back
  context         everything needed was read, and the answer still lacks it
  planning        no error at all: valid calls that led nowhere

Progress comes from replaying the run against the scenario's reference policy
when there is one, and otherwise from calls that returned something new, which
is weaker. These are rules, not judgements: check a sample by hand before
quoting a breakdown.
"""
import tempfile

from harness.tools import TOOLS, execute

from .tasks import materialize

CATEGORIES = ("infrastructure", "side_effect", "premature", "syntax", "missing_tool", "wrong_tool", "arguments",
              "looping", "recovery", "context", "planning")
RAN = ("executed", "tool_error")


def _progress(task, steps):
    """Per step: (moved forward, the call could have helped, run is lost)."""
    if "steps" not in task.expect:
        seen, out = set(), []
        for s in steps:
            key = repr(s.get("call"))
            new = s["outcome"] == "executed" and key not in seen and (s["call"] or {}).get("tool") != "think"
            seen.add(key)
            out.append((new, None, False))
        return out
    from scenarios.core import Reference
    ref, out = Reference(task), []
    with tempfile.TemporaryDirectory() as d:
        world, mem = materialize(task, d)
        f = ref.frontier(world)
        for s in steps:
            call, useful, before = s.get("call"), None, f
            if s["outcome"] in RAN and call:
                useful = call["tool"] in f.tools
                execute(call["tool"], call["args"], world, mem)
                f = ref.frontier(world)
            moved = f.progress > before.progress or len(f.repairs) < len(before.repairs)
            out.append((moved, useful, bool(f.lost)))
    return out


def classify(task, rec, steps):
    """{"category", "step"} for a failed run, None for a passed one."""
    if rec["passed"]:
        return None
    if rec.get("error"):
        return {"category": "infrastructure", "step": len(steps)}
    if not steps:
        return {"category": "unclassified", "step": 0}     # a loop with no step log
    trail = _progress(task, steps)
    lost = next((i for i, t in enumerate(trail) if t[2]), None)
    if lost is not None:
        return {"category": "side_effect", "step": lost}
    last = max((i for i, t in enumerate(trail) if t[0]), default=-1)
    tail = list(range(last + 1, len(steps)))
    if any(r.startswith("unrequested") for r in rec["reasons"]) and not tail:
        return {"category": "side_effect", "step": last}
    for i in tail:
        s = steps[i]
        category = _one(task, s, trail[i], steps, i)
        if category == "done":
            return {"category": _finished(task, rec, trail), "step": i}
        if category:
            later = [j for j in tail if j > i and steps[j]["outcome"] in RAN
                     and steps[j].get("call") != s.get("call")]
            if category in ("arguments", "syntax") and len(later) >= 2:
                category = "recovery"
            return {"category": category, "step": i}
    return {"category": "planning", "step": last + 1}


def _one(task, s, trail, steps, i):
    """The kind of mistake one step was, or None to look further."""
    fired, call = s.get("fired") or [], s.get("call") or {}
    if s["outcome"] == "done":
        return "done"
    if s["outcome"] == "parse_failure":
        return "syntax"
    if "unavailable_tool" in fired:
        return "missing_tool"
    if call and call["tool"] not in TOOLS and s["outcome"] in ("rejected", "tool_error"):
        return "wrong_tool"
    if "loop_break" in fired or any(p.get("call") == s.get("call") and p["outcome"] in RAN for p in steps[:i]) \
            and s["outcome"] in RAN and call.get("tool") != "think":
        return "looping"
    if s["outcome"] == "tool_error" or "validate" in fired or "date_check" in fired:
        return "arguments"
    if s["outcome"] == "executed" and trail[1] is False and call.get("tool") != "think":
        return "wrong_tool"
    if s["outcome"] == "executed" and trail[1]:
        return "arguments"               # the right tool, and it still did not help
    return None                          # a guard's question, or thinking: look further


def _finished(task, rec, trail):
    """It called done and failed. Was work left, or was the answer wrong?"""
    only_answer = all(r.startswith("answer") for r in rec["reasons"])
    if any(r.startswith("unrequested") for r in rec["reasons"]):
        return "side_effect"
    if not only_answer:
        return "premature"
    looked = any(t[0] for t in trail)
    return "context" if looked else "premature"
