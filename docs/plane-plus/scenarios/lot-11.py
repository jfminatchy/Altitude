# SPDX-License-Identifier: AGPL-3.0-only
"""Scénario de captures du lot 11 (flux d'événements : journal d'audit, règles automatiques, GitHub).

    python lot-11.py <dossier_sortie> <fichier_state.json> <ids.json>

- fichier_state.json : session Playwright connectée avec le compte de démonstration (administrateur) ;
- ids.json : ce que renvoie plane_plus.events.demo.run (clés events_*).
Variable : PLANE_PLUS_URL (front, défaut http://localhost:3000).
Le scénario ne modifie rien : il ouvre les écrans et la fenêtre d'une règle sans l'enregistrer.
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
    ws = ids.get("events_workspace_slug", "demo")
    project = ids["events_project_id"]
    captions = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(storage_state=state_file, viewport={"width": 1440, "height": 900}, locale="fr-FR")
        page = context.new_page()

        def shot(name: str, caption: str, full_page: bool = False) -> None:
            page.wait_for_timeout(400)  # fin des animations
            page.screenshot(path=str(out / name), full_page=full_page)
            captions.append({"file": name, "caption": caption})

        # 1. Journal d'audit de l'espace
        page.goto(f"{BASE}/{ws}/settings/audit")
        page.get_by_text("Conservation du journal").wait_for()
        page.get_by_test_id("plus-audit-table").wait_for()
        shot(
            "lot11-01-journal-audit.png",
            "Réglages de l'espace > Journal d'audit : qui a fait quoi, quand, sur quel objet, avec des filtres "
            "(catégorie, personne, action, projet, période) et la durée de conservation.",
        )

        # 2. Détail avant / après d'une modification de tâche
        page.get_by_label("Action").select_option("work_item.updated")
        page.get_by_test_id("plus-audit-table").locator("tbody tr").first.click()
        page.get_by_text("Avant", exact=True).wait_for()
        shot(
            "lot11-02-audit-avant-apres.png",
            "Une ligne ouverte : les champs modifiés avant / après (états et personnes en clair), l'adresse IP et le "
            "navigateur. « Exporter en CSV / Excel » passe par la file d'export.",
        )

        # 3. Règles automatiques du projet et historique d'exécution
        page.goto(f"{BASE}/{ws}/settings/projects/{project}/rules")
        page.get_by_test_id("plus-rule").first.wait_for()
        page.get_by_test_id("plus-automation-runs").wait_for()
        shot(
            "lot11-03-regles-automatiques.png",
            "Réglages du projet > Règles automatiques : chaque règle se lit « Quand… Si… Alors… », s'active d'un clic, "
            "et l'historique montre chaque exécution (réussie, ignorée, en échec).",
            full_page=True,
        )

        # 4. Fenêtre d'une règle
        page.get_by_test_id("plus-rule").first.get_by_role("button", name="Modifier").click()
        page.get_by_test_id("plus-rule-dialog").wait_for()
        shot(
            "lot11-04-modifier-regle.png",
            "Une règle : le déclencheur, des conditions sur la tâche (toutes ou au moins une), puis les actions dans "
            "l'ordre (état, priorité, responsables, libellés, commentaire, cycle, webhook).",
        )
        page.keyboard.press("Escape")

        # 5. Intégration GitHub du projet
        page.goto(f"{BASE}/{ws}/settings/projects/{project}/github")
        page.get_by_test_id("plus-github-repository").wait_for()
        page.get_by_text("Derniers appels reçus").wait_for()
        shot(
            "lot11-05-github.png",
            "Réglages du projet > GitHub : adresse et secret du webhook à copier dans GitHub, état appliqué quand une "
            "pull request est fusionnée, derniers appels reçus.",
            full_page=True,
        )

        # 6. Liens GitHub dans le détail d'une tâche
        if ids.get("events_github_issue_identifier"):
            page.goto(f"{BASE}/{ws}/browse/{ids['events_github_issue_identifier']}/")
            page.get_by_test_id("plus-issue-github").wait_for(timeout=30000)
            page.get_by_test_id("plus-issue-github").scroll_into_view_if_needed()
            shot(
                "lot11-06-tache-github.png",
                "Détail d'une tâche : la pull request (fusionnée), la branche et le commit qui la citent ; la fusion "
                "l'a fait passer à « Terminé » et une règle a ajouté un commentaire.",
            )

        browser.close()

    (out / "captions.json").write_text(json.dumps(captions, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(*sys.argv[1:4])
