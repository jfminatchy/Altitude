# SPDX-License-Identifier: AGPL-3.0-only
"""Routes api/plus/templates/ : front, API et outil MCP plus_template."""

from django.urls import path

from . import views

WS = "workspaces/<str:slug>/"
PROJECT = WS + "projects/<uuid:project_id>/"

urlpatterns = [
    # Modèles de l'espace de travail (tâches, pages, projets)
    path(WS + "templates/", views.WorkspaceTemplatesEndpoint.as_view(), name="plus-ws-templates"),
    path(
        WS + "templates/<uuid:template_id>/",
        views.WorkspaceTemplateDetailEndpoint.as_view(),
        name="plus-ws-template",
    ),
    path(
        WS + "templates/<uuid:template_id>/use/",
        views.WorkspaceTemplateUseEndpoint.as_view(),
        name="plus-ws-template-use",
    ),
    # Modèles d'un projet (tâches, pages)
    path(PROJECT + "templates/", views.ProjectTemplatesEndpoint.as_view(), name="plus-project-templates"),
    path(
        PROJECT + "templates/<uuid:template_id>/",
        views.ProjectTemplateDetailEndpoint.as_view(),
        name="plus-project-template",
    ),
    path(
        PROJECT + "templates/<uuid:template_id>/use/",
        views.ProjectTemplateUseEndpoint.as_view(),
        name="plus-project-template-use",
    ),
    path(
        PROJECT + "templates/<uuid:template_id>/sub-work-items/",
        views.TemplateSubWorkItemsEndpoint.as_view(),
        name="plus-template-sub-work-items",
    ),
    # Enregistrer comme modèle
    path(
        PROJECT + "work-items/<uuid:issue_id>/save-as-template/",
        views.WorkItemSaveAsTemplateEndpoint.as_view(),
        name="plus-work-item-save-as-template",
    ),
    path(
        PROJECT + "pages/<uuid:page_id>/save-as-template/",
        views.PageSaveAsTemplateEndpoint.as_view(),
        name="plus-page-save-as-template",
    ),
    path(
        PROJECT + "save-as-template/",
        views.ProjectSaveAsTemplateEndpoint.as_view(),
        name="plus-project-save-as-template",
    ),
    # Tâches récurrentes
    path(PROJECT + "recurrences/", views.RecurrencesEndpoint.as_view(), name="plus-recurrences"),
    path(
        PROJECT + "recurrences/<uuid:recurrence_id>/",
        views.RecurrenceDetailEndpoint.as_view(),
        name="plus-recurrence",
    ),
]
