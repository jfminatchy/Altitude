# SPDX-License-Identifier: AGPL-3.0-only
"""Chemins du SDK plane-sdk 0.3.3 (API v1) que Plane open source ne sert pas.

- plane/api/workspace_project_states.py : états de projet de l'espace (1.15) ;
- plane/api/milestones.py : jalons et leurs tâches (1.17), utilisés par l'outil MCP officiel « milestone » ;
- plane/api/projects.py (get_features / update_features) : fonctionnalités d'un projet, dont
  project_updates (1.16), utilisées par l'outil MCP officiel « project ».
"""

from django.urls import path

from . import views

W = "api/v1/workspaces/<str:slug>/"
PROJECT = W + "projects/<uuid:project_id>/"
MILESTONE = PROJECT + "milestones/<uuid:milestone_id>/"

urlpatterns = [
    path(W + "project-states/", views.ProjectStatesEndpoint.as_view(), name="plus-v1-project-states"),
    path(
        W + "project-states/<uuid:state_id>/",
        views.ProjectStateDetailEndpoint.as_view(),
        name="plus-v1-project-state",
    ),
    path(PROJECT + "features/", views.ProjectFeaturesEndpoint.as_view(), name="plus-v1-project-features"),
    path(PROJECT + "milestones/", views.MilestonesEndpoint.as_view(), name="plus-v1-milestones"),
    path(MILESTONE, views.MilestoneDetailEndpoint.as_view(), name="plus-v1-milestone"),
    path(MILESTONE + "work-items/", views.MilestoneWorkItemsEndpoint.as_view(), name="plus-v1-milestone-work-items"),
]
