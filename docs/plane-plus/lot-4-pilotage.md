# Lot 4 : pilotage des projets

Fait le 03/12/2026 sur la branche `lot-4` (Plane v1.5.1). Application serveur `plane_plus.pilotage`, front dans `apps/web/plus/pilotage/`, outil MCP `plus_project`.

## Ce que fait chaque fonctionnalité

| #    | Fonctionnalité           | Où la trouver                                                                                                 | Comportement                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| ---- | ------------------------ | ------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1.15 | États de projet          | Liste des projets (pastille sur chaque carte, bouton « État ») ; vue d'ensemble du projet (Propriétés > État) | Chaque projet a un état choisi parmi ceux de l'espace. À la première consultation, l'espace reçoit cinq états : Planifié, **En cours** (par défaut), En pause, Terminé, Annulé. Les administrateurs de l'espace les renomment, recolorent, en ajoutent (« Gérer les états » dans le filtre), changent l'état par défaut. Chaque état appartient à un groupe fixe (planned, started, paused, completed, cancelled) qui dit ce qu'il veut dire. Un projet sans état choisi est dans l'état par défaut ; supprimer un état y renvoie ses projets. Le bouton « État » filtre la liste des projets (plusieurs états cochés possibles). |
| 1.12 | Vue d'ensemble du projet | Navigation du projet > **Vue d'ensemble** (`/<espace>/projects/<projet>/overview`), barre latérale et onglets | Une page : état, santé (statut de la dernière mise à jour du projet), responsable, date de début et date cible (modifiables par un administrateur du projet), avancement des tâches par groupe d'état (tâches annulées exclues du pourcentage), cycle en cours (ou prochain cycle) avec son avancement, modules par statut, jalons, fil des mises à jour, membres et leur rôle.                                                                                                                                                                                                                                                   |
| 1.13 | Vue d'ensemble du module | Menu « … » d'un module > **Vue d'ensemble** (`…/modules/<module>/overview`)                                   | Statut, santé (dernière mise à jour du module), responsable, membres, dates, avancement par groupe d'état, tâches par personne (terminées / total, plus « Sans responsable »), fil des mises à jour du module.                                                                                                                                                                                                                                                                                                                                                                                                                    |
| 1.16 | Mises à jour             | Vue d'ensemble du projet ; vue d'ensemble du module ; menu « … » d'un module ou d'un cycle > **Mises à jour** | Une mise à jour = un statut (**en bonne voie**, **à risque**, **en retard**), un texte, un auteur, une date ; sur le projet, un cycle ou un module. Le fil du projet montre tout (une étiquette signale celles d'un cycle ou d'un module). Commentaires sous chaque mise à jour. L'auteur modifie sa mise à jour (marquée « modifiée ») ; l'auteur ou un administrateur du projet supprime une mise à jour ou un commentaire. Désactivable par projet (`project_updates` de l'API des fonctionnalités).                                                                                                                           |
| 1.17 | Jalons                   | Vue d'ensemble du projet > Jalons                                                                             | Un jalon : nom, date cible, tâches rattachées. Avancement = tâches terminées / tâches non annulées ; « En retard » si la date est passée et le jalon pas atteint ; « Atteint » à 100 %. « Ajouter des tâches » ouvre la recherche de tâches de Plane ; une tâche appartient à **un seul** jalon (la rattacher ailleurs la déplace). Supprimer un jalon ne supprime pas ses tâches.                                                                                                                                                                                                                                                |

## Droits

| Action                                                                    | Qui                                                                           |
| ------------------------------------------------------------------------- | ----------------------------------------------------------------------------- |
| Voir les états de projet, l'état et les dates des projets                 | Membres et invités de l'espace (les projets visibles par la personne)         |
| Créer, modifier, supprimer un état ; choisir l'état par défaut            | Administrateurs de l'espace                                                   |
| Changer l'état et les dates d'un projet ; activer ou non les mises à jour | Administrateurs du projet                                                     |
| Voir les vues d'ensemble, les jalons, les mises à jour                    | Administrateurs et membres du projet (comme les cycles et modules dans Plane) |
| Créer, modifier un jalon ; y rattacher des tâches                         | Administrateurs et membres du projet                                          |
| Supprimer un jalon                                                        | Son auteur, un administrateur du projet                                       |
| Publier une mise à jour, commenter                                        | Administrateurs et membres du projet                                          |
| Modifier une mise à jour                                                  | Son auteur seulement                                                          |
| Supprimer une mise à jour ou un commentaire                               | Son auteur, un administrateur du projet                                       |

Les invités du projet n'ont pas accès à la vue d'ensemble : elle donne des comptes globaux (comme le détail d'un cycle dans Plane).

## Données

| Table                       | Contenu                                                                                                                      |
| --------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| `plus_project_states`       | États de projet d'un espace : nom (unique dans l'espace), couleur, groupe, description, position, par défaut                 |
| `plus_project_pilotage`     | Un par projet (créé au premier enregistrement) : état (vide = état par défaut), date de début, date cible, `updates_enabled` |
| `plus_milestones`           | Jalons : projet, titre, description, date cible, `external_source` / `external_id` (SDK), auteur                             |
| `plus_milestone_work_items` | Rattachement d'une tâche à un jalon (`OneToOne` sur la tâche : un jalon au plus par tâche)                                   |
| `plus_updates`              | Mises à jour : projet, cycle ou module éventuel, statut, texte, auteur, date de modification                                 |
| `plus_update_comments`      | Commentaires d'une mise à jour                                                                                               |

Aucune table de Plane n'est modifiée (le projet de Plane n'a pas de dates : elles sont dans `plus_project_pilotage`). Les comptes de tâches utilisent `Issue.issue_objects` (sans brouillons, archives ni suppressions).

## API

Toutes les routes acceptent la session (front) et la clé d'API `X-API-Key` (API, MCP). Erreurs métier : 400 `{"error": "message en français"}` ; objet introuvable : 404.

### Compatibles SDK `plane-sdk` 0.3.3 (API v1) — `public_urls.py`

Plane open source ne sert aucun de ces chemins. Ils suivent exactement `plane/api/workspace_project_states.py`, `plane/api/milestones.py` et `plane/api/projects.py` (`get_features`, `update_features`), et leurs modèles pydantic `WorkspaceProjectState`, `Milestone`, `MilestoneWorkItem`, `PaginatedMilestoneResponse`, `PaginatedMilestoneWorkItemResponse`, `ProjectFeature`.

| Méthode              | Chemin (`/api/v1/workspaces/<slug>/…`)              | Droits / effet                                                                                                                                                                                                                                                    |
| -------------------- | --------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| GET / POST           | `project-states/`                                   | Liste (tableau, avec `project_count`) / crée `{"name", "group"?, "color"?, "default"?, "description"?, "sequence"?}` (admin de l'espace)                                                                                                                          |
| GET / PATCH / DELETE | `project-states/<state_id>/`                        | PATCH : mêmes champs (`"default": true` en fait l'état par défaut). DELETE refusé pour l'état par défaut                                                                                                                                                          |
| GET / PATCH          | `projects/<project_id>/features/`                   | `{cycles, modules, views, pages, intakes, project_updates, epics…}` ; PATCH (admin du projet) : `{"project_updates": false}` désactive les mises à jour. `epics`, `work_item_types`, `workflows`, `parallel_cycles` : toujours `false` (400 si on demande `true`) |
| GET / POST           | `projects/<project_id>/milestones/`                 | Jalons paginés (`results`, `next_cursor`…) / crée `{"title", "target_date"?: "AAAA-MM-JJ", "external_source"?, "external_id"?}` (+ `description`)                                                                                                                 |
| GET / PATCH / DELETE | `projects/<project_id>/milestones/<milestone_id>/`  | Réponse : champs du SDK + `progress` (`backlog`…`cancelled`, `total`, `percent`), `is_overdue`, `description`, `project`                                                                                                                                          |
| GET / POST / DELETE  | `projects/<project_id>/milestones/<id>/work-items/` | Tâches paginées `{id, issue, milestone, name, sequence_id, …}` / rattache / détache : corps `{"issues": ["<id>", …]}`                                                                                                                                             |

### Propres à plane-plus — `api/plus/pilotage/workspaces/<slug>/…`

| Méthode              | Chemin                                                             | Rôle                                                                                                                                                           |
| -------------------- | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| GET / POST, …        | `project-states/`, `project-states/<id>/`                          | Mêmes vues que les routes v1                                                                                                                                   |
| GET                  | `projects-pilotage/?state_id=&group=`                              | État et dates de chaque projet visible : `[{project_id, state_id, state, start_date, target_date, updates_enabled}]`                                           |
| GET / PATCH          | `projects/<id>/pilotage/`                                          | État et dates d'un projet. PATCH (admin du projet) : `{"state_id", "start_date", "target_date", "updates_enabled"}` (`null` ou `""` efface)                    |
| GET / PATCH          | `projects/<id>/features/`                                          | Comme v1                                                                                                                                                       |
| GET                  | `projects/<id>/overview/`                                          | `{project, lead, pilotage, health, progress, cycle, modules, milestones, latest_updates, members}`                                                             |
| GET                  | `projects/<id>/modules/<module_id>/overview/`                      | `{module, project, lead, member_ids, progress, by_assignee, health, updates_enabled, latest_updates}`                                                          |
| …                    | `projects/<id>/milestones/…`                                       | Mêmes vues que les routes v1                                                                                                                                   |
| GET / POST           | `projects/<id>/updates/?cycle_id=&module_id=&scope=project&limit=` | Fil (le plus récent d'abord, 50 par défaut, 200 au plus) / publie `{"status": "on_track"\|"at_risk"\|"off_track", "description", "cycle_id"? ou "module_id"?}` |
| GET / PATCH / DELETE | `projects/<id>/updates/<update_id>/`                               | PATCH (auteur) : `{"status"?, "description"?}`                                                                                                                 |
| GET / POST           | `projects/<id>/updates/<update_id>/comments/`                      | Commentaires / ajoute `{"description"}`                                                                                                                        |
| DELETE               | `projects/<id>/updates/<update_id>/comments/<id>/`                 | Auteur ou admin du projet                                                                                                                                      |

## MCP

- **Outil officiel `milestone`** (SDK, sans modification) : `list`, `retrieve`, `create`, `update`, `delete`, `list_workitems`, `manage_workitems`.
- **Outil officiel `project`** (SDK, sans modification) : `get_features` et `update_features` (`project_updates`) — les autres actions de cet outil sont celles de Plane.
- **Outil `plus_project`** (`plane_mcp/plus/plus_project.py`) : `states`, `state_create`, `state_update`, `state_delete`, `projects`, `project_set`, `overview` (projet, ou module avec `module_id`), `updates`, `update_post`, `update_edit`, `update_delete`, `comments`, `comment_add`, `comment_delete`. Le lot 9 y ajoutera ses actions (demandes entrantes, clients).

Commandes d'essai (dans `~/apps/plane-plus-mcp-wt/lot-4`, instance locale avec la démo ; `<projet>` = « Application mobile ») :

```bash
export PLANE_API_KEY=<clé> PLANE_BASE_URL=http://localhost:8000 PLANE_WORKSPACE_SLUG=demo
uv run python scripts/plus_smoke.py plus_project '{"action": "states"}'
uv run python scripts/plus_smoke.py plus_project '{"action": "state_create", "name": "En recette", "group": "started", "color": "#8b5cf6"}'
uv run python scripts/plus_smoke.py plus_project '{"action": "state_update", "state_id": "<id>", "name": "En recette client"}'
uv run python scripts/plus_smoke.py plus_project '{"action": "projects", "group": "started"}'
uv run python scripts/plus_smoke.py plus_project '{"action": "project_set", "project_id": "<projet>", "state_id": "<id>", "target_date": "2027-03-31"}'
uv run python scripts/plus_smoke.py plus_project '{"action": "overview", "project_id": "<projet>"}'
uv run python scripts/plus_smoke.py plus_project '{"action": "overview", "project_id": "<projet>", "module_id": "<module Paiement>"}'
uv run python scripts/plus_smoke.py plus_project '{"action": "update_post", "project_id": "<projet>", "status": "at_risk", "text": "Essai MCP"}'
uv run python scripts/plus_smoke.py plus_project '{"action": "updates", "project_id": "<projet>"}'
uv run python scripts/plus_smoke.py plus_project '{"action": "update_edit", "project_id": "<projet>", "update_id": "<id>", "status": "on_track"}'
uv run python scripts/plus_smoke.py plus_project '{"action": "comment_add", "project_id": "<projet>", "update_id": "<id>", "text": "Vu"}'
uv run python scripts/plus_smoke.py plus_project '{"action": "comments", "project_id": "<projet>", "update_id": "<id>"}'
uv run python scripts/plus_smoke.py plus_project '{"action": "comment_delete", "project_id": "<projet>", "update_id": "<id>", "comment_id": "<id>"}'
uv run python scripts/plus_smoke.py plus_project '{"action": "update_delete", "project_id": "<projet>", "update_id": "<id>"}'
uv run python scripts/plus_smoke.py plus_project '{"action": "state_delete", "state_id": "<id En recette>"}'
uv run python scripts/plus_smoke.py milestone '{"action": "create", "project_id": "<projet>", "title": "Jalon MCP", "target_date": "2027-01-15"}'
uv run python scripts/plus_smoke.py milestone '{"action": "list", "project_id": "<projet>"}'
uv run python scripts/plus_smoke.py milestone '{"action": "manage_workitems", "project_id": "<projet>", "milestone_id": "<id>", "add_ids": "<tâche1>,<tâche2>"}'
uv run python scripts/plus_smoke.py milestone '{"action": "list_workitems", "project_id": "<projet>", "milestone_id": "<id>"}'
uv run python scripts/plus_smoke.py milestone '{"action": "update", "project_id": "<projet>", "milestone_id": "<id>", "title": "Jalon MCP 2"}'
uv run python scripts/plus_smoke.py milestone '{"action": "manage_workitems", "project_id": "<projet>", "milestone_id": "<id>", "remove_ids": "<tâche1>"}'
uv run python scripts/plus_smoke.py milestone '{"action": "delete", "project_id": "<projet>", "milestone_id": "<id>"}'
uv run python scripts/plus_smoke.py project '{"action": "get_features", "project_id": "<projet>"}'
uv run python scripts/plus_smoke.py project '{"action": "update_features", "project_id": "<projet>", "project_updates": true}'
```

Aucune modification du code officiel du MCP pour ce lot.

## Accroches dans le code de Plane

| Fichier                                                                                                                                          | Ce qui change                                                                                                                                                                         | Pourquoi                                                                  |
| ------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| `apps/web/app/routes/extended.ts`                                                                                                                | Routes `:workspaceSlug/projects/:projectId/overview` et `…/modules/:moduleId/overview` sous le layout du projet                                                                       | 1.12, 1.13                                                                |
| `apps/web/app/(all)/[workspaceSlug]/(projects)/projects/(detail)/[projectId]/overview/` (2 fichiers nouveaux)                                    | `layout.tsx` (en-tête) et `page.tsx` qui affichent `plus/pilotage/`                                                                                                                   | 1.12                                                                      |
| `apps/web/app/(all)/[workspaceSlug]/(projects)/projects/(detail)/[projectId]/modules/(plus-overview)/[moduleId]/overview/` (2 fichiers nouveaux) | Idem pour le module (groupe `(plus-overview)` : pas le layout du détail d'un module)                                                                                                  | 1.13                                                                      |
| `apps/web/components/navigation/use-navigation-items.ts`                                                                                         | `...plusProjectNavigationItems()` en tête des onglets du projet (+ import)                                                                                                            | Entrée « Vue d'ensemble » (navigation en onglets)                         |
| `apps/web/components/workspace/sidebar/project-navigation.tsx`                                                                                   | Idem dans la barre latérale (+ import) ; 3 `oxlint-disable-next-line` sur des lignes de Plane (`no-shadow`, `no-array-sort`) que le lint du commit refusait                           | Entrée « Vue d'ensemble » (barre latérale)                                |
| `apps/web/components/project/card.tsx`                                                                                                           | `<PlusProjectStateBadge />` sous l'identifiant du projet (+ import)                                                                                                                   | 1.15 : état visible dans la liste des projets                             |
| `apps/web/components/project/card-list.tsx`                                                                                                      | `filteredProjectIds` passe par `usePlusFilteredProjectIds` (+ import)                                                                                                                 | 1.15 : filtre par état                                                    |
| `apps/web/components/project/header.tsx`                                                                                                         | `<PlusProjectStateFilter />` après les filtres de Plane (+ import)                                                                                                                    | 1.15 : bouton « État » et gestion des états                               |
| `apps/web/components/common/quick-actions-helper.tsx`                                                                                            | `useModuleMenuItems` ajoute les éléments et fenêtres de `usePlusModuleMenuItems` ; `useCycleMenuItems` ceux de `usePlusCycleUpdatesMenuItems` (fenêtres réunies avec celles du lot 1) | 1.13, 1.16 : « Vue d'ensemble » et « Mises à jour » des modules et cycles |

Aucune accroche côté serveur : `PLANE_EXTRA_APPS` doit contenir `plane_plus.pilotage` (API ; pas de tâche planifiée, donc rien à faire pour le worker et le beat).

**Point d'accroche « version payante » utilisé** : `app/routes/extended.ts` et les menus `{items, modals}` de `quick-actions-helper.tsx`. Plane v1.5.1 ne laisse pas d'écran « à payer » pour ces fonctionnalités (seul vestige : `openCollapsibleSection = ["milestones"]` dans `store/project/project.store.ts`, inutilisé).

## Données de démonstration

`plane_plus/pilotage/demo.py:run(user, workspace, projects)` (relançable sans doublon ; `projects` = [Application mobile, Site vitrine] de `seed_demo`) :

- Application mobile : **En cours**, du J-40 au J+45 ; Site vitrine : **Planifié**, du J+7 au J+90 ; responsable = le compte de démo si le projet n'en a pas ;
- jalons de l'application : **Bêta privée** (J-4, 1 tâche sur 2 terminée → en retard), **Version 1.0** (J+20, 5 tâches du Sprint 12), **Lancement public** (J+45, vide) ;
- module **Paiement** (en cours, 3 tâches, une assignée) ;
- mises à jour : projet (en bonne voie il y a 12 jours ; **à risque** il y a 2 jours, avec un commentaire de Camille Martin si la démo du lot 6 l'a créée, sinon du compte de démo), Sprint 12 (en bonne voie), module Paiement (**en retard**).

Elle renvoie `project_id`, `site_project_id`, `module_id`, `milestone_beta`, `milestone_v1`, `update_at_risk`, `module_update`, `cycle_id`, utilisés par `docs/plane-plus/scenarios/lot-4.py` (6 captures, plus une 7ᵉ — menu « … » d'un module — prise si le menu s'ouvre).

## Vérifications faites

- 33 tests `plane_plus/tests/test_pilotage.py` (289 avec les lots 1, 2, 3 et 6 après rebase sur `plus`) : états (création à la première lecture, personnalisation, état par défaut, suppression, autre espace), état et dates d'un projet, filtre, jalons (avancement, une tâche = un jalon, tâche d'un autre projet, retard), mises à jour (portée projet / cycle / module, désactivation, auteur, administrateur), commentaires, vues d'ensemble, droits (administrateur, membre, invité, non-membre, autre espace), accès par clé d'API, données de démonstration relançables, et chaque route compatible SDK validée avec les modèles pydantic du SDK (`tests/sdk_models_pilotage.py`, recopiés de plane-sdk 0.3.3).
- Suite complète de Plane avec `plane_plus.core,plane_plus.cycles,plane_plus.wiki,plane_plus.templates,plane_plus.worklogs,plane_plus.exports,plane_plus.pilotage` : 2080 passés (aucune erreur de nettoyage `plus_cycle_transfer_logs`).
- `migrations_lockfile.txt` de Plane inchangé.
- Front : `oxlint plus` et `oxfmt --check plus` sans remarque. `check:types` : aucune erreur dans le code du lot 4 ; 2 erreurs déjà présentes dans `plus/wiki/home.tsx` (lot 6 : `toReversed`, paramètre `page` sans type), non corrigées ici.
- MCP : `ruff` et `uv run pytest -q` (1737 passés, avec `plus_work` des lots 2 et 3).

**Pas d'essai dans l'application locale** (pile `plane-plus-dev` réservée à l'orchestrateur) : le scénario `docs/plane-plus/scenarios/lot-4.py` fait le parcours.

## Limites connues

- **Textes en français uniquement**, comme aux lots 1 et 6.
- **Jalons absents du Gantt** : Plane CE n'a pas de point d'extension dans sa vue chronologique ; les jalons sont dans la vue d'ensemble seulement.
- **Texte brut** pour les mises à jour et les commentaires (pas l'éditeur riche de Plane, ni mentions, ni réactions).
- **Pas de notification** à la publication d'une mise à jour.
- **Le choix de l'état d'un projet** se fait dans sa vue d'ensemble, pas depuis la carte de la liste (la carte est un lien).
- **Le filtre par état** n'est pas enregistré dans les filtres de Plane (il se perd au rechargement de la page).
- **Pas de vue d'ensemble pour les invités** du projet (voir « Droits »).
- **Le front ne vérifie pas que l'extension est activée côté serveur** (voir `PATCHES.md`).
