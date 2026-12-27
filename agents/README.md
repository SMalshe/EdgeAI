# agents

One folder per agent. There is currently one, [`8b/`](8b/README.md).

An agent folder is a name and model (`config.json`), a command line
(`run_agent.py`) and its saved state. The behaviour is in
[`harness/`](../harness/README.md), which all agents share. The app lists every
folder here that has a `config.json`.
