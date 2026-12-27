"""Routing and memory recall, keyword vs keyword+embedding (docs/plans/5).

No agent model is involved, only the router and the memory store, so this
runs in seconds and costs nothing but a small local embedding model:

  routing recall   for every task, the tools its oracle uses (minus the core
                   four the router always shows) must all be in the opening
                   set. A miss means the model starts without a tool it needs.
  paraphrases      hand-written requests that name no tool and avoid the
                   synonym table's words - what keyword overlap is worst at.
  memory recall    tasks that carry a remembered fact: is it among the k the
                   harness would inject?
  supersede        a corrected fact replaces the one it corrects.
"""
import tempfile

from harness import toolrouter
from harness.memory import MemoryStore

from . import conditions
from .tasks import FAMILIES, suite

# (request, a tool it needs). Deliberately phrased away from SYNONYMS.
PARAPHRASES = [
    ("Who pinged me most recently?", "list_emails"),
    ("Anything new in my correspondence?", "list_emails"),
    ("Pencil in a catch-up with Sam on Thursday at 3.", "add_event"),
    ("Push my 2pm with Dana to Friday.", "update_event"),
    ("Drop the vendor sync from my diary.", "cancel_event"),
    ("Nudge me about the parking permit tomorrow at 9.", "set_reminder"),
    ("Put together a few slides on the Q3 regions.", "create_presentation"),
    ("Tabulate my July receipts with a sum at the bottom.", "create_spreadsheet"),
    ("What figures are in budget.xlsx?", "read_spreadsheet"),
    ("Drop Priya a quick note that I'm running late.", "send_message"),
    ("Write back to Omar confirming the invoice total.", "send_email"),
    ("What's on my agenda for Wednesday?", "list_events"),
]

CORE = set(toolrouter.CORE) | {"request_tools"}


def _needed(task):
    """The tools a perfect agent uses for this task, beyond those always shown."""
    calls, _ = FAMILIES[task.family].oracle(task)
    return {name for name, _ in calls} - CORE


def _route(prompt, embedder):
    """The tools routing picks for a request, with or without embeddings."""
    toolrouter.EMBED = embedder
    try:
        return toolrouter.select(prompt)
    finally:
        toolrouter.EMBED = None


def measure(embedder, split="all"):
    """Rows of (measure, keyword, hybrid) as display strings."""
    tasks = [t for t in suite(split) if _needed(t)]
    rows = []
    with conditions.applied(conditions.get("shipped"), "llama3.1:8b", 20):
        for label, items in (("routing recall, bench tasks",
                              [(t.prompt, _needed(t)) for t in tasks]),
                             ("routing recall, paraphrases",
                              [(p, {tool}) for p, tool in PARAPHRASES])):
            res = {}
            for mode, emb in (("keyword", None), ("hybrid", embedder)):
                hits, size = 0, 0
                for prompt, need in items:
                    shown = _route(prompt, emb)
                    hits += need <= shown
                    size += len(shown)
                res[mode] = f"{hits}/{len(items)} (avg {size / len(items):.1f} tools shown)"
            rows.append((label, res["keyword"], res["hybrid"] if embedder else "-"))

    mem_tasks = [t for t in suite(split) if t.memories]
    res = {}
    for mode, emb in (("keyword", None), ("hybrid", embedder)):
        hits = 0
        for t in mem_tasks:
            with tempfile.TemporaryDirectory() as d:
                store = MemoryStore(f"{d}/memory.jsonl", embedder=emb)
                for f in t.memories + ["Dana is the user's manager.",
                                       "The user's team is called Platform."]:
                    store.save(f)
                hits += all(f in store.search(t.prompt, k=3) for f in t.memories)
        res[mode] = f"{hits}/{len(mem_tasks)}"
    rows.append(("memory recall (fact among the 3 injected)", res["keyword"],
                 res["hybrid"] if embedder else "-"))

    if embedder:
        with tempfile.TemporaryDirectory() as d:
            store = MemoryStore(f"{d}/memory.jsonl", embedder=embedder, supersede=0.85)
            store.save("The user's manager is Dana.")
            store.save("The user's manager is now Sam.")
            ok = store.all() == ["The user's manager is now Sam."]
        rows.append(("supersede: a corrected fact replaces the old one", "no (append-only)",
                     "yes" if ok else "no - lower memory.SUPERSEDE"))
    return rows


def render(rows, model):
    """The measurements as a Markdown table."""
    out = [f"# Routing and memory recall ({model or 'no embedding model'})", "",
           "| measure | keyword | keyword + embedding |", "|---|---|---|"]
    out += [f"| {a} | {b} | {c} |" for a, b, c in rows]
    return "\n".join(out)
