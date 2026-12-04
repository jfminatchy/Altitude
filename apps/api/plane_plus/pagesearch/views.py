# SPDX-License-Identifier: AGPL-3.0-only
"""Vues du lot 8. Une même vue sert le front (session), l'API et le MCP (clé d'API).

Le rôle dans l'espace est vérifié par allow_permission ; le droit de lire une page par
plane_plus.wiki.access. Une page illisible répond 404, comme au lot 6.
"""

from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Workspace

from plane_plus.core.api import PlusAPIView

from . import services

ALL_ROLES = [ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST]


class PageSearchView(PlusAPIView):
    """Convertit les refus métier en réponses : 400 {"error": ...} ou 404."""

    def handle_exception(self, exc):
        if isinstance(exc, services.PageNotFound):
            return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        if isinstance(exc, services.PageSearchError):
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return super().handle_exception(exc)

    def workspace(self, slug):
        return Workspace.objects.get(slug=slug)


class PageSearchEndpoint(PageSearchView):
    """4.7 : GET ?q=…&scope=all|wiki|projects&project_id=&include_archived=&limit=&offset="""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug):
        return Response(services.search_pages(request.user, self.workspace(slug), request.query_params))


class PageViewEndpoint(PageSearchView):
    """4.12 : POST enregistre la consultation du jour (appelé par le front à l'ouverture d'une page)."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def post(self, request, slug, page_id):
        workspace = self.workspace(slug)
        page = services.readable_page(request.user, workspace, page_id)
        return Response(services.record_view(request.user, page))


class PageStatsEndpoint(PageSearchView):
    """4.12 : GET ?days=30 — vues, lecteurs, dernières consultations, contributeurs d'une page."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, page_id):
        workspace = self.workspace(slug)
        page = services.readable_page(request.user, workspace, page_id)
        return Response(services.page_stats(request.user, workspace, page, request.query_params))


class WorkspacePageStatsEndpoint(PageSearchView):
    """4.12 : GET ?days=30&orphan_days=90&limit=10&scope=&project_id= — pages les plus lues, orphelines."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug):
        return Response(services.workspace_stats(request.user, self.workspace(slug), request.query_params))
