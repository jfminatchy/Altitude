/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 1.3 et 1.4 : réglages d'automatisation des cycles, dans Réglages du projet > Automatisations.
 */

import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { Switch } from "@makeplane/propel/components/switch";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { cn } from "@plane/utils";
import { AutomationPanel, AutomationPanelRow } from "@/components/automation/automation-panel";
import { SettingsBoxedControlItem } from "@/components/settings/boxed-control-item";
import { useCycle } from "@/hooks/store/use-cycle";
import type { TPlusCycleSettings } from "./service";
import { plusCycleService } from "./service";

type Props = {
  workspaceSlug: string;
  projectId: string;
  isAdmin: boolean;
};

type NumberField = "cycle_duration_days" | "gap_days" | "upcoming_count";

const NUMBER_FIELDS: { key: NumberField; label: string; min: number; max: number; suffix: string }[] = [
  { key: "cycle_duration_days", label: "Durée d'un cycle", min: 1, max: 90, suffix: "jours" },
  { key: "gap_days", label: "Pause entre deux cycles", min: 0, max: 30, suffix: "jours" },
  { key: "upcoming_count", label: "Cycles à venir toujours prêts", min: 1, max: 10, suffix: "cycles" },
];

const inputClass =
  "w-full rounded-md border border-subtle bg-layer-1 px-2 py-1.5 text-body-sm-regular text-primary disabled:opacity-60";

export const PlusCycleAutomations = observer(function PlusCycleAutomations(props: Props) {
  const { workspaceSlug, projectId, isAdmin } = props;
  const { fetchAllCycles } = useCycle();
  const swrKey = `PLUS_CYCLE_SETTINGS_${projectId}`;
  const { data, mutate } = useSWR(swrKey, () => plusCycleService.getSettings(workspaceSlug, projectId));
  // Brouillon local pour les champs texte et nombre : enregistrés à la sortie du champ.
  const [draft, setDraft] = useState<Partial<TPlusCycleSettings>>({});
  useEffect(() => setDraft({}), [data]);

  const save = async (changes: Partial<TPlusCycleSettings>) => {
    try {
      const updated = await plusCycleService.updateSettings(workspaceSlug, projectId, changes);
      await mutate(updated, { revalidate: false });
      const created = updated.created_cycle_ids?.length ?? 0;
      if (created > 0) {
        await fetchAllCycles(workspaceSlug, projectId);
        setToast({ type: "success", title: `${created} cycle(s) créé(s)` });
      }
    } catch (error) {
      setToast({ type: "error", title: "Réglage non enregistré", message: (error as Error).message });
    }
  };

  if (!data) {
    return (
      <Loader className="flex flex-col gap-4">
        <Loader.Item height="70px" />
        <Loader.Item height="70px" />
      </Loader>
    );
  }

  const value = { ...data, ...draft };

  return (
    <>
      <SettingsBoxedControlItem
        title="Reporter les tâches non terminées"
        description="À la fin d'un cycle, ses tâches non terminées passent automatiquement dans le cycle suivant. Seuls les cycles qui se terminent après l'activation sont concernés."
        control={
          <Switch
            size="md"
            checked={data.auto_transfer}
            onCheckedChange={(checked) => void save({ auto_transfer: checked })}
            disabled={!isAdmin}
            aria-label="Reporter les tâches non terminées"
          />
        }
      />
      <div>
        <SettingsBoxedControlItem
          title="Planifier les cycles automatiquement"
          description="Crée à l'avance les cycles suivants, à la suite les uns des autres, pour toujours en avoir de prêts."
          className={cn({ "rounded-b-none": data.auto_schedule })}
          control={
            <Switch
              size="md"
              checked={data.auto_schedule}
              onCheckedChange={(checked) => void save({ auto_schedule: checked })}
              disabled={!isAdmin}
              aria-label="Planifier les cycles automatiquement"
            />
          }
        />
        <AutomationPanel isOpen={data.auto_schedule}>
          {NUMBER_FIELDS.map((field) => (
            <AutomationPanelRow key={field.key} label={`${field.label} (${field.suffix})`}>
              <input
                type="number"
                className={inputClass}
                min={field.min}
                max={field.max}
                value={value[field.key]}
                disabled={!isAdmin}
                onChange={(e) => setDraft((d) => ({ ...d, [field.key]: Number(e.target.value) }))}
                onBlur={() => {
                  const next = draft[field.key];
                  if (next !== undefined && next !== data[field.key]) void save({ [field.key]: next });
                }}
              />
            </AutomationPanelRow>
          ))}
          <AutomationPanelRow label="Nom des cycles ({n} = numéro)">
            <input
              type="text"
              className={inputClass}
              maxLength={100}
              value={value.name_template}
              disabled={!isAdmin}
              onChange={(e) => setDraft((d) => ({ ...d, name_template: e.target.value }))}
              onBlur={() => {
                const next = draft.name_template;
                if (next !== undefined && next !== data.name_template) void save({ name_template: next });
              }}
            />
          </AutomationPanelRow>
        </AutomationPanel>
      </div>
    </>
  );
});
