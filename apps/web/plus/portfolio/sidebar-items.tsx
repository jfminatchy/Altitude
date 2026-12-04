/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 10 : entrées « Équipes », « Initiatives », « Tableaux de bord » et « Versions » de la
 * section Espace de la barre latérale, pour les administrateurs et membres (selon les fonctionnalités
 * activées de l'espace).
 */

import { observer } from "mobx-react";
import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import useSWR from "swr";
import { ListItem, ListItemLabel } from "@makeplane/propel/components/list";
import { ListItemLink } from "@makeplane/propel/elements/list";
import { DashboardsOutline, InitiativeOutline, ReleasesOutline, TeamspacesOutline } from "@makeplane/propel/icons";
import { EUserPermissionsLevel } from "@plane/constants";
import { EUserWorkspaceRoles } from "@plane/types";
import { useAppTheme } from "@/hooks/store/use-app-theme";
import { useUserPermissions } from "@/hooks/store/user";
import type { TPlusFeatures } from "./service";
import { plusPortfolioService } from "./service";

const ENTRIES: { path: string; label: string; feature: keyof TPlusFeatures; Icon: typeof TeamspacesOutline }[] = [
  { path: "teams", label: "Équipes", feature: "teams", Icon: TeamspacesOutline },
  { path: "initiatives", label: "Initiatives", feature: "initiatives", Icon: InitiativeOutline },
  { path: "dashboards", label: "Tableaux de bord", feature: "dashboards", Icon: DashboardsOutline },
  { path: "releases", label: "Versions", feature: "releases", Icon: ReleasesOutline },
];

export const PlusSidebarPortfolioItems = observer(function PlusSidebarPortfolioItems() {
  const { workspaceSlug } = useParams();
  const pathname = usePathname();
  const { allowPermissions } = useUserPermissions();
  const { toggleSidebar, isExtendedSidebarOpened, toggleExtendedSidebar } = useAppTheme();
  const slug = workspaceSlug?.toString() ?? "";
  const allowed = allowPermissions(
    [EUserWorkspaceRoles.ADMIN, EUserWorkspaceRoles.MEMBER],
    EUserPermissionsLevel.WORKSPACE,
    slug
  );
  const { data: features } = useSWR(allowed && slug ? `PLUS_PORTFOLIO_FEATURES_${slug}` : null, () =>
    plusPortfolioService.features(slug)
  );
  if (!allowed || !features) return null;

  return (
    <>
      {ENTRIES.filter((entry) => features[entry.feature]).map(({ path, label, Icon }) => {
        const href = `/${slug}/${path}/`;
        return (
          <ListItem key={path} density="comfortable">
            <ListItemLink
              href={href}
              render={<Link href={href} />}
              onClick={() => {
                if (window.innerWidth < 768) toggleSidebar();
                if (isExtendedSidebarOpened) toggleExtendedSidebar(false);
              }}
              aria-current={pathname.includes(`/${slug}/${path}`) ? "page" : undefined}
            >
              <Icon className="size-4 flex-shrink-0" />
              <ListItemLabel>{label}</ListItemLabel>
            </ListItemLink>
          </ListItem>
        );
      })}
    </>
  );
});
