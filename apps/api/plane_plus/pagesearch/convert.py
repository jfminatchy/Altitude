# SPDX-License-Identifier: AGPL-3.0-only
"""Conversion du HTML de l'éditeur de Plane vers Markdown, HTML autonome et blocs de texte (PDF).

L'éditeur (Tiptap) produit du HTML simple : paragraphes, titres, listes (dont listes de tâches
`ul[data-type=taskList]`), citations, blocs de code, tableaux, images (`image-component`),
mentions (`mention-component`), encadrés (`div[data-block-type=callout-component]`).
"""

import html as html_lib
import re
from dataclasses import dataclass, field

import nh3
from bs4 import BeautifulSoup, NavigableString, Tag

# --- Markdown -----------------------------------------------------------------------------------


def _escape_md(text: str) -> str:
    return re.sub(r"([\\`*_\[\]#|<>])", r"\\\1", text)


def _inline(node, mentions=None) -> str:
    """Texte en ligne d'un nœud, avec gras, italique, code, liens."""
    if isinstance(node, NavigableString):
        return _escape_md(str(node))
    if not isinstance(node, Tag):
        return ""
    name = node.name
    inner = "".join(_inline(c, mentions) for c in node.children)
    if name in ("strong", "b"):
        return f"**{inner}**" if inner.strip() else inner
    if name in ("em", "i"):
        return f"*{inner}*" if inner.strip() else inner
    if name in ("s", "del", "strike"):
        return f"~~{inner}~~" if inner.strip() else inner
    if name == "code":
        text = node.get_text()
        tick = "``" if "`" in text else "`"
        return f"{tick}{text}{tick}"
    if name == "a":
        href = node.get("href") or ""
        return f"[{inner}]({href})" if href else inner
    if name == "br":
        return "  \n"
    if name == "mention-component":
        label = (mentions or {}).get(node.get("entity_identifier") or "", "")
        return f"@{label}" if label else "@mention"
    if name in ("img", "image-component"):
        return _image_md(node)
    return inner


def _image_md(node) -> str:
    src = node.get("src") or ""
    alt = node.get("alt") or "image"
    # Les images de Plane sont des pièces jointes privées : seul un lien absolu est gardé.
    return f"![{alt}]({src})" if src.startswith(("http://", "https://")) else f"*[image : {alt}]*"


def _list_md(node, mentions, depth=0) -> list[str]:
    lines = []
    ordered = node.name == "ol"
    task = node.get("data-type") == "taskList"
    start = int(node.get("start") or 1) if ordered else 1
    for index, item in enumerate(node.find_all("li", recursive=False)):
        prefix = f"{start + index}." if ordered else "-"
        if task or item.get("data-type") == "taskItem":
            prefix = "- [x]" if item.get("data-checked") == "true" else "- [ ]"
        text_parts, nested = [], []
        for child in item.children:
            if isinstance(child, Tag) and child.name in ("ul", "ol"):
                nested.extend(_list_md(child, mentions, depth + 1))
            elif isinstance(child, Tag) and child.name in ("p", "div", "label"):
                text_parts.append("".join(_inline(c, mentions) for c in child.children).strip())
            elif isinstance(child, Tag) and child.name == "input":
                continue
            else:
                text_parts.append(_inline(child, mentions).strip())
        lines.append("  " * depth + f"{prefix} {' '.join(p for p in text_parts if p)}".rstrip())
        lines.extend(nested)
    return lines


def _table_md(node, mentions) -> list[str]:
    rows = []
    for tr in node.find_all("tr"):
        cells = [
            " ".join(_inline(c, mentions) for c in cell.children).strip().replace("\n", " ")
            for cell in tr.find_all(["td", "th"], recursive=False)
        ]
        rows.append(cells)
    if not rows:
        return []
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
    lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return lines


def _blocks_md(parent, mentions) -> list[str]:
    out: list[str] = []
    for node in parent.children:
        if isinstance(node, NavigableString):
            text = str(node).strip()
            if text:
                out.append(_escape_md(text))
            continue
        if not isinstance(node, Tag):
            continue
        name = node.name
        if re.fullmatch(r"h[1-6]", name):
            # Le titre de la page est déjà en « # » : les titres du contenu descendent d'un niveau.
            level = min(int(name[1]) + 1, 6)
            out.append("#" * level + " " + "".join(_inline(c, mentions) for c in node.children).strip())
        elif name == "p":
            out.append("".join(_inline(c, mentions) for c in node.children).strip())
        elif name in ("ul", "ol"):
            out.append("\n".join(_list_md(node, mentions)))
        elif name == "blockquote":
            inner = "\n\n".join(b for b in _blocks_md(node, mentions) if b)
            out.append("\n".join("> " + line if line else ">" for line in inner.split("\n")))
        elif name == "pre":
            code = node.find("code")
            language = ""
            if code is not None:
                for cls in code.get("class") or []:
                    if cls.startswith("language-"):
                        language = cls.removeprefix("language-")
            text = (code or node).get_text()
            fence = "````" if "```" in text else "```"
            out.append(f"{fence}{language}\n{text.rstrip()}\n{fence}")
        elif name == "hr":
            out.append("---")
        elif name == "table":
            out.append("\n".join(_table_md(node, mentions)))
        elif name in ("img", "image-component"):
            out.append(_image_md(node))
        elif name == "div" and node.get("data-block-type") == "callout-component":
            inner = "\n\n".join(b for b in _blocks_md(node, mentions) if b)
            out.append("\n".join("> " + line if line else ">" for line in ("[!NOTE]\n" + inner).split("\n")))
        elif name in ("div", "section", "article", "body"):
            out.extend(_blocks_md(node, mentions))
        else:
            text = _inline(node, mentions).strip()
            if text:
                out.append(text)
    return out


def html_to_markdown(value: str | None, mentions: dict | None = None) -> str:
    """Markdown (CommonMark + tableaux et cases à cocher de GitHub) d'un contenu de page."""
    if not value:
        return ""
    soup = BeautifulSoup(value, "html.parser")
    blocks = [b for b in _blocks_md(soup, mentions) if b and b.strip()]
    return "\n\n".join(blocks).strip() + "\n"


# --- HTML autonome ------------------------------------------------------------------------------

STYLE = """
body{font-family:-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;max-width:46rem;
margin:2.5rem auto;padding:0 1.25rem;color:#1f2328;line-height:1.6}
h1{font-size:2rem;margin-bottom:.25rem}.meta{color:#6b7280;font-size:.875rem;margin-bottom:2rem}
pre{background:#f6f8fa;padding:.75rem 1rem;border-radius:6px;overflow:auto}
code{background:#f6f8fa;padding:.1rem .3rem;border-radius:4px}pre code{padding:0;background:none}
blockquote{border-left:3px solid #d0d7de;margin:0;padding-left:1rem;color:#57606a}
table{border-collapse:collapse}td,th{border:1px solid #d0d7de;padding:.35rem .6rem}
img{max-width:100%}nav ul{padding-left:1.25rem}a{color:#0969da}
ul[data-type=taskList]{list-style:none;padding-left:0}
""".strip()

ALLOWED_TAGS = nh3.ALLOWED_TAGS | {"input", "label", "mention-component", "image-component"}
ALLOWED_ATTRIBUTES = {
    **{tag: set(attrs) for tag, attrs in nh3.ALLOWED_ATTRIBUTES.items()},
    "*": {"class", "data-type", "data-checked", "data-block-type"},
    "input": {"type", "checked", "disabled"},
    "img": {"src", "alt", "width", "height"},
    "image-component": {"src", "alt", "width", "height"},
    "mention-component": {"entity_identifier", "entity_name"},
}


def _replace_custom(value: str, mentions: dict | None) -> str:
    soup = BeautifulSoup(value or "", "html.parser")
    for node in soup.find_all("mention-component"):
        label = (mentions or {}).get(node.get("entity_identifier") or "", "mention")
        span = soup.new_tag("span", attrs={"class": "mention"})
        span.string = f"@{label}"
        node.replace_with(span)
    for node in soup.find_all("image-component"):
        src = node.get("src") or ""
        alt = node.get("alt") or "image"
        if src.startswith(("http://", "https://")):
            img = soup.new_tag("img", attrs={"src": src, "alt": alt})
            node.replace_with(img)
        else:
            em = soup.new_tag("em")
            em.string = f"[image : {alt}]"
            node.replace_with(em)
    return str(soup)


def html_document(title: str, body_html: str, meta: str = "", mentions: dict | None = None, nav: str = "") -> str:
    """Page HTML autonome (styles intégrés), contenu nettoyé par nh3 comme le fait Plane."""
    body = nh3.clean(
        _replace_custom(body_html, mentions),
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        link_rel="noopener noreferrer",
    )
    return (
        '<!doctype html>\n<html lang="fr">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{html_lib.escape(title)}</title>\n<style>{STYLE}</style>\n</head>\n<body>\n"
        f"{nav}<h1>{html_lib.escape(title)}</h1>\n"
        + (f'<p class="meta">{html_lib.escape(meta)}</p>\n' if meta else "")
        + f"{body}\n</body>\n</html>\n"
    )


# --- Blocs de texte pour le PDF -----------------------------------------------------------------


@dataclass
class Block:
    """Un bloc du PDF : kind = title | heading | paragraph | bullet | code | rule | quote."""

    kind: str
    text: str = ""
    level: int = 0
    runs: list = field(default_factory=list)  # [(texte, gras)] pour les paragraphes


def _runs(node, bold=False) -> list:
    if isinstance(node, NavigableString):
        return [(str(node), bold)]
    if not isinstance(node, Tag):
        return []
    if node.name == "br":
        return [("\n", bold)]
    if node.name in ("img", "image-component"):
        return [(f"[image : {node.get('alt') or 'image'}]", bold)]
    if node.name == "mention-component":
        return [("@mention", bold)]
    strong = bold or node.name in ("strong", "b", "h1", "h2", "h3", "h4", "h5", "h6")
    out = []
    for child in node.children:
        out.extend(_runs(child, strong))
    return out


def _text(node) -> str:
    return re.sub(r"\s+", " ", "".join(t for t, _ in _runs(node))).strip()


def html_to_blocks(value: str | None, mentions: dict | None = None) -> list[Block]:
    soup = BeautifulSoup(value or "", "html.parser")
    for node in soup.find_all("mention-component"):
        node.replace_with(f"@{(mentions or {}).get(node.get('entity_identifier') or '', 'mention')}")
    blocks: list[Block] = []

    def walk_list(node, depth):
        ordered = node.name == "ol"
        task = node.get("data-type") == "taskList"
        for index, item in enumerate(node.find_all("li", recursive=False)):
            marker = f"{index + 1}." if ordered else "•"
            if task:
                marker = "[x]" if item.get("data-checked") == "true" else "[ ]"
            own = [c for c in item.children if not (isinstance(c, Tag) and c.name in ("ul", "ol"))]
            text = re.sub(r"\s+", " ", " ".join(_text(c) if isinstance(c, Tag) else str(c) for c in own))
            blocks.append(Block("bullet", f"{marker} {text.strip()}", level=depth))
            for sub in item.find_all(["ul", "ol"], recursive=False):
                walk_list(sub, depth + 1)

    def walk(parent, depth=0, quote=False):
        for node in parent.children:
            if isinstance(node, NavigableString):
                if str(node).strip():
                    blocks.append(Block("paragraph", runs=[(str(node).strip(), False)]))
                continue
            if not isinstance(node, Tag):
                continue
            name = node.name
            if re.fullmatch(r"h[1-6]", name):
                blocks.append(Block("heading", _text(node), level=int(name[1])))
            elif name == "p":
                runs = _runs(node)
                if any(t.strip() for t, _ in runs):
                    blocks.append(Block("quote" if quote else "paragraph", runs=runs))
            elif name in ("ul", "ol"):
                walk_list(node, depth)
            elif name == "pre":
                blocks.append(Block("code", node.get_text().rstrip("\n")))
            elif name == "hr":
                blocks.append(Block("rule"))
            elif name == "blockquote" or (name == "div" and node.get("data-block-type") == "callout-component"):
                walk(node, depth, True)
            elif name == "table":
                for tr in node.find_all("tr"):
                    cells = [_text(c) for c in tr.find_all(["td", "th"], recursive=False)]
                    blocks.append(Block("paragraph", runs=[(" | ".join(cells), tr.find("th") is not None)]))
            elif name in ("img", "image-component"):
                blocks.append(Block("paragraph", runs=[(f"[image : {node.get('alt') or 'image'}]", False)]))
            elif name in ("div", "section", "article", "body", "label"):
                walk(node, depth, quote)
            else:
                text = _text(node)
                if text:
                    blocks.append(Block("paragraph", runs=_runs(node)))

    walk(soup)
    return blocks
