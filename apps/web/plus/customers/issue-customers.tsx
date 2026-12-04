/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 5.4 : propriété « Clients » dans le détail d'une tâche (page et aperçu) :
 * clients liés, lier un client, retirer un lien.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { CustomersOutline } from "@makeplane/propel/icons";
import { setToast } from "@plane/blocks/toast";
import { SidebarPropertyListItem } from "@/components/common/layout/sidebar/property-list-item";
import { plusCustomerService } from "./service";

type Props = {
  workspaceSlug: string;
  issueId: string;
  disabled?: boolean;
};

export const PlusIssueCustomers = observer(function PlusIssueCustomers(props: Props) {
  const { workspaceSlug, issueId, disabled } = props;
  // Invités : la route répond 403 ; la ligne ne s'affiche pas et on ne réessaie pas.
  const { data, mutate } = useSWR(
    `PLUS_ISSUE_CUSTOMERS_${issueId}`,
    () => plusCustomerService.issueCustomers(workspaceSlug, issueId),
    { shouldRetryOnError: false }
  );
  const [isPicking, setIsPicking] = useState(false);
  const { data: all } = useSWR(isPicking ? `PLUS_CUSTOMERS_PICK_${workspaceSlug}` : null, () =>
    plusCustomerService.list(workspaceSlug)
  );

  if (!data) return null;

  const link = async (customerId: string) => {
    setIsPicking(false);
    if (!customerId) return;
    try {
      await mutate(await plusCustomerService.linkIssue(workspaceSlug, issueId, customerId), { revalidate: false });
    } catch (error) {
      setToast({ type: "error", title: "Client non lié", message: (error as Error).message });
    }
  };

  const unlink = async (customerId: string) => {
    try {
      await plusCustomerService.unlinkIssue(workspaceSlug, issueId, customerId);
      await mutate();
    } catch (error) {
      setToast({ type: "error", title: "Lien non retiré", message: (error as Error).message });
    }
  };

  const linked = new Set(data.map((c) => c.id));

  return (
    <SidebarPropertyListItem icon={CustomersOutline} label="Clients">
      <div className="flex min-h-8 w-full flex-wrap items-center gap-1 px-2" data-testid="plus-issue-customers">
        {data.map((customer) => (
          <span
            key={customer.id}
            className="flex items-center gap-1 rounded-sm bg-layer-2 px-1.5 py-0.5 text-caption-md-medium text-primary"
            title={customer.requests.map((r) => r.name).join(", ") || undefined}
          >
            <Link href={`/${workspaceSlug}/customers/?customer=${customer.id}`} className="hover:underline">
              {customer.name}
            </Link>
            {!disabled && (
              <button
                type="button"
                className="text-tertiary hover:text-primary"
                aria-label={`Retirer ${customer.name}`}
                onClick={() => void unlink(customer.id)}
              >
                ×
              </button>
            )}
          </span>
        ))}
        {!disabled &&
          (isPicking ? (
            <select
              className="rounded-sm border border-subtle bg-layer-1 px-1 py-0.5 text-caption-md-regular text-primary"
              defaultValue=""
              onChange={(e) => void link(e.target.value)}
              onBlur={() => setIsPicking(false)}
              aria-label="Lier un client"
            >
              <option value="">{all ? "Choisir un client…" : "Chargement…"}</option>
              {(all?.results ?? [])
                .filter((c) => !linked.has(c.id))
                .map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
            </select>
          ) : (
            <button
              type="button"
              onClick={() => setIsPicking(true)}
              className="rounded-sm px-1 text-body-xs-medium text-placeholder hover:bg-layer-transparent-hover"
            >
              {data.length ? "+" : "Lier un client"}
            </button>
          ))}
      </div>
    </SidebarPropertyListItem>
  );
});
