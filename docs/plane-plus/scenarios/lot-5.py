# SPDX-License-Identifier: AGPL-3.0-only
"""Scénario de captures du lot 5 (modifications en masse, dépendances dans le Gantt).

    python lot-5.py <dossier_sortie> <fichier_state.json> <ids.json>

- fichier_state.json : session Playwright connectée avec le compte de démonstration (administrateur) ;
- ids.json : ce que renvoie plane_plus.bulk.demo.run (clés bulk_* et gantt_*).
Variable PLANE_PLUS_URL : adresse du front (défaut http://localhost:3000). Interface en français.

Le scénario modifie les données de démonstration : priorité « Élevé » et libellé « Front » sur les quatre
premières tâches de l'Application mobile, et une dépendance « Contenus bloque Recette » tirée dans le Gantt
du Site vitrine (supprimée à la fin). Il remet la disposition en liste des deux projets.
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
    ws = ids.get("bulk_workspace_slug", "demo")
    app, site = ids["bulk_project_id"], ids["gantt_project_id"]
    selected = ids["bulk_issue_ids"][:3]
    planning = ids["gantt_issue_ids"]
    captions = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(storage_state=state_file, viewport={"width": 1440, "height": 900}, locale="fr-FR")
        page = context.new_page()

        def shot(name: str, caption: str) -> None:
            page.wait_for_timeout(500)  # fin des animations
            page.screenshot(path=str(out / name))
            captions.append({"file": name, "caption": caption})

        def layout(name: str, index: int = 0) -> None:
            page.locator(f'[aria-label="{name}"]:visible').nth(index).click()
            page.wait_for_timeout(1500)

        def select(issue_id: str) -> None:
            # La case n'apparaît qu'au survol de la ligne : on survole puis on clique à son emplacement.
            box = page.locator(f'[data-entity-id="{issue_id}"]').first.bounding_box()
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
        page.get_by_text("Écran de connexion").first.wait_for()
        for issue_id in selected:
            select(issue_id)
        bar = page.get_by_test_id("plus-bulk-bar")
        bar.get_by_text("3 tâche(s) sélectionnée(s)").wait_for()
        shot(
            "lot5-01-liste-selection.png",
            "Liste des tâches : cocher plusieurs tâches fait apparaître la barre de modification en masse "
            "(à la place de l'appel à passer à la version payante).",
        )

        # 2. Composer les changements : priorité et libellé ajouté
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
            "libellés et modules à ajouter, retirer ou remplacer), puis on les applique en une fois.",
        )

        # 3. Appliquer : chaque tâche est modifiée, la liste se met à jour
        bar.get_by_role("button", name="Appliquer à 3 tâche(s)").click()
        page.get_by_text("3 tâche(s) modifiée(s)").first.wait_for()
        shot(
            "lot5-03-modifications-appliquees.png",
            "Les trois tâches passent en priorité « Élevé » avec le libellé « Front » ; une tâche refusée "
            "(par exemple une date de début après l'échéance) serait signalée sans bloquer les autres.",
        )
        bar.get_by_text("Tout désélectionner").click()

        # 4. Activité d'une tâche modifiée en masse : même trace qu'une modification à la main
        page.goto(f"{BASE}/{ws}/projects/{app}/issues/{selected[0]}/")
        page.get_by_text("Activité").first.wait_for()
        page.get_by_text("Front").first.wait_for()
        page.mouse.wheel(0, 2000)
        shot(
            "lot5-04-activite-de-la-tache.png",
            "Dans l'activité de chaque tâche, la modification en masse laisse la même trace qu'une modification "
            "à la main (priorité, libellé, auteur, heure).",
        )

        # 5. Tableur : la même barre
        page.goto(f"{BASE}/{ws}/projects/{app}/issues/")
        layout("Disposition en tableau", 1)
        page.get_by_text("Écran de connexion").first.wait_for()
        for issue_id in ids["bulk_issue_ids"][:2]:
            select(issue_id)
        page.get_by_test_id("plus-bulk-bar").get_by_text("2 tâche(s) sélectionnée(s)").wait_for()
        shot(
            "lot5-05-tableur.png",
            "Dans le tableur, la même barre ; « Archiver » (tâches terminées ou annulées) et « Supprimer » "
            "demandent une confirmation.",
        )
        page.get_by_test_id("plus-bulk-bar").get_by_text("Tout désélectionner").click()
        layout("Disposition en liste")

        # 6. Gantt du Site vitrine : flèches des dépendances, en rouge celle qui n'est pas respectée
        page.goto(f"{BASE}/{ws}/projects/{site}/issues/")
        layout("Disposition en chronologie")
        page.get_by_test_id("plus-gantt-dependencies").wait_for(state="attached")
        page.get_by_test_id("plus-dependency-conflict").first.wait_for(state="attached")
        page.wait_for_timeout(1500)
        shot(
            "lot5-06-gantt-dependances.png",
            "Gantt : les dépendances « bloque », « commence avant » et « finit avant » sont des flèches entre "
            "les barres ; en rouge pointillé, une tâche qui commence avant la fin de celle qui la bloque.",
        )

        # 7. Clic sur la flèche rouge : explication et suppression possible
        # Un point du tracé (le centre du rectangle englobant d'une flèche en équerre tombe souvent à côté)
        point = page.get_by_test_id("plus-dependency-conflict").first.locator("path").nth(1).evaluate(
            """(path) => {
                const p = path.getPointAtLength(path.getTotalLength() * 0.7);
                const m = path.getScreenCTM();
                return { x: p.x * m.a + p.y * m.c + m.e, y: p.x * m.b + p.y * m.d + m.f };
            }"""
        )
        page.mouse.click(point["x"], point["y"])
        page.get_by_test_id("plus-dependency-popover").wait_for()
        shot(
            "lot5-07-dependance-non-respectee.png",
            "Un clic sur une flèche explique la contrainte (ici : la recette commence avant la fin de "
            "l'intégration) et permet de supprimer la dépendance. Le contrôle se refait en direct quand on "
            "déplace une barre.",
        )
        page.keyboard.press("Escape")

        # 8. Tirer une dépendance d'une barre à l'autre
        source = page.locator(f"#gantt-block-{planning['Contenus']}")
        target = page.locator(f"#gantt-block-{planning['Recette']}")
        source.hover()
        handle = source.get_by_test_id("plus-dependency-handle")
        hb, tb = handle.bounding_box(), target.bounding_box()
        page.mouse.move(hb["x"] + hb["width"] / 2, hb["y"] + hb["height"] / 2)
        page.mouse.down()
        page.mouse.move(tb["x"] + tb["width"] / 2, tb["y"] + tb["height"] / 2, steps=12)
        shot(
            "lot5-08-tirer-une-dependance.png",
            "Pour créer une dépendance, on tire la poignée au bout d'une barre jusqu'à la tâche qu'elle bloque. "
            "Une boucle (A bloque B qui bloque A) est refusée.",
        )
        page.mouse.up()
        page.get_by_text("Dépendance créée").first.wait_for()
        page.wait_for_timeout(800)

        # Remise en état : suppression de la dépendance tirée, disposition en liste
        response = page.request.delete(
            f"{os.environ.get('PLANE_PLUS_API_URL', BASE.replace(':3000', ':8000'))}/api/plus/bulk/workspaces/{ws}/"
            f"projects/{site}/issues/{planning['Contenus']}/dependencies/{planning['Recette']}/",
            headers={"X-CSRFToken": next((c["value"] for c in context.cookies() if c["name"] == "csrftoken"), "")},
        )
        if not response.ok:
            print(f"remise en état : suppression de la dépendance refusée ({response.status})", file=sys.stderr)
        layout("Disposition en liste")
        browser.close()

    (out / "captions.json").write_text(json.dumps(captions, ensure_ascii=False, indent=2))
    print(f"{len(captions)} captures dans {out}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
