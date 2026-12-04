/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 9 (5.4) : appels à api/plus/customers/ (mêmes vues que les chemins du SDK v1).
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TPlusCustomer = {
  id: string;
  name: string;
  description_html: string;
  description_stripped: string;
  email: string;
  website_url: string;
  domain: string;
  employees: number | null;
  stage: string;
  contract_status: string;
  revenue: string;
  contact_name: string;
  phone: string;
  email_domains: string[];
  matched_domains: string[];
  customer_request_count: number;
  work_item_count: number | null;
  created_at: string;
};

export type TPlusCustomerPage = {
  results: TPlusCustomer[];
  total_count: number;
  next_cursor: string;
  next_page_results: boolean;
};

export type TPlusPropertyType = "TEXT" | "DATETIME" | "DECIMAL" | "BOOLEAN" | "OPTION" | "URL" | "EMAIL";

export type TPlusCustomerProperty = {
  id: string;
  display_name: string;
  description: string;
  property_type: TPlusPropertyType | "RELATION" | "FILE";
  is_required: boolean;
  is_multi: boolean;
  is_active: boolean;
  options: { id: string; name: string; is_default: boolean }[];
};

export type TPlusCustomerRequest = {
  id: string;
  name: string;
  description_html: string;
  link: string | null;
  work_item_ids: string[];
  created_at: string;
  source_email: string | null;
  intake_issue_id: string | null;
  intake_status: number | null;
  intake_source: string | null;
  intake_work_item_id: string | null;
  project_id: string | null;
};

export type TPlusCustomerWorkItem = {
  id: string;
  name: string;
  priority: string;
  sequence_id: number;
  project_id: string;
  project__identifier: string;
  project_name: string;
  state_name: string | null;
  state_group: string | null;
};

export type TPlusIssueCustomer = { id: string; name: string; requests: { id: string; name: string }[] };

export const STAGE_LABELS: Record<string, string> = {
  lead: "Prospect",
  sales_qualified_lead: "Prospect qualifié",
  contract_negotiation: "En négociation",
  closed_won: "Client",
  closed_lost: "Perdu",
};

export const CONTRACT_LABELS: Record<string, string> = {
  active: "Actif",
  pre_contract: "Avant contrat",
  signed: "Signé",
  inactive: "Inactif",
};

export const INTAKE_STATUS_LABELS: Record<string, string> = {
  "-2": "En attente",
  "-1": "Refusée",
  "0": "Reportée",
  "1": "Acceptée",
  "2": "Doublon",
};

export const unwrapError = (err: { response?: { data?: { error?: string } } }): never => {
  throw new Error(err?.response?.data?.error ?? "Une erreur est survenue. Réessayez.");
};

const ws = (workspaceSlug: string) => `/api/plus/customers/workspaces/${workspaceSlug}`;

export class PlusCustomerService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async list(workspaceSlug: string, query = ""): Promise<TPlusCustomerPage> {
    return this.get(`${ws(workspaceSlug)}/customers/`, { params: { query, per_page: 500 } })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async create(workspaceSlug: string, data: Partial<TPlusCustomer>): Promise<TPlusCustomer> {
    return this.post(`${ws(workspaceSlug)}/customers/`, data)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async update(workspaceSlug: string, customerId: string, data: Partial<TPlusCustomer>): Promise<TPlusCustomer> {
    return this.patch(`${ws(workspaceSlug)}/customers/${customerId}/`, data)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async remove(workspaceSlug: string, customerId: string): Promise<void> {
    return this.delete(`${ws(workspaceSlug)}/customers/${customerId}/`)
      .then(() => undefined)
      .catch(unwrapError);
  }

  async workItems(workspaceSlug: string, customerId: string): Promise<TPlusCustomerWorkItem[]> {
    return this.get(`${ws(workspaceSlug)}/customers/${customerId}/issues/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async unlinkWorkItem(workspaceSlug: string, customerId: string, issueId: string): Promise<void> {
    return this.delete(`${ws(workspaceSlug)}/customers/${customerId}/issues/${issueId}/`)
      .then(() => undefined)
      .catch(unwrapError);
  }

  async requests(workspaceSlug: string, customerId: string): Promise<TPlusCustomerRequest[]> {
    return this.get(`${ws(workspaceSlug)}/customers/${customerId}/requests/`)
      .then((res) => res?.data?.results ?? [])
      .catch(unwrapError);
  }

  async createRequest(
    workspaceSlug: string,
    customerId: string,
    data: { name: string; description_html?: string; link?: string }
  ): Promise<TPlusCustomerRequest> {
    return this.post(`${ws(workspaceSlug)}/customers/${customerId}/requests/`, data)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async deleteRequest(workspaceSlug: string, customerId: string, requestId: string): Promise<void> {
    return this.delete(`${ws(workspaceSlug)}/customers/${customerId}/requests/${requestId}/`)
      .then(() => undefined)
      .catch(unwrapError);
  }

  async properties(workspaceSlug: string): Promise<TPlusCustomerProperty[]> {
    return this.get(`${ws(workspaceSlug)}/customer-properties/`)
      .then((res) => res?.data?.results ?? [])
      .catch(unwrapError);
  }

  async createProperty(
    workspaceSlug: string,
    data: { display_name: string; property_type: TPlusPropertyType; is_multi?: boolean; options?: { name: string }[] }
  ): Promise<TPlusCustomerProperty> {
    return this.post(`${ws(workspaceSlug)}/customer-properties/`, { name: data.display_name, ...data })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async deleteProperty(workspaceSlug: string, propertyId: string): Promise<void> {
    return this.delete(`${ws(workspaceSlug)}/customer-properties/${propertyId}/`)
      .then(() => undefined)
      .catch(unwrapError);
  }

  async values(workspaceSlug: string, customerId: string): Promise<Record<string, string[]>> {
    return this.get(`${ws(workspaceSlug)}/customers/${customerId}/property-values/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async setValues(
    workspaceSlug: string,
    customerId: string,
    values: Record<string, string[]>
  ): Promise<Record<string, string[]>> {
    return this.post(`${ws(workspaceSlug)}/customers/${customerId}/property-values/`, {
      customer_property_values: values,
    })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async issueCustomers(workspaceSlug: string, issueId: string): Promise<TPlusIssueCustomer[]> {
    return this.get(`${ws(workspaceSlug)}/issues/${issueId}/customers/`)
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async linkIssue(workspaceSlug: string, issueId: string, customerId: string): Promise<TPlusIssueCustomer[]> {
    return this.post(`${ws(workspaceSlug)}/issues/${issueId}/customers/`, { customer_id: customerId })
      .then((res) => res?.data)
      .catch(unwrapError);
  }

  async unlinkIssue(workspaceSlug: string, issueId: string, customerId: string): Promise<void> {
    return this.delete(`${ws(workspaceSlug)}/issues/${issueId}/customers/${customerId}/`)
      .then(() => undefined)
      .catch(unwrapError);
  }
}

export const plusCustomerService = new PlusCustomerService();
