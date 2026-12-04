/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 2.6 : « Créer depuis un modèle » dans la fenêtre de création d'un projet.
 * Branché dans components/projects/create/root.tsx.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import type { TProject } from "@plane/types";
import { useProject } from "@/hooks/store/use-project";
import type { TPlusProjectData } from "./service";
import { plusTemplateService } from "./service";

/** Modèle choisi et création du projet : par le modèle s'il y en a un, sinon par Plane. */
export const usePlusProjectTemplate = (initialTemplateId?: string) => {
  const [templateId, setTemplateId] = useState<string | null>(initialTemplateId ?? null);
  const { createProject, fetchProjectDetails, processProjectAfterCreation } = useProject();

  const create = async (workspaceSlug: string, formData: Partial<TProject>): Promise<TProject> => {
    if (!templateId) return createProject(workspaceSlug, formData);
    const created = await plusTemplateService.createProjectFromTemplate(workspaceSlug, templateId, {
      name: formData.name,
      identifier: formData.identifier,
      description: formData.description,
      network: formData.network,
      logo_props: formData.logo_props,
      cover_image_url: formData.cover_image_url ?? null,
      project_lead: typeof formData.project_lead === "string" ? formData.project_lead : null,
    });
    const project = await fetchProjectDetails(workspaceSlug, created.id);
    processProjectAfterCreation(workspaceSlug, project);
    return project;
  };

  return { templateId, setTemplateId, createProject: create };
};

type Props = {
  workspaceSlug: string;
  value: string | null;
  onChange: (templateId: string | null) => void;
};

const count = (n: number | undefined, one: string, many: string) => (n ? `${n} ${n > 1 ? many : one}` : null);

const summary = (data: TPlusProjectData) => {
  const parts = [
    count(data.states?.length, "état", "états"),
    count(data.labels?.length, "libellé", "libellés"),
    count(data.modules?.length, "module", "modules"),
    count(data.work_items?.length, "tâche de départ", "tâches de départ"),
    count(data.pages?.length, "page", "pages"),
  ].filter(Boolean);
  return parts.length ? parts.join(", ") : "réglages des fonctions uniquement";
};

export const PlusProjectTemplateSelect = observer(function PlusProjectTemplateSelect(props: Props) {
  const { workspaceSlug, value, onChange } = props;
  const { data: templates } = useSWR(workspaceSlug ? `PLUS_PROJECT_TEMPLATES_${workspaceSlug}` : null, () =>
    plusTemplateService.listWorkspaceTemplates(workspaceSlug, "project")
  );
  const published = (templates ?? []).filter((t) => t.is_published);
  if (published.length === 0) return null;
  const selected = published.find((t) => t.id === value);

  return (
    <div className="flex flex-col gap-1.5 rounded-md border border-subtle bg-layer-1 p-3">
      <label className="flex flex-col gap-1">
        <span className="text-body-xs-medium text-secondary">Créer depuis un modèle</span>
        <select
          aria-label="Modèle de projet"
          className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm-regular text-primary"
          value={value ?? ""}
          onChange={(e) => onChange(e.target.value || null)}
        >
          <option value="">Projet vierge (réglages par défaut)</option>
          {published.map((t) => (
            <option key={t.id} value={t.id}>
              {t.name}
            </option>
          ))}
        </select>
      </label>
      {selected && (
        <p className="text-body-xs-regular text-tertiary">
          {selected.short_description ? `${selected.short_description} — ` : ""}
          {summary(selected.template_data as TPlusProjectData)}.
        </p>
      )}
    </div>
  );
});
