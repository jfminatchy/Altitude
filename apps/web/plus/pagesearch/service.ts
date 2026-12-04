/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 8 : appels à api/plus/pagesearch/ (recherche, consultations, statistiques).
 * Les exports de pages passent par la file d'export du lot 3 (plus/exports/service.ts, type « pages »).
 */

import { API_BASE_URL } from "@plane/constants";
import type { TPage } from "@plane/types";
import { APIService } from "@/services/api.service";

export type TPlusHighlightPart = { text: string; match: boolean };

/** Une page dans une liste (recherche, statistiques). */
export type TPlusPageRef = {
  id: string;
  name: string;
  is_wiki: boolean;
  project_id: string | null;
  project_identifier: string | null;
  project_ids: string[];
  project_identifiers: string[];
  project__identifiers: string[];
  workspace__slug: string;
  access: number;
  archived_at: string | null;
  updated_at: string;
  owned_by_id: string;
  logo_props: TPage["logo_props"];
};

export type TPlusSearchHit = TPlusPageRef & {
  rank: number;
  headline: string;
  headline_parts: TPlusHighlightPart[];
  name_parts: TPlusHighlightPart[];
};

export type TPlusSearchResult = {
  query: string;
  count: number;
  limit: number;
  offset: number;
  results: TPlusSearchHit[];
};

export type TPlusSearchScope = "all" | "wiki" | "projects";

export type TPlusSearchParams = {
  q: string;
  scope?: TPlusSearchScope;
  project_id?: string;
  include_archived?: boolean;
  limit?: number;
  offset?: number;
};

export type TPlusStatsUser = {
  id: string;
  display_name: string;
  first_name: string;
  last_name: string;
  avatar_url: string;
};

export type TPlusDayCount = { date: string; views: number; readers: number };

export type TPlusPageStats = {
  page: TPlusPageRef;
  days: number;
  since: string;
  until: string;
  created_at: string;
  updated_at: string;
  owner: TPlusStatsUser | null;
  total_views: number;
  total_readers: number;
  period_views: number;
  period_readers: number;
  last_viewed_at: string | null;
  per_day: TPlusDayCount[];
  recent_views: { user: TPlusStatsUser; viewed_at: string }[];
  modifications: number;
  last_modified_at: string | null;
  contributors: {
    user: TPlusStatsUser | null;
    is_owner: boolean;
    modifications: number;
    last_modified_at: string | null;
  }[];
};

export type TPlusWorkspaceStats = {
  days: number;
  since: string;
  until: string;
  orphan_days: number;
  page_count: number;
  period_views: number;
  period_readers: number;
  per_day: TPlusDayCount[];
  most_read: (TPlusPageRef & { views: number; readers: number; last_viewed_at: string })[];
  orphan_count: number;
  orphans: (TPlusPageRef & { created_at: string; last_viewed_at: string | null })[];
};

const ws = (workspaceSlug: string) => `/api/plus/pagesearch/workspaces/${workspaceSlug}`;

const unwrapError = (err: { response?: { data?: { error?: string } } }): never => {
  throw new Error(err?.response?.data?.error ?? "Une erreur est survenue. Réessayez.");
};

export class PlusPageSearchService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async search(workspaceSlug: string, params: TPlusSearchParams): Promise<TPlusSearchResult> {
    return this.get(`${ws(workspaceSlug)}/search/`, { params })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async recordView(workspaceSlug: string, pageId: string): Promise<{ recorded: boolean }> {
    return this.post(`${ws(workspaceSlug)}/pages/${pageId}/view/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async pageStats(workspaceSlug: string, pageId: string, days: number): Promise<TPlusPageStats> {
    return this.get(`${ws(workspaceSlug)}/pages/${pageId}/stats/`, { params: { days } })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async workspaceStats(
    workspaceSlug: string,
    params: { days: number; orphan_days: number; scope?: TPlusSearchScope; project_id?: string }
  ): Promise<TPlusWorkspaceStats> {
    return this.get(`${ws(workspaceSlug)}/stats/`, { params })
      .then((res) => res?.data)
      .catch(unwrapError);
  }
}

export const plusPageSearchService = new PlusPageSearchService();

/** Lien d'ouverture d'une page : dans son projet, ou dans le wiki (pages du wiki, pages partagées). */
export const plusPageHref = (workspaceSlug: string, page: Pick<TPlusPageRef, "id" | "project_id">) =>
  page.project_id
    ? `/${workspaceSlug}/projects/${page.project_id}/pages/${page.id}`
    : `/${workspaceSlug}/wiki/${page.id}`;
