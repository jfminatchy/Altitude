# SPDX-License-Identifier: AGPL-3.0-only
"""Scénario de captures du lot 7 (historique des versions, tâches dans les pages, Draw.io).

    python lot-7.py <dossier_sortie> <fichier_state.json> <ids.json>

- fichier_state.json : session Playwright connectée avec le compte de démonstration (administrateur) ;
- ids.json : ce que renvoie plane_plus.editor.demo.run (clés page_*, version_*, diagram_id, issue_*),
  seul ou sous la clé "plane_plus.editor" du fichier écrit par seed_demo.
Variables : PLANE_PLUS_URL (défaut http://localhost:3000), PLANE_PLUS_WORKSPACE (défaut demo),
PLANE_PLUS_RESTORE=1 pour capturer aussi une restauration (elle modifie la page « Plan de livraison » :
l'API doit joindre le serveur temps réel, voir PLUS_LIVE_URL dans la fiche du lot 7).
Sans PLANE_PLUS_RESTORE, le scénario ouvre des fenêtres mais n'enregistre rien.
"""

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("PLANE_PLUS_URL", "http://localhost:3000").rstrip("/")
WS = os.environ.get("PLANE_PLUS_WORKSPACE", "demo")
RESTORE = os.environ.get("PLANE_PLUS_RESTORE") == "1"


def main(out_dir: str, state_file: str, ids_file: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ids = json.loads(Path(ids_file).read_text())
    ids = ids.get("plane_plus.editor", ids)
    project_page = f"{BASE}/{WS}/projects/{ids['project_id']}/pages/{ids['page_plan']}"
    captions = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(storage_state=state_file, viewport={"width": 1440, "height": 900}, locale="fr-FR")
        page = context.new_page()

        def shot(name: str, caption: str) -> None:
            page.wait_for_timeout(600)  # fin des animations
            page.screenshot(path=str(out / name))
            captions.append({"file": name, "caption": caption})

        # 1. Une page avec des tâches intégrées : état, priorité, responsables en direct
        page.goto(project_page)
        page.locator(".ProseMirror").first.wait_for()
        page.get_by_text("Export des factures en PDF").first.wait_for()
        page.get_by_text("Tâches suivies").first.scroll_into_view_if_needed()
        shot(
            "lot7-01-taches-dans-la-page.png",
            "Des tâches intégrées dans une page : chaque bloc affiche l'état, la priorité et les responsables "
            "de la tâche, relus en direct. Un clic sur le titre ouvre la tâche.",
        )

        # 2. Les nouvelles commandes « / » : Tâche et Diagramme Draw.io
        editor = page.locator(".ProseMirror").first
        editor.click()
        page.keyboard.press("Control+End")
        page.keyboard.press("Enter")
        page.keyboard.type("/")
        page.get_by_text("Diagramme Draw.io").first.wait_for()
        page.keyboard.type("tâ")  # le filtre du menu « / » tient compte des accents
        page.get_by_text("Tâche", exact=True).first.wait_for()
        shot(
            "lot7-02-commande-tache.png",
            "Dans l'éditeur, « / » propose désormais « Tâche » (intégrer une tâche) et « Diagramme Draw.io ».",
        )

        # 3. Choisir la tâche à intégrer : recherche par identifiant ou par titre
        page.keyboard.press("Enter")
        search = page.get_by_placeholder("Rechercher une tâche : identifiant (PRJ-12) ou mot du titre")
        search.wait_for()
        search.fill(ids["issue_search"])
        page.get_by_text("Notifications par e-mail").last.wait_for()
        shot(
            "lot7-03-recherche-tache.png",
            "Le bloc « Tâche » vide : on cherche la tâche par son identifiant (PRJ-12) ou par un mot de son titre.",
        )
        # On n'intègre rien : le bloc vide est retiré.
        page.get_by_role("button", name="Annuler").last.click()
        page.keyboard.press("Backspace")

        # 4. Historique des versions : aperçu d'une ancienne version
        page.goto(f"{project_page}?version={ids['version_oldest']}")
        page.get_by_text("Lecture seule").first.wait_for()
        page.get_by_text("Lot 1 : connexion. Lot 2 : factures.").first.wait_for()
        shot(
            "lot7-04-apercu-version.png",
            "Historique des versions (panneau de droite) : chaque version avec son auteur et sa date. "
            "Une version s'ouvre en lecture seule.",
        )

        # 5. Comparer avec la version actuelle
        page.get_by_role("button", name="Mettre en évidence les modifications").click()
        page.get_by_text("bloc(s) ajouté(s)").first.wait_for()
        shot(
            "lot7-05-comparaison.png",
            "« Mettre en évidence les modifications » compare la version au contenu actuel : blocs ajoutés en vert, "
            "retirés en rouge et barrés, mots changés surlignés dans un bloc modifié.",
        )

        # 6. Restaurer (facultatif : modifie la page)
        if RESTORE:
            page.goto(f"{project_page}?version={ids['version_previous']}")
            page.get_by_text("Lecture seule").first.wait_for()
            page.get_by_role("button", name="Restaurer").click()
            page.get_by_text("Version de la page restaurée.").first.wait_for()
            shot(
                "lot7-06-restauration.png",
                "Restaurer une version : le serveur temps réel remplace le contenu, les personnes qui éditent la page "
                "le voient aussitôt, et le contenu d'avant reste dans l'historique.",
            )

        # 7. Un diagramme Draw.io dans une page du wiki
        page.goto(f"{BASE}/{WS}/wiki/{ids['page_architecture']}")
        page.locator(".ProseMirror").first.wait_for()
        diagram = page.get_by_role("img", name="Architecture")
        diagram.wait_for()
        diagram.hover()
        page.get_by_role("button", name="Modifier le diagramme").wait_for()
        shot(
            "lot7-07-diagramme.png",
            "Un diagramme Draw.io dans une page du wiki. « Modifier le diagramme » ouvre l'éditeur diagrams.net ; "
            "le diagramme est enregistré comme fichier joint de la page (SVG modifiable).",
        )

        # 8. Le détail d'une tâche liste les pages qui la citent
        page.goto(f"{BASE}/{WS}/browse/{ids['issue_key']}/")
        page.get_by_text("Pages liées").first.wait_for()
        page.get_by_text("Pages liées").first.scroll_into_view_if_needed()
        shot(
            "lot7-08-pages-liees.png",
            "Détail d'une tâche : « Pages liées » liste les pages qui l'intègrent ou qui y sont liées "
            "(outil MCP « page » ou API), dans les projets comme dans le wiki.",
        )

        browser.close()

    (out / "captions.json").write_text(json.dumps(captions, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(*sys.argv[1:4])
