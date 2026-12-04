# SPDX-License-Identifier: AGPL-3.0-only
"""Scénario de captures du lot 2 (modèles et récurrence).

    python lot-2.py <dossier_sortie> <fichier_state.json> <ids.json>

- fichier_state.json : session Playwright connectée avec le compte de démonstration (administrateur) ;
- ids.json : ce que renvoie plane_plus.templates.demo.run (clés templates_*).
Variable PLANE_PLUS_URL : adresse du front (défaut http://localhost:3000).
Le scénario ne modifie pas les données de démonstration : les fenêtres ouvertes sont refermées sans enregistrer.
"""

import json
import os
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("PLANE_PLUS_URL", "http://localhost:3000").rstrip("/")


def main(out_dir: str, state_file: str, ids_file: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ids = json.loads(Path(ids_file).read_text())
    ws = ids.get("templates_workspace_slug", "demo")
    project = ids["templates_project_id"]
    settings = f"{BASE}/{ws}/settings/projects/{project}"
    captions = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(storage_state=state_file, viewport={"width": 1440, "height": 900}, locale="fr-FR")
        page = context.new_page()

        def shot(name: str, caption: str, full_page: bool = False) -> None:
            page.wait_for_timeout(400)  # fin des animations
            page.screenshot(path=str(out / name), full_page=full_page)
            captions.append({"file": name, "caption": caption})

        # 1. Réglages du projet > Modèles
        page.goto(f"{settings}/templates/")
        page.get_by_text("Rapport d'anomalie").first.wait_for()
        shot(
            "lot2-01-modeles-du-projet.png",
            "Réglages du projet > Modèles : les modèles de tâches et de pages du projet, à utiliser, modifier ou "
            "supprimer. Les modèles de l'espace de travail y sont aussi proposés.",
        )

        # 2. Fenêtre d'un modèle de tâche (refermée sans enregistrer)
        page.locator("li", has_text="Rapport d'anomalie").get_by_role("button", name="Modifier").click()
        page.get_by_text("Modifier le modèle").wait_for()
        shot(
            "lot2-02-modele-de-tache.png",
            "Un modèle de tâche : titre, description, priorité, état, libellés, responsables et sous-tâches.",
        )
        page.get_by_role("button", name="Annuler").click()

        # 3. « Nouvelle tâche » avec le choix du modèle (fenêtre refermée sans créer)
        page.goto(f"{BASE}/{ws}/projects/{project}/issues/")
        page.get_by_role(
            "button", name=re.compile("^(Add work item|Ajouter un élément de travail|Nouvelle tâche)$", re.I)
        ).first.click()
        template_select = page.get_by_label("Créer depuis un modèle")
        template_select.wait_for()
        template_select.select_option(label="Rapport d'anomalie")
        page.wait_for_timeout(800)
        shot(
            "lot2-03-nouvelle-tache-depuis-un-modele.png",
            "Fenêtre « Nouvelle tâche » de Plane : la liste « Modèle » remplit le formulaire ; les sous-tâches du "
            "modèle sont créées à l'enregistrement.",
        )
        page.keyboard.press("Escape")
        discard = page.get_by_role("button", name=re.compile("Discard|Abandonner|Ne pas enregistrer", re.I))
        if discard.count():
            discard.first.click()

        # 4. Liste des pages : « Depuis un modèle »
        page.goto(f"{BASE}/{ws}/projects/{project}/pages/")
        page.get_by_role("button", name="Depuis un modèle").click()
        page.get_by_text("Compte rendu de réunion").first.wait_for()
        shot(
            "lot2-04-page-depuis-un-modele.png",
            "Pages du projet : « Depuis un modèle » crée la page avec le contenu du modèle et l'ouvre.",
        )
        page.keyboard.press("Escape")

        # 5. Tâches récurrentes du projet
        page.goto(f"{settings}/recurring/")
        page.get_by_text("Vérifier les sauvegardes").first.wait_for()
        shot(
            "lot2-05-taches-recurrentes.png",
            "Réglages du projet > Tâches récurrentes : le calendrier en clair, la prochaine date et les dernières "
            "tâches créées. Chaque occurrence n'est créée qu'une fois, dans le fuseau du projet.",
        )

        # 6. Fenêtre de récurrence (refermée sans enregistrer)
        page.get_by_role("button", name="Nouvelle tâche récurrente").click()
        page.get_by_placeholder("Ex. Revue hebdomadaire {date}").fill("Relevé des compteurs {date}")
        page.get_by_label("Fréquence").select_option("monthly")
        shot(
            "lot2-06-nouvelle-recurrence.png",
            "Nouvelle tâche récurrente : contenu saisi ou repris d'un modèle ; quotidienne, hebdomadaire (jours "
            "choisis) ou mensuelle ; fin à une date ou après un nombre de fois ; échéance optionnelle.",
        )
        page.get_by_role("button", name="Annuler").click()

        # 7. Menu « … » d'une tâche : enregistrer comme modèle, répéter
        identifier = ids.get("templates_issue_identifier")
        if identifier:
            page.goto(f"{BASE}/{ws}/browse/{identifier}/")
            page.get_by_role("button", name=re.compile("^Options$", re.I)).first.click()
            page.get_by_role("menuitem", name="Répéter cette tâche").wait_for()
            shot(
                "lot2-07-menu-de-la-tache.png",
                "Menu « … » d'une tâche : « Enregistrer comme modèle » (administrateurs du projet) et « Répéter "
                "cette tâche ».",
            )
            page.keyboard.press("Escape")

        # 8. Réglages de l'espace > Modèles, puis « Nouveau projet » depuis le modèle « Projet client »
        page.goto(f"{BASE}/{ws}/settings/templates/")
        page.get_by_text("Modèles de projets").wait_for()
        page.get_by_text("Projet client").first.wait_for()
        shot(
            "lot2-08-modeles-de-l-espace.png",
            "Réglages de l'espace > Modèles : modèles de projets, de tâches et de pages communs à tous les projets ; "
            "« Enregistrer un projet comme modèle » reprend ses états, libellés, modules et fonctions.",
            full_page=True,
        )
        page.locator("li", has_text="Projet client").get_by_role("button", name="Utiliser").click()
        page.get_by_text("6 états").wait_for()
        shot(
            "lot2-09-nouveau-projet-depuis-un-modele.png",
            "Fenêtre « Nouveau projet » de Plane avec « Créer depuis un modèle » : états, libellés, modules, tâches "
            "et pages de départ du modèle.",
        )
        page.keyboard.press("Escape")

        browser.close()

    (out / "captions.json").write_text(json.dumps(captions, ensure_ascii=False, indent=2))
    print(f"{len(captions)} captures dans {out}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
