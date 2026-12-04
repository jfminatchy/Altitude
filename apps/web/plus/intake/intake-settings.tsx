/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 5.1 et 5.2 : formulaires publics et adresse e-mail d'un projet,
 * dans Réglages du projet > Fonctionnalités > Intake (sous l'interrupteur de Plane).
 */

import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { Switch } from "@makeplane/propel/components/switch";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { cn } from "@plane/utils";
import { SettingsBoxedControlItem } from "@/components/settings/boxed-control-item";
import { PlusIntakeFormDialog, inputClass } from "./form-dialog";
import type { TPlusIntakeForm, TPlusPriority } from "./service";
import { PRIORITY_LABELS, plusIntakeService, publicFormUrl } from "./service";

type Props = {
  workspaceSlug: string;
  projectId: string;
  /** Interrupteur Intake de Plane : sans lui, aucune demande n'est acceptée. */
  intakeEnabled: boolean;
};

const copy = async (text: string, what: string) => {
  try {
    await navigator.clipboard.writeText(text);
    setToast({ type: "success", title: `${what} copié` });
  } catch {
    setToast({ type: "error", title: "Copie impossible", message: text });
  }
};

const formatDate = (value: string | null) =>
  value ? new Date(value).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" }) : "";

function Section(props: { title: string; description: string; action?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-3">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h4 className="text-body-md-medium text-primary">{props.title}</h4>
          <p className="text-body-xs-regular text-tertiary">{props.description}</p>
        </div>
        {props.action}
      </div>
      {props.children}
    </section>
  );
}

const PlusIntakeForms = observer(function PlusIntakeForms(props: Props) {
  const { workspaceSlug, projectId } = props;
  const { data, mutate } = useSWR(`PLUS_INTAKE_FORMS_${projectId}`, () =>
    plusIntakeService.listForms(workspaceSlug, projectId)
  );
  const [editing, setEditing] = useState<TPlusIntakeForm | null | undefined>(undefined);
  const [deleting, setDeleting] = useState<TPlusIntakeForm | null>(null);
  const [isBusy, setIsBusy] = useState(false);

  const toggle = async (form: TPlusIntakeForm, isActive: boolean) => {
    try {
      await plusIntakeService.updateForm(workspaceSlug, projectId, form.id, { is_active: isActive });
      await mutate();
    } catch (error) {
      setToast({ type: "error", title: "Réglage non enregistré", message: (error as Error).message });
    }
  };

  const remove = async () => {
    if (!deleting) return;
    setIsBusy(true);
    try {
      await plusIntakeService.deleteForm(workspaceSlug, projectId, deleting.id);
      await mutate();
      setToast({ type: "success", title: "Formulaire supprimé" });
      setDeleting(null);
    } catch (error) {
      setToast({ type: "error", title: "Suppression impossible", message: (error as Error).message });
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <Section
      title="Formulaires publics"
      description="Un lien à partager, sans compte : chaque envoi arrive dans la réception du projet avec l'e-mail du demandeur. Protégé contre les robots (champ piège, délai minimal, nombre d'envois limité)."
      action={
        <Button
          stretch="auto"
          variant="secondary"
          size="md"
          label="Nouveau formulaire"
          onClick={() => setEditing(null)}
        />
      }
    >
      {!data ? (
        <Loader className="flex flex-col gap-2">
          <Loader.Item height="56px" />
        </Loader>
      ) : data.length === 0 ? (
        <p className="rounded-md border border-dashed border-subtle px-4 py-3 text-body-sm-regular text-tertiary">
          Aucun formulaire pour l&apos;instant.
        </p>
      ) : (
        <ul className="flex flex-col divide-y divide-subtle rounded-md border border-subtle">
          {data.map((form) => {
            const url = publicFormUrl(form);
            return (
              <li key={form.id} className="flex flex-col gap-2 px-4 py-3" data-testid="plus-intake-form">
                <div className="flex items-center justify-between gap-4">
                  <div className="min-w-0">
                    <p className="truncate text-body-sm-medium text-primary">{form.name}</p>
                    <p className="truncate text-body-xs-regular text-tertiary">
                      {form.submission_count} demande(s) reçue(s)
                      {form.last_submission_at && ` · dernière le ${formatDate(form.last_submission_at)}`}
                      {form.fields.length > 0 && ` · ${form.fields.length} champ(s) supplémentaire(s)`}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <Switch
                      size="md"
                      checked={form.is_active}
                      onCheckedChange={(checked) => void toggle(form, checked)}
                      aria-label={`Formulaire « ${form.name} » actif`}
                    />
                    <Button
                      stretch="auto"
                      variant="ghost"
                      size="sm"
                      label="Modifier"
                      onClick={() => setEditing(form)}
                    />
                    <Button
                      stretch="auto"
                      variant="ghost"
                      size="sm"
                      label="Supprimer"
                      onClick={() => setDeleting(form)}
                    />
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <input className={cn(inputClass, "font-mono text-body-xs-regular")} value={url} readOnly />
                  <Button
                    stretch="auto"
                    variant="secondary"
                    size="sm"
                    label="Copier le lien"
                    onClick={() => void copy(url, "Lien")}
                  />
                  <a
                    href={url}
                    target="_blank"
                    rel="noreferrer"
                    className="shrink-0 text-body-xs-medium text-accent-primary hover:underline"
                  >
                    Ouvrir
                  </a>
                </div>
                {!form.is_available && (
                  <p className="text-body-xs-regular text-danger-primary">
                    {form.is_active
                      ? "Le formulaire n'accepte pas de demandes : la réception est désactivée pour ce projet."
                      : "Formulaire désactivé : le lien affiche « Formulaire indisponible »."}
                  </p>
                )}
              </li>
            );
          })}
        </ul>
      )}
      <PlusIntakeFormDialog
        isOpen={editing !== undefined}
        onClose={() => setEditing(undefined)}
        onSaved={() => void mutate()}
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        form={editing ?? null}
      />
      <ConfirmDialog
        isOpen={!!deleting}
        handleClose={() => setDeleting(null)}
        handleSubmit={() => void remove()}
        isSubmitting={isBusy}
        variant="danger"
        title="Supprimer ce formulaire ?"
        content={`Le lien de « ${deleting?.name ?? ""} » ne fonctionnera plus. Les demandes déjà reçues restent dans la réception.`}
        primaryButtonText={{ default: "Supprimer", loading: "Suppression…" }}
        secondaryButtonText="Annuler"
      />
    </Section>
  );
});

const PlusIntakeEmail = observer(function PlusIntakeEmail(props: Props) {
  const { workspaceSlug, projectId } = props;
  const swrKey = `PLUS_INTAKE_EMAIL_${projectId}`;
  const { data, mutate } = useSWR(swrKey, () => plusIntakeService.getEmail(workspaceSlug, projectId));
  const [customAddress, setCustomAddress] = useState("");
  const [isPolling, setIsPolling] = useState(false);
  useEffect(() => setCustomAddress(data?.custom_address ?? ""), [data?.custom_address]);

  const save = async (changes: Parameters<typeof plusIntakeService.updateEmail>[2]) => {
    try {
      await mutate(await plusIntakeService.updateEmail(workspaceSlug, projectId, changes), { revalidate: false });
    } catch (error) {
      setToast({ type: "error", title: "Réglage non enregistré", message: (error as Error).message });
      setCustomAddress(data?.custom_address ?? "");
    }
  };

  const poll = async () => {
    setIsPolling(true);
    try {
      const summary = await plusIntakeService.pollEmail(workspaceSlug, projectId);
      await mutate();
      setToast({
        type: "success",
        title: summary.created ? `${summary.created} demande(s) créée(s)` : "Aucune nouvelle demande",
        message: `${summary.fetched} message(s) lu(s)`,
      });
    } catch (error) {
      setToast({ type: "error", title: "Relève impossible", message: (error as Error).message });
    } finally {
      setIsPolling(false);
    }
  };

  if (!data) {
    return (
      <Loader className="flex flex-col gap-2">
        <Loader.Item height="70px" />
      </Loader>
    );
  }

  return (
    <Section
      title="Demandes par e-mail"
      description="Chaque message envoyé à l'adresse du projet devient une demande de la réception : objet → titre, texte → description, expéditeur → demandeur, pièces jointes conservées. Un message n'est jamais traité deux fois."
      action={
        data.mailbox_configured ? (
          <Button
            stretch="auto"
            variant="secondary"
            size="md"
            label="Relever maintenant"
            loading={isPolling}
            onClick={() => void poll()}
          />
        ) : undefined
      }
    >
      {!data.mailbox_configured && (
        <p className="rounded-md border border-dashed border-subtle px-4 py-3 text-body-xs-regular text-tertiary">
          Aucune boîte de réception n&apos;est configurée sur le serveur (variables PLANE_PLUS_INTAKE_IMAP_HOST,
          PLANE_PLUS_INTAKE_IMAP_USER, PLANE_PLUS_INTAKE_IMAP_PASSWORD et PLANE_PLUS_INTAKE_EMAIL_ADDRESS) : les
          réglages sont enregistrés mais aucun message n&apos;est relevé.
        </p>
      )}
      <SettingsBoxedControlItem
        title="Recevoir les demandes par e-mail"
        description="La boîte est relevée toutes les 2 minutes."
        control={
          <Switch
            size="md"
            checked={data.is_enabled}
            onCheckedChange={(checked) => void save({ is_enabled: checked })}
            aria-label="Recevoir les demandes par e-mail"
          />
        }
      />
      <div className="flex flex-col gap-3 rounded-md border border-subtle p-4">
        <div className="flex flex-col gap-1">
          <span className="text-body-xs-medium text-secondary">Adresse du projet</span>
          {data.address ? (
            <div className="flex items-center gap-2">
              <input
                className={cn(inputClass, "font-mono")}
                value={data.address}
                readOnly
                aria-label="Adresse du projet"
              />
              <Button
                stretch="auto"
                variant="secondary"
                size="sm"
                label="Copier"
                onClick={() => void copy(data.address ?? "", "Adresse")}
              />
            </div>
          ) : (
            <span className="text-body-xs-regular text-tertiary">
              Définie quand PLANE_PLUS_INTAKE_EMAIL_ADDRESS est renseignée sur le serveur (repère du projet :{" "}
              <code>{data.tag}</code>).
            </span>
          )}
        </div>
        <label className="flex flex-col gap-1">
          <span className="text-body-xs-medium text-secondary">
            Adresse dédiée (facultatif, alias qui arrive dans la même boîte)
          </span>
          <input
            className={inputClass}
            value={customAddress}
            placeholder="support@exemple.fr"
            onChange={(e) => setCustomAddress(e.target.value)}
            onBlur={() => {
              if (customAddress !== (data.custom_address ?? "")) void save({ custom_address: customAddress });
            }}
          />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-body-xs-medium text-secondary">Priorité des demandes reçues</span>
          <select
            className={inputClass}
            value={data.default_priority}
            onChange={(e) => void save({ default_priority: e.target.value as TPlusPriority })}
          >
            {Object.entries(PRIORITY_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
      </div>
      {data.recent_messages.length > 0 && (
        <div className="flex flex-col gap-1">
          <span className="text-body-xs-medium text-secondary">Derniers messages reçus</span>
          <ul className="flex flex-col divide-y divide-subtle rounded-md border border-subtle">
            {data.recent_messages.map((m) => (
              <li key={m.id} className="flex items-center justify-between gap-4 px-4 py-2">
                <div className="min-w-0">
                  <p className="truncate text-body-xs-medium text-primary">{m.subject || "(sans objet)"}</p>
                  <p className="truncate text-caption-md-regular text-tertiary">
                    {m.sender} · {formatDate(m.created_at)}
                    {m.attachment_count > 0 && ` · ${m.attachment_count} pièce(s) jointe(s)`}
                    {m.reason && ` · ${m.reason}`}
                  </p>
                </div>
                <span
                  className={cn("shrink-0 text-caption-md-medium", {
                    "text-success-primary": m.status === "created",
                    "text-tertiary": m.status === "ignored",
                    "text-danger-primary": m.status === "refused" || m.status === "error",
                  })}
                >
                  {m.status_label}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Section>
  );
});

export const PlusIntakeSettings = observer(function PlusIntakeSettings(props: Props) {
  return (
    <div className="mt-10 flex flex-col gap-10" data-testid="plus-intake-settings">
      {!props.intakeEnabled && (
        <p className="rounded-md border border-dashed border-subtle px-4 py-3 text-body-sm-regular text-tertiary">
          Activez la réception ci-dessus pour que les formulaires et l&apos;adresse e-mail acceptent des demandes.
        </p>
      )}
      <PlusIntakeForms {...props} />
      <PlusIntakeEmail {...props} />
    </div>
  );
});
