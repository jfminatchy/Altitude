/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 1.19 : initiatives. Un objectif qui regroupe des projets et des tâches (Plane CE n'a pas
 * d'épopées), avec responsable, dates, état, avancement agrégé et fil des mises à jour.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { ExistingIssuesListModal } from "@/components/core/modals/existing-issues-list-modal";
import { useAppRouter } from "@/hooks/use-app-router";
import {
  PlusCard,
  PlusProgressBar,
  PlusUpdateStatusBadge,
  UPDATE_STATUSES,
  formatDate,
  formatDateTime,
} from "@/plus/pilotage/ui";
import type { TPlusInitiative, TPlusInitiativeState, TPlusUpdateStatus } from "./service";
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
  textToHtml,
  useWorkspaceOptions,
} from "./ui";

export const INITIATIVE_STATES: { value: TPlusInitiativeState; label: string; color: string }[] = [
  { value: "DRAFT", label: "Brouillon", color: "#a3a3a3" },
  { value: "PLANNED", label: "Planifiée", color: "#3b82f6" },
  { value: "ACTIVE", label: "En cours", color: "#f59e0b" },
  { value: "COMPLETED", label: "Terminée", color: "#16a34a" },
  { value: "CLOSED", label: "Clôturée", color: "#6b7280" },
];

export function PlusInitiativeStateBadge(props: { state: TPlusInitiativeState }) {
  const state = INITIATIVE_STATES.find((s) => s.value === props.state) ?? INITIATIVE_STATES[0];
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-subtle px-2 py-0.5 text-caption-md-medium text-secondary">
      <span className="size-2 rounded-full" style={{ background: state.color }} />
      {state.label}
    </span>
  );
}

const InitiativeDialog = observer(function InitiativeDialog(props: {
  workspaceSlug: string;
  initiative: TPlusInitiative | null;
  onClose: () => void;
  onSaved: (initiative: TPlusInitiative) => void;
}) {
  const { initiative, workspaceSlug } = props;
  const { members, projects } = useWorkspaceOptions();
  const { data: labels, mutate: mutateLabels } = useSWR(`PLUS_INITIATIVE_LABELS_${workspaceSlug}`, () =>
    plusPortfolioService.initiativeLabels(workspaceSlug)
  );
  const [draft, setDraft] = useState({
    name: initiative?.name ?? "",
    description: initiative?.description_stripped ?? "",
    state: initiative?.state ?? ("PLANNED" as TPlusInitiativeState),
    start_date: initiative?.start_date ?? "",
    end_date: initiative?.end_date ?? "",
    lead_id: initiative?.lead_id ?? "",
  });
  const [projectIds, setProjectIds] = useState<string[]>(initiative?.project_ids ?? []);
  const [labelIds, setLabelIds] = useState<string[]>(initiative?.label_ids ?? []);
  const [newLabel, setNewLabel] = useState("");
  const set = (patch: Partial<typeof draft>) => setDraft((d) => ({ ...d, ...patch }));
  const save = async () => {
    const data = {
      name: draft.name,
      description_html: textToHtml(draft.description),
      state: draft.state,
      start_date: draft.start_date || null,
      end_date: draft.end_date || null,
      lead_id: draft.lead_id || null,
      project_ids: projectIds,
      label_ids: labelIds,
    };
    try {
      const saved = initiative
        ? await plusPortfolioService.updateInitiative(workspaceSlug, initiative.id, data)
        : await plusPortfolioService.createInitiative(workspaceSlug, data);
      setToast({
        type: "success",
        title: initiative ? "Initiative enregistrée" : `Initiative « ${saved.name} » créée`,
      });
      props.onSaved(saved);
      props.onClose();
    } catch (error) {
      fail("Initiative non enregistrée")(error);
    }
  };
  const addLabel = async () => {
    if (!newLabel.trim()) return;
    try {
      const label = await plusPortfolioService.createInitiativeLabel(workspaceSlug, {
        name: newLabel.trim(),
        color: "#7c3aed",
      });
      await mutateLabels();
      setLabelIds((ids) => [...ids, label.id]);
      setNewLabel("");
    } catch (error) {
      fail("Étiquette non créée")(error);
    }
  };
  return (
    <PlusFormDialog
      title={initiative ? "Modifier l'initiative" : "Nouvelle initiative"}
      onClose={props.onClose}
      onSubmit={save}
      size="lg"
    >
      <PlusField label="Nom">
        <input
          className={inputClass}
          value={draft.name}
          onChange={(e) => set({ name: e.target.value })}
          placeholder="Ex. Lancement 2027"
        />
      </PlusField>
      <PlusField label="Objectif">
        <textarea
          className={`${inputClass} min-h-16`}
          value={draft.description}
          onChange={(e) => set({ description: e.target.value })}
        />
      </PlusField>
      <div className="grid grid-cols-2 gap-3">
        <PlusField label="État">
          <select
            className={inputClass}
            value={draft.state}
            onChange={(e) => set({ state: e.target.value as TPlusInitiativeState })}
          >
            {INITIATIVE_STATES.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>
        </PlusField>
        <PlusField label="Responsable">
          <select className={inputClass} value={draft.lead_id} onChange={(e) => set({ lead_id: e.target.value })}>
            <option value="">—</option>
            {members.map((m) => (
              <option key={m.id} value={m.id}>
                {m.label}
              </option>
            ))}
          </select>
        </PlusField>
        <PlusField label="Début">
          <input
            type="date"
            className={inputClass}
            value={draft.start_date}
            onChange={(e) => set({ start_date: e.target.value })}
          />
        </PlusField>
        <PlusField label="Fin">
          <input
            type="date"
            className={inputClass}
            value={draft.end_date}
            onChange={(e) => set({ end_date: e.target.value })}
          />
        </PlusField>
      </div>
      <PlusChecklist label="Projets" options={projects} value={projectIds} onChange={setProjectIds} />
      <PlusChecklist
        label="Étiquettes"
        options={(labels ?? []).map((l) => ({ id: l.id, label: l.name }))}
        value={labelIds}
        onChange={setLabelIds}
        emptyText="Aucune étiquette d'initiative."
      />
      <div className="flex gap-2">
        <input
          className={inputClass}
          value={newLabel}
          onChange={(e) => setNewLabel(e.target.value)}
          placeholder="Nouvelle étiquette"
          aria-label="Nouvelle étiquette"
        />
        <Button
          size="sm"
          stretch="auto"
          variant="secondary"
          type="button"
          label="Ajouter"
          onClick={() => void addLabel()}
        />
      </div>
    </PlusFormDialog>
  );
});

export const PlusInitiativesPage = observer(function PlusInitiativesPage() {
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const router = useAppRouter();
  const { memberName } = useWorkspaceOptions();
  const { data, mutate } = useSWR(slug ? `PLUS_INITIATIVES_${slug}` : null, () =>
    plusPortfolioService.initiatives(slug)
  );
  const [creating, setCreating] = useState(false);
  return (
    <div className="flex h-full flex-col gap-5 overflow-y-auto p-6">
      <PlusPageHeading
        title="Initiatives"
        description="Une initiative est un objectif qui regroupe plusieurs projets et des tâches. Son avancement agrège les tâches de ses projets et celles rattachées directement."
        action={
          <Button
            size="sm"
            stretch="auto"
            variant="primary"
            label="Nouvelle initiative"
            onClick={() => setCreating(true)}
          />
        }
      />
      {!data && (
        <Loader className="h-32 w-full">
          <Loader.Item height="100%" />
        </Loader>
      )}
      {data && data.length === 0 && <PlusEmpty>Aucune initiative pour l&apos;instant.</PlusEmpty>}
      {data && data.length > 0 && (
        <div className="overflow-x-auto rounded-lg border border-subtle">
          <table className="w-full text-body-xs-regular">
            <thead className="bg-layer-2 text-left text-tertiary">
              <tr>
                <th className="px-3 py-2 font-medium">Initiative</th>
                <th className="px-3 py-2 font-medium">État</th>
                <th className="px-3 py-2 font-medium">Responsable</th>
                <th className="px-3 py-2 font-medium">Dates</th>
                <th className="px-3 py-2 font-medium">Projets</th>
                <th className="w-1/4 px-3 py-2 font-medium">Avancement</th>
              </tr>
            </thead>
            <tbody>
              {data.map((initiative) => (
                <tr key={initiative.id} className="border-t border-subtle">
                  <td className="px-3 py-2">
                    <Link
                      href={`/${slug}/initiatives/${initiative.id}/`}
                      className="text-body-xs-medium text-primary hover:underline"
                    >
                      {initiative.name}
                    </Link>
                  </td>
                  <td className="px-3 py-2">
                    <PlusInitiativeStateBadge state={initiative.state} />
                  </td>
                  <td className="px-3 py-2 text-secondary">{memberName(initiative.lead_id)}</td>
                  <td className="px-3 py-2 text-secondary">
                    {formatDate(initiative.start_date)} → {formatDate(initiative.end_date)}
                  </td>
                  <td className="px-3 py-2 text-secondary">{initiative.project_ids.length}</td>
                  <td className="px-3 py-2">
                    {initiative.progress && <PlusProgressBar progress={initiative.progress} showLegend={false} />}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {creating && (
        <InitiativeDialog
          workspaceSlug={slug}
          initiative={null}
          onClose={() => setCreating(false)}
          onSaved={(initiative) => {
            void mutate();
            router.push(`/${slug}/initiatives/${initiative.id}/`);
          }}
        />
      )}
    </div>
  );
});

const UpdatesFeed = observer(function UpdatesFeed(props: {
  workspaceSlug: string;
  initiativeId: string;
  onChanged: () => void;
}) {
  const { workspaceSlug, initiativeId } = props;
  const { data, mutate } = useSWR(`PLUS_INITIATIVE_UPDATES_${initiativeId}`, () =>
    plusPortfolioService.initiativeUpdates(workspaceSlug, initiativeId)
  );
  const [status, setStatus] = useState<TPlusUpdateStatus>("on_track");
  const [text, setText] = useState("");
  const post = async () => {
    try {
      await plusPortfolioService.postInitiativeUpdate(workspaceSlug, initiativeId, { status, description: text });
      setText("");
      await mutate();
      props.onChanged();
    } catch (error) {
      fail("Mise à jour non publiée")(error);
    }
  };
  return (
    <PlusCard title="Mises à jour">
      <div className="flex flex-col gap-2">
        <div className="flex gap-2">
          {UPDATE_STATUSES.map((s) => (
            <button
              key={s.value}
              type="button"
              onClick={() => setStatus(s.value)}
              className={`rounded-full border px-2 py-0.5 text-caption-md-medium ${status === s.value ? "border-strong text-primary" : "border-subtle text-tertiary"}`}
            >
              <span className="mr-1 inline-block size-2 rounded-full" style={{ background: s.color }} />
              {s.label}
            </button>
          ))}
        </div>
        <textarea
          className={`${inputClass} min-h-16`}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Où en est l'initiative ? Risques, décisions, prochaines étapes…"
          aria-label="Texte de la mise à jour"
        />
        <div>
          <Button
            size="sm"
            stretch="auto"
            variant="primary"
            label="Publier"
            disabled={!text.trim()}
            onClick={() => void post()}
          />
        </div>
      </div>
      <ul className="flex flex-col gap-3">
        {(data ?? []).map((update) => (
          <li key={update.id} className="flex flex-col gap-1 border-t border-subtle pt-2">
            <span className="flex items-center gap-2">
              <PlusUpdateStatusBadge status={update.status} />
              <span className="text-caption-md-regular text-tertiary">
                {update.author_name} · {formatDateTime(update.created_at)}
                {update.edited_at && " (modifiée)"}
              </span>
            </span>
            <p className="text-body-xs-regular whitespace-pre-wrap text-primary">{update.description}</p>
          </li>
        ))}
        {data && data.length === 0 && <li className="text-body-xs-regular text-placeholder">Aucune mise à jour.</li>}
      </ul>
    </PlusCard>
  );
});

export const PlusInitiativePage = observer(function PlusInitiativePage() {
  const { workspaceSlug, initiativeId } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const id = initiativeId?.toString() ?? "";
  const router = useAppRouter();
  const { memberName } = useWorkspaceOptions();
  const { data, mutate, error } = useSWR(slug && id ? `PLUS_INITIATIVE_${id}` : null, () =>
    plusPortfolioService.initiative(slug, id)
  );
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [picking, setPicking] = useState(false);

  if (error) return <PlusEmpty>{(error as Error).message}</PlusEmpty>;
  if (!data)
    return (
      <Loader className="m-6 h-64">
        <Loader.Item height="100%" />
      </Loader>
    );
  const { initiative } = data;
  const link = async (add: string[], remove: string[]) => {
    try {
      await plusPortfolioService.initiativeLink(slug, id, "work-items", add, remove);
      await mutate();
    } catch (err) {
      fail("Tâches non rattachées")(err);
    }
  };

  return (
    <div className="flex h-full flex-col gap-5 overflow-y-auto p-6">
      <PlusPageHeading
        title={initiative.name}
        description={initiative.description_stripped || "Initiative sans description."}
        action={
          <div className="flex gap-2">
            <Button size="sm" stretch="auto" variant="secondary" label="Modifier" onClick={() => setEditing(true)} />
            <Button size="sm" stretch="auto" variant="secondary" label="Supprimer" onClick={() => setDeleting(true)} />
          </div>
        }
      />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <PlusCard title="Avancement agrégé" className="lg:col-span-2">
          <PlusProgressBar progress={data.progress} />
          <span className="text-body-xs-regular text-tertiary">
            {data.progress.total} tâche(s) : celles des projets de l&apos;initiative et celles rattachées directement.
          </span>
        </PlusCard>
        <PlusCard title="Propriétés">
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-body-xs-regular">
            <dt className="text-tertiary">État</dt>
            <dd>
              <PlusInitiativeStateBadge state={initiative.state} />
            </dd>
            <dt className="text-tertiary">Santé</dt>
            <dd>
              <PlusUpdateStatusBadge status={data.health} empty="Pas encore de mise à jour" />
            </dd>
            <dt className="text-tertiary">Responsable</dt>
            <dd className="text-primary">{memberName(initiative.lead_id)}</dd>
            <dt className="text-tertiary">Dates</dt>
            <dd className="text-primary">
              {formatDate(initiative.start_date)} → {formatDate(initiative.end_date)}
            </dd>
            <dt className="text-tertiary">Étiquettes</dt>
            <dd className="flex flex-wrap gap-1">
              {data.labels.length === 0 && <span className="text-placeholder">—</span>}
              {data.labels.map((label) => (
                <span
                  key={label.id}
                  className="rounded-full px-2 py-0.5 text-caption-md-medium text-white"
                  style={{ background: label.color }}
                >
                  {label.name}
                </span>
              ))}
            </dd>
          </dl>
        </PlusCard>
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <PlusCard title={`Projets (${data.projects.length})`}>
          {data.projects.length === 0 && (
            <p className="text-body-xs-regular text-placeholder">Aucun projet rattaché.</p>
          )}
          {data.projects.map((project) => (
            <div key={project.id} className="flex flex-col gap-1">
              <Link
                href={`/${slug}/projects/${project.id}/issues/`}
                className="text-body-xs-medium text-primary hover:underline"
              >
                {project.name} <span className="text-tertiary">({project.identifier})</span>
              </Link>
              <PlusProgressBar progress={project.progress} showLegend={false} />
            </div>
          ))}
        </PlusCard>
        <UpdatesFeed workspaceSlug={slug} initiativeId={id} onChanged={() => void mutate()} />
      </div>
      <PlusCard
        title={`Tâches rattachées (${data.work_items.length})`}
        action={
          <Button
            size="sm"
            stretch="auto"
            variant="secondary"
            label="Ajouter des tâches"
            onClick={() => setPicking(true)}
          />
        }
      >
        <PlusIssueTable
          workspaceSlug={slug}
          rows={data.work_items}
          emptyText="Aucune tâche rattachée directement (les tâches des projets comptent déjà dans l'avancement)."
          action={(row) => (
            <button
              type="button"
              className="text-caption-md-medium text-tertiary hover:text-danger-primary"
              onClick={() => void link([], [row.id])}
            >
              Retirer
            </button>
          )}
        />
      </PlusCard>
      <ExistingIssuesListModal
        workspaceSlug={slug}
        isOpen={picking}
        handleClose={() => setPicking(false)}
        searchParams={{}}
        handleOnSubmit={async (issues) =>
          link(
            issues.map((issue) => issue.id),
            []
          )
        }
      />
      {editing && (
        <InitiativeDialog
          workspaceSlug={slug}
          initiative={initiative}
          onClose={() => setEditing(false)}
          onSaved={() => void mutate()}
        />
      )}
      {deleting && (
        <ConfirmDialog
          isOpen
          handleClose={() => setDeleting(false)}
          handleSubmit={async () => {
            try {
              await plusPortfolioService.deleteInitiative(slug, id);
              router.push(`/${slug}/initiatives/`);
            } catch (err) {
              fail("Suppression impossible")(err);
            }
          }}
          isSubmitting={false}
          variant="danger"
          title={`Supprimer l'initiative « ${initiative.name} » ?`}
          content="Les projets et les tâches ne sont pas supprimés."
        />
      )}
    </div>
  );
});
