# Lot 8 : recherche, exports et statistiques des pages

Fait le 04/12/2026 sur la branche `lot-8` (Plane v1.5.1). Application serveur `plane_plus.pagesearch` (label `plus_pagesearch`), front dans `apps/web/plus/pagesearch/`. S'appuie sur le wiki du lot 6 (droits des pages) et sur la file d'export du lot 3 (type d'export « pages »).

## Ce que fait chaque fonctionnalité

| #    | Fonctionnalité            | Où la trouver                                                                                                                           | Comportement                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| ---- | ------------------------- | --------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 4.7  | Recherche dans le contenu | Wiki > champ « Rechercher dans les pages » (`/<espace>/wiki/search?q=…`) ; **Ctrl+K** partout (section « Pages »)                       | Cherche dans le **titre et le contenu** des pages du wiki et des pages de projet, selon les droits de lecture (pages privées, collections privées, partages du lot 6, invités). Classement par pertinence (le titre compte plus que le contenu), extrait avec les mots trouvés surlignés. Insensible aux accents et aux majuscules, par début de mot (« proc » trouve « procédure »), et par racine (« procédures » trouve « procédure »). Tous les mots saisis doivent être présents. Filtres : wiki, projets, un projet, pages archivées. Dans Ctrl+K, la recherche de Plane trouve maintenant les pages du wiki (limite notée au lot 6) et affiche l'extrait sous le titre ; ouverte depuis un projet, elle se limite aux pages du projet comme Plane. |
| 4.11 | Exports de pages          | Menu « … » d'une page > **Exporter…** ; Wiki > **Statistiques et exports** (tout le wiki, une collection, toutes les pages d'un projet) | Markdown, HTML ou PDF, toujours dans une **archive zip** : un fichier par page, les sous-pages dans le dossier de leur page parente, un sommaire (`README.md` ou `index.html`). Produit en arrière-plan par la file d'export du lot 3 puis téléchargeable 7 jours (liste « Mes exports de pages »). Seules les pages que la personne peut lire **au moment de la production** entrent dans l'archive. Pages archivées exclues (sauf `include_archived`).                                                                                                                                                                                                                                                                                                  |
| 4.12 | Statistiques d'une page   | Menu « … » d'une page > **Statistiques**                                                                                                | Sur 7, 30 ou 90 jours : consultations et lecteurs distincts, lecteurs par jour (histogramme), total depuis toujours ; dernières consultations (qui, quand) ; contributeurs avec leur nombre de modifications et l'auteur de la page.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| 4.12 | Statistiques de l'espace  | Wiki > **Statistiques et exports** (`/<espace>/wiki/insights`)                                                                          | Parmi les pages que l'on peut lire (wiki et projets) : nombre de pages, consultations et lecteurs de la période, lecteurs par jour, **pages les plus lues**, **pages orphelines** (aucune consultation depuis 30, 90, 180 ou 365 jours ; jamais lues en premier).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |

**Consultation** : une personne qui ouvre une page un jour donné (dans son fuseau horaire). Le front l'enregistre à l'ouverture d'une page (wiki ou projet) par une route légère ; rouvrir la page le même jour ne compte pas une seconde fois (seule l'heure de la dernière consultation change). Par jour, « consultations » et « lecteurs » sont donc égaux ; sur une période, les consultations comptent les jours × personnes, les lecteurs distincts les personnes.

**Modification** : une version de l'historique des versions de Plane (`PageVersion`). Plane regroupe en une version les enregistrements successifs d'une même personne pendant quelques minutes : c'est donc le nombre de sessions d'écriture.

### Qui voit quoi

| Donnée                                         | Règle                                                                                                                      |
| ---------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| Résultats de recherche, listes de statistiques | Pages que la personne peut lire (règles du lot 6, `plane_plus/wiki/access.py`) ; projets archivés écartés comme dans Plane |
| Statistiques d'une page, enregistrer sa vue    | Toute personne qui peut lire la page (sinon 404, comme au lot 6)                                                           |
| Exports de pages                               | Administrateurs et membres de l'espace (règle de la file d'export du lot 3) ; seules les pages lisibles sont exportées     |

## Choix faits (et pourquoi)

- **Index dans nos tables** : `plus_page_search_index` (une ligne par page) avec une colonne `tsvector` et un index GIN. Rien n'est ajouté à la table `pages` de Plane.
- **Deux configurations de PostgreSQL** dans le même vecteur : `french` sur le texte d'origine (racines des mots), `simple` sur le texte replié sans accents ni majuscules (fait en Python : l'extension `unaccent` demanderait des droits de superutilisateur sur la base). La requête cherche chaque mot comme **préfixe** dans l'une ou l'autre (`mot:*`), tous les mots requis. Les mots de la recherche ne gardent que lettres et chiffres : aucune syntaxe ne peut casser la requête.
- **Pertinence** : `SearchRank` avec le titre en poids A et le contenu en poids B. **Extrait** : `SearchHeadline` (configuration `french`) ; quand il ne surligne rien (mot trouvé seulement sans ses accents), un extrait calculé en Python autour du premier mot trouvé. Le texte est échappé côté serveur ; la réponse donne aussi l'extrait découpé en morceaux (`headline_parts`) que le front affiche sans HTML.
- **Mise à jour de l'index par signal** `post_save` sur `Page` (après validation de la transaction ; ignoré si `update_fields` ne touche ni le titre ni le contenu). Filets de sécurité : chaque recherche rattrape d'abord jusqu'à 200 pages en retard de l'espace (page plus récente que son index), une tâche nocturne rattrape tout, et la commande `python manage.py plus_reindex_pages [--all] [--workspace <slug>]`. La migration indexe les pages existantes.
- **Texte d'une page** : extrait du HTML avec un saut de ligne entre les blocs (`strip_tags` de Django, utilisé par Plane pour `description_stripped`, colle les paragraphes entre eux).
- **Ctrl+K** : la recherche de Plane reste appelée ; ses résultats « Pages » sont remplacés par ceux de la recherche plein texte (mêmes droits, plus le wiki et le contenu), les autres sections ne changent pas. Si notre route échoue, les résultats de Plane s'affichent tels quels.
- **PDF sans dépendance** : un petit générateur (`pagesearch/pdf.py`, polices standard du PDF en WinAnsi, qui couvre le français) plutôt qu'une bibliothèque (qui modifierait `pyproject.toml` et `uv.lock` de Plane) ou l'export PDF du serveur temps réel (il s'authentifie par le cookie de la personne, que le worker Celery n'a pas). Texte, titres, listes, cases à cocher, citations, blocs de code ; tableaux à plat ; pas d'images.
- **Une consultation par personne et par jour** (contrainte unique en base) : simple, suffisante pour « lecteurs par jour », et ne grossit pas à chaque rechargement.
- **Pas de route compatible SDK** : `plane-sdk` 0.3.3 ne définit ni recherche de pages, ni export de pages, ni statistiques de pages (vérifié dans `plane/api/pages.py`, `api/v2/pages.py`, `api/v2/collections/`). Tout est sous `api/plus/pagesearch/`, et l'export passe par `api/plus/exports/`.

## Données

| Table                    | Contenu                                                                                                                       |
| ------------------------ | ----------------------------------------------------------------------------------------------------------------------------- |
| `plus_page_search_index` | Une page : espace, titre et texte (d'origine et repliés), `search_vector` (GIN), date d'indexation                            |
| `plus_page_views`        | Une consultation : page, personne, espace, jour (unique par page × personne × jour), première et dernière heure de la journée |
| `plus_export_jobs`       | (lot 3) Les exports de pages y sont des demandes de type `pages`                                                              |

Aucune table de Plane n'est modifiée. Une page supprimée sort de l'index ; ses consultations restent (supprimées avec la page si elle est effacée définitivement).

## Tâches planifiées

| Tâche                                             | Quand                   | Rôle                                                          |
| ------------------------------------------------- | ----------------------- | ------------------------------------------------------------- |
| `plane_plus.pagesearch.tasks.reindex_stale_pages` | chaque nuit, 3 h 40 UTC | Indexe les pages absentes de l'index ou modifiées sans signal |
| `plane_plus.exports.tasks.run_export` (lot 3)     | à chaque demande        | Produit l'archive d'un export de pages                        |

Inscrite dans `django_celery_beat` par `migrate` (signal `post_migrate`).

## Activer

`PLANE_EXTRA_APPS` doit contenir `plane_plus.wiki` **avant** `plane_plus.pagesearch` (le démarrage échoue sinon, avec un message), et `plane_plus.exports` pour les exports (sans lui, recherche et statistiques marchent, l'export n'est pas proposé côté serveur). API, worker et beat :

```bash
PLANE_EXTRA_APPS=plane_plus.core,…,plane_plus.wiki,plane_plus.exports,plane_plus.pagesearch
```

## Accroches dans le code de Plane

| Fichier                                                                                                 | Ce qui change                                                                                                  | Pourquoi                                                                                                                                                       |
| ------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `apps/web/app/routes/extended.ts`                                                                       | Routes `:workspaceSlug/wiki/search` et `:workspaceSlug/wiki/insights` dans le cadre du wiki (lot 6)            | 4.7, 4.11, 4.12 : pages de recherche et de statistiques du wiki                                                                                                |
| `apps/web/components/power-k/ui/modal/search-menu.tsx`                                                  | `plusSearchWorkspace(workspaceService, …)` au lieu de `workspaceService.searchWorkspace(…)` (1 ligne + import) | 4.7 : Ctrl+K cherche dans le contenu et trouve les pages du wiki                                                                                               |
| `apps/web/components/power-k/ui/modal/search-results-map.tsx`                                           | `itemName` des pages : `<PlusPowerKPageName />` (nom + extrait surligné)                                       | 4.7 : extrait sous le titre dans Ctrl+K                                                                                                                        |
| `apps/web/components/power-k/ui/modal/search-results.tsx`                                               | La recherche saisie est ajoutée à la valeur d'un élément qui porte `plus_search` (4 lignes)                    | 4.7 : le filtre de la palette ne garde que les éléments dont la valeur contient la recherche ; une page trouvée par son contenu ou sans accents serait masquée |
| `apps/web/components/pages/dropdowns/actions.tsx`                                                       | Éléments et fenêtres de `usePlusPageInsightsActions` ajoutés au menu « … » (4 lignes + import)                 | 4.11, 4.12 : « Statistiques » et « Exporter… » de toute page                                                                                                   |
| `apps/web/app/(all)/[workspaceSlug]/(projects)/projects/(detail)/[projectId]/pages/(detail)/layout.tsx` | `<PlusPageViewTracker />` (1 ligne + import)                                                                   | 4.12 : consultation d'une page de projet                                                                                                                       |
| `apps/web/app/(all)/[workspaceSlug]/(projects)/wiki/layout.tsx` (fichier du lot 6)                      | `<PlusPageViewTracker />` (1 ligne + import)                                                                   | 4.12 : consultation d'une page du wiki                                                                                                                         |

Dans le code de plane-plus (pas de Plane) : `apps/web/plus/wiki/sidebar.tsx` (champ de recherche et lien « Statistiques et exports » en haut de l'arborescence du wiki), `apps/web/plus/exports/export-jobs.tsx` (« N page(s) » au lieu de « N lignes » pour un export de pages). Aucune accroche côté serveur (signal Django, routes `api/plus/`). Aucun fichier de l'éditeur n'est touché (le lot 7 y travaille).

## API

Toutes les routes acceptent la session (front) et la clé d'API (`X-API-Key`). Erreurs métier : 400 `{"error": "message"}` ; page ou projet illisible : 404.

### Routes plane-plus (`api/plus/pagesearch/workspaces/<slug>/…`)

| Méthode | Chemin              | Droits                                             | Paramètres / réponse                                                                                                                                                                                                                                                                                                                                                                                                   |
| ------- | ------------------- | -------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| GET     | `search/`           | Admin, membre, invité de l'espace (pages lisibles) | `?q=sauvegarde&scope=all\|wiki\|projects&project_id=&include_archived=false&limit=20&offset=0` (limit ≤ 50) → `{query, count, limit, offset, results: [{id, name, is_wiki, project_id, project_identifier, project_ids, project__identifiers, workspace__slug, access, archived_at, updated_at, owned_by_id, logo_props, rank, headline, headline_parts, name_parts}]}` ; `headline` est du HTML échappé avec `<mark>` |
| POST    | `pages/<id>/view/`  | Qui peut lire la page                              | Enregistre la consultation du jour → `{"recorded": true\|false, "date": "2026-12-04"}`                                                                                                                                                                                                                                                                                                                                 |
| GET     | `pages/<id>/stats/` | Qui peut lire la page                              | `?days=30` (1 à 365) → `{page, days, since, until, created_at, updated_at, owner, total_views, total_readers, period_views, period_readers, last_viewed_at, per_day: [{date, views, readers}], recent_views: [{user, viewed_at}], modifications, last_modified_at, contributors: [{user, is_owner, modifications, last_modified_at}]}`                                                                                 |
| GET     | `stats/`            | Admin, membre, invité de l'espace                  | `?days=30&orphan_days=90&limit=10&scope=all\|wiki\|projects&project_id=` → `{page_count, period_views, period_readers, per_day, most_read: [page + views, readers, last_viewed_at], orphan_count, orphans: [page + created_at, last_viewed_at]}`                                                                                                                                                                       |

### Export de pages (file d'export du lot 3, `api/plus/exports/workspaces/<slug>/…`)

`POST jobs/` avec `{"kind": "pages", "format": "md" | "html" | "pdf", "params": {...}}` :

| `params`                                                         | Pages exportées                               |
| ---------------------------------------------------------------- | --------------------------------------------- |
| `{"scope": "page", "page_id": "<id>", "include_children": true}` | La page et (par défaut) toutes ses sous-pages |
| `{"scope": "collection", "collection_id": "<id>"}`               | Les pages rangées dans une collection du wiki |
| `{"scope": "project", "project_id": "<id>"}`                     | Toutes les pages du projet                    |
| `{"scope": "wiki"}`                                              | Tout le wiki visible                          |
| `"include_archived": true` (avec l'un des précédents)            | Ajoute les pages archivées                    |

Puis `GET jobs/<id>/` (état) et `GET jobs/<id>/download/` (lien signé de 15 minutes vers le `.zip`). `GET kinds/` liste le type `pages` et ses formats.

## MCP

| Besoin                               | Outil                                       | Actions                                                                                                                   |
| ------------------------------------ | ------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| Chercher dans le contenu des pages   | `plus_wiki` (`plane_mcp/plus/plus_wiki.py`) | `search` (`query`, `scope`, `project_id`, `archived`)                                                                     |
| Statistiques d'une page, de l'espace | `plus_wiki`                                 | `page_stats` (`page_id`, `days`), `space_stats` (`days`, `orphan_days`, `scope`, `project_id`)                            |
| Exporter des pages                   | `plus_wiki`                                 | `export_pages` (`export_scope`, `export_format`, `page_id` / `collection_id` / `project_id`, `skip_children`, `archived`) |
| Suivre et télécharger l'export       | `plus_work` (lot 3)                         | `export_status`, `export_download` (`job_id`)                                                                             |

L'enregistrement d'une consultation reste propre au front (une consultation par l'API n'a pas de sens pour un agent) ; la route est utilisable par l'API.

Vérifications du MCP faites : `uv run ruff check plane_mcp`, `uv run pytest -q` (1830 passés après rebase sur `plus` avec les actions du lot 7, dont les tests de conformité : 4 outils `plus_*`, budget de description, README). Aucun fichier officiel du MCP modifié.

Commandes pour l'orchestrateur (instance locale, données de démonstration chargées) :

```bash
cd ~/apps/plane-plus-mcp
export PLANE_API_KEY=<clé> PLANE_BASE_URL=http://localhost:8000 PLANE_WORKSPACE_SLUG=demo
B=<page_backup> C=<collection_procedures> P=<project_id>
uv run python scripts/plus_smoke.py plus_wiki '{"action":"search","query":"sauvegarde"}'
uv run python scripts/plus_smoke.py plus_wiki '{"action":"search","query":"procedure deploiement","scope":"wiki"}'
uv run python scripts/plus_smoke.py plus_wiki "{\"action\":\"search\",\"query\":\"sauvegarde\",\"project_id\":\"$P\"}"
uv run python scripts/plus_smoke.py plus_wiki "{\"action\":\"page_stats\",\"page_id\":\"$B\",\"days\":30}"
uv run python scripts/plus_smoke.py plus_wiki '{"action":"space_stats","orphan_days":90}'
uv run python scripts/plus_smoke.py plus_wiki "{\"action\":\"export_pages\",\"export_scope\":\"page\",\"page_id\":\"$B\",\"export_format\":\"pdf\"}"
uv run python scripts/plus_smoke.py plus_wiki "{\"action\":\"export_pages\",\"export_scope\":\"collection\",\"collection_id\":\"$C\",\"export_format\":\"md\"}"
uv run python scripts/plus_smoke.py plus_wiki "{\"action\":\"export_pages\",\"export_scope\":\"project\",\"project_id\":\"$P\",\"export_format\":\"html\"}"
uv run python scripts/plus_smoke.py plus_work '{"action":"export_status","job_id":"<id ci-dessus>"}'
uv run python scripts/plus_smoke.py plus_work '{"action":"export_download","job_id":"<id ci-dessus>"}'
```

## Données de démonstration

`plane_plus/pagesearch/demo.py:run(user, workspace, projects)` (relançable sans doublon) relance d'abord la démo du wiki (lot 6), puis ajoute :

- **« Procédure de sauvegarde des serveurs »**, sous-page de « Astreinte et incidents » (collection Procédures) : titres, liste numérotée, bloc de code, tableau, citation, cases à cocher — pour la recherche et les exports ;
- **« Ancienne procédure de déploiement »** (wiki, non classée), créée il y a 200 jours et lue pour la dernière fois il y a 120 jours : page orpheline ;
- **« Plan de tests de la version 2.0 »** dans le premier projet, qui parle de sauvegarde (résultat de projet dans la recherche) ;
- un mois de consultations par l'utilisateur de démonstration, Camille (lot 6) et Awa (lot 3, si elle existe) : « Accueil de l'équipe » la plus lue, puis la procédure de sauvegarde, la checklist, le glossaire ;
- 5 versions de la procédure (3 de l'utilisateur de démonstration, 2 de Camille) : contributeurs ;
- l'index de toutes les pages de l'espace.

Renvoie : `search_query` (« sauvegarde »), `search_query_unaccented` (« procedure deploiement »), `page_backup`, `page_incidents`, `page_home`, `page_old`, `collection_procedures`, `project_id`, `page_project_plan`.

Scénario de captures : `docs/plane-plus/scenarios/lot-8.py` (7 captures : recherche du wiki, recherche sans accents, Ctrl+K, statistiques d'une page, export d'une page, statistiques de l'espace, export du wiki). Il enregistre des consultations (ouverture de pages) et demande un export Markdown du wiki.

## Vérifications faites

- 65 tests `plane_plus/tests/test_pagesearch.py` : texte et repli des accents, index (signal à la validation, `update_fields` ignorés, page supprimée, rattrapage), recherche (contenu, racines, préfixes, accents, tous les mots, titre avant contenu, extraits surlignés et échappés, pagination, archives, paramètres invalides), droits (page privée, collection privée, partages, invités de l'espace et du projet, projet archivé, page de projet d'un non-membre, autre espace, cohérence avec `page_access` du lot 6), routes par session et par **clé d'API**, consultations (une par jour, fuseau, 404), statistiques d'une page et de l'espace (plus lues, orphelines, pages illisibles exclues), conversion Markdown / HTML nettoyé / PDF, exports (page et sous-pages, sans sous-pages, sous-page privée exclue, collection en PDF, projet entier, noms en double, refus, droits réappliqués à la production, demande par l'API avec clé), démo relançable.
- Après rebase sur `plus` (lots 4, 5, 7, 9 fusionnés) : tests `plane_plus` (164 passés avec `core,cycles,wiki,exports,pagesearch`), suite complète de Plane, `check:types` du front, `oxlint` et `oxfmt` ; MCP complet (1830 passés). Les accroches du lot 7 (`page-root.tsx`, `version/main-content.tsx`) ne sont pas touchées.
- **Essai réel sur une instance isolée** (pile de test du lot 8 : `runserver` en 8018, worker Celery, MinIO ; serveur temps réel en 3118 ; front Vite en 3018 ; `seed_demo` avec `wiki`, `worklogs`, `exports`, `pagesearch`) : le scénario `scenarios/lot-8.py` passe en entier (7 captures). Il a fait trouver et corriger deux défauts invisibles dans les tests : le filtre de la palette Ctrl+K masquait les pages trouvées par leur contenu (accroche `search-results.tsx`), et les statistiques d'une page échouaient avec l'utilisateur de la session (objet paresseux).
- **Essai réel du MCP** contre cette instance (clé d'API) : `search` (dont sans accents et limité à un projet), `page_stats`, `space_stats`, `export_pages` (page en PDF, collection en Markdown, projet en HTML), refus lisibles (`scope` invalide côté MCP, `export_scope` invalide renvoyé par le serveur), puis `plus_work export_list` : les trois archives produites par le worker (contenu vérifié : arborescence en dossiers, sommaire, Markdown avec titres, liste, code, tableau, cases à cocher ; PDF lisible).

## Limites connues

- **Textes en français uniquement**, comme les autres lots.
- **PDF en texte seul** : pas d'images ni de mise en forme des tableaux ; police standard (Helvetica). Les caractères hors de l'alphabet latin (WinAnsi) deviennent « ? ». Les **images** ne sont pas incluses dans les archives (Markdown : « [image : …] », sauf lien absolu).
- **Recherche par mots** : pas de recherche d'expression exacte entre guillemets ni d'exclusion ; tous les mots doivent être présents. Les mots très courants du français (« le », « de »…) sont ignorés par la configuration `french` mais trouvés par la partie `simple`.
- **Ctrl+K** limite les pages à 10 résultats ; la page de recherche du wiki en affiche jusqu'à 50.
- **Les consultations ne sont enregistrées que par le front** de plane-plus (ouverture d'une page) ; une page lue par l'API ou le MCP ne compte pas.
- **Statistiques visibles de tous les lecteurs de la page** (y compris qui l'a lue) : pas de réglage pour les masquer.
- **Exports réservés aux administrateurs et membres de l'espace** (règle de la file d'export du lot 3) : un invité ne peut pas exporter une page qu'on lui a partagée.
