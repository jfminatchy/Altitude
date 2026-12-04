/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 12 (4.13, bases de données dans les pages) : appels à api/plus/pagedb/.
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TPlusColumnType =
  | "text"
  | "number"
  | "date"
  | "checkbox"
  | "select"
  | "multi_select"
  | "person"
  | "work_item"
  | "url";

export type TPlusOption = { id: string; label: string; color: string };

export type TPlusColumn = {
  id: string;
  name: string;
  type: TPlusColumnType;
  options: TPlusOption[];
  position: number;
  width: number | null;
};

export type TPlusValue = string | number | boolean | string[] | null;

export type TPlusRow = {
  id: string;
  position: number;
  values: Record<string, TPlusValue>;
  created_at: string;
  updated_at: string;
};

export type TPlusSort = { column: string; direction: "asc" | "desc" };
export type TPlusFilter = { column: string; operator: string; value?: TPlusValue };

export type TPlusView = {
  layout: "table" | "board";
  sorts: TPlusSort[];
  filters: TPlusFilter[];
  group_by: string | null;
};

export type TPlusPerson = { id: string; display_name: string; email: string; avatar_url: string | null };

export type TPlusWorkItemRef = {
  id: string;
  identifier: string;
  name: string;
  state: { name: string; group: string; color: string } | null;
  url?: string;
};

export type TPlusDatabase = {
  id: string;
  name: string;
  page: { id: string; name: string; url: string };
  view: TPlusView;
  columns: TPlusColumn[];
  rows: TPlusRow[];
  row_count: number;
  people: Record<string, TPlusPerson>;
  work_items: Record<string, TPlusWorkItemRef | null>;
  can_edit: boolean;
  updated_at: string;
};

export type TPlusDatabaseSummary = {
  id: string;
  name: string;
  column_count: number;
  row_count: number;
  in_page: boolean;
};

class PlusPageDbService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private base(workspaceSlug: string) {
    return `/api/plus/pagedb/workspaces/${workspaceSlug}`;
  }

  private db(workspaceSlug: string, databaseId: string) {
    return `${this.base(workspaceSlug)}/databases/${databaseId}`;
  }

  private async call<T>(promise: Promise<{ data: T }>): Promise<T> {
    try {
      return (await promise).data;
    } catch (error) {
      const data = (error as { response?: { data?: { error?: string } } })?.response?.data;
      throw new Error(data?.error ?? "Une erreur est survenue. Réessayez.", { cause: error });
    }
  }

  pageDatabases(workspaceSlug: string, pageId: string) {
    return this.call<TPlusDatabaseSummary[]>(this.get(`${this.base(workspaceSlug)}/pages/${pageId}/databases/`));
  }

  createDatabase(workspaceSlug: string, pageId: string, data: Record<string, unknown> = {}) {
    return this.call<TPlusDatabase>(this.post(`${this.base(workspaceSlug)}/pages/${pageId}/databases/`, data));
  }

  /** La base avec ses lignes : vue enregistrée, ou tri et filtres ponctuels (lecteurs). */
  database(workspaceSlug: string, databaseId: string, local?: { sorts: TPlusSort[]; filters: TPlusFilter[] }) {
    const params = local
      ? { sorts: JSON.stringify(local.sorts), filters: JSON.stringify(local.filters) }
      : { apply_view: "true" };
    return this.call<TPlusDatabase>(this.get(`${this.db(workspaceSlug, databaseId)}/`, { params }));
  }

  updateDatabase(workspaceSlug: string, databaseId: string, data: { name?: string; view?: Partial<TPlusView> }) {
    return this.call<TPlusDatabase>(this.patch(`${this.db(workspaceSlug, databaseId)}/`, data));
  }

  deleteDatabase(workspaceSlug: string, databaseId: string) {
    return this.call<void>(this.delete(`${this.db(workspaceSlug, databaseId)}/`));
  }

  duplicate(workspaceSlug: string, databaseId: string, pageId: string) {
    return this.call<TPlusDatabase>(this.post(`${this.db(workspaceSlug, databaseId)}/duplicate/`, { page_id: pageId }));
  }

  addColumn(workspaceSlug: string, databaseId: string, data: Partial<TPlusColumn>) {
    return this.call<TPlusColumn>(this.post(`${this.db(workspaceSlug, databaseId)}/columns/`, data));
  }

  updateColumn(
    workspaceSlug: string,
    databaseId: string,
    columnId: string,
    data: Partial<Omit<TPlusColumn, "options">> & { options?: Partial<TPlusOption>[] }
  ) {
    return this.call<TPlusColumn>(this.patch(`${this.db(workspaceSlug, databaseId)}/columns/${columnId}/`, data));
  }

  deleteColumn(workspaceSlug: string, databaseId: string, columnId: string) {
    return this.call<void>(this.delete(`${this.db(workspaceSlug, databaseId)}/columns/${columnId}/`));
  }

  addRow(workspaceSlug: string, databaseId: string, values: Record<string, TPlusValue> = {}) {
    return this.call<TPlusRow>(this.post(`${this.db(workspaceSlug, databaseId)}/rows/`, { values }));
  }

  updateRow(workspaceSlug: string, databaseId: string, rowId: string, values: Record<string, TPlusValue>) {
    return this.call<TPlusRow>(this.patch(`${this.db(workspaceSlug, databaseId)}/rows/${rowId}/`, { values }));
  }

  deleteRows(workspaceSlug: string, databaseId: string, ids: string[]) {
    return this.call<{ deleted: number }>(this.post(`${this.db(workspaceSlug, databaseId)}/rows/delete/`, { ids }));
  }

  importCsv(workspaceSlug: string, databaseId: string, csv: string) {
    return this.call<{ created_rows: number; created_columns: string[] }>(
      this.post(`${this.db(workspaceSlug, databaseId)}/import/`, { csv })
    );
  }

  exportUrl(workspaceSlug: string, databaseId: string) {
    return `${API_BASE_URL}${this.db(workspaceSlug, databaseId)}/export/?delimiter=%3B&apply_view=true`;
  }

  people(workspaceSlug: string, databaseId: string, search: string) {
    return this.call<TPlusPerson[]>(this.get(`${this.db(workspaceSlug, databaseId)}/people/`, { params: { search } }));
  }

  workItems(workspaceSlug: string, databaseId: string, search: string) {
    return this.call<TPlusWorkItemRef[]>(
      this.get(`${this.db(workspaceSlug, databaseId)}/work-items/`, { params: { search } })
    );
  }
}

export const plusPageDbService = new PlusPageDbService();
