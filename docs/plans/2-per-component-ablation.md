# 2. Per-component ablation

> **As built.** `python3 -m bench plan 2` (from the repository root; add `--dry-run` to
> see it first) runs 29 conditions on the 66 dev tasks, 1,914 runs: the full
> harness, the harness minus each of **17** parts (the ten originals and seven
> guards added since), and a bare harness alone and plus each of the ten
> originals. Add-one-in starts from the bare harness, not from `raw`, so the
> prompt stays the same.
>
> - Cheaper first pass: `--step leave-one-out` (1,188 runs). Running the whole
>   plan later keeps those runs and adds the rest.
> - It runs one model. The size comparison is
>   `--provider ollama --model llama3.2:1b,llama3.2:3b,llama3.1:8b`: 5,742 runs,
>   very roughly 2 to 7 days on this Mac.
> - Read `plan2-…-dev/report.md`: the paired table has McNemar, the interval and
>   the Holm-corrected p for each part.
> - By hand afterwards: the write-up in `notes/` and the shipped 8B profile.
>
> The design and run counts below are the original plan.

## Goal
Know what each of the ten harness additions is worth on its own, per model size.

## Why
The headline compares *all ten* against *none*. It does not say which ones carry
the gain, which are neutral, and which might hurt. That table is the main
research contribution the project can make, and it tells you what to keep after
plan 1 makes some of them redundant.

## Prior work
SWE-agent's ablations of its agent-computer interface; Agentless as the
counterpoint that less scaffolding can win. Both report per-component effects;
neither does so for small on-device models.

## Design
- **Leave-one-out:** full harness minus one component, for each of the ten.
- **Add-one-in:** raw plus one component, for the cheapest few, to catch
  components that only help in combination.
- Sizes: 1B, 3B, 8B at minimum (the profiles already exist).
- Every component needs an independent switch. Several are already profile
  fields (`plan`, `verify_rounds`, `loop_break`, `memory_k`); the rest
  (few-shot examples, `format=json`, lenient parse, `repair_args`,
  normalisation, validation feedback) need flags on the `Profile` dataclass.

## Steps
1. Add the missing switches to `harness/profiles.py`, defaulting to the current
   behaviour so `DEFAULT` is unchanged. A test asserts the graded system prompt
   is byte-identical with all switches at default.
2. Write the condition matrix as data (one entry per variant).
3. Run it on the existing benchmark tasks with paired seeds/order balancing, the
   same way the 240-run comparison was run.
4. Statistics: McNemar's test on each paired comparison against the full
   harness, with a Holm correction across the ten; report 95% intervals on each
   difference, not just point estimates.
5. Write the result up as one table per model size plus a short note on each
   component.

## Compute
Roughly 12 variants × 3 sizes × 120 tasks ≈ 4,300 runs. At a couple of minutes
per run on CPU that is several days of machine time; start with 8B
leave-one-out only (≈ 1,300 runs) and expand if the effects are interesting.

## Done when
Leave-one-out results for the 8B, with significance, are written up in
`notes/`, and the shipped 8B profile has been adjusted to drop anything that
does not pay.
