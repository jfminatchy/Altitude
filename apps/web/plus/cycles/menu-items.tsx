/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 1.2 : « Démarrer maintenant » et « Arrêter maintenant » dans le menu d'un cycle.
 * Branché dans useCycleMenuItems (components/common/quick-actions-helper.tsx).
 */

import type { JSX } from "react";
import { useState } from "react";
import { sortBy } from "lodash-es";
import { PauseOutline, PlayOutline } from "@makeplane/propel/icons";
import type { TContextMenuItem } from "@plane/blocks/context-menu";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import type { ICycle } from "@plane/types";
import { useCycle } from "@/hooks/store/use-cycle";
import { plusCycleService } from "./service";

type Props = {
  cycleDetails: ICycle | undefined;
  isEditingAllowed: boolean;
  workspaceSlug: string;
  projectId: string;
  cycleId: string;
};

type Result = { items: TContextMenuItem[]; modals: JSX.Element | null };

const NO_TRANSFER = "";

export const usePlusCycleMenuItems = (props: Props): Result => {
  const { cycleDetails, isEditingAllowed, workspaceSlug, projectId, cycleId } = props;
  const [dialog, setDialog] = useState<"start" | "stop" | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [transferTo, setTransferTo] = useState<string>(NO_TRANSFER);
  const { fetchAllCycles, fetchActiveCycle, fetchCycleDetails, getProjectCycleDetails } = useCycle();

  const status = cycleDetails?.status?.toLowerCase();
  const canAct = isEditingAllowed && !!cycleDetails && !cycleDetails.archived_at;
  // Destinations possibles : les autres cycles non terminés du projet, le plus proche en premier.
  const destinations = sortBy(
    (getProjectCycleDetails(projectId) ?? []).filter(
      (c) => c.id !== cycleId && !c.archived_at && ["current", "upcoming"].includes(c.status?.toLowerCase() ?? "")
    ),
    (c) => c.start_date ?? ""
  );
  const pendingIssues =
    (cycleDetails?.backlog_issues ?? 0) + (cycleDetails?.unstarted_issues ?? 0) + (cycleDetails?.started_issues ?? 0);

  const refresh = async () => {
    await Promise.all([
      fetchCycleDetails(workspaceSlug, projectId, cycleId),
      fetchAllCycles(workspaceSlug, projectId),
      fetchActiveCycle(workspaceSlug, projectId),
    ]);
  };

  const run = async (action: () => Promise<unknown>, success: string) => {
    setIsSubmitting(true);
    try {
      await action();
      await refresh();
      setToast({ type: "success", title: success });
      setDialog(null);
    } catch (error) {
      setToast({ type: "error", title: "Action impossible", message: (error as Error).message });
    } finally {
      setIsSubmitting(false);
    }
  };

  const items: TContextMenuItem[] = [
    {
      key: "plus-start",
      title: "Démarrer maintenant",
      icon: PlayOutline,
      action: () => setDialog("start"),
      shouldRender: canAct && status === "upcoming",
    },
    {
      key: "plus-stop",
      title: "Arrêter maintenant",
      icon: PauseOutline,
      action: () => {
        setTransferTo(destinations[0]?.id ?? NO_TRANSFER);
        setDialog("stop");
      },
      shouldRender: canAct && status === "current",
    },
  ].filter((item) => item.shouldRender);

  const modals = cycleDetails ? (
    <>
      <ConfirmDialog
        isOpen={dialog === "start"}
        handleClose={() => setDialog(null)}
        handleSubmit={() => run(() => plusCycleService.startCycle(workspaceSlug, projectId, cycleId), "Cycle démarré")}
        isSubmitting={isSubmitting}
        variant="primary"
        title="Démarrer le cycle maintenant ?"
        content={`« ${cycleDetails.name} » commence aujourd'hui ; sa date de fin ne change pas.`}
        primaryButtonText={{ default: "Démarrer", loading: "Démarrage…" }}
        secondaryButtonText="Annuler"
      />
      <ConfirmDialog
        isOpen={dialog === "stop"}
        handleClose={() => setDialog(null)}
        handleSubmit={() =>
          run(() => plusCycleService.stopCycle(workspaceSlug, projectId, cycleId, transferTo || null), "Cycle arrêté")
        }
        isSubmitting={isSubmitting}
        variant="warning"
        title="Arrêter le cycle maintenant ?"
        content={
          <span className="flex flex-col gap-3">
            <span>
              « {cycleDetails.name} » se termine aujourd&apos;hui. {pendingIssues} tâche(s) non terminée(s).
            </span>
            <label className="flex flex-col gap-1">
              <span className="text-body-xs-medium text-secondary">Reporter les tâches non terminées vers</span>
              <select
                className="rounded-md border border-subtle bg-layer-1 px-2 py-1.5 text-body-sm-regular text-primary"
                value={transferTo}
                onChange={(e) => setTransferTo(e.target.value)}
              >
                {destinations.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
                <option value={NO_TRANSFER}>Ne pas reporter (elles restent dans ce cycle)</option>
              </select>
            </label>
          </span>
        }
        primaryButtonText={{ default: "Arrêter le cycle", loading: "Arrêt…" }}
        secondaryButtonText="Annuler"
      />
    </>
  ) : null;

  return { items, modals };
};
