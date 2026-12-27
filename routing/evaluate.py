"""Offline measurement of a router, and its calibration. No language model.

What this can and cannot say: it measures whether the tools a verified run
needed would have been in view. It cannot say whether a model does better for
it. A router that wins here and loses live is a worse router.

Decisions within a scenario are not independent, so every interval resamples
whole scenarios.
"""
import collections

import numpy as np

from harness.injection import Policy, domain_tools, schema_tokens
from harness.tools import TOOLS

from .routers import softmax
from .train import views_of

KS = (1, 3, 5)


def score_table(router, records, names=None):
    """(names, matrix): one row per record. -inf marks a tool the router has no
    opinion on, which ranks below everything it does."""
    names = list(names or domain_tools())
    S = np.full((len(records), len(names)), -np.inf)
    at = {n: i for i, n in enumerate(names)}
    for r, scores in enumerate(router.many(views_of(records), names)):
        for n, s in scores.items():
            S[r, at[n]] = s
    return names, S


def _labels(records, names):
    """Per record: the column of the tool chosen, and of every tool that would also do."""
    at = {n: i for i, n in enumerate(names)}
    target = np.array([at[r["target_tool"]] for r in records])
    ok = np.zeros((len(records), len(names)), bool)
    for i, r in enumerate(records):
        for t in [r["target_tool"], *r["verified_alternatives"]]:
            if t in at:
                ok[i, at[t]] = True
    return target, ok


def select(S, names, policy):
    """Boolean matrix of what the policy would show."""
    out = np.zeros(S.shape, bool)
    order = np.argsort(-S, axis=1, kind="stable")
    for i, idx in enumerate(order):
        ranked = [(names[j], float(S[i, j])) for j in idx if np.isfinite(S[i, j])]
        for n in policy.choose(ranked):
            out[i, names.index(n)] = True
    return out


def cluster_ci(values, groups, reps=1000, seed=0):
    """Mean and 95% interval, resampling scenarios."""
    values = np.asarray(values, float)
    ids, inv = np.unique(np.asarray(groups), return_inverse=True)
    total, count = np.bincount(inv, values), np.bincount(inv).astype(float)
    pick = np.random.default_rng(seed).integers(0, len(ids), (reps, len(ids)))
    boots = total[pick].sum(1) / count[pick].sum(1)
    return float(values.mean()), float(np.quantile(boots, 0.025)), float(np.quantile(boots, 0.975))


def ranking(router, records, names=None, scored=None):
    """How well a router ranks the right tool, with intervals over scenarios."""
    names, S = scored or score_table(router, records, names)
    target, ok = _labels(records, names)
    groups = [r["scenario_id"] for r in records]
    order = np.argsort(-S, axis=1, kind="stable")
    rank = np.argmax(order == target[:, None], axis=1)
    out = {"decisions": len(records), "scenarios": len(set(groups)),
           "next_tool_accuracy": cluster_ci(rank == 0, groups),
           "acceptable_first": cluster_ci(ok[np.arange(len(ok)), order[:, 0]], groups),
           "reciprocal_rank": cluster_ci(1 / (rank + 1), groups)}
    for k in KS[1:]:
        out[f"recall@{k}"] = cluster_ci(rank < k, groups)
    per = collections.defaultdict(list)
    for t, r in zip(target, rank):
        per[names[t]].append(r == 0)
    out["per_tool_accuracy"] = {t: [round(float(np.mean(v)), 3), len(v)] for t, v in sorted(per.items())}
    out["macro_accuracy"] = float(np.mean([np.mean(v) for v in per.values()]))
    if router.probabilistic:
        out.update(calibration(S, target, names))
    return out


def calibration(S, target, names, bins=10):
    """Whether a router's probabilities mean what they say."""
    P = np.where(np.isfinite(S), S, 0)
    P = P / P.sum(1, keepdims=True)
    n = np.arange(len(P))
    conf, hit = P.max(1), P.argmax(1) == target
    Y = np.zeros_like(P)
    Y[n, target] = 1
    ece = 0.0
    which = np.minimum((conf * bins).astype(int), bins - 1)
    for b in range(bins):
        m = which == b
        if m.any():
            ece += m.mean() * abs(conf[m].mean() - hit[m].mean())
    return {"nll": float(-np.log(np.maximum(P[n, target], 1e-12)).mean()),
            "brier": float(((P - Y) ** 2).sum(1).mean()), "ece": float(ece)}


def injection(router, records, policy, names=None, scored=None):
    """What a policy on this router would have shown the model. scored: a
    score_table() to reuse, when several policies share a router."""
    names, S = scored or score_table(router, records, names)
    target, ok = _labels(records, names)
    shown = select(S, names, policy)
    groups = [r["scenario_id"] for r in records]
    covered = (shown & ok).any(1)
    cost = np.array([schema_tokens([n]) for n in names])
    episodes = collections.defaultdict(list)
    for r, c in zip(records, covered):
        episodes[r["episode_id"]].append(c)
    return {"covers_target": cluster_ci(shown[np.arange(len(shown)), target], groups),
            "covers_acceptable": cluster_ci(covered, groups),
            # Measured, not 0.95 ** steps: omissions cluster in hard episodes.
            "episodes_without_omission": float(np.mean([all(v) for v in episodes.values()])),
            "tools_shown": float(shown.sum(1).mean()), "schema_tokens": float((shown * cost).sum(1).mean()),
            "full_registry_tokens": int(cost.sum())}


def stability(router, records, policy, keep=0):
    """How often the tool list changes from one step to the next, which is how
    often a server must re-read the conversation. records must be whole runs in
    order (data.programmatic, not the deduplicated files)."""
    from harness.injection import Injector
    runs = collections.defaultdict(list)
    for r in records:
        runs[r["episode_id"]].append(r)
    changed, shown, tokens, covered = [], [], [], []
    for rs in runs.values():
        inj, last = Injector(router, policy, keep=keep), None
        inj.begin()
        for r, v in zip(rs, views_of(rs)):
            d = inj.step(v)
            if last is not None:
                changed.append(d.names != last)
            last = d.names
            shown.append(len(domain_tools(d.names)))
            tokens.append(d.schema_tokens)
            covered.append(bool({r["target_tool"], *r["verified_alternatives"]} & set(d.names)))
    return {"list_changed": float(np.mean(changed)), "tools_shown": float(np.mean(shown)),
            "schema_tokens": float(np.mean(tokens)), "covered": float(np.mean(covered))}


# ------------------------------------------------------------- calibration ---

def _golden(loss, a=-2.0, b=3.0):
    """exp(x) for the x in [a, b] with the least loss."""
    g = (5 ** 0.5 - 1) / 2
    while b - a > 0.01:
        c, d = b - g * (b - a), a + g * (b - a)
        a, b = (a, d) if loss(c) < loss(d) else (c, b)
    return float(np.exp((a + b) / 2))


def _equal(records, by):
    """Weights that let every scenario, or every family, count the same."""
    n = collections.Counter(r[by] for r in records)
    return np.array([1 / n[r[by]] for r in records])


def fit_temperature(router, records):
    """One number, by golden-section search on the calibration families' loss."""
    if not hasattr(router, "temperature") or not router.probabilistic:
        return 1.0
    names = domain_tools()
    target, _ = _labels(records, names)

    def nll(log_t):
        router.temperature = float(np.exp(log_t))
        _, S = score_table(router, records, names)
        return -np.log(np.maximum(S[np.arange(len(S)), target], 1e-12)).mean()
    router.temperature = _golden(nll)
    return router.temperature


def fit_threshold(router, records, target_coverage=0.95):
    """The probability mass that would have covered an acceptable tool in
    `target_coverage` of calibration decisions, weighting every scenario
    equally. An empirical quantile, not a conformal guarantee: decisions within
    a run are correlated, and these families are not the test families."""
    if not router.probabilistic:
        return None
    names, S = score_table(router, records)
    P = np.where(np.isfinite(S), S, 0)
    return _threshold(P / P.sum(1, keepdims=True), records, names, _equal(records, "scenario_id"), target_coverage)


def _threshold(P, records, names, w, target_coverage):
    """The smallest probability mass that keeps a useful tool in view often enough."""
    _, ok = _labels(records, names)
    order = np.argsort(-P, axis=1, kind="stable")
    sorted_p = np.take_along_axis(P, order, 1)
    first = np.argmax(np.take_along_axis(ok, order, 1), axis=1)
    need = np.cumsum(sorted_p, 1)[np.arange(len(P)), first]
    idx = np.argsort(need)
    at = np.searchsorted(np.cumsum(w[idx]) / w.sum(), target_coverage)
    return float(min(0.999, need[idx][min(at, len(need) - 1)]))


def calibrate_left_out(router, left_out, target_coverage=0.95):
    """The mass policy for a router, from predictions on families the predicting
    model never saw (train.fit_pair), every family counting equally. Sets the
    router's temperature.

    The floor allows a tenth of the misses the target does, so at the size the
    router was trained on it changes next to nothing. It earns its place when
    the registry is larger."""
    records, S = left_out
    names, w = domain_tools(), _equal(left_out[0], "family")
    target, ok = _labels(records, names)
    at = np.arange(len(S)), target
    router.temperature = _golden(lambda x: -(w * np.log(np.maximum(softmax(S / np.exp(x))[at], 1e-12))).sum())
    P = softmax(S / router.temperature)
    need = np.where(ok, P, 0).max(1) / P.max(1)
    idx = np.argsort(-need)
    i = np.searchsorted(np.cumsum(w[idx]) / w.sum(), 1 - (1 - target_coverage) / 10)
    return Policy("mass", _threshold(P, records, names, w, target_coverage), floor=float(need[idx][min(i, len(need) - 1)]))


# ------------------------------------------------------------------ tables ---

def pct(x):
    """A share as a percentage."""
    return f"{100 * x:.1f}%"


def ci(t):
    """'estimate (low–high)' as percentages."""
    return f"{pct(t[0])} ({pct(t[1])}–{pct(t[2])})"


def table(header, rows):
    """A Markdown table."""
    return "\n".join(["| " + " | ".join(map(str, r)) + " |" for r in [header, ["---"] * len(header), *rows]])
