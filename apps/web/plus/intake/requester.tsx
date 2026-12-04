/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 5.1, 5.2, 5.4 : origine d'une demande entrante dans les propriétés de la réception (Intake) :
 * formulaire ou e-mail, demandeur, champs supplémentaires et clients rattachés.
 */

import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { CustomersOutline, IntakeOutline, MailOutline, UserOutline } from "@makeplane/propel/icons";
import { SidebarPropertyListItem } from "@/components/common/layout/sidebar/property-list-item";
import { plusIntakeService } from "./service";

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string | undefined;
};

const valueClass = "flex min-h-8 w-full items-center px-2 text-body-xs-medium text-primary break-words";

export const PlusIntakeRequester = observer(function PlusIntakeRequester(props: Props) {
  const { workspaceSlug, projectId, issueId } = props;
  // Demande saisie dans Plane : la route répond 404 ; rien ne s'affiche et on ne réessaie pas.
  const { data } = useSWR(
    issueId ? `PLUS_INTAKE_REQUESTER_${issueId}` : null,
    () => plusIntakeService.requester(workspaceSlug, projectId, issueId ?? ""),
    { shouldRetryOnError: false }
  );
  if (!data || (!data.source_email && data.source === "IN_APP")) return null;

  return (
    <>
      <SidebarPropertyListItem icon={IntakeOutline} label="Origine">
        <span className={valueClass} data-testid="plus-intake-origin">
          {data.source === "FORMS" && data.form_name ? `Formulaire « ${data.form_name} »` : data.source_label}
        </span>
      </SidebarPropertyListItem>
      {data.source_email && (
        <SidebarPropertyListItem icon={UserOutline} label="Demandeur">
          <a href={`mailto:${data.source_email}`} className={`${valueClass} hover:underline`}>
            {data.requester_name ? `${data.requester_name} · ${data.source_email}` : data.source_email}
          </a>
        </SidebarPropertyListItem>
      )}
      {data.fields
        .filter((field) => field.value)
        .map((field) => (
          <SidebarPropertyListItem key={field.key} icon={MailOutline} label={field.label}>
            <span className={valueClass}>{field.value}</span>
          </SidebarPropertyListItem>
        ))}
      {data.customers.length > 0 && (
        <SidebarPropertyListItem icon={CustomersOutline} label="Client">
          <span className={`${valueClass} gap-2`}>
            {data.customers.map((customer) => (
              <Link
                key={customer.id}
                href={`/${workspaceSlug}/customers/?customer=${customer.id}`}
                className="text-accent-primary hover:underline"
              >
                {customer.name}
              </Link>
            ))}
          </span>
        </SidebarPropertyListItem>
      )}
    </>
  );
});
