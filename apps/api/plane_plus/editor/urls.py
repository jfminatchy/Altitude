# SPDX-License-Identifier: AGPL-3.0-only
"""Routes api/plus/editor/ : front de plane-plus, outil MCP plus_wiki et serveur temps réel."""

from django.urls import path

from . import views

W = "workspaces/<str:slug>/"
PAGE = W + "pages/<uuid:page_id>/"
VERSION = PAGE + "versions/<uuid:version_id>/"
ISSUE = W + "work-items/<uuid:issue_id>/"
DIAGRAM = W + "diagrams/<uuid:diagram_id>/"
LIVE = "live/pages/<uuid:page_id>/"

urlpatterns = [
    path(W + "config/", views.EditorConfigEndpoint.as_view(), name="plus-editor-config"),
    # 4.4 Versions
    path(PAGE + "versions/", views.PageVersionsEndpoint.as_view(), name="plus-editor-versions"),
    path(VERSION, views.PageVersionDetailEndpoint.as_view(), name="plus-editor-version"),
    path(VERSION + "compare/", views.PageVersionCompareEndpoint.as_view(), name="plus-editor-version-compare"),
    path(VERSION + "restore/", views.PageVersionRestoreEndpoint.as_view(), name="plus-editor-version-restore"),
    # 4.5 Tâches dans les pages
    path(W + "work-items/search/", views.WorkItemSearchEndpoint.as_view(), name="plus-editor-work-item-search"),
    path(ISSUE + "summary/", views.WorkItemSummaryEndpoint.as_view(), name="plus-editor-work-item-summary"),
    path(ISSUE + "pages/", views.WorkItemLinkedPagesEndpoint.as_view(), name="plus-editor-work-item-pages"),
    # 7.8 Diagrammes
    path(PAGE + "diagrams/", views.PageDiagramsEndpoint.as_view(), name="plus-editor-diagrams"),
    path(DIAGRAM, views.DiagramDetailEndpoint.as_view(), name="plus-editor-diagram"),
    path(DIAGRAM + "image/", views.DiagramImageEndpoint.as_view(), name="plus-editor-diagram-image"),
    # Serveur temps réel, pendant une restauration (secret partagé + ticket)
    path(LIVE, views.LiveTicketPageEndpoint.as_view(), name="plus-editor-live-page"),
    path(LIVE + "description/", views.LiveTicketDescriptionEndpoint.as_view(), name="plus-editor-live-description"),
]
