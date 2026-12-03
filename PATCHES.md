# plane-plus : modifications du code de Plane

Toute ligne modifiée dans le code de Plane est listée ici. Le reste du fork vit dans des dossiers à nous :

- `apps/api/plane_plus/` : applications Django ;
- `apps/web/plus/` : code du front ;
- `docs/plane-plus/` : décisions et documentation du fork.

Lors d'une montée de version de Plane, ce fichier est la liste exacte des endroits à vérifier.

## Base

| Élément | Valeur |
|---|---|
| Version de Plane | v1.5.1 (`cefbcbce83`) |
| Branche miroir | `upstream-v1.5.1` (tag officiel, sans modification) |
| Branche du fork | `plus` |
| Remote officiel | `upstream` → https://github.com/makeplane/plane.git |

## Modifications

| # | Fichier | Ce qui change | Pourquoi | Fonctionnalité |
|---|---|---|---|---|
| P1 | `apps/api/plane/settings/common.py` | 4 lignes après `INSTALLED_APPS` : `INSTALLED_APPS += extra_apps()` | Activer les applications listées dans `PLANE_EXTRA_APPS` | Socle |
| P2 | `apps/api/plane/urls.py` | 3 lignes après `urlpatterns` : routes des extensions placées en tête | Exposer `api/plus/<nom>/` | Socle |
| P3 | `apps/api/Dockerfile.api` | `COPY plane_plus plane_plus/` | L'image de production ne copie que `plane/` | Socle |

## Règles

- **Pas de code à nous dans `apps/api/plane/`.** Le `makemigrations` de Plane inscrit toutes les applications `plane.*` dans `migrations_lockfile.txt` : une application placée là modifierait ce fichier, ce qui provoquerait un conflit à chaque version. `plane_plus.*` n'y est pas inscrit.
- **Une application par fonctionnalité** : `plane_plus.<nom>`, label `plus_<nom>`, routes sous `api/plus/<nom>/`, avec ses propres migrations.
- **Pas de colonne ajoutée aux tables de Plane** : on utilise des clés étrangères vers elles depuis nos tables.
- **Pour réagir aux actions de Plane** : on utilise les signaux Django dans nos applications, plutôt qu'une modification de ses vues.
- **Toute nouvelle modification du code de Plane** est ajoutée au tableau ci-dessus dans le même commit, et marquée dans le code par un commentaire `plane-plus :`.

## Activer les extensions

```bash
# Dans apps/api/.env (ou les variables du conteneur api, worker et beat-worker)
PLANE_EXTRA_APPS=plane_plus.core
```

Une valeur inconnue ou hors `plane_plus.*` fait échouer le démarrage. C'est voulu : une faute de frappe ne doit pas désactiver une fonctionnalité sans que personne ne le remarque.

`GET /api/plus/core/status/` (utilisateur connecté) renvoie la liste des extensions activées.

## Tests

```bash
cp apps/api/.env.example apps/api/.env   # une seule fois
# Tests de plane-plus
docker compose -f docker-compose-test.yml -p plane-plus-test run --rm --build \
  -e PLANE_EXTRA_APPS=plane_plus.core api-tests python -m pytest plane_plus -p no:cacheprovider
# Suite complète de Plane, extensions activées (sans -n : la collecte de Plane n'est pas stable sous xdist)
docker compose -f docker-compose-test.yml -p plane-plus-test run --rm \
  -e PLANE_EXTRA_APPS=plane_plus.core api-tests python -m pytest -p no:cacheprovider -q
docker compose -f docker-compose-test.yml -p plane-plus-test down -v
```

## Monter de version

```bash
git fetch upstream --tags
git switch -c upstream-vX.Y.Z vX.Y.Z
git switch plus && git rebase --onto upstream-vX.Y.Z upstream-v<version actuelle>
# mettre à jour la section « Base » ci-dessus, vérifier chaque ligne du tableau « Modifications », puis lancer les deux commandes de test
```
