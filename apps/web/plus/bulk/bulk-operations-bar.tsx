/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 5 (1.8) : barre de modification en masse des tâches sélectionnées.
 *
 * S'affiche à la place du bandeau de remplacement de Plane (components/issues/bulk-operations/root.tsx) dans la
 * liste, le tableur et le Gantt. On compose les changements (état, priorité, responsables, libellés,
 * dates, cycle, modules, estimation, parente), puis « Appliquer » les envoie en une fois au serveur,
 * qui modifie chaque tâche comme l'écran de Plane (mêmes contrôles, même historique d'activité).
 */

import { useContext, useState } from "react";
import { uniq } from "lodash-es";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { Button } from "@makeplane/propel/components/button";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { DateSelect } from "@plane/blocks/property-select";
import { setToast } from "@plane/blocks/toast";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import type { TIssue, TIssuePriorities } from "@plane/types";
import { cn, getDate, renderFormattedPayloadDate } from "@plane/utils";
import { CycleSelect } from "@/components/dropdowns/cycle/cycle-select";
import { EstimateSelect } from "@/components/dropdowns/estimate/estimate-select";
import { LabelSelect } from "@/components/dropdowns/label/label-select";
import { MemberSelect } from "@/components/dropdowns/member/member-select";
import { ModuleSelect } from "@/components/dropdowns/module/module-select";
import { PrioritySelect } from "@/components/dropdowns/priority/priority-select";
import { StateSelect } from "@/components/dropdowns/state/state-select";
import { ParentIssuesListModal } from "@/components/issues/parent-issues-list-modal";
import { useIssues } from "@/hooks/store/use-issues";
import { useMultipleSelectStore } from "@/hooks/store/use-multiple-select-store";
import { useUserPermissions } from "@/hooks/store/user";
import { useIssueStoreType } from "@/hooks/use-issue-layout-store";
import type { TSelectionHelper } from "@/hooks/use-multiple-select";
import { StoreContext } from "@/lib/store-context";
import type { TPlusBulkChanges, TPlusBulkResult, TPlusListField } from "./service";
import { plusBulkService } from "./service";

type TListMode = "add" | "remove" | "set";

/** Changements en préparation : une clé absente n'est pas touchée ; null efface la valeur. */
type TDraft = {
  state_id?: string;
  priority?: TIssuePriorities;
  start_date?: string | null;
  target_date?: string | null;
  cycle_id?: string | null;
  estimate_point?: string | null;
  parent?: { id: string; label: string } | null;
  assignee_ids: string[];
  label_ids: string[];
  module_ids: string[];
};

const EMPTY_DRAFT: TDraft = { assignee_ids: [], label_ids: [], module_ids: [] };
const LIST_FIELDS: TPlusListField[] = ["assignee_ids", "label_ids", "module_ids"];
const LIST_MODES: { value: TListMode; label: string; hint: string }[] = [
  { value: "add", label: "Ajouter", hint: "Ajoute les responsables, libellés et modules choisis à ceux déjà présents" },
  { value: "remove", label: "Retirer", hint: "Retire les responsables, libellés et modules choisis" },
  { value: "set", label: "Remplacer", hint: "Remplace les responsables, libellés et modules par ceux choisis" },
];

type TStoreSync = {
  updateIssue?: (ws: string, projectId: string, id: string, data: Partial<TIssue>, shouldSync?: boolean) => unknown;
  removeIssueFromList?: (id: string) => void;
};

const countTouched = (draft: TDraft) =>
  Object.entries(draft).filter(([key, value]) =>
    LIST_FIELDS.includes(key as TPlusListField) ? (value as string[]).length > 0 : value !== undefined
  ).length;

function buildChanges(draft: TDraft, mode: TListMode): TPlusBulkChanges {
  const set: Record<string, string | string[] | null> = {};
  for (const key of ["state_id", "priority", "start_date", "target_date", "cycle_id", "estimate_point"] as const) {
    if (draft[key] !== undefined) set[key] = draft[key] ?? null;
  }
  if (draft.parent !== undefined) set.parent_id = draft.parent?.id ?? null;
  const changes: TPlusBulkChanges = { set };
  for (const key of LIST_FIELDS) {
    if (!draft[key].length) continue;
    if (mode === "set") set[key] = draft[key];
    else changes[mode] = { ...changes[mode], [key]: draft[key] };
  }
  return changes;
}

type Props = {
  className?: string;
  selectionHelpers: TSelectionHelper;
};

export const PlusBulkOperationsBar = observer(function PlusBulkOperationsBar(props: Props) {
  const { className, selectionHelpers } = props;
  const { workspaceSlug } = useParams();
  const ws = workspaceSlug?.toString() ?? "";
  // store hooks
  const rootStore = useContext(StoreContext);
  const { isSelectionActive, selectedEntityIds, getEntityDetailsFromEntityID, updateSelectedEntityDetails } =
    useMultipleSelectStore();
  const storeType = useIssueStoreType();
  const { issues, issueMap } = useIssues(storeType);
  const { allowPermissions } = useUserPermissions();
  // states
  const [draft, setDraft] = useState<TDraft>(EMPTY_DRAFT);
  const [listMode, setListMode] = useState<TListMode>("add");
  const [busy, setBusy] = useState(false);
  const [dialog, setDialog] = useState<"archive" | "delete" | null>(null);
  const [isParentModalOpen, setIsParentModalOpen] = useState(false);

  if (!isSelectionActive || selectionHelpers.isSelectionDisabled) return null;

  // derived values
  const selected = selectedEntityIds.map((id) => issueMap[id]).filter((issue): issue is TIssue => !!issue);
  const byProject = new Map<string, string[]>();
  for (const issue of selected) {
    if (!issue.project_id) continue;
    byProject.set(issue.project_id, [...(byProject.get(issue.project_id) ?? []), issue.id]);
  }
  const projectIds = [...byProject.keys()];
  const projectId = projectIds.length === 1 ? projectIds[0] : undefined;
  const canEdit =
    projectIds.length > 0 &&
    projectIds.every((id) =>
      allowPermissions([EUserPermissions.ADMIN, EUserPermissions.MEMBER], EUserPermissionsLevel.PROJECT, ws, id)
    );
  const singleProjectOnly = projectId ? undefined : "Sélectionnez des tâches d'un seul projet pour ce changement";
  const touched = countTouched(draft);
  const count = selectedEntityIds.length;
  const sync = issues as unknown as TStoreSync;

  const update = (patch: Partial<TDraft>) => setDraft((current) => ({ ...current, ...patch }));

  /** Envoie la même opération projet par projet et met le magasin de Plane à jour avec le résultat. */
  const runOnProjects = async (
    call: (project: string, ids: string[]) => Promise<TPlusBulkResult>,
    verb: string
  ): Promise<boolean> => {
    setBusy(true);
    let succeeded = 0;
    const failures: string[] = [];
    try {
      // Un appel par projet, en parallèle (chaque projet a ses propres règles côté serveur).
      const responses = await Promise.all(
        [...byProject].map(([project, ids]) => call(project, ids).then((result) => ({ project, result })))
      );
      for (const { project, result } of responses) {
        for (const row of result.results) {
          if (row.result === "failed") {
            failures.push(row.detail ?? "Refusé");
            continue;
          }
          if (row.result === "updated" || row.result === "unchanged") {
            if (row.issue) void sync.updateIssue?.(ws, project, row.id, row.issue as Partial<TIssue>, false);
            continue;
          }
          // Archivée ou supprimée : comme le magasin de Plane, mise à jour puis retrait de la liste ;
          // elle sort aussi de la sélection.
          if (row.result === "archived") {
            const archived = { archived_at: row.issue?.archived_at } as Partial<TIssue>;
            void sync.updateIssue?.(ws, project, row.id, archived, false);
          }
          sync.removeIssueFromList?.(row.id);
          if (row.result === "deleted") rootStore.issue.issues.removeIssue(row.id);
          const details = getEntityDetailsFromEntityID(row.id);
          if (details) updateSelectedEntityDetails(details, "remove");
        }
        succeeded += result.succeeded;
      }
    } catch (error) {
      setToast({ type: "error", title: "Opération refusée", message: (error as Error).message });
      return false;
    } finally {
      setBusy(false);
    }
    if (failures.length) {
      setToast({
        type: succeeded ? "warning" : "error",
        title: `${succeeded} tâche(s) ${verb}, ${failures.length} refusée(s)`,
        message: uniq(failures).slice(0, 3).join(" "),
      });
      return false;
    }
    setToast({ type: "success", title: `${succeeded} tâche(s) ${verb}` });
    return true;
  };

  const apply = async () => {
    const changes = buildChanges(draft, listMode);
    const done = await runOnProjects(
      (project, ids) => plusBulkService.update(ws, project, ids, changes),
      "modifiée(s)"
    );
    if (done) setDraft(EMPTY_DRAFT);
  };

  const archive = async () => {
    const done = await runOnProjects((project, ids) => plusBulkService.archive(ws, project, ids), "archivée(s)");
    setDialog(null);
    if (done) selectionHelpers.handleClearSelection();
  };

  const remove = async () => {
    const done = await runOnProjects((project, ids) => plusBulkService.remove(ws, project, ids), "supprimée(s)");
    setDialog(null);
    if (done) selectionHelpers.handleClearSelection();
  };

  const disabled = busy || !canEdit;

  return (
    <div
      className={cn("sticky bottom-0 left-0 z-[2] px-3.5 py-2", className)}
      data-testid="plus-bulk-bar"
      role="toolbar"
      aria-label="Modifier les tâches sélectionnées"
    >
      <div className="flex w-full flex-col gap-2 rounded-lg border border-subtle bg-surface-1 px-3 py-2 shadow-raised-200">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-body-sm-medium text-primary">{count} tâche(s) sélectionnée(s)</span>
          <button
            type="button"
            className="text-body-xs-regular text-tertiary underline-offset-2 hover:text-primary hover:underline"
            onClick={() => selectionHelpers.handleClearSelection()}
          >
            Tout désélectionner
          </button>
          {!canEdit && (
            <span className="text-body-xs-regular text-danger-primary">
              Vos droits ne permettent pas de modifier ces tâches.
            </span>
          )}
          <span className="flex-grow" />
          <Button
            stretch="auto"
            variant="ghost"
            size="sm"
            label="Archiver"
            disabled={disabled}
            onClick={() => setDialog("archive")}
          />
          <Button
            stretch="auto"
            variant="ghost"
            size="sm"
            label="Supprimer"
            disabled={disabled}
            onClick={() => setDialog("delete")}
          />
        </div>
        <div className="flex flex-wrap items-center gap-1.5" title={singleProjectOnly}>
          <StateSelect
            projectId={projectId}
            value={draft.state_id}
            onChange={(stateId) => update({ state_id: stateId })}
            variant="pill-md"
            placeholder="État"
            disabled={disabled || !projectId}
          />
          <PrioritySelect
            value={draft.priority}
            onChange={(priority) => update({ priority })}
            variant="pill-md"
            placeholder="Priorité"
            disabled={disabled}
          />
          <DateSelect
            value={getDate(draft.start_date) ?? null}
            onChange={(day) => update({ start_date: day ? renderFormattedPayloadDate(day) : null })}
            variant="pill-md"
            placeholder="Début"
            clearable
            clearLabel="Effacer la date"
            disabled={disabled}
          />
          <DateSelect
            value={getDate(draft.target_date) ?? null}
            onChange={(day) => update({ target_date: day ? renderFormattedPayloadDate(day) : null })}
            variant="pill-md"
            placeholder="Échéance"
            clearable
            clearLabel="Effacer la date"
            disabled={disabled}
          />
          <CycleSelect
            projectId={projectId}
            value={draft.cycle_id}
            onChange={(cycleId) => update({ cycle_id: cycleId })}
            variant="pill-md"
            placeholder="Cycle"
            clearable
            clearLabel="Retirer du cycle"
            disabled={disabled || !projectId}
          />
          <EstimateSelect
            projectId={projectId}
            value={draft.estimate_point}
            onChange={(point) => update({ estimate_point: point })}
            variant="pill-md"
            placeholder="Estimation"
            disabled={disabled || !projectId}
          />
          <Button
            stretch="auto"
            variant="secondary"
            size="sm"
            label={
              draft.parent === undefined ? "Parente" : draft.parent ? `Parente : ${draft.parent.label}` : "Sans parente"
            }
            disabled={disabled || !projectId}
            onClick={() => setIsParentModalOpen(true)}
          />
          {draft.parent === undefined && (
            <button
              type="button"
              className="text-body-xs-regular text-tertiary hover:text-primary disabled:opacity-50"
              disabled={disabled || !projectId}
              onClick={() => update({ parent: null })}
            >
              Retirer la parente
            </button>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <div
            className="flex items-center rounded-md border border-subtle p-0.5"
            role="radiogroup"
            aria-label="Listes"
          >
            {LIST_MODES.map((mode) => (
              <button
                key={mode.value}
                type="button"
                role="radio"
                aria-checked={listMode === mode.value}
                title={mode.hint}
                className={cn("rounded-sm px-2 py-0.5 text-body-xs-medium text-secondary", {
                  "bg-layer-1 text-primary": listMode === mode.value,
                })}
                onClick={() => setListMode(mode.value)}
              >
                {mode.label}
              </button>
            ))}
          </div>
          <MemberSelect
            projectId={projectId}
            value={draft.assignee_ids}
            onChange={(ids) => update({ assignee_ids: ids })}
            multiple
            variant="pill-md"
            placeholder="Responsables"
            multipleLabel={(n) => `${n} responsable(s)`}
            disabled={disabled || !projectId}
          />
          <LabelSelect
            projectId={projectId}
            value={draft.label_ids}
            onChange={(ids) => update({ label_ids: ids })}
            variant="pill-md"
            placeholder="Libellés"
            disabled={disabled || !projectId}
          />
          <ModuleSelect
            projectId={projectId}
            value={draft.module_ids}
            onChange={(ids) => update({ module_ids: ids })}
            multiple
            variant="pill-md"
            placeholder="Modules"
            disabled={disabled || !projectId}
          />
          <span className="flex-grow" />
          {touched > 0 && (
            <button
              type="button"
              className="text-body-xs-regular text-tertiary hover:text-primary"
              onClick={() => setDraft(EMPTY_DRAFT)}
            >
              Réinitialiser
            </button>
          )}
          <Button
            stretch="auto"
            variant="primary"
            size="sm"
            label={touched ? `Appliquer à ${count} tâche(s)` : "Choisissez une modification"}
            loading={busy}
            disabled={disabled || touched === 0}
            onClick={() => void apply()}
          />
        </div>
      </div>
      <ParentIssuesListModal
        isOpen={isParentModalOpen}
        handleClose={() => setIsParentModalOpen(false)}
        projectId={projectId}
        onChange={(issue) => {
          update({ parent: { id: issue.id, label: `${issue.project__identifier}-${issue.sequence_id}` } });
          setIsParentModalOpen(false);
        }}
      />
      <ConfirmDialog
        isOpen={dialog === "archive"}
        handleClose={() => setDialog(null)}
        handleSubmit={() => archive()}
        isSubmitting={busy}
        variant="warning"
        title={`Archiver ${count} tâche(s) ?`}
        content="Seules les tâches terminées ou annulées peuvent être archivées ; les autres restent en place."
        primaryButtonText={{ default: "Archiver", loading: "Archivage…" }}
        secondaryButtonText="Annuler"
      />
      <ConfirmDialog
        isOpen={dialog === "delete"}
        handleClose={() => setDialog(null)}
        handleSubmit={() => remove()}
        isSubmitting={busy}
        variant="danger"
        title={`Supprimer ${count} tâche(s) ?`}
        content="Les tâches supprimées partent à la corbeille du projet. Un membre ne peut supprimer que les tâches qu'il a créées."
        primaryButtonText={{ default: "Supprimer", loading: "Suppression…" }}
        secondaryButtonText="Annuler"
      />
    </div>
  );
});
