"""Configuration centrale, lue depuis l'environnement (.env)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data"
CORPUS_DIR = DATA_DIR / "corpus"
TOOLS_DATA_DIR = DATA_DIR / "tools"
STATE_INIT_DIR = DATA_DIR / "state_init"
STATE_DIR = ROOT / "state"
INDEX_DIR = ROOT / "index"
TRACES_DIR = ROOT / "traces"
RESULTS_DIR = ROOT / "results"

# Consigne de l'enseignant : seul le modèle de chat gpt-6-luna est autorisé avec la clé fournie.
ALLOWED_CHAT_MODEL = "gpt-6-luna"


def _env(name: str, default: str) -> str:
    value = os.getenv(name)
    return value.strip() if value and value.strip() else default


@dataclass
class Settings:
    chat_model: str = field(default_factory=lambda: _env("CHAT_MODEL", ALLOWED_CHAT_MODEL))
    # Embeddings : "openai" (text-embedding-3-small, comme dans le TP RAG), "local"
    # (sentence-transformers, sans API) ou "hashing" (TF-IDF haché, hors ligne, pour les tests).
    embedding_backend: str = field(default_factory=lambda: _env("EMBEDDING_BACKEND", "openai"))
    openai_embedding_model: str = field(default_factory=lambda: _env("EMBEDDING_MODEL", "text-embedding-3-small"))
    local_embedding_model: str = field(default_factory=lambda: _env("LOCAL_EMBEDDING_MODEL", "intfloat/multilingual-e5-small"))

    # Découpage (justifié par l'ablation `python eval.py --ablation chunking`)
    chunk_max_chars: int = int(_env("CHUNK_MAX_CHARS", "900"))
    chunk_overlap: int = int(_env("CHUNK_OVERLAP", "150"))

    # Recherche
    top_k: int = int(_env("TOP_K", "5"))
    n_candidates: int = int(_env("N_CANDIDATES", "15"))
    # Seuil d'abstention sur la similarité cosinus (niveau 1 / 2). Dépend du modèle d'embeddings.
    dense_min_score: float = float(_env("DENSE_MIN_SCORE", "0.30"))
    # Seuil d'abstention sur la note du reranker LLM (0 à 3) pour le niveau 3.
    rerank_min_score: int = int(_env("RERANK_MIN_SCORE", "1"))
    use_hyde: bool = _env("USE_HYDE", "false").lower() == "true"

    # Agent : boucle bornée
    max_steps: int = int(_env("AGENT_MAX_STEPS", "8"))
    max_total_tokens: int = int(_env("AGENT_MAX_TOKENS", "30000"))
    max_completion_tokens: int = int(_env("MAX_COMPLETION_TOKENS", "2000"))

    # Date « métier » (fenêtre de candidature, validité des certificats). Vide = date du jour.
    app_today: str = _env("APP_TODAY", "")

    def __post_init__(self) -> None:
        if self.chat_model != ALLOWED_CHAT_MODEL:
            raise ValueError(
                f"CHAT_MODEL={self.chat_model!r} : seul {ALLOWED_CHAT_MODEL!r} est autorisé pour ce projet."
            )
        if self.dense_min_score == 0.30 and self.embedding_backend == "hashing" and not os.getenv("DENSE_MIN_SCORE"):
            self.dense_min_score = 0.05  # les scores TF-IDF hachés sont plus bas


def get_settings() -> Settings:
    return Settings()
