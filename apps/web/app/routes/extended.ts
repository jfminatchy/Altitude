/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { RouteConfigEntry } from "@react-router/dev/routes";
import { layout, route } from "@react-router/dev/routes";

// plane-plus : pages ajoutées par le fork (voir PATCHES.md). mergeRoutes() (app/routes/core.ts) les range
// dans les mêmes cadres (layouts) que les pages de Plane, repérés par leur fichier. Un lot = un bloc.
const SETTINGS = "./(all)/[workspaceSlug]/(settings)";

export const extendedRoutes: RouteConfigEntry[] = [
  layout("./(all)/layout.tsx", [
    layout("./(all)/[workspaceSlug]/layout.tsx", [
      layout("./(all)/[workspaceSlug]/(projects)/layout.tsx", [
        // Lot 3 : page « Temps passé » de l'espace
        layout("../plus/worklogs/route/layout.tsx", [route(":workspaceSlug/time", "../plus/worklogs/route/page.tsx")]),
        // Lot 10 : équipes, initiatives, tableaux de bord et versions de l'espace (portefeuille)
        layout("../plus/portfolio/route/layout.tsx", [
          route(":workspaceSlug/teams", "../plus/portfolio/route/teams.tsx"),
          route(":workspaceSlug/teams/:teamId", "../plus/portfolio/route/team.tsx"),
          route(":workspaceSlug/initiatives", "../plus/portfolio/route/initiatives.tsx"),
          route(":workspaceSlug/initiatives/:initiativeId", "../plus/portfolio/route/initiative.tsx"),
          route(":workspaceSlug/dashboards", "../plus/portfolio/route/dashboards.tsx"),
          route(":workspaceSlug/dashboards/:dashboardId", "../plus/portfolio/route/dashboard.tsx"),
          route(":workspaceSlug/releases", "../plus/portfolio/route/releases.tsx"),
          route(":workspaceSlug/releases/:releaseId", "../plus/portfolio/route/release.tsx"),
        ]),
        // Lot 9 : fiches clients de l'espace
        layout("../plus/customers/route/layout.tsx", [
          route(":workspaceSlug/customers", "../plus/customers/route/page.tsx"),
        ]),
        // Lot 6 : wiki de l'espace de travail
        layout("./(all)/[workspaceSlug]/(projects)/wiki/layout.tsx", [
          route(":workspaceSlug/wiki", "./(all)/[workspaceSlug]/(projects)/wiki/page.tsx"),
          // Lot 8 : recherche dans les pages, statistiques et exports (avant :pageId, chemins fixes)
          route(":workspaceSlug/wiki/search", "../plus/pagesearch/route/search.tsx"),
          route(":workspaceSlug/wiki/insights", "../plus/pagesearch/route/insights.tsx"),
          route(":workspaceSlug/wiki/:pageId", "./(all)/[workspaceSlug]/(projects)/wiki/[pageId]/page.tsx"),
        ]),
        // Lot 4 : vues d'ensemble du projet et du module (dans le cadre d'un projet)
        layout("./(all)/[workspaceSlug]/(projects)/projects/(detail)/[projectId]/layout.tsx", [
          layout("./(all)/[workspaceSlug]/(projects)/projects/(detail)/[projectId]/overview/layout.tsx", [
            route(
              ":workspaceSlug/projects/:projectId/overview",
              "./(all)/[workspaceSlug]/(projects)/projects/(detail)/[projectId]/overview/page.tsx"
            ),
          ]),
          layout(
            "./(all)/[workspaceSlug]/(projects)/projects/(detail)/[projectId]/modules/(plus-overview)/[moduleId]/overview/layout.tsx",
            [
              route(
                ":workspaceSlug/projects/:projectId/modules/:moduleId/overview",
                "./(all)/[workspaceSlug]/(projects)/projects/(detail)/[projectId]/modules/(plus-overview)/[moduleId]/overview/page.tsx"
              ),
            ]
          ),
        ]),
      ]),
      layout(`${SETTINGS}/layout.tsx`, [
        // Lot 2 : modèles de l'espace (la page affiche elle-même la barre latérale des réglages de l'espace)
        route(":workspaceSlug/settings/templates", "../plus/templates/pages/workspace-templates.tsx"),
        // Lot 11 : journal d'audit de l'espace (administrateurs)
        route(":workspaceSlug/settings/audit", "../plus/events/audit-page.tsx"),
        layout(`${SETTINGS}/settings/projects/layout.tsx`, [
          layout(`${SETTINGS}/settings/projects/[projectId]/layout.tsx`, [
            // Lot 2 : modèles et tâches récurrentes du projet
            route(
              ":workspaceSlug/settings/projects/:projectId/templates",
              "../plus/templates/pages/project-templates.tsx"
            ),
            route(
              ":workspaceSlug/settings/projects/:projectId/recurring",
              "../plus/templates/pages/project-recurring.tsx"
            ),
            // Lot 11 : règles automatiques et intégration GitHub du projet
            route(":workspaceSlug/settings/projects/:projectId/rules", "../plus/automations/rules-page.tsx"),
            route(":workspaceSlug/settings/projects/:projectId/github", "../plus/github/settings-page.tsx"),
          ]),
        ]),
      ]),
    ]),
  ]),
];
