/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 5 (opérations sur les tâches) : appels à api/plus/bulk/.
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

/** Valeurs finales d'une tâche après modification (pour mettre à jour le magasin de Plane). */
export type TPlusBulkIssueState = {
  id: string;
  name: string;
  state_id: string | null;
  priority: string;
  start_date: string | null;
  target_date: string | null;
  estimate_point: string | null;
  parent_id: string | null;
  cycle_id: string | null;
  assignee_ids: string[];
  label_ids: string[];
  module_ids: string[];
  archived_at: string | null;
};

export type TPlusBulkRow = {
  index: number;
  id: string;
  result: "updated" | "unchanged" | "archived" | "deleted" | "failed";
  detail?: string;
  issue?: Partial<TPlusBulkIssueState>;
};

export type TPlusBulkResult = { results: TPlusBulkRow[]; succeeded: number; failed: number };

export type TPlusListField = "assignee_ids" | "label_ids" | "module_ids";

export type TPlusBulkChanges = {
  set?: Record<string, string | string[] | null>;
  add?: Partial<Record<TPlusListField, string[]>>;
  remove?: Partial<Record<TPlusListField, string[]>>;
};

export type TPlusDependencyIssue = {
  id: string;
  identifier: string;
  name: string;
  project_id: string;
  start_date: string | null;
  target_date: string | null;
  archived: boolean;
};

export type TPlusDependency = {
  id: string;
  relation_type: "blocked_by" | "start_before" | "finish_before";
  kind: "finish_to_start" | "start_to_start" | "finish_to_finish";
  predecessor: TPlusDependencyIssue;
  successor: TPlusDependencyIssue;
  conflict: boolean;
  message: string | null;
};

export type TPlusDependencyGraph = { dependencies: TPlusDependency[]; conflict_count: number };

const project = (workspaceSlug: string, projectId: string) =>
  `/api/plus/bulk/workspaces/${workspaceSlug}/projects/${projectId}`;

/** Le serveur renvoie { error: "message lisible" } : on le remonte tel quel. */
const unwrapError = (err: { response?: { data?: { error?: string } } }): never => {
  throw new Error(err?.response?.data?.error ?? "Une erreur est survenue. Réessayez.");
};

export class PlusBulkService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async update(
    workspaceSlug: string,
    projectId: string,
    issueIds: string[],
    changes: TPlusBulkChanges
  ): Promise<TPlusBulkResult> {
    return this.post(`${project(workspaceSlug, projectId)}/issues/bulk-update/`, { issue_ids: issueIds, ...changes })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async archive(workspaceSlug: string, projectId: string, issueIds: string[]): Promise<TPlusBulkResult> {
    return this.post(`${project(workspaceSlug, projectId)}/issues/bulk-archive/`, { issue_ids: issueIds })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async remove(workspaceSlug: string, projectId: string, issueIds: string[]): Promise<TPlusBulkResult> {
    return this.post(`${project(workspaceSlug, projectId)}/issues/bulk-delete/`, { issue_ids: issueIds })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async createDependency(
    workspaceSlug: string,
    projectId: string,
    issueId: string,
    relationType: "blocking" | "blocked_by" | "start_before" | "start_after" | "finish_before" | "finish_after",
    workItemIds: string[]
  ): Promise<TPlusDependencyGraph> {
    return this.post(`${project(workspaceSlug, projectId)}/issues/${issueId}/dependencies/`, {
      relation_type: relationType,
      work_item_ids: workItemIds,
    })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async removeDependency(workspaceSlug: string, projectId: string, issueId: string, relatedId: string): Promise<void> {
    return this.delete(`${project(workspaceSlug, projectId)}/issues/${issueId}/dependencies/${relatedId}/`)
      .then(() => undefined)
      .catch(unwrapError);
  }

  async dependencies(workspaceSlug: string, projectId: string): Promise<TPlusDependencyGraph> {
    return this.get(`${project(workspaceSlug, projectId)}/dependencies/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }
}

export const plusBulkService = new PlusBulkService();

/** Clé SWR du graphe des dépendances d'un projet (partagée par le Gantt et ses poignées). */
export const dependencyGraphKey = (workspaceSlug: string, projectId: string) =>
  `PLUS_DEPENDENCY_GRAPH_${workspaceSlug}_${projectId}`;
