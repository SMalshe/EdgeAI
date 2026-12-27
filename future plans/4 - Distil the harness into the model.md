# 4. Distil the harness into the model

> **As built.** `python3 -m bench plan 4` (from `standalone/`) does it in four steps,
> each runnable alone with `--step`: `data`, `train`, `eval`, `summary`.
> [`standalone/distill/README.md`](../standalone/distill/README.md) covers what
> training needs and produces.
>
> - **The provider decides the teacher.** On Groq the training data is
>   gpt-oss-20b's passed runs, so this distils a bigger model as well as the
>   harness. With `--provider ollama` it is llama3.1:8b's. They are different
>   experiments. The student is `llama3.2:3b` either way.
> - `eval` runs on this Mac: the 3B, the fine-tuned 3B and `llama3.1:8b`, raw and
>   in the harness, on the 63 held-out tasks.
> - Read `plan4-summary/report.md` for questions 1 and 2, and "Which harness
>   stages still act" in each `plan4-eval-…/report.md` for question 3.
> - 660 tasks is well short of "a few thousand trajectories"; it is a first try.
> - Not included: τ-bench on the fine-tune. After plan 3's setup that is
>   `python3 -m bench plan 3 --provider ollama --model llama3.2-3b-agentlab-ft`.

## Goal
Fine-tune a small model on the harness's own successful runs so it needs less
scaffolding, then find out whether a fine-tuned 3B with the harness can match
the 8B — which would roughly double speed.

## Why
Every successful harness run is a clean, verified trajectory: a plan, valid
calls, real observations, and a verifier pass. That is exactly the training
data agent fine-tuning papers have to generate synthetically.

## Prior work
- **TinyAgent** (Berkeley): fine-tuned 1.1B and 7B models for on-device macOS
  tool use, with tool retrieval and an LLMCompiler planner. The closest existing
  project to this one; follow its recipe.
- **FireAct**, **AgentTuning**, **Agent-FLAN**: fine-tuning on agent
  trajectories; Agent-FLAN on avoiding hallucinated tool calls.
- **xLAM**, **Hammer**, **ToolACE**: small function-calling models and their
  data pipelines.

## Data
- Source: the benchmark's synthetic office (fresh fixtures per task), *not*
  live use. Live runs repeat the same seed fixtures and would overfit to them.
- Keep only runs the grader marked correct. Strip harness feedback turns and the
  failed calls they corrected, so the model learns the corrected behaviour, not
  the mistake (and separately test keeping them as "error → recovery" examples).
- Target a few thousand trajectories; generate more task variety with
  templates over the world fixtures.
- Hold out a task split the model never trains on.

## Training
- LoRA on `llama3.2:3b` first (cheap), then the 8B.
- Where to train: MLX on Apple Silicon is enough for a 3B LoRA; otherwise a
  rented GPU for a few hours. Export to GGUF for Ollama.
- The `adapter` field in `model_router.py` is already the place for this. Note
  that Ollama loads an adapter at model creation (a Modelfile `ADAPTER` line),
  not per request, so ship it as its own model tag.

## Evaluate
On the held-out split and on the public benchmark from plan 3:
base vs fine-tuned, each raw and with the harness. Questions to answer:
1. Does fine-tuning close the raw-vs-harness gap?
2. Does a fine-tuned 3B + harness reach the base 8B + harness?
3. Which harness components stop firing after fine-tuning (from plan 2's switches)?

## Risks
- Overfitting to your tool names and fixture data; the held-out split and the
  public benchmark guard against it.
- Llama licence terms for redistributing a fine-tune; check before publishing
  weights.

## Done when
A fine-tuned 3B tag exists, with the four-way table above on held-out tasks.
