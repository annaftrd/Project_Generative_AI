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

# Consigne de l'enseignant : avec la clé OpenAI fournie, seul le modèle de chat gpt-6-luna est autorisé.
ALLOWED_CHAT_MODEL = "gpt-6-luna"
# Fournisseurs : modèle de chat et d'embeddings par défaut, seuil d'abstention dense par défaut.
PROVIDERS = {
    "openai": {"chat": ALLOWED_CHAT_MODEL, "embed": "text-embedding-3-small", "dense_min": "0.30", "min_interval": "0"},
    # Mistral (offre Experiment, cf. TP RAG). mistral-embed donne des cosinus élevés même entre textes sans rapport :
    # seuil dense désactivé par défaut, l'abstention repose sur le prompt (calibration : --ablation retrieval).
    "mistral": {"chat": "mistral-small-latest", "embed": "mistral-embed", "dense_min": "0.0", "min_interval": "1.2"},
    # Gemini (clé gratuite Google AI Studio ; gemini-3.5-flash-lite : 15 requêtes/min, 500/jour), modèle des résultats.
    # Les scores cosinus des questions avec et sans réponse se chevauchent (results/ablation_retrieval.md) : seuil dense
    # désactivé. Modèles disponibles : scripts/list_models.py.
    "gemini": {"chat": "gemini-3.5-flash-lite", "embed": "gemini-embedding-001", "dense_min": "0.0", "min_interval": "4.5"},
}


def _default_provider() -> str:
    explicit = os.getenv("LLM_PROVIDER", "").strip().lower()
    if explicit:
        return explicit
    for provider, key in (("openai", "OPENAI_API_KEY"), ("gemini", "GEMINI_API_KEY"), ("mistral", "MISTRAL_API_KEY")):
        if os.getenv(key):
            return provider
    return "openai"


def _env(name: str, default: str) -> str:
    value = os.getenv(name)
    return value.strip() if value and value.strip() else default


@dataclass
class Settings:
    provider: str = field(default_factory=_default_provider)
    chat_model: str = field(default_factory=lambda: _env("CHAT_MODEL", PROVIDERS.get(_default_provider(), PROVIDERS["openai"])["chat"]))
    # Embeddings : "openai" (text-embedding-3-small), "gemini" (gemini-embedding-001), "mistral" (mistral-embed),
    # "local" (sentence-transformers, sans API) ou "hashing" (TF-IDF haché, hors ligne, pour les tests).
    # Par défaut : celui du fournisseur de chat.
    embedding_backend: str = field(default_factory=lambda: _env("EMBEDDING_BACKEND", _default_provider()))
    openai_embedding_model: str = field(default_factory=lambda: _env("EMBEDDING_MODEL", PROVIDERS.get(_default_provider(), PROVIDERS["openai"])["embed"]))
    # Délai minimal entre deux appels d'API (les offres gratuites de Gemini et Mistral limitent le débit).
    min_interval_s: float = field(default_factory=lambda: float(_env("LLM_MIN_INTERVAL", PROVIDERS.get(_default_provider(), PROVIDERS["openai"])["min_interval"])))
    local_embedding_model: str = field(default_factory=lambda: _env("LOCAL_EMBEDDING_MODEL", "intfloat/multilingual-e5-small"))

    # Découpage (justifié par l'ablation `python eval.py --ablation chunking`)
    chunk_max_chars: int = int(_env("CHUNK_MAX_CHARS", "900"))
    chunk_overlap: int = int(_env("CHUNK_OVERLAP", "150"))

    # Recherche
    top_k: int = int(_env("TOP_K", "5"))
    n_candidates: int = int(_env("N_CANDIDATES", "15"))
    # Seuil d'abstention sur la similarité cosinus (niveau 1 / 2). Dépend du modèle d'embeddings.
    dense_min_score: float = field(default_factory=lambda: float(_env("DENSE_MIN_SCORE", PROVIDERS.get(_default_provider(), PROVIDERS["openai"])["dense_min"])))
    # Seuil d'abstention sur la note du reranker LLM (0 à 3) pour le niveau 3.
    rerank_min_score: int = int(_env("RERANK_MIN_SCORE", "1"))
    use_hyde: bool = _env("USE_HYDE", "false").lower() == "true"

    # Agent : boucle bornée
    max_steps: int = int(_env("AGENT_MAX_STEPS", "8"))
    max_total_tokens: int = int(_env("AGENT_MAX_TOKENS", "30000"))
    # Les modèles Gemini récents « réfléchissent » et comptent ces tokens dans la limite : marge plus large.
    max_completion_tokens: int = field(default_factory=lambda: int(_env("MAX_COMPLETION_TOKENS", "4096" if _default_provider() == "gemini" else "2000")))

    # Date « métier » (fenêtre de candidature, validité des certificats). Vide = date du jour.
    app_today: str = _env("APP_TODAY", "")

    def __post_init__(self) -> None:
        if self.provider not in PROVIDERS:
            raise ValueError(f"LLM_PROVIDER inconnu : {self.provider!r} (attendu : {', '.join(PROVIDERS)}).")
        if self.provider == "openai" and self.chat_model != ALLOWED_CHAT_MODEL:
            raise ValueError(
                f"CHAT_MODEL={self.chat_model!r} : avec la clé OpenAI, seul {ALLOWED_CHAT_MODEL!r} est autorisé."
            )
        if self.embedding_backend == "hashing" and not os.getenv("DENSE_MIN_SCORE"):
            self.dense_min_score = 0.05  # les scores TF-IDF hachés sont plus bas


def get_settings() -> Settings:
    return Settings()
