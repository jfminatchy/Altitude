/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 10 : appels à api/plus/portfolio/ (équipes, initiatives, tableaux de bord, versions).
 * Les mêmes vues servent les chemins du SDK v1 et v2 (outils MCP officiels).
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TPlusProgress = {
  backlog: number;
  unstarted: number;
  started: number;
  completed: number;
  cancelled: number;
  total: number;
  percent: number;
};

export type TPlusFeatures = { teams: boolean; initiatives: boolean; releases: boolean; dashboards: boolean };

export type TPlusProjectRow = {
  id: string;
  name: string;
  identifier: string;
  logo_props: Record<string, unknown>;
  progress: TPlusProgress;
};

export type TPlusIssueRow = {
  id: string;
  name: string;
  sequence_id: number;
  project_id: string;
  project_identifier: string;
  state_name: string | null;
  state_group: string | null;
  state_color: string | null;
  priority: string;
  target_date: string | null;
  is_overdue: boolean;
  labels?: string[];
};

export type TPlusTeam = {
  id: string;
  name: string;
  description_html: string;
  description_stripped: string;
  lead_id: string | null;
  member_ids: string[];
  project_ids: string[];
  logo_props: Record<string, unknown>;
  created_at: string;
};

export type TPlusTeamOverview = {
  teamspace: TPlusTeam;
  can_manage: boolean;
  projects: TPlusProjectRow[];
  progress: TPlusProgress;
  cycles: {
    id: string;
    name: string;
    project_id: string;
    project_name: string;
    start_date: string | null;
    end_date: string | null;
    progress: TPlusProgress;
  }[];
  workload: {
    member_id: string;
    display_name: string;
    avatar_url: string;
    open: number;
    started: number;
    overdue: number;
    completed_30d: number;
  }[];
  work_items: TPlusIssueRow[];
  overdue_count: number;
};

export type TPlusInitiativeState = "DRAFT" | "PLANNED" | "ACTIVE" | "COMPLETED" | "CLOSED";
export type TPlusUpdateStatus = "on_track" | "at_risk" | "off_track";

export type TPlusInitiative = {
  id: string;
  name: string;
  description_html: string;
  description_stripped: string;
  start_date: string | null;
  end_date: string | null;
  state: TPlusInitiativeState;
  lead_id: string | null;
  label_ids: string[];
  project_ids: string[];
  work_item_ids: string[];
  created_by_id: string | null;
  progress?: TPlusProgress;
};

export type TPlusLabel = { id: string; name: string; color: string; sort_order: number };

export type TPlusInitiativeUpdate = {
  id: string;
  status: TPlusUpdateStatus;
  description: string;
  created_by_id: string | null;
  author_name: string;
  created_at: string;
  edited_at: string | null;
};

export type TPlusInitiativeOverview = {
  initiative: TPlusInitiative;
  labels: TPlusLabel[];
  progress: TPlusProgress;
  projects: TPlusProjectRow[];
  work_items: TPlusIssueRow[];
  health: TPlusUpdateStatus | null;
  latest_update: TPlusInitiativeUpdate | null;
};

export type TPlusDashboard = {
  id: string;
  name: string;
  access: number;
  owned_by_id: string | null;
  project_ids: string[];
  teamspace_id: string | null;
  shared_member_ids: string[];
  filters: Record<string, unknown>;
  pql_filters: { stripped?: string };
  can_edit: boolean;
  updated_at: string;
};

export type TPlusWidget = {
  id: string;
  name: string;
  chart_type: string;
  chart_model: string;
  config: Record<string, unknown>;
  x_axis_property: string;
  x_axis_date_grouping: string;
  y_axis_metric: string;
  group_by: string;
  width: number;
  height: number;
  x_axis_coord: number;
  y_axis_coord: number;
  filters: Record<string, unknown>;
  pql_filters: { stripped?: string };
  last_used_filter: string;
};

export type TPlusWidgetType = { chart_type: string; name: string; chart_models: string[]; available: boolean };

export type TPlusChartBucket = { key: string; name: string; count: number; [group: string]: string | number };

export type TPlusChart = {
  data: unknown;
  schema?: {
    x_axis?: Record<string, { name: string; color?: string }>;
    group?: Record<string, { name: string; color?: string }>;
  };
  group_keys?: string[];
  value?: number;
  percent?: number;
  total_count?: number;
  total_pages?: number;
  page?: number;
  next_page?: number | null;
  prev_page?: number | null;
  total_minutes?: number;
  days?: number;
};

export type TPlusChartResult = {
  widget_id: string;
  chart_type: string;
  status: number;
  chart: TPlusChart | null;
  error: { error?: string } | null;
};

export type TPlusReleaseStatus = "unreleased" | "released" | "cancelled";

export type TPlusRelease = {
  id: string;
  name: string;
  status: TPlusReleaseStatus;
  description_html: string;
  release_date: string | null;
  target_date: string | null;
  is_latest: boolean;
  is_prerelease: boolean;
  lead_id: string | null;
  tag_id: string | null;
  tag_version: string | null;
  label_ids: string[];
  project_ids: string[];
  work_item_count: number;
  progress?: TPlusProgress;
};

export type TPlusReleaseTag = {
  id: string;
  version: string;
  git_tag: string;
  commit_hash: string;
  description: string;
};

export type TPlusReleaseChanges = {
  release_id: string;
  progress: TPlusProgress;
  projects: TPlusProjectRow[];
  work_items: TPlusIssueRow[];
};

export type TPlusChangelog = { description_html: string; updated_at: string | null };

export type TPlusReleaseComment = {
  id: string;
  comment_html: string;
  author_name: string;
  created_by_id: string | null;
  created_at: string;
  is_resolved: boolean;
  parent_id: string | null;
};

export type TPlusReleaseLink = { id: string; title: string; url: string; created_by_id: string | null };

const ws = (workspaceSlug: string) => `/api/plus/portfolio/workspaces/${workspaceSlug}`;

/** Le serveur renvoie { error: "message lisible" } : on le remonte tel quel. */
const unwrapError = (err: { response?: { data?: { error?: string } } }): never => {
  throw new Error(err?.response?.data?.error ?? "Une erreur est survenue. Réessayez.");
};

export class PlusPortfolioService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private async read<T>(url: string, params: Record<string, unknown> = {}): Promise<T> {
    return this.get(url, { params })
      .then((res) => res?.data as T)
      .catch(unwrapError);
  }

  private async send<T>(method: "post" | "patch", url: string, data: object = {}): Promise<T> {
    return this[method](url, data)
      .then((res) => res?.data as T)
      .catch(unwrapError);
  }

  private async remove(url: string, data?: object): Promise<void> {
    return this.delete(url, data)
      .then(() => undefined)
      .catch(unwrapError);
  }

  features = (slug: string) => this.read<TPlusFeatures>(`${ws(slug)}/features/`);

  // 2.7 Équipes
  teams = (slug: string) => this.read<TPlusTeam[]>(`${ws(slug)}/teamspaces/`);
  team = (slug: string, id: string) => this.read<TPlusTeamOverview>(`${ws(slug)}/teamspaces/${id}/overview/`);
  createTeam = (slug: string, data: Partial<TPlusTeam>) =>
    this.send<TPlusTeam>("post", `${ws(slug)}/teamspaces/`, data);
  updateTeam = (slug: string, id: string, data: Partial<TPlusTeam>) =>
    this.send<TPlusTeam>("patch", `${ws(slug)}/teamspaces/${id}/`, data);
  deleteTeam = (slug: string, id: string) => this.remove(`${ws(slug)}/teamspaces/${id}/`);

  // 1.19 Initiatives
  initiatives = (slug: string) => this.read<TPlusInitiative[]>(`${ws(slug)}/initiatives/`);
  initiative = (slug: string, id: string) =>
    this.read<TPlusInitiativeOverview>(`${ws(slug)}/initiatives/${id}/overview/`);
  createInitiative = (slug: string, data: Partial<TPlusInitiative>) =>
    this.send<TPlusInitiative>("post", `${ws(slug)}/initiatives/`, data);
  updateInitiative = (slug: string, id: string, data: Partial<TPlusInitiative>) =>
    this.send<TPlusInitiative>("patch", `${ws(slug)}/initiatives/${id}/`, data);
  deleteInitiative = (slug: string, id: string) => this.remove(`${ws(slug)}/initiatives/${id}/`);
  initiativeLink = (
    slug: string,
    id: string,
    kind: "projects" | "work-items" | "labels",
    add: string[],
    remove: string[]
  ) =>
    this.send<{ added: string[]; removed: string[] }>("post", `${ws(slug)}/initiatives/${id}/${kind}/`, {
      add,
      remove,
    });
  initiativeLabels = (slug: string) => this.read<TPlusLabel[]>(`${ws(slug)}/initiatives/labels/`);
  createInitiativeLabel = (slug: string, data: { name: string; color: string }) =>
    this.send<TPlusLabel>("post", `${ws(slug)}/initiatives/labels/`, data);
  initiativeUpdates = (slug: string, id: string) =>
    this.read<TPlusInitiativeUpdate[]>(`${ws(slug)}/initiatives/${id}/updates/`);
  postInitiativeUpdate = (slug: string, id: string, data: { status: TPlusUpdateStatus; description: string }) =>
    this.send<TPlusInitiativeUpdate>("post", `${ws(slug)}/initiatives/${id}/updates/`, data);
  deleteInitiativeUpdate = (slug: string, id: string, updateId: string) =>
    this.remove(`${ws(slug)}/initiatives/${id}/updates/${updateId}/`);

  // 2.8 Tableaux de bord
  dashboards = (slug: string) => this.read<TPlusDashboard[]>(`${ws(slug)}/dashboards/`);
  dashboard = (slug: string, id: string) => this.read<TPlusDashboard>(`${ws(slug)}/dashboards/${id}/`);
  createDashboard = (slug: string, data: Partial<TPlusDashboard>) =>
    this.send<TPlusDashboard>("post", `${ws(slug)}/dashboards/`, data);
  updateDashboard = (slug: string, id: string, data: Partial<TPlusDashboard>) =>
    this.send<TPlusDashboard>("patch", `${ws(slug)}/dashboards/${id}/`, data);
  copyDashboard = (slug: string, id: string) => this.send<TPlusDashboard>("post", `${ws(slug)}/dashboards/${id}/copy/`);
  deleteDashboard = (slug: string, id: string) => this.remove(`${ws(slug)}/dashboards/${id}/`);
  widgetTypes = (slug: string) =>
    this.read<{ data: TPlusWidgetType[] }>(`${ws(slug)}/dashboards/widget-types/`).then((r) => r.data);
  widgets = (slug: string, id: string) => this.read<TPlusWidget[]>(`${ws(slug)}/dashboards/${id}/widgets/`);
  charts = (slug: string, id: string) =>
    this.read<{ data: TPlusChartResult[] }>(`${ws(slug)}/dashboards/${id}/widgets/charts/`).then((r) => r.data);
  chart = (slug: string, id: string, widgetId: string, page: number) =>
    this.read<TPlusChart>(`${ws(slug)}/dashboards/${id}/widgets/${widgetId}/chart/`, { page });
  createWidget = (slug: string, id: string, data: Partial<TPlusWidget>) =>
    this.send<TPlusWidget>("post", `${ws(slug)}/dashboards/${id}/widgets/`, data);
  updateWidget = (slug: string, id: string, widgetId: string, data: Partial<TPlusWidget>) =>
    this.send<TPlusWidget>("patch", `${ws(slug)}/dashboards/${id}/widgets/${widgetId}/`, data);
  deleteWidget = (slug: string, id: string, widgetId: string) =>
    this.remove(`${ws(slug)}/dashboards/${id}/widgets/${widgetId}/`);

  // 1.20 Versions
  releases = (slug: string) => this.read<TPlusRelease[]>(`${ws(slug)}/releases/`);
  release = (slug: string, id: string) => this.read<TPlusRelease>(`${ws(slug)}/releases/${id}/`);
  createRelease = (slug: string, data: Partial<TPlusRelease>) =>
    this.send<TPlusRelease>("post", `${ws(slug)}/releases/`, data);
  updateRelease = (slug: string, id: string, data: Partial<TPlusRelease>) =>
    this.send<TPlusRelease>("patch", `${ws(slug)}/releases/${id}/`, data);
  deleteRelease = (slug: string, id: string) => this.remove(`${ws(slug)}/releases/${id}/`);
  releaseChanges = (slug: string, id: string) =>
    this.read<TPlusReleaseChanges>(`${ws(slug)}/releases/${id}/work-items/`);
  releaseWorkItems = (slug: string, id: string, add: string[], remove: string[]) =>
    this.send<{ added: string[]; removed: string[] }>("post", `${ws(slug)}/releases/${id}/work-items/`, {
      add,
      remove,
    });
  releaseLabels = (slug: string) => this.read<TPlusLabel[]>(`${ws(slug)}/releases/labels/`);
  releaseTags = (slug: string) => this.read<TPlusReleaseTag[]>(`${ws(slug)}/releases/tags/`);
  createReleaseTag = (slug: string, data: { version: string }) =>
    this.send<TPlusReleaseTag>("post", `${ws(slug)}/releases/tags/`, data);
  changelog = (slug: string, id: string) => this.read<TPlusChangelog>(`${ws(slug)}/releases/${id}/changelog/`);
  saveChangelog = (slug: string, id: string, html: string) =>
    this.send<TPlusChangelog>("patch", `${ws(slug)}/releases/${id}/changelog/`, { description_html: html });
  draftChangelog = (slug: string, id: string) =>
    this.send<{ description_html: string }>("post", `${ws(slug)}/releases/${id}/changelog/`);
  comments = (slug: string, id: string) => this.read<TPlusReleaseComment[]>(`${ws(slug)}/releases/${id}/comments/`);
  addComment = (slug: string, id: string, html: string) =>
    this.send<TPlusReleaseComment>("post", `${ws(slug)}/releases/${id}/comments/`, { comment_html: html });
  deleteComment = (slug: string, id: string, commentId: string) =>
    this.remove(`${ws(slug)}/releases/${id}/comments/${commentId}/`);
  links = (slug: string, id: string) => this.read<TPlusReleaseLink[]>(`${ws(slug)}/releases/${id}/links/`);
  addLink = (slug: string, id: string, data: { title: string; url: string }) =>
    this.send<TPlusReleaseLink>("post", `${ws(slug)}/releases/${id}/links/`, data);
  deleteLink = (slug: string, id: string, linkId: string) => this.remove(`${ws(slug)}/releases/${id}/links/${linkId}/`);
}

export const plusPortfolioService = new PlusPortfolioService();
