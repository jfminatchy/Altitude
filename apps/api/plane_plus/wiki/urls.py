# SPDX-License-Identifier: AGPL-3.0-only
"""Routes api/plus/wiki/ : front de plane-plus, serveur temps réel et outil MCP plus_wiki."""

from django.urls import path

from . import views

W = "workspaces/<str:slug>/"
PAGE = W + "pages/<uuid:page_id>/"
COLLECTION = W + "collections/<uuid:collection_id>/"

urlpatterns = [
    # Arborescence et listes
    path(W + "tree/", views.WikiTreeEndpoint.as_view(), name="plus-wiki-tree"),
    path(W + "shared-pages/", views.SharedWithMeEndpoint.as_view(), name="plus-wiki-shared"),
    path(
        W + "projects/<uuid:project_id>/page-tree/",
        views.ProjectPageTreeEndpoint.as_view(),
        name="plus-wiki-project-tree",
    ),
    # Pages (toute page lisible : wiki, page partagée, page de projet)
    path(W + "pages/", views.WorkspacePagesEndpoint.as_view(), name="plus-wiki-pages"),
    path(PAGE, views.PageDetailEndpoint.as_view(), name="plus-wiki-page"),
    path(PAGE + "archive/", views.PageArchiveEndpoint.as_view(), name="plus-wiki-page-archive"),
    path(PAGE + "move/", views.PageMoveEndpoint.as_view(), name="plus-wiki-page-move"),
    path(PAGE + "collection/", views.PageCollectionEndpoint.as_view(), name="plus-wiki-page-collection"),
    path(PAGE + "breadcrumb/", views.PageBreadcrumbEndpoint.as_view(), name="plus-wiki-page-breadcrumb"),
    path(PAGE + "children/", views.PageChildrenEndpoint.as_view(), name="plus-wiki-page-children"),
    path(PAGE + "description/", views.PageDescriptionEndpoint.as_view(), name="plus-wiki-page-description"),
    path(PAGE + "mentions/", views.PageMentionsEndpoint.as_view(), name="plus-wiki-page-mentions"),
    path(PAGE + "live-access/", views.PageLiveAccessEndpoint.as_view(), name="plus-wiki-page-live-access"),
    path(PAGE + "versions/", views.PageVersionsEndpoint.as_view(), name="plus-wiki-page-versions"),
    path(PAGE + "versions/<uuid:pk>/", views.PageVersionsEndpoint.as_view(), name="plus-wiki-page-version"),
    # Partages
    path(PAGE + "shares/", views.PageSharesEndpoint.as_view(), name="plus-wiki-page-shares"),
    path(PAGE + "shares/<uuid:share_id>/", views.PageShareDetailEndpoint.as_view(), name="plus-wiki-page-share"),
    # Collections (mêmes vues que les chemins du SDK)
    path(W + "collections/", views.CollectionsEndpoint.as_view(), name="plus-wiki-collections"),
    path(COLLECTION, views.CollectionDetailEndpoint.as_view(), name="plus-wiki-collection"),
    path(COLLECTION + "pages/", views.CollectionPagesEndpoint.as_view(), name="plus-wiki-collection-pages"),
    path(
        COLLECTION + "pages-search/",
        views.CollectionPagesSearchEndpoint.as_view(),
        name="plus-wiki-collection-pages-search",
    ),
    path(
        COLLECTION + "pages/<uuid:page_collection_id>/",
        views.CollectionPageDetailEndpoint.as_view(),
        name="plus-wiki-collection-page",
    ),
    path(COLLECTION + "members/", views.CollectionMembersEndpoint.as_view(), name="plus-wiki-collection-members"),
    path(
        COLLECTION + "members/<uuid:member_id>/",
        views.CollectionMemberDetailEndpoint.as_view(),
        name="plus-wiki-collection-member",
    ),
]
