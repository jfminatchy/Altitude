# SPDX-License-Identifier: AGPL-3.0-only
"""Chemins du SDK plane-sdk 0.3.3, montés à la racine avant ceux de Plane (qui ne les sert pas).

- v1 (api/project_templates, api/workspace_templates) : outil MCP officiel `template` ;
- v2 (api/v2/work_item_templates) : client v2 du SDK, avec l'action `use`.

Le SDK v1 appelle la modification d'un modèle de tâche de projet sans « / » final : les
deux formes sont servies.
"""

from django.urls import path, re_path

from . import views
from .models import Template

V1_WS = "api/v1/workspaces/<str:slug>/"
V1_PROJECT = V1_WS + "projects/<uuid:project_id>/"
V2_WS = "api/v2/workspaces/<str:slug>/"
V2_PROJECT = V2_WS + "projects/<uuid:project_id>/"

V1_KINDS = (
    ("workitems", Template.WORK_ITEM),
    ("pages", Template.PAGE),
)


def _ws(kind):
    """Vues de l'espace pour un type : la liste v1 est « la vue large » (modèles des projets compris)."""
    return (
        views.WorkspaceTemplatesEndpoint.as_view(template_type=kind, include_projects=kind != Template.PROJECT),
        views.WorkspaceTemplateDetailEndpoint.as_view(template_type=kind),
    )


urlpatterns = []

for segment, kind in V1_KINDS + (("projects", Template.PROJECT),):
    collection, detail = _ws(kind)
    urlpatterns += [
        path(f"{V1_WS}{segment}/templates/", collection, name=f"plus-sdk-v1-ws-{segment}-templates"),
        path(f"{V1_WS}{segment}/templates/<uuid:template_id>/", detail, name=f"plus-sdk-v1-ws-{segment}-template"),
    ]

for segment, kind in V1_KINDS:
    detail = views.ProjectTemplateDetailEndpoint.as_view(template_type=kind)
    urlpatterns += [
        path(
            f"{V1_PROJECT}{segment}/templates/",
            views.ProjectTemplatesEndpoint.as_view(template_type=kind),
            name=f"plus-sdk-v1-project-{segment}-templates",
        ),
        re_path(
            r"^api/v1/workspaces/(?P<slug>[^/]+)/projects/(?P<project_id>[0-9a-f-]{36})/"
            + segment
            + r"/templates/(?P<template_id>[0-9a-f-]{36})/?$",
            detail,
            name=f"plus-sdk-v1-project-{segment}-template",
        ),
    ]

urlpatterns += [
    path(
        V2_WS + "work-item-templates/",
        views.WorkspaceTemplatesEndpoint.as_view(template_type=Template.WORK_ITEM, envelope="v2"),
        name="plus-sdk-v2-ws-templates",
    ),
    path(
        V2_WS + "work-item-templates/<uuid:template_id>/",
        views.WorkspaceTemplateDetailEndpoint.as_view(template_type=Template.WORK_ITEM),
        name="plus-sdk-v2-ws-template",
    ),
    path(
        V2_PROJECT + "work-item-templates/",
        views.ProjectTemplatesEndpoint.as_view(template_type=Template.WORK_ITEM, envelope="v2"),
        name="plus-sdk-v2-project-templates",
    ),
    path(
        V2_PROJECT + "work-item-templates/<uuid:template_id>/",
        views.ProjectTemplateDetailEndpoint.as_view(template_type=Template.WORK_ITEM),
        name="plus-sdk-v2-project-template",
    ),
    path(
        V2_PROJECT + "work-item-templates/<uuid:template_id>/use/",
        views.ProjectTemplateUseEndpoint.as_view(template_type=Template.WORK_ITEM),
        name="plus-sdk-v2-project-template-use",
    ),
]
