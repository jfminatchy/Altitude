# SPDX-License-Identifier: AGPL-3.0-only
"""Scénario de captures du lot 12 (bases de données dans les pages).

    python lot-12.py <dossier_sortie> <fichier_state.json> <ids.json>

- fichier_state.json : session Playwright connectée avec le compte de démonstration (administrateur) ;
- ids.json : ce que renvoie plane_plus.pagedb.demo.run (project_id, page_deliverables, database_deliverables,
  page_suppliers, database_suppliers), seul ou sous la clé "plane_plus.pagedb" du fichier écrit par seed_demo.
Variables : PLANE_PLUS_URL (défaut http://localhost:3000), PLANE_PLUS_WORKSPACE (défaut demo).
Le scénario ouvre des menus et des fenêtres mais n'enregistre rien (aucune base créée ni modifiée).
"""

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("PLANE_PLUS_URL", "http://localhost:3000").rstrip("/")
WS = os.environ.get("PLANE_PLUS_WORKSPACE", "demo")


def main(out_dir: str, state_file: str, ids_file: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ids = json.loads(Path(ids_file).read_text())
    ids = ids.get("plane_plus.pagedb", ids)
    project_page = f"{BASE}/{WS}/projects/{ids['project_id']}/pages/{ids['page_deliverables']}"
    wiki_page = f"{BASE}/{WS}/wiki/{ids['page_suppliers']}"
    captions = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(storage_state=state_file, viewport={"width": 1440, "height": 900}, locale="fr-FR")
        page = context.new_page()

        def shot(name: str, caption: str) -> None:
            page.wait_for_timeout(600)  # fin des animations
            page.screenshot(path=str(out / name))
            captions.append({"file": name, "caption": caption})

        def close_popups() -> None:
            page.keyboard.press("Escape")
            page.mouse.click(5, 450)
            page.wait_for_timeout(300)

        # 1. Une base dans une page de projet : une colonne de chaque type, triée par échéance
        page.goto(project_page)
        page.locator(".ProseMirror").first.wait_for()
        table = page.get_by_role("table").first
        table.get_by_text("API de facturation").wait_for()
        table.scroll_into_view_if_needed()
        shot(
            "lot12-01-base-dans-une-page.png",
            "Une base de données dans une page : texte, sélection colorée, personne, date, nombre, case à cocher, "
            "tâche Plane, lien et étiquettes. Chaque cellule se modifie en ligne ; la vue est triée par échéance.",
        )

        # 2. Modifier une cellule « sélection » : choix colorés, recherche et création d'un choix
        table.get_by_role("cell").filter(has_text="En recette").first.get_by_role("button").first.click()
        page.get_by_placeholder("Chercher ou créer un choix").wait_for()
        shot(
            "lot12-02-cellule-selection.png",
            "Une cellule « Sélection » : on choisit parmi les choix colorés de la colonne, ou on en crée un en le tapant.",
        )
        close_popups()

        # 3. Le menu d'une colonne : renommer, changer le type, trier, supprimer
        table.get_by_role("columnheader").filter(has_text="Responsable").get_by_role("button").first.click()
        page.get_by_text("Trier par ordre croissant").wait_for()
        page.get_by_text("Type", exact=True).hover()
        page.get_by_text("Multi-sélection").wait_for()
        shot(
            "lot12-03-menu-colonne.png",
            "Le menu d'une colonne : renommer, changer de type (les valeurs sont converties), trier, supprimer.",
        )
        close_popups()

        # 4. Tri et filtres de la vue
        page.get_by_role("button", name="Trier (1)").click()
        page.get_by_text("+ Ajouter un tri").wait_for()
        shot(
            "lot12-04-tri.png",
            "« Trier » : jusqu'à cinq tris successifs. « Filtrer » ajoute des conditions par colonne (contient, est, "
            "avant le, est vide…). La vue est enregistrée pour tous les lecteurs de la page.",
        )
        close_popups()

        # 5. Import et export CSV
        page.get_by_role("button", name="Plus d'actions").first.click()
        page.get_by_text("Exporter en CSV").wait_for()
        shot(
            "lot12-05-import-export.png",
            "Le menu « … » de la base : export CSV (séparateur « ; » pour Excel), import d'un CSV (les colonnes "
            "inconnues sont créées), suppression de la base.",
        )
        close_popups()

        # 6. La commande « / » : insérer une base dans une page
        editor = page.locator(".ProseMirror").first
        editor.click()
        page.keyboard.press("Control+End")
        page.keyboard.press("Enter")
        page.keyboard.type("/base")
        page.get_by_text("Base de données", exact=True).first.wait_for()
        shot(
            "lot12-06-commande-base.png",
            "Dans l'éditeur, « / » > « Base de données » insère une nouvelle base (Nom, État, Date) dans la page.",
        )
        page.keyboard.press("Escape")
        for _ in range(6):
            page.keyboard.press("Backspace")

        # 7. Une base du wiki affichée en colonnes (kanban), groupée par « Statut »
        page.goto(wiki_page)
        page.locator(".ProseMirror").first.wait_for()
        board = page.get_by_role("region", name="Devis demandé")
        board.wait_for()
        board.scroll_into_view_if_needed()
        shot(
            "lot12-07-vue-colonnes.png",
            "Une base du wiki affichée « en colonnes », groupée par une colonne « Sélection » : on glisse une carte "
            "d'une colonne à l'autre pour changer sa valeur.",
        )

        # 8. La fiche d'une ligne
        board.get_by_text("Atelier Design").click()
        page.get_by_role("dialog", name="Atelier Design").wait_for()
        shot(
            "lot12-08-fiche-ligne.png",
            "Un clic sur une carte ouvre la fiche de la ligne : toutes ses valeurs, modifiables.",
        )
        page.keyboard.press("Escape")

        browser.close()

    (out / "captions.json").write_text(json.dumps(captions, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(*sys.argv[1:4])
