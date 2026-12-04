/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 5.4 : création et modification d'une fiche client.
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
import type { TPlusCustomer } from "./service";
import { CONTRACT_LABELS, STAGE_LABELS, plusCustomerService } from "./service";

export const inputClass =
  "w-full rounded-md border border-subtle bg-layer-1 px-2 py-1.5 text-body-sm-regular text-primary placeholder:text-placeholder disabled:opacity-60";
const labelClass = "flex flex-col gap-1";
const captionClass = "text-body-xs-medium text-secondary";

type TDraft = {
  name: string;
  contact_name: string;
  email: string;
  phone: string;
  website_url: string;
  email_domains: string;
  domain: string;
  stage: string;
  contract_status: string;
  employees: string;
  revenue: string;
  notes: string;
};

const escapeHtml = (text: string) =>
  text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

/** Notes en texte brut -> un paragraphe par ligne (le serveur nettoie le HTML). */
export const notesToHtml = (text: string) =>
  text
    .split("\n")
    .filter((line) => line.trim())
    .map((line) => `<p>${escapeHtml(line)}</p>`)
    .join("");

const toDraft = (customer: TPlusCustomer | null): TDraft => ({
  name: customer?.name ?? "",
  contact_name: customer?.contact_name ?? "",
  email: customer?.email ?? "",
  phone: customer?.phone ?? "",
  website_url: customer?.website_url ?? "",
  email_domains: (customer?.email_domains ?? []).join(", "),
  domain: customer?.domain ?? "",
  stage: customer?.stage ?? "",
  contract_status: customer?.contract_status ?? "",
  employees: customer?.employees != null ? String(customer.employees) : "",
  revenue: customer?.revenue ?? "",
  notes: customer?.description_stripped ?? "",
});

type Props = {
  isOpen: boolean;
  onClose: () => void;
  onSaved: (customer: TPlusCustomer) => void;
  workspaceSlug: string;
  /** null : nouveau client. */
  customer: TPlusCustomer | null;
};

export const PlusCustomerDialog = observer(function PlusCustomerDialog(props: Props) {
  const { isOpen, onClose, onSaved, workspaceSlug, customer } = props;
  const [draft, setDraft] = useState<TDraft>(toDraft(null));
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    if (isOpen) setDraft(toDraft(customer));
  }, [isOpen, customer]);

  const set = (changes: Partial<TDraft>) => setDraft((d) => ({ ...d, ...changes }));

  const save = async () => {
    if (!draft.name.trim()) {
      setToast({ type: "error", title: "Le nom du client est obligatoire" });
      return;
    }
    setIsSaving(true);
    const { notes, employees, email_domains, ...rest } = draft;
    const payload: Partial<TPlusCustomer> = {
      ...rest,
      employees: employees.trim() ? Number(employees) : null,
      email_domains: email_domains
        .split(/[,;\s]+/)
        .map((d) => d.trim())
        .filter(Boolean),
      description_html: notesToHtml(notes),
    };
    try {
      const saved = customer
        ? await plusCustomerService.update(workspaceSlug, customer.id, payload)
        : await plusCustomerService.create(workspaceSlug, payload);
      setToast({ type: "success", title: customer ? "Fiche enregistrée" : `Client « ${saved.name} » créé` });
      onSaved(saved);
      onClose();
    } catch (error) {
      setToast({ type: "error", title: "Fiche non enregistrée", message: (error as Error).message });
    } finally {
      setIsSaving(false);
    }
  };

  const text = (key: keyof TDraft, label: string, placeholder = "", type = "text") => (
    <label className={labelClass}>
      <span className={captionClass}>{label}</span>
      <input
        className={inputClass}
        type={type}
        value={draft[key]}
        placeholder={placeholder}
        onChange={(e) => set({ [key]: e.target.value })}
        aria-label={label}
      />
    </label>
  );

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent size="md" aria-label="Fiche client">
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
                <DialogTitle>{customer ? "Modifier le client" : "Nouveau client"}</DialogTitle>
              </DialogHeading>
            </DialogHeader>
            <DialogBody tabIndex={0}>
              <div className="flex flex-col gap-3">
                {text("name", "Nom du client", "Ex. Acme Industrie")}
                <div className="grid grid-cols-2 gap-3">
                  {text("contact_name", "Contact", "Prénom Nom")}
                  {text("phone", "Téléphone", "0590 00 00 00", "tel")}
                  {text("email", "E-mail", "contact@exemple.fr", "email")}
                  {text("website_url", "Site web", "www.exemple.fr")}
                </div>
                <label className={labelClass}>
                  <span className={captionClass}>Domaines de messagerie</span>
                  <input
                    className={inputClass}
                    value={draft.email_domains}
                    placeholder="exemple.fr, exemple.com"
                    onChange={(e) => set({ email_domains: e.target.value })}
                    aria-label="Domaines de messagerie"
                  />
                  <span className="text-caption-md-regular text-tertiary">
                    Les demandes entrantes envoyées depuis ces domaines (ou celui de l&apos;e-mail et du site) sont
                    rattachées automatiquement à ce client.
                  </span>
                </label>
                <div className="grid grid-cols-2 gap-3">
                  {text("domain", "Secteur d'activité", "Industrie")}
                  <label className={labelClass}>
                    <span className={captionClass}>Étape</span>
                    <select className={inputClass} value={draft.stage} onChange={(e) => set({ stage: e.target.value })}>
                      <option value="">—</option>
                      {Object.entries(STAGE_LABELS).map(([value, label]) => (
                        <option key={value} value={value}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className={labelClass}>
                    <span className={captionClass}>Contrat</span>
                    <select
                      className={inputClass}
                      value={draft.contract_status}
                      onChange={(e) => set({ contract_status: e.target.value })}
                    >
                      <option value="">—</option>
                      {Object.entries(CONTRACT_LABELS).map(([value, label]) => (
                        <option key={value} value={value}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </label>
                  {text("employees", "Effectif", "", "number")}
                  {text("revenue", "Chiffre d'affaires", "1,2 M€")}
                </div>
                <label className={labelClass}>
                  <span className={captionClass}>Notes</span>
                  <textarea
                    className={`${inputClass} min-h-24`}
                    value={draft.notes}
                    onChange={(e) => set({ notes: e.target.value })}
                    placeholder="Contexte, interlocuteurs, engagements…"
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
