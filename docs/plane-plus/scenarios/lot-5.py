# SPDX-License-Identifier: AGPL-3.0-only
"""Scénario de captures du lot 5 (modifications en masse, dépendances dans le Gantt).

    python lot-5.py <dossier_sortie> <fichier_state.json> <ids.json>

- fichier_state.json : session Playwright connectée avec le compte de démonstration (administrateur) ;
- ids.json : ce que renvoie plane_plus.bulk.demo.run (clés bulk_* et gantt_*).
Variable PLANE_PLUS_URL : adresse du front (défaut http://localhost:3000). Interface en français.

Le scénario n'enregistre rien : toute requête d'écriture vers l'API (POST, PATCH, PUT, DELETE) est
interceptée et reçoit une réponse vide sans atteindre le serveur. Cela couvre aussi le choix de la
disposition (liste, tableur, chronologie), que Plane enregistre dans les préférences de la personne.
Les changements sont composés mais pas appliqués, les fenêtres de confirmation sont annulées, et le
tracé d'une dépendance est lâché hors des barres.
"""

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("PLANE_PLUS_URL", "http://localhost:3000").rstrip("/")
WRITES = {"POST", "PATCH", "PUT", "DELETE"}


def main(out_dir: str, state_file: str, ids_file: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ids = json.loads(Path(ids_file).read_text())
    ws = ids.get("bulk_workspace_slug", "demo")
    app, site = ids["bulk_project_id"], ids["gantt_project_id"]
    selected = ids["bulk_issue_ids"][:3]
    planning = ids["gantt_issue_ids"]
    captions = []
    blocked = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(storage_state=state_file, viewport={"width": 1440, "height": 900}, locale="fr-FR")

        def read_only(route):
            # Rien n'est enregistré : les écritures vers l'API reçoivent une réponse vide.
            if route.request.method in WRITES and "/api/" in route.request.url:
                blocked.append(f"{route.request.method} {route.request.url}")
                route.fulfill(status=200, content_type="application/json", body="{}")
            else:
                route.continue_()

        context.route("**/*", read_only)
        page = context.new_page()

        def shot(name: str, caption: str) -> None:
            page.wait_for_timeout(500)  # fin des animations
            page.screenshot(path=str(out / name))
            captions.append({"file": name, "caption": caption})

        def layout(name: str, index: int = 0) -> None:
            button = page.locator(f'[aria-label="{name}"]:visible').nth(index)
            button.wait_for(timeout=120000)
            button.click()
            page.wait_for_timeout(1500)

        def select(issue_id: str) -> None:
            # La ligne est d'abord centrée : en bas de liste, la ligne collante « Nouvel élément de travail »
            # recouvre la dernière tâche. La case n'apparaît qu'au survol : on survole puis on clique.
            checkbox = page.locator(f'[data-entity-id="{issue_id}"]').first
            checkbox.evaluate("(el) => el.scrollIntoView({ block: 'center' })")
            page.wait_for_timeout(200)
            box = checkbox.bounding_box()
            x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            page.mouse.move(x, y)
            page.wait_for_timeout(150)
            page.mouse.click(x, y)

        def close_menus() -> None:
            # Échap viderait la sélection (raccourci de Plane) : on clique sur le texte de la barre.
            page.get_by_test_id("plus-bulk-bar").get_by_text("sélectionnée(s)").click()

        # 1. Liste : trois tâches sélectionnées, la barre de modification en masse apparaît
        page.goto(f"{BASE}/{ws}/projects/{app}/issues/")
        layout("Disposition en liste")
        page.locator(f'[data-entity-id="{selected[0]}"]').first.wait_for(state="attached")
        for issue_id in selected:
            select(issue_id)
        bar = page.get_by_test_id("plus-bulk-bar")
        bar.get_by_text("3 tâche(s) sélectionnée(s)").wait_for()
        shot(
            "lot5-01-liste-selection.png",
            "Liste des tâches : cocher plusieurs tâches fait apparaître la barre de modification en masse "
            "(à la place de l'appel à passer à la version payante).",
        )

        # 2. Composer les changements : priorité et libellé ajouté (sans appliquer)
        bar.get_by_role("button", name="Priorité").click()
        page.get_by_role("option", name="Élevé").click()
        close_menus()
        bar.get_by_role("button", name="Libellés").click()
        page.get_by_role("option", name="Front").click()
        close_menus()
        bar.get_by_role("button", name="Appliquer à 3 tâche(s)").wait_for()
        shot(
            "lot5-02-composer-les-changements.png",
            "On compose les changements (état, priorité, dates, cycle, estimation, parente ; responsables, "
            "libellés et modules à ajouter, retirer ou remplacer), puis « Appliquer » les envoie en une fois. "
            "Chaque tâche est modifiée comme à la main, avec la même trace dans son activité ; une tâche "
            "refusée est signalée avec son motif sans bloquer les autres.",
        )
        bar.get_by_text("Réinitialiser").click()

        # 3. Archiver : confirmation (annulée)
        bar.get_by_role("button", name="Archiver").click()
        page.get_by_text("Archiver 3 tâche(s) ?").wait_for()
        shot(
            "lot5-03-confirmation-archivage.png",
            "« Archiver » et « Supprimer » demandent une confirmation. Seules les tâches terminées ou annulées "
            "sont archivées ; un membre ne supprime que les tâches qu'il a créées.",
        )
        page.get_by_role("button", name="Annuler").click()
        bar.get_by_text("Tout désélectionner").click()

        # 4. Tableur : la même barre
        layout("Disposition en tableau", 1)
        page.locator(f'[data-entity-id="{selected[0]}"]').first.wait_for(state="attached")
        for issue_id in selected[:2]:
            select(issue_id)
        page.get_by_test_id("plus-bulk-bar").get_by_text("2 tâche(s) sélectionnée(s)").wait_for()
        shot("lot5-04-tableur.png", "Dans le tableur, la même barre de modification en masse.")
        page.get_by_test_id("plus-bulk-bar").get_by_text("Tout désélectionner").click()

        # 5. Gantt du Site vitrine : flèches des dépendances, en rouge celle qui n'est pas respectée
        page.goto(f"{BASE}/{ws}/projects/{site}/issues/")
        layout("Disposition en chronologie")
        page.get_by_test_id("plus-gantt-dependencies").wait_for(state="attached", timeout=60000)
        page.get_by_test_id("plus-dependency-conflict").first.wait_for(state="attached", timeout=60000)
        page.wait_for_timeout(1500)
        shot(
            "lot5-05-gantt-dependances.png",
            "Gantt : les dépendances « bloque », « commence avant » et « finit avant » sont des flèches entre "
            "les barres ; en rouge pointillé, une tâche qui commence avant la fin de celle qui la bloque.",
        )

        # 6. Clic sur la flèche rouge : explication (fermée sans supprimer)
        # Un point du tracé (le centre du rectangle englobant d'une flèche en équerre tombe souvent à côté)
        point = (
            page.get_by_test_id("plus-dependency-conflict")
            .first.locator("path")
            .nth(1)
            .evaluate(
                """(path) => {
                const p = path.getPointAtLength(path.getTotalLength() * 0.7);
                const m = path.getScreenCTM();
                return { x: p.x * m.a + p.y * m.c + m.e, y: p.x * m.b + p.y * m.d + m.f };
            }"""
            )
        )
        page.mouse.click(point["x"], point["y"])
        page.get_by_test_id("plus-dependency-popover").wait_for()
        shot(
            "lot5-06-dependance-non-respectee.png",
            "Un clic sur une flèche explique la contrainte (ici : la recette commence avant la fin de "
            "l'intégration) et permet de supprimer la dépendance. Le contrôle se refait en direct quand on "
            "déplace une barre.",
        )
        page.get_by_test_id("plus-dependency-popover").get_by_role("button", name="Fermer").click()

        # 7. Tirer une dépendance d'une barre à l'autre (lâchée hors des barres : rien n'est créé)
        source = page.locator(f"#gantt-block-{planning['Contenus']}")
        target = page.locator(f"#gantt-block-{planning['Recette']}")
        source.hover()
        handle = source.get_by_test_id("plus-dependency-handle")
        hb, tb = handle.bounding_box(), target.bounding_box()
        page.mouse.move(hb["x"] + hb["width"] / 2, hb["y"] + hb["height"] / 2)
        page.mouse.down()
        page.mouse.move(tb["x"] + tb["width"] / 2, tb["y"] + tb["height"] / 2, steps=12)
        shot(
            "lot5-07-tirer-une-dependance.png",
            "Pour créer une dépendance, on tire la poignée au bout d'une barre jusqu'à la tâche qu'elle bloque. "
            "Une boucle (A bloque B qui bloque A) est refusée.",
        )
        page.mouse.move(tb["x"] + tb["width"] / 2, tb["y"] + 400, steps=6)  # hors des barres
        page.mouse.up()
        page.wait_for_timeout(500)
        browser.close()

    (out / "captions.json").write_text(json.dumps(captions, ensure_ascii=False, indent=2))
    writes = [line for line in blocked if "/api/plus/bulk/" in line]
    if writes:
        print(f"écritures du lot 5 interceptées (non envoyées) : {writes}", file=sys.stderr)
    print(f"{len(captions)} captures dans {out} ; {len(blocked)} écriture(s) interceptée(s)")


if __name__ == "__main__":
    main(*sys.argv[1:4])
