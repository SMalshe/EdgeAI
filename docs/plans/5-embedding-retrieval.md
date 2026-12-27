# 5. Embedding retrieval for tools and memory

> **As built.** `python3 -m bench plan 5` (from the repository root) has two steps.
> `routing` measures routing and memory recall with no agent model and saves
> `plan5-routing/report.md`. `agent` runs `shipped` against `shipped-embed` on
> the 66 dev tasks and saves `plan5-…-dev/report.md`.
>
> - Both need Ollama running here with `nomic-embed-text`, even when the agent is
>   on Groq. Without it the plan will not start. (The app still falls back to
>   keywords.)
> - By hand afterwards: the embedding model's RAM (`ollama ps` while it runs), and
>   routing recall on `--mcp-list` output from a real account.

## Goal
Replace keyword overlap with embedding similarity in two places: picking which
tools to show (`harness/toolrouter.py`) and recalling memories
(`harness/memory.py`). Also give memory a way to replace a fact.

## Why
Both currently use stopword-filtered token overlap plus a hand-written synonym
table. It is precise but misses paraphrases ("auth" vs "login", "book me an
hour" only works because it is in the synonym table). With 69+ tools from a
real Outlook account, routing quality decides whether an 8k context works at
all. And memory is append-only, so a corrected fact never replaces the old one.

## Prior work
- Tool retrieval: Gorilla, ToolLLM's retriever, TinyAgent's tool retrieval,
  RAG-MCP.
- Memory: MemGPT/Letta, Generative Agents (recency + importance + relevance),
  Mem0 and A-MEM (updating and linking facts rather than appending).

## Design
- Embedding model: a small one served by Ollama (`nomic-embed-text`,
  `all-minilm`). Tens of MB, so it does not break the one-big-model-resident
  design; measure the RAM it adds.
- Tool embeddings: computed once per tool (name + description + example) and
  cached to disk, keyed by a hash of the spec.
- Scoring: keep keyword overlap and add cosine similarity (hybrid), so exact
  tool-name matches still win. Keep the existing safety nets (plan exposure,
  name recovery, `request_tools`).
- Memory: store an embedding with each fact. On `save_memory`, if a new fact is
  very similar to an existing one, ask once (one short model call, or a rule)
  whether it replaces it; keep replaced facts in a history file rather than
  deleting them.

## Steps
1. `harness/embed.py`: Ollama `/api/embed` client with a disk cache.
2. Toolrouter: hybrid score behind a switch; reuse the existing 12 routing
   tests and add paraphrase cases that keyword overlap currently fails.
3. Memory: embeddings + supersede-on-save behind a switch; tests for a
   corrected fact replacing the old one.
4. Measure routing recall (did the needed tool get shown?) on the benchmark
   tasks and on `--mcp-list` output from a real account.

## Risks
- Embedding call latency per task (small, but measure it on CPU).
- Graceful fallback to keyword scoring if the embedding model is not installed;
  the setup screen should offer to pull it.

## Done when
Routing recall and memory recall are measured before/after, and the
supersede behaviour is tested.
