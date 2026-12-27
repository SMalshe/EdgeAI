"""JSON schemas built from the tool registry, for schema-constrained decoding.

Ollama's `format` (and Groq's json_schema response format) accepts a full JSON
schema, and the server will then only sample tokens the schema allows. A reply
built that way cannot name a tool that does not exist, misspell a parameter,
or leave out a required one - the mistakes stages 3-5 of the harness (lenient
parsing, repair_args, validate_call) exist to catch after the fact.

What a schema cannot do is pick the right VALUE: it can force a date to look
like YYYY-MM-DD, not make it the right day. So normalization and the task-date
cross-check stay in the loop either way.

Two shapes for one reply, which plan 1 compares:

  union      reply_schema(): anyOf over whole {thought, tool, args} objects,
             one per tool, so each tool name is bound to its own arguments.
             Exact; the grammar grows with the number of tools in view.
  two_step   pick_schema() for {thought, tool} first, then args_schema(tool)
             for the arguments alone. Small grammars, one extra call per step.

"thought" comes first in every shape so the model reasons before it commits
(format restrictions cost reasoning when the answer has to come first).

The registry describes parameter types in prose ("string YYYY-MM-DD", "list of
rows, ..."). The built-in tools are mapped strictly: param_schema raises on a
description it does not recognise, because a silent fallback to "string"
would break the one tool whose argument is not a string and the benchmark
would measure a broken schema as a weak idea. MCP tools carry a JSON type
name in their description and are mapped from that; anything still unknown
becomes an unconstrained value when strict=False, which is what the app uses -
a real account's tool must never be made uncallable by a schema that will not
compile.
"""
import re

from .tools import TOOLS

SLIDE = {"type": "object",
         "properties": {"title": {"type": "string"},
                        "bullets": {"type": "array", "items": {"type": "string"}}},
         "required": ["title"]}

DATE = {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"}
TIME = {"type": "string", "pattern": r"^\d{2}:\d{2}$"}

_JSON_TYPES = {"string", "number", "integer", "boolean", "array", "object"}


def param_schema(tdesc, strict=True):
    """JSON schema for one parameter, read from its human-written description."""
    d = str(tdesc).strip().lower()
    if d.startswith("list of rows"):
        return {"type": "array", "items": {"type": "array"}}
    if d.startswith('list of {"title"'):
        return {"type": "array", "items": SLIDE}
    if d.startswith("list of"):
        return {"type": "array", "items": {"type": "string"}}
    if d.startswith("string yyyy-mm-dd"):
        return dict(DATE)
    if d.startswith("string 24h hh:mm"):
        return dict(TIME)
    if d.startswith("string"):
        return {"type": "string"}
    # MCP tools: "<json type> — description" (harness/mcp_bridge.py)
    first = re.split(r"[\s—,-]+", d, maxsplit=1)[0]
    if first in _JSON_TYPES:
        return {"type": first}
    if strict:
        raise ValueError(f"no schema mapping for parameter description {tdesc!r}")
    return {}


def args_schema(name, strict=True):
    """JSON schema for a tool's arguments."""
    spec = TOOLS[name]
    if isinstance(spec.get("schema"), dict):      # adapters may carry their own
        return spec["schema"]
    params = spec["params"]
    return {"type": "object",
            "properties": {p: param_schema(t, strict) for p, (t, _) in params.items()},
            "required": [p for p, (_, req) in params.items() if req]}


def tool_names(names=None):
    """The registered tools, limited to the given names when there are any."""
    return [n for n in TOOLS if names is None or n in names]


def reply_schema(names=None, strict=True):
    """One reply = one call, every tool bound to its own argument shape."""
    return {"anyOf": [
        {"type": "object",
         "properties": {"thought": {"type": "string"},
                        "tool": {"type": "string", "enum": [n]},
                        "args": args_schema(n, strict)},
         "required": ["thought", "tool", "args"]}
        for n in tool_names(names)]}


def pick_schema(names=None):
    """Step one of two_step: the reasoning and the tool name, no arguments."""
    return {"type": "object",
            "properties": {"thought": {"type": "string"},
                           "tool": {"type": "string", "enum": tool_names(names)}},
            "required": ["thought", "tool"]}


def plan_schema(names=None):
    """The plan step's reply: tool names from the registry, nothing else."""
    return {"type": "object",
            "properties": {"steps": {"type": "array", "items": {
                "type": "object",
                "properties": {"tool": {"type": "string", "enum": tool_names(names)},
                               "what": {"type": "string"}},
                "required": ["tool", "what"]}}},
            "required": ["steps"]}


VERDICT_SCHEMA = {"type": "object",
                  "properties": {"complete": {"type": "boolean"},
                                 "missing": {"type": "string"},
                                 "unrequested": {"type": "string"}},
                  "required": ["complete", "missing", "unrequested"]}

TRACE_SCHEMA = {"type": "object",
                "properties": {"reason": {"type": "string"},
                               "requested": {"type": "boolean"}},
                "required": ["reason", "requested"]}


def ollama_tools(names=None, strict=True):
    """The registry in the OpenAI/Ollama 'tools' format."""
    return [{"type": "function",
             "function": {"name": n, "description": TOOLS[n]["desc"],
                          "parameters": args_schema(n, strict)}}
            for n in tool_names(names)]
