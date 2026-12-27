"""Up to 186 extra tools that overlap with the real ones and are never needed.

For the scaling question: how does selection hold up as the registry grows from
14 tools towards 200, with the tasks unchanged? They are ordinary workplace
tools with descriptions close to the real ones (list_tasks beside list_events,
send_survey beside send_email), because a distractor nobody could confuse with
the right tool measures nothing.

They run. A lookup finds nothing, and a write succeeds and is graded as the
unrequested side effect it is.
"""
from bench import tasks as bt
from harness.injection import domain_tools
from harness.tools import TOOLS

# noun, plural, what it is, what a record is identified by
NOUNS = [
    ("task", "tasks", "to-do items on the team board", "a task id like 't12'"),
    ("note", "notes", "personal notes", "a note id like 'n3'"),
    ("contact", "contacts", "people in the address book with email and phone", "a contact name"),
    ("ticket", "tickets", "support tickets from customers", "a ticket id like 'SUP-104'"),
    ("invoice", "invoices", "invoices in the accounting system", "an invoice number"),
    ("expense", "expenses", "expense claims awaiting reimbursement", "a claim id"),
    ("document", "documents", "text documents in the shared drive", "a document name"),
    ("folder", "folders", "folders in the shared drive", "a folder path"),
    ("room", "rooms", "meeting rooms and their bookings", "a room name like '4B'"),
    ("booking", "bookings", "travel bookings: flights, trains and hotels", "a booking reference"),
    ("channel", "channels", "group chat channels", "a channel name"),
    ("thread", "threads", "discussion threads in a chat channel", "a thread id"),
    ("survey", "surveys", "surveys sent to staff or customers", "a survey id"),
    ("form", "forms", "forms people fill in online", "a form id"),
    ("contract", "contracts", "signed contracts and their dates", "a contract id"),
    ("order", "orders", "purchase orders to vendors", "an order number"),
    ("shipment", "shipments", "parcels and their delivery dates", "a tracking number"),
    ("payment", "payments", "payments made and received", "a payment id"),
    ("campaign", "campaigns", "marketing email campaigns", "a campaign name"),
    ("lead", "leads", "sales leads in the CRM", "a lead name"),
    ("deal", "deals", "open deals and their amounts", "a deal name"),
    ("project", "projects", "projects with owners and deadlines", "a project name"),
    ("milestone", "milestones", "project milestones and due dates", "a milestone name"),
    ("dashboard", "dashboards", "charts of business figures", "a dashboard name"),
    ("recording", "recordings", "recordings of past meetings", "a recording id"),
    ("absence", "absences", "holidays and sick days on the team calendar", "an absence id"),
    ("shift", "shifts", "work shifts on the rota", "a shift id"),
    ("candidate", "candidates", "job applicants and interview times", "a candidate name"),
    ("asset", "assets", "laptops, phones and other equipment", "an asset tag"),
    ("bookmark", "bookmarks", "saved web links", "a bookmark name"),
    ("template", "templates", "email and document templates", "a template name"),
]
OPS = [   # verb, is a write, description, parameters
    ("list", False, "List {what}.", {}),
    ("search", False, "Search {what} by keyword.", {"query": ("string", True)}),
    ("create", True, "Add a new {noun} to {what}.", {"title": ("string", True), "details": ("string, optional", False)}),
    ("update", True, "Change an existing {noun}. Give only the fields you are changing.",
     {"id": ("string, {ident}", True), "details": ("string", True)}),
    ("delete", True, "Remove a {noun} permanently.", {"id": ("string, {ident}", True)}),
    ("share", True, "Send a {noun} to a person.", {"id": ("string, {ident}", True), "to": ("string, recipient", True)}),
]
MAX = len(NOUNS) * len(OPS)
SIZES = (14, 25, 50, 100, 200)


def _spec(noun, plural, what, ident, op):
    verb, write, desc, params = op
    name = f"{verb}_{plural if verb in ('list', 'search') else noun}"
    params = {k: (t.format(ident=ident), req) for k, (t, req) in params.items()}
    example = {k: "example" for k, (_, req) in params.items() if req}

    def run(world, memory, args, name=name):
        return {"ok": True, "tool": name} if write else "[]"

    article = "an" if noun[0] in "aeiou" else "a"
    text = desc.format(what=what, noun=noun).replace(f"a {noun}", f"{article} {noun}")
    return name, {"desc": text, "params": params, "example": {"tool": name, "args": example}, "run": run, "write": write}


def specs(n):
    """The first n distractors. Interleaved, so 11 of them span many nouns and
    every operation, and a larger registry contains every smaller one."""
    if not 0 <= n <= MAX:
        raise ValueError(f"between 0 and {MAX} distractors")
    out, seen = {}, 0
    for k in range(MAX):
        i = k % len(NOUNS)               # each pass gives every noun a different operation
        op = (i + k // len(NOUNS)) % len(OPS)
        name, spec = _spec(*NOUNS[i], OPS[op])
        if seen < n:
            out[name] = spec
            seen += 1
    return out


WRITES = {n for n, s in specs(MAX).items() if s["write"]}


def install(total):
    """Grow the registry to `total` domain tools. bench.conditions restores it."""
    extra = specs(total - len(domain_tools()))
    clash = set(extra) & set(TOOLS)
    if clash:
        raise ValueError(f"distractors would replace real tools: {clash}")
    done = TOOLS.pop("done")             # keep the terminal tool last, as in the registry
    TOOLS.update(extra)
    TOOLS["done"] = done
    bt.EXTRA_WRITES.update(WRITES)
    return {n for n in extra if n in WRITES}
