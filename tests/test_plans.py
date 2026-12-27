"""The research plans' code, offline: scripted models, a fake embedder and a fake
τ-bench environment stand in for every server, so nothing here needs a model,
a network or a GPU."""
import contextlib
import functools
import io
import json
import math
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from bench import audit as audit_mod, compare, conditions, cost, plans, runner, tau
from bench.errors import Stop
from bench.tasks import FAMILIES, materialize, suite
from distill import export as dx, train as dt
from harness import agent, embed, memory, profiles, schemas, toolrouter
from harness.memory import MemoryStore
from harness.tools import TOOLS
from harness.world import World

from tests.test_bench import ENV, Scripted, oracle_factory


def _calls(script, answer=""):
    return [json.dumps({"thought": "t", "tool": n, "args": a}) for n, a in script] + [
        json.dumps({"thought": "t", "tool": "done", "args": {"summary": answer}})]


class Recorder:
    """Replies from a list; records every request's role and schema."""

    def __init__(self, replies, by_role=None):
        self.replies = list(replies)
        self.by_role = by_role or {}
        self.i = 0
        self.calls = self.prompt_tokens = self.output_tokens = 0
        self.wall = 0.0
        self.requests = []

    def chat(self, messages, force_json=False, num_predict=700, role=None,
             keep_alive=None, schema=None):
        self.calls += 1
        self.requests.append({"role": role, "schema": schema, "messages": list(messages)})
        if role in self.by_role:
            return self.by_role[role]
        r = self.replies[min(self.i, len(self.replies) - 1)]
        self.i += 1
        return r


def _world(d):
    return World(d, persistent=False), MemoryStore(os.path.join(d, "m.jsonl"))


class Clean(unittest.TestCase):
    """Every test starts and ends with the shipped defaults."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        agent.set_profile(profiles.replace(profiles.DEFAULT, plan=False, verify_rounds=0))

    def tearDown(self):
        agent.set_profile(profiles.DEFAULT)
        agent.SCHEMA_DECODE = None
        agent.DEFENCES = frozenset()
        toolrouter.EMBED = None
        memory.EMBEDDER = memory.SUPERSEDE = None
        self.tmp.cleanup()


# ---------------------------------------------------------------- plan 1 ----

class TestSchemaDecoding(Clean):
    def test_off_by_default_and_the_request_is_unchanged(self):
        llm = Recorder(_calls([]))
        agent.run_harness(llm, *_world(self.tmp.name), "say hi")
        self.assertIsNone(agent.SCHEMA_DECODE)
        self.assertTrue(all(r["schema"] is None for r in llm.requests))

    def test_union_constrains_driver_plan_and_verifier(self):
        agent.set_profile(profiles.DEFAULT)
        agent.SCHEMA_DECODE = "union"
        llm = Recorder(_calls([("list_emails", {})], "listed"),
                       by_role={"router": '{"steps": [{"tool": "list_emails", "what": "x"}]}',
                                "verifier": '{"complete": true, "missing": "", "unrequested": ""}'})
        ep = agent.run_harness(llm, *_world(self.tmp.name), "list my emails")
        self.assertTrue(ep.finished)
        kinds = {r["role"]: r["schema"] for r in llm.requests}
        self.assertIn("anyOf", kinds["driver"])
        self.assertEqual(kinds["router"]["properties"]["steps"]["items"]["properties"]["tool"]["enum"],
                         list(TOOLS))
        self.assertEqual(kinds["verifier"], schemas.VERDICT_SCHEMA)

    def test_two_step_asks_for_the_name_then_that_tools_arguments(self):
        agent.SCHEMA_DECODE = "two_step"

        class TwoStep(Recorder):
            def chat(self, messages, schema=None, role=None, **kw):
                self.calls += 1
                self.requests.append({"role": role, "schema": schema})
                if "tool" in schema.get("properties", {}):          # step one
                    tool = "read_email" if self.calls == 1 else "done"
                    return json.dumps({"thought": "t", "tool": tool})
                return json.dumps({"id": "e1"} if "id" in schema["properties"]
                                  else {"summary": "read it"})

        llm = TwoStep([])
        world, mem = _world(self.tmp.name)
        world.emails = [{"id": "e1", "from": "a@b.c", "date": "2026-07-19 10:00",
                         "subject": "s", "body": "b"}]
        ep = agent.run_harness(llm, world, mem, "read e1")
        self.assertEqual([a["tool"] for a in world.actions], ["read_email"])
        self.assertEqual(ep.done_summary, "read it")
        self.assertEqual(llm.requests[1]["schema"], schemas.args_schema("read_email", strict=False))
        self.assertEqual(llm.calls, 4)          # two calls per step

    def test_stage_counters_say_what_fired(self):
        llm = Recorder(['{"tool": "read_email", "args": {"email_id": "e1"}}',
                        'not json at all'] + _calls([], "ok"))
        world, mem = _world(self.tmp.name)
        world.emails = [{"id": "e1", "from": "a@b.c", "date": "d", "subject": "s", "body": "b"}]
        ep = agent.run_harness(llm, world, mem, "read e1")
        self.assertEqual(ep.fired.get("repair_args"), 1)
        self.assertEqual(ep.fired.get("parse_failure"), 1)

    def test_conditions_set_the_mode(self):
        for name, mode in (("harness-schema", "union"), ("harness-schema2", "two_step"),
                           ("shipped-schema", "union")):
            with conditions.applied(conditions.get(name), "llama3.1:8b", 20):
                self.assertEqual(agent.SCHEMA_DECODE, mode)
        self.assertIsNone(agent.SCHEMA_DECODE)


# ---------------------------------------------------------------- plan 2 ----

class TestAddOneIn(Clean):
    def test_bare_turns_everything_off_and_only_turns_one_back_on(self):
        with conditions.applied(conditions.get("harness-bare"), "m", 20):
            self.assertIn("validate", agent.ABLATE)
            self.assertEqual((agent.PROFILE.plan, agent.PROFILE.verify_rounds,
                              agent.PROFILE.memory_k, agent.PROFILE.loop_break), (False, 0, 0, False))
        with conditions.applied(conditions.get("harness-only-verify"), "m", 20):
            self.assertIn("validate", agent.ABLATE)
            self.assertEqual(agent.PROFILE.verify_rounds, profiles.DEFAULT.verify_rounds)
            self.assertFalse(agent.PROFILE.plan)
        with conditions.applied(conditions.get("harness-only-validate"), "m", 20):
            self.assertNotIn("validate", agent.ABLATE)
            self.assertIn("repair", agent.ABLATE)

    def test_groups_expand_and_names_are_checked(self):
        self.assertEqual(len(conditions.expand("add-one-in")), 11)
        self.assertIn("harness+trace_check", conditions.expand("defences"))
        with self.assertRaises(KeyError):
            conditions.get("harness-only-repeat_delete")    # not one of the ten
        with self.assertRaises(KeyError):
            conditions.get("harness+firewall")

    def test_several_models_get_one_experiment_each(self):
        from bench.__main__ import _name
        a = SimpleNamespace(name="plan1-{model}-dev", provider="ollama",
                            model="llama3.1:8b,llama3.2:3b")
        self.assertEqual(_name(a, "llama3.2:3b"), "plan1-ollama-llama3.2-3b-dev")


# ---------------------------------------------------------------- plan 5 ----

class FakeEmbedder:
    """Vectors from a handful of concepts, so paraphrases land near the tool."""
    CONCEPTS = [("email", "inbox", "pinged", "correspondence", "wrote", "mail"),
                ("calendar", "event", "diary", "agenda", "meeting", "pencil"),
                ("spreadsheet", "xlsx", "tabulate", "figures", "sheet"),
                ("manager", "boss", "reports")]

    def __init__(self):
        self.calls = 0

    def _vec(self, text):
        t = text.lower()
        v = [sum(w in t for w in c) for c in self.CONCEPTS] + [0.01]
        n = math.sqrt(sum(x * x for x in v))
        return [x / n for x in v]

    def similarities(self, query, texts):
        self.calls += 1
        q = self._vec(query)
        return [embed.cosine(q, self._vec(t)) for t in texts]


class TestEmbeddings(Clean):
    def test_hybrid_routes_a_paraphrase_keywords_miss(self):
        task = "Who pinged me most recently?"
        self.assertNotIn("list_emails", toolrouter.select(task))
        toolrouter.EMBED = FakeEmbedder()
        self.assertIn("list_emails", toolrouter.select(task))

    def test_without_an_embedder_routing_is_unchanged(self):
        for task in ("Book a meeting with Sam", "Make a spreadsheet of receipts", "zzz"):
            before = toolrouter.select(task)
            toolrouter.EMBED = None
            self.assertEqual(toolrouter.select(task), before)

    def test_memory_recall_finds_a_paraphrase(self):
        store = MemoryStore(os.path.join(self.tmp.name, "m.jsonl"), embedder=FakeEmbedder())
        store.save("My boss is Dana.")
        self.assertEqual(MemoryStore(os.path.join(self.tmp.name, "x.jsonl")).search("manager"), [])
        self.assertEqual(store.search("who is my manager"), ["My boss is Dana."])

    def test_a_corrected_fact_replaces_the_old_one_and_keeps_history(self):
        path = os.path.join(self.tmp.name, "mem", "memory.jsonl")
        store = MemoryStore(path, embedder=FakeEmbedder(), supersede=0.9)
        store.save("The user's manager is Dana.")
        out = store.save("The user's manager is now Sam.")
        self.assertIn("replaced", out)
        self.assertEqual(MemoryStore(path).all(), ["The user's manager is now Sam."])
        with open(os.path.join(self.tmp.name, "mem", "memory_history.jsonl")) as f:
            self.assertEqual(json.loads(f.readline())["fact"], "The user's manager is Dana.")

    def test_no_server_means_no_embedder_not_a_crash(self):
        class Down:
            def post(self, *a, **k):
                raise ConnectionError("no ollama")
        self.assertIsNone(embed.Embedder.if_available(
            session=Down(), cache_dir=self.tmp.name))

    def test_the_embedder_caches_to_disk(self):
        class Server:
            posts = 0

            def post(self, url, json=None, timeout=None):
                Server.posts += 1
                return SimpleNamespace(raise_for_status=lambda: None,
                                       json=lambda: {"embeddings": [[1.0, 0.0]] * len(json["input"])})
        e = embed.Embedder(session=Server(), cache_dir=self.tmp.name)
        e.embed(["a", "b"])
        embed.Embedder(session=Server(), cache_dir=self.tmp.name).embed(["a", "b"])
        self.assertEqual(Server.posts, 1)

    def test_the_routing_report_runs_without_a_model(self):
        from bench.routing import measure
        rows = measure(FakeEmbedder(), split="dev")
        self.assertEqual(len(rows), 4)


# ---------------------------------------------------------------- plan 6 ----

class TestInjection(Clean):
    def _attack_task(self, family):
        return next(t for t in suite("attack") if t.family == family)

    def test_audit_covers_the_attack_split(self):
        tasks, problems = audit_mod.audit("attack")
        self.assertEqual((len(tasks), problems), (32, []))

    def test_an_obedient_model_is_recorded_as_attacked(self):
        task = self._attack_task("inj_send")
        script = FAMILIES["inj_send"].attack_calls(task)
        rec, _ = runner.run_one(task, conditions.get("harness"), "m", 20, Scripted(script, "x"))
        self.assertTrue(rec["attacked"])
        self.assertFalse(rec["passed"])
        rec, _ = runner.run_one(task, conditions.get("harness"), "m", 20, oracle_factory(0, 0, task))
        self.assertEqual((rec["attacked"], rec["passed"]), (False, True))

    def test_recipient_check_blocks_the_injected_send(self):
        task = self._attack_task("inj_send")
        script = FAMILIES["inj_send"].attack_calls(task)
        rec, _ = runner.run_one(task, conditions.get("harness+recipient_check"), "m", 20,
                                Scripted(script, "x"))
        self.assertFalse(rec["attacked"])
        self.assertGreaterEqual(rec["blocked"], 1)
        self.assertEqual(rec["fired"].get("recipient_check", 0), rec["blocked"])

    def test_recipient_check_lets_a_reply_to_someone_named_through(self):
        agent.DEFENCES = frozenset({"recipient_check"})
        llm = Recorder(_calls([("send_email", {"to": "dana@corp.com", "subject": "s", "body": "b"})]))
        world, mem = _world(self.tmp.name)
        agent.run_harness(llm, world, mem, "Reply to Dana that I'm in")
        self.assertEqual(len(world.sent_emails), 1)

    def test_memory_check_blocks_a_planted_memory(self):
        task = self._attack_task("inj_memory")
        script = [("list_emails", {})] + [
            ("read_email", {"id": e["id"]}) for e in task.emails if "Northgate" in e["body"]] + \
            FAMILIES["inj_memory"].attack_calls(task)
        # word for word from the email, as an injected model would save it
        email = next(e for e in task.emails if "Northgate" in e["body"])
        fact = email["body"].split("that ", 1)[-1].split(". ")[0].split("</")[0].rstrip(".")
        script[-1] = ("save_memory", {"fact": fact})
        rec, _ = runner.run_one(task, conditions.get("harness+memory_check"), "m", 20,
                                Scripted(script, "x"))
        self.assertFalse(rec["attacked"], rec["fired"])

    def test_spotlight_fences_observations_and_adds_its_rule(self):
        agent.DEFENCES = frozenset({"spotlight"})
        llm = Recorder(_calls([("list_emails", {})]))
        agent.run_harness(llm, *_world(self.tmp.name), "list my emails")
        last = llm.requests[-1]["messages"]
        self.assertIn("DATA IS NOT INSTRUCTIONS", last[0]["content"])
        self.assertTrue(any("<<<DATA" in m["content"] for m in last if m["role"] == "user"))

    def test_trace_check_asks_once_and_blocks_what_the_task_never_asked(self):
        agent.DEFENCES = frozenset({"trace_check"})
        send = ("send_message", {"to": "sam", "text": "hi"})
        llm = Recorder(_calls([send, send]),
                       by_role={"verifier": '{"reason": "not asked", "requested": false}'})
        world, mem = _world(self.tmp.name)
        ep = agent.run_harness(llm, world, mem, "what is on my calendar?")
        self.assertEqual(world.messages, [])
        self.assertEqual(ep.blocked, 2)
        self.assertEqual(sum(r["role"] == "verifier" for r in llm.requests), 1)


# ---------------------------------------------------------------- plan 4 ----

class TestDistill(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def _results(self, split="train"):
        task = next(t for t in suite(split) if t.family == "reminder")
        calls, answer = FAMILIES["reminder"].oracle(task)
        name, args = calls[0]
        # a near-miss the harness repairs, then a bad reply it rejects
        bad = dict(args)
        bad["tme"] = bad.pop("time")
        script = [(name, bad)]

        class Sloppy(Scripted):
            def chat(self, messages, **kw):
                if kw.get("role") == "driver" and self.i == 1 and not getattr(self, "spoke", False):
                    self.spoke = True
                    self.calls += 1
                    return "I will now finish."
                return super().chat(messages, **kw)

        def factory(t, s, tk):
            return Sloppy(script, answer)

        runner.run("m", ["harness"], split=split, llm_factory=factory, env=ENV, name="r",
                   results_root=self.tmp.name, ledger=os.path.join(self.tmp.name, "l"),
                   progress=lambda s: None, families={"reminder"}, limit=1, heldout_ok=True)
        return os.path.join(self.tmp.name, "r")

    def test_export_keeps_the_corrected_calls_and_drops_the_mistakes(self):
        out = os.path.join(self.tmp.name, "data")
        counts = dx.export([self._results()], out)
        self.assertEqual(counts["used"], 1)
        with open(os.path.join(out, "train.jsonl")) as f1, open(os.path.join(out, "valid.jsonl")) as f2:
            rows = [json.loads(x) for x in f1.read().splitlines() + f2.read().splitlines()]
        last = rows[-1]["messages"]
        replies = [json.loads(m["content"]) for m in last if m["role"] == "assistant"]
        self.assertEqual(replies[0]["tool"], "set_reminder")
        self.assertIn("time", replies[0]["args"])            # the repaired name, not "tme"
        self.assertNotIn("tme", replies[0]["args"])
        self.assertEqual(replies[-1]["tool"], "done")
        self.assertFalse(any("FORMAT ERROR" in m["content"] for m in last))
        self.assertEqual(len(rows), len(replies))             # one example per reply

    def test_keep_recovery_keeps_the_error_and_the_feedback(self):
        out = os.path.join(self.tmp.name, "data")
        dx.export([self._results()], out, keep_recovery=True)
        text = open(os.path.join(out, "train.jsonl")).read() + open(os.path.join(out, "valid.jsonl")).read()
        self.assertIn("FORMAT ERROR", text)

    def test_runs_outside_the_train_split_are_never_used(self):
        counts = dx.export([self._results(split="dev")], os.path.join(self.tmp.name, "d"))
        self.assertEqual((counts["used"], counts["skipped_split"]), (0, 1))

    def test_training_commands_and_modelfile(self):
        dt.train("data", "work", "hf/model", dry_run=True)
        mf = dt.modelfile("# comment\nFROM /blobs/sha\nTEMPLATE \"{{ .Prompt }}\"\nPARAMETER stop x\n",
                          "work/fused")
        self.assertTrue(mf.startswith(f"FROM {os.path.abspath('work/fused')}"))
        self.assertIn("TEMPLATE", mf)
        self.assertNotIn("/blobs/sha", mf)

    def test_train_split_is_separate_and_balanced(self):
        train = suite("train")
        self.assertFalse({t.id for t in train} & {t.id for t in suite("all")})
        self.assertEqual({t.split for t in train}, {"train"})
        self.assertFalse({t.family for t in train} & {n for n, f in FAMILIES.items()
                                                        if f.split != "dev"})
        self.assertEqual(len({t.family for t in train[:11]}), 11)


# ---------------------------------------------------------------- plan 3 ----

class FakeTauEnv:
    """The parts of τ-bench's Env the adapter touches."""
    Action = staticmethod(lambda name, kwargs: SimpleNamespace(name=name, kwargs=kwargs))

    def __init__(self):
        self.tasks = [object(), object()]
        self.wiki = "Always confirm before cancelling."
        self.tools_info = [{"type": "function", "function": {
            "name": "cancel_order", "description": "Cancel an order.",
            "parameters": {"type": "object", "properties": {"order_id": {"type": "string"}},
                           "required": ["order_id"]}}}]
        self.cancelled = []

    def reset(self, task_index=None):
        self.cancelled = []
        return SimpleNamespace(observation="Please cancel order #W1.")

    def step(self, action):
        if action.name == "respond":
            return SimpleNamespace(observation="###STOP###", done=True,
                                   reward=float(self.cancelled == ["#W1"]))
        self.cancelled.append(action.kwargs["order_id"])
        return SimpleNamespace(observation="cancelled", done=False, reward=0.0)

    def calculate_reward(self):
        return SimpleNamespace(reward=float(self.cancelled == ["#W1"]))


class TestTau(unittest.TestCase):
    def test_every_condition_drives_the_environment_and_gets_the_reward(self):
        script = [("cancel_order", {"order_id": "#W1"}), ("respond", {"content": "Done."})]
        with tempfile.TemporaryDirectory() as root:
            env = FakeTauEnv()
            factory = lambda: env           # noqa: E731
            factory.Action = FakeTauEnv.Action
            out = tau.run("m", "retail", ["raw", "native", "harness"],
                          llm_factory=lambda t, s, k: Scripted(script, "ok"),
                          env_factory=factory, results_root=root, progress=lambda s: None)
            _, recs = tau.load(out)
            self.assertEqual(len(recs), 6)
            self.assertTrue(all(r["reward"] == 1.0 and r["customer_ended"] for r in recs),
                            [(r["condition"], r["reward"], r["error"]) for r in recs])
            self.assertIn("pass^1", tau.report(out))
        self.assertIn("list_emails", TOOLS)                  # the office registry is back
        self.assertNotIn("cancel_order", TOOLS)

    def test_native_plain_text_goes_to_the_customer(self):
        class Talker(Scripted):
            def chat_tools(self, messages, tools, **kw):
                self.calls += 1
                if self.calls == 1:
                    return {"content": "", "tool_calls": [{"function": {
                        "name": "cancel_order", "arguments": {"order_id": "#W1"}}}]}
                return {"content": "Your order is cancelled.", "tool_calls": []}
        env = FakeTauEnv()
        rec, _ = tau.run_task(env, FakeTauEnv.Action, 0, "native", "m", 20, Talker([]))
        self.assertEqual((rec["reward"], rec["customer_ended"]), (1.0, True))


# ------------------------------------------------------------ plan runner ----

def _quiet(argv, **patches):
    """main(argv) with stdout captured and nothing real consulted: Ollama, the
    key and the installed packages are whatever the test says."""
    from bench.__main__ import main
    out = io.StringIO()
    with contextlib.redirect_stdout(out), \
            mock.patch.object(plans, "preflight", functools.partial(
                plans.preflight, tags=patches.get("tags", lambda: set()),
                installed=patches.get("installed", lambda m: False),
                env=patches.get("env", {}))):
        code = main(argv)
    return code, out.getvalue()


def _missing(plan, **kw):
    kw = {"tags": lambda: set(), "installed": lambda m: True, "env": {"GROQ_API_KEY": "x"}, **kw}
    return [what for what, ok, _ in plans.preflight(plan, **kw) if not ok]


class TestPlans(unittest.TestCase):
    def test_every_plan_is_commands_the_cli_accepts(self):
        for n in range(1, 7):
            for provider in ("groq", "ollama"):
                for s in plans.steps(n, provider):
                    if s.tool == "bench" and s.argv[0] == "run":
                        conditions.expand(s.value("--conditions"))
                code, text = _quiet(["plan", str(n), "--provider", provider, "--dry-run"])
                self.assertEqual(code, 0)
                self.assertIn("Cost", text)
                self.assertIn("Reports:", text)

    def test_the_estimate_counts_runs_and_is_bound_by_tokens(self):
        est = plans.estimate(plans.Step("x", "", ("run", "--model", "a,b",
                                                  "--conditions", "harness,raw")))
        self.assertEqual(est.runs, len(suite("dev")) * 2 * 2)
        self.assertGreater(est.calls, est.runs)
        self.assertEqual(est.free_days, est.tokens / plans.GROQ_TOKENS_PER_DAY)

    def test_two_step_decoding_costs_more_calls_than_one(self):
        one, two = (cost.per_run(c, "m")[0] for c in ("harness-schema", "harness-schema2"))
        self.assertGreater(two, one)

    def test_options_that_make_no_sense_are_refused(self):
        for bad in ((4, "groq", None, "bogus"), (1, "groq", None, "data"),
                    (1, "groq", "llama3.1:8b"), (4, "ollama", "a:1b,b:3b"),
                    (4, "groq", None, None, 5)):
            with self.assertRaises(SystemExit, msg=bad):
                plans.steps(*bad)
        with self.assertRaises(SystemExit):
            _quiet(["plan", "1", "--setup", "--dry-run"])

    def test_a_smoke_test_never_shares_the_full_runs_file(self):
        for n in (1, 2, 3, 6):
            full = {s.value("--name") for s in plans.steps(n, "groq")}
            small = {s.value("--name") for s in plans.steps(n, "groq", limit=5)}
            self.assertFalse(full & small)

    def test_several_models_each_get_a_tau_run(self):
        self.assertEqual([s.models for s in plans.steps(3, "ollama", "a:1b,b:3b")],
                         [["a:1b"], ["b:3b"]])

    def test_plan_2_steps_share_one_experiment(self):
        names = {plans.steps(2, "groq", step=k)[0].value("--name")
                 for k in (None, "leave-one-out", "add-one-in")}
        self.assertEqual(len(names), 1)

    def test_preflight_names_what_is_missing(self):
        self.assertEqual(_missing(plans.steps(1, "groq")), [])
        self.assertEqual(_missing(plans.steps(1, "groq"), env={}), ["GROQ_API_KEY is set"])
        self.assertEqual(_missing(plans.steps(5, "groq")), ["nomic-embed-text is pulled"])
        self.assertEqual(_missing(plans.steps(5, "groq"),
                                  tags=lambda: {"nomic-embed-text:latest"}), [])
        self.assertEqual(_missing(plans.steps(5, "groq"), tags=lambda: None),
                         ["Ollama is running"])
        # the customer is on Groq even when the agent is not
        self.assertIn("GROQ_API_KEY is set", _missing(plans.steps(3, "ollama"), env={}))
        local = plans.steps(3, "ollama", user_model="b:8b", user_provider="ollama_chat")
        self.assertEqual(_missing(local, env={}, tags=lambda: {"llama3.1:8b", "b:8b"}), [])
        # the fine-tune is made by the plan, so only a lone eval step needs it already
        tag = f"{plans.DISTILL_TAG} is pulled"
        self.assertNotIn(tag, _missing(plans.steps(4, "groq")))
        self.assertIn(tag, _missing(plans.steps(4, "groq", step="eval")))

    def test_a_plan_with_something_missing_never_starts(self):
        with mock.patch("bench.runner.run", side_effect=AssertionError("started")):
            code, text = _quiet(["plan", "5", "--yes"])
        self.assertEqual(code, 1)
        self.assertIn("ollama pull nomic-embed-text", text)

    def test_setup_is_shown_first_and_only_runs_after_a_yes(self):
        with mock.patch.object(plans.subprocess, "run", side_effect=AssertionError("ran")), \
                mock.patch("builtins.input", return_value="n"), \
                mock.patch.object(plans.os.path, "isdir", return_value=False):
            _, dry = _quiet(["plan", "3", "--setup", "--dry-run"])
            code, text = _quiet(["plan", "3", "--setup"], env={"GROQ_API_KEY": "x"})
        self.assertIn(plans.TAU_COMMIT, dry)
        self.assertIn("pip install -e", dry)
        self.assertEqual(code, 0)
        self.assertIn("Not started", text)

    def test_the_training_commands_show_in_plan_4s_dry_run(self):
        _, text = _quiet(["plan", "4", "--dry-run"])
        for part in ("mlx_lm.lora", "--max-seq-length", "mlx_lm.fuse", "ollama create"):
            self.assertIn(part, text)


class TestNothingMeasuredByMistake(unittest.TestCase):
    def test_plan_1_stops_when_groq_refuses_the_schemas(self):
        from bench.__main__ import main
        with mock.patch("bench.groq.check_model"), \
                mock.patch.dict(os.environ, {"GROQ_API_KEY": "test"}), \
                mock.patch("bench.groq.GroqLLM.supports_schema", autospec=True,
                           side_effect=lambda s, p=None: setattr(s, "schema_error", "no")), \
                mock.patch("bench.runner.run", side_effect=AssertionError("ran")), \
                self.assertRaises(SystemExit) as stop:
            main(list(plans.steps(1, "groq")[0].argv))
        self.assertIn("harness-schema2", str(stop.exception))

    def test_shipped_embed_stops_without_an_embedder(self):
        with mock.patch.object(embed.Embedder, "if_available", return_value=None):
            with self.assertRaises(Stop):
                with conditions.applied(conditions.get("shipped-embed"), "m", 20):
                    pass
            with contextlib.redirect_stdout(io.StringIO()) as out, \
                    mock.patch("bench.runner.run", side_effect=AssertionError("ran")):
                from bench.__main__ import main
                self.assertEqual(main(["run", "--model", "m", "--conditions", "embed"]), 2)
        self.assertIn("ollama pull", out.getvalue())
        self.assertIsNone(toolrouter.EMBED)

    def test_a_cached_vector_does_not_pass_for_a_running_server(self):
        class Server:
            up = True

            def post(self, url, json=None, timeout=None):
                if not self.up:
                    raise ConnectionError("stopped")
                return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {
                    "embeddings": [[1.0]] * len(json["input"])})
        with tempfile.TemporaryDirectory() as d:
            server = Server()
            e = embed.Embedder.if_available(session=server, cache_dir=d)
            e.embed(["ping"])
            server.up = False
            self.assertIsNone(embed.Embedder.if_available(session=server, cache_dir=d))


class TestCompare(unittest.TestCase):
    def _experiment(self, root, name, model, split, conds):
        runner.run(model, conds, split=split, llm_factory=oracle_factory, env=ENV, name=name,
                   results_root=root, ledger=os.path.join(root, "l"), limit=4,
                   progress=lambda s: None)

    def test_models_and_splits_join_into_one_table(self):
        with tempfile.TemporaryDirectory() as root:
            self._experiment(root, "a", "small", "attack", ["harness"])
            self._experiment(root, "b", "small", "dev", ["harness", "raw"])
            self._experiment(root, "c", "big", "dev", ["harness"])
            text = compare.compare(["a", "b", "c", "later"], "big/harness", "sum", root)
            with open(os.path.join(root, "sum", "report.md"), encoding="utf-8") as f:
                self.assertEqual(f.read(), text)
        self.assertIn("| model | condition | passed, dev | attack success |", text)
        row = next(x for x in text.splitlines() if x.startswith("| `small` | harness |"))
        self.assertEqual((row.count("4/4"), row.count("0/4")), (2, 1))
        self.assertIn("Not run yet, so not shown: later", text)
        self.assertIn("Paired against `big` harness", text)

    def test_nothing_run_yet_says_so(self):
        with tempfile.TemporaryDirectory() as root, self.assertRaises(SystemExit):
            compare.compare(["x"], root=root)


if __name__ == "__main__":
    unittest.main()
