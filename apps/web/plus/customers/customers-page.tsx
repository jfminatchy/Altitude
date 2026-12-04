/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 5.4 : page « Clients » de l'espace : liste à gauche, fiche du client choisi à droite
 * (contact, propriétés, demandes, tâches liées). Le client choisi est dans l'adresse (?customer=<id>).
 */

import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { CustomersOutline } from "@makeplane/propel/icons";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { EUserPermissionsLevel } from "@plane/constants";
import { EUserWorkspaceRoles } from "@plane/types";
import { cn } from "@plane/utils";
import { useUserPermissions } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
import { PlusCustomerDialog, inputClass } from "./customer-dialog";
import { PlusCustomerPropertiesDialog, PROPERTY_TYPE_LABELS } from "./properties-dialog";
import type { TPlusCustomer, TPlusCustomerProperty } from "./service";
import { CONTRACT_LABELS, INTAKE_STATUS_LABELS, STAGE_LABELS, plusCustomerService } from "./service";

const LIST_KEY = (slug: string, query: string) => `PLUS_CUSTOMERS_${slug}_${query}`;

function Badge(props: { children: React.ReactNode }) {
  return (
    <span className="rounded-sm bg-layer-2 px-1.5 py-0.5 text-caption-md-medium text-secondary">{props.children}</span>
  );
}

function Block(props: { title: string; action?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-2">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-body-sm-semibold text-primary">{props.title}</h3>
        {props.action}
      </div>
      {props.children}
    </section>
  );
}

const PropertyValue = observer(function PropertyValue(props: {
  property: TPlusCustomerProperty;
  values: string[];
  onSave: (values: string[]) => void;
}) {
  const { property, values, onSave } = props;
  const [draft, setDraft] = useState(values[0] ?? "");
  const current = values[0] ?? "";
  if (property.property_type === "OPTION") {
    return (
      <select
        className={inputClass}
        value={current}
        onChange={(e) => onSave(e.target.value ? [e.target.value] : [])}
        aria-label={property.display_name}
      >
        <option value="">—</option>
        {property.options.map((o) => (
          <option key={o.id} value={o.id}>
            {o.name}
          </option>
        ))}
      </select>
    );
  }
  if (property.property_type === "BOOLEAN") {
    return (
      <select
        className={inputClass}
        value={current}
        onChange={(e) => onSave(e.target.value ? [e.target.value] : [])}
        aria-label={property.display_name}
      >
        <option value="">—</option>
        <option value="True">Oui</option>
        <option value="False">Non</option>
      </select>
    );
  }
  const INPUT_TYPES: Record<string, string> = { DATETIME: "date", URL: "url", EMAIL: "email" };
  const type = INPUT_TYPES[property.property_type] ?? "text";
  return (
    <input
      className={inputClass}
      type={type}
      value={draft}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={() => draft !== current && onSave(draft.trim() ? [draft.trim()] : [])}
      aria-label={property.display_name}
    />
  );
});

const CustomerDetail = observer(function CustomerDetail(props: {
  workspaceSlug: string;
  customer: TPlusCustomer;
  properties: TPlusCustomerProperty[];
  isAdmin: boolean;
  onEdit: () => void;
  onDelete: () => void;
  onChanged: () => void;
}) {
  const { workspaceSlug, customer, properties, isAdmin, onEdit, onDelete, onChanged } = props;
  const { data: values, mutate: mutateValues } = useSWR(`PLUS_CUSTOMER_VALUES_${customer.id}`, () =>
    plusCustomerService.values(workspaceSlug, customer.id)
  );
  const { data: requests, mutate: mutateRequests } = useSWR(`PLUS_CUSTOMER_REQUESTS_${customer.id}`, () =>
    plusCustomerService.requests(workspaceSlug, customer.id)
  );
  const { data: workItems, mutate: mutateWorkItems } = useSWR(`PLUS_CUSTOMER_ISSUES_${customer.id}`, () =>
    plusCustomerService.workItems(workspaceSlug, customer.id)
  );
  const [newRequest, setNewRequest] = useState("");

  const saveValue = async (property: TPlusCustomerProperty, next: string[]) => {
    try {
      await mutateValues(await plusCustomerService.setValues(workspaceSlug, customer.id, { [property.id]: next }), {
        revalidate: false,
      });
    } catch (error) {
      setToast({ type: "error", title: "Valeur non enregistrée", message: (error as Error).message });
      await mutateValues();
    }
  };

  const addRequest = async () => {
    if (!newRequest.trim()) return;
    try {
      await plusCustomerService.createRequest(workspaceSlug, customer.id, { name: newRequest.trim() });
      setNewRequest("");
      await mutateRequests();
      onChanged();
    } catch (error) {
      setToast({ type: "error", title: "Demande non ajoutée", message: (error as Error).message });
    }
  };

  const unlink = async (issueId: string) => {
    try {
      await plusCustomerService.unlinkWorkItem(workspaceSlug, customer.id, issueId);
      await mutateWorkItems();
      onChanged();
    } catch (error) {
      setToast({ type: "error", title: "Lien non retiré", message: (error as Error).message });
    }
  };

  const contact: [string, React.ReactNode][] = [
    ["Contact", customer.contact_name],
    [
      "E-mail",
      customer.email && (
        <a key="email" href={`mailto:${customer.email}`}>
          {customer.email}
        </a>
      ),
    ],
    [
      "Téléphone",
      customer.phone && (
        <a key="phone" href={`tel:${customer.phone}`}>
          {customer.phone}
        </a>
      ),
    ],
    [
      "Site web",
      customer.website_url && (
        <a key="site" href={customer.website_url} target="_blank" rel="noreferrer">
          {customer.website_url.replace(/^https?:\/\//, "")}
        </a>
      ),
    ],
    ["Secteur", customer.domain],
    ["Effectif", customer.employees != null ? String(customer.employees) : ""],
    ["Chiffre d'affaires", customer.revenue],
    ["Domaines rattachés", customer.matched_domains.join(", ")],
  ];

  return (
    <div className="flex flex-col gap-6" data-testid="plus-customer-detail">
      <div className="flex items-start justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h2 className="text-h4-semibold text-primary">{customer.name}</h2>
          <div className="flex flex-wrap gap-1.5">
            {customer.stage && <Badge>{STAGE_LABELS[customer.stage] ?? customer.stage}</Badge>}
            {customer.contract_status && (
              <Badge>Contrat : {CONTRACT_LABELS[customer.contract_status] ?? customer.contract_status}</Badge>
            )}
          </div>
        </div>
        <div className="flex shrink-0 gap-2">
          <Button stretch="auto" variant="secondary" size="sm" label="Modifier" onClick={onEdit} />
          {isAdmin && <Button stretch="auto" variant="ghost" size="sm" label="Supprimer" onClick={onDelete} />}
        </div>
      </div>

      <dl className="grid grid-cols-[10rem_1fr] gap-x-4 gap-y-1.5 text-body-xs-regular">
        {contact
          .filter(([, value]) => value)
          .map(([label, value]) => (
            <div key={label} className="contents">
              <dt className="text-tertiary">{label}</dt>
              <dd className="break-words text-primary [&_a]:text-accent-primary [&_a:hover]:underline">{value}</dd>
            </div>
          ))}
      </dl>

      {customer.description_stripped && (
        <Block title="Notes">
          <p className="text-body-xs-regular whitespace-pre-line text-secondary">{customer.description_stripped}</p>
        </Block>
      )}

      {properties.length > 0 && (
        <Block title="Propriétés">
          {!values ? (
            <Loader.Item height="40px" />
          ) : (
            <div className="grid grid-cols-[10rem_1fr] items-center gap-x-4 gap-y-2">
              {properties.map((property) => (
                <div key={property.id} className="contents">
                  <span
                    className="text-body-xs-regular text-tertiary"
                    title={PROPERTY_TYPE_LABELS[property.property_type]}
                  >
                    {property.display_name}
                  </span>
                  <PropertyValue
                    key={`${property.id}-${(values[property.id] ?? []).join(",")}`}
                    property={property}
                    values={values[property.id] ?? []}
                    onSave={(next) => void saveValue(property, next)}
                  />
                </div>
              ))}
            </div>
          )}
        </Block>
      )}

      <Block title={`Demandes (${requests?.length ?? 0})`}>
        <div className="flex gap-2">
          <input
            className={inputClass}
            value={newRequest}
            onChange={(e) => setNewRequest(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && void addRequest()}
            placeholder="Noter une demande du client"
            aria-label="Nouvelle demande"
          />
          <Button
            stretch="auto"
            variant="secondary"
            size="sm"
            label="Ajouter"
            disabled={!newRequest.trim()}
            onClick={() => void addRequest()}
          />
        </div>
        {requests && requests.length > 0 && (
          <ul className="flex flex-col divide-y divide-subtle rounded-md border border-subtle">
            {requests.map((request) => (
              <li key={request.id} className="flex items-center justify-between gap-3 px-3 py-2">
                <div className="min-w-0">
                  <p className="truncate text-body-xs-medium text-primary">{request.name}</p>
                  <p className="truncate text-caption-md-regular text-tertiary">
                    {new Date(request.created_at).toLocaleDateString("fr-FR")}
                    {request.intake_source &&
                      ` · reçue par ${request.intake_source === "EMAIL" ? "e-mail" : "formulaire"}`}
                    {request.source_email && ` de ${request.source_email}`}
                  </p>
                </div>
                {request.intake_status != null && (
                  <span className="shrink-0 text-caption-md-medium text-secondary">
                    {INTAKE_STATUS_LABELS[String(request.intake_status)]}
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
      </Block>

      <Block title={`Tâches liées (${workItems?.length ?? 0})`}>
        {!workItems ? (
          <Loader.Item height="40px" />
        ) : workItems.length === 0 ? (
          <p className="text-body-xs-regular text-tertiary">
            Aucune tâche. Liez-en depuis le détail d&apos;une tâche (propriété « Clients »).
          </p>
        ) : (
          <ul className="flex flex-col divide-y divide-subtle rounded-md border border-subtle">
            {workItems.map((item) => {
              const identifier = `${item.project__identifier}-${item.sequence_id}`;
              return (
                <li key={item.id} className="flex items-center justify-between gap-3 px-3 py-2">
                  <Link href={`/${workspaceSlug}/browse/${identifier}/`} className="flex min-w-0 items-center gap-2">
                    <span className="shrink-0 text-caption-md-medium text-tertiary">{identifier}</span>
                    <span className="truncate text-body-xs-medium text-primary hover:underline">{item.name}</span>
                  </Link>
                  <div className="flex shrink-0 items-center gap-2">
                    {item.state_name && <Badge>{item.state_name}</Badge>}
                    <Button
                      stretch="auto"
                      variant="ghost"
                      size="sm"
                      label="Retirer"
                      onClick={() => void unlink(item.id)}
                    />
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Block>
    </div>
  );
});

export const PlusCustomersPage = observer(function PlusCustomersPage() {
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const searchParams = useSearchParams();
  const router = useAppRouter();
  const { allowPermissions } = useUserPermissions();
  const isAdmin = allowPermissions([EUserWorkspaceRoles.ADMIN], EUserPermissionsLevel.WORKSPACE, slug);
  const [query, setQuery] = useState("");
  const { data, mutate } = useSWR(LIST_KEY(slug, query), () => plusCustomerService.list(slug, query));
  const { data: properties, mutate: mutateProperties } = useSWR(`PLUS_CUSTOMER_PROPERTIES_${slug}`, () =>
    plusCustomerService.properties(slug)
  );
  const [editing, setEditing] = useState<TPlusCustomer | null | undefined>(undefined);
  const [deleting, setDeleting] = useState<TPlusCustomer | null>(null);
  const [showProperties, setShowProperties] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);

  const customers = data?.results ?? [];
  const selectedId = searchParams.get("customer") ?? customers[0]?.id;
  const selected = customers.find((c) => c.id === selectedId) ?? null;
  const select = (id: string) => router.push(`/${slug}/customers/?customer=${id}`);

  const remove = async () => {
    if (!deleting) return;
    setIsDeleting(true);
    try {
      await plusCustomerService.remove(slug, deleting.id);
      setDeleting(null);
      await mutate();
      router.push(`/${slug}/customers/`);
      setToast({ type: "success", title: "Client supprimé" });
    } catch (error) {
      setToast({ type: "error", title: "Suppression impossible", message: (error as Error).message });
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div className="flex h-full w-full overflow-hidden">
      <aside className="flex w-80 shrink-0 flex-col gap-3 border-r border-subtle p-4">
        <div className="flex items-center gap-2">
          <input
            className={inputClass}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Rechercher un client"
            aria-label="Rechercher un client"
          />
          <Button stretch="auto" variant="primary" size="sm" label="Nouveau" onClick={() => setEditing(null)} />
        </div>
        {isAdmin && (
          <button
            type="button"
            className="self-start text-body-xs-medium text-accent-primary hover:underline"
            onClick={() => setShowProperties(true)}
          >
            Propriétés des clients…
          </button>
        )}
        {!data ? (
          <Loader className="flex flex-col gap-2">
            <Loader.Item height="52px" />
            <Loader.Item height="52px" />
          </Loader>
        ) : customers.length === 0 ? (
          <p className="text-body-xs-regular text-tertiary">
            {query ? "Aucun client ne correspond." : "Aucun client pour l'instant."}
          </p>
        ) : (
          <ul className="flex flex-col gap-1 overflow-y-auto">
            {customers.map((customer) => (
              <li key={customer.id}>
                <button
                  type="button"
                  onClick={() => select(customer.id)}
                  className={cn(
                    "flex w-full flex-col rounded-md px-3 py-2 text-left hover:bg-layer-transparent-hover",
                    {
                      "bg-layer-transparent-active": customer.id === selected?.id,
                    }
                  )}
                  aria-current={customer.id === selected?.id ? "true" : undefined}
                >
                  <span className="truncate text-body-sm-medium text-primary">{customer.name}</span>
                  <span className="truncate text-caption-md-regular text-tertiary">
                    {customer.contact_name || customer.email || "—"} · {customer.customer_request_count} demande(s) ·{" "}
                    {customer.work_item_count ?? 0} tâche(s)
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </aside>
      <main className="flex-1 overflow-y-auto p-6">
        {selected ? (
          <CustomerDetail
            key={selected.id}
            workspaceSlug={slug}
            customer={selected}
            properties={(properties ?? []).filter((p) => p.is_active)}
            isAdmin={isAdmin}
            onEdit={() => setEditing(selected)}
            onDelete={() => setDeleting(selected)}
            onChanged={() => void mutate()}
          />
        ) : (
          data && (
            <div className="flex h-full flex-col items-center justify-center gap-2 text-center">
              <CustomersOutline className="size-8 text-tertiary" />
              <p className="text-body-sm-medium text-primary">Fiches clients</p>
              <p className="max-w-sm text-body-xs-regular text-tertiary">
                Contact, propriétés, demandes reçues et tâches liées de chaque client. Les demandes entrantes sont
                rattachées automatiquement selon le domaine de l&apos;e-mail du demandeur.
              </p>
            </div>
          )
        )}
      </main>
      <PlusCustomerDialog
        isOpen={editing !== undefined}
        onClose={() => setEditing(undefined)}
        onSaved={(customer) => {
          void mutate();
          select(customer.id);
        }}
        workspaceSlug={slug}
        customer={editing ?? null}
      />
      <PlusCustomerPropertiesDialog
        isOpen={showProperties}
        onClose={() => setShowProperties(false)}
        onChanged={() => void mutateProperties()}
        workspaceSlug={slug}
        properties={properties ?? []}
      />
      <ConfirmDialog
        isOpen={!!deleting}
        handleClose={() => setDeleting(null)}
        handleSubmit={() => void remove()}
        isSubmitting={isDeleting}
        variant="danger"
        title="Supprimer ce client ?"
        content={`La fiche « ${deleting?.name ?? ""} », ses demandes et ses liens vers les tâches seront supprimés. Les tâches restent en place.`}
        primaryButtonText={{ default: "Supprimer", loading: "Suppression…" }}
        secondaryButtonText="Annuler"
      />
    </div>
  );
});
