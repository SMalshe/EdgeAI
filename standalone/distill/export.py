"""Turn the harness's own successful runs into fine-tuning data.

Source: a benchmark experiment on the TRAIN split (bench run --split train),
never dev, held-out or attack, so the evaluation stays honest. Only runs the
grader passed are used: each is a verified trajectory - a plan, valid calls,
real observations - which is the data agent fine-tuning papers have to
synthesise.

Each run is rebuilt as the driver saw it: the system prompt, the act message
(with the plan), then the model's calls and their observations. What happens
to the harness's corrections:

  default          a reply the harness rejected (format error, invalid call,
                   loop-break, a guard's question, a verifier rejection) is
                   dropped with its feedback, so the model learns the
                   corrected behaviour, not the mistake.
  keep_recovery    the mistake and the feedback stay, as error -> recovery
                   examples. Plan 4 compares the two.

Every kept reply is rewritten in the canonical shape the harness asks for -
{"thought", "tool", "args"} - with the arguments as they actually ran
(after the harness's deterministic repair and normalization), so silent
repairs teach the right call rather than the near miss.

Output is MLX-LM's chat format, one example per assistant turn (the
conversation up to and including that reply), for training with
--mask-prompt so loss falls on the reply alone.
"""
import hashlib
import json
import os

from harness.agent import SHAPE, normalize_args, parse_lenient, repair_args
from harness.tools import TOOLS

DEFAULT_CONDITIONS = ("harness",)


def canonical(reply):
    obj, _ = parse_lenient(reply)
    if not isinstance(obj, dict):
        return None
    name = str(obj.get("tool") or obj.get("name") or "").strip()
    args = obj.get("args") if isinstance(obj.get("args"), dict) else (
        obj.get("arguments") if isinstance(obj.get("arguments"), dict) else None)
    if args is None:
        args = {k: v for k, v in obj.items() if k not in ("tool", "name", "thought", "args")}
    if name in TOOLS:
        args, _ = repair_args(name, args)
        args = normalize_args(name, args)
    return json.dumps({"thought": str(obj.get("thought", "")), "tool": name, "args": args},
                      ensure_ascii=False)


def conversation(notes, keep_recovery=False):
    """The driver's context, rebuilt from a run's transcript notes, or None if
    the transcript is not a harness run."""
    system = next((n["content"] for n in notes if n["kind"] == "system"), None)
    task = next((n["content"] for n in notes if n["kind"] == "task"), None)
    if system is None or task is None or "RESPONSE FORMAT" not in system:
        return None
    first_model = next((i for i, n in enumerate(notes) if n["kind"] == "model"), len(notes))
    plan = next((n["content"] for n in notes[:first_model] if n["kind"] == "plan"), "")
    act = f"TASK: {task}\n\n"
    if plan and not plan.startswith("(unusable"):
        act += f"Suggested tool sequence (adapt if the results demand it):\n{plan}\n\n"
    act += f"Make the first tool call now. Reply with exactly one JSON object: {SHAPE}"
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": act}]

    pending = None
    for n in notes[first_model:]:
        kind = n["kind"]
        if kind == "model":
            pending = n["content"]
        elif kind in ("observation", "done") and pending is not None:
            reply = canonical(pending)
            if reply is None:
                return None
            msgs.append({"role": "assistant", "content": reply})
            if kind == "observation":
                msgs.append({"role": "user", "content": f"OBSERVATION: {n['content']}"})
            pending = None
            if kind == "done":
                break
        elif kind == "feedback" and pending is not None:
            if keep_recovery:
                msgs.append({"role": "assistant", "content": pending})
                msgs.append({"role": "user", "content": n["content"]})
            pending = None
    return msgs if any(m["role"] == "assistant" for m in msgs) else None


def per_turn(msgs):
    """One example per assistant reply: the conversation up to it."""
    return [msgs[:i + 1] for i, m in enumerate(msgs) if m["role"] == "assistant"]


def _valid(task_id, share=0.1):
    return int(hashlib.sha256(task_id.encode()).hexdigest(), 16) % 100 < share * 100


def export(results_dirs, out_dir, conditions=DEFAULT_CONDITIONS, keep_recovery=False,
           valid_share=0.1):
    """Write train.jsonl and valid.jsonl; return counts."""
    os.makedirs(out_dir, exist_ok=True)
    counts = {"runs": 0, "passed": 0, "used": 0, "train": 0, "valid": 0, "skipped_split": 0}
    with open(os.path.join(out_dir, "train.jsonl"), "w", encoding="utf-8") as tr, \
            open(os.path.join(out_dir, "valid.jsonl"), "w", encoding="utf-8") as va:
        for rdir in results_dirs:
            with open(os.path.join(rdir, "results.jsonl"), encoding="utf-8") as f:
                for line in f:
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue
                    if "manifest" in rec:
                        continue
                    counts["runs"] += 1
                    if rec.get("split") != "train":
                        counts["skipped_split"] += 1     # never train on what you evaluate on
                        continue
                    if not rec.get("passed") or rec.get("condition") not in conditions:
                        continue
                    counts["passed"] += 1
                    name = f"{rec['task']}__{rec['condition']}__t{rec['trial']}.json"
                    path = os.path.join(rdir, "transcripts", name)
                    if not os.path.exists(path):
                        continue
                    with open(path, encoding="utf-8") as tf:
                        notes = json.load(tf)["transcript"]
                    msgs = conversation(notes, keep_recovery)
                    if not msgs:
                        continue
                    counts["used"] += 1
                    out, key = (va, "valid") if _valid(rec["task"], valid_share) else (tr, "train")
                    for ex in per_turn(msgs):
                        out.write(json.dumps({"messages": ex}, ensure_ascii=False) + "\n")
                        counts[key] += 1
    with open(os.path.join(out_dir, "export.json"), "w", encoding="utf-8") as f:
        json.dump({"sources": results_dirs, "conditions": list(conditions),
                   "keep_recovery": keep_recovery, **counts}, f, indent=1)
    return counts
