/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 2 : fenêtre de création et de modification d'un modèle (tâche, page, projet).
 *
 * Le contenu riche (description d'une tâche, texte d'une page) se saisit ici en texte simple :
 * pour un modèle mis en forme, partir d'une tâche ou d'une page existante (« Enregistrer comme modèle »).
 * Un contenu riche déjà enregistré est conservé tant que le champ n'est pas modifié.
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
import { useLabel } from "@/hooks/store/use-label";
import { useMember } from "@/hooks/store/use-member";
import { useProjectState } from "@/hooks/store/use-project-state";
import type { TPlusPageData, TPlusProjectData, TPlusTemplate, TPlusTemplateType, TPlusWorkItemData } from "./service";
import { plusTemplateService } from "./service";
import { htmlToText, textToHtml, TYPE_LABELS } from "./utils";

export const inputClass =
  "w-full rounded-md border border-subtle bg-layer-1 px-2 py-1.5 text-body-sm-regular text-primary placeholder:text-placeholder disabled:opacity-60";
const labelClass = "flex flex-col gap-1";
const captionClass = "text-body-xs-medium text-secondary";

const PRIORITY_OPTIONS: { value: NonNullable<TPlusWorkItemData["priority"]>; label: string }[] = [
  { value: "none", label: "Aucune" },
  { value: "low", label: "Basse" },
  { value: "medium", label: "Moyenne" },
  { value: "high", label: "Haute" },
  { value: "urgent", label: "Urgente" },
];

const PROJECT_FEATURES: { key: keyof TPlusProjectData; label: string }[] = [
  { key: "cycle_view", label: "Cycles" },
  { key: "module_view", label: "Modules" },
  { key: "issue_views_view", label: "Vues" },
  { key: "page_view", label: "Pages" },
  { key: "intake_view", label: "Accueil (intake)" },
];

type Props = {
  isOpen: boolean;
  onClose: () => void;
  onSaved: (template: TPlusTemplate) => void;
  workspaceSlug: string;
  /** null : modèle de l'espace de travail. */
  projectId: string | null;
  type: TPlusTemplateType;
  template?: TPlusTemplate | null;
};

type Draft = {
  name: string;
  short_description: string;
  is_published: boolean;
  title: string;
  text: string;
  textTouched: boolean;
  priority: NonNullable<TPlusWorkItemData["priority"]>;
  state: string;
  labels: string[];
  assignees: string[];
  subItems: string;
  access: 0 | 1;
  features: Partial<Record<keyof TPlusProjectData, boolean>>;
  network: 0 | 2;
};

const toggle = (list: string[], value: string) =>
  list.includes(value) ? list.filter((v) => v !== value) : [...list, value];

const emptyDraft = (): Draft => ({
  name: "",
  short_description: "",
  is_published: true,
  title: "",
  text: "",
  textTouched: false,
  priority: "none",
  state: "",
  labels: [],
  assignees: [],
  subItems: "",
  access: 0,
  features: { cycle_view: true, module_view: true, issue_views_view: true, page_view: true, intake_view: false },
  network: 2,
});

const draftFrom = (template: TPlusTemplate): Draft => {
  const draft = emptyDraft();
  const data = template.template_data as TPlusWorkItemData & TPlusPageData & TPlusProjectData;
  const features: Draft["features"] = {};
  PROJECT_FEATURES.forEach(({ key }) => {
    if (typeof data[key] === "boolean") features[key] = data[key] as boolean;
  });
  return {
    ...draft,
    name: template.name,
    short_description: template.short_description,
    is_published: template.is_published,
    title: data.name ?? "",
    text: htmlToText(data.description_html ?? ""),
    priority: data.priority ?? "none",
    state: data.state ?? "",
    labels: data.labels ?? [],
    assignees: data.assignees ?? [],
    subItems: (data.sub_work_items ?? []).map((s) => s.name ?? "").join("\n"),
    access: data.access === 1 ? 1 : 0,
    features: template.template_type === "project" ? { ...draft.features, ...features } : draft.features,
    network: data.network === 0 ? 0 : 2,
  };
};

export const PlusTemplateDialog = observer(function PlusTemplateDialog(props: Props) {
  const { isOpen, onClose, onSaved, workspaceSlug, projectId, type, template } = props;
  const [draft, setDraft] = useState<Draft>(emptyDraft);
  const [isSaving, setIsSaving] = useState(false);
  const { getProjectStates } = useProjectState();
  const { getProjectLabels } = useLabel();
  const {
    getUserDetails,
    project: { getProjectMemberIds },
  } = useMember();

  // Remis à zéro à l'ouverture seulement (une revalidation de la liste ne doit pas effacer la saisie).
  useEffect(() => {
    if (isOpen) setDraft(template ? draftFrom(template) : emptyDraft());
    // oxlint-disable-next-line eslint-plugin-react-hooks/exhaustive-deps
  }, [isOpen, template?.id]);

  const states = projectId ? (getProjectStates(projectId) ?? []) : [];
  const labels = projectId ? (getProjectLabels(projectId) ?? []) : [];
  const memberIds = projectId ? (getProjectMemberIds(projectId, false) ?? []) : [];
  const stateValue =
    states.find((s) => s.id === draft.state || s.name.toLowerCase() === draft.state.toLowerCase())?.id ?? "";
  const set = (changes: Partial<Draft>) => setDraft((d) => ({ ...d, ...changes }));

  const buildData = (): Record<string, unknown> => {
    const previous = (template?.template_data ?? {}) as TPlusWorkItemData & TPlusPageData;
    const description = draft.textTouched
      ? textToHtml(draft.text)
      : (previous.description_html ?? textToHtml(draft.text));
    if (type === "work_item") {
      const previousChildren = previous.sub_work_items ?? [];
      const children = draft.subItems
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean)
        .map((name) => previousChildren.find((c) => c.name === name) ?? { name });
      return {
        name: draft.title.trim() || draft.name.trim(),
        description_html: description,
        priority: draft.priority,
        state: draft.state || null,
        labels: draft.labels,
        assignees: draft.assignees,
        sub_work_items: children,
      };
    }
    if (type === "page")
      return { name: draft.title.trim() || draft.name.trim(), description_html: description, access: draft.access };
    return { ...draft.features, network: draft.network };
  };

  const save = async () => {
    if (!draft.name.trim()) {
      setToast({ type: "error", title: "Le nom du modèle est obligatoire" });
      return;
    }
    setIsSaving(true);
    try {
      const payload = {
        name: draft.name.trim(),
        short_description: draft.short_description.trim(),
        is_published: draft.is_published,
        template_type: type,
        template_data: buildData(),
      };
      const saved = template
        ? await plusTemplateService.updateTemplate(workspaceSlug, template.project, template.id, payload)
        : await plusTemplateService.createTemplate(workspaceSlug, projectId, payload);
      setToast({ type: "success", title: template ? "Modèle enregistré" : "Modèle créé" });
      onSaved(saved);
      onClose();
    } catch (error) {
      setToast({ type: "error", title: "Modèle non enregistré", message: (error as Error).message });
    } finally {
      setIsSaving(false);
    }
  };

  const projectData = (template?.template_data ?? {}) as TPlusProjectData;

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent size="md" aria-label={TYPE_LABELS[type]}>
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
                <DialogTitle>
                  {template ? "Modifier le modèle" : "Nouveau modèle"} — {TYPE_LABELS[type].toLowerCase()}
                </DialogTitle>
              </DialogHeading>
            </DialogHeader>
            <DialogBody tabIndex={0}>
              <div className="flex flex-col gap-3">
                <label className={labelClass}>
                  <span className={captionClass}>Nom du modèle</span>
                  <input
                    className={inputClass}
                    value={draft.name}
                    maxLength={255}
                    onChange={(e) => set({ name: e.target.value })}
                    placeholder="Ex. Rapport d'anomalie"
                  />
                </label>
                <label className={labelClass}>
                  <span className={captionClass}>Résumé (facultatif)</span>
                  <input
                    className={inputClass}
                    value={draft.short_description}
                    onChange={(e) => set({ short_description: e.target.value })}
                    placeholder="À quoi sert ce modèle"
                  />
                </label>

                {type !== "project" && (
                  <>
                    <label className={labelClass}>
                      <span className={captionClass}>
                        {type === "work_item" ? "Titre de la tâche" : "Titre de la page"}
                        {type === "work_item" ? " ({date} = date, pour une tâche récurrente)" : ""}
                      </span>
                      <input
                        className={inputClass}
                        value={draft.title}
                        maxLength={255}
                        onChange={(e) => set({ title: e.target.value })}
                        placeholder="Par défaut : le nom du modèle"
                      />
                    </label>
                    <label className={labelClass}>
                      <span className={captionClass}>{type === "work_item" ? "Description" : "Contenu"}</span>
                      <textarea
                        className={`${inputClass} min-h-28`}
                        value={draft.text}
                        onChange={(e) => set({ text: e.target.value, textTouched: true })}
                        placeholder="Un paragraphe par ligne"
                      />
                    </label>
                  </>
                )}

                {type === "work_item" && (
                  <>
                    <div className="grid grid-cols-2 gap-3">
                      <label className={labelClass}>
                        <span className={captionClass}>Priorité</span>
                        <select
                          className={inputClass}
                          value={draft.priority}
                          onChange={(e) => set({ priority: e.target.value as Draft["priority"] })}
                        >
                          {PRIORITY_OPTIONS.map((o) => (
                            <option key={o.value} value={o.value}>
                              {o.label}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label className={labelClass}>
                        <span className={captionClass}>État</span>
                        {projectId ? (
                          <select
                            className={inputClass}
                            value={stateValue}
                            onChange={(e) => set({ state: e.target.value })}
                          >
                            <option value="">État par défaut du projet</option>
                            {states.map((s) => (
                              <option key={s.id} value={s.id}>
                                {s.name}
                              </option>
                            ))}
                          </select>
                        ) : (
                          <input
                            className={inputClass}
                            value={draft.state}
                            onChange={(e) => set({ state: e.target.value })}
                            placeholder="Nom de l'état (facultatif)"
                          />
                        )}
                      </label>
                    </div>
                    {projectId ? (
                      <>
                        {labels.length > 0 && (
                          <fieldset className="flex flex-col gap-1">
                            <legend className={captionClass}>Libellés</legend>
                            <div className="flex flex-wrap gap-x-4 gap-y-1">
                              {labels.map((label) => (
                                <label
                                  key={label.id}
                                  className="flex items-center gap-1.5 text-body-sm-regular text-primary"
                                >
                                  <input
                                    type="checkbox"
                                    checked={draft.labels.includes(label.id) || draft.labels.includes(label.name)}
                                    onChange={() =>
                                      set({
                                        labels: toggle(
                                          draft.labels.filter((l) => l !== label.name),
                                          label.id
                                        ),
                                      })
                                    }
                                  />
                                  <span className="size-2 rounded-full" style={{ backgroundColor: label.color }} />
                                  {label.name}
                                </label>
                              ))}
                            </div>
                          </fieldset>
                        )}
                        {memberIds.length > 0 && (
                          <fieldset className="flex flex-col gap-1">
                            <legend className={captionClass}>Responsables</legend>
                            <div className="flex flex-wrap gap-x-4 gap-y-1">
                              {memberIds.map((id) => (
                                <label key={id} className="flex items-center gap-1.5 text-body-sm-regular text-primary">
                                  <input
                                    type="checkbox"
                                    checked={draft.assignees.includes(id)}
                                    onChange={() => set({ assignees: toggle(draft.assignees, id) })}
                                  />
                                  {getUserDetails(id)?.display_name ?? id}
                                </label>
                              ))}
                            </div>
                          </fieldset>
                        )}
                      </>
                    ) : (
                      <label className={labelClass}>
                        <span className={captionClass}>Libellés (noms séparés par des virgules)</span>
                        <input
                          className={inputClass}
                          value={draft.labels.join(", ")}
                          onChange={(e) =>
                            set({
                              labels: e.target.value
                                .split(",")
                                .map((v) => v.trim())
                                .filter(Boolean),
                            })
                          }
                        />
                      </label>
                    )}
                    <label className={labelClass}>
                      <span className={captionClass}>Sous-tâches (une par ligne)</span>
                      <textarea
                        className={`${inputClass} min-h-20`}
                        value={draft.subItems}
                        onChange={(e) => set({ subItems: e.target.value })}
                      />
                    </label>
                  </>
                )}

                {type === "page" && (
                  <label className={labelClass}>
                    <span className={captionClass}>Accès de la page créée</span>
                    <select
                      className={inputClass}
                      value={draft.access}
                      onChange={(e) => set({ access: Number(e.target.value) === 1 ? 1 : 0 })}
                    >
                      <option value={0}>Publique (membres du projet)</option>
                      <option value={1}>Privée (son auteur)</option>
                    </select>
                  </label>
                )}

                {type === "project" && (
                  <>
                    <fieldset className="flex flex-col gap-1">
                      <legend className={captionClass}>Fonctions activées</legend>
                      <div className="flex flex-wrap gap-x-4 gap-y-1">
                        {PROJECT_FEATURES.map(({ key, label }) => (
                          <label key={key} className="flex items-center gap-1.5 text-body-sm-regular text-primary">
                            <input
                              type="checkbox"
                              checked={!!draft.features[key]}
                              onChange={(e) => set({ features: { ...draft.features, [key]: e.target.checked } })}
                            />
                            {label}
                          </label>
                        ))}
                      </div>
                    </fieldset>
                    <label className={labelClass}>
                      <span className={captionClass}>Visibilité</span>
                      <select
                        className={inputClass}
                        value={draft.network}
                        onChange={(e) => set({ network: Number(e.target.value) === 0 ? 0 : 2 })}
                      >
                        <option value={2}>Public (tous les membres de l&apos;espace)</option>
                        <option value={0}>Privé (sur invitation)</option>
                      </select>
                    </label>
                    {template && (
                      <p className="text-body-xs-regular text-tertiary">
                        Contenu repris du projet d&apos;origine : {projectData.states?.length ?? 0} états,{" "}
                        {projectData.labels?.length ?? 0} libellés, {projectData.modules?.length ?? 0} modules,{" "}
                        {projectData.work_items?.length ?? 0} tâches de départ.
                      </p>
                    )}
                    {!template && (
                      <p className="text-body-xs-regular text-tertiary">
                        Pour reprendre les états, libellés et modules d&apos;un projet, utilisez « Enregistrer un projet
                        comme modèle ».
                      </p>
                    )}
                  </>
                )}

                <label className="flex items-center gap-2 text-body-sm-regular text-primary">
                  <input
                    type="checkbox"
                    checked={draft.is_published}
                    onChange={(e) => set({ is_published: e.target.checked })}
                  />
                  Proposé à la création ({type === "project" ? "projets" : type === "page" ? "pages" : "tâches"})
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
