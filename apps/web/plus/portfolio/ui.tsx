/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 10 : éléments partagés des pages du portefeuille (fenêtre de saisie, listes à cocher,
 * tableau de tâches). Les barres d'avancement, cartes et dates viennent du lot 4 (plus/pilotage/ui).
 */

import type { ReactNode } from "react";
import { useMemo, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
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
import { cn } from "@plane/utils";
import { useMember } from "@/hooks/store/use-member";
import { useProject } from "@/hooks/store/use-project";
import { formatDate, inputClass } from "@/plus/pilotage/ui";
import type { TPlusIssueRow } from "./service";

export { inputClass };

export const captionClass = "text-body-xs-medium text-secondary";

export const PRIORITY_LABELS: Record<string, string> = {
  urgent: "Urgente",
  high: "Haute",
  medium: "Moyenne",
  low: "Basse",
  none: "Aucune",
};

export const fail = (title: string) => (error: unknown) =>
  setToast({ type: "error", title, message: (error as Error).message });

const escapeHtml = (text: string) =>
  text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

/** Texte brut -> un paragraphe par ligne (le serveur nettoie le HTML). */
export const textToHtml = (text: string) =>
  text
    .split("\n")
    .filter((line) => line.trim())
    .map((line) => `<p>${escapeHtml(line)}</p>`)
    .join("");

export function PlusField(props: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="flex flex-col gap-1">
      <span className={captionClass}>{props.label}</span>
      {props.children}
      {props.hint && <span className="text-caption-md-regular text-tertiary">{props.hint}</span>}
    </label>
  );
}

/** Fenêtre de saisie : titre, champs, boutons Annuler / Enregistrer. */
export function PlusFormDialog(props: {
  title: string;
  onClose: () => void;
  onSubmit: () => Promise<void>;
  children: ReactNode;
  submitLabel?: string;
  size?: "sm" | "md" | "lg";
}) {
  const [saving, setSaving] = useState(false);
  return (
    <Dialog open onOpenChange={(open) => !open && props.onClose()}>
      <DialogContent size={props.size ?? "md"} aria-label={props.title}>
        <form
          className="flex min-h-0 flex-1 flex-col"
          onSubmit={(e) => {
            e.preventDefault();
            setSaving(true);
            props.onSubmit().finally(() => setSaving(false));
          }}
        >
          <DialogMain>
            <DialogHeader>
              <DialogHeading>
                <DialogTitle>{props.title}</DialogTitle>
              </DialogHeading>
            </DialogHeader>
            <DialogBody tabIndex={0}>
              <div className="flex flex-col gap-3">{props.children}</div>
            </DialogBody>
          </DialogMain>
          <DialogActions>
            <Button
              stretch="auto"
              variant="secondary"
              size="lg"
              type="button"
              onClick={props.onClose}
              label="Annuler"
            />
            <Button
              stretch="auto"
              variant="primary"
              size="lg"
              type="submit"
              loading={saving}
              label={saving ? "Enregistrement…" : (props.submitLabel ?? "Enregistrer")}
            />
          </DialogActions>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export type TOption = { id: string; label: string; hint?: string };

/** Membres et projets de l'espace, pour les listes à cocher. */
export function useWorkspaceOptions() {
  const {
    workspace: { workspaceMemberIds, getWorkspaceMemberDetails },
    getUserDetails,
  } = useMember();
  const { joinedProjectIds, getProjectById } = useProject();
  const members: TOption[] = (workspaceMemberIds ?? []).flatMap((id) => {
    const member = getWorkspaceMemberDetails(id)?.member;
    return member ? [{ id, label: member.display_name || member.email || id, hint: member.email ?? "" }] : [];
  });
  const projects: TOption[] = joinedProjectIds.flatMap((id) => {
    const project = getProjectById(id);
    return project ? [{ id, label: project.name, hint: project.identifier }] : [];
  });
  const memberName = (id: string | null | undefined) =>
    id ? (getUserDetails(id)?.display_name ?? members.find((m) => m.id === id)?.label ?? "—") : "—";
  const projectName = (id: string) => getProjectById(id)?.name ?? "Projet non visible";
  return { members, projects, memberName, projectName };
}

/** Liste à cocher avec recherche. */
export const PlusChecklist = observer(function PlusChecklist(props: {
  options: TOption[];
  value: string[];
  onChange: (ids: string[]) => void;
  label: string;
  emptyText?: string;
}) {
  const [query, setQuery] = useState("");
  const shown = useMemo(
    () => props.options.filter((o) => `${o.label} ${o.hint ?? ""}`.toLowerCase().includes(query.trim().toLowerCase())),
    [props.options, query]
  );
  const toggle = (id: string) =>
    props.onChange(props.value.includes(id) ? props.value.filter((v) => v !== id) : [...props.value, id]);
  return (
    <div className="flex flex-col gap-1">
      <span className={captionClass}>
        {props.label} ({props.value.length})
      </span>
      {props.options.length > 6 && (
        <input
          className={inputClass}
          placeholder="Rechercher…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          aria-label={`Rechercher : ${props.label}`}
        />
      )}
      <div className="flex max-h-40 flex-col overflow-y-auto rounded-md border border-subtle">
        {shown.length === 0 && (
          <span className="px-2 py-1.5 text-body-xs-regular text-placeholder">{props.emptyText ?? "Aucun choix."}</span>
        )}
        {shown.map((o) => (
          <label key={o.id} className="flex cursor-pointer items-center gap-2 px-2 py-1 hover:bg-layer-1-hover">
            <input type="checkbox" checked={props.value.includes(o.id)} onChange={() => toggle(o.id)} />
            <span className="truncate text-body-xs-regular text-primary">{o.label}</span>
            {o.hint && <span className="truncate text-caption-md-regular text-tertiary">{o.hint}</span>}
          </label>
        ))}
      </div>
    </div>
  );
});

/** Tableau de tâches (identifiant, nom, état, priorité, échéance) ; un clic ouvre la tâche. */
export function PlusIssueTable(props: {
  workspaceSlug: string;
  rows: TPlusIssueRow[];
  emptyText: string;
  action?: (row: TPlusIssueRow) => ReactNode;
}) {
  if (props.rows.length === 0) return <p className="text-body-xs-regular text-placeholder">{props.emptyText}</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-body-xs-regular">
        <thead>
          <tr className="text-left text-tertiary">
            <th className="py-1 pr-2 font-medium">Tâche</th>
            <th className="py-1 pr-2 font-medium">État</th>
            <th className="py-1 pr-2 font-medium">Priorité</th>
            <th className="py-1 pr-2 font-medium">Échéance</th>
            {props.action && <th className="py-1" />}
          </tr>
        </thead>
        <tbody>
          {props.rows.map((row) => (
            <tr key={row.id} className="border-t border-subtle">
              <td className="max-w-80 py-1.5 pr-2">
                <Link
                  href={`/${props.workspaceSlug}/browse/${row.project_identifier}-${row.sequence_id}/`}
                  className="flex min-w-0 items-center gap-2 hover:underline"
                >
                  <span className="shrink-0 text-tertiary">
                    {row.project_identifier}-{row.sequence_id}
                  </span>
                  <span className="truncate text-primary">{row.name}</span>
                </Link>
              </td>
              <td className="py-1.5 pr-2">
                <span className="inline-flex items-center gap-1.5 text-secondary">
                  <span className="size-2 rounded-full" style={{ background: row.state_color ?? "#a3a3a3" }} />
                  {row.state_name ?? "—"}
                </span>
              </td>
              <td className="py-1.5 pr-2 text-secondary">{PRIORITY_LABELS[row.priority] ?? row.priority}</td>
              <td className={cn("py-1.5 pr-2", row.is_overdue ? "font-medium text-danger-primary" : "text-secondary")}>
                {formatDate(row.target_date)}
                {row.is_overdue && " (en retard)"}
              </td>
              {props.action && <td className="py-1.5 text-right">{props.action(row)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** En-tête d'une page de liste : titre, texte d'aide, bouton d'ajout. */
export function PlusPageHeading(props: { title: string; description: string; action?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div className="flex flex-col gap-1">
        <h2 className="text-h5-semibold text-primary">{props.title}</h2>
        <p className="max-w-2xl text-body-sm-regular text-tertiary">{props.description}</p>
      </div>
      {props.action}
    </div>
  );
}

export function PlusEmpty(props: { children: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-subtle p-8 text-center text-body-sm-regular text-tertiary">
      {props.children}
    </div>
  );
}
