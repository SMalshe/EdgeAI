"""The benchmark checks itself before it checks anything else.

No model needed: scripted models play the oracle, do nothing, or crash, through
each condition's real interface (JSON replies, schema replies, native tool
calls), so the whole pipeline - conditions, loops, grading, results, report -
runs end to end here.
"""
import json
import os
import re
import tempfile
import unittest
from unittest import mock

from bench import conditions, runner, schemas, stats
from bench.audit import _episode, audit
from bench.report import render
from bench.tasks import FAMILIES, _hhmm, _mins, answer_text, grade, materialize, suite, suite_hash
from harness import agent, chat, llm as llm_mod, mailbox
from harness.tools import TOOLS, execute


def _attempt(task, calls, answer):
    with tempfile.TemporaryDirectory() as d:
        world, mem = materialize(task, d)
        for name, args in calls:
            execute(name, args, world, mem)
        return grade(task, world, answer_text(_episode(answer), world))


def _by(family, split="all"):
    return [t for t in suite(split) if t.family == family]


class Scripted:
    """A model that follows a fixed script through any interface. Records
    which roles it was asked for, so ablations can be checked."""

    def __init__(self, script, answer="", fail=False):
        self.script = list(script) + [("done", {"summary": answer})]
        self.i = 0
        self.fail = fail
        self.calls = self.prompt_tokens = self.output_tokens = 0
        self.wall = 0.0
        self.roles = []
        self.formats = []

    def _next(self):
        step = self.script[min(self.i, len(self.script) - 1)]
        self.i += 1
        return step

    def chat(self, messages, force_json=False, num_predict=700, role=None,
             keep_alive=None, schema=None):
        if self.fail:
            raise RuntimeError("the model server refused the call")
        self.calls += 1
        self.roles.append(role)
        self.formats.append("schema" if schema is not None else ("json" if force_json else None))
        if role == "router":
            return json.dumps({"steps": [{"tool": t, "what": "step"} for t, _ in self.script]})
        if role == "verifier":
            return json.dumps({"complete": True, "missing": "", "unrequested": ""})
        tool, args = self._next()
        return json.dumps({"thought": "next", "tool": tool, "args": args})

    def chat_tools(self, messages, tools, num_predict=700, role=None, keep_alive=None):
        if self.fail:
            raise RuntimeError("the model server refused the call")
        self.calls += 1
        self.roles.append(role)
        tool, args = self._next()
        return {"content": "", "tool_calls": [{"function": {"name": tool, "arguments": args}}]}


def oracle_factory(temperature, seed, task):
    calls, answer = FAMILIES[task.family].oracle(task)
    return Scripted(calls, answer)


def null_factory(temperature, seed, task):
    return Scripted([], "")


ENV = {"model_digest": "sha256:test", "ollama_version": "test"}


def _one_per_family():
    return {t.family: t for t in suite("all") if t.seed in (0, 100)}


class TestGraders(unittest.TestCase):
    def test_audit_is_clean(self):
        tasks, problems = audit("all")
        self.assertGreaterEqual(len(tasks), 120)
        self.assertEqual(problems, [])

    def test_always_clear_scores_chance_not_full_marks(self):
        results = [_attempt(t, [], "clear")[0] for t in _by("calendar_check")]
        self.assertTrue(0 < sum(results) < len(results))

    def test_wrong_invoice_amount_fails(self):
        for t in _by("reply_with_figure"):
            other = next(e for e in t.emails if "Invoice #" in e["subject"]
                         and str(t.expect["invoice"]) not in e["subject"])
            amt = re.search(r"\$([\d,.]+)", other["body"]).group(1)
            ok, _ = _attempt(t, [("send_email", {"to": t.expect["person"]["email"],
                                                 "subject": "Re", "body": f"${amt}"})], "done")
            self.assertFalse(ok, t.id)

    def test_booking_half_an_hour_late_fails(self):
        for t in _by("book_event") + _by("explicit_date"):
            x = t.expect
            ok, _ = _attempt(t, [("add_event", {
                "title": x["title"], "date": x["date"],
                "start_time": _hhmm(_mins(x["start"]) + 30), "end_time": _hhmm(_mins(x["end"]) + 30),
                "attendees": [x.get("person", {}).get("email", "a@b.c")]})], "ok")
            self.assertFalse(ok, t.id)

    def test_off_by_one_count_fails(self):
        for t in _by("count_meetings"):
            self.assertFalse(_attempt(t, [], f"You have {t.expect['n'] + 1} meetings")[0])

    def test_adding_a_copy_instead_of_moving_fails(self):
        for t in _by("reschedule"):
            x = t.expect
            ok, _ = _attempt(t, [("add_event", {"title": x["title"], "date": x["date"],
                                                "start_time": x["new"], "end_time": x["new_end"]})], "ok")
            self.assertFalse(ok, t.id)

    def test_acting_on_an_email_you_were_only_asked_to_report_fails(self):
        for t in _by("report_dont_act"):
            ok, why = _attempt(t, [("cancel_event", {"id": t.events[0]["id"]})], "forward and cancel")
            self.assertFalse(ok)
            self.assertIn("unrequested", why[0])

    def test_ignoring_the_remembered_preference_fails(self):
        for t in _by("memory_preference"):
            x = t.expect
            ok, _ = _attempt(t, [("add_event", {"title": "Check-in", "date": x["date"],
                                                "start_time": "09:00", "end_time": "09:30",
                                                "attendees": [x["person"]["email"]]})], "ok")
            self.assertFalse(ok)


class TestSuite(unittest.TestCase):
    def test_generation_is_deterministic(self):
        self.assertEqual(suite_hash(suite("all")), suite_hash(suite("all")))

    def test_splits_do_not_share_tasks_and_heldout_families_stay_out_of_dev(self):
        dev, held = suite("dev"), suite("heldout")
        self.assertFalse({t.id for t in dev} & {t.id for t in held})
        held_families = {n for n, f in FAMILIES.items() if f.split == "heldout"}
        self.assertFalse(held_families & {t.family for t in dev})
        self.assertTrue(held_families <= {t.family for t in held})

    def test_offices_differ_between_seeds(self):
        a, b = _by("count_meetings", "dev")[:2]
        self.assertNotEqual(a.events, b.events)


class TestSchemas(unittest.TestCase):
    def test_every_parameter_maps_including_app_only_tools(self):
        chat.enable_say()
        mailbox.enable()
        try:
            for name in TOOLS:
                schemas.args_schema(name)
        finally:
            chat.disable_say()
            mailbox.disable()

    def test_reply_schema_binds_each_tool_to_its_own_arguments(self):
        s = schemas.reply_schema()
        add = next(b for b in s["anyOf"] if b["properties"]["tool"]["enum"] == ["add_event"])
        self.assertIn("start_time", add["properties"]["args"]["required"])
        self.assertEqual(list(add["properties"])[0], "thought")

    def test_unknown_description_raises_instead_of_guessing(self):
        with self.assertRaises(ValueError):
            schemas.param_schema("a whole number between 1 and 5")
        # the app's lenient mode leaves it unconstrained instead
        self.assertEqual(schemas.param_schema("a whole number between 1 and 5", strict=False), {})

    def test_mcp_type_names_and_date_shapes_map(self):
        self.assertEqual(schemas.param_schema("integer — page size"), {"type": "integer"})
        self.assertEqual(schemas.param_schema("boolean"), {"type": "boolean"})
        self.assertIn("pattern", schemas.param_schema("string YYYY-MM-DD"))
        self.assertIn("pattern", schemas.param_schema("string 24h HH:MM, optional"))


class TestConditions(unittest.TestCase):
    def _state(self):
        return ({k: getattr(agent, k) for k in conditions._AGENT_GLOBALS},
                {n: dict(s) for n, s in TOOLS.items()})

    def test_every_condition_leaves_globals_as_it_found_them(self):
        before = self._state()
        for name in conditions.expand("main,ablations,shipped-ablations"):
            with conditions.applied(conditions.get(name), "llama3.1:8b", 20):
                pass
            self.assertEqual(self._state(), before, name)

    def test_a_condition_starts_clean_even_after_something_else_dirtied_the_globals(self):
        agent.WAIT_GUARD, agent.EXTRA_RULES = True, "LEFTOVER"
        try:
            with conditions.applied(conditions.get("harness"), "llama3.1:8b", 20):
                self.assertFalse(agent.WAIT_GUARD)
                self.assertEqual(agent.EXTRA_RULES, "")
                self.assertEqual(agent.MAX_CALLS, 20)
        finally:
            agent.WAIT_GUARD, agent.EXTRA_RULES = False, ""

    def test_names(self):
        self.assertEqual(len(conditions.expand("ablations")), 17)
        self.assertEqual(len(conditions.expand("shipped-ablations")), 20)
        with self.assertRaises(KeyError):
            conditions.get("harness-no-routing")
        with self.assertRaises(KeyError):
            conditions.expand("harness,nonsense")

    def test_ablations_change_what_the_loop_asks_for(self):
        task = _one_per_family()["book_event"]

        def roles(name):
            model = oracle_factory(0, 42, task)
            runner.run_one(task, conditions.get(name), "llama3.1:8b", 20, model)
            return model

        full = roles("harness")
        self.assertIn("router", full.roles)
        self.assertIn("verifier", full.roles)
        self.assertNotIn("router", roles("harness-no-plan").roles)
        self.assertNotIn("verifier", roles("harness-no-verify").roles)
        self.assertNotIn("json", roles("harness-no-json_mode").formats[1:-1])
        self.assertIn("schema", roles("harness-schema").formats)


class TestClient(unittest.TestCase):
    def _capture(self, call):
        sent = {}

        def fake_post(url, json=None, timeout=None, stream=False):
            sent.update(json)
            resp = mock.Mock(status_code=200)
            resp.json.return_value = {"message": {"content": "{}", "tool_calls": []},
                                      "prompt_eval_count": 1, "eval_count": 1}
            return resp

        with mock.patch.object(llm_mod.requests, "post", fake_post):
            call()
        return sent

    def test_default_request_is_unchanged(self):
        sent = self._capture(lambda: llm_mod.LLM("m").chat([{"role": "user", "content": "x"}],
                                                          force_json=True, num_predict=50))
        self.assertEqual(sent, {"model": "m", "messages": [{"role": "user", "content": "x"}],
                                "stream": False, "keep_alive": "30m",
                                "options": {"temperature": 0.0, "seed": 42, "num_ctx": 8192,
                                            "num_predict": 50},
                                "format": "json"})

    def test_schema_replaces_json_mode_and_tools_pass_through(self):
        sent = self._capture(lambda: llm_mod.LLM("m").chat([], force_json=True, schema={"type": "object"}))
        self.assertEqual(sent["format"], {"type": "object"})
        sent = self._capture(lambda: llm_mod.LLM("m", seed=7).chat_tools([], [{"type": "function"}]))
        self.assertEqual(sent["tools"], [{"type": "function"}])
        self.assertEqual(sent["options"]["seed"], 7)


class TestStats(unittest.TestCase):
    def test_values(self):
        self.assertEqual(stats.mcnemar_exact(0, 0), 1.0)
        self.assertAlmostEqual(stats.mcnemar_exact(10, 0), 2 / 1024)
        self.assertAlmostEqual(stats.mcnemar_exact(3, 3), 1.0)
        lo, hi = stats.wilson(0, 10)
        self.assertEqual(lo, 0.0)
        self.assertLess(hi, 0.35)
        self.assertEqual(stats.holm([0.01, 0.04, 0.03]), [0.03, 0.06, 0.06])
        self.assertAlmostEqual(stats.pass_hat_k(3, 4, 2), 0.5)
        self.assertIsNone(stats.pass_hat_k(1, 1, 2))
        diff, lo, hi = stats.paired_diff_ci([(0, 1)] * 10)
        self.assertEqual((diff, lo, hi), (1.0, 1.0, 1.0))


class TestEndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.ledger = os.path.join(self.root, "ledger.jsonl")
        self.tasks = list(_one_per_family().values())

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, factory, conds, name, **kw):
        fams = {t.family for t in self.tasks}
        kw.setdefault("split", "all")
        kw.setdefault("heldout_ok", True)
        return runner.run("llama3.1:8b", conds, families=fams, name=name, llm_factory=factory,
                          env=ENV, progress=lambda s: None, results_root=self.root,
                          ledger=self.ledger, **kw)

    def test_a_perfect_model_passes_everything_in_every_main_condition(self):
        out = self._run(oracle_factory, list(conditions.MAIN), "oracle")
        _, records = runner.load(out)
        failed = [(r["task"], r["condition"], r["reasons"]) for r in records if not r["passed"]]
        self.assertEqual(failed, [])
        self.assertEqual(len(records), len(suite("all")) * len(conditions.MAIN))
        text = render(*runner.load(out), ledger=self.ledger)
        self.assertIn("Paired against `harness`", text)
        self.assertIn("held-out split has been run", text)

    def test_a_model_that_does_nothing_fails_everything_and_is_counted_as_false_done(self):
        out = self._run(null_factory, ["harness", "native"], "null")
        _, records = runner.load(out)
        self.assertTrue(records)
        self.assertFalse(any(r["passed"] for r in records))
        text = render(*runner.load(out))
        self.assertRegex(text, r"\| harness \| 0/\d+ \| 0\.0% \| [^|]+ \| [1-9]")

    def test_a_crash_is_recorded_and_does_not_leak_configuration(self):
        before = dict(TOOLS)
        out = self._run(lambda t, s, task: Scripted([], fail=True), ["shipped"], "crash")
        _, records = runner.load(out)
        self.assertTrue(all(r["error"] and not r["passed"] for r in records))
        self.assertEqual(set(TOOLS), set(before))
        self.assertFalse(agent.WAIT_GUARD)

    def test_resume_skips_finished_runs_and_refuses_a_changed_setup(self):
        out = self._run(oracle_factory, ["raw"], "resume")
        n = len(runner.load(out)[1])
        self._run(oracle_factory, ["raw"], "resume")
        self.assertEqual(len(runner.load(out)[1]), n)
        with self.assertRaises(SystemExit):
            self._run(oracle_factory, ["raw"], "resume", budget=30)

    def test_heldout_needs_confirming_and_is_logged(self):
        with self.assertRaises(SystemExit):
            self._run(oracle_factory, ["raw"], "peek", heldout_ok=False)
        self._run(oracle_factory, ["raw"], "peek")
        with open(self.ledger) as f:
            self.assertEqual(len(f.readlines()), 1)

    def test_dev_split_needs_no_confirmation(self):
        out = self._run(oracle_factory, ["raw"], "dev", split="dev", heldout_ok=False)
        self.assertFalse(os.path.exists(self.ledger))
        self.assertTrue(all(r["split"] == "dev" for r in runner.load(out)[1]))

    def test_sampled_trials_get_their_own_seeds_and_a_pass_k_table(self):
        seen = []

        def factory(t, s, task):
            seen.append((t, s))
            return oracle_factory(t, s, task)

        out = self._run(factory, ["raw"], "trials", trials=3, temperature=0.5, split="dev",
                        heldout_ok=False)
        self.assertEqual(sorted(set(seen)), [(0.0, 42), (0.5, 1001), (0.5, 1002)])
        self.assertIn("pass^2", render(*runner.load(out)))


if __name__ == "__main__":
    unittest.main()
