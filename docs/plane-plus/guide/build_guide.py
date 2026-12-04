# SPDX-License-Identifier: AGPL-3.0-only
"""Construit le guide PDF de plane-plus à partir des fiches de lot et des captures.

    uv run --with markdown --with playwright python build_guide.py <dossier_captures> <guide.pdf>

<dossier_captures> : sortie de scenarios/run_all.py (lot-N/*.png + lot-N/captions.json).
Chaque chapitre reprend, dans la fiche docs/plane-plus/lot-N-*.md, les sections utiles à l'utilisateur
(fonctionnalités, droits, API, MCP, limites) et insère les captures du lot avec leur légende.
"""

import html
import json
import re
import shutil
import sys
from datetime import date
from pathlib import Path

import markdown
from PIL import Image
from playwright.sync_api import sync_playwright

DOCS = Path(__file__).resolve().parent.parent
PLANE_VERSION = "v1.5.1"
LOT_TITLES = {
    1: "Cycles",
    2: "Modèles et tâches récurrentes",
    3: "Temps passé",
    4: "Pilotage des projets",
    5: "Opérations sur les tâches",
    6: "Wiki",
    7: "Éditeur de pages",
    8: "Recherche et statistiques des pages",
    9: "Demandes entrantes et clients",
    10: "Portefeuille",
    11: "Événements",
    12: "Bases de données dans les pages",
}
# Sections reprises de chaque fiche, dans cet ordre (début du titre « ## … »).
SECTIONS = [
    ("Ce que fait", "Ce que vous pouvez faire"),
    ("Droits", "Qui peut faire quoi"),
    ("API", "Utiliser par l'API"),
    ("MCP", "Utiliser par le MCP"),
    ("Limites", "Limites connues"),
]
MD = ["tables", "fenced_code", "sane_lists"]
# Ordre imposé (le wiki avant editor et pagesearch, exports avant worklogs et pagesearch).
ACTIVATION_ORDER = [
    "plane_plus.core",
    "plane_plus.cycles",
    "plane_plus.wiki",
    "plane_plus.editor",
    "plane_plus.templates",
    "plane_plus.exports",
    "plane_plus.worklogs",
    "plane_plus.pilotage",
    "plane_plus.bulk",
    "plane_plus.pagesearch",
    "plane_plus.intake",
    "plane_plus.customers",
    "plane_plus.portfolio",
    "plane_plus.pagedb",
    "plane_plus.events",
    "plane_plus.automations",
    "plane_plus.github",
]
# Bilan des vérifications affiché dans la mise en route (mis à jour à chaque génération du guide).
CHECKS = [
    ("Suite complète de Plane avec les 17 applications plane-plus activées", "2 423 tests réussis, aucun échec"),
    ("Tests du serveur MCP plane-plus", "1 979 tests réussis"),
    ("Vérification des types du front et du serveur temps réel", "sans erreur"),
    ("Scénarios d'interface sur l'instance fusionnée (interface en français)", "12 lots sur 12, 90 captures"),
    ("Essai réel du MCP sur l'instance fusionnée", "15 appels sur 15 (outils plane-plus et officiels)"),
]

CSS = """
@page { size: A4; margin: 18mm 16mm 20mm 16mm; }
:root { --ink: #1f2933; --muted: #5b6875; --line: #d9dee4; --accent: #3f76ff; --soft: #f3f6fb; }
* { box-sizing: border-box; }
body { font-family: "Inter", "Segoe UI", "DejaVu Sans", sans-serif; color: var(--ink); font-size: 10.5pt; line-height: 1.5; }
h1, h2, h3, h4 { line-height: 1.25; color: var(--ink); }
h1 { font-size: 22pt; margin: 0 0 6mm; }
h2 { font-size: 14pt; margin: 8mm 0 3mm; padding-bottom: 1.5mm; border-bottom: 1px solid var(--line); }
h3 { font-size: 11.5pt; margin: 5mm 0 2mm; }
p, li { orphans: 3; widows: 3; }
a { color: var(--accent); text-decoration: none; }
code { font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace; font-size: 8.6pt; background: var(--soft); padding: 0.2mm 1mm; border-radius: 1mm; }
pre { background: var(--soft); border: 1px solid var(--line); border-radius: 2mm; padding: 3mm; font-size: 8.4pt; white-space: pre-wrap; word-break: break-word; page-break-inside: avoid; }
pre code { background: none; padding: 0; }
table { border-collapse: collapse; width: 100%; margin: 3mm 0; font-size: 9pt; page-break-inside: auto; }
th, td { border: 1px solid var(--line); padding: 1.6mm 2.2mm; text-align: left; vertical-align: top; }
th { background: var(--soft); font-weight: 600; }
tr { page-break-inside: avoid; }
.cover { height: 250mm; display: flex; flex-direction: column; justify-content: center; page-break-after: always; }
.cover .kicker { color: var(--accent); font-weight: 600; letter-spacing: .08em; text-transform: uppercase; font-size: 10pt; }
.cover h1 { font-size: 34pt; margin: 4mm 0; }
.cover .sub { font-size: 13pt; color: var(--muted); max-width: 140mm; }
.cover .meta { margin-top: 18mm; color: var(--muted); font-size: 10pt; }
.toc { page-break-after: always; }
.toc ol { padding-left: 6mm; font-size: 11pt; }
.toc li { margin: 1.5mm 0; }
.chapter { page-break-before: always; }
.chapter .lot { color: var(--accent); font-weight: 600; font-size: 10pt; text-transform: uppercase; letter-spacing: .08em; }
figure { margin: 4mm 0 6mm; page-break-inside: avoid; }
figure img { display: block; max-width: 100%; max-height: 150mm; width: auto; margin: 0 auto;
  border: 1px solid var(--line); border-radius: 2mm; }
figure img.crop { max-width: 110mm; }
figcaption { color: var(--muted); font-size: 9pt; margin-top: 1.5mm; }
figcaption b { color: var(--ink); }
.note { background: var(--soft); border-left: 3px solid var(--accent); padding: 3mm 4mm; margin: 4mm 0; }
"""


def sections(text: str) -> dict:
    """Sections « ## » d'une fiche markdown, titre -> contenu (sous-sections comprises)."""
    parts = re.split(r"^## +(.+)$", text, flags=re.M)
    return {parts[i].strip(): parts[i + 1] for i in range(1, len(parts), 2)}


def md(text: str) -> str:
    # Les sous-titres d'une section descendent d'un niveau dans le guide.
    text = re.sub(r"^### ", "#### ", text, flags=re.M)
    return markdown.markdown(text, extensions=MD)


def chapter(lot: int, fiche: Path, shots: Path, out_images: Path, figure_no: list) -> str:
    found = sections(fiche.read_text(encoding="utf-8"))
    intro = fiche.read_text(encoding="utf-8").split("\n## ", 1)[0]
    intro = re.sub(r"^# .*\n", "", intro).strip()
    body = [f'<section class="chapter" id="lot-{lot}">', f'<div class="lot">Lot {lot}</div>']
    body.append(f"<h1>{html.escape(LOT_TITLES.get(lot, fiche.stem))}</h1>")
    if intro:
        body.append(md(intro))

    captures = []
    captions_file = shots / f"lot-{lot}" / "captions.json"
    if captions_file.exists():
        captures = json.loads(captions_file.read_text(encoding="utf-8"))

    # Fiche découpée par fonctionnalité (« 6.10 Journal d'audit », « Le flux d'événements »…) au lieu
    # d'une section « Ce que fait… » : ces sections forment ensemble « Ce que vous pouvez faire ».
    if not any(k.startswith("Ce que fait") for k in found):
        features = [k for k in found if re.match(r"^(\d+\.\d+ |Le flux)", k)]
        if features:
            found["Ce que fait"] = "\n".join(f"### {k}\n{found[k]}" for k in features)

    for prefix, title in SECTIONS:
        key = next((k for k in found if k.startswith(prefix)), None)
        if key is None:
            continue
        body.append(f"<h2>{html.escape(title)}</h2>")
        body.append(md(found[key]))
        if prefix == "Ce que fait" and captures:
            body.append("<h2>Pas à pas en images</h2>")
            for capture in captures:
                source = shots / f"lot-{lot}" / capture["file"]
                if not source.exists():
                    continue
                shutil.copy(source, out_images / capture["file"])
                figure_no[0] += 1
                # Capture d'un seul élément (plus étroite qu'un écran) : affichée plus petite.
                with Image.open(source) as im:
                    crop = ' class="crop"' if im.width < 1200 else ""
                body.append(
                    f'<figure><img{crop} src="images/{html.escape(capture["file"])}" alt="">'
                    f"<figcaption><b>Figure {figure_no[0]}.</b> {html.escape(capture['caption'])}</figcaption></figure>"
                )
    body.append("</section>")
    return "\n".join(body)


def introduction(lots: list) -> str:
    rows = "".join(
        f'<tr><td>{n}</td><td><a href="#lot-{n}">{html.escape(LOT_TITLES.get(n, ""))}</a></td>'
        f"<td><code>{html.escape(app)}</code></td></tr>"
        for n, app in lots
    )
    apps = ",".join(ACTIVATION_ORDER)
    return f"""
<section class="chapter" id="intro">
<div class="lot">Avant de commencer</div>
<h1>Mise en route</h1>
<p>plane-plus est un fork de Plane open source ({PLANE_VERSION}) qui ajoute des fonctionnalités de la version
payante, sans modifier le cœur de Plane : chaque lot est une application à part, activée par une variable
d'environnement, et le code de Plane n'est touché qu'à quelques endroits listés dans <code>PATCHES.md</code>.
Chaque fonctionnalité s'utilise de trois façons : dans l'interface, par l'API et par le serveur MCP.</p>
<h2>Les lots</h2>
<table><tr><th>Lot</th><th>Thème</th><th>Application</th></tr>{rows}</table>
<h2>Activer les fonctionnalités</h2>
<p>Dans les variables d'environnement des conteneurs <code>api</code>, <code>worker</code> et <code>beat-worker</code> :</p>
<pre><code>PLANE_EXTRA_APPS={apps}</code></pre>
<p>L'ordre compte : il est celui ci-dessus. </p>
<p>Puis appliquer les migrations (<code>python manage.py migrate</code>, fait par le conteneur <code>migrator</code>).
Une valeur inconnue fait échouer le démarrage : une faute de frappe ne peut pas désactiver une fonctionnalité en silence.
Le front affiche toujours les écrans de plane-plus : activez toutes les applications listées ci-dessus.</p>
<h2>Vérifications faites</h2>
<table><tr><th>Vérification</th><th>Résultat</th></tr>{"".join(f"<tr><td>{html.escape(a)}</td><td>{html.escape(b)}</td></tr>" for a, b in CHECKS)}</table>
<h2>Utiliser l'API</h2>
<p>Les routes plane-plus acceptent la clé d'API de Plane (Profil &gt; Jetons d'accès personnels), dans l'en-tête
<code>X-API-Key</code>. Quand une fonctionnalité existe dans l'API de la version payante de Plane, plane-plus sert
le même chemin et le même format : le SDK <code>plane-sdk</code> fonctionne tel quel. Les autres routes sont sous
<code>/api/plus/&lt;application&gt;/</code>. Chaque chapitre donne ses routes.</p>
<h2>Utiliser le serveur MCP</h2>
<p>Le serveur MCP plane-plus est un fork du serveur MCP officiel de Plane : tous les outils officiels sont là, plus
quatre outils regroupés (<code>plus_cycle</code>, <code>plus_wiki</code>, <code>plus_work</code>, <code>plus_project</code>).
Configuration en local (stdio) :</p>
<pre><code>PLANE_API_KEY=&lt;clé d'API&gt;
PLANE_BASE_URL=https://plane.exemple.fr
PLANE_WORKSPACE_SLUG=&lt;espace&gt;
uv run python -m plane_mcp stdio</code></pre>
<p class="note">Les outils plane-plus demandent une clé d'API : la connexion OAuth n'est pas prise en charge par les routes plane-plus.</p>
</section>"""


def main(shots_dir: str, pdf_path: str) -> None:
    shots = Path(shots_dir)
    pdf = Path(pdf_path)
    work = pdf.parent / "guide-html"
    shutil.rmtree(work, ignore_errors=True)
    (work / "images").mkdir(parents=True)

    fiches = {}
    for fiche in DOCS.glob("lot-*-*.md"):
        fiches[int(fiche.name.split("-")[1])] = fiche
    sys.path.insert(0, str(DOCS / "scenarios"))
    from run_all import LOT_APPS  # noqa: E402

    lots = [(n, LOT_APPS.get(n, "")) for n in sorted(fiches)]
    figure_no = [0]
    chapters = [chapter(n, fiches[n], shots, work / "images", figure_no) for n in sorted(fiches)]
    toc = "".join(
        f'<li><a href="#lot-{n}">Lot {n} — {html.escape(LOT_TITLES.get(n, ""))}</a></li>' for n in sorted(fiches)
    )
    today = date.today().strftime("%d/%m/%Y")
    document = f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>plane-plus — guide</title>
<style>{CSS}</style></head><body>
<section class="cover">
  <div class="kicker">plane-plus</div>
  <h1>Guide des fonctionnalités</h1>
  <p class="sub">Les fonctionnalités ajoutées à Plane open source : où les trouver, comment s'en servir dans
  l'interface, par l'API et par le serveur MCP.</p>
  <p class="meta">Plane {PLANE_VERSION} · {len(fiches)} lots · {figure_no[0]} captures · {today}</p>
</section>
<section class="toc"><h1>Sommaire</h1><ol><li><a href="#intro">Mise en route</a></li>{toc}</ol></section>
{introduction(lots)}
{"".join(chapters)}
</body></html>"""
    (work / "guide.html").write_text(document, encoding="utf-8")

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto((work / "guide.html").resolve().as_uri())
        page.wait_for_load_state("networkidle")
        page.pdf(
            path=str(pdf),
            format="A4",
            print_background=True,
            display_header_footer=True,
            header_template="<span></span>",
            footer_template=(
                '<div style="width:100%;font-size:8pt;color:#5b6875;padding:0 16mm;display:flex;'
                'justify-content:space-between"><span>plane-plus — guide des fonctionnalités</span>'
                '<span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>'
            ),
            margin={"top": "16mm", "bottom": "18mm", "left": "16mm", "right": "16mm"},
        )
        browser.close()
    print(f"{pdf} : {len(fiches)} lots, {figure_no[0]} captures")


if __name__ == "__main__":
    main(*sys.argv[1:3])
