# SPDX-License-Identifier: AGPL-3.0-only
"""Scénario de captures du lot 9 (demandes entrantes par formulaire et par e-mail, clients).

    python lot-9.py <dossier_sortie> <fichier_state.json> <ids.json>

- fichier_state.json : session Playwright connectée avec le compte de démonstration (administrateur) ;
- ids.json : ce que renvoie plane_plus.intake.demo.run (clés intake_* et customer_*).
Variables : PLANE_PLUS_URL (front, défaut http://localhost:3000) et PLANE_PLUS_API_URL (API, qui sert le
formulaire public ; défaut http://localhost:8000).
Le scénario envoie une demande par le formulaire public (une demande de plus dans la réception) ;
il ne modifie rien d'autre.
"""

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("PLANE_PLUS_URL", "http://localhost:3000").rstrip("/")
API = os.environ.get("PLANE_PLUS_API_URL", "http://localhost:8000").rstrip("/")


def main(out_dir: str, state_file: str, ids_file: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ids = json.loads(Path(ids_file).read_text())
    ws = ids.get("intake_workspace_slug", "demo")
    project = ids["intake_project_id"]
    captions = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(storage_state=state_file, viewport={"width": 1440, "height": 900}, locale="fr-FR")
        page = context.new_page()

        def shot(name: str, caption: str, full_page: bool = False) -> None:
            page.wait_for_timeout(400)  # fin des animations
            page.screenshot(path=str(out / name), full_page=full_page)
            captions.append({"file": name, "caption": caption})

        # 1. Réglages du projet > Réception : formulaires publics sous l'interrupteur de Plane
        page.goto(f"{BASE}/{ws}/settings/projects/{project}/features/intake")
        page.get_by_text("Formulaires publics", exact=True).wait_for()
        page.get_by_test_id("plus-intake-form").first.wait_for()
        shot(
            "lot9-01-formulaires-publics.png",
            "Réglages du projet > Réception : chaque formulaire public a son lien à partager (sans compte), "
            "se désactive d'un clic et compte les demandes reçues.",
        )

        # 2. Fenêtre de modification d'un formulaire : champs supplémentaires
        page.get_by_test_id("plus-intake-form").first.get_by_role("button", name="Modifier").click()
        page.get_by_text("Champs supplémentaires").wait_for()
        shot(
            "lot9-02-modifier-formulaire.png",
            "Un formulaire : texte d'accueil, priorité choisie par le demandeur ou imposée, champs supplémentaires "
            "(texte, liste de choix, date…) et message affiché après l'envoi.",
        )
        page.keyboard.press("Escape")

        # 3. Adresse e-mail du projet et derniers messages reçus
        page.get_by_text("Demandes par e-mail", exact=True).scroll_into_view_if_needed()
        page.get_by_text("Derniers messages reçus").wait_for()
        shot(
            "lot9-03-demandes-par-email.png",
            "Demandes par e-mail : l'adresse du projet (ou une adresse dédiée), la priorité appliquée et le journal "
            "des derniers messages relevés. La boîte est relevée toutes les 2 minutes.",
        )

        # 4. Formulaire public, sans connexion
        public = browser.new_context(viewport={"width": 900, "height": 1000}, locale="fr-FR").new_page()
        public.goto(f"{API}{ids['intake_form_path']}")
        public.get_by_role("button", name="Envoyer la demande").wait_for()
        public.fill("#f-title", "Impossible de me connecter depuis la mise à jour")
        public.fill("#f-description", "Le bouton « Se connecter » ne réagit plus sur ma tablette.")
        public.fill("#f-name", "Paul Lambert")
        public.fill("#f-email", "paul.lambert@acme-industrie.fr")
        public.select_option("#f-priority", "high")
        public.select_option("#f-appareil", "Tablette")
        public.wait_for_timeout(400)
        public.screenshot(path=str(out / "lot9-04-formulaire-public.png"), full_page=True)
        captions.append(
            {
                "file": "lot9-04-formulaire-public.png",
                "caption": "Le formulaire public, ouvert sans compte : objet, description, nom, e-mail, priorité et "
                "les champs ajoutés par l'administrateur.",
            }
        )
        public.wait_for_timeout(2500)  # délai minimal anti-robot entre l'affichage et l'envoi
        public.get_by_role("button", name="Envoyer la demande").click()
        public.get_by_text("Demande envoyée").wait_for()
        public.screenshot(path=str(out / "lot9-05-demande-envoyee.png"))
        captions.append(
            {
                "file": "lot9-05-demande-envoyee.png",
                "caption": "Après l'envoi : le message de confirmation du formulaire. La demande est déjà dans la "
                "réception du projet.",
            }
        )
        public.context.close()

        # 5. Réception du projet : origine, demandeur et client rattaché
        page.goto(f"{BASE}/{ws}/projects/{project}/intake")
        page.get_by_text("Impossible de me connecter depuis la mise à jour").first.click()
        page.get_by_test_id("plus-intake-origin").wait_for()
        shot(
            "lot9-06-reception-origine.png",
            "Dans la réception, la demande indique son origine (formulaire ou e-mail), le demandeur, les champs "
            "remplis et le client rattaché automatiquement par le domaine de son e-mail.",
        )

        # 6. Page « Clients » : fiche, propriétés, demandes et tâches liées
        page.goto(f"{BASE}/{ws}/customers/?customer={ids['customer_acme_id']}")
        page.get_by_test_id("plus-customer-detail").wait_for()
        page.get_by_text("Tâches liées", exact=False).first.wait_for()
        shot(
            "lot9-07-fiche-client.png",
            "« Clients » dans la barre latérale : la fiche d'un client (contact, domaines rattachés, notes, "
            "propriétés), ses demandes avec leur état dans la réception, et ses tâches.",
        )

        # 7. Fenêtre de modification d'une fiche
        page.get_by_test_id("plus-customer-detail").get_by_role("button", name="Modifier").click()
        page.get_by_text("Domaines de messagerie", exact=True).wait_for()
        shot(
            "lot9-08-modifier-client.png",
            "Une fiche client : contact, téléphone, site, domaines de messagerie (pour rattacher les demandes), "
            "étape, contrat et notes.",
        )
        page.keyboard.press("Escape")

        # 8. Détail d'une tâche : propriété « Clients »
        if ids.get("customer_issue_identifier"):
            page.goto(f"{BASE}/{ws}/browse/{ids['customer_issue_identifier']}/")
            page.get_by_test_id("plus-issue-customers").first.wait_for()
            shot(
                "lot9-09-tache-clients.png",
                "Détail d'une tâche : la propriété « Clients » montre les clients liés ; on en lie ou en retire un "
                "sans quitter la tâche.",
            )

        browser.close()

    (out / "captions.json").write_text(json.dumps(captions, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(*sys.argv[1:])
