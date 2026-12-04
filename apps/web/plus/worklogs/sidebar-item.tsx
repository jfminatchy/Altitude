/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 3 : entrée « Temps passé » de la section Espace de la barre latérale,
 * toujours visible (comme « Projets »), dans le même style que les entrées de Plane.
 */

import { observer } from "mobx-react";
import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { ListItem, ListItemLabel } from "@makeplane/propel/components/list";
import { ListItemLink } from "@makeplane/propel/elements/list";
import { TimeTrackingOutline } from "@makeplane/propel/icons";
import { EUserPermissionsLevel } from "@plane/constants";
import { EUserWorkspaceRoles } from "@plane/types";
import { useAppTheme } from "@/hooks/store/use-app-theme";
import { useUserPermissions } from "@/hooks/store/user";

export const PlusSidebarTimeItem = observer(function PlusSidebarTimeItem() {
  const { workspaceSlug } = useParams();
  const pathname = usePathname();
  const { allowPermissions } = useUserPermissions();
  const { toggleSidebar, isExtendedSidebarOpened, toggleExtendedSidebar } = useAppTheme();
  const slug = workspaceSlug?.toString() ?? "";

  // Administrateurs et membres de l'espace : les invités ne saisissent pas de temps.
  if (!allowPermissions([EUserWorkspaceRoles.ADMIN, EUserWorkspaceRoles.MEMBER], EUserPermissionsLevel.WORKSPACE, slug))
    return null;

  const href = `/${slug}/time/`;
  return (
    <ListItem density="comfortable">
      <ListItemLink
        href={href}
        render={<Link href={href} />}
        onClick={() => {
          if (window.innerWidth < 768) toggleSidebar();
          if (isExtendedSidebarOpened) toggleExtendedSidebar(false);
        }}
        aria-current={pathname.includes(`/${slug}/time`) ? "page" : undefined}
      >
        <TimeTrackingOutline className="size-4 flex-shrink-0" />
        <ListItemLabel>Temps passé</ListItemLabel>
      </ListItemLink>
    </ListItem>
  );
});
