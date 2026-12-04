/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.8 : pages parentes dans le fil d'Ariane (pages du wiki et pages de projet).
 */

import useSWR from "swr";
import { PagesOutline } from "@makeplane/propel/icons";
import { Breadcrumbs } from "@plane/blocks/breadcrumb";
import { getPageName } from "@plane/utils";
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
import { plusWikiService } from "./service";

type Args = {
  workspaceSlug: string;
  pageId: string | undefined;
  /** Lien d'une page parente. */
  hrefFor: (pageId: string) => string;
};

/**
 * Éléments de fil d'Ariane des pages parentes, à placer avant la page courante dans <Breadcrumbs>
 * (un tableau : Breadcrumbs l'aplatit avec React.Children.toArray).
 */
export const usePlusAncestorCrumbs = ({ workspaceSlug, pageId, hrefFor }: Args) => {
  const { data } = useSWR(workspaceSlug && pageId ? `PLUS_PAGE_BREADCRUMB_${pageId}` : null, () =>
    plusWikiService.breadcrumb(workspaceSlug, pageId ?? "")
  );
  return (data ?? []).map((crumb) => (
    <Breadcrumbs.Item
      key={`plus-crumb-${crumb.id}`}
      component={
        <BreadcrumbLink
          label={getPageName(crumb.name)}
          href={hrefFor(crumb.id)}
          icon={<PagesOutline className="h-4 w-4 text-tertiary" />}
        />
      }
    />
  ));
};
