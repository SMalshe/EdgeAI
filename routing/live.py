"""Live conditions for bench, spelled out in their names.

  inject-ROUTER[@POLICY][+OPTION...][#SIZE]

  ROUTER   oracle, random        diagnostics (routing/diagnostic.py)
           full                  every tool, through the injection code path
           keyword, bm25, embed  retrieval, nothing learned
           anything trained      a folder under routing/work/<ROUTING_RUN>/models/
  POLICY   k5     the 5 best              p95    95% probability mass
           t600   600 schema tokens       cal    the calibrated mass threshold
           default: p95 for probabilistic routers, k5 for the rest
  OPTION   fallback   widen after low confidence, a miss or a stall
           keep       leave the tool list alone while it still covers the choice
           discover   add the discover_tools query tool
           tail       tool docs at the end of the prompt, to keep the cache
  #SIZE    grow the registry to SIZE tools with distractors; also works on
           ordinary conditions (harness#50)

Everything but the tools in view is the `harness` condition, unchanged.
"""
import os
import re

from harness import agent, injection
from harness.agent import run_harness

from . import diagnostic, routers
from .data import WORK

RUN = os.environ.get("ROUTING_RUN", "pilot")
OPTIONS = ("fallback", "keep", "discover", "tail")
KEEP = 6                                 # spare tools worth carrying for an unchanged prompt
_NAME = re.compile(r"^inject-(?P<router>[a-z0-9_-]+)(?:@(?P<policy>[a-z]+\d*))?(?P<options>(?:\+[a-z]+)*)$")


def folder(name, run=None):
    """Where a trained router is saved."""
    return os.path.join(WORK, run or RUN, "models", name)


def router_of(name, run=None):
    """The router a condition name asks for, built in or loaded from disk."""
    simple = {"oracle": diagnostic.Oracle, "random": diagnostic.MatchedRandom, "full": injection.FullRouter,
              "keyword": routers.Keyword, "bm25": routers.BM25, "embed": routers.Embed}
    if name in simple:
        return simple[name]()
    path = folder(name, run)
    if not os.path.exists(os.path.join(path, "router.json")):
        raise KeyError(f"no router {name!r} in {path}; train it: python3 -m routing train --name {run or RUN}")
    return routers.load(path)


def policy_of(spec, router):
    """How many tools to show: from the name's @policy, or the router's default."""
    if getattr(router, "diagnostic", False):
        if spec:
            raise KeyError("the oracle and its random control choose their own size; drop the @policy")
        return injection.Policy("support")
    if isinstance(router, injection.FullRouter):
        return injection.Policy("mass", 1.0)
    if spec is None:
        return injection.Policy("mass", 0.95) if router.probabilistic else injection.Policy("topk", 5)
    if spec == "cal":
        policy = routers.calibrated(router)
        if policy is None:
            raise KeyError("this router has no calibrated threshold")
        return policy
    kind, number = spec[0], spec[1:]
    if kind not in "kpt" or not number.isdigit() or int(number) == 0:
        raise KeyError(f"unknown policy {spec!r}; use k5, p95, t600 or cal")
    return {"k": lambda n: injection.Policy("topk", n), "t": lambda n: injection.Policy("tokens", n),
            "p": lambda n: injection.Policy("mass", n / 10 ** len(number))}[kind](int(number))


def build(name, run=None):
    """The Injector a condition name describes."""
    m = _NAME.match(name)
    if not m:
        raise KeyError(f"cannot read {name!r}; the form is inject-ROUTER[@POLICY][+OPTION]")
    options = [o for o in m["options"].split("+") if o]
    unknown = set(options) - set(OPTIONS)
    if unknown:
        raise KeyError(f"unknown option {', '.join(unknown)}; known: {', '.join(OPTIONS)}")
    router = router_of(m["router"], run)
    policy = policy_of(m["policy"], router)
    try:
        return injection.Injector(router, policy, injection.Fallback() if "fallback" in options else None,
                                  discover="discover" in options, placement="tail" if "tail" in options else "system",
                                  keep=KEEP if "keep" in options else 0)
    except ValueError as exc:
        raise KeyError(str(exc))


def condition(name):
    """The benchmark condition for an inject-* name. Fails now if the name is wrong."""
    from bench.conditions import Condition
    build(name)                          # a typo or a missing model fails now, not mid-run

    def setup(model):
        agent.INJECT = build(name)
        _need_embedder(name, agent.INJECT.router)
    return Condition(name, run_harness, setup, f"the harness, tools chosen per step: {name}")


def sized(base, size):
    """Any condition with the registry grown to `size` tools."""
    from dataclasses import replace

    from . import distractors

    def setup(model):
        writes = distractors.install(size)
        base.setup(model)
        agent.EXTRA_WRITE_TOOLS = set(agent.EXTRA_WRITE_TOOLS) | writes
    return replace(base, name=f"{base.name}#{size}", setup=setup, description=f"{base.description}, {size} tools")


def _need_embedder(name, router):
    """Stop now if a router's embedding model is missing. Otherwise every step
    would fall back to the full registry and the run would look merely dull."""
    features = getattr(router, "features", None)
    if isinstance(router, routers.Embed):
        holder, model = router, router.model
    elif getattr(features, "text", "") == "embed":
        holder, model = features, features.embed_model
    else:
        return
    from bench.errors import Stop
    from harness.embed import Embedder
    holder.embedder = Embedder.if_available(model)
    if holder.embedder is None:
        raise Stop(f"{name} needs a local embedding model: ollama pull {model}")


def router_id(name):
    """Which trained weights a condition used, or None."""
    m = _NAME.match(name.split("#")[0])
    path = folder(m["router"]) if m else ""
    return routers.fingerprint(path) if os.path.exists(os.path.join(path, "router.json")) else None
