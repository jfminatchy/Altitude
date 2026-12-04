/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 2 : liste des modèles d'un type (réglages du projet ou de l'espace).
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { useAppRouter } from "@/hooks/use-app-router";
import type { TPlusTemplate, TPlusTemplateType } from "./service";
import { plusTemplateService } from "./service";
import { PlusTemplateDialog } from "./template-dialog";
import { TYPE_LABELS } from "./utils";

type Props = {
  workspaceSlug: string;
  /** null : modèles de l'espace de travail. */
  projectId: string | null;
  type: TPlusTemplateType;
  title: string;
  description: string;
  canManage: boolean;
  /** Ouvre la création d'un projet depuis ce modèle (modèles de projet). */
  onUseProjectTemplate?: (template: TPlusTemplate) => void;
};

export const swrKey = (workspaceSlug: string, projectId: string | null, type: TPlusTemplateType) =>
  `PLUS_TEMPLATES_${workspaceSlug}_${projectId ?? "workspace"}_${type}`;

export const PlusTemplatesList = observer(function PlusTemplatesList(props: Props) {
  const { workspaceSlug, projectId, type, title, description, canManage, onUseProjectTemplate } = props;
  const router = useAppRouter();
  const { data, mutate } = useSWR(swrKey(workspaceSlug, projectId, type), () =>
    projectId
      ? plusTemplateService.listProjectTemplates(workspaceSlug, projectId, type, false)
      : plusTemplateService.listWorkspaceTemplates(workspaceSlug, type)
  );
  const [editing, setEditing] = useState<TPlusTemplate | null | undefined>(undefined);
  const [deleting, setDeleting] = useState<TPlusTemplate | null>(null);
  const [isBusy, setIsBusy] = useState(false);

  const use = async (template: TPlusTemplate) => {
    if (type === "project") return onUseProjectTemplate?.(template);
    if (!projectId) return;
    setIsBusy(true);
    try {
      if (type === "work_item") {
        const item = await plusTemplateService.useWorkItemTemplate(workspaceSlug, projectId, template.id);
        setToast({
          type: "success",
          title: `Tâche ${item.identifier} créée`,
          message: item.name,
          actionItems: (
            <a
              className="text-body-xs-medium text-accent-primary"
              href={`/${workspaceSlug}/browse/${item.identifier}/`}
            >
              Ouvrir la tâche
            </a>
          ),
        });
      } else {
        const page = await plusTemplateService.usePageTemplate(workspaceSlug, projectId, template.id);
        router.push(`/${workspaceSlug}/projects/${projectId}/pages/${page.id}`);
      }
    } catch (error) {
      setToast({ type: "error", title: "Création impossible", message: (error as Error).message });
    } finally {
      setIsBusy(false);
    }
  };

  const remove = async () => {
    if (!deleting) return;
    setIsBusy(true);
    try {
      await plusTemplateService.deleteTemplate(workspaceSlug, deleting.project, deleting.id);
      await mutate();
      setToast({ type: "success", title: "Modèle supprimé" });
      setDeleting(null);
    } catch (error) {
      setToast({ type: "error", title: "Suppression impossible", message: (error as Error).message });
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <section className="flex flex-col gap-3">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h4 className="text-body-md-medium text-primary">{title}</h4>
          <p className="text-body-xs-regular text-tertiary">{description}</p>
        </div>
        {canManage && (
          <Button
            stretch="auto"
            variant="secondary"
            size="md"
            label="Nouveau modèle"
            onClick={() => setEditing(null)}
          />
        )}
      </div>
      {!data ? (
        <Loader className="flex flex-col gap-2">
          <Loader.Item height="48px" />
        </Loader>
      ) : data.length === 0 ? (
        <p className="rounded-md border border-dashed border-subtle px-4 py-3 text-body-sm-regular text-tertiary">
          Aucun modèle pour l&apos;instant.
        </p>
      ) : (
        <ul className="flex flex-col divide-y divide-subtle rounded-md border border-subtle">
          {data.map((template) => (
            <li key={template.id} className="flex items-center justify-between gap-4 px-4 py-3">
              <div className="min-w-0">
                <p className="truncate text-body-sm-medium text-primary">
                  {template.name}
                  {!template.is_published && (
                    <span className="ml-2 text-body-xs-regular text-tertiary">(non proposé à la création)</span>
                  )}
                </p>
                <p className="truncate text-body-xs-regular text-tertiary">
                  {template.short_description || `Modèle de ${TYPE_LABELS[type].toLowerCase()}`}
                </p>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                {(projectId || type === "project") && (
                  <Button
                    stretch="auto"
                    variant="secondary"
                    size="sm"
                    label="Utiliser"
                    disabled={isBusy}
                    onClick={() => void use(template)}
                  />
                )}
                {canManage && (
                  <>
                    <Button
                      stretch="auto"
                      variant="ghost"
                      size="sm"
                      label="Modifier"
                      onClick={() => setEditing(template)}
                    />
                    <Button
                      stretch="auto"
                      variant="ghost"
                      size="sm"
                      label="Supprimer"
                      onClick={() => setDeleting(template)}
                    />
                  </>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
      <PlusTemplateDialog
        isOpen={editing !== undefined}
        onClose={() => setEditing(undefined)}
        onSaved={() => void mutate()}
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        type={type}
        template={editing}
      />
      <ConfirmDialog
        isOpen={!!deleting}
        handleClose={() => setDeleting(null)}
        handleSubmit={() => void remove()}
        isSubmitting={isBusy}
        variant="danger"
        title="Supprimer ce modèle ?"
        content={`« ${deleting?.name ?? ""} » ne sera plus proposé. Ce qui a déjà été créé avec reste en place.`}
        primaryButtonText={{ default: "Supprimer", loading: "Suppression…" }}
        secondaryButtonText="Annuler"
      />
    </section>
  );
});
