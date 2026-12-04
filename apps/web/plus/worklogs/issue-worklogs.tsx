/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 3.1 : temps passé sur une tâche, dans les propriétés du détail (page et aperçu).
 * Une ligne « Temps passé » avec le total ; un clic ouvre la saisie et la liste des saisies.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { TimeTrackingOutline } from "@makeplane/propel/icons";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import { cn } from "@plane/utils";
import { SidebarPropertyListItem } from "@/components/common/layout/sidebar/property-list-item";
import { formatMinutes, formatShortDate, parseDuration } from "./helpers";
import type { TPlusWorklog } from "./service";
import { plusWorklogService } from "./service";

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
};

const inputClass =
  "w-full rounded-md border border-subtle bg-layer-1 px-2 py-1.5 text-body-sm-regular text-primary placeholder:text-placeholder disabled:opacity-60";

type TDraft = { duration: string; date: string; description: string };

export const PlusIssueWorklogs = observer(function PlusIssueWorklogs(props: Props) {
  const { workspaceSlug, projectId, issueId } = props;
  const swrKey = `PLUS_ISSUE_WORKLOGS_${issueId}`;
  // Invités : la route répond 403 ; la ligne ne s'affiche pas et on ne réessaie pas.
  const { data, mutate } = useSWR(swrKey, () => plusWorklogService.issueWorklogs(workspaceSlug, projectId, issueId), {
    shouldRetryOnError: false,
  });
  const [isOpen, setIsOpen] = useState(false);
  const [editing, setEditing] = useState<TPlusWorklog | null>(null);
  const [draft, setDraft] = useState<TDraft>({ duration: "", date: "", description: "" });
  const [saving, setSaving] = useState(false);
  const [toDelete, setToDelete] = useState<TPlusWorklog | null>(null);

  if (!data) return null;

  const resetForm = () => {
    setEditing(null);
    setDraft({ duration: "", date: data.today, description: "" });
  };

  const open = () => {
    resetForm();
    setIsOpen(true);
  };

  const startEdit = (log: TPlusWorklog) => {
    setEditing(log);
    setDraft({ duration: formatMinutes(log.duration, ""), date: log.date, description: log.description });
  };

  const minutes = parseDuration(draft.duration);

  const save = async () => {
    if (!minutes) return;
    setSaving(true);
    try {
      const payload = { duration: minutes, date: draft.date || data.today, description: draft.description };
      if (editing) await plusWorklogService.updateWorklog(workspaceSlug, projectId, issueId, editing.id, payload);
      else await plusWorklogService.createWorklog(workspaceSlug, projectId, issueId, payload);
      await mutate();
      setToast({ type: "success", title: editing ? "Saisie modifiée" : `${formatMinutes(minutes)} enregistrées` });
      resetForm();
    } catch (error) {
      setToast({ type: "error", title: "Temps non enregistré", message: (error as Error).message });
    } finally {
      setSaving(false);
    }
  };

  const remove = async () => {
    if (!toDelete) return;
    try {
      await plusWorklogService.deleteWorklog(workspaceSlug, projectId, issueId, toDelete.id);
      await mutate();
      if (editing?.id === toDelete.id) resetForm();
      setToast({ type: "success", title: "Saisie supprimée" });
    } catch (error) {
      setToast({ type: "error", title: "Suppression impossible", message: (error as Error).message });
    } finally {
      setToDelete(null);
    }
  };

  return (
    <>
      <SidebarPropertyListItem icon={TimeTrackingOutline} label="Temps passé">
        <button
          type="button"
          onClick={open}
          className="flex h-8 w-full items-center rounded-sm px-2 text-left text-body-xs-medium text-primary hover:bg-layer-transparent-hover"
          data-testid="plus-worklog-open"
        >
          {data.total ? formatMinutes(data.total) : <span className="text-placeholder">Saisir du temps</span>}
        </button>
      </SidebarPropertyListItem>

      <Dialog open={isOpen} onOpenChange={(value) => !value && setIsOpen(false)}>
        <DialogContent size="sm">
          <DialogMain>
            <DialogHeader>
              <DialogHeading>
                <DialogTitle>Temps passé — total {formatMinutes(data.total, "0 min")}</DialogTitle>
              </DialogHeading>
            </DialogHeader>
            <DialogBody tabIndex={0}>
              <div className="flex flex-col gap-4">
                {data.can_log && (
                  <div className="flex flex-col gap-2 rounded-md border border-subtle bg-layer-2 p-3">
                    <span className="text-body-xs-semibold text-secondary">
                      {editing ? "Modifier la saisie" : "Nouvelle saisie"}
                    </span>
                    <div className="grid grid-cols-2 gap-2">
                      <label className="flex flex-col gap-1">
                        <span className="text-caption-md-regular text-tertiary">Durée</span>
                        <input
                          className={cn(inputClass, { "border-danger-strong": draft.duration && !minutes })}
                          placeholder="1h30, 45 min, 1,5"
                          value={draft.duration}
                          onChange={(e) => setDraft((d) => ({ ...d, duration: e.target.value }))}
                          aria-label="Durée"
                        />
                      </label>
                      <label className="flex flex-col gap-1">
                        <span className="text-caption-md-regular text-tertiary">Date</span>
                        <input
                          type="date"
                          className={inputClass}
                          max={data.today}
                          value={draft.date}
                          onChange={(e) => setDraft((d) => ({ ...d, date: e.target.value }))}
                          aria-label="Date"
                        />
                      </label>
                    </div>
                    <textarea
                      className={cn(inputClass, "min-h-16")}
                      placeholder="Ce qui a été fait (facultatif)"
                      value={draft.description}
                      onChange={(e) => setDraft((d) => ({ ...d, description: e.target.value }))}
                      aria-label="Description"
                    />
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-caption-md-regular text-tertiary">
                        {minutes ? `= ${formatMinutes(minutes)}` : "Heures et minutes, ou minutes seules"}
                      </span>
                      <div className="flex gap-2">
                        {editing && (
                          <Button stretch="auto" variant="secondary" size="sm" label="Annuler" onClick={resetForm} />
                        )}
                        <Button
                          stretch="auto"
                          variant="primary"
                          size="sm"
                          label={editing ? "Enregistrer" : "Ajouter"}
                          onClick={() => void save()}
                          loading={saving}
                          disabled={!minutes || saving}
                        />
                      </div>
                    </div>
                  </div>
                )}

                {data.logs.length === 0 ? (
                  <p className="text-body-xs-regular text-tertiary">Aucun temps saisi sur cette tâche.</p>
                ) : (
                  <ul className="flex flex-col divide-y divide-subtle-1">
                    {data.logs.map((log) => (
                      <li key={log.id} className="flex items-start justify-between gap-3 py-2">
                        <div className="flex min-w-0 flex-col">
                          <span className="text-body-xs-medium text-primary">
                            {formatMinutes(log.duration)} · {log.logged_by_name}
                          </span>
                          <span className="text-caption-md-regular text-tertiary">
                            {formatShortDate(log.date)}
                            {log.locked && " · semaine soumise ou validée"}
                          </span>
                          {log.description && (
                            <span className="text-body-xs-regular break-words text-secondary">{log.description}</span>
                          )}
                        </div>
                        {log.can_edit && (
                          <div className="flex shrink-0 gap-1">
                            <Button
                              stretch="auto"
                              variant="ghost"
                              size="xs"
                              label="Modifier"
                              onClick={() => startEdit(log)}
                            />
                            <Button
                              stretch="auto"
                              variant="ghost"
                              size="xs"
                              label="Supprimer"
                              onClick={() => setToDelete(log)}
                            />
                          </div>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </DialogBody>
          </DialogMain>
          <DialogActions>
            <Button stretch="auto" variant="secondary" size="md" label="Fermer" onClick={() => setIsOpen(false)} />
          </DialogActions>
        </DialogContent>
      </Dialog>

      <ConfirmDialog
        isOpen={!!toDelete}
        handleClose={() => setToDelete(null)}
        handleSubmit={remove}
        isSubmitting={false}
        variant="danger"
        title="Supprimer cette saisie ?"
        content={toDelete ? `${formatMinutes(toDelete.duration)} du ${formatShortDate(toDelete.date)}` : ""}
        primaryButtonText={{ default: "Supprimer" }}
        secondaryButtonText="Annuler"
      />
    </>
  );
});
