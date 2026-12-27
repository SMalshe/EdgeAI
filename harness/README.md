# harness

The agent itself. Everything else in the repository runs it, displays it or
measures it.

**Read first**

| File | What it does |
|---|---|
| `agent.py` | The two loops: `run_raw` (baseline) and `run_harness` (the real one) |
| `tools.py` | The tools the model can call, and the validation of each call |
| `world.py` | The simulated office those tools act on |
| `llm.py` | The Ollama client. Counts every call against the budget |

**What the loop uses**

| File | What it does |
|---|---|
| `profiles.py` | Tuning for each model |
| `memory.py` | Facts remembered between runs |
| `office.py` | Creates real `.pptx` and `.xlsx` files |
| `chat.py` | Conversations, so a follow-up task has context |
| `narrate.py` | Describes each step in plain words |

**Access to real things** (all off by default)

| File | What it does |
|---|---|
| `fs_tools.py` | Real files, limited to the folders you name |
| `mcp_bridge.py`, `mcp_config.py` | Real mail and calendar accounts. See [`mcp/`](../mcp/README.md) |
| `mailmode.py` | Marks simulated mail as simulated |
| `mailbox.py`, `calendars.py` | Sent mail and drafts; asking every calendar at once |

**Optional features and experiments** (all off by default)

| File | What it does |
|---|---|
| `toolrouter.py` | Shows only the tools a task needs, chosen once per task |
| `injection.py` | The same, chosen again before every step. See [`routing/`](../routing/README.md) |
| `embed.py` | Matches tools and memories by meaning instead of keywords |
| `schemas.py` | Restricts the model's output to valid tool calls |
| `model_router.py` | Uses different models for planning, acting and checking |
| `tuner.py` | Adjusts a profile from the agent's own run logs |

## Switches

Optional features are module-level variables, and their defaults reproduce the
original measured harness: `agent.ABLATE` turns parts off, while
`agent.SCHEMA_DECODE`, `agent.DEFENCES`, `agent.INJECT` and `agent.ROUTE_TOOLS`
turn features on. [`bench/conditions.py`](../bench/conditions.py) is the one
place that sets them for experiments, and puts them back afterwards.

## Adding a tool

Add an entry to `TOOLS` in `tools.py` with a description, parameters, an example
and a function to run. The prompt, validation and schemas are built from that
entry. If the tool changes something, add it to `BASE_WRITE_TOOLS` in `agent.py`
too, so the guards apply. A new built-in tool changes the baseline prompt, so
register experimental ones only when they are needed, as `mailbox.py` does.
