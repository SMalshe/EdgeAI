"""Recovery, counterfactuals, outcome models, escalation, paraphrases and the
error classifier, all with scripted models."""
import importlib.util
import json
import os
import random
import tempfile
import unittest
from unittest import mock

from bench import conditions, firsterror, runner
from bench.report import render
from harness import agent
from harness.injection import StateView, domain_tools
from routing import data, recovery
from routing.escalate import Escalator, Rules
from scenarios import paraphrase as para
from scenarios.splits import suite

from .scripted import Always, Follower

TORCH = importlib.util.find_spec("torch") is not None
WRITING = [t for t in suite("sc-val") if t.expect["outcomes"] and len(t.expect["steps"]) >= 3]


def _stuck(task):
    """Starts right, then repeats itself until the budget is gone."""
    f = Follower(task)
    f.script = f.script[:1] * 30
    return f


class TestRecovery(unittest.TestCase):
    def test_a_snapshot_resumes_from_the_identical_state(self):
        task = WRITING[0]
        with tempfile.TemporaryDirectory() as root:
            llm = Follower(task)
            rec, transcript, shots = recovery.capture(task, "harness", "", 20, llm, root)
            self.assertTrue(rec["passed"], rec["reasons"])
            self.assertEqual(len(shots), len(transcript["steps"]))
            self.assertIsNone(agent.STEP_HOOK)
            for k, shot in enumerate(shots):
                rest = Follower(task)
                rest.i = k
                before = json.dumps(shot.world, default=str)
                result, _ = recovery.continue_from(shot, rest)
                self.assertTrue(result["passed"], (k, result["reasons"]))
                self.assertEqual(rest.sent[0], llm.sent[k])       # the very same request
                self.assertEqual(json.dumps(shot.world, default=str), before)

    def test_only_verified_recoveries_are_kept(self):
        good, counts = recovery.collect(WRITING[:3], ("small", _stuck), ("big", _teacher), progress=lambda *_: None)
        self.assertEqual(counts["small-model runs"], 3)
        self.assertTrue(good)
        self.assertTrue(all(r["source"] == "recovery" and r["split"] == "sc-val" for r in good))
        bad, counts = recovery.collect(WRITING[:3], ("small", _stuck), ("big", _stuck), progress=lambda *_: None)
        self.assertEqual(bad, [])
        self.assertTrue(counts["teacher failed too"])

    def test_test_families_cannot_be_collected_from(self):
        for split in ("sc-test", "sc-seen", "sc-cal"):
            with self.assertRaises(SystemExit):
                recovery.collect(suite(split)[:1], ("s", _stuck), ("b", _teacher))

    def test_arms_start_from_one_state(self):
        task = WRITING[0]
        with tempfile.TemporaryDirectory() as root:
            rec, transcript, shots = recovery.capture(task, "harness", "", 20, _stuck(task), root)
            picked = recovery.hard_states(rec, transcript, shots, 1)
            rows = recovery.counterfactual(picked, {
                "right": ("harness", "big", lambda t, s: _teacher(task)),
                "stuck": ("inject-oracle", "small", lambda t, s: Always("list_emails"))}, repeats=2, progress=lambda *_: None)
        self.assertEqual([r["passed"] for r in rows], [True, False] * 2)
        self.assertEqual(len({json.dumps(r["view"]) for r in rows}), 1)
        self.assertIsNone(rows[0]["tools"])
        self.assertIsNotNone(rows[1]["tools"])


def _teacher(task):
    """Picks up wherever it is asked to: skips what has been done already."""
    class Teacher(Follower):
        def chat(self, messages, role=None, **kw):
            if self.n == 0 and role not in ("router", "verifier"):
                said = [m["content"] for m in messages if m["role"] == "assistant"]
                while len(self.script) > 1 and any(
                        json.dumps(self.script[0][1], ensure_ascii=False) in s and f'"{self.script[0][0]}"' in s for s in said):
                    self.script.pop(0)
            return super().chat(messages, role=role, **kw)
    return Teacher(task)


class TestTraces(unittest.TestCase):
    def run_bench(self, root, split, name, factory):
        return runner.run("m", ["harness"], split=split, name=name, limit=6, env={}, results_root=root, heldout_ok=True,
                          ledger=os.path.join(root, "ledger"), progress=lambda *_: None,
                          llm_factory=lambda t, s, task: factory(task))

    def test_passed_runs_become_data_and_final_splits_never_do(self):
        with tempfile.TemporaryDirectory() as root:
            recs, counts = data.from_traces(self.run_bench(root, "sc-train", "good", Follower))
            self.assertEqual(counts["used runs"], 6)
            self.assertEqual({r["source"] for r in recs}, {"teacher"})
            recs, _ = data.from_traces(self.run_bench(root, "sc-train", "bad", _stuck))
            self.assertEqual(recs, [])
            for split in ("sc-test", "sc-seen", "sc-cal"):
                with self.assertRaises(SystemExit):
                    data.from_traces(self.run_bench(root, split, split, Follower))

    def test_the_report_covers_injection(self):
        with tempfile.TemporaryDirectory() as root:
            out = runner.run("m", ["harness", "inject-oracle", "inject-random"], split="sc-val", limit=8, env={}, trials=2,
                             results_root=root, progress=lambda *_: None, llm_factory=lambda t, s, task: Follower(task))
            text = render(*runner.load(out))
        for part in ("## sc-val split", "### Tools in view", "### First error that stuck", "### All trials together",
                     "missing_tool"):
            self.assertIn(part, text)

    def test_the_final_splits_need_a_yes(self):
        with tempfile.TemporaryDirectory() as root, self.assertRaises(SystemExit):
            runner.run("m", ["harness"], split="sc-test", env={}, results_root=root, llm_factory=None)


class TestFirstError(unittest.TestCase):
    def category(self, llm, condition="harness", task=WRITING[0]):
        rec, _ = runner.run_one(task, conditions.get(condition), "", 20, llm)
        return (rec["first_error"] or {}).get("category")

    def test_each_kind(self):
        task = WRITING[0]
        quits = Follower(task)
        quits.script = [("done", {"summary": "All done."})]
        self.assertIsNone(self.category(Follower(task)))
        self.assertEqual(self.category(quits), "premature")
        self.assertEqual(self.category(_stuck(task)), "looping")
        self.assertEqual(self.category(Always("make_coffee")), "wrong_tool")
        bad = Always("x")
        bad.reply = "I would rather talk about it"
        self.assertEqual(self.category(bad), "syntax")
        extra = Follower(task)
        extra.script.insert(-1, ("send_email", {"to": "zelda@corp.com", "subject": "Hi", "body": "Hello"}))
        self.assertEqual(self.category(extra), "side_effect")
        with mock.patch.object(Follower, "chat", side_effect=RuntimeError("down")):
            self.assertEqual(self.category(Follower(task)), "infrastructure")


class TestEscalation(unittest.TestCase):
    def play(self, mode, task=WRITING[0]):
        big = _teacher(task)
        big.model = "big"
        llm = Escalator(Always("list_emails", model="small"), big, Rules(mode=mode))
        rec, _ = runner.run_one(task, conditions.get("harness"), "", 20, llm)
        return rec, llm

    def test_a_stuck_run_is_handed_over(self):
        rec, llm = self.play("permanent")
        self.assertTrue(rec["passed"], rec["reasons"])
        self.assertEqual([s["to"] for s in rec["switches"]], ["big"])
        self.assertEqual(sum(rec["calls_by_model"].values()), rec["calls"])

    def test_control_comes_back_and_the_switching_ends(self):
        for mode in ("step", "until_progress"):
            _, llm = self.play(mode)
            self.assertEqual([s["to"] for s in llm.switches][:2], ["big", "small"])
            self.assertLessEqual(len(llm.switches), Rules().max_switches)

    def test_a_run_going_well_never_escalates(self):
        task = WRITING[0]
        llm = Escalator(Follower(task), Always("x", model="big"))
        self.assertTrue(runner.run_one(task, conditions.get("harness"), "", 20, llm)[0]["passed"])
        self.assertEqual(llm.switches, [])


@unittest.skipUnless(TORCH, "torch is not installed")
class TestOutcome(unittest.TestCase):
    def rows(self):
        # Truth: big always works; small works only when read_email is in view.
        rng, out = random.Random(0), []
        for i in range(60):
            v = StateView(f"task {i}", 3, 20, (("list_emails", True),)).to_dict()
            for model in ("small", "big"):
                for _ in range(3):
                    tools = rng.sample(domain_tools(), 5)
                    out.append({"scenario_id": f"s{i}", "view": v, "model": model, "tools": tools,
                                "passed": model == "big" or "read_email" in tools})
        return out

    def test_it_learns_what_the_choice_caused(self):
        from routing import outcome
        m, log = outcome.fit(self.rows(), epochs=200, lr=1e-2)
        self.assertLess(log["brier"], log["brier_of_always_guessing_the_mean"])
        v = StateView("task 1", 3, 20, (("list_emails", True),))
        good, bad = ("read_email", "add_event"), ("add_event", "send_email")
        C = outcome.Candidate
        self.assertGreater(m.escalation_gain(v, "small", "big", bad), m.escalation_gain(v, "small", "big", good))
        cheap = [C("small", good, 1.0), C("big", good, 10.0)]
        self.assertEqual(m.choose(v, cheap, price=0.05)[0].model, "small")
        hard = [C("small", bad, 1.0), C("big", bad, 10.0)]
        self.assertEqual(m.choose(v, hard, price=0.0)[0].model, "big")

    def test_it_refuses_data_with_nothing_in_it(self):
        from routing import outcome
        with self.assertRaises(ValueError):
            outcome.fit([dict(r, passed=True) for r in self.rows()])
        with self.assertRaises(ValueError):
            outcome.fit(self.rows()[:6])

    def test_candidates_end_with_the_full_registry(self):
        from routing import outcome
        sets = outcome.candidate_sets(domain_tools())
        self.assertEqual(sets[-1][0], tuple(domain_tools()))
        self.assertEqual([c for _, c in sets], sorted(c for _, c in sets))


class TestParaphrase(unittest.TestCase):
    ASK = "Move the 'Design Review' on Friday to 3pm and email dana@corp.com, but only if Priya is free."

    def test_what_counts_as_the_same_request(self):
        same = "Could you shift 'Design Review' on Friday to 3pm, then email dana@corp.com? Only if Priya is free."
        self.assertTrue(para.faithful(self.ASK, same, ["Priya"]))
        for bad in (same.replace("3pm", "4pm"), same.replace("dana@corp.com", "Dana"), same.replace("Only if Priya is free.", ""),
                    same.replace("Friday", "Monday"), same + " Also ping bob@corp.com.", "", self.ASK * 4):
            self.assertFalse(para.faithful(self.ASK, bad, ["Priya"]), bad)

    def test_only_faithful_rewordings_come_back(self):
        task = WRITING[0]

        class Reworder:
            n = 0

            def chat(self, messages, **kw):
                self.n += 1
                return ["not json", json.dumps({"request": "Do something else"}),
                        json.dumps({"request": "Please, " + task.prompt}), json.dumps({"request": task.prompt})][(self.n - 1) % 4]
        self.assertEqual(para.paraphrase(Reworder(), task, 2), ["Please, " + task.prompt])


if __name__ == "__main__":
    unittest.main()
