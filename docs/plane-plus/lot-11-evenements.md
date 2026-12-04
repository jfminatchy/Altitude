# Lot 11 : événements (journal d'audit, automatisations, GitHub)

Fait le 04/12/2026 sur la branche `lot-11` (base `plus`, Plane v1.5.1). Trois applications serveur, un flux commun :

| Application              | Label              | Rôle                                                                 |
| ------------------------ | ------------------ | -------------------------------------------------------------------- |
| `plane_plus.events`      | `plus_events`      | Flux d'événements commun + journal d'audit (6.10). `demo.run` du lot |
| `plane_plus.automations` | `plus_automations` | Automatisations déclencheur → conditions → actions (3.5)             |
| `plane_plus.github`      | `plus_github`      | Intégration GitHub par webhook entrant (7.4)                         |

`automations` et `github` refusent de démarrer sans `plane_plus.events`. Front : `apps/web/plus/events/`, `apps/web/plus/automations/`, `apps/web/plus/github/`.

## Le flux d'événements

```
Plane (vues, API, worker)            plane_plus.events                         abonnés
───────────────────────────          ─────────────────────────────             ───────────────────────────
pre_save / post_save / post_delete ─┐
fin de la tâche Celery issue_activity├─> emit() -> table plus_events ──on_commit──> tâche Celery dispatch_event
user_logged_in / user_logged_out   ─┘   (même transaction que l'action)            -> automations.handle(event)
GitHub (webhook entrant) ───────────────> emit()                                   (wants(event) filtre avant Celery)
```

- **Un événement** = une ligne de `plus_events` : qui (utilisateur, nom et e-mail recopiés, type : `user`, `api_token`, `system`, `anonymous`), quoi (`event_name` : `work_item.updated`, `member.role_changed`…, catégorie du SDK), sur quoi (type, identifiant, libellé lisible), avant / après (**seulement les champs modifiés**, libellés des états et des personnes dans `metadata.display`), d'où (IP, navigateur, origine `platform` / `api` / `auth` / `system`). Format = `AuditLog` du SDK.
- **Sources** (signaux Django, aucune ligne de Plane modifiée côté serveur) :
  - `pre_save` / `post_save` / `post_delete` : tâches (titre, état, priorité, dates, parent, estimation, type, description, brouillon, archivage, suppression), commentaires, cycles, modules, pages (titre, accès, parent, verrou, archivage), projets (réglages et fonctions), webhooks, membres de l'espace et des projets (ajout, retrait, **changement de rôle**), jetons d'API (création, révocation). Un `save(update_fields=[…])` qui ne touche aucun champ suivi ne produit rien (Plane enregistre souvent `updated_at` seul).
  - **Responsables, libellés, cycles, modules** : Plane les modifie sans enregistrer la tâche et écrit son activité en `bulk_create` (aucun signal). Le flux relit les lignes `IssueActivity` écrites pendant sa tâche Celery `issue_activity` (signaux `task_prerun` / `task_postrun` de Celery), une seule fois chacune (`source_key` unique).
  - **Connexions et déconnexions** : `user_logged_in` / `user_logged_out` (Plane appelle `django.contrib.auth.login`) ; un événement par espace dont la personne est membre.
- **Contexte** : l'auteur, l'IP et le navigateur viennent de la requête en cours (`crum`, déjà dans les middlewares de Plane) ; une clé d'API (`X-API-Key`) donne `api_token` / `api`. `flow.acting(robot, automation=…)` attribue les effets d'une automatisation ou de GitHub à un compte robot.
- **Abonnés** : `flow.register_consumer(nom, handle, wants)`. `wants` est appelé dans la requête (rapide) ; si un abonné est intéressé, la tâche Celery `plane_plus.events.tasks.dispatch_event` part **après validation de la transaction**. Une erreur d'un abonné est journalisée (`plane.plus.events`) et n'empêche jamais l'action de Plane.
- **Robots** : `plane_plus.events.bots.get_bot(espace, "automation" | "github")` crée un utilisateur `is_bot=True` (« Automatisations », « GitHub »), sans mot de passe, jamais membre de l'espace : l'activité de la tâche affiche son nom.

## 6.10 Journal d'audit

| Où                                                | Comportement                                                                                                                                                                                                                                                                                           |
| ------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Réglages de l'espace > Sécurité > Journal d'audit | Administrateurs de l'espace. Recherche, filtres (catégorie, personne, action, projet, période), liste paginée par curseur, ligne dépliable (avant / après, e-mail, IP, navigateur, n° d'événement). « Exporter en CSV / Excel » passe par la file d'export du lot 3 (type `audit_log`, mêmes filtres). |
| Conservation                                      | Réglable de 30 à 3 650 jours (365 par défaut), par espace. Purge chaque nuit à 3 h 20 UTC (`plane_plus.events.tasks.purge_events`, inscrite dans `django_celery_beat` par `migrate`). Le changement de durée est lui-même journalisé.                                                                  |

## 3.5 Automatisations

Une automatisation est un **graphe** (modèle du SDK : nœuds `trigger` / `condition` / `action` reliés par des liens ordonnés). L'écran en montre la forme simple, la **règle** : déclencheur → conditions (facultatives) → actions dans l'ordre.

| Déclencheur (`handler_name`)                 | Réglages (`config`)                                 |
| -------------------------------------------- | --------------------------------------------------- |
| `record_created`                             | —                                                   |
| `record_updated`                             | `fields` : ne réagir qu'à ces champs                |
| `state_changed`                              | `from_state_ids`, `to_state_ids`, `to_state_groups` |
| `priority_changed`                           | `to_priorities`                                     |
| `assignee_added`                             | `assignee_ids`                                      |
| `label_added`                                | `label_ids`                                         |
| `comment_created`                            | —                                                   |
| `added_to_cycle`                             | `cycle_ids`                                         |
| `pull_request_opened`, `pull_request_merged` | — (événements de `plane_plus.github`)               |
| `webhook_received`                           | — (appel entrant signé, voir API)                   |

Condition `work_item_matches` : `{"match": "all"|"any", "conditions": [{"field", "operator", "value"}]}` sur `state_id`, `state_group`, `priority`, `assignee_ids`, `label_ids`, `cycle_id`, `module_ids`, `parent_id`, `name`, `created_by_id` ; opérateurs `is`, `is_not`, `in`, `not_in`, `contains`, `not_contains`, `is_empty`, `is_not_empty`.

| Action             | Réglages                                                            |
| ------------------ | ------------------------------------------------------------------- |
| `change_state`     | `state_id`                                                          |
| `change_priority`  | `priority`                                                          |
| `change_assignees` | `mode` (`add`, `remove`, `set`), `assignee_ids`                     |
| `change_labels`    | `mode`, `label_ids`                                                 |
| `add_comment`      | `text` ; variables `{identifier}`, `{name}`, `{actor}`, `{event}`   |
| `move_to_cycle`    | `cycle_id` ou `current` / `next`                                    |
| `call_webhook`     | `url`, `secret` (signature `X-Plane-Plus-Signature: sha256=<HMAC>`) |

- **Exécution** : dans la tâche Celery du flux. Les modifications passent par les fonctions du lot 5 (`plane_plus.bulk.services.update_issue`) : mêmes contrôles que l'écran de Plane, même activité dans l'historique de la tâche, mêmes webhooks de Plane. Le commentaire est créé comme par Plane (activité `comment.activity.created`). Le webhook sortant passe par `pinned_fetch` de Plane (adresses internes refusées, pas de redirection ; `WEBHOOK_ALLOWED_IPS/HOSTS` respectés).
- **Historique** : chaque exécution (`plus_automation_runs`) et chacune de ses étapes (`plus_automation_activities`, format `AutomationActivity` du SDK) : événement reçu, déclencheur, condition remplie ou non, action exécutée ou en échec avec le message.
- **Protection contre les boucles** : les effets d'une automatisation portent la chaîne des automatisations en cours (`metadata.automation.chain`) ; une automatisation ne se redéclenche **jamais** sur ses propres effets, et une chaîne s'arrête à 3 automatisations (exécution « ignorée » tracée). En dernier recours : au plus 5 exécutions par minute d'une même automatisation sur une même tâche (cas des responsables et libellés, relus de façon asynchrone).
- **Activation** : une automatisation publiée doit avoir un déclencheur suivi d'au moins une action atteignable ; un graphe modifié qui ne l'est plus est désactivé automatiquement.
- **Automatisations de l'espace** (chemins du SDK `api/v2/workspaces/<slug>/automations/`) : sans projet, limitées à `project_ids` si renseigné. Administrateurs de l'espace seulement ; pas d'écran (API et SDK).

## 7.4 GitHub

- Réglages du projet > Automatisation et intégrations > GitHub (administrateurs du projet) : relier `propriétaire/dépôt` (ou son adresse, GitHub Enterprise compris), copier l'adresse et le secret du webhook, choisir l'état appliqué à la fusion d'une pull request, jeton facultatif (« Vérifier le dépôt », seul appel sortant), nouveau secret, suspendre, délier, derniers appels reçus (200 gardés par dépôt).
- Webhook entrant `POST /api/plus/github/hooks/<id>/` : signature `X-Hub-Signature-256` obligatoire (401 sinon), JSON ou formulaire (`payload=`), appel répété (`X-GitHub-Delivery`) ignoré, dépôt différent ignoré.
  - `push` : chaque commit dont le message cite une tâche du projet (`WEB-12`, casse indifférente) ; branche créée par un push.
  - `create` / `delete` (branches) : nom de branche qui cite une tâche ; une branche supprimée est marquée.
  - `pull_request` : titre, description et branche source ; état ouverte / fermée / fusionnée tenu à jour ; une PR déjà liée reste liée même si la description change. À la fusion, si un état est choisi, les tâches liées y passent (robot « GitHub », mêmes contrôles et activité que l'écran).
  - Chaque nouveau lien et chaque PR ouverte / fusionnée / fermée est un événement du flux (`github.*`, catégorie `integration`) : déclencheurs `pull_request_opened` / `pull_request_merged` des automatisations.
- Détail d'une tâche (page et aperçu) : propriété « GitHub » (PR avec leur état, branches, commits, liens vers GitHub), visible si un dépôt est relié au projet ou si la tâche a des liens.
- Seules les tâches **du projet relié** sont reconnues (un dépôt relié à un projet ne touche pas aux autres projets).

## Droits

| Action                                                     | Rôles                            |
| ---------------------------------------------------------- | -------------------------------- |
| Journal d'audit : lire, filtrer, exporter, régler          | Administrateur de l'espace       |
| Règles d'un projet, historique, catalogue                  | Administrateur, membre du projet |
| Créer, modifier, activer, supprimer une règle              | Administrateur du projet         |
| Automatisations de l'espace (API)                          | Administrateur de l'espace       |
| Dépôts GitHub : relier, régler, délier, journal des appels | Administrateur du projet         |
| Liens GitHub d'une tâche                                   | Administrateur, membre du projet |

Les invités ne voient ni les règles ni les liens GitHub (comme les autres données globales des lots précédents).

## API

Authentification par session (front) ou clé d'API Plane (`X-API-Key`). Erreurs métier : 400 `{"error": "message en français"}` ; routes du SDK : erreurs RFC 9457 (`application/problem+json`).

### Routes compatibles SDK (`plane-sdk==0.3.3`, servies par `public_urls.py`, non servies par Plane open source)

| Méthode                        | Chemin                                                                 | SDK                                                                                                                |
| ------------------------------ | ---------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| GET                            | `api/v2/workspaces/<slug>/audit-logs/?paginate=cursor`                 | `workspaces.audit_logs.list` / `iterate` (curseur obligatoire, sinon 400 `count_pagination_disabled`, comme Plane) |
| GET                            | `api/v2/workspaces/<slug>/audit-logs/<id>/`                            | `audit_logs.retrieve`                                                                                              |
| GET, POST                      | `api/v2/workspaces/<slug>/projects/<projet>/automations/`              | `projects.automations.list` / `create`                                                                             |
| GET, PATCH, DELETE             | `…/automations/<id>/`                                                  | `retrieve` / `update` / `delete`                                                                                   |
| POST                           | `…/automations/<id>/status/` `{"is_enabled": true}` → 204              | `set_status`                                                                                                       |
| GET, POST / GET, PATCH, DELETE | `…/automations/<id>/nodes/` et `nodes/<id>/`                           | `automations.nodes.*`                                                                                              |
| POST                           | `…/nodes/<id>/regenerate-webhook-secret/` → `{"secret"}`               | `nodes.regenerate_webhook_secret`                                                                                  |
| GET, POST / GET, PATCH, DELETE | `…/automations/<id>/edges/` et `edges/<id>/`                           | `automations.edges.*`                                                                                              |
| GET                            | `…/automations/<id>/activities/` et `activities/<id>/`                 | `automations.activities.*`                                                                                         |
| idem                           | `api/v2/workspaces/<slug>/automations/…` (automatisations de l'espace) | `workspaces.automations.*`                                                                                         |

Filtres du journal : `actor_id`, `category`, `created_after`, `created_before`, `event_name` (ou préfixe `work_item.*`), `ip_address`, `outcome`, `project_id`, `search`, `target_id`, `target_type`, plus `source`, `actor_type` ; `fields`, `order_by` (`created_at`, `-created_at`, `id`, `-id`), `per_page` (≤ 200). Chaque entrée porte en plus `event_label`, `category_label`, `project_name` (le modèle du SDK accepte les champs supplémentaires). Listes des automatisations : pagination offset (défaut) ou curseur, filtres du SDK (`is_enabled`, `name`, `status`, `scope`, `search`…).

Exemple (SDK) :

```python
page = client.workspaces.audit_logs.list("demo", paginate="cursor", category="role")
auto = client.projects.automations.create("demo", projet, CreateAutomation(name="Clôture", scope="WorkItem"))
```

### Routes `api/plus/…`

| Méthode            | Chemin                                                                  | Droits                                | Corps / réponse                                                                                                                                                            |
| ------------------ | ----------------------------------------------------------------------- | ------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------- |
| GET, PATCH         | `api/plus/events/workspaces/<slug>/audit/settings/`                     | admin espace                          | `{"retention_days": 90}` ; réponse avec `event_count`, `oldest_event_at`                                                                                                   |
| GET                | `api/plus/events/workspaces/<slug>/audit/facets/`                       | admin espace                          | catégories, personnes, actions présentes, libellés des champs                                                                                                              |
| GET                | `api/plus/automations/workspaces/<slug>/catalog/`                       | membre espace                         | déclencheurs, conditions, actions, opérateurs                                                                                                                              |
| GET, POST          | `api/plus/automations/workspaces/<slug>/projects/<projet>/rules/`       | lire : admin, membre ; écrire : admin | règle : `{"name", "description", "trigger": {"handler_name", "config"}, "conditions": {...}                                                                                | null, "actions": [...], "is_enabled"}`ou`{"name", "rule": "<texte JSON>"}` |
| GET, PUT, DELETE   | `…/rules/<id>/`                                                         | idem                                  | `editable: false` si le graphe n'est pas linéaire (construit par l'API)                                                                                                    |
| POST               | `…/rules/<id>/status/`                                                  | admin projet                          | `{"is_enabled": false}`                                                                                                                                                    |
| GET                | `…/projects/<projet>/runs/?automation_id=&status=&work_item_id=&limit=` | admin, membre                         | exécutions avec leurs étapes                                                                                                                                               |
| POST               | `api/plus/automations/hooks/<node_id>/`                                 | public, signé                         | `{"identifier": "WEB-12"}` ou `{"work_item_id"}`, `data` libre ; en-tête `X-Plane-Plus-Signature: sha256=<HMAC du corps>` ; 202                                            |
| GET, POST          | `api/plus/github/workspaces/<slug>/projects/<projet>/repositories/`     | admin projet                          | `{"repository": "acme/site-web", "merged_state_id": "<état>", "token": "", "api_url": ""}` ; réponse avec `webhook_path`, `webhook_secret` (le jeton n'est jamais renvoyé) |
| GET, PATCH, DELETE | `…/repositories/<id>/`                                                  | admin projet                          | `merged_state_id`, `is_active`, `token`, `api_url`, `regenerate_secret`                                                                                                    |
| POST               | `…/repositories/<id>/check/`                                            | admin projet                          | vérifie le dépôt avec le jeton                                                                                                                                             |
| GET                | `…/repositories/<id>/deliveries/`                                       | admin projet                          | 50 derniers appels                                                                                                                                                         |
| GET                | `…/projects/<projet>/work-items/<tâche>/github/`                        | admin, membre                         | `{"repository_linked", "references": [...]}`                                                                                                                               |
| POST               | `api/plus/github/hooks/<id>/`                                           | public, signé                         | webhook GitHub                                                                                                                                                             |

Export : `POST api/plus/exports/workspaces/<slug>/jobs/` `{"kind": "audit_log", "format": "csv"|"xlsx", "params": {<filtres>}}` (file du lot 3).

## MCP

Aucun outil officiel ne couvre ces fonctionnalités (le MCP officiel n'a pas d'outil d'audit ni d'automatisation). Actions ajoutées à l'outil regroupé **`plus_project`** :

| Action               | Paramètres                                                                                                         |
| -------------------- | ------------------------------------------------------------------------------------------------------------------ |
| `audit_list`         | `query` (JSON de filtres, ex. `{"category": "member"}`), `after` (`next_cursor` de la page précédente)             |
| `audit_settings`     | `retention_days` (facultatif : sans lui, lecture)                                                                  |
| `automation_catalog` | —                                                                                                                  |
| `automation_list`    | `project_id`                                                                                                       |
| `automation_save`    | `project_id`, `name`, `rule` (JSON `{trigger, conditions, actions}`), `automation_id` (modification), `is_enabled` |
| `automation_toggle`  | `project_id`, `automation_id`, `is_enabled`                                                                        |
| `automation_delete`  | `project_id`, `automation_id`                                                                                      |
| `automation_runs`    | `project_id`, `automation_id` (facultatif)                                                                         |
| `github_repos`       | `project_id`                                                                                                       |
| `github_link`        | `project_id`, `name` (= `propriétaire/dépôt`), `state_id` (état à la fusion)                                       |
| `github_update`      | `project_id`, `repository_id`, `state_id` (`none` retire), `is_active`, `regenerate_token` (nouveau secret)        |
| `github_unlink`      | `project_id`, `repository_id`                                                                                      |
| `github_deliveries`  | `project_id`, `repository_id`                                                                                      |
| `github_workitem`    | `project_id`, `workitem_id`                                                                                        |

Budget des descriptions `plus_*` : **22 864 / 26 000** caractères après ce lot (plafond relevé par l'orchestrateur à la fusion des lots 10 et 12 ; actions du lot 11 placées après celles du lot 10). `cursor` est volontairement nommé `after` dans `audit_list` : le test de pagination exige qu'une action qui accepte `cursor` renvoie un `next_cursor` lu sur une réponse simulée vide ; la vraie réponse le contient bien.

Essais (instance locale, `PLANE_API_KEY=… PLANE_BASE_URL=http://localhost:8000 PLANE_WORKSPACE_SLUG=demo`) :

```bash
P=<id du projet Application mobile> ; R=<id d'une règle> ; G=<id du dépôt> ; T=<id d'une tâche>
uv run python scripts/plus_smoke.py plus_project '{"action": "audit_list", "query": "{\"event_name\": \"work_item.*\"}"}'
uv run python scripts/plus_smoke.py plus_project '{"action": "audit_settings"}'
uv run python scripts/plus_smoke.py plus_project '{"action": "audit_settings", "retention_days": 400}'
uv run python scripts/plus_smoke.py plus_project '{"action": "automation_catalog"}'
uv run python scripts/plus_smoke.py plus_project "{\"action\": \"automation_list\", \"project_id\": \"$P\"}"
uv run python scripts/plus_smoke.py plus_project "{\"action\": \"automation_save\", \"project_id\": \"$P\", \"name\": \"Essai MCP\", \"rule\": \"{\\\"trigger\\\": {\\\"handler_name\\\": \\\"comment_created\\\"}, \\\"actions\\\": [{\\\"handler_name\\\": \\\"change_priority\\\", \\\"config\\\": {\\\"priority\\\": \\\"high\\\"}}]}\", \"is_enabled\": false}"
uv run python scripts/plus_smoke.py plus_project "{\"action\": \"automation_toggle\", \"project_id\": \"$P\", \"automation_id\": \"$R\", \"is_enabled\": true}"
uv run python scripts/plus_smoke.py plus_project "{\"action\": \"automation_runs\", \"project_id\": \"$P\"}"
uv run python scripts/plus_smoke.py plus_project "{\"action\": \"automation_delete\", \"project_id\": \"$P\", \"automation_id\": \"$R\"}"
uv run python scripts/plus_smoke.py plus_project "{\"action\": \"github_repos\", \"project_id\": \"$P\"}"
uv run python scripts/plus_smoke.py plus_project "{\"action\": \"github_link\", \"project_id\": \"$P\", \"name\": \"acme/essai-mcp\"}"
uv run python scripts/plus_smoke.py plus_project "{\"action\": \"github_update\", \"project_id\": \"$P\", \"repository_id\": \"$G\", \"regenerate_token\": true}"
uv run python scripts/plus_smoke.py plus_project "{\"action\": \"github_deliveries\", \"project_id\": \"$P\", \"repository_id\": \"$G\"}"
uv run python scripts/plus_smoke.py plus_project "{\"action\": \"github_workitem\", \"project_id\": \"$P\", \"workitem_id\": \"$T\"}"
uv run python scripts/plus_smoke.py plus_project "{\"action\": \"github_unlink\", \"project_id\": \"$P\", \"repository_id\": \"$G\"}"
```

## Accroches dans le code de Plane

| Fichier                                                              | Ce qui change                                                                                                                                                      | Pourquoi                                                                                                      |
| -------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------- |
| `apps/web/app/routes/extended.ts`                                    | Routes `:workspaceSlug/settings/audit` (`plus/events/audit-page.tsx`), `…/settings/projects/:projectId/rules` et `…/github` (dans le cadre des réglages du projet) | Pages « Journal d'audit », « Règles automatiques », « GitHub » ; point d'extension des routes prévu par Plane |
| `apps/web/components/settings/workspace/sidebar/item-categories.tsx` | `<PlusEventsWorkspaceSettingsNav />` après celui du lot 2 (1 ligne + import)                                                                                       | Entrée « Journal d'audit » (section « Sécurité »), administrateurs seulement                                  |
| `apps/web/components/settings/project/sidebar/item-categories.tsx`   | `<PlusEventsProjectSettingsNav projectId={projectId} />` après celui du lot 2 (1 ligne + import)                                                                   | Section « Automatisation et intégrations » : « Règles automatiques », « GitHub »                              |
| `apps/web/components/issues/issue-detail/sidebar-sections.tsx`       | `<PlusIssueGithub />` après la propriété « Clients » du lot 9 (1 ligne + import)                                                                                   | Propriété « GitHub » du détail d'une tâche (page et aperçu)                                                   |

Côté serveur : **aucune** (signaux Django et signaux Celery dans nos applications, routes `api/plus/…` et `public_urls.py` du socle). La page « Journal d'audit » affiche elle-même la barre latérale des réglages de l'espace, comme la page « Modèles » du lot 2 (le cadre des réglages de l'espace filtre ses pages sur une liste fixe).

Point d'accroche « version payante » cherché : Plane v1.5.1 ne laisse ni écran ni fichier `extended` pour l'audit, les automatisations ou GitHub (l'ancien modèle `integration` de Plane et ses écrans `components/integration/github` ne sont plus branchés). Le front de Plane garde ses deux réglages d'automatisation (archivage, fermeture) ; nos règles ont leur propre page.

Côté MCP : aucune modification d'un outil officiel ; actions ajoutées à `plane_mcp/plus/plus_project.py` ; ligne `plus_project` de `plane_mcp/plus/README.md`. `plane_mcp/plus/__init__.py` inchangé.

Code d'un autre lot utilisé (sans le modifier) : `plane_plus.bulk.services` (lot 5 : `update_issue`, `Changes`, `_load`) pour les actions — simple import, l'application `bulk` n'a pas besoin d'être activée ; `plane_plus.exports.registry` (lot 3) si la file d'export est activée ; `plus/templates/settings-header.tsx` (lot 2) et `plus/exports/` (lot 3) côté front.

Activation : `PLANE_EXTRA_APPS=…,plane_plus.events,plane_plus.automations,plane_plus.github` (api, **worker** et beat-worker : le worker relit l'activité de Plane et exécute les automatisations), puis `migrate` (tables `plus_events`, `plus_audit_settings`, `plus_automation*`, `plus_github_*` ; tâche de purge inscrite). Le fichier `migrations_lockfile.txt` de Plane ne change pas. Ordre : après les applications des lots 1 à 10 et 12 : `…,plane_plus.customers,plane_plus.portfolio,plane_plus.pagedb,plane_plus.events,plane_plus.automations,plane_plus.github`.

Le lanceur `docs/plane-plus/scenarios/run_all.py` (fichier partagé, non modifié) n'a pas encore `11: "plane_plus.events"` dans `LOT_APPS` : sans elle il passe tous les identifiants réunis, ce qui marche aussi (clés `events_*`).

## Données de démonstration

`plane_plus/events/demo.py:run(user, workspace, projects)` sur « Application mobile » (`projects[0]`) :

- journal : la personne de démonstration passe une tâche en cours en priorité haute, Léa Khan entre dans l'espace et devient administratrice, une connexion ;
- 4 règles (si `plane_plus.automations`) : « Bogue urgent : prendre en charge » (création + conditions libellé « Bogue » et priorité urgente → responsable, en cours, commentaire), « Tâche terminée : remercier et baisser la priorité », « Pull request fusionnée : à recetter », « Prévenir le canal de l'équipe » (webhook, désactivée) ; puis des exécutions réelles (dont une « conditions non remplies ») ;
- GitHub (si `plane_plus.github`) : dépôt `acme/application-mobile` relié, état « Terminé » à la fusion ; ping, branche, push, PR ouverte puis fusionnée rejoués depuis les charges utiles enregistrées (`plane_plus/github/samples/`) : la tâche citée passe à « Terminé », les règles 2 et 3 s'exécutent.

Renvoie `events_workspace_slug`, `events_project_id`, `events_audited_issue_id`, `events_rule_ids`, `events_repository_id`, `events_github_issue_id`, `events_github_issue_identifier`. Idempotent.

Scénario de captures : `docs/plane-plus/scenarios/lot-11.py` (6 captures : journal, avant / après, règles et historique, fenêtre d'une règle, GitHub, liens dans une tâche).

## Données

| Table                                                | Contenu                                                    |
| ---------------------------------------------------- | ---------------------------------------------------------- |
| `plus_events`                                        | Le flux : un événement par action (journal d'audit)        |
| `plus_audit_settings`                                | Durée de conservation par espace                           |
| `plus_automations`                                   | Automatisations (projet ou espace)                         |
| `plus_automation_nodes`, `plus_automation_edges`     | Graphe de chaque automatisation                            |
| `plus_automation_runs`, `plus_automation_activities` | Historique d'exécution et journal (format SDK)             |
| `plus_github_repositories`                           | Dépôts reliés (secret, jeton facultatif, état à la fusion) |
| `plus_github_references`                             | Commits, branches, pull requests liés aux tâches           |
| `plus_github_deliveries`                             | Appels reçus (200 derniers par dépôt)                      |

Aucune table de Plane n'est modifiée. Les comptes robots sont des lignes `users` ordinaires (`is_bot=True`, `bot_type` `PLUS_AUTOMATION` / `PLUS_GITHUB`).

## Vérifications faites

- Tests `plane_plus/tests/test_events.py`, `test_automations.py`, `test_github.py` (signaux, relecture de l'activité de Plane, contexte de requête par clé d'API, route `audit-logs` validée avec les modèles pydantic recopiés du SDK `CursorPage[AuditLog]`, filtres, droits, purge, export ; moteur, boucles, profondeur, limite par minute, webhook signé, routes `automations` / `nodes` / `edges` / `status` / `activities` / secret avec les corps du SDK, `OffsetPage` et `CursorPage` ; charges utiles GitHub enregistrées : ping, push, branche, PR ouverte puis fusionnée, signature, doublon, autre dépôt, formulaire, automatisation sur PR fusionnée) et données de démonstration.
- Suite `plane_plus` complète et suite complète de Plane avec toutes les extensions activées (voir le bloc de fin).
- MCP : `ruff check` et `pytest` entiers.

## Limites connues

- **Modifications sans signal** : ce que Plane fait par `QuerySet.update()` ou `bulk_update()` sans écrire d'activité n'apparaît pas (ex. tri par glisser-déposer, archivage en masse par Plane, `sort_order`). Responsables, libellés, cycles et modules sont relus depuis l'activité de Plane, donc **en différé** (après la tâche Celery) et sans adresse IP.
- **Connexions échouées** non journalisées : Plane n'émet pas de signal pour un échec d'authentification.
- **Contenu des pages** : seules les modifications de titre, accès, parent, verrou, archivage sont journalisées (pas chaque enregistrement du texte par le serveur temps réel).
- Le **projet d'une page** est inconnu à sa création (Plane rattache la page au projet juste après).
- **Automatisations** : déclencheurs sur les tâches seulement (`scope` `WorkItem`) ; pas de déclencheur planifié (heure fixe) ; pas de versions du graphe (`current_version_id` toujours vide). Le déclencheur `webhook_received` n'a pas d'écran (API).
- **GitHub** : liens à sens unique (GitHub → Plane) ; pas de commentaire posté sur GitHub ; seuls les identifiants du projet relié sont reconnus.
- **Textes en français uniquement** (comme les lots précédents).
