/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 11 (3.5) : règles « quand / si / alors » (api/plus/automations/).
 * Le graphe complet (nœuds, liens, activités) est servi aux chemins du SDK (api/v2/.../automations/).
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

/** `key` : identifiant d'affichage côté front (ignoré par le serveur). */
export type TPlusNode = { handler_name: string; config: Record<string, unknown>; key?: string };

export type TPlusCondition = { field: string; operator: string; value: unknown; key?: string };

export type TPlusConditions = { match: "all" | "any"; conditions: TPlusCondition[] };

export type TPlusRule = {
  id: string;
  name: string;
  description: string;
  is_enabled: boolean;
  status: "draft" | "published" | "disabled";
  run_count: number;
  last_run_at: string | null;
  created_at: string;
  trigger: TPlusNode | null;
  conditions: TPlusConditions | null;
  actions: TPlusNode[];
  editable: boolean;
};

export type TPlusRuleDraft = {
  name: string;
  description: string;
  trigger: TPlusNode;
  conditions: TPlusConditions | null;
  actions: TPlusNode[];
  is_enabled: boolean;
};

export type TPlusCatalog = {
  triggers: { handler_name: string; label: string; events: string[] }[];
  conditions: { handler_name: string; label: string }[];
  actions: { handler_name: string; label: string }[];
  condition_fields: Record<string, string>;
  operators: string[];
  priorities: string[];
  state_groups: string[];
};

export type TPlusRunStatus = "running" | "succeeded" | "failed" | "skipped";

export type TPlusRun = {
  id: string;
  automation_id: string;
  automation_name: string;
  event_name: string;
  work_item_id: string | null;
  work_item: string;
  status: TPlusRunStatus;
  message: string;
  depth: number;
  actions_done: number;
  started_at: string;
  finished_at: string | null;
  steps: {
    verb: string;
    node_id: string | null;
    node_name: string;
    field: string;
    detail: string;
    created_at: string;
  }[];
};

const unwrapError = (err: { response?: { data?: { error?: string } } }): never => {
  throw new Error(err?.response?.data?.error ?? "Une erreur est survenue. Réessayez.");
};

const base = (workspaceSlug: string) => `/api/plus/automations/workspaces/${workspaceSlug}`;
const project = (workspaceSlug: string, projectId: string) => `${base(workspaceSlug)}/projects/${projectId}`;

export class PlusAutomationService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async catalog(workspaceSlug: string): Promise<TPlusCatalog> {
    return this.get(`${base(workspaceSlug)}/catalog/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async rules(workspaceSlug: string, projectId: string): Promise<TPlusRule[]> {
    return this.get(`${project(workspaceSlug, projectId)}/rules/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async save(workspaceSlug: string, projectId: string, draft: TPlusRuleDraft, ruleId?: string): Promise<TPlusRule> {
    const url = ruleId
      ? `${project(workspaceSlug, projectId)}/rules/${ruleId}/`
      : `${project(workspaceSlug, projectId)}/rules/`;
    const request = ruleId ? this.put(url, draft) : this.post(url, draft);
    return request.then((res) => res?.data).catch(unwrapError);
  }

  async setEnabled(workspaceSlug: string, projectId: string, ruleId: string, isEnabled: boolean): Promise<TPlusRule> {
    return this.post(`${project(workspaceSlug, projectId)}/rules/${ruleId}/status/`, { is_enabled: isEnabled })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async remove(workspaceSlug: string, projectId: string, ruleId: string): Promise<void> {
    return this.delete(`${project(workspaceSlug, projectId)}/rules/${ruleId}/`)
      .then(() => undefined)
      .catch(unwrapError);
  }

  async runs(workspaceSlug: string, projectId: string, ruleId?: string): Promise<TPlusRun[]> {
    return this.get(`${project(workspaceSlug, projectId)}/runs/`, {
      params: ruleId ? { automation_id: ruleId, limit: 30 } : { limit: 30 },
    })
      .then((res) => res?.data)
      .catch(unwrapError);
  }
}

export const plusAutomationService = new PlusAutomationService();

export const PRIORITY_LABELS: Record<string, string> = {
  urgent: "Urgente",
  high: "Haute",
  medium: "Moyenne",
  low: "Basse",
  none: "Aucune",
};

export const GROUP_LABELS: Record<string, string> = {
  backlog: "Backlog",
  unstarted: "À faire",
  started: "En cours",
  completed: "Terminé",
  cancelled: "Annulé",
  triage: "Triage",
};

export const OPERATOR_LABELS: Record<string, string> = {
  is: "est",
  is_not: "n'est pas",
  in: "est l'un de",
  not_in: "n'est aucun de",
  contains: "contient",
  not_contains: "ne contient pas",
  is_empty: "est vide",
  is_not_empty: "n'est pas vide",
};
