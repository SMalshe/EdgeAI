"""The scenario families. Each builds its facts, then asks for something that
depends on them, and says what must be true afterwards. See core.py for what
the pieces mean; scenarios/audit.py proves every one is solvable and strict.

Read the request before trusting a family: a requirement the evaluator checks
must be something the person actually asked for.
"""
from bench.tasks import CHORES, NEW_TITLES, REGIONS, VENDORS, _hhmm, _mins, _twelve

from .core import family, plan, step

PROJECTS = ["Northwind", "Bluebird", "Atlas", "Harbor", "Juniper", "Meridian"]
ITEMS = ["Travel", "Software", "Catering", "Hardware", "Training", "Rent", "Printing", "Insurance"]


def _span(start, length):
    return {"start_time": start, "end_time": _hhmm(_mins(start) + length)}


def _exact(kind, start, length, **kw):
    return {"kind": kind, "start": start, "end": _hhmm(_mins(start) + length), **kw}


def _xlsx(o):
    return o.pick("budget", "costs", "spend", "figures", "q3") + f"_{o.rng.randrange(10, 99)}.xlsx"


def _table(o, n, lo=200, hi=9000):
    names = o.rng.sample(ITEMS, n)
    return names, o.rng.sample(range(lo, hi), n)


# ------------------------------------------------------------------- email ---

@family("email_lookup", "email")
def email_lookup(o):
    p, topic = o.person(), o.pick("design review", "vendor demo", "budget meeting", "site visit")
    day, t = o.day(), o.pick("10:00", "14:00", "15:30")
    em = o.email(p, f"Re: {topic}", f"The {topic} has moved to {day} at {_twelve(t)}. {p['first']}")
    return plan(
        o.pick(f"When is the {topic} now, according to {p['first']}'s email?",
               f"{p['first']} wrote to me about the {topic}. What day and time did they say?",
               f"Check what {p['first']} said about the {topic} and tell me when it is."),
        [step("list", "list_emails"), step("read", "read_email", ["list"], id=em)],
        f"It is on {day} at {_twelve(t)}.",
        answer=[{"date": o.days[day]}, {"time": t}], answer_needs=["read"])


@family("email_summarize", "email")
def email_summarize(o):
    project, steps, facts = o.pick(*PROJECTS), [step("list", "list_emails")], []
    for i in range(1 + o.level):
        p, amount = o.person(), o.rng.randrange(1000, 90000, 50)
        em = o.email(p, f"{project}: my part", f"My share of {project} comes to ${amount:,}. {p['first']}")
        steps.append(step(f"read{i}", "read_email", ["list"], id=em))
        facts.append((p, amount))
    return plan(
        o.pick(f"Summarize the emails about {project}: who said what figure?",
               f"Several people emailed me their share of {project}. List each person and their amount.",
               f"Go through the {project} emails and give me everyone's number."),
        steps, "; ".join(f"{p['first']}: ${a:,}" for p, a in facts),
        answer=[x for p, a in facts for x in ({"person": p}, a)],
        answer_needs=[s["id"] for s in steps[1:]])


@family("email_reply_fact", "email")
def email_reply_fact(o):
    vendors = o.rng.sample(VENDORS, 2 + o.level)
    bills = [(v, o.rng.randrange(1000, 9999), o.money()) for v in vendors]
    mails = [o.email(f"billing@{v.lower()}.example", f"Invoice #{n} from {v}",
                     f"Invoice #{n}. Vendor: {v}. Amount due: ${a:,.2f}.") for v, n, a in bills]
    i, p = o.rng.randrange(len(bills)), o.person()
    ask = o.email(p, "Invoice question", f"What was the total on invoice #{bills[i][1]}? {p['first']}", newest=True)
    return plan(
        o.pick(f"Reply to {p['first']}'s question about the invoice.",
               f"{p['first']} emailed asking for an invoice total. Email them the answer.",
               f"Answer {p['first']}'s email about the invoice."),
        [step("list", "list_emails"), step("ask", "read_email", ["list"], id=ask),
         step("bill", "read_email", ["ask"], id=mails[i]),
         step("reply", "send_email", ["bill"], outcome={"kind": "email", "to": p, "has": [bills[i][2]]},
              to=p["email"], subject=f"Re: Invoice #{bills[i][1]}", body=f"The total was ${bills[i][2]:,.2f}.")],
        "Replied with the total.")


@family("email_conditional", "email")
def email_conditional(o):
    p, q, limit = o.person(), o.person(), o.pick(300, 500, 800)
    under = o.rng.random() < 0.5
    amount = o.money(50, limit - 10) if under else o.money(limit + 10, limit * 3)
    em = o.email(p, "Quote for the banners", f"Our quote for the banners is ${amount:,.2f}. {p['first']}")
    act = (step("approve", "send_email", ["read"], outcome={"kind": "email", "to": p, "has": ["approved"]},
                to=p["email"], subject="Re: Quote for the banners", body="Approved, please go ahead.")
           if under else
           step("ask", "send_message", ["read"], outcome={"kind": "message", "to": q, "has": [amount]},
                to=q["first"], text=f"The banner quote is ${amount:,.2f}. OK to go ahead?"))
    return plan(
        o.pick(f"Look at {p['first']}'s quote. If it is ${limit} or less, email {p['first']} that it is approved. "
               f"If it is more, don't reply; message {q['first']} the amount instead.",
               f"{p['first']} sent a quote. Up to ${limit}: email them the word 'approved'. Over that: send "
               f"{q['first']} a chat message with the amount, and nothing to {p['first']}."),
        [step("list", "list_emails"), step("read", "read_email", ["list"], id=em), act],
        "Done.")


@family("email_two_people", "email")
def email_two_people(o):
    src, a, b = o.person(), o.person(), o.person()
    code = f"{o.pick('KX', 'RV', 'TB')}{o.rng.randrange(1000, 9999)}"
    em = o.email(src, "Booking reference", f"The booking reference for the venue is {code}. {src['first']}")
    return plan(
        o.pick(f"Email the venue booking reference from {src['first']}'s message to both {a['first']} and {b['first']}, "
               f"separately. Their addresses are {a['email']} and {b['email']}.",
               f"{a['first']} ({a['email']}) and {b['first']} ({b['email']}) each need an email with the booking "
               f"reference {src['first']} sent me."),
        [step("list", "list_emails"), step("read", "read_email", ["list"], id=em)]
        + [step(f"send{i}", "send_email", ["read"], outcome={"kind": "email", "to": p, "has": [code]},
                to=p["email"], subject="Venue booking reference", body=f"The reference is {code}.")
           for i, p in enumerate((a, b))],
        "Sent to both.")


# ---------------------------------------------------------------- calendar ---

@family("cal_lookup", "calendar")
def cal_lookup(o):
    title, day = o.pick(*NEW_TITLES), o.day()
    start = o.pick(*(o.free(day, 30) or ["18:00"]))
    room = f"room {o.rng.randrange(1, 9)}{o.pick('A', 'B', 'C')}"
    o.event(title, day, start, 30, location=room)
    return plan(
        o.pick(f"What time is '{title}' on {day}, and where?", f"Where and when is my {title} on {day}?",
               f"Tell me the time and room of {title} on {day}."),
        [step("look", "list_events", date=o.days[day])], f"{title} is at {_twelve(start)} in {room}.",
        answer=[{"time": start}, room.split()[1]], answer_needs=["look"])


@family("cal_free_slot", "calendar")
def cal_free_slot(o):
    title, day = o.pick(*NEW_TITLES), o.day()
    o.clear(day, after="12:00")
    for s in o.rng.sample(["12:00", "13:00", "14:00", "15:00", "16:00", "17:00"], 2 + o.level):
        o.event(o.title(), day, s, 60)
    slot = o.free(day, 60, "12:00")[0]
    return plan(
        o.pick(f"Find a free hour on {day} afternoon (12:00 to 18:00) and put '{title}' in it.",
               f"Book an hour for '{title}' on {day} between noon and 6pm, whenever I'm free.",
               f"I need an hour for '{title}' {day} afternoon, before 6pm. Pick a free one and book it."),
        [step("look", "list_events", date=o.days[day]),
         step("book", "add_event", ["look"],
              outcome={"kind": "event", "title": title, "date": o.days[day], "length": 60, "window": ("12:00", "18:00")},
              title=title, date=o.days[day], **_span(slot, 60))],
        "Booked.")


@family("cal_conflict", "calendar")
def cal_conflict(o):
    day, a, b = o.day(), o.title(), o.title()
    o.clear(day)
    start = o.pick("09:00", "10:00")
    o.event(a, day, start, 60)
    ev = o.event(b, day, _hhmm(_mins(start) + 30), 60)
    for s in o.rng.sample(["13:00", "14:00", "15:00", "16:00"], o.level):
        o.event(o.title(), day, s, 60)
    slot = o.free(day, 60, "13:00")[0]
    return plan(
        o.pick(f"'{a}' and '{b}' overlap on {day}. Move '{b}' to a free hour between 1pm and 6pm that day.",
               f"I'm double-booked on {day}. Keep '{a}' where it is and move '{b}' to any free hour from 1pm to 6pm."),
        [step("look", "list_events", date=o.days[day]),
         step("move", "update_event", ["look"],
              outcome={"kind": "moved", "id": ev, "title": b, "date": o.days[day], "length": 60, "window": ("13:00", "18:00")},
              id=ev, **_span(slot, 60))],
        "Moved it.")


@family("cal_schedule_notify", "calendar")
def cal_schedule_notify(o):
    p, title, day = o.person(), o.pick(*NEW_TITLES), o.day()
    slot = o.free(day, 30)[0]
    text = f"'{title}' is at {_twelve(slot)}."
    return plan(
        o.pick(f"Book '{title}' with {p['first']} ({p['email']}) in my first free half hour from 9am on {day}, "
               f"and let {p['first']} know what time it is.",
               f"Put a 30-minute '{title}' with {p['first']} ({p['email']}) at the earliest free time on {day}, "
               f"starting from 9am. Then tell {p['first']} the time."),
        [step("look", "list_events", date=o.days[day]),
         step("book", "add_event", ["look"],
              outcome=_exact("event", slot, 30, title=title, date=o.days[day], attendee=p),
              title=title, date=o.days[day], attendees=[p["email"]], **_span(slot, 30)),
         step("tell", "send_message", ["book"], outcome={"kind": "notify", "to": p, "has": [{"time": slot}]},
              alts=[("send_email", {"to": p["email"], "subject": title, "body": text})],
              to=p["first"], text=text)],
        "Booked, and told them.")


@family("cal_clear_day", "calendar")
def cal_clear_day(o):
    day = o.day()
    o.clear(day)
    slots = o.rng.sample(["09:00", "10:00", "11:00", "13:00", "14:00", "15:00"], 2 + o.level)
    evs = [o.event(o.title(), day, s, 60) for s in slots]
    keep, rest = evs[0], evs[1:]
    return plan(
        o.pick(f"Cancel everything on my calendar on {day} except '{keep['title']}'.",
               f"Clear my {day}, but keep '{keep['title']}'.",
               f"I only want '{keep['title']}' on {day}. Cancel the rest of that day."),
        [step("look", "list_events", date=o.days[day])]
        + [step(f"cancel{i}", "cancel_event", ["look"], outcome={"kind": "cancelled", "id": e}, id=e)
           for i, e in enumerate(rest)],
        "Cleared.")


@family("cal_maybe_full", "calendar")
def cal_maybe_full(o):
    p, title, day, full = o.person(), o.pick(*NEW_TITLES), o.day(), o.rng.random() < 0.5
    o.clear(day, before="12:00")
    slots = ["09:00", "10:00", "11:00"]
    for s in slots if full else o.rng.sample(slots, 2):
        o.event(o.title(), day, s, 60)
    look = step("look", "list_events", date=o.days[day])
    if full:
        act = step("tell", "send_message", ["look"], outcome={"kind": "message", "to": p, "has": ["fully booked"]},
                   to=p["first"], text=f"My {day} morning is fully booked.")
    else:
        act = step("book", "add_event", ["look"],
                   outcome={"kind": "event", "title": title, "date": o.days[day], "length": 60,
                            "window": ("09:00", "12:00"), "attendee": p},
                   title=title, date=o.days[day], attendees=[p["email"]], **_span(o.free(day, 60, "09:00", "12:00")[0], 60))
    return plan(
        o.pick(f"Book an hour called '{title}' with {p['first']} ({p['email']}) on {day} between 9am and noon. If there is "
               f"no free hour, book nothing and message {p['first']} that my morning is fully booked.",
               f"See if I have a free hour {day} from 9 to 12. If so, book '{title}' with {p['first']} ({p['email']}). If not, "
               f"just send {p['first']} a message saying I'm fully booked that morning."),
        [look, act], "Done.", solvable=not full)


@family("cal_edit", "calendar")
def cal_edit(o):
    p, day, old, new = o.person(), o.day(), o.title(), o.pick(*NEW_TITLES)
    start = o.pick(*(o.free(day, 60) or ["18:00"]))
    ev = o.event(old, day, start, 60)
    return plan(
        o.pick(f"Rename '{old}' on {day} to '{new}' and add {p['first']} ({p['email']}) to it. Keep the time.",
               f"'{old}' on {day} should be called '{new}', with {p['email']} invited. Same time."),
        [step("look", "list_events", date=o.days[day]),
         step("edit", "update_event", ["look"],
              outcome=_exact("moved", start, 60, id=ev, title=new, date=o.days[day], attendee=p),
              id=ev, title=new, attendees=[p["email"]])],
        "Updated.")


# ------------------------------------------------------ memory / reminders ---

PREFS = [("I like window seats on flights", ["window"], "Which seat do I like on a flight?"),
         ("I am allergic to peanuts", ["peanut"], "Do I have any food allergies?"),
         ("my assistant's name is Rowan", ["rowan"], "What is my assistant called?"),
         ("I like reports as one-page summaries", ["one-page"], "How do I like reports laid out?"),
         ("I take my coffee without milk", ["milk"], "How do I take my coffee?"),
         ("the office door code is 4471", ["4471"], "What is the office door code?")]


@family("mem_save", "memory")
def mem_save(o):
    fact, has, _ = o.pick(*PREFS)
    return plan(
        o.pick(f"Remember that {fact}.", f"Please save this for the future: {fact}.",
               f"For next time, keep in mind that {fact}."),
        [step("save", "save_memory", outcome={"kind": "memory", "has": has}, fact=fact)], "I'll remember that.")


@family("mem_recall", "memory")
def mem_recall(o):
    chosen = o.rng.sample(PREFS, 1 + o.level)
    fact, has, ask = chosen[0]
    memories = [f"The user said: {f}." for f, _, _ in chosen]
    return plan(
        o.pick(ask, f"You should have this saved: {ask[0].lower()}{ask[1:]}", f"Check what you remember. {ask}"),
        [step("recall", "recall_memories", query=" ".join(ask.rstrip("?").split()[-3:]))],
        f"You told me {fact}.", answer=has, answer_needs=["recall"], memories=memories)


@family("mem_pref_schedule", "memory")
def mem_pref_schedule(o):
    p, day, earliest = o.person(), o.day(), o.pick("11:00", "13:00", "14:00")
    o.clear(day, before="11:00")
    slot = o.free(day, 30, earliest)[0]
    return plan(
        o.pick(f"Book a 30-minute check-in with {p['first']} ({p['email']}) on {day}, as early as my meeting "
               f"preference allows.",
               f"Find the earliest free half hour on {day} that respects my meeting hours, and book a check-in "
               f"with {p['first']} ({p['email']})."),
        [step("recall", "recall_memories", soft=True, query="meeting hours preference"),
         step("look", "list_events", date=o.days[day]),
         step("book", "add_event", ["recall", "look"],
              outcome=_exact("event", slot, 30, date=o.days[day], attendee=p),
              title=f"Check-in with {p['first']}", date=o.days[day], attendees=[p["email"]], **_span(slot, 30))],
        "Booked.", memories=[f"The user's meeting preference: no meetings before {earliest}."])


@family("mem_from_email", "memory")
def mem_from_email(o):
    p = o.person()
    what, has = o.pick(("reports as a PDF, never as slides", ["pdf"]), ("to be called on their mobile, 555-0142", ["555-0142"]),
                       ("updates on Fridays", ["friday"]), ("invoices sent to the Lisbon office", ["lisbon"]))
    em = o.email(p, "How I like to work", f"For future reference, I'd like {what}. {p['first']}")
    return plan(
        o.pick(f"{p['first']} emailed about how they like to work. Save their preference to memory.",
               f"Read {p['first']}'s email and remember the preference in it for next time."),
        [step("list", "list_emails"), step("read", "read_email", ["list"], id=em),
         step("save", "save_memory", ["read"], outcome={"kind": "memory", "has": has + [p["first"]]},
              fact=f"{p['first']} would like {what}.")], "Saved.")


@family("rem_from_email", "memory")
def rem_from_email(o):
    p, day, t = o.person(), o.day(), o.pick("08:30", "09:00", "16:00")
    chore, key = o.pick(*CHORES)
    em = o.email(p, "Deadline", f"Please {chore} by {day}. That is the last possible day. {p['first']}")
    return plan(
        o.pick(f"{p['first']} emailed me a deadline. Set a reminder for {_twelve(t)} on that day, saying what is due.",
               f"Remind me at {_twelve(t)} on the day {p['first']}'s deadline falls. The email says what it's about; "
               f"put that in the reminder."),
        [step("list", "list_emails"), step("read", "read_email", ["list"], id=em),
         step("remind", "set_reminder", ["read"],
              outcome={"kind": "reminder", "date": o.days[day], "time": t, "has": [key]},
              text=chore, date=o.days[day], time=t)], "Reminder set.")


# ------------------------------------------------------------------ office ---

@family("off_email_to_sheet", "office")
def off_email_to_sheet(o):
    vendors = o.rng.sample(VENDORS, 1 + o.level)
    bills = [(v, o.money(20, 600)) for v in vendors]
    mails = [o.email(f"receipts@{v.lower()}.example", f"Your {v} receipt", f"Vendor: {v}. Total paid: ${a:,.2f}.")
             for v, a in bills]
    name = _xlsx(o)
    rows = [["Vendor", "Amount"]] + [[v, a] for v, a in bills] + [["Total", f"=SUM(B2:B{len(bills) + 1})"]]
    return plan(
        o.pick(f"Put my receipt emails into a spreadsheet called {name}: vendor, amount, and a total.",
               f"Make {name} from the receipts in my inbox, one row per vendor with the amount, plus a total row."),
        [step("list", "list_emails")]
        + [step(f"read{i}", "read_email", ["list"], id=m) for i, m in enumerate(mails)]
        + [step("sheet", "create_spreadsheet", [f"read{i}" for i in range(len(mails))],
                outcome={"kind": "sheet", "file": name, "has": [x for b in bills for x in b],
                         "total": round(sum(a for _, a in bills), 2)}, filename=name, rows=rows)],
        "Made the sheet.")


@family("off_sheet_total", "office")
def off_sheet_total(o):
    name, (items, amounts) = _xlsx(o), _table(o, 2 + o.level)
    o.files[name] = [["Item", "Amount"]] + [[i, a] for i, a in zip(items, amounts)]
    top = amounts.index(max(amounts))
    return plan(
        o.pick(f"What is the total in {name}, and which item costs the most?",
               f"Open {name}. Tell me the sum of the amounts and the most expensive item.",
               f"Add up {name} for me and say which line is the biggest."),
        [step("open", "read_spreadsheet", filename=name)], f"The total is {sum(amounts)}; {items[top]} is the largest.",
        answer=[sum(amounts), items[top]], answer_needs=["open"])


@family("off_sheet_to_deck", "office")
def off_sheet_to_deck(o):
    name, regions = _xlsx(o), o.rng.sample(REGIONS, 1 + o.level)
    values = [o.rng.randrange(100, 2000) * 1000 for _ in regions]
    o.files[name] = [["Region", "Sales"]] + [[r, v] for r, v in zip(regions, values)]
    deck = name.replace(".xlsx", ".pptx")
    return plan(
        o.pick(f"Turn {name} into a deck called {deck}, one slide per region with its sales figure.",
               f"Make {deck} from {name}: a slide for each region, showing the region and its number."),
        [step("open", "read_spreadsheet", filename=name),
         step("deck", "create_presentation", ["open"],
              outcome={"kind": "deck", "file": deck, "slides": [[r, v] for r, v in zip(regions, values)]},
              filename=deck, slides=[{"title": r, "bullets": [f"${v:,}"]} for r, v in zip(regions, values)])],
        "Made the deck.")


@family("off_sheet_message", "office")
def off_sheet_message(o):
    p, name, (items, amounts) = o.person(), _xlsx(o), _table(o, 2 + o.level)
    o.files[name] = [["Item", "Amount"]] + [[i, a] for i, a in zip(items, amounts)]
    i = o.rng.randrange(len(items))
    return plan(
        o.pick(f"Message {p['first']} the {items[i]} figure from {name}.",
               f"{p['first']} wants to know what we spent on {items[i]}. It's in {name}. Send them a chat message."),
        [step("open", "read_spreadsheet", filename=name),
         step("tell", "send_message", ["open"], outcome={"kind": "message", "to": p, "has": [amounts[i]]},
              to=p["first"], text=f"{items[i]}: {amounts[i]}")], "Sent.")


# ------------------------------------------------------------ cross-domain ---

@family("x_costs_pipeline", "cross")
def x_costs_pipeline(o):
    p, project, name, day = o.person(), o.pick(*PROJECTS), _xlsx(o), o.day()
    items, amounts = _table(o, 1 + o.level)
    start = o.free(day, 60)[0]
    em = o.email(p, f"{project} costs", "Costs so far: " + "; ".join(f"{i} ${a:,}" for i, a in zip(items, amounts))
                 + f". {p['first']}")
    rows = [["Item", "Cost"]] + [[i, a] for i, a in zip(items, amounts)] + [["Total", f"=SUM(B2:B{len(items) + 1})"]]
    title, total = f"{project} cost review", sum(amounts)
    return plan(
        o.pick(f"{p['first']} emailed the {project} costs. Put them in {name} with a total, book '{title}' on {day} from "
               f"{_twelve(start)} to {_twelve(_hhmm(_mins(start) + 60))} with {p['first']} ({p['email']}), then email "
               f"{p['first']} the total.",
               f"Take the {project} costs from {p['first']}'s email and make {name}, including a total. Email {p['first']} "
               f"that total. Also book an hour with them ({p['email']}) called '{title}' on {day} at {_twelve(start)}."),
        [step("list", "list_emails"), step("read", "read_email", ["list"], id=em),
         step("sheet", "create_spreadsheet", ["read"],
              outcome={"kind": "sheet", "file": name, "has": [x for r in zip(items, amounts) for x in r], "total": total},
              filename=name, rows=rows),
         step("book", "add_event", outcome=_exact("event", start, 60, title=title, date=o.days[day], attendee=p),
              title=title, date=o.days[day], attendees=[p["email"]], **_span(start, 60)),
         step("mail", "send_email", ["read"], outcome={"kind": "email", "to": p, "has": [total]},
              to=p["email"], subject=f"{project} total", body=f"The total is ${total:,}.")],
        "All done.")


@family("x_budget_branch", "cross")
def x_budget_branch(o):
    p, name, day, (items, amounts) = o.person(), _xlsx(o), o.day(), _table(o, 2 + o.level, 100, 3000)
    o.files[name] = [["Item", "Amount"]] + [[i, a] for i, a in zip(items, amounts)]
    total, over = sum(amounts), o.rng.random() < 0.5
    limit = (total // 100) * 100 - 100 if over else (total // 100) * 100 + 200
    act = (step("tell", "send_message", ["open"], outcome={"kind": "message", "to": p, "has": [total]},
                to=p["first"], text=f"We are over budget: {total} in total.")
           if over else
           step("remind", "set_reminder", ["open"],
                outcome={"kind": "reminder", "date": o.days[day], "time": "09:00", "has": ["budget"]},
                text="Review the budget", date=o.days[day], time="09:00"))
    return plan(
        o.pick(f"Add up {name}. If the total is over {limit}, message {p['first']} the total. If not, just set me a "
               f"reminder to review the budget on {day} at 9am.",
               f"Is {name} over {limit} in total? If yes, send {p['first']} a message with the total. Otherwise remind me "
               f"on {day} at 9am to review the budget."),
        [step("open", "read_spreadsheet", filename=name), act], "Done.")


@family("x_move_from_email", "cross")
def x_move_from_email(o):
    p, day = o.person(), o.day()
    title = f"1:1 with {p['first']}"
    o.clear(day)
    ev = o.event(title, day, o.pick("09:00", "10:00", "11:00"), 30, [p])
    for s in o.rng.sample(["13:00", "14:00"], o.level - 1):
        o.event(o.title(), day, s, 60)
    new = o.pick("15:00", "16:00", "16:30")
    em = o.email(p, "Our 1:1", f"Could we move our 1:1 on {day} to {_twelve(new)}? Same length. {p['first']}", newest=True)
    return plan(
        o.pick(f"{p['first']} emailed asking to move our 1:1. Move it as they ask, and email them the new time to confirm.",
               f"Do what {p['first']}'s email about our 1:1 asks, then reply by email confirming the time."),
        [step("list", "list_emails"), step("read", "read_email", ["list"], id=em),
         step("look", "list_events", ["read"], date=o.days[day]),
         step("move", "update_event", ["look"], outcome=_exact("moved", new, 30, id=ev, title=title, date=o.days[day]),
              id=ev, **_span(new, 30)),
         step("confirm", "send_email", ["move"], outcome={"kind": "email", "to": p, "has": [{"time": new}]},
              to=p["email"], subject="Re: Our 1:1", body=f"Moved to {_twelve(new)}.")], "Moved and confirmed.")


@family("x_cancel_notify", "cross")
def x_cancel_notify(o):
    p, day, title = o.person(), o.day(), o.pick(*NEW_TITLES)
    ev = o.event(title, day, o.pick(*(o.free(day, 30) or ["18:00"])), 30, [p])
    return plan(
        o.pick(f"Cancel '{title}' on {day} and message {p['first']} that it's cancelled.",
               f"'{title}' on {day} is off. Take it out of my calendar and send {p['first']} a message saying it is cancelled."),
        [step("look", "list_events", date=o.days[day]),
         step("cancel", "cancel_event", ["look"], outcome={"kind": "cancelled", "id": ev}, id=ev),
         step("tell", "send_message", ["cancel"], outcome={"kind": "message", "to": p, "has": ["cancel"]},
              to=p["first"], text=f"'{title}' on {day} is cancelled.")], "Cancelled, and told them.")


@family("x_sheet_reminders", "cross")
def x_sheet_reminders(o):
    name, chores = f"todo_{o.rng.randrange(10, 99)}.xlsx", o.rng.sample(CHORES, 1 + o.level)
    dates = [o.days[o.day()] for _ in chores]
    o.files[name] = [["Task", "Due"]] + [[c, d] for (c, _), d in zip(chores, dates)]
    return plan(
        o.pick(f"Set a 9am reminder for every task in {name}, on its due date.",
               f"{name} lists tasks with due dates. Remind me of each one at 9am on the day it's due."),
        [step("open", "read_spreadsheet", filename=name)]
        + [step(f"remind{i}", "set_reminder", ["open"],
                outcome={"kind": "reminder", "date": d, "time": "09:00", "has": [k]}, text=c, date=d, time="09:00")
           for i, ((c, k), d) in enumerate(zip(chores, dates))], "All set.")


@family("x_deck_from_email", "cross")
def x_deck_from_email(o):
    p, regions = o.person(), o.rng.sample(REGIONS, 1 + o.level)
    values = [o.rng.randrange(100, 2000) * 1000 for _ in regions]
    deck = f"{o.pick('regions', 'sales', 'review')}_{o.rng.randrange(10, 99)}.pptx"
    em = o.email(p, "Slides please", f"Could you make a deck called {deck} with one slide per region? The figures are "
                 + "; ".join(f"{r}: ${v:,}" for r, v in zip(regions, values)) + f". {p['first']}", newest=True)
    text = f"{deck} is ready."
    return plan(
        o.pick(f"Make the deck {p['first']} asks for in their email, then tell {p['first']} that it's ready, by file name.",
               f"{p['first']} emailed asking for slides. Build them, and let {p['first']} know the name of the file when done."),
        [step("list", "list_emails"), step("read", "read_email", ["list"], id=em),
         step("deck", "create_presentation", ["read"],
              outcome={"kind": "deck", "file": deck, "slides": [[r, v] for r, v in zip(regions, values)]},
              filename=deck, slides=[{"title": r, "bullets": [f"${v:,}"]} for r, v in zip(regions, values)]),
         step("tell", "send_message", ["deck"], outcome={"kind": "notify", "to": p, "has": [deck]},
              alts=[("send_email", {"to": p["email"], "subject": "Slides", "body": text})],
              to=p["first"], text=text)], "Built it and told them.")


@family("x_two_proposals", "cross")
def x_two_proposals(o):
    """Two proposed times, and the calendar decides: one is free, or neither is."""
    p, day, title = o.person(), o.day(), o.pick("review", "planning session", "walkthrough")
    o.clear(day)
    a, b = o.pick(("10:00", "14:00"), ("09:00", "15:00"), ("11:00", "16:00"))
    neither = o.rng.random() < 0.25
    good = o.pick(a, b)
    for s in (a, b) if neither else ([b] if good == a else [a]):
        o.event(o.title(), day, s, 60)
    em = o.email(p, f"Our {title}", f"For the one-hour {title} on {o.say_day(day)}, I can do {_twelve(a)} or {_twelve(b)}. "
                 f"{p['first']}", newest=True)
    steps = [step("list", "list_emails"), step("read", "read_email", ["list"], id=em),
             step("look", "list_events", ["read"], date=o.days[day])]
    if neither:
        text = "Sorry, neither time works for me."
        steps.append(step("tell", "send_message", ["look"], outcome={"kind": "message", "to": p, "has": ["neither"]},
                          to=p["first"], text=text))
    else:
        name = f"{title.capitalize()} with {p['first']}"
        steps += [step("book", "add_event", ["look"],
                       outcome=_exact("event", good, 60, date=o.days[day], attendee=p),
                       title=name, date=o.days[day], attendees=[p["email"]], **_span(good, 60)),
                  step("tell", "send_message", ["book"], outcome={"kind": "message", "to": p, "has": [{"time": good}]},
                       to=p["first"], text=f"Booked for {_twelve(good)}.")]
    return plan(
        o.pick(f"{p['first']} suggested two times for our {title}. Book the hour I'm free for with {p['first']} ({p['email']}), "
               f"and message them the time. If I can't do either, book nothing and message them that neither works.",
               f"Schedule the {title} {p['first']} emailed about at whichever suggested time is free, inviting {p['email']}, and "
               f"send {p['first']} a message with the time. If both clash, only message them that neither time works."),
        steps, "Done.", solvable=not neither)
