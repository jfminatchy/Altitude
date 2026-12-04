# SPDX-License-Identifier: AGPL-3.0-only
"""6.10 : journal d'audit au chemin et au format du SDK plane-sdk (client.workspaces.audit_logs).

GET api/v2/workspaces/<slug>/audit-logs/          (pagination par curseur seulement, comme Plane :
                                                   `?paginate=cursor` obligatoire, sinon 400 count_pagination_disabled)
GET api/v2/workspaces/<slug>/audit-logs/<id>/
Filtres du SDK : actor_id, category, created_after, created_before, event_name, ip_address, outcome,
project_id, search, target_id, target_type ; en plus : source, actor_type, event_name « préfixe* ».
Réservé aux administrateurs de l'espace.
"""

from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Workspace

from plane_plus.core.api import PlusAPIView

from . import services
from .models import Event

ORDER_BY = {
    "-created_at": "-sequence_number",
    "-id": "-sequence_number",
    "created_at": "sequence_number",
    "id": "sequence_number",
}
DEFAULT_PER_PAGE = 50
MAX_PER_PAGE = 200


def problem(code_http, code, detail):
    """Erreur au format RFC 9457 (application/problem+json), comme l'API v2 que le SDK attend."""
    body = {
        "type": f"https://plane-plus.local/problems/{code}",
        "title": detail,
        "status": code_http,
        "code": code,
        "detail": detail,
    }
    return Response(body, status=code_http, content_type="application/problem+json")


def _fields(request):
    raw = request.query_params.getlist("fields") or []
    fields = {f.strip() for value in raw for f in value.split(",") if f.strip()}
    unknown = fields - set(services.SDK_FIELDS) - set(services.EXTRA_FIELDS) - {"all"}
    return fields, unknown


class V2AuditLogsEndpoint(PlusAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def get(self, request, slug):
        params = request.query_params
        if params.get("paginate") != "cursor":
            return problem(
                400,
                "count_pagination_disabled",
                "Le journal d'audit se parcourt par curseur : ajoutez ?paginate=cursor.",
            )
        fields, unknown = _fields(request)
        if unknown:
            return problem(400, "invalid_fields", f"Champs inconnus : {', '.join(sorted(unknown))}.")
        order_by = params.get("order_by") or "-created_at"
        if order_by not in ORDER_BY:
            return problem(400, "invalid_order_by", f"Tri non pris en charge : « {order_by} ».")
        try:
            per_page = max(1, min(MAX_PER_PAGE, int(params.get("per_page") or DEFAULT_PER_PAGE)))
            cursor = int(params["cursor"]) if params.get("cursor") else None
        except ValueError:
            return problem(400, "invalid", "« per_page » et « cursor » doivent être des nombres entiers.")
        workspace = Workspace.objects.get(slug=slug)
        try:
            qs = services.filtered(workspace, params)
        except services.AuditError as exc:
            return problem(400, "invalid_filter", str(exc))
        descending = ORDER_BY[order_by].startswith("-")
        if cursor is not None:
            qs = qs.filter(sequence_number__lt=cursor) if descending else qs.filter(sequence_number__gt=cursor)
        rows = list(qs.select_related("project").order_by(ORDER_BY[order_by])[: per_page + 1])
        has_more = len(rows) > per_page
        rows = rows[:per_page]
        return Response(
            {
                "data": [services.audit_log(event, fields) for event in rows],
                "pagination": {"style": "cursor"},
                "has_more": has_more,
                "next_cursor": str(rows[-1].sequence_number) if has_more and rows else None,
            }
        )


class V2AuditLogDetailEndpoint(PlusAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def get(self, request, slug, log_id):
        event = Event.objects.filter(workspace__slug=slug, id=log_id).select_related("project").first()
        if event is None:
            return problem(404, "not_found", "Entrée du journal introuvable.")
        fields, _ = _fields(request)
        return Response(services.audit_log(event, fields))
