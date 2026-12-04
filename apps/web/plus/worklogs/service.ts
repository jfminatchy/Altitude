/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 3 (temps passé) : appels à api/plus/worklogs/.
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TPlusWorklog = {
  id: string;
  issue_id: string;
  project_id: string;
  logged_by: string;
  logged_by_name: string;
  date: string;
  duration: number;
  description: string;
  created_at: string;
  locked: boolean;
  can_edit: boolean;
};

export type TPlusIssueWorklogs = {
  issue_id: string;
  total: number;
  can_log: boolean;
  is_admin: boolean;
  today: string;
  logs: TPlusWorklog[];
};

export type TPlusSubmissionStatus = "draft" | "submitted" | "approved" | "rejected";

export type TPlusSubmissionHistory = {
  action: "submit" | "withdraw" | "approve" | "reject" | "reopen";
  action_label: string;
  actor_id: string | null;
  actor_name: string;
  reason: string;
  total_minutes: number;
  created_at: string;
};

export type TPlusSubmission = {
  id: string;
  project_id: string;
  project_name: string;
  project_identifier: string;
  user_id: string;
  user_name: string;
  week_start: string;
  status: TPlusSubmissionStatus;
  status_label: string;
  total_minutes: number;
  submitted_at: string | null;
  decided_at: string | null;
  decided_by: string | null;
  decided_by_name: string;
  reason: string;
  history?: TPlusSubmissionHistory[];
  logs?: {
    id: string;
    date: string;
    duration: number;
    description: string;
    issue_id: string;
    issue_name: string;
    issue_identifier: string;
  }[];
  current_total_minutes?: number;
};

export type TPlusTimesheetRow = {
  issue_id: string;
  issue_name: string;
  sequence_id: number;
  project_id: string;
  project_identifier: string;
  minutes: number[];
  total: number;
};

export type TPlusTimesheet = {
  week_start: string;
  days: string[];
  user_id: string;
  user_name: string;
  rows: TPlusTimesheetRow[];
  day_totals: number[];
  total: number;
  projects: {
    project_id: string;
    project_name: string;
    project_identifier: string;
    total: number;
    submission: TPlusSubmission | null;
  }[];
};

export type TPlusProjectTimesheet = {
  project_id: string;
  project_name: string;
  week_start: string;
  days: string[];
  rows: { user_id: string; user_name: string; minutes: number[]; total: number; submission: TPlusSubmission | null }[];
  day_totals: number[];
  total: number;
};

export type TPlusTimeAccess = {
  projects: { id: string; name: string; identifier: string; is_admin: boolean }[];
  pending_approvals: number;
};

const ws = (workspaceSlug: string) => `/api/plus/worklogs/workspaces/${workspaceSlug}`;

/** Le serveur renvoie { error: "message lisible" } : on le remonte tel quel. */
export const unwrapError = (err: { response?: { data?: { error?: string } } }): never => {
  throw new Error(err?.response?.data?.error ?? "Une erreur est survenue. Réessayez.");
};

export class PlusWorklogService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async issueWorklogs(workspaceSlug: string, projectId: string, issueId: string): Promise<TPlusIssueWorklogs> {
    return this.get(`${ws(workspaceSlug)}/projects/${projectId}/issues/${issueId}/worklogs/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async createWorklog(
    workspaceSlug: string,
    projectId: string,
    issueId: string,
    data: { duration: number; date: string; description: string; logged_by?: string }
  ): Promise<TPlusWorklog> {
    return this.post(`${ws(workspaceSlug)}/projects/${projectId}/issues/${issueId}/worklogs/`, data)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async updateWorklog(
    workspaceSlug: string,
    projectId: string,
    issueId: string,
    worklogId: string,
    data: Partial<{ duration: number; date: string; description: string }>
  ): Promise<TPlusWorklog> {
    return this.patch(`${ws(workspaceSlug)}/projects/${projectId}/issues/${issueId}/worklogs/${worklogId}/`, data)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async deleteWorklog(workspaceSlug: string, projectId: string, issueId: string, worklogId: string): Promise<void> {
    return this.delete(`${ws(workspaceSlug)}/projects/${projectId}/issues/${issueId}/worklogs/${worklogId}/`)
      .then(() => undefined)
      .catch(unwrapError);
  }

  async access(workspaceSlug: string): Promise<TPlusTimeAccess> {
    return this.get(`${ws(workspaceSlug)}/access/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async timesheet(workspaceSlug: string, week: string, userId?: string): Promise<TPlusTimesheet> {
    return this.get(`${ws(workspaceSlug)}/timesheet/`, { params: { week, ...(userId ? { user: userId } : {}) } })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async projectTimesheet(workspaceSlug: string, projectId: string, week: string): Promise<TPlusProjectTimesheet> {
    return this.get(`${ws(workspaceSlug)}/projects/${projectId}/timesheet/`, { params: { week } })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async submitWeek(workspaceSlug: string, week: string, projectId?: string): Promise<TPlusSubmission[]> {
    return this.post(`${ws(workspaceSlug)}/timesheet/submit/`, { week, project_id: projectId })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async withdrawWeek(workspaceSlug: string, week: string, projectId?: string): Promise<TPlusSubmission[]> {
    return this.post(`${ws(workspaceSlug)}/timesheet/withdraw/`, { week, project_id: projectId })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async approvals(workspaceSlug: string, status: string): Promise<TPlusSubmission[]> {
    return this.get(`${ws(workspaceSlug)}/approvals/`, { params: { status } })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async submission(workspaceSlug: string, submissionId: string): Promise<TPlusSubmission> {
    return this.get(`${ws(workspaceSlug)}/submissions/${submissionId}/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async decide(
    workspaceSlug: string,
    submissionId: string,
    action: "approve" | "reject" | "reopen",
    reason = ""
  ): Promise<TPlusSubmission> {
    return this.post(`${ws(workspaceSlug)}/submissions/${submissionId}/${action}/`, { reason })
      .then((res) => res?.data)
      .catch(unwrapError);
  }
}

export const plusWorklogService = new PlusWorklogService();
