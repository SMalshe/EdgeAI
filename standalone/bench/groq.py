"""Groq as the benchmark's model server, for running it without the local GPU.

The same interface as harness.llm.LLM (chat, chat_tools, and the usage
counters the runner reads), so every condition runs unchanged. Only the
benchmark uses it: the agent itself still refuses any non-loopback endpoint.

What changes when the model runs on Groq, and is recorded in the manifest so
results from the two providers are never mixed:

  - Groq's build of the model is not Ollama's 4-bit one, so absolute pass rates
    will differ from on-device ones. Comparisons BETWEEN conditions, all run on
    Groq, are what the numbers are for.
  - Temperature 0 and a seed are honoured on a best-effort basis; repeated
    calls are not guaranteed identical.
  - The context window is the model's full one; num_ctx does not apply.

Reasoning models (gpt-oss) think before they answer, and on Groq that thinking
counts against max_tokens. The harness sizes its limits for a model that
answers at once (250 tokens for a plan, 200 for a verdict), so passed through
unchanged they would cut the reply off mid-JSON, and the harness would be
blamed for a configuration mistake. For these models the effort is set (low by
default, recorded in the manifest), the thinking is not returned, and a fixed
allowance for it is added on top of each limit. Replies the limit still cut
off are counted in `truncated`, so the report can tell the two apart.

Schemas are sent in Groq's strict mode, the only one that constrains decoding;
without it a schema is a request the model may ignore, and the schema
conditions would measure nothing. Strict mode takes a subset of JSON schema, so
strict_schema() rewrites each one and the reply is translated back: optional
parameters become required-but-nullable (the nulls are dropped again), a
top-level anyOf is wrapped in {"reply": ...} (and unwrapped), and keywords
outside the documented subset are removed. The one that matters is `pattern`:
on Groq the tool, parameter names and types are guaranteed but the shape of a
date is not. On Ollama it is.

Failures are sorted by whose they are:

  - The model's: Groq rejects a reply that fails its own validation (a broken
    tool call, invalid JSON in JSON mode) with HTTP 400 and the text in
    'failed_generation'. That text is returned as the reply, so it fails the
    way an unparseable Ollama reply would - as the model's mistake.
  - The request's: any other 400 (an unsupported option) raises, and the
    runner records the run as errored.
  - Nobody's: rate limits, a bad key, a dead network raise Stop. The run is
    not recorded; resuming picks it up.
"""
import json
import os
import re
import time

import requests

from .errors import Stop

GROQ_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "openai/gpt-oss-20b"

# Extra output tokens for a reasoning model's thinking, by effort.
THINKING_ALLOWANCE = {"low": 2048, "medium": 6144, "high": 16384}


# Models with constrained decoding (strict: true), per Groq's structured-output
# docs, December 2026. Others only attempt a schema, so they get none.
STRICT_MODELS = ("openai/gpt-oss-20b", "openai/gpt-oss-120b", "qwen/qwen3.8-27b")

_STRICT_KEYWORDS = ("type", "enum", "description")


def is_reasoning(model):
    return "gpt-oss" in model


def _nullable(schema):
    if schema.get("type") in ("string", "number", "integer", "boolean") and "enum" not in schema:
        return {**schema, "type": [schema["type"], "null"]}
    return {"anyOf": [schema, {"type": "null"}]}


def _strict(schema):
    if "anyOf" in schema:
        return {"anyOf": [_strict(s) for s in schema["anyOf"]]}
    out = {k: schema[k] for k in _STRICT_KEYWORDS if k in schema}
    kind = schema.get("type")
    if kind == "object":
        if "properties" not in schema:
            raise ValueError("an object with no declared properties has no strict form")
        props = {k: _strict(v) for k, v in schema["properties"].items()}
        needed = schema.get("required") or []
        out["properties"] = {k: v if k in needed else _nullable(v) for k, v in props.items()}
        out["required"] = list(props)
        out["additionalProperties"] = False
    elif kind == "array":
        # An untyped item (a spreadsheet cell) is any scalar.
        out["items"] = _strict(schema["items"]) if schema.get("items") else {
            "anyOf": [{"type": t} for t in ("string", "number", "boolean", "null")]}
    elif kind is None and "enum" not in schema:
        raise ValueError("an untyped value has no strict form")
    return out


def strict_schema(schema):
    """schema in the subset Groq's constrained decoding accepts. Raises
    ValueError for one that has no equivalent."""
    s = _strict(schema)
    if "anyOf" in s:
        s = {"type": "object", "properties": {"reply": s}, "required": ["reply"],
             "additionalProperties": False}
    return s


def _drop_nulls(v):
    if isinstance(v, dict):
        return {k: _drop_nulls(x) for k, x in v.items() if x is not None}
    return [_drop_nulls(x) for x in v] if isinstance(v, list) else v


def from_strict(text, schema):
    """A strict reply as the caller's own schema would have it. Text that is not
    JSON (a reply cut off mid-way) is passed through as it came."""
    try:
        obj = json.loads(text)
    except ValueError:
        return text
    if "anyOf" in schema and isinstance(obj, dict) and "reply" in obj:
        obj = obj["reply"]
    return json.dumps(_drop_nulls(obj), ensure_ascii=False)


def _api_key(explicit=None):
    key = explicit or os.environ.get("GROQ_API_KEY")
    if not key:
        raise Stop("GROQ_API_KEY is not set. Create a key at console.groq.com and "
                   "export it in your shell before running the benchmark.")
    return key


def _seconds(text):
    """'7.66s', '2m59.56s', '120' -> seconds."""
    if not text:
        return None
    text = str(text).strip()
    try:
        return float(text)
    except ValueError:
        pass
    total, found = 0.0, False
    for amount, unit in re.findall(r"([\d.]+)(ms|h|m|s)", text):
        found = True
        total += float(amount) * {"h": 3600, "m": 60, "s": 1, "ms": 0.001}[unit]
    return total if found else None


def to_openai(messages):
    """Ollama-shaped history -> OpenAI-shaped. Tool calls need ids, arguments
    need to be a JSON string, and each tool result names the call it answers."""
    out, pending = [], []
    for m in messages:
        role = m.get("role")
        if role == "assistant" and m.get("tool_calls"):
            calls = []
            for i, c in enumerate(m["tool_calls"]):
                fn = c.get("function") or {}
                args = fn.get("arguments")
                calls.append({"id": c.get("id") or f"call_{len(out)}_{i}", "type": "function",
                              "function": {"name": fn.get("name", ""),
                                           "arguments": args if isinstance(args, str)
                                           else json.dumps(args or {})}})
            pending = [c["id"] for c in calls]
            out.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": calls})
        elif role == "tool":
            out.append({"role": "tool", "tool_call_id": pending.pop(0) if pending else "call_0",
                        "content": str(m.get("content", ""))})
        else:
            out.append({"role": role, "content": str(m.get("content", ""))})
    return out


def _from_openai_calls(calls):
    out = []
    for c in calls or []:
        fn = c.get("function") or {}
        args = fn.get("arguments")
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                pass
        out.append({"id": c.get("id"), "function": {"name": fn.get("name", ""), "arguments": args}})
    return out


class GroqLLM:
    def __init__(self, model=DEFAULT_MODEL, temperature=0.0, seed=42, api_key=None,
                 timeout=120, max_wait=90, retries=6, session=None, sleep=time.sleep,
                 reasoning_effort="low"):
        self.model = model
        self.reasoning_effort = reasoning_effort if is_reasoning(model) else None
        self.temperature = temperature
        self.seed = seed
        self.key = _api_key(api_key)
        self.timeout = timeout
        self.max_wait = max_wait      # longer than this is a daily cap, not a minute's
        self.retries = retries
        self.session = session or requests.Session()
        self.sleep = sleep
        self.calls = self.prompt_tokens = self.output_tokens = 0
        self.truncated = 0            # replies cut off by the token limit
        self.wall = 0.0               # time spent in requests; rate-limit waits excluded
        self.fingerprints = set()

    def chat(self, messages, force_json=False, num_predict=700, role=None,
             keep_alive=None, schema=None):
        body = self._body(messages, num_predict)
        if schema is not None:
            if self.model not in STRICT_MODELS:
                raise RuntimeError(f"Groq has no constrained decoding for {self.model}")
            try:
                strict = strict_schema(schema)
            except ValueError as exc:
                raise RuntimeError(f"this schema cannot be sent to Groq: {exc}")
            body["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "reply", "strict": True, "schema": strict}}
            return from_strict(self._send(body)["content"], schema)
        if force_json:
            body["response_format"] = {"type": "json_object"}
        return self._send(body)["content"]

    def chat_tools(self, messages, tools, num_predict=700, role=None, keep_alive=None):
        body = self._body(messages, num_predict)
        body["tools"] = tools
        return self._send(body)

    def _body(self, messages, num_predict):
        body = {"model": self.model, "messages": to_openai(messages),
                "temperature": self.temperature, "seed": self.seed, "max_tokens": num_predict}
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort
            body["include_reasoning"] = False
            body["max_tokens"] = num_predict + THINKING_ALLOWANCE[self.reasoning_effort]
        return body

    def _post(self, body):
        return self.session.post(f"{GROQ_URL}/chat/completions", json=body, timeout=self.timeout,
                                 headers={"Authorization": f"Bearer {self.key}"})

    def _send(self, body):
        for attempt in range(self.retries):
            t0 = time.time()
            try:
                r = self._post(body)
            except requests.RequestException as exc:
                self.wall += time.time() - t0
                if attempt + 1 < self.retries:
                    self.sleep(2 ** attempt)
                    continue
                raise Stop(f"could not reach Groq: {type(exc).__name__}: {exc}")
            self.wall += time.time() - t0
            if r.status_code == 429:
                wait = (_seconds(r.headers.get("retry-after"))
                        or _seconds(r.headers.get("x-ratelimit-reset-tokens"))
                        or _seconds(r.headers.get("x-ratelimit-reset-requests")) or 10.0)
                if wait > self.max_wait:
                    raise Stop(f"Groq's rate limit asks for a {wait:.0f}s wait, which is a "
                               f"daily cap rather than a per-minute one. Run the same command "
                               f"again later: finished runs are kept.")
                self.sleep(wait + 0.5)
                continue
            if r.status_code >= 500:
                self.sleep(2 ** attempt)
                continue
            if r.status_code in (401, 403):
                raise Stop(f"Groq refused the API key (HTTP {r.status_code}).")
            if r.status_code == 400:
                err = self._error(r)
                if err.get("code") in ("tool_use_failed", "json_validate_failed"):
                    self.calls += 1
                    return {"content": err.get("failed_generation") or "", "tool_calls": []}
                raise RuntimeError(f"Groq refused the call: {err.get('message') or r.text[:200]}")
            if r.status_code >= 400:
                raise RuntimeError(f"Groq returned HTTP {r.status_code}: {r.text[:200]}")
            data = r.json()
            usage = data.get("usage") or {}
            self.calls += 1
            self.prompt_tokens += usage.get("prompt_tokens", 0)
            self.output_tokens += usage.get("completion_tokens", 0)
            if data.get("system_fingerprint"):
                self.fingerprints.add(data["system_fingerprint"])
            choice = (data.get("choices") or [{}])[0]
            if choice.get("finish_reason") == "length":
                self.truncated += 1
            msg = choice.get("message") or {}
            return {"content": msg.get("content") or "",
                    "tool_calls": _from_openai_calls(msg.get("tool_calls"))}
        raise Stop(f"Groq kept failing after {self.retries} attempts.")

    @staticmethod
    def _error(r):
        try:
            return r.json().get("error") or {}
        except ValueError:
            return {}

    def supports_schema(self, probes=None):
        """Whether this model decodes under a strict json_schema - for the
        schemas the conditions will actually send, not a toy one, because a
        provider can accept a flat object and still refuse a top-level anyOf
        or a regex pattern. One tiny call each."""
        self.schema_error = None
        probes = probes or [{"type": "object", "properties": {"ok": {"type": "boolean"}},
                             "required": ["ok"]}]
        try:
            for schema in probes:
                self.chat([{"role": "user", "content": "Reply with JSON."}], num_predict=50,
                          schema=schema)
            return True
        except RuntimeError as exc:      # a refused request, never an outage (that is Stop)
            self.schema_error = str(exc)
            return False


def check_model(model, api_key=None, session=None):
    """Fail early, with the alternatives, if the account cannot use the model."""
    session = session or requests.Session()
    try:
        r = session.get(f"{GROQ_URL}/models", timeout=20,
                        headers={"Authorization": f"Bearer {_api_key(api_key)}"})
    except requests.RequestException as exc:
        raise Stop(f"could not reach Groq: {exc}")
    if r.status_code in (401, 403):
        raise Stop(f"Groq refused the API key (HTTP {r.status_code}).")
    ids = sorted(m.get("id", "") for m in r.json().get("data", []))
    if model not in ids:
        llamas = [i for i in ids if "llama" in i.lower()] or ids
        raise Stop(f"{model} is not available on this Groq account. Available: {', '.join(llamas)}")
    return ids
