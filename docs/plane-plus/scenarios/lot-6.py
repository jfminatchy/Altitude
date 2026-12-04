# SPDX-License-Identifier: AGPL-3.0-only
"""Scénario de captures du lot 6 (wiki, collections, pages imbriquées, pages partagées).

    python lot-6.py <dossier_sortie> <fichier_state.json> <ids.json>

- fichier_state.json : session Playwright connectée avec le compte de démonstration (administrateur) ;
- ids.json : ce que renvoie plane_plus.wiki.demo.run (clés wiki_*, collection_*, project_*).
Variables : PLANE_PLUS_URL (défaut http://localhost:3000), PLANE_PLUS_WORKSPACE (défaut demo).
Le scénario ouvre des fenêtres mais n'enregistre rien : les données de démonstration ne changent pas.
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

        def shot(name: str, caption: str) -> None:
            page.wait_for_timeout(500)  # fin des animations
            page.screenshot(path=str(out / name))
            captions.append({"file": name, "caption": caption})

        def open_page_menu() -> None:
            page.get_by_role("button", name=MORE_ACTIONS).last.click()

        # 1. Accueil du wiki : entrée « Wiki » de la barre latérale, collections et pages récentes
        page.goto(f"{BASE}/{WS}/wiki/")
        page.get_by_text("Wiki de l'espace").wait_for()
        page.get_by_text("Accueil de l'équipe").first.wait_for()
        shot(
            "lot6-01-accueil-wiki.png",
            "Wiki de l'espace (barre latérale > Wiki) : les collections, les pages récentes, et à gauche "
            "l'arborescence complète. Les pages n'appartiennent à aucun projet.",
        )

        # 2. Une page imbriquée : arborescence dépliée et fil d'Ariane
        page.goto(f"{BASE}/{WS}/wiki/{ids['wiki_checklist']}")
        page.get_by_text("Arrivée d'un nouveau collaborateur").first.wait_for()
        page.locator(".ProseMirror").first.wait_for()
        shot(
            "lot6-02-page-imbriquee.png",
            "Une sous-page ouverte dans le wiki : l'arborescence se déplie jusqu'à elle et le fil d'Ariane montre "
            "ses pages parentes. L'éditeur est le même que pour les pages de projet, avec la modification "
            "à plusieurs en temps réel.",
        )

        # 3. Gérer une collection privée : membres et niveaux d'accès
        # Les boutons d'une collection n'apparaissent qu'au survol de son titre.
        page.get_by_text("Direction", exact=True).first.hover()
        page.get_by_label("Gérer la collection Direction").click()
        page.get_by_text("Membres (collection privée)").wait_for()
        shot(
            "lot6-03-collection-privee.png",
            "Collection privée « Direction » : seuls son propriétaire et ses membres voient ses pages ; "
            "chaque membre est en lecture ou en modification.",
        )
        page.keyboard.press("Escape")

        # 4. Partager une page privée avec une personne précise
        page.goto(f"{BASE}/{WS}/wiki/{ids['wiki_shared']}")
        page.locator(".ProseMirror").first.wait_for()
        open_page_menu()
        page.get_by_text("Partager…").click()
        page.get_by_text("Retirer").first.wait_for()
        shot(
            "lot6-04-partage.png",
            "Partager une page : la page privée « Notes de réunion client » est ouverte à Camille en modification. "
            "Elle la retrouve dans « Partagées avec moi », à gauche du wiki.",
        )
        page.keyboard.press("Escape")

        # 5. Ranger une page sous une autre (ou changer de collection)
        page.goto(f"{BASE}/{WS}/wiki/{ids['wiki_glossary']}")
        page.locator(".ProseMirror").first.wait_for()
        open_page_menu()
        page.get_by_text("Ranger sous…").click()
        page.get_by_text("Page parente").wait_for()
        shot(
            "lot6-05-ranger-sous.png",
            "« Ranger sous… » dans le menu d'une page : choisir sa page parente (ses sous-pages la suivent) et, "
            "au premier niveau, sa collection.",
        )
        page.keyboard.press("Escape")

        if "project_id" in ids:
            # 6. Pages d'un projet : les sous-pages sous leur page parente
            page.goto(f"{BASE}/{WS}/projects/{ids['project_id']}/pages/")
            page.get_by_text("Spécifications").first.wait_for()
            page.get_by_text("1 sous-page").first.click()
            page.get_by_text("API d'authentification").wait_for()
            shot(
                "lot6-06-sous-pages-projet.png",
                "Pages d'un projet : sous chaque page, ses sous-pages se déplient en arbre. "
                "« Nouvelle sous-page » est dans le menu « … » de la page.",
            )

            # 7. Sous-page de projet : fil d'Ariane
            page.goto(f"{BASE}/{WS}/projects/{ids['project_id']}/pages/{ids['project_auth']}")
            page.locator(".ProseMirror").first.wait_for()
            page.get_by_role("link", name="Spécifications").first.wait_for()
            shot(
                "lot6-07-fil-ariane-projet.png",
                "Une sous-page de projet : le fil d'Ariane passe par sa page parente « Spécifications ».",
            )

        browser.close()

    (out / "captions.json").write_text(json.dumps(captions, ensure_ascii=False, indent=2))
    print(f"{len(captions)} captures dans {out}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
