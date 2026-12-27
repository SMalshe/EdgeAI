"""Learning from the states a small model actually gets into.

A router trained on clean demonstrations has never seen the mess a 3B makes, so
it is least reliable exactly where it matters. In the spirit of DAgger: run the
small model, stop at the states where it went wrong, clone them exactly, let a
stronger model with every tool finish the job, and keep what verifies.

A Snapshot is everything the next decision depends on - conversation, tracker,
simulator, files, memory - so any number of continuations can start from the
identical state. continue_from() is also what the counterfactual comparisons
and the escalation data are made with.

Only development families (sc-train, sc-val) may be collected from.
"""
import collections
import copy
import os
import shutil
import tempfile
from dataclasses import dataclass, field

from bench import conditions, runner, tasks as bt
from bench.errors import Stop
from harness import agent
from harness.agent import Episode, run_harness
from harness.injection import Tracker
from harness.memory import MemoryStore
from harness.tools import execute
from harness.world import World

from . import data

DEVELOPMENT = ("sc-train", "sc-val")
_LISTS = ("emails", "events", "sent_emails", "drafts", "messages", "reminders", "actions")


@dataclass
class Snapshot:
    """A run frozen just before one step, complete enough to continue from."""
    task: object
    step: int
    messages: list
    tracker: Tracker
    workdir: str
    world: dict = field(repr=False)
    why: str = ""

    @property
    def actions(self):
        """The tool calls made up to this point."""
        return self.world["actions"]


def _copy_world(lists, src, dst):
    """An independent office with the same contents and files."""
    shutil.copytree(src, dst, dirs_exist_ok=True)
    world = World(dst, persistent=False)
    for name in _LISTS:
        setattr(world, name, copy.deepcopy(lists[name]))
    return world, MemoryStore(os.path.join(dst, "memory.jsonl"))


class Recorder:
    """An agent.STEP_HOOK that clones the state before every model call."""

    def __init__(self, task, root):
        self.task, self.root, self.shots = task, root, []

    def __call__(self, ep, messages, world, mem, tracker):
        """The loop's step hook: save a snapshot before every step."""
        i = len(ep.steps)
        folder = os.path.join(self.root, f"step{i}")
        shutil.copytree(world.workdir, folder, dirs_exist_ok=True)
        self.shots.append(Snapshot(self.task, i, copy.deepcopy(messages), tracker.clone(), folder,
                                   {n: copy.deepcopy(getattr(world, n)) for n in _LISTS}))


def capture(task, condition, model, budget, llm, root):
    """One ordinary graded run, plus a snapshot before each model call."""
    rec, agent.STEP_HOOK = Recorder(task, root), None
    agent.STEP_HOOK = rec
    try:
        result, transcript = runner.run_one(task, conditions.get(condition), model, budget, llm)
    finally:
        agent.STEP_HOOK = None
    return result, transcript, rec.shots


def continue_from(shot, llm, condition="harness", model="", budget=20):
    """Finish the task from a snapshot under any condition. The snapshot itself
    is never touched, so it can be continued again."""
    with tempfile.TemporaryDirectory() as d:
        world, mem = _copy_world(shot.world, shot.workdir, d)
        ep, error = Episode(), None
        with conditions.applied(conditions.get(condition), model, budget) as loop:
            if loop is not run_harness:
                raise ValueError(f"{condition} is not a harness condition, so it cannot resume")
            runner.prepare(shot.task, world)
            try:
                ep = run_harness(llm, world, mem, shot.task.prompt, resume=shot)
            except Stop:
                raise
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
        passed, reasons = bt.grade(shot.task, world, bt.answer_text(ep, world))
    if error:
        passed, reasons = False, [f"error: {error}"] + reasons
    return {"passed": passed, "reasons": reasons, "side_effects": sum(r.startswith("unrequested") for r in reasons),
            "calls": llm.calls, "prompt_tokens": llm.prompt_tokens, "output_tokens": llm.output_tokens,
            "wall": round(llm.wall, 2)}, ep


def hard_states(rec, transcript, shots, limit=3):
    """The states worth a teacher's time, and why: where the run stopped making
    progress first, then misses, fallbacks and stalls."""
    steps, picked = transcript["steps"], {}
    first = rec.get("first_error")
    if first and first["step"] < len(shots):
        picked[first["step"]] = f"first_error:{first['category']}"
    for i, s in enumerate(steps):
        if len(picked) >= limit:
            break
        inject = s.get("inject") or {}
        why = ("missing_tool" if "unavailable_tool" in s["fired"]
               else "fallback" if inject.get("reason", "").startswith("fallback")
               else "repeated" if "loop_break" in s["fired"]
               else "stalled" if s["view"]["stalled"] >= 2 else "")
        if why:
            # The state AFTER the trouble: what to do next is the lesson.
            picked.setdefault(min(i + 1, len(shots) - 1), why)
    out = []
    for i, why in sorted(picked.items()):
        shots[i].why = why
        out.append(shots[i])
    return out


def collect(tasks, small, teacher, condition="harness", budget=20, per_run=3, progress=print):
    """small, teacher: (model name, factory(task) -> client). Returns (records, counts)."""
    bad = {t.split for t in tasks} - set(DEVELOPMENT)
    if bad:
        raise SystemExit(f"recovery data may only come from {', '.join(DEVELOPMENT)}, not {', '.join(sorted(bad))}")
    from scenarios.core import Reference
    out, counts = [], collections.Counter()
    for task in tasks:
        with tempfile.TemporaryDirectory() as root:
            rec, transcript, shots = capture(task, condition, small[0], budget, small[1](task), root)
            counts["small-model runs"] += 1
            if rec["passed"]:
                counts["passed without help"] += 1
                continue
            for shot in hard_states(rec, transcript, shots, per_run):
                with tempfile.TemporaryDirectory() as d:
                    world, _ = _copy_world(shot.world, shot.workdir, d)
                    if Reference(task).frontier(world).lost:
                        counts["past saving: a wrong write cannot be undone"] += 1
                        continue
                result, ep = continue_from(shot, teacher[1](task), "harness", teacher[0], budget)
                counts["teacher continuations"] += 1
                if not result["passed"]:
                    counts["teacher failed too"] += 1
                    continue

                def start(world, mem, actions=shot.actions):
                    for a in actions:
                        execute(a["tool"], copy.deepcopy(a["args"]), world, mem)
                recs, _, verified = data.relabel(task, ep.steps, "recovery", f"{task.id}/recovery{shot.step}",
                                                 trace=shot.why, teacher=teacher[0], start=start)
                if verified:
                    counts["verified recoveries"] += 1
                    out += recs
            progress(f"{task.id}: {rec['first_error']}")
    counts["decisions"] = len(out)
    return out, dict(counts)


def counterfactual(shots, arms, repeats=3, budget=20, temperature=0.7, progress=print):
    """The same state continued under each arm: what did the choice cause?

    arms: {label: (condition, model name, factory(temperature, seed) -> client)}.
    Arms can differ in tools (inject-*), in model, or both. Repeat 0 is
    deterministic, the rest sample, and every arm uses the same seeds. Returns
    one row per continuation, for outcome.py."""
    rows = []
    for n, shot in enumerate(shots):
        for r in range(repeats):
            temp, seed = runner.trial_sampling(r, temperature)
            for label, (condition, model, factory) in arms.items():
                result, ep = continue_from(shot, factory(temp, seed), condition, model, budget)
                first = ep.steps[0] if ep.steps else {}
                shown = (first.get("inject") or {}).get("names")
                rows.append({"scenario_id": shot.task.id, "split": shot.task.split, "step": shot.step, "repeat": r,
                             "arm": label, "condition": condition, "model": model, "view": shot.tracker.view(shot.step).to_dict(),
                             "tools": shown, **result})
        progress(f"state {n + 1}/{len(shots)}: {shot.task.id} step {shot.step}")
    return rows
