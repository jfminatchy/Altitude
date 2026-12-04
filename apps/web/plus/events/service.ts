/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 11 (6.10) : journal d'audit. La liste passe par la route du SDK
 * (api/v2/workspaces/<slug>/audit-logs/, pagination par curseur), les réglages par api/plus/events/.
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TPlusAuditLog = {
  id: string;
  actor_display_name: string | null;
  actor_email: string | null;
  actor_id: string | null;
  actor_type: "user" | "api_token" | "system" | "anonymous" | null;
  category: string;
  category_label: string;
  created_at: string;
  event_name: string;
  event_label: string;
  ip_address: string | null;
  metadata: {
    changed_fields?: string[];
    display?: Record<string, { old: string; new: string }>;
    identifier?: string;
    automation?: { id: string };
    [key: string]: unknown;
  };
  new_value: Record<string, unknown> | null;
  old_value: Record<string, unknown> | null;
  outcome: "success" | "failure";
  project_id: string | null;
  project_name: string | null;
  sequence_number: number;
  source: string;
  target_display_name: string | null;
  target_id: string | null;
  target_type: string | null;
  user_agent: string | null;
};

export type TPlusAuditPage = {
  data: TPlusAuditLog[];
  has_more: boolean;
  next_cursor: string | null;
};

export type TPlusAuditFilters = {
  category?: string;
  actor_id?: string;
  project_id?: string;
  event_name?: string;
  created_after?: string;
  created_before?: string;
  search?: string;
};

export type TPlusAuditFacets = {
  categories: { key: string; label: string }[];
  actors: { id: string; display_name: string; email: string }[];
  events: { key: string; label: string }[];
  field_labels: Record<string, string>;
};

export type TPlusAuditSettings = {
  retention_days: number;
  min_retention_days: number;
  max_retention_days: number;
  updated_at: string | null;
  oldest_event_at: string | null;
  event_count: number;
};

const unwrapError = (err: { response?: { data?: { error?: string; detail?: string } } }): never => {
  throw new Error(err?.response?.data?.error ?? err?.response?.data?.detail ?? "Une erreur est survenue. Réessayez.");
};

const clean = (filters: TPlusAuditFilters) =>
  Object.fromEntries(Object.entries(filters).filter(([, value]) => value !== undefined && value !== ""));

export class PlusAuditService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async list(workspaceSlug: string, filters: TPlusAuditFilters, cursor?: string | null): Promise<TPlusAuditPage> {
    const params: Record<string, string | number> = { ...clean(filters), paginate: "cursor", per_page: 50 };
    if (cursor) params.cursor = cursor;
    return this.get(`/api/v2/workspaces/${workspaceSlug}/audit-logs/`, { params })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async facets(workspaceSlug: string): Promise<TPlusAuditFacets> {
    return this.get(`/api/plus/events/workspaces/${workspaceSlug}/audit/facets/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async settings(workspaceSlug: string): Promise<TPlusAuditSettings> {
    return this.get(`/api/plus/events/workspaces/${workspaceSlug}/audit/settings/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async updateSettings(workspaceSlug: string, retentionDays: number): Promise<TPlusAuditSettings> {
    return this.patch(`/api/plus/events/workspaces/${workspaceSlug}/audit/settings/`, {
      retention_days: retentionDays,
    })
      .then((res) => res?.data)
      .catch(unwrapError);
  }
}

export const plusAuditService = new PlusAuditService();

export const cleanAuditFilters = clean;
