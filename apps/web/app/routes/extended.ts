/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { RouteConfigEntry } from "@react-router/dev/routes";
import { layout, route } from "@react-router/dev/routes";

// plane-plus : routes des lots (voir PATCHES.md). Les layouts parents sont ceux de app/routes/core.ts :
// mergeRoutes y ajoute ces routes. Un lot = un bloc sous la mise en page des projets.
export const extendedRoutes: RouteConfigEntry[] = [
  layout("./(all)/layout.tsx", [
    layout("./(all)/[workspaceSlug]/layout.tsx", [
      layout("./(all)/[workspaceSlug]/(projects)/layout.tsx", [
        // lot 3 : page « Temps passé » de l'espace
        layout("../plus/worklogs/route/layout.tsx", [route(":workspaceSlug/time", "../plus/worklogs/route/page.tsx")]),
        // lot 6 : wiki de l'espace de travail
        layout("./(all)/[workspaceSlug]/(projects)/wiki/layout.tsx", [
          route(":workspaceSlug/wiki", "./(all)/[workspaceSlug]/(projects)/wiki/page.tsx"),
          route(":workspaceSlug/wiki/:pageId", "./(all)/[workspaceSlug]/(projects)/wiki/[pageId]/page.tsx"),
        ]),
      ]),
    ]),
  ]),
];
