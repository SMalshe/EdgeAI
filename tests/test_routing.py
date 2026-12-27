"""The routing data, routers and offline measurements (routing/). No language
model; the training tests need torch and are skipped without it."""
import importlib.util
import json
import os
import tempfile
import unittest

import numpy as np

from bench import conditions
from harness.injection import Policy, StateView, domain_tools
from harness.tools import TOOLS
from routing import data, distractors, evaluate as ev, live, routers, status
from routing.features import Featurizer
from scenarios.core import make

TORCH = importlib.util.find_spec("torch") is not None
VIEW = {"request", "step", "budget", "history", "latest_observation", "errors", "rejected", "stalled", "known"}


def setUpModule():
    global TRAIN, VAL
    TRAIN, VAL = (data.programmatic(s, n, clean=1, perturbed=1) for s, n in (("sc-train", 3), ("sc-val", 2)))


class TestData(unittest.TestCase):
    def test_a_view_holds_only_what_the_model_could_know(self):
        for r in TRAIN:
            self.assertEqual(set(r["view"]), VIEW)
        # The answer key and the scenario's bookkeeping stay out of the features.
        text = json.dumps([r["view"] for r in TRAIN])
        for name in {r["family"] for r in TRAIN}:
            self.assertNotIn(name, text)

    def test_the_target_is_never_already_in_the_history(self):
        first = [r for r in TRAIN if r["step"] == 1 and r["source"] == "programmatic"]
        self.assertTrue(first)
        self.assertTrue(all(r["view"]["history"] == [] and r["view"]["latest_observation"] == "" for r in first))

    def test_controls_are_never_targets(self):
        self.assertFalse({r["target_tool"] for r in TRAIN} - set(domain_tools()))

    def test_negatives_never_contradict_the_labels(self):
        for r in TRAIN + VAL:
            self.assertFalse(set(r["negatives"]) & {r["target_tool"], *r["verified_alternatives"]})

    def test_rollouts_repeat_exactly(self):
        t = make("cal_edit", 1, "sc-train")
        self.assertEqual(data.rollout(t, 0, 0.3), data.rollout(t, 0, 0.3))

    def test_leaks_are_refused(self):
        data.check_disjoint({"sc-train": TRAIN, "sc-val": VAL})
        with self.assertRaises(AssertionError):
            data.check_disjoint({"sc-train": TRAIN, "sc-val": TRAIN[:1]})
        with self.assertRaises(AssertionError):       # same family, other scenario
            data.check_disjoint({"sc-train": TRAIN, "sc-test": [dict(TRAIN[0], scenario_id="other")]})

    def test_the_vocabulary_comes_from_training_only(self):
        f = Featurizer(domain_tools()).fit(ev.views_of(TRAIN), [r["scenario_id"] for r in TRAIN])
        before = f.transform(ev.views_of(TRAIN[:3]))
        f.transform(ev.views_of(VAL))
        self.assertTrue(np.array_equal(before, f.transform(ev.views_of(TRAIN[:3]))))


class TestRouters(unittest.TestCase):
    def check(self, router):
        views, names = ev.views_of(VAL[:40]), domain_tools()
        many = router.many(views, names)
        for v, scores in zip(views, many):
            one = router.scores(v, names)
            self.assertEqual(set(one), set(scores))
            for n in one:
                self.assertAlmostEqual(one[n], scores[n], places=4)
            if router.probabilistic:
                self.assertAlmostEqual(sum(scores.values()), 1.0, places=4)
        with tempfile.TemporaryDirectory() as d:
            router.save(d)
            again = routers.load(d)
            self.assertEqual({n: round(s, 5) for n, s in again.scores(views[0], names).items()},
                             {n: round(s, 5) for n, s in router.scores(views[0], names).items()})

    def test_counted(self):
        for kind in (routers.Frequent, routers.Markov):
            self.check(kind.fit(TRAIN, domain_tools()))

    @unittest.skipUnless(TORCH, "torch is not installed")
    def test_trained(self):
        from routing import train
        names = domain_tools()
        for hidden, loss in (((), "next"), ((), "multi"), ((16,), "next")):
            r, log = train.fit(TRAIN, VAL, names, hidden=hidden, loss=loss, epochs=4)
            self.check(r)
            again, _ = train.fit(TRAIN, VAL, names, hidden=hidden, loss=loss, epochs=4)
            self.assertTrue(all(np.array_equal(a[0], b[0]) for a, b in zip(r.layers, again.layers)))
        r, _, (records, S) = train.fit_pair(TRAIN, names, folds=3, epochs=4)
        self.assertEqual((len(r.members), S.shape), (3, (len(TRAIN), len(names))))
        p = ev.calibrate_left_out(r, (records, S), 0.98)
        self.assertTrue(0 < p.value <= 0.999 and 0 <= p.floor < 1)
        self.check(r)

    def test_retrieval_reads_a_tool_it_never_saw(self):
        spec = {"desc": "Translate a document into French.", "params": {}, "example": {}, "run": None}
        with conditions.applied(conditions.get("harness"), "", 20):
            TOOLS["translate_document"] = spec
            for r in (routers.Keyword(), routers.BM25()):
                s = r.scores(StateView("translate this document into French"), domain_tools())
                if r.kind == "bm25":
                    self.assertEqual(max(s, key=s.get), "translate_document")
        self.assertNotIn("translate_document", TOOLS)


class TestMeasurement(unittest.TestCase):
    class Perfect:
        probabilistic, kind = True, "perfect"

        def many(self, views, names):
            by = {json.dumps(r["view"], sort_keys=True): r["target_tool"] for r in VAL}
            out = []
            for v in views:
                t = by[json.dumps(v.to_dict(), sort_keys=True)]
                out.append({n: 0.9 if n == t else 0.1 / (len(names) - 1) for n in names})
            return out

    def test_a_perfect_router_scores_perfectly_and_a_silent_one_does_not(self):
        one = [r for r in VAL if r["source"] == "programmatic"]
        m = ev.ranking(self.Perfect(), one)
        self.assertGreaterEqual(m["acceptable_first"][0], 0.99)
        i = ev.injection(self.Perfect(), one, Policy("topk", 1))
        self.assertGreaterEqual(i["covers_acceptable"][0], 0.99)
        self.assertEqual(i["tools_shown"], 1)

    def test_reused_scores_change_nothing(self):
        r = routers.Markov.fit(TRAIN, domain_tools())
        t = ev.score_table(r, VAL)
        self.assertEqual(ev.ranking(r, VAL), ev.ranking(r, VAL, scored=t))
        self.assertEqual(ev.injection(r, VAL, Policy("topk", 3)), ev.injection(r, VAL, Policy("topk", 3), scored=t))

    def test_an_interval_over_scenarios_is_wider_than_one_over_rows(self):
        values = [1] * 50 + [0] * 50
        lo, hi = ev.cluster_ci(values, [i // 25 for i in range(100)])[1:]
        lo2, hi2 = ev.cluster_ci(values, list(range(100)))[1:]
        self.assertGreater(hi - lo, hi2 - lo2)


class TestDistractors(unittest.TestCase):
    def test_sizes_nest_and_the_registry_is_restored(self):
        before, last = list(TOOLS), set()
        for size in distractors.SIZES:
            with conditions.applied(conditions.get(f"harness#{size}"), "", 20):
                now = set(domain_tools())
                self.assertEqual(len(now), size)
                self.assertLessEqual(last, now)
                self.assertEqual(list(TOOLS)[-1], "done")
                last = now
            self.assertEqual(list(TOOLS), before)


class TestNames(unittest.TestCase):
    def test_a_name_says_what_runs(self):
        i = live.build("inject-keyword@k3+fallback+tail")
        self.assertEqual((i.policy.kind, i.policy.value, i.placement), ("topk", 3, "tail"))
        self.assertIsNotNone(i.fallback)
        self.assertEqual(live.policy_of("p95", routers.Frequent.fit(TRAIN, domain_tools())).value, 0.95)

    def test_mistakes_fail_before_a_run_does(self):
        for bad in ("inject-keyword@p95", "inject-keyword@x5", "inject-keyword+turbo", "inject-oracle@k5",
                    "inject-nothere", "inject-keyword@k0"):
            with self.assertRaises(KeyError, msg=bad):
                conditions.get(bad)


class TestVerdict(unittest.TestCase):
    SPEC = {"router": "inject-x", "completion_margin_points": 5, "prompt_token_target_percent": 30}

    def runs(self, new, tokens):
        out = []
        for i in range(100):
            out.append({"split": "sc-test", "condition": "harness", "task": f"t{i}", "passed": i < 80,
                        "prompt_tokens": 1000, "side_effects": 0})
            out.append({"split": "sc-test", "condition": "inject-x", "task": f"t{i}", "passed": i < new,
                        "prompt_tokens": tokens, "side_effects": 0})
        return out

    def test_both_halves_must_hold(self):
        self.assertTrue(status.verdict(self.runs(80, 600), self.SPEC)["claim_supported"])
        self.assertFalse(status.verdict(self.runs(80, 900), self.SPEC)["claim_supported"])
        # Three points down on average is inside the margin; its interval is not.
        v = status.verdict(self.runs(77, 600), self.SPEC)
        self.assertGreater(v["completion_difference_points"][0], -5)
        self.assertFalse(v["completion_held"])

    def test_half_a_run_is_refused(self):
        with self.assertRaises(SystemExit):
            status.verdict(self.runs(80, 600)[:-1], self.SPEC)


@unittest.skipUnless(os.path.exists(data.path("pilot", "models", "pair", "router.json")), "no trained pilot here")
class TestPilot(unittest.TestCase):
    def test_every_named_condition_group_builds(self):
        for group in ("oracle", "retrieval", "routers", "policies", "injection-options"):
            for name in conditions.expand(group):
                if "embed" not in name:
                    conditions.get(name)


if __name__ == "__main__":
    unittest.main()
