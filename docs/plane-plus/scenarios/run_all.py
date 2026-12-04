# SPDX-License-Identifier: AGPL-3.0-only
"""Lance tous les scénarios de captures sur l'instance locale (pile plane-plus-dev + front en dev).

    python run_all.py <dossier_sortie> <ids.json> [lot ...]

1. se connecte avec le compte de démonstration et enregistre la session ;
2. pour chaque scénario lot-N.py présent (ou ceux demandés), lui passe les identifiants de son application
   (clé `LOT_APPS[N]` de ids.json, écrit par seed_demo) ;
3. écrit <dossier_sortie>/lot-N/*.png et captions.json, et un bilan run_all.json.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("PLANE_PLUS_URL", "http://localhost:3000").rstrip("/")
EMAIL = "demo@plane-plus.local"
PASSWORD = "DemoPlanePlus2026!"
HERE = Path(__file__).resolve().parent
LOT_APPS = {
    1: "plane_plus.cycles",
    2: "plane_plus.templates",
    3: "plane_plus.worklogs",
    4: "plane_plus.pilotage",
    5: "plane_plus.bulk",
    6: "plane_plus.wiki",
    7: "plane_plus.editor",
    8: "plane_plus.pagesearch",
    9: "plane_plus.intake",
    10: "plane_plus.portfolio",
    11: "plane_plus.events",
    12: "plane_plus.pagedb",
}


def login(state_file: Path) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="fr-FR")
        page.goto(BASE + "/", timeout=120000)
        page.wait_for_selector("input[type=email], input[name=email]", timeout=120000)
        page.fill("input[type=email], input[name=email]", EMAIL)
        page.keyboard.press("Enter")
        page.wait_for_selector("input[type=password]", timeout=60000)
        page.fill("input[type=password]", PASSWORD)
        page.keyboard.press("Enter")
        page.wait_for_url("**/demo/**", timeout=120000)
        page.context.storage_state(path=str(state_file))
        browser.close()


def app_ids(all_ids: dict, lot: int) -> dict:
    """Identifiants de l'application du lot ; à défaut, ceux de toutes les applications réunis."""
    app = LOT_APPS.get(lot)
    if app and app in all_ids:
        return all_ids[app]
    merged = {}
    for values in all_ids.values():
        merged.update(values)
    return merged


def main(out_dir: str, ids_file: str, *lots: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    all_ids = json.loads(Path(ids_file).read_text())
    state = out / "state.json"
    login(state)
    wanted = {int(n) for n in lots}
    report = {}
    for script in sorted(HERE.glob("lot-*.py"), key=lambda p: int(p.stem.split("-")[1])):
        lot = int(script.stem.split("-")[1])
        if wanted and lot not in wanted:
            continue
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(app_ids(all_ids, lot), f)
        result = subprocess.run(
            [sys.executable, str(script), str(out / f"lot-{lot}"), str(state), f.name],
            capture_output=True,
            text=True,
            timeout=900,
        )
        report[lot] = {"ok": result.returncode == 0, "stderr": result.stderr[-3000:]}
        print(f"lot {lot} : {'OK' if result.returncode == 0 else 'ÉCHEC'}")
        if result.returncode:
            print(result.stderr[-1500:])
    (out / "run_all.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(*sys.argv[1:])
