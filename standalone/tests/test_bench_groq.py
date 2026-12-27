"""The Groq client, offline: a fake HTTP session stands in for the API."""
import json
import tempfile
import unittest

from bench import conditions, runner
from bench.errors import Stop
from bench.groq import (THINKING_ALLOWANCE, GroqLLM, _seconds, check_model, from_strict,
                        strict_schema, to_openai)
from bench.tasks import FAMILIES, suite
from harness import agent, profiles, schemas
from harness.tools import TOOLS


class Resp:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code = status
        self._body = body or {}
        self.headers = headers or {}
        self.text = json.dumps(self._body)

    def json(self):
        return self._body


def ok(content="", tool_calls=None, prompt=10, completion=5):
    msg = {"role": "assistant", "content": content}
    if tool_calls:
        msg["tool_calls"] = tool_calls
    return Resp(200, {"choices": [{"message": msg}], "system_fingerprint": "fp_x",
                      "usage": {"prompt_tokens": prompt, "completion_tokens": completion}})


class Session:
    def __init__(self, responses):
        self.responses = list(responses)
        self.sent = []

    def post(self, url, json=None, timeout=None, headers=None):
        self.sent.append(json)
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    def get(self, url, timeout=None, headers=None):
        return self.responses.pop(0)


def client(responses, **kw):
    s = Session(responses)
    slept = []
    kw.setdefault("model", "llama-3.1-8b-instant")
    return GroqLLM(api_key="test", session=s, sleep=slept.append, **kw), s, slept


class TestTranslation(unittest.TestCase):
    def test_tool_calls_get_ids_string_arguments_and_matching_results(self):
        msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"},
                {"role": "assistant", "content": "", "tool_calls": [
                    {"function": {"name": "list_events", "arguments": {"date": "2026-07-21"}}},
                    {"function": {"name": "list_emails", "arguments": {}}}]},
                {"role": "tool", "content": "[]", "tool_name": "list_events"},
                {"role": "tool", "content": "[]", "tool_name": "list_emails"}]
        out = to_openai(msgs)
        calls = out[2]["tool_calls"]
        self.assertEqual(calls[0]["function"]["arguments"], '{"date": "2026-07-21"}')
        self.assertEqual([m["tool_call_id"] for m in out[3:]], [c["id"] for c in calls])
        self.assertNotIn("tool_name", out[3])

    def test_durations(self):
        self.assertEqual(_seconds("7.66s"), 7.66)
        self.assertAlmostEqual(_seconds("2m59.56s"), 179.56)
        self.assertEqual(_seconds("120"), 120.0)
        self.assertIsNone(_seconds(""))


class TestRequests(unittest.TestCase):
    def test_options_map_onto_the_openai_shape(self):
        llm, s, _ = client([ok("{}"), ok("{}")], temperature=0.5, seed=7)
        llm.chat([{"role": "user", "content": "x"}], force_json=True, num_predict=99)
        self.assertEqual(s.sent[0]["response_format"], {"type": "json_object"})
        self.assertEqual((s.sent[0]["max_tokens"], s.sent[0]["seed"], s.sent[0]["temperature"]),
                         (99, 7, 0.5))
        llm.chat([])
        self.assertNotIn("response_format", s.sent[1])
        self.assertEqual((llm.calls, llm.prompt_tokens, llm.output_tokens), (2, 20, 10))

    def test_a_reasoning_model_gets_room_to_think(self):
        llm, s, _ = client([ok("{}"), Resp(200, {"choices": [{"message": {"content": ""},
                                                               "finish_reason": "length"}]})],
                           model="openai/gpt-oss-20b", reasoning_effort="medium")
        llm.chat([], force_json=True, num_predict=200)
        self.assertEqual((s.sent[0]["reasoning_effort"], s.sent[0]["include_reasoning"]),
                         ("medium", False))
        self.assertEqual(s.sent[0]["max_tokens"], 200 + THINKING_ALLOWANCE["medium"])
        self.assertEqual(llm.chat([]), "")
        self.assertEqual(llm.truncated, 1)

    def test_a_plain_model_is_sent_no_reasoning_options(self):
        llm, s, _ = client([ok("{}")])
        llm.chat([], num_predict=200)
        self.assertNotIn("reasoning_effort", s.sent[0])
        self.assertEqual((s.sent[0]["max_tokens"], llm.reasoning_effort), (200, None))

    def test_native_tool_calls_come_back_ollama_shaped(self):
        llm, _, _ = client([ok(tool_calls=[{"id": "c1", "type": "function", "function": {
            "name": "list_emails", "arguments": "{}"}}])])
        msg = llm.chat_tools([], [])
        self.assertEqual(msg["tool_calls"], [{"id": "c1", "function": {"name": "list_emails",
                                                                       "arguments": {}}}])


def _walk(schema):
    yield schema
    for s in list((schema.get("properties") or {}).values()) + (schema.get("anyOf") or []) + (
            [schema["items"]] if "items" in schema else []):
        yield from _walk(s)


class TestStrictSchemas(unittest.TestCase):
    """Without strict: true Groq does not constrain decoding at all, and the
    schema conditions would measure nothing."""
    MODEL = "openai/gpt-oss-20b"

    def test_a_schema_is_sent_strict_or_not_at_all(self):
        llm, s, _ = client([ok('{"thought": "t", "tool": "done"}')], model=self.MODEL)
        llm.chat([], schema=schemas.pick_schema())
        sent = s.sent[0]["response_format"]["json_schema"]
        self.assertIs(sent["strict"], True)
        llm, s, _ = client([], model="llama-3.1-8b-instant")
        self.assertFalse(llm.supports_schema())
        self.assertEqual(s.sent, [])

    def test_every_schema_the_harness_sends_meets_the_strict_rules(self):
        for schema in (schemas.reply_schema(), schemas.plan_schema(), schemas.pick_schema(),
                       schemas.VERDICT_SCHEMA, schemas.TRACE_SCHEMA,
                       *[schemas.args_schema(n) for n in TOOLS]):
            strict = strict_schema(schema)
            self.assertEqual(strict["type"], "object")          # never a top-level anyOf
            for s in _walk(strict):
                self.assertNotIn("pattern", s)
                if s.get("type") == "object":
                    self.assertEqual(s["required"], list(s["properties"]))
                    self.assertIs(s["additionalProperties"], False)
                if s.get("type") == "array":
                    self.assertTrue(s["items"])

    def test_the_reply_comes_back_in_the_callers_shape(self):
        reply = {"reply": {"thought": "t", "tool": "add_event", "args": {
            "title": "Sync", "date": "2026-07-21", "start_time": "10:00", "end_time": "11:00",
            "attendees": None, "location": None}}}
        llm, _, _ = client([ok(json.dumps(reply)), ok('{"reply": {"thou')], model=self.MODEL)
        out = json.loads(llm.chat([], schema=schemas.reply_schema()))
        self.assertEqual(sorted(out), ["args", "thought", "tool"])
        self.assertEqual(sorted(out["args"]), ["date", "end_time", "start_time", "title"])
        self.assertEqual(llm.chat([], schema=schemas.reply_schema()), '{"reply": {"thou')

    def test_empty_cells_survive(self):
        rows = {"filename": "a.xlsx", "rows": [["a", None], [1, 2]], "sheet_name": None}
        out = json.loads(from_strict(json.dumps(rows), schemas.args_schema("create_spreadsheet")))
        self.assertEqual(out, {"filename": "a.xlsx", "rows": [["a", None], [1, 2]]})

    def test_a_free_form_value_is_refused_not_loosened(self):
        llm, s, _ = client([], model=self.MODEL)
        with self.assertRaises(RuntimeError):
            llm.chat([], schema={"type": "object"})
        self.assertEqual(s.sent, [])


class TestFailures(unittest.TestCase):
    def test_a_short_rate_limit_is_waited_out(self):
        llm, _, slept = client([Resp(429, headers={"retry-after": "3"}), ok("hi")])
        self.assertEqual(llm.chat([]), "hi")
        self.assertEqual(slept, [3.5])
        self.assertEqual(llm.calls, 1)

    def test_a_daily_cap_stops_the_run(self):
        llm, _, _ = client([Resp(429, headers={"retry-after": "3600"})])
        with self.assertRaises(Stop):
            llm.chat([])

    def test_a_rejected_generation_is_the_models_reply(self):
        llm, _, _ = client([Resp(400, {"error": {"code": "tool_use_failed",
                                                 "failed_generation": "<function=done>"}})])
        self.assertEqual(llm.chat_tools([], []), {"content": "<function=done>", "tool_calls": []})
        self.assertEqual(llm.calls, 1)

    def test_an_unsupported_option_is_an_error_not_an_outage(self):
        llm, _, _ = client([Resp(400, {"error": {"message": "This model does not support "
                                                            "response format `json_schema`"}})],
                           model="openai/gpt-oss-20b")
        self.assertFalse(llm.supports_schema())
        llm, _, _ = client([Resp(400, {"error": {"message": "bad request"}})])
        with self.assertRaises(RuntimeError):
            llm.chat([])

    def test_bad_key_and_dead_network_stop(self):
        llm, _, _ = client([Resp(401)])
        with self.assertRaises(Stop):
            llm.chat([])
        import requests
        llm, _, _ = client([requests.ConnectionError("down")] * 6)
        with self.assertRaises(Stop):
            llm.chat([])

    def test_missing_key_and_unknown_model(self):
        import os
        old = os.environ.pop("GROQ_API_KEY", None)
        try:
            with self.assertRaises(Stop):
                GroqLLM()
        finally:
            if old is not None:
                os.environ["GROQ_API_KEY"] = old
        s = Session([Resp(200, {"data": [{"id": "llama-3.3-70b-versatile"}]})])
        with self.assertRaises(Stop) as ctx:
            check_model("llama-3.1-8b-instant", api_key="k", session=s)
        self.assertIn("llama-3.3-70b-versatile", str(ctx.exception))


class TestWithTheRunner(unittest.TestCase):
    def test_groq_model_name_gets_the_8b_profile(self):
        groq, ollama = profiles.for_model("llama-3.1-8b-instant"), profiles.for_model("llama3.1:8b")
        self.assertEqual({k: v for k, v in groq.to_dict().items() if k not in ("label", "rationale")},
                         {k: v for k, v in ollama.to_dict().items() if k not in ("label", "rationale")})

    def test_native_condition_runs_through_the_client(self):
        task = next(t for t in suite("dev") if t.family == "reminder")
        calls, answer = FAMILIES[task.family].oracle(task)
        script = calls + [("done", {"summary": answer})]
        responses = [ok(tool_calls=[{"id": f"c{i}", "type": "function", "function": {
            "name": n, "arguments": json.dumps(a)}}]) for i, (n, a) in enumerate(script)]
        llm, _, _ = client(responses)
        rec, _ = runner.run_one(task, conditions.get("native"), "llama-3.1-8b-instant", 20, llm)
        self.assertTrue(rec["passed"], rec["reasons"])

    def test_an_outage_stops_the_run_and_records_nothing(self):
        before = (set(TOOLS), agent.WAIT_GUARD)

        def factory(t, s, task):
            llm, _, _ = client([Resp(429, headers={"retry-after": "9999"})])
            return llm

        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(Stop):
                runner.run("llama-3.1-8b-instant", ["shipped"], split="dev", llm_factory=factory,
                           env={"provider": "groq", "model_digest": None, "ollama_version": None},
                           name="x", results_root=root, ledger=f"{root}/l", progress=lambda s: None)
            _, records = runner.load(f"{root}/x")
            self.assertEqual(records, [])
        self.assertEqual((set(TOOLS), agent.WAIT_GUARD), before)


if __name__ == "__main__":
    unittest.main()
