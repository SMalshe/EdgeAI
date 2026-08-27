# legacy

The first version of the agent, which used to sit in the repository root.

It is superseded by [`standalone/agents/8b/`](../standalone/agents/8b/), which
is the copy every launcher and the web UI actually run. The two diverged: this
one predates MCP support, real mail, tool routing and the self-tuning loop, and
its `run.ps1` points at a hard-coded Python path on a Windows lab machine.

Kept rather than deleted because two things in here are real history rather
than code:

- `memory/memory.jsonl` — facts the agent learned in early sessions
- `templates/Run Log.md` — the note template those runs were written up with

Nothing here is on any code path. If you are looking for the agent, it is in
[`standalone/`](../standalone/).
