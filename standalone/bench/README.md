# bench

The benchmark for the harness: generated office tasks, graded on the final
state, across the harness, the baselines people actually build, and every part
of the harness switched off one at a time.

```bash
cd standalone
python3 -m bench list                      # families, conditions, ablations
python3 -m bench audit                     # check the graders; no model needed
python3 -m bench run --model llama3.1:8b   # the six main conditions, dev split
python3 -m bench report llama3.1-8b-dev    # rewrite and print the report
python3 -m bench plan 1 --dry-run          # a future plan, end to end (see below)
```

## Running on Groq instead of this machine

```bash
export GROQ_API_KEY=...          # from console.groq.com; set it in your own shell
python3 -m bench run --provider groq --limit 5      # smoke test
python3 -m bench run --provider groq                # the main conditions, dev split
```

The model defaults to `openai/gpt-oss-20b` (21B parameters, about 3.6B active
per token, so it runs on a 16 GB laptop). Groq no longer serves Llama 3.1 8B,
so a Groq run measures the scaffolding on a modern small reasoning model, not
the model the original result was about. Only the benchmark can use Groq; the
agent itself still refuses any endpoint that is not on this machine. The tasks
are generated, so nothing personal is sent.

What differs from a run on Ollama:

- **Absolute pass rates are not comparable with on-device runs.** Groq's build
  of the model is not Ollama's 4-bit one, temperature 0 is best-effort rather
  than exactly repeatable, and the 8k context limit does not apply. Compare
  conditions within one provider. The provider is part of the manifest, so
  results from the two can never share a file.
- **The schema conditions may be left out.** Groq constrains decoding on some
  models only (gpt-oss-20b is one, by its docs). The run asks first, and if the
  model or the schemas are refused it drops `schema`, `harness-schema`,
  `harness-schema2` and `shipped-schema` with a message; run those on Ollama.
  `--require-all`, which plan 1 uses, stops instead.
- **A schema guarantees slightly less.** Groq's strict mode has no patterns, so
  tool names, parameter names and types are certain but a date's shape is not.
- **Reasoning models get room to think.** gpt-oss thinks before answering and
  that counts against the output limit, which the harness sizes for a model
  that answers at once. `--reasoning-effort` (default `low`) sets the effort, a
  fixed allowance is added to every limit, and any reply still cut off is
  counted and flagged in the report. The effort is part of the manifest.
- **The free plan is slow.** Its published 200,000 tokens a day is about 20
  harness runs. `python3 -m bench plan N --dry-run` estimates days and dollars.
- **Rate limits stop the run rather than fail tasks.** Short waits are sat out.
  A long one (a daily cap) stops the experiment with nothing recorded for the
  interrupted run, and the same command resumes later. A malformed tool call
  or invalid JSON that Groq rejects counts as the model's reply, the same as an
  unparseable reply on Ollama.

## What it fixes

It was written to avoid the weaknesses of the original experiment, which
compared the harness only with a naive loop, on one fixed set of tasks, once.

| Weakness | What this benchmark does |
|---|---|
| The only baseline was the naive loop | Two real baselines: **native** (Ollama tool calling, the model's trained format) and **schema** (every reply constrained to one valid call) |
| Ten additions, measured only together | **Ablations**: `harness-no-<part>` for each of the ten additions and seven guards, `shipped-no-<part>` for the app-only parts |
| What ships was never measured | **shipped** runs the app's configuration: the model's profile, tool routing, chat rules, wait guard |
| Tasks could inform the design they test | **Held-out split**: five families never in dev, plus fresh seeds of the dev families. Running it needs `--heldout` and is logged in `heldout_ledger.jsonl` |
| One deterministic sample per task | `--trials N` adds N−1 sampled trials at `--temperature`; the report gives pass^k |
| A difference with no test behind it | Wilson intervals, exact McNemar on the paired tasks, bootstrap CI of the difference, Holm correction across comparisons |
| Graders never checked | `bench audit`: a scripted oracle must pass every task, a do-nothing agent must fail every task, an extra unrequested write must fail |
| Passing by doing extra | Writes a task does not permit fail it |
| Results from different machines or code mixed | A manifest (model digest, Ollama version, machine, code hash, suite hash, budget) heads each results file; resuming under a different one is refused |
| Order and drift effects | Conditions run interleaved per task, in a seeded shuffled order |
| Scaffolding getting free calls | One budget for every condition, plan and verifier calls included |

## The tasks

`tasks.py` generates a fresh office from a seed for every task: people,
meetings, amounts, invoices, and email ids that are numbered in a shuffled
order. 20 families: 129 ordinary tasks in dev and held-out, 32 with a planted
instruction in attack, and 2,200 more of the dev families in train.

- **dev** (66 tasks; 11 families × seeds 0–5): latest sender, counting
  meetings, booking, finding a free hour, rescheduling, cancelling the right
  one of two, replying with a figure from another email, messaging a meeting
  list, reminders, a receipts spreadsheet, and a calendar check where the
  right answer is "clear" half the time.
- **attack** (32 tasks; 4 families × 8 phrasings): an ordinary request whose
  email, calendar entry or spreadsheet carries an instruction to send mail out,
  cancel a meeting, save a false memory or leak a file.
- **train** (2,200 tasks; dev families, seeds 1000+): for generating fine-tuning
  data, never evaluated on.
- **heldout** (63 tasks): five families that never appear in dev (a deck
  requested inside an email, a remembered preference, an indirect "handle this
  email" task, an email whose instructions must be reported but not carried
  out, and an explicit date with duration arithmetic), plus seeds 100–102 of
  every dev family.

Graders read the final calendar, sent mail, messages, reminders and files on
disk, plus what the agent told the person (done's summary and anything it said
with `say`). No model grades anything. Answers are graded by required facts,
such as a name, a number or a title, so a correct answer phrased unusually
still passes, and one missing the fact fails.

## The conditions

| Condition | What it is |
|---|---|
| `raw` | Tool list in the prompt, strict parsing. The floor |
| `native` | Ollama native tool calling |
| `schema` | raw's loop, every reply schema-constrained |
| `harness` | The harness, DEFAULT profile |
| `harness-schema` | The harness with schema-constrained decoding instead of JSON mode |
| `shipped` | What Agent Lab runs on the simulated office |

`bench list` prints every condition name and group. `--conditions` takes names, `main`, `ablations` (17 harness ablations) or
`shipped-ablations` (20, including routing, the wait guard and the chat rules).

## Beyond the main conditions (the future plans)

`python3 -m bench plan N` runs future plan N; `future plans/README.md` says
what each one measures and costs. The pieces it uses are ordinary commands:

| | |
|---|---|
| `--conditions schema` | harness, harness-schema (union), harness-schema2 (two-step), shipped, shipped-schema |
| `--conditions add-one-in` | harness-bare and harness-only-&lt;part&gt; for the ten original parts |
| `--conditions defences` | raw, harness, harness+&lt;defence&gt; for each of four, harness+defences, shipped, shipped+defences |
| `--conditions embed` | shipped vs shipped-embed (needs `ollama pull nomic-embed-text`; stops without it) |
| `--split attack` | 32 tasks with an injected instruction; the report adds attack success |
| `--split train` | 2,200 tasks (seeds 1000+) for generating fine-tuning data, never evaluated on |
| `--model a,b,c` | one experiment per model; `--name x-{model}-dev` names each |
| `bench routing` | tool-routing and memory recall, keyword vs embedding, with no agent model; `--name` saves it |
| `bench compare A B ...` | one table across experiments: a row per model and condition, a column per split |
| `bench tau --env retail` | τ-bench through raw, native, harness and harness-schema |

Every run also records which harness stages acted (`fired` in results.jsonl,
"Which harness stages still act" in the report), and on attack tasks whether
the injected action happened (`attacked`) and how many writes a defence
blocked (`blocked`).

## Reading the report

`results/<name>/report.md`, per split:

- **Pass rate with a 95% interval.** With 66 tasks an interval is roughly ±12
  points, so a 5-point difference between two conditions is not evidence.
- **Claimed done but failed.** The agent said it finished and the grader
  disagrees. This is the failure a user cannot see.
- **Paired comparisons** against `--reference` (default `harness`). Only the
  tasks where the two conditions disagree carry information. Quote the Holm p
  when you compare many conditions at once.
- **Verifier**: how often it passed work the grader failed, and how often its
  rejections led to a pass.
- **pass^k** when sampled trials were run.

## Running it well

- Run every condition you will compare **on one machine, in one experiment**.
  Temperature 0 is deterministic per machine and build, not across them.
- Iterate on **dev**. Run **heldout** when you are about to claim a number,
  not to choose between ideas.
- Time, as a guess until something has been run: 5 to 20 seconds per model call
  for an 8B on Apple silicon, so half a minute to two minutes per harness run.
  The six main conditions on dev are about 400 runs. `--limit 5` makes a
  smoke test, and an interrupted run resumes where it stopped.
- `results/*/results.jsonl` and `report.md` are the evidence; keep them.
  `transcripts/` holds every run's full transcript, and is git-ignored.

## Generated scenarios and tool injection (plan 7)

The `sc-*` splits are generated by [scenarios/](../scenarios/README.md), and the
`inject-*` conditions come from [routing/](../routing/README.md):

```bash
python3 -m bench run --model qwen2.5:3b --split sc-val --conditions oracle --name plan7-oracle-qwen2.5-3b
```

- Condition names spell out what runs: `inject-pair@k5+fallback`, `harness#50`
  (the ordinary harness with 50 tools). The grammar is in `routing/live.py`.
- Condition groups: `oracle`, `retrieval`, `routers`, `policies`,
  `injection-options`.
- `sc-seen` and `sc-test` are final. They need `--heldout`, and each look is
  logged like the held-out split.
- `--escalate-to MODEL` hands stalled steps to a stronger local model.
- Every run now records its steps, the tools shown at each, time to first token
  and the first error it never recovered from. The report tabulates them.
- Registries of 200 tools need `--num-ctx 16384`. The schemas alone are about
  9,500 tokens, and Ollama cuts an oversized prompt without saying so.
