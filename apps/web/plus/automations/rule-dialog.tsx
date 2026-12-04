/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 3.5 : fenêtre de création / modification d'une règle « Quand… Si… Alors… ».
 */

import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { setToast } from "@plane/blocks/toast";
import { cn } from "@plane/utils";
import type { TOption, TProjectOptions } from "./project-options";
import type { TPlusCatalog, TPlusCondition, TPlusNode, TPlusRule, TPlusRuleDraft } from "./service";
import { GROUP_LABELS, OPERATOR_LABELS, PRIORITY_LABELS, plusAutomationService } from "./service";

export const inputClass =
  "w-full rounded-md border border-subtle bg-layer-1 px-2 py-1.5 text-body-sm-regular text-primary placeholder:text-placeholder disabled:opacity-60";
const sectionClass = "flex flex-col gap-2 rounded-md border border-subtle p-3";
const headingClass = "text-body-sm-medium text-primary";
const hintClass = "text-caption-md-regular text-tertiary";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  onSaved: (rule: TPlusRule) => void;
  workspaceSlug: string;
  projectId: string;
  catalog: TPlusCatalog;
  options: TProjectOptions;
  rule: TPlusRule | null;
};

let counter = 0;
const newKey = () => `row-${++counter}`;
const withKeys = <T extends { key?: string }>(rows: T[]): T[] => rows.map((r) => ({ ...r, key: r.key ?? newKey() }));

const emptyDraft = (): TPlusRuleDraft => ({
  name: "",
  description: "",
  trigger: { handler_name: "record_created", config: {} },
  conditions: null,
  actions: [{ handler_name: "add_comment", config: { text: "" }, key: newKey() }],
  is_enabled: true,
});

const toDraft = (rule: TPlusRule | null): TPlusRuleDraft =>
  rule && rule.trigger
    ? {
        name: rule.name,
        description: rule.description,
        trigger: rule.trigger,
        conditions: rule.conditions ? { ...rule.conditions, conditions: withKeys(rule.conditions.conditions) } : null,
        actions: withKeys(rule.actions),
        is_enabled: rule.is_enabled,
      }
    : emptyDraft();

const first = (value: unknown): string => (Array.isArray(value) ? String(value[0] ?? "") : String(value ?? ""));

function Choice(props: {
  label: string;
  value: string;
  options: TOption[];
  empty?: string;
  onChange: (value: string) => void;
}) {
  const { label, value, options, empty, onChange } = props;
  return (
    <select className={inputClass} aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
      {empty !== undefined && <option value="">{empty}</option>}
      {options.map((o) => (
        <option key={o.id} value={o.id}>
          {o.name}
        </option>
      ))}
    </select>
  );
}

function Checks(props: { label: string; options: TOption[]; value: string[]; onChange: (value: string[]) => void }) {
  const { label, options, value, onChange } = props;
  if (options.length === 0) return <span className={hintClass}>Aucun choix disponible dans ce projet.</span>;
  return (
    <div className="flex max-h-32 flex-wrap gap-x-4 gap-y-1 overflow-y-auto" role="group" aria-label={label}>
      {options.map((o) => (
        <label key={o.id} className="flex items-center gap-1.5 text-body-sm-regular text-primary">
          <input
            type="checkbox"
            checked={value.includes(o.id)}
            onChange={(e) => onChange(e.target.checked ? [...value, o.id] : value.filter((v) => v !== o.id))}
          />
          {o.name}
        </label>
      ))}
    </div>
  );
}

const PRIORITY_OPTIONS = Object.entries(PRIORITY_LABELS).map(([id, name]) => ({ id, name }));
const GROUP_OPTIONS = Object.entries(GROUP_LABELS)
  .filter(([id]) => id !== "triage")
  .map(([id, name]) => ({ id, name }));

function TriggerConfig(props: {
  node: TPlusNode;
  options: TProjectOptions;
  onChange: (config: TPlusNode["config"]) => void;
}) {
  const { node, options, onChange } = props;
  const config = node.config ?? {};
  switch (node.handler_name) {
    case "state_changed":
      return (
        <div className="grid grid-cols-2 gap-2">
          <Choice
            label="Vers l'état"
            value={first(config.to_state_ids)}
            options={options.states}
            empty="Vers n'importe quel état"
            onChange={(v) => onChange({ ...config, to_state_ids: v ? [v] : [] })}
          />
          <Choice
            label="Ou vers le groupe d'états"
            value={first(config.to_state_groups)}
            options={GROUP_OPTIONS}
            empty="Tous les groupes"
            onChange={(v) => onChange({ ...config, to_state_groups: v ? [v] : [] })}
          />
        </div>
      );
    case "priority_changed":
      return (
        <Choice
          label="Nouvelle priorité"
          value={first(config.to_priorities)}
          options={PRIORITY_OPTIONS}
          empty="N'importe quelle priorité"
          onChange={(v) => onChange({ to_priorities: v ? [v] : [] })}
        />
      );
    case "assignee_added":
      return (
        <Choice
          label="Responsable ajouté"
          value={first(config.assignee_ids)}
          options={options.members}
          empty="N'importe quel responsable"
          onChange={(v) => onChange({ assignee_ids: v ? [v] : [] })}
        />
      );
    case "label_added":
      return (
        <Choice
          label="Libellé ajouté"
          value={first(config.label_ids)}
          options={options.labels}
          empty="N'importe quel libellé"
          onChange={(v) => onChange({ label_ids: v ? [v] : [] })}
        />
      );
    case "added_to_cycle":
      return (
        <Choice
          label="Cycle"
          value={first(config.cycle_ids)}
          options={options.cycles}
          empty="N'importe quel cycle"
          onChange={(v) => onChange({ cycle_ids: v ? [v] : [] })}
        />
      );
    case "webhook_received":
      return (
        <p className={hintClass}>
          L&apos;adresse et le secret de l&apos;appel entrant se créent par l&apos;API (regenerate-webhook-secret).
        </p>
      );
    default:
      return null;
  }
}

const fieldOptions = (field: string, options: TProjectOptions): TOption[] | null => {
  if (field === "state_id") return options.states;
  if (field === "state_group") return GROUP_OPTIONS;
  if (field === "priority") return PRIORITY_OPTIONS;
  if (field === "assignee_ids" || field === "created_by_id") return options.members;
  if (field === "label_ids") return options.labels;
  if (field === "cycle_id") return options.cycles;
  return null;
};

function ConditionRow(props: {
  row: TPlusCondition;
  catalog: TPlusCatalog;
  options: TProjectOptions;
  onChange: (row: TPlusCondition) => void;
  onRemove: () => void;
}) {
  const { row, catalog, options, onChange, onRemove } = props;
  const choices = fieldOptions(row.field, options);
  const needsValue = row.operator !== "is_empty" && row.operator !== "is_not_empty";
  return (
    <div className="grid grid-cols-[1fr_1fr_1.4fr_auto] items-center gap-2">
      <select
        className={inputClass}
        aria-label="Champ"
        value={row.field}
        onChange={(e) => onChange({ field: e.target.value, operator: row.operator, value: "", key: row.key })}
      >
        {Object.entries(catalog.condition_fields).map(([key, label]) => (
          <option key={key} value={key}>
            {label}
          </option>
        ))}
      </select>
      <select
        className={inputClass}
        aria-label="Opérateur"
        value={row.operator}
        onChange={(e) => onChange({ ...row, operator: e.target.value })}
      >
        {catalog.operators.map((op) => (
          <option key={op} value={op}>
            {OPERATOR_LABELS[op] ?? op}
          </option>
        ))}
      </select>
      {!needsValue ? (
        <span />
      ) : choices ? (
        <Choice
          label="Valeur"
          value={first(row.value)}
          options={choices}
          empty="Choisir…"
          onChange={(v) => onChange({ ...row, value: v })}
        />
      ) : (
        <input
          className={inputClass}
          aria-label="Valeur"
          value={String(row.value ?? "")}
          placeholder="Texte"
          onChange={(e) => onChange({ ...row, value: e.target.value })}
        />
      )}
      <button
        type="button"
        className="px-1 text-tertiary hover:text-danger-primary"
        aria-label="Retirer la condition"
        onClick={onRemove}
      >
        ×
      </button>
    </div>
  );
}

function ActionConfig(props: {
  node: TPlusNode;
  options: TProjectOptions;
  onChange: (config: TPlusNode["config"]) => void;
}) {
  const { node, options, onChange } = props;
  const config = node.config ?? {};
  const mode = (config.mode as string) ?? "add";
  const modeSelect = (
    <select
      className={inputClass}
      aria-label="Mode"
      value={mode}
      onChange={(e) => onChange({ ...config, mode: e.target.value })}
    >
      <option value="add">Ajouter</option>
      <option value="remove">Retirer</option>
      <option value="set">Remplacer par</option>
    </select>
  );
  switch (node.handler_name) {
    case "change_state":
      return (
        <Choice
          label="État"
          value={String(config.state_id ?? "")}
          options={options.states}
          empty="Choisir un état…"
          onChange={(v) => onChange({ state_id: v })}
        />
      );
    case "change_priority":
      return (
        <Choice
          label="Priorité"
          value={String(config.priority ?? "")}
          options={PRIORITY_OPTIONS}
          empty="Choisir une priorité…"
          onChange={(v) => onChange({ priority: v })}
        />
      );
    case "change_assignees":
      return (
        <div className="flex flex-col gap-2">
          {modeSelect}
          <Checks
            label="Responsables"
            options={options.members}
            value={(config.assignee_ids as string[]) ?? []}
            onChange={(v) => onChange({ ...config, mode, assignee_ids: v })}
          />
        </div>
      );
    case "change_labels":
      return (
        <div className="flex flex-col gap-2">
          {modeSelect}
          <Checks
            label="Libellés"
            options={options.labels}
            value={(config.label_ids as string[]) ?? []}
            onChange={(v) => onChange({ ...config, mode, label_ids: v })}
          />
        </div>
      );
    case "add_comment":
      return (
        <div className="flex flex-col gap-1">
          <textarea
            className={cn(inputClass, "min-h-16")}
            aria-label="Texte du commentaire"
            value={String(config.text ?? "")}
            placeholder="Ex. {identifier} terminée, merci {actor} !"
            onChange={(e) => onChange({ text: e.target.value })}
          />
          <span className={hintClass}>
            Variables : {"{identifier}"} (WEB-12), {"{name}"} (titre), {"{actor}"} (auteur de l&apos;action),{" "}
            {"{event}"}.
          </span>
        </div>
      );
    case "move_to_cycle":
      return (
        <Choice
          label="Cycle"
          value={String(config.cycle_id ?? "")}
          options={[
            { id: "current", name: "Cycle en cours" },
            { id: "next", name: "Prochain cycle" },
            ...options.cycles,
          ]}
          empty="Choisir un cycle…"
          onChange={(v) => onChange({ cycle_id: v })}
        />
      );
    case "call_webhook":
      return (
        <div className="grid grid-cols-[2fr_1fr] gap-2">
          <input
            className={inputClass}
            aria-label="Adresse du webhook"
            value={String(config.url ?? "")}
            placeholder="https://…"
            onChange={(e) => onChange({ ...config, url: e.target.value })}
          />
          <input
            className={inputClass}
            aria-label="Secret (signature)"
            value={String(config.secret ?? "")}
            placeholder="Secret (facultatif)"
            onChange={(e) => onChange({ ...config, secret: e.target.value })}
          />
        </div>
      );
    default:
      return null;
  }
}

export const PlusRuleDialog = observer(function PlusRuleDialog(props: Props) {
  const { isOpen, onClose, onSaved, workspaceSlug, projectId, catalog, options, rule } = props;
  const [draft, setDraft] = useState<TPlusRuleDraft>(toDraft(rule));
  const [isSaving, setIsSaving] = useState(false);
  useEffect(() => {
    if (isOpen) setDraft(toDraft(rule));
  }, [isOpen, rule]);

  const set = (changes: Partial<TPlusRuleDraft>) => setDraft((d) => ({ ...d, ...changes }));
  const conditions = draft.conditions?.conditions ?? [];
  const setConditions = (rows: TPlusCondition[]) =>
    set({ conditions: rows.length ? { match: draft.conditions?.match ?? "all", conditions: rows } : null });
  const setAction = (index: number, node: TPlusNode) =>
    set({ actions: draft.actions.map((a, i) => (i === index ? node : a)) });

  const save = async () => {
    if (!draft.name.trim()) {
      setToast({ type: "error", title: "Donnez un nom à la règle" });
      return;
    }
    setIsSaving(true);
    try {
      const saved = await plusAutomationService.save(workspaceSlug, projectId, draft, rule?.id);
      setToast({ type: "success", title: rule ? "Règle enregistrée" : `Règle « ${saved.name} » créée` });
      onSaved(saved);
      onClose();
    } catch (error) {
      setToast({ type: "error", title: "Règle non enregistrée", message: (error as Error).message });
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent size="lg" aria-label="Règle automatique">
        <form
          className="flex min-h-0 flex-1 flex-col"
          onSubmit={(e) => {
            e.preventDefault();
            void save();
          }}
        >
          <DialogMain>
            <DialogHeader>
              <DialogHeading>
                <DialogTitle>{rule ? "Modifier la règle" : "Nouvelle règle"}</DialogTitle>
              </DialogHeading>
            </DialogHeader>
            <DialogBody tabIndex={0}>
              <div className="flex flex-col gap-3" data-testid="plus-rule-dialog">
                <input
                  className={inputClass}
                  aria-label="Nom de la règle"
                  value={draft.name}
                  placeholder="Ex. Bogue urgent : prendre en charge"
                  onChange={(e) => set({ name: e.target.value })}
                />
                <section className={sectionClass}>
                  <p className={headingClass}>Quand</p>
                  <select
                    className={inputClass}
                    aria-label="Déclencheur"
                    value={draft.trigger.handler_name}
                    onChange={(e) => set({ trigger: { handler_name: e.target.value, config: {} } })}
                  >
                    {catalog.triggers.map((t) => (
                      <option key={t.handler_name} value={t.handler_name}>
                        {t.label}
                      </option>
                    ))}
                  </select>
                  <TriggerConfig
                    node={draft.trigger}
                    options={options}
                    onChange={(config) => set({ trigger: { ...draft.trigger, config } })}
                  />
                </section>
                <section className={sectionClass}>
                  <div className="flex items-center justify-between gap-2">
                    <p className={headingClass}>Si (facultatif)</p>
                    {conditions.length > 1 && (
                      <select
                        className={cn(inputClass, "w-auto")}
                        aria-label="Combinaison des conditions"
                        value={draft.conditions?.match ?? "all"}
                        onChange={(e) => set({ conditions: { match: e.target.value as "all" | "any", conditions } })}
                      >
                        <option value="all">Toutes les conditions</option>
                        <option value="any">Au moins une condition</option>
                      </select>
                    )}
                  </div>
                  {conditions.map((row, index) => (
                    <ConditionRow
                      key={row.key ?? row.field}
                      row={row}
                      catalog={catalog}
                      options={options}
                      onChange={(next) => setConditions(conditions.map((r, i) => (i === index ? next : r)))}
                      onRemove={() => setConditions(conditions.filter((_, i) => i !== index))}
                    />
                  ))}
                  <button
                    type="button"
                    className="self-start text-body-xs-medium text-accent-primary hover:underline"
                    onClick={() =>
                      setConditions([...conditions, { field: "priority", operator: "is", value: "", key: newKey() }])
                    }
                  >
                    + Ajouter une condition
                  </button>
                </section>
                <section className={sectionClass}>
                  <p className={headingClass}>Alors</p>
                  {draft.actions.map((action, index) => (
                    <div
                      key={action.key ?? action.handler_name}
                      className="flex flex-col gap-2 rounded-sm bg-layer-2 p-2"
                    >
                      <div className="flex items-center gap-2">
                        <span className="text-caption-md-medium text-tertiary">{index + 1}.</span>
                        <select
                          className={inputClass}
                          aria-label="Action"
                          value={action.handler_name}
                          onChange={(e) =>
                            setAction(index, { handler_name: e.target.value, config: {}, key: action.key })
                          }
                        >
                          {catalog.actions.map((a) => (
                            <option key={a.handler_name} value={a.handler_name}>
                              {a.label}
                            </option>
                          ))}
                        </select>
                        {draft.actions.length > 1 && (
                          <button
                            type="button"
                            className="px-1 text-tertiary hover:text-danger-primary"
                            aria-label="Retirer l'action"
                            onClick={() => set({ actions: draft.actions.filter((_, i) => i !== index) })}
                          >
                            ×
                          </button>
                        )}
                      </div>
                      <ActionConfig
                        node={action}
                        options={options}
                        onChange={(config) => setAction(index, { ...action, config })}
                      />
                    </div>
                  ))}
                  <button
                    type="button"
                    className="self-start text-body-xs-medium text-accent-primary hover:underline"
                    onClick={() =>
                      set({
                        actions: [
                          ...draft.actions,
                          { handler_name: "change_priority", config: { priority: "" }, key: newKey() },
                        ],
                      })
                    }
                  >
                    + Ajouter une action
                  </button>
                </section>
                <label className="flex items-center gap-2 text-body-sm-regular text-primary">
                  <input
                    type="checkbox"
                    checked={draft.is_enabled}
                    onChange={(e) => set({ is_enabled: e.target.checked })}
                  />
                  Activer la règle dès l&apos;enregistrement
                </label>
              </div>
            </DialogBody>
          </DialogMain>
          <DialogActions>
            <Button stretch="auto" variant="secondary" size="lg" type="button" onClick={onClose} label="Annuler" />
            <Button
              stretch="auto"
              variant="primary"
              size="lg"
              type="submit"
              loading={isSaving}
              label={isSaving ? "Enregistrement…" : "Enregistrer"}
            />
          </DialogActions>
        </form>
      </DialogContent>
    </Dialog>
  );
});
