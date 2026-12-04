/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 9 : appels à api/plus/intake/ (formulaires publics, adresse e-mail, demandeur).
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TPlusPriority = "none" | "low" | "medium" | "high" | "urgent";
export type TPlusFieldType = "text" | "textarea" | "email" | "number" | "date" | "select";

export type TPlusFormField = {
  key?: string;
  label: string;
  type: TPlusFieldType;
  required: boolean;
  options?: string[];
};

export type TPlusIntakeForm = {
  id: string;
  project_id: string;
  name: string;
  description: string;
  token: string;
  public_path: string;
  is_active: boolean;
  is_available: boolean;
  ask_priority: boolean;
  default_priority: TPlusPriority;
  fields: TPlusFormField[];
  success_message: string;
  submission_count: number;
  last_submission_at: string | null;
};

export type TPlusEmailMessage = {
  id: string;
  sender: string;
  subject: string;
  status: "created" | "ignored" | "refused" | "error";
  status_label: string;
  reason: string;
  attachment_count: number;
  work_item_id: string | null;
  created_at: string;
};

export type TPlusEmailSettings = {
  project_id: string;
  is_enabled: boolean;
  tag: string;
  address: string | null;
  custom_address: string | null;
  addresses: string[];
  default_priority: TPlusPriority;
  mailbox_configured: boolean;
  base_address: string | null;
  intake_enabled: boolean;
  recent_messages: TPlusEmailMessage[];
};

export type TPlusRequester = {
  intake_issue_id: string;
  source: string;
  source_label: string;
  source_email: string | null;
  requester_name: string;
  form_name: string;
  fields: { key: string; label: string; value: string }[];
  customers: { id: string; name: string; request_id: string }[];
};

export const PRIORITY_LABELS: Record<TPlusPriority, string> = {
  none: "Aucune",
  low: "Basse",
  medium: "Moyenne",
  high: "Haute",
  urgent: "Urgente",
};

/** Le serveur renvoie { error: "message lisible" } : on le remonte tel quel. */
export const unwrapError = (err: { response?: { data?: { error?: string } } }): never => {
  throw new Error(err?.response?.data?.error ?? "Une erreur est survenue. Réessayez.");
};

/** Adresse complète du formulaire public (servi par l'API, même origine que le front en production). */
export const publicFormUrl = (form: TPlusIntakeForm) => {
  const base = API_BASE_URL || (typeof window !== "undefined" ? window.location.origin : "");
  return `${base.replace(/\/$/, "")}${form.public_path}`;
};

const project = (workspaceSlug: string, projectId: string) =>
  `/api/plus/intake/workspaces/${workspaceSlug}/projects/${projectId}`;

export class PlusIntakeService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async listForms(workspaceSlug: string, projectId: string): Promise<TPlusIntakeForm[]> {
    return this.get(`${project(workspaceSlug, projectId)}/forms/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async createForm(workspaceSlug: string, projectId: string, data: Partial<TPlusIntakeForm>): Promise<TPlusIntakeForm> {
    return this.post(`${project(workspaceSlug, projectId)}/forms/`, data)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async updateForm(
    workspaceSlug: string,
    projectId: string,
    formId: string,
    data: Partial<TPlusIntakeForm> & { regenerate_token?: boolean }
  ): Promise<TPlusIntakeForm> {
    return this.patch(`${project(workspaceSlug, projectId)}/forms/${formId}/`, data)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async deleteForm(workspaceSlug: string, projectId: string, formId: string): Promise<void> {
    return this.delete(`${project(workspaceSlug, projectId)}/forms/${formId}/`)
      .then(() => undefined)
      .catch(unwrapError);
  }

  async getEmail(workspaceSlug: string, projectId: string): Promise<TPlusEmailSettings> {
    return this.get(`${project(workspaceSlug, projectId)}/email/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async updateEmail(
    workspaceSlug: string,
    projectId: string,
    data: Partial<Pick<TPlusEmailSettings, "is_enabled" | "custom_address" | "default_priority">> & {
      regenerate_tag?: boolean;
    }
  ): Promise<TPlusEmailSettings> {
    return this.patch(`${project(workspaceSlug, projectId)}/email/`, data)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async pollEmail(
    workspaceSlug: string,
    projectId: string
  ): Promise<{ fetched: number; created: number; ignored: number; refused: number; errors: number }> {
    return this.post(`${project(workspaceSlug, projectId)}/email/poll/`, {})
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async requester(workspaceSlug: string, projectId: string, issueId: string): Promise<TPlusRequester> {
    return this.get(`${project(workspaceSlug, projectId)}/issues/${issueId}/requester/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }
}

export const plusIntakeService = new PlusIntakeService();
