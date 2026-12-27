"""python3 -m bench <command>

  plan N [--provider P] [--dry-run]   run research plan N (1-6) end to end
  list                         the task families and the conditions
  audit [--split all]          check the graders, no model needed
  run --model TAG[,TAG] [options]  run an experiment on Ollama (one per model)
  run --provider groq          ... or on Groq (needs GROQ_API_KEY)
  report NAME [--reference C]  write results/NAME/report.md and print it
  compare NAME NAME ...        one table across experiments (models, splits)
  routing [--embed-model M]    tool-routing and memory recall, keyword vs embedding
  tau [--env retail] [options] τ-bench through the same loops (plan 3)
  tau-report NAME              rewrite and print a τ-bench report

Run from the repository root. See bench/README.md and docs/plans/README.md.

run, tau and report work on Ollama unless told otherwise; plan defaults to Groq,
and the commands it prints always name the provider.
"""
import argparse
import os
import sys

from . import conditions
from .tasks import FAMILIES, suite


def _list(args):
    """`bench list`: the task families, conditions and removable parts."""
    for split in ("dev", "heldout", "attack"):
        names = [n for n, f in FAMILIES.items() if f.split == split]
        print(f"{split} families: {', '.join(names)}")
    print(f"tasks: dev {len(suite('dev'))}, heldout {len(suite('heldout'))}, "
          f"attack {len(suite('attack'))}, train {len(suite('train'))}")
    print("\ngroups for --conditions:")
    for g in ("main", "ablations", "shipped-ablations", *conditions.GROUPS):
        names = conditions.expand(g)
        shown = f"{len(names)} conditions, the parts below" if g.endswith("ablations") \
            else ", ".join(names)
        print(f"  {g:<18} {shown}")
    print("\nsystems:")
    for c in conditions.SYSTEMS.values():
        print(f"  {c.name:<16} {c.description}")
    print("\nparts (harness-no-<part>, shipped-no-<part>; * = one of the ten originals, which "
          "also have harness-only-<part>):")
    for part, (what, kind) in conditions.ABLATIONS.items():
        star = "*" if part in conditions.ORIGINAL_PARTS else " "
        print(f"  {star}{part:<18} {what}" + ("  [shipped only]" if kind == "shipped" else ""))


def _audit(args):
    """`bench audit`: check the graders. The exit status is 1 if any is wrong."""
    from .audit import audit
    tasks, problems = audit(args.split)
    for tid, what, why in problems:
        print(f"{tid}: {what}: {'; '.join(why)}")
    print(f"{len(tasks)} tasks audited, {len(problems)} problem(s)")
    return 1 if problems else 0


# The embedding condition needs a local model whichever provider runs the agent.
EMBED_CONDITIONS = {"shipped-embed"}
SCHEMA_CONDITIONS = {"schema", "harness-schema", "harness-schema2", "shipped-schema"}


def _groq_setup(args, names):
    """Check the Groq model and return (conditions, client factory, manifest facts). Schema
    conditions are dropped if Groq will not decode under the schemas."""
    from .groq import DEFAULT_MODEL, GroqLLM, check_model
    args.model = args.model or DEFAULT_MODEL
    check_model(args.model)
    effort = args.reasoning_effort
    from harness import schemas
    probes = [schemas.reply_schema(), schemas.plan_schema(), schemas.VERDICT_SCHEMA,
              schemas.pick_schema()]
    if SCHEMA_CONDITIONS & set(names):
        prober = GroqLLM(args.model, reasoning_effort=effort)
        if not prober.supports_schema(probes):
            dropped = [n for n in names if n in SCHEMA_CONDITIONS]
            why = (f"Groq will not decode under these JSON schemas for {args.model} "
                   f"({prober.schema_error}), so {', '.join(dropped)} cannot run there.")
            names = [n for n in names if n not in SCHEMA_CONDITIONS]
            if getattr(args, "require_all", False) or not names:
                raise SystemExit(f"{why}\nNothing was run: without them there is nothing to "
                                 f"compare. Use --provider ollama.")
            print(f"{why} They are left out; run them with --provider ollama.")

    def factory(temperature, seed, task=None):
        return GroqLLM(args.model, temperature=temperature, seed=seed, reasoning_effort=effort)

    return names, factory, {"provider": "groq", "model_digest": None, "ollama_version": None,
                            "schema_mode": "strict", "reasoning_effort": GroqLLM(args.model, reasoning_effort=effort).reasoning_effort}


def _ollama_setup(args, names):
    """The same for a local model, with escalation to a bigger one if asked."""
    from harness.llm import LLM
    if not args.model:
        raise SystemExit("--model is required with --provider ollama (e.g. llama3.1:8b)")

    def client(model, temperature, seed):
        return LLM(model, num_ctx=args.num_ctx, temperature=temperature, seed=seed)

    env, bigger = None, getattr(args, "escalate_to", None)
    if bigger:
        from routing.escalate import Escalator, Rules
        from .runner import ollama_environment
        rules = Rules(mode=args.escalate_mode)
        env = {**ollama_environment(args.model), "escalate_to": f"{bigger} ({args.escalate_mode})"}
        client(bigger, 0.0, 42).chat([{"role": "user", "content": "ok"}], num_predict=1)

    def factory(temperature, seed, task=None):
        small = client(args.model, temperature, seed)
        return Escalator(small, client(bigger, temperature, seed), rules) if bigger else small

    # Load the model before the clock starts, so the first run's wall time is
    # not the model's load time.
    factory(0.0, 42).chat([{"role": "user", "content": "ok"}], num_predict=1)
    return names, factory, env


def _models(args):
    """The --model list; [None] stands for the provider's default."""
    return [m.strip() for m in (args.model or "").split(",") if m.strip()] or [None]


def _name(args, model):
    """--name may hold {model}; several models without it get one name each."""
    if not args.name:
        return None
    slug = f"{args.provider}-{(model or 'default').replace(':', '-').replace('/', '-')}"
    if "{model}" in args.name:
        return args.name.replace("{model}", slug)
    return args.name if len(_models(args)) == 1 else f"{args.name}-{slug}"


def _run(args):
    """`bench run`: one experiment per model, then its report."""
    from .errors import Stop
    from .report import report
    from .runner import run

    status, models = 0, _models(args)
    for model in models:
        # _name looks at args.model, so settle the name before narrowing it.
        name = _name(args, model)
        if args.escalate_to and args.provider != "ollama":
            raise SystemExit("--escalate-to needs --provider ollama")
        if args.escalate_to and not name:
            raise SystemExit("--escalate-to needs --name, so it cannot land in the small "
                             "model's own results")
        args.model = model
        names = conditions.expand(args.conditions)
        try:
            _need_embedder(names)
            setup = _groq_setup if args.provider == "groq" else _ollama_setup
            names, factory, env = setup(args, names)
            out = run(args.model, names, split=args.split, trials=args.trials,
                      temperature=args.temperature, budget=args.budget, num_ctx=args.num_ctx,
                      name=name, llm_factory=factory, heldout_ok=args.heldout,
                      env=env, limit=args.limit,
                      families=set(args.families.split(",")) if args.families else None)
        except Stop as exc:
            print(f"\nStopped: {exc}")
            print("Nothing from the interrupted run was recorded. The same command resumes.")
            return 2
        print()
        print(report(out, args.reference))
    return status


def _need_embedder(names):
    """Stop before the first run if a condition needs an embedding model that is not there."""
    from harness import embed
    from .errors import Stop
    if EMBED_CONDITIONS & set(names) and embed.Embedder.if_available() is None:
        raise Stop("shipped-embed needs a local embedding model and none answered. Start "
                   f"Ollama and run: ollama pull {embed.DEFAULT_MODEL}")


def _compare(args):
    """`bench compare`: one table over several experiments."""
    from .compare import compare
    print(compare(args.names, args.reference, args.name))


def _routing(args):
    """`bench routing`: measure tool routing and memory recall, without an agent."""
    from harness import embed
    from .routing import measure, render
    emb = embed.Embedder.if_available(args.embed_model)
    if emb is None:
        print(f"No local embedding model answered, so only the keyword column is filled. "
              f"To fill the other: ollama pull {args.embed_model}\n")
    text = render(measure(emb, args.split), args.embed_model if emb else None)
    print(text)
    if args.name:
        from .runner import RESULTS
        out = os.path.join(RESULTS, args.name)
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, "report.md"), "w", encoding="utf-8") as f:
            f.write(text + "\n")


def _tau(args):
    """`bench tau`: run the public benchmark τ-bench through the same loops."""
    from .errors import Stop
    from . import tau
    names = [n.strip() for n in args.conditions.split(",") if n.strip()]
    for n in names:
        conditions.get(n)
    try:
        setup = _groq_setup if args.provider == "groq" else _ollama_setup
        args.model = _models(args)[0]
        names, factory, _ = setup(args, names)
        out = tau.run(args.model, args.env, names, llm_factory=factory,
                      user_model=args.user_model, user_provider=args.user_provider,
                      budget=args.budget, limit=args.limit, name=args.name,
                      provider=args.provider)
    except Stop as exc:
        print(f"\nStopped: {exc}\nNothing from the interrupted run was recorded. "
              f"The same command resumes.")
        return 2
    print()
    print(tau.report(out))


def _tau_report(args):
    """`bench tau-report`: rewrite and print a τ-bench report."""
    from . import tau
    path = args.name if os.path.isdir(args.name) else os.path.join(tau.RESULTS, args.name)
    print(tau.report(path, args.reference))


def _plan(args):
    """`bench plan N`: everything one of the research plans needs, in order."""
    from .plans import run_plan
    return run_plan(args)


def _report(args):
    """`bench report`: rewrite and print an experiment's report."""
    from .report import report
    from .runner import RESULTS
    path = args.name if os.path.isdir(args.name) else os.path.join(RESULTS, args.name)
    print(report(path, args.reference))


def main(argv=None):
    """Parse the command line and run the chosen command."""
    raw = argparse.RawDescriptionHelpFormatter
    p = argparse.ArgumentParser(prog="python3 -m bench", description=__doc__, formatter_class=raw)
    sub = p.add_subparsers(dest="cmd", required=True, metavar="command")

    def command(name, about):
        return sub.add_parser(name, help=about, description=about,
                              formatter_class=argparse.ArgumentDefaultsHelpFormatter)

    pl = command("plan", "run one of the research plans (1-6) end to end")
    pl.add_argument("number", type=int, choices=range(1, 7))
    pl.add_argument("--provider", default="groq", choices=["ollama", "groq"],
                    help="where the agent's model runs")
    pl.add_argument("--model", help="override the plan's model(s), comma separated; in plan 4, "
                                    "the one model whose runs become training data")
    pl.add_argument("--step", help="one step of plan 2 (leave-one-out, add-one-in), 4 (data, "
                                   "train, eval, summary), 5 (routing, agent) or 6 (attack, "
                                   "cost, summary)")
    pl.add_argument("--limit", type=int, help="only the first N tasks, as a separate smoke-test "
                                              "experiment (not plan 4)")
    pl.add_argument("--setup", action="store_true", help="plan 3: install τ-bench first")
    pl.add_argument("--user-model", help="plan 3: the simulated customer's model")
    pl.add_argument("--user-provider", help="plan 3: where the customer runs: groq, or "
                                            "ollama_chat for this Mac")
    pl.add_argument("--dry-run", action="store_true",
                    help="print the commands, the cost and what is missing, then stop")
    pl.add_argument("--yes", action="store_true", help="skip the confirmation")

    command("list", "the task families, conditions and condition groups")
    a = command("audit", "check every grader with scripted agents; no model needed")
    a.add_argument("--split", default="all", choices=["dev", "heldout", "attack", "all"])

    r = command("run", "run an experiment: every task under every condition")
    r.add_argument("--provider", default="ollama", choices=["ollama", "groq"],
                   help="groq runs the model in the cloud (needs GROQ_API_KEY); "
                        "the tasks are synthetic, so nothing personal is sent")
    r.add_argument("--model", help="e.g. llama3.1:8b, or a comma list for one experiment each; "
                                   "with groq, openai/gpt-oss-20b when not given")
    r.add_argument("--reasoning-effort", default="low", choices=["low", "medium", "high"],
                   help="groq reasoning models only (gpt-oss); recorded in the manifest")
    r.add_argument("--conditions", default="main",
                   help="comma list of condition names and groups: main, ablations, "
                        "shipped-ablations, " + ", ".join(conditions.GROUPS))
    r.add_argument("--require-all", action="store_true",
                   help="stop if the provider cannot run every condition, instead of "
                        "leaving some out")
    r.add_argument("--split", default="dev",
                   choices=["dev", "heldout", "attack", "train", "all",
                            "sc-train", "sc-val", "sc-cal", "sc-seen", "sc-test"],
                   help="sc-* are the generated scenarios of plan 7 (python3 -m scenarios splits)")
    r.add_argument("--escalate-to", metavar="MODEL",
                   help="ollama only: a stronger model to hand stalled steps to")
    r.add_argument("--escalate-mode", default="until_progress",
                   choices=["step", "until_progress", "permanent"])
    r.add_argument("--heldout", action="store_true", help="confirm a run that touches held-out")
    r.add_argument("--trials", type=int, default=1,
                   help="1 = the deterministic run only; N adds N-1 sampled trials for pass^k")
    r.add_argument("--temperature", type=float, default=0.7, help="for the sampled trials")
    r.add_argument("--budget", type=int, default=20, help="model calls allowed per run")
    r.add_argument("--num-ctx", type=int, default=8192, help="context window, Ollama only")
    r.add_argument("--name", help="directory under bench/results/; may hold {model}")
    r.add_argument("--limit", type=int, help="first N tasks only (a smoke test)")
    r.add_argument("--families", help="comma list of families to run")
    r.add_argument("--reference", default="harness", help="what the others are paired against")

    rp = command("report", "rewrite and print an experiment's report")
    rp.add_argument("name")
    rp.add_argument("--reference", default="harness")

    cp = command("compare", "one table across several experiments (models, splits)")
    cp.add_argument("names", nargs="+", help="experiments under bench/results/")
    cp.add_argument("--reference", help="MODEL/CONDITION to pair every other row against")
    cp.add_argument("--name", help="also write it to bench/results/<name>/report.md")

    ro = command("routing", "tool-routing and memory recall, keyword vs embedding")
    ro.add_argument("--embed-model", default="nomic-embed-text")
    ro.add_argument("--split", default="all", choices=["dev", "heldout", "attack", "all"])
    ro.add_argument("--name", help="also write it to bench/results/<name>/report.md")

    t = command("tau", "τ-bench through the same loops (plan 3)")
    t.add_argument("--env", default="retail", choices=["retail", "airline"])
    t.add_argument("--provider", default="ollama", choices=["ollama", "groq"],
                   help="where the agent's model runs")
    t.add_argument("--model", help="the agent model; with groq, openai/gpt-oss-20b when not given")
    t.add_argument("--conditions", default="raw,native,harness,harness-schema")
    t.add_argument("--user-model", default="openai/gpt-oss-120b",
                   help="the simulated customer's model (litellm name)")
    t.add_argument("--user-provider", default="groq",
                   help="litellm provider for the customer; ollama_chat keeps it on this Mac")
    t.add_argument("--budget", type=int, default=40, help="model calls allowed per conversation")
    t.add_argument("--num-ctx", type=int, default=16384, help="context window, Ollama only")
    t.add_argument("--reasoning-effort", default="low", choices=["low", "medium", "high"])
    t.add_argument("--limit", type=int, help="first N conversations only (a smoke test)")
    t.add_argument("--name", help="directory under bench/results/")
    tr = command("tau-report", "rewrite and print a τ-bench report")
    tr.add_argument("name")
    tr.add_argument("--reference", default="harness")
    args = p.parse_args(argv)
    return {"list": _list, "audit": _audit, "run": _run, "report": _report,
            "routing": _routing, "tau": _tau, "tau-report": _tau_report,
            "plan": _plan, "compare": _compare}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main() or 0)
