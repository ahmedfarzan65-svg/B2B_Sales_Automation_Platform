"""Embedder interface for lookalikes (FR-ICP-05).

Default: deterministic hashed TF-IDF (no downloads). Set EMBEDDINGS=fastembed with the `fastembed`
package installed to use BAAI/bge-small-en-v1.5.
"""
import hashlib
import logging
import math
import os
import re
from functools import lru_cache

from .lexicon import STOPWORDS

log = logging.getLogger("worker")


class HashedTfidfEmbedder:
    name = "hashtf-512"
    dims = 512

    def _tokens(self, text):
        words = [w for w in re.findall(r"[a-z0-9][a-z0-9+#-]+", text.lower()) if w not in STOPWORDS]
        return words + [f"{a}_{b}" for a, b in zip(words, words[1:])]

    def embed(self, texts):
        out = []
        for text in texts:
            vector = [0.0] * self.dims
            counts = {}
            for token in self._tokens(text):
                counts[token] = counts.get(token, 0) + 1
            for token, n in counts.items():
                index = int.from_bytes(hashlib.blake2b(token.encode(), digest_size=4).digest(), "big") % self.dims
                vector[index] += 1 + math.log(n)
            out.append([round(v, 4) for v in vector])
        return out

    def similarity(self, query, documents):
        """Cosine similarity after IDF weighting over the candidate corpus."""
        corpus = [*documents, query]
        idf = [math.log((len(corpus) + 1) / (sum(1 for d in corpus if d[i]) + 1)) + 1 for i in range(len(query))]
        weighted = [w * q for w, q in zip(idf, query)]
        return [_cosine(weighted, [w * v for w, v in zip(idf, doc)]) for doc in documents]


class FastEmbedEmbedder:
    name = "bge-small-en-v1.5"

    def __init__(self):
        from fastembed import TextEmbedding
        self.model = TextEmbedding("BAAI/bge-small-en-v1.5")

    def embed(self, texts):
        return [[round(float(v), 6) for v in vec] for vec in self.model.embed(list(texts))]

    def similarity(self, query, documents):
        return [_cosine(query, doc) for doc in documents]


def _cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


@lru_cache(maxsize=2)
def _build(kind):
    if kind == "fastembed":
        try:
            return FastEmbedEmbedder()
        except Exception as exc:  # missing package or model download failure
            log.warning("fastembed unavailable (%s); using hashed TF-IDF", type(exc).__name__)
    return HashedTfidfEmbedder()


def get_embedder():
    return _build(os.environ.get("EMBEDDINGS", "hash"))
