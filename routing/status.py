"""Where the plan stands, from what is on disk rather than from memory.

A stage counts as measured only if a results file holds the runs that measure
it. Built code is not evidence.
"""
import glob
import json
import os

from . import data
from .evaluate import table

PRESPEC = os.path.join(data.HERE, "prespec.json")
RUN = "python3 -m bench run --provider ollama --model MODEL"


def experiments():
    """[(name, manifest, {condition: runs}, splits)] of every bench experiment."""
    from bench.runner import RESULTS, load
    out = []
    for path in sorted(glob.glob(os.path.join(RESULTS, "*", "results.jsonl"))):
        try:
            manifest, runs = load(os.path.dirname(path))
        except OSError:
            continue
        by = {}
        for r in runs:
            by[r["condition"]] = by.get(r["condition"], 0) + 1
        out.append((os.path.basename(os.path.dirname(path)), manifest, by, {r["split"] for r in runs}))
    return out


def _frozen():
    """The frozen-baseline file, if it is there."""
    path = os.path.join("tests", "baseline_frozen.json")
    return [path] if os.path.exists(os.path.join(os.path.dirname(data.HERE), path)) else []


def _audited():
    """A clean audit of the generator as it is now, not as it once was."""
    from scenarios.audit import AUDIT, source_hash
    if not os.path.exists(AUDIT):
        return []
    with open(AUDIT, encoding="utf-8") as f:
        a = json.load(f)
    return [f"{a['scenarios']} scenarios, 0 problems"] if not a["problems"] and a["source"] == source_hash() else []


def verdict(runs, spec, split="sc-test", reference="harness"):
    """The final comparison against what was written down before it: is the
    whole interval on completion inside the margin, and was the saving real?"""
    from bench.stats import clustered_diff
    per = {}
    for r in runs:
        if r["split"] == split:
            for key in ("passed", "prompt_tokens", "side_effects"):
                per.setdefault((r["condition"], key), {}).setdefault(r["task"], []).append(float(r[key] or 0))
    ref, new = per.get((reference, "passed")), per.get((spec["router"], "passed"))
    if not ref or not new:
        raise SystemExit(f"needs {split} runs of both {reference} and {spec['router']}")
    if {t: len(v) for t, v in ref.items()} != {t: len(v) for t, v in new.items()}:
        raise SystemExit("the two conditions did not run the same tasks and trials: finish the run first")
    mean = lambda c, k: sum(sum(v) / len(v) for v in per[c, k].values()) / len(per[c, k])
    diff, lo, hi = (100 * x for x in clustered_diff(ref, new))
    saved = 100 * (1 - mean(spec["router"], "prompt_tokens") / mean(reference, "prompt_tokens"))
    kept, cheaper = lo >= -spec["completion_margin_points"], saved >= spec["prompt_token_target_percent"]
    return {"tasks": len(ref), "completion_difference_points": [round(x, 1) for x in (diff, lo, hi)],
            "margin_points": spec["completion_margin_points"], "completion_held": kept,
            "prompt_tokens_saved_percent": round(saved, 1), "target_percent": spec["prompt_token_target_percent"],
            "saving_reached": cheaper,
            "side_effects_per_run": {c: round(mean(c, "side_effects"), 3) for c in (reference, spec["router"])},
            "claim_supported": kept and cheaper}


def stages(name):
    """Every stage: what it is, the evidence on disk, and the command that makes it."""
    done = experiments()

    def ran(*conditions, split=None, least=40, models=1):
        """Experiments with enough runs of every one of these conditions."""
        hits = [(n, m.get("model")) for n, m, by, splits in done
                if all(any(c == w or w.endswith("*") and c.startswith(w[:-1]) for c in by if by[c] >= least) for w in conditions)
                and (split is None or split in splits)]
        return [n for n, _ in hits] if len({m for _, m in hits}) >= models else []

    def there(*parts):
        p = data.path(name, *parts)
        return [os.path.relpath(p)] if glob.glob(p) else []

    sources = {}
    if there("manifest.json"):
        with open(data.path(name, "manifest.json"), encoding="utf-8") as f:
            sources = json.load(f)["stats"]["sc-train"]["sources"]
    return [
        ("0-1", "Baseline frozen, traces logged", _frozen(), "python3 -m unittest tests.test_baseline_frozen"),
        ("2", "Baseline failures measured", ran("raw", "harness", models=2),
         f"{RUN} --conditions raw,harness --trials 3 --name plan7-baseline-{{model}}"),
        ("3", "GATE: does the best possible selection help?", ran("harness", "inject-oracle", "inject-random", split="sc-val"),
         f"{RUN} --split sc-val --conditions oracle --name plan7-oracle-{{model}}"),
        ("4-5", "Scenarios and evaluator audited", _audited(), "python3 -m scenarios audit --per-family 40"),
        ("6a", "Programmatic dataset", there("manifest.json"), f"python3 -m routing data --name {name}"),
        ("6b", "Teacher demonstrations added", ["teacher"] if sources.get("teacher") else [],
         f"{RUN} --split sc-train --conditions harness --limit 340 --name plan7-teacher, then routing data --add-traces plan7-teacher"),
        ("7-8", "Routers trained and reported offline", there("models", "*", "router.json"), f"python3 -m routing train --name {name}"),
        ("9", "GATE: routers live against the full registry", ran("harness", "inject-linear*", "inject-pair*", split="sc-val"),
         f"{RUN} --split sc-val --conditions routers --name plan7-routers-{{model}}"),
        ("10", "Policies, calibration, fallback live", ran("harness", "inject-pair@cal", "inject-pair@cal+fallback", split="sc-val"),
         f"{RUN} --split sc-val --conditions policies,injection-options --name plan7-policies-{{model}}"),
        ("11", "Recovery data collected and trained on", ["recovery"] if sources.get("recovery") else [],
         "python3 -m routing recover --model SMALL --teacher BIG --condition inject-pair@cal"),
        ("12", "Larger registries live", ran("harness#50", "inject-pair*", split="sc-val"),
         f"{RUN} --split sc-val --conditions harness#50,inject-pair@k5#50,harness#200,inject-pair@k5#200 --num-ctx 16384 --name plan7-scale-{{model}}"),
        ("13", "Model escalation measured", [n for n, m, _, _ in done if m.get("escalate_to")],
         f"{RUN} --split sc-val --conditions harness --escalate-to BIG --name plan7-escalate"),
        ("14", "Joint choice of model and tools", there("counterfactual-*.jsonl"),
         "python3 -m routing counterfactual --model SMALL --arms harness,harness=BIG,inject-pair@cal"),
        ("final", "Margin written down, then sc-test once", [n for n in ran("harness", "inject-*", split="sc-test")] if os.path.exists(PRESPEC) else [],
         "python3 -m routing prespec ..., then bench run --split sc-test --heldout"),
    ]


def render(name):
    """The stage table, and what to run next."""
    rows, following = [], None
    for number, what, evidence, command in stages(name):
        rows.append([number, what, "yes" if evidence else "no", ", ".join(evidence[:3]) or "-"])
        if not evidence and following is None:
            following = f"Next, stage {number}: {what}\n  {command}"
    return table(["stage", "what", "evidence", "where"], rows) + "\n\n" + (following or "Every stage has evidence.")
