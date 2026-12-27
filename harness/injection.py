"""Probabilistic tool injection: which tool schemas the model sees, decided again
before every model call (docs/plans/7).

toolrouter.py picks tools once, from the task text, and lets a hidden tool back
in whenever the model names it. This decides at every step, from what has
happened so far, and what it hides is unavailable at dispatch too - otherwise
the experiment would measure prompt length, not selection.

The contract, one direction only:

  Tracker    the harness's own record of the run. Its view() is a StateView: an
             immutable snapshot holding only what the model could also know. No
             task graph, no grader, no simulator internals. Training examples
             are built by this same class, so the features a router is trained
             on are the ones it is given live.
  Router     scores(view, names) -> {tool: score}. Knows nothing about limits.
  Policy     turns scores into a set of tools: top-k, probability mass, or a
             schema-token budget.
  Fallback   widens the set after low confidence, a call to an unavailable
             tool, or a stall, and restores the full registry if that fails.
  Injector   runs the three, adds the controls and anything the harness itself
             just told the model to call, and returns a Decision with a reason.

Two things injection never does. It never grants permission: `authorized` is a
separate limit that no router, fallback or discovery can widen. And it never
fails closed: a router that raises or returns nonsense yields the full
authorized registry, with the reason recorded.

agent.INJECT is the switch, None by default.
"""
import math
import re
import time
from dataclasses import asdict, dataclass, field

from .tools import TOOLS, tool_docs

# Always visible, never routed, never a training target.
CONTROLS = ("think", "done", "say", "discover_tools")

_KNOWN = {"email_id": re.compile(r'"id":\s*"e\d+"'),
          "event_id": re.compile(r'"id":\s*"c\d+"'),
          "spreadsheet": re.compile(r"[\w.\-]+\.xlsx\b", re.I),
          "address": re.compile(r"[\w.+-]+@[\w-]+\.\w+")}


def domain_tools(names=None):
    """The tools a router chooses among: the registry minus the controls."""
    return [n for n in (TOOLS if names is None else names) if n not in CONTROLS]


# ------------------------------------------------------------------- state ---

@dataclass(frozen=True)
class StateView:
    """What is observable just before a model call."""
    request: str
    step: int = 0                    # model calls already spent
    budget: int = 0
    history: tuple = ()              # ((tool, ok), ...) executed domain calls, oldest first
    latest_observation: str = ""
    errors: int = 0                  # executed calls that returned an error
    rejected: int = 0                # replies the harness refused to run
    stalled: int = 0                 # replies in a row that produced nothing new
    known: tuple = ()                # argument kinds seen so far, e.g. ("email_id",)

    def to_dict(self):
        """Plain JSON form, as stored in step logs and training records."""
        d = asdict(self)
        d["history"] = [list(h) for h in self.history]
        d["known"] = list(self.known)
        return d

    @classmethod
    def from_dict(cls, d):
        """Rebuild a view from its JSON form."""
        d = dict(d)
        d["history"] = tuple((str(t), bool(ok)) for t, ok in d.get("history", ()))
        d["known"] = tuple(d.get("known", ()))
        return cls(**d)


class Tracker:
    """Builds StateViews from receipts: what ran, and what came back."""

    def __init__(self, request, budget=0):
        self.request, self.budget = str(request), budget
        self.history, self.latest = [], ""
        self.errors = self.rejected = self.stalled = 0
        self.known = set()
        self._seen = set()
        self._learn(self.request)

    def _learn(self, text):
        """Note which kinds of id or file name the run has now seen."""
        self.known |= {k for k, rx in _KNOWN.items() if rx.search(str(text))}

    def observe(self, name, args, ok, obs):
        """An executed call and its (truncated) result, as the model saw it."""
        if name in CONTROLS:
            self.stalled += 1
            return
        self.history.append((name, bool(ok)))
        self.latest = str(obs)
        if ok:
            self._learn(obs)
        else:
            self.errors += 1
        receipt = (name, repr(sorted((args or {}).items(), key=lambda kv: kv[0])), str(obs))
        self.stalled = 0 if ok and receipt not in self._seen else self.stalled + 1
        self._seen.add(receipt)

    def reject(self):
        """A reply that was not run: malformed, invalid, unavailable, repeated."""
        self.rejected += 1
        self.stalled += 1

    def view(self, step=0):
        """The current state as an immutable StateView."""
        return StateView(self.request, step, self.budget, tuple(self.history), self.latest,
                         self.errors, self.rejected, self.stalled, tuple(sorted(self.known)))

    def clone(self):
        """An independent copy, for continuing a run from a snapshot."""
        t = Tracker(self.request, self.budget)
        t.history, t.latest = list(self.history), self.latest
        t.errors, t.rejected, t.stalled = self.errors, self.rejected, self.stalled
        t.known, t._seen = set(self.known), set(self._seen)
        return t


# ------------------------------------------------------------------ policy ---

def schema_tokens(names, with_examples=True):
    """Prompt cost of showing these tools, at the usual 4 characters a token."""
    return len(tool_docs(with_examples=with_examples, names=names)) // 4 if names else 0


@dataclass(frozen=True)
class Policy:
    """How scores become a set.

      topk     the k best
      mass     the smallest prefix whose probability reaches `value`. Only for
               routers whose scores ARE a distribution over tools: independent
               sigmoids or BM25 scores do not sum to anything meaningful, so
               the Injector refuses the combination.
      tokens   the longest prefix whose schemas fit in `value` tokens
      support  every tool with a score above zero (the oracle diagnostic)
    """
    kind: str = "mass"
    value: float = 0.95
    max_tokens: int = 0              # a context limit on top of any kind; 0 = none
    floor: float = 0.0               # mass only: stop at a tool this small next to the best one. Among
                                     # 200 tools a little mass on each useless one adds up to dozens shown.

    def __post_init__(self):
        if self.kind not in ("topk", "mass", "tokens", "support"):
            raise ValueError(f"unknown policy {self.kind!r}")

    def choose(self, ranked):
        """ranked: [(tool, score)] best first. Never empty unless ranked is."""
        if self.kind == "support":
            out = [n for n, s in ranked if s > 0]
        elif self.kind == "topk":
            out = [n for n, _ in ranked[:max(1, int(self.value))]]
        elif self.kind == "tokens":
            out = self._fit([n for n, _ in ranked], self.value)
        else:
            total = sum(s for _, s in ranked)
            out, mass = [], 0.0
            for n, s in ranked:
                if s < self.floor * ranked[0][1]:
                    break
                out.append(n)
                mass += s / total if total else 0.0
                if mass >= self.value - 1e-9:
                    break
        return self._fit(out, self.max_tokens) if self.max_tokens else out

    @staticmethod
    def _fit(names, limit):
        """Keep names in order until their docs exceed the token limit; always at least one."""
        out, used = [], 0
        for n in names:
            used += schema_tokens([n])
            if out and used > limit:
                break
            out.append(n)
        return out


@dataclass(frozen=True)
class Fallback:
    """When to stop trusting the selection. Each trigger widens by one level:
    1 doubles the set, 2 restores the full authorized registry. A new result
    drops back to level 0, unless the full registry was needed `sticky` times,
    which means narrowing is not working for this run."""
    min_confidence: float = 0.4      # top probability below this; ignored for plain scores
    stall: int = 2
    sticky: int = 2


@dataclass
class Decision:
    """Which tools one step showed, and the evidence behind the choice."""
    names: tuple                     # what the model sees, registry order
    selected: tuple                  # what the policy alone chose, best first
    reason: str
    scores: dict = field(default_factory=dict)
    confidence: float = 0.0
    level: int = 0
    pinned: tuple = ()
    schema_tokens: int = 0
    router_ms: float = 0.0
    error: str = ""

    def to_dict(self):
        """Plain JSON form for the step log."""
        d = asdict(self)
        d["scores"] = {k: round(float(v), 5) for k, v in self.scores.items()}
        d["names"], d["selected"], d["pinned"] = map(list, (self.names, self.selected, self.pinned))
        d["router_ms"] = round(self.router_ms, 3)
        return d


# ---------------------------------------------------------------- injector ---

class Injector:
    """One run's worth of decisions. begin() resets it.

    router          .scores(view, names) -> {tool: score}, and .probabilistic
    placement       "system" puts the selected docs in the system prompt, where
                    the full registry sits. Changing them there invalidates the
                    server's prompt cache for the WHOLE conversation after it,
                    so fewer tokens can still mean more work. "tail" appends
                    them to the newest message instead: the conversation stays
                    cached and only the docs are re-read.
    keep            0 = choose afresh every step. N = leave the last set alone
                    while it still holds everything wanted now and at most N
                    tools more. A prompt that did not change is a prompt the
                    server need not read again, and since the set shown is always
                    a superset of the one chosen, it can never hide more.
    """

    def __init__(self, router, policy=None, fallback=None, discover=False,
                 authorized=None, placement="system", keep=0):
        self.router = router
        self.policy = policy or Policy()
        if self.policy.kind == "mass" and not getattr(router, "probabilistic", False):
            raise ValueError("a probability-mass policy needs a router whose scores are a "
                             "distribution; use topk or tokens")
        if placement not in ("system", "tail"):
            raise ValueError(f"unknown placement {placement!r}")
        self.fallback, self.discover, self.placement, self.keep = fallback, discover, placement, keep
        self._limit = None if authorized is None else frozenset(authorized)
        self.names = ()
        self._reset()

    def _reset(self):
        """Forget everything learned during the previous run."""
        self.level = self.full_count = 0
        self._pins, self._found = set(), set()
        self._missed, self._last = False, None

    def begin(self):
        """Start a run with every authorized tool in view."""
        self._reset()
        if self.discover:
            TOOLS["discover_tools"] = self._discover_spec()
        self.names = tuple(self.authorized())

    def end(self):
        """Remove the discovery tool this injector may have added."""
        TOOLS.pop("discover_tools", None)

    def authorized(self):
        """Every tool this run may use, whatever any router thinks."""
        return [n for n in TOOLS if self._limit is None or n in self._limit or n in CONTROLS]

    def available(self, name):
        """Whether the model may call this tool in the current step."""
        return name in self.names

    def pin(self, names):
        """Tools the harness itself just told the model to call. Showing "call
        read_email first" without read_email would be the scaffolding setting
        a trap. Lasts for one decision."""
        self._pins |= set(names)

    def missed(self, name):
        """The model called a real tool that is not in view."""
        self._missed = True

    def step(self, view):
        """Choose the tools for the next model call: score them, apply the policy, widen if the
        run is in trouble. A router that fails is recorded and never ends the run."""
        allowed = self.authorized()
        domain = domain_tools(allowed)
        pinned = tuple(n for n in domain if n in self._pins | self._found)
        t0 = time.perf_counter()
        error, scores = "", {}
        try:
            raw = self.router.scores(view, domain)
            scores = {n: float(raw[n]) for n in domain if n in raw}
            if not scores or not all(math.isfinite(s) for s in scores.values()):
                raise ValueError("no usable scores")
        except Exception as exc:         # a broken router must never strand a run
            error = f"{type(exc).__name__}: {exc}"
        ms = 1000 * (time.perf_counter() - t0)

        if error:
            chosen, reason, confidence = domain, "router_error", 0.0
        else:
            # Registry order breaks ties, so equal scores never reorder a prompt.
            ranked = sorted(scores.items(), key=lambda kv: -kv[1])
            total = sum(scores.values())
            confidence = (ranked[0][1] / total if total > 0
                          and getattr(self.router, "probabilistic", False) else 0.0)
            chosen, reason = self.policy.choose(ranked), self.policy.kind
            if self.fallback:
                chosen, reason = self._widen(view, ranked, chosen, reason, confidence, domain)
        self._pins, self._missed = set(), False
        show = set(chosen) | set(pinned)
        if self.keep and self._last and show <= self._last and len(self._last) <= len(show) + self.keep:
            show, reason = self._last, f"{reason}:kept"
        self._last = show
        self.names = tuple(n for n in allowed if n in show or n in CONTROLS)
        return Decision(self.names, tuple(chosen), reason, scores, confidence, self.level,
                        pinned, schema_tokens(self.names), ms, error)

    def _widen(self, view, ranked, chosen, reason, confidence, domain):
        """Show more tools when the run is stuck, asked for a hidden one, or the router is
        unsure: first twice as many, then all of them."""
        fb, why = self.fallback, ""
        if self._missed:
            why = "unavailable_tool"
        elif view.stalled >= fb.stall:
            why = "stalled"
        elif view.stalled == 0 and self.full_count < fb.sticky:
            self.level = 0
        if why:
            self.level = min(2, self.level + 1)
            self.full_count += self.level == 2
        elif getattr(self.router, "probabilistic", False) and confidence < fb.min_confidence:
            why = "low_confidence"       # widens this step only; it is not a failure
            if self.level == 0:
                return [n for n, _ in ranked[:2 * len(chosen)]], f"fallback:{why}"
        if self.level == 2:
            return domain, f"fallback:full:{why or 'sticky'}"
        if self.level == 1:
            return [n for n, _ in ranked[:2 * len(chosen)]], f"fallback:{why or 'holding'}"
        return chosen, reason

    # ---- discovery, a separately measured intervention ----
    def _discover_spec(self):
        """The optional discover_tools entry, which lets the model ask for a tool it cannot see."""
        from . import toolrouter

        def run(world, memory, args):
            need = str(args.get("need") or "").strip()
            allowed = set(domain_tools(self.authorized()))
            hits = [n for n in toolrouter.find(need) if n in allowed] if need else []
            if not hits:
                return "No tool matches that. Describe the action, e.g. 'read a spreadsheet'."
            self._found |= set(hits)
            return "These tools are now available to you:\n" + tool_docs(True, names=hits)

        return {"desc": "Ask for a tool you cannot see. Describe what you are trying to do "
                        "and the matching tools are added to your list.",
                "params": {"need": ("string, what you are trying to do", True)},
                "example": {"tool": "discover_tools", "args": {"need": "create a calendar event"}},
                "run": run}


class FullRouter:
    """Every tool, equally likely. Under any policy that keeps them all this is
    the full registry, through the same code path as a real router."""
    probabilistic = True

    def scores(self, view, names):
        """Every tool equally likely, which leaves all of them in view."""
        return {n: 1.0 / len(names) for n in names}
