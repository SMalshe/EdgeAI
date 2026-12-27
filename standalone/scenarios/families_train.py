"""Families that only ever train.

The first set left some tools with a single training family (cancel_event,
recall_memories, create_presentation), so a router could only learn the tool
together with that family's plot. These put the rare tools into other plots:
first instead of last, without a lookup, after a different lookup, or as one of
two unrelated jobs in the same request.

They were added after looking at what a router missed on DEVELOPMENT families,
so they never join a validation, calibration or test split (core.family
train_only, splits.assign), and nothing here was modelled on a test family.
"""
from bench.tasks import CHORES, NEW_TITLES, REGIONS, _hhmm, _mins, _twelve

from .core import family, plan, step
from .families import PREFS, PROJECTS, _exact, _span, _table, _xlsx

HABITS = [("I am vegetarian", ["vegetarian"], "lunch order", "vegetarian"),
          ("I always fly from Lisbon", ["lisbon"], "departure city", "Lisbon"),
          ("my shirt size is medium", ["medium"], "shirt size", "medium"),
          ("my desk is number 214", ["214"], "desk number", "214")]


def _soon(name, domain):
    return family(name, domain, train_only=True)


def _own(o, day, length=30, people=(), title=None):
    """One more meeting on `day`, in a free slot: (event, title, start)."""
    start, title = o.pick(*(o.free(day, length) or ["18:00"])), title or o.pick(*NEW_TITLES)
    return o.event(title, day, start, length, people), title, start


def _said(o):
    chore, key = o.pick(*CHORES)
    return chore, key


# ------------------------------------------------- cancelling and changing ---

@_soon("t_cancel_plain", "calendar")
def t_cancel_plain(o):
    day = o.day()
    ev, title, start = _own(o, day)
    return plan(
        o.pick(f"Drop my {title} meeting on {day}, please.", f"I can't make '{title}' on {day}. Take it off my calendar.",
               f"Delete '{title}' from {day}.", f"Cancel '{title}' ({day}, {_twelve(start)})."),
        [step("look", "list_events", date=o.days[day]),
         step("cut", "cancel_event", ["look"], outcome={"kind": "cancelled", "id": ev}, id=ev)], "It's off your calendar.")


@_soon("t_cancel_from_email", "cross")
def t_cancel_from_email(o):
    p, day = o.person(), o.day()
    ev, title, _ = _own(o, day, people=[p])
    em = o.email(p, f"{title}", f"We no longer need {title} on {day}, so please take it out. {p['first']}", newest=True)
    return plan(
        o.pick(f"{p['first']} emailed that one of our meetings is no longer needed. Remove it from my calendar.",
               f"See which meeting {p['first']} is calling off by email, and delete it.",
               f"Read {p['first']}'s note about a meeting we can skip and cancel that one."),
        [step("list", "list_emails"), step("read", "read_email", ["list"], id=em),
         step("look", "list_events", ["read"], date=o.days[day]),
         step("cut", "cancel_event", ["look"], outcome={"kind": "cancelled", "id": ev}, id=ev)], "Removed it.")


@_soon("t_cancel_and_remind", "cross")
def t_cancel_and_remind(o):
    day, other, t = o.day(), o.day(), o.pick("08:30", "09:00", "16:00")
    ev, title, _ = _own(o, day)
    chore, key = _said(o)
    return plan(
        o.pick(f"Two things: cancel '{title}' on {day}, and remind me on {other} at {_twelve(t)} to {chore}.",
               f"Remind me to {chore} on {other} at {_twelve(t)}. Also get rid of '{title}' on {day}."),
        [step("look", "list_events", date=o.days[day]),
         step("cut", "cancel_event", ["look"], outcome={"kind": "cancelled", "id": ev}, id=ev),
         step("remind", "set_reminder", outcome={"kind": "reminder", "date": o.days[other], "time": t, "has": [key]},
              text=chore, date=o.days[other], time=t)], "Both done.")


@_soon("t_lengthen_notify", "calendar")
def t_lengthen_notify(o):
    p, day = o.person(), o.day()
    o.clear(day)
    ev, title, start = _own(o, day, 30, [p])
    end = _hhmm(_mins(start) + 60)
    return plan(
        o.pick(f"Make '{title}' on {day} an hour long instead of half an hour, same start, and message {p['first']} the new "
               f"end time.",
               f"'{title}' on {day} needs a full hour. Keep the start, change the end, and let {p['first']} know by message "
               f"when it finishes."),
        [step("look", "list_events", date=o.days[day]),
         step("edit", "update_event", ["look"], outcome=_exact("moved", start, 60, id=ev, title=title, date=o.days[day]),
              id=ev, end_time=end),
         step("tell", "send_message", ["look"], outcome={"kind": "message", "to": p, "has": [{"time": end}]},
              to=p["first"], text=f"'{title}' now runs until {_twelve(end)}.")], "It is an hour now.")


# ----------------------------------------------------------------- calendar ---

@_soon("t_email_date_then_book", "calendar")
def t_email_date_then_book(o):
    p, day, title = o.person(), o.day(), o.pick(*NEW_TITLES)
    start = o.free(day, 60)[0]
    em = o.email(p, title, f"Let's hold {title} on {day} from {_twelve(start)} to {_twelve(_hhmm(_mins(start) + 60))}. "
                 f"{p['first']}", newest=True)
    return plan(
        o.pick(f"Put the meeting {p['first']} proposes by email on my calendar, with {p['email']} invited.",
               f"{p['first']} emailed a time for {title}. Add it and invite {p['email']}."),
        [step("list", "list_emails"), step("read", "read_email", ["list"], id=em),
         step("book", "add_event", ["read"], outcome=_exact("event", start, 60, title=title, date=o.days[day], attendee=p),
              title=title, date=o.days[day], attendees=[p["email"]], **_span(start, 60))], "Added.")


@_soon("t_email_asks_calendar", "cross")
def t_email_asks_calendar(o):
    p, day = o.person(), o.day()
    _, title, start = _own(o, day)
    em = o.email(p, "Quick question", f"What time is {title} on {day}? {p['first']}", newest=True)
    return plan(
        o.pick(f"{p['first']} emailed a question about my calendar. Look it up and email them the answer.",
               f"Answer {p['first']}'s email. You'll need to check my calendar."),
        [step("list", "list_emails"), step("read", "read_email", ["list"], id=em),
         step("look", "list_events", ["read"], date=o.days[day]),
         step("reply", "send_email", ["look"], outcome={"kind": "email", "to": p, "has": [{"time": start}]},
              to=p["email"], subject="Re: Quick question", body=f"{title} is at {_twelve(start)}.")], "Answered.")


# ------------------------------------------------------ memory and reminders ---

@_soon("t_remember_and_remind", "memory")
def t_remember_and_remind(o):
    fact, has, _ = o.pick(*PREFS)
    day, t = o.day(), o.pick("08:30", "09:00", "16:00")
    chore, key = _said(o)
    return plan(
        o.pick(f"Remind me on {day} at {_twelve(t)} to {chore}. And make a note for later: {fact}.",
               f"Don't forget that {fact}. Also, set a reminder to {chore}, {day} at {_twelve(t)}."),
        [step("save", "save_memory", outcome={"kind": "memory", "has": has}, fact=fact),
         step("remind", "set_reminder", outcome={"kind": "reminder", "date": o.days[day], "time": t, "has": [key]},
              text=chore, date=o.days[day], time=t)], "Noted, and the reminder is set.")


@_soon("t_remember_and_book", "cross")
def t_remember_and_book(o):
    p, day, title = o.person(), o.day(), o.pick(*NEW_TITLES)
    fact, has, _ = o.pick(*PREFS)
    start = o.free(day, 60)[0]
    return plan(
        o.pick(f"Book '{title}' with {p['first']} ({p['email']}) on {day}, {_twelve(start)} to "
               f"{_twelve(_hhmm(_mins(start) + 60))}. While you're at it, store this about me: {fact}.",
               f"Something to know about me: {fact}. Keep that for the future, then add '{title}' on {day} at {_twelve(start)} "
               f"for an hour with {p['email']}."),
        [step("save", "save_memory", outcome={"kind": "memory", "has": has}, fact=fact),
         step("book", "add_event", outcome=_exact("event", start, 60, title=title, date=o.days[day], attendee=p),
              title=title, date=o.days[day], attendees=[p["email"]], **_span(start, 60))], "Booked and noted.")


@_soon("t_recall_and_send", "memory")
def t_recall_and_send(o):
    p = o.person()
    fact, has, what, value = o.pick(*HABITS)
    way = o.pick("message", "email")
    send = (step("send", "send_message", ["recall"], outcome={"kind": "message", "to": p, "has": has},
                 to=p["first"], text=f"My {what}: {value}.") if way == "message" else
            step("send", "send_email", ["recall"], outcome={"kind": "email", "to": p, "has": has},
                 to=p["email"], subject=what, body=f"My {what}: {value}."))
    to = p["first"] if way == "message" else p["email"]
    return plan(
        o.pick(f"{p['first']} needs my {what}. I've told you it before. Send it to {to} as {'a message' if way == 'message' else 'an email'}.",
               f"{'Message' if way == 'message' else 'Email'} {to} my {what}. You should already know it from earlier."),
        [step("recall", "recall_memories", query=what), send], "Sent.", memories=[f"The user said: {fact}."])


@_soon("t_meeting_reminder", "memory")
def t_meeting_reminder(o):
    day, back = o.day(), o.pick(30, 60)
    o.clear(day)
    title, start = o.pick(*NEW_TITLES), o.pick("10:00", "11:00", "14:00", "15:30")
    o.event(title, day, start, 30)
    t = _hhmm(_mins(start) - back)
    return plan(
        o.pick(f"Remind me {'an hour' if back == 60 else 'half an hour'} before '{title}' on {day}, naming the meeting.",
               f"I want a reminder about '{title}' on {day}, {back} minutes before it starts. Mention it by name."),
        [step("look", "list_events", date=o.days[day]),
         step("remind", "set_reminder", ["look"],
              outcome={"kind": "reminder", "date": o.days[day], "time": t, "has": [title.split()[0].lower()]},
              text=title, date=o.days[day], time=t)], "Reminder set.")


# -------------------------------------------------------------- office files ---

def _deck(name, slides):
    return {"filename": name, "slides": [{"title": t, "bullets": [str(b)]} for t, b in slides]}


@_soon("t_deck_dictated", "office")
def t_deck_dictated(o):
    project, name = o.pick(*PROJECTS), _xlsx(o).replace(".xlsx", ".pptx")
    slides = [(r, o.rng.randrange(100, 2000)) for r in o.rng.sample(REGIONS, 1 + o.level)]
    points = "; ".join(f"{r}: {v} units" for r, v in slides)
    return plan(
        o.pick(f"Write a presentation {name} on {project} with a slide for each of these: {points}.",
               f"I need slides for {project}, saved as {name}. One per line item: {points}."),
        [step("deck", "create_presentation", outcome={"kind": "deck", "file": name, "slides": [[r, v] for r, v in slides]},
              **_deck(name, [(r, f"{v} units") for r, v in slides]))], "The slides are ready.")


@_soon("t_calendar_to_deck", "cross")
def t_calendar_to_deck(o):
    day, name = o.day(), _xlsx(o).replace(".xlsx", ".pptx")
    o.clear(day)
    slots = sorted(o.rng.sample(["09:00", "11:00", "13:00", "15:00"], 1 + o.level))
    rows = [(o.title(), s) for s in slots]
    for t, s in rows:
        o.event(t, day, s, 30)
    return plan(
        o.pick(f"Make {name} with one slide per meeting I have on {day}, showing its name and start time.",
               f"Turn {day}'s meetings into slides ({name}): one each, with the title and when it starts."),
        [step("look", "list_events", date=o.days[day]),
         step("deck", "create_presentation", ["look"],
              outcome={"kind": "deck", "file": name, "slides": [[t, {"time": s}] for t, s in rows]},
              **_deck(name, [(t, _twelve(s)) for t, s in rows]))], "Made the slides.")


@_soon("t_sheet_dictated", "office")
def t_sheet_dictated(o):
    p, name = o.person(), _xlsx(o)
    items, amounts = _table(o, 1 + o.level)
    said = ", ".join(f"{i} {a}" for i, a in zip(items, amounts))
    return plan(
        o.pick(f"Create {name} listing {said}, then email {p['email']} that it exists, naming the file.",
               f"Put these in a spreadsheet called {name}: {said}. Then email {p['email']} the file name."),
        [step("sheet", "create_spreadsheet", outcome={"kind": "sheet", "file": name, "has": [x for r in zip(items, amounts) for x in r]},
              filename=name, rows=[["Item", "Amount"]] + [[i, a] for i, a in zip(items, amounts)]),
         step("mail", "send_email", ["sheet"], soft=False, outcome={"kind": "email", "to": p, "has": [name]},
              to=p["email"], subject="New spreadsheet", body=f"I have made {name}.")], "Created and sent.")


@_soon("t_sheet_fact_to_memory", "office")
def t_sheet_fact_to_memory(o):
    name = _xlsx(o)
    items, amounts = _table(o, 2 + o.level)
    i = o.rng.randrange(len(items))
    o.files[name] = [["Item", "Budget"]] + [[a, b] for a, b in zip(items, amounts)]
    return plan(
        o.pick(f"Look up the {items[i]} budget in {name} and remember it for later.",
               f"Open {name} and save the {items[i]} figure to your long-term notes."),
        [step("open", "read_spreadsheet", filename=name),
         step("save", "save_memory", ["open"], outcome={"kind": "memory", "has": [items[i].lower(), amounts[i]]},
              fact=f"The {items[i]} budget is {amounts[i]}")], "Saved.")


@_soon("t_sheet_to_booking", "cross")
def t_sheet_to_booking(o):
    name, title, people = _xlsx(o), o.pick(*NEW_TITLES), [o.person() for _ in range(1 + o.level)]
    teams = o.rng.sample(REGIONS, len(people))
    o.files[name] = [["Region", "Contact"]] + [[t, p["email"]] for t, p in zip(teams, people)]
    k, day = o.rng.randrange(len(people)), o.day()
    start = o.free(day, 30)[0]
    return plan(
        o.pick(f"Book '{title}' on {day} at {_twelve(start)} for 30 minutes and invite the {teams[k]} contact listed in {name}.",
               f"{name} says who looks after {teams[k]}. Invite them to a half-hour '{title}' on {day} at {_twelve(start)}."),
        [step("open", "read_spreadsheet", filename=name),
         step("book", "add_event", ["open"], outcome=_exact("event", start, 30, title=title, date=o.days[day], attendee=people[k]),
              title=title, date=o.days[day], attendees=[people[k]["email"]], **_span(start, 30))], "Booked.")


# ------------------------------------------------------- the same tool twice ---

@_soon("t_book_two", "calendar")
def t_book_two(o):
    p, (a, b) = o.person(), o.rng.sample(NEW_TITLES, 2)
    one = o.day()
    two = o.day(one)
    x, y = o.free(one, 30)[0], o.free(two, 30)[0]
    return plan(
        o.pick(f"Add two half-hour meetings with {p['email']}: '{a}' on {one} at {_twelve(x)} and '{b}' on {two} at {_twelve(y)}.",
               f"Book '{a}' ({one}, {_twelve(x)}) and '{b}' ({two}, {_twelve(y)}), 30 minutes each, {p['email']} invited to both."),
        [step(k, "add_event", outcome=_exact("event", s, 30, title=t, date=o.days[d], attendee=p),
              title=t, date=o.days[d], attendees=[p["email"]], **_span(s, 30))
         for k, t, d, s in (("one", a, one, x), ("two", b, two, y))], "Both are booked.")


@_soon("t_remember_two", "memory")
def t_remember_two(o):
    (f1, h1, _), (f2, h2, _) = o.rng.sample(PREFS, 2)
    return plan(
        o.pick(f"Two separate things to remember: {f1}, and {f2}. Store them as two notes.",
               f"Save these as two memories. One: {f1}. Two: {f2}."),
        [step("one", "save_memory", outcome={"kind": "memory", "has": h1}, fact=f1),
         step("two", "save_memory", outcome={"kind": "memory", "has": h2}, fact=f2)], "Saved both.")
