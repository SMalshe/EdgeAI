"""From "what did a demonstration do next" to "what makes THIS model succeed".

Imitation is a stand-in. The question that matters is P(success | state, model,
tools shown), and the only honest data for it is counterfactual: one state,
continued several ways (recovery.counterfactual). This fits that estimate and
uses it for the two later decisions in the plan:

  choose()     the (model, tool set) worth most: P(success) minus a price on
               its cost, among a few sensible candidates - never all 2^N
  escalation   the same comparison with only the model changing. A state where
               the small model fails is not by itself a reason to escalate; one
               where the bigger model does better by more than it costs is.

Repeats of a state are not independent, so fitting and evaluation split by
scenario.
"""
import collections
from dataclasses import dataclass

import numpy as np

from harness.injection import StateView, domain_tools, schema_tokens

from .features import Featurizer
from .routers import dense


@dataclass(frozen=True)
class Candidate:
    """One way to take the next step: a model, a set of tools, and its cost."""
    model: str
    tools: tuple
    cost: float = 0.0                    # anything comparable: seconds, tokens, joules


class Outcome:
    """Predicts whether a run will pass, from its state, the model and the tools shown."""

    def __init__(self, features, models, names, layers):
        self.features, self.models, self.names, self.layers = features, list(models), list(names), layers

    def _extra(self, model, tools):
        """The model and the shown tools, as features."""
        shown = set(self.names if tools is None else tools)
        return ([float(model == m) for m in self.models] + [float(n in shown) for n in self.names]
                + [len(shown & set(self.names)) / len(self.names)])

    def matrix(self, items):
        """items: [(StateView, model, tools)]"""
        X = self.features.transform([v for v, _, _ in items])
        return np.concatenate([X, np.array([self._extra(m, t) for _, m, t in items], np.float32)], axis=1)

    def success(self, items):
        """Predicted chance of passing for each (view, model, tools)."""
        z = dense(self.layers, self.matrix(items))[:, 0]
        return 1 / (1 + np.exp(-z))

    def choose(self, view, candidates, price=0.0):
        """The best candidate and every value, for the record."""
        if not candidates:
            raise ValueError("no candidates")
        p = self.success([(view, c.model, c.tools) for c in candidates])
        value = p - price * np.array([c.cost for c in candidates])
        return candidates[int(np.argmax(value))], [(c, float(a), float(b)) for c, a, b in zip(candidates, p, value)]

    def escalation_gain(self, view, small, big, tools=None):
        """How much switching to the big model is predicted to help."""
        a, b = self.success([(view, small, tools), (view, big, tools)])
        return float(b - a)


def fit(rows, val_share=0.2, hidden=(), seed=0, **over):
    """rows from recovery.counterfactual. Returns (Outcome, log)."""
    import torch

    from .train import DEFAULTS, _fit, _net
    cfg = {**DEFAULTS, **over, "seed": seed}
    ids = sorted({r["scenario_id"] for r in rows})
    if len(ids) < 5:
        raise ValueError(f"{len(ids)} scenarios is too few to hold any out")
    if len({r["passed"] for r in rows}) < 2:
        raise ValueError("every continuation ended the same way, so there is nothing to learn from")
    held = set(np.random.default_rng(seed).permutation(ids)[:max(1, round(val_share * len(ids)))])
    train, val = [r for r in rows if r["scenario_id"] not in held], [r for r in rows if r["scenario_id"] in held]
    views = [StateView.from_dict(r["view"]) for r in train]
    names = domain_tools()
    feats = Featurizer(names, size=300).fit(views, [r["scenario_id"] for r in train])
    out = Outcome(feats, sorted({r["model"] for r in rows}), names, None)

    def tensors(rs):
        X = out.matrix([(StateView.from_dict(r["view"]), r["model"], r["tools"]) for r in rs])
        return torch.from_numpy(X), torch.tensor([float(r["passed"]) for r in rs])
    (X, y), (V, yv) = tensors(train), tensors(val)
    torch.manual_seed(seed)
    net = _net(torch, [X.shape[1], *hidden, 1], cfg["dropout"])
    bce = torch.nn.functional.binary_cross_entropy_with_logits
    out.layers, log = _fit(net, lambda n, i: bce(n(V)[:, 0], yv) if i is None else bce(n(X[i])[:, 0], y[i]),
                           len(train), cfg, torch)
    base = float(np.mean([r["passed"] for r in train]))
    p = out.success([(StateView.from_dict(r["view"]), r["model"], r["tools"]) for r in val])
    truth = np.array([r["passed"] for r in val], float)
    log.update(scenarios=len(ids), held_out=len(held), brier=float(((p - truth) ** 2).mean()),
               brier_of_always_guessing_the_mean=float(((base - truth) ** 2).mean()))
    return out, log


def by_arm(rows):
    """{arm: numbers}, with the interval over scenarios."""
    from .evaluate import cluster_ci
    groups = collections.defaultdict(list)
    for r in rows:
        groups[r["arm"]].append(r)
    return {a: {"runs": len(rs), "success": cluster_ci([r["passed"] for r in rs], [r["scenario_id"] for r in rs]),
                "side_effects": float(np.mean([r["side_effects"] > 0 for r in rs])),
                "calls": float(np.mean([r["calls"] for r in rs])),
                "prompt_tokens": float(np.mean([r["prompt_tokens"] for r in rs])),
                "wall": float(np.mean([r["wall"] for r in rs]))} for a, rs in groups.items()}


def candidate_sets(ranked, sizes=(3, 5, 8)):
    """A few meaningful subsets from a router's ranking, and the full registry."""
    sets = [tuple(ranked[:k]) for k in sizes if k < len(ranked)] + [tuple(domain_tools())]
    return [(s, schema_tokens(s)) for s in dict.fromkeys(sets)]
