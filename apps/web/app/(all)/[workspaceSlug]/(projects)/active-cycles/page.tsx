/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// components
import { PageHead } from "@/components/core/page-title";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
// plane-plus : cycles en cours de tous les projets, à la place de l'écran de remplacement de Plane (voir PATCHES.md)
import { PlusWorkspaceActiveCycles } from "@/plus/cycles/active-cycles";

function WorkspaceActiveCyclesPage() {
  const { currentWorkspace } = useWorkspace();
  // derived values
  const pageTitle = currentWorkspace?.name ? `${currentWorkspace?.name} - Active Cycles` : undefined;

  return (
    <>
      <PageHead title={pageTitle} />
      <PlusWorkspaceActiveCycles />
    </>
  );
}

export default observer(WorkspaceActiveCyclesPage);
