# SPDX-License-Identifier: AGPL-3.0-only
"""Routes des clients (5.4). Mêmes vues pour deux familles de chemins :

- api/v1/workspaces/<slug>/customers/... : chemins exacts du SDK plane-sdk v1, utilisés par les outils MCP
  officiels `customer`, `customer_property` et `customer_request` (public_urls.py) ;
- api/plus/customers/workspaces/<slug>/... : le front (urls.py), plus les tâches liées à une tâche donnée.

Droits : administrateurs et membres de l'espace ; propriétés (schéma) et suppression d'un client :
administrateurs. Les tâches ne sont visibles et liables que dans les projets dont on est membre.
"""

import uuid

from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Workspace

from plane_plus.core.api import PlusAPIView

from . import services
from .models import Customer, CustomerProperty, CustomerRequest, CustomerWorkItem
from .serializers import (
    customer_to_dict,
    linked_work_item_to_dict,
    property_to_dict,
    request_to_dict,
    work_item_to_dict,
)

DEFAULT_PER_PAGE = 100
MAX_PER_PAGE = 1000


def _error(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({"error": message}, status=code)


def _not_found(what):
    return _error(f"{what} introuvable.", status.HTTP_404_NOT_FOUND)


def paginate(request, queryset, serialize, default_per_page=DEFAULT_PER_PAGE):
    """Pagination par curseur au format de Plane (« par_page:page:0 »), attendu par PaginatedResponse du SDK."""
    try:
        per_page = min(max(int(request.query_params.get("per_page") or default_per_page), 1), MAX_PER_PAGE)
    except ValueError:
        per_page = default_per_page
    page = 0
    cursor = request.query_params.get("cursor")
    if cursor:
        try:
            parts = cursor.split(":")
            per_page = min(max(int(parts[0]), 1), MAX_PER_PAGE)
            page = max(int(parts[1]), 0)
        except (ValueError, IndexError):
            page = 0
    total = queryset.count()
    start = page * per_page
    rows = [serialize(item) for item in queryset[start : start + per_page]]
    total_pages = max((total + per_page - 1) // per_page, 1) if total else 0
    return Response(
        {
            "grouped_by": None,
            "sub_grouped_by": None,
            "total_count": total,
            "next_cursor": f"{per_page}:{page + 1}:0",
            "prev_cursor": f"{per_page}:{max(page - 1, 0)}:{1 if page > 0 else 0}",
            "next_page_results": start + per_page < total,
            "prev_page_results": page > 0,
            "count": len(rows),
            "total_pages": total_pages,
            "total_results": total,
            "extra_stats": None,
            "results": rows,
        }
    )


def _customer(slug, customer_id):
    return Customer.objects.filter(workspace__slug=slug, id=customer_id).first()


# --- Clients ----------------------------------------------------------------------------------


class CustomersEndpoint(PlusAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        customers = Customer.objects.filter(workspace__slug=slug, archived_at__isnull=True)
        customers = services.search_customers(customers, request.query_params.get("query") or "")
        customers = services.annotate_counts(customers).order_by("name")
        return paginate(request, customers, customer_to_dict)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        try:
            customer, created = services.upsert_customer(workspace, request.data, request.user)
        except services.CustomerError as exc:
            return _error(str(exc))
        return Response(customer_to_dict(customer), status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug):
        """Suppression par référence externe (SDK) : sans correspondance, rien n'est fait."""
        source = request.query_params.get("external_source")
        external_id = request.query_params.get("external_id")
        if not (source and external_id):
            return _error("Précisez external_source et external_id.")
        Customer.objects.filter(workspace__slug=slug, external_source=source, external_id=external_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CustomerDetailEndpoint(PlusAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, customer_id):
        customer = services.annotate_counts(Customer.objects.filter(workspace__slug=slug, id=customer_id)).first()
        return Response(customer_to_dict(customer)) if customer else _not_found("Client")

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def patch(self, request, slug, customer_id):
        customer = _customer(slug, customer_id)
        if customer is None:
            return _not_found("Client")
        try:
            customer = services.update_customer(customer, request.data, request.user)
        except services.CustomerError as exc:
            return _error(str(exc))
        return Response(customer_to_dict(customer))

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, customer_id):
        customer = _customer(slug, customer_id)
        if customer is None:
            return _not_found("Client")
        customer.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- Tâches d'un client ------------------------------------------------------------------------


class CustomerWorkItemsEndpoint(PlusAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, customer_id):
        customer = _customer(slug, customer_id)
        if customer is None:
            return _not_found("Client")
        issues = services.customer_work_items(
            customer,
            request.user,
            customer_request_id=request.query_params.get("customer_request_id") or None,
            search=request.query_params.get("search") or None,
        )
        return Response([work_item_to_dict(issue) for issue in issues])

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug, customer_id):
        customer = _customer(slug, customer_id)
        if customer is None:
            return _not_found("Client")
        customer_request = None
        request_id = request.query_params.get("customer_request_id") or request.data.get("customer_request_id")
        if request_id:
            customer_request = CustomerRequest.objects.filter(customer=customer, id=request_id).first()
            if customer_request is None:
                return _not_found("Demande")
        ids = request.data.get("issue_ids") or request.data.get("work_item_ids")
        try:
            added = services.link_work_items(customer, ids, request.user, customer_request=customer_request)
        except services.CustomerError as exc:
            return _error(str(exc))
        return Response(
            {
                "message": f"{len(added)} tâche(s) liée(s) au client.",
                "linked_issues": [linked_work_item_to_dict(issue) for issue in added],
            }
        )


class CustomerWorkItemDetailEndpoint(PlusAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def delete(self, request, slug, customer_id, issue_id):
        customer = _customer(slug, customer_id)
        if customer is None:
            return _not_found("Client")
        if not services.visible_issues(customer.workspace_id, request.user).filter(id=issue_id).exists():
            return _not_found("Tâche")
        count = services.unlink_work_item(customer, issue_id, request.query_params.get("customer_request_id"))
        if not count:
            return _not_found("Lien entre le client et la tâche")
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- Demandes d'un client ----------------------------------------------------------------------


class CustomerRequestsEndpoint(PlusAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, customer_id):
        customer = _customer(slug, customer_id)
        if customer is None:
            return _not_found("Client")
        requests = customer.requests.select_related("intake_issue").order_by("-created_at")
        query = request.query_params.get("query")
        if query:
            requests = requests.filter(name__icontains=query)
        return paginate(request, requests, request_to_dict, default_per_page=MAX_PER_PAGE)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug, customer_id):
        customer = _customer(slug, customer_id)
        if customer is None:
            return _not_found("Client")
        try:
            created = services.create_request(customer, request.data, request.user)
        except services.CustomerError as exc:
            return _error(str(exc))
        return Response(request_to_dict(created), status=status.HTTP_201_CREATED)


class CustomerRequestDetailEndpoint(PlusAPIView):
    def _get(self, slug, customer_id, request_id):
        return (
            CustomerRequest.objects.filter(customer__workspace__slug=slug, customer_id=customer_id, id=request_id)
            .select_related("intake_issue", "customer")
            .first()
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, customer_id, request_id):
        found = self._get(slug, customer_id, request_id)
        return Response(request_to_dict(found)) if found else _not_found("Demande")

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def patch(self, request, slug, customer_id, request_id):
        found = self._get(slug, customer_id, request_id)
        if found is None:
            return _not_found("Demande")
        try:
            found = services.update_request(found, request.data, request.user)
        except services.CustomerError as exc:
            return _error(str(exc))
        return Response(request_to_dict(found))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def delete(self, request, slug, customer_id, request_id):
        found = self._get(slug, customer_id, request_id)
        if found is None:
            return _not_found("Demande")
        found.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- Propriétés ---------------------------------------------------------------------------------


class CustomerPropertiesEndpoint(PlusAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        props = CustomerProperty.objects.filter(workspace__slug=slug).prefetch_related("options")
        return paginate(request, props, property_to_dict)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        try:
            prop = services.create_property(Workspace.objects.get(slug=slug), request.data, request.user)
        except services.CustomerError as exc:
            return _error(str(exc))
        return Response(property_to_dict(prop), status=status.HTTP_201_CREATED)


class CustomerPropertyDetailEndpoint(PlusAPIView):
    def _get(self, slug, property_id):
        return CustomerProperty.objects.filter(workspace__slug=slug, id=property_id).first()

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, property_id):
        prop = self._get(slug, property_id)
        return Response(property_to_dict(prop)) if prop else _not_found("Propriété")

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug, property_id):
        prop = self._get(slug, property_id)
        if prop is None:
            return _not_found("Propriété")
        try:
            prop = services.update_property(prop, request.data, request.user)
        except services.CustomerError as exc:
            return _error(str(exc))
        return Response(property_to_dict(prop))

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, property_id):
        prop = self._get(slug, property_id)
        if prop is None:
            return _not_found("Propriété")
        prop.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CustomerPropertyValuesEndpoint(PlusAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, customer_id):
        customer = _customer(slug, customer_id)
        return Response(services.values_map(customer)) if customer else _not_found("Client")

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug, customer_id):
        customer = _customer(slug, customer_id)
        if customer is None:
            return _not_found("Client")
        try:
            values = services.set_values(customer, request.data.get("customer_property_values"), request.user)
        except services.CustomerError as exc:
            return _error(str(exc))
        return Response(values)


class CustomerPropertyValueDetailEndpoint(PlusAPIView):
    def _get(self, slug, customer_id, property_id):
        customer = _customer(slug, customer_id)
        prop = CustomerProperty.objects.filter(workspace__slug=slug, id=property_id).first()
        return customer, prop

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, customer_id, property_id):
        customer, prop = self._get(slug, customer_id, property_id)
        if customer is None or prop is None:
            return _not_found("Client ou propriété")
        return Response({str(prop.id): services.values_map(customer, prop).get(str(prop.id), [])})

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def patch(self, request, slug, customer_id, property_id):
        customer, prop = self._get(slug, customer_id, property_id)
        if customer is None or prop is None:
            return _not_found("Client ou propriété")
        try:
            values = services.set_values(customer, {str(prop.id): request.data.get("values") or []}, request.user)
        except services.CustomerError as exc:
            return _error(str(exc))
        return Response({str(prop.id): values.get(str(prop.id), [])})


# --- Clients d'une tâche (front, outil plus_project) -------------------------------------------------


class WorkItemCustomersEndpoint(PlusAPIView):
    """Clients liés à une tâche ; lier un client (POST {customer_id}) depuis la tâche."""

    def _issue(self, slug, issue_id, user):
        workspace = Workspace.objects.filter(slug=slug).first()
        if workspace is None:
            return None
        return services.visible_issues(workspace.id, user).filter(id=issue_id).select_related("project").first()

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, issue_id):
        issue = self._issue(slug, issue_id, request.user)
        if issue is None:
            return _not_found("Tâche")
        return self._list(issue)

    def _list(self, issue):
        links = CustomerWorkItem.objects.filter(issue=issue).select_related("customer", "customer_request")
        customers = {}
        for link in links:
            entry = customers.setdefault(
                str(link.customer_id),
                {
                    "id": str(link.customer_id),
                    "name": link.customer.name,
                    "logo_props": link.customer.logo_props,
                    "requests": [],
                },
            )
            if link.customer_request_id:
                entry["requests"].append({"id": str(link.customer_request_id), "name": link.customer_request.name})
        return Response(sorted(customers.values(), key=lambda c: c["name"].lower()))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug, issue_id):
        issue = self._issue(slug, issue_id, request.user)
        if issue is None:
            return _not_found("Tâche")
        try:
            customer = _customer(slug, uuid.UUID(str(request.data.get("customer_id"))))
        except ValueError:
            customer = None
        if customer is None:
            return _not_found("Client")
        services.link_work_items(customer, [str(issue.id)], request.user)
        return self._list(issue)


class WorkItemCustomerDetailEndpoint(PlusAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def delete(self, request, slug, issue_id, customer_id):
        customer = _customer(slug, customer_id)
        if customer is None:
            return _not_found("Client")
        if not services.visible_issues(customer.workspace_id, request.user).filter(id=issue_id).exists():
            return _not_found("Tâche")
        if not services.unlink_work_item(customer, issue_id):
            return _not_found("Lien entre le client et la tâche")
        return Response(status=status.HTTP_204_NO_CONTENT)
