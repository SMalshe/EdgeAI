---
tags: [moc, agent]
---

# Agent Lab: the notes

An on-device agent harness built around `llama3.1:8b` served by a **local Ollama
server** at `127.0.0.1:11434`. The runner asserts the endpoint is loopback and
refuses anything else.

The underlying claim the project exists to test:

> The model is not the agent. The model is one component inside a loop that
> supplies the structure, the checking, and the memory.

[[Raw vs Harness]] is the experiment that measures it: same model, same tools,
same call budget, ten pieces of scaffolding added or removed. Across 240 paired,
blind-graded runs the harness took completion from 43.3% to 66.7% (the deck is
in `docs/`).

## Research

| Note | What it covers |
|---|---|
| [[Raw vs Harness]] | The ablation: what the scaffolding is actually worth, and what keeps it fair |
| [[Agent Loop]] | Plan → act → verify, and every repair stage in between |
| [[Harness Repair]] | How a broken model reply becomes a valid tool call |
| [[Harness Profiles]] | Per-model tuning: the knobs, and all five lineups |
| [[Self-Tuning]] | The harness moving its own profile knobs from its run logs |
| [[Tool Routing]] | Showing the model only the tools a task needs |
| [[Determinism]] | Why two identical runs produce identical trajectories |

## The agent

| Note | What it covers |
|---|---|
| [[Architecture]] | The component stack: what sits between the runner and the model |
| [[Tools]] | The tool registry, and what real mode swaps in |
| [[Persistent State]] | What survives between runs, and how to factory-reset |
| [[Real-Computer Mode]] | `--root`, the sandbox guardrails, the confirmation flow |
| [[MCP Bridge]] | How MCP servers become tools, and the draft-mode guard |
| [[Real Accounts]] | Gmail / Outlook / Teams: setup, safety posture, tool-count limits |
| [[Model Tiers]] | `--tiers`, role routing, the LoRA adapter seam |
| [[Agent Lab]] | The desktop app |
| [[Flags]] | Full CLI flag reference |
| [[Running the Agent]] | How to run it, and what a healthy start looks like |

## Plans, history and open work

| Note | What it covers |
|---|---|
| [[Open Questions]] | Rough edges worth a decision |
| [[NPU Serving]] | Serving the model on the Snapdragon NPU. The adapter is built, in `npu/` |
| [[Ollama Shim]] | The first OpenAI-to-Ollama adapter. Replaced by `npu/ollama_shim.py` |
| [[llama.cpp Backend]] | The llama.cpp backend. Removed from the tree; kept for its measurements |
| [[Audit 2026-08-11]] | Backend and frontend audit, and what it fixed |
| [[Demo Video Plan]] | How the demo recording in `docs/demo/` was made |

## Where the code is

`harness/` is the loop, and the only place its behaviour is defined. `agents/8b/`
is the runnable agent and its state, and `webui/` is the app. The [README](../README.md)
maps every folder, and each folder has its own guide.

Where a note and the source disagree, the source wins.
