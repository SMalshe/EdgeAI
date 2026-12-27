"""Every plan 7 command that would call a model, run end to end with the client
replaced. A mistake here should cost a second now, not an evening later."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from bench import __main__ as bench_cli, runner
from bench.errors import Stop
from routing import __main__ as cli, data, live
from scenarios.splits import suite

from .scripted import Always, Follower
from .test_recovery import _stuck, _teacher

TORCH = importlib.util.find_spec("torch") is not None


class FakeEmbedder:
    model = "fake"

    @classmethod
    def if_available(cls, model=None, **kw):
        return cls()

    def embed(self, texts):
        return [[b / 255 for b in hashlib.sha256(t.encode()).digest()[:16]] for t in texts]

    def similarities(self, query, texts):
        from harness.embed import cosine
        q, *rest = self.embed([query, *texts])
        return [cosine(q, v) for v in rest]


def lines(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(x) for x in f]


def quiet(fn, *a):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        fn(*a)
    return out.getvalue()


class TestRoutingCommands(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.name = os.path.join(d.name, "run")
        # The scripted client has to know its task, which the real one does not.
        self.tasks = iter(())

    def clients(self, **by_model):
        """_client(model)() -> the next scripted client for that model."""
        def _client(model, num_ctx=8192):
            return lambda temperature=0.0, seed=42: by_model[model]()
        return mock.patch.object(cli, "_client", _client)

    def test_recover_then_train_on_it(self):
        task = next(t for t in suite("sc-train") if t.expect["outcomes"])
        with self.clients(small=lambda: _stuck(task), big=lambda: _teacher(task)), \
                mock.patch.object(cli, "_tasks", lambda a: [task]):
            out = quiet(cli.main, ["recover", "--name", self.name, "--model", "small", "--teacher", "big"])
        file = next(line for line in out.splitlines() if line.endswith(".jsonl") and line.startswith(self.name))
        self.assertTrue(lines(file))
        quiet(cli.main, ["data", "--name", self.name, "--per-family", "2", "--clean", "1", "--add-recovery", file])
        sources = {r["source"] for r in data.read(self.name, "sc-train")}
        self.assertIn("recovery", sources)
        self.assertNotIn("recovery", {r["source"] for r in data.read(self.name, "sc-val")})
        self.assertIn("evidence", quiet(cli.main, ["status", "--name", self.name]))

    def test_counterfactual(self):
        task = next(t for t in suite("sc-train") if t.expect["outcomes"])
        with self.clients(small=lambda: _stuck(task), big=lambda: _teacher(task)), \
                mock.patch.object(cli, "_tasks", lambda a: [task]):
            out = quiet(cli.main, ["counterfactual", "--name", self.name, "--model", "small", "--repeats", "2",
                                   "--arms", "harness,harness=big,inject-random"])
        self.assertIn("| harness=big |", out)
        rows = lines(out.strip().splitlines()[-1])
        self.assertEqual({r["arm"] for r in rows}, {"harness", "harness=big", "inject-random"})
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            cli.main(["counterfactual", "--model", "small", "--split", "sc-test"])

    def test_paraphrase_then_data(self):
        tasks = suite("sc-train")[:2]

        class Reworder:
            def chat(self, messages, **kw):
                ask = messages[0]["content"].split("REQUEST: ")[1].split("\n\nReply")[0]
                return json.dumps({"request": "Please, " + ask})
        with self.clients(small=Reworder), mock.patch.object(cli, "_client", lambda m: lambda t, s: Reworder()), \
                mock.patch.object(cli, "_tasks", lambda a: tasks):
            quiet(cli.main, ["paraphrase", "--name", self.name, "--model", "small"])
        quiet(cli.main, ["data", "--name", self.name, "--per-family", "2", "--clean", "1", "--paraphrases"])
        said = {r["view"]["request"] for r in data.read(self.name, "sc-train")}
        self.assertIn("Please, " + tasks[0].prompt, said)

    def test_a_look_at_the_final_splits_is_logged(self):
        from routing import jobs
        quiet(cli.main, ["data", "--name", self.name, "--per-family", "3", "--clean", "1"])
        jobs.fit_one(("markov", self.name, 0.95, None))
        ledger = self.name + "-ledger"
        with mock.patch.object(cli, "LEDGER", ledger):
            plain = quiet(cli.main, ["report", "--name", self.name])
            self.assertFalse(os.path.exists(ledger))
            final = quiet(cli.main, ["report", "--name", self.name, "--final"])
        self.assertNotIn("## sc-test", plain)
        self.assertIn("## sc-test", final)
        self.assertEqual(list(lines(ledger)[0]["routers"]), ["markov"])

    @unittest.skipUnless(TORCH, "torch is not installed")
    def test_embedding_routers(self):
        from routing import jobs
        quiet(cli.main, ["data", "--name", self.name, "--per-family", "2", "--clean", "1"])
        with mock.patch("harness.embed.Embedder", FakeEmbedder):
            jobs.fit_one(("embed-linear", self.name, 0.95, "fake"))
            task = suite("sc-val")[0]
            for name in ("inject-embed@k5", "inject-embed-linear@cal"):
                with mock.patch.object(live, "RUN", self.name):
                    rec, _ = runner.run_one(task, live.condition(name), "", 20, Follower(task))
                self.assertEqual(rec["router_errors"], 0, name)
                self.assertLess(rec["tools_shown"], 16)
        # Without the embedding model a run must stop, not quietly show everything.
        with mock.patch.object(FakeEmbedder, "if_available", lambda *a, **k: None), \
                mock.patch("harness.embed.Embedder", FakeEmbedder), mock.patch.object(live, "RUN", self.name):
            for name in ("inject-embed@k5", "inject-embed-linear@cal"):
                with self.assertRaises(Stop):
                    runner.run_one(task, live.condition(name), "", 20, Follower(task))


class TestBenchCommand(unittest.TestCase):
    def run_cli(self, root, *extra):
        made = []

        class Client(Always):
            def __init__(self, model, **kw):
                super().__init__("list_emails", model=model)
                made.append(self)
        real = runner.run
        with mock.patch("harness.llm.LLM", Client), \
                mock.patch.object(runner, "RESULTS", root), \
                mock.patch.object(runner, "ollama_environment", lambda m: {"provider": "ollama"}), \
                mock.patch.object(runner, "run", lambda *a, **k: real(*a, **{**k, "results_root": root})):
            quiet(bench_cli.main, ["run", "--model", "small", "--split", "sc-val", "--limit", "2", "--conditions",
                                   "harness", "--name", "t", *extra])
        return runner.load(os.path.join(root, "t")), made

    def test_escalation_from_the_command_line(self):
        with tempfile.TemporaryDirectory() as root:
            (manifest, runs), made = self.run_cli(root, "--escalate-to", "big", "--escalate-mode", "permanent")
        self.assertEqual(manifest["escalate_to"], "big (permanent)")
        self.assertEqual({m.model for m in made}, {"small", "big"})
        self.assertTrue(all(r["calls_by_model"]["big"] > 0 for r in runs))


if __name__ == "__main__":
    unittest.main()
