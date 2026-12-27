"""The scenario generator and its evaluator (scenarios/). The full audit is
`python3 -m scenarios audit --per-family 40`; this is a small one, plus the
check that the audit can fail at all."""
import collections
import unittest
from unittest import mock

from scenarios import audit, core, splits
from scenarios.core import FAMILIES, make, mentions


class TestScenarios(unittest.TestCase):
    def test_a_small_audit_is_clean(self):
        r = audit.audit(per_family=2)
        self.assertEqual(r["problems"], [])
        self.assertGreater(r["sabotaged_runs"], 8 * r["families"])

    def test_the_audit_can_fail(self):
        # A grader that passes everything must be caught.
        with mock.patch.object(audit, "evaluate", lambda task, st: []):
            _, problems = audit.audit_one(make("cal_edit", 0, "sc-train"))
        self.assertTrue(problems)

    def test_ids_do_not_depend_on_anything_but_family_and_seed(self):
        for name in sorted(FAMILIES):
            self.assertEqual(make(name, 3).spec(), make(name, 3).spec())

    def test_typed_mentions(self):
        self.assertTrue(mentions("The total was $1,250.00.", 1250))
        self.assertFalse(mentions("The total was 12500", 1250))
        self.assertTrue(mentions("See you at 2 pm", {"time": "14:00"}))
        self.assertFalse(mentions("See you at 2 am", {"time": "14:00"}))


class TestSplits(unittest.TestCase):
    def test_families_are_disjoint_and_all_placed(self):
        by = collections.defaultdict(set)
        for n, s in splits.split_of().items():
            by[s].add(n)
        self.assertEqual(set().union(*by.values()), set(FAMILIES))
        self.assertEqual(sum(map(len, by.values())), len(FAMILIES))
        self.assertEqual({s: len(v) for s, v in by.items()}, {"sc-train": 34, "sc-val": 4, "sc-cal": 3, "sc-test": 4})

    def test_families_added_later_never_move_the_others(self):
        # The draw as it stood before families_train.py. Results depend on it.
        now = splits.split_of()
        self.assertEqual({s: {n for n in now if now[n] == s} for s in ("sc-val", "sc-cal", "sc-test")}, {
            "sc-val": {"email_lookup", "email_summarize", "mem_recall", "x_deck_from_email"},
            "sc-cal": {"cal_lookup", "email_two_people", "x_move_from_email"},
            "sc-test": {"cal_clear_day", "cal_free_slot", "off_sheet_total", "x_sheet_reminders"}})
        self.assertTrue(all(now[n] == "sc-train" for n, f in FAMILIES.items() if f.train_only))

    def test_every_tool_is_taught_by_more_than_one_family(self):
        n = collections.Counter(t for f, s in splits.split_of().items() if s == "sc-train" for t in splits.tools_of(f))
        self.assertGreaterEqual(min(n.values()), 2)

    def test_training_covers_every_tool(self):
        tools = collections.defaultdict(set)
        for n, s in splits.split_of().items():
            tools[s] |= splits.tools_of(n)
        self.assertLessEqual(set().union(*tools.values()), tools["sc-train"])

    def test_seen_scenarios_are_never_training_scenarios(self):
        train = {t.id for t in splits.scenarios("sc-train", 40)}
        self.assertFalse(train & {t.id for t in splits.suite("sc-seen")})
        with self.assertRaises(ValueError):
            splits.scenarios("sc-train", 1, start=splits.SEEN_FROM)


if __name__ == "__main__":
    unittest.main()
