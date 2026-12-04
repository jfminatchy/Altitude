/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 3.5 : Réglages du projet > Règles automatiques (route déclarée dans app/routes/extended.ts).
 * Liste des règles (activer, modifier, supprimer) et historique des exécutions.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "react-router";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { Switch } from "@makeplane/propel/components/switch";
import { AutomationsOutline } from "@makeplane/propel/icons";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { cn } from "@plane/utils";
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
import { PlusSettingsHeader } from "@/plus/templates/settings-header";
import type { TProjectOptions } from "./project-options";
import { nameOf, useProjectOptions } from "./project-options";
import { PlusRuleDialog } from "./rule-dialog";
import type { TPlusCatalog, TPlusRule, TPlusRun, TPlusRunStatus } from "./service";
import { GROUP_LABELS, OPERATOR_LABELS, PRIORITY_LABELS, plusAutomationService } from "./service";

const DATE_TIME = new Intl.DateTimeFormat("fr-FR", { dateStyle: "short", timeStyle: "short" });

const RUN_STATUS: Record<TPlusRunStatus, { label: string; className: string }> = {
  running: { label: "En cours", className: "bg-warning-subtle text-warning-primary" },
  succeeded: { label: "Réussie", className: "bg-success-subtle text-success-primary" },
  failed: { label: "Échec", className: "bg-danger-subtle text-danger-primary" },
  skipped: { label: "Ignorée", className: "bg-layer-3 text-tertiary" },
};

const STEP_LABELS: Record<string, string> = {
  "run.started": "Événement reçu",
  "trigger.matched": "Déclencheur",
  "condition.passed": "Condition remplie",
  "condition.failed": "Condition non remplie",
  "action.executed": "Action",
  "action.failed": "Action en échec",
  "run.skipped": "Arrêt",
};

const list = (value: unknown) => (Array.isArray(value) ? value : value ? [value] : []);

/** Phrase lisible : « Quand … · Si … · Alors … ». */
const describe = (rule: TPlusRule, catalog: TPlusCatalog, options: TProjectOptions) => {
  const label = (kind: "triggers" | "actions", name?: string) =>
    catalog[kind].find((h) => h.handler_name === name)?.label ?? name ?? "?";
  const trigger = rule.trigger;
  let when = label("triggers", trigger?.handler_name);
  const tc = trigger?.config ?? {};
  if (list(tc.to_state_ids).length)
    when += ` (vers ${list(tc.to_state_ids)
      .map((s) => nameOf(options.states, s))
      .join(", ")})`;
  if (list(tc.to_state_groups).length)
    when += ` (vers ${list(tc.to_state_groups)
      .map((g) => GROUP_LABELS[g] ?? g)
      .join(", ")})`;
  if (list(tc.to_priorities).length)
    when += ` (${list(tc.to_priorities)
      .map((p) => PRIORITY_LABELS[p] ?? p)
      .join(", ")})`;
  const conditions = (rule.conditions?.conditions ?? []).map((c) => {
    const field = catalog.condition_fields[c.field] ?? c.field;
    const values = list(c.value).map((v) =>
      c.field === "priority"
        ? (PRIORITY_LABELS[v] ?? v)
        : c.field === "state_group"
          ? (GROUP_LABELS[v] ?? v)
          : c.field === "state_id"
            ? nameOf(options.states, v)
            : c.field === "label_ids"
              ? nameOf(options.labels, v)
              : c.field === "assignee_ids" || c.field === "created_by_id"
                ? nameOf(options.members, v)
                : String(v)
    );
    return `${field.toLowerCase()} ${OPERATOR_LABELS[c.operator] ?? c.operator} ${values.join(", ")}`.trim();
  });
  const actions = rule.actions.map((a) => label("actions", a.handler_name).toLowerCase());
  return { when, conditions, actions, match: rule.conditions?.match ?? "all" };
};

const RunHistory = observer(function RunHistory(props: { workspaceSlug: string; projectId: string; ruleId?: string }) {
  const { workspaceSlug, projectId, ruleId } = props;
  const { data } = useSWR(`PLUS_AUTOMATION_RUNS_${projectId}_${ruleId ?? "all"}`, () =>
    plusAutomationService.runs(workspaceSlug, projectId, ruleId)
  );
  const [openId, setOpenId] = useState<string | null>(null);
  if (!data) return <Loader.Item height="120px" />;
  if (data.length === 0) return <p className="text-body-sm-regular text-tertiary">Aucune exécution pour le moment.</p>;
  return (
    <div
      className="flex flex-col divide-y divide-subtle rounded-md border border-subtle"
      data-testid="plus-automation-runs"
    >
      {data.map((run: TPlusRun) => (
        <div key={run.id} className="flex flex-col gap-1 px-3 py-2">
          <button
            type="button"
            className="flex w-full flex-wrap items-center gap-2 text-left"
            onClick={() => setOpenId(openId === run.id ? null : run.id)}
          >
            <span className={cn("rounded-sm px-1.5 py-0.5 text-caption-sm-medium", RUN_STATUS[run.status].className)}>
              {RUN_STATUS[run.status].label}
            </span>
            <span className="text-body-sm-medium text-primary">{run.automation_name}</span>
            <span className="text-body-sm-regular text-secondary">· {run.work_item || "—"}</span>
            <span className="ml-auto text-body-xs-regular text-tertiary">
              {DATE_TIME.format(new Date(run.started_at))}
            </span>
          </button>
          <p className="text-body-xs-regular text-tertiary">{run.message}</p>
          {openId === run.id && (
            <ol className="ml-4 list-decimal text-body-xs-regular text-secondary">
              {run.steps.map((step) => (
                <li key={`${step.created_at}-${step.verb}-${step.node_id ?? ""}-${step.detail}`}>
                  {STEP_LABELS[step.verb] ?? step.verb}
                  {step.node_name ? ` — ${step.node_name}` : ""}
                  {step.detail ? ` : ${step.detail}` : ""}
                </li>
              ))}
            </ol>
          )}
        </div>
      ))}
    </div>
  );
});

function PlusRulesPage() {
  const { workspaceSlug = "", projectId = "" } = useParams();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const { currentProjectDetails } = useProject();
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT, workspaceSlug, projectId);
  const isMember = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.PROJECT,
    workspaceSlug,
    projectId
  );
  const options = useProjectOptions(workspaceSlug, projectId);
  const { data: catalog } = useSWR(`PLUS_AUTOMATION_CATALOG_${workspaceSlug}`, () =>
    plusAutomationService.catalog(workspaceSlug)
  );
  const rulesKey = `PLUS_AUTOMATION_RULES_${projectId}`;
  const { data: rules, mutate } = useSWR(isMember ? rulesKey : null, () =>
    plusAutomationService.rules(workspaceSlug, projectId)
  );
  const [editing, setEditing] = useState<TPlusRule | null | undefined>(undefined);

  if (workspaceUserInfo && !isMember) {
    return <NotAuthorizedView section="settings" isProjectView className="h-auto" />;
  }

  const toggle = async (rule: TPlusRule, isEnabled: boolean) => {
    try {
      const updated = await plusAutomationService.setEnabled(workspaceSlug, projectId, rule.id, isEnabled);
      await mutate(
        (rules ?? []).map((r) => (r.id === rule.id ? updated : r)),
        { revalidate: false }
      );
    } catch (error) {
      setToast({ type: "error", title: "Règle non modifiée", message: (error as Error).message });
    }
  };

  const remove = async (rule: TPlusRule) => {
    if (!window.confirm(`Supprimer la règle « ${rule.name} » et son historique ?`)) return;
    try {
      await plusAutomationService.remove(workspaceSlug, projectId, rule.id);
      await mutate();
      setToast({ type: "success", title: "Règle supprimée" });
    } catch (error) {
      setToast({ type: "error", title: "Règle non supprimée", message: (error as Error).message });
    }
  };

  return (
    <SettingsContentWrapper header={<PlusSettingsHeader label="Règles automatiques" icon={AutomationsOutline} />}>
      <PageHead
        title={currentProjectDetails?.name ? `${currentProjectDetails.name} - Règles automatiques` : undefined}
      />
      <section className="w-full">
        <SettingsHeading
          title="Règles automatiques"
          description="Quand un événement se produit sur une tâche (création, changement d'état, commentaire, pull request fusionnée…), si les conditions sont remplies, alors les actions s'exécutent. Une règle ne se redéclenche jamais sur ses propres modifications."
        />
        <div className="mt-6 flex flex-col gap-8">
          <div className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <p className="text-body-md-medium text-primary">Règles du projet</p>
              {isAdmin && catalog && (
                <Button
                  variant="primary"
                  size="md"
                  stretch="auto"
                  label="Nouvelle règle"
                  onClick={() => setEditing(null)}
                />
              )}
            </div>
            {!rules || !catalog ? (
              <Loader className="flex flex-col gap-2">
                <Loader.Item height="80px" />
                <Loader.Item height="80px" />
              </Loader>
            ) : rules.length === 0 ? (
              <p className="rounded-md border border-dashed border-subtle p-6 text-center text-body-sm-regular text-tertiary">
                Aucune règle. {isAdmin ? "Créez-en une avec « Nouvelle règle »." : ""}
              </p>
            ) : (
              rules.map((rule) => {
                const text = describe(rule, catalog, options);
                return (
                  <div
                    key={rule.id}
                    className={cn("flex flex-col gap-2 rounded-md border border-subtle bg-layer-1 p-4", {
                      "opacity-70": !rule.is_enabled,
                    })}
                    data-testid="plus-rule"
                  >
                    <div className="flex items-start justify-between gap-4">
                      <div className="flex flex-col gap-0.5">
                        <p className="text-body-sm-medium text-primary">{rule.name}</p>
                        {rule.description && <p className="text-body-xs-regular text-tertiary">{rule.description}</p>}
                      </div>
                      <Switch
                        size="md"
                        checked={rule.is_enabled}
                        disabled={!isAdmin}
                        onCheckedChange={(checked) => void toggle(rule, checked)}
                        aria-label={`Activer « ${rule.name} »`}
                      />
                    </div>
                    <div className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-body-sm-regular">
                      <span className="font-medium text-accent-primary">Quand</span>
                      <span className="text-primary">{text.when}</span>
                      {text.conditions.length > 0 && (
                        <>
                          <span className="font-medium text-accent-primary">Si</span>
                          <span className="text-primary">
                            {text.conditions.join(text.match === "all" ? " et " : " ou ")}
                          </span>
                        </>
                      )}
                      <span className="font-medium text-accent-primary">Alors</span>
                      <span className="text-primary">{text.actions.join(", puis ")}</span>
                    </div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-body-xs-regular text-tertiary">
                        {rule.run_count} exécution(s)
                        {rule.last_run_at ? ` · dernière le ${DATE_TIME.format(new Date(rule.last_run_at))}` : ""}
                        {!rule.editable ? " · construite par l'API (graphe)" : ""}
                      </span>
                      {isAdmin && (
                        <div className="flex gap-2">
                          {rule.editable && (
                            <Button
                              variant="secondary"
                              size="sm"
                              stretch="auto"
                              label="Modifier"
                              onClick={() => setEditing(rule)}
                            />
                          )}
                          <Button
                            variant="secondary"
                            size="sm"
                            stretch="auto"
                            label="Supprimer"
                            onClick={() => void remove(rule)}
                          />
                        </div>
                      )}
                    </div>
                  </div>
                );
              })
            )}
          </div>
          <div className="flex flex-col gap-3">
            <p className="text-body-md-medium text-primary">Historique des exécutions</p>
            <RunHistory workspaceSlug={workspaceSlug} projectId={projectId} />
          </div>
        </div>
      </section>
      {catalog && editing !== undefined && (
        <PlusRuleDialog
          isOpen
          onClose={() => setEditing(undefined)}
          onSaved={() => void mutate()}
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          catalog={catalog}
          options={options}
          rule={editing}
        />
      )}
    </SettingsContentWrapper>
  );
}

export default observer(PlusRulesPage);
