# SPDX-License-Identifier: AGPL-3.0-only
"""Vues du lot 7. Une même vue sert le front (session), l'API et le MCP (clé d'API).

Le rôle dans l'espace (ou le projet) est vérifié par allow_permission ; le droit sur la page par
plane_plus.wiki.access, sur la tâche par l'appartenance au projet. Un refus de lecture répond 404.

Les vues « ticket » (LiveTicket*) ne servent que le serveur temps réel pendant une restauration ou
une écriture du contenu par l'API : elles demandent le secret partagé LIVE_SERVER_SECRET_KEY ET le
ticket (restauration ou écriture).
"""

import json

from crum import impersonate
from django.core.serializers.json import DjangoJSONEncoder
from django.http import HttpResponse, StreamingHttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from plane.app.permissions import ROLE, allow_permission
from plane.app.serializers.page import PageBinaryUpdateSerializer
from plane.bgtasks.page_transaction_task import page_transaction
from plane.bgtasks.page_version_task import track_page_version
from plane.db.models import Workspace

from plane_plus.core.api import PlusAPIView

from . import services
from .models import PageWorkItemLink

ALL_ROLES = [ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST]
EDITORS = [ROLE.ADMIN, ROLE.MEMBER]
# L'image d'un diagramme est servie depuis le domaine de l'application : rien ne doit s'y exécuter.
SVG_POLICY = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:; sandbox"


class EditorView(PlusAPIView):
    """Convertit les refus métier en réponses : 400 {"error": ...} ou 404."""

    def handle_exception(self, exc):
        if isinstance(exc, services.EditorNotFound):
            return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        if isinstance(exc, services.EditorError):
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return super().handle_exception(exc)


class EditorConfigEndpoint(EditorView):
    """Réglages de l'éditeur pour le front : URL de diagrams.net."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug):
        return Response({"drawio_url": services.drawio_url()})


# --- 4.4 Versions ---------------------------------------------------------------------------


class PageVersionsEndpoint(EditorView):
    """Versions d'une page (projet, wiki, page partagée) : auteur, date, restauration d'origine."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, page_id):
        page, _ = services.readable_page(request.user, slug, page_id)
        restores = services.restores_by_after_version(page)
        return Response([services.version_payload(v, restore=restores.get(v.id)) for v in services.versions_of(page)])


class PageVersionDetailEndpoint(EditorView):
    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, page_id, version_id):
        page, _ = services.readable_page(request.user, slug, page_id)
        version = services.get_version(page, version_id)
        restore = services.restores_by_after_version(page).get(version.id)
        return Response(services.version_payload(version, detail=True, restore=restore))


class PageVersionCompareEndpoint(EditorView):
    """Différences entre une version et le contenu actuel (ou ?against=<autre version>)."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, page_id, version_id):
        page, _ = services.readable_page(request.user, slug, page_id)
        version = services.get_version(page, version_id)
        against_id = request.query_params.get("against")
        against = services.get_version(page, against_id) if against_id else None
        return Response(services.compare(page, version, against))


class PageVersionRestoreEndpoint(EditorView):
    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def post(self, request, slug, page_id, version_id):
        page, _ = services.editable_page(request.user, slug, page_id)
        version = services.get_version(page, version_id)
        restore = services.restore_version(request.user, page, version)
        return Response(services.restore_payload(restore), status=status.HTTP_201_CREATED)


# --- Routes « ticket » du serveur temps réel ------------------------------------------------


class LiveTicketView(APIView):
    """Le serveur temps réel lit et enregistre la page pendant une restauration ou une écriture par l'API.

    Pas de session ni de clé d'API : en-têtes `live-server-secret-key` (secret partagé) et
    `x-plus-restore-token` (ticket de la restauration ou de l'écriture, valable quelques minutes,
    pour cette page).
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []

    def ticket(self, request, page_id):
        restore = services.restore_for_ticket(
            page_id, request.headers.get("x-plus-restore-token"), request.headers.get("live-server-secret-key")
        )
        return restore


class LiveTicketPageEndpoint(LiveTicketView):
    def get(self, request, page_id):
        restore = self.ticket(request, page_id)
        if restore is None:
            return Response({"error": "Ticket invalide."}, status=status.HTTP_403_FORBIDDEN)
        page = restore.page
        return Response(
            {"id": page.id, "name": page.name, "description_html": page.description_html, "parent_id": page.parent_id}
        )


class LiveTicketDescriptionEndpoint(LiveTicketView):
    def get(self, request, page_id):
        restore = self.ticket(request, page_id)
        if restore is None:
            return Response({"error": "Ticket invalide."}, status=status.HTTP_403_FORBIDDEN)
        binary = restore.page.description_binary

        def stream():
            yield bytes(binary) if binary else b""

        response = StreamingHttpResponse(stream(), content_type="application/octet-stream")
        response["Content-Disposition"] = 'attachment; filename="page_description.bin"'
        return response

    def patch(self, request, page_id):
        restore = self.ticket(request, page_id)
        if restore is None:
            return Response({"error": "Ticket invalide."}, status=status.HTTP_403_FORBIDDEN)
        page = restore.page
        user = restore.created_by
        old_html = page.description_html
        existing = json.dumps({"description_html": old_html}, cls=DjangoJSONEncoder)
        serializer = PageBinaryUpdateSerializer(page, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        with impersonate(user):
            serializer.save()
        if request.data.get("description_html"):
            page_transaction.delay(
                new_description_html=request.data.get("description_html", "<p></p>"),
                old_description_html=old_html,
                page_id=page.id,
            )
        track_page_version.delay(page_id=page.id, existing_instance=existing, user_id=user.id if user else None)
        if restore.applied_at is None:
            restore.applied_at = timezone.now()
            restore.save(update_fields=["applied_at", "updated_at"])
        return Response({"message": "Updated successfully"})


# --- 4.5 Tâches dans les pages -------------------------------------------------------------


class WorkItemSearchEndpoint(EditorView):
    """Recherche d'une tâche à intégrer : ?search=PRJ-12 ou un mot du titre."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        return Response(services.search_work_items(request.user, workspace, request.query_params.get("search", "")))


class WorkItemSummaryEndpoint(EditorView):
    """État, priorité et responsables d'une tâche, pour son bloc dans une page."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, issue_id):
        return Response(services.work_item_summary(services.readable_issue(request.user, slug, issue_id)))


class WorkItemLinkedPagesEndpoint(EditorView):
    """Pages qui citent la tâche, pour le détail de la tâche."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, issue_id):
        issue = services.readable_issue(request.user, slug, issue_id)
        return Response(services.pages_of_issue(request.user, issue))


class WorkItemPagesEndpoint(EditorView):
    """Chemin du SDK plane-sdk (work_items.pages) : liens page ↔ tâche, paginés."""

    def issue(self, request, slug, project_id, work_item_id):
        issue = services.readable_issue(request.user, slug, work_item_id)
        if issue.project_id != project_id:
            raise services.EditorNotFound("Tâche introuvable.")
        return issue

    @allow_permission(ALL_ROLES)
    def get(self, request, slug, project_id, work_item_id):
        issue = self.issue(request, slug, project_id, work_item_id)
        readable = {p["id"] for p in services.pages_of_issue(request.user, issue)}
        links = PageWorkItemLink.objects.filter(issue=issue, page_id__in=readable).select_related("page")
        return self.paginate(
            request=request,
            queryset=links.order_by("created_at", "id"),
            on_results=lambda rows: [services.work_item_page_payload(link) for link in rows],
            default_per_page=100,
            max_per_page=100,
        )

    @allow_permission(EDITORS)
    def post(self, request, slug, project_id, work_item_id):
        issue = self.issue(request, slug, project_id, work_item_id)
        if not request.data.get("page_id"):
            raise services.EditorError("Indiquez la page à lier (page_id).")
        link = services.link_page(request.user, issue, request.data["page_id"])
        return Response(services.work_item_page_payload(link), status=status.HTTP_201_CREATED)


class WorkItemPageDetailEndpoint(WorkItemPagesEndpoint):
    def link(self, request, slug, project_id, work_item_id, link_id):
        issue = self.issue(request, slug, project_id, work_item_id)
        link = PageWorkItemLink.objects.filter(pk=link_id, issue=issue).select_related("page").first()
        if link is None or services.acl.page_access(request.user, link.page) is None:
            raise services.EditorNotFound("Lien introuvable.")
        return link

    @allow_permission(ALL_ROLES)
    def get(self, request, slug, project_id, work_item_id, link_id):
        return Response(services.work_item_page_payload(self.link(request, slug, project_id, work_item_id, link_id)))

    @allow_permission(EDITORS)
    def delete(self, request, slug, project_id, work_item_id, link_id):
        services.unlink_page(self.link(request, slug, project_id, work_item_id, link_id))
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- 7.8 Diagrammes ------------------------------------------------------------------------


class PageDiagramsEndpoint(EditorView):
    """GET : révisions des diagrammes de la page. POST : enregistre une révision {xml, svg, title?, previous_id?}."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, page_id):
        page, _ = services.readable_page(request.user, slug, page_id)
        in_page = set(services.diagram_ids_in(page.description_html))
        diagrams = page.plus_diagrams.all()
        return Response([services.diagram_payload(d, slug, in_page=str(d.id) in in_page) for d in diagrams])

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def post(self, request, slug, page_id):
        page, _ = services.editable_page(request.user, slug, page_id)
        diagram = services.create_diagram(request.user, page, request.data)
        return Response(services.diagram_payload(diagram, slug, detail=True), status=status.HTTP_201_CREATED)


class DiagramDetailEndpoint(EditorView):
    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, diagram_id):
        diagram = services.readable_diagram(request.user, slug, diagram_id)
        return Response(services.diagram_payload(diagram, slug, detail=True))


class DiagramImageEndpoint(EditorView):
    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, diagram_id):
        diagram = services.readable_diagram(request.user, slug, diagram_id)
        response = HttpResponse(services.diagram_image(diagram), content_type="image/svg+xml")
        response["Content-Security-Policy"] = SVG_POLICY
        response["X-Content-Type-Options"] = "nosniff"
        # Une révision ne change jamais : le navigateur peut la garder.
        response["Cache-Control"] = "private, max-age=604800, immutable"
        return response
