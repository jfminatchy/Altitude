# Altitude : modifications du code de Plane

Toute ligne modifiée dans le code de Plane est listée ici. Le reste du fork vit dans des dossiers à nous :

- `apps/api/plane_plus/` : applications Django ;
- `apps/web/plus/` : code du front ;
- `docs/plane-plus/` : décisions et documentation du fork.

Lors d'une montée de version de Plane, ce fichier est la liste exacte des endroits à vérifier.

## Base

| Élément          | Valeur                                              |
| ---------------- | --------------------------------------------------- |
| Version de Plane | v1.5.1 (`cefbcbce83`)                               |
| Branche miroir   | `upstream-v1.5.1` (tag officiel, sans modification) |
| Branche du fork  | `main` (dépôt `jfminatchy/Altitude`)                |
| Remote officiel  | `upstream` → https://github.com/makeplane/plane.git |

## Modifications

| #   | Fichier                                                                                            | Ce qui change                                                                                                                               | Pourquoi                                                                                  | Fonctionnalité   |
| --- | -------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- | ---------------- |
| P1  | `apps/api/plane/settings/common.py`                                                                | 4 lignes après `INSTALLED_APPS` : `INSTALLED_APPS += extra_apps()`                                                                          | Activer les applications listées dans `PLANE_EXTRA_APPS`                                  | Socle            |
| P2  | `apps/api/plane/urls.py`                                                                           | 3 lignes après `urlpatterns` : routes des extensions placées en tête                                                                        | Exposer `api/plus/<nom>/`                                                                 | Socle            |
| P3  | `apps/api/Dockerfile.api`                                                                          | `COPY plane_plus plane_plus/` et `ENV PLANE_EXTRA_APPS=…` (toutes les applications)                                                         | L'image de production ne copie que `plane/` ; l'image Altitude active tout par défaut     | Socle            |
| B1  | `packages/constants/src/metadata.ts`                                                               | Noms et descriptions du site : « Altitude » au lieu de « Plane »                                                                            | Nom du produit (marque de Plane)                                                          | Marque           |
| B2  | `apps/web/app/root.tsx`                                                                            | `APP_TITLE` et `application-name` : « Altitude » ; 3 `oxlint-disable-next-line` sur des imports d'origine (sinon le hook refuse le fichier) | Titre de l'onglet et de l'application installée                                           | Marque           |
| B3  | `README.md`                                                                                        | Remplacé par celui d'Altitude                                                                                                               | Page d'accueil du dépôt                                                                   | Marque           |
| B4  | `apps/web/app/(all)/[workspaceSlug]/(projects)/star-us-link.tsx`                                   | `GITHUB_REPO_URL` : dépôt d'Altitude                                                                                                        | Le bouton « étoile sur GitHub » menait au dépôt de Plane                                  | Marque           |
| B5  | `apps/web/components/sidebar/sidebar-wrapper.tsx`                                                  | Pied de la barre latérale retiré, avec l'import de `WorkspaceEditionBadge`                                                                  | Badge d'édition de Plane, sans objet ici                                                  | Marque           |
| W1  | `apps/web/caddy/Caddyfile`                                                                         | `rate_limit` limité aux chemins hors `/assets/*`                                                                                            | Erreurs 429 au premier chargement après une mise à jour (plus de 300 fichiers par minute) | Déploiement      |
| F1  | `apps/web/app/(all)/[workspaceSlug]/(projects)/active-cycles/page.tsx`                             | `PlusWorkspaceActiveCycles` à la place de `WorkspaceActiveCyclesUpgrade`                                                                    | La page « Cycles » de l'espace n'affichait qu'un écran de remplacement                    | Lot 1 (1.1)      |
| F2  | `apps/web/app/(all)/[workspaceSlug]/(projects)/active-cycles/header.tsx`                           | Retrait de `UpgradeBadge` (2 lignes)                                                                                                        | Badge inutile sur cette page                                                              | Lot 1 (1.1)      |
| F3  | `apps/web/components/common/quick-actions-helper.tsx`                                              | `useCycleMenuItems` ajoute les éléments et fenêtres de `usePlusCycleMenuItems`                                                              | Démarrer / arrêter un cycle depuis son menu « … »                                         | Lot 1 (1.2)      |
| F4  | `apps/web/app/(all)/[workspaceSlug]/(settings)/settings/projects/[projectId]/automations/page.tsx` | `<PlusCycleAutomations />` sous les automatisations de Plane                                                                                | Réglages de report et de planification                                                    | Lot 1 (1.3, 1.4) |
| F5  | `apps/web/components/cycles/analytics-sidebar/root.tsx`                                            | `<PlusCycleDailyProgress />` sous l'avancement de Plane                                                                                     | Graphique jour par jour d'un cycle                                                        | Lot 1 (1.5)      |

<!-- accroches-des-lots:debut -->

### Accroches des lots 2 et suivants (reprises des fiches)

#### Lot 2 — `lot-2-modeles.md`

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

#### Lot 3 — `lot-3-temps.md`

| Fichier                                                        | Ce qui change                                                                                              | Pourquoi                                                                                                         |
| -------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| `apps/web/app/routes/extended.ts`                              | La route `:workspaceSlug/time` (fichiers `apps/web/plus/worklogs/route/`) sous la mise en page des projets | Point d'extension des routes laissé par Plane (`mergeRoutes(coreRoutes, extendedRoutes)`) ; page « Temps passé » |
| `apps/web/components/workspace/sidebar/sidebar-menu-items.tsx` | `<PlusSidebarTimeItem />` après « Projets » dans la section Espace (1 ligne + import)                      | Entrée « Temps passé » dans la barre latérale, toujours visible                                                  |
| `apps/web/components/issues/issue-detail/sidebar-sections.tsx` | `<PlusIssueWorklogs />` à la fin du groupe « Détails » (1 ligne + import)                                  | Propriété « Temps passé » dans le détail d'une tâche ; le fichier sert la page et l'aperçu                       |

Aucune accroche côté serveur : les routes compatibles SDK passent par `public_urls.py` (socle).

#### Lot 4 — `lot-4-pilotage.md`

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

**Point d'accroche du front utilisé** : `app/routes/extended.ts` et les menus `{items, modals}` de `quick-actions-helper.tsx`. Plane v1.5.1 ne laisse pas d'écran de remplacement pour ces fonctionnalités (seul vestige : `openCollapsibleSection = ["milestones"]` dans `store/project/project.store.ts`, inutilisé).

#### Lot 5 — `lot-5-operations.md`

| Fichier                                                  | Ce qui change                                                                                                                                  | Pourquoi                                                                                         |
| -------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| `apps/web/hooks/use-bulk-operation-status.ts`            | `useBulkOperationStatus = () => true` (au lieu de `false`)                                                                                     | Point d'extension de Plane : rallume la sélection multiple dans la liste, le tableur et le Gantt |
| `apps/web/components/issues/bulk-operations/root.tsx`    | Le composant renvoie `<PlusBulkOperationsBar />` au lieu du bandeau de remplacement de Plane (import + 1 ligne ; la bannière est retirée)      | Barre de modification en masse (1.8), à l'endroit prévu par Plane                                |
| `apps/web/components/gantt-chart/helpers/draggable.tsx`  | `<PlusGanttDependencyHandle />` après la poignée de droite (import + 4 lignes ; lit `enableDependency`, que Plane passe déjà sans s'en servir) | Poignée pour tirer une dépendance d'une barre à l'autre (1.11)                                   |
| `apps/web/components/gantt-chart/chart/main-content.tsx` | `<PlusGanttDependencies />` après la liste des barres (import + 1 ligne)                                                                       | Couche des flèches au-dessus des barres (1.11)                                                   |

Aucune accroche côté serveur : la route du front de Plane et les routes du SDK passent par `public_urls.py` (socle).

#### Lot 6 — `lot-6-wiki.md`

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

#### Lot 7 — `lot-7-editeur.md`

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

Diagrammes Mermaid (bloc de l'éditeur de pages, code dans `packages/editor/src/plus/mermaid-*`, enregistré par `plus/configs.ts` et `plus/extensions.tsx`) :

| Fichier                                        | Ce qui change                                                                   | Pourquoi                                       |
| ---------------------------------------------- | ------------------------------------------------------------------------------- | ---------------------------------------------- |
| `packages/editor/package.json`                 | Dépendance `mermaid` (chargée à la demande par un import dynamique)             | Rendu SVG des diagrammes                       |
| `pnpm-lock.yaml`                               | Entrées de `mermaid` et de ses dépendances                                      | Suit `packages/editor/package.json`            |
| `packages/editor/src/types/editor-extended.ts` | `TExtendedEditorCommands` reçoit `"plus-mermaid"` (même ligne que lots 7 et 12) | Clé de la commande « / » « Diagramme Mermaid » |

Fichier du lot 6 modifié (code plane-plus, pas de Plane) : `apps/web/plus/wiki/page-detail.tsx` (`restoreVersion` branché).

`PLANE_EXTRA_APPS` doit contenir `plane_plus.wiki` **et** `plane_plus.editor` (API, worker, beat) ; l'application refuse de démarrer sans `plane_plus.wiki`. Réglages facultatifs de l'API : `PLUS_LIVE_URL`, `PLUS_DRAWIO_URL`.

#### Lot 8 — `lot-8-recherche.md`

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

#### Lot 9 — `lot-9-demandes-clients.md`

| Fichier                                                                                                | Ce qui change                                                                                                 | Pourquoi                                                                                                  |
| ------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| `apps/web/app/routes/extended.ts`                                                                      | Route `:workspaceSlug/customers` (fichiers `apps/web/plus/customers/route/`) sous la mise en page des projets | Page « Clients » (5.4) ; point d'extension des routes prévu par Plane                                     |
| `apps/web/components/workspace/sidebar/sidebar-menu-items.tsx`                                         | `<PlusSidebarCustomersItem />` après l'entrée « Temps passé » du lot 3 (1 ligne + import)                     | Entrée « Clients » de la barre latérale, pour les administrateurs et membres                              |
| `apps/web/components/issues/issue-detail/sidebar-sections.tsx`                                         | `<PlusIssueCustomers />` après la propriété « Temps passé » du lot 3 (1 ligne + import)                       | Propriété « Clients » du détail d'une tâche (page et aperçu)                                              |
| `apps/web/app/(all)/[workspaceSlug]/(settings)/settings/projects/[projectId]/features/intake/page.tsx` | `<PlusIntakeSettings />` sous l'interrupteur « Activer la réception » (4 lignes + import)                     | Formulaires publics et adresse e-mail (5.1, 5.2) ; la page n'est ouverte qu'aux administrateurs du projet |
| `apps/web/components/inbox/content/issue-properties.tsx`                                               | `<PlusIntakeRequester />` à la fin des propriétés d'une demande (1 ligne + import)                            | Origine, demandeur, champs du formulaire et client d'une demande                                          |

Côté serveur : aucune (applications `plane_plus.intake` et `plane_plus.customers`, routes `api/plus/…` et `public_urls.py` du socle). Le formulaire public est servi par l'API du fork (page HTML autonome) plutôt que par l'application `space` de Plane : rien à construire ni à modifier côté `space`, et il marche derrière le même proxy que l'API.

Côté MCP : aucune modification d'un outil officiel ; `plane_mcp/plus/__init__.py` : `plus_project` ajouté à la ligne d'import et à `PLUS_RESOURCES` ; ligne `plus_project` dans `plane_mcp/plus/README.md`.

Point d'accroche du front cherchés dans le front : Plane v1.5.1 ne laisse ni écran de remplacement, ni fichier `extended`, ni menu pour les clients, les formulaires de réception ou la réception par e-mail (seulement des textes de traduction `project_settings.features.intake.form/email` sans écran, et la valeur `EInboxIssueSource.FORMS` que le front affiche déjà en « Intake Form user »). Les accroches sont donc des ajouts d'une ligne dans des écrans existants.

Activation : `PLANE_EXTRA_APPS=…,plane_plus.customers,plane_plus.intake` (api, worker, beat-worker), puis `migrate`. Variables e-mail : voir « Configuration de la boîte e-mail ».

#### Lot 10 — `lot-10-portefeuille.md`

| Fichier                                                        | Ce qui change                                                                                                                                                                                                                                       | Pourquoi                                                                                      |
| -------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| `apps/web/app/routes/extended.ts`                              | Bloc « Lot 10 » : mise en page `plus/portfolio/route/layout.tsx` et 8 routes `:workspaceSlug/teams[/:teamId]`, `initiatives[/:initiativeId]`, `dashboards[/:dashboardId]`, `releases[/:releaseId]` (fichiers dans `apps/web/plus/portfolio/route/`) | Pages du portefeuille ; point d'extension des routes prévu par Plane (`mergeRoutes`)          |
| `apps/web/components/workspace/sidebar/sidebar-menu-items.tsx` | `<PlusSidebarPortfolioItems />` après l'entrée « Clients » du lot 9 (1 ligne + import)                                                                                                                                                              | Entrées « Équipes », « Initiatives », « Tableaux de bord », « Versions » de la section Espace |

Côté serveur : aucune (application `plane_plus.portfolio`, routes `api/plus/portfolio/` et `public_urls.py` du socle). `migrations_lockfile.txt` de Plane inchangé.

**Point d'accroche du front cherchés** : Plane v1.5.1 CE ne laisse ni écran de remplacement, ni fichier `extended`, ni menu pour les équipes, initiatives, tableaux de bord ou versions (seulement les icônes `TeamspacesOutline`, `InitiativeOutline`, `DashboardsOutline`, `ReleasesOutline` de propel, réutilisées). Les routes passent par `extended.ts`, l'entrée de menu par une ligne dans la barre latérale.

Activation : `PLANE_EXTRA_APPS=…,plane_plus.customers,plane_plus.portfolio` (api ; pas de tâche planifiée), puis `migrate`. `plane_plus.worklogs` et `plane_plus.pilotage` sont facultatifs : sans eux, les widgets « Temps passé » et « Mises à jour des projets » sont indisponibles (`available: false`).

#### Lot 11 — `lot-11-evenements.md`

| Fichier                                                              | Ce qui change                                                                                                                                                      | Pourquoi                                                                                                      |
| -------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------- |
| `apps/web/app/routes/extended.ts`                                    | Routes `:workspaceSlug/settings/audit` (`plus/events/audit-page.tsx`), `…/settings/projects/:projectId/rules` et `…/github` (dans le cadre des réglages du projet) | Pages « Journal d'audit », « Règles automatiques », « GitHub » ; point d'extension des routes prévu par Plane |
| `apps/web/components/settings/workspace/sidebar/item-categories.tsx` | `<PlusEventsWorkspaceSettingsNav />` après celui du lot 2 (1 ligne + import)                                                                                       | Entrée « Journal d'audit » (section « Sécurité »), administrateurs seulement                                  |
| `apps/web/components/settings/project/sidebar/item-categories.tsx`   | `<PlusEventsProjectSettingsNav projectId={projectId} />` après celui du lot 2 (1 ligne + import)                                                                   | Section « Automatisation et intégrations » : « Règles automatiques », « GitHub »                              |
| `apps/web/components/issues/issue-detail/sidebar-sections.tsx`       | `<PlusIssueGithub />` après la propriété « Clients » du lot 9 (1 ligne + import)                                                                                   | Propriété « GitHub » du détail d'une tâche (page et aperçu)                                                   |

Côté serveur : **aucune** (signaux Django et signaux Celery dans nos applications, routes `api/plus/…` et `public_urls.py` du socle). La page « Journal d'audit » affiche elle-même la barre latérale des réglages de l'espace, comme la page « Modèles » du lot 2 (le cadre des réglages de l'espace filtre ses pages sur une liste fixe).

Point d'accroche du front cherché : Plane v1.5.1 ne laisse ni écran ni fichier `extended` pour l'audit, les automatisations ou GitHub (l'ancien modèle `integration` de Plane et ses écrans `components/integration/github` ne sont plus branchés). Le front de Plane garde ses deux réglages d'automatisation (archivage, fermeture) ; nos règles ont leur propre page.

Côté MCP : aucune modification d'un outil officiel ; actions ajoutées à `plane_mcp/plus/plus_project.py` ; ligne `plus_project` de `plane_mcp/plus/README.md`. `plane_mcp/plus/__init__.py` inchangé.

Code d'un autre lot utilisé (sans le modifier) : `plane_plus.bulk.services` (lot 5 : `update_issue`, `Changes`, `_load`) pour les actions — simple import, l'application `bulk` n'a pas besoin d'être activée ; `plane_plus.exports.registry` (lot 3) si la file d'export est activée ; `plus/templates/settings-header.tsx` (lot 2) et `plus/exports/` (lot 3) côté front.

Activation : `PLANE_EXTRA_APPS=…,plane_plus.events,plane_plus.automations,plane_plus.github` (api, **worker** et beat-worker : le worker relit l'activité de Plane et exécute les automatisations), puis `migrate` (tables `plus_events`, `plus_audit_settings`, `plus_automation*`, `plus_github_*` ; tâche de purge inscrite). Le fichier `migrations_lockfile.txt` de Plane ne change pas. Ordre : après les applications des lots 1 à 10 et 12 : `…,plane_plus.customers,plane_plus.portfolio,plane_plus.pagedb,plane_plus.events,plane_plus.automations,plane_plus.github`.

Le lanceur `docs/plane-plus/scenarios/run_all.py` (fichier partagé, non modifié) n'a pas encore `11: "plane_plus.events"` dans `LOT_APPS` : sans elle il passe tous les identifiants réunis, ce qui marche aussi (clés `events_*`).

#### Lot 12 — `lot-12-bases.md`

| Fichier                                                | Ce qui change                                                                                                                                                          | Pourquoi                                                                                                                     |
| ------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| `packages/editor/src/extensions/core-without-props.ts` | La ligne du lot 7 (`PlusDrawioExtensionConfig`) devient `...PlusDocumentExtensionConfigs` (import depuis `@/plus/configs`) dans `DocumentEditorExtensionsWithoutProps` | 4.13 : le serveur temps réel garde les bases (conversion HTML ↔ Yjs) ; les prochains blocs s'ajoutent dans `plus/configs.ts` |
| `packages/editor/src/types/editor-extended.ts`         | `TExtendedEditorCommands = "plus-drawio" \| "plus-database"` (point d'extension de Plane)                                                                              | 4.13 : clé de la commande « / »                                                                                              |

Fichiers plane-plus d'autres lots modifiés (pas du code de Plane) : `packages/editor/src/plus/extensions.tsx`, `registry.ts`, `index.ts` (lot 7 : bloc, commande « / », export des types), `apps/web/plus/editor/register.ts` (lot 7 : rendu `database`). Côté serveur : aucune accroche (application `plane_plus.pagedb`, routes `api/plus/pagedb/`). Serveur temps réel : aucune modification (il lit le schéma compilé de `@plane/editor`) ; test ajouté `apps/live/tests/plus/database-block.test.ts`.

**Après toute modification de `packages/editor`** : `pnpm turbo run build --filter=@plane/editor` avant d'essayer le front ou le serveur temps réel (sinon ce dernier retire les blocs `database-component` inconnus des documents).

`PLANE_EXTRA_APPS` doit contenir `plane_plus.wiki` **et** `plane_plus.pagedb` (API ; pas de tâche planifiée) ; l'application refuse de démarrer sans `plane_plus.wiki`. À placer à la fin de la liste de `PATCHES.md` : `…,plane_plus.intake,plane_plus.customers,plane_plus.pagedb`, puis `migrate`.

Liste exacte des fichiers de Plane modifiés ou ajoutés (à vérifier à chaque montée de version) :

```bash
git diff --name-status upstream-v1.5.1 plus -- . ':!apps/api/plane_plus' ':!apps/web/plus' \
  ':!apps/live/src/plus' ':!packages/editor/src/plus' ':!docs/plane-plus'
```

<!-- accroches-des-lots:fin -->

## Règles

- **Pas de code à nous dans `apps/api/plane/`.** Le `makemigrations` de Plane inscrit toutes les applications `plane.*` dans `migrations_lockfile.txt` : une application placée là modifierait ce fichier, ce qui provoquerait un conflit à chaque version. `plane_plus.*` n'y est pas inscrit.
- **Une application par fonctionnalité** : `plane_plus.<nom>`, label `plus_<nom>`, routes sous `api/plus/<nom>/`, avec ses propres migrations.
- **Pas de colonne ajoutée aux tables de Plane** : on utilise des clés étrangères vers elles depuis nos tables.
- **Pour réagir aux actions de Plane** : on utilise les signaux Django dans nos applications, plutôt qu'une modification de ses vues.
- **Toute nouvelle modification du code de Plane** est ajoutée au tableau ci-dessus dans le même commit, et marquée dans le code par un commentaire `plane-plus :`.

## Activer les extensions

```bash
# Dans apps/api/.env (ou les variables du conteneur api, worker et beat-worker)
PLANE_EXTRA_APPS=plane_plus.core,plane_plus.cycles,plane_plus.wiki,plane_plus.editor,plane_plus.templates,plane_plus.exports,plane_plus.worklogs,plane_plus.pilotage,plane_plus.bulk,plane_plus.pagesearch,plane_plus.intake,plane_plus.customers,plane_plus.portfolio,plane_plus.pagedb,plane_plus.events,plane_plus.automations,plane_plus.github
```

**Le front affiche toujours nos écrans** : il suppose que les extensions correspondantes sont activées côté serveur. Une instance qui n'active pas `plane_plus.cycles` doit donc utiliser une image du front sans le lot 1.

Une valeur inconnue ou hors `plane_plus.*` fait échouer le démarrage. C'est voulu : une faute de frappe ne doit pas désactiver une fonctionnalité sans que personne ne le remarque.

`GET /api/plus/core/status/` (utilisateur connecté) renvoie la liste des extensions activées.

## Tests

```bash
cp apps/api/.env.example apps/api/.env   # une seule fois
# Tests de plane-plus
docker compose -f docker-compose-test.yml -p plane-plus-test run --rm --build \
  -e PLANE_EXTRA_APPS=plane_plus.core,plane_plus.cycles,plane_plus.wiki,plane_plus.editor,plane_plus.templates,plane_plus.exports,plane_plus.worklogs,plane_plus.pilotage,plane_plus.bulk,plane_plus.pagesearch,plane_plus.intake,plane_plus.customers,plane_plus.portfolio,plane_plus.pagedb,plane_plus.events,plane_plus.automations,plane_plus.github api-tests python -m pytest plane_plus -p no:cacheprovider
# Suite complète de Plane, extensions activées (sans -n : la collecte de Plane n'est pas stable sous xdist)
docker compose -f docker-compose-test.yml -p plane-plus-test run --rm \
  -e PLANE_EXTRA_APPS=plane_plus.core,plane_plus.cycles,plane_plus.wiki,plane_plus.editor,plane_plus.templates,plane_plus.exports,plane_plus.worklogs,plane_plus.pilotage,plane_plus.bulk,plane_plus.pagesearch,plane_plus.intake,plane_plus.customers,plane_plus.portfolio,plane_plus.pagedb,plane_plus.events,plane_plus.automations,plane_plus.github api-tests python -m pytest -p no:cacheprovider -q
docker compose -f docker-compose-test.yml -p plane-plus-test down -v
```

## Front : vérifications

```bash
pnpm install --frozen-lockfile
pnpm turbo run check:types --filter=web
cd apps/web && pnpm exec oxlint plus && pnpm exec oxfmt --check plus
```

## Essayer en local

```bash
cp .env.example .env && cp apps/web/.env.example apps/web/.env
# apps/api/.env : ajouter SECRET_KEY="<50 caractères>" et PLANE_EXTRA_APPS=plane_plus.core,plane_plus.cycles,plane_plus.wiki,plane_plus.editor,plane_plus.templates,plane_plus.exports,plane_plus.worklogs,plane_plus.pilotage,plane_plus.bulk,plane_plus.pagesearch,plane_plus.intake,plane_plus.customers,plane_plus.portfolio,plane_plus.pagedb,plane_plus.events,plane_plus.automations,plane_plus.github
docker compose -f docker-compose-local.yml -p plane-plus-dev up -d --build
docker compose -f docker-compose-local.yml -p plane-plus-dev exec api   python manage.py shell -c "from plane_plus.seed_demo import run; run()"
cd apps/web && pnpm dev      # http://localhost:3000, compte demo@plane-plus.local / DemoPlanePlus2026!
```

## Monter de version

La branche `main` est publique : on **fusionne** le tag officiel (jamais de rebase, qui réécrirait l'historique publié).

```bash
git remote add upstream https://github.com/makeplane/plane.git   # une seule fois
git fetch upstream --tags
git merge vX.Y.Z
# conflits : uniquement sur les lignes du tableau « Modifications » ; README.md : garder le nôtre
# mettre à jour la section « Base » ci-dessus, vérifier chaque ligne du tableau, lancer les deux commandes de test, pousser
```

Le push sur `main` déclenche `.github/workflows/altitude-images.yml`, qui publie les images `ghcr.io/jfminatchy/altitude-*`. Un tag `vX.Y.Z` publie les mêmes images sous ce numéro. Les workflows d'origine de Plane restent dans le dossier pour limiter les conflits ; aucun ne se déclenche sur `main`.
