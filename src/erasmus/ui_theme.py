"""Direction artistique de l'interface : couleurs du drapeau européen (bleu 003399, jaune FFCC00) et logo."""
from __future__ import annotations

import base64
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[2] / "assets"
LOGO = ASSETS / "logo.png"
EMBLEM = ASSETS / "emblem.png"

BLUE, BLUE_2, GOLD, INK = "#003399", "#1F5FD6", "#FFCC00", "#0B1F4B"


def _b64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode() if path.exists() else ""


CSS = f"""
<style>
/* contenu et saisie dans la même colonne, juste à droite de la barre latérale */
.block-container {{ padding: 3.2rem 3rem 1rem; max-width: 1320px; margin-left: 1rem; margin-right: auto; }}
h1, h2, h3 {{ color: {BLUE}; letter-spacing: -0.01em; }}

/* bandeau d'en-tête */
.eras-hero {{ position: relative; overflow: hidden; display: flex; align-items: center; gap: 1.4rem;
  padding: 1.2rem 9rem 1.2rem 1.6rem; border-radius: 18px; margin-bottom: 1rem;
  background: linear-gradient(120deg, {BLUE} 0%, {BLUE_2} 100%); color: #fff; }}
.eras-hero img {{ width: 84px; height: 84px; object-fit: contain; background: #fff; border-radius: 50%; padding: 8px; flex: none; }}
.eras-hero h1 {{ color: #fff; margin: 0; padding: 0; font-size: 1.9rem; font-weight: 800; text-transform: uppercase; }}
.eras-hero p {{ margin: .25rem 0 0; color: #DCE6FF; font-size: .95rem; }}
.eras-hero .stars {{ position: absolute; right: 1.4rem; top: 50%; transform: translateY(-50%);
  color: {GOLD}; font-size: 1.05rem; line-height: 1; opacity: .95; width: 92px; height: 92px; }}
.eras-hero .stars span {{ position: absolute; left: 50%; top: 50%; }}
.eras-pill {{ display: inline-block; margin-top: .55rem; padding: .18rem .7rem; border-radius: 999px;
  background: {GOLD}; color: {INK}; font-weight: 700; font-size: .8rem; }}

/* barre latérale */
section[data-testid="stSidebar"] {{ border-right: 3px solid {GOLD}; }}
section[data-testid="stSidebar"] h2, section[data-testid="stSidebar"] h3 {{ font-size: 1rem; text-transform: uppercase; letter-spacing: .04em; }}

/* boutons */
.stButton > button {{ border-radius: 999px; border: 1.5px solid {BLUE}; color: {BLUE}; font-weight: 600; }}
.stButton > button:hover {{ border-color: {GOLD}; background: #FFF6CC; color: {INK}; }}
.stButton > button[kind="primary"] {{ background: {BLUE}; color: #fff; }}
.stButton > button[kind="primary"]:hover {{ background: {BLUE_2}; color: #fff; }}

/* métriques sous chaque réponse */
[data-testid="stMetric"] {{ background: #F2F5FC; border-radius: 12px; padding: .5rem .8rem; border-top: 3px solid {GOLD}; }}
[data-testid="stMetricValue"] {{ color: {BLUE}; font-size: 1.35rem; }}

/* messages et saisie */
[data-testid="stBottomBlockContainer"] {{ max-width: 1320px; margin-left: 1rem; margin-right: auto; padding-left: 3rem; padding-right: 3rem; }}
[data-testid="stChatMessage"] {{ border-radius: 14px; }}
[data-testid="stChatInput"] textarea {{ border-radius: 12px; }}
[data-testid="stChatInput"] > div {{ border: 1.5px solid {BLUE}; border-radius: 14px; }}
[data-testid="stExpander"] details {{ border-radius: 12px; border-color: #D6E0F5; }}
[data-testid="stAlert"] {{ border-left: 6px solid {GOLD}; border-radius: 12px; }}
</style>
"""


def stars_html() -> str:
    """Cercle de 12 étoiles, comme sur le drapeau européen."""
    spans = "".join(
        f'<span style="transform: translate(-50%,-50%) rotate({i * 30}deg) translateY(-38px) rotate({-i * 30}deg)">★</span>'
        for i in range(12))
    return f'<div class="stars">{spans}</div>'


def hero_html(level_label: str) -> str:
    img = _b64(EMBLEM)
    tag = f'<img src="data:image/png;base64,{img}" alt="Logo Assistant Erasmus">' if img else ""
    return (f'<div class="eras-hero">{tag}<div><h1>Assistant Erasmus</h1>'
            f"<p>Préparer sa mobilité Erasmus+ à l'ESIN : règles, bourses, universités partenaires et dossier de candidature.</p>"
            f'<span class="eras-pill">{level_label}</span></div>{stars_html()}</div>')


def sidebar_logo_html() -> str:
    img = _b64(LOGO)
    return (f'<div style="text-align:center;margin:-1.5rem 0 .5rem"><img src="data:image/png;base64,{img}" '
            f'alt="Assistant Erasmus" style="width:100%;max-width:240px;height:auto"></div>') if img else ""
