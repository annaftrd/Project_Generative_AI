"""Boucle d'agent ReAct écrite sans framework.

- boucle bornée : nombre d'étapes (max_steps) et budget de tokens (max_total_tokens) ;
- arguments validés par code contre le schéma JSON ; erreurs d'outils renvoyées au modèle ;
- détection des appels répétés à l'identique ;
- toute action irréversible met la boucle en pause : elle ne reprend qu'avec la décision de l'utilisateur.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

from .llm import CostMeter
from .tools import IRREVERSIBLE, TOOLS, ToolContext, ToolError, validate_args


@dataclass
class AgentRun:
    messages: list[dict]
    ctx: ToolContext
    meter: CostMeter
    steps: list[dict] = field(default_factory=list)
    status: str = "running"         # running | done | awaiting_confirmation | max_steps | max_tokens
    answer: str = ""
    pending: dict | None = None     # appel irréversible en attente de confirmation
    queued: list = field(default_factory=list)  # appels restants du même tour, après la pause
    call_counts: dict = field(default_factory=dict)
    n_llm_steps: int = 0
    started: float = field(default_factory=time.perf_counter)


class Agent:
    def __init__(self, llm, settings, tool_names: list[str] | None = None):
        self.llm = llm
        self.s = settings
        self.tools = {n: TOOLS[n] for n in (tool_names or TOOLS)}
        self.schemas = [t.schema() for t in self.tools.values()]

    def start(self, system_prompt: str, history: list[dict], question: str, ctx: ToolContext) -> AgentRun:
        meter = ctx.meter or CostMeter()
        ctx.meter = meter
        messages = [{"role": "system", "content": system_prompt}, *history, {"role": "user", "content": question}]
        run = AgentRun(messages=messages, ctx=ctx, meter=meter)
        return self._loop(run)

    def resume(self, run: AgentRun, approved: bool) -> AgentRun:
        """Reprend après la décision de l'utilisateur sur l'action irréversible en attente."""
        call = run.pending
        run.pending = None
        if approved:
            result = self._execute(run, call["name"], call["args"])
        else:
            result = {"status": "annulé", "message": "L'utilisateur a refusé cette action. Ne la relance pas."}
        run.steps.append({"type": "confirmation", "tool": call["name"], "args": call["args"], "approved": approved,
                          "result": result})
        run.messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result, ensure_ascii=False)})
        run.status = "running"
        self._drain_queue(run)
        if run.status == "running":
            return self._loop(run)
        return run

    # ------------------------------------------------------------------------------------
    def _loop(self, run: AgentRun) -> AgentRun:
        while run.status == "running":
            if run.n_llm_steps >= self.s.max_steps:
                run.status = "max_steps"
                run.answer = run.answer or "Je m'arrête : nombre maximal d'étapes atteint. Reformulez ou simplifiez la demande."
                break
            if run.meter.total_tokens >= self.s.max_total_tokens:
                run.status = "max_tokens"
                run.answer = "Je m'arrête : budget de tokens atteint pour cette demande."
                break
            t0 = time.perf_counter()
            resp = self.llm.chat(run.messages, tools=self.schemas)
            run.meter.add("agent", resp)
            run.n_llm_steps += 1
            run.messages.append(resp.assistant_message())
            run.steps.append({"type": "llm", "step": run.n_llm_steps, "content": resp.content,
                              "tool_calls": [{"name": tc.name, "arguments": tc.arguments} for tc in resp.tool_calls],
                              "prompt_tokens": resp.prompt_tokens, "completion_tokens": resp.completion_tokens,
                              "latency_s": round(time.perf_counter() - t0, 3)})
            if not resp.tool_calls:
                run.status = "done"
                run.answer = resp.content
                break
            run.queued = list(resp.tool_calls)
            self._drain_queue(run)
        return run

    def _drain_queue(self, run: AgentRun) -> None:
        while run.queued:
            tc = run.queued.pop(0)
            if run.status == "awaiting_confirmation":
                # Une seule action irréversible à la fois : les appels suivants sont reportés.
                run.messages.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(
                    {"error": "appel non exécuté : une confirmation est en attente ; relance-le ensuite si besoin."})})
                continue
            result, pause = self._handle_call(run, tc)
            if pause:
                run.status = "awaiting_confirmation"
                continue
            run.messages.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(result, ensure_ascii=False)})

    def _handle_call(self, run: AgentRun, tc) -> tuple[Any, bool]:
        step: dict = {"type": "tool", "tool": tc.name, "raw_arguments": tc.arguments}
        try:
            tool = self.tools.get(tc.name)
            if tool is None:
                raise ToolError(f"outil inconnu : {tc.name}. Outils disponibles : {', '.join(self.tools)}.")
            try:
                args = json.loads(tc.arguments or "{}")
            except json.JSONDecodeError as e:
                raise ToolError(f"arguments JSON invalides ({e.msg}) : renvoie un objet JSON valide.")
            validate_args(tool, args)
            step["args"], step["effect"] = args, tool.effect
            sig = tc.name + json.dumps(args, sort_keys=True)
            run.call_counts[sig] = run.call_counts.get(sig, 0) + 1
            if run.call_counts[sig] > 2:
                raise ToolError("appel identique déjà effectué deux fois : utilise le résultat obtenu ou change d'approche.")
            if tool.effect == IRREVERSIBLE:
                run.pending = {"id": tc.id, "name": tc.name, "args": args, "effect": tool.effect}
                step["status"] = "en attente de confirmation"
                run.steps.append(step)
                return None, True
            t0 = time.perf_counter()
            result = self._execute(run, tc.name, args)
            step["duration_s"] = round(time.perf_counter() - t0, 3)
        except ToolError as e:
            result = {"error": str(e)}
        step["result"] = result
        run.steps.append(step)
        return result, False

    def _execute(self, run: AgentRun, name: str, args: dict) -> Any:
        try:
            return self.tools[name].fn(run.ctx, **args)
        except ToolError as e:
            return {"error": str(e)}
        except Exception as e:  # erreur inattendue : renvoyée au modèle plutôt que de planter
            return {"error": f"erreur interne de l'outil ({type(e).__name__}) : {e}"}
