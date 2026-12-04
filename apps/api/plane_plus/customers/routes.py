# SPDX-License-Identifier: AGPL-3.0-only
"""Chemins des clients, relatifs à l'espace : servis sous api/v1/workspaces/<slug>/ (SDK) et
api/plus/customers/workspaces/<slug>/ (front). Voir views.py."""

from django.urls import path

from . import views

ROUTES = (
    ("customers/", views.CustomersEndpoint, "customers"),
    ("customers/<uuid:customer_id>/", views.CustomerDetailEndpoint, "customer"),
    ("customers/<uuid:customer_id>/issues/", views.CustomerWorkItemsEndpoint, "customer-issues"),
    ("customers/<uuid:customer_id>/issues/<uuid:issue_id>/", views.CustomerWorkItemDetailEndpoint, "customer-issue"),
    ("customers/<uuid:customer_id>/requests/", views.CustomerRequestsEndpoint, "customer-requests"),
    (
        "customers/<uuid:customer_id>/requests/<uuid:request_id>/",
        views.CustomerRequestDetailEndpoint,
        "customer-request",
    ),
    ("customers/<uuid:customer_id>/property-values/", views.CustomerPropertyValuesEndpoint, "customer-values"),
    (
        "customers/<uuid:customer_id>/property-values/<uuid:property_id>/",
        views.CustomerPropertyValueDetailEndpoint,
        "customer-value",
    ),
    ("customer-properties/", views.CustomerPropertiesEndpoint, "customer-properties"),
    ("customer-properties/<uuid:property_id>/", views.CustomerPropertyDetailEndpoint, "customer-property"),
)


def patterns(prefix, name_prefix):
    return [path(prefix + route, view.as_view(), name=f"{name_prefix}-{name}") for route, view, name in ROUTES]
