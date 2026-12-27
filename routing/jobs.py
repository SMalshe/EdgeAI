"""The independent pieces of work behind the routing commands, each run in its own
process. They live here rather than in __main__ because a worker process has to
be able to import them. Each reads its data from disk and seeds itself, so the
results do not depend on how many run at once.
"""
import os

from harness.injection import domain_tools

from . import data, evaluate as ev, routers


def parallel(fn, jobs):
    """Independent jobs in separate processes, a few cores left free. Results
    in order, and the same whatever the number of workers: every job seeds
    itself."""
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context
    workers = max(1, min(4, (os.cpu_count() or 2) - 2, len(jobs)))
    if workers == 1:
        return [fn(j) for j in jobs]
    with ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool:
        return list(pool.map(fn, jobs))


def one_thread():
    """Limit torch's threads, so parallel jobs do not fight over the processor."""
    import torch
    torch.set_num_threads(2)


def generate(job):
    """Make one split's records."""
    split, n, clean, perturbed, extra = job
    return data.programmatic(split, n, clean, perturbed, paraphrases=extra)


def _pair(records):
    """The pair scorer, trained beside tools that are never right."""
    from . import distractors, train
    from bench import conditions
    names = domain_tools()
    with conditions.applied(conditions.get("harness"), "", 20):
        distractors.install(50)
        return train.fit_pair(records, names, distractors=[n for n in domain_tools() if n not in names])


def fit_one(job):
    """Fit, calibrate and save one router. Runs in its own process."""
    name, run, coverage, embed_model = job
    from . import train
    one_thread()
    tr, va, cal = (data.read(run, s) for s in ("sc-train", "sc-val", "sc-cal"))
    names, kw = domain_tools(), {}
    if name.startswith("embed-"):
        from harness.embed import Embedder
        emb = Embedder.if_available(embed_model)
        if emb is None:
            raise SystemExit(f"no local embedding model answered; run: ollama pull {embed_model}")
        kw = dict(text="embed", embed_model=embed_model, embedder=emb)
    if name in ("frequent", "markov"):
        router, log = {"frequent": routers.Frequent, "markov": routers.Markov}[name].fit(tr, names), {}
    elif name == "pair":
        router, log, left_out = _pair(tr)
    else:
        router, log = train.fit(tr, va, names, hidden=(128, 64) if name.endswith("mlp") else (),
                                loss="multi" if name.endswith("multi") else "next", **kw)
    if name == "pair":
        policy = ev.calibrate_left_out(router, left_out, coverage)
        t, threshold, floor = router.temperature, policy.value, policy.floor
    else:
        t, threshold, floor = ev.fit_temperature(router, cal), ev.fit_threshold(router, cal, coverage), None
    router.save(data.path(run, "models", name), log=log, temperature=t, threshold=threshold, floor=floor, coverage=coverage,
                registry=data.registry_hash(), trained_on=data.stats(tr))
    return f"{name:<14}" + (f"{log['parameters']:>8,} parameters, {log['epochs']} epochs, val loss "
                            f"{log['best_val_loss']}, temperature {t:.2f}" if log else "counted")


def curve_point(job):
    """Train on part of the data and score it: one point of the learning curve."""
    from . import train
    run, keep, hidden = job
    one_thread()
    tr, va = data.read(run, "sc-train"), data.read(run, "sc-val")
    part = [r for r in tr if r["scenario_id"] in keep]
    m = ev.ranking(train.fit(part, va, domain_tools(), hidden=hidden)[0], va)
    return len(part), ev.ci(m["acceptable_first"]), ev.pct(m["recall@5"][0])


def ablate_one(job):
    """Train without one feature block or data source, and score it."""
    from . import train
    run, label, router, blocks, without = job
    one_thread()
    tr, va = data.read(run, "sc-train"), data.read(run, "sc-val")
    part = [r for r in tr if r["source"] != without]
    r, _ = train.fit(part, va, domain_tools(), hidden=(128, 64) if router == "mlp" else (), blocks=blocks)
    # After trouble is where dropping something ought to show.
    hard = [r for r in va if r["view"]["errors"] + r["view"]["rejected"] + r["view"]["stalled"] > 0]
    m, h = ev.ranking(r, va), ev.ranking(r, hard)
    return [label, len(part), ev.ci(m["acceptable_first"]), ev.pct(m["recall@5"][0]), ev.ci(h["acceptable_first"])]


def fold_one(job):
    """Fit on every development family but these, measure on these."""
    from . import train
    from harness.injection import Policy
    run, kind, held, stop, coverage = job
    one_thread()
    recs = [r for split in ("sc-train", "sc-val", "sc-cal") for r in data.read(run, split)]
    # The calibration families are measured, and never fitted to.
    rest = [r for r in recs if r["family"] not in held and r["split"] != "sc-cal"]
    fit, val = [r for r in rest if r["family"] not in stop], [r for r in rest if r["family"] in stop]
    names = domain_tools()
    if kind == "pair":
        router, _, left_out = _pair(rest)
        policy = ev.calibrate_left_out(router, left_out, coverage)
    else:
        router = (routers.Markov.fit(fit, names) if kind == "markov" else
                  train.fit(fit, val, names, hidden=(128, 64) if kind == "mlp" else ())[0])
        ev.fit_temperature(router, val)
        policy = Policy("mass", ev.fit_threshold(router, val, coverage))
    out = []
    for family in held:
        part = [r for r in recs if r["family"] == family]
        t = ev.score_table(router, part)
        row = {"first": ev.ranking(router, part, scored=t)["acceptable_first"][0]}
        for label, p in (("k5", Policy("topk", 5)), ("cal", policy)):
            m = ev.injection(router, part, p, scored=t)
            row.update({f"{label} step": m["covers_acceptable"][0], f"{label} run": m["episodes_without_omission"],
                        f"{label} tools": m["tools_shown"], f"{label} tokens": m["schema_tokens"]})
        out.append((family, kind, row))
    return out
