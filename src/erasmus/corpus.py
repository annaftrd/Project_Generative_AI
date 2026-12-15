"""Chargement du corpus Markdown et découpage en chunks par section.

Choix du découpage : les documents sont structurés en sections (titres « ## »). On coupe d'abord
sur les sections, puis, si une section dépasse `max_chars`, sur les paragraphes avec un
chevauchement. Chaque chunk est préfixé par « titre du document › section » (en-tête contextuel) :
sans lui, un chunk « Langue : le niveau B2 est exigé » ne dit pas de quelle université il parle.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class Chunk:
    id: str           # ex. "partenaire_liffey_dublin#langue-0"
    doc_id: str       # nom du fichier sans extension
    title: str        # titre du document
    section: str      # titre de la section
    section_slug: str
    text: str         # texte indexé (avec en-tête contextuel)

    @property
    def section_key(self) -> str:
        return f"{self.doc_id}#{self.section_slug}"

    def to_dict(self) -> dict:
        return asdict(self)


def slugify(text: str) -> str:
    text = text.replace("œ", "oe").replace("Œ", "Oe").replace("æ", "ae")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return text or "intro"


def load_documents(corpus_dir: Path) -> list[dict]:
    docs = []
    for path in sorted(Path(corpus_dir).glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        m = re.search(r"^# (.+)$", raw, flags=re.M)
        docs.append({"doc_id": path.stem, "title": m.group(1).strip() if m else path.stem, "text": raw})
    return docs


def _split_sections(doc: dict) -> list[tuple[str, str]]:
    sections: list[tuple[str, str]] = []
    current_title, buf = "Présentation", []
    for line in doc["text"].splitlines():
        if line.startswith("# "):
            continue
        if line.startswith("## "):
            if "".join(buf).strip():
                sections.append((current_title, "\n".join(buf).strip()))
            current_title, buf = line[3:].strip(), []
        else:
            buf.append(line)
    if "".join(buf).strip():
        sections.append((current_title, "\n".join(buf).strip()))
    return sections


def _split_long(text: str, max_chars: int, overlap: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    paras = [p for p in re.split(r"\n\s*\n|\n(?=- |\d+\. )", text) if p.strip()]
    pieces, cur = [], ""
    for p in paras:
        if cur and len(cur) + len(p) + 1 > max_chars:
            pieces.append(cur.strip())
            cur = cur[-overlap:] + "\n" + p if overlap else p
        else:
            cur = f"{cur}\n{p}" if cur else p
    if cur.strip():
        pieces.append(cur.strip())
    # Un paragraphe isolé trop long est coupé brutalement (cas rare dans ce corpus).
    out = []
    for piece in pieces:
        while len(piece) > max_chars * 1.5:
            out.append(piece[:max_chars])
            piece = piece[max_chars - overlap:]
        out.append(piece)
    return out


def chunk_documents(docs: list[dict], max_chars: int = 900, overlap: int = 150,
                    by_section: bool = True) -> list[Chunk]:
    chunks: list[Chunk] = []
    for doc in docs:
        if by_section:
            sections = _split_sections(doc)
        else:  # découpage naïf par taille, pour l'ablation
            body = re.sub(r"^#+ .*$", "", doc["text"], flags=re.M)
            sections = [("Document", body.strip())]
        for title, body in sections:
            slug = slugify(title)
            for i, piece in enumerate(_split_long(body, max_chars, overlap)):
                header = f"{doc['title']} › {title}"
                chunks.append(Chunk(id=f"{doc['doc_id']}#{slug}-{i}", doc_id=doc["doc_id"], title=doc["title"],
                                    section=title, section_slug=slug, text=f"{header}\n{piece}"))
    return chunks
