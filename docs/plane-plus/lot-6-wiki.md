# Lot 6 : wiki

Fait le 03/12/2026 sur la branche `lot-6` (Plane v1.5.1). Application serveur `plane_plus.wiki`, front dans `apps/web/plus/wiki/`, serveur temps réel : type de document `workspace_page` (`apps/live/src/plus/`).

## Ce que fait chaque fonctionnalité

| #   | Fonctionnalité                     | Où la trouver                                                                                                     | Comportement                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| --- | ---------------------------------- | ----------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 4.1 | Wiki de l'espace de travail        | Barre latérale > Wiki (`/<espace>/wiki`), page : `/<espace>/wiki/<page>`                                          | Des pages qui n'appartiennent à aucun projet. Accueil (collections, pages récentes), arborescence à gauche, éditeur collaboratif temps réel de Plane (le même que les pages de projet : mentions, images, plan, historique des versions en lecture). Une page publique est modifiable par les administrateurs et membres de l'espace ; une page privée par son propriétaire seul (et ceux avec qui elle est partagée).                                                                                                                                                                                          |
| 4.2 | Collections du wiki                | Arborescence du wiki (icône dossier : « Nouvelle collection », roue : « Gérer la collection »)                    | Une collection regroupe des pages du wiki. **Publique** : visible de tous les membres de l'espace. **Privée** : visible de son propriétaire et de ses membres seulement, chacun en lecture ou en modification. La visibilité est fixée à la création. Supprimer une collection ne supprime jamais ses pages : elles sont archivées (par défaut) ou deviennent « non classées ».                                                                                                                                                                                                                                 |
| 4.8 | Pages imbriquées                   | Wiki : arborescence, « + » au survol d'une page ; partout : menu « … » > « Nouvelle sous-page », « Ranger sous… » | Une page peut avoir une page parente, à toute profondeur (dans le wiki comme dans un projet). Ranger une page sous une autre déplace aussi ses sous-pages ; dans le wiki elles rejoignent la collection de leur nouvelle parente. Une page ne peut pas être rangée sous elle-même ni sous une de ses sous-pages, ni passer du wiki à un projet. Archiver une page archive ses sous-pages ; supprimer une page fait remonter ses sous-pages d'un niveau (comme Plane). Fil d'Ariane des pages parentes dans le wiki et dans les projets. Dans la liste des pages d'un projet, chaque page déplie ses sous-pages. |
| 4.9 | Pages partagées avec des personnes | Menu « … » d'une page > « Partager… » ; wiki : section « Partagées avec moi »                                     | Partager une page (du wiki ou d'un projet, publique ou privée) avec des membres nommés, en lecture ou en modification. Un partage **ajoute** des droits, il n'en retire jamais : il ouvre une page privée, ou donne la modification à un invité. Pour une page de projet, la personne doit être membre du projet. Un partage ne vaut que tant que la personne reste membre de l'espace (et du projet). La page partagée s'ouvre depuis « Partagées avec moi », dans le wiki.                                                                                                                                    |

## Droits

| Action                                              | Qui                                                                                                                               |
| --------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| Voir le wiki                                        | Membres actifs de l'espace. Les invités de l'espace ne voient que ce qu'on leur partage et les collections dont ils sont membres. |
| Créer une page ou une collection dans le wiki       | Administrateurs et membres de l'espace                                                                                            |
| Modifier une page publique du wiki                  | Administrateurs et membres ; dans une collection privée : son propriétaire et ses membres « modification »                        |
| Voir / modifier une page privée                     | Son propriétaire, et les personnes avec qui elle est partagée (à leur niveau)                                                     |
| Changer la visibilité, archiver, supprimer une page | Son propriétaire ; un administrateur de l'espace (page publique du wiki) ou du projet (page de projet)                            |
| Partager une page                                   | Son propriétaire ; pour une page publique, toute personne qui peut la modifier                                                    |
| Gérer une collection (nom, membres, suppression)    | Son propriétaire ; un administrateur de l'espace pour une collection publique (une collection privée reste à son propriétaire)    |
| Ranger une page dans une collection                 | Quelqu'un qui peut modifier la page et la collection                                                                              |
| Pages de projet                                     | Règles de Plane (membres du projet ; invités en lecture si le projet l'autorise), plus les partages                               |

Un refus de lecture répond toujours **404**, pour ne jamais confirmer qu'une page privée existe. Les règles sont toutes dans `plane_plus/wiki/access.py` (`page_access(user, page)` → `None`, 0 lecture, 1 commentaire lu comme lecture, 2 modification).

## Données (modèle pour le lot 7)

**Une page du wiki est une page de Plane** (table `pages`) avec `is_global = True` et sans lien `project_pages`. Le modèle `Page` de Plane avait déjà tout ce qu'il faut : `workspace`, `is_global`, `parent` (hiérarchie), `access`, `description_binary` (Yjs), `PageVersion` (versions). Rien n'est dupliqué : l'éditeur, le serveur temps réel, les versions (`track_page_version`), les mentions (`page_transaction` → `page_logs`) et les images (`file_assets` avec `page_id`) marchent pour les pages du wiki comme pour les pages de projet.

| Table                          | Contenu                                                                                                     |
| ------------------------------ | ----------------------------------------------------------------------------------------------------------- |
| `plus_wiki_collections`        | Collections : espace, nom, visibilité (0 publique, 1 privée), propriétaire, `logo_props`, `sort_order`      |
| `plus_wiki_collection_members` | Membres d'une collection, avec leur niveau (0 lecture, 1 commentaire, 2 modification) ; unique par personne |
| `plus_wiki_page_collections`   | Rangement d'une page du wiki dans une collection (une au plus par page, `OneToOne`) avec sa position        |
| `plus_page_shares`             | Partages : page (wiki ou projet), personne, niveau ; unique par page et personne                            |

Aucune colonne n'est ajoutée aux tables de Plane. Une sous-page du wiki est toujours rangée dans la collection de sa parente (chaque page a sa ligne dans `plus_wiki_page_collections`).

**Pour le lot 7** : l'historique des versions lit déjà `PageVersion` (route `pages/<id>/versions/` ci-dessous) ; seule la restauration manque (le front du wiki répond « arrivera avec l'historique des versions »). Une page du wiki se reconnaît à `is_wiki: true` dans les réponses, et à `acl.is_wiki_page(page)` côté serveur.

## Points d'entrée du front (pour le lot 7)

| Fichier                                           | Rôle                                                                                                                                                                              |
| ------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `plus/wiki/store.ts`                              | Store des pages ouvertes depuis le wiki (`EPageStoreType.WORKSPACE`), mêmes méthodes que le store des pages de projet + arborescence et collections. `getPlusWikiPageStore(root)` |
| `plus/wiki/page.ts`                               | `PlusWikiPage` : sous-classe de `BasePage` de Plane ; droits lus dans la réponse du serveur (`current_user_access`, `can_manage`, `can_share`)                                    |
| `plus/wiki/page-detail.tsx`                       | Page du wiki : `PageRoot` de Plane avec `documentType: "workspace_page"` ; handlers (versions, binaire, recherche d'entités) à compléter au lot 7                                 |
| `plus/wiki/layout.tsx`, `sidebar.tsx`, `home.tsx` | Cadre du wiki, arborescence, accueil                                                                                                                                              |
| `plus/wiki/page-actions.tsx`                      | `usePlusPageActions` : éléments « Nouvelle sous-page », « Partager… », « Ranger sous… » du menu « … » de toute page                                                               |
| `plus/wiki/service.ts`                            | Tous les appels à `api/plus/wiki/`                                                                                                                                                |

Le serveur temps réel ouvre une page du wiki (ou une page partagée) avec `documentType=workspace_page` : `apps/live/src/plus/wiki-page.service.ts` charge et enregistre par `api/plus/wiki/workspaces/<slug>/pages/<id>/` (`description/`, `mentions/`) et vérifie l'accès par `.../live-access/`. Le document Yjs est nommé par l'identifiant de la page : une page de projet partagée, ouverte par son propriétaire dans le projet et par la personne invitée dans le wiki, est bien **le même document** temps réel.

## API

Toutes les routes acceptent la session (front) et la clé d'API `X-API-Key` (API, MCP). Erreurs métier : 400 `{"error": "message en français"}`.

### Compatibles SDK `plane-sdk` 0.3.3 (API v1) — `public_urls.py`

Plane open source ne sert aucune de ces routes. Elles suivent exactement les chemins de `plane/api/pages.py` et `plane/api/collections/` et les modèles pydantic `Page`, `Collection`, `CollectionMember`, `CollectionPage`, `CollectionBranchPage`, `CollectionPageSearchResult` (réponses paginées au format `PaginatedResponse` de Plane : `results`, `next_cursor`, `total_count`…).

| Méthode                    | Chemin (`/api/v1/workspaces/<slug>/…`)           | Droits / effet                                                                                                                                                                                                                                                                                                                                                 |
| -------------------------- | ------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --- | --- |
| GET / POST                 | `pages/`                                         | Pages du wiki visibles (paginées) / crée : `{"name", "description_html", "access"?, "parent_id"?, "collection_id"?}`                                                                                                                                                                                                                                           |
| GET / PATCH / PUT / DELETE | `pages/<page_id>/`                               | Page du wiki (404 pour une page de projet). PATCH : `name`, `description_html`, `access`, `is_locked`, `parent_id` (déplace). PUT (SDK) : même mise à jour partielle, modèle `UpdatePage`. Contenu écrit par le serveur temps réel (voir lot 7) : 502 et rien d'écrit s'il ne répond pas. Page verrouillée ou archivée : 400. DELETE : page archivée seulement |
| POST / DELETE              | `pages/<page_id>/archive/`                       | Archive (avec les sous-pages) / restaure                                                                                                                                                                                                                                                                                                                       |
| GET / POST                 | `projects/<project_id>/pages/`                   | Pages d'un projet (avec `parent_id` à la création)                                                                                                                                                                                                                                                                                                             |
| GET / PATCH / PUT / DELETE | `projects/<project_id>/pages/<page_id>/`         | Page de projet (mêmes règles que ci-dessus)                                                                                                                                                                                                                                                                                                                    |
| POST / DELETE              | `projects/<project_id>/pages/<page_id>/archive/` | Archive / restaure                                                                                                                                                                                                                                                                                                                                             |
| GET / POST                 | `collections/`                                   | Collections visibles (tableau) / crée `{"name", "access": 0 ou 1}`                                                                                                                                                                                                                                                                                             |
| GET / PATCH / DELETE       | `collections/<id>/`                              | PATCH `{"name"?, "sort_order"?, "logo_props"?}` (changer `access` : 400). DELETE `?archive_pages=false` pour ne pas archiver                                                                                                                                                                                                                                   |
| GET / POST                 | `collections/<id>/pages/`                        | Pages rangées (`?parent_id=`, `?search=`, pagination) / range `{"page_ids": [...]}` → `CollectionPage[]`                                                                                                                                                                                                                                                       |
| GET                        | `collections/<id>/pages-search/?search=`         | Pages modifiables pas encore dans la collection                                                                                                                                                                                                                                                                                                                |
| PATCH / DELETE             | `collections/<id>/pages/<page_collection_id>/`   | `{"collection": <autre id>}` déplace, `{"sort_order"}` réordonne / sort la page de la collection                                                                                                                                                                                                                                                               |
| GET / POST                 | `collections/<id>/members/`                      | Membres / ajoute `{"member": <user id>, "access": 0                                                                                                                                                                                                                                                                                                            | 1   | 2}` |
| PATCH / DELETE             | `collections/<id>/members/<member_id>/`          | Change le niveau / retire                                                                                                                                                                                                                                                                                                                                      |

### Propres à plane-plus — `api/plus/wiki/workspaces/<slug>/…`

| Méthode              | Chemin                                            | Rôle                                                                                                      |
| -------------------- | ------------------------------------------------- | --------------------------------------------------------------------------------------------------------- | --------------------------------------- |
| GET                  | `tree/?archived=true`                             | `{pages: [{id, name, parent_id, collection_id, access, …}], collections: [...], can_create}`              |
| GET                  | `shared-pages/`                                   | Pages partagées avec moi                                                                                  |
| GET                  | `projects/<project_id>/page-tree/`                | Pages d'un projet avec les sous-pages (la liste de Plane les cache)                                       |
| POST                 | `pages/`                                          | Crée une page du wiki (comme v1)                                                                          |
| GET / PATCH / DELETE | `pages/<id>/`                                     | **Toute** page lisible (wiki, partagée, projet) ; champs `current_user_access`, `can_manage`, `can_share` |
| POST / DELETE        | `pages/<id>/archive/`                             | Archive / restaure                                                                                        |
| POST                 | `pages/<id>/move/`                                | `{"parent_id": <id ou null>}`                                                                             |
| POST                 | `pages/<id>/collection/`                          | `{"collection_id": <id ou null>}`                                                                         |
| GET                  | `pages/<id>/breadcrumb/`, `children/`             | Pages parentes (racine d'abord) / sous-pages directes                                                     |
| GET / PATCH          | `pages/<id>/description/`                         | Contenu Yjs (binaire), comme Plane ; PATCH enregistre aussi une version (`track_page_version`)            |
| GET                  | `pages/<id>/mentions/`, `live-access/?action=view | edit`, `versions/`, `versions/<id>/`                                                                      | Pour le serveur temps réel et l'éditeur |
| GET / POST           | `pages/<id>/shares/`                              | Partages / partage `{"member": <user id>, "access": 0                                                     | 2}`(ou`"view"`, `"edit"`)               |
| PATCH / DELETE       | `pages/<id>/shares/<share_id>/`                   | Change le niveau / retire (la personne concernée peut toujours retirer son partage)                       |
| …                    | `collections/…`                                   | Mêmes vues que les routes v1 des collections                                                              |

## MCP

- **Outil officiel `page`** (SDK, sans modification) : `list`, `retrieve`, `create` (avec `parent_id` ou `collection_id`), `update`, `archive`, `delete`, `set_collection` — sans `project_id` pour le wiki, avec pour une page de projet.
- **Outil officiel `collection`** (SDK, sans modification) : toutes ses actions (`list`, `create`, `update`, `delete`, `list_pages`, `search_pages`, `add_pages`, `remove_page`, `list_members`, `add_member`, `update_member`, `remove_member`).
- **Outil `plus_wiki`** (`plane_mcp/plus/wiki.py`) : `tree`, `project_tree`, `shared_with_me`, `children`, `breadcrumb`, `move` (ranger une page sous une autre : l'outil officiel ne sait pas re-parenter), `list_shares`, `share`, `unshare`.

Commandes d'essai (dans `~/apps/plane-plus-mcp-wt/lot-6`, instance locale avec la démo) :

```bash
export PLANE_API_KEY=<clé> PLANE_BASE_URL=http://localhost:8000 PLANE_WORKSPACE_SLUG=demo
uv run python scripts/plus_smoke.py page '{"action": "list"}'
uv run python scripts/plus_smoke.py page '{"action": "create", "name": "Essai MCP", "description_html": "<p>Bonjour</p>"}'
uv run python scripts/plus_smoke.py page '{"action": "create", "name": "Sous-page MCP", "description_html": "<p></p>", "parent_id": "<id ci-dessus>"}'
uv run python scripts/plus_smoke.py collection '{"action": "list"}'
uv run python scripts/plus_smoke.py collection '{"action": "create", "name": "Essai", "access": "private"}'
uv run python scripts/plus_smoke.py page '{"action": "set_collection", "page_id": "<id>", "collection_id": "<id collection>"}'
uv run python scripts/plus_smoke.py collection '{"action": "list_pages", "collection_id": "<id collection>"}'
uv run python scripts/plus_smoke.py collection '{"action": "add_member", "collection_id": "<id>", "user_id": "<user>", "member_access": "edit"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action": "tree"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action": "move", "page_id": "<id>", "parent_id": "<id parente>"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action": "share", "page_id": "<id>", "user_id": "<user>", "member_access": "view"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action": "shared_with_me"}'
uv run python scripts/plus_smoke.py page '{"action": "archive", "page_id": "<id>"}'
uv run python scripts/plus_smoke.py page '{"action": "delete", "page_id": "<id>"}'
```

Modification du MCP : `tests/tools/conftest.py` (fixture `spy`), déclarée **M2** dans `PATCHES.md` du MCP — le test générique « chaque action atteint le SDK » appelait réellement le réseau pour les outils `plus_*` (12 échecs déjà présents au lot 1) ; l'appel est maintenant enregistré sans réseau.

## Accroches dans le code de Plane

| Fichier                                                                                                 | Ce qui change                                                                                                                                | Pourquoi                                                                          |
| ------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| `apps/api/plane/app/views/page/base.py`                                                                 | `PageViewSet.get_queryset` : filtre `parent__isnull=True` seulement pour la liste (1 ligne + commentaire)                                    | 4.8 : une sous-page de projet doit s'ouvrir (et se créer) par les routes de Plane |
| `apps/live/src/types/index.ts`                                                                          | `TDocumentTypes` accepte `"workspace_page"`                                                                                                  | 4.1 : pages du wiki dans le serveur temps réel                                    |
| `apps/live/src/lib/auth.ts`                                                                             | `workspace_page` autorisé ; le type de document est passé à `getPageAccess`                                                                  | Droits du wiki à chaque connexion                                                 |
| `apps/live/src/services/user.service.ts`                                                                | `getPageAccess(…, documentType)` : `api/plus/wiki/…/live-access/` pour `workspace_page`                                                      | Idem                                                                              |
| `apps/live/src/services/page/handler.ts`                                                                | `workspace_page` → `PlusWikiPageService` (`apps/live/src/plus/wiki-page.service.ts`)                                                         | Charger et enregistrer par `api/plus/wiki/`                                       |
| `apps/live/tests/lib/auth.test.ts`, `apps/live/tests/services/user.service.test.ts`                     | Attentes mises à jour (`workspace_page` accepté, 5ᵉ argument) + 2 tests                                                                      | Tests de Plane touchés par l'accroche                                             |
| `apps/web/app/routes/extended.ts`                                                                       | Routes `:workspaceSlug/wiki` et `:workspaceSlug/wiki/:pageId` (point d'extension prévu par Plane)                                            | 4.1                                                                               |
| `apps/web/app/(all)/[workspaceSlug]/(projects)/wiki/` (3 fichiers nouveaux)                             | Fichiers de route qui affichent `plus/wiki/`                                                                                                 | 4.1                                                                               |
| `apps/web/components/workspace/sidebar/workspace-menu.tsx`                                              | Entrée « Wiki » (icône livre)                                                                                                                | 4.1                                                                               |
| `apps/web/hooks/store/use-page-store.ts`                                                                | `EPageStoreType.WORKSPACE` → store du wiki (`getPlusWikiPageStore`) ; conversion de type sur la branche projet                               | Les composants de Plane (`PageRoot`, menus) servent aussi les pages du wiki       |
| `apps/web/components/pages/dropdowns/actions.tsx`                                                       | Éléments et fenêtres de `usePlusPageActions` ajoutés au menu « … » ; `_movePageModal` (variable inutilisée de Plane, pour le lint du commit) | 4.8, 4.9                                                                          |
| `apps/web/components/pages/list/block.tsx`                                                              | `<PlusProjectSubPages />` sous chaque page                                                                                                   | 4.8 : arborescence dans la liste des pages d'un projet                            |
| `apps/web/app/(all)/[workspaceSlug]/(projects)/projects/(detail)/[projectId]/pages/(detail)/header.tsx` | Pages parentes (`usePlusAncestorCrumbs`) dans le fil d'Ariane                                                                                | 4.8                                                                               |

`PLANE_EXTRA_APPS` doit contenir `plane_plus.wiki` (API, worker, beat). Le serveur temps réel n'a pas de réglage : il appelle `api/plus/wiki/` dès qu'un client ouvre une page du wiki.

## Données de démonstration

`plane_plus/wiki/demo.py:run(user, workspace, projects)` (relançable sans doublon) crée :

- une seconde personne, **Camille Martin** (`camille@plane-plus.local`, même mot de passe que la démo), membre de l'espace et des projets ;
- la collection publique **Procédures** : « Accueil de l'équipe » › « Arrivée d'un nouveau collaborateur » › « Checklist du premier jour », et « Astreinte et incidents » ;
- la collection privée **Direction** (Camille en lecture) avec « Budget 2027 » ;
- « Glossaire » (non classée) et la page privée « Notes de réunion client », partagée avec Camille en modification ;
- dans le premier projet : « Spécifications » › « API d'authentification », et la page privée « Rétrospective du sprint 12 » partagée avec Camille en lecture.

Elle renvoie les identifiants (`wiki_home`, `wiki_onboarding`, `wiki_checklist`, `wiki_budget`, `wiki_glossary`, `wiki_shared`, `collection_procedures`, `collection_direction`, `project_id`, `project_specs`, `project_auth`, `project_retro`, `colleague_email`) utilisés par `docs/plane-plus/scenarios/lot-6.py` (7 captures).

## Vérifications faites

- 52 tests `plane_plus/tests/test_wiki.py` : règles d'accès (administrateur, membre, invité, non-membre, autre espace), sous-pages (boucles, mélange wiki/projet, archivage, suppression), collections (privées, membres, déplacement, suppression), partages (page privée, invité, page de projet, perte de l'accès), API du front, serveur temps réel (`live-access`), accès par clé d'API, et chaque route compatible SDK validée avec les modèles pydantic du SDK (`tests/sdk_models.py`, recopiés de plane-sdk 0.3.3 car le SDK s'installe sous le nom de paquet `plane`, le même que l'API).
- Suite complète de Plane avec `plane_plus.core,plane_plus.cycles,plane_plus.wiki`.
- Serveur temps réel : `tsc`, tests vitest (75), lint et format.
- Front : `check:types`, `oxlint plus`, `oxfmt --check plus`.
- MCP : `ruff`, tests unitaires (les 6 échecs restants existaient avant le lot 6 : documentation et budget de la liste d'outils, voir « Limites »).

**Pas d'essai dans l'application locale** : la pile `plane-plus-dev` est réservée à l'orchestrateur. Le scénario `docs/plane-plus/scenarios/lot-6.py` fait ce parcours.

## Limites connues

- **Textes en français uniquement**, comme au lot 1.
- **Pas de restauration de version ni de copie de page dans le wiki** : l'historique se lit, la restauration arrive au lot 7 ; « Faire une copie » est masqué pour les pages du wiki.
- **Pas de favoris pour les pages du wiki** (les favoris de Plane sont liés à un projet).
- **Pas de glisser-déposer** dans l'arborescence : on range une page par « Ranger sous… ».
- **Le niveau « commentaire »** (SDK) est accepté et se comporte comme la lecture : les commentaires de pages (4.10) ne sont pas faits.
- **Export PDF d'une page du wiki** : non vérifié (le serveur temps réel exporte en type `project_page`).
- **Images d'une page du wiki** : envoyées au niveau de l'espace (pas de projet) par le mécanisme de Plane ; à vérifier lors de l'essai réel.
- **Recherche de Plane** (Ctrl+K) : ne trouve pas les pages du wiki (elle filtre par projet) — prévu au lot 8.
- **MCP** : 6 tests du dépôt MCP échouaient déjà avant ce lot (`test_docs` : le README ne liste pas les outils `plus_*` ; `test_conformance` : nom de module `cycles.py`/`wiki.py` ≠ `plus_cycle`/`plus_wiki`, ordre des ressources figé, taille de la liste d'outils au-delà du budget). À trancher par l'orchestrateur pour tous les lots.
