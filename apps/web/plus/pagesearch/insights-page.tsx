/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.12 et 4.11 : statistiques des pages de l'espace et exports (/<espace>/wiki/insights).
 *
 * Pages les plus lues, pages orphelines (aucune consultation depuis N jours), lecteurs par jour ;
 * puis export du wiki, d'une collection ou de toutes les pages d'un projet.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { Loader } from "@plane/blocks/skeleton";
import { cn, getPageName } from "@plane/utils";
import { PageHead } from "@/components/core/page-title";
import { EPageStoreType, usePageStore } from "@/hooks/store";
import { useProject } from "@/hooks/store/use-project";
import { useWorkspace } from "@/hooks/store/use-workspace";
import { PlusExportJobs } from "@/plus/exports/export-jobs";
import { PlusDayBars } from "./day-bars";
import type { TPlusPageExportFormat, TPlusPageExportScope } from "./export-dialog";
import { PlusFormatPicker, requestPageExport } from "./export-dialog";
import { formatAgo, formatDate, plural } from "./format";
import type { TPlusPageRef } from "./service";
import { plusPageHref, plusPageSearchService } from "./service";

const PERIODS = [7, 30, 90];
const ORPHAN_PERIODS = [30, 90, 180, 365];

const selectClass = "rounded-md border border-subtle bg-layer-1 px-2 py-1 text-body-xs-regular text-secondary";

function PageLink(props: { slug: string; page: TPlusPageRef }) {
  const { slug, page } = props;
  return (
    <Link href={plusPageHref(slug, page)} className="flex min-w-0 items-center gap-2 hover:underline">
      <span className="truncate text-body-xs-medium text-primary">{getPageName(page.name)}</span>
      <span className="shrink-0 rounded-sm bg-layer-3 px-1.5 py-0.5 text-caption-sm-medium text-secondary">
        {page.is_wiki ? "Wiki" : (page.project_identifier ?? "Projet")}
      </span>
    </Link>
  );
}

function Figure(props: { label: string; value: number }) {
  return (
    <div className="flex flex-col gap-0.5 rounded-md border border-subtle bg-layer-1 px-3 py-2">
      <span className="text-caption-md-regular text-tertiary">{props.label}</span>
      <span className="text-h5-semibold text-primary">{props.value}</span>
    </div>
  );
}

const scopeOf = (value: string): TPlusPageExportScope => {
  if (value.startsWith("collection:")) return { scope: "collection", collection_id: value.slice(11) };
  if (value.startsWith("project:")) return { scope: "project", project_id: value.slice(8) };
  return { scope: "wiki" };
};

function ExportSection(props: { slug: string }) {
  const { slug } = props;
  const { collections } = usePageStore(EPageStoreType.WORKSPACE);
  const { joinedProjectIds, getProjectById } = useProject();
  const [target, setTarget] = useState("wiki");
  const [format, setFormat] = useState<TPlusPageExportFormat>("md");
  const [isSubmitting, setIsSubmitting] = useState(false);

  const submit = async () => {
    setIsSubmitting(true);
    await requestPageExport(slug, scopeOf(target), format);
    setIsSubmitting(false);
  };

  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <h2 className="text-h6-semibold text-primary">Exporter des pages</h2>
        <p className="text-body-xs-regular text-tertiary">
          Une archive zip : un fichier par page, les sous-pages dans le dossier de leur page parente, et un sommaire.
          Une page seule s&apos;exporte depuis son menu « … ».
        </p>
      </div>
      <div className="flex flex-col gap-3 rounded-md border border-subtle bg-layer-1 p-4">
        <label className="flex flex-col gap-1 text-body-xs-medium text-secondary">
          Pages à exporter
          <select value={target} onChange={(e) => setTarget(e.target.value)} className={selectClass}>
            <option value="wiki">Tout le wiki</option>
            {collections.length > 0 && (
              <optgroup label="Collections du wiki">
                {collections.map((collection) => (
                  <option key={collection.id} value={`collection:${collection.id}`}>
                    {collection.name}
                  </option>
                ))}
              </optgroup>
            )}
            {joinedProjectIds.length > 0 && (
              <optgroup label="Toutes les pages d'un projet">
                {joinedProjectIds.map((id) => (
                  <option key={id} value={`project:${id}`}>
                    {getProjectById(id)?.name}
                  </option>
                ))}
              </optgroup>
            )}
          </select>
        </label>
        <PlusFormatPicker value={format} onChange={setFormat} />
        <div>
          <Button
            stretch="auto"
            variant="primary"
            size="sm"
            label="Exporter"
            loading={isSubmitting}
            onClick={() => void submit()}
          />
        </div>
      </div>
      <PlusExportJobs workspaceSlug={slug} kinds={["pages"]} />
    </section>
  );
}

export const PlusPageInsights = observer(function PlusPageInsights() {
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const { currentWorkspace } = useWorkspace();
  const [days, setDays] = useState(30);
  const [orphanDays, setOrphanDays] = useState(90);
  const { data, error } = useSWR(slug ? ["PLUS_PAGE_INSIGHTS", slug, days, orphanDays] : null, () =>
    plusPageSearchService.workspaceStats(slug, { days, orphan_days: orphanDays })
  );

  return (
    <div className="h-full overflow-y-auto">
      <PageHead title={currentWorkspace?.name ? `${currentWorkspace.name} - Statistiques des pages` : undefined} />
      <div className="mx-auto flex max-w-4xl flex-col gap-8 px-6 py-8">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div className="flex flex-col gap-1">
            <h1 className="text-h4-semibold text-primary">Statistiques des pages</h1>
            <p className="max-w-xl text-body-sm-regular text-secondary">
              Les pages du wiki et de vos projets que vous pouvez lire. Une consultation = une personne qui ouvre une
              page un jour donné.
            </p>
          </div>
          <div className="flex gap-1" role="group" aria-label="Période">
            {PERIODS.map((period) => (
              <button
                key={period}
                type="button"
                aria-pressed={days === period}
                onClick={() => setDays(period)}
                className={cn(
                  "rounded-md px-2 py-1 text-caption-md-medium text-secondary hover:bg-layer-transparent-hover",
                  { "bg-layer-transparent-active text-primary": days === period }
                )}
              >
                {period} jours
              </button>
            ))}
          </div>
        </header>

        {error ? (
          <p className="text-body-sm-regular text-danger-primary">{(error as Error).message}</p>
        ) : !data ? (
          <Loader className="flex flex-col gap-3">
            <Loader.Item height="72px" />
            <Loader.Item height="160px" />
          </Loader>
        ) : (
          <>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              <Figure label="Pages" value={data.page_count} />
              <Figure label={`Consultations (${days} j)`} value={data.period_views} />
              <Figure label={`Lecteurs distincts (${days} j)`} value={data.period_readers} />
              <Figure label="Pages orphelines" value={data.orphan_count} />
            </div>
            <section className="flex flex-col gap-2">
              <h2 className="text-h6-semibold text-primary">Lecteurs par jour</h2>
              <PlusDayBars days={data.per_day} height={100} label="lecteur" />
            </section>
            <div className="grid gap-8 md:grid-cols-2">
              <section className="flex flex-col gap-2">
                <h2 className="text-h6-semibold text-primary">Pages les plus lues</h2>
                {data.most_read.length === 0 ? (
                  <p className="text-body-xs-regular text-placeholder">Aucune consultation sur la période.</p>
                ) : (
                  <ol className="flex flex-col divide-y divide-subtle-1 rounded-md border border-subtle bg-layer-1">
                    {data.most_read.map((page, index) => (
                      <li key={page.id} className="flex items-center gap-3 px-3 py-2">
                        <span className="w-4 shrink-0 text-caption-md-medium text-tertiary">{index + 1}</span>
                        <div className="min-w-0 flex-1">
                          <PageLink slug={slug} page={page} />
                        </div>
                        <span className="shrink-0 text-caption-md-regular text-tertiary">
                          {plural(page.views, "consultation")} · {plural(page.readers, "lecteur")}
                        </span>
                      </li>
                    ))}
                  </ol>
                )}
              </section>
              <section className="flex flex-col gap-2">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="text-h6-semibold text-primary">Pages orphelines</h2>
                  <label className="flex items-center gap-1 text-caption-md-regular text-tertiary">
                    Sans lecture depuis
                    <select
                      value={orphanDays}
                      onChange={(e) => setOrphanDays(Number(e.target.value))}
                      className={selectClass}
                    >
                      {ORPHAN_PERIODS.map((value) => (
                        <option key={value} value={value}>
                          {value} jours
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                {data.orphans.length === 0 ? (
                  <p className="text-body-xs-regular text-placeholder">Toutes les pages ont été lues récemment.</p>
                ) : (
                  <ul className="flex flex-col divide-y divide-subtle-1 rounded-md border border-subtle bg-layer-1">
                    {data.orphans.map((page) => (
                      <li key={page.id} className="flex items-center gap-3 px-3 py-2">
                        <div className="min-w-0 flex-1">
                          <PageLink slug={slug} page={page} />
                        </div>
                        <span className="shrink-0 text-caption-md-regular text-tertiary">
                          {page.last_viewed_at
                            ? `lue ${formatAgo(page.last_viewed_at)}`
                            : `jamais lue · créée le ${formatDate(page.created_at)}`}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
                {data.orphan_count > data.orphans.length && (
                  <p className="text-caption-md-regular text-tertiary">
                    … et {data.orphan_count - data.orphans.length} autre(s).
                  </p>
                )}
              </section>
            </div>
          </>
        )}

        <ExportSection slug={slug} />
      </div>
    </div>
  );
});
