/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.1 : une page ouverte dans le wiki (page du wiki, ou page partagée avec moi).
 *
 * Même éditeur collaboratif que les pages de projet (PageRoot de Plane). La connexion au serveur
 * temps réel utilise le type de document "workspace_page" : droits et chemins de api/plus/wiki/.
 */

import { useCallback, useMemo } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { Button } from "@makeplane/propel/elements/button";
import type { TSearchEntityRequestPayload, TWebhookConnectionQueryParams } from "@plane/types";
import { EFileAssetType } from "@plane/types";
import { LogoSpinner } from "@/components/common/logo-spinner";
import { PageHead } from "@/components/core/page-title";
import type { TPageRootConfig, TPageRootHandlers } from "@/components/pages/editor/page-root";
import { PageRoot } from "@/components/pages/editor/page-root";
import { useEditorConfig } from "@/hooks/editor";
import { EPageStoreType, usePage, usePageStore } from "@/hooks/store";
import { useEditorAsset } from "@/hooks/store/use-editor-asset";
import { useWorkspace } from "@/hooks/store/use-workspace";
import { WorkspaceService } from "@/services/workspace.service";
import { plusRestorePageVersion } from "@/plus/editor/version-compare";
import type { TPlusWikiPageInstance } from "./page";
import { plusWikiService } from "./service";

const workspaceService = new WorkspaceService();
const storeType = EPageStoreType.WORKSPACE;

export const PlusWikiPageDetail = observer(function PlusWikiPageDetail() {
  const { workspaceSlug: slugParam, pageId: pageParam } = useParams();
  const workspaceSlug = slugParam?.toString() ?? "";
  const pageId = pageParam?.toString() ?? "";
  const { createPage, fetchPageDetails } = usePageStore(storeType);
  const page = usePage({ pageId, storeType }) as TPlusWikiPageInstance | undefined;
  const { getWorkspaceBySlug } = useWorkspace();
  const { uploadEditorAsset, duplicateEditorAsset } = useEditorAsset();
  const { getEditorFileHandlers } = useEditorConfig();
  const workspaceId = getWorkspaceBySlug(workspaceSlug)?.id ?? "";
  // Une page de projet partagée avec moi garde son projet (images, mentions) ; une page du wiki n'en a pas.
  const projectId = page?.project_ids?.[0];
  const { canCurrentUserAccessPage, id, name, updateDescription } = page ?? {};

  const { error } = useSWR(pageId ? `PLUS_WIKI_PAGE_${pageId}` : null, () =>
    fetchPageDetails(workspaceSlug, "", pageId)
  );

  const fetchEntity = useCallback(
    async (payload: TSearchEntityRequestPayload) =>
      await workspaceService.searchEntity(workspaceSlug, {
        ...payload,
        ...(projectId ? { project_id: projectId } : {}),
      }),
    [projectId, workspaceSlug]
  );

  const handlers: TPageRootHandlers = useMemo(
    () => ({
      create: createPage,
      fetchAllVersions: async (versionPageId) => await plusWikiService.fetchVersions(workspaceSlug, versionPageId),
      fetchDescriptionBinary: async () => await plusWikiService.fetchDescriptionBinary(workspaceSlug, pageId),
      fetchEntity,
      fetchVersionDetails: async (versionPageId, versionId) =>
        await plusWikiService.fetchVersion(workspaceSlug, versionPageId, versionId),
      restoreVersion: async (versionPageId, versionId) =>
        await plusRestorePageVersion(workspaceSlug, versionPageId, versionId),
      getRedirectionLink: (targetId) => (targetId ? `/${workspaceSlug}/wiki/${targetId}` : `/${workspaceSlug}/wiki`),
      updateDescription: updateDescription ?? (async () => {}),
    }),
    [createPage, fetchEntity, pageId, updateDescription, workspaceSlug]
  );

  const config: TPageRootConfig = useMemo(
    () => ({
      fileHandler: getEditorFileHandlers({
        projectId,
        uploadFile: async (blockId, file) => {
          const { asset_id } = await uploadEditorAsset({
            blockId,
            data: { entity_identifier: id ?? "", entity_type: EFileAssetType.PAGE_DESCRIPTION },
            file,
            projectId,
            workspaceSlug,
          });
          return asset_id;
        },
        duplicateFile: async (assetId: string) => {
          const { asset_id } = await duplicateEditorAsset({
            assetId,
            entityId: id,
            entityType: EFileAssetType.PAGE_DESCRIPTION,
            projectId,
            workspaceSlug,
          });
          return asset_id;
        },
        workspaceId,
        workspaceSlug,
      }),
    }),
    [getEditorFileHandlers, projectId, workspaceId, workspaceSlug, uploadEditorAsset, id, duplicateEditorAsset]
  );

  const webhookConnectionParams: TWebhookConnectionQueryParams = useMemo(
    () => ({ documentType: "workspace_page", workspaceSlug }),
    [workspaceSlug]
  );

  if ((!page || !id) && !error)
    return (
      <div className="grid size-full place-items-center">
        <LogoSpinner />
      </div>
    );

  if (error || !page || !canCurrentUserAccessPage)
    return (
      <div className="flex h-full w-full flex-col items-center justify-center gap-3 p-6 text-center">
        <h3 className="text-body-md-semibold">Page introuvable</h3>
        <p className="text-body-xs-regular text-secondary">
          Cette page n&apos;existe pas, ou vous n&apos;avez pas le droit de la voir.
        </p>
        <Button variant="secondary" size="sm" stretch="auto" render={<Link href={`/${workspaceSlug}/wiki`} />}>
          Retour au wiki
        </Button>
      </div>
    );

  return (
    <>
      <PageHead title={name} />
      <div className="relative flex h-full w-full flex-col overflow-hidden">
        <PageRoot
          config={config}
          handlers={handlers}
          storeType={storeType}
          page={page}
          webhookConnectionParams={webhookConnectionParams}
          workspaceSlug={workspaceSlug}
          projectId={projectId}
        />
      </div>
    </>
  );
});
