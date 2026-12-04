/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 11 : états, libellés, membres et cycles du projet, pour les listes de choix des règles.
 * À appeler depuis un composant observer.
 */

import { useEffect } from "react";
import { useCycle } from "@/hooks/store/use-cycle";
import { useLabel } from "@/hooks/store/use-label";
import { useMember } from "@/hooks/store/use-member";
import { useProjectState } from "@/hooks/store/use-project-state";

export type TOption = { id: string; name: string };

export type TProjectOptions = {
  states: TOption[];
  labels: TOption[];
  members: TOption[];
  cycles: TOption[];
};

export const useProjectOptions = (workspaceSlug: string, projectId: string): TProjectOptions => {
  const { getProjectStates, fetchProjectStates } = useProjectState();
  const { getProjectLabels, fetchProjectLabels } = useLabel();
  const {
    getUserDetails,
    project: { getProjectMemberIds, fetchProjectMembers },
  } = useMember();
  const { getProjectCycleIds, getCycleById, fetchAllCycles } = useCycle();

  useEffect(() => {
    if (!workspaceSlug || !projectId) return;
    void fetchProjectStates(workspaceSlug, projectId);
    void fetchProjectLabels(workspaceSlug, projectId);
    void fetchProjectMembers(workspaceSlug, projectId);
    void fetchAllCycles(workspaceSlug, projectId);
  }, [workspaceSlug, projectId, fetchProjectStates, fetchProjectLabels, fetchProjectMembers, fetchAllCycles]);

  return {
    states: (getProjectStates(projectId) ?? []).map((s) => ({ id: s.id, name: s.name })),
    labels: (getProjectLabels(projectId) ?? []).map((l) => ({ id: l.id, name: l.name })),
    members: (getProjectMemberIds(projectId, false) ?? []).map((id) => ({
      id,
      name: getUserDetails(id)?.display_name ?? id,
    })),
    cycles: (getProjectCycleIds(projectId) ?? [])
      .map((id) => getCycleById(id))
      .filter((c) => !!c)
      .map((c) => ({ id: c.id, name: c.name })),
  };
};

export const nameOf = (options: TOption[], id: unknown) => options.find((o) => o.id === id)?.name ?? "?";
