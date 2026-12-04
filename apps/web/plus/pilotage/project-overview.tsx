/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 1.12 : vue d'ensemble d'un projet (/<espace>/projects/<projet>/overview).
 * État, responsable, dates, avancement, cycle en cours, jalons, mises à jour, membres.
 */

import type { ReactNode } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import useSWR, { mutate as globalMutate } from "swr";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { PageHead } from "@/components/core/page-title";
import { useUserPermissions } from "@/hooks/store/user";
import { PlusMilestones, milestonesKey } from "./milestones";
import { pilotageKey, statesKey, usePlusProjectStates } from "./project-states";
import type { TPlusProjectOverview } from "./service";
import { plusPilotageService } from "./service";
import {
  MODULE_STATUS_LABELS,
  PlusCard,
  PlusProgressBar,
  PlusStateBadge,
  PlusUpdateStatusBadge,
  formatDate,
  inputClass,
} from "./ui";
import { PlusUpdatesFeed, updatesKey } from "./updates";

const ROLE_LABELS: Record<number, string> = { 20: "Administrateur", 15: "Membre", 5: "Invité" };

export const overviewKey = (projectId: string) => `PLUS_PROJECT_OVERVIEW_${projectId}`;

function Property(props: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3 py-1">
      <span className="text-body-xs-regular text-tertiary">{props.label}</span>
      <span className="flex min-w-0 items-center justify-end text-body-xs-medium text-primary">{props.children}</span>
    </div>
  );
}

function Initials(props: { name: string }) {
  return (
    <span className="grid size-6 shrink-0 place-items-center rounded-full bg-layer-3 text-caption-md-medium text-secondary">
      {props.name?.[0]?.toUpperCase() ?? "?"}
    </span>
  );
}

const ProjectProperties = observer(function ProjectProperties(props: {
  workspaceSlug: string;
  data: TPlusProjectOverview;
  isAdmin: boolean;
  onChanged: () => Promise<unknown>;
}) {
  const { workspaceSlug, data, isAdmin, onChanged } = props;
  const { data: states } = usePlusProjectStates(workspaceSlug);
  const { pilotage } = data;

  const save = async (changes: Record<string, string | null>) => {
    try {
      await plusPilotageService.updatePilotage(workspaceSlug, data.project.id, changes);
      await Promise.all([
        onChanged(),
        globalMutate(pilotageKey(workspaceSlug)),
        globalMutate(statesKey(workspaceSlug)),
      ]);
    } catch (error) {
      setToast({ type: "error", title: "Modification impossible", message: (error as Error).message });
    }
  };

  return (
    <PlusCard title="Propriétés">
      <div className="flex flex-col divide-y divide-subtle">
        <Property label="État">
          {isAdmin ? (
            <select
              className="rounded-md border border-subtle bg-layer-1 px-1 py-1 text-body-xs-regular"
              aria-label="État du projet"
              value={pilotage.state_id ?? ""}
              onChange={(e) => save({ state_id: e.target.value })}
            >
              {(states ?? []).map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          ) : (
            <PlusStateBadge state={pilotage.state} />
          )}
        </Property>
        <Property label="Santé">
          <PlusUpdateStatusBadge status={data.health} empty="Pas encore de mise à jour" />
        </Property>
        <Property label="Responsable">{data.lead?.display_name ?? "—"}</Property>
        <Property label="Début">
          {isAdmin ? (
            <input
              type="date"
              aria-label="Date de début"
              className={`${inputClass} w-36 py-1`}
              value={pilotage.start_date ?? ""}
              onChange={(e) => save({ start_date: e.target.value || null })}
            />
          ) : (
            formatDate(pilotage.start_date)
          )}
        </Property>
        <Property label="Date cible">
          {isAdmin ? (
            <input
              type="date"
              aria-label="Date cible"
              className={`${inputClass} w-36 py-1`}
              value={pilotage.target_date ?? ""}
              onChange={(e) => save({ target_date: e.target.value || null })}
            />
          ) : (
            formatDate(pilotage.target_date)
          )}
        </Property>
      </div>
    </PlusCard>
  );
});

export const PlusProjectOverview = observer(function PlusProjectOverview() {
  const { workspaceSlug, projectId } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const pid = projectId?.toString() ?? "";
  const { allowPermissions } = useUserPermissions();
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT, slug, pid);
  const isTeam = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.PROJECT,
    slug,
    pid
  );
  const { data, error, mutate } = useSWR(slug && pid && isTeam ? overviewKey(pid) : null, () =>
    plusPilotageService.projectOverview(slug, pid)
  );

  if (!isTeam)
    return (
      <p className="p-6 text-body-sm-regular text-tertiary">
        La vue d&apos;ensemble est réservée aux membres et administrateurs du projet.
      </p>
    );
  if (error) return <p className="p-6 text-body-sm-regular text-danger-primary">{(error as Error).message}</p>;
  if (!data)
    return (
      <Loader className="flex flex-col gap-4 p-6">
        <Loader.Item height="60px" />
        <Loader.Item height="200px" />
      </Loader>
    );

  const refreshAll = () => Promise.all([mutate(), globalMutate(milestonesKey(pid)), globalMutate(updatesKey(pid, {}))]);
  const { cycle, modules } = data;

  return (
    <>
      <PageHead title={`${data.project.name} — Vue d'ensemble`} />
      <div className="vertical-scrollbar scrollbar-md flex h-full w-full flex-col gap-6 overflow-y-auto p-6">
        <header className="flex flex-wrap items-center gap-3">
          <h1 className="text-h4-semibold text-primary">{data.project.name}</h1>
          <span className="text-body-sm-regular text-tertiary">{data.project.identifier}</span>
          <PlusStateBadge state={data.pilotage.state} />
          <PlusUpdateStatusBadge status={data.health} />
        </header>
        {data.project.description && (
          <p className="-mt-3 max-w-3xl text-body-sm-regular whitespace-pre-wrap text-secondary">
            {data.project.description}
          </p>
        )}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="flex flex-col gap-6 lg:col-span-2">
            <PlusCard
              title="Avancement des tâches"
              action={
                <Link
                  href={`/${slug}/projects/${pid}/issues`}
                  className="text-body-xs-medium text-secondary hover:underline"
                >
                  {data.progress.total} tâches
                </Link>
              }
            >
              <PlusProgressBar progress={data.progress} />
            </PlusCard>
            {cycle && (
              <PlusCard
                title={cycle.is_current ? "Cycle en cours" : "Prochain cycle"}
                action={
                  <Link
                    href={`/${slug}/projects/${pid}/cycles/${cycle.id}`}
                    className="text-body-xs-medium text-accent-primary hover:underline"
                  >
                    {cycle.name}
                  </Link>
                }
              >
                <span className="text-caption-md-regular text-tertiary">
                  Du {formatDate(cycle.start_date)} au {formatDate(cycle.end_date)}
                </span>
                <PlusProgressBar progress={cycle.progress} />
              </PlusCard>
            )}
            <PlusCard title="Jalons">
              <PlusMilestones workspaceSlug={slug} projectId={pid} canEdit={isTeam} onChanged={() => void mutate()} />
            </PlusCard>
            {data.pilotage.updates_enabled && (
              <PlusCard title="Mises à jour">
                <PlusUpdatesFeed
                  workspaceSlug={slug}
                  projectId={pid}
                  scope={{}}
                  canPost={isTeam}
                  onChanged={() => void mutate()}
                />
              </PlusCard>
            )}
          </div>
          <div className="flex flex-col gap-6">
            <ProjectProperties workspaceSlug={slug} data={data} isAdmin={isAdmin} onChanged={refreshAll} />
            {modules && (
              <PlusCard
                title="Modules"
                action={
                  <Link
                    href={`/${slug}/projects/${pid}/modules`}
                    className="text-body-xs-medium text-secondary hover:underline"
                  >
                    {modules.total}
                  </Link>
                }
              >
                {modules.total === 0 ? (
                  <p className="text-body-xs-regular text-tertiary">Aucun module.</p>
                ) : (
                  <ul className="flex flex-col gap-1">
                    {Object.entries(modules.by_status).map(([status, count]) => (
                      <li key={status} className="flex justify-between text-body-xs-regular text-secondary">
                        <span>{MODULE_STATUS_LABELS[status] ?? status}</span>
                        <span>{count}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </PlusCard>
            )}
            <PlusCard title={`Membres (${data.members.length})`}>
              <ul className="flex flex-col gap-2">
                {data.members.map((m) => (
                  <li key={m.id} className="flex items-center gap-2">
                    <Initials name={m.display_name} />
                    <span className="flex-1 truncate text-body-xs-medium text-primary">{m.display_name}</span>
                    <span className="text-caption-md-regular text-tertiary">{ROLE_LABELS[m.role] ?? ""}</span>
                  </li>
                ))}
              </ul>
            </PlusCard>
          </div>
        </div>
      </div>
    </>
  );
});
