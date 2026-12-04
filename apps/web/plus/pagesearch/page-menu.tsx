/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.11 et 4.12 : « Statistiques » et « Exporter… » dans le menu « … » d'une page
 * (pages de projet comme pages du wiki). Branché dans components/pages/dropdowns/actions.tsx.
 */

import type { JSX } from "react";
import { useState } from "react";
import { useParams } from "next/navigation";
import { AnalyticsOutline, DownloadOutline } from "@makeplane/propel/icons";
import type { TContextMenuItem } from "@plane/blocks/context-menu";
import { getPageName } from "@plane/utils";
import type { TPageInstance } from "@/store/pages/base-page";
import { PlusPageExportDialog } from "./export-dialog";
import { PlusPageStatsDialog } from "./page-stats-dialog";

export const usePlusPageInsightsActions = (props: {
  page: TPageInstance;
}): { items: TContextMenuItem[]; modals: JSX.Element | null } => {
  const { page } = props;
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const [dialog, setDialog] = useState<"stats" | "export" | null>(null);
  const pageId = page.id ?? "";

  const items: TContextMenuItem[] = [
    {
      key: "plus-page-stats",
      title: "Statistiques",
      icon: AnalyticsOutline,
      action: () => setDialog("stats"),
      shouldRender: !!pageId,
    },
    {
      key: "plus-page-export",
      title: "Exporter…",
      icon: DownloadOutline,
      action: () => setDialog("export"),
      shouldRender: !!pageId,
    },
  ].filter((item) => item.shouldRender);

  const modals = (
    <>
      {dialog === "stats" && (
        <PlusPageStatsDialog workspaceSlug={slug} pageId={pageId} onClose={() => setDialog(null)} />
      )}
      {dialog === "export" && (
        <PlusPageExportDialog
          workspaceSlug={slug}
          target={{ scope: "page", page_id: pageId }}
          title={getPageName(page.name)}
          onClose={() => setDialog(null)}
        />
      )}
    </>
  );

  return { items, modals };
};
