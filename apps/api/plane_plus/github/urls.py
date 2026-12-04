# SPDX-License-Identifier: AGPL-3.0-only
from django.urls import path

from . import views

PR = "workspaces/<str:slug>/projects/<uuid:project_id>/"
REPO = PR + "repositories/<uuid:repository_id>/"

urlpatterns = [
    path(PR + "repositories/", views.RepositoriesEndpoint.as_view(), name="plus-github-repositories"),
    path(REPO, views.RepositoryDetailEndpoint.as_view(), name="plus-github-repository"),
    path(REPO + "check/", views.RepositoryCheckEndpoint.as_view(), name="plus-github-repository-check"),
    path(REPO + "deliveries/", views.DeliveriesEndpoint.as_view(), name="plus-github-deliveries"),
    path(
        PR + "work-items/<uuid:issue_id>/github/",
        views.WorkItemReferencesEndpoint.as_view(),
        name="plus-github-work-item",
    ),
    path("hooks/<uuid:repository_id>/", views.GithubHookEndpoint.as_view(), name="plus-github-hook"),
]
