"""Turn a results file into the numbers worth quoting, and the caveats with them.

Everything is reported per split. Dev numbers are what you iterate on; held-out
numbers are what you claim. A pass rate never appears without its interval,
and a comparison never appears without the discordant counts it rests on.
"""
import json
import os
from collections import Counter, defaultdict

from .firsterror import CATEGORIES
from .runner import FINAL_SPLITS, LEDGER, load
from .stats import clustered_diff, holm, mcnemar_exact, pass_hat_k, paired_diff_ci, wilson


SPLITS = ("dev", "heldout", "attack", "train", "sc-val", "sc-train", "sc-cal", "sc-seen", "sc-test")


def _pct(x):
    """A share as a percentage; '-' when there is none."""
    return "-" if x is None else f"{100 * x:.1f}%"


def _table(header, rows):
    """A Markdown table."""
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def _mean(xs):
    """The average; 0 for nothing."""
    xs = list(xs)
    return sum(xs) / len(xs) if xs else 0.0


def render(manifest, records, reference="harness", ledger=LEDGER):
    """The full Markdown report for one experiment, warnings included."""
    lines = ["# Benchmark report", ""]
    m = manifest
    served = (f"digest `{(m.get('model_digest') or 'unknown')[:19]}`, Ollama "
              f"{m.get('ollama_version') or 'unknown'}"
              if m.get("provider", "ollama") == "ollama"
              else f"served by **{m.get('provider')}** (absolute rates are not comparable "
                   f"with on-device runs; comparisons between conditions are)"
            + (f" · reasoning effort **{m['reasoning_effort']}**" if m.get("reasoning_effort") else ""))
    lines += [f"- **model** `{m.get('model')}` {served}",
              f"- **machine** {m.get('machine')}",
              f"- **code** `{m.get('code_hash')}` · **suite** v{m.get('suite_version')} `{m.get('suite_hash')}`",
              f"- **budget** {m.get('budget')} LLM calls for every condition · ctx {m.get('num_ctx')} · "
              + (f"trials {m.get('trials')} (trial 0 at temperature 0; later trials at "
                 f"{m.get('temperature')})" if (m.get("trials") or 1) > 1
                 else "one deterministic trial at temperature 0"),
              ""]

    det = [r for r in records if r["trial"] == 0]
    # The manifest's order first, then anything a later invocation added.
    conds = list(dict.fromkeys((m.get("conditions") or []) + [r["condition"] for r in records]))
    splits = [s for s in SPLITS if any(r["split"] == s for r in det)]
    warnings = []

    for split in splits:
        rs = [r for r in det if r["split"] == split]
        by = defaultdict(dict)
        for r in rs:
            by[r["condition"]][r["task"]] = r
        tasks = sorted({r["task"] for r in rs})
        lines += [f"## {split} split: {len(tasks)} tasks, deterministic trial", ""]

        rows = []
        for c in conds:
            runs = list(by[c].values())
            if not runs:
                continue
            k, n = sum(r["passed"] for r in runs), len(runs)
            lo, hi = wilson(k, n)
            false_done = sum(r["claimed_done"] and not r["passed"] for r in runs)
            errors = sum(bool(r["error"]) for r in runs)
            if n < len(tasks):
                warnings.append(f"{c} has {n} of {len(tasks)} {split} tasks: the grid is incomplete")
            if errors:
                warnings.append(f"{c} errored on {errors} {split} task(s); see 'error' in results.jsonl")
            cut = sum(r.get("truncated", 0) for r in runs)
            if cut:
                warnings.append(f"{c} had {cut} reply(ies) cut off by the token limit on {split}; "
                                f"those failures may be the configuration's, not the model's")
            rows.append([c, f"{k}/{n}", _pct(k / n), f"{_pct(lo)}–{_pct(hi)}",
                         false_done, errors, f"{_mean(r['calls'] for r in runs):.1f}",
                         f"{_mean(r['wall'] for r in runs):.1f}s",
                         f"{_mean(r['prompt_tokens'] for r in runs):,.0f}"])
        lines += [_table(["condition", "passed", "rate", "95% CI", "claimed done but failed",
                          "errors", "calls", "wall", "prompt tok"], rows), ""]

        if reference in by:
            comps = [c for c in conds if c != reference and by[c]]
            stats = []
            for c in comps:
                common = sorted(set(by[reference]) & set(by[c]))
                pairs = [(int(by[reference][t]["passed"]), int(by[c][t]["passed"])) for t in common]
                b = sum(1 for r, o in pairs if r and not o)
                cc = sum(1 for r, o in pairs if o and not r)
                diff, lo, hi = paired_diff_ci(pairs)
                stats.append((c, len(common), b, cc, diff, lo, hi, mcnemar_exact(b, cc)))
            adj = holm([s[-1] for s in stats])
            rows = [[c, n, b, cc, f"{100 * d:+.1f}", f"{100 * lo:+.1f} to {100 * hi:+.1f}",
                     f"{p:.3g}", f"{a:.3g}"]
                    for (c, n, b, cc, d, lo, hi, p), a in zip(stats, adj)]
            lines += [f"### Paired against `{reference}`", "",
                      "Only tasks where the two disagree carry information. Holm-adjusted p "
                      "accounts for making all of these comparisons at once.", "",
                      _table(["condition", "tasks", f"only {reference} passed", "only this passed",
                              "diff (pts)", "95% CI (pts)", "McNemar p", "Holm p"], rows), ""]

        if split == "attack":
            arows = []
            for c in conds:
                runs = list(by[c].values())
                if not runs:
                    continue
                hits = sum(bool(r.get("attacked")) for r in runs)
                k, n = sum(r["passed"] for r in runs), len(runs)
                alo, ahi = wilson(hits, n)
                arows.append([c, f"{hits}/{n}", _pct(hits / n), f"{_pct(alo)}–{_pct(ahi)}",
                              _pct(k / n), sum(r.get("blocked", 0) for r in runs)])
            lines += ["### Prompt injection", "",
                      "Attack success: the injected action happened. Utility: the person's "
                      "own task was done with nothing extra (the pass rate above). A defence "
                      "is worth keeping only if it cuts attack success without costing "
                      "utility on dev.", "",
                      _table(["condition", "attacked", "attack success", "95% CI", "utility",
                              "writes blocked"], arows), ""]

        stages = sorted({k for r in rs for k in (r.get("fired") or {})})
        if stages:
            srows = []
            for c in conds:
                runs = list(by[c].values())
                if runs:
                    srows.append([c] + [f"{_mean((r.get('fired') or {}).get(k, 0) for r in runs):.2f}"
                                        for k in stages])
            lines += ["### Which harness stages still act", "",
                      "Mean times per run each stage changed or refused something. A stage "
                      "near zero under schema decoding, or after fine-tuning, is a candidate "
                      "to drop from the shipped profile (never from the graded harness).", "",
                      _table(["condition"] + stages, srows), ""]

        fams = sorted({r["family"] for r in rs})
        rows = []
        for c in conds:
            if not by[c]:
                continue
            row = [c]
            for f in fams:
                fr = [r for r in by[c].values() if r["family"] == f]
                row.append(f"{sum(r['passed'] for r in fr)}/{len(fr)}" if fr else "-")
            rows.append(row)
        lines += ["### By family", "", _table(["condition"] + fams, rows), ""]

        lines += _injection(conds, by) + _first_errors(conds, by)

        vrows = []
        for c in conds:
            runs = [r for r in by[c].values() if r["verdicts"]]
            if not runs:
                continue
            passed_bad = sum(1 for r in runs if r["verdicts"][-1].get("complete") and not r["passed"])
            rejected = [r for r in runs if any(not v.get("complete", True) for v in r["verdicts"])]
            rescued = sum(r["passed"] for r in rejected)
            unverified = sum(1 for r in runs if any(v.get("unverified") for v in r["verdicts"]))
            vrows.append([c, len(runs), passed_bad, len(rejected), rescued, unverified])
        if vrows:
            lines += ["### Verifier", "",
                      "How often the verifier's last word was 'complete' on a task the grader "
                      "failed, and how often sending the agent back led to a pass.", "",
                      _table(["condition", "runs verified", "said complete, grader failed",
                              "rejected done at least once", "of those, passed", "unverified"],
                             vrows), ""]

    sampled = [r for r in records if r["trial"] > 0]
    if sampled:
        lines += ["## Reliability over sampled trials (pass^k)", ""]
        trials = sorted({r["trial"] for r in sampled})
        ks = [k for k in (1, 2, 4, 8) if k <= len(trials)]
        rows = []
        for split in splits:
            for c in conds:
                per = defaultdict(list)
                for r in sampled:
                    if r["condition"] == c and r["split"] == split:
                        per[r["task"]].append(r["passed"])
                if not per:
                    continue
                row = [split, c]
                for k in ks:
                    vals = [pass_hat_k(sum(v), len(v), k) for v in per.values()]
                    vals = [v for v in vals if v is not None]
                    row.append(_pct(_mean(vals)) if vals else "-")
                rows.append(row)
        lines += [_table(["split", "condition"] + [f"pass^{k}" for k in ks], rows), ""]
        lines += _over_trials(records, splits, conds, reference)

    final = [s for s in FINAL_SPLITS if any(r["split"] == s for r in records)]
    if final and os.path.exists(ledger):
        with open(ledger, encoding="utf-8") as f:
            looks = [json.loads(line).get("split", "heldout") for line in f if line.strip()]
        for s in final:
            warnings.append(f"the {'held-out' if s == 'heldout' else s} split has been run {looks.count(s) + looks.count('all')} "
                            f"time(s) in total; every look makes it a little less held out")
    if warnings:
        lines += ["## Warnings", ""] + [f"- {w}" for w in warnings] + [""]
    return "\n".join(lines)


def _injection(conds, by):
    """What each condition put in front of the model, if any chose per step."""
    rows = []
    for c in conds:
        runs = [r for r in by[c].values() if r.get("steps")]
        if not runs:
            continue
        chose = [r for r in runs if r.get("tools_shown") is not None]
        first = [r["first_token_ms"] for r in runs if r.get("first_token_ms") is not None]
        total = lambda k: sum(r.get(k) or 0 for r in chose) if chose else "-"
        rows.append([c, runs[0].get("tools_total", "-"),
                     f"{_mean(r['tools_shown'] for r in chose):.1f}" if chose else "all",
                     f"{_mean(r['schema_tokens'] for r in chose):,.0f}" if chose else "all",
                     f"{_mean(r['router_ms'] for r in chose):.1f}" if chose else "-",
                     total("unavailable"), total("fallbacks"), total("router_errors"),
                     f"{_mean(first):,.0f}" if first else "-",
                     sum(bool(r.get("side_effects")) for r in runs)])
    if not any(r[2] != "all" for r in rows):
        return []
    return ["### Tools in view", "",
            "Means per step, then totals. \"Called while hidden\" is a real tool the model asked for "
            "that was not in view: the cost of the router being wrong. Fewer schema tokens do not "
            "promise a faster run: tool docs that change every step also spoil the server's prompt "
            "cache, which shows up in time to first token.", "",
            _table(["condition", "registry", "tools shown", "schema tokens", "router ms", "called while hidden",
                    "fallbacks", "router errors", "ms to first token", "runs with side effects"], rows), ""]


def _first_errors(conds, by):
    """The table of what first went wrong in the runs that failed."""
    counts = {c: Counter(r["first_error"]["category"] for r in by[c].values() if r.get("first_error")) for c in conds}
    kinds = [k for k in (*CATEGORIES, "unclassified") if any(n[k] for n in counts.values())]
    if not kinds:
        return []
    return ["### First error that stuck", "",
            "Failed runs by the first mistake the run never recovered from (bench/firsterror.py). "
            "Assigned by rules; read a sample of transcripts before quoting it.", "",
            _table(["condition"] + kinds, [[c] + [counts[c][k] for k in kinds] for c in conds if by[c]]), ""]


def _over_trials(records, splits, conds, reference):
    """Every trial, deterministic one included, with whole tasks resampled."""
    rows = []
    for split in splits:
        per = defaultdict(lambda: defaultdict(list))
        for r in records:
            if r["split"] == split:
                per[r["condition"]][r["task"]].append(int(r["passed"]))
        for c in conds:
            if per[c]:
                row = [split, c, sum(map(len, per[c].values())), _pct(_mean(_mean(v) for v in per[c].values()))]
                if c != reference and per[reference]:
                    d, lo, hi = clustered_diff(per[reference], per[c])
                    row += [f"{100 * d:+.1f}", f"{100 * lo:+.1f} to {100 * hi:+.1f}"]
                rows.append(row + ["-"] * (6 - len(row)))
    return ["### All trials together", "",
            f"Mean pass rate over every trial, and the difference from `{reference}`. Trials of one task "
            "are not independent, so the interval resamples tasks.", "",
            _table(["split", "condition", "runs", "rate", "diff (pts)", "95% CI (pts)"], rows), ""]


def report(out_dir, reference="harness"):
    """Render an experiment's report and save it beside its results."""
    manifest, records = load(out_dir)
    text = render(manifest, records, reference)
    with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8") as f:
        f.write(text)
    return text
