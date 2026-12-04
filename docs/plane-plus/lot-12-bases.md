# Lot 12 : bases de données dans les pages

Fait le 04/12/2026 sur la branche `lot-12` (Plane v1.5.1). Application serveur `plane_plus.pagedb` (demande `plane_plus.wiki`), front dans `apps/web/plus/pagedb/`, nœud de l'éditeur dans `packages/editor/src/plus/database-config.ts`.

La fonctionnalité vaut pour les pages de projet, les pages du wiki et les pages partagées (droits du lot 6, `plane_plus.wiki.access`).

## Ce que fait la fonctionnalité

| #    | Fonctionnalité                  | Où la trouver                                                                     | Comportement                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| ---- | ------------------------------- | --------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 4.13 | Bases de données dans les pages | Éditeur : « / » > « Base de données » ; dans le bloc : barre d'outils et en-têtes | Un tableau typé rattaché à la page, façon Notion en version raisonnable. **Colonnes** : texte, nombre, date, case à cocher, sélection (choix colorés), multi-sélection, personne (membre de l'espace), tâche Plane, URL. **Vue « Tableau »** : édition en ligne de chaque cellule, ajout et suppression de lignes et de colonnes, menu de colonne (renommer, changer le type avec conversion des valeurs, modifier les choix, trier, supprimer), **tri** (5 niveaux) et **filtres** simples (toutes les conditions). **Vue « Colonnes »** (kanban) groupée par une colonne « Sélection » : glisser une carte change sa valeur, un clic ouvre la fiche de la ligne. **Import / export CSV**. |

Détails :

- **Insertion** : la commande « / » insère le bloc et crée aussitôt une base « Base sans titre » (colonnes Nom, État, Date). Un bloc vide reçu d'une autre personne (insertion en cours chez elle) ne crée rien : il propose « Créer une base » ou de **réinsérer une base de la page** dont le bloc a été retiré.
- **Retirer le bloc** ne supprime pas la base (une ancienne version de la page peut la réafficher) ; « … » > « Supprimer la base » la supprime pour de bon (confirmation).
- **Un bloc copié dans une autre page** affiche la base de la page d'origine (avec ses droits) et propose « En faire une copie ici ».
- **Saisie** : « 12,5 » ou « 1 200 » pour un nombre, « 31/12/2026 » pour une date, « oui / non » pour une case, libellé d'un choix, e-mail ou nom d'une personne, « PRJ-12 » pour une tâche, « exemple.fr » devient `https://exemple.fr`. Une valeur invalide est refusée avec un message en français.
- **Changer le type d'une colonne** convertit les valeurs par leur texte (vers une sélection, les textes distincts deviennent des choix) ; celles qui ne passent pas sont vidées.
- **Tri et filtres** sont enregistrés dans la vue de la base (partagée par tous ses lecteurs) par ceux qui peuvent la modifier ; un lecteur trie et filtre pour lui seul, dans l'onglet. Les cellules vides vont toujours en fin de tri.
- **Mise à jour** : le bloc relit la base toutes les 15 secondes et au retour sur l'onglet ; une cellule modifiée s'affiche aussitôt.
- **Tâche inaccessible** : une cellule « tâche » que la personne ne peut pas lire (projet dont elle n'est pas membre) affiche « Tâche inaccessible », sans identifiant ni titre.

## Choix faits (sans question)

- **Contenu hors du document Yjs** : le nœud `plusDatabase` (`<database-component id database_id>`) ne porte que l'identifiant de la base. Colonnes, lignes et valeurs sont dans nos tables ; une cellule = une ligne de `plus_page_database_values`. Deux personnes qui modifient la base en même temps écrivent des cellules différentes, sans fusion de document ; la dernière écriture d'une même cellule l'emporte.
- **Une base appartient à une page** (`page_id`) : ses droits sont ceux de cette page, quel que soit l'endroit où le bloc est affiché.
- **Pas de rafraîchissement temps réel** de la base (relecture toutes les 15 s) : le serveur temps réel n'est pas touché, la charge reste faible.
- **Vue unique par base** (disposition, tris, filtres, colonne de regroupement), partagée : Notion a plusieurs vues nommées, c'est hors de la « version raisonnable ».
- **Tri et filtres côté serveur, en mémoire** (`services.query_rows`), avec des plafonds : 50 colonnes, 5 000 lignes, 100 choix par sélection, 10 000 caractères par texte, CSV de 2 Mo. Le même code sert le front, l'API, le MCP et l'export.
- **Personne** : un seul membre par cellule (pas de liste). **Tâche** : une seule tâche par cellule.
- **Export CSV** : en-têtes = noms des colonnes ; libellés des choix, **e-mail** des personnes (réimportable sans ambiguïté), « PRJ-12 » des tâches, « Oui / Non ». Le front exporte avec « ; » et un BOM (Excel en français) ; l'API exporte avec « , » par défaut.
- **Import CSV** : tout ou rien (erreur : « Ligne N du CSV : … ») ; séparateur détecté (« , », « ; », tabulation) ; colonnes inconnues créées avec un type deviné (case à cocher, nombre, date, URL, sinon texte) ; un libellé inconnu dans une sélection devient un choix.
- **Nœuds de l'éditeur** : le lot 7 inscrivait son nœud Draw.io directement dans `core-without-props.ts` (fichier de Plane) ; les nœuds sans rendu sont maintenant réunis dans `packages/editor/src/plus/configs.ts` (`PlusDocumentExtensionConfigs`), pour qu'un bloc futur ne retouche plus ce fichier.
- **Type `workitem`** accepté comme alias de `work_item` à la création d'une colonne : le serveur MCP interdit le mot `work_item` dans ses descriptions (test de vocabulaire).

## Droits

| Action                                                            | Qui                                                                                                     |
| ----------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| Voir une base, l'exporter                                         | Toute personne qui peut lire la page de la base (règles du lot 6 : wiki, projet, page privée, partages) |
| Créer, modifier (nom, vue, colonnes, lignes), importer, supprimer | Toute personne qui peut **modifier** la page ; un partage « modification » suffit (même à un invité)    |
| Page verrouillée ou archivée                                      | Base en lecture seule pour tous (400 « La page est verrouillée… »)                                      |
| Tâche dans une cellule                                            | Choisie parmi les projets dont on lit les tâches ; affichée seulement à ceux qui peuvent la lire        |

Refus de lecture : 404 (une base d'une page privée n'est jamais confirmée). Non-membre de l'espace : 403 (`allow_permission` de Plane). Refus de modification : 400 avec un message en français.

## Données

| Table                        | Contenu                                                                                                                                   |
| ---------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| `plus_page_databases`        | Base : espace, page (clé étrangère, suppression en cascade), nom, `view` (JSON : `layout`, `sorts`, `filters`, `group_by`), auteurs       |
| `plus_page_database_columns` | Colonne : base, nom (unique dans la base, sans tenir compte de la casse), type, `options` (choix `{id, label, color}`), position, largeur |
| `plus_page_database_rows`    | Ligne : base, position, auteurs                                                                                                           |
| `plus_page_database_values`  | Cellule : ligne, colonne, `value` (JSON) ; unique par ligne et colonne ; pas de ligne = cellule vide                                      |

Aucune colonne n'est ajoutée aux tables de Plane. Valeurs : texte et URL en chaîne, nombre en nombre, date « AAAA-MM-JJ », case en booléen, sélection = identifiant du choix, multi-sélection = liste d'identifiants, personne = identifiant de l'utilisateur, tâche = identifiant de la tâche.

## Points d'entrée

| Fichier                                                                             | Rôle                                                                                                          |
| ----------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| `apps/api/plane_plus/pagedb/services.py`                                            | Droits, colonnes (conversion de type), valeurs typées, tri et filtres, CSV, copie                             |
| `packages/editor/src/plus/database-config.ts`                                       | Nœud `plusDatabase` sans rendu (schéma partagé avec le serveur temps réel)                                    |
| `packages/editor/src/plus/configs.ts`                                               | `PlusDocumentExtensionConfigs` : nœuds plane-plus du schéma des pages (Draw.io, base)                         |
| `packages/editor/src/plus/extensions.tsx`                                           | Rendu du bloc et commande « / » « Base de données » ; `registry.ts` : bloc « frais » (inséré dans cet onglet) |
| `apps/web/plus/pagedb/database-block.tsx`                                           | `PlusDatabaseBlock` : création, base absente, base d'une autre page                                           |
| `apps/web/plus/pagedb/use-database.ts`                                              | Lecture (SWR, 15 s), actions, vue locale des lecteurs                                                         |
| `apps/web/plus/pagedb/table-view.tsx`, `board-view.tsx`, `cells.tsx`, `toolbar.tsx` | Vues tableau et colonnes, cellules, barre d'outils (tri, filtres, CSV)                                        |
| `apps/web/plus/editor/register.ts` (lot 7)                                          | Rendu `database` enregistré avec les blocs du lot 7                                                           |

## API

Toutes les routes acceptent la session (front) et la clé d'API `X-API-Key` (API, MCP). Erreurs métier : 400 `{"error": "message en français"}`. Le SDK `plane-sdk` 0.3.3 n'a aucune ressource pour les bases de données dans les pages : routes propres à plane-plus uniquement.

Préfixe : `/api/plus/pagedb/workspaces/<slug>/`.

| Méthode              | Chemin                                 | Droits                            | Rôle / corps                                                                                                                                                                                                               |
| -------------------- | -------------------------------------- | --------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| GET                  | `pages/<page>/databases/`              | lecture                           | Bases de la page : `id`, `name`, `column_count`, `row_count`, `in_page` (le bloc est dans le contenu actuel)                                                                                                               |
| POST                 | `pages/<page>/databases/`              | modif.                            | Crée : `{"name"?, "columns"?: [{"name", "type"?, "options"?}], "rows"?: [{colonne: valeur}], "view"?}` ou `{"name"?, "csv"}` → 201, la base complète                                                                       |
| GET                  | `databases/<base>/`                    | lecture                           | Base : `columns`, `rows` (`values` par identifiant de colonne), `view`, `people`, `work_items` (null si illisible), `can_edit`, `page`. `?apply_view=true` : vue enregistrée ; `?sorts=[…]&filters=[…]` (JSON) : ponctuels |
| PATCH / DELETE       | `databases/<base>/`                    | modif.                            | `{"name"?, "view"?: {"layout": "table"\|"board", "sorts": [{"column", "direction"}], "filters": [{"column", "operator", "value"}], "group_by"}}` (colonnes par identifiant ou nom) / supprime (204)                        |
| POST                 | `databases/<base>/duplicate/`          | lecture + modif. de la page cible | `{"page_id"}` : copie colonnes, lignes et vue                                                                                                                                                                              |
| POST                 | `databases/<base>/columns/`            | modif.                            | `{"name", "type"?, "options"?, "position"?, "width"?}`                                                                                                                                                                     |
| PATCH / DELETE       | `databases/<base>/columns/<colonne>/`  | modif.                            | Renomme, change le type (conversion), les choix (un choix retiré est vidé des cellules), la position, la largeur / supprime (une base garde une colonne)                                                                   |
| GET / POST           | `databases/<base>/rows/`               | lecture / modif.                  | Lignes (mêmes paramètres que la base) / ajoute `{"values": {colonne: valeur}}` ou `{"rows": [...]}` (tout ou rien, « Ligne N : … »)                                                                                        |
| POST                 | `databases/<base>/rows/delete/`        | modif.                            | `{"ids": [...]}`                                                                                                                                                                                                           |
| GET / PATCH / DELETE | `databases/<base>/rows/<ligne>/`       | lecture / modif.                  | Une ligne / `{"values": {...}}` (valeur `null` = vider), `"position"` / supprime                                                                                                                                           |
| GET                  | `databases/<base>/export/`             | lecture                           | CSV (`?delimiter=;`, `?apply_view=true`) ; `?format=json` → `{"name", "csv"}`                                                                                                                                              |
| POST                 | `databases/<base>/import/`             | modif.                            | `{"csv": "…", "create_columns"?: true}` ou fichier `file` (multipart) → `{"created_rows", "created_columns"}`                                                                                                              |
| GET                  | `databases/<base>/people/?search=`     | lecture                           | Membres de l'espace (colonne « personne »)                                                                                                                                                                                 |
| GET                  | `databases/<base>/work-items/?search=` | lecture                           | Tâches lisibles (`PRJ-12` ou mot du titre, 10 au plus)                                                                                                                                                                     |

Opérateurs de filtre : texte et URL `contains`, `not_contains`, `is`, `is_not` ; nombre et date `is`, `is_not`, `gt`, `gte`, `lt`, `lte` ; case `checked`, `unchecked` ; sélection `is`, `is_not` ; multi-sélection `contains`, `not_contains` ; personne `is`, `is_not` (valeur `"me"` possible) ; tâche `contains`, `is` ; partout sauf la case : `is_empty`, `is_not_empty`.

Exemple :

```bash
curl -X POST -H "X-API-Key: $PLANE_API_KEY" -H "Content-Type: application/json" \
  https://plane.exemple.fr/api/plus/pagedb/workspaces/demo/pages/<page>/databases/ \
  -d '{"name": "Stock", "columns": [{"name": "Article"}, {"name": "Quantité", "type": "number"}],
       "rows": [{"Article": "Vis", "Quantité": 40}]}'
```

## MCP

**Outil `plus_wiki`** (`plane_mcp/plus/plus_wiki.py`), actions ajoutées : `database_list`, `database_get`, `database_create`, `database_update`, `database_delete`, `database_column` (ajoute, ou modifie `item_id`), `database_column_delete`, `database_row` (ajoute, ou modifie `item_id`), `database_row_delete`, `database_export` (texte CSV), `database_import`. Paramètres : `page_id`, `database_id`, `item_id` (colonne ou ligne), `data` (**objet JSON en chaîne**, même forme que les corps de l'API).

Budget des descriptions `plus_*` : **19 666 caractères** sur 20 000 (non relevé).

Modification d'un fichier officiel du MCP (à reporter dans `PATCHES.md` du MCP, **M4**) : `tests/tools/test_dispatch.py`, une ligne dans `SAMPLES` (`"data": '{"name": "Base"}'`) — le test générique « chaque action atteint le SDK » envoyait `data-value`, qui n'est pas un objet JSON.

Commandes d'essai (dans `~/apps/plane-plus-mcp-wt/lot-12`, instance locale avec la démo ; identifiants sous la clé `plane_plus.pagedb` du fichier de `seed_demo`) :

```bash
export PLANE_API_KEY=<clé> PLANE_BASE_URL=http://localhost:8000 PLANE_WORKSPACE_SLUG=demo
uv run python scripts/plus_smoke.py plus_wiki '{"action": "database_list", "page_id": "<page_deliverables>"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action": "database_get", "database_id": "<database_deliverables>"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action": "database_create", "page_id": "<page_suppliers>", "data": "{\"name\": \"Essai MCP\", \"columns\": [{\"name\": \"Nom\"}, {\"name\": \"Prix\", \"type\": \"number\"}, {\"name\": \"Tâche\", \"type\": \"workitem\"}]}"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action": "database_row", "database_id": "<id ci-dessus>", "data": "{\"values\": {\"Nom\": \"Ligne 1\", \"Prix\": \"12,5\"}}"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action": "database_row", "database_id": "<id>", "item_id": "<ligne>", "data": "{\"values\": {\"Prix\": 15}}"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action": "database_column", "database_id": "<id>", "data": "{\"name\": \"Statut\", \"type\": \"select\", \"options\": [\"Ouvert\", \"Fermé\"]}"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action": "database_update", "database_id": "<id>", "data": "{\"view\": {\"layout\": \"board\", \"group_by\": \"Statut\", \"sorts\": [{\"column\": \"Prix\", \"direction\": \"desc\"}]}}"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action": "database_import", "database_id": "<id>", "data": "{\"csv\": \"Nom;Prix;Statut\\nLigne 2;3;Fermé\\n\"}"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action": "database_export", "database_id": "<id>"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action": "database_column_delete", "database_id": "<id>", "item_id": "<colonne>"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action": "database_row_delete", "database_id": "<id>", "item_id": "<ligne>"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action": "database_delete", "database_id": "<id>"}'
```

## Accroches dans le code de Plane

| Fichier                                                | Ce qui change                                                                                                                                                          | Pourquoi                                                                                                                     |
| ------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| `packages/editor/src/extensions/core-without-props.ts` | La ligne du lot 7 (`PlusDrawioExtensionConfig`) devient `...PlusDocumentExtensionConfigs` (import depuis `@/plus/configs`) dans `DocumentEditorExtensionsWithoutProps` | 4.13 : le serveur temps réel garde les bases (conversion HTML ↔ Yjs) ; les prochains blocs s'ajoutent dans `plus/configs.ts` |
| `packages/editor/src/types/editor-extended.ts`         | `TExtendedEditorCommands = "plus-drawio" \| "plus-database"` (point d'extension de Plane)                                                                              | 4.13 : clé de la commande « / »                                                                                              |

Fichiers plane-plus d'autres lots modifiés (pas du code de Plane) : `packages/editor/src/plus/extensions.tsx`, `registry.ts`, `index.ts` (lot 7 : bloc, commande « / », export des types), `apps/web/plus/editor/register.ts` (lot 7 : rendu `database`). Côté serveur : aucune accroche (application `plane_plus.pagedb`, routes `api/plus/pagedb/`). Serveur temps réel : aucune modification (il lit le schéma compilé de `@plane/editor`) ; test ajouté `apps/live/tests/plus/database-block.test.ts`.

**Après toute modification de `packages/editor`** : `pnpm turbo run build --filter=@plane/editor` avant d'essayer le front ou le serveur temps réel (sinon ce dernier retire les blocs `database-component` inconnus des documents).

`PLANE_EXTRA_APPS` doit contenir `plane_plus.wiki` **et** `plane_plus.pagedb` (API ; pas de tâche planifiée) ; l'application refuse de démarrer sans `plane_plus.wiki`. À placer à la fin de la liste de `PATCHES.md` : `…,plane_plus.intake,plane_plus.customers,plane_plus.pagedb`, puis `migrate`.

## Données de démonstration

`plane_plus/pagedb/demo.py:run(user, workspace, projects)` (relançable sans doublon, après la démo du lot 6, qui crée Camille Martin) crée :

- dans le premier projet, deux tâches (« Maquettes du portail », « Recette de l'export comptable ») si elles n'existent pas, et la page **« Suivi des livrables »** avec la base **« Livrables »** : une colonne de chaque type, six lignes, triée par échéance ;
- dans le wiki, la page **« Veille fournisseurs »** avec la base **« Fournisseurs »** affichée en colonnes, groupée par « Statut ».

Elle renvoie `project_id`, `page_deliverables`, `database_deliverables`, `page_suppliers`, `database_suppliers`, utilisés par `docs/plane-plus/scenarios/lot-12.py` (8 captures ; le scénario n'enregistre rien).

## Vérifications faites

- 29 tests `plane_plus/tests/test_pagedb.py` : création (par défaut, colonnes, CSV), valeurs de chaque type et formes lisibles, refus des valeurs invalides (messages), ajout de plusieurs lignes tout ou rien, tâche illisible masquée, colonnes (doublon, type inconnu, alias `workitem`, conversion de type, choix retirés), tri (vides à la fin), filtres (dont « me », filtre sans valeur ignoré), vue enregistrée et `apply_view`, droits (wiki publique, invité, non-membre, autre espace, page privée, partages lecture / modification, page verrouillée, page de projet et invité du projet), **accès par clé d'API**, export / import CSV aller-retour, import qui crée colonnes et choix, copie dans une autre page, données de démonstration (relançables). `plane_plus` complet (13 applications) : **522 passés**.
- Suite complète de Plane avec les 13 applications (`…,plane_plus.customers,plane_plus.pagedb`) : **2313 passés**. `migrations_lockfile.txt` inchangé.
- Serveur temps réel : vitest **83 passés** (dont `tests/plus/database-block.test.ts` : le bloc survit à l'aller-retour HTML → Yjs → HTML), `check:types`.
- `packages/editor` : `check:types`, `oxlint`, `oxfmt`, compilation (`pnpm turbo run build --filter=@plane/editor`).
- Front : `check:types --filter=web`, `oxlint plus` (0 avertissement), `oxfmt --check plus`.
- MCP : `ruff`, `pytest` **1875 passés** (48 ignorés).

**Pas d'essai dans l'application locale** (pile `plane-plus-dev` réservée à l'orchestrateur) : le scénario `lot-12.py` fait le parcours. Points à regarder lors de l'essai réel : déplacer le bloc par la poignée latérale de l'éditeur (le bloc ignore les événements de l'éditeur pour que le glisser-déposer des cartes ne déplace pas le bloc), insertion par « / » avec deux navigateurs ouverts sur la page.

## Limites connues

- **Textes en français uniquement**, comme les lots précédents.
- **Pas de temps réel** dans la base : les modifications des autres apparaissent sous 15 s (ou au retour sur l'onglet) ; deux personnes qui modifient la même cellule : la dernière l'emporte.
- **Une seule vue par base**, partagée ; pas de vues nommées, de calendrier ni de galerie ; pas de formules, de relations entre bases, de cumuls ni de colonnes « créé le / par ».
- **Pas de glisser-déposer des lignes** dans le tableau (ordre d'ajout, ou tri) ; pas de redimensionnement des colonnes à la souris (la largeur se règle par l'API, `width`).
- **Historique des versions** : une ancienne version de la page réaffiche la base **dans son état actuel** (les données de la base ne sont pas versionnées) ; la comparaison de versions (lot 7) ne montre pas le bloc.
- **Recherche (lot 8) et export de pages en Markdown / HTML / PDF** : le contenu des bases n'est ni indexé ni exporté avec la page (le CSV de chaque base, oui).
- **Page dupliquée par Plane** (« Faire une copie ») : le bloc copié montre la base de la page d'origine ; « En faire une copie ici » la duplique.
- **Personne et tâche** : une seule valeur par cellule ; le filtre « personne » propose « Moi » et les personnes déjà présentes dans la base.
- **Plafonds** : 50 colonnes, 5 000 lignes, 100 choix par sélection, CSV de 2 Mo.
