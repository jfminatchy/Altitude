/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { layout, route } from "@react-router/dev/routes";
import type { RouteConfigEntry } from "@react-router/dev/routes";

// plane-plus : pages ajoutées par le fork (voir PATCHES.md). mergeRoutes() les range dans les
// mêmes cadres (layouts) que les pages de Plane, repérés par leur fichier.
const SETTINGS = "./(all)/[workspaceSlug]/(settings)";

export const extendedRoutes: RouteConfigEntry[] = [
  layout("./(all)/layout.tsx", [
    layout("./(all)/[workspaceSlug]/layout.tsx", [
      layout(`${SETTINGS}/layout.tsx`, [
        // Lot 2 : modèles de l'espace (la page affiche elle-même la barre latérale des réglages de l'espace)
        route(":workspaceSlug/settings/templates", "../plus/templates/pages/workspace-templates.tsx"),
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
          ]),
        ]),
      ]),
    ]),
  ]),
];
