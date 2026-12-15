"""Outils de l'agent : schémas JSON, classe d'effet, implémentations et règles métier.

Classes d'effet (cours « LLM Agents », 2.3) :
- lecture              : aucun effet sur le monde ;
- ecriture_reversible  : modifie le brouillon du dossier, annulable par l'étudiant ;
- ecriture_irreversible: envoi au service RI ; exige une confirmation explicite de l'utilisateur,
                         des règles métier vérifiées par du code et une clé d'idempotence.
L'agent n'agit que sur le dossier de l'étudiant connecté (moindre privilège) : aucun outil ne
prend d'identifiant d'étudiant en argument.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable

from . import rules
from .config import TOOLS_DATA_DIR
from .llm import CostMeter

READ, WRITE, IRREVERSIBLE = "lecture", "ecriture_reversible", "ecriture_irreversible"


class ToolError(Exception):
    """Erreur renvoyée au modèle avec un message qui dit quoi faire."""


def _load(name: str) -> dict:
    return json.loads((TOOLS_DATA_DIR / name).read_text(encoding="utf-8"))


PARTNERS = {k: v for k, v in _load("partners.json").items() if not k.startswith("_")}
RATES = _load("rates.json")
COST = {k: v for k, v in _load("cost_of_living.json").items() if not k.startswith("_")}
TRIPS = _load("trips.json")["trips"]
CITY_TO_PARTNER = {p["city"].lower(): pid for pid, p in PARTNERS.items()}


@dataclass
class ToolContext:
    settings: Any
    store: Any
    student_id: str | None
    retriever: Any = None
    retrieval_mode: str = "dense"
    use_hyde: bool = False
    meter: CostMeter | None = None
    retrievals: list = field(default_factory=list)   # pour Recall@k / MRR

    def require_student(self) -> dict:
        if not self.student_id:
            raise ToolError("Aucun étudiant connecté : demande à l'utilisateur de se connecter (menu de gauche).")
        return self.store.student(self.student_id)


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict
    effect: str
    fn: Callable[..., Any]

    def schema(self) -> dict:
        return {"type": "function", "function": {
            "name": self.name, "description": f"[{self.effect}] {self.description}", "parameters": self.parameters}}


def _partner_id(value: str) -> str:
    v = value.strip().lower()
    if v in PARTNERS:
        return v
    if v in CITY_TO_PARTNER:
        return CITY_TO_PARTNER[v]
    raise ToolError(f"partenaire inconnu : '{value}'. Identifiants valides : {', '.join(PARTNERS)}.")


# --- outils de lecture -----------------------------------------------------------------------

def search_docs(ctx: ToolContext, query: str) -> dict:
    res = ctx.retriever.search(query, mode=ctx.retrieval_mode, meter=ctx.meter, use_hyde=ctx.use_hyde)
    ctx.retrievals.append({"query": query, "ids": res.ids, "mode": res.mode, "confident": res.confident})
    if not res.confident:
        return {"passages": [], "message": "Aucun passage pertinent dans les documents : abstiens-toi sur ce point."}
    return {"passages": [{"ref": h.chunk.id, "text": h.chunk.text} for h in res.hits]}


def list_partners(ctx: ToolContext, only_eligible: bool = False) -> dict:
    student = ctx.store.student(ctx.student_id) if ctx.student_id else None
    on = rules.today(ctx.settings)
    out = []
    for pid, p in PARTNERS.items():
        item = {"id": pid, "nom": p["name"], "ville": p["city"], "pays": p["country"], "groupe_bourse": p["group"],
                "places": p["places"], "annees": p["levels"], "moyenne_min": p["min_gpa"],
                "langue": " ou ".join(f"{r['lang']} {r['level']}" for r in p["language_any_of"])}
        if student:
            problems = rules.eligibility(student, p, on)
            item["eligible"] = not problems
            if problems:
                item["raisons"] = problems
        if not only_eligible or item.get("eligible", True):
            out.append(item)
    return {"partenaires": out}


def get_my_application(ctx: ToolContext) -> dict:
    s = ctx.require_student()
    return {"etudiant": ctx.student_id, **{k: v for k, v in s.items()},
            "pieces_manquantes": [d for d in rules.REQUIRED_DOCUMENTS if d not in s["documents"]],
            "problemes_avant_envoi": rules.submission_problems(s, PARTNERS, rules.today(ctx.settings))}


def convert_currency(ctx: ToolContext, amount: float, from_currency: str, to_currency: str) -> dict:
    r = RATES["rates"]
    f, t = from_currency.upper(), to_currency.upper()
    for c in (f, t):
        if c not in r:
            raise ToolError(f"devise inconnue : {c}. Devises disponibles : {', '.join(r)}.")
    value = amount / r[f] * r[t]
    return {"montant": amount, "de": f, "vers": t, "resultat": round(value, 2), "taux_du": RATES["date"]}


def cost_of_living(ctx: ToolContext, city: str, months: int = 1) -> dict:
    key = next((c for c in COST if c.lower() == city.strip().lower()), None)
    if key is None:
        raise ToolError(f"ville inconnue : '{city}'. Villes disponibles : {', '.join(COST)}.")
    if not 1 <= months <= 12:
        raise ToolError("months doit être compris entre 1 et 12.")
    c = COST[key]
    monthly = c["loyer"] + c["alimentation"] + c["transport"] + c["autres"]
    out = {"ville": key, "par_mois_eur": monthly, "detail_mensuel_eur": {k: c[k] for k in ("loyer", "alimentation", "transport", "autres")},
           "mois": months, "total_eur": monthly * months, "monnaie_locale": c["currency"]}
    if "remarque" in c:
        out["remarque"] = c["remarque"]
    return out


def search_trips(ctx: ToolContext, destination: str, origin: str = "Paris", green_only: bool = False,
                 max_price: float | None = None, sort_by: str = "price") -> dict:
    res = [t for t in TRIPS if t["destination"].lower() == destination.strip().lower()
           and t["origin"].lower() == origin.strip().lower()]
    if not res:
        dests = sorted({t["destination"] for t in TRIPS})
        raise ToolError(f"aucun trajet {origin} → {destination}. Destinations disponibles depuis Paris : {', '.join(dests)}.")
    if green_only:
        res = [t for t in res if t["green"]]
    if max_price is not None:
        res = [t for t in res if t["price_eur"] <= max_price]
    key = {"price": "price_eur", "duration": "duration_h", "co2": "co2_kg"}.get(sort_by)
    if key is None:
        raise ToolError("sort_by doit valoir 'price', 'duration' ou 'co2'.")
    return {"trajets": sorted(res, key=lambda t: t[key]), "remarque": "prix d'un aller simple"}


def estimate_budget(ctx: ToolContext, partner_id: str, months: int, green_travel: bool = False) -> dict:
    pid = _partner_id(partner_id)
    if not 2 <= months <= 12:
        raise ToolError("une mobilité d'études dure entre 2 et 12 mois.")
    p = PARTNERS[pid]
    student = ctx.store.student(ctx.student_id) if ctx.student_id else None
    grant = rules.GRANT_BY_GROUP[p["group"]] * months
    ami = rules.AMI_MONTHLY * min(months, rules.AMI_MAX_MONTHS) if student and student["boursier"] else 0
    green = rules.GREEN_TRAVEL_BONUS if green_travel else 0
    cost = cost_of_living(ctx, p["city"], months)["total_eur"]
    resources = grant + ami + green
    return {"partenaire": pid, "ville": p["city"], "mois": months, "groupe": p["group"],
            "bourse_erasmus_eur": grant, "aide_mobilite_internationale_eur": ami, "complement_voyage_vert_eur": green,
            "total_aides_eur": resources, "cout_de_la_vie_eur": cost, "reste_a_financer_eur": cost - resources,
            "hypotheses": "AMI seulement si étudiant boursier connecté ; transport aller-retour non compris"}


# --- écritures réversibles ------------------------------------------------------------------

def set_choices(ctx: ToolContext, choices: list[str]) -> dict:
    s = ctx.require_student()
    if s["status"] != "brouillon":
        raise ToolError("dossier déjà envoyé : les vœux ne sont plus modifiables (contacter ri@esin.example).")
    ids = [_partner_id(c) for c in choices]
    if len(set(ids)) != len(ids):
        raise ToolError("un même partenaire apparaît deux fois dans les vœux.")
    if not 1 <= len(ids) <= rules.MAX_CHOICES:
        raise ToolError(f"il faut entre 1 et {rules.MAX_CHOICES} vœux.")
    on = rules.today(ctx.settings)
    for pid in ids:
        problems = rules.eligibility(s, PARTNERS[pid], on)
        if problems:
            raise ToolError(f"vœu refusé pour {pid} : {'; '.join(problems)}. Les vœux n'ont pas été modifiés.")
    before = list(s["choices"])
    s["choices"] = ids
    ctx.store.save_student(ctx.student_id, s)
    return {"ok": True, "voeux_avant": before, "voeux_apres": ids}


def add_document(ctx: ToolContext, document: str) -> dict:
    s = ctx.require_student()
    if document not in rules.REQUIRED_DOCUMENTS:
        raise ToolError(f"type de pièce inconnu : {document}. Types : {', '.join(rules.REQUIRED_DOCUMENTS)}.")
    if s["status"] != "brouillon":
        raise ToolError("dossier déjà envoyé : pièces non modifiables.")
    if document not in s["documents"]:
        s["documents"].append(document)
        ctx.store.save_student(ctx.student_id, s)
    return {"ok": True, "pieces": s["documents"]}


# --- écriture irréversible ------------------------------------------------------------------

def submit_application(ctx: ToolContext, message: str = "") -> dict:
    s = ctx.require_student()
    problems = rules.submission_problems(s, PARTNERS, rules.today(ctx.settings))
    if problems:
        raise ToolError("envoi refusé par les règles de l'école : " + " ; ".join(problems))
    key = hashlib.sha1(f"{ctx.student_id}|{','.join(s['choices'])}".encode()).hexdigest()[:12]
    if any(m.get("idempotency_key") == key for m in ctx.store.outbox()):
        return {"ok": True, "deja_envoye": True, "idempotency_key": key}
    ctx.store.send({"to": "ri@esin.example", "student": ctx.student_id, "choices": s["choices"],
                    "documents": s["documents"], "message": message[:1000], "idempotency_key": key,
                    "sent_at": datetime.now().isoformat(timespec="seconds")})
    s["status"] = "envoyé"
    ctx.store.save_student(ctx.student_id, s)
    return {"ok": True, "statut": "envoyé", "destinataire": "ri@esin.example", "idempotency_key": key}


_PID = {"type": "string", "description": f"identifiant du partenaire ({', '.join(PARTNERS)}) ou nom de la ville"}

TOOLS: dict[str, Tool] = {t.name: t for t in [
    Tool("search_docs", "Cherche dans les documents officiels (règles Erasmus+, procédure ESIN, fiches des universités partenaires). "
         "Renvoie des passages avec leur référence 'ref' à citer entre crochets.",
         {"type": "object", "properties": {"query": {"type": "string", "description": "question précise, en français"}},
          "required": ["query"], "additionalProperties": False}, READ, search_docs),
    Tool("list_partners", "Liste les universités partenaires (ville, groupe de bourse, places, langue, moyenne) et, si un étudiant est connecté, son éligibilité.",
         {"type": "object", "properties": {"only_eligible": {"type": "boolean"}}, "additionalProperties": False}, READ, list_partners),
    Tool("get_my_application", "Lit le dossier de candidature de l'étudiant connecté : vœux, pièces, statut, problèmes bloquant l'envoi.",
         {"type": "object", "properties": {}, "additionalProperties": False}, READ, get_my_application),
    Tool("convert_currency", "Convertit un montant entre devises (taux figés, EUR, SEK, PLN, GBP, USD, CHF, DKK, CZK, HUF, NOK).",
         {"type": "object", "properties": {"amount": {"type": "number"}, "from_currency": {"type": "string"}, "to_currency": {"type": "string"}},
          "required": ["amount", "from_currency", "to_currency"], "additionalProperties": False}, READ, convert_currency),
    Tool("cost_of_living", "Coût de la vie étudiant estimé (loyer, alimentation, transport, autres) dans une ville partenaire, en euros.",
         {"type": "object", "properties": {"city": {"type": "string"}, "months": {"type": "integer", "minimum": 1, "maximum": 12}},
          "required": ["city"], "additionalProperties": False}, READ, cost_of_living),
    Tool("search_trips", "Recherche des trajets aller simple depuis Paris vers une ville partenaire (prix, durée, CO2, éligibilité voyage vert).",
         {"type": "object", "properties": {"destination": {"type": "string"}, "origin": {"type": "string"},
                                           "green_only": {"type": "boolean"}, "max_price": {"type": "number"},
                                           "sort_by": {"type": "string", "enum": ["price", "duration", "co2"]}},
          "required": ["destination"], "additionalProperties": False}, READ, search_trips),
    Tool("estimate_budget", "Calcule le budget d'une mobilité : bourse Erasmus+ selon le groupe du pays, AMI si l'étudiant connecté est boursier, complément voyage vert, coût de la vie et reste à financer.",
         {"type": "object", "properties": {"partner_id": _PID, "months": {"type": "integer", "minimum": 2, "maximum": 12},
                                           "green_travel": {"type": "boolean"}},
          "required": ["partner_id", "months"], "additionalProperties": False}, READ, estimate_budget),
    Tool("set_choices", "Remplace la liste ordonnée des vœux (1 à 3 partenaires) du dossier brouillon de l'étudiant connecté. Vérifie l'éligibilité.",
         {"type": "object", "properties": {"choices": {"type": "array", "items": _PID, "minItems": 1, "maxItems": 3}},
          "required": ["choices"], "additionalProperties": False}, WRITE, set_choices),
    Tool("add_document", "Marque une pièce comme déposée dans le dossier brouillon de l'étudiant connecté.",
         {"type": "object", "properties": {"document": {"type": "string", "enum": rules.REQUIRED_DOCUMENTS}},
          "required": ["document"], "additionalProperties": False}, WRITE, add_document),
    Tool("submit_application", "ENVOIE DÉFINITIVEMENT le dossier au service des relations internationales. Irréversible : "
         "l'application demandera la confirmation de l'utilisateur.",
         {"type": "object", "properties": {"message": {"type": "string", "description": "courte note pour le service RI"}},
          "additionalProperties": False}, IRREVERSIBLE, submit_application),
]}


def validate_args(tool: Tool, args: Any) -> dict:
    """Validation minimale du schéma JSON (écrite à la main) : objet, champs requis, types, enum."""
    if not isinstance(args, dict):
        raise ToolError("les arguments doivent être un objet JSON.")
    props = tool.parameters.get("properties", {})
    for req in tool.parameters.get("required", []):
        if req not in args:
            raise ToolError(f"argument manquant : {req}.")
    types = {"string": str, "number": (int, float), "integer": int, "boolean": bool, "array": list}
    for k, v in args.items():
        if k not in props:
            raise ToolError(f"argument inconnu : {k}. Arguments acceptés : {', '.join(props) or 'aucun'}.")
        spec = props[k]
        expected = types.get(spec.get("type"))
        if expected and (not isinstance(v, expected) or (spec.get("type") in ("number", "integer") and isinstance(v, bool))):
            raise ToolError(f"{k} doit être de type {spec['type']}.")
        if "enum" in spec and v not in spec["enum"]:
            raise ToolError(f"{k} doit valoir l'une de ces valeurs : {', '.join(spec['enum'])}.")
    return args
