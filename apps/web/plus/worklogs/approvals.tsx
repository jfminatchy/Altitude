/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 3.2 : validation des feuilles de temps par les administrateurs des projets.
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
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { cn } from "@plane/utils";
import { formatMinutes, formatShortDate, formatWeek } from "./helpers";
import type { TPlusSubmission } from "./service";
import { plusWorklogService } from "./service";
import { StatusBadge } from "./week-nav";

type Props = { workspaceSlug: string; onChange?: () => void };

const FILTERS = [
  { key: "submitted", label: "En attente" },
  { key: "approved", label: "Validées" },
  { key: "rejected", label: "Refusées" },
  { key: "all", label: "Toutes" },
];

const inputClass =
  "w-full rounded-md border border-subtle bg-layer-1 px-2 py-1.5 text-body-sm-regular text-primary placeholder:text-placeholder";

function SubmissionDetail(props: { workspaceSlug: string; submissionId: string }) {
  const { workspaceSlug, submissionId } = props;
  const { data } = useSWR(`PLUS_SUBMISSION_${submissionId}`, () =>
    plusWorklogService.submission(workspaceSlug, submissionId)
  );
  if (!data) return <Loader.Item height="60px" />;
  return (
    <div className="grid gap-4 border-t border-subtle-1 px-4 py-3 md:grid-cols-2">
      <div className="flex flex-col gap-1">
        <span className="text-caption-md-medium text-tertiary">Saisies de la semaine</span>
        {data.current_total_minutes !== data.total_minutes && (
          <span className="text-caption-md-regular text-warning-primary">
            Le total a changé depuis la soumission : {formatMinutes(data.current_total_minutes ?? 0, "0 min")}.
          </span>
        )}
        <ul className="flex flex-col gap-1">
          {data.logs?.map((log) => (
            <li key={log.id} className="text-body-xs-regular text-secondary">
              <span className="text-primary">{formatShortDate(log.date)}</span> · {formatMinutes(log.duration)} ·{" "}
              <span className="text-tertiary">{log.issue_identifier}</span> {log.issue_name}
              {log.description && <span className="text-tertiary"> — {log.description}</span>}
            </li>
          ))}
        </ul>
      </div>
      <div className="flex flex-col gap-1">
        <span className="text-caption-md-medium text-tertiary">Historique</span>
        <ol className="flex flex-col gap-1">
          {data.history?.map((h) => (
            <li key={`${h.created_at}-${h.action}`} className="text-body-xs-regular text-secondary">
              <span className="text-primary">{h.action_label}</span> par {h.actor_name || "—"} le{" "}
              {formatShortDate(h.created_at)} ({formatMinutes(h.total_minutes, "0 min")})
              {h.reason && <span className="text-tertiary"> — « {h.reason} »</span>}
            </li>
          ))}
        </ol>
      </div>
    </div>
  );
}

export const PlusApprovals = observer(function PlusApprovals(props: Props) {
  const { workspaceSlug, onChange } = props;
  const [filter, setFilter] = useState("submitted");
  const [expanded, setExpanded] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [rejecting, setRejecting] = useState<TPlusSubmission | null>(null);
  const [reason, setReason] = useState("");
  const { data, mutate } = useSWR(`PLUS_APPROVALS_${workspaceSlug}_${filter}`, () =>
    plusWorklogService.approvals(workspaceSlug, filter)
  );

  const decide = async (sub: TPlusSubmission, action: "approve" | "reject" | "reopen", why = "") => {
    setBusy(sub.id);
    try {
      await plusWorklogService.decide(workspaceSlug, sub.id, action, why);
      await mutate();
      onChange?.();
      const titles = { approve: "Semaine validée", reject: "Semaine refusée", reopen: "Semaine rouverte" };
      setToast({ type: "success", title: titles[action], message: `${sub.user_name} · ${sub.project_name}` });
      setRejecting(null);
    } catch (error) {
      setToast({ type: "error", title: "Décision impossible", message: (error as Error).message });
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Filtrer les feuilles de temps">
        {FILTERS.map((f) => (
          <button
            key={f.key}
            type="button"
            role="tab"
            aria-selected={filter === f.key}
            onClick={() => setFilter(f.key)}
            className={cn(
              "rounded-md border px-3 py-1 text-body-xs-medium",
              filter === f.key
                ? "border-accent-strong bg-accent-subtle text-accent-primary"
                : "border-subtle bg-layer-1 text-secondary hover:bg-layer-transparent-hover"
            )}
          >
            {f.label}
          </button>
        ))}
      </div>

      {!data ? (
        <Loader className="flex flex-col gap-2">
          <Loader.Item height="64px" />
          <Loader.Item height="64px" />
        </Loader>
      ) : data.length === 0 ? (
        <div className="rounded-md border border-subtle bg-layer-1 px-4 py-10 text-center text-body-sm-regular text-tertiary">
          {filter === "submitted"
            ? "Aucune feuille de temps en attente dans les projets que vous administrez."
            : "Aucune feuille de temps."}
        </div>
      ) : (
        <ul className="flex flex-col gap-2">
          {data.map((sub) => (
            <li key={sub.id} className="rounded-md border border-subtle bg-layer-1">
              <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                <button
                  type="button"
                  className="flex min-w-0 flex-col text-left"
                  onClick={() => setExpanded(expanded === sub.id ? null : sub.id)}
                  aria-expanded={expanded === sub.id}
                  data-testid="plus-approval-toggle"
                >
                  <span className="text-body-sm-medium text-primary">
                    {sub.user_name} · {sub.project_name}
                  </span>
                  <span className="text-caption-md-regular text-tertiary">
                    {formatWeek(sub.week_start)} · {formatMinutes(sub.total_minutes, "0 min")}
                    {sub.status === "rejected" && sub.reason && ` · motif : ${sub.reason}`}
                  </span>
                </button>
                <div className="flex items-center gap-2">
                  <StatusBadge status={sub.status} />
                  {sub.status === "submitted" && (
                    <>
                      <Button
                        stretch="auto"
                        variant="secondary"
                        size="sm"
                        label="Refuser"
                        disabled={busy === sub.id}
                        onClick={() => {
                          setReason("");
                          setRejecting(sub);
                        }}
                      />
                      <Button
                        stretch="auto"
                        variant="primary"
                        size="sm"
                        label="Valider"
                        loading={busy === sub.id}
                        onClick={() => void decide(sub, "approve")}
                      />
                    </>
                  )}
                  {sub.status === "approved" && (
                    <Button
                      stretch="auto"
                      variant="ghost"
                      size="sm"
                      label="Rouvrir"
                      loading={busy === sub.id}
                      onClick={() => void decide(sub, "reopen")}
                    />
                  )}
                </div>
              </div>
              {expanded === sub.id && <SubmissionDetail workspaceSlug={workspaceSlug} submissionId={sub.id} />}
            </li>
          ))}
        </ul>
      )}

      <Dialog open={!!rejecting} onOpenChange={(open) => !open && setRejecting(null)}>
        <DialogContent size="xs">
          <DialogMain>
            <DialogHeader>
              <DialogHeading>
                <DialogTitle>Refuser la feuille de temps</DialogTitle>
              </DialogHeading>
            </DialogHeader>
            <DialogBody tabIndex={0}>
              <div className="flex flex-col gap-2">
                <span className="text-body-xs-regular text-secondary">
                  {rejecting &&
                    `${rejecting.user_name} · ${rejecting.project_name} · ${formatWeek(rejecting.week_start)}`}
                </span>
                <textarea
                  className={cn(inputClass, "min-h-24")}
                  placeholder="Motif du refus (obligatoire) : la personne le verra dans sa feuille de temps."
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  aria-label="Motif du refus"
                />
              </div>
            </DialogBody>
          </DialogMain>
          <DialogActions>
            <Button stretch="auto" variant="secondary" size="md" label="Annuler" onClick={() => setRejecting(null)} />
            <Button
              stretch="auto"
              variant="danger"
              size="md"
              label="Refuser"
              disabled={!reason.trim() || busy === rejecting?.id}
              loading={busy === rejecting?.id}
              onClick={() => rejecting && void decide(rejecting, "reject", reason)}
            />
          </DialogActions>
        </DialogContent>
      </Dialog>
    </div>
  );
});
