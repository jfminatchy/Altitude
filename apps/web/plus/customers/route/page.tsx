/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 9 : page /<espace>/customers (déclarée dans app/routes/extended.ts).
 */

import { observer } from "mobx-react";
import { EUserPermissionsLevel } from "@plane/constants";
import { EUserWorkspaceRoles } from "@plane/types";
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUserPermissions } from "@/hooks/store/user";
import { PlusCustomersPage } from "../customers-page";

function PlusCustomersRoute() {
  const { currentWorkspace } = useWorkspace();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const allowed = allowPermissions(
    [EUserWorkspaceRoles.ADMIN, EUserWorkspaceRoles.MEMBER],
    EUserPermissionsLevel.WORKSPACE,
    currentWorkspace?.slug
  );
  return (
    <>
      <PageHead title={currentWorkspace?.name ? `${currentWorkspace.name} - Clients` : undefined} />
      {workspaceUserInfo && !allowed ? <NotAuthorizedView section="general" /> : <PlusCustomersPage />}
    </>
  );
}

export default observer(PlusCustomersRoute);
