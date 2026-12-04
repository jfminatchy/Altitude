/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 2.5 et 1.18 : « Enregistrer comme modèle » et « Répéter cette tâche » dans le menu « … »
 * du détail d'une tâche. Branché dans components/issues/issue-layouts/quick-action-dropdowns/issue-detail.tsx.
 */

import type { JSX } from "react";
import { useState } from "react";
import { RecurringWorkItemsOutline, TemplatesOutline } from "@makeplane/propel/icons";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import type { TContextMenuItem } from "@plane/blocks/context-menu";
import { setToast } from "@plane/blocks/toast";
import type { TIssue } from "@plane/types";
import { useUserPermissions } from "@/hooks/store/user";
import { PlusRecurrenceDialog } from "./recurrence-dialog";
import type { TPlusWorkItemData } from "./service";
import { plusTemplateService } from "./service";

type Props = {
  issue: TIssue;
  workspaceSlug: string;
  isEditingAllowed: boolean;
};

type Result = { items: TContextMenuItem[]; modals: JSX.Element | null };

export const usePlusWorkItemMenuItems = (props: Props): Result => {
  const { issue, workspaceSlug, isEditingAllowed } = props;
  const [isRepeatOpen, setIsRepeatOpen] = useState(false);
  const { allowPermissions } = useUserPermissions();
  const projectId = issue.project_id ?? "";
  const isProjectAdmin = allowPermissions(
    [EUserPermissions.ADMIN],
    EUserPermissionsLevel.PROJECT,
    workspaceSlug,
    projectId
  );
  const live = !issue.archived_at && !issue.is_draft && !!projectId;

  const saveAsTemplate = async () => {
    try {
      const template = await plusTemplateService.saveWorkItemAsTemplate(workspaceSlug, projectId, issue.id);
      setToast({
        type: "success",
        title: `Modèle « ${template.name} » créé`,
        message: "Proposé dans la fenêtre « Nouvelle tâche » de ce projet.",
        actionItems: (
          <a
            className="text-body-xs-medium text-accent-primary"
            href={`/${workspaceSlug}/settings/projects/${projectId}/templates/`}
          >
            Voir les modèles
          </a>
        ),
      });
    } catch (error) {
      setToast({ type: "error", title: "Modèle non créé", message: (error as Error).message });
    }
  };

  const initialData: TPlusWorkItemData = {
    name: issue.name,
    description_html: issue.description_html ?? undefined,
    priority: issue.priority ?? "none",
    state: issue.state_id,
    labels: issue.label_ids ?? [],
    assignees: issue.assignee_ids ?? [],
  };

  const items: TContextMenuItem[] = [
    {
      key: "plus-save-as-template",
      title: "Enregistrer comme modèle",
      icon: TemplatesOutline,
      action: () => void saveAsTemplate(),
      shouldRender: live && isProjectAdmin,
    },
    {
      key: "plus-repeat",
      title: "Répéter cette tâche",
      icon: RecurringWorkItemsOutline,
      action: () => setIsRepeatOpen(true),
      shouldRender: live && isEditingAllowed,
    },
  ].filter((item) => item.shouldRender);

  const modals = live ? (
    <PlusRecurrenceDialog
      isOpen={isRepeatOpen}
      onClose={() => setIsRepeatOpen(false)}
      onSaved={() => undefined}
      workspaceSlug={workspaceSlug}
      projectId={projectId}
      initialData={isRepeatOpen ? initialData : null}
    />
  ) : null;

  return { items, modals };
};
