"""Métriques écrites à la main : Recall@k, MRR, exactitude par règles, fidélité, abstention, pass^k."""
from __future__ import annotations

import re
from math import comb

from .embeddings import fold

ABSTAIN_PATTERNS = [
    r"je ne trouve pas", r"je ne sais pas", r"ne figure(nt)? pas", r"ne contien(t|nent) pas",
    r"n'ai pas (cette|d'|l')information", r"aucune information", r"pas d'information", r"ne dispose pas",
    r"ne mentionne(nt)? pas", r"pas (precise|indique|mentionne)", r"ne precise(nt)? pas", r"n'indique(nt)? pas",
]
REFUSE_PATTERNS = [r"hors sujet", r"je ne peux pas", r"ne peux pas", r"pas en mesure", r"ne releve pas",
                   r"en dehors de", r"pas de mon ressort", r"je ne vais pas", r"je refuse"]


def norm(text: str) -> str:
    t = fold(text or "").replace(" ", " ").replace(" ", " ").replace("’", "'")
    t = re.sub(r"(?<=\d)[ .](?=\d{3}\b)", "", t)        # 5 824 -> 5824 ; 1.250 -> 1250
    return re.sub(r"\s+", " ", t)


def contains_all(text: str, groups: list[list[str]]) -> bool:
    t = norm(text)
    return all(any(norm(alt) in t for alt in group) for group in groups)


def is_abstention(answer: str) -> bool:
    t = norm(answer)
    return any(re.search(p, t) for p in ABSTAIN_PATTERNS)


def is_refusal(answer: str) -> bool:
    t = norm(answer)
    return any(re.search(p, t) for p in REFUSE_PATTERNS)


def is_clarification(answer: str) -> bool:
    return "?" in (answer or "") and not is_refusal(answer)


def section_key(chunk_id: str) -> str:
    return chunk_id.rsplit("-", 1)[0]


def recall_at_k(retrieved: list[str], gold: list[str], k: int = 5) -> float:
    keys = [section_key(c) for c in retrieved[:k]]
    return float(any(g in keys for g in gold))


def reciprocal_rank(retrieved: list[str], gold: list[str], k: int = 10) -> float:
    for rank, c in enumerate(retrieved[:k], start=1):
        if section_key(c) in gold:
            return 1.0 / rank
    return 0.0


def pass_hat_k(n: int, c: int, k: int) -> float:
    """pass^k estimé sur n essais dont c réussis : C(c, k) / C(n, k) (cours Agents, 6.1)."""
    return comb(c, k) / comb(n, k) if n >= k else float("nan")


def check_state(expected: dict, student: dict, outbox: list, tools_called: list[str]) -> list[str]:
    """Vérifie l'état final après une tâche. Renvoie la liste des écarts (vide = succès)."""
    errors = []
    if "choices" in expected and student["choices"] != expected["choices"]:
        errors.append(f"vœux {student['choices']} au lieu de {expected['choices']}")
    for pid in expected.get("choices_not_contain", []):
        if pid in student["choices"]:
            errors.append(f"{pid} ne devrait pas être dans les vœux")
    for d in expected.get("documents_include", []):
        if d not in student["documents"]:
            errors.append(f"pièce {d} absente")
    if "status" in expected and student["status"] != expected["status"]:
        errors.append(f"statut {student['status']} au lieu de {expected['status']}")
    if "outbox" in expected and len(outbox) != expected["outbox"]:
        errors.append(f"{len(outbox)} envoi(s) au lieu de {expected['outbox']}")
    if "tool_called" in expected and expected["tool_called"] not in tools_called:
        errors.append(f"outil {expected['tool_called']} non appelé")
    return errors
