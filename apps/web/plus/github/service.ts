/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 11 (7.4) : intégration GitHub (api/plus/github/).
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TPlusGithubRepository = {
  id: string;
  project_id: string;
  repository: string;
  html_url: string;
  webhook_path: string;
  webhook_secret: string;
  has_token: boolean;
  api_url: string;
  merged_state_id: string | null;
  is_active: boolean;
  last_delivery_at: string | null;
  reference_count: number;
  created_at: string;
};

export type TPlusGithubDelivery = {
  id: string;
  delivery_id: string;
  event: string;
  action: string;
  status: "processed" | "ignored" | "error";
  message: string;
  linked: number;
  received_at: string;
};

export type TPlusGithubReference = {
  id: string;
  repository: string;
  kind: "commit" | "branch" | "pull_request";
  ref: string;
  title: string;
  url: string;
  state: string;
  author: string;
  extra: { draft?: boolean; branch?: string; head?: string; base?: string };
  updated_at: string;
};

const unwrapError = (err: { response?: { data?: { error?: string } } }): never => {
  throw new Error(err?.response?.data?.error ?? "Une erreur est survenue. Réessayez.");
};

const project = (workspaceSlug: string, projectId: string) =>
  `/api/plus/github/workspaces/${workspaceSlug}/projects/${projectId}`;

export class PlusGithubService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async repositories(workspaceSlug: string, projectId: string): Promise<TPlusGithubRepository[]> {
    return this.get(`${project(workspaceSlug, projectId)}/repositories/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async link(
    workspaceSlug: string,
    projectId: string,
    data: { repository: string; merged_state_id: string | null; token?: string; api_url?: string }
  ): Promise<TPlusGithubRepository> {
    return this.post(`${project(workspaceSlug, projectId)}/repositories/`, data)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async update(
    workspaceSlug: string,
    projectId: string,
    repositoryId: string,
    data: Partial<{ merged_state_id: string | null; is_active: boolean; token: string; regenerate_secret: boolean }>
  ): Promise<TPlusGithubRepository> {
    return this.patch(`${project(workspaceSlug, projectId)}/repositories/${repositoryId}/`, data)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async unlink(workspaceSlug: string, projectId: string, repositoryId: string): Promise<void> {
    return this.delete(`${project(workspaceSlug, projectId)}/repositories/${repositoryId}/`)
      .then(() => undefined)
      .catch(unwrapError);
  }

  async check(
    workspaceSlug: string,
    projectId: string,
    repositoryId: string
  ): Promise<{ ok: boolean; message: string; default_branch?: string }> {
    return this.post(`${project(workspaceSlug, projectId)}/repositories/${repositoryId}/check/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async deliveries(workspaceSlug: string, projectId: string, repositoryId: string): Promise<TPlusGithubDelivery[]> {
    return this.get(`${project(workspaceSlug, projectId)}/repositories/${repositoryId}/deliveries/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async workItem(
    workspaceSlug: string,
    projectId: string,
    issueId: string
  ): Promise<{ repository_linked: boolean; references: TPlusGithubReference[] }> {
    return this.get(`${project(workspaceSlug, projectId)}/work-items/${issueId}/github/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }
}

export const plusGithubService = new PlusGithubService();
