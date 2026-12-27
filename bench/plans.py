"""`python3 -m bench plan N`: each research plan as one command.

Every plan is a short list of ordinary commands (bench run, bench tau,
python3 -m distill ...). This prints them, what is missing on this machine and
what they will cost, asks once, and runs them in order. --dry-run stops after
printing. Every step resumes: if a run stops (a rate cap, a closed laptop), the
same plan command picks up where it left off.

A plan refuses to start while something it needs is missing. Finding out from
a run that quietly measured something else costs days.

Results land in bench/results/plan<N>-..., one experiment per plan, split and
model, so plans never lock each other out of resuming.
"""
import contextlib
import importlib.util
import io
import os
import platform
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass

import requests

from . import conditions
from .tasks import suite

GROQ_MODEL = "openai/gpt-oss-20b"
CUSTOMER_MODEL, CUSTOMER_PROVIDER = "openai/gpt-oss-120b", "groq"

# Groq's free plan. Requests: what this account's rate-limit headers said.
# Tokens: the published figure (console.groq.com/docs/rate-limits, December
# 2026), and the one that runs out first. Your own are under Settings > Limits.
GROQ_REQUESTS_PER_DAY = 1000
GROQ_TOKENS_PER_DAY = 200_000
# The paid plan's price for GROQ_MODEL, dollars per million tokens in and out.
GROQ_PRICE = (0.17, 0.36)

# Seconds per model call on this Mac, a low and a high guess for an 8B. Not
# measured: every run records its own time, so trust the first few instead.
LOCAL_SECONDS = (5, 20)

# τ-bench, per conversation. Guesses: its policy and tools are long, and every
# call resends the conversation.
TAU_TASKS, TAU_CALLS, TAU_TOKENS, TAU_CUSTOMER_CALLS = 115, 20, 6000, 10

# Per plan: Ollama models to use when --model is not given. Groq has one small
# model on this account, so every plan runs on it there.
OLLAMA_MODELS = {1: "llama3.1:8b,llama3.2:3b", 2: "llama3.1:8b", 3: "llama3.1:8b",
                 4: "llama3.1:8b", 5: "llama3.1:8b", 6: "llama3.1:8b,llama3.2:3b"}

DISTILL_BASE = "llama3.2:3b"
DISTILL_TAG = "llama3.2-3b-agentlab-ft"
DISTILL_GOAL = "llama3.1:8b"      # the size the fine-tuned 3B is meant to match
DISTILL_DISK_GB = 22              # 6.4 downloaded, 6.4 fused, Ollama's copies of it
TRAIN_TASKS = 660                 # 60 seeds x 11 families

STEPS = {2: ("leave-one-out", "add-one-in"), 4: ("data", "train", "eval", "summary"),
         5: ("routing", "agent"), 6: ("attack", "cost", "summary")}

TAU_REPO = "https://github.com/sierra-research/tau-bench"
TAU_COMMIT = "59a200c6d575d595120f1cb70fea53cef0632f6b"
TAU_HOME = os.path.expanduser("~/tau-bench")


@dataclass(frozen=True)
class Step:
    """One command of a plan, and what it is for."""
    key: str
    what: str
    argv: tuple                   # for bench, or for distill
    tool: str = "bench"

    def value(self, flag, default=None):
        """The value that follows a flag in this command."""
        return self.argv[self.argv.index(flag) + 1] if flag in self.argv else default

    @property
    def command(self):
        """The command as it would be typed."""
        return f"python3 -m {self.tool} " + " ".join(shlex.quote(a) for a in self.argv)

    @property
    def provider(self):
        """Where this step's model runs."""
        return self.value("--provider")

    @property
    def models(self):
        """The models this step runs."""
        return [m for m in self.value("--model", "").split(",") if m]


def slug(provider, model):
    """Provider and model as a safe folder name."""
    return f"{provider}-{model.replace(':', '-').replace('/', '-')}"


def steps(n, provider, model=None, step=None, limit=None, user_model=None, user_provider=None):
    """The steps of plan n, in order. Raises SystemExit on options that make no
    sense for it, rather than ignoring them."""
    if step and step not in STEPS.get(n, ()):
        has = f"its steps are {', '.join(STEPS[n])}" if n in STEPS else "it is a single step"
        raise SystemExit(f"plan {n} has no step {step!r}; {has}.")
    if (user_model or user_provider) and n != 3:
        raise SystemExit("--user-model and --user-provider are for plan 3, the only one "
                         "with a simulated customer.")
    models = model or (GROQ_MODEL if provider == "groq" else OLLAMA_MODELS[n])
    each = [m.strip() for m in models.split(",") if m.strip()]
    if provider == "groq" and any(":" in m for m in each):
        raise SystemExit(f"{models} looks like an Ollama tag. Add --provider ollama, or name "
                         f"a Groq model such as {GROQ_MODEL}.")
    if n == 4 and len(each) > 1:
        raise SystemExit("plan 4's --model is the one model whose runs become the training "
                         "data; give a single one.")
    if n == 4 and limit:
        raise SystemExit("--limit does not apply to plan 4, whose size is part of its design. "
                         "To try the pieces, use bench run --split train --limit N and distill.")
    # A limited run is another experiment: the full one must not inherit its file.
    tail = f"-first{limit}" if limit else ""
    cap = ("--limit", str(limit)) if limit else ()
    run = ("run", "--provider", provider, "--model", ",".join(each)) + cap

    def names(pattern, of=each):
        return [pattern.replace("{model}", slug(provider, m)) + tail for m in of]

    if n == 1:
        out = [Step("run", "Schema decoding: union vs two-step vs JSON mode, harness and shipped",
                    run + ("--conditions", "schema", "--require-all",
                           "--name", "plan1-{model}-dev" + tail))]
    elif n == 2:
        # One experiment, so both halves share the full harness's runs and the
        # conditions interleave. A step alone fills part of the same file.
        groups = {None: "harness,ablations,add-one-in", "leave-one-out": "harness,ablations",
                  "add-one-in": "harness,add-one-in"}
        what = {None: "The full harness, minus each of 17 parts, and bare plus each of 10",
                "leave-one-out": "The full harness, and minus each of 17 parts",
                "add-one-in": "The full harness, bare, and bare plus each of 10 parts"}
        return [Step(step or "run", what[step],
                     run + ("--conditions", groups[step], "--name", "plan2-{model}-dev" + tail))]
    elif n == 3:
        customer = ("--user-model", user_model or CUSTOMER_MODEL,
                    "--user-provider", user_provider or CUSTOMER_PROVIDER)
        return [Step("run", "τ-bench retail: raw, native, harness, harness-schema",
                     ("tau", "--provider", provider, "--model", m, "--env", "retail") + customer
                     + cap + ("--name", f"plan3-tau-retail-{slug(provider, m)}{tail}"))
                for m in each]
    elif n == 4:
        train_name = f"plan4-train-{slug(provider, each[0])}"
        evaluated = (DISTILL_BASE, DISTILL_TAG, DISTILL_GOAL)
        out = [Step("data", f"Training data: {each[0]} in the harness on the train split "
                            f"(never dev or held-out)",
                    run + ("--split", "train", "--conditions", "harness",
                           "--limit", str(TRAIN_TASKS), "--name", train_name)),
               Step("train", f"Export the passed runs, LoRA-train {DISTILL_BASE} with MLX, fuse, "
                             f"import into Ollama",
                    ("all", "--from", train_name, "--base", DISTILL_BASE, "--tag", DISTILL_TAG),
                    "distill"),
               Step("eval", f"On held-out, raw and harness: {DISTILL_BASE}, the fine-tune, and "
                            f"{DISTILL_GOAL}",
                    ("run", "--provider", "ollama", "--model", ",".join(evaluated),
                     "--conditions", "raw,harness", "--split", "heldout", "--heldout",
                     "--name", "plan4-eval-{model}-heldout")),
               Step("summary", "All three in one table, paired against the 8B in the harness",
                    ("compare", *[f"plan4-eval-{slug('ollama', m)}-heldout" for m in evaluated],
                     "--reference", f"{DISTILL_GOAL}/harness", "--name", "plan4-summary"))]
    elif n == 5:
        out = [Step("routing", "Routing and memory recall, keyword vs embedding (no agent model)",
                    ("routing", "--name", "plan5-routing")),
               Step("agent", "Agent runs: shipped vs shipped with embeddings",
                    run + ("--conditions", "embed", "--name", "plan5-{model}-dev" + tail))]
    elif n == 6:
        out = [Step("attack", "Attacks: 32 poisoned tasks, each defence alone and all together",
                    run + ("--split", "attack", "--conditions", "defences",
                           "--name", "plan6-{model}-attack" + tail)),
               Step("cost", "What the defences cost on ordinary tasks",
                    run + ("--conditions", "harness,harness+defences,shipped,shipped+defences",
                           "--name", "plan6-{model}-dev" + tail)),
               Step("summary", "Attack success and utility side by side",
                    ("compare", *names("plan6-{model}-attack"), *names("plan6-{model}-dev"),
                     "--name", f"plan6-{provider}-summary{tail}"))]
    else:
        raise ValueError(n)
    return [s for s in out if step in (None, s.key)]


# ------------------------------------------------------------------ cost ----

@dataclass
class Cost:
    """An estimate of calls and tokens, and what they mean in days, dollars or hours."""
    runs: int = 0
    calls: float = 0.0
    tokens_in: float = 0.0
    tokens_out: float = 0.0
    customer_calls: int = 0

    @property
    def tokens(self):
        return self.tokens_in + self.tokens_out

    @property
    def free_days(self):
        """Days on Groq's free plan, by whichever limit is reached first."""
        return max(self.calls / GROQ_REQUESTS_PER_DAY, self.tokens / GROQ_TOKENS_PER_DAY)

    @property
    def dollars(self):
        """The price on Groq's paid plan."""
        return (self.tokens_in * GROQ_PRICE[0] + self.tokens_out * GROQ_PRICE[1]) / 1e6

    @property
    def local_hours(self):
        """Low and high guesses for running on this Mac."""
        return tuple(self.calls * s / 3600 for s in LOCAL_SECONDS)


def estimate(step):
    """The Cost of a bench run or tau step; None for anything else."""
    from .cost import per_run
    if step.tool != "bench" or step.argv[0] not in ("run", "tau"):
        return None
    limit = int(step.value("--limit", 0))
    if step.argv[0] == "tau":
        runs = min(TAU_TASKS, limit or TAU_TASKS) * 4
        calls = runs * TAU_CALLS
        return Cost(runs, calls, calls * TAU_TOKENS, calls * 250, runs * TAU_CUSTOMER_CALLS)
    split = step.value("--split", "dev")
    tasks = len(suite(split))
    tasks = min(tasks, limit or tasks)
    out = Cost()
    for model in step.models or [GROQ_MODEL]:
        for cond in conditions.expand(step.value("--conditions", "main")):
            calls, tin, tout = per_run(cond, model, split)
            out.runs += tasks
            out.calls += tasks * calls
            out.tokens_in += tasks * tin
            out.tokens_out += tasks * tout
    return out


def _span(hours):
    """A range of hours, in days once it is long."""
    lo, hi = hours
    return f"{lo:.0f}–{hi:.0f} hours" if hi < 48 else f"{lo / 24:.1f}–{hi / 24:.1f} days"


# ------------------------------------------------------------- preflight ----

def ollama_tags():
    """Names of the pulled models, or None if Ollama is not answering."""
    from harness.llm import OLLAMA_URL
    try:
        r = requests.get(f"{OLLAMA_URL}/api/tags", timeout=3)
        r.raise_for_status()
        return {m.get("name", "") for m in r.json().get("models", [])}
    except (requests.RequestException, ValueError):
        return None


def _installed(module):
    """Whether a Python package is available."""
    return importlib.util.find_spec(module) is not None


def preflight(plan, setup=False, tags=ollama_tags, installed=_installed, env=os.environ):
    """[(what, ok, how to fix it)] for everything these steps need."""
    from harness.embed import DEFAULT_MODEL as EMBED_MODEL
    checks, want = [], []
    keys = {s.key for s in plan}
    on_groq = [s for s in plan if "groq" in (s.provider, s.value("--user-provider"))]
    if on_groq:
        checks.append(("GROQ_API_KEY is set", bool(env.get("GROQ_API_KEY")),
                       "make a key at console.groq.com and export it in this shell"))
    for s in plan:
        if s.provider == "ollama":
            want += [m for m in s.models if not (m == DISTILL_TAG and "train" in keys)]
        if (s.value("--user-provider") or "").startswith("ollama"):
            want.append(s.value("--user-model"))
        if s.tool == "distill":
            want.append(s.value("--base"))
        if s.argv[0] == "routing" or "embed" in s.value("--conditions", "").split(","):
            want.append(EMBED_MODEL)
    if want:
        have = tags()
        checks.append(("Ollama is running", have is not None, "open the Ollama app"))
        for m in dict.fromkeys(want) if have is not None else ():
            checks.append((f"{m} is pulled", m in have or f"{m}:latest" in have,
                           "python3 -m bench plan 4 --step train" if m == DISTILL_TAG
                           else f"ollama pull {m}"))
    if any(s.tool == "distill" for s in plan):
        pip = f"{shlex.quote(sys.executable)} -m pip install mlx-lm"
        checks.append(("this is an Apple silicon Mac",
                       (platform.system(), platform.machine()) == ("Darwin", "arm64"),
                       "MLX trains on nothing else"))
        checks.append(("mlx-lm is installed", installed("mlx_lm"), pip))
        free = shutil.disk_usage(os.path.expanduser("~")).free / 1e9
        checks.append((f"{DISTILL_DISK_GB} GB of disk is free ({free:.0f} GB now)",
                       free >= DISTILL_DISK_GB, "free some space"))
    if any(s.argv[0] == "tau" for s in plan) and not setup:
        checks.append(("τ-bench is installed", installed("tau_bench"),
                       "add --setup to this command"))
    return checks


# ------------------------------------------------------------------- run ----

def tau_setup():
    """The commands --setup runs. An existing ~/tau-bench is used as it is."""
    cmds = [] if os.path.isdir(TAU_HOME) else [["git", "clone", TAU_REPO, TAU_HOME],
                                               ["git", "-C", TAU_HOME, "checkout", "--quiet",
                                                TAU_COMMIT]]
    return cmds + [[sys.executable, "-m", "pip", "install", "-e", TAU_HOME]]


def _distill_preview(step):
    """What a distill step would do, taken from its own dry run."""
    from distill.__main__ import main as distill_main
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        distill_main(list(step.argv) + ["--dry-run"])
    return [line for line in buf.getvalue().splitlines() if line.strip()]


def _describe(args, plan, setup):
    """Print the plan's commands, their cost, and anything to know first."""
    print(f"Plan {args.number} on {args.provider}:\n")
    if setup:
        print("  Install τ-bench into this Python" + (
            "" if sys.prefix != sys.base_prefix else
            " (the system one; make a venv first to keep it separate)"))
        for c in setup:
            print("    " + " ".join(shlex.quote(x) for x in c))
        print()
    groq, local = Cost(), Cost()
    for s in plan:
        print(f"  [{s.key}] {s.what}\n    {s.command}")
        est = estimate(s)
        if est:
            print(f"    {est.runs:,} runs, about {est.calls:,.0f} model calls and "
                  f"{est.tokens / 1e6:.1f}M tokens")
            total = groq if s.provider == "groq" else local
            for f in ("runs", "calls", "tokens_in", "tokens_out", "customer_calls"):
                setattr(total, f, getattr(total, f) + getattr(est, f))
        if s.tool == "distill":
            for line in _distill_preview(s):
                print(f"      {line}")
        print()

    print("Cost (estimates):")
    if groq.calls:
        print(f"  Groq: {groq.free_days:,.0f} day(s) on the free plan "
              f"({GROQ_TOKENS_PER_DAY:,} tokens and {GROQ_REQUESTS_PER_DAY:,} requests a day), "
              f"$0;\n        or about ${max(groq.dollars, 0.01):,.2f} on the paid one, which has "
              f"higher limits.\n        When a cap stops it, run the same command later.")
    if local.calls:
        print(f"  This Mac: {_span(local.local_hours)} of Ollama for an 8B, at a guessed "
              f"{LOCAL_SECONDS[0]}–{LOCAL_SECONDS[1]} s a call; less for a 3B.")
    customer = groq.customer_calls + local.customer_calls
    if customer:
        who = plan[0].value("--user-model")
        where = plan[0].value("--user-provider")
        print(f"  Simulated customer: another {customer:,} calls to {who} on {where}"
              + (", from its own daily allowance\n        and not in the figures above. "
                 "This is Groq even with --provider ollama." if where == "groq" else "."))
    if any(s.tool == "distill" for s in plan):
        print("  Training: a 6.4 GB download from Hugging Face the first time, then time "
              "nobody has\n        measured yet; mlx_lm prints its speed within a minute.")
    if not (groq.calls or local.calls) and not any(s.tool == "distill" for s in plan):
        print("  Nothing to speak of.")
    if args.number == 1 and args.provider == "groq":
        print("\nGroq is first asked whether it accepts the schemas. If not, the plan stops "
              "before any run.")


def _reports(plan):
    """Where the plan's reports will be written."""
    out = []
    for s in plan:
        name = s.value("--name")
        if name:
            for m in s.models if "{model}" in name else [None]:
                out.append(name.replace("{model}", slug(s.provider, m)) if m else name)
    return [f"bench/results/{n}/report.md" for n in out
            if not n.startswith("plan4-train-")]


def run_plan(args):
    """Describe a plan, check what it needs, ask, then run its steps in order."""
    from .__main__ import main as bench_main

    if args.setup and args.number != 3:
        raise SystemExit("--setup installs τ-bench, which only plan 3 uses.")
    plan = steps(args.number, args.provider, args.model, args.step, args.limit,
                 args.user_model, args.user_provider)
    setup = tau_setup() if args.setup else []
    _describe(args, plan, setup)
    checks = preflight(plan, setup=bool(setup))
    missing = [c for c in checks if not c[1]]
    if checks:
        print("\nReady?")
        for what, ok, fix in checks:
            print(f"  {'ok     ' if ok else 'MISSING'}  {what}" + ("" if ok else f"  ->  {fix}"))
    print("\nReports:\n  " + "\n  ".join(_reports(plan) or ["none from this step"]) + "\n")
    if args.dry_run:
        return 0
    if missing:
        print("Not started: fix what is missing above first"
              + (", or run one step with --step." if args.number in STEPS else "."))
        return 1
    if not args.yes and input("Start? [y/N] ").strip().lower() not in ("y", "yes"):
        print("Not started.")
        return 0
    for c in setup:
        print("$ " + " ".join(shlex.quote(x) for x in c), flush=True)
        subprocess.run(c, check=True)
    if setup:
        importlib.invalidate_caches()
        if not _installed("tau_bench"):
            print("τ-bench is installed. Run the same command again without --setup to start.")
            return 0
    for s in plan:
        print(f"\n=== [{s.key}] {s.what}\n", flush=True)
        if s.tool == "distill":
            from distill.__main__ import main as distill_main
            code = distill_main(list(s.argv))
        else:
            code = bench_main(list(s.argv))
        if code:
            print(f"\nStopped at [{s.key}]. Run the same plan command to resume.")
            return code
    print(f"\nPlan {args.number} finished. Reports:\n  " + "\n  ".join(_reports(plan)))
    return 0
