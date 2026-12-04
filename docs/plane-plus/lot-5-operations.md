# Lot 5 : opérations sur les tâches

Fait le 04/12/2026 sur la branche `lot-5` (Plane v1.5.1). Application serveur `plane_plus.bulk` (label `plus_bulk`, sans table à elle), front dans `apps/web/plus/bulk/`.

## Ce que fait chaque fonctionnalité

| #    | Fonctionnalité                                   | Où la trouver                                                                             | Comportement                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| ---- | ------------------------------------------------ | ----------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1.8  | Modifications en masse sur toutes les propriétés | Liste, tableur et Gantt d'un projet (et de ses cycles, modules, vues) : cocher des tâches | Cocher une ou plusieurs tâches (case au survol de la ligne, ou celle du groupe) fait apparaître une barre en bas, à la place du bandeau de remplacement de Plane. On y **compose** les changements : état, priorité, début, échéance (ou les effacer), cycle (ou retirer du cycle), estimation, tâche parente (ou la retirer) ; responsables, libellés et modules à **ajouter**, **retirer** ou **remplacer**. « Appliquer à N tâche(s) » envoie tout en une fois. **Archiver** (tâches terminées ou annulées seulement) et **Supprimer** demandent une confirmation. Chaque tâche est traitée à part : une tâche refusée (date de début après l'échéance, membre non autorisé…) est signalée avec son motif sans bloquer les autres. |
| 1.11 | Dépendances dans le diagramme de Gantt           | Disposition « chronologie » (Gantt) d'un projet                                           | Les relations de Plane « bloque / bloqué par », « commence avant » et « finit avant » sont dessinées en flèches entre les barres. Une dépendance **non respectée** est en rouge pointillé, avec un point rouge au début de la tâche en cause ; le contrôle se refait en direct quand on déplace ou étire une barre. Un clic sur une flèche explique la contrainte et permet de la supprimer. Pour en créer une, on tire la poignée ronde au bout d'une barre jusqu'à une autre : « cette tâche bloque l'autre ». Une boucle (A bloque B… qui bloque A) ou un lien en double est refusé avec un message clair.                                                                                                                         |

### Règles de dates des dépendances

Les dates de Plane sont des jours entiers : une tâche qui finit le 5 occupe toute la journée du 5.

| Relation (Plane)                    | Contrainte                   | Non respectée si                        |
| ----------------------------------- | ---------------------------- | --------------------------------------- |
| A bloque B (B `blocked_by` A)       | B commence après la fin de A | B commence le jour où A finit, ou avant |
| A commence avant B (`start_before`) | B ne commence pas avant A    | B commence avant A                      |
| A finit avant B (`finish_before`)   | B ne finit pas avant A       | B finit avant A                         |

Une date manquante : pas de contrôle (ni conflit, ni flèche dans le Gantt, qui ne dessine que les barres datées).

## Choix faits (et pourquoi)

- **On étend la modification en masse de Plane au lieu de la refaire.** Le front de Plane a déjà tout le mécanisme de sélection (cases, raccourcis, magasin `multiple_select`) dans la liste, le tableur et le Gantt, éteint par `useBulkOperationStatus() = false`, avec un bandeau de remplacement à la place de la barre. On rallume la sélection et on remplace la bannière par notre barre. Son magasin de tâches appelle déjà `bulk-operation-issues/` (route que l'API de Plane ne sert pas) : on la sert, au même format, pour que `bulkUpdateProperties` de Plane fonctionne aussi.
- **Même trace qu'une modification à la main.** Chaque tâche passe par le sérialiseur de modification de Plane (`IssueCreateSerializer`, mêmes contrôles) puis par sa tâche de fond `issue_activity` avec les mêmes types d'événements et les mêmes données que ses vues (`issue.activity.updated`, `cycle.activity.created/deleted`, `module.activity.created/deleted`, `issue.activity.deleted`, `issue_relation.activity.created/deleted`) et par `model_activity` (webhooks). Les événements partent **après validation** de la transaction : un lot annulé (« tout ou rien ») ne laisse aucune trace.
- **Refus explicites là où Plane ignore en silence.** Le sérialiseur de Plane retire sans rien dire un responsable qui n'est pas membre du projet ou un libellé d'un autre projet : en masse, on refuse la tâche avec un motif. Ajouts : début après échéance (contrôlé avec la date déjà en place), tâche parente qui serait sa propre parente ou une de ses sous-tâches, cycle terminé, module archivé.
- **Supprimer : règle de Plane** (administrateur du projet, ou auteur de la tâche). La suppression en masse de Plane (`bulk-delete-issues/`) n'écrit pas d'activité et n'accepte que les administrateurs : nos routes écrivent l'activité de chaque tâche et laissent un membre supprimer les siennes.
- **Pas de table à nous.** Tout est dans les modèles de Plane (`Issue`, `IssueRelation`, `CycleIssue`, `ModuleIssue`) ; aucune migration.
- **Dépendances : les relations de Plane telles quelles.** Pas de nouveau type ; on ajoute la détection des boucles « bloque » (Plane les accepte) et le refus d'un second lien entre deux mêmes tâches (Plane l'ignore en silence, sa contrainte d'unicité ne porte que sur la paire).
- **Contrôle en direct dans le Gantt.** Le serveur calcule les conflits (API, MCP) ; le Gantt les recalcule avec les dates affichées, pour réagir pendant un déplacement de barre sans attendre le serveur.

## Droits

| Action                                                            | Rôles du projet¹                                         |
| ----------------------------------------------------------------- | -------------------------------------------------------- |
| Modifier, archiver en masse ; créer, supprimer une dépendance     | Administrateur, membre                                   |
| Supprimer en masse                                                | Administrateur : toutes ; membre : celles qu'il a créées |
| Voir le graphe des dépendances, les dépendances d'une tâche (API) | Administrateur, membre                                   |

¹ Comme dans Plane : rôle du projet, ou administrateur de l'espace membre du projet. Les invités voient le Gantt de Plane sans les flèches (la route leur est refusée) ; la barre leur indique qu'ils ne peuvent pas modifier.

## Données

Aucune table : `plane_plus.bulk` n'a pas de modèle ni de migration. Le fichier `migrations_lockfile.txt` de Plane ne change pas.

## Accroches dans le code de Plane

| Fichier                                                  | Ce qui change                                                                                                                                  | Pourquoi                                                                                         |
| -------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| `apps/web/hooks/use-bulk-operation-status.ts`            | `useBulkOperationStatus = () => true` (au lieu de `false`)                                                                                     | Point d'extension de Plane : rallume la sélection multiple dans la liste, le tableur et le Gantt |
| `apps/web/components/issues/bulk-operations/root.tsx`    | Le composant renvoie `<PlusBulkOperationsBar />` au lieu du bandeau de remplacement de Plane (import + 1 ligne ; la bannière est retirée)      | Barre de modification en masse (1.8), à l'endroit prévu par Plane                                |
| `apps/web/components/gantt-chart/helpers/draggable.tsx`  | `<PlusGanttDependencyHandle />` après la poignée de droite (import + 4 lignes ; lit `enableDependency`, que Plane passe déjà sans s'en servir) | Poignée pour tirer une dépendance d'une barre à l'autre (1.11)                                   |
| `apps/web/components/gantt-chart/chart/main-content.tsx` | `<PlusGanttDependencies />` après la liste des barres (import + 1 ligne)                                                                       | Couche des flèches au-dessus des barres (1.11)                                                   |

Aucune accroche côté serveur : la route du front de Plane et les routes du SDK passent par `public_urls.py` (socle).

## API

Toutes les routes acceptent la session (front) et la clé d'API (`X-API-Key`). Erreurs métier : 400 `{"error": "message"}` (403 droits, 404 introuvable).

### Routes plane-plus (`api/plus/bulk/workspaces/<slug>/projects/<id>/…`)

| Méthode | Chemin                                      | Droits                      | Corps / rôle                                                                                                                                                                    |
| ------- | ------------------------------------------- | --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| POST    | `issues/bulk-update/`                       | Admin, membre               | `{"issue_ids": [...], "set": {"state_id": "…", "priority": "high", "target_date": null}, "add": {"label_ids": [...]}, "remove": {"assignee_ids": [...]}, "all_or_none": false}` |
| POST    | `issues/bulk-archive/`                      | Admin, membre               | `{"issue_ids": [...], "all_or_none": false}` — terminées ou annulées seulement                                                                                                  |
| POST    | `issues/bulk-delete/`                       | Admin, membre (les siennes) | `{"issue_ids": [...], "all_or_none": false}`                                                                                                                                    |
| GET     | `dependencies/?conflicts_only=true`         | Admin, membre               | Dépendances touchant le projet : `predecessor`, `successor`, `kind` (`finish_to_start`, `start_to_start`, `finish_to_finish`), `conflict`, `message` ; `conflict_count`         |
| POST    | `issues/<id>/dependencies/`                 | Admin, membre               | `{"relation_type": "blocking", "work_item_ids": [...]}` — renvoie le graphe du projet                                                                                           |
| DELETE  | `issues/<id>/dependencies/<id de l'autre>/` | Admin, membre               | Supprime la dépendance entre les deux tâches                                                                                                                                    |

`set` accepte : `name`, `state_id`, `priority` (`urgent`, `high`, `medium`, `low`, `none`), `start_date`, `target_date` (AAAA-MM-JJ, `null` efface), `estimate_point`, `parent_id`, `cycle_id` (`null` retire du cycle), et les listes complètes `assignee_ids`, `label_ids`, `module_ids` (remplacement). `add` / `remove` : ces trois listes. Au plus 500 tâches. Réponse : `{"results": [{"index", "id", "result": "updated" | "unchanged" | "archived" | "deleted" | "failed", "detail", "code", "issue": {valeurs finales}}], "succeeded", "failed"}` ; avec `all_or_none`, le premier refus annule tout (400, avec `results`).

### Route du front de Plane (servie par `public_urls.py`, Plane open source ne la sert pas)

| Méthode | Chemin                                                       | Droits        | Format                                                                                                                    |
| ------- | ------------------------------------------------------------ | ------------- | ------------------------------------------------------------------------------------------------------------------------- |
| POST    | `api/workspaces/<slug>/projects/<id>/bulk-operation-issues/` | Admin, membre | Celui de `IssueService.bulkOperations` : `{"issue_ids": [...], "properties": {…}}` ; les listes s'ajoutent ; tout ou rien |

### Compatibles SDK `plane-sdk` (servies par `plane_plus/bulk/public_urls.py`, Plane open source ne les sert pas)

| Méthode   | Chemin                                                                 | SDK / outil                                                                                                              |
| --------- | ---------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| GET, POST | `api/v1/workspaces/<slug>/projects/<id>/work-items/<id>/dependencies/` | `client.work_items.dependencies.list/create` ; MCP officiel `workitem_relation` list/create                              |
| DELETE    | `…/work-items/<id>/dependencies/<id de l'autre>/`                      | `dependencies.remove` ; `workitem_relation` delete (`is_dependency=true`)                                                |
| GET, POST | `api/v1/…/work-items/<id>/work-item-relations/`                        | `client.work_items.custom_relations.list` (« relates_to » et « duplicate » de Plane) ; création refusée avec explication |
| DELETE    | `…/work-item-relations/<id de l'autre>/`                               | `custom_relations.remove` ; `workitem_relation` delete (`is_dependency=false`)                                           |
| GET       | `api/v1/workspaces/<slug>/work-item-relation-definitions/`             | `client.work_item_relation_definitions.list` : liste vide (pas de types personnalisés)                                   |
| GET, POST | `api/v2/workspaces/<slug>/projects/<id>/work-items/<id>/dependencies/` | `client.v2.workspaces.projects.work_items.dependencies.list/create`                                                      |
| DELETE    | `api/v2/…/work-items/<id>/dependencies/<id de l'autre>/`               | `…dependencies.delete`                                                                                                   |
| POST      | `api/v2/workspaces/<slug>/projects/<id>/work-items/bulk-update/`       | `…work_items.bulk_update` : `{"items": [{"id": …, champs}], "all_or_none": false}`                                       |
| POST      | `api/v2/…/work-items/bulk-delete/`                                     | `…work_items.bulk_delete` : `{"ids": [...], "all_or_none": false}`                                                       |

v2 : réponse `BulkWriteResponse` (toujours 200, une ligne `updated`/`deleted` ou `failed` avec `code` et `detail` par élément ; 409 problem+json si `all_or_none` échoue) ; au plus 50 éléments (`BULK_MAX_ITEMS` du SDK). Champs v2 acceptés par ligne : ceux de `UpdateWorkItem` désignés par identifiant (`name`, `state_id`, `priority`, `assignee_ids`, `label_ids`, `module_ids`, `cycle_id`, `parent_id`, `start_date`, `target_date`, `estimate_point_id`), les listes **remplacent** (comme un PATCH) ; les clés « lisibles » (`state`, `labels`, `assignees`, `type`…) et `custom_fields` sont refusées par ligne. Erreurs v2 en `application/problem+json`.

Dépendances (v1 et v2) : `relation_type` vu depuis la tâche de l'URL (`blocking`, `blocked_by`, `start_before`, `start_after`, `finish_before`, `finish_after`) ; enregistrées comme les relations de Plane (visibles dans le détail de la tâche).

## MCP

| Besoin                                            | Outil                                                                  | Actions                                                                                                |
| ------------------------------------------------- | ---------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| Lister, créer, supprimer une dépendance           | **`workitem_relation` (officiel)**                                     | `list`, `create` (`relation_type`), `delete` (`is_dependency`), `list_definitions` — sans modification |
| Modifier, archiver, supprimer des tâches en masse | `plus_work` (`plane_mcp/plus/plus_work.py`, outil regroupé des tâches) | `bulk_update` (`changes`, `add`, `remove` en JSON, `all_or_none`), `bulk_archive`, `bulk_delete`       |
| Dépendances d'un projet et conflits de dates      | `plus_work`                                                            | `dependency_graph` (`conflicts_only`)                                                                  |

Essais faits contre un serveur plane-plus d'essai (conteneur de test du lot 5, `seed_demo`, clé d'API) : `workitem_relation` list, list_definitions, create, create refusé (boucle, message en français), delete ; `plus_work` `dependency_graph`, `bulk_update`, `bulk_archive` ; et le SDK lui-même : v2 `dependencies.list/create/delete`, `work_items.bulk_update` (ligne refusée lue comme `BulkRowFailure`, `all_or_none` lu comme `PlaneAPIError` 409), v1 `dependencies.list`, `custom_relations.list`.

Commandes pour l'orchestrateur (instance locale, données de démonstration chargées ; `S` = `gantt_project_id`, `A` = `bulk_project_id`, les tâches dans `gantt_issue_ids` et `bulk_issue_ids`) :

```bash
cd ~/apps/plane-plus-mcp
export PLANE_API_KEY=<clé> PLANE_BASE_URL=http://localhost:8000 PLANE_WORKSPACE_SLUG=demo
S=<gantt_project_id> A=<bulk_project_id> REC=<gantt_issue_ids.Recette> MAQ=<gantt_issue_ids.Maquette> CONT=<gantt_issue_ids.Contenus>
uv run python scripts/plus_smoke.py workitem_relation "{\"action\":\"list\",\"project_id\":\"$S\",\"workitem_id\":\"$REC\"}"
uv run python scripts/plus_smoke.py workitem_relation '{"action":"list_definitions"}'
uv run python scripts/plus_smoke.py workitem_relation "{\"action\":\"create\",\"project_id\":\"$S\",\"workitem_id\":\"$MAQ\",\"workitem_ids\":[\"$CONT\"],\"relation_type\":\"blocking\"}"
uv run python scripts/plus_smoke.py workitem_relation "{\"action\":\"delete\",\"project_id\":\"$S\",\"workitem_id\":\"$MAQ\",\"related_workitem_id\":\"$CONT\",\"is_dependency\":true}"
uv run python scripts/plus_smoke.py plus_work "{\"action\":\"dependency_graph\",\"project_id\":\"$S\",\"conflicts_only\":true}"
uv run python scripts/plus_smoke.py plus_work "{\"action\":\"bulk_update\",\"project_id\":\"$A\",\"workitem_ids\":\"<id1>,<id2>\",\"changes\":\"{\\\"priority\\\":\\\"high\\\"}\",\"add\":\"{\\\"label_ids\\\":[\\\"<id du libellé Front>\\\"]}\"}"
uv run python scripts/plus_smoke.py plus_work "{\"action\":\"bulk_archive\",\"project_id\":\"$A\",\"workitem_ids\":\"<id d'une tâche terminée>\"}"
uv run python scripts/plus_smoke.py plus_work "{\"action\":\"bulk_delete\",\"project_id\":\"$A\",\"workitem_ids\":\"<id>\"}"
```

## Données de démonstration

`plane_plus/bulk/demo.py:run(user, workspace, projects)` (idempotent) :

- donne une couleur aux états des deux projets qui n'en ont pas (sans couleur, les barres du Gantt de Plane sont invisibles ; `seed_demo` crée ses états sans couleur) ;
- Application mobile : libellés « Front », « Back », « Demande client » et module « Paiements », pour essayer les modifications en masse sur les tâches existantes ;
- Site vitrine : planning daté autour d'aujourd'hui (Maquette, Intégration, Contenus, Recette, Mise en ligne) relié par quatre dépendances, dont **une non respectée** (la Recette commence avant la fin de l'Intégration qui la bloque).

Renvoie : `bulk_workspace_slug`, `bulk_project_id`, `bulk_issue_ids` (les 4 premières tâches de l'Application mobile), `bulk_module_id`, `gantt_project_id`, `gantt_conflict_issue_id` (Recette), `gantt_issue_ids` (nom → id).

Le nom de l'application est bien `plane_plus.bulk` (clé `LOT_APPS[5]` de `run_all.py`).

Scénario de captures : `docs/plane-plus/scenarios/lot-5.py` (7 captures : sélection dans la liste, composition des changements, confirmation d'archivage, tableur, flèches du Gantt, explication d'une dépendance non respectée, tracé d'une dépendance). Il **n'enregistre rien** : toute écriture vers l'API (y compris le choix de la disposition, que Plane enregistre) est interceptée et reçoit une réponse vide ; les changements sont composés sans être appliqués, les confirmations annulées, et le tracé est lâché hors des barres. Chaque ligne est centrée avant d'être cochée : en bas de liste, la ligne collante « Nouvel élément de travail » recouvre la dernière tâche (cause de l'échec sur l'instance fusionnée, où les récurrences du lot 2 allongent la liste).

## Vérifications faites

- Tests `plane_plus` : voir le bloc de fin ; dont 37 tests `test_bulk.py` : chaque propriété (état, priorité, libellés et responsables en ajout / retrait / remplacement, cycle ajouté / déplacé / retiré, modules, dates, parente, estimation), activité de Plane réellement écrite pour chaque tâche (tâche de fond exécutée), refus métier, tout ou rien, archivage, suppression (règle de l'auteur), droits (admin, membre, invité, non-membre, autre espace), clé d'API, route du front de Plane, dépendances (enregistrement, conflits de dates, boucles, doublons), requêtes exactes du SDK v1 et v2 validées par ses modèles pydantic (recopiés), données de démonstration.
- Suite complète de Plane avec les extensions activées (core, cycles, worklogs, exports, wiki, bulk) : 2015 passés, aucune erreur.
- Essai réel du SDK et des outils MCP contre un serveur d'essai (voir « MCP »).
- **Essai de l'interface** sur une instance isolée (conteneur de test du lot 5 : `runserver` + worker Celery, `seed_demo` ; front Vite sur le port 3015) : le scénario `scenarios/lot-5.py` passe en entier (7 captures, aussi sur l'instance fusionnée des lots 1 à 6 par `run_all.py`) ; à la main au navigateur : archivage de deux tâches dont une refusée (motif affiché, l'autre archivée et sortie de la sélection), tâche parente posée sur deux tâches (activité « parent » écrite), suppression d'une tâche (activité « deleted »).
- Front : types (`check:types` sur la branche rebasée sur `plus`), oxlint, oxfmt.

## Limites connues

- **Textes en français uniquement**, comme les autres lots ; les libellés de l'activité restent ceux de Plane (en anglais).
- **La barre agit projet par projet** : dans une vue qui mélange plusieurs projets, seuls la priorité, les dates, l'archivage et la suppression sont proposés (les états, libellés, cycles… sont propres à chaque projet).
- **Le Gantt ne dessine que les barres datées et affichées** : une dépendance vers une tâche d'un autre projet, sans dates ou pas encore chargée (pagination du Gantt) n'a pas de flèche ; elle reste dans l'API (`dependency_graph`).
- **Tirer une dépendance crée toujours « bloque »** ; « commence avant » et « finit avant » se créent par l'API ou le MCP (l'écran de relations de Plane open source ne les propose pas).
- **Pas de décalage automatique des tâches suivantes** quand on déplace une barre : la dépendance non respectée est signalée, à chacun de décaler.
- **Pas de relations personnalisées** (types définis par l'espace) : `work-item-relation-definitions` est vide, la création d'une relation personnalisée est refusée avec une explication.
- Le magasin du détail d'une tâche déjà ouverte n'est pas rafraîchi quand on crée une dépendance depuis le Gantt (il l'est en rouvrant la tâche).
