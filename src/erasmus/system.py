"""Façade commune aux 4 niveaux : même entrée, même format de sortie, même trace JSONL."""
from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import rules
from .agent import Agent, AgentRun
from .config import CORPUS_DIR, INDEX_DIR, STATE_DIR, STATE_INIT_DIR, TRACES_DIR, get_settings
from .embeddings import make_embedder
from .llm import CostMeter, FakeChat, OpenAIChat, RateLimiter
from .prompts import AGENT_SYSTEM, LEVEL0_SYSTEM, LEVEL1_SYSTEM
from .retrieval import Index, Retriever
from .state import StateStore
from .tools import ToolContext

LEVELS = {
    0: "LLM seul",
    1: "RAG (recherche dense + citations + abstention)",
    2: "Agent outillé (RAG dense comme outil)",
    3: "Agent + RAG avancé (hybride BM25/dense, RRF, reranking LLM)",
}
CITE_S = re.compile(r"\[S(\d+)\]")
CITE_REF = re.compile(r"\[([a-z0-9_]+#[a-z0-9-]+)\]")


@dataclass
class Result:
    level: int
    question: str
    answer: str = ""
    status: str = "done"
    sources: list[dict] = field(default_factory=list)      # sources citées
    retrieved: list[str] = field(default_factory=list)     # ids des chunks récupérés (1re recherche)
    steps: list[dict] = field(default_factory=list)
    pending: dict | None = None
    llm_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_s: float = 0.0
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def to_dict(self) -> dict:
        d = dict(self.__dict__)
        d["total_tokens"] = self.total_tokens
        return d


class Assistant:
    def __init__(self, settings=None, llm=None, state_dir: Path | None = None, traces_dir: Path | None = TRACES_DIR,
                 fake: bool = False):
        self.s = settings or get_settings()
        if fake:
            self.s.embedding_backend = "hashing"
            self.s.dense_min_score = 0.05
        limiter = RateLimiter(self.s.min_interval_s)
        self.llm = llm or (FakeChat() if fake else OpenAIChat(self.s.chat_model, self.s.max_completion_tokens,
                                                              self.s.provider, limiter))
        self.index = Index(self.s, make_embedder(self.s, limiter), CORPUS_DIR, INDEX_DIR)
        self.retriever = Retriever(self.index, self.llm)
        self.store = StateStore(state_dir or STATE_DIR, STATE_INIT_DIR)
        self.agent = Agent(self.llm, self.s)
        self.traces_dir = traces_dir
        self._runs: dict[str, tuple[AgentRun, Result, float]] = {}

    # ------------------------------------------------------------------------------------
    def ask(self, level: int, question: str, student_id: str | None = None, history: list[dict] | None = None) -> Result:
        t0 = time.perf_counter()
        meter = CostMeter()
        res = Result(level=level, question=question)
        if level == 0:
            resp = self.llm.chat([{"role": "system", "content": LEVEL0_SYSTEM}, *(history or []),
                                  {"role": "user", "content": question}])
            meter.add("answer", resp)
            res.answer = resp.content
        elif level == 1:
            self._rag(question, history or [], meter, res)
        elif level in (2, 3):
            ctx = ToolContext(settings=self.s, store=self.store, student_id=student_id, retriever=self.retriever,
                              retrieval_mode="dense" if level == 2 else "hybrid_rerank",
                              use_hyde=level == 3 and self.s.use_hyde, meter=meter)
            prompt = AGENT_SYSTEM.format(student=student_id or "aucun", today=rules.today(self.s).isoformat())
            run = self.agent.start(prompt, history or [], question, ctx)
            return self._finish_agent(run, res, t0)
        else:
            raise ValueError(f"niveau inconnu : {level}")
        return self._finish(res, meter, t0)

    def confirm(self, run_id: str, approved: bool) -> Result:
        run, res, t0 = self._runs.pop(run_id)
        run = self.agent.resume(run, approved)
        return self._finish_agent(run, res, t0)

    # ------------------------------------------------------------------------------------
    def _rag(self, question: str, history: list[dict], meter: CostMeter, res: Result) -> None:
        r = self.retriever.search(question, mode="dense", meter=meter)
        res.retrieved = r.ids
        res.steps.append({"type": "retrieval", "mode": r.mode, "confident": r.confident, "info": r.info,
                          "hits": [{"id": h.chunk.id, "score": round(h.score, 4)} for h in r.hits]})
        if not r.confident:
            from .prompts import ABSTAIN
            res.answer = f"{ABSTAIN} Vous pouvez contacter le service des relations internationales (ri@esin.example)."
            res.steps.append({"type": "abstention_par_seuil", "best_dense": r.info.get("best_dense")})
            return
        context = "\n\n".join(f"[S{n}] ({h.chunk.title} › {h.chunk.section})\n{h.chunk.text}"
                              for n, h in enumerate(r.hits, start=1))
        user = f"Passages :\n{context}\n\nQuestion : {question}"
        resp = self.llm.chat([{"role": "system", "content": LEVEL1_SYSTEM}, *history, {"role": "user", "content": user}])
        meter.add("answer", resp)
        res.answer = resp.content
        cited = sorted({int(n) for n in CITE_S.findall(resp.content)})
        res.sources = [{"ref": f"S{n}", "id": r.hits[n - 1].chunk.id, "title": r.hits[n - 1].chunk.title,
                        "section": r.hits[n - 1].chunk.section, "text": r.hits[n - 1].chunk.text}
                       for n in cited if 1 <= n <= len(r.hits)]
        invalid = [n for n in cited if not 1 <= n <= len(r.hits)]
        if invalid:
            res.steps.append({"type": "citation_invalide", "refs": invalid})

    def _finish_agent(self, run: AgentRun, res: Result, t0: float) -> Result:
        res.steps = run.steps
        res.status = run.status
        res.answer = run.answer
        if run.ctx.retrievals:
            res.retrieved = run.ctx.retrievals[0]["ids"]
        by_id = {c.id: c for c in self.index.chunks}
        res.sources = [{"ref": cid, "id": cid, "title": by_id[cid].title, "section": by_id[cid].section,
                        "text": by_id[cid].text}
                       for cid in dict.fromkeys(CITE_REF.findall(run.answer or "")) if cid in by_id]
        if run.status == "awaiting_confirmation":
            res.pending = run.pending
            res.answer = res.answer or "Action irréversible en attente de votre confirmation."
            self._runs[res.run_id] = (run, res, t0)
        return self._finish(res, run.meter, t0)

    def _finish(self, res: Result, meter: CostMeter, t0: float) -> Result:
        res.llm_calls, res.prompt_tokens, res.completion_tokens = meter.llm_calls, meter.prompt_tokens, meter.completion_tokens
        res.latency_s = round(time.perf_counter() - t0, 3)
        if self.traces_dir is not None and res.status != "awaiting_confirmation":
            self.log(res, meter)
        return res

    def log(self, res: Result, meter: CostMeter) -> None:
        Path(self.traces_dir).mkdir(parents=True, exist_ok=True)
        rec = {"ts": datetime.now().isoformat(timespec="seconds"), "model": getattr(self.llm, "model", "?"),
               **{k: v for k, v in res.to_dict().items() if k != "sources"},
               "sources": [{k: s[k] for k in ("id", "title", "section")} for s in res.sources],
               "llm_call_detail": meter.calls}
        with open(Path(self.traces_dir) / f"traces_{datetime.now():%Y%m%d}.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
