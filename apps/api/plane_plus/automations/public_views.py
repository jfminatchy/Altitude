# SPDX-License-Identifier: AGPL-3.0-only
"""3.5 : automatisations aux chemins et formats du SDK plane-sdk (api/v2/automations, nodes, edges, activities).

Projet : api/v2/workspaces/<slug>/projects/<project_id>/automations/…  (lecture : admin et membre ; écriture : admin)
Espace : api/v2/workspaces/<slug>/automations/…                       (administrateurs de l'espace)
Pagination « offset » (par défaut) ou « cursor » (?paginate=cursor), erreurs RFC 9457 comme l'API v2.
"""

from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Project, Workspace

from plane_plus.core.api import PlusAPIView
from plane_plus.events.public_views import problem

from . import services
from .models import Automation

DEFAULT_PER_PAGE = 20
MAX_PER_PAGE = 100
ORDERS = {"created_at", "-created_at", "id", "-id", "name", "-name", "updated_at", "-updated_at"}


def _bool(value):
    return str(value).lower() in ("1", "true", "yes", "oui")


def paginate(request, qs, serialize, orders=ORDERS, default="created_at"):
    params = request.query_params
    order_by = params.get("order_by") or default
    if order_by not in orders:
        return problem(400, "invalid_order_by", f"Tri non pris en charge : « {order_by} ».")
    try:
        per_page = max(1, min(MAX_PER_PAGE, int(params.get("per_page") or DEFAULT_PER_PAGE)))
        cursor_mode = params.get("paginate") == "cursor"
        offset = max(0, int((params.get("cursor") if cursor_mode else params.get("offset")) or 0))
    except ValueError:
        return problem(400, "invalid", "« per_page », « offset » et « cursor » doivent être des nombres entiers.")
    qs = qs.order_by(order_by, "id")
    rows = list(qs[offset : offset + per_page + 1])
    has_more = len(rows) > per_page
    data = [serialize(row) for row in rows[:per_page]]
    if cursor_mode:
        return Response(
            {
                "data": data,
                "pagination": {"style": "cursor"},
                "has_more": has_more,
                "next_cursor": str(offset + per_page) if has_more else None,
            }
        )
    body = {
        "data": data,
        "pagination": {"style": "offset"},
        "next": offset + per_page if has_more else None,
        "previous": max(offset - per_page, 0) if offset else None,
    }
    if params.get("count") != "false":
        body["total_count"] = qs.count()
    return Response(body)


def _refusal(exc):
    return problem(400, "invalid", str(exc))


class _Base(PlusAPIView):
    """Résout l'espace, le projet (ou aucun) et l'automatisation demandée."""

    def scope(self, slug, project_id=None):
        workspace = Workspace.objects.get(slug=slug)
        project = Project.objects.filter(workspace=workspace, id=project_id).first() if project_id else None
        qs = Automation.objects.filter(workspace=workspace)
        qs = qs.filter(project=project) if project_id else qs.filter(project__isnull=True)
        return workspace, project, qs

    def automation(self, slug, project_id, automation_id):
        _ws, _project, qs = self.scope(slug, project_id)
        return qs.filter(id=automation_id).select_related("project", "workspace").first()

    def _list(self, request, slug, project_id=None):
        _ws, _project, qs = self.scope(slug, project_id)
        params = request.query_params
        if params.get("name"):
            qs = qs.filter(name=params["name"])
        if params.get("search"):
            qs = qs.filter(name__icontains=params["search"])
        if params.get("status"):
            qs = qs.filter(status=params["status"])
        if params.get("is_enabled") not in (None, ""):
            qs = qs.filter(is_enabled=_bool(params["is_enabled"]))
        if params.get("scope"):
            qs = qs.filter(scope=params["scope"])
        if params.get("is_global") not in (None, "") and _bool(params["is_global"]) != (project_id is None):
            qs = qs.none()
        return paginate(request, qs, services.automation_data)

    def _create(self, request, slug, project_id=None):
        workspace, project, _qs = self.scope(slug, project_id)
        if project_id and project is None:
            return problem(404, "not_found", "Projet introuvable.")
        try:
            automation = services.create_automation(workspace, project, request.user, request.data)
        except services.AutomationError as exc:
            return _refusal(exc)
        return Response(services.automation_data(automation), status=status.HTTP_201_CREATED)

    def _detail(self, request, slug, project_id, automation_id, method):
        automation = self.automation(slug, project_id, automation_id)
        if automation is None:
            return problem(404, "not_found", "Automatisation introuvable.")
        try:
            if method == "get":
                return Response(services.automation_data(automation))
            if method == "patch":
                return Response(
                    services.automation_data(services.update_automation(automation, request.user, request.data))
                )
            if method == "status":
                services.set_status(automation, request.user, request.data.get("is_enabled"))
                return Response(status=status.HTTP_204_NO_CONTENT)
            services.delete_automation(automation, request.user)
            return Response(status=status.HTTP_204_NO_CONTENT)
        except services.AutomationError as exc:
            return _refusal(exc)

    # --- nœuds, liens, activités ---

    def _children(self, request, slug, project_id, automation_id, kind, method):
        automation = self.automation(slug, project_id, automation_id)
        if automation is None:
            return problem(404, "not_found", "Automatisation introuvable.")
        params = request.query_params
        if kind == "nodes":
            if method == "post":
                try:
                    node = services.create_node(automation, request.user, request.data)
                except services.AutomationError as exc:
                    return _refusal(exc)
                return Response(services.node_data(node), status=status.HTTP_201_CREATED)
            qs = automation.nodes.all()
            for key in ("handler_name", "node_type", "name"):
                if params.get(key):
                    qs = qs.filter(**{key: params[key]})
            if params.get("is_enabled") not in (None, ""):
                qs = qs.filter(is_enabled=_bool(params["is_enabled"]))
            if params.get("search"):
                qs = qs.filter(name__icontains=params["search"])
            return paginate(request, qs, services.node_data)
        if kind == "edges":
            if method == "post":
                try:
                    edge = services.create_edge(automation, request.user, request.data)
                except services.AutomationError as exc:
                    return _refusal(exc)
                return Response(services.edge_data(edge), status=status.HTTP_201_CREATED)
            qs = automation.edges.all()
            for key in ("source_node_id", "target_node_id"):
                if params.get(key):
                    qs = qs.filter(**{key: params[key]})
            orders = {"created_at", "-created_at", "id", "-id", "execution_order", "-execution_order"}
            return paginate(request, qs, services.edge_data, orders=orders, default="execution_order")
        qs = automation.activities.all()
        for key in ("field", "verb"):
            if params.get(key):
                qs = qs.filter(**{key: params[key]})
        if params.get("created_at__gt"):
            qs = qs.filter(created_at__gt=params["created_at__gt"])
        orders = {"created_at", "-created_at", "id", "-id"}
        return paginate(request, qs, services.activity_data, orders=orders, default="-created_at")

    def _child(self, request, slug, project_id, automation_id, kind, child_id, method):
        automation = self.automation(slug, project_id, automation_id)
        if automation is None:
            return problem(404, "not_found", "Automatisation introuvable.")
        manager = {"nodes": automation.nodes, "edges": automation.edges, "activities": automation.activities}[kind]
        obj = manager.filter(id=child_id).first()
        if obj is None:
            return problem(404, "not_found", "Élément introuvable dans cette automatisation.")
        serialize = {"nodes": services.node_data, "edges": services.edge_data, "activities": services.activity_data}[
            kind
        ]
        try:
            if method == "get":
                return Response(serialize(obj))
            if method == "secret":
                return Response({"secret": services.regenerate_secret(obj, request.user)})
            if method == "patch":
                update = services.update_node if kind == "nodes" else services.update_edge
                return Response(serialize(update(obj, request.user, request.data)))
            (services.delete_node if kind == "nodes" else services.delete_edge)(obj, request.user)
            return Response(status=status.HTTP_204_NO_CONTENT)
        except services.AutomationError as exc:
            return _refusal(exc)


READ_P = [ROLE.ADMIN, ROLE.MEMBER]
WRITE_P = [ROLE.ADMIN]


# --- Projet ------------------------------------------------------------------------------


class ProjectAutomationsEndpoint(_Base):
    @allow_permission(READ_P)
    def get(self, request, slug, project_id):
        return self._list(request, slug, project_id)

    @allow_permission(WRITE_P)
    def post(self, request, slug, project_id):
        return self._create(request, slug, project_id)


class ProjectAutomationDetailEndpoint(_Base):
    @allow_permission(READ_P)
    def get(self, request, slug, project_id, automation_id):
        return self._detail(request, slug, project_id, automation_id, "get")

    @allow_permission(WRITE_P)
    def patch(self, request, slug, project_id, automation_id):
        return self._detail(request, slug, project_id, automation_id, "patch")

    @allow_permission(WRITE_P)
    def delete(self, request, slug, project_id, automation_id):
        return self._detail(request, slug, project_id, automation_id, "delete")


class ProjectAutomationStatusEndpoint(_Base):
    @allow_permission(WRITE_P)
    def post(self, request, slug, project_id, automation_id):
        return self._detail(request, slug, project_id, automation_id, "status")


def _project_children(kind, writable=True):
    class Endpoint(_Base):
        @allow_permission(READ_P)
        def get(self, request, slug, project_id, automation_id):
            return self._children(request, slug, project_id, automation_id, kind, "get")

        if writable:

            @allow_permission(WRITE_P)
            def post(self, request, slug, project_id, automation_id):
                return self._children(request, slug, project_id, automation_id, kind, "post")

    Endpoint.__name__ = f"Project{kind.title()}Endpoint"
    return Endpoint


def _project_child(kind, writable=True):
    class Endpoint(_Base):
        @allow_permission(READ_P)
        def get(self, request, slug, project_id, automation_id, child_id):
            return self._child(request, slug, project_id, automation_id, kind, child_id, "get")

        if writable:

            @allow_permission(WRITE_P)
            def patch(self, request, slug, project_id, automation_id, child_id):
                return self._child(request, slug, project_id, automation_id, kind, child_id, "patch")

            @allow_permission(WRITE_P)
            def delete(self, request, slug, project_id, automation_id, child_id):
                return self._child(request, slug, project_id, automation_id, kind, child_id, "delete")

    Endpoint.__name__ = f"Project{kind.title()}DetailEndpoint"
    return Endpoint


class ProjectNodeSecretEndpoint(_Base):
    @allow_permission(WRITE_P)
    def post(self, request, slug, project_id, automation_id, child_id):
        return self._child(request, slug, project_id, automation_id, "nodes", child_id, "secret")


# --- Espace ------------------------------------------------------------------------------


class WorkspaceAutomationsEndpoint(_Base):
    @allow_permission(WRITE_P, level="WORKSPACE")
    def get(self, request, slug):
        return self._list(request, slug)

    @allow_permission(WRITE_P, level="WORKSPACE")
    def post(self, request, slug):
        return self._create(request, slug)


class WorkspaceAutomationDetailEndpoint(_Base):
    @allow_permission(WRITE_P, level="WORKSPACE")
    def get(self, request, slug, automation_id):
        return self._detail(request, slug, None, automation_id, "get")

    @allow_permission(WRITE_P, level="WORKSPACE")
    def patch(self, request, slug, automation_id):
        return self._detail(request, slug, None, automation_id, "patch")

    @allow_permission(WRITE_P, level="WORKSPACE")
    def delete(self, request, slug, automation_id):
        return self._detail(request, slug, None, automation_id, "delete")


class WorkspaceAutomationStatusEndpoint(_Base):
    @allow_permission(WRITE_P, level="WORKSPACE")
    def post(self, request, slug, automation_id):
        return self._detail(request, slug, None, automation_id, "status")


def _workspace_children(kind, writable=True):
    class Endpoint(_Base):
        @allow_permission(WRITE_P, level="WORKSPACE")
        def get(self, request, slug, automation_id):
            return self._children(request, slug, None, automation_id, kind, "get")

        if writable:

            @allow_permission(WRITE_P, level="WORKSPACE")
            def post(self, request, slug, automation_id):
                return self._children(request, slug, None, automation_id, kind, "post")

    Endpoint.__name__ = f"Workspace{kind.title()}Endpoint"
    return Endpoint


def _workspace_child(kind, writable=True):
    class Endpoint(_Base):
        @allow_permission(WRITE_P, level="WORKSPACE")
        def get(self, request, slug, automation_id, child_id):
            return self._child(request, slug, None, automation_id, kind, child_id, "get")

        if writable:

            @allow_permission(WRITE_P, level="WORKSPACE")
            def patch(self, request, slug, automation_id, child_id):
                return self._child(request, slug, None, automation_id, kind, child_id, "patch")

            @allow_permission(WRITE_P, level="WORKSPACE")
            def delete(self, request, slug, automation_id, child_id):
                return self._child(request, slug, None, automation_id, kind, child_id, "delete")

    Endpoint.__name__ = f"Workspace{kind.title()}DetailEndpoint"
    return Endpoint


class WorkspaceNodeSecretEndpoint(_Base):
    @allow_permission(WRITE_P, level="WORKSPACE")
    def post(self, request, slug, automation_id, child_id):
        return self._child(request, slug, None, automation_id, "nodes", child_id, "secret")


ProjectNodesEndpoint = _project_children("nodes")
ProjectEdgesEndpoint = _project_children("edges")
ProjectActivitiesEndpoint = _project_children("activities", writable=False)
ProjectNodeDetailEndpoint = _project_child("nodes")
ProjectEdgeDetailEndpoint = _project_child("edges")
ProjectActivityDetailEndpoint = _project_child("activities", writable=False)
WorkspaceNodesEndpoint = _workspace_children("nodes")
WorkspaceEdgesEndpoint = _workspace_children("edges")
WorkspaceActivitiesEndpoint = _workspace_children("activities", writable=False)
WorkspaceNodeDetailEndpoint = _workspace_child("nodes")
WorkspaceEdgeDetailEndpoint = _workspace_child("edges")
WorkspaceActivityDetailEndpoint = _workspace_child("activities", writable=False)
