/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 3 : mise en page de /<espace>/time (déclarée dans app/routes/extended.ts).
 */

import { observer } from "mobx-react";
import { Outlet } from "react-router";
import { TimeTrackingOutline } from "@makeplane/propel/icons";
import { Breadcrumbs } from "@plane/blocks/breadcrumb";
import { Header } from "@plane/blocks/layout";
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";

const PlusTimeHeader = observer(function PlusTimeHeader() {
  return (
    <Header>
      <Header.LeftItem>
        <Breadcrumbs>
          <Breadcrumbs.Item
            component={
              <BreadcrumbLink label="Temps passé" icon={<TimeTrackingOutline className="h-4 w-4 text-tertiary" />} />
            }
          />
        </Breadcrumbs>
      </Header.LeftItem>
    </Header>
  );
});

export default function PlusTimeLayout() {
  return (
    <>
      <AppHeader header={<PlusTimeHeader />} />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}
