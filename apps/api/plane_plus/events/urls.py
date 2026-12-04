# SPDX-License-Identifier: AGPL-3.0-only
from django.urls import path

from . import views

WS = "workspaces/<str:slug>/"

urlpatterns = [
    path(WS + "audit/settings/", views.AuditSettingsEndpoint.as_view(), name="plus-audit-settings"),
    path(WS + "audit/facets/", views.AuditFacetsEndpoint.as_view(), name="plus-audit-facets"),
]
