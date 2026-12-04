/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 3.6 : export CSV ou XLSX des temps passés et des tâches avec leurs temps.
 * Le fichier est produit en tâche de fond par la file d'export (plane_plus.exports).
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { mutate } from "swr";
import { Button } from "@makeplane/propel/components/button";
import { setToast } from "@plane/blocks/toast";
import { cn } from "@plane/utils";
import { PlusExportJobs, jobsKey } from "@/plus/exports/export-jobs";
import { plusExportService } from "@/plus/exports/service";
import { addDays, thisMonthStart, toISODate } from "./helpers";
import type { TPlusTimeAccess } from "./service";

type Props = { workspaceSlug: string; access: TPlusTimeAccess };

const KINDS = [
  { key: "worklogs", label: "Temps passés", help: "Une ligne par saisie : date, tâche, personne, durée, validation." },
  { key: "work_items_time", label: "Tâches avec leurs temps", help: "Une ligne par tâche avec son temps total." },
];

const inputClass = "rounded-md border border-subtle bg-layer-1 px-2 py-1.5 text-body-sm-regular text-primary";

export const PlusTimeExports = observer(function PlusTimeExports(props: Props) {
  const { workspaceSlug, access } = props;
  const today = toISODate(new Date());
  const [kind, setKind] = useState("worklogs");
  const [format, setFormat] = useState("xlsx");
  const [projectIds, setProjectIds] = useState<string[]>([]);
  const [dateFrom, setDateFrom] = useState(thisMonthStart());
  const [dateTo, setDateTo] = useState(today);
  const [withoutTime, setWithoutTime] = useState(false);
  const [sending, setSending] = useState(false);

  const toggleProject = (id: string) =>
    setProjectIds((ids) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]));

  const launch = async () => {
    setSending(true);
    try {
      await plusExportService.create(workspaceSlug, {
        kind,
        format,
        params: {
          project_ids: projectIds,
          date_from: dateFrom || null,
          date_to: dateTo || null,
          include_without_time: kind === "work_items_time" && withoutTime,
        },
      });
      await mutate(jobsKey(workspaceSlug));
      setToast({ type: "success", title: "Export lancé", message: "Le fichier sera prêt dans quelques instants." });
    } catch (error) {
      setToast({ type: "error", title: "Export refusé", message: (error as Error).message });
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <section className="flex flex-col gap-4 rounded-md border border-subtle bg-layer-1 p-4">
        <div className="flex flex-wrap gap-2">
          {KINDS.map((k) => (
            <button
              key={k.key}
              type="button"
              onClick={() => setKind(k.key)}
              aria-pressed={kind === k.key}
              className={cn(
                "flex max-w-72 flex-col rounded-md border px-3 py-2 text-left",
                kind === k.key
                  ? "border-accent-strong bg-accent-subtle"
                  : "border-subtle hover:bg-layer-transparent-hover"
              )}
            >
              <span className="text-body-xs-semibold text-primary">{k.label}</span>
              <span className="text-caption-md-regular text-tertiary">{k.help}</span>
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-end gap-4">
          <label className="flex flex-col gap-1">
            <span className="text-caption-md-regular text-tertiary">Du</span>
            <input
              type="date"
              className={inputClass}
              value={dateFrom}
              max={dateTo || today}
              onChange={(e) => setDateFrom(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-caption-md-regular text-tertiary">Au</span>
            <input
              type="date"
              className={inputClass}
              value={dateTo}
              min={dateFrom}
              onChange={(e) => setDateTo(e.target.value)}
            />
          </label>
          <div className="flex gap-1">
            {[
              { label: "Ce mois", from: thisMonthStart(), to: today },
              { label: "30 jours", from: addDays(today, -29), to: today },
              { label: "Tout", from: "", to: "" },
            ].map((range) => (
              <Button
                stretch="auto"
                key={range.label}
                variant="ghost"
                size="sm"
                label={range.label}
                onClick={() => {
                  setDateFrom(range.from);
                  setDateTo(range.to);
                }}
              />
            ))}
          </div>
          <label className="flex flex-col gap-1">
            <span className="text-caption-md-regular text-tertiary">Format</span>
            <select className={inputClass} value={format} onChange={(e) => setFormat(e.target.value)}>
              <option value="xlsx">Excel (XLSX)</option>
              <option value="csv">CSV (séparateur point-virgule)</option>
            </select>
          </label>
        </div>

        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 text-caption-md-regular text-tertiary">
            Projets {projectIds.length === 0 && "(tous ceux auxquels vous avez accès)"}
          </legend>
          <div className="flex flex-wrap gap-2">
            {access.projects.map((p) => (
              <label
                key={p.id}
                className="flex items-center gap-2 rounded-md border border-subtle px-2 py-1 text-body-xs-regular"
              >
                <input type="checkbox" checked={projectIds.includes(p.id)} onChange={() => toggleProject(p.id)} />
                {p.name}
              </label>
            ))}
          </div>
        </fieldset>

        {kind === "work_items_time" && (
          <label className="flex items-center gap-2 text-body-xs-regular text-secondary">
            <input type="checkbox" checked={withoutTime} onChange={(e) => setWithoutTime(e.target.checked)} />
            Inclure les tâches sans temps passé
          </label>
        )}

        <div className="flex items-center justify-between gap-3">
          <span className="text-caption-md-regular text-tertiary">
            Vous exportez tous les temps des projets que vous administrez, et seulement les vôtres ailleurs.
          </span>
          <Button
            stretch="auto"
            variant="primary"
            size="md"
            label="Lancer l'export"
            loading={sending}
            onClick={() => void launch()}
          />
        </div>
      </section>

      <section className="flex flex-col gap-2">
        <h3 className="text-body-sm-semibold text-primary">Mes exports</h3>
        <PlusExportJobs workspaceSlug={workspaceSlug} kinds={KINDS.map((k) => k.key)} />
        <p className="text-caption-md-regular text-tertiary">Les fichiers restent disponibles 7 jours.</p>
      </section>
    </div>
  );
});
