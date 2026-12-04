# SPDX-License-Identifier: AGPL-3.0-only
"""Chemins montés à la racine, avant ceux de Plane (qui ne les sert pas) :

- la route de modification en masse qu'appelle déjà le front de Plane (version payante) ;
- les chemins du SDK plane-sdk pour les dépendances et les modifications en masse (v1 et v2).
"""

from django.urls import path

from . import public_views as public
from . import views

V1_WORKSPACE = "api/v1/workspaces/<str:slug>/"
V1_ITEM = V1_WORKSPACE + "projects/<uuid:project_id>/work-items/<uuid:issue_id>/"
V2_PROJECT = "api/v2/workspaces/<str:slug>/projects/<uuid:project_id>/"
V2_ITEM = V2_PROJECT + "work-items/<uuid:work_item_id>/"

urlpatterns = [
    # Front de Plane : store issue bulkUpdateProperties -> IssueService.bulkOperations
    path(
        "api/workspaces/<str:slug>/projects/<uuid:project_id>/bulk-operation-issues/",
        views.PlaneBulkOperationEndpoint.as_view(),
        name="plus-plane-bulk-operation",
    ),
    # SDK v1 : client.work_items.dependencies / custom_relations / work_item_relation_definitions
    path(V1_ITEM + "dependencies/", public.V1DependenciesEndpoint.as_view(), name="plus-v1-dependencies"),
    path(
        V1_ITEM + "dependencies/<uuid:related_id>/",
        public.V1DependencyDetailEndpoint.as_view(),
        name="plus-v1-dependency",
    ),
    path(V1_ITEM + "work-item-relations/", public.V1CustomRelationsEndpoint.as_view(), name="plus-v1-relations"),
    path(
        V1_ITEM + "work-item-relations/<uuid:related_id>/",
        public.V1CustomRelationDetailEndpoint.as_view(),
        name="plus-v1-relation",
    ),
    path(
        V1_WORKSPACE + "work-item-relation-definitions/",
        public.V1RelationDefinitionsEndpoint.as_view(),
        name="plus-v1-relation-definitions",
    ),
    # SDK v2 : work_items.bulk_update / bulk_delete et work_items.dependencies
    path(V2_PROJECT + "work-items/bulk-update/", public.V2BulkUpdateEndpoint.as_view(), name="plus-v2-bulk-update"),
    path(V2_PROJECT + "work-items/bulk-delete/", public.V2BulkDeleteEndpoint.as_view(), name="plus-v2-bulk-delete"),
    path(V2_ITEM + "dependencies/", public.V2DependenciesEndpoint.as_view(), name="plus-v2-dependencies"),
    path(
        V2_ITEM + "dependencies/<uuid:related_id>/",
        public.V2DependencyDetailEndpoint.as_view(),
        name="plus-v2-dependency",
    ),
]
