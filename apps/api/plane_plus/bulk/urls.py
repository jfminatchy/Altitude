# SPDX-License-Identifier: AGPL-3.0-only
"""Routes api/plus/bulk/ : front de plane-plus, API et outil MCP plus_work."""

from django.urls import path

from . import views

PROJECT = "workspaces/<str:slug>/projects/<uuid:project_id>/"

urlpatterns = [
    path(PROJECT + "issues/bulk-update/", views.BulkUpdateEndpoint.as_view(), name="plus-bulk-update"),
    path(PROJECT + "issues/bulk-archive/", views.BulkArchiveEndpoint.as_view(), name="plus-bulk-archive"),
    path(PROJECT + "issues/bulk-delete/", views.BulkDeleteEndpoint.as_view(), name="plus-bulk-delete"),
    path(PROJECT + "dependencies/", views.DependencyGraphEndpoint.as_view(), name="plus-dependency-graph"),
    path(
        PROJECT + "issues/<uuid:issue_id>/dependencies/",
        views.IssueDependenciesEndpoint.as_view(),
        name="plus-issue-dependencies",
    ),
    path(
        PROJECT + "issues/<uuid:issue_id>/dependencies/<uuid:related_id>/",
        views.IssueDependencyDetailEndpoint.as_view(),
        name="plus-issue-dependency",
    ),
]
