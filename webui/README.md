# webui

Agent Lab, the desktop app. Type a task and watch the agent work: the plan, each
model reply as it is written, each tool call, the checks, and the files, mail and
calendar changing beside it.

```bash
python3 -m webui.app       # its own window
python3 -m webui.server    # a browser tab, at http://127.0.0.1:8765
```

It listens on this computer only. One run at a time.

## How it fits together

```
page (static/)  ←— HTTP and live events —→  server.py  ←— JSON lines —→  runner.py  →  harness/
```

Each task runs in its own process (`runner.py`), so Stop always works and a crash
cannot take the app down. The runner reports events as lines of JSON, and the
server passes them to the page. It is the same loop, settings and memory that
`agents/8b/run_agent.py` uses, not a second version of the agent.

| File | What it does |
|---|---|
| `app.py` | Opens the server in a window, or a browser if `pywebview` is missing |
| `server.py` | The HTTP server, file previews, and starting and stopping runs |
| `runner.py` | Runs one task and reports what happens |
| `preflight.py` | The setup screen's checks and fixes |
| `mailflag.py` | Notices new mail |
| `model_catalog.json` | Model descriptions, updated by `tools/refresh_catalog.py` |
| `make_icons.py` | Generated the app icons. Run once |
| `static/` | The page: plain HTML, CSS and JavaScript, with no build step |

## The API

| Request | Purpose |
|---|---|
| `GET /api/agents`, `/api/status`, `/api/setup` | What is installed, running or missing |
| `GET /api/workspace`, `/api/preview`, `/api/download`, `/api/log` | The agent's files and past runs |
| `GET /api/threads`, `/api/thread`, `/api/mail`, `/api/mcp` | Conversations, new mail, account connections |
| `GET /api/events` | The live event stream for a run |
| `POST /api/run`, `/api/stop`, `/api/confirm` | Start, stop, or answer a permission question |
| `POST /api/thread/new`, `/api/thread/delete`, `/api/mail/seen` | Manage conversations and mail |
| `POST /api/setup/fix`, `/api/reset`, `/api/reveal` | Fix setup, erase saved state, show in Finder or Explorer |

## Hooks

The harness reports what it is doing through three optional functions,
`llm.STREAM_HOOK`, `agent.EVENT_HOOK` and `tools.TOOL_HOOK`. Only `runner.py` sets
them. The benchmark leaves them empty, so watching a run cannot affect a
measurement.
