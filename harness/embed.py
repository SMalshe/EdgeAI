"""Text embeddings from a small local model, for tool routing and memory
recall (docs/plans/5).

Keyword overlap is precise but misses paraphrase: "auth" and "login" share no
token, and "book me an hour" only routes to the calendar because someone wrote
it into a synonym table. A small embedding model served by the same local
Ollama (nomic-embed-text is about 270 MB, all-minilm about 45 MB) closes that
gap without a second big model resident.

Rules this module keeps:

  - Local only, like the rest of the harness: the same loopback Ollama URL.
  - Never required. If the model is missing or Ollama is down, if_available()
    returns None and every caller keeps its keyword behaviour. Nothing fails
    because an embedding could not be had.
  - Cached on disk, keyed by model and text, so tool descriptions are
    embedded once, not once per task.
"""
import hashlib
import json
import math
import os

import requests

from .llm import OLLAMA_URL

DEFAULT_MODEL = "nomic-embed-text"
CACHE_DIR = os.path.join(os.path.expanduser("~"), ".cache", "agent-lab", "embeddings")


def cosine(a, b):
    """Cosine similarity of two vectors; 0 when either is empty."""
    if not a or not b:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


class Embedder:
    """Client for a local embedding model, with an on-disk cache keyed by model and text.
    Refuses any endpoint that is not on this machine."""

    def __init__(self, model=DEFAULT_MODEL, url=OLLAMA_URL, cache_dir=CACHE_DIR,
                 session=None, timeout=30):
        assert "127.0.0.1" in url or "localhost" in url, "refusing non-local endpoint"
        self.model = model
        self.url = url
        self.timeout = timeout
        self.session = session or requests.Session()
        self.cache_path = os.path.join(cache_dir, f"{model.replace(':', '_').replace('/', '_')}.jsonl")
        self._cache = {}
        self.calls = 0
        if os.path.exists(self.cache_path):
            with open(self.cache_path, encoding="utf-8") as f:
                for line in f:
                    try:
                        row = json.loads(line)
                        self._cache[row["k"]] = row["v"]
                    except (ValueError, KeyError):
                        continue        # a torn line from a killed run

    @classmethod
    def if_available(cls, model=DEFAULT_MODEL, **kw):
        """An Embedder if the model answers, else None (callers keep keywords)."""
        try:
            e = cls(model, **kw)
            e._post(["ping"])        # never from the cache: the question is who answers now
            return e
        except Exception:
            return None

    def _key(self, text):
        """Cache key: the model name is part of it, so models never share vectors."""
        return hashlib.sha256(f"{self.model}\n{text}".encode()).hexdigest()[:32]

    def _post(self, texts):
        """Embed a batch of texts through Ollama, one vector per text."""
        r = self.session.post(f"{self.url}/api/embed", timeout=self.timeout,
                              json={"model": self.model, "input": texts})
        r.raise_for_status()
        vectors = r.json().get("embeddings") or []
        if len(vectors) != len(texts):
            raise RuntimeError("embedding server returned the wrong number of vectors")
        return vectors

    def embed(self, texts):
        """Vectors for texts, in order. Raises if the server cannot answer."""
        texts = [str(t) for t in texts]
        missing = [t for t in dict.fromkeys(texts) if self._key(t) not in self._cache]
        if missing:
            vectors = self._post(missing)
            self.calls += 1
            os.makedirs(os.path.dirname(self.cache_path), exist_ok=True)
            with open(self.cache_path, "a", encoding="utf-8") as f:
                for t, v in zip(missing, vectors):
                    self._cache[self._key(t)] = v
                    f.write(json.dumps({"k": self._key(t), "v": v}) + "\n")
        return [self._cache[self._key(t)] for t in texts]

    def similarities(self, query, texts):
        """Cosine similarity of query to each text, or None if unavailable."""
        try:
            vecs = self.embed([query] + list(texts))
        except Exception:
            return None
        q = vecs[0]
        return [cosine(q, v) for v in vecs[1:]]
