# SPDX-License-Identifier: AGPL-3.0-only
"""Routes api/plus/pagedb/ : front de plane-plus et outil MCP plus_wiki (actions database_*)."""

from django.urls import path

from . import views

W = "workspaces/<str:slug>/"
DB = W + "databases/<uuid:database_id>/"

urlpatterns = [
    path(W + "pages/<uuid:page_id>/databases/", views.PageDatabasesEndpoint.as_view(), name="plus-pagedb-page"),
    path(DB, views.DatabaseDetailEndpoint.as_view(), name="plus-pagedb-database"),
    path(DB + "duplicate/", views.DatabaseDuplicateEndpoint.as_view(), name="plus-pagedb-duplicate"),
    path(DB + "columns/", views.DatabaseColumnsEndpoint.as_view(), name="plus-pagedb-columns"),
    path(DB + "columns/<uuid:column_id>/", views.DatabaseColumnDetailEndpoint.as_view(), name="plus-pagedb-column"),
    path(DB + "rows/", views.DatabaseRowsEndpoint.as_view(), name="plus-pagedb-rows"),
    path(DB + "rows/delete/", views.DatabaseRowsDeleteEndpoint.as_view(), name="plus-pagedb-rows-delete"),
    path(DB + "rows/<uuid:row_id>/", views.DatabaseRowDetailEndpoint.as_view(), name="plus-pagedb-row"),
    path(DB + "export/", views.DatabaseExportEndpoint.as_view(), name="plus-pagedb-export"),
    path(DB + "import/", views.DatabaseImportEndpoint.as_view(), name="plus-pagedb-import"),
    path(DB + "people/", views.DatabasePeopleEndpoint.as_view(), name="plus-pagedb-people"),
    path(DB + "work-items/", views.DatabaseWorkItemsEndpoint.as_view(), name="plus-pagedb-work-items"),
]
