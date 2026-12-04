/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 6.10 : Réglages de l'espace > Journal d'audit (route déclarée dans app/routes/extended.ts).
 * Réservé aux administrateurs de l'espace : filtres, détail avant / après, export (file du lot 3),
 * durée de conservation.
 */

import { Fragment, useEffect, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "react-router";
import useSWR, { mutate as globalMutate } from "swr";
import { Button } from "@makeplane/propel/components/button";
import { AuditLogsOutline } from "@makeplane/propel/icons";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { cn } from "@plane/utils";
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
import { WorkspaceSettingsSidebarRoot } from "@/components/settings/workspace/sidebar";
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
import { PlusExportJobs, jobsKey } from "@/plus/exports/export-jobs";
import { plusExportService } from "@/plus/exports/service";
import { PlusSettingsHeader } from "@/plus/templates/settings-header";
import type { TPlusAuditFacets, TPlusAuditFilters, TPlusAuditLog } from "./service";
import { cleanAuditFilters, plusAuditService } from "./service";

const inputClass =
  "w-full rounded-md border border-subtle bg-layer-1 px-2 py-1.5 text-body-sm-regular text-primary placeholder:text-placeholder disabled:opacity-60";
const DATE_TIME = new Intl.DateTimeFormat("fr-FR", { dateStyle: "short", timeStyle: "medium" });
const DATE = new Intl.DateTimeFormat("fr-FR", { dateStyle: "long" });

const ACTOR_TYPES: Record<string, string> = {
  user: "Interface",
  api_token: "Clé d'API",
  system: "Automatique",
  anonymous: "Anonyme",
};

const CATEGORY_STYLES: Record<string, string> = {
  auth: "bg-layer-3 text-secondary",
  member: "bg-accent-subtle text-accent-primary",
  role: "bg-warning-subtle text-warning-primary",
  security: "bg-danger-subtle text-danger-primary",
  integration: "bg-success-subtle text-success-primary",
};

const formatValue = (value: unknown): string => {
  if (value === null || value === undefined || value === "") return "∅";
  if (typeof value === "boolean") return value ? "oui" : "non";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
};

function Changes(props: { log: TPlusAuditLog; fieldLabels: Record<string, string> }) {
  const { log, fieldLabels } = props;
  const before = log.old_value ?? {};
  const after = log.new_value ?? {};
  const display = log.metadata?.display ?? {};
  const keys = Array.from(new Set([...Object.keys(before), ...Object.keys(after)]));
  if (keys.length === 0) return <p className="text-body-xs-regular text-tertiary">Pas de valeur avant / après.</p>;
  return (
    <table className="w-full text-body-xs-regular">
      <thead>
        <tr className="text-left text-tertiary">
          <th className="py-1 pr-4 font-medium">Champ</th>
          <th className="py-1 pr-4 font-medium">Avant</th>
          <th className="py-1 font-medium">Après</th>
        </tr>
      </thead>
      <tbody>
        {keys.map((key) => (
          <tr key={key} className="border-t border-subtle align-top">
            <td className="py-1 pr-4 text-secondary">{fieldLabels[key] ?? key}</td>
            <td className="py-1 pr-4 break-all text-danger-primary">
              {key in before ? display[key]?.old || formatValue(before[key]) : "—"}
            </td>
            <td className="py-1 break-all text-success-primary">
              {key in after ? display[key]?.new || formatValue(after[key]) : "—"}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

const RetentionSettings = observer(function RetentionSettings(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { data, mutate } = useSWR(`PLUS_AUDIT_SETTINGS_${workspaceSlug}`, () =>
    plusAuditService.settings(workspaceSlug)
  );
  const [days, setDays] = useState<string>("");
  useEffect(() => setDays(data ? String(data.retention_days) : ""), [data]);
  if (!data) return <Loader.Item height="72px" />;

  const save = async () => {
    try {
      await mutate(await plusAuditService.updateSettings(workspaceSlug, Number(days)), { revalidate: false });
      setToast({ type: "success", title: "Durée de conservation enregistrée" });
    } catch (error) {
      setToast({ type: "error", title: "Réglage non enregistré", message: (error as Error).message });
    }
  };

  return (
    <div className="flex flex-wrap items-end justify-between gap-4 rounded-md border border-subtle bg-layer-1 p-4">
      <div className="flex flex-col gap-1">
        <p className="text-body-sm-medium text-primary">Conservation du journal</p>
        <p className="text-body-xs-regular text-tertiary">
          {data.event_count} événement(s)
          {data.oldest_event_at ? ` depuis le ${DATE.format(new Date(data.oldest_event_at))}` : ""}. Les événements plus
          anciens que la durée choisie sont supprimés chaque nuit.
        </p>
      </div>
      <div className="flex items-center gap-2">
        <input
          type="number"
          className={cn(inputClass, "w-28")}
          min={data.min_retention_days}
          max={data.max_retention_days}
          value={days}
          aria-label="Durée de conservation en jours"
          onChange={(e) => setDays(e.target.value)}
        />
        <span className="text-body-sm-regular text-secondary">jours</span>
        <Button
          variant="secondary"
          size="md"
          stretch="auto"
          label="Enregistrer"
          disabled={!days || Number(days) === data.retention_days}
          onClick={() => void save()}
        />
      </div>
    </div>
  );
});

const AuditLogList = observer(function AuditLogList(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { joinedProjectIds, getProjectById } = useProject();
  const { data: facets } = useSWR<TPlusAuditFacets>(`PLUS_AUDIT_FACETS_${workspaceSlug}`, () =>
    plusAuditService.facets(workspaceSlug)
  );
  const [filters, setFilters] = useState<TPlusAuditFilters>({});
  const [search, setSearch] = useState("");
  const [rows, setRows] = useState<TPlusAuditLog[] | null>(null);
  const [cursor, setCursor] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const [isExporting, setIsExporting] = useState(false);

  const load = async (next: string | null, current: TPlusAuditLog[]) => {
    setIsLoading(true);
    try {
      const page = await plusAuditService.list(workspaceSlug, filters, next);
      setRows([...current, ...page.data]);
      setCursor(page.has_more ? page.next_cursor : null);
    } catch (error) {
      setToast({ type: "error", title: "Journal indisponible", message: (error as Error).message });
      setRows(current);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    setRows(null);
    void load(null, []);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [workspaceSlug, filters]);

  // Recherche appliquée après une courte pause de frappe
  useEffect(() => {
    const timer = setTimeout(() => setFilters((f) => ({ ...f, search: search.trim() || undefined })), 400);
    return () => clearTimeout(timer);
  }, [search]);

  const set = (key: keyof TPlusAuditFilters, value: string) => setFilters((f) => ({ ...f, [key]: value || undefined }));

  const exportAs = async (format: "csv" | "xlsx") => {
    setIsExporting(true);
    try {
      await plusExportService.create(workspaceSlug, { kind: "audit_log", format, params: cleanAuditFilters(filters) });
      await globalMutate(jobsKey(workspaceSlug));
      setToast({
        type: "success",
        title: "Export demandé",
        message: "Le fichier apparaît ci-dessous dès qu'il est prêt.",
      });
    } catch (error) {
      setToast({ type: "error", title: "Export impossible", message: (error as Error).message });
    } finally {
      setIsExporting(false);
    }
  };

  const fieldLabels = facets?.field_labels ?? {};

  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-1 gap-2 md:grid-cols-3 xl:grid-cols-6" data-testid="plus-audit-filters">
        <input
          className={cn(inputClass, "md:col-span-3 xl:col-span-2")}
          placeholder="Rechercher (objet, personne, action…)"
          aria-label="Rechercher dans le journal"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select
          className={inputClass}
          aria-label="Catégorie"
          value={filters.category ?? ""}
          onChange={(e) => set("category", e.target.value)}
        >
          <option value="">Toutes les catégories</option>
          {facets?.categories.map((c) => (
            <option key={c.key} value={c.key}>
              {c.label}
            </option>
          ))}
        </select>
        <select
          className={inputClass}
          aria-label="Personne"
          value={filters.actor_id ?? ""}
          onChange={(e) => set("actor_id", e.target.value)}
        >
          <option value="">Toutes les personnes</option>
          {facets?.actors.map((a) => (
            <option key={a.id} value={a.id}>
              {a.display_name || a.email}
            </option>
          ))}
        </select>
        <select
          className={inputClass}
          aria-label="Action"
          value={filters.event_name ?? ""}
          onChange={(e) => set("event_name", e.target.value)}
        >
          <option value="">Toutes les actions</option>
          {facets?.events.map((ev) => (
            <option key={ev.key} value={ev.key}>
              {ev.label}
            </option>
          ))}
        </select>
        <select
          className={inputClass}
          aria-label="Projet"
          value={filters.project_id ?? ""}
          onChange={(e) => set("project_id", e.target.value)}
        >
          <option value="">Tous les projets</option>
          {joinedProjectIds.map((id) => (
            <option key={id} value={id}>
              {getProjectById(id)?.name}
            </option>
          ))}
        </select>
        <label className="flex items-center gap-2 text-body-xs-regular text-secondary">
          Du
          <input
            type="date"
            className={inputClass}
            value={filters.created_after ?? ""}
            onChange={(e) => set("created_after", e.target.value)}
          />
        </label>
        <label className="flex items-center gap-2 text-body-xs-regular text-secondary">
          au
          <input
            type="date"
            className={inputClass}
            value={filters.created_before ?? ""}
            onChange={(e) => set("created_before", e.target.value)}
          />
        </label>
        <div className="flex items-center gap-2 md:col-span-3 xl:col-span-4 xl:justify-end">
          <Button
            variant="secondary"
            size="md"
            stretch="auto"
            label="Exporter en CSV"
            loading={isExporting}
            onClick={() => void exportAs("csv")}
          />
          <Button
            variant="secondary"
            size="md"
            stretch="auto"
            label="Exporter en Excel"
            loading={isExporting}
            onClick={() => void exportAs("xlsx")}
          />
        </div>
      </div>

      {rows === null ? (
        <Loader className="flex flex-col gap-2">
          <Loader.Item height="36px" />
          <Loader.Item height="36px" />
          <Loader.Item height="36px" />
        </Loader>
      ) : rows.length === 0 ? (
        <p className="rounded-md border border-subtle p-6 text-center text-body-sm-regular text-tertiary">
          Aucun événement ne correspond à ces filtres.
        </p>
      ) : (
        <div className="overflow-x-auto rounded-md border border-subtle">
          <table className="w-full text-body-sm-regular" data-testid="plus-audit-table">
            <thead className="bg-layer-2 text-left text-body-xs-medium text-secondary">
              <tr>
                <th className="px-3 py-2">Date</th>
                <th className="px-3 py-2">Personne</th>
                <th className="px-3 py-2">Action</th>
                <th className="px-3 py-2">Objet</th>
                <th className="px-3 py-2">Projet</th>
                <th className="px-3 py-2">Origine</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((log) => (
                <Fragment key={log.id}>
                  <tr
                    className={cn("cursor-pointer border-t border-subtle hover:bg-layer-1-hover", {
                      "bg-layer-1-hover": openId === log.id,
                    })}
                    onClick={() => setOpenId(openId === log.id ? null : log.id)}
                  >
                    <td className="px-3 py-2 whitespace-nowrap text-secondary">
                      {DATE_TIME.format(new Date(log.created_at))}
                    </td>
                    <td className="px-3 py-2">
                      <span className="text-primary">{log.actor_display_name || "Système"}</span>
                    </td>
                    <td className="px-3 py-2">
                      <span className="flex items-center gap-2">
                        <span
                          className={cn(
                            "rounded-sm px-1.5 py-0.5 text-caption-sm-medium",
                            CATEGORY_STYLES[log.category] ?? "bg-layer-2 text-secondary"
                          )}
                        >
                          {log.category_label}
                        </span>
                        <span className="text-primary">{log.event_label}</span>
                        {log.metadata?.changed_fields && (
                          <span className="text-tertiary">
                            ({log.metadata.changed_fields.map((f) => fieldLabels[f] ?? f).join(", ")})
                          </span>
                        )}
                      </span>
                    </td>
                    <td className="max-w-80 truncate px-3 py-2 text-primary">{log.target_display_name}</td>
                    <td className="px-3 py-2 text-secondary">{log.project_name ?? "—"}</td>
                    <td className="px-3 py-2 whitespace-nowrap text-tertiary">
                      {ACTOR_TYPES[log.actor_type ?? ""] ?? log.source}
                      {log.metadata?.automation ? " · règle" : ""}
                    </td>
                  </tr>
                  {openId === log.id && (
                    <tr className="bg-layer-1">
                      <td colSpan={6} className="px-3 py-3">
                        <div className="grid grid-cols-1 gap-4 md:grid-cols-[2fr_1fr]">
                          <Changes log={log} fieldLabels={fieldLabels} />
                          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-body-xs-regular">
                            <dt className="text-tertiary">E-mail</dt>
                            <dd className="break-all text-secondary">{log.actor_email ?? "—"}</dd>
                            <dt className="text-tertiary">Adresse IP</dt>
                            <dd className="text-secondary">{log.ip_address ?? "—"}</dd>
                            <dt className="text-tertiary">Navigateur</dt>
                            <dd className="break-all text-secondary">{log.user_agent ?? "—"}</dd>
                            <dt className="text-tertiary">Événement</dt>
                            <dd className="text-secondary">
                              {log.event_name} · n° {log.sequence_number}
                            </dd>
                          </dl>
                        </div>
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {cursor && (
        <div className="flex justify-center">
          <Button
            variant="secondary"
            size="md"
            stretch="auto"
            label="Afficher les événements plus anciens"
            loading={isLoading}
            onClick={() => void load(cursor, rows ?? [])}
          />
        </div>
      )}
      <PlusExportJobs workspaceSlug={workspaceSlug} kinds={["audit_log"]} />
    </div>
  );
});

function PlusAuditPage() {
  const { workspaceSlug = "" } = useParams();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE, workspaceSlug);

  return (
    <div className="inset-y-0 flex h-full w-full flex-row">
      <div className="relative flex size-full">
        <div className="hidden h-full md:block">
          <WorkspaceSettingsSidebarRoot />
        </div>
        {workspaceUserInfo && !isAdmin ? (
          <NotAuthorizedView section="settings" className="h-auto" />
        ) : (
          <SettingsContentWrapper header={<PlusSettingsHeader label="Journal d'audit" icon={AuditLogsOutline} />}>
            <PageHead title="Journal d'audit" />
            <section className="w-full">
              <SettingsHeading
                title="Journal d'audit"
                description="Qui a fait quoi, quand et sur quel objet : tâches, commentaires, cycles, pages, projets, membres et rôles, connexions, jetons d'API, webhooks, automatisations et GitHub. Cliquez sur une ligne pour voir l'avant / après."
              />
              <div className="mt-6 flex flex-col gap-6">
                <RetentionSettings workspaceSlug={workspaceSlug} />
                <AuditLogList workspaceSlug={workspaceSlug} />
              </div>
            </section>
          </SettingsContentWrapper>
        )}
      </div>
    </div>
  );
}

export default observer(PlusAuditPage);
