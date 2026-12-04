/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 2.8 : tableaux de bord de l'espace. Un tableau = une grille de widgets (compteurs,
 * répartitions par état / priorité / responsable, avancement des cycles, tâches en retard, temps passé,
 * mises à jour), sur des projets choisis ou ceux d'une équipe, privé, public ou partagé avec des membres.
 * Les graphiques sont dessinés ici (barres, anneau, courbe) à partir des données du serveur.
 */

import type { CSSProperties } from "react";
import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { DashboardsOutline } from "@makeplane/propel/icons";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { useAppRouter } from "@/hooks/use-app-router";
import { PlusCard, PlusProgressBar, PlusUpdateStatusBadge, formatDate, formatDateTime } from "@/plus/pilotage/ui";
import type {
  TPlusChart,
  TPlusChartBucket,
  TPlusDashboard,
  TPlusIssueRow,
  TPlusProgress,
  TPlusWidget,
} from "./service";
import { plusPortfolioService } from "./service";
import {
  PlusChecklist,
  PlusEmpty,
  PlusField,
  PlusFormDialog,
  PlusIssueTable,
  PlusPageHeading,
  fail,
  inputClass,
  useWorkspaceOptions,
} from "./ui";

const PALETTE = ["#3b82f6", "#f59e0b", "#16a34a", "#8b5cf6", "#ef4444", "#06b6d4", "#ec4899", "#84cc16", "#a3a3a3"];

export const AXES: Record<string, string> = {
  STATE_GROUPS: "Groupe d'état",
  STATES: "État",
  PRIORITY: "Priorité",
  ASSIGNEES: "Responsable",
  LABELS: "Étiquette",
  PROJECTS: "Projet",
  CYCLES: "Cycle",
  MODULES: "Module",
  CREATED_BY: "Créée par",
  CREATED_AT: "Date de création",
  TARGET_DATE: "Échéance",
  COMPLETED_AT: "Date de fin",
};

export const METRICS: Record<string, string> = {
  WORK_ITEM_COUNT: "Toutes les tâches",
  PENDING_WORK_ITEM_COUNT: "Tâches ouvertes",
  IN_PROGRESS_WORK_ITEM_COUNT: "Tâches en cours",
  COMPLETED_WORK_ITEM_COUNT: "Tâches terminées",
  WORK_ITEM_DUE_THIS_WEEK_COUNT: "Échéance cette semaine",
  WORK_ITEM_DUE_TODAY_COUNT: "Échéance aujourd'hui",
  BLOCKED_WORK_ITEM_COUNT: "Tâches bloquées",
};

const MODELS: Record<string, string> = {
  BASIC: "Simple",
  STACKED: "Empilé",
  GROUPED: "Groupé",
  MULTI_LINE: "Plusieurs courbes",
  COMPARISON: "Comparaison",
  PROGRESS: "Avancement",
};

const PRESETS: Record<string, string> = {
  open: "Tâches ouvertes",
  overdue: "Tâches en retard",
  due_this_week: "Échéance cette semaine",
  all: "Toutes les tâches",
};

const ROW_HEIGHT = 72;

// --- Rendus des graphiques ----------------------------------------------------------------

const colorOf = (chart: TPlusChart, key: string, index: number, kind: "x_axis" | "group" = "x_axis") =>
  chart.schema?.[kind]?.[key]?.color ?? PALETTE[index % PALETTE.length];

function Bars(props: { chart: TPlusChart }) {
  const { chart } = props;
  const rows = (chart.data as TPlusChartBucket[]) ?? [];
  const groups = chart.group_keys ?? [];
  const max = Math.max(1, ...rows.map((r) => r.count));
  if (rows.length === 0) return <p className="text-body-xs-regular text-placeholder">Aucune tâche.</p>;
  return (
    <div className="flex flex-col gap-1.5">
      {rows.map((row, i) => (
        <div key={row.key} className="grid grid-cols-[minmax(0,9rem)_1fr_2.5rem] items-center gap-2">
          <span className="truncate text-body-xs-regular text-secondary" title={row.name}>
            {row.name}
          </span>
          <div
            className="flex h-3 overflow-hidden rounded-sm bg-layer-3"
            style={{ width: `${(100 * row.count) / max}%` }}
          >
            {groups.length === 0 ? (
              <div className="h-3 w-full" style={{ background: colorOf(chart, row.key, i) }} />
            ) : (
              groups.map((g, gi) => (
                <div
                  key={g}
                  title={`${chart.schema?.group?.[g]?.name ?? g} : ${row[g] ?? 0}`}
                  style={{
                    width: `${(100 * Number(row[g] ?? 0)) / row.count}%`,
                    background: colorOf(chart, g, gi, "group"),
                  }}
                />
              ))
            )}
          </div>
          <span className="text-right text-body-xs-medium text-primary">{row.count}</span>
        </div>
      ))}
      {groups.length > 0 && (
        <div className="flex flex-wrap gap-x-3 gap-y-1 pt-1">
          {groups.map((g, gi) => (
            <span key={g} className="flex items-center gap-1 text-caption-md-regular text-tertiary">
              <span className="size-2 rounded-full" style={{ background: colorOf(chart, g, gi, "group") }} />
              {chart.schema?.group?.[g]?.name ?? (g === "none" ? "Aucun" : g)}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

function Donut(props: { chart: TPlusChart; hole: boolean }) {
  const { chart } = props;
  const rows = (chart.data as TPlusChartBucket[]) ?? [];
  const total = rows.reduce((sum, r) => sum + r.count, 0);
  let angle = 0;
  const stops = rows.map((row, i) => {
    const start = angle;
    angle += total ? (360 * row.count) / total : 0;
    return `${colorOf(chart, row.key, i)} ${start}deg ${angle}deg`;
  });
  return (
    <div className="flex items-center gap-4">
      <div
        className="relative size-28 shrink-0 rounded-full"
        style={{ background: total ? `conic-gradient(${stops.join(", ")})` : "var(--color-layer-3, #e5e5e5)" }}
        role="img"
        aria-label={rows.map((r) => `${r.name} : ${r.count}`).join(", ")}
      >
        {props.hole && (
          <div className="absolute inset-5 flex items-center justify-center rounded-full bg-layer-1 text-body-sm-semibold text-primary">
            {chart.percent !== undefined ? `${chart.percent} %` : total}
          </div>
        )}
      </div>
      <ul className="flex min-w-0 flex-col gap-1">
        {rows.map((row, i) => (
          <li key={row.key} className="flex items-center gap-1.5 text-body-xs-regular text-secondary">
            <span className="size-2 shrink-0 rounded-full" style={{ background: colorOf(chart, row.key, i) }} />
            <span className="truncate">{row.name}</span>
            <span className="text-primary">{row.count}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Line(props: { chart: TPlusChart; area: boolean }) {
  const rows = (props.chart.data as TPlusChartBucket[]) ?? [];
  if (rows.length === 0) return <p className="text-body-xs-regular text-placeholder">Aucune tâche.</p>;
  const max = Math.max(1, ...rows.map((r) => r.count));
  const step = rows.length > 1 ? 100 / (rows.length - 1) : 100;
  const points = rows.map((r, i) => `${i * step},${40 - (36 * r.count) / max}`).join(" ");
  return (
    <div className="flex flex-col gap-1">
      <svg viewBox="0 0 100 42" preserveAspectRatio="none" className="h-28 w-full" role="img" aria-label="Courbe">
        {props.area && <polygon points={`0,40 ${points} 100,40`} fill="#3b82f633" />}
        <polyline points={points} fill="none" stroke="#3b82f6" strokeWidth="1" vectorEffect="non-scaling-stroke" />
      </svg>
      <div className="flex justify-between text-caption-md-regular text-tertiary">
        <span>{rows[0].name}</span>
        <span>max {max}</span>
        <span>{rows[rows.length - 1].name}</span>
      </div>
    </div>
  );
}

const TableWidget = observer(function TableWidget(props: {
  slug: string;
  dashboardId: string;
  widget: TPlusWidget;
  chart: TPlusChart;
}) {
  const [page, setPage] = useState(1);
  const { data } = useSWR(page > 1 ? `PLUS_WIDGET_${props.widget.id}_${page}` : null, () =>
    plusPortfolioService.chart(props.slug, props.dashboardId, props.widget.id, page)
  );
  const chart = page > 1 && data ? data : props.chart;
  return (
    <div className="flex flex-col gap-2">
      <PlusIssueTable
        workspaceSlug={props.slug}
        rows={(chart.data as TPlusIssueRow[]) ?? []}
        emptyText="Aucune tâche."
      />
      {(chart.total_pages ?? 1) > 1 && (
        <div className="flex items-center justify-end gap-2 text-caption-md-regular text-tertiary">
          <button type="button" disabled={!chart.prev_page} onClick={() => setPage(chart.prev_page ?? 1)}>
            ‹ Précédent
          </button>
          <span>
            {chart.page} / {chart.total_pages} ({chart.total_count})
          </span>
          <button type="button" disabled={!chart.next_page} onClick={() => setPage(chart.next_page ?? page)}>
            Suivant ›
          </button>
        </div>
      )}
    </div>
  );
});

const hours = (minutes: number) => `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, "0")}`;

function WidgetBody(props: { slug: string; dashboardId: string; widget: TPlusWidget; chart: TPlusChart }) {
  const { widget, chart } = props;
  switch (widget.chart_type) {
    case "NUMBER":
      return (
        <div className="flex flex-1 flex-col justify-center">
          <span className="text-h3-semibold text-primary">{chart.value ?? 0}</span>
          <span className="text-caption-md-regular text-tertiary">{METRICS[widget.y_axis_metric] ?? ""}</span>
        </div>
      );
    case "BAR_CHART":
      return <Bars chart={chart} />;
    case "PIE_CHART":
      return <Donut chart={chart} hole={false} />;
    case "DONUT_CHART":
      return <Donut chart={chart} hole />;
    case "LINE_CHART":
    case "AREA_CHART":
      return <Line chart={chart} area={widget.chart_type === "AREA_CHART"} />;
    case "WORK_ITEMS_TABLE":
    case "ASSIGNED_WORK_ITEMS_TABLE":
      return <TableWidget {...props} />;
    case "WORK_ITEMS_STATISTICS": {
      const stats = chart.data as {
        progress: TPlusProgress;
        overdue: number;
        due_this_week: number;
        unassigned: number;
      };
      return (
        <div className="flex flex-col gap-2">
          <PlusProgressBar progress={stats.progress} />
          <span className="text-body-xs-regular text-secondary">
            En retard : {stats.overdue} · Échéance cette semaine : {stats.due_this_week} · Sans responsable :{" "}
            {stats.unassigned}
          </span>
        </div>
      );
    }
    case "CYCLE_PROGRESS_BAR":
    case "ACTIVE_CYCLE_PROGRESS_BAR": {
      const cycles = chart.data as (TPlusProgress & {
        cycle_id: string;
        name: string;
        project_name: string;
        end_date: string | null;
      })[];
      if (cycles.length === 0) return <p className="text-body-xs-regular text-placeholder">Aucun cycle en cours.</p>;
      return (
        <div className="flex flex-col gap-2">
          {cycles.map((cycle) => (
            <div key={cycle.cycle_id} className="flex flex-col gap-1">
              <span className="text-body-xs-medium text-primary">
                {cycle.name}{" "}
                <span className="text-tertiary">
                  · {cycle.project_name} · fin {formatDate(cycle.end_date)}
                </span>
              </span>
              <PlusProgressBar progress={cycle} showLegend={false} />
            </div>
          ))}
        </div>
      );
    }
    case "PLUS_TIME_SPENT": {
      const rows = (chart.data as { key: string; name: string; minutes: number }[]) ?? [];
      const max = Math.max(1, ...rows.map((r) => r.minutes));
      return (
        <div className="flex flex-col gap-1.5">
          <span className="text-body-xs-regular text-tertiary">
            {hours(chart.total_minutes ?? 0)} sur {chart.days} jours
          </span>
          {rows.length === 0 && <p className="text-body-xs-regular text-placeholder">Aucun temps saisi.</p>}
          {rows.map((row) => (
            <div key={row.key} className="grid grid-cols-[minmax(0,9rem)_1fr_4rem] items-center gap-2">
              <span className="truncate text-body-xs-regular text-secondary">{row.name}</span>
              <div className="h-3 rounded-sm bg-accent-primary" style={{ width: `${(100 * row.minutes) / max}%` }} />
              <span className="text-right text-body-xs-medium text-primary">{hours(row.minutes)}</span>
            </div>
          ))}
        </div>
      );
    }
    case "PLUS_PROJECT_UPDATES": {
      const rows =
        (chart.data as {
          id: string;
          project_name: string;
          scope: string | null;
          status: "on_track" | "at_risk" | "off_track";
          description: string;
          author_name: string;
          created_at: string;
        }[]) ?? [];
      if (rows.length === 0) return <p className="text-body-xs-regular text-placeholder">Aucune mise à jour.</p>;
      return (
        <ul className="flex flex-col gap-2">
          {rows.map((u) => (
            <li key={u.id} className="flex flex-col gap-0.5">
              <span className="flex items-center gap-2">
                <PlusUpdateStatusBadge status={u.status} />
                <span className="truncate text-caption-md-regular text-tertiary">
                  {u.project_name}
                  {u.scope ? ` · ${u.scope}` : ""} · {u.author_name} · {formatDateTime(u.created_at)}
                </span>
              </span>
              <span className="line-clamp-2 text-body-xs-regular text-primary">{u.description}</span>
            </li>
          ))}
        </ul>
      );
    }
    default:
      return <p className="text-body-xs-regular text-placeholder">Type de widget non affiché.</p>;
  }
}

// --- Fenêtres ------------------------------------------------------------------------------

const WidgetDialog = observer(function WidgetDialog(props: {
  slug: string;
  dashboardId: string;
  widget: TPlusWidget | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const { widget } = props;
  const { data: types } = useSWR(`PLUS_WIDGET_TYPES_${props.slug}`, () => plusPortfolioService.widgetTypes(props.slug));
  const [draft, setDraft] = useState({
    name: widget?.name ?? "",
    chart_type: widget?.chart_type ?? "BAR_CHART",
    chart_model: widget?.chart_model ?? "BASIC",
    x_axis_property: widget?.x_axis_property || "STATE_GROUPS",
    group_by: widget?.group_by ?? "",
    y_axis_metric: widget?.y_axis_metric || "WORK_ITEM_COUNT",
    preset: String(widget?.config?.preset ?? "overdue"),
    days: String(widget?.config?.days ?? "30"),
    width: String(widget?.width ?? 6),
    height: String(widget?.height ?? 4),
  });
  const set = (patch: Partial<typeof draft>) => setDraft((d) => ({ ...d, ...patch }));
  const available = (types ?? []).filter((t) => t.available);
  const models = available.find((t) => t.chart_type === draft.chart_type)?.chart_models ?? ["BASIC"];
  const isAxis = ["BAR_CHART", "LINE_CHART", "AREA_CHART", "PIE_CHART", "DONUT_CHART"].includes(draft.chart_type);
  const usesMetric = isAxis || draft.chart_type === "NUMBER";
  const grouped = ["STACKED", "GROUPED", "MULTI_LINE", "COMPARISON"].includes(draft.chart_model);
  const save = async () => {
    const config: Record<string, unknown> = { ...widget?.config };
    if (draft.chart_type === "WORK_ITEMS_TABLE") config.preset = draft.preset;
    if (draft.chart_type === "PLUS_TIME_SPENT") config.days = Number(draft.days) || 30;
    const data: Partial<TPlusWidget> = {
      name: draft.name,
      chart_type: draft.chart_type,
      chart_model: models.includes(draft.chart_model) ? draft.chart_model : "BASIC",
      x_axis_property: isAxis || draft.chart_type === "PLUS_TIME_SPENT" ? draft.x_axis_property : "",
      group_by: grouped ? draft.group_by : "",
      y_axis_metric: usesMetric ? draft.y_axis_metric : "",
      width: Number(draft.width) || 6,
      height: Number(draft.height) || 4,
      config,
    };
    try {
      if (widget) await plusPortfolioService.updateWidget(props.slug, props.dashboardId, widget.id, data);
      else await plusPortfolioService.createWidget(props.slug, props.dashboardId, data);
      props.onSaved();
      props.onClose();
    } catch (error) {
      fail("Widget non enregistré")(error);
    }
  };
  const select = (value: string, onChange: (v: string) => void, options: Record<string, string>, label: string) => (
    <select className={inputClass} value={value} onChange={(e) => onChange(e.target.value)} aria-label={label}>
      {Object.entries(options).map(([key, text]) => (
        <option key={key} value={key}>
          {text}
        </option>
      ))}
    </select>
  );
  return (
    <PlusFormDialog title={widget ? "Modifier le widget" : "Nouveau widget"} onClose={props.onClose} onSubmit={save}>
      <PlusField label="Titre">
        <input
          className={inputClass}
          value={draft.name}
          onChange={(e) => set({ name: e.target.value })}
          placeholder="Ex. Tâches par priorité"
        />
      </PlusField>
      <div className="grid grid-cols-2 gap-3">
        <PlusField label="Type">
          {select(
            draft.chart_type,
            (v) => set({ chart_type: v, chart_model: "BASIC" }),
            Object.fromEntries(available.map((t) => [t.chart_type, t.name])),
            "Type"
          )}
        </PlusField>
        <PlusField label="Présentation">
          {select(
            draft.chart_model,
            (v) => set({ chart_model: v }),
            Object.fromEntries(models.map((m) => [m, MODELS[m] ?? m])),
            "Présentation"
          )}
        </PlusField>
        {(isAxis || draft.chart_type === "PLUS_TIME_SPENT") && (
          <PlusField label="Regrouper par">
            {select(
              draft.x_axis_property,
              (v) => set({ x_axis_property: v }),
              draft.chart_type === "PLUS_TIME_SPENT" ? { ASSIGNEES: "Personne", PROJECTS: "Projet" } : AXES,
              "Regrouper par"
            )}
          </PlusField>
        )}
        {grouped && (
          <PlusField label="Puis par">
            {select(draft.group_by, (v) => set({ group_by: v }), { "": "—", ...AXES }, "Puis par")}
          </PlusField>
        )}
        {usesMetric && (
          <PlusField label="Tâches comptées">
            {select(draft.y_axis_metric, (v) => set({ y_axis_metric: v }), METRICS, "Tâches comptées")}
          </PlusField>
        )}
        {draft.chart_type === "WORK_ITEMS_TABLE" && (
          <PlusField label="Liste">{select(draft.preset, (v) => set({ preset: v }), PRESETS, "Liste")}</PlusField>
        )}
        {draft.chart_type === "PLUS_TIME_SPENT" && (
          <PlusField label="Période (jours)">
            <input
              className={inputClass}
              type="number"
              min={1}
              max={366}
              value={draft.days}
              onChange={(e) => set({ days: e.target.value })}
            />
          </PlusField>
        )}
        <PlusField label="Largeur (1 à 12)">
          <input
            className={inputClass}
            type="number"
            min={1}
            max={12}
            value={draft.width}
            onChange={(e) => set({ width: e.target.value })}
          />
        </PlusField>
        <PlusField label="Hauteur (lignes)">
          <input
            className={inputClass}
            type="number"
            min={1}
            max={12}
            value={draft.height}
            onChange={(e) => set({ height: e.target.value })}
          />
        </PlusField>
      </div>
    </PlusFormDialog>
  );
});

const SettingsDialog = observer(function SettingsDialog(props: {
  slug: string;
  dashboard: TPlusDashboard | null;
  onClose: () => void;
  onSaved: (dashboard: TPlusDashboard) => void;
}) {
  const { dashboard, slug } = props;
  const { members, projects } = useWorkspaceOptions();
  const { data: teams } = useSWR(`PLUS_TEAMS_${slug}`, () => plusPortfolioService.teams(slug));
  const [name, setName] = useState(dashboard?.name ?? "");
  const [access, setAccess] = useState(String(dashboard?.access ?? 1));
  const [teamId, setTeamId] = useState(dashboard?.teamspace_id ?? "");
  const [projectIds, setProjectIds] = useState<string[]>(dashboard?.project_ids ?? []);
  const [sharedIds, setSharedIds] = useState<string[]>(dashboard?.shared_member_ids ?? []);
  const [priorities, setPriorities] = useState<string[]>(
    String(dashboard?.filters?.priority__in ?? "")
      .split(",")
      .filter(Boolean)
  );
  const save = async () => {
    const filters: Record<string, unknown> = { ...dashboard?.filters };
    delete filters.priority__in;
    if (priorities.length) filters.priority__in = priorities.join(",");
    const data = {
      name,
      access: Number(access),
      teamspace_id: teamId || null,
      project_ids: projectIds,
      shared_member_ids: sharedIds,
      filters,
    };
    try {
      const saved = dashboard
        ? await plusPortfolioService.updateDashboard(slug, dashboard.id, data)
        : await plusPortfolioService.createDashboard(slug, data);
      setToast({ type: "success", title: dashboard ? "Tableau enregistré" : `Tableau « ${saved.name} » créé` });
      props.onSaved(saved);
      props.onClose();
    } catch (error) {
      fail("Tableau non enregistré")(error);
    }
  };
  return (
    <PlusFormDialog
      title={dashboard ? "Réglages du tableau de bord" : "Nouveau tableau de bord"}
      onClose={props.onClose}
      onSubmit={save}
      size="lg"
    >
      <PlusField label="Nom">
        <input
          className={inputClass}
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Ex. Pilotage du portefeuille"
        />
      </PlusField>
      <div className="grid grid-cols-2 gap-3">
        <PlusField
          label="Visibilité"
          hint="Public : tous les membres de l'espace le voient. Privé : vous et les personnes choisies."
        >
          <select className={inputClass} value={access} onChange={(e) => setAccess(e.target.value)}>
            <option value="1">Public (tout l&apos;espace)</option>
            <option value="0">Privé</option>
          </select>
        </PlusField>
        <PlusField label="Équipe" hint="Les projets de l'équipe s'ajoutent aux projets choisis.">
          <select className={inputClass} value={teamId} onChange={(e) => setTeamId(e.target.value)}>
            <option value="">—</option>
            {(teams ?? []).map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
              </option>
            ))}
          </select>
        </PlusField>
      </div>
      <PlusChecklist
        label="Projets (aucun = tous vos projets)"
        options={projects}
        value={projectIds}
        onChange={setProjectIds}
      />
      <PlusChecklist
        label="Priorités retenues (aucune = toutes)"
        options={Object.entries({
          urgent: "Urgente",
          high: "Haute",
          medium: "Moyenne",
          low: "Basse",
          none: "Aucune",
        }).map(([id, label]) => ({ id, label }))}
        value={priorities}
        onChange={setPriorities}
      />
      <PlusChecklist label="Partagé avec" options={members} value={sharedIds} onChange={setSharedIds} />
    </PlusFormDialog>
  );
});

// --- Pages ---------------------------------------------------------------------------------

export const PlusDashboardsPage = observer(function PlusDashboardsPage() {
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const router = useAppRouter();
  const { memberName } = useWorkspaceOptions();
  const { data } = useSWR(slug ? `PLUS_DASHBOARDS_${slug}` : null, () => plusPortfolioService.dashboards(slug));
  const [creating, setCreating] = useState(false);
  return (
    <div className="flex h-full flex-col gap-5 overflow-y-auto p-6">
      <PlusPageHeading
        title="Tableaux de bord"
        description="Des widgets sur plusieurs projets : compteurs, répartitions, cycles, tâches en retard, temps passé, mises à jour. Filtrez par projets ou par équipe, et partagez le tableau."
        action={
          <Button
            size="sm"
            stretch="auto"
            variant="primary"
            label="Nouveau tableau de bord"
            onClick={() => setCreating(true)}
          />
        }
      />
      {!data && (
        <Loader className="h-32 w-full">
          <Loader.Item height="100%" />
        </Loader>
      )}
      {data && data.length === 0 && <PlusEmpty>Aucun tableau de bord pour l&apos;instant.</PlusEmpty>}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {(data ?? []).map((d) => (
          <Link
            key={d.id}
            href={`/${slug}/dashboards/${d.id}/`}
            className="flex flex-col gap-2 rounded-lg border border-subtle bg-layer-1 p-4 hover:border-strong"
          >
            <span className="flex items-center gap-2">
              <DashboardsOutline className="size-4 text-tertiary" />
              <span className="truncate text-body-sm-semibold text-primary">{d.name}</span>
            </span>
            <span className="flex flex-wrap gap-3 text-caption-md-regular text-secondary">
              <span>{d.access === 1 ? "Public" : d.shared_member_ids.length ? "Partagé" : "Privé"}</span>
              <span>Propriétaire : {memberName(d.owned_by_id)}</span>
              <span>{d.project_ids.length ? `${d.project_ids.length} projet(s)` : "Tous les projets"}</span>
            </span>
          </Link>
        ))}
      </div>
      {creating && (
        <SettingsDialog
          slug={slug}
          dashboard={null}
          onClose={() => setCreating(false)}
          onSaved={(d) => router.push(`/${slug}/dashboards/${d.id}/`)}
        />
      )}
    </div>
  );
});

export const PlusDashboardPage = observer(function PlusDashboardPage() {
  const { workspaceSlug, dashboardId } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const id = dashboardId?.toString() ?? "";
  const router = useAppRouter();
  const { projectName } = useWorkspaceOptions();
  const {
    data: dashboard,
    mutate,
    error,
  } = useSWR(slug && id ? `PLUS_DASHBOARD_${id}` : null, () => plusPortfolioService.dashboard(slug, id));
  const { data: widgets, mutate: mutateWidgets } = useSWR(slug && id ? `PLUS_WIDGETS_${id}` : null, () =>
    plusPortfolioService.widgets(slug, id)
  );
  const { data: charts, mutate: mutateCharts } = useSWR(slug && id ? `PLUS_CHARTS_${id}` : null, () =>
    plusPortfolioService.charts(slug, id)
  );
  const { data: teams } = useSWR(slug ? `PLUS_TEAMS_${slug}` : null, () => plusPortfolioService.teams(slug));
  const [editingWidget, setEditingWidget] = useState<TPlusWidget | "new" | null>(null);
  const [settings, setSettings] = useState(false);
  const [deleting, setDeleting] = useState(false);

  if (error) return <PlusEmpty>{(error as Error).message}</PlusEmpty>;
  if (!dashboard || !widgets)
    return (
      <Loader className="m-6 h-64">
        <Loader.Item height="100%" />
      </Loader>
    );
  const refresh = () => {
    void mutateWidgets();
    void mutateCharts();
  };
  const team = teams?.find((t) => t.id === dashboard.teamspace_id);
  const scope = [
    team ? `Équipe ${team.name}` : null,
    dashboard.project_ids.length ? dashboard.project_ids.map(projectName).join(", ") : team ? null : "Tous vos projets",
  ]
    .filter(Boolean)
    .join(" + ");
  const priorities = String(dashboard.filters?.priority__in ?? "");

  return (
    <div className="flex h-full flex-col gap-4 overflow-y-auto p-6">
      <PlusPageHeading
        title={dashboard.name}
        description={`Portée : ${scope}${priorities ? ` · priorités : ${priorities}` : ""} · ${dashboard.access === 1 ? "public" : "privé"}${dashboard.shared_member_ids.length ? `, partagé avec ${dashboard.shared_member_ids.length} personne(s)` : ""}`}
        action={
          <div className="flex flex-wrap gap-2">
            {dashboard.can_edit && (
              <Button
                size="sm"
                stretch="auto"
                variant="primary"
                label="Ajouter un widget"
                onClick={() => setEditingWidget("new")}
              />
            )}
            {dashboard.can_edit && (
              <Button
                size="sm"
                stretch="auto"
                variant="secondary"
                label="Réglages et partage"
                onClick={() => setSettings(true)}
              />
            )}
            <Button
              size="sm"
              stretch="auto"
              variant="secondary"
              label="Copier"
              onClick={async () => {
                try {
                  const copy = await plusPortfolioService.copyDashboard(slug, id);
                  router.push(`/${slug}/dashboards/${copy.id}/`);
                } catch (err) {
                  fail("Copie impossible")(err);
                }
              }}
            />
            {dashboard.can_edit && (
              <Button
                size="sm"
                stretch="auto"
                variant="secondary"
                label="Supprimer"
                onClick={() => setDeleting(true)}
              />
            )}
          </div>
        }
      />
      {widgets.length === 0 && <PlusEmpty>Ce tableau n&apos;a pas encore de widget.</PlusEmpty>}
      <div className="grid grid-cols-1 gap-3 md:grid-cols-12" style={{ gridAutoRows: `${ROW_HEIGHT}px` }}>
        {widgets.map((widget) => {
          const result = charts?.find((c) => c.widget_id === widget.id);
          return (
            <div
              key={widget.id}
              className="min-h-0 md:[grid-column:var(--plus-col)] md:[grid-row:var(--plus-row)]"
              style={
                {
                  "--plus-col": `${widget.x_axis_coord + 1} / span ${Math.min(widget.width || 6, 12)}`,
                  "--plus-row": `${widget.y_axis_coord + 1} / span ${widget.height || 4}`,
                } as CSSProperties
              }
            >
              <PlusCard
                className="h-full overflow-hidden"
                title={widget.name}
                action={
                  dashboard.can_edit ? (
                    <span className="flex gap-2 text-caption-md-medium text-tertiary">
                      <button type="button" className="hover:text-primary" onClick={() => setEditingWidget(widget)}>
                        Modifier
                      </button>
                      <button
                        type="button"
                        className="hover:text-danger-primary"
                        onClick={async () => {
                          try {
                            await plusPortfolioService.deleteWidget(slug, id, widget.id);
                            refresh();
                          } catch (err) {
                            fail("Suppression impossible")(err);
                          }
                        }}
                      >
                        Retirer
                      </button>
                    </span>
                  ) : null
                }
              >
                <div className="min-h-0 flex-1 overflow-y-auto">
                  {!result && (
                    <Loader className="h-16 w-full">
                      <Loader.Item height="100%" />
                    </Loader>
                  )}
                  {result?.chart && <WidgetBody slug={slug} dashboardId={id} widget={widget} chart={result.chart} />}
                  {result && !result.chart && (
                    <p className="text-body-xs-regular text-danger-primary">
                      {result.error?.error ?? "Données indisponibles."}
                    </p>
                  )}
                </div>
              </PlusCard>
            </div>
          );
        })}
      </div>
      {editingWidget && (
        <WidgetDialog
          slug={slug}
          dashboardId={id}
          widget={editingWidget === "new" ? null : editingWidget}
          onClose={() => setEditingWidget(null)}
          onSaved={refresh}
        />
      )}
      {settings && (
        <SettingsDialog
          slug={slug}
          dashboard={dashboard}
          onClose={() => setSettings(false)}
          onSaved={() => {
            void mutate();
            refresh();
          }}
        />
      )}
      {deleting && (
        <ConfirmDialog
          isOpen
          handleClose={() => setDeleting(false)}
          handleSubmit={async () => {
            try {
              await plusPortfolioService.deleteDashboard(slug, id);
              router.push(`/${slug}/dashboards/`);
            } catch (err) {
              fail("Suppression impossible")(err);
            }
          }}
          isSubmitting={false}
          variant="danger"
          title={`Supprimer le tableau « ${dashboard.name} » ?`}
          content="Ses widgets sont supprimés ; les tâches ne changent pas."
        />
      )}
    </div>
  );
});
