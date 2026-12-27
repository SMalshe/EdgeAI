"""The benchmark's view of the tool schemas. They live in harness/schemas.py,
so the app can use the same schemas without importing the benchmark; this
module re-exports them under the names the baselines and tests use."""
from harness.schemas import (SLIDE, VERDICT_SCHEMA, args_schema, ollama_tools,  # noqa: F401
                             param_schema, pick_schema, plan_schema, reply_schema,
                             tool_names)
