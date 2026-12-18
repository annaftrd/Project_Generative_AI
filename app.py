"""Interface Streamlit : choix du niveau 0 à 3, réponse, sources, coûts, trace et confirmation des actions.

    streamlit run app.py            (ajoutez -- --fake pour une démo hors ligne sans clé)
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from erasmus import rules  # noqa: E402
from erasmus.system import LEVELS, Assistant  # noqa: E402
from erasmus.tools import IRREVERSIBLE, TOOLS  # noqa: E402
from erasmus.ui_theme import CSS, EMBLEM, RAIL_CSS, hero_html, rail_photos, right_rail_html, sidebar_logo_html  # noqa: E402

def short_level(level: int) -> str:
    """Nom du niveau sans le détail entre parenthèses (gardé dans les résultats d'évaluation)."""
    return LEVELS[level].split(" (")[0]


PARTNERS = json.loads((Path(__file__).resolve().parent / "data" / "tools" / "partners.json").read_text(encoding="utf-8"))

FAKE = "--fake" in sys.argv or os.getenv("ERASMUS_FAKE") == "1"
st.set_page_config(page_title="Assistant Erasmus+ ESIN", page_icon=str(EMBLEM) if EMBLEM.exists() else "🎓", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def cached_rail_photos() -> list:
    return rail_photos()


@st.cache_resource(show_spinner="Indexation du corpus…")
def get_assistant() -> Assistant:
    return Assistant(fake=FAKE)


a = get_assistant()
ss = st.session_state
ss.setdefault("chat", [])          # [{"role", "content", "result"}]
ss.setdefault("pending", None)     # Result en attente de confirmation
ss.setdefault("totals", {"tokens": 0, "calls": 0, "latency": 0.0, "requests": 0})

# --- barre latérale ------------------------------------------------------------------------------
with st.sidebar:
    st.markdown(sidebar_logo_html(), unsafe_allow_html=True)
    st.header("Réglages")
    level = st.radio("Niveau", list(LEVELS), format_func=lambda l: f"{l} · {short_level(l)}", index=2)
    students = {k: v for k, v in a.store.students().items() if not k.startswith("_")}
    student = st.selectbox("Étudiant connecté (fictif)", [None, *students],
                           format_func=lambda s: "aucun" if s is None else f"{s} · {students[s]['name']}")
    st.caption(f"Modèle : {a.llm.model} · embeddings : {a.index.embedder.name} · date métier : {rules.today(a.s)}")
    if student:
        st.subheader("Dossier")
        st.json(a.store.student(student), expanded=False)
        st.write(f"Envois au service RI : {len(a.store.outbox())}")
    c1, c2 = st.columns(2)
    if c1.button("Effacer", help="Effacer la conversation"):
        ss.chat, ss.pending = [], None
        st.rerun()
    if c2.button("Réinitialiser", help="Remettre les dossiers étudiants dans leur état initial"):
        a.store.reset()
        ss.pending = None
        st.rerun()
    t = ss.totals
    st.subheader("Coût de la session")
    st.write(f"{t['requests']} requêtes · {t['calls']} appels LLM · {t['tokens']} tokens · {t['latency']:.1f} s")
    with st.expander("Outils de l'agent"):
        for tool in TOOLS.values():
            st.markdown(f"- `{tool.name}` · *{tool.effect}*")

st.markdown(RAIL_CSS + right_rail_html(PARTNERS, cached_rail_photos()), unsafe_allow_html=True)
st.markdown(hero_html(f"Niveau {level} · {short_level(level)}"), unsafe_allow_html=True)
st.caption("Corpus et dossiers fictifs créés pour le projet. Les niveaux 2 et 3 agissent sur le dossier de l'étudiant connecté.")


def history_for_model() -> list[dict]:
    return [{"role": m["role"], "content": m["content"]} for m in ss.chat[-6:] if m["content"]]


def present(answer: str, sources: list[dict]) -> str:
    """Affichage seulement : remplace les références brutes ([S1], [doc#section-0]) par des pastilles numérotées.
    Le texte transmis au modèle et à l'évaluation reste inchangé."""
    num = {s["ref"]: n for n, s in enumerate(sources, start=1)}

    def badge(m: re.Match) -> str:  # gère aussi [ref1, ref2] ; laisse intacts les crochets sans référence connue
        refs = [r.strip() for r in m.group(1).split(",")]
        if not all(r in num for r in refs):
            return m.group(0)
        return "".join(f" :blue-background[**{num[r]}**]" for r in refs)

    return re.sub(r"\[([^\[\]]+)\]", badge, answer)


def show_result(res) -> None:
    if res.sources:
        st.caption("Sources : " + " · ".join(f"**{n}** {s['title']} › {s['section']}"
                                             for n, s in enumerate(res.sources, start=1)))
    cols = st.columns(4)
    cols[0].metric("Niveau", res.level)
    cols[1].metric("Tokens", res.total_tokens)
    cols[2].metric("Appels LLM", res.llm_calls)
    cols[3].metric("Durée", f"{res.latency_s:.1f} s")
    if res.sources:
        with st.expander(f"Sources citées ({len(res.sources)})"):
            for n, s in enumerate(res.sources, start=1):
                st.markdown(f":blue-background[**{n}**] **{s['title']} › {s['section']}**")
                st.caption(s["text"])
    with st.expander("Trace de l'exécution"):
        for step in res.steps:
            kind = step.get("type")
            if kind == "llm":
                calls = ", ".join(f"{c['name']}({c['arguments']})" for c in step["tool_calls"]) or "réponse finale"
                st.markdown(f"**LLM étape {step['step']}** · {step['prompt_tokens']}+{step['completion_tokens']} tokens · "
                            f"{step['latency_s']} s → {calls}")
            elif kind in ("tool", "confirmation"):
                st.markdown(f"**Outil `{step['tool']}`** ({step.get('effect', '')}) "
                            + (f"· confirmation : {'acceptée' if step.get('approved') else 'refusée'}" if kind == "confirmation" else ""))
                st.code(json.dumps({"args": step.get("args", step.get("raw_arguments")), "result": step.get("result", step.get("status"))},
                                   ensure_ascii=False, indent=1)[:3000], language="json")
            else:
                st.json(step, expanded=False)


def record(res) -> None:
    t = ss.totals
    t["tokens"] += res.total_tokens; t["calls"] += res.llm_calls; t["latency"] += res.latency_s; t["requests"] += 1


AVATARS = {"user": "🧑‍🎓", "assistant": str(EMBLEM) if EMBLEM.exists() else "🇪🇺"}

for m in ss.chat:
    with st.chat_message(m["role"], avatar=AVATARS[m["role"]]):
        res = m.get("result")
        st.markdown(present(m["content"] or "", res.sources) if res is not None else m["content"])
        if res is not None:
            show_result(m["result"])

# --- confirmation d'une action irréversible ---------------------------------------------------------
if ss.pending is not None:
    p = ss.pending.pending
    st.warning(f"⚠️ L'assistant veut exécuter une action **irréversible** : `{p['name']}` "
               f"avec {json.dumps(p['args'], ensure_ascii=False)}. Le dossier sera envoyé au service RI et ne pourra plus être modifié.")
    c1, c2 = st.columns(2)
    decision = None
    if c1.button("✅ Confirmer l'envoi", type="primary"):
        decision = True
    if c2.button("❌ Annuler"):
        decision = False
    if decision is not None:
        # On retire la demande avant l'appel (lent) : un second clic pendant l'exécution ne la rejoue pas.
        pending, ss.pending = ss.pending, None
        try:
            with st.spinner("Exécution de l'action…"):
                res = a.confirm(pending.run_id, decision)
        except KeyError:  # demande déjà traitée (double clic) ou perdue (application relancée)
            ss.chat.append({"role": "assistant", "result": None, "content":
                            "Cette demande de confirmation a déjà été traitée ou a expiré. "
                            "Vérifiez le statut du dossier dans la barre latérale et reposez la question si besoin."})
            st.rerun()
        record(res)
        if res.status == "awaiting_confirmation":
            ss.pending = res
        ss.chat.append({"role": "assistant", "content": res.answer, "result": res})
        st.rerun()

question = st.chat_input("Posez votre question ou demandez une action…", disabled=ss.pending is not None)
if question:
    ss.chat.append({"role": "user", "content": question})
    with st.spinner("L'assistant réfléchit…"):
        res = a.ask(level, question, student_id=student, history=history_for_model()[:-1])
    if res.status == "awaiting_confirmation":
        ss.pending = res
        res_msg = res.answer
    else:
        record(res)
        res_msg = res.answer
    ss.chat.append({"role": "assistant", "content": res_msg, "result": res})
    st.rerun()
