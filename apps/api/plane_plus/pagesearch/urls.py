# SPDX-License-Identifier: AGPL-3.0-only
"""Routes api/plus/pagesearch/ : recherche, consultations et statistiques des pages.

Les exports de pages passent par la file d'export du lot 3 (api/plus/exports/, type « pages »).
"""

from django.urls import path

from . import views

W = "workspaces/<str:slug>/"
PAGE = W + "pages/<uuid:page_id>/"

urlpatterns = [
    path(W + "search/", views.PageSearchEndpoint.as_view(), name="plus-pagesearch-search"),
    path(W + "stats/", views.WorkspacePageStatsEndpoint.as_view(), name="plus-pagesearch-workspace-stats"),
    path(PAGE + "view/", views.PageViewEndpoint.as_view(), name="plus-pagesearch-page-view"),
    path(PAGE + "stats/", views.PageStatsEndpoint.as_view(), name="plus-pagesearch-page-stats"),
]
