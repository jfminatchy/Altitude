/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 1 (cycles) : appels à api/plus/cycles/.
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TPlusActiveCycle = {
  id: string;
  name: string;
  project_id: string;
  project_name: string;
  project_identifier: string;
  start_date: string;
  end_date: string;
};

export type TPlusCycleSettings = {
  auto_transfer: boolean;
  auto_transfer_since: string | null;
  auto_schedule: boolean;
  cycle_duration_days: number;
  gap_days: number;
  upcoming_count: number;
  name_template: string;
  updated_at: string | null;
  created_cycle_ids?: string[];
};

export type TPlusCycleDay = {
  date: string;
  backlog: number;
  unstarted: number;
  started: number;
  completed: number;
  cancelled: number;
  total: number;
};

export type TPlusCycleDailyProgress = {
  cycle_id: string;
  start_date: string | null;
  end_date: string | null;
  days: TPlusCycleDay[];
};

export type TPlusCycleStopResult = {
  id: string;
  start_date: string;
  end_date: string;
  transfer: { target_cycle: string | null; transferred_count: number } | null;
};

const project = (workspaceSlug: string, projectId: string) =>
  `/api/plus/cycles/workspaces/${workspaceSlug}/projects/${projectId}`;

/** Le serveur renvoie { error: "message lisible" } : on le remonte tel quel. */
const unwrapError = (err: { response?: { data?: { error?: string } } }): never => {
  throw new Error(err?.response?.data?.error ?? "Une erreur est survenue. Réessayez.");
};

export class PlusCycleService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async activeCycles(workspaceSlug: string): Promise<TPlusActiveCycle[]> {
    return this.get(`/api/plus/cycles/workspaces/${workspaceSlug}/active-cycles/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async getSettings(workspaceSlug: string, projectId: string): Promise<TPlusCycleSettings> {
    return this.get(`${project(workspaceSlug, projectId)}/settings/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async updateSettings(
    workspaceSlug: string,
    projectId: string,
    data: Partial<TPlusCycleSettings>
  ): Promise<TPlusCycleSettings> {
    return this.patch(`${project(workspaceSlug, projectId)}/settings/`, data)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async startCycle(workspaceSlug: string, projectId: string, cycleId: string): Promise<void> {
    return this.post(`${project(workspaceSlug, projectId)}/cycles/${cycleId}/start/`)
      .then(() => undefined)
      .catch(unwrapError);
  }

  async stopCycle(
    workspaceSlug: string,
    projectId: string,
    cycleId: string,
    transferToCycleId: string | null
  ): Promise<TPlusCycleStopResult> {
    return this.post(`${project(workspaceSlug, projectId)}/cycles/${cycleId}/stop/`, {
      transfer_to_cycle_id: transferToCycleId,
    })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async dailyProgress(workspaceSlug: string, projectId: string, cycleId: string): Promise<TPlusCycleDailyProgress> {
    return this.get(`${project(workspaceSlug, projectId)}/cycles/${cycleId}/daily-progress/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }
}

export const plusCycleService = new PlusCycleService();
