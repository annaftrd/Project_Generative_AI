"""Règles métier vérifiées par du code (et non laissées au jugement du LLM)."""
from __future__ import annotations

from datetime import date, timedelta

LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2"]
REQUIRED_DOCUMENTS = ["cv", "lettre_motivation", "releve_notes", "certificat_langue"]
APPLICATION_OPEN = date(2026, 12, 1)
APPLICATION_CLOSE = date(2027, 2, 15)
CERT_VALIDITY_DAYS = 730          # « moins de 2 ans à la date d'envoi »
MAX_CHOICES = 3
GRANT_BY_GROUP = {1: 350, 2: 300, 3: 250}   # € / mois, 2027-2028
AMI_MONTHLY, AMI_MIN_MONTHS, AMI_MAX_MONTHS = 400, 2, 9
GREEN_TRAVEL_BONUS = 50


def today(settings) -> date:
    return date.fromisoformat(settings.app_today) if settings.app_today else date.today()


def valid_certs(student: dict, on: date) -> list[dict]:
    return [c for c in student.get("language_certs", [])
            if on - date.fromisoformat(c["date"]) < timedelta(days=CERT_VALIDITY_DAYS)]


def eligibility(student: dict, partner: dict, on: date) -> list[str]:
    """Liste des raisons d'inéligibilité (vide = éligible)."""
    problems = []
    if student["year"] not in partner["levels"]:
        problems.append(f"ouvert seulement en {', '.join(partner['levels'])} (vous êtes en {student['year']})")
    if student["gpa"] < partner["min_gpa"]:
        problems.append(f"moyenne minimale {partner['min_gpa']}/20 (vous avez {student['gpa']}/20)")
    certs = valid_certs(student, on)
    ok_lang = any(c["lang"] == req["lang"] and LEVELS.index(c["level"]) >= LEVELS.index(req["level"])
                  for req in partner["language_any_of"] for c in certs)
    if not ok_lang:
        need = " ou ".join(f"{r['lang']} {r['level']}" for r in partner["language_any_of"])
        expired = [c for c in student.get("language_certs", []) if c not in certs]
        extra = " (certificat de plus de 2 ans non pris en compte)" if expired else ""
        problems.append(f"niveau de langue insuffisant : il faut {need} avec un certificat valide{extra}")
    return problems


def submission_problems(student: dict, partners: dict, on: date) -> list[str]:
    problems = []
    if student["status"] != "brouillon":
        problems.append("le dossier a déjà été envoyé")
    if not (APPLICATION_OPEN <= on <= APPLICATION_CLOSE):
        problems.append(f"hors de la période de candidature ({APPLICATION_OPEN:%d/%m/%Y} au {APPLICATION_CLOSE:%d/%m/%Y})")
    missing = [d for d in REQUIRED_DOCUMENTS if d not in student["documents"]]
    if missing:
        problems.append("pièces manquantes : " + ", ".join(missing))
    if not 1 <= len(student["choices"]) <= MAX_CHOICES:
        problems.append(f"il faut entre 1 et {MAX_CHOICES} vœux (actuellement {len(student['choices'])})")
    if student["gpa"] < 12:
        problems.append(f"moyenne générale inférieure à 12/20 ({student['gpa']}/20)")
    for pid in student["choices"]:
        for p in eligibility(student, partners[pid], on):
            problems.append(f"vœu {pid} : {p}")
    return problems
