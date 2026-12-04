/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 4 : route de la vue d'ensemble du projet (déclarée dans app/routes/extended.ts).
 */

import { Outlet } from "react-router";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { PlusProjectOverviewHeader } from "@/plus/pilotage/headers";

export default function ProjectOverviewLayout() {
  return (
    <>
      <AppHeader header={<PlusProjectOverviewHeader />} />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}
