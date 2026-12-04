/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 1.1 : cycles en cours de tous les projets de l'utilisateur.
 * Remplace l'écran de remplacement de la page « Cycles » de l'espace de travail.
 */

import { observer } from "mobx-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { Loader } from "@plane/blocks/skeleton";
import { ActiveCycleRoot } from "@/components/cycles/active-cycle/root";
import { useCycle } from "@/hooks/store/use-cycle";
import type { TPlusActiveCycle } from "./service";
import { plusCycleService } from "./service";

const ProjectActiveCycle = observer(function ProjectActiveCycle(props: {
  workspaceSlug: string;
  cycle: TPlusActiveCycle;
}) {
  const { workspaceSlug, cycle } = props;
  const { fetchActiveCycle, getCycleById } = useCycle();
  // ActiveCycleRoot lit le cycle dans le store : on le charge avec l'appel du projet.
  useSWR(`PLUS_PROJECT_ACTIVE_CYCLE_${cycle.project_id}`, () => fetchActiveCycle(workspaceSlug, cycle.project_id));

  return (
    <section className="flex flex-col rounded-lg border border-subtle bg-layer-1">
      <header className="flex items-center gap-2 border-b border-subtle px-4 py-3">
        <span className="text-caption-md-medium text-tertiary">{cycle.project_identifier}</span>
        <Link
          href={`/${workspaceSlug}/projects/${cycle.project_id}/cycles`}
          className="text-body-sm-medium text-primary hover:underline"
        >
          {cycle.project_name}
        </Link>
      </header>
      {getCycleById(cycle.id) ? (
        <ActiveCycleRoot
          workspaceSlug={workspaceSlug}
          projectId={cycle.project_id}
          cycleId={cycle.id}
          showHeader={false}
        />
      ) : (
        <Loader className="p-4">
          <Loader.Item height="120px" />
        </Loader>
      )}
    </section>
  );
});

export const PlusWorkspaceActiveCycles = observer(function PlusWorkspaceActiveCycles() {
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const { data, error, isLoading } = useSWR(slug ? `PLUS_WORKSPACE_ACTIVE_CYCLES_${slug}` : null, () =>
    plusCycleService.activeCycles(slug)
  );

  if (isLoading || (!data && !error)) {
    return (
      <Loader className="flex flex-col gap-4 p-6">
        <Loader.Item height="200px" />
        <Loader.Item height="200px" />
      </Loader>
    );
  }
  if (error) {
    return <p className="p-6 text-body-sm-regular text-danger-primary">{(error as Error).message}</p>;
  }
  if (!data || data.length === 0) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-2 p-6 text-center">
        <p className="text-body-md-medium text-primary">Aucun cycle en cours dans vos projets</p>
        <p className="text-body-sm-regular text-tertiary">
          Les cycles dont la période inclut aujourd&apos;hui apparaissent ici, projet par projet.
        </p>
      </div>
    );
  }
  return (
    <div className="vertical-scrollbar scrollbar-md flex h-full flex-col gap-6 overflow-y-auto p-6">
      {data.map((cycle) => (
        <ProjectActiveCycle key={cycle.id} workspaceSlug={slug} cycle={cycle} />
      ))}
    </div>
  );
});
