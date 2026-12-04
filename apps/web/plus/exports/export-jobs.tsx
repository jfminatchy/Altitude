/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 3.6 : liste des exports demandés, rafraîchie tant qu'un export est en cours.
 * Générique : `kinds` limite la liste à certains types (ex. les exports de pages du lot 8).
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { cn } from "@plane/utils";
import type { TPlusExportJob, TPlusExportStatus } from "./service";
import { plusExportService } from "./service";

const STATUS: Record<TPlusExportStatus, { label: string; className: string }> = {
  queued: { label: "En file", className: "bg-layer-3 text-secondary" },
  processing: { label: "En cours", className: "bg-warning-subtle text-warning-primary" },
  completed: { label: "Prêt", className: "bg-success-subtle text-success-primary" },
  failed: { label: "Échec", className: "bg-danger-subtle text-danger-primary" },
  expired: { label: "Expiré", className: "bg-layer-3 text-tertiary" },
};

const DATE_TIME = new Intl.DateTimeFormat("fr-FR", { dateStyle: "short", timeStyle: "short" });

const size = (bytes: number) => (bytes < 1024 ? `${bytes} o` : `${Math.ceil(bytes / 1024)} Ko`);

export const jobsKey = (workspaceSlug: string) => `PLUS_EXPORT_JOBS_${workspaceSlug}`;

export const PlusExportJobs = observer(function PlusExportJobs(props: { workspaceSlug: string; kinds?: string[] }) {
  const { workspaceSlug, kinds } = props;
  const [downloading, setDownloading] = useState<string | null>(null);
  const { data } = useSWR(jobsKey(workspaceSlug), () => plusExportService.jobs(workspaceSlug), {
    refreshInterval: (jobs) => (jobs?.some((j) => j.status === "queued" || j.status === "processing") ? 2000 : 0),
  });

  const download = async (job: TPlusExportJob) => {
    setDownloading(job.id);
    try {
      const { url } = await plusExportService.downloadLink(workspaceSlug, job.id);
      window.open(url, "_blank", "noopener,noreferrer");
    } catch (error) {
      setToast({ type: "error", title: "Téléchargement impossible", message: (error as Error).message });
    } finally {
      setDownloading(null);
    }
  };

  if (!data)
    return (
      <Loader className="flex flex-col gap-2">
        <Loader.Item height="48px" />
      </Loader>
    );
  const jobs = kinds ? data.filter((j) => kinds.includes(j.kind)) : data;
  if (jobs.length === 0) return <p className="text-body-xs-regular text-tertiary">Aucun export pour l&apos;instant.</p>;

  return (
    <ul className="flex flex-col divide-y divide-subtle-1 rounded-md border border-subtle bg-layer-1">
      {jobs.map((job) => (
        <li key={job.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex min-w-0 flex-col">
            <span className="text-body-xs-medium text-primary">
              {job.kind_label} · {job.format.toUpperCase()}
            </span>
            <span className="text-caption-md-regular text-tertiary">
              Demandé le {DATE_TIME.format(new Date(job.created_at))}
              {job.status === "completed" &&
                ` · ${job.row_count} ${job.kind === "pages" ? "page(s)" : "lignes"} · ${size(job.file_size)}`}
              {job.status === "completed" &&
                job.expires_at &&
                ` · disponible jusqu'au ${DATE_TIME.format(new Date(job.expires_at))}`}
              {job.status === "failed" && job.error && ` · ${job.error}`}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <span className={cn("rounded-sm px-2 py-0.5 text-caption-md-medium", STATUS[job.status].className)}>
              {STATUS[job.status].label}
            </span>
            {job.status === "completed" && (
              <Button
                stretch="auto"
                variant="secondary"
                size="sm"
                label="Télécharger"
                loading={downloading === job.id}
                onClick={() => void download(job)}
              />
            )}
          </div>
        </li>
      ))}
    </ul>
  );
});
