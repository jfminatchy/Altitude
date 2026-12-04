# SPDX-License-Identifier: AGPL-3.0-only
"""Chemins du SDK plane-sdk, montés à la racine avant ceux de Plane (qui ne les sert pas)."""

from django.urls import path

from . import public_views as views

V1_PROJECT = "api/v1/workspaces/<str:slug>/projects/<uuid:project_id>/"
V2_PROJECT = "api/v2/workspaces/<str:slug>/projects/<uuid:project_id>/"

urlpatterns = [
    path(V1_PROJECT + "total-worklogs/", views.V1ProjectTotalWorklogsEndpoint.as_view(), name="plus-v1-total-worklogs"),
    path(V2_PROJECT + "worklogs/summary/", views.V2ProjectWorklogSummaryEndpoint.as_view(), name="plus-v2-summary"),
    path(
        V2_PROJECT + "work-items/<uuid:work_item_id>/worklogs/",
        views.V2WorklogsEndpoint.as_view(),
        name="plus-v2-worklogs",
    ),
    path(
        V2_PROJECT + "work-items/<uuid:work_item_id>/worklogs/<uuid:worklog_id>/",
        views.V2WorklogDetailEndpoint.as_view(),
        name="plus-v2-worklog",
    ),
]

# v1 : le SDK utilise work-items/ ; la documentation de Plane utilise aussi issues/.
for segment in ("work-items", "issues"):
    urlpatterns += [
        path(
            f"{V1_PROJECT}{segment}/<uuid:issue_id>/worklogs/",
            views.V1WorklogsEndpoint.as_view(),
            name=f"plus-v1-worklogs-{segment}",
        ),
        path(
            f"{V1_PROJECT}{segment}/<uuid:issue_id>/worklogs/<uuid:worklog_id>/",
            views.V1WorklogDetailEndpoint.as_view(),
            name=f"plus-v1-worklog-{segment}",
        ),
    ]
