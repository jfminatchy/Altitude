/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 4 : petits éléments d'affichage partagés (avancement, statuts, dates).
 */

import type { ReactNode } from "react";
import type { TPlusProgress, TPlusProjectState, TPlusStateGroup, TPlusUpdateStatus } from "./service";

export const STATE_GROUP_LABELS: Record<TPlusStateGroup, string> = {
  planned: "Planifié",
  started: "En cours",
  paused: "En pause",
  completed: "Terminé",
  cancelled: "Annulé",
};

export const UPDATE_STATUSES: { value: TPlusUpdateStatus; label: string; color: string }[] = [
  { value: "on_track", label: "En bonne voie", color: "#16a34a" },
  { value: "at_risk", label: "À risque", color: "#d97706" },
  { value: "off_track", label: "En retard", color: "#dc2626" },
];

export const updateStatus = (status: TPlusUpdateStatus | null | undefined) =>
  UPDATE_STATUSES.find((s) => s.value === status);

/** Groupes d'état des tâches, dans l'ordre de la barre d'avancement. */
const ISSUE_GROUPS: { key: keyof TPlusProgress; label: string; color: string }[] = [
  { key: "completed", label: "Terminées", color: "#16a34a" },
  { key: "started", label: "En cours", color: "#f59e0b" },
  { key: "unstarted", label: "À faire", color: "#3b82f6" },
  { key: "backlog", label: "Backlog", color: "#a3a3a3" },
  { key: "cancelled", label: "Annulées", color: "#ef4444" },
];

export const MODULE_STATUS_LABELS: Record<string, string> = {
  backlog: "Backlog",
  planned: "Planifié",
  "in-progress": "En cours",
  paused: "En pause",
  completed: "Terminé",
  cancelled: "Annulé",
};

export const inputClass =
  "w-full rounded-md border border-subtle bg-layer-1 px-2 py-1.5 text-body-sm-regular text-primary outline-none focus:border-accent-strong";

/** "2026-12-31" → "31 déc. 2026" (une date seule est lue dans le fuseau du navigateur). */
export const formatDate = (value: string | null | undefined) => {
  if (!value) return "—";
  const date = value.length === 10 ? new Date(`${value}T00:00:00`) : new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
};

export const formatDateTime = (value: string | null | undefined) => {
  if (!value) return "";
  return new Date(value).toLocaleString("fr-FR", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
};

export function PlusCard(props: { title: ReactNode; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`flex flex-col gap-3 rounded-lg border border-subtle bg-layer-1 p-4 ${props.className ?? ""}`}>
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-body-sm-medium text-primary">{props.title}</h3>
        {props.action}
      </div>
      {props.children}
    </section>
  );
}

/** Barre empilée des tâches par groupe d'état, avec la légende. */
export function PlusProgressBar(props: { progress: TPlusProgress; showLegend?: boolean }) {
  const { progress, showLegend = true } = props;
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center gap-3">
        <div className="flex h-2 flex-1 overflow-hidden rounded-full bg-layer-3" aria-hidden>
          {progress.total > 0 &&
            ISSUE_GROUPS.map((g) => (
              <div
                key={g.key}
                style={{ width: `${(100 * (progress[g.key] as number)) / progress.total}%`, background: g.color }}
              />
            ))}
        </div>
        <span className="text-body-xs-medium text-secondary">{progress.percent} %</span>
      </div>
      {showLegend && (
        <div className="flex flex-wrap gap-x-4 gap-y-1">
          {ISSUE_GROUPS.map((g) => (
            <span key={g.key} className="flex items-center gap-1.5 text-caption-md-regular text-tertiary">
              <span className="size-2 rounded-full" style={{ background: g.color }} />
              {g.label} : {progress[g.key]}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

export function PlusStateBadge(props: { state: Pick<TPlusProjectState, "name" | "color"> | null | undefined }) {
  if (!props.state) return null;
  return (
    <span
      className="inline-flex max-w-full items-center gap-1.5 rounded-full border border-subtle px-2 py-0.5 text-caption-md-medium text-secondary"
      title={`État du projet : ${props.state.name}`}
    >
      <span className="size-2 shrink-0 rounded-full" style={{ background: props.state.color }} />
      <span className="truncate">{props.state.name}</span>
    </span>
  );
}

export function PlusUpdateStatusBadge(props: { status: TPlusUpdateStatus | null | undefined; empty?: string }) {
  const status = updateStatus(props.status);
  if (!status) return props.empty ? <span className="text-caption-md-regular text-tertiary">{props.empty}</span> : null;
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-caption-md-medium"
      style={{ background: `${status.color}1f`, color: status.color }}
    >
      <span className="size-2 rounded-full" style={{ background: status.color }} />
      {status.label}
    </span>
  );
}
