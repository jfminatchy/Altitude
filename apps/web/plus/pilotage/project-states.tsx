/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 1.15 : état de chaque projet dans la liste des projets, filtre par état,
 * gestion des états de l'espace (administrateurs).
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { makeAutoObservable } from "mobx";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import { useUserPermissions } from "@/hooks/store/user";
import type { TPlusProjectState, TPlusStateGroup } from "./service";
import { plusPilotageService } from "./service";
import { PlusStateBadge, STATE_GROUP_LABELS, inputClass } from "./ui";

export const statesKey = (workspaceSlug: string) => `PLUS_PROJECT_STATES_${workspaceSlug}`;
export const pilotageKey = (workspaceSlug: string) => `PLUS_PROJECTS_PILOTAGE_${workspaceSlug}`;

export const usePlusProjectStates = (workspaceSlug: string | undefined) =>
  useSWR(workspaceSlug ? statesKey(workspaceSlug) : null, () => plusPilotageService.states(workspaceSlug ?? ""), {
    revalidateOnFocus: false,
  });

/** État et dates de tous les projets de l'espace : une seule requête partagée par les cartes. */
export const usePlusProjectsPilotage = (workspaceSlug: string | undefined) =>
  useSWR(
    workspaceSlug ? pilotageKey(workspaceSlug) : null,
    () => plusPilotageService.projectsPilotage(workspaceSlug ?? ""),
    { revalidateOnFocus: false }
  );

/** Filtre par état de la liste des projets (états cochés ; vide = pas de filtre). */
class PlusProjectStateFilterStore {
  stateIds: string[] = [];

  constructor() {
    makeAutoObservable(this);
  }

  toggle(stateId: string) {
    this.stateIds = this.stateIds.includes(stateId)
      ? this.stateIds.filter((id) => id !== stateId)
      : [...this.stateIds, stateId];
  }

  clear() {
    this.stateIds = [];
  }
}

export const plusProjectStateFilter = new PlusProjectStateFilterStore();

/** Accroche de components/project/card-list.tsx : ne garde que les projets des états cochés. */
export const usePlusFilteredProjectIds = (projectIds: string[] | undefined): string[] | undefined => {
  const { workspaceSlug } = useParams();
  const { data } = usePlusProjectsPilotage(workspaceSlug?.toString());
  const selected = plusProjectStateFilter.stateIds;
  if (!projectIds || selected.length === 0 || !data) return projectIds;
  const stateOf = new Map(data.map((row) => [row.project_id, row.state_id]));
  return projectIds.filter((id) => selected.includes(stateOf.get(id) ?? ""));
};

/** Accroche de components/project/card.tsx : pastille de l'état du projet. */
export const PlusProjectStateBadge = observer(function PlusProjectStateBadge(props: { projectId: string }) {
  const { workspaceSlug } = useParams();
  const { data } = usePlusProjectsPilotage(workspaceSlug?.toString());
  const row = data?.find((r) => r.project_id === props.projectId);
  return <PlusStateBadge state={row?.state} />;
});

/** Accroche de components/project/header.tsx : filtre « État » et gestion des états. */
export const PlusProjectStateFilter = observer(function PlusProjectStateFilter() {
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString();
  const { data: states } = usePlusProjectStates(slug);
  const { allowPermissions } = useUserPermissions();
  const [isManaging, setIsManaging] = useState(false);
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const selected = plusProjectStateFilter.stateIds;

  if (!slug) return null;
  return (
    <>
      <details className="relative">
        <summary className="flex h-7 cursor-pointer list-none items-center gap-1.5 rounded-md border border-subtle px-2 text-body-xs-medium text-secondary hover:bg-layer-1-hover">
          État{selected.length > 0 ? ` (${selected.length})` : ""}
        </summary>
        <div className="absolute right-0 z-20 mt-1 flex w-60 flex-col gap-1 rounded-md border border-subtle bg-surface-1 p-2 shadow-raised-200">
          {(states ?? []).map((state) => (
            <label
              key={state.id}
              className="flex cursor-pointer items-center gap-2 rounded px-1 py-1 text-body-xs-regular hover:bg-layer-1-hover"
            >
              <input
                type="checkbox"
                checked={selected.includes(state.id)}
                onChange={() => plusProjectStateFilter.toggle(state.id)}
              />
              <span className="size-2 rounded-full" style={{ background: state.color }} />
              <span className="flex-1 truncate">{state.name}</span>
              <span className="text-tertiary">{state.project_count ?? 0}</span>
            </label>
          ))}
          <div className="mt-1 flex justify-between border-t border-subtle pt-2">
            <button
              type="button"
              className="text-body-xs-medium text-secondary hover:underline disabled:opacity-50"
              disabled={selected.length === 0}
              onClick={() => plusProjectStateFilter.clear()}
            >
              Tout afficher
            </button>
            {isAdmin && (
              <button
                type="button"
                className="text-body-xs-medium text-accent-primary hover:underline"
                onClick={() => setIsManaging(true)}
              >
                Gérer les états
              </button>
            )}
          </div>
        </div>
      </details>
      {isManaging && <PlusProjectStatesDialog workspaceSlug={slug} onClose={() => setIsManaging(false)} />}
    </>
  );
});

const GROUPS = Object.entries(STATE_GROUP_LABELS) as [TPlusStateGroup, string][];

/** Fenêtre de gestion des états de projet de l'espace (administrateurs). */
export const PlusProjectStatesDialog = observer(function PlusProjectStatesDialog(props: {
  workspaceSlug: string;
  onClose: () => void;
}) {
  const { workspaceSlug, onClose } = props;
  const { data: states, mutate } = usePlusProjectStates(workspaceSlug);
  const { mutate: refreshProjects } = usePlusProjectsPilotage(workspaceSlug);
  const [draft, setDraft] = useState({ name: "", color: "#6366f1", group: "started" as TPlusStateGroup });
  const [isSubmitting, setIsSubmitting] = useState(false);

  const run = async (action: () => Promise<unknown>, success?: string) => {
    try {
      await action();
      await Promise.all([mutate(), refreshProjects()]);
      if (success) setToast({ type: "success", title: success });
    } catch (error) {
      setToast({ type: "error", title: "Action impossible", message: (error as Error).message });
    }
  };

  const save = (state: TPlusProjectState, data: Partial<TPlusProjectState>) =>
    run(() => plusPilotageService.updateState(workspaceSlug, state.id, data));

  const add = async () => {
    setIsSubmitting(true);
    await run(async () => {
      await plusPilotageService.createState(workspaceSlug, draft);
      setDraft({ ...draft, name: "" });
    }, "État ajouté");
    setIsSubmitting(false);
  };

  return (
    <ConfirmDialog
      isOpen
      handleClose={onClose}
      handleSubmit={onClose}
      isSubmitting={isSubmitting}
      variant="primary"
      hideIcon
      title="États de projet"
      primaryButtonText={{ default: "Fermer", loading: "…" }}
      secondaryButtonText="Annuler"
      content={
        <span className="flex flex-col gap-3">
          <span className="text-body-xs-regular text-tertiary">
            L&apos;état par défaut s&apos;applique aux projets qui n&apos;en ont pas reçu. Supprimer un état renvoie ses
            projets à l&apos;état par défaut.
          </span>
          <ul className="flex flex-col gap-2">
            {(states ?? []).map((state) => (
              <li key={state.id} className="flex items-center gap-2">
                <input
                  type="color"
                  aria-label={`Couleur de ${state.name}`}
                  className="h-7 w-8 shrink-0 cursor-pointer rounded border border-subtle bg-transparent"
                  defaultValue={state.color}
                  onBlur={(e) => e.target.value !== state.color && save(state, { color: e.target.value })}
                />
                <input
                  className={inputClass}
                  aria-label="Nom de l'état"
                  defaultValue={state.name}
                  maxLength={100}
                  onBlur={(e) => e.target.value.trim() !== state.name && save(state, { name: e.target.value })}
                />
                <select
                  className="rounded-md border border-subtle bg-layer-1 px-1 py-1.5 text-body-xs-regular"
                  aria-label="Groupe"
                  value={state.group}
                  onChange={(e) => save(state, { group: e.target.value as TPlusStateGroup })}
                >
                  {GROUPS.map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
                <label className="flex shrink-0 items-center gap-1 text-caption-md-regular text-secondary">
                  <input
                    type="radio"
                    name="plus-default-state"
                    checked={state.default}
                    onChange={() => save(state, { default: true })}
                  />
                  Défaut
                </label>
                <button
                  type="button"
                  className="shrink-0 text-body-xs-medium text-danger-primary hover:underline disabled:opacity-40"
                  disabled={state.default}
                  onClick={() => run(() => plusPilotageService.deleteState(workspaceSlug, state.id), "État supprimé")}
                >
                  Supprimer
                </button>
              </li>
            ))}
          </ul>
          <span className="flex items-center gap-2 border-t border-subtle pt-3">
            <input
              type="color"
              aria-label="Couleur du nouvel état"
              className="h-7 w-8 shrink-0 cursor-pointer rounded border border-subtle bg-transparent"
              value={draft.color}
              onChange={(e) => setDraft({ ...draft, color: e.target.value })}
            />
            <input
              className={inputClass}
              placeholder="Nouvel état, ex. : En recette"
              value={draft.name}
              maxLength={100}
              onChange={(e) => setDraft({ ...draft, name: e.target.value })}
            />
            <select
              className="rounded-md border border-subtle bg-layer-1 px-1 py-1.5 text-body-xs-regular"
              aria-label="Groupe du nouvel état"
              value={draft.group}
              onChange={(e) => setDraft({ ...draft, group: e.target.value as TPlusStateGroup })}
            >
              {GROUPS.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
            <button
              type="button"
              className="shrink-0 text-body-xs-medium text-accent-primary hover:underline disabled:opacity-40"
              disabled={!draft.name.trim() || isSubmitting}
              onClick={add}
            >
              Ajouter
            </button>
          </span>
        </span>
      }
    />
  );
});
