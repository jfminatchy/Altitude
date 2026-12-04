# SPDX-License-Identifier: AGPL-3.0-only
"""Chemins du SDK plane-sdk 0.3.3 (API v1) que Plane open source ne sert pas.

- plane/api/work_items/pages.py : liens entre une tâche et des pages (list, retrieve, create,
  delete), utilisés par l'outil MCP officiel « page » (list_workitem_pages, attach_to_workitem,
  detach_from_workitem).
"""

from django.urls import path

from . import views

WORK_ITEM = "api/v1/workspaces/<str:slug>/projects/<uuid:project_id>/work-items/<uuid:work_item_id>/"

urlpatterns = [
    path(WORK_ITEM + "pages/", views.WorkItemPagesEndpoint.as_view(), name="plus-v1-work-item-pages"),
    path(
        WORK_ITEM + "pages/<uuid:link_id>/",
        views.WorkItemPageDetailEndpoint.as_view(),
        name="plus-v1-work-item-page",
    ),
]
