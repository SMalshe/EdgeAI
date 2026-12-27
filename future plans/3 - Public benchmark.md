# 3. Public benchmark

> **As built.** τ-bench, not BFCL: its multi-turn tasks and written policy are
> closer to what the harness is for. The adapter is `standalone/bench/tau.py`,
> not `bench_adapters/`. `python3 -m bench plan 3 --setup` (from `standalone/`)
> runs `raw`, `native`, `harness` and `harness-schema` on the retail domain.
>
> - `--setup` clones τ-bench to `~/tau-bench` at a fixed commit and pip-installs
>   it into the Python you run it with. It shows the commands and asks first. Use
>   a venv to keep it apart from your other packages.
> - A second model plays the customer: gpt-oss-120b on Groq, **also with
>   `--provider ollama`**. To keep it on this Mac:
>   `--user-provider ollama_chat --user-model llama3.1:8b`. A weak customer
>   makes mistakes that count against the agent, so do not compare those scores
>   with published ones.
> - Smoke test (step 3): `--limit 10`. The full run is far too big for Groq's free
>   plan; even ten tasks are about 25 days of it, or about a dollar paid.
> - Read `plan3-tau-retail-…/report.md`. **pass^1** is τ-bench's own score, the
>   one to set beside published numbers: the customer ended the conversation
>   and the database is right. **Pass if scored at end** also counts runs that
>   got the database right but never finished the conversation; it shows near
>   misses and is not comparable. `bench tau-report NAME` rewrites the report.
> - By hand afterwards: the published reference scores.
> - The adapter has been tested against a stand-in, not the real package.

## Goal
Report at least one number other people can compare against.

## Why
The 66.7% vs 43.3% result is on your own task set. Nobody else can place it.
A result on a public benchmark, raw vs harness on the same model, makes the
project citable and shows whether the gain generalises beyond your fixtures.

## Candidates
| Benchmark | Fit | Notes |
|---|---|---|
| **BFCL** (Berkeley Function Calling Leaderboard), multi-turn set | Good first target | Pure tool calling, lots of published small-model scores to compare with |
| **τ-bench** (retail / airline) | Good | Multi-turn tool use with a simulated user; policy following |
| **AppWorld** | Strong but heavy | Realistic app APIs; much harder; long contexts |
| **OfficeBench** / **TheAgentCompany** | Closest in spirit | Office workflows; heavier setup |
| **ToolSandbox** | Good | Stateful tools, conversational |

Recommendation: BFCL multi-turn first (cheapest, most comparable), then
τ-bench.

## Design
Write an adapter rather than changing the harness: the benchmark's tools become
entries in the tool registry the same way `mcp_bridge.py` injects MCP tools, and
its environment state takes the place of `world.py`. Run `run_raw` and
`run_harness` against the same adapter.

## Steps
1. Pick the benchmark and read its harness requirements (some expect native
   function-calling message formats; check how much translation is needed).
2. Build `bench_adapters/<name>.py`: tool injection, state reset per task,
   grading hook.
3. Smoke test on 10 tasks with the 8B.
4. Full run, raw vs harness, at 3B and 8B. Report alongside published scores for
   comparable models.
5. Note honestly any adapter choices that could move the score.

## Risks
- Context: some benchmarks ship dozens of tools; this is where tool routing
  (and plan 5) earns its keep.
- Speed: τ-bench and AppWorld tasks are long. Budget machine time.

## Done when
One table: benchmark, model, raw score, harness score, published reference
scores, with the adapter code in the repo.
