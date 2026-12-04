/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 10 : mise en page commune des pages du portefeuille (déclarée dans app/routes/extended.ts).
 * Le fil d'Ariane suit la section : Équipes, Initiatives, Tableaux de bord ou Versions.
 */

import { observer } from "mobx-react";
import { usePathname } from "next/navigation";
import { Outlet } from "react-router";
import { DashboardsOutline, InitiativeOutline, ReleasesOutline, TeamspacesOutline } from "@makeplane/propel/icons";
import { Breadcrumbs } from "@plane/blocks/breadcrumb";
import { Header } from "@plane/blocks/layout";
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";

const SECTIONS = [
  { path: "teams", label: "Équipes", Icon: TeamspacesOutline },
  { path: "initiatives", label: "Initiatives", Icon: InitiativeOutline },
  { path: "dashboards", label: "Tableaux de bord", Icon: DashboardsOutline },
  { path: "releases", label: "Versions", Icon: ReleasesOutline },
];

const PlusPortfolioHeader = observer(function PlusPortfolioHeader() {
  const pathname = usePathname();
  const parts = pathname.split("/").filter(Boolean);
  const section = SECTIONS.find((s) => parts[1] === s.path) ?? SECTIONS[0];
  const { Icon } = section;
  return (
    <Header>
      <Header.LeftItem>
        <Breadcrumbs>
          <Breadcrumbs.Item
            component={
              <BreadcrumbLink
                href={`/${parts[0]}/${section.path}/`}
                label={section.label}
                icon={<Icon className="h-4 w-4 text-tertiary" />}
              />
            }
          />
        </Breadcrumbs>
      </Header.LeftItem>
    </Header>
  );
});

export default function PlusPortfolioLayout() {
  return (
    <>
      <AppHeader header={<PlusPortfolioHeader />} />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}
