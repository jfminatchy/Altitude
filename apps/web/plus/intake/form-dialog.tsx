/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 5.1 : création et modification d'un formulaire public de demandes.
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
import type { TPlusFieldType, TPlusFormField, TPlusIntakeForm, TPlusPriority } from "./service";
import { PRIORITY_LABELS, plusIntakeService } from "./service";

export const inputClass =
  "w-full rounded-md border border-subtle bg-layer-1 px-2 py-1.5 text-body-sm-regular text-primary placeholder:text-placeholder disabled:opacity-60";
const labelClass = "flex flex-col gap-1";
const captionClass = "text-body-xs-medium text-secondary";

const FIELD_TYPES: { value: TPlusFieldType; label: string }[] = [
  { value: "text", label: "Texte court" },
  { value: "textarea", label: "Texte long" },
  { value: "email", label: "E-mail" },
  { value: "number", label: "Nombre" },
  { value: "date", label: "Date" },
  { value: "select", label: "Liste de choix" },
];

type TDraftField = TPlusFormField & { optionsText: string };

type TDraft = {
  name: string;
  description: string;
  ask_priority: boolean;
  default_priority: TPlusPriority;
  success_message: string;
  fields: TDraftField[];
};

const emptyDraft = (): TDraft => ({
  name: "",
  description: "",
  ask_priority: true,
  default_priority: "none",
  success_message: "",
  fields: [],
});

const toDraft = (form: TPlusIntakeForm): TDraft => ({
  name: form.name,
  description: form.description,
  ask_priority: form.ask_priority,
  default_priority: form.default_priority,
  success_message: form.success_message,
  fields: form.fields.map((f) => ({ ...f, optionsText: (f.options ?? []).join(", ") })),
});

type Props = {
  isOpen: boolean;
  onClose: () => void;
  onSaved: () => void;
  workspaceSlug: string;
  projectId: string;
  /** null : nouveau formulaire. */
  form: TPlusIntakeForm | null;
};

export const PlusIntakeFormDialog = observer(function PlusIntakeFormDialog(props: Props) {
  const { isOpen, onClose, onSaved, workspaceSlug, projectId, form } = props;
  const [draft, setDraft] = useState<TDraft>(emptyDraft());
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    if (isOpen) setDraft(form ? toDraft(form) : emptyDraft());
  }, [isOpen, form]);

  const set = (changes: Partial<TDraft>) => setDraft((d) => ({ ...d, ...changes }));
  const setField = (index: number, changes: Partial<TDraftField>) =>
    setDraft((d) => ({ ...d, fields: d.fields.map((f, i) => (i === index ? { ...f, ...changes } : f)) }));

  const save = async () => {
    if (!draft.name.trim()) {
      setToast({ type: "error", title: "Donnez un nom au formulaire" });
      return;
    }
    setIsSaving(true);
    const payload = {
      name: draft.name,
      description: draft.description,
      ask_priority: draft.ask_priority,
      default_priority: draft.default_priority,
      success_message: draft.success_message,
      fields: draft.fields.map(({ optionsText, ...f }) => ({
        ...f,
        options:
          f.type === "select"
            ? optionsText
                .split(",")
                .map((o) => o.trim())
                .filter(Boolean)
            : undefined,
      })),
    };
    try {
      if (form) await plusIntakeService.updateForm(workspaceSlug, projectId, form.id, payload);
      else await plusIntakeService.createForm(workspaceSlug, projectId, payload);
      setToast({ type: "success", title: form ? "Formulaire enregistré" : "Formulaire créé" });
      onSaved();
      onClose();
    } catch (error) {
      setToast({ type: "error", title: "Formulaire non enregistré", message: (error as Error).message });
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent size="md" aria-label="Formulaire de demandes">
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
                <DialogTitle>{form ? "Modifier le formulaire" : "Nouveau formulaire"}</DialogTitle>
              </DialogHeading>
            </DialogHeader>
            <DialogBody tabIndex={0}>
              <div className="flex flex-col gap-3">
                <label className={labelClass}>
                  <span className={captionClass}>Nom du formulaire</span>
                  <input
                    className={inputClass}
                    value={draft.name}
                    maxLength={255}
                    onChange={(e) => set({ name: e.target.value })}
                    placeholder="Ex. Signaler un problème"
                    aria-label="Nom du formulaire"
                  />
                </label>
                <label className={labelClass}>
                  <span className={captionClass}>Texte d&apos;accueil (facultatif)</span>
                  <textarea
                    className={`${inputClass} min-h-20`}
                    value={draft.description}
                    onChange={(e) => set({ description: e.target.value })}
                    placeholder="Ce que le demandeur doit savoir avant d'écrire"
                  />
                </label>
                <p className="text-body-xs-regular text-tertiary">
                  Toujours demandés : objet, description, nom et adresse e-mail du demandeur.
                </p>
                <div className="grid grid-cols-2 gap-3">
                  <label className="flex items-center gap-2 text-body-sm-regular text-primary">
                    <input
                      type="checkbox"
                      checked={draft.ask_priority}
                      onChange={(e) => set({ ask_priority: e.target.checked })}
                    />
                    Le demandeur choisit la priorité
                  </label>
                  <label className={labelClass}>
                    <span className={captionClass}>Priorité par défaut</span>
                    <select
                      className={inputClass}
                      value={draft.default_priority}
                      onChange={(e) => set({ default_priority: e.target.value as TPlusPriority })}
                    >
                      {Object.entries(PRIORITY_LABELS).map(([value, label]) => (
                        <option key={value} value={value}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>

                <fieldset className="flex flex-col gap-2">
                  <legend className={captionClass}>Champs supplémentaires</legend>
                  {draft.fields.length === 0 && (
                    <p className="text-body-xs-regular text-tertiary">Aucun champ supplémentaire.</p>
                  )}
                  {draft.fields.map((field, index) => (
                    // oxlint-disable-next-line react/no-array-index-key
                    <div key={index} className="flex flex-col gap-2 rounded-md border border-subtle bg-layer-2 p-2">
                      <div className="grid grid-cols-[1fr_9rem_auto] items-center gap-2">
                        <input
                          className={inputClass}
                          value={field.label}
                          onChange={(e) => setField(index, { label: e.target.value })}
                          placeholder="Libellé du champ"
                          aria-label="Libellé du champ"
                        />
                        <select
                          className={inputClass}
                          value={field.type}
                          onChange={(e) => setField(index, { type: e.target.value as TPlusFieldType })}
                          aria-label="Type du champ"
                        >
                          {FIELD_TYPES.map((t) => (
                            <option key={t.value} value={t.value}>
                              {t.label}
                            </option>
                          ))}
                        </select>
                        <Button
                          stretch="auto"
                          variant="ghost"
                          size="sm"
                          type="button"
                          label="Retirer"
                          onClick={() => set({ fields: draft.fields.filter((_, i) => i !== index) })}
                        />
                      </div>
                      {field.type === "select" && (
                        <input
                          className={inputClass}
                          value={field.optionsText}
                          onChange={(e) => setField(index, { optionsText: e.target.value })}
                          placeholder="Choix séparés par des virgules"
                          aria-label="Choix de la liste"
                        />
                      )}
                      <label className="flex items-center gap-2 text-body-xs-regular text-secondary">
                        <input
                          type="checkbox"
                          checked={field.required}
                          onChange={(e) => setField(index, { required: e.target.checked })}
                        />
                        Obligatoire
                      </label>
                    </div>
                  ))}
                  {draft.fields.length < 10 && (
                    <div>
                      <Button
                        stretch="auto"
                        variant="secondary"
                        size="sm"
                        type="button"
                        label="Ajouter un champ"
                        onClick={() =>
                          set({
                            fields: [...draft.fields, { label: "", type: "text", required: false, optionsText: "" }],
                          })
                        }
                      />
                    </div>
                  )}
                </fieldset>

                <label className={labelClass}>
                  <span className={captionClass}>Message après l&apos;envoi (facultatif)</span>
                  <input
                    className={inputClass}
                    value={draft.success_message}
                    onChange={(e) => set({ success_message: e.target.value })}
                    placeholder="Merci, votre demande a bien été reçue."
                  />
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
