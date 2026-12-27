"""python3 -m routing <command>   (docs/plans/7; run from the repository root)

No language model needed:
  data      generate verified decision records for every split
  train     fit, calibrate and save the routers, then report on sc-val
  report    rewrite that report; --final adds the two test splits, and is logged
  crossval  every development family predicted by a router that never saw it
  curve     accuracy against number of training scenarios
  ablate    drop one feature block or one data source at a time
  scale     the same routers against registries of 14 to 200 tools
  sample    a stratified sample of records to check by hand
  status    which stages of the plan have evidence, and the next command
  prespec   write down the margin and targets, before the final test
  verdict   judge the final sc-test run against what was written down

These run a model (Ollama), and are where testing starts:
  paraphrase      reworded requests, for `data --paraphrases`
  recover         small-model failures, finished by a teacher
  counterfactual  one state, several tool sets or models
Baselines and live comparisons are ordinary benchmark runs: python3 -m bench run
"""
import argparse
import datetime
import json
import os
import sys

from harness.injection import Policy, domain_tools

from . import data, evaluate as ev, jobs, routers

SHOWN = [("k3", Policy("topk", 3)), ("k5", Policy("topk", 5)), ("p90", Policy("mass", 0.90)),
         ("p95", Policy("mass", 0.95)), ("p98", Policy("mass", 0.98)), ("p99", Policy("mass", 0.99)), ("t600", Policy("tokens", 600))]
LEDGER = os.path.join(data.HERE, "final_ledger.jsonl")


def _save(name, file, text):
    with open(data.path(name, file), "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print(text + f"\n\nWritten to {os.path.relpath(data.path(name, file))}")


def _data(a):
    extra = None
    if a.paraphrases:
        with open(data.path(a.name, "paraphrases.json"), encoding="utf-8") as f:
            extra = json.load(f)
    work = [(s, max(3, a.per_family // 3) if s == "sc-seen" else a.per_family, a.clean, a.perturbed, extra)
            for s in data.SPLITS]
    by = dict(zip(data.SPLITS, jobs.parallel(jobs.generate, work)))
    notes = []
    for folder in a.add_traces or []:
        recs, counts = data.from_traces(folder if os.path.isdir(folder) else _results(folder))
        notes.append({"teacher traces": folder, **counts})
        for r in recs:
            by[r["split"]].append(r)
    for file in a.add_recovery or []:
        with open(file, encoding="utf-8") as f:
            recs = [json.loads(line) for line in f]
        notes.append({"recovery": file, "decisions": len(recs)})
        for r in recs:
            if r["split"] not in ("sc-train", "sc-val"):
                raise SystemExit(f"{file} holds {r['split']} records; those may not be trained on")
            by[r["split"]].append(r)
    raw = {s: len(r) for s, r in by.items()}
    info = data.write(a.name, {s: data.dedupe(r) for s, r in by.items()}, notes)
    print(ev.table(["split", "families", "scenarios", "decisions", "before dedup", "with alternatives"],
                   [[s, t["families"], t["scenarios"], t["decisions"], raw[s], t["with_alternatives"]]
                    for s, t in info["stats"].items()]))


def _results(name):
    from bench.runner import RESULTS
    return os.path.join(RESULTS, name)


def _models(name):
    root = data.path(name, "models")
    if not os.path.isdir(root):
        raise SystemExit(f"nothing trained in {name!r}; run: python3 -m routing train --name {name}")
    return {n: routers.load(os.path.join(root, n)) for n in sorted(os.listdir(root))}


def _train(a):
    # Slowest first, so the pool stays full.
    names = ["pair", "linear", "linear-multi", "mlp", "markov", "frequent"]
    work = [(n, a.name, a.coverage, a.embed_model) for n in names]
    print("\n".join(jobs.parallel(jobs.fit_one, work)))
    if a.embed_model:                    # one at a time: they share the embedding cache file
        for n in ("embed-linear", "embed-mlp"):
            print(jobs.fit_one((n, a.name, a.coverage, a.embed_model)))
    print()
    _report(a)


def _ranking_rows(models, recs, tables):
    rows = []
    for n, r in models.items():
        m = ev.ranking(r, recs, scored=tables[n])
        rows.append([n, ev.ci(m["next_tool_accuracy"]), ev.ci(m["acceptable_first"]), ev.pct(m["recall@3"][0]),
                     ev.pct(m["recall@5"][0]), f"{m['reciprocal_rank'][0]:.3f}", ev.pct(m["macro_accuracy"]),
                     *([f"{m[k]:.3f}" for k in ("nll", "brier", "ece")] if "nll" in m else ["-"] * 3)])
    return rows


def _report(a):
    models = {"keyword": routers.Keyword(), "bm25": routers.BM25(), **_models(a.name)}
    final = getattr(a, "final", False)
    if final:
        with open(LEDGER, "a", encoding="utf-8") as f:
            f.write(json.dumps({"when": datetime.datetime.now().isoformat(timespec="seconds"), "run": a.name,
                                "routers": {n: routers.fingerprint(data.path(a.name, "models", n))
                                            for n in models if n not in ("keyword", "bm25")}}) + "\n")
    out = [f"# Router report: {a.name}", "",
           "Offline only: whether the tools a verified run needed would have been in view. It does "
           "not show that any model does better for it. Intervals resample whole scenarios."]
    for split, what in [("sc-val", "development families, also used for early stopping")] + (
            [("sc-seen", "FINAL: new scenarios of the training families"),
             ("sc-test", "FINAL: families nothing was fitted to")] if final else []):
        recs = data.read(a.name, split)
        tables = {n: ev.score_table(r, recs) for n, r in models.items()}
        out += ["", f"## {split}: {what}", "",
                f"{len(recs)} decisions from {len({r['scenario_id'] for r in recs})} scenarios in "
                f"{len({r['family'] for r in recs})} families.", "",
                ev.table(["router", "next tool", "acceptable tool first", "recall@3", "recall@5", "MRR", "macro",
                          "NLL", "Brier", "ECE"], _ranking_rows(models, recs, tables)), "",
                "What each policy would have shown. \"No omission\" is the share of whole runs in which "
                "every step had an acceptable tool in view.", ""]
        rows = []
        for n, r in models.items():
            cal = routers.calibrated(r)
            for label, p in SHOWN + ([("cal", cal)] if cal else []):
                if p.kind == "mass" and not r.probabilistic:
                    continue
                m = ev.injection(r, recs, p, scored=tables[n])
                rows.append([n, label + (f" ({p.value:.3f})" if label == "cal" else ""), ev.ci(m["covers_acceptable"]),
                             ev.pct(m["episodes_without_omission"]), f"{m['tools_shown']:.1f}", f"{m['schema_tokens']:.0f}"])
        out += [ev.table(["router", "policy", "acceptable tool in view", "runs with no omission", "tools shown",
                          "schema tokens"], rows), "", f"The full registry is {len(domain_tools())} tools, "
                f"{m['full_registry_tokens']} schema tokens."]
    _save(a.name, "report-final.md" if final else "report.md", "\n".join(out))


def _crossval(a):
    import random
    import statistics

    from scenarios.core import FAMILIES
    seen = {s: sorted({r["family"] for r in data.read(a.name, s)}) for s in ("sc-train", "sc-val", "sc-cal")}
    # Families written to teach always train: measuring on them would flatter.
    fams = [f for f in sorted(seen["sc-train"] + seen["sc-val"]) if not FAMILIES[f].train_only]
    random.Random(0).shuffle(fams)
    folds = [fams[i::7] for i in range(7)]
    kinds = ("pair", "linear", "mlp", "markov")
    work = [(a.name, k, held, folds[(i + 1) % 7], a.coverage) for k in kinds for i, held in enumerate([*folds, seen["sc-cal"]])]
    got = {(family, kind): row for part in jobs.parallel(jobs.fold_one, work) for family, kind, row in part}

    def rows(group):
        out = []
        for k in kinds:
            m = {key: statistics.mean(got[f, k][key] for f in group) for key in got[group[0], k]}
            for label, name in (("k5", "top 5"), ("cal", "calibrated")):
                out.append([k, name, ev.pct(m[f"{label} step"]), ev.pct(m[f"{label} run"]), f"{m[f'{label} tools']:.1f}",
                            f"{m[f'{label} tokens']:.0f}", ev.pct(min(got[f, k][f"{label} run"] for f in group))])
        return out
    head = ["router", "policy", "acceptable tool in view", "runs with no omission", "tools shown", "schema tokens", "worst family, runs"]
    everything = sorted(fams + seen["sc-cal"])
    _save(a.name, "crossval.md", f"# Unseen families, cross-validated: {a.name}\n\nEvery family counts equally, and is predicted "
          f"by a router that never saw it. \"Calibrated\" shows enough tools to cover {ev.pct(a.coverage)} of decisions on families "
          f"left out of training. The test families are not touched.\n\n## {len(fams)} development families\n\nThe features and the "
          "training-only families were chosen with these in view, so read them as the optimistic end.\n\n" + ev.table(head, rows(fams))
          + f"\n\n## {len(seen['sc-cal'])} calibration families\n\nNever fitted to here, and their misses were not read.\n\n"
          + ev.table(head, rows(seen["sc-cal"])) + "\n\n## Runs with no omission, calibrated, by family\n\n"
          + ev.table(["family", *kinds], [[f] + [ev.pct(got[f, k]["cal run"]) for k in kinds] for f in everything]))


def _curve(a):
    ids = sorted({r["scenario_id"] for r in data.read(a.name, "sc-train")}, key=lambda s: (int(s.rsplit("-", 1)[1]), s))
    sizes = sorted({max(17, round(share * len(ids))) for share in (0.05, 0.1, 0.2, 0.4, 0.7, 1.0)})
    # ids are seed-major, so any prefix takes every family alike.
    done = jobs.parallel(jobs.curve_point, [(a.name, set(ids[:n]), h) for n in sizes for h in ((), (128, 64))])
    rows = [[n, x[0], *x[1:], *y[1:]] for n, x, y in zip(sizes, done[::2], done[1::2])]
    _save(a.name, "curve.md", f"# Learning curve: {a.name}\n\nOn sc-val.\n\n" + ev.table(
        ["scenarios", "decisions", "linear: acceptable first", "linear recall@5", "mlp: acceptable first", "mlp recall@5"], rows))


def _ablate(a):
    from .features import BLOCKS
    sources = sorted({r["source"] for r in data.read(a.name, "sc-train")})
    work = [("everything", BLOCKS, None)] + [(f"no {b}", tuple(x for x in BLOCKS if x != b), None) for b in BLOCKS]
    work += [(f"only {b}", (b,), None) for b in BLOCKS]
    work += [(f"without {s} data", BLOCKS, s) for s in sources if len(sources) > 1]
    rows = jobs.parallel(jobs.ablate_one, [(a.name, label, a.router, blocks, drop) for label, blocks, drop in work])
    _save(a.name, "ablation.md", f"# Ablation: {a.router}, {a.name}\n\nOn sc-val. \"After trouble\" is the decisions "
          "following an error, a refusal or a stall.\n\n" + ev.table(
              ["features", "training decisions", "acceptable tool first", "recall@5", "after trouble"], rows))


def _scale(a):
    from bench import conditions

    from . import distractors
    recs, models = data.read(a.name, "sc-val"), _models(a.name)
    models = {"keyword": routers.Keyword(), "bm25": routers.BM25(), **{n: models[n] for n in ("linear", "mlp", "pair") if n in models}}
    rows = []
    for size in distractors.SIZES:
        with conditions.applied(conditions.get("harness"), "", 20):
            distractors.install(size)
            names = domain_tools()
            for n, r in models.items():
                t = ev.score_table(r, recs, names)
                m, p = ev.ranking(r, recs, scored=t), ev.injection(r, recs, Policy("topk", 5), scored=t)
                cal = routers.calibrated(r)
                c = ev.injection(r, recs, cal, scored=t) if cal else None
                rows.append([size, n, ev.ci(m["acceptable_first"]), ev.ci(p["covers_acceptable"]), f"{p['schema_tokens']:.0f}",
                             *([ev.ci(c["covers_acceptable"]), f"{c['tools_shown']:.1f}", f"{c['schema_tokens']:.0f}"] if c else ["-"] * 3),
                             f"{p['full_registry_tokens']:,}"])
    _save(a.name, "scale.md", f"# Registry size: {a.name}\n\nThe same sc-val decisions with distractor tools added. "
          "linear and mlp have no output for a tool they were not trained on, so distractors cannot confuse them - and "
          "they could never pick a genuinely new tool either. pair, bm25 and keyword read the tool's text, so theirs is "
          "the fair test. pair saw the first 36 distractors in training; the rest are new to it.\n\n" + ev.table(
              ["tools", "router", "acceptable tool first", "in view at top 5", "tokens", "in view, calibrated", "tools", "tokens", "tokens, full registry"], rows))


def _sample(a):
    text = data.audit_sample(data.read(a.name, "sc-train"), a.per_cell)
    with open(data.path(a.name, "audit-sample.md"), "w", encoding="utf-8") as f:
        f.write(text)
    print(f"{text.count('- [ ]')} records to check in {os.path.relpath(data.path(a.name, 'audit-sample.md'))}")


# ------------------------------------------------------------ with a model ---

def _client(model, num_ctx=8192):
    from harness.llm import LLM
    return lambda temperature=0.0, seed=42: LLM(model, num_ctx=num_ctx, temperature=temperature, seed=seed)


def _tasks(a):
    from scenarios.splits import suite
    return suite(a.split)[a.skip:a.skip + a.limit]


def _paraphrase(a):
    from scenarios.paraphrase import paraphrase
    client, out = _client(a.model)(0.8, 7), {}
    for t in _tasks(a):
        out[t.id] = paraphrase(client, t, 2)
        print(f"{t.id}: {len(out[t.id])}")
    os.makedirs(data.path(a.name), exist_ok=True)
    with open(data.path(a.name, "paraphrases.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)


def _recover(a):
    from .recovery import collect
    small, teacher = _client(a.model), _client(a.teacher)
    recs, counts = collect(_tasks(a), (a.model, lambda t: small()), (a.teacher, lambda t: teacher()), a.condition)
    os.makedirs(data.path(a.name), exist_ok=True)
    file = data.path(a.name, f"recovery-{a.model.replace(':', '-').replace('/', '-')}-{a.split}-{a.skip}.jsonl")
    with open(file, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in recs)
    print(json.dumps(counts, indent=1) + f"\n{file}\nAdd it with: python3 -m routing data --add-recovery {file}")


def _counterfactual(a):
    import tempfile

    from . import outcome
    from .recovery import DEVELOPMENT, capture, counterfactual, hard_states
    if a.split not in DEVELOPMENT:
        raise SystemExit("counterfactual data is training data: use sc-train or sc-val")
    client, arms, rows = _client(a.model), {}, []
    for arm in a.arms.split(","):        # CONDITION or CONDITION=MODEL
        condition, _, model = arm.partition("=")
        arms[arm] = (condition, model or a.model, _client(model or a.model))
    file = data.path(a.name, f"counterfactual-{a.split}-{a.skip}.jsonl")
    os.makedirs(data.path(a.name), exist_ok=True)
    with open(file, "w", encoding="utf-8") as f:
        for t in _tasks(a):
            with tempfile.TemporaryDirectory() as root:
                rec, transcript, shots = capture(t, a.condition, a.model, 20, client(), root)
                for row in counterfactual(hard_states(rec, transcript, shots, 2), arms, a.repeats):
                    rows.append(row)
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                    f.flush()
    if rows:
        print(ev.table(["arm", "runs", "success", "side effects", "calls", "prompt tokens", "seconds"],
                       [[k, v["runs"], ev.ci(v["success"]), ev.pct(v["side_effects"]), f"{v['calls']:.1f}",
                         f"{v['prompt_tokens']:.0f}", f"{v['wall']:.1f}"] for k, v in outcome.by_arm(rows).items()]))
    print(file)


def _prespec(a):
    from .status import PRESPEC
    if os.path.exists(PRESPEC):
        raise SystemExit(f"{PRESPEC} already exists. Changing it after seeing results defeats its purpose; "
                         f"delete it yourself if you are sure.")
    with open(PRESPEC, "w", encoding="utf-8") as f:
        json.dump({"written": datetime.datetime.now().isoformat(timespec="seconds"), "router": a.router,
                   "completion_margin_points": a.margin, "prompt_token_target_percent": a.tokens,
                   "claim": f"{a.router} completes no more than {a.margin} points fewer tasks than harness on sc-test, "
                            f"and uses at least {a.tokens}% fewer prompt tokens"}, f, indent=1)
    print(open(PRESPEC, encoding="utf-8").read())


def _verdict(a):
    from bench.runner import RESULTS, load

    from .status import PRESPEC, verdict
    if not os.path.exists(PRESPEC):
        raise SystemExit("nothing was written down beforehand; see: python3 -m routing prespec --help")
    with open(PRESPEC, encoding="utf-8") as f:
        spec = json.load(f)
    manifest, runs = load(os.path.join(RESULTS, a.experiment))
    if manifest["started"] < spec["written"]:
        raise SystemExit(f"{a.experiment} started before the margin was written down, so it cannot be judged by it")
    print(json.dumps({"claim": spec["claim"], **verdict(runs, spec)}, indent=1))


def _status(a):
    from .status import render
    print(render(a.name))


def main(argv=None):
    p = argparse.ArgumentParser(prog="python3 -m routing", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True, metavar="command")

    def command(name, fn):
        c = sub.add_parser(name, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
        c.add_argument("--name", default="pilot", help="folder under routing/work/")
        c.set_defaults(fn=fn)
        return c

    def live(c, split):
        c.add_argument("--model", required=True, help="Ollama tag")
        c.add_argument("--split", default=split, choices=["sc-train", "sc-val"])
        c.add_argument("--limit", type=int, default=17)
        c.add_argument("--skip", type=int, default=0)

    c = command("data", _data)
    c.add_argument("--per-family", type=int, default=30, help="scenarios per family")
    c.add_argument("--clean", type=int, default=2, help="reference runs per scenario")
    c.add_argument("--perturbed", type=int, default=1, help="runs with mistakes in them per scenario")
    c.add_argument("--paraphrases", action="store_true", help="use this run's paraphrases.json")
    c.add_argument("--add-traces", nargs="*", metavar="EXPERIMENT", help="bench results with a teacher's sc-train runs")
    c.add_argument("--add-recovery", nargs="*", metavar="FILE")
    c = command("train", _train)
    c.add_argument("--coverage", type=float, default=0.98, help="what the calibrated threshold aims for")
    c.add_argument("--embed-model", help="also train on embeddings from this local model, e.g. all-minilm")
    command("report", _report).add_argument("--final", action="store_true", help="include the test splits; logged")
    command("crossval", _crossval).add_argument("--coverage", type=float, default=0.98)
    command("curve", _curve)
    command("ablate", _ablate).add_argument("--router", default="linear", choices=["linear", "mlp"])
    command("scale", _scale)
    command("sample", _sample).add_argument("--per-cell", type=int, default=2)
    command("status", _status)
    c = command("prespec", _prespec)
    c.add_argument("--router", required=True, help="the one condition the final test is about")
    c.add_argument("--margin", type=float, required=True, help="completion loss that would still be acceptable, points")
    c.add_argument("--tokens", type=float, required=True, help="prompt-token saving it must reach, percent")
    command("verdict", _verdict).add_argument("experiment", help="the sc-test experiment under bench/results/")
    live(command("paraphrase", _paraphrase), "sc-train")
    c = command("recover", _recover)
    live(c, "sc-train")
    c.add_argument("--teacher", required=True)
    c.add_argument("--condition", default="harness", help="what the small model runs under, e.g. inject-pair@cal")
    c = command("counterfactual", _counterfactual)
    live(c, "sc-train")
    c.add_argument("--condition", default="harness")
    c.add_argument("--arms", default="harness,inject-pair@k3,inject-pair@cal,inject-random",
                   help="comma list of CONDITION or CONDITION=MODEL")
    c.add_argument("--repeats", type=int, default=3)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main() or 0)
