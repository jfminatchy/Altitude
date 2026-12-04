# SPDX-License-Identifier: AGPL-3.0-only
"""Vues du lot 6. Une même vue sert le front (session), l'API et le MCP (clé d'API).

Le rôle dans l'espace est vérifié par allow_permission ; le droit sur la page ou la collection
par plane_plus.wiki.access (dans les services). Un refus de lecture répond toujours 404, pour
ne jamais confirmer qu'une page privée existe.
"""

import json

from django.core.serializers.json import DjangoJSONEncoder
from django.http import StreamingHttpResponse
from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.app.serializers import PageVersionDetailSerializer, PageVersionSerializer
from plane.app.serializers.page import PageBinaryUpdateSerializer
from plane.bgtasks.page_transaction_task import page_transaction
from plane.bgtasks.page_version_task import track_page_version
from plane.db.models import Page, PageVersion, Project, Workspace
from plane.utils.error_codes import ERROR_CODES

from plane_plus.core.api import PlusAPIView

from . import access as acl
from . import services
from .models import PageShare, WikiCollectionMember, WikiPageCollection
from .serializers import (
    branch_payload,
    collection_member_payload,
    page_link_payload,
    page_payload,
    share_payload,
    user_mentions,
)

ALL_ROLES = [ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST]
NOT_FOUND = "Page introuvable."


class WikiView(PlusAPIView):
    """Convertit les refus métier en réponses : 400 {"error": ...}, 404, ou 502 (serveur temps réel)."""

    def handle_exception(self, exc):
        if isinstance(exc, services.LiveUnavailable):
            return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        if isinstance(exc, services.WikiNotFound):
            return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        if isinstance(exc, services.WikiError):
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return super().handle_exception(exc)

    def workspace(self, slug):
        return Workspace.objects.get(slug=slug)


def _readable_page(user, slug, page_id, scope="any", project_id=None):
    """Page lisible par l'utilisateur, ou WikiNotFound.

    scope : "wiki" (pages du wiki seulement), "project" (pages de project_id) ou "any".
    """
    page = Page.objects.filter(pk=page_id, workspace__slug=slug).first()
    if page is None:
        raise services.WikiNotFound(NOT_FOUND)
    if scope == "wiki" and not acl.is_wiki_page(page):
        raise services.WikiNotFound(NOT_FOUND)
    if scope == "project" and project_id not in acl.page_project_ids(page):
        raise services.WikiNotFound(NOT_FOUND)
    level = acl.page_access(user, page)
    if level is None:
        raise services.WikiNotFound(NOT_FOUND)
    return page, level


def _editable_page(user, slug, page_id, scope="any", project_id=None):
    page, level = _readable_page(user, slug, page_id, scope, project_id)
    if not acl.can_edit(level):
        raise services.WikiError("Vous pouvez lire cette page mais pas la modifier.")
    return page, level


# --- Pages : routes compatibles SDK (api/v1/...) et front (api/plus/wiki/...) ------------------


class WorkspacePagesEndpoint(WikiView):
    """GET : pages du wiki (paginées, format du SDK). POST : crée une page du wiki."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug):
        workspace = self.workspace(slug)
        pages = acl.visible_wiki_pages(request.user, workspace.id).order_by("-created_at", "id")
        archived = request.query_params.get("archived")
        if archived in ("true", "false"):
            pages = pages.filter(archived_at__isnull=archived == "false")
        return self.paginate(
            request=request,
            queryset=pages,
            on_results=lambda rows: [page_payload(p, request.user, include_access=False) for p in rows],
            default_per_page=100,
            max_per_page=100,
        )

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def post(self, request, slug):
        page = services.create_page(request.user, self.workspace(slug), request.data)
        return Response(page_payload(page, request.user, detail=True), status=status.HTTP_201_CREATED)


class ProjectPagesEndpoint(WikiView):
    """Pages d'un projet par l'API v1 (le SDK et l'outil MCP « page » avec project_id)."""

    @allow_permission(ALL_ROLES)
    def get(self, request, slug, project_id):
        pages = (
            Page.objects.filter(
                workspace__slug=slug,
                project_pages__project_id=project_id,
                project_pages__deleted_at__isnull=True,
            )
            .distinct()
            .order_by("-created_at", "id")
        )
        visible = [p.id for p in pages if acl.page_access(request.user, p) is not None]
        return self.paginate(
            request=request,
            queryset=Page.objects.filter(pk__in=visible).order_by("-created_at", "id"),
            on_results=lambda rows: [page_payload(p, request.user, include_access=False) for p in rows],
            default_per_page=100,
            max_per_page=100,
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        project = Project.objects.get(pk=project_id, workspace__slug=slug)
        page = services.create_page(request.user, project.workspace, request.data, project=project)
        return Response(page_payload(page, request.user, detail=True), status=status.HTTP_201_CREATED)


class PageDetailEndpoint(WikiView):
    """GET / PATCH / PUT / DELETE d'une page. scope : wiki (api/v1 pages d'espace), project ou any (front)."""

    scope = "any"

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, page_id, project_id=None):
        page, level = _readable_page(request.user, slug, page_id, self.scope, project_id)
        return Response(page_payload(page, request.user, detail=True, level=level))

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def patch(self, request, slug, page_id, project_id=None):
        page, _ = _editable_page(request.user, slug, page_id, self.scope, project_id)
        page = services.update_page(request.user, page, request.data)
        if "parent_id" in request.data or "parent" in request.data:
            parent = request.data.get("parent_id", request.data.get("parent"))
            page = services.move_page(request.user, page, parent)
        return Response(page_payload(page, request.user, detail=True))

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def put(self, request, slug, page_id, project_id=None):
        """Chemin du SDK (update_workspace_page, update_project_page) : même mise à jour partielle que
        PATCH (modèle UpdatePage). Le titre comme le contenu passent par le serveur temps réel."""
        page, _ = _editable_page(request.user, slug, page_id, self.scope, project_id)
        page = services.update_page(request.user, page, request.data, title_through_live=True)
        return Response(page_payload(page, request.user, detail=True))

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def delete(self, request, slug, page_id, project_id=None):
        page, _ = _readable_page(request.user, slug, page_id, self.scope, project_id)
        services.delete_page(request.user, page)
        return Response(status=status.HTTP_204_NO_CONTENT)


class WikiPageDetailEndpoint(PageDetailEndpoint):
    scope = "wiki"


class ProjectPageDetailEndpoint(PageDetailEndpoint):
    scope = "project"


class PageArchiveEndpoint(WikiView):
    """POST : archive la page et ses sous-pages. DELETE : les restaure."""

    scope = "any"

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def post(self, request, slug, page_id, project_id=None):
        page, _ = _readable_page(request.user, slug, page_id, self.scope, project_id)
        archived_at = services.archive_page(request.user, page)
        return Response({"archived_at": archived_at}, status=status.HTTP_200_OK)

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def delete(self, request, slug, page_id, project_id=None):
        page, _ = _readable_page(request.user, slug, page_id, self.scope, project_id)
        services.unarchive_page(request.user, page)
        return Response(status=status.HTTP_204_NO_CONTENT)


class WikiPageArchiveEndpoint(PageArchiveEndpoint):
    scope = "wiki"


class ProjectPageArchiveEndpoint(PageArchiveEndpoint):
    scope = "project"


# --- Pages : routes propres au front et au serveur temps réel (api/plus/wiki/...) -----------


class WikiTreeEndpoint(WikiView):
    """Arborescence du wiki : pages visibles à plat (parent_id, collection_id) et collections."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug):
        workspace = self.workspace(slug)
        archived = request.query_params.get("archived") == "true"
        collections = acl.visible_collections(request.user, workspace.id)
        return Response(
            {
                "pages": services.wiki_tree(request.user, workspace.id, archived=archived),
                "collections": [services.collection_payload(c, request.user) for c in collections],
                "can_create": acl.workspace_role(request.user, workspace.id) in (acl.ROLE_ADMIN, acl.ROLE_MEMBER),
            }
        )


class ProjectPageTreeEndpoint(WikiView):
    """Pages d'un projet, sous-pages comprises, pour l'arborescence de la barre latérale du projet."""

    @allow_permission(ALL_ROLES)
    def get(self, request, slug, project_id):
        rows = services.project_tree(request.user, project_id)
        pages = {p.id: p for p in Page.objects.filter(pk__in=[r["id"] for r in rows])}
        rows = [r for r in rows if acl.page_access(request.user, pages[r["id"]]) is not None]
        return Response(rows)


class SharedWithMeEndpoint(WikiView):
    """Pages (du wiki ou de projets) partagées avec l'utilisateur."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug):
        workspace = self.workspace(slug)
        rows = []
        for share, level in services.shared_with_me(request.user, workspace.id):
            payload = page_payload(share.page, request.user, level=level)
            payload["shared_by"] = share.created_by_id
            payload["shared_access"] = share.access
            rows.append(payload)
        return Response(rows)


class PageBreadcrumbEndpoint(WikiView):
    """Fil d'Ariane : pages parentes visibles, de la racine à la parente directe."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, page_id):
        page, _ = _readable_page(request.user, slug, page_id)
        chain = [
            {"id": p.id, "name": p.name, "logo_props": p.logo_props}
            for p in services.ancestors(page)
            if acl.page_access(request.user, p) is not None
        ]
        return Response(chain)


class PageChildrenEndpoint(WikiView):
    """Sous-pages directes visibles d'une page."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, page_id):
        page, _ = _readable_page(request.user, slug, page_id)
        children = Page.objects.filter(parent=page).order_by("name", "created_at")
        rows = []
        for child in children:
            level = acl.page_access(request.user, child)
            if level is not None:
                rows.append(page_payload(child, request.user, level=level))
        return Response(rows)


class PageMoveEndpoint(WikiView):
    """4.8 : POST {"parent_id": <id ou null>} range la page sous une autre (ou à la racine)."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def post(self, request, slug, page_id):
        page, _ = _editable_page(request.user, slug, page_id)
        page = services.move_page(request.user, page, request.data.get("parent_id"))
        return Response(page_payload(page, request.user))


class PageCollectionEndpoint(WikiView):
    """4.2 : POST {"collection_id": <id ou null>} range une page du wiki dans une collection ou l'en sort."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def post(self, request, slug, page_id):
        page, _ = _editable_page(request.user, slug, page_id)
        collection_id = request.data.get("collection_id")
        collection = services.get_collection(request.user, page.workspace_id, collection_id) if collection_id else None
        services.set_page_collection(request.user, page, collection)
        return Response(page_payload(page, request.user))


class PageDescriptionEndpoint(WikiView):
    """Contenu binaire (Yjs) de la page : lu et écrit par le serveur temps réel et le front.

    Même comportement que PagesDescriptionViewSet de Plane, avec les droits du lot 6.
    """

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, page_id):
        page, _ = _readable_page(request.user, slug, page_id)
        binary = page.description_binary

        def stream():
            yield binary or b""

        response = StreamingHttpResponse(stream(), content_type="application/octet-stream")
        response["Content-Disposition"] = 'attachment; filename="page_description.bin"'
        return response

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def patch(self, request, slug, page_id):
        page, _ = _editable_page(request.user, slug, page_id)
        if page.is_locked:
            return Response(
                {"error_code": ERROR_CODES["PAGE_LOCKED"], "error_message": "PAGE_LOCKED"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if page.archived_at:
            return Response(
                {"error_code": ERROR_CODES["PAGE_ARCHIVED"], "error_message": "PAGE_ARCHIVED"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        old_html = page.description_html
        existing = json.dumps({"description_html": old_html}, cls=DjangoJSONEncoder)
        serializer = PageBinaryUpdateSerializer(page, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        if request.data.get("description_html"):
            page_transaction.delay(
                new_description_html=request.data.get("description_html", "<p></p>"),
                old_description_html=old_html,
                page_id=page.id,
            )
        # Historique des versions de Plane (base du lot 7).
        track_page_version.delay(page_id=page.id, existing_instance=existing, user_id=request.user.id)
        return Response({"message": "Updated successfully"})


class PageMentionsEndpoint(WikiView):
    """Personnes mentionnées dans la page (le serveur temps réel les demande)."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, page_id):
        page, _ = _readable_page(request.user, slug, page_id)
        return Response(user_mentions(page))


class PageLiveAccessEndpoint(WikiView):
    """Le serveur temps réel demande, à chaque connexion, si l'utilisateur peut ouvrir la page.

    Même contrat que /api/workspaces/<slug>/pages/<id>/live-access/ de Plane, pour toute page
    lisible selon le lot 6 (wiki, page partagée) : ?action=view répond {project_id, read_only},
    ?action=edit répond {project_id} seulement si l'utilisateur peut modifier. Refus : 404.
    """

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, page_id):
        action = request.query_params.get("action")
        if action not in ("view", "edit"):
            return Response({"error": "action must be view or edit"}, status=status.HTTP_400_BAD_REQUEST)
        page, level = _readable_page(request.user, slug, page_id)
        project_ids = acl.page_project_ids(page)
        project_id = str(project_ids[0]) if project_ids else None
        if action == "edit":
            if not acl.can_edit(level):
                raise services.WikiNotFound(NOT_FOUND)
            return Response({"project_id": project_id})
        return Response({"project_id": project_id, "read_only": not acl.can_edit(level)})


class PageVersionsEndpoint(WikiView):
    """Versions enregistrées par Plane (PageVersion) : liste, ou détail avec pk."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, page_id, pk=None):
        page, _ = _readable_page(request.user, slug, page_id)
        versions = PageVersion.objects.filter(page=page)
        if pk:
            version = versions.filter(pk=pk).first()
            if version is None:
                raise services.WikiNotFound("Version introuvable.")
            return Response(PageVersionDetailSerializer(version).data)
        return Response(PageVersionSerializer(versions, many=True).data)


# --- Partages (4.9) ----------------------------------------------------------------------


class PageSharesEndpoint(WikiView):
    """GET : personnes avec qui la page est partagée. POST {"member", "access"} : partage (ou change le niveau)."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, page_id):
        page, _ = _readable_page(request.user, slug, page_id)
        shares = PageShare.objects.filter(page=page).select_related("member")
        return Response([share_payload(s) for s in shares])

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def post(self, request, slug, page_id):
        page, _ = _readable_page(request.user, slug, page_id)
        share = services.share_page(request.user, page, request.data.get("member"), request.data.get("access", 0))
        return Response(share_payload(share), status=status.HTTP_201_CREATED)


class PageShareDetailEndpoint(WikiView):
    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def patch(self, request, slug, page_id, share_id):
        page, _ = _readable_page(request.user, slug, page_id)
        share = PageShare.objects.filter(page=page, pk=share_id).first()
        if share is None:
            raise services.WikiNotFound("Partage introuvable.")
        share = services.share_page(request.user, page, share.member_id, request.data.get("access"))
        return Response(share_payload(share))

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def delete(self, request, slug, page_id, share_id):
        page = Page.objects.filter(pk=page_id, workspace__slug=slug).first()
        share = PageShare.objects.filter(page=page, pk=share_id).first() if page else None
        if share is None:
            raise services.WikiNotFound("Partage introuvable.")
        services.unshare_page(request.user, page, share)
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- Collections (4.2), chemins et formats du SDK ----------------------------------------------


class CollectionsEndpoint(WikiView):
    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug):
        workspace = self.workspace(slug)
        collections = acl.visible_collections(request.user, workspace.id)
        return Response([services.collection_payload(c, request.user) for c in collections])

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def post(self, request, slug):
        collection = services.create_collection(request.user, self.workspace(slug), request.data)
        return Response(services.collection_payload(collection, request.user), status=status.HTTP_201_CREATED)


class CollectionDetailEndpoint(WikiView):
    def _get(self, request, slug, collection_id):
        return services.get_collection(request.user, self.workspace(slug).id, collection_id)

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, collection_id):
        collection = self._get(request, slug, collection_id)
        return Response(services.collection_payload(collection, request.user))

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def patch(self, request, slug, collection_id):
        collection = services.update_collection(request.user, self._get(request, slug, collection_id), request.data)
        return Response(services.collection_payload(collection, request.user))

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def delete(self, request, slug, collection_id):
        archive_pages = request.query_params.get("archive_pages", "true").lower() != "false"
        services.delete_collection(request.user, self._get(request, slug, collection_id), archive_pages)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CollectionPagesEndpoint(WikiView):
    """GET : pages rangées (paginées ; ?parent_id= pour un niveau, racine par défaut ; ?search=).
    POST {"page_ids": [...]} : range des pages existantes ; renvoie les rangements créés."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, collection_id):
        collection = services.get_collection(request.user, self.workspace(slug).id, collection_id)
        visible = acl.visible_wiki_pages(request.user, collection.workspace_id).values("id")
        links = WikiPageCollection.objects.filter(collection=collection, page_id__in=visible).select_related("page")
        parent_id = request.query_params.get("parent_id")
        if parent_id:
            links = links.filter(page__parent_id=parent_id)
        else:
            # Racine de la collection : pages sans parente, ou dont la parente est rangée ailleurs.
            links = links.exclude(page__parent__plus_collection_link__collection=collection)
        search = request.query_params.get("search")
        if search:
            links = links.filter(page__name__icontains=search)
        return self.paginate(
            request=request,
            queryset=links.order_by("sort_order", "created_at"),
            on_results=lambda rows: [branch_payload(link, request.user) for link in rows],
            default_per_page=100,
            max_per_page=100,
        )

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def post(self, request, slug, collection_id):
        collection = services.get_collection(request.user, self.workspace(slug).id, collection_id)
        page_ids = request.data.get("page_ids") or []
        if not isinstance(page_ids, list):
            raise services.WikiError("page_ids doit être une liste d'identifiants de pages.")
        links = services.add_pages_to_collection(request.user, collection, page_ids)
        return Response([page_link_payload(link) for link in links], status=status.HTTP_201_CREATED)


class CollectionPagesSearchEndpoint(WikiView):
    """Pages du wiki modifiables par l'utilisateur et pas encore dans cette collection."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, collection_id):
        collection = services.get_collection(request.user, self.workspace(slug).id, collection_id)
        pages = acl.visible_wiki_pages(request.user, collection.workspace_id).filter(archived_at__isnull=True)
        pages = pages.exclude(plus_collection_link__collection=collection)
        search = request.query_params.get("search")
        if search:
            pages = pages.filter(name__icontains=search)
        rows = [
            {"id": p.id, "name": p.name, "logo_props": p.logo_props}
            for p in pages.order_by("name")[:50]
            if acl.can_edit(acl.page_access(request.user, p))
        ]
        return Response(rows)


class CollectionPageDetailEndpoint(WikiView):
    """PATCH {"collection"?, "sort_order"?} : déplace ou réordonne. DELETE : sort la page de la collection."""

    def _link(self, request, slug, collection_id, page_collection_id):
        collection = services.get_collection(request.user, self.workspace(slug).id, collection_id)
        link = WikiPageCollection.objects.filter(collection=collection, pk=page_collection_id).first()
        if link is None or acl.page_access(request.user, link.page) is None:
            raise services.WikiNotFound("Page introuvable dans cette collection.")
        return collection, link

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def patch(self, request, slug, collection_id, page_collection_id):
        collection, link = self._link(request, slug, collection_id, page_collection_id)
        link = services.update_page_link(request.user, collection, link, request.data)
        return Response(page_link_payload(link))

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def delete(self, request, slug, collection_id, page_collection_id):
        collection, link = self._link(request, slug, collection_id, page_collection_id)
        services.remove_page_from_collection(request.user, collection, link)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CollectionMembersEndpoint(WikiView):
    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, collection_id):
        collection = services.get_collection(request.user, self.workspace(slug).id, collection_id)
        return Response([collection_member_payload(m) for m in collection.members.all()])

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def post(self, request, slug, collection_id):
        collection = services.get_collection(request.user, self.workspace(slug).id, collection_id)
        member = services.add_collection_member(
            request.user, collection, request.data.get("member"), request.data.get("access", 0)
        )
        return Response(collection_member_payload(member), status=status.HTTP_201_CREATED)


class CollectionMemberDetailEndpoint(WikiView):
    def _member(self, request, slug, collection_id, member_id):
        collection = services.get_collection(request.user, self.workspace(slug).id, collection_id)
        member = WikiCollectionMember.objects.filter(collection=collection, pk=member_id).first()
        if member is None:
            raise services.WikiNotFound("Membre introuvable dans cette collection.")
        return collection, member

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def patch(self, request, slug, collection_id, member_id):
        collection, member = self._member(request, slug, collection_id, member_id)
        member = services.update_collection_member(request.user, collection, member, request.data.get("access"))
        return Response(collection_member_payload(member))

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def delete(self, request, slug, collection_id, member_id):
        collection, member = self._member(request, slug, collection_id, member_id)
        services.remove_collection_member(request.user, collection, member)
        return Response(status=status.HTTP_204_NO_CONTENT)
