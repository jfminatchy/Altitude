/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 1.12 : entrée « Vue d'ensemble » dans la navigation d'un projet (barre latérale et onglets).
 */

import { EUserPermissions } from "@plane/constants";
import { OverviewOutline } from "@makeplane/propel/icons";
import type { TNavigationItem } from "@/components/navigation/tab-navigation-root";

export const plusProjectNavigationItems = (workspaceSlug: string, projectId: string): TNavigationItem[] => [
  {
    // Clé absente des traductions de Plane : t() renvoie la clé telle quelle (texte en français).
    i18n_key: "Vue d'ensemble",
    key: "plus_overview",
    name: "Vue d'ensemble",
    href: `/${workspaceSlug}/projects/${projectId}/overview`,
    icon: OverviewOutline,
    access: [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    shouldRender: true,
    sortOrder: 0,
  },
];
