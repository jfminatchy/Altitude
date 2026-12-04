/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 4 : route de la vue d'ensemble d'un module (déclarée dans app/routes/extended.ts).
 */

import { Outlet } from "react-router";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { PlusModuleOverviewHeader } from "@/plus/pilotage/headers";

export default function ModuleOverviewLayout() {
  return (
    <>
      <AppHeader header={<PlusModuleOverviewHeader />} />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}
