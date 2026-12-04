/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 5.4 : entrée « Clients » de la section Espace de la barre latérale,
 * pour les administrateurs et membres de l'espace (les invités n'y ont pas accès).
 */

import { observer } from "mobx-react";
import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { ListItem, ListItemLabel } from "@makeplane/propel/components/list";
import { ListItemLink } from "@makeplane/propel/elements/list";
import { CustomersOutline } from "@makeplane/propel/icons";
import { EUserPermissionsLevel } from "@plane/constants";
import { EUserWorkspaceRoles } from "@plane/types";
import { useAppTheme } from "@/hooks/store/use-app-theme";
import { useUserPermissions } from "@/hooks/store/user";

export const PlusSidebarCustomersItem = observer(function PlusSidebarCustomersItem() {
  const { workspaceSlug } = useParams();
  const pathname = usePathname();
  const { allowPermissions } = useUserPermissions();
  const { toggleSidebar, isExtendedSidebarOpened, toggleExtendedSidebar } = useAppTheme();
  const slug = workspaceSlug?.toString() ?? "";

  if (!allowPermissions([EUserWorkspaceRoles.ADMIN, EUserWorkspaceRoles.MEMBER], EUserPermissionsLevel.WORKSPACE, slug))
    return null;

  const href = `/${slug}/customers/`;
  return (
    <ListItem density="comfortable">
      <ListItemLink
        href={href}
        render={<Link href={href} />}
        onClick={() => {
          if (window.innerWidth < 768) toggleSidebar();
          if (isExtendedSidebarOpened) toggleExtendedSidebar(false);
        }}
        aria-current={pathname.includes(`/${slug}/customers`) ? "page" : undefined}
      >
        <CustomersOutline className="size-4 flex-shrink-0" />
        <ListItemLabel>Clients</ListItemLabel>
      </ListItemLink>
    </ListItem>
  );
});
