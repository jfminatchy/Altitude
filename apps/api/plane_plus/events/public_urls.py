# SPDX-License-Identifier: AGPL-3.0-only
"""Chemins du SDK plane-sdk, montés à la racine avant ceux de Plane (qui ne les sert pas)."""

from django.urls import path

from . import public_views as views

V2_WS = "api/v2/workspaces/<str:slug>/"

urlpatterns = [
    path(V2_WS + "audit-logs/", views.V2AuditLogsEndpoint.as_view(), name="plus-v2-audit-logs"),
    path(V2_WS + "audit-logs/<uuid:log_id>/", views.V2AuditLogDetailEndpoint.as_view(), name="plus-v2-audit-log"),
]
