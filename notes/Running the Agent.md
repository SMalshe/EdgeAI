---
tags: [howto]
---

# Running the Agent

## Where it lives

[run_agent.py](../standalone/agents/8b/run_agent.py) computes its import root as
`dirname(dirname(HERE))`: it expects to sit at `<project>/agents/<size>/` with
`<project>/harness/` beside it, which is `standalone/`. The older flat copy that
used to sit at the repository root is now in `legacy/` and is not runnable.

## Invoking it

```bash
cd standalone/agents/8b
python3 run_agent.py "Find a free hour on Thursday and book it as Deep work"
python3 run_agent.py            # interactive prompt
```

[run.ps1](../standalone/agents/8b/run.ps1) is the Windows wrapper. It pins the
interpreter of the original lab machine (`C:\Users\Lab User\SAIL\python`), so
on any other Windows machine call `run_agent.py` directly as above.

Prerequisites: Ollama serving on `127.0.0.1:11434` with `llama3.1:8b` pulled,
`requests`, plus `python-pptx` and `openpyxl` for the document [[Tools|tools]].
Everything is portable: `--shell` uses PowerShell on Windows and your login
shell elsewhere, and the [[Real-Computer Mode|deny-list]] follows the platform.

## The easy way: [[Agent Lab]]

```bash
./"Agent Lab.command"
```

Opens a local web console — pick the agent, pick an installed model, type a
task, watch it run, and click the generated `.pptx` / `.xlsx` to view them in
the browser. Nothing below is required for a demo.

## Startup banner

A healthy run prints, before any model call:

```
[Agent 8B] fully on-device via http://127.0.0.1:11434
  harness profile: balanced — 5-step plan, 2 verify round(s), loop-break on, out<=700 tok, ctx 8192
    why: A strong general 8B with good instruction-following and JSON. ...
  model: llama3.1:8b
  budget: 20 LLM calls
```

Those numbers come from the `llama3.1:8b` entry in
[profiles.py:119-126](../standalone/harness/profiles.py#L119-L126) — see
[[Harness Profiles]]. If the endpoint is not loopback the runner asserts out
before any of it ([run_agent.py:129](../standalone/agents/8b/run_agent.py)).

## What to expect at 8B

Tens of seconds per step on CPU — usable, not interactive. A 4-step task is a
couple of minutes; budget accordingly before starting something with `--root`
and a 40-call ceiling.

Multi-step office tasks — read an email, extract the numbers, build the deck,
reply — are within reach and are roughly where the ceiling sits for anything
you want done unattended.

## Related

- [[Flags]] · [[Persistent State]] · [[Open Questions]]
