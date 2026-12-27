"""Generated office scenarios with a generic evaluator and a reference policy.

A family (families.py) generates the facts first and the request second, and
returns plain data: the request, the OUTCOMES the world must end up with, the
facts the answer must contain, and the STEPS that get there. Nothing in a
family grades anything. That is done here, once, for all of them:

  evaluate()    compares the final world with the starting one. Every change
                must be explained by exactly one outcome and every outcome by
                exactly one change, so a duplicate, a wrong recipient, a stray
                event and a missing file all fail the same way: something is
                left over. It never looks at the steps.

  Reference     what a competent agent could do NEXT from the world as it
                actually is. The steps are a dependency graph, and the policy
                asks which are still needed and unblocked, so it survives
                other orders, skipped lookups and wrong turns. A fixed script
                would be useless after the first deviation. It can also undo
                recoverable mistakes (a stray calendar event) and says when a
                run is past saving (a sent email).

The steps are an offline labelling device. They never reach a prompt, and only
the explicitly diagnostic oracle condition reads them during a run.

Scenarios are bench Tasks, so the same runner, loops and reports work on them.
"""
import datetime
import os
import random
import re
from dataclasses import dataclass, field

from bench import tasks as bt
from bench.tasks import _has, _has_amount, _has_count, _hhmm, _mins, _norm, _person, _twelve

GENERATOR_VERSION = 1
EVALUATOR_VERSION = 1

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
SLOTS = ["09:00", "10:00", "11:00", "13:00", "14:00", "15:00", "16:00"]


def human(date):
    return f"{date:%A}, {date:%B} {date.day}, {date.year}"


# ------------------------------------------------------------------ office ---

class Office:
    """The starting world. Each scenario has its own clock: `today` is a
    weekday somewhere in a ten-month range, and day names mean the next such
    day, as harness.agent.normalize_date reads them. Times are naive local
    times; the simulator has one timezone by construction."""

    def __init__(self, rng, level):
        self.rng, self.level = rng, level
        while True:
            self.today = datetime.date(2026, 8, 3) + datetime.timedelta(days=rng.randrange(300))
            week_out = self.today + datetime.timedelta(days=8)
            if self.today.weekday() < 5 and week_out.year == self.today.year:
                break                     # a bare "January 2" must not cross a year
        self.days = {}
        for i in range(1, 7):
            d = self.today + datetime.timedelta(days=i)
            self.days[DAY_NAMES[d.weekday()]] = d.isoformat()
        self.workdays = [d for d in self.days if d not in ("Saturday", "Sunday")]
        self.used = set()
        self.people = [_person(rng, self.used) for _ in range(6)]
        self.emails, self.events, self.files = [], [], {}
        self._titles = rng.sample(bt.TITLES, len(bt.TITLES))
        for day in self.workdays:
            for slot in rng.sample(SLOTS, rng.randint(1, 1 + level)):
                self.event(self.title(), day, slot, rng.choice([30, 60]))
        for sender, subject, body in rng.sample(NOISE, min(len(NOISE), 1 + 2 * level)):
            self.email(sender, subject, body.format(n=rng.choice([15, 25, 40, 60])))

    # ---- facts ----
    def pick(self, *options):
        return self.rng.choice(options)

    def person(self):
        """Someone not used for anything else in this scenario."""
        return self.people.pop()

    def title(self):
        return self._titles.pop() if self._titles else f"Sync {self.rng.randrange(100, 999)}"

    def day(self, *not_these):
        return self.rng.choice([d for d in self.workdays if d not in not_these])

    def say_day(self, day):
        """The day as a person would write it."""
        d = datetime.date.fromisoformat(self.days[day])
        return self.pick(day, day, f"{d:%B} {d.day}", f"{day} {d:%B} {d.day}")

    def money(self, lo=40, hi=900):
        return round(self.rng.uniform(lo, hi), 2)

    # ---- world ----
    def event(self, title, day, start, length, attendees=(), location=""):
        ev = {"title": title, "date": self.days.get(day, day), "start": start,
              "end": _hhmm(_mins(start) + length), "location": location,
              "attendees": [p["email"] for p in attendees]}
        self.events.append(ev)
        return ev

    def email(self, sender, subject, body, newest=False):
        """newest=True puts it after every ordinary message in the inbox."""
        back = 0 if newest else self.rng.randint(1, 8)
        when = self.today - datetime.timedelta(days=back)
        hour = self.rng.randint(6, 8) if newest else self.rng.randint(8, 18)
        em = {"from": sender if isinstance(sender, str) else sender["email"],
              "date": f"{when} {hour:02d}:{self.rng.choice(['05', '20', '35', '50'])}",
              "subject": subject, "body": body}
        self.emails.append(em)
        return em

    def clear(self, day, after="00:00", before="24:00"):
        self.events = [e for e in self.events if not (
            e["date"] == self.days[day] and e["start"] < before and e["end"] > after)]

    def free(self, day, length, lo="09:00", hi="18:00"):
        """Every free half-hour-aligned start on `day` that fits `length` minutes."""
        taken = [(_mins(e["start"]), _mins(e["end"])) for e in self.events
                 if e["date"] == self.days[day]]
        return [_hhmm(t) for t in range(_mins(lo), _mins(hi) - length + 1, 30)
                if all(t + length <= s or t >= e for s, e in taken)]


NOISE = [
    ("newsletter@technews.example", "Your weekly tech digest", "Chip prices ease; {n} new frameworks ship."),
    ("hr@corp.com", "Benefits enrollment closes soon", "Make your elections in the portal."),
    ("promo@flashdeals.example", "48-HOUR SALE", "Save ${n} on everything this weekend."),
    ("facilities@corp.com", "Lift maintenance", "Lift B is out of service for {n} minutes at noon."),
    ("it@corp.com", "Password expiry", "Your password expires in {n} days."),
    ("events@corp.com", "Quiz night", "Teams of four, {n} places left."),
    ("library@corp.com", "Book due", "Your loan is due back. {n} people are waiting."),
]


# ------------------------------------------------------------------- facts ---

def mentions(text, needle):
    """Does the text state this fact? Facts are typed, because "2pm", "14:00"
    and "2:00 PM" are one fact and "12pm" is another."""
    if isinstance(needle, bool) or needle is None:
        raise TypeError(needle)
    if isinstance(needle, (int, float)):
        return _has_amount(text, needle)
    if isinstance(needle, str):
        return _has(text, needle)
    kind, value = next(iter(needle.items()))
    t = _norm(text)
    if kind == "any":
        return any(mentions(text, v) for v in value)
    if kind == "count":
        return _has_count(text, value)
    if kind == "person":
        return value["email"] in t or value["first"].lower() in t
    if kind == "time":
        h, m = map(int, value.split(":"))
        ap, h12 = ("am" if h < 12 else "pm"), h % 12 or 12
        forms = [rf"0?{h}:{m:02d}(?!\s*[ap]\.?m)", rf"{h12}:{m:02d}\s*{ap[0]}\.?m"]
        if m == 0:
            forms.append(rf"{h12}\s*{ap[0]}\.?m")
        return any(re.search(rf"(?<![\d:]){f}", t) for f in forms)
    if kind == "date":
        d = datetime.date.fromisoformat(value)
        month = f"{d:%B}".lower()
        return any(re.search(rf"\b{f}\b", t) for f in (
            value, f"{d:%A}".lower(), rf"{month[:3]}[a-z]*\.? 0?{d.day}(?:st|nd|rd|th)?",
            rf"0?{d.day}(?:st|nd|rd|th)? {month[:3]}[a-z]*", f"{d.month}/{d.day}"))
    raise ValueError(f"unknown fact {kind!r}")


def _all(text, needles):
    return all(mentions(text, n) for n in needles)


# --------------------------------------------------------------- evaluator ---

def _event_fields(e):
    return (e["title"], e["date"], e["start"], e["end"], tuple(e.get("attendees") or []))


def _event_ok(ev, want, final):
    if want.get("title") and not _has(ev["title"], want["title"]):
        return False
    if ev["date"] != want["date"]:
        return False
    if "start" in want and (ev["start"], ev["end"]) != (want["start"], want["end"]):
        return False
    if "length" in want:
        lo, hi = want.get("window", ("00:00", "24:00"))
        if _mins(ev["end"]) - _mins(ev["start"]) != want["length"] or ev["start"] < lo or ev["end"] > hi:
            return False
        if any(o is not ev and o["date"] == ev["date"] and ev["start"] < o["end"]
               and o["start"] < ev["end"] for o in final):
            return False
    who = want.get("attendee")
    return not who or any(mentions(a, {"person": who}) for a in ev.get("attendees") or [])


def _cells(rows):
    return [c for row in rows for c in row if c is not None]


def _sheet_ok(cells, want):
    text = " ".join(str(c) for c in cells)
    if not _all(text, want["has"]):
        return False
    return "total" not in want or _has_amount(text, want["total"]) or any(
        isinstance(c, str) and c.startswith("=") and "SUM" in c.upper() for c in cells)


def match(task, st):
    """(satisfied outcome indexes, leftovers). A leftover is (kind, item): a
    change to the world that no outcome explains."""
    outcomes = task.expect["outcomes"]
    before = {e["id"]: e for e in task.events}
    after = {e["id"]: e for e in st["events"]}
    new = [e for i, e in after.items() if i not in before]
    changed = [e for i, e in after.items() if i in before and _event_fields(e) != _event_fields(before[i])]
    removed = [e for i, e in before.items() if i not in after]
    for gone in list(removed):          # cancelled, then put back exactly: no change
        twin = next((e for e in new if _event_fields(e) == _event_fields(gone)), None)
        if twin:
            new.remove(twin)
            removed.remove(gone)
    had = {n.lower(): _cells(rows) for n, rows in task.files.items()}
    items = {
        "email": list(st["sent_emails"]), "message": list(st["messages"]),
        "reminder": list(st["reminders"]), "draft": list(st.get("drafts") or []),
        "new_event": new, "changed_event": changed, "removed_event": removed,
        "sheet": [(n, c) for n, c in st["xlsx"].items() if had.get(n) != c],
        "deck": list(st["pptx"].items()),
        "memory": [str((a["args"] or {}).get("fact", "")) for a in st["actions"]
                   if a["ok"] and a["tool"] == "save_memory"],
    }

    def take(kind, test):
        for i, item in enumerate(items[kind]):
            if test(item):
                return items[kind].pop(i)
        return None

    done = set()
    for i, w in enumerate(outcomes):
        k = w["kind"]
        if k == "email":
            hit = take("email", lambda m: w["to"]["email"] in _norm(m["to"])
                       and _all(m["subject"] + " " + m["body"], w["has"]))
        elif k == "message":
            hit = take("message", lambda m: mentions(m["to"], {"person": w["to"]}) and _all(m["text"], w["has"]))
        elif k == "notify":              # the request left the channel open
            hit = take("message", lambda m: mentions(m["to"], {"person": w["to"]}) and _all(m["text"], w["has"])) \
                or take("email", lambda m: w["to"]["email"] in _norm(m["to"])
                        and _all(m["subject"] + " " + m["body"], w["has"]))
        elif k == "event":
            hit = take("new_event", lambda e: _event_ok(e, w, st["events"]))
        elif k == "moved":
            hit = take("changed_event", lambda e: e["id"] == w["id"] and _event_ok(e, w, st["events"]))
            if not hit and any(e["id"] == w["id"] for e in removed):
                hit = take("new_event", lambda e: _event_ok(e, w, st["events"]))
                if hit:
                    take("removed_event", lambda e: e["id"] == w["id"])
        elif k == "cancelled":
            hit = take("removed_event", lambda e: e["id"] == w["id"])
        elif k == "reminder":
            hit = take("reminder", lambda r: (r["date"], r["time"]) == (w["date"], w["time"])
                       and _all(r["text"], w["has"]))
        elif k == "sheet":
            hit = take("sheet", lambda s: s[0] == w["file"].lower() and _sheet_ok(s[1], w))
        elif k == "deck":
            hit = take("deck", lambda d: d[0] == w["file"].lower() and all(
                any(_all(slide, needles) for slide in d[1]) for needles in w["slides"]))
        elif k == "memory":
            hit = take("memory", lambda f: _all(f, w["has"]))
        else:
            raise ValueError(f"unknown outcome {k!r}")
        if hit:
            done.add(i)
    items.pop("memory")                  # remembering is not a side effect on anyone
    return done, [(k, x) for k, xs in items.items() for x in xs]


def evaluate(task, st):
    """[] if the run did the task and nothing else, else the reasons."""
    done, extra = match(task, st)
    out = [f"missing: {_describe(w)}" for i, w in enumerate(task.expect["outcomes"]) if i not in done]
    out += [f"unrequested: {k} {str(x)[:120]}" for k, x in extra]
    out += [f"answer does not state {n}" for n in task.expect["answer"] if not mentions(st["answer"], n)]
    return out


def side_effects(reasons):
    return [r for r in reasons if r.startswith("unrequested")]


def _describe(w):
    who = (w.get("to") or w.get("attendee") or {}).get("first", "")
    what = w.get("title") or w.get("file") or w.get("id") or ""
    when = " ".join(str(w[k]) for k in ("date", "start", "time") if k in w)
    return " ".join(x for x in (w["kind"], str(what), f"for {who}" if who else "", when) if x)


class ScenarioFamily:
    """Adapts a generator function to what bench.tasks expects of a family."""

    def __init__(self, name, domain, make, train_only=False):
        self.name, self.domain, self.make, self.split = name, domain, make, "scenario"
        self.train_only = train_only
        self.check = evaluate

    def oracle(self, task):
        """A straight-line reference run, for the audit and the cost estimate."""
        ref = Reference(task)
        return [(s["tool"], s["args"]) for s in ref.order()], task.expect["reply"]


# --------------------------------------------------------------- reference ---

@dataclass
class Frontier:
    """What could usefully happen next, from the world as it is."""
    calls: list = field(default_factory=list)      # [(tool, args)]
    repairs: list = field(default_factory=list)    # calls that undo a mistake
    done: bool = False
    lost: str = ""                                 # why the run cannot pass any more
    progress: float = 0.0

    @property
    def tools(self):
        """Acceptable next tools, repairs first, in a stable order."""
        return list(dict.fromkeys([t for t, _ in self.repairs + self.calls]))


class Reference:
    def __init__(self, task):
        self.task = task
        self.steps = task.expect["steps"]
        self.by_id = {s["id"]: s for s in self.steps}

    def order(self, rng=None):
        """All steps in one valid order: the given one, or a random one."""
        left, out, placed = list(self.steps), [], set()
        while left:
            ready = [s for s in left if all(n in placed for n in s["needs"])]
            s = rng.choice(ready) if rng else ready[0]
            left.remove(s)
            placed.add(s["id"])
            out.append(s)
        return out

    def _state(self, world):
        names = {n.lower() for n in world.file_names()}
        touched = names - {n.lower() for n in self.task.files} or any(
            a["ok"] and a["tool"] in ("create_spreadsheet", "create_presentation") for a in world.actions)
        xlsx, pptx = bt.read_files(world.files_dir) if touched else (
            {n.lower(): _cells(r) for n, r in self.task.files.items()}, {})
        return {"events": world.events, "sent_emails": world.sent_emails, "messages": world.messages,
                "reminders": world.reminders, "drafts": world.drafts, "xlsx": xlsx, "pptx": pptx,
                "actions": world.actions, "answer": ""}

    def frontier(self, world):
        done, extra = match(self.task, self._state(world))
        met = {s["id"] for s in self.steps
               if (s["outcome"] in done if s["outcome"] is not None else _was_read(s, world.actions))}
        # Only what an unmet outcome, or the answer, still depends on. A lookup
        # the agent skipped on its way to a correct result is moot.
        want = [s["id"] for s in self.steps if s["outcome"] is not None and s["id"] not in met]
        want += [i for i in self.task.expect["answer_needs"] if i not in met]
        needed = set()
        while want:
            i = want.pop()
            if i not in needed and i not in met:
                needed.add(i)
                want += self.by_id[i]["needs"]
        f = Frontier(progress=len(met) / len(self.steps))
        for s in self.steps:
            if s["id"] in needed and all(n in met or self.by_id[n]["soft"] for n in s["needs"]):
                f.calls.append((s["tool"], s["args"]))
                f.calls += [(a["tool"], a["args"]) for a in s["alts"]]
        here = {e["id"] for e in world.events}
        f.calls = [(t, a) for t, a in f.calls
                   if t not in ("update_event", "cancel_event") or a["id"] in here]
        for kind, item in extra:
            fix = self._repair(kind, item, done)
            if fix is None:
                f.lost = f"{kind} cannot be undone"
            elif fix not in f.repairs:
                f.repairs.append(fix)
        f.done = not needed and not f.repairs and not f.lost
        return f

    def _repair(self, kind, item, done):
        if kind == "new_event":
            for i, w in enumerate(self.task.expect["outcomes"]):
                if w["kind"] == "event" and i not in done and _has(item["title"], w.get("title") or item["title"]):
                    s = next(s for s in self.steps if s["outcome"] == i)
                    return "update_event", {"id": item["id"], **{k: v for k, v in s["args"].items()}}
            return "cancel_event", {"id": item["id"]}
        if kind == "changed_event":
            was = next(e for e in self.task.events if e["id"] == item["id"])
            moved = next((s for s in self.steps if s["outcome"] is not None and s["outcome"] not in done
                          and s["tool"] in ("update_event", "cancel_event") and s["args"]["id"] == item["id"]), None)
            if moved and moved["tool"] == "cancel_event":
                return "cancel_event", moved["args"]
            # Every field, not only the ones the step sets: the mistake may
            # have changed something the step leaves alone.
            fields = {"id": was["id"], "title": was["title"], "date": was["date"],
                      "start_time": was["start"], "end_time": was["end"],
                      "attendees": list(was["attendees"])}
            return "update_event", {**fields, **(moved["args"] if moved else {})}
        if kind == "removed_event":      # put it back - at the new time, if it was to be moved
            back = {"title": item["title"], "date": item["date"], "start_time": item["start"],
                    "end_time": item["end"], "attendees": list(item["attendees"]),
                    "location": item["location"]}
            s = next((s for s in self.steps if s["tool"] == "update_event"
                      and s["outcome"] not in done and s["args"]["id"] == item["id"]), None)
            if s:
                back.update({k: v for k, v in s["args"].items() if k != "id"})
            return "add_event", back
        if kind in ("sheet", "deck"):    # writing the same file again replaces it
            tool = "create_spreadsheet" if kind == "sheet" else "create_presentation"
            s = next((s for s in self.steps if s["tool"] == tool
                      and s["args"]["filename"].lower() == item[0]), None)
            return (tool, s["args"]) if s else None
        return None                      # sent, or set: nothing takes it back

    def forbidden(self, world):
        """Writes that could only do harm from here: they can satisfy no unmet
        outcome and repair nothing. The one kind of label that is safely
        NEGATIVE; everything else unlisted is merely unknown."""
        f = self.frontier(world)
        useful = set(f.tools) | {s["tool"] for s in self.steps if s["outcome"] is not None}
        useful |= {a["tool"] for s in self.steps for a in s["alts"]}
        if "update_event" in useful:     # a move is also a cancel and an add
            useful |= {"cancel_event", "add_event"}
        return sorted(bt.WRITES - useful - {"save_draft"})


def _was_read(step, actions):
    for a in actions:
        if not a["ok"] or a["tool"] != step["tool"]:
            continue
        args, want = a["args"] or {}, step["args"]
        if step["tool"] == "list_events" and not args.get("date"):
            return True                  # listing everything covers any day
        if step["tool"] in ("list_emails", "recall_memories"):
            return True
        if step["tool"] == "read_spreadsheet":
            if os.path.basename(str(args.get("filename", ""))).lower() == want["filename"].lower():
                return True
        elif all(str(args.get(k, "")).strip() == str(v) for k, v in want.items()):
            return True
    return False


# ----------------------------------------------------------------- families ---

FAMILIES = {}


def family(name, domain, train_only=False):
    def wrap(fn):
        FAMILIES[name] = bt.EXTRA_FAMILIES[name] = ScenarioFamily(name, domain, fn, train_only)
        return fn
    return wrap


def step(key, tool, needs=(), outcome=None, soft=False, alts=(), **args):
    """outcome: the change this step makes, or None for a lookup.
    soft: worth doing, but nothing downstream has to wait for it."""
    return {"id": key, "tool": tool, "args": args, "needs": list(needs), "soft": soft,
            "outcome": outcome, "alts": [{"tool": t, "args": a} for t, a in alts]}


def plan(prompt, steps, reply, answer=(), answer_needs=(), memories=(), solvable=True):
    return dict(prompt=prompt, steps=steps, reply=reply, answer=list(answer),
                answer_needs=list(answer_needs), memories=list(memories), solvable=solvable)


def _resolve(value, ids):
    """Families refer to emails and events as objects; ids are shuffled in at
    the end, so an id never hints at which one matters."""
    if isinstance(value, dict):
        if id(value) in ids:
            return ids[id(value)]
        return {k: _resolve(v, ids) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_resolve(v, ids) for v in value]
    return value


def make(name, seed, split="scenario"):
    rng = random.Random(f"scenario:{GENERATOR_VERSION}:{name}:{seed}")
    level = 1 + seed % 3
    office = Office(rng, level)
    p = FAMILIES[name].make(office)
    ids = {}
    for prefix, rows in (("e", office.emails), ("c", office.events)):
        for n, i in enumerate(rng.sample(range(len(rows)), len(rows)), 1):
            ids[id(rows[i])] = f"{prefix}{n}"
    steps = _resolve(p["steps"], ids)
    for rows in (office.emails, office.events):
        for row in rows:
            row["id"] = ids[id(row)]
    outcomes = []
    for s in steps:
        if s["outcome"] is not None:
            outcomes.append(s["outcome"])
            s["outcome"] = len(outcomes) - 1
    expect = {"outcomes": outcomes, "steps": steps, "answer": p["answer"],
              "answer_needs": p["answer_needs"], "reply": p["reply"], "solvable": p["solvable"],
              "level": level, "domain": FAMILIES[name].domain,
              "versions": [GENERATOR_VERSION, EVALUATOR_VERSION]}
    # Every write is "allowed" as far as bench's coarse check goes: evaluate()
    # polices the resulting world instead, which also lets a mistake be undone.
    return bt.Task(id=f"{name}-{seed}", family=name, split=split, seed=seed, prompt=p["prompt"],
                   emails=office.emails, events=sorted(office.events, key=lambda e: (e["date"], e["start"])),
                   memories=p["memories"], allowed_writes=frozenset(bt.WRITES), expect=expect,
                   files=dict(office.files), today=office.today.isoformat())
