"""StateView -> numbers. Fitted on training scenarios only, saved with the model.

Blocks, each of which can be dropped for an ablation:
  request       the task text
  observation   the latest tool result
  history       last tool, the one before it, and how often each has run
  meta          step, errors, refusals, stall, last status, ids seen so far

Text is TF-IDF by default: no download, no second model, microseconds. With an
embedder (harness/embed.py, a local Ollama model) the two text blocks become
its vectors instead.

Before TF-IDF, specifics become placeholders - an address, a date, an amount -
so a router learns "a price was just read", not the price.
"""
import math
import re
from collections import Counter

import numpy as np

BLOCKS = ("request", "observation", "history", "meta")
META = 8

_SWAP = [(re.compile(p, re.I), f" {r} ") for p, r in (
    (r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", "xaddress"), (r"[\w.\-]+\.xlsx\b", "xsheet"), (r"[\w.\-]+\.pptx\b", "xdeck"),
    (r"\b\d{4}-\d{2}-\d{2}\b", "xdate"), (r"\b\d{1,2}(?::\d{2})\s*(?:[ap]m)?\b|\b\d{1,2}\s*[ap]m\b", "xtime"),
    (r"\$\s?[\d,]+(?:\.\d+)?", "xmoney"), (r"\be\d+\b", "xemailid"), (r"\bc\d+\b", "xeventid"),
    (r"#?\d[\d,.]*", "xnum"))]


def tokens(text):
    """Words and word pairs, with ids, dates and the like replaced by placeholders."""
    text = str(text)
    for rx, r in _SWAP:
        text = rx.sub(r, text)
    words = re.findall(r"[a-z_]+", text.lower())
    return words + [f"{a} {b}" for a, b in zip(words, words[1:])]


class Tfidf:
    """A small TF-IDF text encoder."""

    def __init__(self, vocab=None, idf=None):
        self.vocab, self.idf = vocab or {}, idf or []

    def fit(self, texts, groups, size=1500, min_groups=3):
        """Document frequency counts SCENARIOS, not records, so one long
        episode cannot vote its own words into the vocabulary."""
        seen = {}
        for text, g in zip(texts, groups):
            seen.setdefault(g, set()).update(tokens(text))
        df = Counter(w for ws in seen.values() for w in ws)
        keep = sorted((w for w, n in df.items() if n >= min_groups), key=lambda w: (-df[w], w))[:size]
        self.vocab = {w: i for i, w in enumerate(keep)}
        self.idf = [math.log((1 + len(seen)) / (1 + df[w])) + 1 for w in keep]
        return self

    def transform(self, texts):
        """One weighted word-count row per text."""
        X, cache = np.zeros((len(texts), len(self.vocab)), np.float32), {}
        for r, text in enumerate(texts):
            if text not in cache:
                row = np.zeros(len(self.vocab), np.float32)
                for w, n in Counter(tokens(text)).items():
                    i = self.vocab.get(w)
                    if i is not None:
                        row[i] = (1 + math.log(n)) * self.idf[i]
                norm = float(np.linalg.norm(row))
                cache[text] = row / norm if norm else row
            X[r] = cache[text]
        return X


class Featurizer:
    """Turns StateViews into the number matrix a learned router reads."""

    def __init__(self, classes, blocks=BLOCKS, text="tfidf", size=1500, embed_model=None, embedder=None):
        self.classes, self.blocks = list(classes), tuple(b for b in BLOCKS if b in blocks)
        self.text, self.size, self.embed_model, self.embedder = text, size, embed_model, embedder
        self.request, self.observation = Tfidf(), Tfidf()
        self._requests = {}

    def fit(self, views, groups):
        """Learn the vocabularies. Training scenarios only."""
        if self.text == "tfidf":
            if "request" in self.blocks:
                self.request.fit([v.request for v in views], groups, self.size)
            if "observation" in self.blocks:
                self.observation.fit([v.latest_observation for v in views], groups, self.size)
        return self

    def _text(self, model, texts):
        """Encode texts by TF-IDF, or with an embedding model."""
        if self.text == "tfidf":
            return model.transform(texts)
        if self.embedder is None:
            from harness.embed import Embedder
            self.embedder = Embedder(self.embed_model)
        # An empty observation has no meaning to embed; all zeros says so.
        vecs = self.embedder.embed([t if t.strip() else "(none)" for t in texts])
        return np.array([v if t.strip() else [0.0] * len(v) for t, v in zip(texts, vecs)], np.float32)

    def transform(self, views):
        """One row per view, the chosen feature blocks side by side."""
        parts = []
        if "request" in self.blocks:
            parts.append(self._text(self.request, [v.request for v in views]))
        if "observation" in self.blocks:
            parts.append(self._text(self.observation, [v.latest_observation for v in views]))
        if "history" in self.blocks:
            parts.append(self._history(views))
        if "meta" in self.blocks:
            parts.append(np.array([self._meta(v) for v in views], np.float32).reshape(len(views), META))
        return np.concatenate(parts, axis=1)

    def _history(self, views):
        """Which tools were used: the last two, and how often each."""
        n, at = len(self.classes), {t: i for i, t in enumerate(self.classes)}
        X = np.zeros((len(views), 3 * n), np.float32)
        for r, v in enumerate(views):
            names = [t for t, _ in v.history if t in at]
            for back, t in enumerate(reversed(names[-2:])):
                X[r, back * n + at[t]] = 1
            for t, c in Counter(names).items():
                X[r, 2 * n + at[t]] = math.log1p(c)
        return X

    @staticmethod
    def _meta(v):
        """Progress and trouble counters, and which kinds of id are known."""
        return [min(1.0, v.step / 20), math.log1p(v.errors), math.log1p(v.rejected), math.log1p(v.stalled),
                float(not v.history or v.history[-1][1]), float("email_id" in v.known),
                float("event_id" in v.known), float("spreadsheet" in v.known)]

    def state(self):
        """Everything needed to rebuild this featurizer."""
        s = {"classes": self.classes, "blocks": list(self.blocks), "text": self.text, "size": self.size,
             "embed_model": self.embed_model}
        for k in ("request", "observation"):
            t = getattr(self, k)
            s[k] = {"vocab": list(t.vocab), "idf": [round(x, 5) for x in t.idf]}
        return s

    @classmethod
    def load(cls, s, embedder=None):
        """Rebuild a featurizer from state()."""
        f = cls(s["classes"], s["blocks"], s["text"], s["size"], s["embed_model"], embedder)
        for k in ("request", "observation"):
            setattr(f, k, Tfidf({w: i for i, w in enumerate(s[k]["vocab"])}, s[k]["idf"]))
        return f
