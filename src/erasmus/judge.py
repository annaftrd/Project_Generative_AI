"""Juge LLM (même modèle que l'assistant) pour l'exactitude et la fidélité. Ses chiffres ne valent qu'après calibration
sur 20 cas annotés à la main (scripts/calibrate_judge.py)."""
from __future__ import annotations

import json

JUDGE_SYSTEM = """Tu es un correcteur strict. On te donne une question, la réponse de référence et la réponse d'un assistant.
- "correct" : true si la réponse de l'assistant contient l'information de la référence sans erreur factuelle ; une
  information supplémentaire exacte est acceptée ; une contradiction ou une valeur fausse rend la réponse incorrecte.
- "faithful" : si des passages cités sont fournis, true si chaque affirmation factuelle de la réponse est soutenue par ces
  passages ; null si aucun passage n'est fourni.
Réponds uniquement en JSON : {"correct": true|false, "faithful": true|false|null, "justification": "une phrase"}"""


def judge(llm, question: str, reference: str, answer: str, cited_passages: list[str], meter=None) -> dict:
    passages = "\n\n".join(f"- {p}" for p in cited_passages) or "(aucun)"
    user = f"Question : {question}\n\nRéférence : {reference}\n\nRéponse de l'assistant : {answer}\n\nPassages cités :\n{passages}"
    resp = llm.chat([{"role": "system", "content": JUDGE_SYSTEM}, {"role": "user", "content": user}], json_mode=True,
                    max_completion_tokens=600)
    if meter is not None:
        meter.add("judge", resp)
    try:
        out = json.loads(resp.content)
        return {"correct": bool(out.get("correct")), "faithful": out.get("faithful"),
                "justification": out.get("justification", "")}
    except (ValueError, AttributeError):
        return {"correct": None, "faithful": None, "justification": "réponse du juge illisible"}
