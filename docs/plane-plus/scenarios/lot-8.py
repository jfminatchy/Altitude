# SPDX-License-Identifier: AGPL-3.0-only
"""Scénario de captures du lot 8 (recherche dans les pages, statistiques, exports de pages).

    python lot-8.py <dossier_sortie> <fichier_state.json> <ids.json>

- fichier_state.json : session Playwright connectée avec le compte de démonstration (administrateur) ;
- ids.json : ce que renvoie plane_plus.pagesearch.demo.run (clés page_*, search_query*, project_id…).
Variables : PLANE_PLUS_URL (défaut http://localhost:3000), PLANE_PLUS_WORKSPACE (défaut demo).

Effets : ouvrir les pages enregistre des consultations (c'est la fonctionnalité) ; la dernière
capture demande un export Markdown du wiki (une ligne dans la file d'export, produite par le worker).
"""

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("PLANE_PLUS_URL", "http://localhost:3000").rstrip("/")
WS = os.environ.get("PLANE_PLUS_WORKSPACE", "demo")
MORE_ACTIONS = "Plus d’actions"  # aria-label du menu « … » (fr/accessibility.json)


def main(out_dir: str, state_file: str, ids_file: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ids = json.loads(Path(ids_file).read_text())
    captions = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(storage_state=state_file, viewport={"width": 1440, "height": 900}, locale="fr-FR")
        page = context.new_page()

        def shot(name: str, caption: str, full_page: bool = False) -> None:
            page.wait_for_timeout(500)  # fin des animations
            page.screenshot(path=str(out / name), full_page=full_page)
            captions.append({"file": name, "caption": caption})

        def open_page_menu() -> None:
            page.get_by_role("button", name=MORE_ACTIONS).last.click()

        # 1. Recherche dans le contenu des pages, depuis le wiki
        page.goto(f"{BASE}/{WS}/wiki/search?q={ids['search_query']}")
        page.get_by_text("Procédure de sauvegarde des serveurs").first.wait_for()
        page.locator("mark").first.wait_for()
        shot(
            "lot8-01-recherche-wiki.png",
            "Wiki > « Rechercher dans les pages » : le mot est cherché dans le titre et le contenu des pages du wiki "
            "et des projets, les plus pertinentes d'abord, avec un extrait où il est surligné. "
            "Filtres : wiki ou projets, un projet précis, pages archivées.",
        )

        # 2. Sans accents ni majuscules, par début de mot
        page.goto(f"{BASE}/{WS}/wiki/search?q={ids['search_query_unaccented'].replace(' ', '+')}")
        page.get_by_text("Ancienne procédure de déploiement").first.wait_for()
        shot(
            "lot8-02-recherche-sans-accents.png",
            "La recherche ne tient compte ni des accents ni des majuscules : « procedure deploiement » trouve "
            "« Ancienne procédure de déploiement ». Un début de mot suffit (« sauvegar »).",
        )

        # 3. Ctrl+K : la recherche de Plane trouve aussi le contenu des pages et les pages du wiki
        page.goto(f"{BASE}/{WS}/wiki/")
        page.get_by_text("Wiki de l'espace").wait_for()
        page.keyboard.press("Control+k")
        page.keyboard.type(ids["search_query"], delay=40)
        page.get_by_role("option", name="Procédure de sauvegarde des serveurs").first.wait_for(timeout=15000)
        shot(
            "lot8-03-ctrl-k.png",
            "Ctrl+K (recherche de Plane) : la section « Pages » trouve désormais les pages du wiki et le contenu "
            "des pages, avec l'extrait trouvé sous le titre.",
        )
        page.keyboard.press("Escape")

        # 4. Statistiques d'une page (menu « … »)
        page.goto(f"{BASE}/{WS}/wiki/{ids['page_backup']}")
        page.locator(".ProseMirror").first.wait_for()
        open_page_menu()
        page.get_by_text("Statistiques", exact=True).click()
        page.get_by_text("Lecteurs par jour").wait_for()
        page.get_by_text("Contributeurs").wait_for()
        shot(
            "lot8-04-statistiques-page.png",
            "Menu « … » d'une page > Statistiques : consultations et lecteurs distincts sur 7, 30 ou 90 jours, "
            "lecteurs par jour, dernières consultations, contributeurs et nombre de modifications.",
        )
        page.keyboard.press("Escape")

        # 5. Exporter une page et ses sous-pages
        open_page_menu()
        page.get_by_text("Exporter…").click()
        page.get_by_text("Inclure les sous-pages").wait_for()
        shot(
            "lot8-05-export-page.png",
            "Menu « … » > Exporter… : la page (et ses sous-pages, rangées en dossiers) en Markdown, HTML ou PDF, "
            "dans une archive zip préparée en arrière-plan puis téléchargeable 7 jours.",
        )
        page.keyboard.press("Escape")

        # 6. Statistiques de l'espace : pages les plus lues et pages orphelines
        page.goto(f"{BASE}/{WS}/wiki/insights")
        page.get_by_text("Pages les plus lues").wait_for()
        page.get_by_text("Accueil de l'équipe").first.wait_for()
        page.get_by_text("Ancienne procédure de déploiement").first.wait_for()
        shot(
            "lot8-06-statistiques-espace.png",
            "Wiki > Statistiques et exports : pages les plus lues de la période et pages orphelines "
            "(aucune lecture depuis 30 à 365 jours), parmi les pages que l'on peut lire.",
        )

        # 7. Export du wiki, d'une collection ou d'un projet (file d'export du lot 3)
        page.get_by_role("button", name="Exporter", exact=True).click()
        page.get_by_text("Pages · MD").first.wait_for()
        try:
            page.get_by_text("Prêt").first.wait_for(timeout=30000)
        except Exception:  # noqa: BLE001 — sans worker Celery, l'export reste « En file »
            pass
        page.get_by_text("Exporter des pages").scroll_into_view_if_needed()
        shot(
            "lot8-07-export-wiki.png",
            "Exporter tout le wiki, une collection ou toutes les pages d'un projet : la demande rejoint la file "
            "d'export, puis « Télécharger » donne l'archive (un fichier par page et un sommaire).",
        )

        browser.close()

    (out / "captions.json").write_text(json.dumps(captions, ensure_ascii=False, indent=2))
    print(f"{len(captions)} captures dans {out}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
