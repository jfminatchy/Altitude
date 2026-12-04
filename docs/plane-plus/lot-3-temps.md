# Lot 3 : temps passé

Fait le 04/12/2026 sur la branche `lot-3` (Plane v1.5.1). Deux applications serveur :

- `plane_plus.worklogs` : saisie du temps (3.1), feuilles de temps, validation (3.2), types d'export des temps ;
- `plane_plus.exports` : file d'export en tâche de fond (3.6), générique, réutilisée par le lot 8.

Front dans `apps/web/plus/worklogs/` et `apps/web/plus/exports/`.

## Ce que fait chaque fonctionnalité

| #   | Fonctionnalité                   | Où la trouver                                                                                          | Comportement                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| --- | -------------------------------- | ------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 3.1 | Suivi du temps                   | Détail d'une tâche (page et aperçu) > Propriétés > **Temps passé**                                     | La ligne affiche le total de la tâche. Un clic ouvre la saisie : durée libre (« 1h30 », « 45 min », « 1,5 » = 1 h 30, « 90 »), date (aujourd'hui par défaut, jamais dans le futur), description. Chaque saisie se modifie ou se supprime par son auteur, ou par un administrateur du projet. Une journée ne peut pas dépasser 24 h pour une personne (tous projets confondus).                                                                                                                                                                                                      |
| 3.1 | Feuilles de temps                | Barre latérale > Espace > **Temps passé** (`/<espace>/time`) : onglets **Mon temps** et **Par projet** | **Mon temps** : la semaine (lundi → dimanche), une ligne par tâche, un total par jour, navigation de semaine en semaine. **Par projet** (administrateurs du projet) : une ligne par personne, avec l'état de validation de sa semaine.                                                                                                                                                                                                                                                                                                                                              |
| 3.2 | Validation des feuilles de temps | **Mon temps** (soumettre, retirer) et onglet **Validation** (administrateurs)                          | Une personne soumet sa semaine, en entier ou projet par projet. Chaque administrateur du projet la valide ou la refuse ; le refus demande un motif, que la personne voit. Une semaine **soumise ou validée** n'est plus modifiable (saisie, modification, suppression, déplacement d'une saisie vers elle) ; une semaine soumise peut être **retirée** tant qu'elle n'est pas traitée ; une semaine **refusée** redevient modifiable et se resoumet. Un administrateur peut **rouvrir** une semaine validée. Toutes les décisions sont gardées (historique visible dans le détail). |
| 3.6 | Exports avancés                  | Onglet **Exports** de la page Temps passé                                                              | Deux exports, en CSV (point-virgule, UTF-8 avec BOM pour Excel) ou XLSX : **Temps passés** (une ligne par saisie : date, semaine, projet, tâche, personne, durée en minutes et en heures, description, état de validation) et **Tâches avec leurs temps** (une ligne par tâche : état, priorité, responsables, dates, temps total, nombre de saisies et de personnes, dernière saisie ; tâches sans temps en option). Filtres : projets, personnes (API), période. Le fichier est produit par le worker Celery puis téléchargeable 7 jours.                                         |

### Qui voit quoi

| Donnée                                                    | Administrateur du projet¹        | Membre du projet    | Invité |
| --------------------------------------------------------- | -------------------------------- | ------------------- | ------ |
| Saisies d'une tâche (détail de la tâche, API v1/v2)       | Toutes                           | Toutes              | Non    |
| Saisir du temps                                           | Pour soi ou pour un membre       | Pour soi            | Non    |
| Modifier, supprimer une saisie                            | Toutes (semaine non verrouillée) | Les siennes         | Non    |
| Feuille de temps d'une personne, exports                  | Tous les temps du projet         | Les siens seulement | Non    |
| Feuille de temps du projet, file de validation, décisions | Oui                              | Non                 | Non    |

¹ Comme dans Plane : rôle administrateur du projet, ou administrateur de l'espace membre du projet.

**Pas d'auto-validation** : un administrateur ne peut pas valider ou refuser sa propre semaine s'il existe un autre administrateur du projet (il le peut s'il est le seul).

## Choix faits (et pourquoi)

- **Durées en minutes**, comme l'indique l'outil MCP officiel (`duration is in minutes`). La docstring du SDK v1 (`ProjectWorklogSummary`) parle de secondes ; le reste du SDK et l'outil disent minutes : on suit l'outil, qui est ce qui appelle ces routes.
- **Une saisie porte une date** (`date`, AAAA-MM-JJ) en plus des champs du SDK : sans elle, pas de feuille de temps. Elle est facultative à la création (aujourd'hui dans le fuseau du projet) ; les formats v1 et v2 la renvoient en champ supplémentaire (les modèles du SDK acceptent les champs en plus).
- **La validation se fait par projet et par semaine** (`plus_timesheet_submissions`, une ligne par projet × personne × lundi), car c'est l'administrateur **du projet** qui décide. Soumettre « la semaine » crée une soumission par projet où la personne a du temps.
- **Semaine soumise = verrouillée aussi** (pas seulement validée) : l'administrateur valide le total qu'il voit. Le total au moment de la soumission est gardé ; le détail signale s'il a changé depuis.
- **Les exports réappliquent les droits au moment de produire le fichier** (pas seulement à la demande).
- **Pas de table de Plane réutilisée pour la file d'export** : `ExporterHistory` de Plane a déjà un type `issue_worklogs`, mais ses lignes s'affichent dans Réglages > Exports de Plane, qui ne saurait pas les lire. On réutilise ses briques : `S3Storage` (dépôt et lien signé), `sanitize_csv_row` (protection contre l'injection de formules), `openpyxl`.
- **Le fichier n'a pas de lien permanent** : `download/` fabrique un lien signé de 15 minutes à chaque demande ; le fichier, lui, reste 7 jours puis est supprimé du stockage par une tâche nocturne.

## File d'export : interface pour les autres lots

`plane_plus.exports` ne connaît aucun export : chaque application déclare les siens dans son `AppConfig.ready()`. Voir le docstring de `plane_plus/exports/registry.py`.

```python
# plane_plus/<nom>/apps.py
from django.conf import settings

def ready(self):
    if "plane_plus.exports" in settings.INSTALLED_APPS:
        from plane_plus.exports.registry import ExportKind, RenderedFile, register
        register(ExportKind(
            key="pages",                      # identifiant (unique)
            label="Pages",                    # affiché dans la liste des exports
            formats=("md", "pdf"),            # formats proposés
            validate=valider,                 # (user, workspace, params) -> params nettoyés (JSON) ; lève ExportError
            render=produire,                  # (job) -> RenderedFile(file_name, content: bytes, content_type, row_count)
        ))
```

- `validate` tourne dans la requête HTTP (droits, filtres) ; `build` ou `render` tourne dans le worker Celery et relit `job.params`, `job.requested_by`, `job.workspace`.
- `build(job)` renvoie un ou plusieurs `ExportTable(title, columns, rows)` : la file écrit le CSV (un zip s'il y a plusieurs tableaux) ou le XLSX (une feuille par tableau). `render(job)` produit lui-même ses octets, pour les autres formats.
- `file_stem(job)` (facultatif) donne le nom du fichier sans extension.
- Les erreurs `ExportError` deviennent le message d'échec affiché ; toute autre exception donne « Erreur inattendue… » (détail dans les journaux `plane.plus.exports`).
- Limites : 5 exports en attente par personne ; fichiers gardés 7 jours.
- Côté front : `apps/web/plus/exports/service.ts` (appels) et `<PlusExportJobs workspaceSlug kinds={["pages"]} />` (liste avec suivi et téléchargement).

## Tâches planifiées

| Tâche                                            | Quand                   | Rôle                                                                |
| ------------------------------------------------ | ----------------------- | ------------------------------------------------------------------- |
| `plane_plus.exports.tasks.run_export`            | à chaque demande        | Produit le fichier (mis en file après validation de la transaction) |
| `plane_plus.exports.tasks.purge_expired_exports` | chaque nuit, 3 h 20 UTC | Supprime du stockage les fichiers de plus de 7 jours                |

Le ménage est inscrit dans `django_celery_beat` par `migrate` (signal `post_migrate`). Le worker et le beat doivent avoir `plane_plus.worklogs,plane_plus.exports` dans `PLANE_EXTRA_APPS`.

## Données

| Table                        | Contenu                                                                                  |
| ---------------------------- | ---------------------------------------------------------------------------------------- |
| `plus_worklogs`              | Une saisie : tâche, projet, personne, date, durée (minutes), description                 |
| `plus_timesheet_submissions` | Une semaine (lundi) d'une personne sur un projet : état, total soumis, dernière décision |
| `plus_timesheet_decisions`   | Historique : soumise, retirée, validée, refusée (motif), rouverte                        |
| `plus_export_jobs`           | Une demande d'export : type, format, paramètres, état, fichier                           |

Aucune table de Plane n'est modifiée. Une tâche supprimée (corbeille de Plane) sort des totaux, des feuilles et des exports ; ses saisies restent en base.

## Accroches dans le code de Plane

| Fichier                                                        | Ce qui change                                                                                              | Pourquoi                                                                                                         |
| -------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| `apps/web/app/routes/extended.ts`                              | La route `:workspaceSlug/time` (fichiers `apps/web/plus/worklogs/route/`) sous la mise en page des projets | Point d'extension des routes laissé par Plane (`mergeRoutes(coreRoutes, extendedRoutes)`) ; page « Temps passé » |
| `apps/web/components/workspace/sidebar/sidebar-menu-items.tsx` | `<PlusSidebarTimeItem />` après « Projets » dans la section Espace (1 ligne + import)                      | Entrée « Temps passé » dans la barre latérale, toujours visible                                                  |
| `apps/web/components/issues/issue-detail/sidebar-sections.tsx` | `<PlusIssueWorklogs />` à la fin du groupe « Détails » (1 ligne + import)                                  | Propriété « Temps passé » dans le détail d'une tâche ; le fichier sert la page et l'aperçu                       |

Aucune accroche côté serveur : les routes compatibles SDK passent par `public_urls.py` (socle).

## API

Toutes les routes acceptent la session (front) et la clé d'API (`X-API-Key`). Erreurs métier : 400 `{"error": "message"}` (403 pour un refus de droits).

### Compatibles SDK `plane-sdk` (servies par `plane_plus/worklogs/public_urls.py`, Plane open source ne les sert pas)

| Méthode            | Chemin                                                                                 | Droits                                     | SDK / outil                                                                     |
| ------------------ | -------------------------------------------------------------------------------------- | ------------------------------------------ | ------------------------------------------------------------------------------- |
| GET, POST          | `api/v1/workspaces/<slug>/projects/<id>/work-items/<id>/worklogs/` (et `issues/<id>/`) | Admin, membre                              | `client.work_items.work_logs.list/create` ; MCP officiel `work_log` list/create |
| GET, PATCH, DELETE | `…/work-items/<id>/worklogs/<id>/`                                                     | Admin, membre (modifier : auteur ou admin) | `work_logs.update/delete` ; `work_log` update/delete                            |
| GET                | `api/v1/workspaces/<slug>/projects/<id>/total-worklogs/`                               | Admin, membre                              | `client.projects.get_worklog_summary` ; MCP `project` action `worklog_summary`  |
| GET, POST          | `api/v2/workspaces/<slug>/projects/<id>/work-items/<id>/worklogs/`                     | Admin, membre                              | `client.v2.workspaces.projects.work_items.worklogs.list/iterate/create`         |
| GET, PATCH, DELETE | `api/v2/…/work-items/<id>/worklogs/<id>/`                                              | Admin, membre                              | `…worklogs.retrieve/update/delete`                                              |
| GET                | `api/v2/workspaces/<slug>/projects/<id>/worklogs/summary/`                             | Admin, membre                              | `client.v2.workspaces.projects.worklogs.summary`                                |

v2 : enveloppe `OffsetPage` (`data`, `pagination.style = "offset"`, `next`, `previous`, `total_count`), ou `CursorPage` avec `?paginate=cursor` ; `per_page` (20, max 100), `offset`/`cursor`, `order_by` (`created_at`, `-created_at`, `id`, `-id`), `fields`, `count=false`, filtres `duration__gte`, `duration__lte`, `logged_by_id`, `search`. Erreurs au format `application/problem+json` (`code`, `detail`, `errors`).

Corps de création (v1 et v2) : `{"duration": 90, "description": "…", "date": "2026-12-01", "logged_by": "<id>"}` ; seuls `duration` est obligatoire, `logged_by` réservé aux administrateurs.

### Routes plane-plus (`api/plus/worklogs/workspaces/<slug>/…`)

| Méthode       | Chemin                                                | Droits                                | Exemple / rôle                                                                           |
| ------------- | ----------------------------------------------------- | ------------------------------------- | ---------------------------------------------------------------------------------------- |
| GET, POST     | `projects/<id>/issues/<id>/worklogs/`                 | Admin, membre du projet               | Liste avec `total`, `can_log`, `logs[].can_edit/locked` ; POST comme ci-dessus           |
| PATCH, DELETE | `projects/<id>/issues/<id>/worklogs/<id>/`            | Auteur ou admin                       | `{"duration": 60, "date": "2026-12-02", "description": "…"}`                             |
| GET           | `access/`                                             | Admin, membre de l'espace             | Projets où l'on saisit (`is_admin`), nombre de semaines à valider                        |
| GET           | `timesheet/?week=2026-11-30&user=<id>`                | Soi ; un autre : admin de ses projets | Semaine d'une personne (`rows[].minutes[7]`, `day_totals`, `projects[].submission`)      |
| POST          | `timesheet/submit/`                                   | Membre de l'espace                    | `{"week": "2026-11-30", "project_id": "<id facultatif>"}`                                |
| POST          | `timesheet/withdraw/`                                 | Membre de l'espace                    | idem                                                                                     |
| GET           | `projects/<id>/timesheet/?week=…`                     | Admin du projet                       | Semaine du projet, une ligne par personne                                                |
| GET           | `approvals/?status=submitted&project_id=&user=&week=` | Admin (ses projets)                   | `status` : `submitted` (défaut), `approved`, `rejected`, `draft`, `all` ; avec `history` |
| GET           | `submissions/<id>/`                                   | La personne ou un admin du projet     | Semaine soumise : saisies, total actuel, historique                                      |
| POST          | `submissions/<id>/approve/`, `reject/`, `reopen/`     | Admin du projet                       | `{"reason": "…"}` (obligatoire pour `reject`)                                            |

### Routes de la file d'export (`api/plus/exports/workspaces/<slug>/…`)

| Méthode   | Chemin                | Droits                    | Exemple                                                                                                                                                                                              |
| --------- | --------------------- | ------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| GET       | `kinds/`              | Admin, membre de l'espace | `[{"key": "worklogs", "label": "Temps passés", "formats": ["csv", "xlsx"]}, …]`                                                                                                                      |
| GET, POST | `jobs/`               | idem (ses exports)        | `{"kind": "worklogs", "format": "xlsx", "params": {"project_ids": [], "user_ids": [], "date_from": "2026-11-01", "date_to": "2026-11-30"}}` ; `work_items_time` accepte aussi `include_without_time` |
| GET       | `jobs/<id>/`          | idem                      | État : `queued`, `processing`, `completed`, `failed` (avec `error`), `expired`                                                                                                                       |
| GET       | `jobs/<id>/download/` | idem                      | `{"url": "<lien signé 15 min>", "file_name": "…", "expires_in": 900}`                                                                                                                                |

## MCP

| Besoin                                                    | Outil                                                                  | Actions                                                                                                                                                                                                                                   |
| --------------------------------------------------------- | ---------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Saisir, lister, modifier, supprimer du temps              | **`work_log` (officiel)**                                              | `list`, `create`, `update`, `delete` — sans modification (routes v1 servies par plane-plus)                                                                                                                                               |
| Total par tâche d'un projet                               | **`project` (officiel)**                                               | `worklog_summary`                                                                                                                                                                                                                         |
| Saisir à une date ou pour un membre, semaines, validation | `plus_work` (`plane_mcp/plus/plus_work.py`, outil regroupé des tâches) | `timesheet_issue_logs`, `timesheet_log`, `timesheet_week`, `timesheet_project_week`, `timesheet_submit`, `timesheet_withdraw`, `timesheet_approvals`, `timesheet_submission`, `timesheet_approve`, `timesheet_reject`, `timesheet_reopen` |
| Exports (tout type déclaré sur le serveur)                | `plus_work`                                                            | `export_kinds`, `export_create`, `export_list`, `export_status`, `export_download`                                                                                                                                                        |

Essais faits contre un serveur plane-plus d'essai (conteneur de test, `live_seed`) : `work_log` create/list/update/delete, `project worklog_summary`, `plus_work` (`timesheet_week`, `timesheet_log`, `timesheet_submit`, `export_kinds`, `export_create`, `export_status`) ; et le SDK v2 lui-même (`create`, `list`, `iterate`, `retrieve`, `update`, `summary`, `delete`, erreur 400 lue comme `PlaneAPIError`).

Commandes pour l'orchestrateur (instance locale, données de démonstration chargées) :

```bash
cd ~/apps/plane-plus-mcp
export PLANE_API_KEY=<clé> PLANE_BASE_URL=http://localhost:8000 PLANE_WORKSPACE_SLUG=demo
P=<id du projet APP> I=<id de la tâche worklogs_issue_id>
uv run python scripts/plus_smoke.py work_log "{\"action\":\"create\",\"project_id\":\"$P\",\"workitem_id\":\"$I\",\"duration\":45,\"description\":\"Essai\"}"
uv run python scripts/plus_smoke.py work_log "{\"action\":\"list\",\"project_id\":\"$P\",\"workitem_id\":\"$I\"}"
uv run python scripts/plus_smoke.py project "{\"action\":\"worklog_summary\",\"project_id\":\"$P\"}"
uv run python scripts/plus_smoke.py plus_work '{"action":"timesheet_week"}'
uv run python scripts/plus_smoke.py plus_work "{\"action\":\"timesheet_log\",\"project_id\":\"$P\",\"workitem_id\":\"$I\",\"duration\":30,\"date\":\"<lundi de la semaine>\"}"
uv run python scripts/plus_smoke.py plus_work '{"action":"timesheet_approvals"}'
uv run python scripts/plus_smoke.py plus_work '{"action":"timesheet_submission","submission_id":"<worklogs_pending_submission_id>"}'
uv run python scripts/plus_smoke.py plus_work '{"action":"timesheet_reject","submission_id":"<worklogs_pending_submission_id>","reason":"Essai"}'
uv run python scripts/plus_smoke.py plus_work '{"action":"export_kinds"}'
uv run python scripts/plus_smoke.py plus_work '{"action":"export_create","kind":"worklogs","format":"xlsx"}'
uv run python scripts/plus_smoke.py plus_work '{"action":"export_status","job_id":"<id>"}'
uv run python scripts/plus_smoke.py plus_work '{"action":"export_download","job_id":"<id>"}'
```

## Données de démonstration

`plane_plus/worklogs/demo.py:run(user, workspace, projects)` (idempotent) : crée la collègue **Awa Diallo** (`awa@plane-plus.local`, même mot de passe que le compte de démonstration), membre des projets ; trois semaines de temps pour elle et pour l'utilisateur de démonstration sur les tâches du premier projet (et une semaine d'Awa sur le second) ; puis la semaine d'il y a deux semaines **validée**, la semaine dernière **en attente** sur le premier projet et **refusée** (« Il manque le détail du jeudi. ») sur le second.

Renvoie : `worklogs_workspace_slug`, `worklogs_issue_identifier` (ex. `APP-1`), `worklogs_issue_id`, `worklogs_project_id`, `worklogs_colleague_id`, `worklogs_colleague_email`, `worklogs_week` (lundi de la semaine dernière), `worklogs_pending_submission_id`, `worklogs_approved_submission_id`, `worklogs_rejected_submission_id`.

Appel depuis `seed_demo` : `from plane_plus.worklogs.demo import run as worklogs_demo; ids.update(worklogs_demo(user, workspace, [app, site]))`.

Scénario de captures : `docs/plane-plus/scenarios/lot-3.py` (8 captures : propriété Temps passé, saisie, Mon temps, vue projet, validation, refus avec motif, semaines refusées, exports).

`plane_plus/worklogs/live_seed.py` : jeu minimal (espace « essai », clé d'API `plane-plus-lot3-essai`) pour essayer le SDK et le MCP contre une base jetable ; jamais en production.

## Vérifications faites

- Tests `plane_plus` (lot 1 + lot 3) : voir le bloc de fin ; dont 58 tests `test_worklogs.py` et 30 tests `test_exports.py` : services, droits (admin, membre, invité, non-membre, autre espace), refus métier, clé d'API, requêtes exactes du SDK v1 et v2 validées par ses modèles pydantic (recopiés : le SDK s'appelle aussi `plane` et ne peut pas être installé à côté de Plane), production réelle d'un fichier dans le MinIO de test.
- Suite complète de Plane avec les extensions activées.
- Essai réel du SDK v2 et des outils MCP contre un serveur d'essai (voir « MCP »).
- Front : types, oxlint, oxfmt, et construction de production (`pnpm turbo run build --filter=web`).
- **Essai de l'interface** sur une instance isolée (conteneur de test du lot 3 : `runserver` + worker Celery + MinIO, front Vite sur le port 3013, `seed_demo` + `worklogs.demo.run`) : le scénario `scenarios/lot-3.py` passe en entier (8 captures), puis, au navigateur, ajout d'une saisie (total 30 h → 31 h 30), soumission, retrait, validation et réouverture d'une semaine, sans aucune erreur d'API ; l'export XLSX est produit par le worker et marqué « Prêt ».

## Limites connues

- **Textes en français uniquement**, comme le lot 1.
- **Pas de minuteur** (démarrer / arrêter un chronomètre) : saisie de durées seulement.
- **Le front ne propose pas de saisir pour un autre membre** : l'API le permet aux administrateurs (`logged_by`).
- **Une tâche déplacée vers un autre projet garde ses saisies sur l'ancien projet** (le projet est enregistré dans la saisie, pour les feuilles et la validation).
- **Le lien de téléchargement pointe vers l'adresse du stockage** vue par le serveur (`AWS_S3_ENDPOINT_URL`, ou l'hôte de la requête avec MinIO) ; comme les exports de Plane.
- **MCP** : toutes les actions du lot 3 sont dans l'outil regroupé `plus_work` (règle des 4 outils plane-plus) ; ses actions `export_*` sont génériques, le lot 8 n'a pas besoin d'outil de plus pour ses exports.
