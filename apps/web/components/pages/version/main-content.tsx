/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { ShowOutline } from "@makeplane/propel/icons";
// plane imports
import { Badge } from "@makeplane/propel/components/badge";
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { EmptyStateCompact } from "@plane/blocks/empty-state";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { TPageVersion } from "@plane/types";
import { renderFormattedDate, renderFormattedTime } from "@plane/utils";
// helpers
import type { EPageStoreType } from "@/hooks/store";
// plane-plus : comparaison avec la version actuelle, restauration par le serveur temps réel (lot 7)
import { PlusVersionDiff, plusRestorePageVersion } from "@/plus/editor/version-compare";
// local imports
import type { TVersionEditorProps } from "./editor";

type Props = {
  activeVersion: string | null;
  editorComponent: React.FC<TVersionEditorProps>;
  fetchVersionDetails: (pageId: string, versionId: string) => Promise<TPageVersion | undefined>;
  handleClose: () => void;
  handleRestore: (descriptionHTML: string) => Promise<void>;
  pageId: string;
  restoreEnabled: boolean;
  storeType: EPageStoreType;
};

export const PageVersionsMainContent = observer(function PageVersionsMainContent(props: Props) {
  const {
    activeVersion,
    editorComponent,
    fetchVersionDetails,
    handleClose,
    handleRestore: _handleRestore,
    pageId,
    restoreEnabled,
    storeType,
  } = props;
  // states
  const [isRestoring, setIsRestoring] = useState(false);
  // plane-plus : afficher les différences avec le contenu actuel
  const [isComparing, setIsComparing] = useState(false);
  const { workspaceSlug } = useParams();
  // translation
  const { t } = useTranslation();
  const [isRetrying, setIsRetrying] = useState(false);

  const {
    data: versionDetails,
    error: versionDetailsError,
    mutate: mutateVersionDetails,
  } = useSWR(
    pageId && activeVersion ? `PAGE_VERSION_${activeVersion}` : null,
    pageId && activeVersion ? () => fetchVersionDetails(pageId, activeVersion) : null
  );

  const handleRestoreVersion = async () => {
    if (!restoreEnabled) return;
    setIsRestoring(true);
    // plane-plus : restauration par le serveur (le contenu d'avant reste dans l'historique)
    await plusRestorePageVersion(workspaceSlug?.toString() ?? "", pageId, activeVersion ?? "")
      .then(() => {
        setToast({
          type: "success",
          title: t("page_navigation_pane.tabs.version_history.restore_success"),
        });
        handleClose();
      })
      .catch(() =>
        setToast({
          type: "error",
          title: t("page_navigation_pane.tabs.version_history.restore_failed"),
        })
      )
      .finally(() => setIsRestoring(false));
  };

  const handleRetry = async () => {
    setIsRetrying(true);
    await mutateVersionDetails();
    setIsRetrying(false);
  };

  const VersionEditor = editorComponent;

  return (
    <div className="flex flex-grow flex-col overflow-hidden">
      {versionDetailsError ? (
        <EmptyStateCompact
          assetKey="unknown"
          rootClassName="grow"
          title={t("common.something_went_wrong")}
          description={t("page_navigation_pane.tabs.version_history.load_error_description")}
          actions={[
            {
              label: t("page_navigation_pane.tabs.version_history.try_again"),
              variant: "secondary",
              onClick: () => void handleRetry(),
              loading: isRetrying,
            },
          ]}
        />
      ) : (
        <>
          <div className="flex min-h-14 items-center justify-between gap-2 border-y border-subtle px-5 py-3">
            <div className="flex items-center gap-4">
              <h6 className="text-body-sm-medium text-primary">
                {versionDetails
                  ? `${renderFormattedDate(versionDetails.last_saved_at)} ${renderFormattedTime(versionDetails.last_saved_at)}`
                  : t("page_navigation_pane.tabs.version_history.loading_details")}
              </h6>
              <Badge
                variant="brand"
                size="sm"
                startIcon={<Icon icon={ShowOutline} />}
                label={t("page_navigation_pane.tabs.version_history.view_only")}
              />
            </div>
            {/* plane-plus : comparaison avec la version actuelle */}
            <Button
              variant={isComparing ? "primary" : "secondary"}
              size="sm"
              stretch="auto"
              label={t("page_navigation_pane.tabs.info.version_history.highlight_changes")}
              onClick={() => setIsComparing(!isComparing)}
            />
            {restoreEnabled && (
              <Button
                variant="primary"
                size="sm"
                stretch="auto"
                label={
                  isRestoring ? t("page_navigation_pane.tabs.version_history.restoring") : t("common.actions.restore")
                }
                onClick={() => void handleRestoreVersion()}
                loading={isRestoring}
              />
            )}
          </div>
          <div className="vertical-scrollbar scrollbar-sm h-full overflow-y-scroll pt-8">
            {isComparing && activeVersion ? (
              <PlusVersionDiff pageId={pageId} versionId={activeVersion} />
            ) : (
              <VersionEditor activeVersion={activeVersion} storeType={storeType} versionDetails={versionDetails} />
            )}
          </div>
        </>
      )}
    </div>
  );
});
