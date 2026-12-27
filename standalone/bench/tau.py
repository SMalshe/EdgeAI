"""τ-bench (retail, airline) through the same agent loops (future plans/3).

Why τ-bench: it is a public benchmark of multi-turn tool use with a simulated
customer and a written policy, scored by comparing the final database with
the one the reference actions produce. A raw-vs-harness number on it is one
other people can place.

How it is adapted, without changing the harness:

  - The environment's tools replace the office tools in the registry for the
    run, carrying their own JSON schemas (so native and schema decoding use
    the real ones). Every call goes to env.step, as τ-bench's own agent does.
  - Talking to the customer is a tool, `respond`. Its result is the
    customer's reply. τ-bench's simulated customer ends the conversation by
    saying ###STOP###; the respond tool then tells the agent to call done.
  - The policy (the env's wiki) goes into the system prompt as EXTRA_RULES
    for the harness, and into the task text for raw and native.

Scoring, two ways, both recorded:

  reward          τ-bench's protocol: the reward the environment gives when the
                  customer ends the conversation, and 0 if they never did.
                  This is the number comparable with published scores.
  reward_at_end   the same reward computed at the end however the run ended
                  (the agent calling done first, or the budget running out).
                  Useful for seeing near misses; not for comparison.

Requirements: τ-bench installed (bench plan 3 --setup), and a model for the
simulated customer. That runs through litellm; with Groq it reads
GROQ_API_KEY. The customer model should be stronger than the agent model, or
a weak customer becomes the thing being measured.
"""
import datetime
import json
import os
import random
import re
import tempfile

from harness import agent
from harness.agent import Episode

from . import baselines
from harness.memory import MemoryStore
from harness.mcp_bridge import _example_for, _params_from_schema
from harness.tools import TOOLS

from . import conditions as cond_mod
from .errors import Stop
from .runner import code_hash, machine
from .stats import holm, mcnemar_exact, paired_diff_ci, wilson

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")

CONDITIONS = ("raw", "native", "harness", "harness-schema")

# The airline policy says it is 2024-05-15; the harness must not say otherwise.
TODAY = {"airline": datetime.date(2024, 5, 15)}

# τ-bench names its writes as verbs; the harness needs to know which calls
# change the database for its loop-breaking and verifier.
_WRITE = re.compile(r"^(book|cancel|modify|update|exchange|return|transfer|send|"
                    r"change|add|remove|create)_")

INSTALL = ("τ-bench is not installed. Install it into this Python:\n"
           "  python3 -m bench plan 3 --setup\n"
           "It shows its git and pip commands and asks before running them.")


def _tau():
    try:
        from tau_bench.envs import get_env
        from tau_bench.types import Action
    except ImportError as exc:
        raise SystemExit(f"{INSTALL}\n({exc})")
    return get_env, Action


class TauWorld:
    """Stands in for harness.world.World: the loops log actions here and the
    verifier reads them; every tool call goes to the τ-bench environment."""

    def __init__(self, env, action_cls, workdir):
        self.env = env
        self.Action = action_cls
        self.files_dir = os.path.join(workdir, "files")
        os.makedirs(self.files_dir, exist_ok=True)
        self.actions = []
        self.done = False
        self.reward = 0.0
        self.turns = 0

    def file_names(self):
        return set()

    def log(self, tool, args, ok, result_preview):
        self.actions.append({"tool": tool, "args": args, "ok": ok,
                             "result": str(result_preview)[:2000]})

    def snapshot(self):
        pass

    def step(self, name, kwargs):
        if self.done:
            return "The conversation has ended. Call done now."
        try:
            res = self.env.step(self.Action(name=name, kwargs=kwargs))
        except Exception as exc:          # the simulated customer's model failing
            raise Stop(f"the τ-bench environment failed: {type(exc).__name__}: {exc}")
        if res.done:
            self.done = True
            self.reward = float(res.reward)
        return res.observation

    def respond(self, args):
        self.turns += 1
        reply = self.step("respond", {"content": str(args.get("content", ""))})
        if self.done:
            return "The customer has ended the conversation. Call done now."
        return f"Customer: {reply}"


def _register(env):
    """Replace the registry with the environment's tools (inside applied())."""
    keep = {n: TOOLS[n] for n in ("think", "done") if n in TOOLS}
    TOOLS.clear()
    TOOLS["respond"] = {
        "desc": "Send a message to the customer and get their reply. This is the only way "
                "to talk to them: ask for details, confirm before changing anything, and "
                "answer their questions.",
        "params": {"content": ("string, your message to the customer", True)},
        "example": {"tool": "respond", "args": {"content": "Could you give me your order id?"}},
        "run": lambda w, m, a: w.respond(a),
    }
    writes = set()
    for info in env.tools_info:
        fn = info.get("function") or info
        name, schema = fn["name"], fn.get("parameters") or {"type": "object", "properties": {}}
        TOOLS[name] = {"desc": str(fn.get("description", name)).replace("\n", " "),
                       "params": _params_from_schema(schema),
                       "schema": schema,
                       "example": _example_for(name, schema),
                       "run": (lambda n: lambda w, m, a: w.step(n, a))(name)}
        if _WRITE.match(name):
            writes.add(name)
    TOOLS.update(keep)
    agent.EXTRA_WRITE_TOOLS = set(agent.EXTRA_WRITE_TOOLS) | writes


def _task_text(first_message, policy, condition):
    head = (f"A customer has contacted support. Their first message:\n\"{first_message}\"\n\n"
            f"Help them, following the policy exactly. Talk to the customer only with the "
            f"respond tool. Call done when the conversation is over.")
    # The harness gets the policy in its system prompt; the others in the task.
    return head if condition.startswith("harness") else f"POLICY:\n{policy}\n\n{head}"


def run_task(env, action_cls, index, condition, model, budget, llm, env_name="retail"):
    with tempfile.TemporaryDirectory() as d:
        reset = env.reset(task_index=index)
        world = TauWorld(env, action_cls, d)
        mem = MemoryStore(os.path.join(d, "memory.jsonl"))
        cond = cond_mod.get(condition)
        ep, error = None, None
        with cond_mod.applied(cond, model, budget) as loop:
            _register(env)
            if env_name in TODAY:
                agent.SIM_TODAY = TODAY[env_name]
                agent.SIM_TODAY_HUMAN = TODAY[env_name].strftime("%A, %B %d, %Y")
            baselines.TEXT_TOOL = "respond"
            if condition.startswith("harness"):
                agent.EXTRA_RULES += f"\n\nPOLICY YOU MUST FOLLOW:\n{env.wiki}"
            try:
                ep = loop(llm, world, mem, _task_text(reset.observation, env.wiki, condition))
            except Stop:
                raise
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
            finally:
                baselines.TEXT_TOOL = None
        ep = ep or Episode()
        reward = world.reward if world.done else 0.0
        at_end = world.reward if world.done else _reward_now(env)
        return {"task": index, "condition": condition, "reward": reward,
                "reward_at_end": at_end, "customer_ended": world.done,
                "agent_done": bool(ep.finished), "turns": world.turns,
                "calls": llm.calls, "prompt_tokens": llm.prompt_tokens,
                "output_tokens": llm.output_tokens, "wall": round(llm.wall, 2),
                "parse_failures": ep.parse_failures, "invalid_calls": ep.invalid_calls,
                "tool_errors": ep.tool_errors, "fired": ep.fired, "error": error,
                "actions": [a["tool"] for a in world.actions]}, ep.transcript


def _reward_now(env):
    try:
        return float(env.calculate_reward().reward)
    except Exception:
        return 0.0


def run(model, env_name="retail", condition_names=CONDITIONS, llm_factory=None,
        user_model="openai/gpt-oss-120b", user_provider="groq", budget=40, limit=None,
        name=None, provider="ollama", progress=print, results_root=RESULTS, env_factory=None):
    """One experiment: every task x every condition, interleaved and resumable."""
    if env_factory is None:
        get_env, action_cls = _tau()

        def env_factory():
            # task_index is passed because τ-bench picks one at random otherwise,
            # with an off-by-one that can raise IndexError.
            return get_env(env_name, user_strategy="llm", user_model=user_model,
                           task_split="test", user_provider=user_provider, task_index=0)
    else:
        action_cls = env_factory.Action
    env = env_factory()
    indices = list(range(len(env.tasks)))[:limit] if limit else list(range(len(env.tasks)))
    slug = model.replace(":", "-").replace("/", "-")
    out = os.path.join(results_root, name or f"tau-{env_name}-{provider}-{slug}")
    os.makedirs(os.path.join(out, "transcripts"), exist_ok=True)
    path = os.path.join(out, "results.jsonl")
    manifest = {"benchmark": f"tau-bench/{env_name}", "provider": provider, "model": model,
                "user_model": user_model, "user_provider": user_provider, "budget": budget,
                "code_hash": code_hash(), "machine": machine(),
                "conditions": list(condition_names),
                "started": datetime.datetime.now().isoformat(timespec="seconds")}
    done = set()
    if os.path.exists(path):
        old, recs = load(out)
        diff = [k for k in ("benchmark", "provider", "model", "user_model", "budget", "code_hash")
                if old.get(k) != manifest[k]]
        if diff:
            raise SystemExit(f"{path} was recorded under a different setup ({', '.join(diff)}); "
                             f"use --name for a new experiment.")
        done = {(r["task"], r["condition"]) for r in recs}
    else:
        with open(path, "w", encoding="utf-8") as f:
            f.write(json.dumps({"manifest": manifest}) + "\n")
    total, n = len(indices) * len(condition_names), 0
    for i in indices:
        order = list(condition_names)
        random.Random(f"tau:{env_name}:{i}").shuffle(order)
        for c in order:
            n += 1
            if (i, c) in done:
                continue
            rec, transcript = run_task(env, action_cls, i, c, model, budget,
                                       llm_factory(0.0, 42, None), env_name)
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, default=str) + "\n")
            with open(os.path.join(out, "transcripts", f"{i}__{c}.json"), "w",
                      encoding="utf-8") as f:
                json.dump(transcript, f, indent=1, default=str)
            progress(f"[{n}/{total}] task {i:<4} {c:<16} reward {rec['reward']:.0f}  "
                     f"{rec['calls']:>2} calls" + (f"  {rec['error']}" if rec["error"] else ""))
    return out


def load(out_dir):
    manifest, records = {}, []
    with open(os.path.join(out_dir, "results.jsonl"), encoding="utf-8") as f:
        for line in f:
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if "manifest" in obj:
                manifest = obj["manifest"]
            else:
                records.append(obj)
    return manifest, records


def render(manifest, records, reference="harness"):
    m = manifest
    lines = [f"# {m.get('benchmark')} report", "",
             f"- **agent** `{m.get('model')}` on {m.get('provider')} · **customer** "
             f"`{m.get('user_model')}` on {m.get('user_provider')} · budget {m.get('budget')} calls",
             f"- **code** `{m.get('code_hash')}`", "",
             "Pass = reward 1 under τ-bench's protocol (the customer ended the conversation "
             "and the database matches the reference). Compare this column with published "
             "pass^1 scores, noting the customer model, which moves scores.", ""]
    by = {}
    for r in records:
        by.setdefault(r["condition"], {})[r["task"]] = r
    conds = [c for c in m.get("conditions", by) if c in by]
    rows = []
    for c in conds:
        rs = list(by[c].values())
        k, n = sum(r["reward"] >= 1 for r in rs), len(rs)
        lo, hi = wilson(k, n)
        rows.append(f"| {c} | {k}/{n} | {100 * k / n:.1f}% | {100 * lo:.1f}–{100 * hi:.1f}% | "
                    f"{100 * sum(r['reward_at_end'] >= 1 for r in rs) / n:.1f}% | "
                    f"{sum(r['calls'] for r in rs) / n:.1f} | {sum(bool(r['error']) for r in rs)} |")
    lines += ["| condition | passed | pass^1 | 95% CI | pass if scored at end | calls | errors |",
              "|---|---|---|---|---|---|---|"] + rows + [""]
    if reference in by:
        stats = []
        for c in conds:
            if c == reference:
                continue
            common = sorted(set(by[reference]) & set(by[c]))
            pairs = [(int(by[reference][t]["reward"] >= 1), int(by[c][t]["reward"] >= 1))
                     for t in common]
            b = sum(1 for x, y in pairs if x and not y)
            cc = sum(1 for x, y in pairs if y and not x)
            d, lo, hi = paired_diff_ci(pairs)
            stats.append((c, b, cc, d, lo, hi, mcnemar_exact(b, cc)))
        adj = holm([s[-1] for s in stats])
        lines += [f"### Paired against `{reference}`", "",
                  f"| condition | only {reference} passed | only this passed | diff (pts) | "
                  f"95% CI | McNemar p | Holm p |", "|---|---|---|---|---|---|---|"]
        lines += [f"| {c} | {b} | {cc} | {100 * d:+.1f} | {100 * lo:+.1f} to {100 * hi:+.1f} | "
                  f"{p:.3g} | {a:.3g} |" for (c, b, cc, d, lo, hi, p), a in zip(stats, adj)]
    return "\n".join(lines) + "\n"


def report(out_dir, reference="harness"):
    manifest, records = load(out_dir)
    text = render(manifest, records, reference)
    with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8") as f:
        f.write(text)
    return text
