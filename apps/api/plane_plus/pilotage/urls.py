# SPDX-License-Identifier: AGPL-3.0-only
"""Routes api/plus/pilotage/ : front de plane-plus et outil MCP plus_project."""

from django.urls import path

from . import views

W = "workspaces/<str:slug>/"
PROJECT = W + "projects/<uuid:project_id>/"
MILESTONE = PROJECT + "milestones/<uuid:milestone_id>/"
UPDATE = PROJECT + "updates/<uuid:update_id>/"

urlpatterns = [
    # 1.15 États de projet
    path(W + "project-states/", views.ProjectStatesEndpoint.as_view(), name="plus-pilotage-states"),
    path(
        W + "project-states/<uuid:state_id>/",
        views.ProjectStateDetailEndpoint.as_view(),
        name="plus-pilotage-state",
    ),
    path(W + "projects-pilotage/", views.WorkspaceProjectsPilotageEndpoint.as_view(), name="plus-pilotage-projects"),
    path(PROJECT + "pilotage/", views.ProjectPilotageEndpoint.as_view(), name="plus-pilotage-project"),
    path(PROJECT + "features/", views.ProjectFeaturesEndpoint.as_view(), name="plus-pilotage-features"),
    # 1.12 et 1.13 Vues d'ensemble
    path(PROJECT + "overview/", views.ProjectOverviewEndpoint.as_view(), name="plus-pilotage-overview"),
    path(
        PROJECT + "modules/<uuid:module_id>/overview/",
        views.ModuleOverviewEndpoint.as_view(),
        name="plus-pilotage-module-overview",
    ),
    # 1.17 Jalons
    path(PROJECT + "milestones/", views.MilestonesEndpoint.as_view(), name="plus-pilotage-milestones"),
    path(MILESTONE, views.MilestoneDetailEndpoint.as_view(), name="plus-pilotage-milestone"),
    path(
        MILESTONE + "work-items/",
        views.MilestoneWorkItemsEndpoint.as_view(),
        name="plus-pilotage-milestone-work-items",
    ),
    # 1.16 Mises à jour
    path(PROJECT + "updates/", views.UpdatesEndpoint.as_view(), name="plus-pilotage-updates"),
    path(UPDATE, views.UpdateDetailEndpoint.as_view(), name="plus-pilotage-update"),
    path(UPDATE + "comments/", views.UpdateCommentsEndpoint.as_view(), name="plus-pilotage-update-comments"),
    path(
        UPDATE + "comments/<uuid:comment_id>/",
        views.UpdateCommentDetailEndpoint.as_view(),
        name="plus-pilotage-update-comment",
    ),
]
