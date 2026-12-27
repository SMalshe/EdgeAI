---
tags: [todo]
---

# Open Questions

Read off the source, not from a live run: nothing here has been reproduced by
executing the agent.

## Run-log numbering collides in the CLI

The app numbers runs from the highest existing index
(`next_run_index()` in [webui/runner.py](../standalone/webui/runner.py)), but
the CLI still uses `n = len(os.listdir(log_dir)) + 1` in
[run_agent.py](../standalone/agents/8b/run_agent.py). That counts *files*, not
runs: with [[Model Tiers|--tiers]], `model_calls.jsonl` takes a slot, and after
a deleted log the next run silently overwrites an existing `run_NNN.json`. The
CLI should call the same helper.

## Unknown flags become task text

`parse_flags()` appends anything unrecognised to the task
([run_agent.py](../standalone/agents/8b/run_agent.py)), so `--tier` (typo) is
not an error: it becomes part of the prompt. Cheap fix: reject leading-`--`
tokens.

## Memory has no update or delete

[[Persistent State#How retrieval actually works|memory.py]] is append-only with
no dedupe. A corrected fact does not supersede the wrong one; both stay in the
file and both can match the same query. This is the failure mode the "learning
loop" grows into.

## Keyword retrieval misses paraphrases

Set-overlap on stopword-filtered tokens, no recency fallback. Precise, and
cheap enough to run identically for every model size, but "auth" will not
surface for "login". Embeddings would fix recall at the cost of a second
resident model, which fights the [[Model Tiers|one-model-resident]] design.

## MCP draft mode rests on a name regex

The [[MCP Bridge]] decides what transmits by pattern-matching tool names. A
server that names its send tool unusually would be exposed in `draft` mode. The
per-server allow/drop override exists for this, but it is opt-in: audit any
server with `--mcp-list` before pointing it at a real account.

## Which Snapdragon is it, actually

Earlier tuning assumed X1E (12 cores, 135 GB/s). The current Yoga Slim 7x ships
the **X2 Elite** (18 cores, ~228 GB/s). Unconfirmed, and it gates the
[[NPU Serving]] measurements.

## Global harness configuration

The runner sets module-level state on `harness.agent` ([[Architecture]]), so one
process runs one agent. Fine for a CLI; a blocker for anything concurrent, and
the web UI's hooks share the same constraint.

## Resolved

- **Two copies of the agent folder.** The root-level runner moved to `legacy/`;
  `standalone/agents/8b/` is the only runnable copy.
- **The deny-list did nothing on macOS.** `_default_deny()` in
  [fs_tools.py](../standalone/harness/fs_tools.py) now follows the platform and
  derives the project paths from `__file__`.
- **The verifier failed open silently.** The fallback verdict now carries an
  `unverified` reason in the episode log.
- **Tiers reported models they were not using.** This was specific to the
  [[llama.cpp Backend]], which has been removed.
