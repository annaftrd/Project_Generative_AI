"""Direction artistique de l'interface : couleurs du drapeau européen (bleu 003399, jaune FFCC00) et logo."""
from __future__ import annotations

import base64
import re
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
.block-container {{ padding: 3.2rem 3rem 1rem; max-width: none; box-sizing: border-box;
  width: calc(100% - var(--eras-rail, 0px)); margin-left: 0; margin-right: auto; }}
@media (min-width: 1501px) {{ :root {{ --eras-rail: 480px; }} }}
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
[data-testid="stBottomBlockContainer"] {{ max-width: none; box-sizing: border-box; width: calc(100% - var(--eras-rail, 0px));
  margin-left: 0; margin-right: auto; padding-left: 3rem; padding-right: 3rem; }}
[data-testid="stChatMessage"] {{ border-radius: 14px; }}
[data-testid="stChatInput"] textarea {{ border-radius: 12px; }}
[data-testid="stChatInput"] > div {{ border: 1.5px solid {BLUE}; border-radius: 14px; }}
[data-testid="stExpander"] details {{ border-radius: 12px; border-color: #D6E0F5; }}
[data-testid="stAlert"] {{ border-left: 6px solid {GOLD}; border-radius: 12px; }}

/* petits textes un peu plus grands */
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {{ font-size: 0.95rem !important; }}
section[data-testid="stSidebar"] label p, section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {{ font-size: 1rem; }}
section[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p {{ font-size: 1rem; font-weight: 600; }}
[data-testid="stMetricLabel"] p {{ font-size: 0.95rem; }}
[data-testid="stExpander"] summary p {{ font-size: 1rem; }}
[data-testid="stChatInput"] textarea {{ font-size: 1rem; }}
.stButton > button p {{ font-size: 0.95rem; }}
.eras-hero p {{ font-size: 1.05rem !important; }}
.eras-pill {{ font-size: 0.9rem !important; }}
.eras-photo figcaption {{ font-size: 1.1rem !important; }}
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


# --- bande de droite : cartes postales des universités partenaires qui défilent -------------------
FLAGS = {  # bandes de couleurs du drapeau, de haut en bas ou de gauche à droite
    "Espagne": ("h", ["#AA151B", "#F1BF00", "#F1BF00", "#AA151B"]),
    "Allemagne": ("h", ["#000000", "#DD0000", "#FFCE00"]),
    "Suède": ("cross", ["#006AA7", "#FECC02"]),
    "Pologne": ("h", ["#FFFFFF", "#DC143C"]),
    "Portugal": ("v", ["#046A38", "#DA291C", "#DA291C"]),
    "Irlande": ("v", ["#169B62", "#FFFFFF", "#FF883E"]),
}
GRANT = {1: 350, 2: 300, 3: 250}  # euros par mois selon le groupe de pays (corpus : règles générales)


def _skyline(seed: str) -> str:
    """Silhouette de ville stylisée, toujours la même pour une ville donnée."""
    h = sum(ord(c) for c in seed)
    rects, x = [], 6
    while x < 196:
        w = 14 + (h * (x + 7)) % 16
        hh = 18 + (h * (x + 3)) % 38
        rects.append(f'<rect x="{x}" y="{96 - hh}" width="{w}" height="{hh}" rx="2" fill="#003399" opacity=".88"/>')
        if (h + x) % 3 == 0:
            rects.append(f'<path d="M{x} {96 - hh} l{w / 2} -10 l{w / 2} 10z" fill="#003399" opacity=".88"/>')
        x += w + 3
    return "".join(rects)


def _flag(country: str) -> str:
    kind, cols = FLAGS.get(country, ("h", [BLUE, GOLD]))
    n = len(cols)
    if kind == "cross":  # croix nordique
        parts = [f'<rect width="56" height="40" fill="{cols[0]}"/>', f'<rect x="16" width="8" height="40" fill="{cols[1]}"/>',
                 f'<rect y="16" width="56" height="8" fill="{cols[1]}"/>']
    elif kind == "h":
        parts = [f'<rect x="0" y="{i * 40 / n}" width="56" height="{40 / n + .5}" fill="{c}"/>' for i, c in enumerate(cols)]
    else:
        parts = [f'<rect x="{i * 56 / n}" y="0" width="{56 / n + .5}" height="40" fill="{c}"/>' for i, c in enumerate(cols)]
    return f'<g transform="translate(140 10)"><rect width="56" height="40" rx="4" fill="#fff"/>{"".join(parts)}' \
           f'<rect width="56" height="40" rx="4" fill="none" stroke="#0B1F4B" stroke-opacity=".25"/></g>'


def _postcard(p: dict) -> str:
    svg = (f'<svg viewBox="0 0 206 104" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{p["city"]}">'
           f'<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#DCE6FF"/>'
           f'<stop offset="1" stop-color="#FFF6CC"/></linearGradient></defs>'
           f'<rect width="206" height="104" rx="10" fill="url(#sky)"/>'
           f'<circle cx="34" cy="30" r="14" fill="{GOLD}" opacity=".9"/>'
           f'<path d="M60 40 l26 -9 l-9 12z" fill="{BLUE}" opacity=".7"/>'
           f'{_skyline(p["city"])}{_flag(p["country"])}</svg>')
    eur = GRANT.get(p.get("group"))
    grant = f"Groupe {p['group']} · {eur} €/mois" if eur else ""
    return (f'<div class="eras-card">{svg}<div class="eras-card-body"><b>{p["city"]}</b>'
            f'<span>{p["country"]}</span><small>{p["name"]}</small><em>{grant}</em></div></div>')


RAIL_DIR = ASSETS / "rail"
PHOTO_EXT = {".jpg", ".jpeg", ".png", ".webp"}


def _caption(path: Path) -> str:
    """01-Lisbonne--Portugal.jpg -> « Lisbonne · Portugal » ; lisbonne-tramway.jpg -> « Lisbonne tramway »."""
    stem = re.sub(r"^\d+[-_ ]*", "", path.stem)  # numéro d'ordre facultatif
    parts = [" ".join(p.replace("_", " ").replace("-", " ").split()) for p in stem.split("--")]
    parts = [p[:1].upper() + p[1:] for p in parts if p]
    return " · ".join(parts)


def rail_photos(folder: Path = RAIL_DIR, width: int = 720) -> list[tuple[str, str]]:
    """Photos du dossier assets/rail, réduites et encodées pour la page (base64, légende)."""
    if not folder.exists():
        return []
    from io import BytesIO

    from PIL import Image  # installé avec Streamlit

    out = []
    for path in sorted(p for p in folder.iterdir() if p.suffix.lower() in PHOTO_EXT):
        im = Image.open(path).convert("RGB")
        if im.width > width:
            im = im.resize((width, round(im.height * width / im.width)))
        buf = BytesIO()
        im.save(buf, "JPEG", quality=82)
        out.append((base64.b64encode(buf.getvalue()).decode(), _caption(path)))
    return out


def right_rail_html(partners: dict, photos: list[tuple[str, str]] | None = None) -> str:
    if photos:
        cards = "".join(f'<figure class="eras-photo" style="margin:0"><img src="data:image/jpeg;base64,{b}" alt="">'
                        f'<figcaption>{c}</figcaption></figure>' for b, c in photos)
    else:
        cards = "".join(_postcard(p) for k, p in partners.items() if not k.startswith("_"))
    return f'<div class="eras-rail" aria-hidden="true"><div class="eras-track">{cards}{cards}</div></div>'


RAIL_CSS = f"""
<style>
.eras-rail {{ position: fixed; top: 0; right: 0; height: 100vh; width: var(--eras-rail, 480px); overflow: hidden; z-index: 1000;
  background: #F2F5FC; border-left: 3px solid {GOLD};
  -webkit-mask-image: linear-gradient(to bottom, transparent 0, #000 40px, #000 calc(100% - 40px), transparent 100%);
          mask-image: linear-gradient(to bottom, transparent 0, #000 40px, #000 calc(100% - 40px), transparent 100%); }}
div[data-testid="stElementContainer"]:has(.eras-rail) {{ position: absolute; height: 0; margin: 0; }}
.eras-track {{ display: flex; flex-direction: column; gap: 16px; padding: 16px; animation: eras-scroll 60s linear infinite; }}
.eras-rail:hover .eras-track {{ animation-play-state: paused; }}
@keyframes eras-scroll {{ from {{ transform: translateY(0); }} to {{ transform: translateY(calc(-50% - 8px)); }} }}
.eras-photo {{ position: relative; border-radius: 16px; overflow: hidden; box-shadow: 0 2px 8px rgba(11,31,75,.18); flex: none; }}
.eras-photo img {{ display: block; width: 100%; height: 290px; object-fit: cover; }}
.eras-photo figcaption {{ position: absolute; left: 0; right: 0; bottom: 0; padding: 22px 14px 10px; color: #fff; font-weight: 700;
  font-size: .95rem; background: linear-gradient(to top, rgba(0,51,153,.85), transparent); }}
.eras-photo::after {{ content: ''; position: absolute; left: 0; right: 0; top: 0; height: 4px; background: {GOLD}; }}
.eras-card {{ background: #fff; border-radius: 14px; overflow: hidden; box-shadow: 0 1px 3px rgba(11,31,75,.12); border-top: 3px solid {GOLD}; }}
.eras-card svg {{ display: block; width: 100%; height: auto; }}
.eras-card-body {{ padding: 8px 12px 10px; display: flex; flex-direction: column; gap: 1px; color: {INK}; }}
.eras-card-body b {{ color: {BLUE}; font-size: 1.02rem; }}
.eras-card-body span {{ font-size: .8rem; opacity: .75; }}
.eras-card-body small {{ font-size: .75rem; margin-top: 3px; }}
.eras-card-body em {{ font-style: normal; font-size: .75rem; font-weight: 700; color: {BLUE}; margin-top: 4px; }}
@media (max-width: 1500px) {{ .eras-rail {{ display: none; }} }}
@media (prefers-reduced-motion: reduce) {{ .eras-track {{ animation: none; }} }}
</style>
"""
