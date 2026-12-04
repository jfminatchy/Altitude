/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.1 : cadre du wiki (en-tête avec fil d'Ariane, arborescence à gauche, contenu à droite).
 * Route : app/(all)/[workspaceSlug]/(projects)/wiki/layout.tsx.
 */

import type { ReactNode } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { BookClosedOutline, PagesOutline } from "@makeplane/propel/icons";
import { Breadcrumbs } from "@plane/blocks/breadcrumb";
import { Header } from "@plane/blocks/layout";
import { getPageName } from "@plane/utils";
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
import { AppHeader } from "@/components/core/app-header";
import { PageHeaderActions } from "@/components/pages/header/actions";
import { PageSyncingBadge } from "@/components/pages/header/syncing-badge";
import { EPageStoreType, usePageStore } from "@/hooks/store";
import { usePlusAncestorCrumbs } from "./breadcrumbs";
import { PlusWikiSidebar } from "./sidebar";

const storeType = EPageStoreType.WORKSPACE;

const PlusWikiHeader = observer(function PlusWikiHeader() {
  const { workspaceSlug, pageId } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const { getPageById } = usePageStore(storeType);
  const page = pageId ? getPageById(pageId.toString()) : undefined;
  const ancestorCrumbs = usePlusAncestorCrumbs({
    workspaceSlug: slug,
    pageId: pageId?.toString(),
    hrefFor: (id) => `/${slug}/wiki/${id}`,
  });

  return (
    <Header>
      <Header.LeftItem>
        <Breadcrumbs>
          <Breadcrumbs.Item
            component={
              <BreadcrumbLink
                label="Wiki"
                href={`/${slug}/wiki`}
                icon={<BookClosedOutline className="h-4 w-4 text-tertiary" />}
              />
            }
            isLast={!page}
          />
          {page && ancestorCrumbs}
          {page && (
            <Breadcrumbs.Item
              component={
                <BreadcrumbLink
                  label={getPageName(page.name)}
                  icon={<PagesOutline className="h-4 w-4 text-tertiary" />}
                  isLast
                />
              }
              isLast
            />
          )}
        </Breadcrumbs>
      </Header.LeftItem>
      {page && (
        <Header.RightItem>
          <PageSyncingBadge syncStatus={page.isSyncingWithServer} />
          <PageHeaderActions page={page} storeType={storeType} />
        </Header.RightItem>
      )}
    </Header>
  );
});

export function PlusWikiLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <AppHeader header={<PlusWikiHeader />} />
      <div className="flex h-full w-full overflow-hidden">
        <aside className="hidden w-72 shrink-0 overflow-y-auto border-r border-subtle bg-surface-1 md:block">
          <PlusWikiSidebar />
        </aside>
        <main className="relative h-full min-w-0 flex-1 overflow-hidden">{children}</main>
      </div>
    </>
  );
}
