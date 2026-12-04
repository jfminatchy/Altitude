# SPDX-License-Identifier: AGPL-3.0-only
"""Chemins du SDK plane-sdk (api/v2/automations), montés à la racine avant ceux de Plane (qui ne les sert pas)."""

from django.urls import path

from . import public_views as v

P = "api/v2/workspaces/<str:slug>/projects/<uuid:project_id>/automations/"
W = "api/v2/workspaces/<str:slug>/automations/"
A = "<uuid:automation_id>/"
C = "<uuid:child_id>/"

urlpatterns = [
    path(P, v.ProjectAutomationsEndpoint.as_view(), name="plus-v2-p-automations"),
    path(P + A, v.ProjectAutomationDetailEndpoint.as_view(), name="plus-v2-p-automation"),
    path(P + A + "status/", v.ProjectAutomationStatusEndpoint.as_view(), name="plus-v2-p-automation-status"),
    path(P + A + "nodes/", v.ProjectNodesEndpoint.as_view(), name="plus-v2-p-nodes"),
    path(P + A + "nodes/" + C, v.ProjectNodeDetailEndpoint.as_view(), name="plus-v2-p-node"),
    path(
        P + A + "nodes/" + C + "regenerate-webhook-secret/",
        v.ProjectNodeSecretEndpoint.as_view(),
        name="plus-v2-p-node-secret",
    ),
    path(P + A + "edges/", v.ProjectEdgesEndpoint.as_view(), name="plus-v2-p-edges"),
    path(P + A + "edges/" + C, v.ProjectEdgeDetailEndpoint.as_view(), name="plus-v2-p-edge"),
    path(P + A + "activities/", v.ProjectActivitiesEndpoint.as_view(), name="plus-v2-p-activities"),
    path(P + A + "activities/" + C, v.ProjectActivityDetailEndpoint.as_view(), name="plus-v2-p-activity"),
    path(W, v.WorkspaceAutomationsEndpoint.as_view(), name="plus-v2-w-automations"),
    path(W + A, v.WorkspaceAutomationDetailEndpoint.as_view(), name="plus-v2-w-automation"),
    path(W + A + "status/", v.WorkspaceAutomationStatusEndpoint.as_view(), name="plus-v2-w-automation-status"),
    path(W + A + "nodes/", v.WorkspaceNodesEndpoint.as_view(), name="plus-v2-w-nodes"),
    path(W + A + "nodes/" + C, v.WorkspaceNodeDetailEndpoint.as_view(), name="plus-v2-w-node"),
    path(
        W + A + "nodes/" + C + "regenerate-webhook-secret/",
        v.WorkspaceNodeSecretEndpoint.as_view(),
        name="plus-v2-w-node-secret",
    ),
    path(W + A + "edges/", v.WorkspaceEdgesEndpoint.as_view(), name="plus-v2-w-edges"),
    path(W + A + "edges/" + C, v.WorkspaceEdgeDetailEndpoint.as_view(), name="plus-v2-w-edge"),
    path(W + A + "activities/", v.WorkspaceActivitiesEndpoint.as_view(), name="plus-v2-w-activities"),
    path(W + A + "activities/" + C, v.WorkspaceActivityDetailEndpoint.as_view(), name="plus-v2-w-activity"),
]
