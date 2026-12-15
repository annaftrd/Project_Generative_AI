"""Recherche : dense (niveau 1), BM25, fusion RRF, reranking LLM et HyDE (niveau 3, RAG avancé).

BM25, RRF, le reranker et HyDE sont écrits à la main (aucun framework).
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .corpus import Chunk, chunk_documents, load_documents
from .embeddings import HashingEmbedder, fold
from .llm import CostMeter

STOPWORDS = set("""
a au aux avec ce ces dans de des du elle en et eux il je la le les leur lui ma mais me meme mes moi mon ne nos
notre nous on ou par pas pour qu que qui sa se ses son sur ta te tes toi ton tu un une vos votre vous c d j l m n s t
y est sont ete etre avoir a ai as avons avez ont quel quelle quels quelles combien comment est-ce faut peut puis
""".split())


def tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", fold(text)) if t not in STOPWORDS and len(t) > 1]


class BM25:
    """Okapi BM25 (k1 = 1,5 ; b = 0,75)."""

    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tfs = [Counter(tokenize(d)) for d in docs]
        self.lens = [sum(tf.values()) for tf in self.tfs]
        self.avgdl = sum(self.lens) / max(len(self.lens), 1)
        df: Counter = Counter()
        for tf in self.tfs:
            df.update(tf.keys())
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query: str) -> np.ndarray:
        q = tokenize(query)
        out = np.zeros(len(self.tfs))
        for i, tf in enumerate(self.tfs):
            s = 0.0
            for t in q:
                if t in tf:
                    f = tf[t]
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.lens[i] / self.avgdl))
            out[i] = s
        return out


def rrf(rankings: list[list[int]], k: int = 60) -> list[tuple[int, float]]:
    """Reciprocal Rank Fusion (Cormack et al., 2009) : score = somme de 1 / (k + rang)."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, idx in enumerate(ranking, start=1):
            scores[idx] = scores.get(idx, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda x: -x[1])


@dataclass
class Hit:
    chunk: Chunk
    score: float          # score de la méthode finale (cosinus, BM25, RRF ou note du reranker)
    dense_score: float = 0.0


@dataclass
class RetrievalResult:
    mode: str
    hits: list[Hit]
    confident: bool       # faux => abstention sans appeler le LLM générateur
    info: dict = field(default_factory=dict)

    @property
    def ids(self) -> list[str]:
        return [h.chunk.id for h in self.hits]


RERANK_SYSTEM = """RERANK. Tu évalues la pertinence de passages pour répondre à une question sur les mobilités Erasmus+.
Note chaque passage de 0 à 3 : 0 = sans rapport ; 1 = même sujet mais ne répond pas ; 2 = répond en partie ; 3 = contient la réponse.
Attention aux entités : un passage sur une autre université ou un autre pays que celui demandé vaut au plus 1.
Réponds uniquement en JSON : {"scores": [{"id": 1, "score": 3}, ...]} avec une entrée par passage."""

HYDE_SYSTEM = """HYDE. Écris un court passage (3 phrases), dans le style d'un guide administratif de relations internationales,
qui répondrait à la question. Invente des valeurs plausibles si besoin : ce texte sert seulement à la recherche."""


class Index:
    def __init__(self, settings, embedder, corpus_dir: Path, index_dir: Path, by_section: bool = True,
                 max_chars: int | None = None, overlap: int | None = None):
        self.settings = settings
        self.embedder = embedder
        docs = load_documents(corpus_dir)
        self.chunks = chunk_documents(docs, max_chars or settings.chunk_max_chars,
                                      settings.chunk_overlap if overlap is None else overlap, by_section)
        texts = [c.text for c in self.chunks]
        if isinstance(embedder, HashingEmbedder):
            embedder.fit(texts)
        self.matrix = self._load_or_embed(texts, index_dir)
        self.bm25 = BM25(texts)

    def _load_or_embed(self, texts: list[str], index_dir: Path) -> np.ndarray:
        key = hashlib.sha1((self.embedder.name + "\x00" + "\x00".join(texts)).encode()).hexdigest()[:16]
        path = Path(index_dir) / f"emb_{key}.npy"
        if path.exists():
            return np.load(path)
        m = self.embedder.embed(texts)
        Path(index_dir).mkdir(parents=True, exist_ok=True)
        np.save(path, m)
        (Path(index_dir) / f"chunks_{key}.jsonl").write_text(
            "\n".join(json.dumps(c.to_dict(), ensure_ascii=False) for c in self.chunks), encoding="utf-8")
        return m

    # --- briques de recherche ---------------------------------------------------------
    def dense(self, query: str, k: int, query_vec: np.ndarray | None = None) -> list[tuple[int, float]]:
        q = query_vec if query_vec is not None else self.embedder.embed([query], is_query=True)[0]
        sims = self.matrix @ q
        order = np.argsort(-sims)[:k]
        return [(int(i), float(sims[i])) for i in order]

    def lexical(self, query: str, k: int) -> list[tuple[int, float]]:
        s = self.bm25.scores(query)
        order = np.argsort(-s)[:k]
        return [(int(i), float(s[i])) for i in order if s[i] > 0]


class Retriever:
    """Modes : dense | bm25 | hybrid | hybrid_rerank (niveau 3) ; option HyDE."""

    def __init__(self, index: Index, llm=None):
        self.index = index
        self.llm = llm
        self.s = index.settings

    def search(self, query: str, mode: str = "dense", k: int | None = None, meter: CostMeter | None = None,
               use_hyde: bool = False) -> RetrievalResult:
        k = k or self.s.top_k
        ix = self.index
        n_all = len(ix.chunks)
        info: dict = {}
        q_vec = ix.embedder.embed([query], is_query=True)[0]
        dense_all = ix.dense(query, n_all, q_vec)
        dense_score = {i: s for i, s in dense_all}
        best_dense = dense_all[0][1] if dense_all else 0.0
        info["best_dense"] = round(best_dense, 4)

        if mode == "dense":
            hits = [Hit(ix.chunks[i], s, s) for i, s in dense_all[:k]]
            return RetrievalResult(mode, hits, best_dense >= self.s.dense_min_score, info)
        if mode == "bm25":
            lex = ix.lexical(query, k)
            return RetrievalResult(mode, [Hit(ix.chunks[i], s, dense_score[i]) for i, s in lex], bool(lex), info)

        rankings = [[i for i, _ in dense_all], [i for i, _ in ix.lexical(query, n_all)]]
        if use_hyde and self.llm is not None:
            hypo = self.llm.chat([{"role": "system", "content": HYDE_SYSTEM}, {"role": "user", "content": query}],
                                 max_completion_tokens=400)
            if meter:
                meter.add("hyde", hypo)
            info["hyde"] = hypo.content
            hv = ix.embedder.embed([hypo.content], is_query=False)[0]
            rankings.append([i for i, _ in ix.dense("", n_all, hv)])
        fused = rrf(rankings)
        if mode == "hybrid":
            hits = [Hit(ix.chunks[i], s, dense_score[i]) for i, s in fused[:k]]
            return RetrievalResult(mode, hits, best_dense >= self.s.dense_min_score, info)
        if mode != "hybrid_rerank":
            raise ValueError(f"mode de recherche inconnu : {mode}")

        cands = [i for i, _ in fused[: self.s.n_candidates]]
        scores = self._rerank(query, cands, meter)
        info["rerank"] = {ix.chunks[i].id: scores[i] for i in cands}
        ordered = sorted(cands, key=lambda i: (-scores[i], cands.index(i)))
        hits = [Hit(ix.chunks[i], float(scores[i]), dense_score[i]) for i in ordered[:k]]
        best = max(scores.values()) if scores else 0
        return RetrievalResult("hybrid_rerank" + ("+hyde" if use_hyde else ""), hits,
                               best >= self.s.rerank_min_score, info)

    def _rerank(self, query: str, cands: list[int], meter: CostMeter | None) -> dict[int, int]:
        """Reranker « listwise » : le LLM lit la question et tous les candidats ensemble."""
        lines = [f"Question : {query}", "", "Passages :"]
        for n, i in enumerate(cands, start=1):
            lines.append(f"[{n}] {self.index.chunks[i].text[:700]}")
        resp = self.llm.chat([{"role": "system", "content": RERANK_SYSTEM},
                              {"role": "user", "content": "\n".join(lines)}], json_mode=True,
                             max_completion_tokens=1500)
        if meter:
            meter.add("rerank", resp)
        scores = {i: 0 for i in cands}
        try:
            for item in json.loads(resp.content).get("scores", []):
                n = int(item["id"])
                if 1 <= n <= len(cands):
                    scores[cands[n - 1]] = max(0, min(3, int(item["score"])))
        except (ValueError, KeyError, TypeError, AttributeError):
            # Réponse illisible : on garde l'ordre RRF (note décroissante artificielle).
            scores = {i: (2 if r < 5 else 1) for r, i in enumerate(cands)}
        return scores
