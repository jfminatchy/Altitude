/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 10 : titre de l'onglet et accès (administrateurs et membres de l'espace).
 */

import type { ReactNode } from "react";
import { observer } from "mobx-react";
import { EUserPermissionsLevel } from "@plane/constants";
import { EUserWorkspaceRoles } from "@plane/types";
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUserPermissions } from "@/hooks/store/user";

export const PlusPortfolioGuard = observer(function PlusPortfolioGuard(props: { title: string; children: ReactNode }) {
  const { currentWorkspace } = useWorkspace();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const allowed = allowPermissions(
    [EUserWorkspaceRoles.ADMIN, EUserWorkspaceRoles.MEMBER],
    EUserPermissionsLevel.WORKSPACE,
    currentWorkspace?.slug
  );
  return (
    <>
      <PageHead title={currentWorkspace?.name ? `${currentWorkspace.name} - ${props.title}` : undefined} />
      {workspaceUserInfo && !allowed ? <NotAuthorizedView section="general" /> : props.children}
    </>
  );
});
