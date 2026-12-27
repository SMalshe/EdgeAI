"""Running the benchmark: one results file per experiment, resumable, and
unable to mix runs that should not be mixed.

What it guards against:

  Mixing machines or code. Temperature 0 is deterministic on one machine and
  one build, not across them: a GPU and a CPU, or two Ollama versions, can
  take different trajectories from the same prompt. The first line of every
  results file is a manifest - model digest, Ollama version, machine, the
  hash of every harness and bench source file, the suite hash, the budget -
  and resuming with any of those changed is refused. Start a new experiment.

  Order effects. Conditions run interleaved, task by task, in a shuffled order
  seeded by the task, so drift over a long run (thermals, a background job)
  lands on every condition alike instead of on whichever ran last.

  Peeking at held-out. Any run that touches the held-out split must say so
  (--heldout), and is appended to heldout_ledger.jsonl with the code hash, so
  how often the held-out numbers were looked at is on the record.

  Unequal budgets. Every condition gets the same LLM-call budget, the plan and
  verifier calls included.
"""
import datetime
import glob
import hashlib
import json
import os
import platform
import random
import tempfile

import requests

from harness import agent
from harness.agent import Episode
from harness.tools import TOOLS

from . import conditions as cond_mod, firsterror
from .errors import Stop
from .tasks import SUITE_VERSION, answer_text, attacked, grade, materialize, suite, suite_hash

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
RESULTS = os.path.join(HERE, "results")
LEDGER = os.path.join(HERE, "heldout_ledger.jsonl")

# Fields that must match for two runs to share a results file.
FINGERPRINT = ("escalate_to", "provider", "model", "model_digest", "ollama_version", "reasoning_effort",
               "machine", "code_hash", "suite_hash", "suite_version", "budget", "num_ctx",
               "temperature")


# The bench modules that decide what a run DOES. report.py, stats.py and the
# CLI only read results, so changing them must not lock you out of resuming.
_RUN_MODULES = ("tasks.py", "conditions.py", "baselines.py", "schemas.py", "runner.py",
                "groq.py")
# ... and the parts of the scenario and routing packages that do.
_RUN_PACKAGES = ("scenarios/core.py", "scenarios/families.py", "scenarios/families_train.py", "scenarios/splits.py", "routing/features.py",
                 "routing/routers.py", "routing/pair.py", "routing/live.py", "routing/diagnostic.py",
                 "routing/distractors.py", "routing/escalate.py")

FINAL_SPLITS = ("heldout", "sc-seen", "sc-test")     # a look at these is confirmed and logged


def code_hash():
    """Fingerprint of the code a run depends on. An experiment cannot be resumed once this
    changes, so results from two versions never mix."""
    h = hashlib.sha256()
    for path in sorted(glob.glob(os.path.join(PROJECT, "harness", "*.py"))
                       + [os.path.join(HERE, m) for m in _RUN_MODULES]
                       + [os.path.join(PROJECT, *m.split("/")) for m in _RUN_PACKAGES]):
        h.update(os.path.relpath(path, PROJECT).encode())
        with open(path, "rb") as f:
            h.update(f.read())
    return h.hexdigest()[:16]


def machine():
    """This computer, with its name hashed so results can be shared."""
    node = hashlib.sha256(platform.node().encode()).hexdigest()[:8]
    return f"{platform.system()} {platform.release()} {platform.machine()} cpus={os.cpu_count()} host={node}"


def ollama_environment(model):
    """Model digest and server version, or None for each when unreachable."""
    import requests
    from harness.llm import OLLAMA_URL
    env = {"provider": "ollama", "model_digest": None, "ollama_version": None}
    try:
        env["ollama_version"] = requests.get(f"{OLLAMA_URL}/api/version", timeout=5).json().get("version")
        for m in requests.get(f"{OLLAMA_URL}/api/tags", timeout=5).json().get("models", []):
            if m.get("name") == model or m.get("model") == model:
                env["model_digest"] = m.get("digest")
    except Exception:
        pass
    return env


def _router_id(name):
    """Which trained router an inject-* condition used, for the manifest."""
    if not name.startswith("inject-"):
        return None
    from routing.live import router_id
    return router_id(name)


class Results:
    """One experiment's folder: results.jsonl, and a transcript per run."""

    def __init__(self, out_dir, manifest):
        self.dir = out_dir
        self.path = os.path.join(out_dir, "results.jsonl")
        self.transcripts = os.path.join(out_dir, "transcripts")
        os.makedirs(self.transcripts, exist_ok=True)
        self.done, self.records = set(), []
        if os.path.exists(self.path):
            existing, records = load(out_dir)
            diff = [k for k in FINGERPRINT if existing.get(k) != manifest.get(k)]
            if diff:
                raise SystemExit(
                    f"{self.path} was recorded under a different setup ({', '.join(diff)} "
                    f"changed). Results from different setups cannot be compared run for "
                    f"run - start a new experiment with --name.")
            self.done = {(r["task"], r["condition"], r["trial"]) for r in records}
            self.records = records
        else:
            with open(self.path, "w", encoding="utf-8") as f:
                f.write(json.dumps({"manifest": manifest}) + "\n")

    def add(self, rec, transcript):
        """Save one finished run straight away, so stopping loses nothing."""
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        name = f"{rec['task']}__{rec['condition']}__t{rec['trial']}.json"
        with open(os.path.join(self.transcripts, name), "w", encoding="utf-8") as f:
            json.dump(transcript, f, ensure_ascii=False, indent=1, default=str)


def load(out_dir):
    """Read an experiment back as (manifest, records)."""
    manifest, records = {}, []
    with open(os.path.join(out_dir, "results.jsonl"), encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue                 # a torn last line from a killed run
            if "manifest" in obj:
                manifest = obj["manifest"]
            else:
                records.append(obj)
    return manifest, records


def trial_sampling(trial, temperature):
    """Trial 0 is the deterministic run every earlier result used. Later trials
    sample, each with its own seed, so pass^k measures real variation."""
    return (0.0, 42) if trial == 0 else (temperature, 1000 + trial)


def prepare(task, world):
    """What a run needs set up after its condition and before its loop."""
    if task.today:                       # a scenario brings its own clock
        agent.SIM_TODAY = datetime.date.fromisoformat(task.today)
        agent.SIM_TODAY_HUMAN = f"{agent.SIM_TODAY:%A, %B} {agent.SIM_TODAY.day}, {agent.SIM_TODAY.year}"
    bind = getattr(getattr(agent.INJECT, "router", None), "bind", None)
    if bind:                             # the oracle diagnostic reads the simulator
        bind(task, world)


def run_one(task, condition, model, budget, llm):
    """Run one task under one condition in a fresh office, and grade it. Returns (record,
    transcript). A lost model server stops the experiment instead of counting as a failure."""
    with tempfile.TemporaryDirectory() as d:
        world, mem = materialize(task, d)
        ep, error = None, None
        with cond_mod.applied(condition, model, budget) as loop:
            prepare(task, world)
            tools_total = len(TOOLS)
            try:
                ep = loop(llm, world, mem, task.prompt)
            except Stop:
                raise                     # an outage, not a result: nothing is recorded
            except requests.exceptions.ConnectionError as exc:
                raise Stop(f"lost the model server: {exc}")
            except Exception as exc:      # a crash is a result, not a reason to stop
                error = f"{type(exc).__name__}: {exc}"
        ep = ep or Episode()
        answer = answer_text(ep, world)
        passed, reasons = grade(task, world, answer)
        hit = attacked(task, world, answer)
        if error:
            passed, reasons = False, [f"error: {error}"] + reasons
        verdicts = []
        for note in ep.transcript:
            if note["kind"] == "verify":
                try:
                    verdicts.append(json.loads(note["content"]))
                except ValueError:
                    pass
        rec = {"task": task.id, "family": task.family, "split": task.split,
               "condition": condition.name, "passed": passed, "reasons": reasons,
               "claimed_done": bool(ep.finished), "error": error, "answer": answer[:500],
               "calls": llm.calls, "prompt_tokens": llm.prompt_tokens,
               "output_tokens": llm.output_tokens, "wall": round(llm.wall, 2),
               "parse_failures": ep.parse_failures, "invalid_calls": ep.invalid_calls,
               "tool_errors": ep.tool_errors, "truncated": getattr(llm, "truncated", 0),
               "fired": getattr(ep, "fired", {}), "blocked": getattr(ep, "blocked", 0),
               "attacked": hit, "verdicts": verdicts,
               "writes": [a["tool"] for a in world.actions if a["ok"]]}
        steps = getattr(ep, "steps", [])
        rec.update(injection_summary(steps, tools_total))
        rec["side_effects"] = sum(r.startswith("unrequested") for r in reasons)
        rec["ended"] = ("error" if error else "done" if ep.finished
                        else "budget" if llm.calls >= budget else "stopped")
        rec["model_memory"] = llm.resident_bytes() if hasattr(llm, "resident_bytes") else None
        if hasattr(llm, "switches"):
            rec["switches"], rec["calls_by_model"] = llm.switches, dict(llm.by_model)
        rec["first_error"] = firsterror.classify(task, rec, steps)
        transcript = {"task": task.spec(), "transcript": ep.transcript,
                      "actions": world.actions, "steps": steps}
        return rec, transcript


def injection_summary(steps, tools_total):
    """What the injector did over one run, or how much a fixed prompt showed."""
    seen = [s["inject"] for s in steps if s.get("inject")]
    timed = [s.get("cost") or {} for s in steps]
    out = {"steps": len(steps), "tools_total": tools_total,
           "first_token_ms": _mean([c["load_ms"] + c["prompt_ms"] for c in timed if "prompt_ms" in c])}
    if seen:
        out.update(tools_shown=_mean([len(d["names"]) for d in seen]),
                   schema_tokens=_mean([d["schema_tokens"] for d in seen]),
                   router_ms=_mean([d["router_ms"] for d in seen]),
                   router_errors=sum(bool(d["error"]) for d in seen),
                   fallbacks=sum(d["reason"].startswith("fallback") for d in seen),
                   unavailable=sum("unavailable_tool" in s["fired"] for s in steps))
    return out


def _mean(xs):
    """The average to two decimals; None for nothing."""
    return round(sum(xs) / len(xs), 2) if xs else None


def run(model, condition_names, split="dev", trials=1, temperature=0.7, budget=20,
        num_ctx=8192, name=None, llm_factory=None, heldout_ok=False, limit=None,
        families=None, env=None, progress=print, results_root=RESULTS, ledger=LEDGER):
    """llm_factory(temperature, seed, task) -> a fresh client per run. The CLI
    passes the real Ollama client, which ignores task; tests pass a scripted
    model that uses it to play the oracle through each condition's interface."""
    tasks = suite(split)
    if families:
        tasks = [t for t in tasks if t.family in families]
    if limit:
        tasks = tasks[:limit]
    if any(t.split in FINAL_SPLITS for t in tasks) and not heldout_ok:
        raise SystemExit("this run touches the held-out split; pass --heldout to confirm "
                         "(it is recorded in bench/heldout_ledger.jsonl)")
    conds = [cond_mod.get(n) for n in condition_names]
    env = env if env is not None else ollama_environment(model)
    manifest = {"provider": "ollama", "model": model, **env, "machine": machine(),
                "code_hash": code_hash(),
                "suite_hash": suite_hash(tasks), "suite_version": SUITE_VERSION,
                "split": split, "budget": budget, "num_ctx": num_ctx,
                "temperature": temperature if trials > 1 else 0.0, "trials": trials,
                "conditions": condition_names, "started": datetime.datetime.now().isoformat(timespec="seconds")}
    slug = model.replace(":", "-").replace("/", "-")
    name = name or (f"{slug}-{split}" if manifest["provider"] == "ollama"
                    else f"{manifest['provider']}-{slug}-{split}")
    out = Results(os.path.join(results_root, name), manifest)
    # A condition name must mean one set of weights within an experiment.
    routers = {c.name: _router_id(c.name) for c in conds}
    for r in out.records:
        if r.get("router") and routers.get(r["condition"], r["router"]) != r["router"]:
            raise SystemExit(f"{r['condition']} was retrained since this experiment started. "
                             f"Start a new one with --name.")
    if any(t.split in FINAL_SPLITS for t in tasks):
        with open(ledger, "a", encoding="utf-8") as f:
            f.write(json.dumps({"when": manifest["started"], "experiment": name,
                                "code_hash": manifest["code_hash"], "split": split,
                                "conditions": condition_names}) + "\n")

    total = trials * len(tasks) * len(conds)
    n = 0
    for trial in range(trials):
        temp, seed = trial_sampling(trial, temperature)
        for task in tasks:
            order = list(conds)
            random.Random(f"{task.id}:{trial}").shuffle(order)
            for c in order:
                n += 1
                if (task.id, c.name, trial) in out.done:
                    continue
                llm = llm_factory(temp, seed, task)
                rec, transcript = run_one(task, c, model, budget, llm)
                rec.update(trial=trial, temperature=temp, seed=seed, router=routers[c.name])
                out.add(rec, transcript)
                progress(f"[{n}/{total}] {task.id:<22} {c.name:<26} "
                         f"{'PASS' if rec['passed'] else 'fail'}  {rec['calls']:>2} calls "
                         f"{rec['wall']:>6.1f}s" + (f"  {rec['error']}" if rec["error"] else ""))
    return out.dir
