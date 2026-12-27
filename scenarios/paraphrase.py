"""Optional: let a model reword requests, and keep only rewordings that still
ask for the same thing.

Templates give each family two or three phrasings, and a router can learn the
template instead of the task. A paraphrase belongs to its scenario: it reuses
the scenario's id, so it stays in the same split by construction.
"""
import json
import re

PROMPT = ("Reword this request the way a busy person might type it. Keep every name, address, date, time, "
          "number, file name and quoted title EXACTLY as written, and every condition. Add nothing.\n\n"
          'REQUEST: {text}\n\nReply with one JSON object: {{"request": "<the reworded request>"}}')

_FACTS = [r"'[^']+'(?!\w)", r"[\w.+-]+@[\w-]+\.\w+", r"[\w\-]+\.(?:xlsx|pptx)", r"\$?\d[\d,.:]*\s?(?:am|pm)?",
          r"\b(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day\b"]
_NEGATION = re.compile(r"\b(?:not|don't|nothing|never|no|except|only|if|otherwise|unless|neither|keep)\b", re.I)


def facts(text, names=()):
    """Everything a paraphrase must carry over verbatim."""
    out = {m.rstrip(".,: ") for rx in _FACTS for m in re.findall(rx, text)}
    return out | {n for n in names if re.search(rf"\b{re.escape(n)}\b", text)}


def faithful(original, new, names=()):
    """No fact lost, none invented, and conditions still conditional."""
    if not new or not 0.4 < len(new) / len(original) < 2.5:
        return False
    if facts(original, names) != facts(new, names):
        return False
    return bool(_NEGATION.search(original)) == bool(_NEGATION.search(new))


def paraphrase(llm, task, n=2, names=None):
    """Up to n verified rewordings. llm should sample (temperature > 0)."""
    from bench.tasks import FIRST
    out = []
    for _ in range(n * 2):
        if len(out) >= n:
            break
        try:
            new = str(json.loads(llm.chat([{"role": "user", "content": PROMPT.format(text=task.prompt)}],
                                          force_json=True, num_predict=300)).get("request", "")).strip()
        except (ValueError, AttributeError):
            continue
        if new != task.prompt and new not in out and faithful(task.prompt, new, names or FIRST):
            out.append(new)
    return out
