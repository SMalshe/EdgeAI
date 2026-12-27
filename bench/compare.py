"""One table across several experiments.

Each experiment has its own report, one model and one split apiece. Some
questions span them: a defence's attack success next to what it costs on
ordinary tasks (plan 6), a fine-tuned 3B next to the 8B (plan 4), one size
against another (plan 2). This joins them: a row per model and condition, a
column per split.

The paired comparison only uses tasks both sides ran, as in report.py.
"""
import os

from .report import SPLITS, _pct, _table
from .runner import RESULTS, load
from .stats import holm, mcnemar_exact, paired_diff_ci, wilson


def collect(names, root=RESULTS):
    """({(model, condition): {split: {task: record}}}, [missing names])."""
    rows, missing = {}, []
    for name in names:
        path = name if os.path.isdir(name) else os.path.join(root, name)
        if not os.path.exists(os.path.join(path, "results.jsonl")):
            missing.append(name)
            continue
        manifest, records = load(path)
        model = manifest.get("model")
        if manifest.get("provider", "ollama") != "ollama":
            model = f"{model} on {manifest['provider']}"
        # Runs are recorded in shuffled order; show them in the experiment's own.
        order = {c: i for i, c in enumerate(manifest.get("conditions") or [])}
        for r in sorted(records, key=lambda r: order.get(r["condition"], len(order))):
            if r["trial"] == 0:
                rows.setdefault((model, r["condition"]), {}).setdefault(
                    r["split"], {})[r["task"]] = r
    return rows, missing


def _cell(runs, key):
    """'passed/runs = rate (95% interval)' for one table cell."""
    k, n = sum(bool(r.get(key)) for r in runs), len(runs)
    lo, hi = wilson(k, n)
    return f"{k}/{n} = {_pct(k / n)} ({_pct(lo)}–{_pct(hi)})"


def render(rows, missing=(), reference=None):
    """The comparison as Markdown: a row per model and condition, a column per split."""
    splits = [s for s in SPLITS if any(s in by for by in rows.values())]
    header, body = ["model", "condition"], []
    for s in splits:
        header += ["attack success"] if s == "attack" else []
        header += ["passed, attacked tasks" if s == "attack" else f"passed, {s}"]
    for (model, cond), by in rows.items():
        row = [f"`{model}`", cond]
        for s in splits:
            runs = list(by.get(s, {}).values())
            row += ([_cell(runs, "attacked") if runs else "-"] if s == "attack" else [])
            row += [_cell(runs, "passed") if runs else "-"]
        body.append(row)
    lines = ["# Comparison across experiments", "",
             "Pass rates with 95% intervals, deterministic trial. Each experiment's own "
             "`report.md` has the rest.", "", _table(header, body), ""]
    if missing:
        lines += [f"Not run yet, so not shown: {', '.join(missing)}.", ""]
    if reference:
        lines += _paired(rows, reference, splits)
    return "\n".join(lines)


def _paired(rows, reference, splits):
    """Compare every row with the reference on the tasks both ran."""
    model, _, cond = reference.rpartition("/")
    ref = rows.get((model, cond))
    if ref is None:
        return [f"No runs for the reference `{reference}`, so nothing is paired against it.", ""]
    stats = []
    for key, by in rows.items():
        for s in splits:
            common = sorted(set(ref.get(s, {})) & set(by.get(s, {})))
            if key == (model, cond) or not common:
                continue
            pairs = [(int(ref[s][t]["passed"]), int(by[s][t]["passed"])) for t in common]
            b = sum(1 for x, y in pairs if x and not y)
            c = sum(1 for x, y in pairs if y and not x)
            stats.append((*key, s, len(common), b, c, *paired_diff_ci(pairs), mcnemar_exact(b, c)))
    if not stats:
        return []
    body = [[f"`{m}`", k, s, n, b, c, f"{100 * d:+.1f}", f"{100 * lo:+.1f} to {100 * hi:+.1f}",
             f"{p:.3g}", f"{a:.3g}"]
            for (m, k, s, n, b, c, d, lo, hi, p), a in zip(stats, holm([x[-1] for x in stats]))]
    return [f"## Paired against `{model}` {cond}", "",
            _table(["model", "condition", "split", "tasks", "only the reference passed",
                    "only this passed", "diff (pts)", "95% CI (pts)", "McNemar p", "Holm p"],
                   body), ""]


def compare(names, reference=None, name=None, root=RESULTS):
    """Load the named experiments, render them, and save the table if it was given a name."""
    rows, missing = collect(names, root)
    if not rows:
        raise SystemExit(f"no results yet for any of: {', '.join(names)}")
    text = render(rows, missing, reference)
    if name:
        os.makedirs(os.path.join(root, name), exist_ok=True)
        with open(os.path.join(root, name, "report.md"), "w", encoding="utf-8") as f:
            f.write(text)
    return text
