/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.9 : partager une page (du wiki ou d'un projet) avec des personnes précises.
 *
 * Le partage s'ajoute aux droits habituels : il ouvre une page privée à une personne, ou
 * donne la modification à un invité. La page partagée s'ouvre depuis « Partagées avec moi » du wiki.
 */

import { observer } from "mobx-react";
import useSWR from "swr";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import { getPageName } from "@plane/utils";
import { useMember } from "@/hooks/store/use-member";
import { ACCESS_OPTIONS, PlusMemberPicker } from "./member-picker";
import type { TPlusAccessLevel } from "./service";
import { plusWikiService } from "./service";

type Props = {
  workspaceSlug: string;
  page: { id?: string; name?: string; owned_by?: string; project_ids?: string[] };
  onClose: () => void;
};

export const PlusPageShareDialog = observer(function PlusPageShareDialog(props: Props) {
  const { workspaceSlug, page, onClose } = props;
  const pageId = page.id ?? "";
  const projectId = page.project_ids?.[0];
  const {
    project: { getProjectMemberIds },
  } = useMember();
  const { data: shares, mutate } = useSWR(pageId ? `PLUS_PAGE_SHARES_${pageId}` : null, () =>
    plusWikiService.shares(workspaceSlug, pageId)
  );

  const fail = (error: unknown) =>
    setToast({ type: "error", title: "Partage impossible", message: (error as Error).message });

  const run = async (action: () => Promise<unknown>) => {
    try {
      await action();
      await mutate();
    } catch (error) {
      fail(error);
    }
  };

  return (
    <ConfirmDialog
      isOpen
      handleClose={onClose}
      handleSubmit={onClose}
      isSubmitting={false}
      variant="primary"
      hideIcon
      title={`Partager « ${getPageName(page.name)} »`}
      content={
        <span className="flex flex-col gap-3">
          <span className="text-body-xs-regular text-tertiary">
            {projectId
              ? "Page de projet : seuls les membres du projet peuvent la recevoir. Ils l'ouvrent depuis « Partagées avec moi » du wiki."
              : "Les personnes choisies voient la page même si elle est privée, et la retrouvent dans « Partagées avec moi »."}
          </span>
          <PlusMemberPicker
            excludedUserIds={[page.owned_by ?? "", ...(shares ?? []).map((s) => s.member)]}
            allowedUserIds={projectId ? (getProjectMemberIds(projectId, true) ?? undefined) : undefined}
            onAdd={(userId, level) => run(() => plusWikiService.share(workspaceSlug, pageId, userId, level))}
            addLabel="Partager"
          />
          <ul className="flex flex-col gap-1">
            {(shares ?? []).length === 0 && (
              <li className="text-body-xs-regular text-placeholder">Cette page n&apos;est partagée avec personne.</li>
            )}
            {(shares ?? []).map((share) => (
              <li key={share.id} className="flex items-center gap-2">
                <span className="min-w-0 flex-1 truncate text-body-xs-medium text-primary">
                  {share.member_display_name || share.member_email}
                </span>
                <select
                  className="rounded-md border border-subtle bg-layer-1 px-1 py-1 text-body-xs-regular"
                  value={share.access === 2 ? 2 : 0}
                  aria-label={`Niveau d'accès de ${share.member_display_name}`}
                  onChange={(e) =>
                    run(() =>
                      plusWikiService.updateShare(
                        workspaceSlug,
                        pageId,
                        share.id,
                        Number(e.target.value) as TPlusAccessLevel
                      )
                    )
                  }
                >
                  {ACCESS_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  className="text-body-xs-medium text-danger-primary hover:underline"
                  onClick={() => run(() => plusWikiService.unshare(workspaceSlug, pageId, share.id))}
                >
                  Retirer
                </button>
              </li>
            ))}
          </ul>
        </span>
      }
      primaryButtonText={{ default: "Terminé" }}
      secondaryButtonText="Fermer"
    />
  );
});
