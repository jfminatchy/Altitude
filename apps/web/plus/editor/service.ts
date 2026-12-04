/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 7 (éditeur de pages) : appels à api/plus/editor/.
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TPlusVersionDiffOp = "equal" | "added" | "removed" | "changed";

export type TPlusVersionDiffBlock = {
  op: TPlusVersionDiffOp;
  kind: string;
  text: string;
  old_text?: string;
  segments?: { op: "equal" | "added" | "removed"; text: string }[];
};

export type TPlusVersionDiff = {
  blocks: TPlusVersionDiffBlock[];
  stats: { added: number; removed: number; changed: number };
  identical: boolean;
};

export type TPlusVersionRestore = {
  id: string;
  page: string;
  version: string | null;
  version_saved_at: string;
  before_version: string | null;
  after_version: string | null;
};

export type TPlusWorkItemSummary = {
  id: string;
  name: string;
  sequence_id: number;
  project_id: string;
  project_identifier: string;
  identifier: string;
  workspace_slug: string;
  priority: "urgent" | "high" | "medium" | "low" | "none";
  state: { id: string; name: string; group: string; color: string } | null;
  assignees: { id: string; display_name: string; avatar_url: string | null }[];
  archived: boolean;
  url: string;
};

export type TPlusLinkedPage = {
  id: string;
  name: string;
  is_wiki: boolean;
  archived_at: string | null;
  url: string;
  sources: ("embed" | "manual")[];
  manual_link_id: string | null;
};

export type TPlusDiagram = {
  id: string;
  page: string;
  title: string;
  previous: string | null;
  image_url: string;
  xml?: string;
  created_at: string;
};

class PlusEditorService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private base(workspaceSlug: string) {
    return `/api/plus/editor/workspaces/${workspaceSlug}`;
  }

  private async request<T>(promise: Promise<{ data: T }>): Promise<T> {
    try {
      return (await promise).data;
    } catch (error) {
      const data = (error as { response?: { data?: { error?: string } } })?.response?.data;
      throw new Error(data?.error ?? "Une erreur est survenue. Réessayez.");
    }
  }

  config(workspaceSlug: string) {
    return this.request<{ drawio_url: string }>(this.get(`${this.base(workspaceSlug)}/config/`));
  }

  // 4.4 Versions
  compareVersion(workspaceSlug: string, pageId: string, versionId: string) {
    return this.request<TPlusVersionDiff>(
      this.get(`${this.base(workspaceSlug)}/pages/${pageId}/versions/${versionId}/compare/`)
    );
  }

  restoreVersion(workspaceSlug: string, pageId: string, versionId: string) {
    return this.request<TPlusVersionRestore>(
      this.post(`${this.base(workspaceSlug)}/pages/${pageId}/versions/${versionId}/restore/`, {})
    );
  }

  // 4.5 Tâches dans les pages
  searchWorkItems(workspaceSlug: string, search: string) {
    return this.request<TPlusWorkItemSummary[]>(
      this.get(`${this.base(workspaceSlug)}/work-items/search/`, { params: { search } })
    );
  }

  workItemSummary(workspaceSlug: string, issueId: string) {
    return this.request<TPlusWorkItemSummary>(this.get(`${this.base(workspaceSlug)}/work-items/${issueId}/summary/`));
  }

  workItemPages(workspaceSlug: string, issueId: string) {
    return this.request<TPlusLinkedPage[]>(this.get(`${this.base(workspaceSlug)}/work-items/${issueId}/pages/`));
  }

  // 7.8 Diagrammes
  diagram(workspaceSlug: string, diagramId: string) {
    return this.request<TPlusDiagram>(this.get(`${this.base(workspaceSlug)}/diagrams/${diagramId}/`));
  }

  saveDiagram(
    workspaceSlug: string,
    pageId: string,
    data: { xml: string; svg: string; title?: string; previous_id?: string | null }
  ) {
    return this.request<TPlusDiagram>(this.post(`${this.base(workspaceSlug)}/pages/${pageId}/diagrams/`, data));
  }

  diagramImageUrl(workspaceSlug: string, diagramId: string) {
    return `${API_BASE_URL}${this.base(workspaceSlug)}/diagrams/${diagramId}/image/`;
  }
}

export const plusEditorService = new PlusEditorService();
