"""The conditions a benchmark run compares, and the one place they are applied.

Systems:
  raw             run_raw: the tool list in a prompt, strict parsing. The floor.
  native          Ollama's own tool calling. What most people actually build.
  schema          raw's loop with every reply constrained to one valid call.
  harness         run_harness with the DEFAULT profile: the research harness.
  harness-schema  the harness, with schema-constrained decoding in place of
                  plain JSON mode.
  shipped         what the Agent Lab app runs on the simulated office: the
                  model's own profile, tool routing, the chat reply rules and
                  say tool, the wait guard, the sent/drafts tools and the
                  simulated-mailbox marker.

Ablations: "<harness|shipped>-no-<part>" is that system with one part turned
off, e.g. harness-no-verify, shipped-no-routing. ABLATIONS lists the parts.

Add-one-in: "harness-bare" is the harness prompt and loop with every part
turned off; "harness-only-<part>" is bare plus that one part. Leave-one-out
misses parts that only help together; this catches them. (bare is not raw:
it keeps the harness's prompt and response shape, so it isolates the parts
from the prompt they sit in.)

Schema decoding (docs/plans/1): harness-schema (one constrained call per
step, "union"), harness-schema2 ("two_step"), shipped-schema (the app's
configuration, where the schema follows the routed tools).

Defences (docs/plans/6): "<harness|shipped>+<defence>" adds one, and
"+defences" adds all four, e.g. harness+spotlight, shipped+defences.

Embeddings (docs/plans/5): shipped-embed routes tools and recalls memory by
embedding similarity as well as keywords. It needs a local Ollama embedding
model and stops the run without one: on keywords alone it would be shipped
under another name, and the comparison would be shipped against itself.

Injection (docs/plans/7): inject-<router>[@policy][+option], and #N after any
condition to grow its registry to N tools. routing/live.py has the grammar.

Every condition gets the same call budget, the same tools underneath and the
same observation truncation. The harness's module-level settings and the tool
registry are process-global, so applied() resets them to a known baseline
before every run and restores them after: one condition can never leak into
the next one's measurement.
"""
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Callable

from harness import agent, chat, mailbox, mailmode, memory, profiles, toolrouter, world as world_mod
from harness.agent import run_harness, run_raw
from harness.tools import TOOLS

from .baselines import run_native, run_schema
from .errors import Stop

# The registry as it was when the benchmark was imported, before any runner
# could add say, request_tools or the mailbox tools to it.
_PRISTINE_TOOLS = {name: dict(spec) for name, spec in TOOLS.items()}

_AGENT_GLOBALS = ("PROFILE", "MAX_CALLS", "EXTRA_RULES", "EXTRA_WRITE_TOOLS",
                  "ROUTE_TOOLS", "WAIT_GUARD", "ABLATE", "SCHEMA_DECODE", "DEFENCES",
                  "SIM_TODAY", "SIM_TODAY_HUMAN", "EVENT_HOOK", "INJECT", "STEP_HOOK")

# part -> (what turning it off removes, how). "profile" parts are switched
# through the Profile dataclass, "code" parts through agent.ABLATE.
ABLATIONS = {
    # the ten original additions
    "examples":          ("a worked example per tool in the prompt", "code"),
    "json_mode":         ("JSON-mode decoding of the driver's replies", "code"),
    "lenient_parse":     ("lenient JSON extraction (falls back to strict parsing)", "code"),
    "repair":            ("deterministic argument repair", "code"),
    "validate":          ("schema validation with corrective feedback before running", "code"),
    "normalize":         ("date/time argument normalization", "code"),
    "plan":              ("the tool-grounded plan step (and the guards built on it)", "profile"),
    "loop_break":        ("suppressing repeated calls against an unchanged world", "profile"),
    "verify":            ("the verifier pass before accepting done", "profile"),
    "memory":            ("auto-injection of matching long-term memories", "profile"),
    # the guards added since
    "date_check":        ("the write-date cross-check against the task", "code"),
    "plan_write_check":  ("questioning a write the plan never named (and the re-plan inside it)", "code"),
    "replan":            ("one re-plan after a read reveals unplanned work", "code"),
    "unread_file_check": ("questioning a document write while a named file is unopened", "code"),
    "read_first_nudge":  ("the read-before-write nudge", "code"),
    "repeat_delete":     ("deleting repeated exchanges from the context", "code"),
    "think_nudge":       ("the 'stop thinking and act' nudge", "code"),
    # app-only parts, ablatable on shipped
    "routing":           ("per-task tool routing", "shipped"),
    "wait_guard":        ("the wait guard and its rules", "shipped"),
    "chat_rules":        ("the chat reply rules and the say tool", "shipped"),
}

_PROFILE_OFF = {"plan": dict(plan=False), "loop_break": dict(loop_break=False),
                "verify": dict(verify_rounds=0), "memory": dict(memory_k=0)}


@dataclass(frozen=True)
class Condition:
    """One thing being compared: a loop, and how to set the harness up for it."""
    name: str
    loop: Callable
    setup: Callable          # setup(model) -> None, run inside applied()
    description: str


def _reset(budget):
    """Put every harness switch and the tool registry back to the default."""
    agent.set_profile(profiles.DEFAULT)
    agent.MAX_CALLS = budget
    agent.EXTRA_RULES = ""
    agent.EXTRA_WRITE_TOOLS = set()
    agent.ROUTE_TOOLS = False
    agent.WAIT_GUARD = False
    agent.ABLATE = frozenset()
    agent.SCHEMA_DECODE = None
    agent.DEFENCES = frozenset()
    toolrouter.EMBED = None
    memory.EMBEDDER = None
    memory.SUPERSEDE = None
    agent.SIM_TODAY = world_mod.SIM_TODAY
    agent.SIM_TODAY_HUMAN = world_mod.SIM_TODAY_HUMAN
    agent.EVENT_HOOK = None
    agent.INJECT = None
    toolrouter.end()
    TOOLS.clear()
    TOOLS.update({name: dict(spec) for name, spec in _PRISTINE_TOOLS.items()})


def _nothing(model):
    """Setup for a condition that runs the defaults."""
    pass


def _schema(mode, base=None):
    """Setup that turns on schema-constrained decoding, on top of another setup if given."""
    def setup(model):
        if base:
            base(model)
        agent.SCHEMA_DECODE = mode
    return setup


def _shipped(model, off=frozenset()):
    """Mirrors webui/runner.py's configuration for a run with no real
    account and no --root, apart from the call budget, which the benchmark
    holds equal across conditions."""
    agent.set_profile(profiles.for_model(model))
    agent.ROUTE_TOOLS = "routing" not in off
    if "chat_rules" not in off:
        agent.EXTRA_RULES += chat.reply_rules()
        chat.enable_say()
    if "wait_guard" not in off:
        agent.WAIT_GUARD = True
        agent.EXTRA_RULES += agent.WAIT_RULES
    mailmode.mark_simulated(TOOLS)
    mailbox.enable()
    agent.EXTRA_WRITE_TOOLS = set(agent.EXTRA_WRITE_TOOLS) | mailbox.WRITE_TOOLS


SYSTEMS = {
    "raw": Condition("raw", run_raw, _nothing,
                     "tool list in the prompt, strict parsing, nothing else"),
    "native": Condition("native", run_native, _nothing,
                        "Ollama native tool calling"),
    "schema": Condition("schema", run_schema, _nothing,
                        "raw loop, schema-constrained replies"),
    "harness": Condition("harness", run_harness, _nothing,
                         "the harness, DEFAULT profile"),
    "harness-schema": Condition("harness-schema", run_harness, _schema("union"),
                                "the harness with schema-constrained decoding"),
    "shipped": Condition("shipped", run_harness, _shipped,
                         "what the app runs: model profile, routing, chat rules, wait guard"),
    "harness-schema2": Condition("harness-schema2", run_harness, _schema("two_step"),
                                 "the harness, tool name then arguments, each constrained"),
    "shipped-schema": Condition("shipped-schema", run_harness, _schema("union", _shipped),
                                "shipped with schema decoding over the routed tools"),
    "shipped-embed": Condition("shipped-embed", run_harness, lambda m: _embed(m),
                               "shipped with embedding tool routing and memory recall"),
    "harness-bare": Condition("harness-bare", run_harness, lambda m: _bare(),
                              "the harness prompt and loop with every part off"),
}

# The ten original additions, for add-one-in.
ORIGINAL_PARTS = ("examples", "json_mode", "lenient_parse", "repair", "validate",
                  "normalize", "plan", "loop_break", "verify", "memory")


def _bare(keep=None):
    """Switch every part of the harness off, except the one to keep."""
    agent.ABLATE = frozenset(p for p, (_, kind) in ABLATIONS.items()
                             if kind == "code" and p != keep)
    agent.set_profile(replace(agent.PROFILE, **{
        k: v for p, off in _PROFILE_OFF.items() if p != keep for k, v in off.items()}))


def _only(part):
    """The bare harness plus one part: what does it add by itself?"""
    if part not in ORIGINAL_PARTS:
        raise KeyError(f"add-one-in covers the ten original parts: {', '.join(ORIGINAL_PARTS)}")
    return Condition(f"harness-only-{part}", run_harness, lambda m: _bare(keep=part),
                     f"bare harness plus {ABLATIONS[part][0]}")


def _embed(model):
    """The shipped configuration with embedding-based routing and memory."""
    from harness import embed
    _shipped(model)
    embedder = embed.Embedder.if_available()
    if embedder is None:
        raise Stop("shipped-embed needs a local embedding model and none answered. Start "
                   f"Ollama and run: ollama pull {embed.DEFAULT_MODEL}")
    toolrouter.EMBED = memory.EMBEDDER = embedder
    memory.SUPERSEDE = 0.85


def _defended(base, which):
    """A condition with one prompt-injection defence, or all of them."""
    names = agent.DEFENCE_NAMES if which == "defences" else (which,)
    if any(n not in agent.DEFENCE_NAMES for n in names):
        raise KeyError(f"unknown defence {which!r}; known: {', '.join(agent.DEFENCE_NAMES)}, defences")

    def setup(model):
        if base == "shipped":
            _shipped(model)
        agent.DEFENCES = frozenset(names)

    return Condition(f"{base}+{which}", run_harness, setup, f"{base} with {', '.join(names)}")

MAIN = ("raw", "native", "schema", "harness", "harness-schema", "shipped")


def _ablated(base, part):
    """A condition with one part removed: what is lost without it?"""
    if part not in ABLATIONS:
        raise KeyError(f"unknown part {part!r}; known: {', '.join(ABLATIONS)}")
    kind = ABLATIONS[part][1]
    if kind == "shipped" and base != "shipped":
        raise KeyError(f"{part!r} only exists in the shipped configuration")

    def setup(model):
        if base == "shipped":
            _shipped(model, off=frozenset([part]))
        if kind == "profile":
            agent.set_profile(replace(agent.PROFILE, **_PROFILE_OFF[part]))
        elif kind == "code":
            agent.ABLATE = frozenset(agent.ABLATE | {part})

    return Condition(f"{base}-no-{part}", run_harness, setup,
                     f"{base} without {ABLATIONS[part][0]}")


def get(name):
    """The condition with this name. Names combine, e.g. harness-no-plan or harness#50."""
    base, _, size = name.partition("#")
    if size:                             # any condition, with distractor tools added
        from routing.live import sized
        if not size.isdigit() or int(size) < 14:
            raise KeyError(f"registry size must be a number from 14 up, got {size!r}")
        return sized(get(base), int(size))
    if name.startswith("inject-"):
        from routing.live import condition
        return condition(name)
    if name in SYSTEMS:
        return SYSTEMS[name]
    if name.startswith("harness-only-"):
        return _only(name[len("harness-only-"):])
    for base in ("harness", "shipped"):
        if name.startswith(base + "+"):
            return _defended(base, name[len(base) + 1:])
    for base in ("harness", "shipped"):
        prefix = f"{base}-no-"
        if name.startswith(prefix):
            return _ablated(base, name[len(prefix):])
    raise KeyError(f"unknown condition {name!r}")


def ablation_names(base="harness"):
    """Every 'without one part' condition for a base."""
    return [f"{base}-no-{p}" for p, (_, kind) in ABLATIONS.items()
            if kind != "shipped" or base == "shipped"]


GROUPS = {
    "add-one-in": lambda: ["harness-bare"] + [f"harness-only-{p}" for p in ORIGINAL_PARTS],
    "schema": lambda: ["harness", "harness-schema", "harness-schema2", "shipped", "shipped-schema"],
    "defences": lambda: ["raw", "harness"] + [f"harness+{d}" for d in agent.DEFENCE_NAMES]
                        + ["harness+defences", "shipped", "shipped+defences"],
    "embed": lambda: ["shipped", "shipped-embed"],
    # docs/plans/7, on the scenario splits (--split sc-val)
    "oracle": lambda: ["harness", "inject-oracle", "inject-random"],
    "retrieval": lambda: ["harness", "inject-keyword", "inject-bm25"],
    "routers": lambda: ["harness", "inject-markov", "inject-linear", "inject-pair@cal"],
    "policies": lambda: ["harness"] + [f"inject-pair@{p}" for p in ("k3", "k5", "p90", "p95", "cal")],
    "injection-options": lambda: ["harness", "inject-pair@cal"] + [
        f"inject-pair@cal+{o}" for o in ("fallback", "keep", "discover", "tail")],
}


def expand(spec):
    """'main', 'ablations', 'shipped-ablations', a GROUPS name, or a comma
    list of names."""
    out = []
    for part in [p.strip() for p in spec.split(",") if p.strip()]:
        if part == "main":
            out += MAIN
        elif part == "ablations":
            out += ablation_names("harness")
        elif part == "shipped-ablations":
            out += ablation_names("shipped")
        elif part in GROUPS:
            out += GROUPS[part]()
        else:
            get(part)            # fail now, not three hours into a run
            out.append(part)
    seen = set()
    return [c for c in out if not (c in seen or seen.add(c))]


@contextmanager
def applied(condition, model, budget):
    """Run one condition with a clean, known configuration, then put every
    global back exactly as it was."""
    saved = {k: getattr(agent, k) for k in _AGENT_GLOBALS}
    saved_other = (toolrouter.EMBED, memory.EMBEDDER, memory.SUPERSEDE)
    saved_tools = {name: dict(spec) for name, spec in TOOLS.items()}
    try:
        _reset(budget)
        condition.setup(model)
        yield condition.loop
    finally:
        toolrouter.end()
        for k, v in saved.items():
            setattr(agent, k, v)
        toolrouter.EMBED, memory.EMBEDDER, memory.SUPERSEDE = saved_other
        TOOLS.clear()
        TOOLS.update(saved_tools)
