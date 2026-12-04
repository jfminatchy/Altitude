/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 9 : mise en page de /<espace>/customers (déclarée dans app/routes/extended.ts).
 */

import { observer } from "mobx-react";
import { Outlet } from "react-router";
import { CustomersOutline } from "@makeplane/propel/icons";
import { Breadcrumbs } from "@plane/blocks/breadcrumb";
import { Header } from "@plane/blocks/layout";
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";

const PlusCustomersHeader = observer(function PlusCustomersHeader() {
  return (
    <Header>
      <Header.LeftItem>
        <Breadcrumbs>
          <Breadcrumbs.Item
            component={<BreadcrumbLink label="Clients" icon={<CustomersOutline className="h-4 w-4 text-tertiary" />} />}
          />
        </Breadcrumbs>
      </Header.LeftItem>
    </Header>
  );
});

export default function PlusCustomersLayout() {
  return (
    <>
      <AppHeader header={<PlusCustomersHeader />} />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}
