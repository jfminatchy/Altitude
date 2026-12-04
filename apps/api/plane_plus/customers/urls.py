# SPDX-License-Identifier: AGPL-3.0-only
"""Routes api/plus/customers/ : le front et l'outil MCP plus_project."""

from django.urls import path

from . import views
from .routes import patterns

WS = "workspaces/<str:slug>/"

urlpatterns = patterns(WS, "plus") + [
    path(
        WS + "issues/<uuid:issue_id>/customers/", views.WorkItemCustomersEndpoint.as_view(), name="plus-issue-customers"
    ),
    path(
        WS + "issues/<uuid:issue_id>/customers/<uuid:customer_id>/",
        views.WorkItemCustomerDetailEndpoint.as_view(),
        name="plus-issue-customer",
    ),
]
