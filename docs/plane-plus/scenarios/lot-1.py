# SPDX-License-Identifier: AGPL-3.0-only
"""Scénario de captures du lot 1 (cycles).

    python lot-1.py <dossier_sortie> <fichier_state.json> <ids.json>

- ids.json : identifiants « plane_plus.cycles » écrits par seed_demo (project_app, project_site, cycle_sprint_12…).
Variables : PLANE_PLUS_URL (défaut http://localhost:3000), PLANE_PLUS_WORKSPACE (défaut demo).
Le scénario ouvre les fenêtres de démarrage et d'arrêt sans les valider : les données ne changent pas.
"""

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("PLANE_PLUS_URL", "http://localhost:3000").rstrip("/")
WS = os.environ.get("PLANE_PLUS_WORKSPACE", "demo")
MORE_ACTIONS = "Options"  # aria-label du menu « … » des cycles (common.options)


def main(out_dir: str, state_file: str, ids_file: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ids = json.loads(Path(ids_file).read_text())
    captions = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(storage_state=state_file, viewport={"width": 1440, "height": 900}, locale="fr-FR")
        page = context.new_page()

        def shot(name: str, caption: str, element=None) -> None:
            page.wait_for_timeout(600)
            (element or page).screenshot(path=str(out / name))
            captions.append({"file": name, "caption": caption})

        def open_cycle_menu(cycle_name: str) -> None:
            """Ouvre le menu « … » de la ligne du cycle (le bouton le plus proche du nom)."""
            buttons = page.get_by_role("button", name=MORE_ACTIONS, exact=True)
            best, best_depth = None, 99
            for i in range(buttons.count()):
                button = buttons.nth(i)
                if not button.is_visible():
                    continue
                # Profondeur du plus proche ancêtre qui contient le nom du cycle : la ligne du cycle est la plus proche.
                depth = button.evaluate(
                    "(b, name) => { let n = b; for (let k = 1; k < 15 && n; k++) { n = n.parentElement;"
                    " if (n && n.innerText && n.innerText.includes(name)) return k; } return 99; }",
                    cycle_name,
                )
                if depth < best_depth:
                    best, best_depth = button, depth
            if best is None:
                raise RuntimeError(f"menu du cycle {cycle_name} introuvable")
            best.click()

        cycles_url = f"{BASE}/{WS}/projects/{ids['project_app']}/cycles"

        # 1. Cycles en cours de l'espace
        page.goto(f"{BASE}/{WS}/active-cycles")
        page.get_by_text("Sprint 12").first.wait_for(timeout=120000)
        page.get_by_text("Refonte accueil").first.wait_for()
        page.wait_for_timeout(2500)
        shot(
            "lot1-01-cycles-en-cours.png",
            "Barre latérale > Cycles : les cycles en cours de tous vos projets, un bloc par projet, avec "
            "l'avancement, le graphique et les tâches prioritaires de chacun.",
        )

        # 2. Menu d'un cycle en cours : « Arrêter maintenant »
        page.goto(cycles_url)
        page.get_by_text("Sprint 13").first.wait_for(timeout=120000)
        page.wait_for_timeout(2000)
        open_cycle_menu("Sprint 12")
        page.get_by_text("Arrêter maintenant").wait_for()
        shot(
            "lot1-02-menu-arreter.png",
            "Menu « … » d'un cycle en cours : « Arrêter maintenant » termine le cycle aujourd'hui.",
        )
        page.get_by_text("Arrêter maintenant").click()
        page.get_by_text("Arrêter le cycle maintenant ?").wait_for()
        shot(
            "lot1-03-fenetre-arret.png",
            "La fenêtre d'arrêt propose de reporter les tâches non terminées vers le prochain cycle "
            "(ou de les laisser dans le cycle arrêté).",
        )
        page.get_by_role("button", name="Annuler").click()
        page.wait_for_timeout(800)

        # 3. Menu d'un cycle à venir : « Démarrer maintenant »
        open_cycle_menu("Sprint 13")
        page.get_by_text("Démarrer maintenant").wait_for()
        shot(
            "lot1-04-menu-demarrer.png",
            "Menu « … » d'un cycle à venir : « Démarrer maintenant » avance sa date de début à aujourd'hui. "
            "C'est refusé, avec un message clair, tant qu'un autre cycle du projet est en cours.",
        )
        page.keyboard.press("Escape")

        # 4. Graphique jour par jour dans la barre latérale d'un cycle
        page.goto(f"{cycles_url}/{ids['cycle_sprint_12']}")
        chart = page.get_by_text("Avancement jour par jour")
        chart.wait_for(timeout=120000)
        page.wait_for_timeout(2500)
        section = chart.locator("xpath=ancestor::section[1]")
        section.scroll_into_view_if_needed()
        shot(
            "lot1-05-avancement-jour-par-jour.png",
            "Barre latérale d'un cycle : nombre de tâches par groupe d'état, jour par jour. Le haut de la pile est "
            "le périmètre du cycle : les tâches ajoutées en cours de route se voient.",
            element=section,
        )

        # 5. Réglages d'automatisation du projet
        page.goto(f"{BASE}/{WS}/settings/projects/{ids['project_site']}/automations")
        page.get_by_text("Planifier les cycles automatiquement").wait_for(timeout=120000)
        page.get_by_text("Durée d'un cycle").wait_for()
        shot(
            "lot1-06-automatisations.png",
            "Réglages du projet > Automatisations : report automatique des tâches non terminées et planification "
            "automatique des cycles à venir (durée, pause, nombre de cycles prêts, modèle de nom).",
        )

        browser.close()

    (out / "captions.json").write_text(json.dumps(captions, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(*sys.argv[1:4])
