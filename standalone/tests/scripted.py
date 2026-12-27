"""Scripted models for the plan 7 tests. No model server is involved."""
import json

from bench.cost import Player
from scenarios.core import FAMILIES
from bench.tasks import FAMILIES as BENCH_FAMILIES


class Follower(Player):
    """Plays the reference run, and asks again when a tool was out of view.
    `hiccups`: {driver call number: raw reply} sent instead, once each."""
    model = "follower"
    last_timing = None

    def __init__(self, task, hiccups=None, patience=3):
        fam = FAMILIES.get(task.family) or BENCH_FAMILIES[task.family]
        super().__init__(*fam.oracle(task))
        self.hiccups, self.patience, self.n, self.sent = dict(hiccups or {}), patience, 0, []

    def chat(self, messages, role=None, **kw):
        if role not in ("router", "verifier"):
            self.sent.append([dict(m) for m in messages])
            self.n += 1
            if self.n in self.hiccups:
                return self._count(messages, self.hiccups.pop(self.n))
            if messages[-1]["content"].startswith("NOT AVAILABLE") and self.patience:
                self.patience -= 1
                self.i -= 1
        return super().chat(messages, role=role, **kw)


class Always(Player):
    """Gives the same reply for ever, whatever happens."""
    model = "always"
    last_timing = None

    def __init__(self, tool, args=None, model="always"):
        super().__init__([], "")
        self.model, self.reply = model, json.dumps({"thought": "again", "tool": tool, "args": args or {}})

    def chat(self, messages, role=None, **kw):
        return super().chat(messages, role=role, **kw) if role in ("router", "verifier") else self._count(messages, self.reply)


def fingerprint_player(script, answer, messy):
    """A Player that hashes everything it is sent."""
    import hashlib

    class Recording(Player):
        def __init__(self):
            super().__init__(script, answer)
            self.h, self.n = hashlib.sha256(), 0

        def _count(self, sent, reply):
            self.h.update(json.dumps(sent, sort_keys=True, ensure_ascii=False).encode())
            return super()._count(sent, reply)

        def chat(self, messages, role=None, **kw):
            self.n += 1
            self.h.update(repr((role, kw.get("force_json"), kw.get("num_predict"),
                                json.dumps(kw.get("schema"), sort_keys=True))).encode())
            if messy and role == "driver" and self.n % 3 == 0:
                bad = ["not json", '{"tool":"nope","args":{}}', '{"tool":"list_events","args":{}}',
                       '{"tool":"send_message","args":{"to":"zed","text":"hi"}}'][(self.n // 3) % 4]
                return self._count(messages, bad)
            return super().chat(messages, role=role, **kw)
    return Recording()
