/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.8 et 4.9 : « Partager… » et « Ranger sous… » dans le menu « … » d'une page
 * (pages de projet comme pages du wiki). Branché dans components/pages/dropdowns/actions.tsx.
 */

import type { JSX } from "react";
import { useState } from "react";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { AddPageOutline, MovePageOutline, ShareOutline } from "@makeplane/propel/icons";
import type { TContextMenuItem } from "@plane/blocks/context-menu";
import { setToast } from "@plane/blocks/toast";
import { EPageAccess } from "@plane/constants";
import { EPageStoreType, usePageStore } from "@/hooks/store/use-page-store";
import { useAppRouter } from "@/hooks/use-app-router";
import { ProjectPageService } from "@/services/page";
import type { TPageInstance } from "@/store/pages/base-page";
import { PlusPageMoveDialog } from "./move-dialog";
import type { TPlusWikiPageInstance } from "./page";
import { plusWikiService } from "./service";
import { PlusPageShareDialog } from "./share-dialog";

type Props = { page: TPageInstance; storeType: EPageStoreType };

const projectPageService = new ProjectPageService();

export const usePlusPageActions = (props: Props): { items: TContextMenuItem[]; modals: JSX.Element | null } => {
  const { page, storeType } = props;
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const [dialog, setDialog] = useState<"share" | "move" | null>(null);
  const isWikiStore = storeType === EPageStoreType.WORKSPACE;
  const wikiPage = isWikiStore ? (page as TPlusWikiPageInstance) : undefined;
  const projectId = page.project_ids?.[0];
  const router = useAppRouter();
  const wikiStore = usePageStore(EPageStoreType.WORKSPACE);

  /** 4.8 : nouvelle sous-page, dans le wiki ou dans le projet de la page (champ « parent » de Plane). */
  const createSubPage = async () => {
    try {
      if (!projectId) {
        const child = await wikiStore.createWikiPage(slug, { parent_id: page.id ?? null });
        router.push(`/${slug}/wiki/${child.id}`);
      } else {
        const child = await projectPageService.create(slug, projectId, {
          name: "",
          parent: page.id,
        } as Parameters<ProjectPageService["create"]>[2]);
        router.push(`/${slug}/projects/${projectId}/pages/${child.id}`);
      }
    } catch (error) {
      setToast({ type: "error", title: "Création impossible", message: (error as Error).message });
    }
  };

  // Page de projet : la parente actuelle vient de l'arborescence du projet (la liste de Plane ne l'a pas).
  const { data: projectTree } = useSWR(
    !isWikiStore && projectId && dialog === "move" ? `PLUS_PROJECT_PAGE_TREE_${projectId}` : null,
    () => plusWikiService.projectTree(slug, projectId ?? "")
  );
  const parentId = wikiPage ? wikiPage.parent_id : (projectTree?.find((p) => p.id === page.id)?.parent_id ?? null);

  const canShare = wikiPage
    ? wikiPage.can_share
    : page.isCurrentUserOwner || (page.access === EPageAccess.PUBLIC && page.canCurrentUserEditPage);

  const items: TContextMenuItem[] = [
    {
      key: "plus-sub-page",
      title: "Nouvelle sous-page",
      icon: AddPageOutline,
      action: () => void createSubPage(),
      // Une page de projet ouverte depuis le wiki (partagée avec moi) n'a pas de sous-page ici.
      shouldRender: page.canCurrentUserEditPage && !page.archived_at && !(wikiPage && !wikiPage.is_wiki),
    },
    {
      key: "plus-share",
      title: "Partager…",
      icon: ShareOutline,
      action: () => setDialog("share"),
      shouldRender: canShare && !page.archived_at,
    },
    {
      key: "plus-move",
      title: "Ranger sous…",
      icon: MovePageOutline,
      action: () => setDialog("move"),
      shouldRender: page.canCurrentUserEditPage && !page.archived_at && !page.is_locked,
    },
  ].filter((item) => item.shouldRender);

  const modals = (
    <>
      {dialog === "share" && <PlusPageShareDialog workspaceSlug={slug} page={page} onClose={() => setDialog(null)} />}
      {dialog === "move" && (!projectId || isWikiStore || projectTree) && (
        <PlusPageMoveDialog
          workspaceSlug={slug}
          page={{
            id: page.id,
            name: page.name,
            project_ids: page.project_ids,
            parent_id: parentId,
            collection_id: wikiPage?.collection_id ?? null,
          }}
          onClose={() => setDialog(null)}
        />
      )}
    </>
  );

  return { items, modals };
};
