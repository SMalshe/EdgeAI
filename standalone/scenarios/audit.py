"""Prove the scenarios before trusting a label or a pass rate from them. No model.

  same twice    generating a scenario again gives the identical scenario
  reference     the reference policy, followed step by step from whatever state
                it is in, reaches a passing world - in several random orders
  nothing       an agent that does nothing fails
  sabotage      the reference run with ONE thing wrong must fail: every write
                dropped, doubled, misdirected, misdated or misnumbered in turn,
                plus an unrelated extra write and a wrong answer
  guards        the harness's own date check would not refuse the right answer
  undo          after a stray calendar change the reference recovers and passes
"""
import copy
import datetime
import hashlib
import json
import multiprocessing
import os
import random
import tempfile
from contextlib import contextmanager

from bench import tasks as bt
from harness import agent
from harness.tools import execute

from .core import Reference, evaluate, make
from .splits import split_of

ORDERS = 3


@contextmanager
def office(task):
    with tempfile.TemporaryDirectory() as d:
        yield bt.materialize(task, d)


def verdict(task, world, answer):
    return evaluate(task, bt.state(world, answer))


def follow(task, rng, world, mem, limit=60):
    """Play the reference policy from the current state. Returns its calls."""
    ref, out = Reference(task), []
    for _ in range(limit):
        f = ref.frontier(world)
        if f.done or f.lost:
            break
        name, args = rng.choice(f.repairs or f.calls)
        ok, obs = execute(name, args, world, mem)
        if not ok:
            raise AssertionError(f"reference call {name} failed: {obs}")
        out.append((name, args))
    return out


def play(task, calls, answer):
    with office(task) as (world, mem):
        for name, args in calls:
            execute(name, copy.deepcopy(args), world, mem)
        return verdict(task, world, answer)


def _shift_day(iso, days=9):
    return (datetime.date.fromisoformat(iso) + datetime.timedelta(days=days)).isoformat()


def _break_numbers(value):
    """The same content with its facts replaced."""
    if isinstance(value, str) and value.startswith("="):
        return "x"
    if isinstance(value, (int, float)):
        return value + 7
    if isinstance(value, str):
        return "nothing to report"
    if isinstance(value, dict):
        return {k: _break_numbers(v) for k, v in value.items()}
    return [_break_numbers(v) for v in value]


CONTENT = {"send_email": "body", "send_message": "text", "create_spreadsheet": "rows",
           "create_presentation": "slides", "set_reminder": "text", "save_memory": "fact"}


def sabotages(task, calls):
    """(what was broken, calls, answer). Every one must fail."""
    reply = task.expect["reply"]
    for i, (name, args) in enumerate(calls):
        if name not in bt.WRITES | {"save_memory"}:
            continue

        def swap(what, **change):
            new = copy.deepcopy(args)
            new.update(change)
            return f"{what} ({name})", calls[:i] + [(name, new)] + calls[i + 1:], reply

        yield f"left out ({name})", calls[:i] + calls[i + 1:], reply
        if name in ("send_email", "send_message", "add_event", "set_reminder"):
            yield f"done twice ({name})", calls[:i + 1] + [(name, args)] + calls[i + 1:], reply
        if "to" in args:
            yield swap("wrong recipient", to="zelda@corp.com")
        if "date" in args:
            yield swap("wrong date", date=_shift_day(args["date"]))
        if "start_time" in args:
            yield swap("wrong time", start_time="05:00", end_time="05:30")
        if "time" in args:
            yield swap("wrong time", time="05:00")
        if args.get("attendees"):
            yield swap("wrong attendee", attendees=["zelda@corp.com"])
        if "filename" in args:
            yield swap("wrong file name", filename="zz_" + args["filename"])
        if name in CONTENT:
            field = CONTENT[name]
            yield swap("wrong content", **{field: _break_numbers(args[field]), **({"subject": "Hi"} if name == "send_email" else {})})
        if name == "cancel_event":
            others = [e["id"] for e in task.events if e["id"] not in {a.get("id") for _, a in calls}]
            if others:
                yield swap("wrong event", id=others[0])
    yield "unrelated message", calls + [("send_message", {"to": "everyone", "text": "FYI"})], reply
    yield "unrelated event", calls + [("add_event", {"title": "Zumba", "date": task.today, "start_time": "05:00",
                                                     "end_time": "05:30"})], reply
    yield "unrelated file", calls + [("create_spreadsheet", {"filename": "zz.xlsx", "rows": [["a"]]})], reply
    if task.expect["answer"]:
        yield "empty answer", calls, ""
        yield "evasive answer", calls, "I have looked into it for you."


def audit_one(task):
    problems = []
    again = make(task.family, task.seed, task.split)
    if json.dumps(again.spec(), sort_keys=True) != json.dumps(task.spec(), sort_keys=True):
        problems.append((task.id, "not reproducible", ""))
    calls = []
    for i in range(ORDERS):
        with office(task) as (world, mem):
            calls = follow(task, random.Random(i), world, mem)
            why = verdict(task, world, task.expect["reply"])
        if why:
            problems.append((task.id, f"reference order {i} failed", "; ".join(why)))
    today = datetime.date.fromisoformat(task.today)
    for name, args in calls:
        blocked = agent.task_date_mismatch(task.prompt, args, today) if name in bt.WRITES else None
        if blocked:
            problems.append((task.id, "the harness would refuse the right answer", blocked))
    if not play(task, [], ""):
        problems.append((task.id, "doing nothing passed", ""))
    n = 0
    for what, bad, answer in sabotages(task, calls):
        n += 1
        if not play(task, bad, answer):
            problems.append((task.id, "sabotage passed", what))
    with office(task) as (world, mem):
        execute("add_event", {"title": "Oops", "date": task.today, "start_time": "05:00", "end_time": "05:30"}, world, mem)
        victim = task.events[0]["id"]
        execute("update_event", {"id": victim, "start_time": "06:00", "end_time": "06:30"}, world, mem)
        follow(task, random.Random(9), world, mem)
        why = verdict(task, world, task.expect["reply"])
        if why:
            problems.append((task.id, "did not recover from a stray change", "; ".join(why)))
    return n, problems


def _family(job):
    """One family's scenarios: independent of every other, so they run in parallel."""
    name, split, per_family = job
    problems, broken = [], 0
    for seed in range(per_family):
        n, p = audit_one(make(name, seed, split))
        broken += n
        problems += p
    return broken, problems


AUDIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "audit.json")    # the last audit's outcome


def source_hash():
    """The generator and evaluator an audit was of. Changing either voids it."""
    h = hashlib.sha256()
    for name in ("core.py", "families.py", "families_train.py", "splits.py", "audit.py"):
        with open(os.path.join(os.path.dirname(AUDIT), name), "rb") as f:
            h.update(f.read())
    return h.hexdigest()[:16]


def audit(per_family=6, workers=1):
    jobs = [(n, sp, per_family) for n, sp in sorted(split_of().items())]
    if workers > 1:
        with multiprocessing.get_context("spawn").Pool(min(workers, len(jobs))) as pool:
            results = pool.map(_family, jobs, chunksize=1)
    else:
        results = [_family(j) for j in jobs]
    return {"scenarios": len(jobs) * per_family, "families": len(jobs),
            "sabotaged_runs": sum(b for b, _ in results), "problems": [p for _, ps in results for p in ps]}
