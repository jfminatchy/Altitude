/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 1.18 : Réglages du projet > Tâches récurrentes (route déclarée dans app/routes/extended.ts).
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "react-router";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { RecurringWorkItemsOutline } from "@makeplane/propel/icons";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
import { PlusRecurrenceDialog } from "../recurrence-dialog";
import type { TPlusRecurrence } from "../service";
import { plusTemplateService } from "../service";
import { PlusSettingsHeader } from "../settings-header";
import { formatDay } from "../utils";

export const recurrencesKey = (projectId: string) => `PLUS_RECURRENCES_${projectId}`;

function PlusProjectRecurringPage() {
  const { workspaceSlug = "", projectId = "" } = useParams();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const { currentProjectDetails } = useProject();
  const canManage = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.PROJECT,
    workspaceSlug,
    projectId
  );
  const { data, mutate } = useSWR(canManage ? recurrencesKey(projectId) : null, () =>
    plusTemplateService.listRecurrences(workspaceSlug, projectId)
  );
  const [editing, setEditing] = useState<TPlusRecurrence | null | undefined>(undefined);
  const [deleting, setDeleting] = useState<TPlusRecurrence | null>(null);
  const [isBusy, setIsBusy] = useState(false);

  if (workspaceUserInfo && !canManage) {
    return <NotAuthorizedView section="settings" isProjectView className="h-auto" />;
  }

  const togglePause = async (recurrence: TPlusRecurrence) => {
    try {
      await plusTemplateService.updateRecurrence(workspaceSlug, projectId, recurrence.id, {
        is_active: !recurrence.is_active,
      });
      await mutate();
      setToast({ type: "success", title: recurrence.is_active ? "Récurrence en pause" : "Récurrence reprise" });
    } catch (error) {
      setToast({ type: "error", title: "Action impossible", message: (error as Error).message });
    }
  };

  const remove = async () => {
    if (!deleting) return;
    setIsBusy(true);
    try {
      await plusTemplateService.deleteRecurrence(workspaceSlug, projectId, deleting.id);
      await mutate();
      setToast({ type: "success", title: "Récurrence supprimée" });
      setDeleting(null);
    } catch (error) {
      setToast({ type: "error", title: "Suppression impossible", message: (error as Error).message });
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <SettingsContentWrapper header={<PlusSettingsHeader label="Tâches récurrentes" icon={RecurringWorkItemsOutline} />}>
      <PageHead
        title={currentProjectDetails?.name ? `${currentProjectDetails.name} - Tâches récurrentes` : undefined}
      />
      <section className="w-full">
        <SettingsHeading
          title="Tâches récurrentes"
          description="Une tâche créée automatiquement selon un calendrier : chaque jour, certains jours de la semaine ou chaque mois. Chaque occurrence n'est créée qu'une fois, le jour venu, dans le fuseau horaire du projet."
          control={
            <Button
              stretch="auto"
              variant="primary"
              size="md"
              label="Nouvelle tâche récurrente"
              onClick={() => setEditing(null)}
            />
          }
        />
        <div className="mt-6">
          {!data ? (
            <Loader className="flex flex-col gap-2">
              <Loader.Item height="72px" />
              <Loader.Item height="72px" />
            </Loader>
          ) : data.length === 0 ? (
            <p className="rounded-md border border-dashed border-subtle px-4 py-6 text-center text-body-sm-regular text-tertiary">
              Aucune tâche récurrente. Créez-en une ici, ou depuis le menu « … » d&apos;une tâche (« Répéter cette tâche
              »).
            </p>
          ) : (
            <ul className="flex flex-col divide-y divide-subtle rounded-md border border-subtle">
              {data.map((recurrence) => (
                <li key={recurrence.id} className="flex flex-col gap-2 px-4 py-3">
                  <div className="flex items-start justify-between gap-4">
                    <div className="min-w-0">
                      <p className="truncate text-body-sm-medium text-primary">
                        {recurrence.template_data.name}
                        {!recurrence.is_active && (
                          <span className="ml-2 text-body-xs-regular text-tertiary">(en pause)</span>
                        )}
                      </p>
                      <p className="text-body-xs-regular text-secondary">{recurrence.summary}</p>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <Button
                        stretch="auto"
                        variant="ghost"
                        size="sm"
                        label={recurrence.is_active ? "Mettre en pause" : "Reprendre"}
                        onClick={() => void togglePause(recurrence)}
                      />
                      <Button
                        stretch="auto"
                        variant="ghost"
                        size="sm"
                        label="Modifier"
                        onClick={() => setEditing(recurrence)}
                      />
                      <Button
                        stretch="auto"
                        variant="ghost"
                        size="sm"
                        label="Supprimer"
                        onClick={() => setDeleting(recurrence)}
                      />
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-x-6 gap-y-1 text-body-xs-regular text-tertiary">
                    <span>
                      Prochaine :{" "}
                      <span className="text-primary">
                        {recurrence.is_active && recurrence.next_date ? formatDay(recurrence.next_date) : "aucune"}
                      </span>
                    </span>
                    <span>Créées : {recurrence.occurrences_count}</span>
                    {recurrence.last_occurrences
                      .filter((o) => o.issue_identifier)
                      .slice(0, 3)
                      .map((o) => (
                        <a
                          key={o.date}
                          className="text-accent-primary hover:underline"
                          href={`/${workspaceSlug}/browse/${o.issue_identifier}/`}
                        >
                          {o.issue_identifier} ({formatDay(o.date)})
                        </a>
                      ))}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
      <PlusRecurrenceDialog
        isOpen={editing !== undefined}
        onClose={() => setEditing(undefined)}
        onSaved={() => void mutate()}
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        recurrence={editing}
      />
      <ConfirmDialog
        isOpen={!!deleting}
        handleClose={() => setDeleting(null)}
        handleSubmit={() => void remove()}
        isSubmitting={isBusy}
        variant="danger"
        title="Supprimer cette tâche récurrente ?"
        content="Plus aucune tâche ne sera créée. Les tâches déjà créées restent en place."
        primaryButtonText={{ default: "Supprimer", loading: "Suppression…" }}
        secondaryButtonText="Annuler"
      />
    </SettingsContentWrapper>
  );
}

export default observer(PlusProjectRecurringPage);
