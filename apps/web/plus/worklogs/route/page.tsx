/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 3 : page /<espace>/time (déclarée dans app/routes/extended.ts).
 */

import { observer } from "mobx-react";
import { PageHead } from "@/components/core/page-title";
import { useWorkspace } from "@/hooks/store/use-workspace";
import { PlusTimePage } from "../time-page";

function PlusTimeRoute() {
  const { currentWorkspace } = useWorkspace();
  return (
    <>
      <PageHead title={currentWorkspace?.name ? `${currentWorkspace.name} - Temps passé` : undefined} />
      <PlusTimePage />
    </>
  );
}

export default observer(PlusTimeRoute);
