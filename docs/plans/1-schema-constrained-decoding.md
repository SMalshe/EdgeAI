# 1. Schema-constrained decoding

> **As built.** `python3 -m bench plan 1` (from the repository root; add `--dry-run` to
> see it first) compares `harness`, `harness-schema` (option A, union),
> `harness-schema2` (option B, two-step), `shipped` and `shipped-schema` on the
> 66 dev tasks.
>
> - On Groq it runs gpt-oss-20b only. **The 3B and 8B table this plan asks for
>   needs `--provider ollama`**, and so does the speed cost of grammar sampling.
> - On Groq the schemas are sent in strict mode, which fixes tool names,
>   parameter names and types but not the `YYYY-MM-DD` pattern. If Groq refuses
>   them the plan stops; whether it accepts them has not been tried yet.
> - Read `plan1-…-dev/report.md`: the paired table, then "Which harness stages
>   still act" for step 4.
> - By hand afterwards: deciding which repairs to drop from the shipped profile.

## Goal
Make an invalid tool call impossible to generate, instead of repairing it after
the fact.

## Why
`harness/llm.py` sends `format: "json"`, which guarantees *some* JSON object and
nothing more. The model can still invent tool names, misspell parameters, put
arguments at the top level, or omit required ones, and stages 3–5 of the harness
(lenient parsing, `repair_args`, `validate_call`) exist to catch exactly that.
Ollama's `format` also accepts a full JSON schema, and grammar-constrained
decoding (llama.cpp grammars, Outlines, XGrammar) will then only emit tokens the
schema allows.

## Prior work
- Grammar-constrained decoding: llama.cpp GBNF, Outlines, XGrammar.
- Ollama structured outputs (`format` as a JSON schema).
- Caveat to test: some papers report that tight format constraints can lower
  reasoning quality ("let me speak freely" style results). The `thought` field
  is the hedge against this; keep it free text.

## Design
Build one schema per turn from the tools currently in view:

```json
{
  "type": "object",
  "properties": {
    "thought": {"type": "string"},
    "tool": {"enum": ["list_events", "add_event", "..."]},
    "args": {"anyOf": [ <one object schema per tool, with required/additionalProperties:false> ]}
  },
  "required": ["thought", "tool", "args"]
}
```

`anyOf` over argument schemas does not tie `args` to the chosen `tool`. Two
options, to compare:
- **A. Discriminated union:** `oneOf` of whole `{tool: const, args: {...}}`
  objects, one per tool. Exact, but a bigger grammar.
- **B. Two-step:** constrain the tool name first (short call), then constrain
  the arguments with that tool's schema alone. Exact and small grammars, but one
  extra call per step; check whether Ollama's prompt cache makes the second
  call cheap.

Keep dates as `string` with a `pattern` for `YYYY-MM-DD` and times for `HH:MM`,
but leave `normalize_date` in place: the schema can force the shape, not the
right day, so `task_date_mismatch` still matters.

## Steps
1. `tools.py`: derive a JSON schema for each tool from `params` (types are
   currently free-text descriptions, so add a machine type per param).
2. `llm.py`: let `chat()` take `format=<dict>` as well as `force_json=True`.
3. `agent.py`: a `SCHEMA_DECODE` switch (off by default, like `ROUTE_TOOLS`)
   that builds the schema from the visible tools and rebuilds it when routing
   exposes a tool. Also constrain the plan (`steps[].tool` as an enum) and the
   verifier reply (`complete: boolean`).
4. Count how often each repair stage still fires with the switch on. Anything
   that drops to zero is a candidate for removal from the shipped profile (not
   from the graded harness).
5. Measure the speed cost: grammar sampling adds per-token overhead on CPU.

## Measure
Same tasks, switch off vs on, 8B and 3B: completion rate, `parse_failures`,
`invalid_calls`, calls per task, seconds per call.

## Risks
- Large unions slow sampling; option B exists for this.
- Real MCP tools come with their own schemas, some deeply nested. Fall back to
  `format: "json"` for any tool whose schema will not compile.

## Done when
The switch exists, is tested, and there is a before/after table for 3B and 8B.
