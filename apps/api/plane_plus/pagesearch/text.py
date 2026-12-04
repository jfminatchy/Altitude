# SPDX-License-Identifier: AGPL-3.0-only
"""Texte des pages : extraction depuis le HTML de l'éditeur, repli des accents, extraits surlignés."""

import html
import re
import unicodedata

from bs4 import BeautifulSoup

# Au-delà, le texte est tronqué avant indexation (un tsvector de PostgreSQL est limité à 1 Mo).
MAX_INDEXED_CHARS = 200_000
MAX_TERMS = 10

BLOCK_TAGS = {
    "p",
    "div",
    "li",
    "tr",
    "br",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "pre",
    "blockquote",
    "table",
    "ul",
    "ol",
    "hr",
    "td",
    "th",
    "image-component",
}

# Marqueurs de surlignage renvoyés par ts_headline, remplacés après échappement du texte.
START, STOP = "\x02", "\x03"


def html_to_text(value: str | None) -> str:
    """Texte lisible d'un contenu HTML : un retour à la ligne entre les blocs (paragraphes,
    titres, éléments de liste, cellules), espaces normalisés. `strip_tags` de Django colle les
    paragraphes entre eux (« fin.Début »), ce qui fausserait l'index et les extraits."""
    if not value:
        return ""
    soup = BeautifulSoup(value, "html.parser")
    for tag in soup.find_all(["script", "style"]):
        tag.decompose()
    for tag in soup.find_all(BLOCK_TAGS):
        tag.insert_before("\n")
        tag.insert_after("\n")
    text = soup.get_text()
    lines = (re.sub(r"[ \t\r\f\v ]+", " ", line).strip() for line in text.split("\n"))
    return "\n".join(line for line in lines if line)[:MAX_INDEXED_CHARS]


def fold(value: str) -> str:
    """Minuscules sans accents (« Équipe » → « equipe ») : partie `simple` de l'index."""
    decomposed = unicodedata.normalize("NFKD", value or "")
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def terms(query: str) -> list[str]:
    """Mots de la recherche (lettres et chiffres seulement : rien ne peut casser la requête)."""
    seen = []
    for word in re.findall(r"[^\W_]+", query or ""):
        if word.lower() not in (w.lower() for w in seen):
            seen.append(word)
    return seen[:MAX_TERMS]


def _matches(word: str, folded_terms: list[str]) -> bool:
    folded = fold(word)
    return any(folded.startswith(term) for term in folded_terms)


def highlight_parts(text: str, query_terms: list[str]) -> list[dict]:
    """Découpe un texte en morceaux [{"text", "match"}] : les mots qui commencent par un terme
    cherché (sans tenir compte des accents) sont marqués. Sert au titre et à l'extrait de repli."""
    folded_terms = [fold(t) for t in query_terms if t]
    parts: list[dict] = []
    for chunk in re.split(r"([^\W_]+)", text or ""):
        if not chunk:
            continue
        match = bool(re.fullmatch(r"[^\W_]+", chunk)) and _matches(chunk, folded_terms)
        if parts and parts[-1]["match"] == match:
            parts[-1]["text"] += chunk
        else:
            parts.append({"text": chunk, "match": match})
    return parts


def fallback_snippet(content: str, query_terms: list[str], width: int = 220) -> str:
    """Extrait autour du premier mot trouvé (quand ts_headline n'a rien surligné, par exemple
    pour un mot trouvé sans ses accents), avec les marqueurs START / STOP."""
    content = (content or "").replace("\n", " · ")
    folded_terms = [fold(t) for t in query_terms if t]
    first = None
    for m in re.finditer(r"[^\W_]+", content):
        if _matches(m.group(0), folded_terms):
            first = m.start()
            break
    if first is None:
        return content[:width] + ("…" if len(content) > width else "")
    start = max(0, first - width // 3)
    end = min(len(content), start + width)
    piece = content[start:end]
    marked = "".join(
        f"{START}{p['text']}{STOP}" if p["match"] else p["text"] for p in highlight_parts(piece, query_terms)
    )
    return ("…" if start > 0 else "") + marked + ("…" if end < len(content) else "")


def headline_payload(raw: str) -> tuple[str, list[dict]]:
    """Extrait avec marqueurs → (HTML échappé avec <mark>, morceaux [{"text", "match"}])."""
    raw = (raw or "").replace("\n", " · ")
    parts: list[dict] = []
    for i, chunk in enumerate(re.split(f"[{START}{STOP}]", raw)):
        if chunk:
            parts.append({"text": chunk, "match": i % 2 == 1})
    markup = "".join(f"<mark>{html.escape(p['text'])}</mark>" if p["match"] else html.escape(p["text"]) for p in parts)
    return markup, parts
