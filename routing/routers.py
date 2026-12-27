"""Every router, behind one method: scores(view, names) -> {tool: score}.

  frequent   how often each tool is next, ignoring the state
  markov     next tool given the last one, smoothed
  keyword    harness/toolrouter.py's own scoring, on the request
  bm25       BM25 of the request and latest result against each tool's text
  embed      cosine similarity instead (needs a local embedding model)
  linear     multinomial logistic regression over routing/features.py
  mlp        the same features through a small network
  pair       scores (state, tool) pairs from what the tool SAYS it does, so it
             can rank tools it was never trained on (routing/pair.py)

`probabilistic` marks routers whose scores are a distribution over tools; only
those may be used with a probability-mass policy.

A saved router is a folder: router.json, plus weights.npz for the learned ones.
"""
import collections
import hashlib
import json
import math
import os
import re

import numpy as np

from harness import toolrouter
from harness.tools import TOOLS

from .features import Featurizer


def softmax(z):
    """Scores to probabilities, along the last axis."""
    z = z - z.max(axis=-1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=-1, keepdims=True)


def dense(layers, X):
    """Affine layers with ReLU between them. Accelerate on Apple silicon raises
    spurious floating-point flags inside float32 matmul (numpy 2, checked
    against a float64 einsum: finite, equal to 2e-6), so those are silenced
    here; the Injector refuses any score that really is not finite."""
    with np.errstate(all="ignore"):
        for i, (W, b) in enumerate(layers):
            X = X @ W + b
            if i < len(layers) - 1:
                X = np.maximum(X, 0)
    return X


class Router:
    """Base class. A router scores tools for a state; a higher score is a better guess."""
    kind, probabilistic = "", True

    def scores(self, view, names):
        """{tool: score} for the tools in names."""
        raise NotImplementedError

    def many(self, views, names):
        """[{tool: score}] - overridden where a batch is much faster."""
        return [self.scores(v, names) for v in views]

    def state(self):
        """JSON-able settings to save."""
        return {}

    def weights(self):
        """Arrays to save."""
        return {}

    def save(self, folder, **meta):
        """Write the router to a folder that load() can read."""
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "router.json"), "w", encoding="utf-8") as f:
            json.dump({"kind": self.kind, "state": self.state(), **meta}, f)
        w = self.weights()
        if w:
            np.savez(os.path.join(folder, "weights.npz"), **w)


# ---------------------------------------------------------------- counting ---

class Frequent(Router):
    """Baseline: how often each tool is used, whatever the state."""
    kind = "frequent"

    def __init__(self, table):
        self.table = table

    @classmethod
    def fit(cls, records, classes):
        """Count target tools, with one added to each so none is zero."""
        n = collections.Counter(r["target_tool"] for r in records)
        total = len(records) + len(classes)
        return cls({t: (n[t] + 1) / total for t in classes})

    def scores(self, view, names):
        return {n: self.table[n] for n in names if n in self.table}

    def state(self):
        return self.table


class Markov(Router):
    """Baseline: which tool usually follows the last one."""
    kind = "markov"

    def __init__(self, table):
        self.table = table

    @classmethod
    def fit(cls, records, classes, alpha=0.5):
        """Count what follows each tool, smoothed towards the overall frequencies."""
        prior = Frequent.fit(records, classes).table
        n = collections.defaultdict(collections.Counter)
        for r in records:
            h = r["view"]["history"]
            n[h[-1][0] if h else "<start>"][r["target_tool"]] += 1
        k = alpha * len(classes)         # back off towards the overall frequencies
        table = {"*": prior}
        for prev, c in n.items():
            total = sum(c.values()) + k
            table[prev] = {t: (c[t] + k * prior[t]) / total for t in classes}
        return cls(table)

    def scores(self, view, names):
        row = self.table.get(view.history[-1][0] if view.history else "<start>", self.table["*"])
        return {n: row[n] for n in names if n in row}

    def state(self):
        return self.table


# --------------------------------------------------------------- retrieval ---

class Keyword(Router):
    """The app's own keyword matching, as a router."""
    kind, probabilistic = "keyword", False

    def scores(self, view, names):
        words = toolrouter._expand(toolrouter._tokens(view.request))
        return {n: toolrouter.score(words, n, TOOLS[n]) for n in names}


def _words(text):
    """Meaningful words, with underscores split."""
    return [w for w in re.findall(r"[a-z0-9]+", str(text).lower().replace("_", " ")) if w not in toolrouter._STOP]


class BM25(Router):
    """Search-engine ranking of tool descriptions against the request and the last result."""
    kind, probabilistic = "bm25", False
    K1, B, OBS_WEIGHT = 1.5, 0.75, 0.3

    def __init__(self):
        self._built = None

    def _index(self, names):
        """Word statistics for these tools, rebuilt only when the set changes."""
        key = tuple(names)
        if self._built is None or self._built[0] != key:
            docs = {n: collections.Counter(_words(toolrouter.tool_text(n, TOOLS[n]))) for n in names}
            df = collections.Counter(w for d in docs.values() for w in d)
            idf = {w: math.log(1 + (len(names) - c + 0.5) / (c + 0.5)) for w, c in df.items()}
            avg = sum(sum(d.values()) for d in docs.values()) / len(docs)
            self._built = key, docs, idf, avg
        return self._built[1:]

    def _one(self, words, names):
        """BM25 score of every tool for one query."""
        docs, idf, avg = self._index(names)
        out = {}
        for n in names:
            d, size = docs[n], sum(docs[n].values())
            out[n] = sum(idf[w] * d[w] * (self.K1 + 1) / (d[w] + self.K1 * (1 - self.B + self.B * size / avg))
                         for w in set(words) if w in d)
        return out

    def scores(self, view, names):
        a = self._one(_words(view.request), names)
        b = self._one(_words(view.latest_observation[:400]), names)
        return {n: a[n] + self.OBS_WEIGHT * b[n] for n in names}


class Embed(Router):
    """Similarity of meaning between the state and each tool's description."""
    kind, probabilistic = "embed", False

    def __init__(self, model="all-minilm", embedder=None):
        self.model, self.embedder = model, embedder

    def scores(self, view, names):
        if self.embedder is None:
            from harness.embed import Embedder
            self.embedder = Embedder(self.model)
        query = view.request + ("\n" + view.latest_observation[:400] if view.latest_observation else "")
        sims = self.embedder.similarities(query, [toolrouter.tool_text(n, TOOLS[n]) for n in names])
        if sims is None:
            raise RuntimeError("the embedding model did not answer")
        return dict(zip(names, sims))

    def state(self):
        return {"model": self.model}


# ----------------------------------------------------------------- learned ---

class Learned(Router):
    """Dense layers with ReLU between them: no hidden layer is logistic
    regression. Inference is numpy, so a live run does not need torch."""

    def __init__(self, features, layers, temperature=1.0, multilabel=False):
        self.features, self.layers = features, layers
        self.temperature, self.multilabel = temperature, multilabel
        self.kind = "linear" if len(layers) == 1 else "mlp"
        self.probabilistic = not multilabel

    def proba(self, views):
        """A probability for every tool, one row per view."""
        z = dense(self.layers, self.features.transform(views)) / self.temperature
        return 1 / (1 + np.exp(-z)) if self.multilabel else softmax(z)

    def many(self, views, names):
        """scores() for many views at once."""
        want, P = set(names), self.proba(views)
        cols = [(i, c) for i, c in enumerate(self.features.classes) if c in want]
        return [{c: float(row[i]) for i, c in cols} for row in P]

    def scores(self, view, names):
        return self.many([view], names)[0]

    def parameters(self):
        """The number of trained weights."""
        return sum(W.size + b.size for W, b in self.layers)

    def state(self):
        return {"features": self.features.state(), "temperature": self.temperature, "multilabel": self.multilabel}

    def weights(self):
        return {f"{k}{i}": a for i, layer in enumerate(self.layers) for k, a in zip("Wb", layer)}


def calibrated(router):
    """The policy a router's own calibration arrived at, or None."""
    from harness.injection import Policy
    meta = getattr(router, "meta", {})
    return Policy("mass", meta["threshold"], floor=meta.get("floor") or 0.0) if meta.get("threshold") else None


def fingerprint(folder):
    """Identifies the exact router a run used, for its record."""
    h = hashlib.sha256()
    for name in ("router.json", "weights.npz"):
        p = os.path.join(folder, name)
        if os.path.exists(p):
            with open(p, "rb") as f:
                h.update(f.read())
    return h.hexdigest()[:12]


def load(folder):
    """Read back a router saved with Router.save()."""
    with open(os.path.join(folder, "router.json"), encoding="utf-8") as f:
        saved = json.load(f)
    kind, s = saved["kind"], saved["state"]
    if kind in ("frequent", "markov"):
        router = {"frequent": Frequent, "markov": Markov}[kind](s)
    elif kind in ("keyword", "bm25"):
        router = {"keyword": Keyword, "bm25": BM25}[kind]()
    elif kind == "embed":
        router = Embed(s["model"])
    else:
        with np.load(os.path.join(folder, "weights.npz")) as f:
            w = dict(f)
        if kind == "pair":
            from .pair import Pair
            deep = len(w) // (2 * s["members"])
            router = Pair([[(w[f"W{j}_{i}"], w[f"b{j}_{i}"]) for i in range(deep)] for j in range(s["members"])],
                          s["temperature"])
        else:
            layers = [(w[f"W{i}"], w[f"b{i}"]) for i in range(len(w) // 2)]
            router = Learned(Featurizer.load(s["features"]), layers, s["temperature"], s["multilabel"])
            gone = [c for c in router.features.classes if c not in TOOLS]
            if gone:
                raise ValueError(f"{folder} was trained on tools that no longer exist: {', '.join(gone)}")
    router.meta = {k: v for k, v in saved.items() if k != "state"}
    return router
