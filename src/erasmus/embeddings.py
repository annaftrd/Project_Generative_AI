"""Modèles d'embeddings interchangeables. Tous renvoient des vecteurs normalisés (norme 1)."""
from __future__ import annotations

import hashlib
import os
import math
import re
import unicodedata
from collections import Counter

import numpy as np


def _normalize(m: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return m / norms


class OpenAIEmbedder:
    """Embeddings par API (SDK OpenAI) : text-embedding-3-small, gemini-embedding-001 ou mistral-embed, tous multilingues."""

    def __init__(self, model: str = "text-embedding-3-small", provider: str = "openai", limiter=None):
        from .llm import RateLimiter, make_client

        self.client = make_client(provider)
        self.model = model
        self.name = f"{provider}:{model}"
        self.limiter = limiter or RateLimiter()

    def embed(self, texts: list[str], is_query: bool = False) -> np.ndarray:
        out = []
        for i in range(0, len(texts), 32):
            self.limiter.wait()
            resp = self.client.embeddings.create(model=self.model, input=texts[i:i + 32])
            out.extend(d.embedding for d in resp.data)
        return _normalize(np.array(out, dtype=np.float32))


class LocalEmbedder:
    """Modèle ouvert local (sentence-transformers), sans appel d'API. e5 attend des préfixes."""

    def __init__(self, model: str = "intfloat/multilingual-e5-small"):
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(model)
        self.name = f"local:{model}"
        self.e5 = "e5" in model

    def embed(self, texts: list[str], is_query: bool = False) -> np.ndarray:
        if self.e5:
            texts = [("query: " if is_query else "passage: ") + t for t in texts]
        return _normalize(np.asarray(self.model.encode(texts, batch_size=32), dtype=np.float32))


def fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


class HashingEmbedder:
    """TF-IDF sur n-grammes de caractères hachés : hors ligne, sans dépendance. Pour les tests."""

    def __init__(self, dim: int = 4096):
        self.dim = dim
        self.idf: np.ndarray | None = None
        self.name = f"hashing:{dim}"

    def _features(self, text: str) -> Counter:
        words = re.findall(r"\w+", fold(text))
        grams: Counter = Counter()
        for w in words:
            w = f" {w} "
            for n in (3, 4):
                for i in range(len(w) - n + 1):
                    h = int(hashlib.md5(w[i:i + n].encode()).hexdigest()[:8], 16) % self.dim
                    grams[h] += 1
        return grams

    def fit(self, texts: list[str]) -> None:
        df = np.zeros(self.dim)
        for t in texts:
            for h in self._features(t):
                df[h] += 1
        self.idf = np.log((1 + len(texts)) / (1 + df)) + 1

    def embed(self, texts: list[str], is_query: bool = False) -> np.ndarray:
        m = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, t in enumerate(texts):
            for h, c in self._features(t).items():
                m[i, h] = (1 + math.log(c)) * (self.idf[h] if self.idf is not None else 1.0)
        return _normalize(m)


def make_embedder(settings, limiter=None):
    if settings.embedding_backend in ("openai", "mistral", "gemini"):
        model = settings.openai_embedding_model
        if settings.embedding_backend != settings.provider and not os.getenv("EMBEDDING_MODEL"):
            model = {"openai": "text-embedding-3-small", "mistral": "mistral-embed",
                     "gemini": "gemini-embedding-001"}[settings.embedding_backend]
        return OpenAIEmbedder(model, settings.embedding_backend, limiter)
    if settings.embedding_backend == "local":
        return LocalEmbedder(settings.local_embedding_model)
    if settings.embedding_backend == "hashing":
        return HashingEmbedder()
    raise ValueError(f"EMBEDDING_BACKEND inconnu : {settings.embedding_backend}")
