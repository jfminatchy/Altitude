/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 1.18 : fenêtre de création et de modification d'une tâche récurrente.
 */

import { useEffect, useState } from "react";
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
import { setToast } from "@plane/blocks/toast";
import { useProjectState } from "@/hooks/store/use-project-state";
import type { TPlusRecurrence, TPlusRecurrenceFrequency, TPlusRecurrencePayload, TPlusWorkItemData } from "./service";
import { plusTemplateService } from "./service";
import { inputClass } from "./template-dialog";
import { formatDay, textToHtml, WEEKDAYS } from "./utils";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  onSaved: (recurrence: TPlusRecurrence) => void;
  workspaceSlug: string;
  projectId: string;
  recurrence?: TPlusRecurrence | null;
  /** Contenu de départ (« Répéter cette tâche » depuis une tâche existante). */
  initialData?: TPlusWorkItemData | null;
};

type EndMode = "never" | "date" | "count";

type Draft = {
  source: string; // "" = saisie libre, sinon identifiant d'un modèle de tâche
  title: string;
  text: string;
  priority: NonNullable<TPlusWorkItemData["priority"]>;
  state: string;
  frequency: TPlusRecurrenceFrequency;
  interval: number;
  weekdays: number[];
  monthDay: number;
  startDate: string;
  endMode: EndMode;
  endDate: string;
  limit: number;
  dueInDays: string;
};

const today = () => {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
};

const draftFor = (recurrence?: TPlusRecurrence | null, initial?: TPlusWorkItemData | null): Draft => {
  const start = recurrence?.start_date ?? today();
  const [y, m, d] = start.split("-").map(Number);
  const weekday = (new Date(y, m - 1, d).getDay() + 6) % 7;
  const data = recurrence?.template_data ?? initial ?? {};
  return {
    source: "",
    title: data.name ?? "",
    text: "",
    priority: data.priority ?? "none",
    state: data.state ?? "",
    frequency: recurrence?.frequency ?? "weekly",
    interval: recurrence?.interval ?? 1,
    weekdays: recurrence?.weekdays?.length ? recurrence.weekdays : [weekday],
    monthDay: recurrence?.month_day ?? d,
    startDate: start,
    endMode: recurrence?.end_date ? "date" : recurrence?.occurrence_limit ? "count" : "never",
    endDate: recurrence?.end_date ?? "",
    limit: recurrence?.occurrence_limit ?? 10,
    dueInDays: recurrence?.due_in_days != null ? String(recurrence.due_in_days) : "",
  };
};

const UNIT: Record<TPlusRecurrenceFrequency, string> = { daily: "jour(s)", weekly: "semaine(s)", monthly: "mois" };
const labelClass = "flex flex-col gap-1";
const captionClass = "text-body-xs-medium text-secondary";

export const PlusRecurrenceDialog = observer(function PlusRecurrenceDialog(props: Props) {
  const { isOpen, onClose, onSaved, workspaceSlug, projectId, recurrence, initialData } = props;
  const [draft, setDraft] = useState<Draft>(() => draftFor(recurrence, initialData));
  const [isSaving, setIsSaving] = useState(false);
  const { getProjectStates } = useProjectState();
  const states = getProjectStates(projectId) ?? [];
  const { data: templates } = useSWR(isOpen ? `PLUS_WORK_ITEM_TEMPLATES_${projectId}` : null, () =>
    plusTemplateService.listProjectTemplates(workspaceSlug, projectId, "work_item", true)
  );

  // Remis à zéro à l'ouverture seulement : les objets reçus changent à chaque rendu du parent.
  useEffect(() => {
    if (isOpen) setDraft(draftFor(recurrence, initialData));
    // oxlint-disable-next-line eslint-plugin-react-hooks/exhaustive-deps
  }, [isOpen, recurrence?.id]);

  const stateValue =
    states.find((s) => s.id === draft.state || s.name.toLowerCase() === draft.state.toLowerCase())?.id ?? "";
  const set = (changes: Partial<Draft>) => setDraft((d) => ({ ...d, ...changes }));
  const fromTemplate = !!draft.source;

  const save = async () => {
    if (!fromTemplate && !draft.title.trim()) {
      setToast({ type: "error", title: "Le titre de la tâche est obligatoire" });
      return;
    }
    const payload: TPlusRecurrencePayload = {
      frequency: draft.frequency,
      interval: Math.max(1, draft.interval || 1),
      weekdays: draft.frequency === "weekly" ? draft.weekdays : [],
      month_day: draft.frequency === "monthly" ? draft.monthDay : null,
      start_date: draft.startDate,
      end_date: draft.endMode === "date" && draft.endDate ? draft.endDate : null,
      occurrence_limit: draft.endMode === "count" ? Math.max(1, draft.limit || 1) : null,
      due_in_days: draft.dueInDays === "" ? null : Math.max(0, Number(draft.dueInDays)),
    };
    if (fromTemplate) payload.template_id = draft.source;
    else {
      const base = recurrence?.template_data ?? initialData ?? {};
      payload.template_data = {
        ...base,
        name: draft.title.trim(),
        priority: draft.priority,
        state: draft.state || null,
        ...(draft.text.trim() ? { description_html: textToHtml(draft.text) } : {}),
      };
    }
    setIsSaving(true);
    try {
      const saved = recurrence
        ? await plusTemplateService.updateRecurrence(workspaceSlug, projectId, recurrence.id, payload)
        : await plusTemplateService.createRecurrence(workspaceSlug, projectId, payload);
      setToast({
        type: "success",
        title: recurrence ? "Récurrence enregistrée" : "Tâche récurrente créée",
        message: saved.created_issue_id
          ? "La tâche du jour a été créée."
          : saved.next_date
            ? `Prochaine tâche le ${formatDay(saved.next_date)}.`
            : undefined,
      });
      onSaved(saved);
      onClose();
    } catch (error) {
      setToast({ type: "error", title: "Récurrence non enregistrée", message: (error as Error).message });
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent size="md" aria-label="Tâche récurrente">
        <form
          className="flex min-h-0 flex-1 flex-col"
          onSubmit={(e) => {
            e.preventDefault();
            void save();
          }}
        >
          <DialogMain>
            <DialogHeader>
              <DialogHeading>
                <DialogTitle>{recurrence ? "Modifier la tâche récurrente" : "Nouvelle tâche récurrente"}</DialogTitle>
              </DialogHeading>
            </DialogHeader>
            <DialogBody tabIndex={0}>
              <div className="flex flex-col gap-3">
                {!initialData && (templates ?? []).length > 0 && (
                  <label className={labelClass}>
                    <span className={captionClass}>Contenu de la tâche</span>
                    <select
                      className={inputClass}
                      value={draft.source}
                      onChange={(e) => set({ source: e.target.value })}
                    >
                      <option value="">{recurrence ? "Garder le contenu actuel / saisir" : "Saisir ci-dessous"}</option>
                      {(templates ?? []).map((t) => (
                        <option key={t.id} value={t.id}>
                          Modèle : {t.name}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                {!fromTemplate && (
                  <>
                    <label className={labelClass}>
                      <span className={captionClass}>
                        Titre de chaque tâche ({"{date}"} = date de l&apos;occurrence)
                      </span>
                      <input
                        className={inputClass}
                        value={draft.title}
                        maxLength={255}
                        onChange={(e) => set({ title: e.target.value })}
                        placeholder="Ex. Revue hebdomadaire {date}"
                      />
                    </label>
                    <div className="grid grid-cols-2 gap-3">
                      <label className={labelClass}>
                        <span className={captionClass}>Priorité</span>
                        <select
                          className={inputClass}
                          value={draft.priority}
                          onChange={(e) => set({ priority: e.target.value as Draft["priority"] })}
                        >
                          <option value="none">Aucune</option>
                          <option value="low">Basse</option>
                          <option value="medium">Moyenne</option>
                          <option value="high">Haute</option>
                          <option value="urgent">Urgente</option>
                        </select>
                      </label>
                      <label className={labelClass}>
                        <span className={captionClass}>État</span>
                        <select
                          className={inputClass}
                          value={stateValue}
                          onChange={(e) => set({ state: e.target.value })}
                        >
                          <option value="">État par défaut du projet</option>
                          {states.map((s) => (
                            <option key={s.id} value={s.id}>
                              {s.name}
                            </option>
                          ))}
                        </select>
                      </label>
                    </div>
                    {!initialData && !recurrence && (
                      <label className={labelClass}>
                        <span className={captionClass}>Description (facultative)</span>
                        <textarea
                          className={`${inputClass} min-h-20`}
                          value={draft.text}
                          onChange={(e) => set({ text: e.target.value })}
                        />
                      </label>
                    )}
                  </>
                )}

                <div className="grid grid-cols-2 gap-3">
                  <label className={labelClass}>
                    <span className={captionClass}>Fréquence</span>
                    <select
                      className={inputClass}
                      value={draft.frequency}
                      onChange={(e) => set({ frequency: e.target.value as TPlusRecurrenceFrequency })}
                    >
                      <option value="daily">Quotidienne</option>
                      <option value="weekly">Hebdomadaire</option>
                      <option value="monthly">Mensuelle</option>
                    </select>
                  </label>
                  <label className={labelClass}>
                    <span className={captionClass}>Tous les … {UNIT[draft.frequency]}</span>
                    <input
                      type="number"
                      min={1}
                      max={52}
                      className={inputClass}
                      value={draft.interval}
                      onChange={(e) => set({ interval: Number(e.target.value) })}
                    />
                  </label>
                </div>

                {draft.frequency === "weekly" && (
                  <fieldset className="flex flex-col gap-1">
                    <legend className={captionClass}>Jours</legend>
                    <div className="flex flex-wrap gap-1.5">
                      {WEEKDAYS.map((day, index) => {
                        const active = draft.weekdays.includes(index);
                        return (
                          <button
                            key={day}
                            type="button"
                            aria-pressed={active}
                            className={`rounded-md border px-2.5 py-1 text-body-xs-medium ${
                              active
                                ? "border-accent-strong bg-accent-subtle text-accent-primary"
                                : "border-subtle text-secondary"
                            }`}
                            onClick={() =>
                              set({
                                weekdays: active
                                  ? draft.weekdays.filter((d) => d !== index)
                                  : WEEKDAYS.map((_, d) => d).filter((d) => d === index || draft.weekdays.includes(d)),
                              })
                            }
                          >
                            {day}
                          </button>
                        );
                      })}
                    </div>
                  </fieldset>
                )}
                {draft.frequency === "monthly" && (
                  <label className={labelClass}>
                    <span className={captionClass}>Jour du mois (29 à 31 : dernier jour des mois plus courts)</span>
                    <input
                      type="number"
                      min={1}
                      max={31}
                      className={inputClass}
                      value={draft.monthDay}
                      onChange={(e) => set({ monthDay: Number(e.target.value) })}
                    />
                  </label>
                )}

                <div className="grid grid-cols-2 gap-3">
                  <label className={labelClass}>
                    <span className={captionClass}>À partir du</span>
                    <input
                      type="date"
                      className={inputClass}
                      value={draft.startDate}
                      onChange={(e) => set({ startDate: e.target.value })}
                    />
                  </label>
                  <label className={labelClass}>
                    <span className={captionClass}>Échéance (jours après)</span>
                    <input
                      type="number"
                      min={0}
                      max={365}
                      className={inputClass}
                      value={draft.dueInDays}
                      placeholder="Aucune"
                      onChange={(e) => set({ dueInDays: e.target.value })}
                    />
                  </label>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <label className={labelClass}>
                    <span className={captionClass}>Fin</span>
                    <select
                      className={inputClass}
                      value={draft.endMode}
                      onChange={(e) => set({ endMode: e.target.value as EndMode })}
                    >
                      <option value="never">Jamais</option>
                      <option value="date">À une date</option>
                      <option value="count">Après un nombre de fois</option>
                    </select>
                  </label>
                  {draft.endMode === "date" && (
                    <label className={labelClass}>
                      <span className={captionClass}>Dernier jour</span>
                      <input
                        type="date"
                        className={inputClass}
                        value={draft.endDate}
                        onChange={(e) => set({ endDate: e.target.value })}
                      />
                    </label>
                  )}
                  {draft.endMode === "count" && (
                    <label className={labelClass}>
                      <span className={captionClass}>Nombre de tâches</span>
                      <input
                        type="number"
                        min={1}
                        className={inputClass}
                        value={draft.limit}
                        onChange={(e) => set({ limit: Number(e.target.value) })}
                      />
                    </label>
                  )}
                </div>
                <p className="text-body-xs-regular text-tertiary">
                  Chaque tâche est créée une seule fois, le jour venu (fuseau horaire du projet), avec ce jour pour date
                  de début.
                </p>
              </div>
            </DialogBody>
          </DialogMain>
          <DialogActions>
            <Button stretch="auto" variant="secondary" size="lg" type="button" onClick={onClose} label="Annuler" />
            <Button
              stretch="auto"
              variant="primary"
              size="lg"
              type="submit"
              loading={isSaving}
              label={isSaving ? "Enregistrement…" : "Enregistrer"}
            />
          </DialogActions>
        </form>
      </DialogContent>
    </Dialog>
  );
});
