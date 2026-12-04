/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 4 (pilotage des projets) : appels à api/plus/pilotage/.
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TPlusStateGroup = "planned" | "started" | "paused" | "completed" | "cancelled";
export type TPlusUpdateStatus = "on_track" | "at_risk" | "off_track";

export type TPlusProjectState = {
  id: string;
  name: string;
  color: string;
  group: TPlusStateGroup;
  sequence: number;
  default: boolean;
  description: string;
  project_count?: number;
};

export type TPlusProjectPilotage = {
  project_id: string;
  state_id: string | null;
  state: TPlusProjectState | null;
  start_date: string | null;
  target_date: string | null;
  updates_enabled: boolean;
};

export type TPlusProgress = {
  backlog: number;
  unstarted: number;
  started: number;
  completed: number;
  cancelled: number;
  total: number;
  percent: number;
};

export type TPlusMilestone = {
  id: string;
  title: string;
  description: string;
  target_date: string | null;
  project: string;
  progress: TPlusProgress;
  is_overdue: boolean;
};

export type TPlusMilestoneWorkItem = {
  id: string;
  issue: string;
  milestone: string;
  name: string;
  sequence_id: number;
  project_identifier: string;
  state_group: string | null;
};

export type TPlusUserRef = { id: string; display_name: string } | null;

export type TPlusUpdate = {
  id: string;
  project: string;
  cycle: string | null;
  cycle_name: string | null;
  module: string | null;
  module_name: string | null;
  status: TPlusUpdateStatus;
  description: string;
  created_by: TPlusUserRef;
  created_at: string;
  edited_at: string | null;
  comment_count: number | null;
  can_edit: boolean;
  can_delete: boolean;
};

export type TPlusComment = {
  id: string;
  update: string;
  description: string;
  created_by: TPlusUserRef;
  created_at: string;
  can_delete: boolean;
};

export type TPlusCycleSummary = {
  id: string;
  name: string;
  start_date: string | null;
  end_date: string | null;
  is_current: boolean;
  progress: TPlusProgress;
};

export type TPlusProjectOverview = {
  project: { id: string; name: string; identifier: string; description: string; archived_at: string | null };
  lead: TPlusUserRef;
  pilotage: TPlusProjectPilotage;
  health: TPlusUpdateStatus | null;
  progress: TPlusProgress;
  cycle: TPlusCycleSummary | null;
  modules: { total: number; by_status: Record<string, number> } | null;
  milestones: TPlusMilestone[];
  latest_updates: TPlusUpdate[];
  members: { id: string; display_name: string; role: number }[];
};

export type TPlusModuleOverview = {
  module: {
    id: string;
    name: string;
    description: string;
    status: string;
    start_date: string | null;
    target_date: string | null;
    archived_at: string | null;
  };
  project: { id: string; name: string; identifier: string };
  lead: TPlusUserRef;
  member_ids: string[];
  progress: TPlusProgress;
  by_assignee: { id: string | null; display_name: string; total: number; completed: number }[];
  health: TPlusUpdateStatus | null;
  updates_enabled: boolean;
  latest_updates: TPlusUpdate[];
};

/** Portée d'un fil de mises à jour : le projet entier, un cycle ou un module. */
export type TPlusUpdateScope = { cycleId?: string; moduleId?: string; projectOnly?: boolean };

const root = (workspaceSlug: string) => `/api/plus/pilotage/workspaces/${workspaceSlug}`;
const project = (workspaceSlug: string, projectId: string) => `${root(workspaceSlug)}/projects/${projectId}`;

/** Le serveur renvoie { error: "message lisible" } : on le remonte tel quel. */
const unwrapError = (err: { response?: { data?: { error?: string } } }): never => {
  throw new Error(err?.response?.data?.error ?? "Une erreur est survenue. Réessayez.");
};

export class PlusPilotageService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private async call<T>(request: Promise<{ data?: T } | undefined>): Promise<T> {
    return request.then((res) => res?.data as T).catch(unwrapError);
  }

  // 1.15 États de projet
  states(workspaceSlug: string) {
    return this.call<TPlusProjectState[]>(this.get(`${root(workspaceSlug)}/project-states/`));
  }

  createState(workspaceSlug: string, data: Partial<TPlusProjectState>) {
    return this.call<TPlusProjectState>(this.post(`${root(workspaceSlug)}/project-states/`, data));
  }

  updateState(workspaceSlug: string, stateId: string, data: Partial<TPlusProjectState>) {
    return this.call<TPlusProjectState>(this.patch(`${root(workspaceSlug)}/project-states/${stateId}/`, data));
  }

  deleteState(workspaceSlug: string, stateId: string) {
    return this.call<void>(this.delete(`${root(workspaceSlug)}/project-states/${stateId}/`));
  }

  projectsPilotage(workspaceSlug: string) {
    return this.call<TPlusProjectPilotage[]>(this.get(`${root(workspaceSlug)}/projects-pilotage/`));
  }

  updatePilotage(
    workspaceSlug: string,
    projectId: string,
    data: Partial<{ state_id: string | null; start_date: string | null; target_date: string | null }>
  ) {
    return this.call<TPlusProjectPilotage>(this.patch(`${project(workspaceSlug, projectId)}/pilotage/`, data));
  }

  // 1.12 et 1.13 Vues d'ensemble
  projectOverview(workspaceSlug: string, projectId: string) {
    return this.call<TPlusProjectOverview>(this.get(`${project(workspaceSlug, projectId)}/overview/`));
  }

  moduleOverview(workspaceSlug: string, projectId: string, moduleId: string) {
    return this.call<TPlusModuleOverview>(
      this.get(`${project(workspaceSlug, projectId)}/modules/${moduleId}/overview/`)
    );
  }

  // 1.17 Jalons
  async milestones(workspaceSlug: string, projectId: string) {
    const page = await this.call<{ results: TPlusMilestone[] }>(
      this.get(`${project(workspaceSlug, projectId)}/milestones/`)
    );
    return page.results;
  }

  createMilestone(workspaceSlug: string, projectId: string, data: Partial<TPlusMilestone>) {
    return this.call<TPlusMilestone>(this.post(`${project(workspaceSlug, projectId)}/milestones/`, data));
  }

  updateMilestone(workspaceSlug: string, projectId: string, milestoneId: string, data: Partial<TPlusMilestone>) {
    return this.call<TPlusMilestone>(
      this.patch(`${project(workspaceSlug, projectId)}/milestones/${milestoneId}/`, data)
    );
  }

  deleteMilestone(workspaceSlug: string, projectId: string, milestoneId: string) {
    return this.call<void>(this.delete(`${project(workspaceSlug, projectId)}/milestones/${milestoneId}/`));
  }

  async milestoneWorkItems(workspaceSlug: string, projectId: string, milestoneId: string) {
    const page = await this.call<{ results: TPlusMilestoneWorkItem[] }>(
      this.get(`${project(workspaceSlug, projectId)}/milestones/${milestoneId}/work-items/`)
    );
    return page.results;
  }

  addMilestoneWorkItems(workspaceSlug: string, projectId: string, milestoneId: string, issueIds: string[]) {
    return this.call<TPlusMilestoneWorkItem[]>(
      this.post(`${project(workspaceSlug, projectId)}/milestones/${milestoneId}/work-items/`, { issues: issueIds })
    );
  }

  removeMilestoneWorkItems(workspaceSlug: string, projectId: string, milestoneId: string, issueIds: string[]) {
    return this.call<void>(
      this.delete(`${project(workspaceSlug, projectId)}/milestones/${milestoneId}/work-items/`, { issues: issueIds })
    );
  }

  // 1.16 Mises à jour
  updates(workspaceSlug: string, projectId: string, scope: TPlusUpdateScope) {
    const params: Record<string, string> = {};
    if (scope.cycleId) params.cycle_id = scope.cycleId;
    if (scope.moduleId) params.module_id = scope.moduleId;
    if (scope.projectOnly) params.scope = "project";
    return this.call<TPlusUpdate[]>(this.get(`${project(workspaceSlug, projectId)}/updates/`, { params }));
  }

  createUpdate(
    workspaceSlug: string,
    projectId: string,
    data: { status: TPlusUpdateStatus; description: string; cycle_id?: string; module_id?: string }
  ) {
    return this.call<TPlusUpdate>(this.post(`${project(workspaceSlug, projectId)}/updates/`, data));
  }

  editUpdate(
    workspaceSlug: string,
    projectId: string,
    updateId: string,
    data: Partial<{ status: TPlusUpdateStatus; description: string }>
  ) {
    return this.call<TPlusUpdate>(this.patch(`${project(workspaceSlug, projectId)}/updates/${updateId}/`, data));
  }

  deleteUpdate(workspaceSlug: string, projectId: string, updateId: string) {
    return this.call<void>(this.delete(`${project(workspaceSlug, projectId)}/updates/${updateId}/`));
  }

  comments(workspaceSlug: string, projectId: string, updateId: string) {
    return this.call<TPlusComment[]>(this.get(`${project(workspaceSlug, projectId)}/updates/${updateId}/comments/`));
  }

  addComment(workspaceSlug: string, projectId: string, updateId: string, description: string) {
    return this.call<TPlusComment>(
      this.post(`${project(workspaceSlug, projectId)}/updates/${updateId}/comments/`, { description })
    );
  }

  deleteComment(workspaceSlug: string, projectId: string, updateId: string, commentId: string) {
    return this.call<void>(
      this.delete(`${project(workspaceSlug, projectId)}/updates/${updateId}/comments/${commentId}/`)
    );
  }
}

export const plusPilotageService = new PlusPilotageService();
