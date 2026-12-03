# plane-plus : modifications du code de Plane

Toute ligne modifiée dans le code de Plane est listée ici. Le reste du fork vit dans des dossiers à nous :

- `apps/api/plane_plus/` : applications Django ;
- `apps/web/plus/` : code du front ;
- `docs/plane-plus/` : décisions et documentation du fork.

Lors d'une montée de version de Plane, ce fichier est la liste exacte des endroits à vérifier.

## Base

| Élément          | Valeur                                              |
| ---------------- | --------------------------------------------------- |
| Version de Plane | v1.5.1 (`cefbcbce83`)                               |
| Branche miroir   | `upstream-v1.5.1` (tag officiel, sans modification) |
| Branche du fork  | `plus`                                              |
| Remote officiel  | `upstream` → https://github.com/makeplane/plane.git |

## Modifications

| #   | Fichier                                                                                            | Ce qui change                                                                  | Pourquoi                                                  | Fonctionnalité   |
| --- | -------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ | --------------------------------------------------------- | ---------------- |
| P1  | `apps/api/plane/settings/common.py`                                                                | 4 lignes après `INSTALLED_APPS` : `INSTALLED_APPS += extra_apps()`             | Activer les applications listées dans `PLANE_EXTRA_APPS`  | Socle            |
| P2  | `apps/api/plane/urls.py`                                                                           | 3 lignes après `urlpatterns` : routes des extensions placées en tête           | Exposer `api/plus/<nom>/`                                 | Socle            |
| P3  | `apps/api/Dockerfile.api`                                                                          | `COPY plane_plus plane_plus/`                                                  | L'image de production ne copie que `plane/`               | Socle            |
| F1  | `apps/web/app/(all)/[workspaceSlug]/(projects)/active-cycles/page.tsx`                             | `PlusWorkspaceActiveCycles` à la place de `WorkspaceActiveCyclesUpgrade`       | La page « Cycles » de l'espace affichait un appel à payer | Lot 1 (1.1)      |
| F2  | `apps/web/app/(all)/[workspaceSlug]/(projects)/active-cycles/header.tsx`                           | Retrait de `UpgradeBadge` (2 lignes)                                           | Plus rien à acheter sur cette page                        | Lot 1 (1.1)      |
| F3  | `apps/web/components/common/quick-actions-helper.tsx`                                              | `useCycleMenuItems` ajoute les éléments et fenêtres de `usePlusCycleMenuItems` | Démarrer / arrêter un cycle depuis son menu « … »         | Lot 1 (1.2)      |
| F4  | `apps/web/app/(all)/[workspaceSlug]/(settings)/settings/projects/[projectId]/automations/page.tsx` | `<PlusCycleAutomations />` sous les automatisations de Plane                   | Réglages de report et de planification                    | Lot 1 (1.3, 1.4) |
| F5  | `apps/web/components/cycles/analytics-sidebar/root.tsx`                                            | `<PlusCycleDailyProgress />` sous l'avancement de Plane                        | Graphique jour par jour d'un cycle                        | Lot 1 (1.5)      |

## Règles

- **Pas de code à nous dans `apps/api/plane/`.** Le `makemigrations` de Plane inscrit toutes les applications `plane.*` dans `migrations_lockfile.txt` : une application placée là modifierait ce fichier, ce qui provoquerait un conflit à chaque version. `plane_plus.*` n'y est pas inscrit.
- **Une application par fonctionnalité** : `plane_plus.<nom>`, label `plus_<nom>`, routes sous `api/plus/<nom>/`, avec ses propres migrations.
- **Pas de colonne ajoutée aux tables de Plane** : on utilise des clés étrangères vers elles depuis nos tables.
- **Pour réagir aux actions de Plane** : on utilise les signaux Django dans nos applications, plutôt qu'une modification de ses vues.
- **Toute nouvelle modification du code de Plane** est ajoutée au tableau ci-dessus dans le même commit, et marquée dans le code par un commentaire `plane-plus :`.

## Activer les extensions

```bash
# Dans apps/api/.env (ou les variables du conteneur api, worker et beat-worker)
PLANE_EXTRA_APPS=plane_plus.core,plane_plus.cycles
```

**Le front affiche toujours nos écrans** : il suppose que les extensions correspondantes sont activées côté serveur. Une instance qui n'active pas `plane_plus.cycles` doit donc utiliser une image du front sans le lot 1.

Une valeur inconnue ou hors `plane_plus.*` fait échouer le démarrage. C'est voulu : une faute de frappe ne doit pas désactiver une fonctionnalité sans que personne ne le remarque.

`GET /api/plus/core/status/` (utilisateur connecté) renvoie la liste des extensions activées.

## Tests

```bash
cp apps/api/.env.example apps/api/.env   # une seule fois
# Tests de plane-plus
docker compose -f docker-compose-test.yml -p plane-plus-test run --rm --build \
  -e PLANE_EXTRA_APPS=plane_plus.core,plane_plus.cycles api-tests python -m pytest plane_plus -p no:cacheprovider
# Suite complète de Plane, extensions activées (sans -n : la collecte de Plane n'est pas stable sous xdist)
docker compose -f docker-compose-test.yml -p plane-plus-test run --rm \
  -e PLANE_EXTRA_APPS=plane_plus.core,plane_plus.cycles api-tests python -m pytest -p no:cacheprovider -q
docker compose -f docker-compose-test.yml -p plane-plus-test down -v
```

## Front : vérifications

```bash
pnpm install --frozen-lockfile
pnpm turbo run check:types --filter=web
cd apps/web && pnpm exec oxlint plus && pnpm exec oxfmt --check plus
```

## Essayer en local

```bash
cp .env.example .env && cp apps/web/.env.example apps/web/.env
# apps/api/.env : ajouter SECRET_KEY="<50 caractères>" et PLANE_EXTRA_APPS=plane_plus.core,plane_plus.cycles
docker compose -f docker-compose-local.yml -p plane-plus-dev up -d --build
docker compose -f docker-compose-local.yml -p plane-plus-dev exec api   python manage.py shell -c "from plane_plus.seed_demo import run; run()"
cd apps/web && pnpm dev      # http://localhost:3000, compte demo@plane-plus.local / DemoPlanePlus2026!
```

## Monter de version

```bash
git fetch upstream --tags
git switch -c upstream-vX.Y.Z vX.Y.Z
git switch plus && git rebase --onto upstream-vX.Y.Z upstream-v<version actuelle>
# mettre à jour la section « Base » ci-dessus, vérifier chaque ligne du tableau « Modifications », puis lancer les deux commandes de test
```
