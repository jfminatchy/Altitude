/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 2 (modèles et récurrence) : appels à api/plus/templates/.
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TPlusTemplateType = "work_item" | "page" | "project";

export type TPlusWorkItemData = {
  name?: string;
  description_html?: string;
  priority?: "urgent" | "high" | "medium" | "low" | "none";
  state?: string | null;
  labels?: string[];
  assignees?: string[];
  estimate_point?: string | null;
  modules?: string[];
  sub_work_items?: TPlusWorkItemData[];
};

export type TPlusPageData = {
  name?: string;
  description_html?: string;
  access?: 0 | 1;
};

export type TPlusProjectData = {
  network?: 0 | 2;
  timezone?: string;
  cycle_view?: boolean;
  module_view?: boolean;
  issue_views_view?: boolean;
  page_view?: boolean;
  intake_view?: boolean;
  guest_view_all_features?: boolean;
  states?: { name: string; group: string; color?: string; default?: boolean }[];
  labels?: { name: string; color?: string; parent?: string }[];
  modules?: { name: string; description?: string }[];
  work_items?: TPlusWorkItemData[];
  pages?: TPlusPageData[];
};

export type TPlusTemplate = {
  id: string;
  name: string;
  template_type: TPlusTemplateType;
  short_description: string;
  description_html: string;
  template_data: Record<string, unknown>;
  is_published: boolean;
  project: string | null;
  workspace: string;
  created_at: string;
  updated_at: string;
};

export type TPlusTemplatePayload = {
  name?: string;
  short_description?: string;
  template_type?: TPlusTemplateType;
  template_data?: Record<string, unknown>;
  is_published?: boolean;
};

export type TPlusCreatedWorkItem = {
  id: string;
  name: string;
  identifier: string;
  project_id: string;
  parent_id: string | null;
};

export type TPlusCreatedPage = { id: string; name: string; project_id: string };
export type TPlusCreatedProject = { id: string; name: string; identifier: string };

export type TPlusRecurrenceFrequency = "daily" | "weekly" | "monthly";

export type TPlusRecurrenceOccurrence = {
  date: string;
  status: "created" | "skipped";
  issue: string | null;
  issue_identifier: string | null;
  issue_name: string | null;
};

export type TPlusRecurrence = {
  id: string;
  project: string;
  template: string | null;
  template_data: TPlusWorkItemData;
  frequency: TPlusRecurrenceFrequency;
  interval: number;
  weekdays: number[];
  month_day: number | null;
  start_date: string;
  end_date: string | null;
  occurrence_limit: number | null;
  due_in_days: number | null;
  is_active: boolean;
  next_date: string | null;
  occurrences_count: number;
  summary: string;
  upcoming_dates: string[];
  last_occurrences: TPlusRecurrenceOccurrence[];
  created_issue_id?: string | null;
};

export type TPlusRecurrencePayload = Partial<
  Pick<
    TPlusRecurrence,
    | "template_data"
    | "frequency"
    | "interval"
    | "weekdays"
    | "month_day"
    | "start_date"
    | "end_date"
    | "occurrence_limit"
    | "due_in_days"
    | "is_active"
  >
> & { template_id?: string | null };

export type TPlusProjectFields = {
  name?: string;
  identifier?: string;
  description?: string;
  network?: number;
  logo_props?: unknown;
  cover_image_url?: string | null;
  project_lead?: string | null;
  timezone?: string;
};

/** Erreur du serveur : message en français, et les champs de Plane (ex. name: ["PROJECT_NAME_ALREADY_EXIST"]). */
export class PlusTemplateError extends Error {
  data: Record<string, unknown>;

  constructor(data: Record<string, unknown> | undefined) {
    const message = typeof data?.error === "string" ? data.error : firstFieldError(data);
    super(message ?? "Une erreur est survenue. Réessayez.");
    this.data = data ?? {};
  }
}

const firstFieldError = (data: Record<string, unknown> | undefined): string | undefined => {
  if (!data) return undefined;
  for (const [field, value] of Object.entries(data)) {
    const text = Array.isArray(value) ? value[0] : value;
    if (typeof text === "string") return `${field} : ${text}`;
  }
  return undefined;
};

const unwrapError = (err: { response?: { data?: Record<string, unknown> } }): never => {
  throw new PlusTemplateError(err?.response?.data);
};

const ws = (workspaceSlug: string) => `/api/plus/templates/workspaces/${workspaceSlug}`;
const project = (workspaceSlug: string, projectId: string) => `${ws(workspaceSlug)}/projects/${projectId}`;

export class PlusTemplateService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  // --- Modèles --------------------------------------------------------------------------

  async listWorkspaceTemplates(
    workspaceSlug: string,
    type?: TPlusTemplateType,
    includeProjects = false
  ): Promise<TPlusTemplate[]> {
    return this.get(`${ws(workspaceSlug)}/templates/`, {
      params: { ...(type ? { type } : {}), ...(includeProjects ? { include_projects: 1 } : {}) },
    })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async listProjectTemplates(
    workspaceSlug: string,
    projectId: string,
    type?: TPlusTemplateType,
    includeWorkspace = true
  ): Promise<TPlusTemplate[]> {
    return this.get(`${project(workspaceSlug, projectId)}/templates/`, {
      params: { ...(type ? { type } : {}), ...(includeWorkspace ? { include_workspace: 1 } : {}) },
    })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async getTemplate(workspaceSlug: string, projectId: string | null, templateId: string): Promise<TPlusTemplate> {
    const base = projectId ? project(workspaceSlug, projectId) : ws(workspaceSlug);
    return this.get(`${base}/templates/${templateId}/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async createTemplate(
    workspaceSlug: string,
    projectId: string | null,
    data: TPlusTemplatePayload
  ): Promise<TPlusTemplate> {
    const base = projectId ? project(workspaceSlug, projectId) : ws(workspaceSlug);
    return this.post(`${base}/templates/`, data)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async updateTemplate(
    workspaceSlug: string,
    projectId: string | null,
    templateId: string,
    data: TPlusTemplatePayload
  ): Promise<TPlusTemplate> {
    const base = projectId ? project(workspaceSlug, projectId) : ws(workspaceSlug);
    return this.patch(`${base}/templates/${templateId}/`, data)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async deleteTemplate(workspaceSlug: string, projectId: string | null, templateId: string): Promise<void> {
    const base = projectId ? project(workspaceSlug, projectId) : ws(workspaceSlug);
    return this.delete(`${base}/templates/${templateId}/`)
      .then(() => undefined)
      .catch(unwrapError);
  }

  // --- Créer depuis un modèle -----------------------------------------------------------

  async useWorkItemTemplate(
    workspaceSlug: string,
    projectId: string,
    templateId: string,
    name?: string
  ): Promise<TPlusCreatedWorkItem> {
    return this.post(`${project(workspaceSlug, projectId)}/templates/${templateId}/use/`, name ? { name } : {})
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async usePageTemplate(
    workspaceSlug: string,
    projectId: string,
    templateId: string,
    name?: string
  ): Promise<TPlusCreatedPage> {
    return this.post(`${project(workspaceSlug, projectId)}/templates/${templateId}/use/`, name ? { name } : {})
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async createProjectFromTemplate(
    workspaceSlug: string,
    templateId: string,
    data: TPlusProjectFields
  ): Promise<TPlusCreatedProject> {
    return this.post(`${ws(workspaceSlug)}/templates/${templateId}/use/`, data)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async createSubWorkItems(
    workspaceSlug: string,
    projectId: string,
    templateId: string,
    parentId: string
  ): Promise<TPlusCreatedWorkItem[]> {
    return this.post(`${project(workspaceSlug, projectId)}/templates/${templateId}/sub-work-items/`, {
      parent_id: parentId,
    })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  // --- Enregistrer comme modèle ---------------------------------------------------------

  async saveWorkItemAsTemplate(
    workspaceSlug: string,
    projectId: string,
    issueId: string,
    name?: string
  ): Promise<TPlusTemplate> {
    return this.post(`${project(workspaceSlug, projectId)}/work-items/${issueId}/save-as-template/`, { name })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async savePageAsTemplate(
    workspaceSlug: string,
    projectId: string,
    pageId: string,
    name?: string
  ): Promise<TPlusTemplate> {
    return this.post(`${project(workspaceSlug, projectId)}/pages/${pageId}/save-as-template/`, { name })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async saveProjectAsTemplate(
    workspaceSlug: string,
    projectId: string,
    name: string,
    includeWorkItems: boolean
  ): Promise<TPlusTemplate> {
    return this.post(`${project(workspaceSlug, projectId)}/save-as-template/`, {
      name,
      include_work_items: includeWorkItems,
    })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  // --- Tâches récurrentes ---------------------------------------------------------------

  async listRecurrences(workspaceSlug: string, projectId: string): Promise<TPlusRecurrence[]> {
    return this.get(`${project(workspaceSlug, projectId)}/recurrences/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async createRecurrence(
    workspaceSlug: string,
    projectId: string,
    data: TPlusRecurrencePayload
  ): Promise<TPlusRecurrence> {
    return this.post(`${project(workspaceSlug, projectId)}/recurrences/`, data)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async updateRecurrence(
    workspaceSlug: string,
    projectId: string,
    recurrenceId: string,
    data: TPlusRecurrencePayload
  ): Promise<TPlusRecurrence> {
    return this.patch(`${project(workspaceSlug, projectId)}/recurrences/${recurrenceId}/`, data)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async deleteRecurrence(workspaceSlug: string, projectId: string, recurrenceId: string): Promise<void> {
    return this.delete(`${project(workspaceSlug, projectId)}/recurrences/${recurrenceId}/`)
      .then(() => undefined)
      .catch(unwrapError);
  }
}

export const plusTemplateService = new PlusTemplateService();
