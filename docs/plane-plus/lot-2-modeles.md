# Lot 2 : modèles et récurrence

Fait le 03/12/2026 sur la branche `lot-2` (Plane v1.5.1). Application serveur `plane_plus.templates`, front dans `apps/web/plus/templates/`, actions MCP dans l'outil regroupé `plus_work`.

Un seul moteur : **instantané → création**. Un modèle contient un `template_data` ; le même code crée la tâche, la page ou le projet, que la demande vienne du front, de l'API, du MCP ou de la tâche planifiée des récurrences.

## Ce que fait chaque fonctionnalité

| #    | Fonctionnalité     | Où la trouver                                                                                                                                                         | Comportement                                                                                                                                                                                                                                                                                                                                                                                            |
| ---- | ------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 2.5  | Modèles de tâches  | Réglages du projet > Modèles ; Réglages de l'espace > Modèles ; fenêtre « Nouvelle tâche » (liste « Modèle ») ; menu « … » d'une tâche > « Enregistrer comme modèle » | Un modèle reprend titre, description, priorité, état, libellés, responsables, estimation, modules et sous-tâches (un niveau). Dans la fenêtre de Plane, choisir un modèle remplit le formulaire ; à l'enregistrement, ses sous-tâches sont créées sous la nouvelle tâche. Les modèles de l'espace sont proposés dans tous les projets (état et libellés désignés par leur nom).                         |
| 2.6  | Modèles de projets | Réglages de l'espace > Modèles (« Enregistrer un projet comme modèle », « Utiliser ») ; fenêtre « Nouveau projet » (« Créer depuis un modèle »)                       | Le projet est créé comme par Plane (créateur et chef de projet administrateurs), puis reçoit les états du modèle (et l'état de triage de Plane), les libellés (avec leurs parents), les fonctions activées, la visibilité, le fuseau, les modules, les tâches et les pages de départ. Sans états dans le modèle, il reçoit ceux de Plane.                                                               |
| 4.3  | Modèles de pages   | Réglages du projet > Modèles ; Réglages de l'espace > Modèles ; liste des pages > « Depuis un modèle » ; menu « … » d'une page > « Enregistrer comme modèle »         | La page est créée avec le titre, le contenu et l'accès (publique ou privée) du modèle, puis s'ouvre. Le contenu est converti au premier affichage par le serveur temps réel de Plane (`live`), comme pour une page créée par l'API.                                                                                                                                                                     |
| 1.18 | Tâches récurrentes | Réglages du projet > Tâches récurrentes ; menu « … » d'une tâche > « Répéter cette tâche »                                                                            | Un contenu de tâche (saisi ou repris d'un modèle) + un calendrier : quotidien, hebdomadaire (jours choisis), mensuel (jour du mois, ramené au dernier jour pour les mois courts), tous les N jours / semaines / mois, avec une fin éventuelle (date ou nombre de fois) et une échéance éventuelle (N jours après). `{date}` dans le titre devient la date de l'occurrence. Pause, reprise, suppression. |

Choix faits :

- **Le contenu riche se saisit dans Plane, pas dans le formulaire du modèle.** Les fenêtres de modèle proposent un texte simple (un paragraphe par ligne) ; pour un modèle mis en forme, on part d'une tâche ou d'une page existante (« Enregistrer comme modèle »). Un contenu riche déjà enregistré n'est pas touché tant que le champ n'est pas modifié.
- **Une référence disparue est ignorée, pas bloquante** : un modèle dont l'état, un libellé ou un responsable n'existe plus crée quand même la tâche (état par défaut du projet, sans le libellé ou la personne). Un modèle ancien reste utilisable.
- **Les modèles de projets n'existent qu'au niveau de l'espace** (comme dans le SDK : un modèle de projet crée des projets).
- **« Créer » une tâche récurrente crée tout de suite la tâche du jour** si la première occurrence est aujourd'hui, au lieu d'attendre l'heure suivante.
- **Rattrapage** : si le serveur a été arrêté plusieurs jours, seule l'occurrence la plus récente crée une tâche ; les autres sont notées « sautées » (pas d'avalanche de tâches en retard).
- **Auteur des tâches récurrentes** : la personne qui a enregistré la récurrence en dernier. Si elle n'est plus membre du projet, la récurrence se met en pause (jamais de tâche au nom d'un ancien membre) ; la réenregistrer la relance au nom de la personne qui le fait.

## Droits

| Action                                                                                              | Rôles                                        |
| --------------------------------------------------------------------------------------------------- | -------------------------------------------- |
| Voir et utiliser les modèles d'un projet (et ceux de l'espace)                                      | Administrateur, membre du projet             |
| Créer, modifier, supprimer les modèles d'un projet ; enregistrer une tâche ou une page comme modèle | Administrateur du projet                     |
| Voir les modèles de l'espace ; créer un projet depuis un modèle                                     | Administrateur, membre de l'espace           |
| Créer, modifier, supprimer les modèles de l'espace                                                  | Administrateur de l'espace                   |
| Enregistrer un projet comme modèle                                                                  | Administrateur de l'espace, membre du projet |
| Voir, créer, modifier, mettre en pause, supprimer les tâches récurrentes                            | Administrateur, membre du projet             |

Les invités n'ont accès à rien de ce lot (ils ne créent pas de tâches dans Plane). Une page privée ne peut être enregistrée comme modèle que par son auteur. Dans la vue large de l'espace (modèles des projets compris), on ne voit que les modèles des projets dont on est membre.

## Tâche planifiée

`plane_plus.templates.tasks.run_recurrences`, à la 10ᵉ minute de chaque heure, inscrite dans `django_celery_beat` par `migrate` (signal `post_migrate`). Une occurrence est due quand sa date est arrivée **dans le fuseau du projet**. Création idempotente : verrou de ligne sur la récurrence pendant le traitement et contrainte d'unicité `(récurrence, date)` en base ; relancer la tâche ne crée jamais deux fois la même occurrence. Une erreur sur une récurrence est journalisée (`plane.plus.templates`) et n'empêche pas de traiter les autres ; la récurrence est retentée l'heure suivante. Le worker et le beat doivent avoir `PLANE_EXTRA_APPS` avec `plane_plus.templates`.

## Données

| Table                         | Contenu                                                                                                      |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------ |
| `plus_templates`              | Modèles : type (`work_item`, `page`, `project`), espace, projet (vide = modèle de l'espace), `template_data` |
| `plus_recurrences`            | Tâches récurrentes : calendrier, contenu (`template_data` au format d'un modèle de tâche), prochaine date    |
| `plus_recurrence_occurrences` | Une ligne par date traitée (tâche créée ou occurrence sautée) ; unique par récurrence et date                |

Aucune table de Plane n'est modifiée. Les tâches, pages et projets sont créés par les sérialiseurs de Plane (numérotation, contrôles, nettoyage du HTML) et ses tâches d'activité.

Format de `template_data` (détail dans `plane_plus/templates/services.py`) :

- **tâche** : `name`, `description_html`, `priority` (`urgent`, `high`, `medium`, `low`, `none`), `state`, `labels`, `assignees`, `estimate_point`, `modules`, `sub_work_items` (liste au même format). Références par identifiant ou par nom (adresse électronique pour les responsables) ;
- **page** : `name`, `description_html`, `access` (0 publique, 1 privée), `logo_props` ;
- **projet** : `network` (0 privé, 2 public), `timezone`, `archive_in`, `close_in`, `cycle_view`, `module_view`, `issue_views_view`, `page_view`, `intake_view`, `guest_view_all_features`, `states` (`name`, `group`, `color`, `default`), `labels` (`name`, `color`, `parent`), `modules` (`name`, `description`), `work_items` (format tâche, état et libellés par nom), `pages` (format page).

La modification (`PATCH`) **fusionne** `template_data` clé par clé (une clé à `null` est retirée) : c'est le comportement qu'attend l'outil MCP officiel.

## API

Toutes les routes acceptent la session (front) et la clé d'API (`X-API-Key`). Erreurs métier : 400 `{"error": "message en français"}` ; pour la création de projet, les codes de Plane sont joints (`"name": ["PROJECT_NAME_ALREADY_EXIST"]`) pour que le formulaire de Plane les reconnaisse.

### Routes compatibles SDK `plane-sdk` 0.3.3 (`public_urls.py`, montées à la racine)

Plane open source ne sert aucun de ces chemins.

| Méthode                        | Chemin                                                                                               | SDK                                                          | Droits                                     |
| ------------------------------ | ---------------------------------------------------------------------------------------------------- | ------------------------------------------------------------ | ------------------------------------------ |
| GET, POST                      | `api/v1/workspaces/{slug}/workitems/templates/`                                                      | `workspace_templates.work_items` (liste = vue large)         | lecture : membre ; écriture : admin espace |
| GET, PATCH, DELETE             | `api/v1/workspaces/{slug}/workitems/templates/{id}/`                                                 | idem                                                         | idem                                       |
| GET, POST / GET, PATCH, DELETE | `api/v1/workspaces/{slug}/pages/templates/` et `…/{id}/`                                             | `workspace_templates.pages`                                  | idem                                       |
| GET, POST / GET, PATCH, DELETE | `api/v1/workspaces/{slug}/projects/templates/` et `…/{id}/`                                          | `workspace_templates.projects`                               | idem                                       |
| GET, POST / GET, PATCH, DELETE | `api/v1/workspaces/{slug}/projects/{project_id}/workitems/templates/` et `…/{id}` (avec ou sans `/`) | `project_templates.work_item_templates`                      | lecture : membre ; écriture : admin projet |
| GET, POST / GET, PATCH, DELETE | `api/v1/workspaces/{slug}/projects/{project_id}/pages/templates/` et `…/{id}/`                       | `project_templates.page_templates`                           | idem                                       |
| GET, POST / GET, PATCH, DELETE | `api/v2/workspaces/{slug}/work-item-templates/` et `…/{id}/`                                         | `v2.workspaces.work_item_templates` (enveloppe `OffsetPage`) | lecture : membre ; écriture : admin espace |
| GET, POST / GET, PATCH, DELETE | `api/v2/workspaces/{slug}/projects/{project_id}/work-item-templates/` et `…/{id}/`                   | `v2.workspaces.projects.work_item_templates`                 | lecture : membre ; écriture : admin projet |
| POST                           | `api/v2/workspaces/{slug}/projects/{project_id}/work-item-templates/{id}/use/`                       | `…work_item_templates.use` → `WorkItem` v2 (201)             | membre du projet                           |

Exemple (création v2) : `{"name": "Bogue", "template_data": {"name": "Bogue :", "priority": "high", "state": "En cours"}}`. Liste v2 : `?per_page=`, `?offset=`, `?order_by=name|-name|created_at|…`, `?is_published=true|false`.

### Routes `api/plus/templates/` (front, API, outil `plus_work`)

| Méthode            | Chemin (préfixe `api/plus/templates/workspaces/{slug}/`)        | Rôle                                                                                                                                       | Droits                                     |
| ------------------ | --------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------ | ---------------------------------------------------------- | ------------------------------------------ |
| GET, POST          | `templates/`                                                    | Modèles de l'espace ; `?type=work_item                                                                                                     | page                                       | project`, `?include_projects=1`; création :`template_type` | lecture : membre ; écriture : admin espace |
| GET, PATCH, DELETE | `templates/{id}/`                                               | Un modèle (en lecture, aussi ceux des projets dont on est membre)                                                                          | idem                                       |
| POST               | `templates/{id}/use/`                                           | Tâche ou page (`{"project_id", "name"?}`) ou projet (`{"name", "identifier", "description"?, "network"?, "project_lead"?, "logo_props"?}`) | membre de l'espace (et du projet visé)     |
| GET, POST          | `projects/{project_id}/templates/`                              | Modèles du projet ; `?type=`, `?include_workspace=1`                                                                                       | lecture : membre ; écriture : admin projet |
| GET, PATCH, DELETE | `projects/{project_id}/templates/{id}/`                         | Un modèle du projet (lecture : aussi ceux de l'espace)                                                                                     | idem                                       |
| POST               | `projects/{project_id}/templates/{id}/use/`                     | Crée une tâche (format `WorkItem` v2) ou une page dans le projet ; `{"name"?}`                                                             | membre du projet                           |
| POST               | `projects/{project_id}/templates/{id}/sub-work-items/`          | `{"parent_id"}` : ajoute les sous-tâches du modèle (après la fenêtre de création de Plane)                                                 | membre du projet                           |
| POST               | `projects/{project_id}/work-items/{issue_id}/save-as-template/` | Tâche (et sous-tâches) → modèle du projet ; `{"name"?, "short_description"?}`                                                              | admin projet                               |
| POST               | `projects/{project_id}/pages/{page_id}/save-as-template/`       | Page → modèle du projet                                                                                                                    | admin projet                               |
| POST               | `projects/{project_id}/save-as-template/`                       | Projet → modèle de l'espace ; `{"name"?, "include_work_items"?}`                                                                           | admin espace, membre du projet             |
| GET, POST          | `projects/{project_id}/recurrences/`                            | Tâches récurrentes (voir ci-dessous)                                                                                                       | membre du projet                           |
| GET, PATCH, DELETE | `projects/{project_id}/recurrences/{id}/`                       | Une récurrence ; `{"is_active": false}` la met en pause                                                                                    | membre du projet                           |

Exemple de récurrence : `{"frequency": "weekly", "weekdays": [0, 3], "interval": 1, "start_date": "2027-01-04", "end_date": null, "occurrence_limit": null, "due_in_days": 2, "template_data": {"name": "Revue {date}", "priority": "medium"}}` ou `"template_id": "<modèle de tâche>"` à la place de `template_data`. La réponse donne `summary` (texte en français), `next_date`, `upcoming_dates` (5 prochaines), `last_occurrences` et `created_issue_id` (tâche créée tout de suite si elle était due).

## MCP

- **Gérer les modèles** (lister, créer, modifier, supprimer ; tâches, pages, projets) : outil officiel **`template`**, sans modification. Essayé contre le serveur de la branche (création dans un projet et dans l'espace, fusion de `template_data`, liste large, suppression).
- **Le reste** : actions du lot 2 dans l'outil regroupé **`plus_work`** (`plane_mcp/plus/plus_work.py`, outil des tâches partagé avec les lots 3 et 5) : `template_list`, `template_use` (tâche ou page depuis un modèle), `project_from_template`, `template_save_workitem`, `template_save_page`, `template_save_project`, `recurring_list`, `recurring_create`, `recurring_update`, `recurring_delete`. Vocabulaire du MCP : `kind` vaut `workitem`, `page` ou `project`. `uv run pytest -q` du MCP passe entièrement (1631 tests).

Commandes d'essai (instance locale fusionnée, clé d'API du compte de démonstration) :

```bash
cd ~/apps/plane-plus-mcp
export PLANE_API_KEY=<clé> PLANE_BASE_URL=http://localhost:8000 PLANE_WORKSPACE_SLUG=demo
P=<id du projet APP>   # « templates_project_id » de ids.json
uv run python scripts/plus_smoke.py template '{"action": "list", "kind": "workitem"}'
uv run python scripts/plus_smoke.py template '{"action": "create", "kind": "workitem", "project_id": "'$P'", "name": "Essai MCP", "template_data": "{\"name\": \"Spec\", \"priority\": \"medium\"}"}'
uv run python scripts/plus_smoke.py plus_work '{"action": "template_list", "project_id": "'$P'"}'
uv run python scripts/plus_smoke.py plus_work '{"action": "template_use", "template_id": "<templates_bug_template_id>", "project_id": "'$P'", "name": "Essai depuis le MCP"}'
uv run python scripts/plus_smoke.py plus_work '{"action": "project_from_template", "template_id": "<templates_project_template_id>", "name": "Projet MCP", "identifier": "PMCP"}'
uv run python scripts/plus_smoke.py plus_work '{"action": "template_save_workitem", "project_id": "'$P'", "workitem_id": "<id d une tâche>"}'
uv run python scripts/plus_smoke.py plus_work '{"action": "template_save_project", "project_id": "'$P'", "name": "Copie de APP"}'
uv run python scripts/plus_smoke.py plus_work '{"action": "recurring_create", "project_id": "'$P'", "frequency": "weekly", "weekdays": [0, 3], "start_date": "2027-01-04", "template_data": "{\"name\": \"Sauvegarde {date}\"}"}'
uv run python scripts/plus_smoke.py plus_work '{"action": "recurring_list", "project_id": "'$P'"}'
uv run python scripts/plus_smoke.py plus_work '{"action": "recurring_update", "project_id": "'$P'", "recurrence_id": "<id>", "is_active": false}'
uv run python scripts/plus_smoke.py plus_work '{"action": "recurring_delete", "project_id": "'$P'", "recurrence_id": "<id>"}'
```

Le SDK lui-même (v1 et v2, y compris `use`) a été essayé contre le serveur de la branche : `client.v2.workspaces.projects.work_item_templates.create/list/iterate/retrieve/update/use/delete`, `client.v2.workspaces.work_item_templates`, `client.project_templates.*`, `client.workspace_templates.*`.

## Accroches dans le code de Plane

| Fichier                                                                                               | Ce qui change                                                                                                                                                                                                | Pourquoi                                                                                                                                         |
| ----------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| `apps/web/components/issues/issue-modal/provider.tsx`                                                 | Les emplacements « modèle » du contexte (`workItemTemplateId`, `handleTemplateChange`, `handleCreateSubWorkItem`…) viennent de `usePlusIssueModalTemplates` ; `PlusIssueTemplateProvider` autour des enfants | Plane prévoit ces emplacements et les laisse vides                                                                                               |
| `apps/web/components/issues/issue-modal/form.tsx`                                                     | `<PlusWorkItemTemplateSelect>` à côté du choix du projet (création seulement)                                                                                                                                | Choisir un modèle dans la fenêtre « Nouvelle tâche » (2.5)                                                                                       |
| `apps/web/components/projects/create/root.tsx`                                                        | `<PlusProjectTemplateSelect>` en tête du formulaire ; création par `usePlusProjectTemplate(props.templateId).createProject`                                                                                  | « Créer depuis un modèle » pour un projet (2.6) ; `templateId` est le paramètre prévu par Plane                                                  |
| `apps/web/app/(all)/[workspaceSlug]/(projects)/projects/(detail)/[projectId]/pages/(list)/header.tsx` | `<PlusPageTemplateMenu>` avant « Add page »                                                                                                                                                                  | Créer une page depuis un modèle (4.3)                                                                                                            |
| `apps/web/components/issues/issue-layouts/quick-action-dropdowns/issue-detail.tsx`                    | Ajoute les éléments et la fenêtre de `usePlusWorkItemMenuItems` au menu « … » du détail d'une tâche                                                                                                          | « Enregistrer comme modèle » (2.5) et « Répéter cette tâche » (1.18)                                                                             |
| `apps/web/components/pages/dropdowns/actions.tsx`                                                     | Les éléments de `usePlusPageMenuItems` sont ajoutés après les actions de Plane ; la variable inutilisée `movePageModal` de Plane est écartée (`const [, setMovePageModal]`)                                  | « Enregistrer comme modèle » pour une page (4.3) ; l'avertissement préexistant faisait échouer `oxlint --deny-warnings` du contrôle avant commit |
| `apps/web/components/settings/project/sidebar/item-categories.tsx`                                    | `<PlusProjectSettingsNav>` sous les catégories                                                                                                                                                               | Entrées « Modèles » et « Tâches récurrentes » des réglages du projet                                                                             |
| `apps/web/components/settings/workspace/sidebar/item-categories.tsx`                                  | `<PlusWorkspaceSettingsNav>` sous les catégories                                                                                                                                                             | Entrée « Modèles » des réglages de l'espace                                                                                                      |
| `apps/web/app/routes/extended.ts`                                                                     | Trois routes (`settings/templates`, `settings/projects/:projectId/templates`, `…/recurring`) dont les modules sont dans `apps/web/plus/templates/pages/`                                                     | Point d'extension des routes prévu par Plane (`mergeRoutes`) ; aucune modification de `core.ts`                                                  |

Côté serveur : aucune (application `plane_plus.templates`, routes `api/plus/templates/` et `public_urls.py`).

Côté MCP : aucune modification d'un outil officiel ; `plane_mcp/plus/__init__.py` : `plus_work` ajouté à la ligne d'import et à `PLUS_RESOURCES` ; ligne `plus_work` dans `plane_mcp/plus/README.md`.

Activation : `PLANE_EXTRA_APPS=plane_plus.core,plane_plus.cycles,plane_plus.templates` (api, worker, beat-worker), puis `migrate`.

## Données de démonstration

`plane_plus/templates/demo.py:run(user, workspace, projects)` (idempotent), à appeler depuis `seed_demo` avec `projects = [app, site]` :

- projet « Application mobile » : modèles de tâches « Rapport d'anomalie » (3 sous-tâches) et « Nouvelle fonctionnalité », modèle de page « Compte rendu de réunion » ;
- espace : modèle de tâche « Revue de code », modèle de page « Note de cadrage », modèle de projet « Projet client » (6 états, 3 libellés, 3 modules, 3 tâches et une page de départ) ;
- tâches récurrentes : « Revue hebdomadaire {date} » (chaque lundi, échéance à 2 jours, première occurrence lundi prochain) et « Vérifier les sauvegardes » (chaque jour, quatre tâches déjà créées : les trois jours précédents et aujourd'hui).

Renvoie (clés préfixées `templates_` pour ne pas croiser les autres lots dans `ids.json`) : `templates_workspace_slug`, `templates_project_id`, `templates_work_item_template_ids`, `templates_bug_template_id`, `templates_page_template_ids`, `templates_project_template_id`, `templates_recurrence_ids`, `templates_issue_identifier`.

Ligne à ajouter dans `seed_demo.run()` après la création des projets :

```python
from plane_plus.templates import demo as templates_demo
ids.update(templates_demo.run(user, workspace, [app, site]))
```

Scénario de captures : `docs/plane-plus/scenarios/lot-2.py` (9 captures ; ne modifie pas les données de démonstration). Il clique sur « Add work item » : libellé anglais de Plane, à adapter si l'interface est en français.

## Vérifications faites

- 69 tests `plane_plus/tests/test_templates.py` (calendrier, moteur, récurrences, API, droits admin / membre / invité / non-membre / autre espace, clé d'API, requêtes exactes du SDK v1 et v2 validées avec ses modèles pydantic, données de démonstration) ; 117 tests `plane_plus` en tout ; suite complète de Plane avec `plane_plus.core,plane_plus.cycles,plane_plus.templates` : 1908 passés. Le `migrations_lockfile.txt` de Plane ne change pas.
- SDK `plane-sdk` 0.3.3 et outil MCP officiel `template` essayés contre un serveur lancé depuis la branche ; actions de `plus_work` essayées une par une (création de page et de projet depuis un modèle, récurrence créée, listée, mise en pause, supprimée, projet enregistré comme modèle).
- Front : `check:types`, `oxlint plus`, `oxfmt --check plus`.
- Essai dans le navigateur, front de la branche (`react-router dev`) sur un serveur de la branche chargé avec `seed_demo` et `demo.run` : le scénario de captures passe en entier (9 captures) ; tâche créée depuis « Rapport d'anomalie » par la fenêtre de Plane avec ses 3 sous-tâches ; « Enregistrer comme modèle » et « Répéter cette tâche » depuis le menu d'une tâche ; page créée depuis un modèle et ouverte ; projet « Client Dupont » créé depuis « Projet client » (l'étape suivante de Plane affiche les fonctions du modèle). Aucune erreur JavaScript propre au lot (les erreurs d'hydratation du mode développement apparaissent aussi sur les pages de Plane seules).

## Limites connues

- **Textes en français uniquement**, hors du système de traduction de Plane (comme le lot 1).
- **Pas d'éditeur riche dans les fenêtres de modèle** : texte simple ; le contenu mis en forme vient d'une tâche ou d'une page existante.
- **Pas de propriétés personnalisées ni de types de tâches** dans les modèles : Plane open source n'en a pas (`type` et `properties` du SDK sont conservés tels quels mais ignorés).
- **Modèle de projet : pas d'estimations, de vues ni de membres** (seuls le créateur et le chef de projet sont ajoutés, comme dans Plane).
- **Le front ne vérifie pas que l'extension est activée côté serveur** (voir `PATCHES.md`).
- **MCP** : `ruff check plane_mcp` et `pytest -q` passent entièrement après le rebase sur `plus`.
