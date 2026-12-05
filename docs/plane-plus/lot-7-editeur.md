# Lot 7 : éditeur de pages

Fait le 04/12/2026 sur la branche `lot-7` (Plane v1.5.1). Application serveur `plane_plus.editor` (demande `plane_plus.wiki`), front dans `apps/web/plus/editor/`, blocs de l'éditeur dans `packages/editor/src/plus/`, restauration par le serveur temps réel dans `apps/live/src/plus/`.

Les trois fonctionnalités valent pour les pages de projet, les pages du wiki et les pages partagées (droits du lot 6, `plane_plus.wiki.access`).

## Ce que fait chaque fonctionnalité

| #   | Fonctionnalité                   | Où la trouver                                                                                           | Comportement                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| --- | -------------------------------- | ------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 4.4 | Historique des versions de pages | Page > panneau de droite > « Historique des versions » ; une version s'ouvre en lecture seule           | Liste des versions (auteur, date), aperçu, **« Mettre en évidence les modifications »** : comparaison avec le contenu actuel, bloc par bloc (titres, paragraphes, éléments de liste, lignes de tableau, tâches, diagrammes), mots ajoutés et retirés dans un bloc modifié, blocs identiques repliés. **« Restaurer »** passe par le serveur temps réel : les personnes qui éditent la page reçoivent le contenu restauré en direct, le titre ne change pas, et le contenu d'avant reste dans l'historique (une version « avant » figée, puis la version restaurée, qui reçoit les modifications suivantes). Une version restaurée est signalée par l'API (`restored_from`). |
| 4.5 | Tâches intégrées dans une page   | Éditeur : « / » > « Tâche » ; détail d'une tâche : section « Pages liées »                              | Le bloc vide propose une recherche par identifiant (`PRJ-12`) ou par mot du titre, parmi les projets où l'on peut lire les tâches. Le bloc affiche l'identifiant, le titre (lien vers la tâche), l'état, la priorité et les responsables, relus toutes les 30 s et au retour sur l'onglet. Tâche supprimée ou projet inaccessible : « Tâche inaccessible ». À chaque enregistrement d'une page, ses blocs « tâche » deviennent des liens page ↔ tâche ; le détail de la tâche liste les pages qui la citent (bloc ou lien posé par l'API), seulement celles que la personne peut ouvrir.                                                                                    |
| 7.8 | Diagrammes Draw.io               | Éditeur : « / » > « Diagramme Draw.io » ; sur un diagramme : « Modifier le diagramme » (ou double-clic) | L'éditeur diagrams.net s'ouvre en plein écran (iframe en mode « embed », protocole JSON par `postMessage`, en français). « Enregistrer » ou « Enregistrer et quitter » demande à diagrams.net un **SVG modifiable** (le XML du diagramme est dedans) : l'API le garde comme **fichier joint de la page** (`file_assets`, type `PAGE_DESCRIPTION`) et garde le XML. Chaque enregistrement crée une **révision** qui ne change plus : une ancienne version de la page retrouve le diagramme tel qu'il était. URL de diagrams.net réglable pour une instance hors ligne (`PLUS_DRAWIO_URL`).                                                                                   |

### Ce que Plane faisait déjà, et ce qui manquait

- **Versions** : Plane 1.5.1 a la table `page_versions`, le panneau d'historique et un bouton « Restaurer » (le navigateur vide l'éditeur et y recolle le HTML de la version). Mais **aucune version n'était jamais enregistrée** : la tâche `track_page_version` lit `page.description`, qui n'existe pas (le champ s'appelle `description_json`), et l'erreur est avalée. Corrigé (2 lignes, voir « Accroches »). Conservation (inchangée) : 20 versions par page au plus (la tâche et le nettoyage quotidien `delete-page-versions` suppriment les plus anciennes) ; les enregistrements d'une même personne à moins de 10 minutes d'intervalle se fusionnent dans la même version.
- **Bloc « tâche »** : Plane a le nœud `issue-embed-component` (il est dans le schéma du serveur temps réel) mais pas son rendu ni de commande pour l'insérer dans la version open source.
- **SDK `plane-sdk`** : il n'a rien pour les versions de pages ni pour Draw.io ; il a les liens page ↔ tâche (`work_items.pages`), que Plane open source ne sert pas : le fork les sert (voir « API »).

## Restauration : pourquoi par le serveur temps réel

Une page ouverte est un document Yjs en mémoire dans `apps/live`, enregistré toutes les 10 secondes. Écrire la base directement serait écrasé au prochain enregistrement, et les éditeurs ouverts ne verraient rien. Le chemin retenu :

1. L'API (`restore_version`) refuse une page verrouillée ou archivée, une version identique au contenu actuel ; fige le contenu actuel dans une version (sauf s'il y est déjà), ajoute la version restaurée en dernier, et crée un **ticket** de restauration (journal `plus_page_version_restores`, valable 10 minutes, pour cette page).
2. Elle appelle `POST <live>/plus/pages/<id>/replace-content/` avec le secret partagé `LIVE_SERVER_SECRET_KEY` (le même que Plane utilise déjà entre l'API et le serveur temps réel).
3. Le serveur temps réel ouvre le document par une **connexion directe** de Hocuspocus (il le charge s'il ne l'est pas), remplace le fragment `default` (le corps, pas le titre) dans **une transaction**, et l'enregistre aussitôt. Les éditeurs connectés reçoivent la transaction comme toute modification (un paragraphe tapé au même instant est gardé) ; avec plusieurs serveurs temps réel, l'extension Redis la diffuse.
4. Cet enregistrement (et le chargement éventuel) passe par les routes « ticket » `api/plus/editor/live/pages/<id>/…`, qui demandent le secret **et** le ticket : la page est enregistrée au nom de la personne qui restaure (version, mentions).

Si le serveur temps réel ne répond pas, rien n'est appliqué : la version préparée est retirée et l'API répond 400 « Le serveur temps réel n'a pas pu appliquer la restauration ». Le bouton « Restaurer » du panneau de Plane utilise ce même chemin (accroche dans `main-content.tsx`).

### Écriture du contenu par l'API (PUT / PATCH des pages)

Même chemin pour `PUT` (SDK : `update_workspace_page`, `update_project_page`, outil MCP `page` action `update`) et `PATCH` des routes de pages (API v1 et `api/plus/wiki/`) quand `description_html` change : l'API (`write_through_live`) crée un ticket d'écriture (`plus_page_content_writes`, effacé dès la réponse), puis demande au serveur temps réel de remplacer le corps (HTML converti par `getBinaryDataFromDocumentEditorHTMLString`, le convertisseur qu'il emploie déjà pour ouvrir une page qui n'a qu'un HTML) et, si le nom change, le fragment `title`. Le serveur temps réel enregistre la page par les routes « ticket » : document Yjs, `description_binary` et `description_html` restent cohérents, même si la page est ouverte. Ensuite seulement, l'API enregistre les autres champs.

- Serveur temps réel injoignable, non configuré ou page non enregistrée : **502** et rien n'est écrit.
- `PUT` avec un nom seul passe aussi par le serveur temps réel (le titre de l'éditeur vient du document Yjs). `PATCH` avec un nom seul reste une écriture en base : c'est la route qu'appelle le serveur temps réel quand on renomme la page dans l'éditeur.
- Le remplacement copie les nœuds avec tous leurs attributs : `Y.XmlElement.clone()` ne gardait que les attributs texte, et une restauration ramenait les titres de niveau 2 et 3 au niveau 1.

**Réglage** : l'API joint le serveur temps réel par `LIVE_BASE_URL` + `LIVE_BASE_PATH` (réglage de Plane, `settings.LIVE_URL`). Si cette adresse n'est pas joignable depuis le conteneur de l'API (ex. pile locale : `http://localhost:3100` depuis le conteneur), définir **`PLUS_LIVE_URL`** (ex. `http://host.docker.internal:3100/live`). `LIVE_SERVER_SECRET_KEY` doit être le même dans l'API et le serveur temps réel (c'est déjà le cas dans les `.env` de Plane).

## Diagrammes Mermaid

Bloc « diagramme Mermaid » des pages (wiki et projets), ajouté après le lot 7 sur le modèle du bloc Draw.io : nœud `plusMermaid` dans le schéma partagé avec le serveur temps réel (`packages/editor/src/plus/mermaid-config.ts`), vue dans `mermaid-block.tsx`, rendu dans `mermaid-render.ts`.

- **Insertion** : commande « / » « Diagramme Mermaid » (modèle de flowchart, ouvert en mode « Source »), ou ` ```mermaid ` suivi d'une espace en début de ligne. Un bloc de code dont la langue devient `mermaid` (collage) est converti.
- **Deux modes** : « Aperçu » (le diagramme ; double-clic pour modifier) et « Source » (le texte, aperçu en direct dessous). Le source est le texte du nœud : il se modifie à plusieurs en direct, comme un bloc de code. `Ctrl+Entrée` sort du bloc.
- **Erreur de syntaxe** : encadré « Le diagramme Mermaid contient une erreur » avec le message de Mermaid ; le reste de la page n'est pas touché.
- **Thème** : clair ou sombre selon le thème de l'application (suivi en direct).
- **Zoom et navigation** (`mermaid-viewer.tsx`, calculs dans `mermaid-zoom.ts`) : le diagramme est ajusté à la largeur de la page (hauteur plafonnée à 560 px, un petit diagramme n'est pas agrandi). Au survol, une barre « − », pourcentage, « + », « Ajuster à la zone » et « Plein écran ». On déplace le diagramme en le faisant glisser ; `Ctrl` (ou `⌘`) + molette zoome sous le pointeur, la molette seule fait défiler la page. Le **plein écran** montre le diagramme en grand (un petit diagramme est agrandi jusqu'à 300 %) : la molette zoome, glisser déplace, `+` `−` `0` et les flèches zooment, ajustent et déplacent, `Échap` ou « Fermer » referme. Zoom de 5 % à 800 %. Un diagramme très large garde au moins 120 px de haut dans la page.
- **Lecture seule** (page verrouillée, droits en lecture, aperçu d'une version) : le diagramme seul, sans les onglets « Aperçu » / « Source » ; le zoom et le plein écran restent (double-clic : plein écran). Plane 1.5.1 ne publie pas de pages (`apps/space` ne sert que les tâches) : pas de page publiée à couvrir.
- **HTML** : le bloc reste un bloc de code standard, lisible par l'API, le MCP et la recherche : `<pre data-type="mermaid"><code class="language-mermaid">…</code></pre>`. Une page créée ou modifiée par l'API avec `<pre><code class="language-mermaid">…</code></pre>` s'affiche en diagramme (conversion HTML → Yjs du serveur temps réel). Le nettoyage HTML de l'API (`validate_html_content` de Plane, appelé par `clean_html`) garde le bloc et échappe `<` et `>` dans le texte.
- **Sécurité** : Mermaid n'est chargé qu'au premier diagramme affiché (import dynamique). `securityLevel: "strict"`, étiquettes en texte SVG (`htmlLabels: false`) : une balise écrite dans le diagramme reste du texte, les liens `javascript:` et les clics sont désactivés ; ces réglages sont dans `secure` (une directive `%%{init}%%` ne peut pas les changer).

## Droits

| Action                                     | Qui                                                                                                                              |
| ------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------- |
| Voir les versions, comparer                | Toute personne qui peut lire la page (règles du lot 6)                                                                           |
| Restaurer une version                      | Toute personne qui peut modifier la page                                                                                         |
| Rechercher une tâche à intégrer            | Parmi les projets dont on peut lire les tâches : membre ou administrateur, invité si le projet l'autorise                        |
| Voir un bloc « tâche »                     | Il faut pouvoir lire la tâche ; sinon le bloc affiche « Tâche inaccessible » (la page reste lisible)                             |
| Pages liées d'une tâche                    | Ceux qui lisent la tâche ; seules les pages qu'ils peuvent ouvrir sont listées                                                   |
| Poser / retirer un lien page ↔ tâche (API) | Administrateurs et membres du projet de la tâche, qui peuvent lire la page ; un lien venant d'un bloc ne se retire pas par l'API |
| Enregistrer un diagramme                   | Toute personne qui peut modifier la page                                                                                         |
| Lire un diagramme (XML, image)             | Toute personne qui peut lire la page du diagramme                                                                                |

Refus de lecture : 404, comme au lot 6.

## Données

| Table                        | Contenu                                                                                                                                                            |
| ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `plus_page_version_restores` | Journal des restaurations : page, version restaurée (et sa date), version « avant », version « après », auteur, ticket du serveur temps réel, `applied_at`         |
| `plus_page_content_writes`   | Tickets d'écriture du contenu par l'API : page, auteur, ticket ; chaque ligne est effacée dès la réponse du serveur temps réel                                     |
| `plus_page_work_item_links`  | Liens page ↔ tâche : `source` = `embed` (bloc dans la page, tenu à jour par un signal `post_save` sur `Page`) ou `manual` (API) ; unique par page, tâche et source |
| `plus_page_diagrams`         | Révisions des diagrammes : page, titre, XML, image (clé étrangère vers `file_assets`), révision précédente                                                         |

Les versions restent celles de Plane (`page_versions`). Aucune colonne n'est ajoutée aux tables de Plane. L'image d'un diagramme n'est jamais supprimée quand on retire le bloc : une ancienne version de la page peut la réafficher.

**Sécurité de l'image SVG** : à l'enregistrement, l'API retire scripts, `iframe`/`embed`/`object`, attributs `on*` et liens `javascript:` ; elle sert l'image avec `Content-Security-Policy: default-src 'none'; …; sandbox` et `nosniff`.

## Points d'entrée

| Fichier                                     | Rôle                                                                                                                                       |
| ------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| `packages/editor/src/plus/drawio-config.ts` | Nœud `plusDrawio` (`<drawio-component diagram_id title>`), sans rendu : dans le schéma du serveur temps réel                               |
| `packages/editor/src/plus/extensions.tsx`   | Rendus du bloc « tâche » (nœud `issue-embed-component` de Plane) et du diagramme ; commandes « / »                                         |
| `packages/editor/src/plus/registry.ts`      | `registerPlusEditorRenderers` : le front fournit ses composants React une fois, l'éditeur les utilise partout (édition, aperçu de version) |
| `apps/web/plus/editor/register.ts`          | Enregistre `PlusWorkItemBlock` et `PlusDrawioBlock` (importé par `page-root.tsx`)                                                          |
| `apps/web/plus/editor/version-compare.tsx`  | `PlusVersionDiff` (comparaison) et `plusRestorePageVersion`                                                                                |
| `apps/web/plus/editor/work-item-pages.tsx`  | Section « Pages liées » du détail d'une tâche                                                                                              |
| `apps/live/src/plus/restore.controller.ts`  | `POST /live/plus/pages/:id/replace-content/`                                                                                               |
| `apps/live/src/plus/replace-content.ts`     | Remplacement du corps d'un document Yjs                                                                                                    |
| `apps/live/src/plus/ticket-page.service.ts` | Chargement / enregistrement avec le ticket de restauration                                                                                 |

## API

Toutes les routes acceptent la session (front) et la clé d'API `X-API-Key` (API, MCP), sauf les routes « ticket » (serveur temps réel). Erreurs métier : 400 `{"error": "message en français"}`.

### Compatibles SDK `plane-sdk` 0.3.3 (API v1) — `public_urls.py`

Plane open source ne sert pas ces chemins. Format : modèles pydantic `WorkItemPage`, `PaginatedWorkItemPageResponse` (`plane/models/work_item_pages.py`), vérifiés par les tests (`tests/sdk_models_editor.py`).

| Méthode      | Chemin (`/api/v1/workspaces/<slug>/projects/<projet>/work-items/<tâche>/…`) | Droits / effet                                                                                         |
| ------------ | --------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| GET          | `pages/`                                                                    | Liens de la tâche (paginés), blocs et liens manuels, pages lisibles seulement ; champ `source` en plus |
| POST         | `pages/`                                                                    | `{"page_id": "<page>"}` : lien manuel (administrateur ou membre du projet)                             |
| GET / DELETE | `pages/<lien>/`                                                             | Un lien / le retire (400 si le lien vient d'un bloc de la page)                                        |

### Propres à plane-plus — `api/plus/editor/workspaces/<slug>/…`

| Méthode    | Chemin                                                               | Rôle                                                                                                                                                            |
| ---------- | -------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| GET        | `config/`                                                            | `{"drawio_url": "https://embed.diagrams.net"}`                                                                                                                  |
| GET        | `pages/<page>/versions/`                                             | Versions, la plus récente d'abord : `id`, `last_saved_at`, `owned_by`, `owned_by_name`, `restored_from`                                                         |
| GET        | `pages/<page>/versions/<version>/`                                   | Idem + `description_html`, `description_stripped`                                                                                                               |
| GET        | `pages/<page>/versions/<version>/compare/`                           | `?against=<version>` facultatif. `{"blocks": [{"op": "equal"\|"added"\|"removed"\|"changed", "kind", "text", "old_text"?, "segments"?}], "stats", "identical"}` |
| POST       | `pages/<page>/versions/<version>/restore/`                           | Restaure (201) : `{"id", "version", "before_version", "after_version", "applied_at"}`                                                                           |
| GET        | `work-items/search/?search=PRJ-12`                                   | Tâches à intégrer (10 au plus) : identifiant, titre, état, priorité, responsables                                                                               |
| GET        | `work-items/<tâche>/summary/`                                        | Résumé d'une tâche pour son bloc                                                                                                                                |
| GET        | `work-items/<tâche>/pages/`                                          | Pages qui citent la tâche : `{id, name, is_wiki, url, sources, archived_at}`                                                                                    |
| GET / POST | `pages/<page>/diagrams/`                                             | Révisions des diagrammes de la page (`in_page`) / enregistre `{"xml", "svg", "title"?, "previous_id"?}` (5 Mo au plus chacun)                                   |
| GET        | `diagrams/<diagramme>/`                                              | Révision avec son `xml`                                                                                                                                         |
| GET        | `diagrams/<diagramme>/image/`                                        | Image SVG (fichier joint de la page)                                                                                                                            |
| GET        | `/api/plus/editor/live/pages/<page>/` et `description/` (GET, PATCH) | Serveur temps réel seulement : en-têtes `live-server-secret-key` et `x-plus-restore-token`                                                                      |

Exemple :

```bash
curl -X POST -H "X-API-Key: $PLANE_API_KEY" \
  https://plane.exemple.fr/api/plus/editor/workspaces/demo/pages/<page>/versions/<version>/restore/
```

## MCP

- **Outil officiel `page`** (SDK, sans modification) : `list_workitem_pages`, `attach_to_workitem`, `detach_from_workitem` fonctionnent contre le fork (routes SDK ci-dessus).
- **Outil `plus_wiki`** (`plane_mcp/plus/plus_wiki.py`), actions ajoutées : `version_list`, `version_get`, `version_compare` (`against_version_id` facultatif), `version_restore`, `diagram_list`, `diagram_get`.

Commandes d'essai (dans `~/apps/plane-plus-mcp-wt/lot-7`, instance locale avec la démo ; identifiants dans le fichier de `seed_demo`, clé `plane_plus.editor`) :

```bash
export PLANE_API_KEY=<clé> PLANE_BASE_URL=http://localhost:8000 PLANE_WORKSPACE_SLUG=demo
uv run python scripts/plus_smoke.py plus_wiki '{"action": "version_list", "page_id": "<page_plan>"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action": "version_get", "page_id": "<page_plan>", "version_id": "<version_oldest>"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action": "version_compare", "page_id": "<page_plan>", "version_id": "<version_oldest>"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action": "version_restore", "page_id": "<page_plan>", "version_id": "<version_previous>"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action": "diagram_list", "page_id": "<page_architecture>"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action": "diagram_get", "diagram_id": "<diagram_id>"}'
uv run python scripts/plus_smoke.py page '{"action": "list_workitem_pages", "project_id": "<project_id>", "workitem_id": "<issue_id>"}'
uv run python scripts/plus_smoke.py page '{"action": "attach_to_workitem", "project_id": "<project_id>", "workitem_id": "<issue_id>", "page_id": "<page_plan>"}'
uv run python scripts/plus_smoke.py page '{"action": "detach_from_workitem", "project_id": "<project_id>", "workitem_id": "<issue_id>", "workitem_page_id": "<id du lien manuel>"}'
```

`version_restore` demande que l'API joigne le serveur temps réel (`PLUS_LIVE_URL`, voir plus haut).

## Accroches dans le code de Plane

| Fichier                                                                                | Ce qui change                                                                                                                                             | Pourquoi                                                                                       |
| -------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| `apps/api/plane/bgtasks/page_version_task.py`                                          | `page.description` → `page.description_json` (2 lignes)                                                                                                   | 4.4 : bug de Plane 1.5.1, aucune version n'était enregistrée. À retirer quand Plane le corrige |
| `apps/live/src/types/index.ts`                                                         | `plusRestoreToken?` dans `HocusPocusServerContext`                                                                                                        | 4.4 : contexte de la connexion directe de restauration                                         |
| `apps/live/src/services/page/handler.ts`                                               | Avec un ticket : `PlusTicketPageService`                                                                                                                  | 4.4 : charger / enregistrer la page sans cookie, avec le ticket                                |
| `apps/live/src/controllers/index.ts`                                                   | `PlusRestoreController` ajouté à la liste                                                                                                                 | 4.4 : route de restauration                                                                    |
| `packages/editor/src/extensions/document-extensions.tsx`                               | Extensions `getPlusDocumentExtensions()` et commandes « / » `getPlusSlashCommandOptions()`                                                                | 4.5, 7.8 : blocs de l'éditeur de pages                                                         |
| `packages/editor/src/extensions/core-without-props.ts`                                 | `PlusDrawioExtensionConfig` dans `DocumentEditorExtensionsWithoutProps`                                                                                   | 7.8 : le serveur temps réel garde les diagrammes (conversion HTML ↔ Yjs)                       |
| `packages/editor/src/index.ts`                                                         | `export * from "@/plus"`                                                                                                                                  | Le front enregistre ses rendus                                                                 |
| `packages/editor/src/types/editor-extended.ts`                                         | `TExtendedEditorCommands = "plus-drawio"` (point d'extension de Plane, `never` avant)                                                                     | 7.8 : clé de la commande « / »                                                                 |
| `apps/web/components/pages/editor/page-root.tsx`                                       | `import "@/plus/editor/register"`                                                                                                                         | 4.5, 7.8 : rendus des blocs dans toute page (projet, wiki, aperçu de version)                  |
| `apps/web/components/pages/version/main-content.tsx`                                   | Bouton « Mettre en évidence les modifications » + `PlusVersionDiff` ; « Restaurer » appelle `plusRestorePageVersion` ; `handleRestore` → `_handleRestore` | 4.4 : comparaison, restauration par le serveur                                                 |
| `apps/web/components/issues/issue-detail-widgets/issue-detail-widget-collapsibles.tsx` | `<PlusWorkItemPages />` sous les sections de Plane                                                                                                        | 4.5 : pages liées dans le détail d'une tâche (page et aperçu)                                  |

Fichier du lot 6 modifié (code plane-plus, pas de Plane) : `apps/web/plus/wiki/page-detail.tsx` (`restoreVersion` branché).

`PLANE_EXTRA_APPS` doit contenir `plane_plus.wiki` **et** `plane_plus.editor` (API, worker, beat) ; l'application refuse de démarrer sans `plane_plus.wiki`. Réglages facultatifs de l'API : `PLUS_LIVE_URL`, `PLUS_DRAWIO_URL`.

## Données de démonstration

`plane_plus/editor/demo.py:run(user, workspace, projects)` (relançable sans doublon, après la démo du lot 6) crée :

- dans le premier projet, trois tâches (« Écran de connexion », « Export des factures en PDF », « Notifications par e-mail ») si elles n'existent pas ;
- la page de projet **« Plan de livraison »** avec les trois blocs « tâche » et quatre versions (vous et Camille Martin, de 50 h à 1 h dans le passé) ;
- la page du wiki **« Architecture du service »** avec un diagramme Draw.io (fichier joint) ;
- un lien manuel entre « Écran de connexion » et « Architecture du service ».

Elle renvoie `project_id`, `page_plan`, `page_architecture`, `version_oldest`, `version_previous`, `diagram_id`, `issue_id`, `issue_key`, `issue_search`, utilisés par `docs/plane-plus/scenarios/lot-7.py` (7 captures, 8 avec `PLANE_PLUS_RESTORE=1`, qui restaure une version : il faut alors `PLUS_LIVE_URL` dans l'API).

## Vérifications faites

- 31 tests `plane_plus/tests/test_editor.py` : versions (auteur, droits, comparaison bloc et mot), restauration (appel du serveur temps réel, version « avant » préservée après les enregistrements suivants, page de projet, refus métier, serveur injoignable ou non configuré), routes « ticket » (secret, ticket, expiration), liens page ↔ tâche (blocs, recherche, résumé, droits), routes SDK validées avec les modèles pydantic de plane-sdk (par clé d'API), diagrammes (stockage MinIO réel, SVG nettoyé, en-têtes de sécurité, révisions), données de démonstration. `plane_plus` complet : 131 passés (`plane_plus.core,cycles,wiki,editor`).
- Suite complète de Plane avec `plane_plus.core,plane_plus.cycles,plane_plus.wiki,plane_plus.editor` : 1922 passés, 189 ignorés (tests des autres lots). `migrations_lockfile.txt` inchangé.
- Serveur temps réel : `check:types`, vitest 81 passés (dont 6 du lot 7 : remplacement du corps, titre gardé, saisie concurrente conservée, service « ticket »), `oxlint`, `oxfmt`.
- `packages/editor` : `check:types`, `oxlint`, `oxfmt`.
- Front : `check:types --filter=web`, `oxlint plus` (0 avertissement), `oxfmt --check plus`.
- MCP : `ruff`, `pytest` 1761 passés.

**Pas d'essai dans l'application locale** : la pile `plane-plus-dev` est réservée à l'orchestrateur ; le scénario `lot-7.py` fait le parcours. Points à regarder lors de l'essai réel : l'ouverture de diagrams.net (accès Internet ou `PLUS_DRAWIO_URL`), la restauration avec deux navigateurs ouverts sur la même page.

## Limites connues

- **Textes en français uniquement**, comme les lots précédents (sauf le libellé de Plane « Mettre en évidence les modifications »).
- **Insérer une tâche ou un diagramme par l'API** : l'outil officiel `page` (`update`) réécrit tout le HTML (par le serveur temps réel) ; on peut y écrire `<issue-embed-component entity_identifier="<tâche>" project_identifier="<projet>" workspace_identifier="<slug>" entity_name="issue">` et `<drawio-component diagram_id="<révision>">` (révision créée par `POST …/diagrams/`). Une saisie faite au même instant dans l'éditeur est gardée, mais le reste du corps est remplacé.
- **Une page dupliquée** garde l'identifiant des révisions de diagramme de la page d'origine : elles restent lisibles par qui peut lire la page d'origine ; modifier le diagramme dans la copie crée une révision rattachée à la copie.
- **Comparaison** : au niveau des blocs de texte (pas de mise en forme, ni d'attributs comme une couleur) ; les images sont signalées sans être comparées.
- **diagrams.net** : l'éditeur par défaut est `https://embed.diagrams.net` (Internet). Hors ligne, héberger diagrams.net (image Docker `jgraph/drawio`) et régler `PLUS_DRAWIO_URL`.
- **Export PDF** d'une page : les blocs « tâche » et les diagrammes (Draw.io, Mermaid : le source sort en bloc de code) ne sont pas rendus par l'export du serveur temps réel.
- **HTML brut envoyé au serveur temps réel** : son analyseur HTML (happy-dom 21) duplique un `-->` brut et coupe un `<--` dans le texte. Le HTML qui passe par le nettoyage de l'API est échappé ; un HTML brut écrit autrement (directement en base, par exemple) y resterait exposé. Défaut de la bibliothèque, pas de plane-plus.
- **Nettoyage** : les fichiers des révisions de diagramme ne sont pas purgés (ils servent aux anciennes versions).
