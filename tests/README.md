# tests

```bash
python3 -m unittest discover -s tests -t .     # everything
python3 -m tests.test_harness             # one file
```

No test needs a model or a network: scripted models stand in for real ones. The
benchmark and routing tests need `numpy`, and the few that train a router are
skipped without `torch`.

| Files | What they cover |
|---|---|
| `test_harness` | The loop, tools, repair, file sandbox and documents |
| `test_baseline_frozen` | That the measured baseline has not changed. **If it fails, the change is the problem; do not regenerate `baseline_frozen.json` to make it pass** |
| `test_mailbox`, `test_mailmode`, `test_mailflag`, `test_calendars` | Mail and calendars |
| `test_chat_voice`, `test_narrate`, `test_preflight` | What the app says, and its setup checks |
| `test_multiroot`, `test_toolrouter`, `test_tuner`, `test_wait_guard` | Several working folders, tool routing, self-tuning, and not waiting for replies |
| `test_bench`, `test_bench_groq`, `test_plans` | The benchmark and the plans |
| `test_scenarios`, `test_routing`, `test_injection`, `test_recovery`, `test_plan7_cli` | The tool-choice research |
| `scripted.py` | The scripted models |

The checks for real accounts are separate: `python3 -m mcp.test_bridge`.
