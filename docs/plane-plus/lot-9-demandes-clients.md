# Lot 9 : demandes entrantes et clients

Fait le 04/12/2026 sur la branche `lot-9` (Plane v1.5.1). Deux applications serveur : `plane_plus.intake` (formulaires publics et e-mail, 5.1 et 5.2) et `plane_plus.customers` (clients, 5.4). Front dans `apps/web/plus/intake/` et `apps/web/plus/customers/`. Outil MCP regroupé `plus_project`.

Les deux applications sont indépendantes : `intake` fonctionne sans `customers`. Le rattachement automatique d'une demande à un client est fait par `customers`, qui écoute la création des demandes de la réception de Plane (`IntakeIssue`, signal `post_save`) : il marche donc aussi pour les demandes créées par l'API de Plane avec un `source_email`.

## Ce que fait chaque fonctionnalité

| #   | Fonctionnalité                 | Où la trouver                                                                                                                            | Comportement                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| --- | ------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 5.1 | Demandes par formulaire public | Réglages du projet > Réception (sous l'interrupteur de Plane), section « Formulaires publics »                                           | Un administrateur du projet crée un ou plusieurs formulaires : nom, texte d'accueil, priorité choisie par le demandeur ou imposée, jusqu'à 10 champs supplémentaires (texte court ou long, e-mail, nombre, date, liste de choix ; obligatoires ou non), message de confirmation. Chaque formulaire a un **lien public sans connexion** (`/api/plus/intake/public/forms/<jeton>/`), une page HTML autonome en français, sans JavaScript, claire ou sombre selon l'appareil. Toujours demandés : objet, description, nom, e-mail. Chaque envoi crée une demande **en attente** dans la réception du projet (`IntakeIssue`, source `FORMS`, e-mail du demandeur dans `source_email`), état « Triage », sans auteur. La description de la tâche reprend le texte du demandeur puis le nom du formulaire, le demandeur et les champs remplis ; ils sont aussi rangés dans `IntakeIssue.extra`. Désactivable par formulaire (le lien affiche « Formulaire indisponible »), automatiquement quand la réception du projet est désactivée, et pour toute l'instance (`PLANE_PLUS_INTAKE_FORMS_ENABLED=false`). Le lien peut être renouvelé (l'ancien cesse de marcher). |
|     | Anti-abus                      |                                                                                                                                          | **Champ piège** caché (`site_web`) : rempli, l'envoi est ignoré mais le robot voit « Demande envoyée ». **Ticket signé** remis avec le formulaire (valable 24 h) : un envoi sans ticket est refusé, un envoi moins de 2 secondes après l'affichage est traité comme un robot. **Limitation de débit** : 20 envois par heure et par adresse IP pour un formulaire (`PLANE_PLUS_INTAKE_FORM_MAX_PER_HOUR`, 0 pour désactiver), compteur dans le cache Redis de Plane ; au-delà, réponse 429 « Trop d'envois depuis cette adresse ». L'adresse IP est la première de `X-Forwarded-For` (Plane est derrière un proxy), sinon `REMOTE_ADDR` ; elle n'est pas enregistrée.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| 5.2 | Demandes par e-mail            | Réglages du projet > Réception, section « Demandes par e-mail »                                                                          | **Une boîte IMAP** pour toute l'instance (variables ci-dessous) et **une adresse par projet** : `<boîte>+<repère>@<domaine>` (sous-adressage, ex. `demandes+app-3f9a1c@exemple.fr`), ou une adresse dédiée (alias chez l'hébergeur qui arrive dans la même boîte). Le destinataire (`To`, `Cc`, `Delivered-To`, `X-Original-To`, `Envelope-To`) choisit le projet. Chaque message devient une demande : objet → titre (« (sans objet) » sinon), texte (ou HTML nettoyé) → description, suivi de « Reçu par e-mail de … », expéditeur (`Reply-To`, sinon `From`) → demandeur, **pièces jointes** déposées dans le stockage de Plane comme celles ajoutées depuis l'application (10 au plus, 10 Mo chacune par défaut). Priorité réglable par projet. **Sans doublon** : le `Message-ID` (ou l'empreinte du message s'il n'en a pas) n'est traité qu'une fois par projet, même si le message est relu. Journal des 20 derniers messages par projet (créé, ignoré, refusé, erreur, avec le motif). Un administrateur peut lancer la relève tout de suite (« Relever maintenant »).                                                                                |
| 5.4 | Clients                        | Barre latérale > **Clients** (`/<espace>/customers`) ; détail d'une tâche > propriété « Clients » ; réception > propriétés d'une demande | Fiches clients de l'espace : nom, contact, e-mail, téléphone, site, secteur, effectif, chiffre d'affaires, étape (prospect … client, perdu), état du contrat, notes, **domaines de messagerie**. **Propriétés** définies par les administrateurs (texte, nombre, oui/non, date, liste de choix simple ou multiple, lien, e-mail) avec leurs valeurs sur chaque fiche. **Demandes** d'un client : notées à la main, ou créées automatiquement quand une demande entrante arrive d'un de ses domaines (avec son état dans la réception : en attente, acceptée, refusée…). **Tâches liées** : liste des tâches d'un client (dans les projets dont on est membre), lien ou retrait depuis la fiche ou depuis le détail de la tâche. **Rattachement automatique** : l'e-mail du demandeur d'une demande entrante est comparé aux domaines de chaque client (domaines saisis, plus ceux de son e-mail et de son site ; sous-domaines compris) ; les messageries grand public (gmail.com, orange.fr…) ne désignent jamais un client.                                                                                                                                  |

## Droits

| Action                                                                      | Rôle                                                             |
| --------------------------------------------------------------------------- | ---------------------------------------------------------------- |
| Voir les formulaires d'un projet                                            | Administrateur, membre du projet                                 |
| Créer, modifier, supprimer un formulaire ; adresse e-mail ; relève          | Administrateur du projet                                         |
| Envoyer un formulaire public                                                | Tout le monde, sans compte                                       |
| Voir l'origine d'une demande (demandeur, champs, clients)                   | Administrateur, membre du projet                                 |
| Voir, créer, modifier les clients ; leurs demandes ; valeurs des propriétés | Administrateur, membre de l'espace                               |
| Supprimer un client ; créer, modifier, supprimer une propriété              | Administrateur de l'espace                                       |
| Lier ou retirer une tâche                                                   | Administrateur, membre de l'espace, membre du projet de la tâche |

Les invités n'ont accès ni aux clients ni aux réglages. Une tâche d'un projet dont on n'est pas membre n'apparaît pas dans la liste des tâches d'un client et ne peut pas être liée (comme partout dans Plane, un administrateur de l'espace ne voit que ses projets).

## Configuration de la boîte e-mail

Dans `apps/api/.env` (ou les variables des conteneurs api, worker et beat-worker) :

| Variable                              | Défaut  | Rôle                                                                         |
| ------------------------------------- | ------- | ---------------------------------------------------------------------------- |
| `PLANE_PLUS_INTAKE_IMAP_HOST`         | —       | Serveur IMAP (obligatoire pour relever)                                      |
| `PLANE_PLUS_INTAKE_IMAP_PORT`         | `993`   | Port                                                                         |
| `PLANE_PLUS_INTAKE_IMAP_SSL`          | `true`  | `true` : IMAPS ; `false` : IMAP + STARTTLS si le serveur le propose          |
| `PLANE_PLUS_INTAKE_IMAP_USER`         | —       | Identifiant (obligatoire)                                                    |
| `PLANE_PLUS_INTAKE_IMAP_PASSWORD`     | —       | Mot de passe (mot de passe d'application chez Gmail ou Microsoft 365)        |
| `PLANE_PLUS_INTAKE_IMAP_FOLDER`       | `INBOX` | Dossier relevé                                                               |
| `PLANE_PLUS_INTAKE_EMAIL_ADDRESS`     | —       | Adresse de la boîte (ex. `demandes@exemple.fr`), base des adresses `+repère` |
| `PLANE_PLUS_INTAKE_IMAP_BATCH`        | `50`    | Messages traités au plus par relève                                          |
| `PLANE_PLUS_INTAKE_MAX_ATTACHMENT_MB` | `10`    | Taille maximale d'une pièce jointe conservée                                 |
| `PLANE_PLUS_INTAKE_FORM_MAX_PER_HOUR` | `20`    | Envois d'un formulaire par heure et par IP (0 : pas de limite)               |
| `PLANE_PLUS_INTAKE_FORMS_ENABLED`     | `true`  | `false` coupe tous les formulaires publics                                   |

La relève lit les messages **non lus** du dossier, les traite, puis les marque comme lus (elle ne supprime ni ne déplace rien). Un message sans adresse de projet parmi ses destinataires est marqué lu et journalisé « Aucun projet ne correspond ». Le sous-adressage (`+repère`) est accepté par Gmail, Microsoft 365, OVH, Infomaniak, Fastmail ; sinon, créer un alias par projet et le saisir comme « adresse dédiée ».

Le front affiche la section e-mail même sans boîte configurée (un message l'indique) ; les réglages sont gardés.

## Tâche planifiée

`plane_plus.intake.tasks.poll_intake_mailbox`, toutes les 2 minutes (`*/2`), inscrite dans `django_celery_beat` par `migrate` (signal `post_migrate`). Sans `PLANE_PLUS_INTAKE_IMAP_HOST` et `PLANE_PLUS_INTAKE_IMAP_USER`, elle ne fait rien. Une erreur de connexion est journalisée (`plane.plus.intake`) ; une erreur sur un message n'empêche pas de traiter les suivants (statut « Erreur » dans le journal). Le worker et le beat doivent avoir `plane_plus.intake` dans `PLANE_EXTRA_APPS`.

## Données

| Table                           | Contenu                                                                                   |
| ------------------------------- | ----------------------------------------------------------------------------------------- |
| `plus_intake_forms`             | Formulaires publics (jeton du lien, champs, compteur d'envois)                            |
| `plus_intake_email_settings`    | Adresse d'un projet (repère, adresse dédiée, activée, priorité) : une ligne par projet    |
| `plus_intake_email_messages`    | Journal des messages relevés ; unicité `(message_id, projet)` = pas de doublon            |
| `plus_customers`                | Fiches clients (champs du SDK + `contact_name`, `phone`, `email_domains`)                 |
| `plus_customer_properties`      | Propriétés des fiches ; `plus_customer_property_options` : choix des listes               |
| `plus_customer_property_values` | Valeurs d'un client pour une propriété (liste de chaînes, format du SDK)                  |
| `plus_customer_requests`        | Demandes d'un client, liées s'il y a lieu à la demande entrante d'origine (`IntakeIssue`) |
| `plus_customer_work_items`      | Liens client ↔ tâche, éventuellement par une demande                                      |

Aucune table de Plane n'est modifiée. Les demandes reçues sont des `IntakeIssue` de Plane (sources `FORMS` et `EMAIL`, valeurs que le front de Plane connaît déjà : `EInboxIssueSource`) : accepter, refuser, reporter ou marquer comme doublon se fait avec les écrans et l'API de Plane.

## API

Toutes les routes acceptent la session (front) et la clé d'API (`X-API-Key`), sauf le formulaire public (sans authentification). Erreurs métier : 400 `{"error": "message"}` ; 403 pour un refus de droits.

### Compatibles SDK `plane-sdk` 0.3.3 v1 (servies par `plane_plus/customers/public_urls.py`, Plane open source ne les sert pas)

Chemins de `plane/api/customers/*.py` du SDK, formats de `plane/models/customers.py`. Les listes sont paginées au format de Plane (`results`, `next_cursor` = `par_page:page:0`, `total_count`…), avec `per_page` et `cursor`.

| Méthode            | Chemin (`api/v1/workspaces/<slug>/…`)                                                        | Droits                                 | SDK / outil MCP officiel                                                                                                                                             |
| ------------------ | -------------------------------------------------------------------------------------------- | -------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| GET, POST          | `customers/` (`?query=` cherche nom, e-mail, contact, secteur, domaines)                     | Admin, membre (espace)                 | `client.customers.list/create` ; `customer` list/create (création = correspondance par référence externe puis par nom, jamais de doublon ; 201 créé, 200 mis à jour) |
| DELETE             | `customers/?external_source=&external_id=`                                                   | Admin                                  | `customers.delete(external_source=…, external_id=…)` ; `customer` delete                                                                                             |
| GET, PATCH, DELETE | `customers/<id>/`                                                                            | Admin, membre (DELETE : admin)         | `retrieve/update/delete` ; `customer` retrieve/update/delete                                                                                                         |
| GET, POST          | `customers/<id>/issues/` (`?customer_request_id=`, `?search=`) ; POST `{"issue_ids": [...]}` | Admin, membre                          | `customers.work_items.list/create` ; `customer` list_workitems/manage_workitems                                                                                      |
| DELETE             | `customers/<id>/issues/<issue_id>/` (`?customer_request_id=`)                                | Admin, membre                          | `work_items.delete` ; `customer` manage_workitems (unlink_ids)                                                                                                       |
| GET, POST          | `customers/<id>/requests/`                                                                   | Admin, membre                          | `customers.requests.list/create` ; `customer_request` list/create (`work_item_ids` à la création)                                                                    |
| GET, PATCH, DELETE | `customers/<id>/requests/<id>/`                                                              | Admin, membre                          | `customer_request` retrieve/update/delete                                                                                                                            |
| GET, POST          | `customers/<id>/property-values/` ; POST `{"customer_property_values": {"<id>": ["…"]}}`     | Admin, membre                          | `customers.property_values.list/create` ; `customer_property` get_values/set_values                                                                                  |
| GET, PATCH         | `customers/<id>/property-values/<property_id>/` ; PATCH `{"values": [...]}`                  | Admin, membre                          | `property_values.retrieve/update` ; `customer_property` get_values (property_id)                                                                                     |
| GET, POST          | `customer-properties/`                                                                       | GET : admin, membre ; POST : admin     | `customers.properties.list/create` ; `customer_property` list/create                                                                                                 |
| GET, PATCH, DELETE | `customer-properties/<id>/`                                                                  | GET : admin, membre ; écriture : admin | `customer_property` retrieve/update/delete                                                                                                                           |

Champs ajoutés aux réponses (ignorés par le SDK, `extra="allow"`) : clients `contact_name`, `phone`, `email_domains`, `matched_domains`, `work_item_count` ; demandes `customer`, `source_email`, `intake_issue_id`, `intake_status`, `intake_source`, `intake_work_item_id`, `project_id` ; tâches `state_name`, `state_group`, `project_name`. Les champs du fork s'écrivent aussi par ces routes (`PATCH customers/<id>/ {"phone": "…"}`).

Exemples :

```bash
H="X-API-Key: $PLANE_API_KEY"; W=http://localhost:8000/api/v1/workspaces/demo
curl -H "$H" -H 'Content-Type: application/json' -d '{"name":"Acme","email":"contact@acme.fr","email_domains":["acme.fr"]}' $W/customers/
curl -H "$H" -H 'Content-Type: application/json' -d '{"issue_ids":["<id tâche>"]}' $W/customers/<id>/issues/
curl -H "$H" -H 'Content-Type: application/json' -d '{"customer_property_values":{"<id propriété>":["Pro"]}}' $W/customers/<id>/property-values/
```

Non servi : le client **v2** du SDK (`client.v2.workspaces.customers…`, `api/v2/workspaces/<slug>/customers/`) ; les outils MCP officiels utilisent le client v1. Types de propriété `FILE` refusés (« non pris en charge »).

### Routes du fork (`api/plus/…`)

| Méthode            | Chemin                                                                   | Droits                             | Corps / réponse                                                                                                                                                                                                                                     |
| ------------------ | ------------------------------------------------------------------------ | ---------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| GET, POST          | `intake/workspaces/<slug>/projects/<id>/forms/`                          | GET : admin, membre ; POST : admin | `{"name", "description", "ask_priority", "default_priority", "fields": [{"label", "type", "required", "options"}], "success_message"}` → formulaire avec `token`, `public_path`, `is_available`, `submission_count`                                 |
| GET, PATCH, DELETE | `intake/workspaces/<slug>/projects/<id>/forms/<id>/`                     | écriture : admin                   | PATCH : mêmes champs + `is_active`, `regenerate_token: true`                                                                                                                                                                                        |
| GET, PATCH         | `intake/workspaces/<slug>/projects/<id>/email/`                          | Admin du projet                    | `{"is_enabled", "custom_address", "default_priority", "regenerate_tag"}` → adresse(s), `mailbox_configured`, `recent_messages`                                                                                                                      |
| POST               | `intake/workspaces/<slug>/projects/<id>/email/poll/`                     | Admin du projet                    | Relève tout de suite → `{"fetched", "created", "ignored", "refused", "errors"}` ; 400 si aucune boîte configurée                                                                                                                                    |
| GET                | `intake/workspaces/<slug>/projects/<id>/issues/<issue_id>/requester/`    | Admin, membre                      | Origine d'une demande : `source`, `source_label`, `source_email`, `requester_name`, `form_name`, `fields`, `customers` ; 404 pour une tâche qui ne vient pas de la réception                                                                        |
| GET, POST          | `intake/public/forms/<jeton>/`                                           | **Sans connexion**                 | Page HTML ; POST `application/x-www-form-urlencoded` (champs `title`, `description`, `name`, `email`, `priority`, `<clé du champ>`, `ticket`, `site_web` vide) → page de confirmation (201), erreurs (400), trop d'envois (429), indisponible (410) |
| GET, POST          | `intake/public/forms/<jeton>/submit/`                                    | **Sans connexion**                 | Même formulaire en JSON : GET → définition + `ticket` ; POST → 201 `{"status": "received"}`, 400 `{"error", "fields": {clé: message}}`, 429                                                                                                         |
| GET, POST          | `customers/workspaces/<slug>/issues/<issue_id>/customers/`               | Admin, membre                      | Clients liés à une tâche ; POST `{"customer_id"}` lie                                                                                                                                                                                               |
| DELETE             | `customers/workspaces/<slug>/issues/<issue_id>/customers/<customer_id>/` | Admin, membre                      | Retire le lien (tous les liens de ce client avec la tâche)                                                                                                                                                                                          |
| \*                 | `customers/workspaces/<slug>/customers/…`, `…/customer-properties/…`     | comme en v1                        | Mêmes vues que les chemins v1 du SDK, pour le front                                                                                                                                                                                                 |

Les demandes elles-mêmes (lister, accepter, refuser…) restent celles de Plane : `api/v1/workspaces/<slug>/projects/<id>/intake-issues/` (outil MCP officiel `intake`).

## MCP

| Besoin                                                             | Outil                                                                         | Actions                                                                                                                                                                  |
| ------------------------------------------------------------------ | ----------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Fiches clients                                                     | **`customer` (officiel)**                                                     | `list`, `retrieve`, `create`, `update`, `delete`, `list_workitems`, `manage_workitems` — sans modification                                                               |
| Propriétés des clients et leurs valeurs                            | **`customer_property` (officiel)**                                            | `list`, `retrieve`, `create`, `update`, `delete`, `get_values`, `set_values` — sans modification                                                                         |
| Demandes d'un client                                               | **`customer_request` (officiel)**                                             | `list`, `retrieve`, `create`, `update`, `delete` — sans modification                                                                                                     |
| Demandes de la réception (accepter, refuser…)                      | **`intake` (officiel)**                                                       | inchangé (routes de Plane)                                                                                                                                               |
| Formulaires publics, adresse e-mail, relève, origine d'une demande | `plus_project` (`plane_mcp/plus/plus_project.py`, outil regroupé des projets) | `intake_form_list`, `intake_form_create`, `intake_form_update`, `intake_form_delete`, `intake_email_get`, `intake_email_update`, `intake_email_poll`, `intake_requester` |
| Contact, téléphone, domaines d'un client ; clients d'une tâche     | `plus_project`                                                                | `customer_contact`, `customer_for_workitem`                                                                                                                              |

`plus_project` est créé sur la branche `lot-9` du MCP ; le lot 4 l'ajoute aussi (pilotage) : à fusionner (une seule ligne `plus_project` dans `PLUS_RESOURCES`, une ligne dans le README avec les actions des deux lots). Taille de la description des outils `plus_*` sur `lot-9` : 13 264 caractères pour un budget de 16 000 (`plus_project` : 3 150).

Commandes pour l'orchestrateur (instance locale, démonstration chargée ; `C` = `customer_acme_id`, `P` = `intake_project_id`, `I` = un des `intake_issue_ids`, `T` = l'id de la tâche `customer_issue_identifier`) :

```bash
cd ~/apps/plane-plus-mcp
export PLANE_API_KEY=<clé> PLANE_BASE_URL=http://localhost:8000 PLANE_WORKSPACE_SLUG=demo
uv run python scripts/plus_smoke.py customer '{"action":"list"}'
uv run python scripts/plus_smoke.py customer '{"action":"create","name":"Essai MCP","email":"contact@essai-mcp.fr","stage":"lead"}'
uv run python scripts/plus_smoke.py customer "{\"action\":\"retrieve\",\"customer_id\":\"$C\"}"
uv run python scripts/plus_smoke.py customer "{\"action\":\"list_workitems\",\"customer_id\":\"$C\"}"
uv run python scripts/plus_smoke.py customer "{\"action\":\"manage_workitems\",\"customer_id\":\"$C\",\"link_ids\":\"$I\"}"
uv run python scripts/plus_smoke.py customer_property '{"action":"list"}'
uv run python scripts/plus_smoke.py customer_property '{"action":"create","display_name":"Région","property_type":"TEXT"}'
uv run python scripts/plus_smoke.py customer_property "{\"action\":\"get_values\",\"customer_id\":\"$C\"}"
uv run python scripts/plus_smoke.py customer_request "{\"action\":\"list\",\"customer_id\":\"$C\"}"
uv run python scripts/plus_smoke.py customer_request "{\"action\":\"create\",\"customer_id\":\"$C\",\"name\":\"Essai MCP\",\"workitem_ids\":\"$I\"}"
uv run python scripts/plus_smoke.py intake "{\"action\":\"list\",\"project_id\":\"$P\"}"
uv run python scripts/plus_smoke.py plus_project "{\"action\":\"intake_form_list\",\"project_id\":\"$P\"}"
uv run python scripts/plus_smoke.py plus_project "{\"action\":\"intake_form_create\",\"project_id\":\"$P\",\"name\":\"Essai MCP\",\"fields\":\"[{\\\"label\\\":\\\"Téléphone\\\",\\\"type\\\":\\\"text\\\"}]\"}"
uv run python scripts/plus_smoke.py plus_project "{\"action\":\"intake_email_get\",\"project_id\":\"$P\"}"
uv run python scripts/plus_smoke.py plus_project "{\"action\":\"intake_email_poll\",\"project_id\":\"$P\"}"   # 400 sans boîte configurée
uv run python scripts/plus_smoke.py plus_project "{\"action\":\"intake_requester\",\"project_id\":\"$P\",\"workitem_id\":\"$I\"}"
uv run python scripts/plus_smoke.py plus_project "{\"action\":\"customer_contact\",\"customer_id\":\"$C\",\"phone\":\"0590 00 00 00\"}"
uv run python scripts/plus_smoke.py plus_project "{\"action\":\"customer_for_workitem\",\"workitem_id\":\"$T\"}"
```

## Accroches dans le code de Plane

| Fichier                                                                                                | Ce qui change                                                                                                 | Pourquoi                                                                                                  |
| ------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| `apps/web/app/routes/extended.ts`                                                                      | Route `:workspaceSlug/customers` (fichiers `apps/web/plus/customers/route/`) sous la mise en page des projets | Page « Clients » (5.4) ; point d'extension des routes prévu par Plane                                     |
| `apps/web/components/workspace/sidebar/sidebar-menu-items.tsx`                                         | `<PlusSidebarCustomersItem />` après l'entrée « Temps passé » du lot 3 (1 ligne + import)                     | Entrée « Clients » de la barre latérale, pour les administrateurs et membres                              |
| `apps/web/components/issues/issue-detail/sidebar-sections.tsx`                                         | `<PlusIssueCustomers />` après la propriété « Temps passé » du lot 3 (1 ligne + import)                       | Propriété « Clients » du détail d'une tâche (page et aperçu)                                              |
| `apps/web/app/(all)/[workspaceSlug]/(settings)/settings/projects/[projectId]/features/intake/page.tsx` | `<PlusIntakeSettings />` sous l'interrupteur « Activer la réception » (4 lignes + import)                     | Formulaires publics et adresse e-mail (5.1, 5.2) ; la page n'est ouverte qu'aux administrateurs du projet |
| `apps/web/components/inbox/content/issue-properties.tsx`                                               | `<PlusIntakeRequester />` à la fin des propriétés d'une demande (1 ligne + import)                            | Origine, demandeur, champs du formulaire et client d'une demande                                          |

Côté serveur : aucune (applications `plane_plus.intake` et `plane_plus.customers`, routes `api/plus/…` et `public_urls.py` du socle). Le formulaire public est servi par l'API du fork (page HTML autonome) plutôt que par l'application `space` de Plane : rien à construire ni à modifier côté `space`, et il marche derrière le même proxy que l'API.

Côté MCP : aucune modification d'un outil officiel ; `plane_mcp/plus/__init__.py` : `plus_project` ajouté à la ligne d'import et à `PLUS_RESOURCES` ; ligne `plus_project` dans `plane_mcp/plus/README.md`.

Points d'accroche « version payante » cherchés dans le front : Plane v1.5.1 ne laisse ni écran d'appel à payer, ni fichier `extended`, ni menu pour les clients, les formulaires de réception ou la réception par e-mail (seulement des textes de traduction `project_settings.features.intake.form/email` sans écran, et la valeur `EInboxIssueSource.FORMS` que le front affiche déjà en « Intake Form user »). Les accroches sont donc des ajouts d'une ligne dans des écrans existants.

Activation : `PLANE_EXTRA_APPS=…,plane_plus.customers,plane_plus.intake` (api, worker, beat-worker), puis `migrate`. Variables e-mail : voir « Configuration de la boîte e-mail ».

## Données de démonstration

`plane_plus/intake/demo.py:run(user, workspace, projects)` (idempotent ; crée aussi les clients si `plane_plus.customers` est activé), sur le premier projet (« Application mobile ») :

- réception activée ; formulaire public **« Signaler un problème »** (champs « Version de l'application » et « Appareil » : Android, iPhone, Tablette) ; adresse e-mail du projet activée ;
- clients **Acme Industrie** (domaine `acme-industrie.fr`, contact Jean Martin), **Boulangerie Ti Pain** (`tipain.gp`), **Mairie de Basse-Terre** (`ville-basseterre.fr`) ; propriétés **Offre** (Essentiel, Pro, Entreprise), **Licences**, **Renouvellement** renseignées pour les deux premiers ;
- trois demandes dans la réception : « La synchronisation des commandes échoue » (formulaire, jean.martin@acme-industrie.fr → rattachée à Acme), « Proposer l'export des factures en PDF » (formulaire, adresse gmail → aucun client), « Commande du matin non reçue » (e-mail de contact@tipain.gp → rattachée à Ti Pain, avec sa ligne dans le journal des messages) ;
- deux tâches du projet liées à Acme, et la demande « Tableau de bord des ventes » notée à la main.

Renvoie : `intake_workspace_slug`, `intake_project_id`, `intake_project_identifier`, `intake_form_id`, `intake_form_token`, `intake_form_path`, `intake_email_tag`, `intake_issue_ids`, `intake_request_title`, `customer_acme_id`, `customer_tipain_id`, `customer_mairie_id`, `customer_issue_identifier`.

Scénario de captures : `docs/plane-plus/scenarios/lot-9.py` (9 captures : formulaires du projet, modification d'un formulaire, demandes par e-mail, formulaire public rempli, confirmation, demande dans la réception avec son origine, fiche client, modification d'une fiche, propriété « Clients » d'une tâche). Il lit `PLANE_PLUS_API_URL` (défaut `http://localhost:8000`) pour ouvrir le formulaire public, et envoie une demande par ce formulaire.

## Vérifications faites

- **71 tests** `plane_plus/tests/test_customers.py` et `test_intake.py` :
  - services : domaines (normalisation, sous-domaines, messageries grand public refusées), création par correspondance (nom, référence externe), refus métier, notes nettoyées, propriétés de chaque type (nombre, liste, obligatoire, nom unique, fichier refusé), rattachement automatique d'une demande au client du domaine (et idempotence) ;
  - formulaire public : page sans connexion, envoi → demande `FORMS` dans la réception (état Triage, sans auteur, champs dans la description et dans `extra`), erreurs affichées avec la saisie conservée, champ piège, envoi trop rapide, ticket faux, limitation de débit par IP (429), désactivation (formulaire, réception du projet, interrupteur général → 410), version JSON, rattachement au client ;
  - e-mail : lecture d'un message (expéditeur, destinataires, texte, pièce jointe), une demande par message avec pièce jointe déposée (stockage simulé), **pas de doublon** sur un `Message-ID` relu, adresse dédiée, message sans projet, réception désactivée, adresse désactivée, **relève IMAP par un faux serveur en mémoire** (non lus traités puis marqués lus), boîte non configurée, réglages par l'API, origine d'une demande ;
  - droits (administrateur, membre, invité, membre de l'espace hors projet, personne extérieure, autre espace), accès par clé d'API ;
  - **routes compatibles SDK v1** : chaque requête du SDK reproduite (chemins, corps `model_dump`, alias `issue_ids`, paramètres) et chaque réponse validée avec les modèles pydantic du SDK recopiés à l'identique (`Customer`, `CustomerProperty`, `CustomerRequest`, `CustomerWorkItem`, `LinkCustomerWorkItemsResponse`, `CustomerPropertyValues`, réponses paginées) ; routes servies par plane-plus et pas par Plane ;
  - tâche planifiée inscrite (idempotent) et sans effet sans configuration ; données de démonstration (idempotentes).
- **Suite complète de Plane** avec `plane_plus.core,plane_plus.cycles,plane_plus.customers,plane_plus.intake` : 1909 passés, 208 ignorés (tests des lots non activés), aucun échec. `migrations_lockfile.txt` de Plane inchangé.
- **Essai réel du MCP** contre un serveur d'essai du lot (conteneur de test, `runserver`, démonstration chargée, clé d'API) avec `scripts/plus_smoke.py` : outils officiels **`customer`** (`list`, `create` deux fois sans doublon, `retrieve`, `update`, `list_workitems` avec et sans `search`, `manage_workitems` lien et retrait), **`customer_property`** (`list`, `create` texte et liste, refus d'un nom en double, `get_values`), **`customer_request`** (`list`, `create` avec `workitem_ids`), **`intake`** (`list` : les demandes du formulaire et de l'e-mail) ; `plus_project` (les 10 actions ; `intake_email_poll` répond l'erreur attendue sans boîte configurée). Cet essai a révélé qu'une tâche encore dans la réception (état Triage) n'était pas liable à un client : corrigé et couvert par un test. Page publique du formulaire servie (200).
- MCP : `uv run ruff check plane_mcp`, `ruff format --check`, `uv run pytest -q` : 1720 passés (dont conformité : 4 outils `plus_*` au plus, budget de description, README).
- Front : `oxlint --deny-warnings plus` et `oxfmt --check plus` sans remarque ; `pnpm turbo run check:types --filter=web` : aucune erreur dans les fichiers du lot ; il reste 2 erreurs dans `apps/web/plus/wiki/home.tsx` (lot 6, déjà présentes sur la base `81268bee1f` : `toReversed` hors de la bibliothèque ES ciblée, paramètre `page` sans type), non corrigées ici.
- Non fait : le scénario de captures n'a pas été lancé (il demande l'instance locale fusionnée `plane-plus-dev`, réservée à l'orchestrateur) ; aucun essai avec un vrai serveur IMAP.

## Limites connues

- **Textes en français uniquement**, hors du système de traduction de Plane (comme les autres lots).
- **Une seule boîte IMAP** pour l'instance (pas de boîte par projet) ; pas d'envoi d'accusé de réception au demandeur ; les réponses à un même fil créent une nouvelle demande (pas de rattachement par `In-Reply-To`).
- **Pas de pièce jointe par le formulaire public.**
- **Client v2 du SDK non servi** (`api/v2/workspaces/<slug>/customers/`) ; propriétés de type fichier refusées ; pas de logo de client.
- **Pas d'archivage des clients** depuis le front (le champ `archived_at` existe ; un client archivé n'est plus proposé au rattachement).
- La liste des clients du front charge 500 fiches au plus.
- **Le front ne vérifie pas que les extensions sont activées côté serveur** (voir `PATCHES.md`).
