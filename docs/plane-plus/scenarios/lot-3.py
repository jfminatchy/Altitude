# SPDX-License-Identifier: AGPL-3.0-only
"""Scénario de captures du lot 3 (temps passé, validation, exports).

    python lot-3.py <dossier_sortie> <fichier_state.json> <ids.json>

- fichier_state.json : session Playwright connectée avec le compte de démonstration (administrateur) ;
- ids.json : ce que renvoie plane_plus.worklogs.demo.run (clés worklogs_*).
Variable PLANE_PLUS_URL : adresse du front (défaut http://localhost:3000).
Le scénario ne modifie pas les données de démonstration, sauf l'export lancé à la fin.
"""

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

BASE = os.environ.get("PLANE_PLUS_URL", "http://localhost:3000").rstrip("/")


def main(out_dir: str, state_file: str, ids_file: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ids = json.loads(Path(ids_file).read_text())
    ws = ids.get("worklogs_workspace_slug", "demo")
    captions = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(storage_state=state_file, viewport={"width": 1440, "height": 900}, locale="fr-FR")
        page = context.new_page()

        def shot(name: str, caption: str, full_page: bool = False) -> None:
            page.wait_for_timeout(400)  # fin des animations
            page.screenshot(path=str(out / name), full_page=full_page)
            captions.append({"file": name, "caption": caption})

        # 1. Détail d'une tâche : propriété « Temps passé » avec son total
        page.goto(f"{BASE}/{ws}/browse/{ids['worklogs_issue_identifier']}/")
        page.get_by_text("Temps passé", exact=True).first.wait_for()
        shot("lot3-01-tache-temps-passe.png", "Détail d'une tâche : la propriété « Temps passé » affiche le total saisi.")

        # 2. Fenêtre de saisie : nouvelle saisie et liste des saisies
        page.get_by_test_id("plus-worklog-open").first.click()
        page.get_by_text("Nouvelle saisie").wait_for()
        page.get_by_label("Durée").fill("1h30")
        page.get_by_label("Description").fill("Revue des maquettes avec le client")
        shot(
            "lot3-02-saisie-du-temps.png",
            "Saisie du temps passé : durée libre (1h30, 45 min, 1,5), date et description ; "
            "chaque saisie peut être modifiée ou supprimée tant que sa semaine n'est pas soumise.",
        )
        page.keyboard.press("Escape")

        # 3. Barre latérale + « Mon temps » de la semaine en cours
        page.get_by_role("link", name="Temps passé").click()
        page.get_by_text("Semaine du").first.wait_for()
        shot(
            "lot3-03-mon-temps.png",
            "« Temps passé » dans la barre latérale : la feuille de temps de la semaine, une ligne par tâche, "
            "un total par jour.",
        )

        # 4. Semaine dernière de la collègue, vue par projet (administrateur)
        page.goto(f"{BASE}/{ws}/time/?tab=project")
        page.get_by_role("button", name="‹ Précédente").click()
        page.get_by_text("Personne", exact=True).first.wait_for()
        shot(
            "lot3-04-feuille-du-projet.png",
            "Vue par projet (administrateurs) : le temps de chaque personne sur la semaine et l'état de sa validation.",
        )

        # 5. File de validation, avec le détail d'une semaine en attente
        page.goto(f"{BASE}/{ws}/time/?tab=approvals")
        page.get_by_role("button", name="Valider").first.wait_for()
        page.get_by_test_id("plus-approval-toggle").first.click()
        page.get_by_text("Historique").wait_for()
        shot(
            "lot3-05-validation.png",
            "Validation des feuilles de temps : chaque semaine soumise se valide ou se refuse ; "
            "le détail montre les saisies et l'historique des décisions.",
        )

        # 6. Fenêtre de refus avec motif obligatoire (annulée : les données restent intactes)
        page.get_by_role("button", name="Refuser").first.click()
        page.get_by_label("Motif du refus").fill("Il manque le temps du vendredi après-midi.")
        shot("lot3-06-refus-avec-motif.png", "Refuser une semaine demande un motif, que la personne verra.")
        page.get_by_role("button", name="Annuler").click()

        # 7. Semaines refusées : le motif reste visible
        page.get_by_role("tab", name="Refusées").click()
        page.get_by_text("motif :").first.wait_for()
        shot("lot3-07-semaines-refusees.png", "Historique : les semaines refusées gardent leur motif.")

        # 8. Exports CSV / XLSX en tâche de fond
        page.goto(f"{BASE}/{ws}/time/?tab=exports")
        page.get_by_role("button", name="Lancer l'export").click()
        try:
            page.get_by_role("button", name="Télécharger").first.wait_for(timeout=30000)
            caption = "Exports : le fichier XLSX est produit en tâche de fond puis téléchargeable 7 jours."
        except PlaywrightTimeout:
            caption = "Exports : la demande est en file (le worker Celery produit le fichier en tâche de fond)."
        shot("lot3-08-exports.png", caption)

        browser.close()

    (out / "captions.json").write_text(json.dumps(captions, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(*sys.argv[1:4])
