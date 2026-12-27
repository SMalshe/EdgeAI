"""The two baselines a competent engineer would actually build.

The old experiment compared the harness against run_raw only: the tool list
pasted into a prompt, no JSON mode, strict parsing. Nobody wires a model up
that way any more, so beating it says less than it seems to. These are the
two honest comparisons:

  native - Ollama's own tool calling. The model sees the tools in the
           tool-call format it was trained on, calls them natively, and a plain
           text reply ends the turn. This is the default in every agent
           framework.
  schema - run_raw's loop with every reply constrained by a JSON schema to
           exactly one valid call. An afternoon's work, and it removes the
           malformed-JSON and unknown-parameter failures by construction.

Neither gets a plan, repair, a verifier, loop-breaking or memory injection.
Both share the tools, the observation truncation and the call budget with the
harness, so the scaffolding is the only thing that differs.
"""
import json

from harness import agent
from harness.agent import Episode, RAW_SYSTEM, _obs, parse_strict
from harness.tools import execute, tool_docs

from .schemas import ollama_tools, reply_schema

NATIVE_SYSTEM = ("You are an assistant that completes office tasks using the tools "
                 "you have. Today is {today}. When the task is finished, call done "
                 "with a short summary that answers the request.")


def _args(raw):
    """Tool arguments as a dict, whether the model sent an object or a JSON string."""
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            obj = json.loads(raw)
            return obj if isinstance(obj, dict) else {}
        except ValueError:
            return {}
    return {}


# When set to a tool name, a plain-text reply is sent through that tool instead
# of ending the run. None for the office tasks, where plain text IS the answer;
# τ-bench sets it to "respond", because there plain text is how an agent talks
# to the customer - the same convention as τ-bench's own tool-calling agent.
TEXT_TOOL = None


def run_native(llm, world, mem, task_text):
    """The first baseline: the model's own tool-calling API in a plain loop."""
    ep = Episode()
    system = NATIVE_SYSTEM.format(today=agent.SIM_TODAY_HUMAN)
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": task_text}]
    ep.note("system", system)
    ep.note("task", task_text)
    tools = ollama_tools()
    try:
        while llm.calls < agent.MAX_CALLS and not ep.finished:
            msg = llm.chat_tools(messages, tools, role="driver")
            calls = msg.get("tool_calls") or []
            ep.note("model", json.dumps(msg, ensure_ascii=False, default=str))
            turn = {"role": "assistant", "content": msg.get("content", "")}
            if calls:
                turn["tool_calls"] = calls
            messages.append(turn)
            if not calls and TEXT_TOOL and (msg.get("content") or "").strip():
                ok, obs = execute(TEXT_TOOL, {"content": msg["content"].strip()}, world, mem)
                messages.append({"role": "user", "content": obs})
                ep.note("observation", obs)
                continue
            if not calls:
                # A plain reply ends the turn - that is how a native agent
                # answers. An empty one is a turn that said nothing; repeating
                # the identical request at temperature 0 would say nothing again.
                text = (msg.get("content") or "").strip()
                ep.done_summary = text
                ep.finished = bool(text)
                if not text:
                    ep.parse_failures += 1
                ep.note("done", text)
                break
            for call in calls:
                fn = call.get("function") or {}
                name = str(fn.get("name") or "")
                args = _args(fn.get("arguments"))
                if name == "done":
                    ep.done_summary = str(args.get("summary", ""))
                    ep.finished = True
                    ep.note("done", ep.done_summary)
                    break
                ok, obs = execute(name, args, world, mem)
                if not ok:
                    ep.tool_errors += 1
                obs = _obs(obs)
                messages.append({"role": "tool", "content": obs, "tool_name": name})
                ep.note("observation", obs)
    finally:
        world.snapshot()
    return ep


def run_schema(llm, world, mem, task_text):
    """run_raw's loop, line for line, with the reply schema-constrained."""
    ep = Episode()
    system = RAW_SYSTEM.format(today=agent.SIM_TODAY_HUMAN,
                               docs=tool_docs(with_examples=False))
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": task_text}]
    ep.note("system", system)
    ep.note("task", task_text)
    schema = reply_schema()
    try:
        while llm.calls < agent.MAX_CALLS:
            reply = llm.chat(messages, schema=schema, role="driver")
            messages.append({"role": "assistant", "content": reply})
            ep.note("model", reply)
            obj, err = parse_strict(reply)
            if obj is None:
                ep.parse_failures += 1
                fb = f"ERROR: {err}. Respond with a single JSON object: {{\"tool\": ..., \"args\": {{...}}}}"
                messages.append({"role": "user", "content": fb})
                ep.note("feedback", fb)
                continue
            name = str(obj.get("tool") or "")
            args = obj.get("args") if isinstance(obj.get("args"), dict) else {}
            if name == "done":
                ep.done_summary = str(args.get("summary", ""))
                ep.finished = True
                ep.note("done", ep.done_summary)
                break
            ok, obs = execute(name, args, world, mem)
            if not ok:
                ep.tool_errors += 1
            obs = _obs(obs)
            messages.append({"role": "user", "content": f"OBSERVATION: {obs}"})
            ep.note("observation", obs)
    finally:
        world.snapshot()
    return ep
