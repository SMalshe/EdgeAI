# Agent Lab

A personal AI assistant that runs entirely on your own computer, and the
research into making a small model good at the job.

It uses a small open model (`llama3.1:8b`, through [Ollama](https://ollama.com))
to work with mail, a calendar, files, slide decks and spreadsheets. The model
never leaves your machine: the agent refuses any model server that is not local.

**The idea being tested.** Small models are unreliable on their own. They break
JSON, repeat themselves, and say they are finished when they are not. Agent Lab
puts a *harness* around the model: code that plans, repairs, checks and
remembers on its behalf.

> The model is not the agent. The model is one component inside a loop that
> supplies the structure, the checking, and the memory.

**The result so far.** With the same model, tools and call budget, the harness
raised task completion from **43.3% to 66.7%** across 240 paired runs. The
[project deck](docs/edgeharness-deck.pdf) has the method and figures. The code
that produced them is not in this repository; [`bench/`](bench/) is a stricter
replacement that has only had two five-task trial runs, so it has no results to
quote yet.

## Get it running

1. **Install [Ollama](https://ollama.com/download)**, which runs the model.
2. **Start Agent Lab.** Double-click `Agent Lab.command` on macOS, or
   `Agent Lab.ps1` on Windows. The first launch installs the Python packages.
3. **Follow the setup screen.** It checks for the packages, Ollama and the
   model, and can download the model for you.

Or by hand:

```bash
python3 -m pip install -r requirements.txt
ollama pull llama3.1:8b
python3 -m webui.app
```

Or one task from the command line:

```bash
python3 agents/8b/run_agent.py "Find a free hour on Thursday and book it as Deep work"
```

You need Python 3.9 or later and about 6 GB of disk. Expect tens of seconds per
step on a CPU.

**It is safe to try.** By default the agent works in a *simulated* office with a
made-up inbox and calendar. Real files (`--root`) and real accounts (`--mcp`) are
off until you turn them on, and real accounts start in a mode that cannot send.

## How it works

```mermaid
flowchart LR
    T([your task]) --> P[plan]
    P --> M["model picks<br/>one tool call"]
    M --> C{"parse, repair,<br/>check"}
    C -- problem --> M
    C -- fine --> X[run the tool]
    X -- result --> M
    M -- "says it is done" --> V{verify}
    V -- "something missing" --> M
    V -- complete --> D([answer])
```

Each turn, the model asks for one tool call. The harness fixes what it can,
questions what looks wrong, runs the call, and shows the model the result. When
the model says it is done, a separate check compares the task with what was
actually done. [How the agent works](docs/how-it-works.md) covers every stage.

## What is in here

**The agent**

| Folder | What it holds |
|---|---|
| [`harness/`](harness/) | The core: the loop, the tools, memory and safety checks |
| [`agents/`](agents/) | The runnable agent: its settings, saved state and command line |
| [`webui/`](webui/) | The desktop app |
| [`mcp/`](mcp/) | Connections to real Gmail, Outlook and Teams accounts |
| [`npu/`](npu/) | Optional: run the model on a Snapdragon laptop's AI chip |

**The research**

| Folder | What it holds |
|---|---|
| [`bench/`](bench/) | The benchmark: does the harness help, and which parts of it? |
| [`scenarios/`](scenarios/) | Generated office tasks with automatic grading |
| [`routing/`](routing/) | Learning which tools to show the model at each step |
| [`distill/`](distill/) | Fine-tuning a smaller model on the agent's successful runs |

**Everything else**

| Folder | What it holds |
|---|---|
| [`docs/`](docs/) | The walkthrough, glossary, research plans, project deck and demo |
| [`notes/`](notes/) | Design notes: why each part works the way it does |
| [`tests/`](tests/) | Unit tests. None of them needs a model |
| [`tools/`](tools/) | Maintenance scripts |

## Where to start reading

1. [`docs/how-it-works.md`](docs/how-it-works.md), with the
   [glossary](docs/glossary.md) beside it.
2. [`harness/agent.py`](harness/agent.py). `run_raw` is the plain loop in about
   50 lines. `run_harness` is the same loop with the harness around it, with its
   stages marked 1 to 8.
3. [`harness/tools.py`](harness/tools.py) and
   [`harness/world.py`](harness/world.py): what the model can do, and the
   simulated office it does it in.
4. [`notes/Raw vs Harness.md`](notes/Raw%20vs%20Harness.md): the experiment.
5. [`docs/plans/`](docs/plans/): the seven research plans, and what is built.

## Working on it

```bash
python3 -m unittest discover -s tests -t .     # all tests; no model needed
python3 -m mcp.test_bridge                # safety checks for real accounts
python3 -m bench audit                    # checks the benchmark's graders
python3 -m bench run --model llama3.1:8b  # runs the benchmark (slow)
```

The benchmark and routing code, and their tests, also need `numpy`. Training a
router needs `torch`.

New behaviour goes behind a switch that is off by default, so earlier
measurements stay reproducible. `tests/test_baseline_frozen.py` fails if the
baseline's requests to the model change by a single byte.

On Windows, `make` lists shortcuts for common commands, including the NPU setup.
The `Makefile` uses PowerShell, so it does not work on macOS.
