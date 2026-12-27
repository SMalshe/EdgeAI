# Agent 8B

The runnable agent. From the repository root:

```bash
python3 agents/8b/run_agent.py "Find a free hour on Thursday and book it as Deep work"
python3 agents/8b/run_agent.py                                    # asks for a task
python3 agents/8b/run_agent.py --root ~/sandbox "Tidy these notes"  # real files
```

[All the flags](../../docs/how-it-works.md#9-flags) are in the walkthrough.

| Path | What it is | In git |
|---|---|---|
| `config.json` | The model and settings | yes |
| `config.npu.example.json` | The same for an NPU, with a real Outlook account in draft mode | yes |
| `run_agent.py` | The command line | yes |
| `run.ps1` | Windows shortcut. It points at one lab machine's Python, so edit the path first | yes |
| `memory/memory.jsonl` | Facts the agent has saved | yes |
| `workspace/` | The simulated office, and the files the agent has made | no |
| `logs/` | A full transcript of every run | no |
| `chat/` | The app's conversations | no |

`memory.jsonl` is tracked by git, so check it before committing if the agent has
been used with real information.

To start again from scratch, delete `workspace/state.json` and
`memory/memory.jsonl`, or use the reset button in the app.

## Changing the model

Set `"model"` in `config.json` to any model Ollama has. The harness picks the
matching profile, or the nearest one by size
([`profiles.py`](../../harness/profiles.py)). For a Snapdragon NPU, see
[`npu/`](../../npu/README.md).
