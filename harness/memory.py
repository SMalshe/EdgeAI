"""Persistent memory ("learning") store.

Facts persist across episodes in a JSONL file. Retrieval is simple keyword
overlap - deliberately cheap so it runs identically for every model size.
The harness condition auto-injects relevant memories into the system prompt;
the raw condition only sees memories if the model calls recall_memories itself.

Two opt-in additions (docs/plans/5), both off unless a runner sets them:

  EMBEDDER   a harness.embed.Embedder. Recall becomes keyword overlap plus
             embedding similarity, so "meeting preferences" finds "I don't
             take calls before 2pm". Without one, recall is exactly as before.
  SUPERSEDE  a similarity threshold (e.g. 0.85). Saving a fact that close to
             an existing one REPLACES it, instead of leaving both to
             contradict each other. The replaced fact goes to
             memory_history.jsonl beside the store, never just deleted.
"""
import datetime
import json
import os
import re

EMBEDDER = None
SUPERSEDE = None
MIN_SIMILARITY = 0.55     # an embedding match below this is not a recall

_WORD = re.compile(r"[a-z0-9]+")
_STOP = {"the", "a", "an", "to", "of", "and", "or", "for", "with", "my", "me",
         "i", "is", "are", "in", "on", "at", "it", "that", "this", "be", "do"}


def _tokens(text):
    """The meaningful words of a text, for matching."""
    return {w for w in _WORD.findall(text.lower()) if w not in _STOP}


def _overlap(query_tokens, fact_tokens):
    """Count shared tokens, treating one as a prefix of the other from four
    characters up.

    Exact set intersection missed the product's own example: "Remember that I
    prefer meetings after 14:00" saved as a fact, then a later task mentioning
    "meeting preferences", shares no token at all - meeting/meetings and
    prefer/prefers are different strings. A prefix match is the cheapest thing
    that catches English plurals and verb endings without a stemmer, and it
    stays deterministic across model sizes, which is why this file is
    keyword-based in the first place.
    """
    score = 0
    for q in query_tokens:
        for f in fact_tokens:
            if q == f or (len(q) >= 4 and len(f) >= 4
                          and (q.startswith(f) or f.startswith(q))):
                score += 1
                break
    return score


class MemoryStore:
    """Facts kept between runs, one JSON line each. Recall is by shared words, plus embedding
    similarity when an embedder is set."""

    def __init__(self, path, embedder=None, supersede=None):
        self.path = path
        self.history_path = os.path.join(os.path.dirname(path), "memory_history.jsonl")
        self._embedder = embedder
        self._supersede = supersede
        self.facts = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    # The agent appends to this file mid-run, so a crash or a
                    # full disk leaves a half-written last line. Refusing to
                    # parse it used to raise here, which meant one torn line
                    # made the agent folder unopenable for every future run -
                    # the whole memory lost to recover one record. Skip what
                    # cannot be read and keep the rest. (webui/server.py's
                    # reader has always done this; the harness had not.)
                    try:
                        fact = json.loads(line)["fact"]
                    except (ValueError, KeyError, TypeError):
                        continue
                    if fact not in self.facts:
                        self.facts.append(fact)

    def save(self, fact):
        """Remember a fact. A fact already stored is reported, not stored twice."""
        fact = str(fact).strip()
        if not fact:
            return "nothing to save"
        # Only memory_k facts (3 or 4) reach the system prompt. A model that
        # re-saves the same preference every run would spend all of those slots
        # on one fact and crowd out everything else it knows.
        if fact in self.facts:
            return f"already in long-term memory: {fact}"
        old = self._superseded_by(fact)
        if old is not None:
            self.facts[self.facts.index(old)] = fact
            self._rewrite()
            with open(self.history_path, "a", encoding="utf-8") as f:
                f.write(json.dumps({"fact": old, "replaced_by": fact,
                                    "when": datetime.datetime.now().isoformat(timespec="seconds")},
                                   ensure_ascii=False) + "\n")
            return f"replaced in long-term memory: '{old}' is now '{fact}'"
        self.facts.append(fact)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"fact": fact}, ensure_ascii=False) + "\n")
        return f"saved to long-term memory: {fact}"

    @property
    def embedder(self):
        """This store's embedder, or the process-wide default."""
        return self._embedder if self._embedder is not None else EMBEDDER

    @property
    def supersede(self):
        """How similar a new fact must be to replace an old one; None never replaces."""
        return self._supersede if self._supersede is not None else SUPERSEDE

    def _superseded_by(self, fact):
        """The existing fact this one replaces, if superseding is on."""
        if not (self.supersede and self.embedder and self.facts):
            return None
        sims = self.embedder.similarities(fact, self.facts)
        if not sims:
            return None
        best = max(range(len(sims)), key=sims.__getitem__)
        return self.facts[best] if sims[best] >= self.supersede else None

    def _rewrite(self):
        """Write every fact back in one atomic step."""
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            for fact in self.facts:
                f.write(json.dumps({"fact": fact}, ensure_ascii=False) + "\n")
        os.replace(tmp, self.path)

    def search(self, query, k=3):
        """The k facts that best match a query. Facts that match nothing are left out."""
        q = _tokens(str(query))
        sims = (self.embedder.similarities(str(query), self.facts)
                if self.embedder and self.facts else None)
        scored = []
        for i, fact in enumerate(self.facts):
            overlap = _overlap(q, _tokens(fact))
            sim = sims[i] if sims else 0.0
            if overlap or sim >= MIN_SIMILARITY:
                scored.append((overlap + (3 * sim if sim >= MIN_SIMILARITY else 0), fact))
        scored.sort(key=lambda t: -t[0])
        return [fact for _, fact in scored[:k]]

    def all(self):
        """A copy of every stored fact."""
        return list(self.facts)
