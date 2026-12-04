# SPDX-License-Identifier: AGPL-3.0-only
"""Petit générateur de PDF (texte seulement), sans dépendance : polices standard du PDF
(Helvetica, Helvetica-Bold, Helvetica-Oblique, Courier) en WinAnsi, qui couvre le français.

Pourquoi pas le PDF de Plane : son export PDF passe par le serveur temps réel avec le cookie de
la personne connectée, ce que le worker Celery de la file d'export n'a pas. Et ajouter une
bibliothèque PDF modifierait les dépendances de Plane (pyproject.toml, uv.lock).

Limites : pas d'images (remplacées par « [image : …] »), tableaux à plat (cellules séparées par |).
"""

import zlib
from datetime import UTC, datetime

from .convert import Block
from .text import fold

PAGE_W, PAGE_H = 595.28, 841.89  # A4 en points
MARGIN_X, MARGIN_TOP, MARGIN_BOTTOM = 56.0, 64.0, 64.0
BODY_SIZE, CODE_SIZE = 10.5, 9.0
LEADING = 1.45
HEADING_SIZES = {1: 16.0, 2: 14.0, 3: 12.5, 4: 11.5, 5: 11.0, 6: 11.0}
TITLE_SIZE = 20.0

# Largeurs Helvetica (millièmes de corps) des caractères 32 à 126 (métriques AFM d'Adobe).
_HELV = [
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556,
    1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556,
    333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556,
    556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584,
]  # fmt: skip
_SPECIAL = {"…": 1000, "—": 1000, "–": 556, "•": 350, "«": 556, "»": 556, "’": 222, "‘": 222, "“": 333, "”": 333}

FONTS = {"F1": "Helvetica", "F2": "Helvetica-Bold", "F3": "Courier", "F4": "Helvetica-Oblique"}


def char_width(ch: str, font: str) -> float:
    if font == "F3":
        return 600
    code = ord(ch)
    if 32 <= code <= 126:
        width = _HELV[code - 32]
    elif ch in _SPECIAL:
        width = _SPECIAL[ch]
    else:
        base = fold(ch)[:1]
        width = _HELV[ord(base) - 32] if base and 32 <= ord(base) <= 126 else 556
    return width * 1.08 if font == "F2" else width


def text_width(text: str, font: str, size: float) -> float:
    return sum(char_width(c, font) for c in text) * size / 1000


def _pdf_string(text: str) -> bytes:
    raw = text.encode("cp1252", errors="replace")
    return b"(" + raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"


def _info_string(text: str) -> bytes:
    return b"<FEFF" + text.encode("utf-16-be").hex().upper().encode() + b">"


class _Layout:
    """Place les lignes de texte sur des pages ; chaque page est une liste d'opérations."""

    def __init__(self):
        self.pages: list[list[tuple]] = [[]]
        self.y = PAGE_H - MARGIN_TOP

    def space(self, height: float):
        if self.y - height < MARGIN_BOTTOM:
            self.pages.append([])
            self.y = PAGE_H - MARGIN_TOP

    def line(self, segments: list[tuple[str, str]], size: float, x: float):
        """segments : [(texte, police)] posés sur une même ligne."""
        height = size * LEADING
        self.space(height)
        self.y -= height
        self.pages[-1].append(("text", x, self.y, size, segments))

    def rule(self):
        self.space(12)
        self.y -= 6
        self.pages[-1].append(("rule", MARGIN_X, self.y, PAGE_W - MARGIN_X))
        self.y -= 6

    def gap(self, height: float):
        self.y -= height


# Un mot qui commence par GLUE suit le précédent sans espace (« **2 h**. » : le point suit le gras).
GLUE = "\x00"


def _wrap(words: list[tuple[str, str]], size: float, width: float) -> list[list[tuple[str, str]]]:
    """Coupe une suite de mots [(mot, police)] en lignes ; un mot trop long est coupé."""
    lines, current, current_w = [], [], 0.0
    space = text_width(" ", "F1", size)
    for word, font in words:
        if word == "\n":
            lines.append(current)
            current, current_w = [], 0.0
            continue
        w = text_width(word, font, size)
        while w > width and word:
            # Mot plus long que la ligne : coupé au caractère.
            cut = len(word)
            while cut > 1 and text_width(word[:cut], font, size) > width:
                cut -= 1
            if current:
                lines.append(current)
            lines.append([(word[:cut], font)])
            current, current_w = [], 0.0
            word = word[cut:]
            w = text_width(word, font, size)
        if not word:
            continue
        glued = word.startswith(GLUE)
        if glued:
            w = text_width(word[1:], font, size)
        extra = w + (space if current and not glued else 0)
        if current and not glued and current_w + extra > width:
            lines.append(current)
            current, current_w = [(word, font)], w
        else:
            current.append((word, font))
            current_w += extra
    if current:
        lines.append(current)
    return lines


def _words(runs: list[tuple[str, bool]], italic=False) -> list[tuple[str, str]]:
    words: list[tuple[str, str]] = []
    ends_with_space = True
    for text, bold in runs:
        font = "F2" if bold else ("F4" if italic else "F1")
        for i, piece in enumerate(text.split("\n")):
            if i > 0:
                words.append(("\n", font))
                ends_with_space = True
            parts = piece.split()
            if parts and not ends_with_space and not piece[0].isspace() and words and words[-1][0] != "\n":
                parts[0] = GLUE + parts[0]
            words.extend((w, font) for w in parts)
            if piece:
                ends_with_space = piece[-1].isspace() or not parts
    return words


def _merge(line: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Regroupe les mots consécutifs de même police (avec leurs espaces)."""
    segments: list[tuple[str, str]] = []
    for word, font in line:
        if word.startswith(GLUE):
            word = word[1:]
            if segments and segments[-1][1] == font:
                segments[-1] = (segments[-1][0] + word, font)
            else:
                segments.append((word, font))
            continue
        if segments and segments[-1][1] == font:
            segments[-1] = (segments[-1][0] + " " + word, font)
        elif segments:
            segments[-1] = (segments[-1][0] + " ", segments[-1][1])
            segments.append((word, font))
        else:
            segments.append((word, font))
    return segments


def render_pdf(title: str, blocks: list[Block], meta: str = "") -> bytes:
    """PDF A4 d'une page : titre, ligne d'informations, puis les blocs du contenu."""
    layout = _Layout()
    width = PAGE_W - 2 * MARGIN_X
    for line in _wrap(_words([(title or "Sans titre", True)]), TITLE_SIZE, width):
        layout.line(_merge(line), TITLE_SIZE, MARGIN_X)
    if meta:
        for line in _wrap(_words([(meta, False)], italic=True), 9, width):
            layout.line(_merge(line), 9, MARGIN_X)
    layout.gap(10)

    for block in blocks:
        if block.kind == "heading":
            size = HEADING_SIZES.get(block.level, BODY_SIZE)
            layout.gap(size * 0.5)
            for line in _wrap(_words([(block.text, True)]), size, width):
                layout.line(_merge(line), size, MARGIN_X)
        elif block.kind in ("paragraph", "quote"):
            indent = 14 if block.kind == "quote" else 0
            for line in _wrap(_words(block.runs, italic=block.kind == "quote"), BODY_SIZE, width - indent):
                layout.line(_merge(line), BODY_SIZE, MARGIN_X + indent)
            layout.gap(BODY_SIZE * 0.45)
        elif block.kind == "bullet":
            indent = 12 + 14 * block.level
            for line in _wrap(_words([(block.text, False)]), BODY_SIZE, width - indent):
                layout.line(_merge(line), BODY_SIZE, MARGIN_X + indent)
            layout.gap(BODY_SIZE * 0.15)
        elif block.kind == "code":
            chars = max(int((width - 8) / (CODE_SIZE * 0.6)), 10)
            for raw in block.text.split("\n") or [""]:
                pieces = [raw[i : i + chars] for i in range(0, len(raw), chars)] or [""]
                for piece in pieces:
                    layout.line([(piece, "F3")], CODE_SIZE, MARGIN_X + 8)
            layout.gap(BODY_SIZE * 0.45)
        elif block.kind == "rule":
            layout.rule()

    return _write(layout.pages, title)


def _write(pages: list[list[tuple]], title: str) -> bytes:
    objects: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog_id = add(b"")  # rempli à la fin
    pages_id = add(b"")
    font_ids = {
        name: add(f"<< /Type /Font /Subtype /Type1 /BaseFont /{base} /Encoding /WinAnsiEncoding >>".encode())
        for name, base in FONTS.items()
    }
    resources = b"<< /Font << " + b" ".join(f"/{n} {i} 0 R".encode() for n, i in font_ids.items()) + b" >> >>"
    page_ids = []
    total = len(pages)
    for number, operations in enumerate(pages, start=1):
        stream = [b"BT"]
        for op in operations:
            if op[0] != "text":
                continue
            _, x, y, size, segments = op
            stream.append(f"1 0 0 1 {x:.2f} {y:.2f} Tm".encode())
            for text, font in segments:
                stream.append(f"/{font} {size:.2f} Tf".encode())
                stream.append(_pdf_string(text) + b" Tj")
        footer = f"{number} / {total}"
        fx = PAGE_W - MARGIN_X - text_width(footer, "F1", 8)
        stream.append(f"0.45 g 1 0 0 1 {fx:.2f} 32 Tm /F1 8 Tf".encode())
        stream.append(_pdf_string(footer) + b" Tj 0 g")
        stream.append(b"ET")
        for op in operations:
            if op[0] == "rule":
                _, x1, y, x2 = op
                stream.append(f"0.8 G 0.6 w {x1:.2f} {y:.2f} m {x2:.2f} {y:.2f} l S 0 G".encode())
        data = zlib.compress(b"\n".join(s for s in stream if s))
        content_id = add(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(data) + data + b"\nendstream")
        page_ids.append(
            add(
                f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] ".encode()
                + b"/Resources "
                + resources
                + f" /Contents {content_id} 0 R >>".encode()
            )
        )
    objects[pages_id - 1] = (
        f"<< /Type /Pages /Count {len(page_ids)} /Kids [".encode()
        + b" ".join(f"{i} 0 R".encode() for i in page_ids)
        + b"] >>"
    )
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode()
    now = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    info_id = add(
        b"<< /Title "
        + _info_string(title or "Sans titre")
        + b" /Producer "
        + _info_string("plane-plus")
        + f" /CreationDate (D:{now}Z) >>".encode()
    )

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for index, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{index} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R /Info {info_id} 0 R >>\n".encode()
    out += f"startxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)
