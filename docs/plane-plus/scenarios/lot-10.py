# SPDX-License-Identifier: AGPL-3.0-only
"""Scénario de captures du lot 10 (portefeuille : équipes, initiatives, tableaux de bord, versions).

    python lot-10.py <dossier_sortie> <fichier_state.json> <ids.json>

- fichier_state.json : session Playwright connectée avec le compte de démonstration (administrateur) ;
- ids.json : ce que renvoie plane_plus.portfolio.demo.run (clés portfolio_*).
Variable : PLANE_PLUS_URL (front, défaut http://localhost:3000). Le scénario ne modifie rien : il ouvre
les fenêtres d'ajout de widget et de réglages, puis les ferme sans enregistrer.
"""

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("PLANE_PLUS_URL", "http://localhost:3000").rstrip("/")


def main(out_dir: str, state_file: str, ids_file: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ids = json.loads(Path(ids_file).read_text())
    ws = ids.get("portfolio_workspace_slug", "demo")
    captions = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(storage_state=state_file, viewport={"width": 1440, "height": 900}, locale="fr-FR")
        page = context.new_page()

        def shot(name: str, caption: str, full_page: bool = False) -> None:
            page.wait_for_timeout(500)  # fin des animations et des requêtes des widgets
            page.screenshot(path=str(out / name), full_page=full_page)
            captions.append({"file": name, "caption": caption})

        # 1. Liste des équipes (et les quatre entrées de la barre latérale)
        page.goto(f"{BASE}/{ws}/teams/")
        page.get_by_text("Équipe produit").first.wait_for()
        shot(
            "lot10-01-equipes.png",
            "« Équipes », « Initiatives », « Tableaux de bord » et « Versions » dans la barre latérale. "
            "La liste des équipes : membres, projets et responsable de chacune.",
        )

        # 2. Page d'une équipe
        page.goto(f"{BASE}/{ws}/teams/{ids['portfolio_teamspace_id']}/")
        page.get_by_text("Charge des membres").wait_for()
        page.get_by_text("Cycles en cours").first.wait_for()
        shot(
            "lot10-02-page-equipe.png",
            "La page d'une équipe : avancement de ses projets, cycles en cours, charge de chaque membre "
            "(tâches ouvertes, en cours, en retard, terminées sur 30 jours) et tâches ouvertes de l'équipe.",
            full_page=True,
        )

        # 3. Liste des initiatives
        page.goto(f"{BASE}/{ws}/initiatives/")
        page.get_by_text("Lancement 2027").first.wait_for()
        shot(
            "lot10-03-initiatives.png",
            "Les initiatives de l'espace : état, responsable, dates, nombre de projets et avancement agrégé.",
        )

        # 4. Détail d'une initiative
        page.goto(f"{BASE}/{ws}/initiatives/{ids['portfolio_initiative_id']}/")
        page.get_by_text("Avancement agrégé").wait_for()
        page.get_by_text("Mises à jour").first.wait_for()
        shot(
            "lot10-04-initiative.png",
            "Une initiative : avancement sur ses projets et ses tâches rattachées, santé (dernière mise à jour), "
            "étiquettes, avancement par projet et fil des mises à jour.",
            full_page=True,
        )

        # 5. Tableau de bord avec ses widgets
        page.goto(f"{BASE}/{ws}/dashboards/{ids['portfolio_dashboard_id']}/")
        page.get_by_text("Répartition par état").wait_for()
        page.get_by_text("Tâches en retard").first.wait_for()
        page.wait_for_timeout(1500)
        shot(
            "lot10-05-tableau-de-bord.png",
            "Le tableau de bord « Pilotage du portefeuille », limité aux projets de l'équipe produit : compteurs, "
            "répartition par état, par priorité, par responsable, cycles en cours, tâches en retard, temps passé "
            "et dernières mises à jour des projets.",
            full_page=True,
        )

        # 6. Ajout d'un widget
        page.get_by_role("button", name="Ajouter un widget").click()
        page.get_by_text("Nouveau widget").wait_for()
        shot(
            "lot10-06-nouveau-widget.png",
            "Ajouter un widget : type (compteur, barres, anneau, liste de tâches, cycles, temps passé…), "
            "regroupement, tâches comptées et taille dans la grille.",
        )
        page.keyboard.press("Escape")

        # 7. Réglages et partage du tableau
        page.get_by_role("button", name="Réglages et partage").click()
        page.get_by_text("Réglages du tableau de bord").wait_for()
        shot(
            "lot10-07-reglages-tableau.png",
            "Réglages d'un tableau : visibilité (public ou privé), équipe et projets couverts, priorités retenues "
            "et personnes avec qui le partager.",
        )
        page.keyboard.press("Escape")

        # 8. Liste des versions
        page.goto(f"{BASE}/{ws}/releases/")
        page.get_by_text("Version 1.0").first.wait_for()
        shot(
            "lot10-08-versions.png",
            "Les versions : numéro, état (à venir, publiée, annulée ; dernière version, préversion), date, "
            "projets couverts et avancement des tâches incluses.",
        )

        # 9. Détail d'une version
        page.goto(f"{BASE}/{ws}/releases/{ids['portfolio_release_id']}/")
        page.get_by_text("Notes de version").wait_for()
        page.get_by_text("Restant à livrer").wait_for()
        shot(
            "lot10-09-version.png",
            "Une version : avancement, liste des changements (livrés et restant à livrer), notes de version "
            "générées depuis les tâches terminées, liens et commentaires.",
            full_page=True,
        )

        browser.close()

    (out / "captions.json").write_text(json.dumps(captions, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(*sys.argv[1:4])
