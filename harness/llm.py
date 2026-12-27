"""Thin Ollama chat client with per-episode usage accounting."""
import json
import time

import requests

OLLAMA_URL = "http://127.0.0.1:11434"

# Optional observation hook for live watchers (the web UI sets it):
#   ("start", {"model", "role"})                     before the request goes out
#   ("token", {"text"})                              per streamed chunk
#   ("end",   {"model", "role", "output_tokens", "ms"})
# While a hook is installed the reply is streamed so a watcher can see it being
# written; the payload is otherwise identical, so sampling is unchanged. None by
# default, so the benchmark keeps making one non-streamed request per call.
STREAM_HOOK = None


def _check(resp, model):
    """Raise a readable error instead of requests' bare status line.

    Ollama puts the useful sentence in the response body - {"error": "model
    'x' not found, try pulling it first"} - and raise_for_status() throws the
    body away, so what reached the user was "404 Client Error: Not Found for
    url http://127.0.0.1:11434/api/chat", a loopback URL nobody can act on.
    Raised as RuntimeError so callers treat it like any other failed call; the
    verifier's fail-open and the runner's error event both already do.
    """
    if resp.status_code < 400:
        return
    try:
        detail = resp.json().get("error", "")
    except ValueError:
        detail = (resp.text or "").strip()[:200]
    raise RuntimeError(f"the model server refused the call for {model!r}: "
                       f"{detail or f'HTTP {resp.status_code}'}")


class LLM:
    """Client for one local Ollama model. Counts calls, tokens and time, which is what the call
    budget is enforced against."""

    def __init__(self, model, num_ctx=8192, temperature=0.0, timeout=900,
                 keep_alive="30m", seed=42):
        self.model = model
        self.num_ctx = num_ctx
        self.temperature = temperature
        # 42 is what every run before the benchmark's repeated trials used. A
        # trial at temperature > 0 needs its own seed or it is the same sample.
        self.seed = seed
        self.timeout = timeout
        self.keep_alive = keep_alive  # "0" evicts the model right after the call
        self.reset_usage()

    def reset_usage(self):
        """Zero the counters, for the start of a new run."""
        self.calls = 0
        self.prompt_tokens = 0
        self.output_tokens = 0
        self.wall = 0.0

    def resident_bytes(self):
        """Memory Ollama holds for its loaded models right now, or None."""
        try:
            r = requests.get(f"{OLLAMA_URL}/api/ps", timeout=3).json()
            return sum(m.get("size", 0) for m in r.get("models", []))
        except Exception:
            return None

    def chat(self, messages, force_json=False, num_predict=700, role=None,
             keep_alive=None, schema=None):
        """The reply's text. schema, when given, is a JSON schema the reply is
        constrained to - Ollama turns it into a grammar - and it takes the
        place of plain JSON mode."""
        return self._send(self._payload(messages, force_json, num_predict,
                                        keep_alive, schema), role)["content"]

    def chat_tools(self, messages, tools, num_predict=700, role=None, keep_alive=None):
        """Ollama's native tool calling: the model answers in its own trained
        tool-call format and the reply is the whole message, tool_calls
        included. The benchmark's 'native' baseline is the only caller."""
        payload = self._payload(messages, False, num_predict, keep_alive, None)
        payload["tools"] = tools
        return self._send(payload, role)

    def _payload(self, messages, force_json, num_predict, keep_alive, schema):
        """The request body for Ollama's /api/chat."""
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": bool(STREAM_HOOK),
            "keep_alive": keep_alive or self.keep_alive,
            "options": {
                "temperature": self.temperature,
                "seed": self.seed,
                "num_ctx": self.num_ctx,
                "num_predict": num_predict,
            },
        }
        if schema is not None:
            payload["format"] = schema
        elif force_json:
            payload["format"] = "json"
        return payload

    def _send(self, payload, role):
        """Send one request, streamed when someone is watching, and add its cost to the totals."""
        # role is accepted so a plain LLM is drop-in interchangeable with the
        # tiered ModelRouter (which selects a model from it); here it only
        # labels the stream events.
        hook = STREAM_HOOK
        if hook:
            hook("start", {"model": self.model, "role": role})
        t0 = time.time()
        if hook:
            message, data = self._chat_streamed(payload, hook)
        else:
            r = requests.post(f"{OLLAMA_URL}/api/chat", json=payload, timeout=self.timeout)
            _check(r, self.model)
            data = r.json()
            message = data.get("message") or {}
        self.calls += 1
        self.wall += time.time() - t0
        # The server's own split of the time. load + prompt is the time to first
        # token; prompt falling while prompt tokens do not is cache reuse.
        self.last_timing = {k: round(data.get(f"{src}_duration", 0) / 1e6, 1) for k, src in
                            (("load_ms", "load"), ("prompt_ms", "prompt_eval"), ("gen_ms", "eval"))}
        self.prompt_tokens += data.get("prompt_eval_count", 0)
        self.output_tokens += data.get("eval_count", 0)
        if hook:
            hook("end", {"model": self.model, "role": role,
                         "output_tokens": data.get("eval_count", 0),
                         "ms": int((time.time() - t0) * 1000)})
        return {"content": message.get("content", "") or "",
                "tool_calls": message.get("tool_calls") or []}

    def _chat_streamed(self, payload, hook):
        """Same request with stream=True: hand each chunk to the hook and
        return the joined message plus the final chunk (which carries usage)."""
        parts, calls, final = [], [], {}
        with requests.post(f"{OLLAMA_URL}/api/chat", json=payload,
                           timeout=self.timeout, stream=True) as r:
            _check(r, self.model)
            for line in r.iter_lines(decode_unicode=True):
                if not line:
                    continue
                chunk = json.loads(line)
                msg = chunk.get("message", {})
                piece = msg.get("content", "")
                if piece:
                    parts.append(piece)
                    hook("token", {"text": piece})
                calls.extend(msg.get("tool_calls") or [])
                if chunk.get("done"):
                    final = chunk
        return {"content": "".join(parts), "tool_calls": calls}, final
