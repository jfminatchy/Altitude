# SPDX-License-Identifier: AGPL-3.0-only
"""Scénario de captures du lot 4 (pilotage des projets : états, vues d'ensemble, mises à jour, jalons).

    python lot-4.py <dossier_sortie> <fichier_state.json> <ids.json>

- fichier_state.json : session Playwright connectée avec le compte de démonstration (administrateur) ;
- ids.json : ce que renvoie plane_plus.pilotage.demo.run (project_id, module_id, milestone_v1…).
Variables : PLANE_PLUS_URL (défaut http://localhost:3000), PLANE_PLUS_WORKSPACE (défaut demo).
Le scénario ouvre des fenêtres et déplie des sections mais n'enregistre rien.
"""

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

BASE = os.environ.get("PLANE_PLUS_URL", "http://localhost:3000").rstrip("/")
WS = os.environ.get("PLANE_PLUS_WORKSPACE", "demo")
# aria-label du menu « … » d'un module (fr/accessibility.json : aria_labels.projects_sidebar.toggle_quick_actions_menu)
MODULE_MENU = "Basculer le menu d’actions rapides"


def main(out_dir: str, state_file: str, ids_file: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ids = json.loads(Path(ids_file).read_text())
    project = f"{BASE}/{WS}/projects/{ids['project_id']}"
    captions = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(storage_state=state_file, viewport={"width": 1440, "height": 900}, locale="fr-FR")
        page = context.new_page()

        def shot(name: str, caption: str, full_page: bool = False) -> None:
            page.wait_for_timeout(500)  # fin des animations
            page.screenshot(path=str(out / name), full_page=full_page)
            captions.append({"file": name, "caption": caption})

        # 1. Liste des projets : l'état de chaque projet et le filtre par état
        page.goto(f"{BASE}/{WS}/projects/")
        page.get_by_text("Application mobile").first.wait_for()
        # Pastille d'état d'une carte (« En cours » est aussi un état de tâche, caché ailleurs dans la page).
        page.locator('[title^="État du projet"]').first.wait_for()
        page.locator("summary", has_text="État").click()
        page.get_by_text("Tout afficher").wait_for()
        shot(
            "lot4-01-liste-projets-etats.png",
            "Liste des projets : chaque carte montre l'état du projet (En cours, Planifié…). Le bouton « État » "
            "filtre la liste ; le nombre de projets de chaque état est affiché.",
        )

        # 2. Gérer les états de projet de l'espace (administrateurs)
        page.get_by_text("Gérer les états").click()
        page.get_by_text("États de projet").first.wait_for()
        shot(
            "lot4-02-gerer-etats.png",
            "États de projet de l'espace (administrateurs, depuis le filtre « État ») : nom, couleur, groupe et "
            "état par défaut. On peut en ajouter, par exemple « En recette ».",
        )
        page.keyboard.press("Escape")

        # 3. Vue d'ensemble du projet
        page.goto(f"{project}/overview")
        page.get_by_text("Avancement des tâches").wait_for()
        page.get_by_text("Version 1.0").first.wait_for()
        shot(
            "lot4-03-vue-ensemble-projet.png",
            "Vue d'ensemble d'un projet (entrée « Vue d'ensemble » de la navigation du projet) : avancement des "
            "tâches par groupe d'état, cycle en cours, jalons, mises à jour ; à droite l'état, la santé (statut de "
            "la dernière mise à jour), le responsable, les dates et les membres.",
        )

        # 4. Jalons : avancement, retard, tâches rattachées
        page.get_by_role("button", name="Version 1.0").click()
        page.get_by_text("Paiement par carte").first.wait_for()
        page.get_by_text("Jalons", exact=True).scroll_into_view_if_needed()
        shot(
            "lot4-04-jalons.png",
            "Jalons : date cible, avancement de leurs tâches, « En retard » si la date est passée. Un clic sur le "
            "nom déplie les tâches rattachées ; « Ajouter des tâches » ouvre la recherche de tâches de Plane.",
        )

        # 5. Fil des mises à jour avec commentaires
        page.get_by_role("button", name="1 commentaire").first.click()
        page.get_by_text("Je relance le prestataire").wait_for()
        page.get_by_text("Publier la mise à jour").scroll_into_view_if_needed()
        shot(
            "lot4-05-mises-a-jour.png",
            "Mises à jour : chaque publication a un statut (en bonne voie, à risque, en retard), un auteur, une "
            "date et ses commentaires. Celles d'un cycle ou d'un module sont repérées par une étiquette.",
        )

        # 6. Vue d'ensemble d'un module
        page.goto(f"{project}/modules/{ids['module_id']}/overview")
        page.get_by_text("Tâches par personne").wait_for()
        shot(
            "lot4-06-vue-ensemble-module.png",
            "Vue d'ensemble d'un module (menu « … » du module > Vue d'ensemble) : statut, santé, avancement, "
            "tâches par personne et mises à jour propres au module.",
        )

        # 7. Menu « … » d'un module : Vue d'ensemble et Mises à jour (prise au mieux : la capture est ignorée si le menu ne s'ouvre pas)
        try:
            page.goto(f"{project}/modules")
            # La liste des modules est lente à charger ; d'autres lots ajoutent des modules (« Paiements ») :
            # on vise la ligne du module « Paiement » exactement.
            name = page.get_by_text("Paiement", exact=True).first
            name.wait_for(timeout=60_000)
            menu_button = page.get_by_role("button", name=MODULE_MENU)
            # Le plus petit bloc qui contient à la fois le nom « Paiement » et un bouton de menu : sa ligne.
            row = page.locator("div").filter(has=page.get_by_text("Paiement", exact=True)).filter(has=menu_button).last
            row.get_by_role("button", name=MODULE_MENU).first.click(timeout=10_000)
            page.get_by_role("menuitem", name="Mises à jour").wait_for(timeout=10_000)
            shot(
                "lot4-07-menu-module.png",
                "Menu « … » d'un module : « Vue d'ensemble » et « Mises à jour ». Le menu d'un cycle propose aussi "
                "« Mises à jour ».",
            )
        except PlaywrightError as exc:
            print(f"capture 7 ignorée : {exc}")

        browser.close()

    (out / "captions.json").write_text(json.dumps(captions, ensure_ascii=False, indent=2))
    print(f"{len(captions)} captures dans {out}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
