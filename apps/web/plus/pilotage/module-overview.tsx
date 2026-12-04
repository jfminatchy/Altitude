/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 1.13 : vue d'ensemble d'un module (/<espace>/projects/<projet>/modules/<module>/overview).
 * Statut, responsable, membres, dates, avancement, tâches par personne, mises à jour du module.
 */

import type { ReactNode } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { Loader } from "@plane/blocks/skeleton";
import { PageHead } from "@/components/core/page-title";
import { useMember } from "@/hooks/store/use-member";
import { useUserPermissions } from "@/hooks/store/user";
import { plusPilotageService } from "./service";
import { MODULE_STATUS_LABELS, PlusCard, PlusProgressBar, PlusUpdateStatusBadge, formatDate } from "./ui";
import { PlusUpdatesFeed } from "./updates";

function Property(props: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3 py-1">
      <span className="text-body-xs-regular text-tertiary">{props.label}</span>
      <span className="text-body-xs-medium text-primary">{props.children}</span>
    </div>
  );
}

export const PlusModuleOverview = observer(function PlusModuleOverview() {
  const { workspaceSlug, projectId, moduleId } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const pid = projectId?.toString() ?? "";
  const mid = moduleId?.toString() ?? "";
  const { allowPermissions } = useUserPermissions();
  const { getUserDetails } = useMember();
  const isTeam = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.PROJECT,
    slug,
    pid
  );
  const { data, error, mutate } = useSWR(slug && pid && mid && isTeam ? `PLUS_MODULE_OVERVIEW_${mid}` : null, () =>
    plusPilotageService.moduleOverview(slug, pid, mid)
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

  const { module } = data;
  return (
    <>
      <PageHead title={`${module.name} — Vue d'ensemble`} />
      <div className="vertical-scrollbar scrollbar-md flex h-full w-full flex-col gap-6 overflow-y-auto p-6">
        <header className="flex flex-wrap items-center gap-3">
          <h1 className="text-h4-semibold text-primary">{module.name}</h1>
          <span className="rounded-full border border-subtle px-2 py-0.5 text-caption-md-medium text-secondary">
            {MODULE_STATUS_LABELS[module.status] ?? module.status}
          </span>
          <PlusUpdateStatusBadge status={data.health} />
          <Link
            href={`/${slug}/projects/${pid}/modules/${mid}`}
            className="ml-auto text-body-xs-medium text-accent-primary hover:underline"
          >
            Voir les tâches du module
          </Link>
        </header>
        {module.description && (
          <p className="-mt-3 max-w-3xl text-body-sm-regular whitespace-pre-wrap text-secondary">
            {module.description}
          </p>
        )}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="flex flex-col gap-6 lg:col-span-2">
            <PlusCard title={`Avancement (${data.progress.total} tâches)`}>
              <PlusProgressBar progress={data.progress} />
            </PlusCard>
            <PlusCard title="Tâches par personne">
              {data.by_assignee.length === 0 ? (
                <p className="text-body-xs-regular text-tertiary">Aucune tâche dans ce module.</p>
              ) : (
                <ul className="flex flex-col gap-2">
                  {data.by_assignee.map((p) => (
                    <li key={p.id ?? "none"} className="flex items-center gap-3">
                      <span className="w-40 truncate text-body-xs-medium text-primary">{p.display_name}</span>
                      <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-layer-3">
                        <span
                          className="block h-full rounded-full bg-success-primary"
                          style={{ width: `${p.total ? (100 * p.completed) / p.total : 0}%` }}
                        />
                      </span>
                      <span className="w-16 text-right text-caption-md-regular text-tertiary">
                        {p.completed}/{p.total}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </PlusCard>
            {data.updates_enabled && (
              <PlusCard title="Mises à jour du module">
                <PlusUpdatesFeed
                  workspaceSlug={slug}
                  projectId={pid}
                  scope={{ moduleId: mid }}
                  canPost={isTeam}
                  onChanged={() => void mutate()}
                />
              </PlusCard>
            )}
          </div>
          <div className="flex flex-col gap-6">
            <PlusCard title="Propriétés">
              <div className="flex flex-col divide-y divide-subtle">
                <Property label="Projet">{data.project.name}</Property>
                <Property label="Responsable">{data.lead?.display_name ?? "—"}</Property>
                <Property label="Début">{formatDate(module.start_date)}</Property>
                <Property label="Date cible">{formatDate(module.target_date)}</Property>
                <Property label="Santé">
                  <PlusUpdateStatusBadge status={data.health} empty="Pas encore de mise à jour" />
                </Property>
              </div>
            </PlusCard>
            <PlusCard title={`Membres (${data.member_ids.length})`}>
              {data.member_ids.length === 0 ? (
                <p className="text-body-xs-regular text-tertiary">Aucun membre désigné.</p>
              ) : (
                <ul className="flex flex-col gap-1">
                  {data.member_ids.map((id) => (
                    <li key={id} className="text-body-xs-medium text-primary">
                      {getUserDetails(id)?.display_name ?? "Membre"}
                    </li>
                  ))}
                </ul>
              )}
            </PlusCard>
          </div>
        </div>
      </div>
    </>
  );
});
