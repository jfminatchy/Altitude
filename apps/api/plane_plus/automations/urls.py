# SPDX-License-Identifier: AGPL-3.0-only
from django.urls import path

from . import views

WS = "workspaces/<str:slug>/"
PR = WS + "projects/<uuid:project_id>/"

urlpatterns = [
    path(WS + "catalog/", views.CatalogEndpoint.as_view(), name="plus-automation-catalog"),
    path(PR + "rules/", views.RulesEndpoint.as_view(), name="plus-automation-rules"),
    path(PR + "rules/<uuid:automation_id>/", views.RuleDetailEndpoint.as_view(), name="plus-automation-rule"),
    path(
        PR + "rules/<uuid:automation_id>/status/",
        views.RuleStatusEndpoint.as_view(),
        name="plus-automation-rule-status",
    ),
    path(PR + "runs/", views.RunsEndpoint.as_view(), name="plus-automation-runs"),
    path("hooks/<uuid:node_id>/", views.WebhookTriggerEndpoint.as_view(), name="plus-automation-hook"),
]
