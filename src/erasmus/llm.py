"""Client LLM minimal (SDK OpenAI, sans framework) avec comptage des tokens et de la latence."""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # JSON brut, tel que renvoyé par le modèle (peut être invalide)
    # Champs propres au fournisseur, à renvoyer tels quels dans l'historique. Gemini 3 y met une « thought signature »
    # (extra_content.google.thought_signature) et refuse la suite de la conversation (erreur 400) si elle manque.
    extra: dict = field(default_factory=dict)


@dataclass
class LLMResponse:
    content: str
    tool_calls: list[ToolCall]
    prompt_tokens: int
    completion_tokens: int
    latency_s: float

    def assistant_message(self) -> dict[str, Any]:
        msg: dict[str, Any] = {"role": "assistant", "content": self.content or ("" if not self.tool_calls else None)}
        if self.tool_calls:
            msg["tool_calls"] = [
                {**tc.extra, "id": tc.id, "type": "function", "function": {"name": tc.name, "arguments": tc.arguments}}
                for tc in self.tool_calls
            ]
        return msg


@dataclass
class CostMeter:
    """Accumule le coût d'une requête utilisateur (tous appels LLM confondus)."""

    llm_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    llm_latency_s: float = 0.0
    calls: list[dict] = field(default_factory=list)

    def add(self, purpose: str, resp: LLMResponse) -> None:
        self.llm_calls += 1
        self.prompt_tokens += resp.prompt_tokens
        self.completion_tokens += resp.completion_tokens
        self.llm_latency_s += resp.latency_s
        self.calls.append({
            "purpose": purpose,
            "prompt_tokens": resp.prompt_tokens,
            "completion_tokens": resp.completion_tokens,
            "latency_s": round(resp.latency_s, 3),
        })

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


MISTRAL_BASE_URL = "https://api.mistral.ai/v1"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


def make_client(provider: str, max_retries: int = 8):
    """Client SDK OpenAI ; les API de Mistral et de Gemini sont compatibles (même format de chat, d'outils et d'embeddings)."""
    from openai import OpenAI

    if provider == "mistral":
        key = os.getenv("MISTRAL_API_KEY")
        if not key:
            raise RuntimeError("MISTRAL_API_KEY absente : renseignez-la dans .env (clé gratuite sur console.mistral.ai).")
        return OpenAI(api_key=key, base_url=MISTRAL_BASE_URL, max_retries=max_retries)
    if provider == "gemini":
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY absente : renseignez-la dans .env (clé gratuite sur aistudio.google.com).")
        return OpenAI(api_key=key, base_url=GEMINI_BASE_URL, max_retries=max_retries)
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY absente : copiez .env.example en .env et renseignez la clé.")
    return OpenAI(max_retries=max_retries)


class RateLimiter:
    """Espace les appels d'au moins `min_interval` secondes (partagé entre chat et embeddings)."""

    def __init__(self, min_interval: float = 0.0):
        self.min_interval = min_interval
        self._last = 0.0

    def wait(self) -> None:
        if self.min_interval > 0:
            delay = self._last + self.min_interval - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self._last = time.monotonic()


GEMINI_SCHEMA_KEYS = {"type", "description", "properties", "required", "items", "enum", "nullable", "format"}


def gemini_tools(tools: list[dict]) -> list[dict]:
    """L'API Gemini n'accepte qu'un sous-ensemble de JSON Schema (pas d'additionalProperties, ni d'objet sans propriétés).
    Les contraintes retirées ici restent vérifiées par notre propre code (validate_args et les outils)."""

    def clean(schema: dict) -> dict:
        out = {k: v for k, v in schema.items() if k in GEMINI_SCHEMA_KEYS}
        if "properties" in out:
            out["properties"] = {k: clean(v) for k, v in out["properties"].items()}
        if "items" in out:
            out["items"] = clean(out["items"])
        return out

    result = []
    for t in tools:
        fn = dict(t["function"])
        params = clean(fn.get("parameters", {}))
        if params.get("properties"):
            fn["parameters"] = params
        else:
            fn.pop("parameters", None)   # outil sans argument : Gemini refuse un objet vide
        result.append({"type": "function", "function": fn})
    return result


class OpenAIChat:
    """Appel au modèle de chat (OpenAI, Gemini ou Mistral). Pas de température fixée : certains modèles récents la refusent."""

    def __init__(self, model: str, max_completion_tokens: int = 2000, provider: str = "openai",
                 limiter: RateLimiter | None = None):
        self.client = make_client(provider)
        self.provider = provider
        self.model = model
        self.max_completion_tokens = max_completion_tokens
        self.limiter = limiter or RateLimiter()

    def chat(self, messages: list[dict], tools: list[dict] | None = None, json_mode: bool = False,
             max_completion_tokens: int | None = None) -> LLMResponse:
        limit = max_completion_tokens or self.max_completion_tokens
        kwargs: dict[str, Any] = {"model": self.model, "messages": messages}
        # Mistral et Gemini attendent max_tokens ; les modèles OpenAI récents, max_completion_tokens.
        kwargs["max_completion_tokens" if self.provider == "openai" else "max_tokens"] = limit
        if tools:
            kwargs["tools"] = gemini_tools(tools) if self.provider == "gemini" else tools
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        self.limiter.wait()
        t0 = time.perf_counter()
        try:
            resp = self.client.chat.completions.create(**kwargs)
        except Exception as e:  # modèle qui refuse response_format : on réessaie sans (le prompt impose déjà le JSON)
            if json_mode and type(e).__name__ == "BadRequestError" and "response_format" in str(e):
                kwargs.pop("response_format")
                resp = self.client.chat.completions.create(**kwargs)
            else:
                detail = getattr(e, "body", None) or getattr(getattr(e, "response", None), "text", "")
                raise RuntimeError(f"Appel {self.provider}/{self.model} refusé : {e} | détail : {detail}") from e
        latency = time.perf_counter() - t0
        msg = resp.choices[0].message
        tool_calls = [
            ToolCall(id=tc.id or f"call_{n}_{int(time.time() * 1000)}", name=tc.function.name,
                     arguments=tc.function.arguments or "{}", extra=dict(getattr(tc, "model_extra", None) or {}))
            for n, tc in enumerate(msg.tool_calls or [])
        ]
        usage = resp.usage
        return LLMResponse(
            content=msg.content or "",
            tool_calls=tool_calls,
            prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
            latency_s=latency,
        )


class FakeChat:
    """LLM factice, déterministe et hors ligne : sert aux tests unitaires et à `eval.py --fake`.

    Il ne « comprend » rien : il permet seulement de vérifier la plomberie (boucle, traces, métriques).
    - avec des outils et sans résultat d'outil : appelle search_docs avec la question ;
    - en RAG : recopie le début du premier passage et le cite [S1] ;
    - en reranking : renvoie des notes décroissantes ; en HyDE : renvoie la question.
    Un script de réponses peut être imposé (liste de LLMResponse) pour les tests unitaires.
    """

    def __init__(self, script: list[LLMResponse] | None = None):
        self.script = list(script or [])
        self.model = "fake"
        self._n = 0

    def _resp(self, content: str = "", tool_calls: list[ToolCall] | None = None) -> LLMResponse:
        return LLMResponse(content=content, tool_calls=tool_calls or [], prompt_tokens=100,
                           completion_tokens=20, latency_s=0.001)

    def chat(self, messages, tools=None, json_mode=False, max_completion_tokens=None) -> LLMResponse:
        if self.script:
            return self.script.pop(0)
        self._n += 1
        system = messages[0]["content"] if messages else ""
        last = messages[-1]
        if json_mode and "RERANK" in system:
            import re
            n = len(re.findall(r"^\[\d+\]", last["content"], flags=re.M))
            scores = [{"id": i + 1, "score": max(0, 3 - i)} for i in range(max(n, 1))]
            return self._resp(json.dumps({"scores": scores}))
        if "HYDE" in system:
            return self._resp(last["content"])
        if tools:
            if last["role"] == "user":
                q = last["content"]
                return self._resp(tool_calls=[ToolCall(id=f"call_{self._n}", name="search_docs",
                                                       arguments=json.dumps({"query": q}))])
            if last["role"] == "tool":
                try:
                    data = json.loads(last["content"])
                    passages = data.get("passages", [])
                except (ValueError, AttributeError):
                    passages = []
                if passages:
                    return self._resp(f"{passages[0]['text'][:300]} [{passages[0]['ref']}]")
                return self._resp("Je ne trouve pas cette information dans les documents.")
        if "[S1]" in last.get("content", ""):
            body = last["content"].split("[S1]", 1)[1][:300]
            return self._resp(f"{body.strip()} [S1]")
        return self._resp("Je ne sais pas.")
