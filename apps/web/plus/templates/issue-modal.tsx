/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 2.5 : « Modèle » dans la fenêtre de création d'une tâche.
 *
 * Plane prévoit dans son contexte de fenêtre (IssueModalContext) les emplacements de la
 * édition étendue : workItemTemplateId, handleTemplateChange, handleCreateSubWorkItem.
 * usePlusIssueModalTemplates() les remplit (components/issues/issue-modal/provider.tsx) et
 * PlusWorkItemTemplateSelect affiche le choix du modèle (components/issues/issue-modal/form.tsx).
 */

import type { Dispatch, ReactNode, SetStateAction } from "react";
import { createContext, useContext, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { DEFAULT_WORK_ITEM_FORM_VALUES } from "@plane/constants";
import { setToast } from "@plane/blocks/toast";
import type { IIssueLabel, IState, TIssue, TIssuePriorities } from "@plane/types";
import type {
  TCreateSubWorkItemProps,
  THandleTemplateChangeProps,
} from "@/components/issues/issue-modal/context/issue-modal-context";
import { useIssueModal } from "@/hooks/context/use-issue-modal";
import { useLabel } from "@/hooks/store/use-label";
import { useMember } from "@/hooks/store/use-member";
import { useProjectState } from "@/hooks/store/use-project-state";
import type { TPlusTemplate, TPlusWorkItemData } from "./service";
import { plusTemplateService } from "./service";

const PRIORITIES = new Set<TIssuePriorities>(["urgent", "high", "medium", "low", "none"]);

type TPlusIssueTemplateState = {
  template: TPlusTemplate | null;
  selectTemplate: (template: TPlusTemplate | null, projectId: string | null) => void;
};

const PlusIssueTemplateContext = createContext<TPlusIssueTemplateState | null>(null);

export function PlusIssueTemplateProvider(props: { value: TPlusIssueTemplateState; children: ReactNode }) {
  return <PlusIssueTemplateContext.Provider value={props.value}>{props.children}</PlusIssueTemplateContext.Provider>;
}

const matches = (value: string | null | undefined, item: { id: string; name: string }) =>
  !!value && (item.id === value || item.name.toLowerCase() === value.toLowerCase());

/** Valeurs du formulaire de Plane tirées d'un modèle ; les références inconnues du projet sont ignorées. */
export const templateToFormValues = (
  data: TPlusWorkItemData,
  states: IState[],
  labels: IIssueLabel[],
  memberIds: string[]
): Partial<TIssue> => {
  const values: Partial<TIssue> = {
    name: data.name ?? "",
    description_html: data.description_html ?? "<p></p>",
    priority: data.priority && PRIORITIES.has(data.priority) ? data.priority : "none",
    label_ids: labels.filter((label) => (data.labels ?? []).some((ref) => matches(ref, label))).map((l) => l.id),
    assignee_ids: (data.assignees ?? []).filter((id) => memberIds.includes(id)),
  };
  const state = states.find((s) => matches(data.state ?? null, s));
  if (state) values.state_id = state.id;
  if (data.estimate_point) values.estimate_point = data.estimate_point;
  return values;
};

/** État et fonctions que la fenêtre de Plane laisse à remplir (emplacements prévus par Plane). */
export const usePlusIssueModalTemplates = () => {
  const [template, setTemplate] = useState<TPlusTemplate | null>(null);
  const [projectId, setProjectId] = useState<string | null>(null);
  const [isApplyingTemplate, setIsApplyingTemplate] = useState(false);
  const { getProjectStates } = useProjectState();
  const { getProjectLabels } = useLabel();
  const {
    project: { getProjectMemberIds },
  } = useMember();

  // Plane remet le modèle à zéro (null) quand on change de projet dans la fenêtre.
  const setWorkItemTemplateId: Dispatch<SetStateAction<string | null>> = (value) => {
    const next = typeof value === "function" ? value(template?.id ?? null) : value;
    if (!next) setTemplate(null);
  };

  const handleTemplateChange = async ({ reset, editorRef }: THandleTemplateChangeProps) => {
    if (!template || !projectId) return;
    setIsApplyingTemplate(true);
    try {
      const values = templateToFormValues(
        template.template_data as TPlusWorkItemData,
        getProjectStates(projectId) ?? [],
        getProjectLabels(projectId) ?? [],
        getProjectMemberIds(projectId, false) ?? []
      );
      reset({ ...DEFAULT_WORK_ITEM_FORM_VALUES, ...values, project_id: projectId });
      editorRef.current?.setEditorValue(values.description_html ?? "<p></p>");
    } finally {
      setIsApplyingTemplate(false);
    }
  };

  const handleCreateSubWorkItem = async ({ workspaceSlug, projectId: targetId, parentId }: TCreateSubWorkItemProps) => {
    const children = (template?.template_data as TPlusWorkItemData | undefined)?.sub_work_items ?? [];
    if (!template || children.length === 0) return;
    try {
      const created = await plusTemplateService.createSubWorkItems(workspaceSlug, targetId, template.id, parentId);
      setToast({ type: "success", title: `${created.length} sous-tâche(s) créée(s) depuis le modèle` });
    } catch (error) {
      setToast({ type: "error", title: "Sous-tâches non créées", message: (error as Error).message });
    }
  };

  return {
    context: {
      workItemTemplateId: template?.id ?? null,
      setWorkItemTemplateId,
      isApplyingTemplate,
      setIsApplyingTemplate,
      handleTemplateChange,
      handleCreateSubWorkItem,
    },
    state: {
      template,
      selectTemplate: (next: TPlusTemplate | null, nextProjectId: string | null) => {
        setProjectId(nextProjectId);
        setTemplate(next);
      },
    },
  };
};

type SelectProps = {
  projectId: string | null | undefined;
  disabled?: boolean;
};

/** Choix du modèle, à côté du choix du projet, quand on crée une tâche. */
export const PlusWorkItemTemplateSelect = observer(function PlusWorkItemTemplateSelect(props: SelectProps) {
  const { projectId, disabled } = props;
  const { workspaceSlug } = useParams();
  const plus = useContext(PlusIssueTemplateContext);
  const { isApplyingTemplate } = useIssueModal();
  const slug = workspaceSlug?.toString() ?? "";
  const { data: templates } = useSWR(slug && projectId ? `PLUS_WORK_ITEM_TEMPLATES_${projectId}` : null, () =>
    plusTemplateService.listProjectTemplates(slug, projectId as string, "work_item", true)
  );
  const published = (templates ?? []).filter((t) => t.is_published);
  if (!plus || !projectId || published.length === 0) return null;

  return (
    <label className="flex items-center gap-1.5 text-body-xs-medium text-secondary">
      <span>Modèle</span>
      <select
        aria-label="Créer depuis un modèle"
        className="max-w-48 rounded-md border border-subtle bg-layer-1 px-2 py-1 text-body-xs-regular text-primary disabled:opacity-60"
        value={plus.template?.id ?? ""}
        disabled={disabled || isApplyingTemplate}
        onChange={(e) => {
          const next = published.find((t) => t.id === e.target.value) ?? null;
          plus.selectTemplate(next, projectId);
        }}
      >
        <option value="">Aucun</option>
        {published.map((t) => (
          <option key={t.id} value={t.id}>
            {t.name}
            {t.project ? "" : " (espace)"}
          </option>
        ))}
      </select>
    </label>
  );
});
