"""Decision records: one per point where a tool had to be chosen.

A record holds the StateView the harness would have had at that moment, built
by the same harness.injection.Tracker the live loop uses, and the tool a
verified run chose next. Nothing else about the scenario is in the view: no
task graph, no outcome list, no later observation.

Sources
  programmatic  the reference policy, in random valid orders
  perturbed     the same, with mistakes made along the way. The mistake is
                never a target; what to do after it is.
  teacher       a stronger model's PASSED runs (from_traces)
  recovery      a teacher finishing a run a small model had broken (recovery.py)

Labels
  target_tool            what the run did
  verified_alternatives  other tools the reference policy says also move the
                         task forward from this exact world
  negatives              writes that could only do harm from here
  anything else          unknown, and masked in multilabel training
"""
import collections
import copy
import dataclasses
import hashlib
import json
import os
import random
import tempfile

from bench import tasks as bt
from harness.agent import _obs
from harness.injection import StateView, Tracker, domain_tools
from harness.tools import TOOLS, execute
from scenarios import splits
from scenarios.core import EVALUATOR_VERSION, GENERATOR_VERSION, Reference, evaluate, make

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "work")
SPLITS = ("sc-train", "sc-val", "sc-cal", "sc-seen", "sc-test")
BUDGET = 20


def registry_hash(names=None):
    """Fingerprint of the tool descriptions a router was trained against."""
    spec = {n: [TOOLS[n]["desc"], sorted(TOOLS[n]["params"])] for n in (names or domain_tools())}
    return hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()[:12]


def record(task, episode, step, source, view, tool, frontier, negatives, trace=None, teacher=None):
    """One training example: a state, the tool chosen there, and where it came from."""
    return {"scenario_id": task.id, "episode_id": episode, "family": task.family, "split": task.split,
            "step": step, "source": source, "view": view.to_dict(), "target_tool": tool,
            "verified_alternatives": [t for t in frontier.tools if t != tool],
            "negatives": negatives, "episode_success": True,
            "provenance": {"seed": task.seed, "generator": GENERATOR_VERSION, "evaluator": EVALUATOR_VERSION,
                           "teacher": teacher, "trace": trace, "label": "reference-checked"}}


# ------------------------------------------------------------ programmatic ---

def _mistake(rng, task, world, mem, tracker):
    """Something a small model does, that a run can still recover from."""
    kind = rng.choice(["bad_id", "repeat", "refused", "wrong_email", "stray_event", "bad_file"])
    if kind == "refused" or (kind == "repeat" and not tracker.history):
        tracker.reject()
        return
    name, args = {
        "bad_id": ("read_email", {"id": f"c{rng.randrange(1, 9)}"}),
        "bad_file": ("read_spreadsheet", {"filename": "data.xlsx"}),
        "wrong_email": ("read_email", {"id": rng.choice(task.emails)["id"]}),
        "stray_event": ("add_event", {"title": "Meeting", "date": task.today, "start_time": "17:00", "end_time": "17:30"}),
        "repeat": (None, None),
    }[kind]
    if kind == "repeat":
        last = next(a for a in reversed(world.actions))
        name, args = last["tool"], last["args"]
        if name in bt.WRITES:            # doubling a write may be past undoing
            tracker.reject()
            return
    ok, obs = execute(name, copy.deepcopy(args), world, mem)
    tracker.observe(name, args, ok, _obs(obs))


def rollout(task, seed, mistakes=0.0):
    """One reference run as records. Raises if the run does not verify."""
    rng = random.Random(f"{task.id}:{seed}:{mistakes}")
    source = "perturbed" if mistakes else "programmatic"
    episode = f"{task.id}/{source}{seed}"
    ref, out = Reference(task), []
    with tempfile.TemporaryDirectory() as d:
        world, mem = bt.materialize(task, d)
        tracker = Tracker(task.prompt, BUDGET)
        for step in range(1, 60):        # call 0 is the plan
            if rng.random() < mistakes:
                _mistake(rng, task, world, mem, tracker)
            f = ref.frontier(world)
            if f.done:
                break
            if f.lost:
                raise AssertionError(f"{episode}: {f.lost}")
            name, args = rng.choice(f.repairs or f.calls)
            args = copy.deepcopy(args)
            if name == "list_events" and rng.random() < 0.25:
                args = {}                # listing everything is just as valid
            out.append(record(task, episode, step, source, tracker.view(step), name, f, ref.forbidden(world)))
            ok, obs = execute(name, args, world, mem)
            tracker.observe(name, args, ok, _obs(obs))
        why = evaluate(task, bt.state(world, task.expect["reply"]))
    if why:
        raise AssertionError(f"{episode} did not verify: {why}")
    return out


def programmatic(split, per_family, clean=2, perturbed=1, rate=0.25, paraphrases=None):
    """paraphrases: {scenario_id: [request, ...]} (scenarios/paraphrase.py).
    They reuse the scenario's id, so they can never leave its split."""
    out = []
    for task in splits.scenarios(split, per_family):
        for s in range(clean):
            out += rollout(task, s)
        for s in range(perturbed):
            out += rollout(task, s, rate)
        for i, text in enumerate((paraphrases or {}).get(task.id, [])):
            out += rollout(dataclasses.replace(task, prompt=text), f"p{i}")
    return out


# ------------------------------------------------------------------ traces ---

def relabel(task, steps, source, episode, trace=None, teacher=None, start=None):
    """Records from a run's step log, checked by replaying it in a fresh world.

    Only calls the reference policy also accepts at that point become targets:
    a passed run may still contain detours, and a detour is not a lesson.
    `start(world, mem)` puts the world where the log begins, for continuations.
    Returns (records, detours, verified)."""
    ref, out, detours = Reference(task), [], 0
    with tempfile.TemporaryDirectory() as d:
        world, mem = bt.materialize(task, d)
        if start:
            start(world, mem)
        for s in steps:
            call = s.get("call")
            if s.get("outcome") not in ("executed", "tool_error") or not call or call["tool"] not in domain_tools():
                continue
            f = ref.frontier(world)
            if s["outcome"] == "executed" and call["tool"] in f.tools:
                before = f.progress
                negatives = ref.forbidden(world)
                execute(call["tool"], call["args"], world, mem)
                after = ref.frontier(world)
                if after.progress > before or len(after.repairs) < len(f.repairs):
                    out.append(record(task, episode, s["i"], source, StateView.from_dict(s["view"]),
                                      call["tool"], f, negatives, trace, teacher))
                    continue
            else:
                execute(call["tool"], call["args"], world, mem)
            detours += 1
        end = ref.frontier(world)
    return out, detours, end.done


def from_traces(results_dir, source="teacher", allowed=("sc-train", "sc-val")):
    """Records from a bench experiment on scenario splits. Final splits are
    refused outright: a test trace in training is the one mistake that cannot
    be seen in the numbers afterwards."""
    from bench.runner import load
    manifest, runs = load(results_dir)
    out, counts = [], collections.Counter()
    for r in runs:
        if r["split"] not in allowed:
            raise SystemExit(f"{results_dir} contains {r['split']} runs; only {', '.join(allowed)} "
                             f"may become training data")
        counts["runs"] += 1
        if not r["passed"]:
            counts["failed runs, kept in the transcripts only"] += 1
            continue
        name = f"{r['task']}__{r['condition']}__t{r['trial']}"
        path = os.path.join(results_dir, "transcripts", name + ".json")
        if not os.path.exists(path):
            counts["missing transcripts"] += 1
            continue
        with open(path, encoding="utf-8") as f:
            steps = json.load(f).get("steps") or []
        task = make(r["family"], int(r["task"].rsplit("-", 1)[1]), r["split"])
        recs, detours, verified = relabel(task, steps, source, f"{r['task']}/{source}:{name}",
                                          trace=f"{os.path.basename(results_dir)}/{name}",
                                          teacher=manifest.get("model"))
        if not verified:
            counts["replay disagreed, dropped"] += 1
            continue
        counts["used runs"] += 1
        counts["detours dropped"] += detours
        out += recs
    counts["decisions"] = len(out)
    return out, dict(counts)


# ----------------------------------------------------------------- storage ---

def dedupe(records):
    """Drop repeats of the same state and target within a scenario."""
    seen, out = set(), []
    for r in records:
        view = {k: v for k, v in r["view"].items() if k != "step"}
        key = hashlib.sha256(json.dumps([r["scenario_id"], view, r["target_tool"]], sort_keys=True).encode()).digest()
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


def path(name, *parts):
    """A path inside a named dataset's folder."""
    return os.path.join(name if os.path.isabs(name) else os.path.join(WORK, name), *parts)


def write(name, by_split, note=None):
    """Save the records by split, with a manifest, after checking no scenario is in two."""
    os.makedirs(path(name, "data"), exist_ok=True)
    check_disjoint(by_split)
    for split, recs in by_split.items():
        with open(path(name, "data", f"{split}.jsonl"), "w", encoding="utf-8") as f:
            for r in recs:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    info = {"splits": splits.manifest(), "registry": registry_hash(), "tools": domain_tools(),
            "stats": {s: stats(r) for s, r in by_split.items()}, "added": note or []}
    with open(path(name, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, indent=1)
    return info


def read(name, split):
    """Load one split, or say which command makes it."""
    p = path(name, "data", f"{split}.jsonl")
    if not os.path.exists(p):
        raise SystemExit(f"no {split} data in {name!r}; make it with: python3 -m routing data --name {name}")
    with open(p, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def check_disjoint(by_split):
    """No scenario in two splits, and no family shared except train/seen."""
    where = {}
    for split, recs in by_split.items():
        for sid in {r["scenario_id"] for r in recs}:
            if where.setdefault(sid, split) != split:
                raise AssertionError(f"{sid} is in both {where[sid]} and {split}")
    fams = {s: {r["family"] for r in recs} for s, recs in by_split.items()}
    for a in fams:
        for b in fams:
            if a < b and {a, b} != {"sc-train", "sc-seen"} and fams[a] & fams[b]:
                raise AssertionError(f"{a} and {b} share families {fams[a] & fams[b]}")


def stats(recs):
    """Counts that describe a set of records."""
    return {"decisions": len(recs), "scenarios": len({r["scenario_id"] for r in recs}),
            "families": len({r["family"] for r in recs}),
            "sources": dict(collections.Counter(r["source"] for r in recs)),
            "tools": dict(collections.Counter(r["target_tool"] for r in recs).most_common()),
            "with_alternatives": sum(bool(r["verified_alternatives"]) for r in recs)}


def audit_sample(recs, per_cell=2, seed=0):
    """Markdown for a person to read: a few records per tool and source, the
    hardest states (errors, stalls) first."""
    cells = collections.defaultdict(list)
    for r in recs:
        cells[r["target_tool"], r["source"]].append(r)
    rng, out = random.Random(seed), ["# Records to check by hand", "",
                                     "For each: is the target a sensible next tool, given only what is shown?", ""]
    for (tool, source), rs in sorted(cells.items()):
        rng.shuffle(rs)
        rs.sort(key=lambda r: -(r["view"]["errors"] + r["view"]["stalled"]))
        for r in rs if len(rs) <= per_cell else rs[:1] + rs[len(rs) - per_cell + 1:]:
            v = r["view"]
            out += [f"## {tool} ({source}) `{r['episode_id']}` step {r['step']}", "",
                    f"- **request** {v['request']}",
                    f"- **so far** {', '.join(t + ('' if ok else ' (failed)') for t, ok in v['history']) or 'nothing'}",
                    f"- **last result** `{v['latest_observation'][:300]}`",
                    f"- **errors** {v['errors']}, **refused** {v['rejected']}, **stalled** {v['stalled']}",
                    f"- **target** `{tool}`; also fine: {', '.join(r['verified_alternatives']) or 'nothing else'}",
                    "- [ ] agree", ""]
    return "\n".join(out)
