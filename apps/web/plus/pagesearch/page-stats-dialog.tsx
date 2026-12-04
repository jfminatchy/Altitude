/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.12 : statistiques d'une page (menu « … » > « Statistiques »).
 *
 * Lecteurs par jour, dernières consultations, contributeurs et nombre de modifications.
 * Une consultation = une personne qui ouvre la page un jour donné (au plus une par jour).
 */

import { useState } from "react";
import useSWR from "swr";
import { Avatar } from "@makeplane/propel/components/avatar";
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
import { cn, getFileURL, getPageName } from "@plane/utils";
import { PlusDayBars } from "./day-bars";
import { formatAgo, formatDateTime, plural, userName } from "./format";
import { plusPageSearchService } from "./service";

const PERIODS = [7, 30, 90] as const;

function Figure(props: { label: string; value: string | number; hint?: string }) {
  return (
    <div className="flex flex-col gap-0.5 rounded-md border border-subtle bg-layer-1 px-3 py-2">
      <span className="text-caption-md-regular text-tertiary">{props.label}</span>
      <span className="text-h5-semibold text-primary">{props.value}</span>
      {props.hint && <span className="text-caption-sm-regular text-tertiary">{props.hint}</span>}
    </div>
  );
}

function Person(props: { user: { display_name: string; avatar_url: string } | null; name: string }) {
  return (
    <span className="flex min-w-0 items-center gap-2">
      <Avatar
        alt={props.name}
        fallback={props.name[0]?.toUpperCase()}
        src={getFileURL(props.user?.avatar_url ?? "")}
        size="sm"
      />
      <span className="truncate text-body-xs-medium text-primary">{props.name}</span>
    </span>
  );
}

export function PlusPageStatsDialog(props: { workspaceSlug: string; pageId: string; onClose: () => void }) {
  const { workspaceSlug, pageId, onClose } = props;
  const [days, setDays] = useState<(typeof PERIODS)[number]>(30);
  const { data, error } = useSWR(`PLUS_PAGE_STATS_${pageId}_${days}`, () =>
    plusPageSearchService.pageStats(workspaceSlug, pageId, days)
  );

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent size="lg" aria-label="Statistiques de la page">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>Statistiques{data ? ` — ${getPageName(data.page.name)}` : ""}</DialogTitle>
            </DialogHeading>
          </DialogHeader>
          <DialogBody tabIndex={0}>
            {error ? (
              <p className="text-body-sm-regular text-danger-primary">{(error as Error).message}</p>
            ) : !data ? (
              <Loader className="flex flex-col gap-3">
                <Loader.Item height="72px" />
                <Loader.Item height="140px" />
              </Loader>
            ) : (
              <div className="flex flex-col gap-5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-body-xs-regular text-tertiary">
                    Créée le {formatDateTime(data.created_at)} par {userName(data.owner)}
                  </span>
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
                </div>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                  <Figure label={`Consultations (${days} j)`} value={data.period_views} />
                  <Figure label={`Lecteurs distincts (${days} j)`} value={data.period_readers} />
                  <Figure
                    label="Depuis toujours"
                    value={data.total_views}
                    hint={plural(data.total_readers, "lecteur")}
                  />
                  <Figure
                    label="Modifications"
                    value={data.modifications}
                    hint={data.last_modified_at ? `dernière ${formatAgo(data.last_modified_at)}` : undefined}
                  />
                </div>
                <section className="flex flex-col gap-2">
                  <h3 className="text-body-sm-semibold text-primary">Lecteurs par jour</h3>
                  <PlusDayBars days={data.per_day} />
                </section>
                <div className="grid gap-5 sm:grid-cols-2">
                  <section className="flex flex-col gap-2">
                    <h3 className="text-body-sm-semibold text-primary">Dernières consultations</h3>
                    {data.recent_views.length === 0 ? (
                      <p className="text-body-xs-regular text-placeholder">Personne n&apos;a encore ouvert la page.</p>
                    ) : (
                      <ul className="flex flex-col gap-2">
                        {data.recent_views.map((view) => (
                          <li
                            key={`${view.user.id}-${view.viewed_at}`}
                            className="flex items-center justify-between gap-2"
                          >
                            <Person user={view.user} name={userName(view.user)} />
                            <span className="shrink-0 text-caption-md-regular text-tertiary">
                              {formatAgo(view.viewed_at)}
                            </span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </section>
                  <section className="flex flex-col gap-2">
                    <h3 className="text-body-sm-semibold text-primary">Contributeurs</h3>
                    <ul className="flex flex-col gap-2">
                      {data.contributors.map((contributor) => (
                        <li key={contributor.user?.id ?? "ancien"} className="flex items-center justify-between gap-2">
                          <Person user={contributor.user} name={userName(contributor.user)} />
                          <span className="shrink-0 text-caption-md-regular text-tertiary">
                            {contributor.is_owner ? "auteur · " : ""}
                            {plural(contributor.modifications, "modification")}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </section>
                </div>
                <p className="text-caption-sm-regular text-tertiary">
                  Une consultation par personne et par jour. Une modification correspond à une session d&apos;écriture
                  enregistrée dans l&apos;historique des versions.
                </p>
              </div>
            )}
          </DialogBody>
        </DialogMain>
        <DialogActions>
          <Button stretch="auto" variant="secondary" size="lg" type="button" onClick={onClose} label="Fermer" />
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
}
