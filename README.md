# Agent Lab

An on-device AI agent, and the research behind it.

Agent Lab runs a small open model (`llama3.1:8b` on Ollama) entirely on your own
computer and uses it to work your mail, calendar, files, decks and
spreadsheets. Inference never leaves the machine: the runner asserts the model
endpoint is loopback and refuses anything else.

The question the project exists to test:

> The model is not the agent. The model is one component inside a loop that
> supplies the structure, the checking, and the memory.

[`harness/agent.py`](standalone/harness/agent.py) holds two loops over the same
tools and the same LLM-call budget: `run_raw`, a model wired to tools naively,
and `run_harness`, the same skeleton plus ten pieces of scaffolding. Across 240
paired, order-balanced, blind-graded runs, the harness took the same model from
**43.3%** to **66.7%** task completion. The deck in [`docs/`](docs/) has the
method and the figures; [`notes/Raw vs Harness.md`](notes/Raw%20vs%20Harness.md)
explains what keeps the comparison fair.

The code that produced those figures is not in this repository.
[`standalone/bench/`](standalone/bench/) is its replacement, built to answer
what the original could not: whether the harness beats the baselines people
actually build, which of its parts earn their place, whether the gain holds on
tasks it was never tuned against, and how reliably it holds. It has not been
run against a model yet, so it has no numbers to quote.

---

## Get it running

1. **Install [Ollama](https://ollama.com/download)**: this is what runs the
   model locally. Nothing else needs to be installed by hand.
2. **Start Agent Lab.** Double-click `Agent Lab.command` on macOS, or
   `Agent Lab.ps1` on Windows. The first launch installs the Python packages
   and opens the app in its own window.
3. **Follow the setup screen.** It checks the four things a run needs (the
   packages, Ollama, the Ollama server, and the model) and offers to fix each
   one it can, including downloading the model with a progress bar.

If you would rather do it yourself:

```bash
python3 -m pip install -r requirements.txt
cd standalone && python3 -m webui.app
```

Or run a single task from the command line:

```bash
python3 standalone/agents/8b/run_agent.py "Find a free hour on Thursday and book it as Deep work"
```

The app binds to loopback only, so it is reachable from this computer and
nowhere else.

**Requires** Python 3.9+ and roughly 6 GB of disk for an 8B model. It runs on
CPU, so expect tens of seconds per step rather than an instant answer.

Run the tests with:

```bash
cd standalone && python3 -m unittest discover -s tests
```

Run the benchmark with:

```bash
cd standalone && python3 -m bench run --model llama3.1:8b
```

It uses Ollama unless you add `--provider groq`, which runs the model on Groq
and needs `GROQ_API_KEY` (see the [bench README](standalone/bench/README.md)).

Each of the six [future plans](future%20plans/README.md) is one command. The dry
run shows what it will do, what it costs and what you still need to install:

```bash
cd standalone && python3 -m bench plan 1 --dry-run
```

---

## What is in here

| Folder | What it holds |
|---|---|
| [`standalone/`](standalone/) | The agent: the harness, the tools, the desktop app, the tests. This is the code that runs. |
| [`notes/`](notes/) | The design and research notes, as an Obsidian vault. Why each part works the way it does. Start at [`Home.md`](Home.md). |
| [`docs/`](docs/) | The EdgeHarness project deck, the source of the benchmark figures. |
| [`demo/`](demo/) | The demo recording and the scripts that drive it. |
| [`legacy/`](legacy/) | The superseded first version of the agent. Nothing here is on a code path. |
| [`future plans/`](future%20plans/) | Six research plans, their code built, each run with `python3 -m bench plan N`. |

Inside `standalone/`:

| Path | What it holds |
|---|---|
| `harness/` | The loop, the tools, the profiles, the self-tuner, the MCP bridge |
| `bench/` | The benchmark: generated tasks, state graders, baselines, ablations, statistics, τ-bench adapter, plan runner. See its [README](standalone/bench/README.md) |
| `distill/` | Fine-tuning a small model on the harness's own passed runs (future plan 4). See its [README](standalone/distill/README.md) |
| `agents/8b/` | The runnable agent: `config.json`, `run_agent.py`, and its persistent state |
| `webui/` | The desktop app (a local web server plus a static front end) |
| `mcp/` | The registry of MCP servers for real Gmail / Outlook / Teams, and a self-test server |
| `tests/` | The unit tests |
| `tools/` | Maintenance scripts |

`Agent Lab.command` (macOS) and `Agent Lab.ps1` (Windows) are the launchers, and
`requirements.txt` is what they install from.

---

# How the agent works

## 1. How the system is put together

```
run_agent.py                 agents/8b: config, flags, state paths, banner
  ├─ harness/llm.py              Ollama client (temp 0, seed 42, usage counters)
  │   or model_router.py         tiered variant, one model resident (--tiers)
  ├─ harness/world.py            simulated office: inbox, calendar, messages,
  │                              reminders, persisted to workspace/state.json
  ├─ harness/office.py           REAL .pptx / .xlsx writing (python-pptx, openpyxl)
  ├─ harness/fs_tools.py         REAL file tools, opt-in via --root
  ├─ harness/mcp_bridge.py       REAL MCP servers as tools, opt-in via --mcp
  ├─ harness/memory.py           long-term memory (JSONL + keyword retrieval)
  ├─ harness/profiles.py         per-model harness tuning
  ├─ harness/toolrouter.py       per-task tool selection, opt-in via --route-tools
  ├─ harness/tuner.py            self-tuning of profile knobs from run logs
  ├─ harness/tools.py            the tool registry + validation
  └─ harness/agent.py            run_raw() and run_harness(): the two loops
```

[`run_agent.py`](standalone/agents/8b/run_agent.py) is a thin shell; only
`config.json` names the model. It:

1. reads `config.json`, asserts the Ollama URL is local,
2. parses flags, decides the LLM call budget (the model's profile sets the
   default, 50 for the 8B, and real files or real mail raise it to at least 40),
3. opens `workspace/` as a **persistent** world and `memory/memory.jsonl`,
4. builds either a plain `LLM` or a tiered `ModelRouter`,
5. calls `run_harness(llm, world, mem, task)`,
6. prints what happened and writes `logs/run_NNN.json`.

Determinism: `temperature=0`, `seed=42`, `num_ctx` from config. Two runs of the
same task against the same state produce the same trajectory.

---

## 2. The loop, step by step

`run_harness()` in [`harness/agent.py`](standalone/harness/agent.py). One tool call
per model reply, JSON only.

```mermaid
flowchart TD
    T([task]) --> MEM["inject matching long-term<br/>memories into the prompt"]
    MEM --> PLAN["plan: tool names only<br/>invalid names dropped"]
    PLAN --> CALL["model reply<br/>format=json, one tool call"]
    CALL --> PARSE{parses?}
    PARSE -- no --> FB["corrective feedback<br/>(a repeated bad reply is<br/>deleted from context)"]
    FB --> CALL
    PARSE -- yes --> ISDONE{"done()?"}

    ISDONE -- no --> REPAIR["repair and normalize args:<br/>near-miss names renamed,<br/>unknown dropped,<br/>tomorrow -> YYYY-MM-DD"]
    REPAIR --> CHECKS["cross-checks:<br/>params valid<br/>date agrees with the task<br/>write named by the plan<br/>planned read before writing<br/>no identical call vs<br/>an unchanged world"]
    CHECKS -- questioned --> FB
    CHECKS -- ok --> EXEC["execute the tool<br/>OBSERVATION into context"]
    EXEC --> CALL

    ISDONE -- yes --> VERIFY{"verifier: requirements vs<br/>actions and their results"}
    VERIFY -- "incomplete:<br/>gap quoted" --> FB
    VERIFY -- "complete, or<br/>errored: fail open" --> FIN(["episode ends<br/>world snapshotted<br/>(even on crash or Stop)"])
```

Every box above is paid out of the same call budget as the work itself, and
every arrow into *corrective feedback* is a question, not a block: a call the
model repeats after being questioned is allowed to run.

**Setup.** Relevant long-term memories are retrieved (`mem.search(task, k=3)`,
keyword overlap, matches only, never a recency fallback) and injected into the
system prompt. The prompt carries the response shape, the rules, and the full
tool docs *with a worked example per tool*.

**Plan.** One call asks for a tool-grounded plan: `{"steps":[{"tool":...,
"what":...}]}`. Every step naming a tool that does not exist is dropped, and
the plan re-enters the context as short numbered guidance. The plan *request*
is popped from the context so the model never sees its own planning prose again.
Free-form prose is never allowed to become an instruction the model then obeys.

**Act.** Then, until `done` is accepted or the budget runs out:

| stage | what happens |
|---|---|
| decode | `format=json`: grammar-constrained, so the reply is JSON or nothing |
| parse | strict `json.loads`; on failure, fence-strip → brace-match → trailing-comma repair |
| repair | near-miss parameter names renamed onto missing required ones (`difflib`, cutoff 0.5); unknown parameters dropped; top-level args lifted into `args` |
| normalize | `date` → `YYYY-MM-DD` ("tomorrow", "next tuesday", "Jul 23", "7/23" all resolve against the clock); `time`/`start_time`/`end_time` → 24h `HH:MM` ("2pm" → `14:00`) |
| validate | missing/unknown parameters caught **before** execution; feedback quotes the tool's correct example |
| dedupe | an identical call may repeat up to a per-profile budget while the world is unchanged; a call that FAILED gets no repeat budget, since rerunning it reproduces the error |
| cross-check | a well-formed date the model wrote itself is compared against the date the task names ("Wednesday" cannot become a Monday unnoticed); a write the model's own plan never proposed, or a write before the planned read, is questioned once and allowed on insistence |
| execute | tool runs; result truncated to 2000 chars and fed back as `OBSERVATION:` |

**Finish.** When the model calls `done`, a **verifier** call re-reads the task
against the log of actions actually taken (with each action's RESULT, so it
can see that the file it is about to demand already exists) and answers
`{"complete": bool, "missing": str}`. If incomplete, `done` is rejected, the
gap is quoted back, and the loop continues. Up to two verify rounds. On any
verifier error it defaults to `complete: true` rather than trapping the agent,
and marks the verdict as unverified in the log.

**Repetition handling.** Models fall into loops, and a repeated exchange sitting
in the context is itself the attractor pulling them back. So the harness does
two things: it refuses to re-execute the duplicate, and it *deletes the older
copy of the exchange from the message list* before restating the task. Two
`think` calls in a row also earn a "stop thinking and act" nudge.

**Budget honesty.** Plan, verify and every repair round are paid out of the same
`MAX_CALLS` counter as ordinary tool calls. The scaffolding does not get free
turns.

---

## 3. The tools

Simulated-office mode (the default) exposes 16 tools from
[`harness/tools.py`](standalone/harness/tools.py):

`list_emails` · `read_email` · `send_email` · `list_events` · `add_event` ·
`update_event` · `cancel_event` · `send_message` · `set_reminder` ·
`create_presentation` · `create_spreadsheet` · `read_spreadsheet` · `think` ·
`save_memory` · `recall_memories` · `done`

`create_presentation` and `create_spreadsheet` write **real** files: open the
`.pptx` / `.xlsx` in `workspace/files/` in PowerPoint or Excel. A cell string
beginning with `=` becomes a live formula.

The simulated clock is fixed at **Monday, 2026-07-20** so date reasoning is
reproducible. In `--root` mode the harness is switched to the real system date
instead.

---

## 4. State that survives between runs

All under `standalone/agents/8b/`:

| path | contents |
|---|---|
| `workspace/state.json` | inbox, calendar, sent mail, chat messages, reminders: seeded with demo fixtures on first run, then evolves |
| `workspace/files/` | the real `.pptx` / `.xlsx` the agent produced |
| `memory/memory.jsonl` | long-term memory; say "remember that ..." and later runs get it injected automatically |
| `chat/threads.json` | the app's conversation threads |
| `logs/run_NNN.json` | full transcript: system prompt, plan, every model reply, repairs, observations, verdicts, metrics |
| `logs/model_calls.jsonl` | per-call tier/token/latency records (`--tiers` only) |

Any task whose wording overlaps a stored fact gets it injected into the system
prompt automatically, without the model having to call `recall_memories`. That
is the whole learning loop: `save_memory` in one episode, keyword-matched
injection in the next.

Delete `workspace/state.json` and `memory/memory.jsonl` to factory-reset the
agent.

---

## 5. Real-computer mode

`--root` swaps the fake office for real files under one folder, Codex /
Claude-Code style. Repeat it for several folders; each stays its own sandbox.

```bash
python3 standalone/agents/8b/run_agent.py --root ~/sandbox "Tidy these notes into folders"
python3 standalone/agents/8b/run_agent.py --root . --shell "What changed in this project today?"
```

Tools added: `list_dir`, `read_file`, `write_file`, `append_file`,
`delete_path`, `move_path`, `search_files`, and with `--shell`, `run_command`.
The simulated office tools are dropped in this mode (a fake inbox is a known
distraction), leaving the file tools plus `think`, `save_memory`,
`recall_memories`, `done`.

Guardrails in [`harness/fs_tools.py`](standalone/harness/fs_tools.py): every path is
resolved against the root and must stay inside it (`..`, absolute paths and
variable expansion are all blocked after resolution); a platform-aware deny-list
keeps the OS directories, the Python interpreter, and this project's `harness/`
and `webui/` unwritable even if the root is `/`; overwrite, delete, move and
shell each prompt for y/n confirmation, and a declined action comes back as an
error telling the model not to retry it. `--yolo` turns the prompts off.

8B is the smallest size where a real-folder task usually goes through cleanly on
the first attempt. It still gets a sandbox, not your home folder.

---

## 6. Real accounts

`--mcp` connects Gmail, Outlook or Teams through off-the-shelf MCP servers
listed in [`mcp/servers.json`](standalone/mcp/servers.json). Inference stays
local; the tool calls themselves go to Google or Microsoft.

```bash
python3 standalone/agents/8b/run_agent.py --mcp gmail,ms365 "Draft a reply to the budget thread"
python3 standalone/agents/8b/run_agent.py --mcp-help
```

Draft mode is the default: tools that transmit to a person are never shown to
the model, and every write is confirmed. `--mcp-live` allows sends. See
[`mcp/README.md`](standalone/mcp/README.md) and
[`notes/Real Accounts.md`](notes/Real%20Accounts.md).

---

## 7. Model tiers

`--tiers` routes calls through
[`harness/model_router.py`](standalone/harness/model_router.py). Each call carries a
role (`driver` chooses the next tool, `router` plans, `verifier` runs the
pre-`done` check) and the default lineup points all three at the agent's
model, so **exactly one model stays resident in RAM**. A `deep` tier is declared
(`keep_alive: "0"`, evicted immediately after use) but nothing invokes it
automatically. Per-tier token and latency totals print at the end and append to
`logs/model_calls.jsonl`.

```bash
python3 standalone/agents/8b/run_agent.py --tiers "Summarise the README and write a one-line TODO file"
python3 standalone/agents/8b/run_agent.py --tiers --small llama3.2:3b "..."   # 3B plans and verifies; 2 models resident
python3 standalone/agents/8b/run_agent.py --tiers --deep qwen2.5:32b "..."    # heavier on-demand tier
```

`--small llama3.2:3b` is the most useful variant: planning and verification
are short, structured calls that a 3B handles well, so the 8B spends its time
driving. The cost is a second model resident in RAM.

Each role can name a LoRA `adapter`. Ollama's HTTP API cannot hot-swap a LoRA
per request, so today roles specialise by prompt only; the `adapter` field is
the seam where a `llama-server` backend plus trained GGUF adapters plugs in.

---

## 8. Self-tuning

[`harness/tuner.py`](standalone/harness/tuner.py) reads the agent's own run logs,
maps the failure pattern to at most one bounded profile change, writes it to
`config.json`, and reverts it if the runs after it score worse. No model call
is involved. See [`notes/Self-Tuning.md`](notes/Self-Tuning.md).

```bash
cd standalone
python3 -m harness.tuner --agent agents/8b            # report only
python3 -m harness.tuner --agent agents/8b --apply    # judge, then step
```

---

## 9. Flags

| flag | effect |
|---|---|
| `--root PATH` | enable real-file tools, scoped to PATH (repeatable) |
| `--shell` | also allow `run_command`, still confirmed |
| `--yolo` | skip confirmation prompts |
| `--with-office` | keep the simulated office tools alongside the file tools |
| `--mcp LIST` | connect MCP servers from `mcp/servers.json` |
| `--mcp-live` | allow send/reply tools (default is draft mode) |
| `--mcp-read-only` | drop every world-changing MCP tool |
| `--mcp-list` / `--mcp-help` | print what the servers expose, or what they need, and exit |
| `--route-tools` | show only the tools the task needs; the model can ask for more |
| `--tiers` | route model calls through the tiered router |
| `--small TAG` | cheaper model for routing/verify (implies `--tiers`) |
| `--deep TAG` | on-demand heavy tier (implies `--tiers`) |
| `--max-calls N` | LLM call budget (default: the profile's, 50 at 8B; at least 40 for real files or real mail) |

---

## 10. What to expect at 8B

Tens of seconds per step on CPU: usable, not interactive. A 4-step task is a
couple of minutes.

This is the size where the harness stops rescuing the model and starts merely
tidying up after it. Format repair and loop-breaking fire rarely; what still
earns its place is the verifier (8B will call `done` with the last clause of a
three-part task unaddressed) and the plan step (it keeps tool order sensible on
tasks that need to read before they write).

Multi-step office tasks (read an email, extract the numbers, build the deck,
reply) are within reach here and are roughly where the ceiling sits for
anything you want done unattended.
