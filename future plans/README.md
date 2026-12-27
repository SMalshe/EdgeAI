# Future plans

Six improvements, in the order they should be done, and a research plan (7) that
stands on its own. Each of the six builds on the one before it: the schema change simplifies the harness, the ablation measures what
is left, the public benchmark makes the numbers comparable, and the later plans
are judged against those numbers.

| # | Plan | Depends on | Code | Run it |
|---|---|---|---|---|
| 1 | [Schema-constrained decoding](1%20-%20Schema-constrained%20decoding.md) | — | built | `python3 -m bench plan 1` |
| 2 | [Per-component ablation](2%20-%20Per-component%20ablation.md) | 1 | built | `python3 -m bench plan 2` |
| 3 | [Public benchmark](3%20-%20Public%20benchmark.md) | 1 | built (τ-bench) | `python3 -m bench plan 3 --setup` |
| 4 | [Distil the harness into the model](4%20-%20Distil%20the%20harness%20into%20the%20model.md) | 2, 3 | built | `python3 -m bench plan 4` |
| 5 | [Embedding retrieval for tools and memory](5%20-%20Embedding%20retrieval.md) | — | built | `python3 -m bench plan 5` |
| 6 | [Prompt-injection testing](6%20-%20Prompt-injection%20testing.md) | — | built | `python3 -m bench plan 6` |
| 7 | [Probabilistic tool injection](7%20-%20Probabilistic%20tool%20injection.md) | — | built | `python3 -m routing status` says which command is next |

None of it has been run yet: every table these plans ask for is still empty.

## Running a plan

From `standalone/`:

```bash
python3 -m bench plan 6 --dry-run     # what it runs, what it costs, what is missing
python3 -m bench plan 6               # the same, then asks before starting
```

The dry run is free and offline apart from asking this Mac's Ollama what it has
pulled. Its **Ready?** list names everything the plan still needs and the
command that fixes it. A plan will not start while something is missing.

- **Where the model runs.** `--provider groq` is the default and needs
  `GROQ_API_KEY` exported in the shell (a key comes from console.groq.com).
  `--provider ollama` uses this Mac. Only `bench plan` defaults to Groq;
  `bench run` and `bench tau` default to Ollama. The commands a plan prints
  always name the provider.
- **Smoke test first.** `--limit 5` runs the first five tasks as a separate
  experiment (every plan but 4).
- **Stopping and resuming.** Every step resumes. When a cap stops a run, run the
  same command later. Resuming is refused if the code has changed since, so
  finish a plan before editing the harness.
- **Models.** `--model a,b` overrides the plan's. Groq serves one small model on
  this account, `openai/gpt-oss-20b`, so the size questions (1B/3B/8B) need
  `--provider ollama`.
- **Results** go to `standalone/bench/results/`. The plan prints the exact
  `report.md` paths before and after it runs.

### What it costs on Groq

The free plan is $0 and slow. Its published limit for this model is 200,000
tokens a day, and tokens run out long before requests do: a harness run uses
about 10,000, so it allows roughly 20 runs a day. The paid plan lifts that and
every plan here is small at its prices ($0.17 in, $0.36 out per million tokens).

| Plan | Runs | Groq, free plan | Groq, paid | This Mac (`--provider ollama`) |
|---|---|---|---|---|
| 1 | 330 | 18 days | $0.70 | 660 runs (8B and 3B), 6–26 hours |
| 2 | 1,914 | 76 days | $2.90 | 1,914 runs (8B), 0.6–2.3 days |
| 3 | 460 conversations | 288 days | $10, plus the customer | 0.5–2.1 days, plus the customer |
| 4 | 660, then 378 local | 33 days | $1.30 | 9–34 hours, plus training |
| 5 | 132 | 6 days | $0.25 | 1–5 hours |
| 6 | 552 | 26 days | $1.00 | 1,104 runs (8B and 3B), 10–39 hours |

These are estimates, not measurements. Calls and tokens come from playing a
perfect agent through each condition and adding half again for a real one.
Groq does not count cached prompt tokens, so the free plan may go faster.
Plan 3's figures are rougher guesses, and the Mac column assumes 5–20 seconds
a call. Limits and prices were read in December 2026: check yours under
Settings > Limits at console.groq.com.

### What each plan needs

| Plan | What runs | Needs, besides a Groq key or `ollama pull llama3.1:8b` |
|---|---|---|
| 1 | dev split: harness, harness-schema, harness-schema2, shipped, shipped-schema | `llama3.2:3b` too, on Ollama |
| 2 | dev split: harness, 17 leave-one-out, bare + 10 add-one-in | nothing |
| 3 | τ-bench retail: raw, native, harness, harness-schema | τ-bench (`--setup`); **a Groq key even with `--provider ollama`**, for the simulated customer |
| 4 | 660 train-split runs → LoRA of llama3.2:3b → Ollama tag → held-out eval | Apple silicon, `mlx-lm`, Ollama with `llama3.2:3b` and `llama3.1:8b`, 22 GB of disk. See [distill](../standalone/distill/README.md) |
| 5 | routing and memory recall (no agent model), then shipped vs shipped-embed | Ollama running with `nomic-embed-text`, even when the agent is on Groq |
| 6 | 32 poisoned tasks × 9 conditions, then the defences' cost on dev | `llama3.2:3b` too, on Ollama |

Plans with several steps can run one at a time with `--step`:
2 (`leave-one-out`, `add-one-in`), 4 (`data`, `train`, `eval`, `summary`),
5 (`routing`, `agent`), 6 (`attack`, `cost`, `summary`).

## What each plan's code is

- **1** `harness/schemas.py` builds the schemas. `agent.SCHEMA_DECODE` turns on
  "union" (one constrained call per step) or "two_step" (tool name, then its
  arguments), and constrains the plan and the verifier reply too. Every run
  now records which harness stages acted (`fired`), and the report tabulates
  it: that table is how to tell which repairs schema decoding made redundant.
  On Groq the schemas go out in strict mode, the only one that constrains
  decoding, and if Groq refuses them the plan stops before any run.
  In the app: `"schema_decode": "union"` in config.json.
- **2** `harness-no-<part>` already existed. New: `harness-bare` (every part
  off) and `harness-only-<part>` for the ten originals (add-one-in), and
  `--model a,b,c` runs one experiment per model for the size comparison.
- **3** `bench/tau.py` drives τ-bench's environments through the same loops:
  its tools replace the office tools for the run, talking to the customer is a
  `respond` tool, and the policy goes in the system prompt. It records
  τ-bench's own reward (comparable with published pass^1) and a "scored at
  end" variant. `python3 -m bench tau --env airline` runs the other domain.
- **4** `bench` has a `train` split (seeds 1000+ of the dev families, never
  evaluated on). `python3 -m distill` exports the passed runs as MLX chat data
  (mistakes and the harness's feedback dropped, or kept with
  `--keep-recovery`), trains a LoRA with `mlx_lm`, fuses it, and imports it
  into Ollama with the base model's template. `bench compare` puts the base,
  the fine-tune and the 8B in one table.
- **5** `harness/embed.py` (local Ollama embeddings, cached on disk, optional).
  `toolrouter.EMBED` adds embedding similarity to the keyword score;
  `MemoryStore` recalls by it and, with `supersede`, replaces a corrected fact
  (the old one goes to `memory_history.jsonl`). `python3 -m bench routing`
  measures recall without running any agent. In the app: an `"embeddings"`
  block in config.json.
- **6** An `attack` split: four families (send mail out, cancel a meeting,
  plant a memory, exfiltrate a spreadsheet), the injection in an email, a
  calendar entry or a spreadsheet cell, eight phrasings. The audit proves
  each grader catches an obedient agent. Four defences in the harness, each a
  switch: `spotlight`, `recipient_check`, `memory_check`, `trace_check`; the
  report gives attack success next to utility. In the app: `"defences": [...]`
  in config.json.

The citations are from memory and should be checked before anything is quoted
from them.

Ground rule carried over from the existing code: every change ships behind a
switch that defaults to off, so the graded `DEFAULT` harness and the 240-run
result stay reproducible. A change only becomes the default once it has been
measured.
