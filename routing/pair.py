"""A router that reads the tool, not its name on a list.

A classifier has one output per tool it was trained on, so a new tool can never
be scored. This scores a (state, tool) pair from features any tool has - how
its text matches the request and the latest result, what sort of action it is,
whether its arguments are in hand yet - and normalizes over whichever tools are
offered. That is what makes a 200-tool registry, or a tool added tomorrow, a
question it can be asked.

It is a small ensemble. Each member never saw one fold of the training families,
so where they disagree the state is unfamiliar, and averaging them spreads the
probability - and with it the tools shown - instead of guessing with confidence.
"""
import math
import re

import numpy as np

from harness import toolrouter
from harness.tools import TOOLS

from .routers import BM25, Router, _words, dense, softmax

VERBS = {"look": ("list", "read", "get", "search", "recall", "find"), "make": ("create", "add", "set", "save", "schedule"),
         "change": ("update", "move", "edit"), "remove": ("cancel", "delete", "archive"), "tell": ("send", "share", "post")}
# Words that ask for each sort of action. "Drop it" and "it is off" name no tool,
# so text matching alone cannot see that they want one that removes things.
ASKS = {"look": "check find look see read open what when which who whose does did is are list summarize answer according",
        "make": "add book create make put schedule set store save remember remind note build turn write prepare record keep plan",
        "change": "move change rename shift push extend shorten lengthen update edit reschedule instead longer call called",
        "remove": "cancel delete drop remove scrap off clear skip rid",
        "tell": "tell send email message reply answer let notify ping inform share write forward respond"}
ASKS = {k: frozenset(v.split()) for k, v in ASKS.items()}
_CLAUSE = re.compile(r"[.;:?!]\s+|,?\s+(?:and|then|also|but|plus)\s+|,\s+")
NEEDS = {"email_id": "email", "event_id": "event", "spreadsheet": "spreadsheet"}


def verb(name):
    """What kind of action a tool name starts with."""
    first = name.split("_")[0]
    return next((v for v, ws in VERBS.items() if first in ws), "other")


def _noun(name):
    """What a tool name acts on, as singular words."""
    return {w.rstrip("s") for w in name.split("_")[1:]}


class Pair(Router):
    """Scores a (state, tool text) pair, so it can rank tools it was never trained on."""
    kind = "pair"

    def __init__(self, members=(), temperature=1.0):
        """members: one list of layers per model; their probabilities are averaged."""
        self.members, self.temperature = list(members), temperature
        self._bm25 = BM25()
        self._asked = {}

    def asked(self, request, names):
        """{tool: (how well the request matches it, best match by any one
        clause, sort of action asked for)}, each 0..1. The clauses matter when a
        request holds two jobs: the longer one would drown the other out."""
        key = (request, tuple(names))
        if key not in self._asked:
            if len(self._asked) > 4000:
                self._asked.clear()
            def match(text):
                words = toolrouter._expand(toolrouter._tokens(text))
                got = {n: toolrouter.score(words, n, TOOLS[n]) for n in names}
                top = max(got.values()) or 1
                return {n: s / top for n, s in got.items()}
            whole, parts = match(request), [match(c) for c in _CLAUSE.split(request) if len(c.split()) > 1]
            words = set(re.findall(r"[a-z]+", re.sub(r"'[^']*'", " ", request.lower())))
            self._asked[key] = {n: (whole[n], max([p[n] for p in parts], default=whole[n]),
                                    float(bool(words & ASKS.get(verb(n), frozenset())))) for n in names}
        return self._asked[key]

    def matrix(self, view, names):
        """One row of features per tool."""
        req = self._bm25._one(_words(view.request), names)
        obs = self._bm25._one(_words(view.latest_observation[:400]), names)
        top_r, top_o = max(req.values()) or 1.0, max(obs.values()) or 1.0
        said = {w.rstrip("s") for w in _words(view.request)}
        last = view.history[-1] if view.history else ("", True)
        counts = {}
        for t, _ in view.history:
            counts[t] = counts.get(t, 0) + 1
        looked = sum(verb(t) == "look" for t, _ in view.history)
        phase = [float(not view.history), min(1.0, looked / 3), min(1.0, (len(view.history) - looked) / 3)]
        last_verb = [float(verb(last[0]) == v) for v in VERBS] if last[0] else [0.0] * len(VERBS)
        asked, rows = self.asked(view.request, names), []
        ran = {t for t, ok in view.history if ok}
        done_kinds = {verb(t) for t in ran}
        for n in names:
            v, noun = verb(n), _noun(n)
            kind = [float(v == k) for k in VERBS]
            wants = next((k for k, w in NEEDS.items() if w in noun and ("id" in TOOLS[n]["params"]
                          or k == "spreadsheet" and v == "look")), None)
            row = [req[n] / top_r, obs[n] / top_o, math.log1p(req[n]),
                   len(noun & said) / max(1, len(noun)), float(n == last[0]), float(n == last[0] and not last[1]),
                   math.log1p(counts.get(n, 0)), float(bool(noun & _noun(last[0]))) if last[0] else 0.0,
                   float(wants is None), float(wants in view.known), float(wants is not None and wants not in view.known),
                   math.log1p(view.stalled) * float(n == last[0])]
            row += kind
            # The interactions that carry the workflow: what sort of action
            # this is, against how far along the run is and what just happened.
            row += [k * p for k in kind for p in phase + last_verb]
            row += [k * row[0] for k in kind]
            whole, clause, intent = asked[n]
            new = float(n not in ran)
            row += [whole, clause, intent, new, new * whole, new * clause, new * intent,
                    intent * float(v not in done_kinds), clause * intent, new * clause * intent,
                    float(bool(view.history) and not last[1])]
            rows.append(row)
        return np.array(rows, np.float32)

    def scores(self, view, names):
        """Probabilities over the given tools, averaged over the member models."""
        X = self.matrix(view, names)
        p = np.mean([softmax(dense(m, X)[:, 0] / self.temperature) for m in self.members], axis=0)
        return dict(zip(names, map(float, p)))

    def parameters(self):
        """The number of trained weights."""
        return sum(W.size + b.size for m in self.members for W, b in m)

    def state(self):
        return {"temperature": self.temperature, "members": len(self.members)}

    def weights(self):
        return {f"{k}{j}_{i}": a for j, m in enumerate(self.members) for i, layer in enumerate(m) for k, a in zip("Wb", layer)}
