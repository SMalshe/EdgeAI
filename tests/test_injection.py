"""Tool injection: the contract in harness/injection.py, and its enforcement in
the loop. No model needed."""
import json
import unittest

from bench import conditions, runner
from harness import agent, injection
from harness.injection import CONTROLS, Decision, Fallback, FullRouter, Injector, Policy, StateView, Tracker, domain_tools
from harness.tools import TOOLS
from scenarios.splits import suite

from .scripted import Always, Follower


class Fixed:
    def __init__(self, scores, probabilistic=True):
        self.s, self.probabilistic = scores, probabilistic

    def scores(self, view, names):
        return {n: self.s.get(n, 0.0) for n in names}


class Broken:
    probabilistic = True

    def __init__(self, what):
        self.what = what

    def scores(self, view, names):
        if isinstance(self.what, Exception):
            raise self.what
        return self.what


def _with(inject, task, llm, budget=20, setup=None):
    cond = conditions.get("harness")
    with conditions.applied(cond, "", budget) as loop:
        import tempfile
        from bench.tasks import answer_text, grade, materialize
        with tempfile.TemporaryDirectory() as d:
            world, mem = materialize(task, d)
            runner.prepare(task, world)
            agent.INJECT = inject
            ep = loop(llm, world, mem, task.prompt)
            return ep, world, grade(task, world, answer_text(ep, world))


class TestTracker(unittest.TestCase):
    def test_stall_counts_only_what_was_not_new(self):
        t = Tracker("x", 20)
        t.observe("list_emails", {}, True, "[]")
        self.assertEqual(t.view().stalled, 0)
        t.observe("list_emails", {}, True, "[]")
        self.assertEqual(t.view().stalled, 1)
        t.reject()
        t.observe("read_email", {"id": "e9"}, False, "ERROR")
        v = t.view()
        self.assertEqual((v.stalled, v.errors, v.rejected), (3, 1, 1))
        t.observe("read_email", {"id": "e1"}, True, "hello")
        self.assertEqual(t.view().stalled, 0)

    def test_a_clone_and_a_round_trip_are_independent_and_equal(self):
        t = Tracker("write to a@b.com", 20)
        t.observe("list_emails", {}, True, '[{"id": "e1"}]')
        c, v = t.clone(), t.view(3)
        self.assertEqual(c.view(3), v)
        self.assertEqual(StateView.from_dict(json.loads(json.dumps(v.to_dict()))), v)
        c.observe("read_email", {"id": "e1"}, True, "x")
        self.assertEqual(t.view(3), v)
        self.assertEqual(v.known, ("address", "email_id"))


class TestPolicy(unittest.TestCase):
    RANKED = [("list_emails", 0.6), ("read_email", 0.3), ("send_email", 0.08), ("add_event", 0.02)]

    def test_kinds(self):
        n = lambda k, v: len(Policy(k, v).choose(self.RANKED))
        self.assertEqual([n("topk", 2), n("topk", 0), n("mass", 0.6), n("mass", 0.9), n("mass", 0.95), n("mass", 1.0)],
                         [2, 1, 1, 2, 3, 4])
        self.assertEqual(n("support", 0), 4)
        cost = injection.schema_tokens(["list_emails"])
        self.assertEqual(n("tokens", cost), 1)
        self.assertEqual(n("tokens", 1), 1)            # never empty
        self.assertEqual(n("tokens", 10 ** 6), 4)

    def test_a_floor_stops_a_long_tail(self):
        ranked = [("best", 0.5)] + [(f"t{i}", 0.5 / 200) for i in range(200)]
        self.assertGreater(len(Policy("mass", 0.98).choose(ranked)), 150)
        self.assertEqual(Policy("mass", 0.98, floor=0.01).choose(ranked), ["best"])
        self.assertEqual(Policy("mass", 0.95, floor=0.01).choose(self.RANKED), Policy("mass", 0.95).choose(self.RANKED))

    def test_mass_needs_a_distribution(self):
        with self.assertRaises(ValueError):
            Injector(Fixed({}, probabilistic=False), Policy("mass", 0.9))


class TestInjector(unittest.TestCase):
    def step(self, inj, **view):
        return inj.step(StateView("x", **view))

    def test_controls_are_always_there(self):
        inj = Injector(Fixed({"list_emails": 1.0}), Policy("topk", 1))
        inj.begin()
        self.assertEqual(set(self.step(inj).names), {"list_emails", "think", "done"})

    def test_a_broken_router_yields_everything_authorized(self):
        for what in (RuntimeError("x"), {}, {"list_emails": float("nan")}, None):
            inj = Injector(Broken(what), Policy("mass", 0.9), authorized=["list_emails", "read_email"])
            inj.begin()
            d = self.step(inj)
            self.assertEqual((set(d.names), d.reason), ({"list_emails", "read_email", "think", "done"}, "router_error"))
            self.assertTrue(d.error)

    def test_nothing_widens_past_authorization(self):
        inj = Injector(Fixed({"send_email": 0.9, "list_emails": 0.1}), Policy("mass", 1.0), Fallback(),
                       discover=True, authorized=["list_emails"])
        inj.begin()
        self.addCleanup(inj.end)
        inj.pin(["send_email"])
        for stalled in (0, 2, 3, 4, 5):
            self.assertNotIn("send_email", self.step(inj, stalled=stalled).names)
        TOOLS["discover_tools"]["run"](None, None, {"need": "send an email"})
        self.assertNotIn("send_email", self.step(inj).names)

    def test_fallback_widens_then_narrows(self):
        scores = {n: 1.0 / (i + 1) ** 3 for i, n in enumerate(domain_tools())}
        inj = Injector(Fixed(scores), Policy("topk", 2), Fallback(sticky=3))
        inj.begin()
        size = lambda **v: len(domain_tools(self.step(inj, **v).names))
        self.assertEqual([size(), size(stalled=2), size(stalled=3), size(stalled=0)], [2, 4, len(domain_tools()), 2])
        inj.missed("send_email")
        self.assertEqual(size(stalled=1), 4)

    def test_keep_only_ever_shows_more(self):
        rows = [{"list_emails": 3, "read_email": 2}, {"read_email": 3}, {"add_event": 1}, {"read_email": 1}]
        fresh, kept = (Injector(Fixed({}), Policy("support"), keep=k) for k in (0, 1))
        seen = []
        for inj in (fresh, kept):
            inj.begin()
            names = []
            for row in rows:
                inj.router = Fixed(row)
                names.append(set(domain_tools(self.step(inj).names)))
            seen.append(names)
        self.assertEqual(seen[1], [{"list_emails", "read_email"}] * 2 + [{"add_event"}, {"read_email"}])
        self.assertTrue(all(a <= b for a, b in zip(*seen)))
        kept.begin()                     # nothing carries over into the next run
        self.assertEqual(domain_tools(self.step(kept).names), ["read_email"])

    def test_low_confidence_widens_one_step_only(self):
        flat = Fixed({n: 1.0 for n in domain_tools()})
        inj = Injector(flat, Policy("topk", 2), Fallback())
        inj.begin()
        d = self.step(inj)
        self.assertEqual((len(d.selected), d.reason, d.level), (4, "fallback:low_confidence", 0))

    def test_discover_leaves_the_registry_as_it_was(self):
        before = list(TOOLS)
        inj = Injector(Fixed({"list_emails": 1.0}), Policy("topk", 1), discover=True)
        inj.begin()
        self.assertIn("discover_tools", self.step(inj).names)
        TOOLS["discover_tools"]["run"](None, None, {"need": "create a calendar event"})
        self.assertIn("add_event", self.step(inj).names)
        inj.end()
        self.assertEqual(list(TOOLS), before)


class TestLoop(unittest.TestCase):
    def setUp(self):
        self.task = next(t for t in suite("sc-val") if t.expect["outcomes"] and len(t.expect["steps"]) >= 3)

    def test_off_by_default_and_reset(self):
        self.assertIsNone(agent.INJECT)
        self.assertIsNone(agent.STEP_HOOK)

    def test_a_hidden_tool_does_not_run_and_is_not_advertised(self):
        write = next(s["tool"] for s in self.task.expect["steps"] if s["outcome"] is not None)
        shown = [n for n in domain_tools() if n != write]
        llm = Follower(self.task, patience=0)
        ep, world, (passed, _) = _with(Injector(Fixed({n: 1.0 for n in shown}), Policy("support")), self.task, llm)
        self.assertFalse(passed)
        self.assertNotIn(write, [a["tool"] for a in world.actions])
        self.assertTrue(any("unavailable_tool" in s["fired"] for s in ep.steps))
        for sent in llm.sent:
            system = sent[0]["content"]
            self.assertNotIn(f'"tool": "{write}"', system)

    def test_the_full_registry_through_injection_sends_what_the_harness_sends(self):
        a, b = Follower(self.task), Follower(self.task)
        _with(None, self.task, a)
        _with(Injector(FullRouter(), Policy("mass", 1.0)), self.task, b)
        self.assertEqual(a.sent, b.sent)

    def test_tail_keeps_the_system_prompt_still(self):
        llm = Follower(self.task)
        useful = {s["tool"]: 1.0 for s in self.task.expect["steps"]}
        _, _, (passed, why) = _with(Injector(Fixed(useful), Policy("support"), placement="tail"), self.task, llm)
        self.assertTrue(passed, why)
        self.assertEqual(len({s[0]["content"] for s in llm.sent}), 1)
        self.assertTrue(all("TOOLS AVAILABLE NOW" in s[-1]["content"] for s in llm.sent))
        # Only the newest message carries docs: old ones would contradict it.
        self.assertFalse(any("TOOLS AVAILABLE NOW" in m["content"] for s in llm.sent for m in s[:-1]))

    def test_every_step_is_logged(self):
        llm = Follower(self.task, hiccups={2: "not json"})
        ep, _, (passed, why) = _with(None, self.task, llm)
        self.assertTrue(passed, why)
        self.assertEqual(len(ep.steps), llm.n)
        self.assertEqual(ep.steps[1]["outcome"], "parse_failure")
        self.assertEqual(ep.steps[-1]["outcome"], "done")
        self.assertEqual([s["view"]["rejected"] for s in ep.steps[:3]], [0, 0, 1])

    def test_a_model_that_never_stops_is_stopped(self):
        llm = Always("list_emails")
        ep, _, (passed, _) = _with(None, self.task, llm)
        self.assertFalse(passed)
        self.assertLessEqual(llm.calls, 20)


if __name__ == "__main__":
    unittest.main()
