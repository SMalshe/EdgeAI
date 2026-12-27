# Glossary

**The agent**

| Term | Meaning |
|---|---|
| **Harness** | The code around the model that plans, repairs, checks and remembers. [`harness/agent.py`](../harness/agent.py), `run_harness` |
| **Raw loop** | The same model and tools with none of that help. The baseline. `run_raw` |
| **Tool** | A function the model can ask for, such as `read_email`. [`harness/tools.py`](../harness/tools.py) |
| **World** | The simulated office the tools act on. [`harness/world.py`](../harness/world.py) |
| **Profile** | One model's tuning: planning, checking, reply length. [`harness/profiles.py`](../harness/profiles.py) |
| **Call budget** | The most model calls one run may make. Planning and checking count too |
| **Repair** | Fixing a nearly correct call without asking the model again |
| **Guard** | A check that questions a valid call that looks like a mistake. It asks once, then gives way |
| **Verifier** | The check that compares the task with what was done before accepting "done" |
| **Observation** | A tool's result, as shown to the model |
| **Episode** | One complete run, with its transcript and counters |

**Real accounts and hardware**

| Term | Meaning |
|---|---|
| **MCP** | Model Context Protocol, a standard way to plug tools into an agent. Used here for Gmail, Outlook and Teams |
| **Draft mode** | The default for real accounts: the agent can read and write drafts, but cannot send |
| **Ollama** | The program that runs the model locally |
| **NPU** | A laptop's AI chip. Here, the Hexagon in Snapdragon PCs |
| **GenieX** | Qualcomm's program for running models on that chip |
| **Shim** | A small translator that makes GenieX look like Ollama |

**The research**

| Term | Meaning |
|---|---|
| **Condition** | One setup being compared, such as `raw`, `harness` or `harness-no-plan` |
| **Ablation** | Switching off one part to see what it was worth |
| **Split** | A group of tasks kept apart, such as `dev` for development and `heldout` for final tests |
| **Scenario** | A generated task with its own inbox, calendar and definition of success |
| **Family** | Scenarios built from the same template |
| **Oracle** | A stand-in that already knows the right answer, used to find the best possible result |
| **Routing** | Showing the model only the tools it is likely to need |
| **Injection** (tools) | Routing decided again before every step. [Plan 7](plans/7-probabilistic-tool-injection.md) |
| **Prompt injection** | An attack: instructions hidden in an email or file. [Plan 6](plans/6-prompt-injection-testing.md) |
| **Distillation** | Training a small model on a better system's successful runs |
| **pass^k** | The chance that *k* attempts at a task all succeed |
