/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 1.13 et 1.16 : « Vue d'ensemble » et « Mises à jour » dans le menu « … » d'un module,
 * « Mises à jour » dans celui d'un cycle. Branché dans components/common/quick-actions-helper.tsx.
 */

import type { JSX } from "react";
import { useState } from "react";
import { ActivityOutline, OverviewOutline } from "@makeplane/propel/icons";
import { Dialog, DialogContent, DialogTitle } from "@makeplane/propel/components/dialog";
import type { TContextMenuItem } from "@plane/blocks/context-menu";
import { useAppRouter } from "@/hooks/use-app-router";
import type { TPlusUpdateScope } from "./service";
import { PlusUpdatesFeed } from "./updates";

type Result = { items: TContextMenuItem[]; modals: JSX.Element | null };

function UpdatesDialog(props: {
  title: string;
  workspaceSlug: string;
  projectId: string;
  scope: TPlusUpdateScope;
  canPost: boolean;
  onClose: () => void;
}) {
  return (
    <Dialog open onOpenChange={(open) => !open && props.onClose()}>
      <DialogContent size="md">
        <div className="flex max-h-[80vh] flex-col gap-4 overflow-y-auto p-5">
          <DialogTitle>{props.title}</DialogTitle>
          <PlusUpdatesFeed
            workspaceSlug={props.workspaceSlug}
            projectId={props.projectId}
            scope={props.scope}
            canPost={props.canPost}
          />
        </div>
      </DialogContent>
    </Dialog>
  );
}

export const usePlusModuleMenuItems = (props: {
  workspaceSlug: string;
  projectId: string;
  moduleId: string;
  moduleName: string | undefined;
  isEditingAllowed: boolean;
}): Result => {
  const { workspaceSlug, projectId, moduleId, moduleName, isEditingAllowed } = props;
  const router = useAppRouter();
  const [isOpen, setIsOpen] = useState(false);
  const items: TContextMenuItem[] = [
    {
      key: "plus-module-overview",
      title: "Vue d'ensemble",
      icon: OverviewOutline,
      action: () => router.push(`/${workspaceSlug}/projects/${projectId}/modules/${moduleId}/overview`),
    },
    {
      key: "plus-module-updates",
      title: "Mises à jour",
      icon: ActivityOutline,
      action: () => setIsOpen(true),
    },
  ];
  const modals = isOpen ? (
    <UpdatesDialog
      title={`Mises à jour — ${moduleName ?? "module"}`}
      workspaceSlug={workspaceSlug}
      projectId={projectId}
      scope={{ moduleId }}
      canPost={isEditingAllowed}
      onClose={() => setIsOpen(false)}
    />
  ) : null;
  return { items, modals };
};

export const usePlusCycleUpdatesMenuItems = (props: {
  workspaceSlug: string;
  projectId: string;
  cycleId: string;
  cycleName: string | undefined;
  isEditingAllowed: boolean;
}): Result => {
  const { workspaceSlug, projectId, cycleId, cycleName, isEditingAllowed } = props;
  const [isOpen, setIsOpen] = useState(false);
  const items: TContextMenuItem[] = [
    {
      key: "plus-cycle-updates",
      title: "Mises à jour",
      icon: ActivityOutline,
      action: () => setIsOpen(true),
    },
  ];
  const modals = isOpen ? (
    <UpdatesDialog
      title={`Mises à jour — ${cycleName ?? "cycle"}`}
      workspaceSlug={workspaceSlug}
      projectId={projectId}
      scope={{ cycleId }}
      canPost={isEditingAllowed}
      onClose={() => setIsOpen(false)}
    />
  ) : null;
  return { items, modals };
};
