/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 1.17 : jalons d'un projet (date cible, tâches rattachées, avancement).
 */

import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import type { ISearchIssueResponse } from "@plane/types";
import { ExistingIssuesListModal } from "@/components/core/modals/existing-issues-list-modal";
import type { TPlusMilestone } from "./service";
import { plusPilotageService } from "./service";
import { PlusProgressBar, formatDate, inputClass } from "./ui";

type Props = {
  workspaceSlug: string;
  projectId: string;
  canEdit: boolean;
  onChanged?: () => void;
};

const fail = (error: unknown) =>
  setToast({ type: "error", title: "Action impossible", message: (error as Error).message });

export const milestonesKey = (projectId: string) => `PLUS_MILESTONES_${projectId}`;

function MilestoneForm(props: {
  initial?: TPlusMilestone;
  onSubmit: (data: { title: string; target_date: string | null }) => Promise<void>;
  onCancel: () => void;
}) {
  const [title, setTitle] = useState(props.initial?.title ?? "");
  const [date, setDate] = useState(props.initial?.target_date ?? "");
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-md border border-subtle bg-layer-1 p-2">
      <input
        className={`${inputClass} min-w-40 flex-1`}
        placeholder="Nom du jalon, ex. : Mise en production"
        value={title}
        maxLength={255}
        onChange={(e) => setTitle(e.target.value)}
      />
      <input
        type="date"
        aria-label="Date cible"
        className={`${inputClass} w-40`}
        value={date}
        onChange={(e) => setDate(e.target.value)}
      />
      <button
        type="button"
        className="text-body-xs-medium text-accent-primary hover:underline disabled:opacity-40"
        disabled={!title.trim()}
        onClick={() => props.onSubmit({ title: title.trim(), target_date: date || null })}
      >
        {props.initial ? "Enregistrer" : "Créer le jalon"}
      </button>
      <button type="button" className="text-body-xs-medium text-secondary hover:underline" onClick={props.onCancel}>
        Annuler
      </button>
    </div>
  );
}

const MilestoneWorkItems = observer(function MilestoneWorkItems(props: {
  workspaceSlug: string;
  projectId: string;
  milestone: TPlusMilestone;
  canEdit: boolean;
  onChanged: () => void;
}) {
  const { workspaceSlug, projectId, milestone, canEdit, onChanged } = props;
  const { data: items, mutate } = useSWR(`PLUS_MILESTONE_ITEMS_${milestone.id}`, () =>
    plusPilotageService.milestoneWorkItems(workspaceSlug, projectId, milestone.id)
  );
  if (!items) return null;
  if (items.length === 0)
    return <p className="text-caption-md-regular text-tertiary">Aucune tâche rattachée à ce jalon.</p>;
  return (
    <ul className="flex flex-col gap-1">
      {items.map((item) => (
        <li key={item.id} className="flex items-center gap-2 text-body-xs-regular">
          <span className="text-tertiary">
            {item.project_identifier}-{item.sequence_id}
          </span>
          <Link
            href={`/${workspaceSlug}/projects/${projectId}/issues/${item.issue}`}
            className={`flex-1 truncate hover:underline ${item.state_group === "completed" ? "text-tertiary line-through" : "text-primary"}`}
          >
            {item.name}
          </Link>
          {canEdit && (
            <button
              type="button"
              className="text-caption-md-medium text-secondary hover:underline"
              onClick={async () => {
                try {
                  await plusPilotageService.removeMilestoneWorkItems(workspaceSlug, projectId, milestone.id, [
                    item.issue,
                  ]);
                  await mutate();
                  onChanged();
                } catch (error) {
                  fail(error);
                }
              }}
            >
              Retirer
            </button>
          )}
        </li>
      ))}
    </ul>
  );
});

function MilestoneItem(props: {
  workspaceSlug: string;
  projectId: string;
  milestone: TPlusMilestone;
  canEdit: boolean;
  onChanged: () => void;
}) {
  const { workspaceSlug, projectId, milestone, canEdit, onChanged } = props;
  const [isOpen, setIsOpen] = useState(false);
  const [isEditing, setIsEditing] = useState(false);
  const [isPicking, setIsPicking] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const { mutate: refreshItems } = useSWR(isOpen ? `PLUS_MILESTONE_ITEMS_${milestone.id}` : null);
  const { progress } = milestone;

  if (isEditing)
    return (
      <MilestoneForm
        initial={milestone}
        onCancel={() => setIsEditing(false)}
        onSubmit={async (data) => {
          try {
            await plusPilotageService.updateMilestone(workspaceSlug, projectId, milestone.id, data);
            setIsEditing(false);
            onChanged();
          } catch (error) {
            fail(error);
          }
        }}
      />
    );

  const addItems = async (issues: ISearchIssueResponse[]) => {
    try {
      await plusPilotageService.addMilestoneWorkItems(
        workspaceSlug,
        projectId,
        milestone.id,
        issues.map((i) => i.id)
      );
      setToast({ type: "success", title: `${issues.length} tâche(s) rattachée(s) au jalon` });
      setIsOpen(true);
      await refreshItems();
      onChanged();
    } catch (error) {
      fail(error);
    }
  };

  return (
    <li className="flex flex-col gap-2 rounded-md border border-subtle p-3" data-plus-milestone={milestone.id}>
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          className="text-body-sm-medium text-primary hover:underline"
          aria-expanded={isOpen}
          onClick={() => setIsOpen(!isOpen)}
        >
          {milestone.title}
        </button>
        <span className="text-caption-md-regular text-tertiary">{formatDate(milestone.target_date)}</span>
        {milestone.is_overdue && (
          <span className="rounded-full bg-danger-subtle px-2 py-0.5 text-caption-md-medium text-danger-primary">
            En retard
          </span>
        )}
        {progress.total > 0 && progress.percent === 100 && (
          <span className="rounded-full bg-success-subtle px-2 py-0.5 text-caption-md-medium text-success-primary">
            Atteint
          </span>
        )}
        <span className="text-caption-md-regular text-tertiary">
          {progress.completed}/{progress.total - progress.cancelled} tâches
        </span>
        {canEdit && (
          <span className="ml-auto flex gap-3 text-caption-md-medium">
            <button type="button" className="text-accent-primary hover:underline" onClick={() => setIsPicking(true)}>
              Ajouter des tâches
            </button>
            <button type="button" className="text-secondary hover:underline" onClick={() => setIsEditing(true)}>
              Modifier
            </button>
            <button
              type="button"
              className="text-danger-primary hover:underline"
              onClick={() => setConfirmDelete(true)}
            >
              Supprimer
            </button>
          </span>
        )}
      </div>
      <PlusProgressBar progress={progress} showLegend={false} />
      {isOpen && (
        <MilestoneWorkItems
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          milestone={milestone}
          canEdit={canEdit}
          onChanged={onChanged}
        />
      )}
      <ExistingIssuesListModal
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        isOpen={isPicking}
        handleClose={() => setIsPicking(false)}
        searchParams={{}}
        handleOnSubmit={addItems}
      />
      {confirmDelete && (
        <ConfirmDialog
          isOpen
          handleClose={() => setConfirmDelete(false)}
          handleSubmit={async () => {
            try {
              await plusPilotageService.deleteMilestone(workspaceSlug, projectId, milestone.id);
              setConfirmDelete(false);
              onChanged();
            } catch (error) {
              fail(error);
            }
          }}
          isSubmitting={false}
          variant="danger"
          title={`Supprimer le jalon « ${milestone.title} » ?`}
          content="Les tâches rattachées ne sont pas supprimées : elles ne sont simplement plus liées à ce jalon."
          primaryButtonText={{ default: "Supprimer", loading: "Suppression…" }}
          secondaryButtonText="Annuler"
        />
      )}
    </li>
  );
}

export const PlusMilestones = observer(function PlusMilestones(props: Props) {
  const { workspaceSlug, projectId, canEdit, onChanged } = props;
  const { data: milestones, mutate } = useSWR(milestonesKey(projectId), () =>
    plusPilotageService.milestones(workspaceSlug, projectId)
  );
  const [isCreating, setIsCreating] = useState(false);
  const refresh = () => {
    void mutate();
    onChanged?.();
  };

  return (
    <div className="flex flex-col gap-2">
      {(milestones ?? []).length === 0 && !isCreating && (
        <p className="text-body-xs-regular text-tertiary">
          Aucun jalon. Un jalon marque une étape datée du projet (livraison, recette…) et regroupe les tâches qui y
          mènent.
        </p>
      )}
      <ul className="flex flex-col gap-2">
        {(milestones ?? []).map((m) => (
          <MilestoneItem
            key={m.id}
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            milestone={m}
            canEdit={canEdit}
            onChanged={refresh}
          />
        ))}
      </ul>
      {canEdit &&
        (isCreating ? (
          <MilestoneForm
            onCancel={() => setIsCreating(false)}
            onSubmit={async (data) => {
              try {
                await plusPilotageService.createMilestone(workspaceSlug, projectId, data);
                setIsCreating(false);
                setToast({ type: "success", title: "Jalon créé" });
                refresh();
              } catch (error) {
                fail(error);
              }
            }}
          />
        ) : (
          <button
            type="button"
            className="self-start text-body-xs-medium text-accent-primary hover:underline"
            onClick={() => setIsCreating(true)}
          >
            + Nouveau jalon
          </button>
        ))}
    </div>
  );
});
