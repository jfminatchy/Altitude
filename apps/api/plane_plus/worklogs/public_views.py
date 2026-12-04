# SPDX-License-Identifier: AGPL-3.0-only
"""Routes compatibles avec le SDK plane-sdk (chemins et formats de la version payante de Plane).

v1 : client.work_items.work_logs (outil MCP officiel `work_log`) et client.projects.get_worklog_summary
     (outil `project`, action worklog_summary).
v2 : client.work_items.worklogs et client.projects.worklogs.summary.
Durées en minutes, comme l'indique l'outil MCP officiel.
"""

from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission

from plane_plus.core.api import PlusAPIView

from . import services
from .models import WorkLog
from .serializers import V2_FIELDS, v1_worklog, v2_worklog

V2_ORDER_BY = {"created_at", "-created_at", "id", "-id"}
V2_DEFAULT_PER_PAGE = 20
V2_MAX_PER_PAGE = 100


def _error(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({"error": message}, status=code)


def _refusal_v1(exc):
    code = status.HTTP_403_FORBIDDEN if isinstance(exc, services.WorklogForbidden) else status.HTTP_400_BAD_REQUEST
    return _error(str(exc), code)


def _problem(code_http, code, detail, errors=None):
    """Erreur au format RFC 9457 (application/problem+json), comme l'API v2 que le SDK attend."""
    body = {"type": f"https://plane-plus.local/problems/{code}", "title": detail, "status": code_http}
    body.update({"code": code, "detail": detail})
    if errors:
        body["errors"] = errors
    return Response(body, status=code_http, content_type="application/problem+json")


def _refusal_v2(exc):
    if isinstance(exc, services.WorklogForbidden):
        return _problem(403, "permission_denied", str(exc))
    return _problem(400, "invalid", str(exc))


def _log(slug, project_id, issue_id, worklog_id):
    return WorkLog.objects.filter(
        workspace__slug=slug, project_id=project_id, issue_id=issue_id, id=worklog_id, issue__deleted_at__isnull=True
    ).first()


def _create(request, slug, project_id, issue_id):
    issue = services.find_issue(slug, project_id, issue_id)
    if issue is None:
        return None, None
    log = services.create_worklog(
        issue,
        request.user,
        request.data.get("duration"),
        request.data.get("description") or "",
        day=request.data.get("date"),
        logged_by_id=request.data.get("logged_by") or request.data.get("logged_by_id") or None,
    )
    return issue, log


# --- v1 ----------------------------------------------------------------------------------


class V1WorklogsEndpoint(PlusAPIView):
    """GET / POST api/v1/workspaces/<slug>/projects/<id>/work-items/<id>/worklogs/"""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, issue_id):
        issue = services.find_issue(slug, project_id, issue_id)
        if issue is None:
            return _error("Tâche introuvable.", status.HTTP_404_NOT_FOUND)
        return Response([v1_worklog(log) for log in services.issue_worklogs(issue)])

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, issue_id):
        try:
            issue, log = _create(request, slug, project_id, issue_id)
        except services.WorklogError as exc:
            return _refusal_v1(exc)
        if issue is None:
            return _error("Tâche introuvable.", status.HTTP_404_NOT_FOUND)
        return Response(v1_worklog(log), status=status.HTTP_201_CREATED)


class V1WorklogDetailEndpoint(PlusAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, issue_id, worklog_id):
        log = _log(slug, project_id, issue_id, worklog_id)
        if log is None:
            return _error("Saisie introuvable.", status.HTTP_404_NOT_FOUND)
        return Response(v1_worklog(log))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, issue_id, worklog_id):
        log = _log(slug, project_id, issue_id, worklog_id)
        if log is None:
            return _error("Saisie introuvable.", status.HTTP_404_NOT_FOUND)
        try:
            log = services.update_worklog(log, request.user, request.data)
        except services.WorklogError as exc:
            return _refusal_v1(exc)
        return Response(v1_worklog(log))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, issue_id, worklog_id):
        log = _log(slug, project_id, issue_id, worklog_id)
        if log is None:
            return _error("Saisie introuvable.", status.HTTP_404_NOT_FOUND)
        try:
            services.delete_worklog(log, request.user)
        except services.WorklogError as exc:
            return _refusal_v1(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class V1ProjectTotalWorklogsEndpoint(PlusAPIView):
    """GET api/v1/workspaces/<slug>/projects/<id>/total-worklogs/ : [{issue_id, duration}]."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        return Response(services.project_issue_totals(project_id))


# --- v2 ----------------------------------------------------------------------------------


def _fields(request):
    raw = request.query_params.getlist("fields") or []
    fields = {f.strip() for value in raw for f in value.split(",") if f.strip()}
    unknown = fields - set(V2_FIELDS) - {"all"}
    return fields, unknown


def _int_param(request, name, default, minimum, maximum):
    value = request.query_params.get(name)
    if value in (None, ""):
        return default
    try:
        number = int(value)
    except ValueError:
        raise services.WorklogError(f"« {name} » doit être un nombre entier.") from None
    return max(minimum, min(maximum, number))


class V2WorklogsEndpoint(PlusAPIView):
    """GET / POST api/v2/workspaces/<slug>/projects/<id>/work-items/<id>/worklogs/"""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, work_item_id):
        issue = services.find_issue(slug, project_id, work_item_id)
        if issue is None:
            return _problem(404, "not_found", "Tâche introuvable.")
        fields, unknown = _fields(request)
        if unknown:
            return _problem(400, "invalid_fields", f"Champs inconnus : {', '.join(sorted(unknown))}.")
        order_by = request.query_params.get("order_by") or "-created_at"
        if order_by not in V2_ORDER_BY:
            return _problem(400, "invalid_order_by", f"Tri non pris en charge : « {order_by} ».")
        qs = WorkLog.objects.filter(issue=issue)
        params = request.query_params
        try:
            if params.get("duration__gte"):
                qs = qs.filter(duration__gte=int(params["duration__gte"]))
            if params.get("duration__lte"):
                qs = qs.filter(duration__lte=int(params["duration__lte"]))
            per_page = _int_param(request, "per_page", V2_DEFAULT_PER_PAGE, 1, V2_MAX_PER_PAGE)
            cursor_mode = params.get("paginate") == "cursor"
            offset = _int_param(request, "cursor" if cursor_mode else "offset", 0, 0, 10**9)
        except (ValueError, services.WorklogError) as exc:
            return _problem(400, "invalid", str(exc) or "Paramètre invalide.")
        if params.get("logged_by_id"):
            qs = qs.filter(logged_by_id=params["logged_by_id"])
        if params.get("search"):
            qs = qs.filter(description__icontains=params["search"])
        qs = qs.order_by(order_by)
        rows = list(qs[offset : offset + per_page + 1])
        has_more = len(rows) > per_page
        data = [v2_worklog(log, fields) for log in rows[:per_page]]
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

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, work_item_id):
        if request.data.get("duration") in (None, ""):
            return _problem(
                422,
                "validation_error",
                "Champs invalides.",
                errors=[{"field": "duration", "message": "La durée (en minutes) est obligatoire."}],
            )
        try:
            issue, log = _create(request, slug, project_id, work_item_id)
        except services.WorklogError as exc:
            return _refusal_v2(exc)
        if issue is None:
            return _problem(404, "not_found", "Tâche introuvable.")
        fields, _ = _fields(request)
        return Response(v2_worklog(log, fields), status=status.HTTP_201_CREATED)


class V2WorklogDetailEndpoint(PlusAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, work_item_id, worklog_id):
        log = _log(slug, project_id, work_item_id, worklog_id)
        if log is None:
            return _problem(404, "not_found", "Saisie introuvable.")
        fields, _ = _fields(request)
        return Response(v2_worklog(log, fields))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, work_item_id, worklog_id):
        log = _log(slug, project_id, work_item_id, worklog_id)
        if log is None:
            return _problem(404, "not_found", "Saisie introuvable.")
        try:
            log = services.update_worklog(log, request.user, request.data)
        except services.WorklogError as exc:
            return _refusal_v2(exc)
        fields, _ = _fields(request)
        return Response(v2_worklog(log, fields))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, work_item_id, worklog_id):
        log = _log(slug, project_id, work_item_id, worklog_id)
        if log is None:
            return _problem(404, "not_found", "Saisie introuvable.")
        try:
            services.delete_worklog(log, request.user)
        except services.WorklogError as exc:
            return _refusal_v2(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class V2ProjectWorklogSummaryEndpoint(PlusAPIView):
    """GET api/v2/workspaces/<slug>/projects/<id>/worklogs/summary/ : [{work_item_id, duration}]."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        return Response(
            [
                {"work_item_id": r["issue_id"], "duration": r["duration"]}
                for r in services.project_issue_totals(project_id)
            ]
        )
