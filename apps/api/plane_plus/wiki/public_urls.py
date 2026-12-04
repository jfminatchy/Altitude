# SPDX-License-Identifier: AGPL-3.0-only
"""Chemins du SDK plane-sdk 0.3.3 (API v1) que Plane open source ne sert pas.

- plane/api/pages.py : pages d'espace (wiki) et pages de projet ;
- plane/api/collections/ : collections, leurs pages et leurs membres.

L'outil MCP officiel « page » et « collection » fonctionne ainsi sans modification.
"""

from django.urls import path

from . import views

W = "api/v1/workspaces/<str:slug>/"
COLLECTION = W + "collections/<uuid:collection_id>/"
PROJECT_PAGES = W + "projects/<uuid:project_id>/pages/"

urlpatterns = [
    # Pages d'espace (wiki)
    path(W + "pages/", views.WorkspacePagesEndpoint.as_view(), name="plus-v1-workspace-pages"),
    path(W + "pages/<uuid:page_id>/", views.WikiPageDetailEndpoint.as_view(), name="plus-v1-workspace-page"),
    path(
        W + "pages/<uuid:page_id>/archive/",
        views.WikiPageArchiveEndpoint.as_view(),
        name="plus-v1-workspace-page-archive",
    ),
    # Pages de projet
    path(PROJECT_PAGES, views.ProjectPagesEndpoint.as_view(), name="plus-v1-project-pages"),
    path(PROJECT_PAGES + "<uuid:page_id>/", views.ProjectPageDetailEndpoint.as_view(), name="plus-v1-project-page"),
    path(
        PROJECT_PAGES + "<uuid:page_id>/archive/",
        views.ProjectPageArchiveEndpoint.as_view(),
        name="plus-v1-project-page-archive",
    ),
    # Collections
    path(W + "collections/", views.CollectionsEndpoint.as_view(), name="plus-v1-collections"),
    path(COLLECTION, views.CollectionDetailEndpoint.as_view(), name="plus-v1-collection"),
    path(COLLECTION + "pages/", views.CollectionPagesEndpoint.as_view(), name="plus-v1-collection-pages"),
    path(
        COLLECTION + "pages-search/",
        views.CollectionPagesSearchEndpoint.as_view(),
        name="plus-v1-collection-pages-search",
    ),
    path(
        COLLECTION + "pages/<uuid:page_collection_id>/",
        views.CollectionPageDetailEndpoint.as_view(),
        name="plus-v1-collection-page",
    ),
    path(COLLECTION + "members/", views.CollectionMembersEndpoint.as_view(), name="plus-v1-collection-members"),
    path(
        COLLECTION + "members/<uuid:member_id>/",
        views.CollectionMemberDetailEndpoint.as_view(),
        name="plus-v1-collection-member",
    ),
]
