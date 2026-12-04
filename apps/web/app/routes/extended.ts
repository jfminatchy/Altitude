/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { layout, route } from "@react-router/dev/routes";
import type { RouteConfigEntry } from "@react-router/dev/routes";

export const extendedRoutes: RouteConfigEntry[] = [
  // plane-plus : page « Temps passé » de l'espace (lot 3), fusionnée sous la mise en page des projets (voir PATCHES.md)
  layout("./(all)/layout.tsx", [
    layout("./(all)/[workspaceSlug]/layout.tsx", [
      layout("./(all)/[workspaceSlug]/(projects)/layout.tsx", [
        layout("../plus/worklogs/route/layout.tsx", [route(":workspaceSlug/time", "../plus/worklogs/route/page.tsx")]),
      ]),
    ]),
  ]),
];
