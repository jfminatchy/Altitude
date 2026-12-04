/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 3.6 : file d'export générique (api/plus/exports/). Réutilisée par d'autres lots.
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TPlusExportKind = { key: string; label: string; formats: string[]; description: string };

export type TPlusExportStatus = "queued" | "processing" | "completed" | "failed" | "expired";

export type TPlusExportJob = {
  id: string;
  kind: string;
  kind_label: string;
  format: string;
  params: Record<string, unknown>;
  status: TPlusExportStatus;
  error: string;
  file_name: string;
  file_size: number;
  row_count: number;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  expires_at: string | null;
};

const ws = (workspaceSlug: string) => `/api/plus/exports/workspaces/${workspaceSlug}`;

const unwrapError = (err: { response?: { data?: { error?: string } } }): never => {
  throw new Error(err?.response?.data?.error ?? "Une erreur est survenue. Réessayez.");
};

export class PlusExportService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async kinds(workspaceSlug: string): Promise<TPlusExportKind[]> {
    return this.get(`${ws(workspaceSlug)}/kinds/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async jobs(workspaceSlug: string, kind?: string): Promise<TPlusExportJob[]> {
    return this.get(`${ws(workspaceSlug)}/jobs/`, { params: kind ? { kind } : {} })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async create(
    workspaceSlug: string,
    data: { kind: string; format: string; params: Record<string, unknown> }
  ): Promise<TPlusExportJob> {
    return this.post(`${ws(workspaceSlug)}/jobs/`, data)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async downloadLink(workspaceSlug: string, jobId: string): Promise<{ url: string; file_name: string }> {
    return this.get(`${ws(workspaceSlug)}/jobs/${jobId}/download/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }
}

export const plusExportService = new PlusExportService();
