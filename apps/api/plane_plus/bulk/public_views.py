# SPDX-License-Identifier: AGPL-3.0-only
"""Routes compatibles avec le SDK plane-sdk (chemins et formats de la version payante de Plane).

v1 : client.work_items.dependencies (list, create, remove) et client.work_items.custom_relations
     (list, remove), qu'utilise l'outil MCP officiel `workitem_relation` ; plus
     client.work_item_relation_definitions.list (action list_definitions de l'outil).
v2 : client.v2.workspaces.projects.work_items.dependencies (list, create, delete),
     work_items.bulk_update et work_items.bulk_delete.

Plane open source ne sert aucun de ces chemins (il n'a que work-items/<id>/relations/ en v1).
"""

from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Issue

from plane_plus.core.api import PlusAPIView

from . import services
from .views import find_project, flag, origin

V2_MAX_ITEMS = 50  # BULK_MAX_ITEMS du SDK
# Champs acceptés par ligne en v2 (UpdateWorkItem du SDK) -> nos noms
V2_FIELDS = {
    "name": "name",
    "state_id": "state_id",
    "priority": "priority",
    "assignee_ids": "assignee_ids",
    "label_ids": "label_ids",
    "module_ids": "module_ids",
    "cycle_id": "cycle_id",
    "parent_id": "parent_id",
    "start_date": "start_date",
    "target_date": "target_date",
    "estimate_point_id": "estimate_point",
}


def _error(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({"error": message}, status=code)


def _refusal_v1(exc):
    code = {
        services.BulkForbidden: status.HTTP_403_FORBIDDEN,
        services.BulkNotFound: status.HTTP_404_NOT_FOUND,
    }.get(type(exc), status.HTTP_400_BAD_REQUEST)
    return _error(str(exc), code)


def _problem(code_http, code, detail, **extra):
    """Erreur au format RFC 9457 (application/problem+json), comme l'API v2 que le SDK attend."""
    body = {"type": f"https://plane-plus.local/problems/{code}", "title": detail, "status": code_http}
    body.update({"code": code, "detail": detail, **extra})
    return Response(body, status=code_http, content_type="application/problem+json")


def _refusal_v2(exc):
    code = services.error_code(exc)
    http = {"not_found": 404, "permission_denied": 403}.get(code, 400)
    return _problem(http, code, str(exc))


def _work_item(slug, project_id, issue_id):
    if services.as_uuid(issue_id) is None:
        return None
    return (
        Issue.issue_objects.filter(workspace__slug=slug, project_id=project_id, pk=issue_id)
        .select_related("project", "workspace")
        .first()
    )


def _with_relation_type(issue, relation_type):
    """WorkItemWithRelationType du SDK (plane/models/work_items.py)."""
    return {
        "id": str(issue.id),
        "name": issue.name,
        "sequence_id": issue.sequence_id,
        "project_id": str(issue.project_id),
        "state_id": str(issue.state_id) if issue.state_id else None,
        "priority": issue.priority,
        "type_id": None,
        "is_epic": False,
        "label_ids": [str(i) for i in issue.label_ids],
        "assignee_ids": [str(i) for i in issue.assignee_ids],
        "sort_order": issue.sort_order,
        "created_at": issue.created_at.isoformat() if issue.created_at else None,
        "updated_at": issue.updated_at.isoformat() if issue.updated_at else None,
        "created_by": str(issue.created_by_id) if issue.created_by_id else None,
        "updated_by": str(issue.updated_by_id) if issue.updated_by_id else None,
        "relation_type": relation_type,
    }


def _grouped(issue, types, *, detailed):
    grouped = services.issue_relations(issue, types)
    if not detailed:
        return {key: [str(other.id) for other, _ in items] for key, items in grouped.items()}
    others = services.related_issues_annotated([other.id for items in grouped.values() for other, _ in items])
    return {
        key: [_with_relation_type(others[str(other.id)], key) for other, _ in items if str(other.id) in others]
        for key, items in grouped.items()
    }


class _WorkItemEndpoint(PlusAPIView):
    def work_item(self, slug, project_id, issue_id):
        issue = _work_item(slug, project_id, issue_id)
        if issue is None:
            raise services.BulkNotFound("Tâche introuvable.")
        return issue


# --- v1 ----------------------------------------------------------------------------------


class V1DependenciesEndpoint(_WorkItemEndpoint):
    """GET / POST api/v1/workspaces/<slug>/projects/<id>/work-items/<id>/dependencies/"""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, issue_id):
        try:
            issue = self.work_item(slug, project_id, issue_id)
        except services.BulkError as exc:
            return _refusal_v1(exc)
        return Response(_grouped(issue, services.STORED_DEPENDENCIES, detailed=True))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, issue_id):
        relation_type = request.data.get("relation_type")
        try:
            issue = self.work_item(slug, project_id, issue_id)
            targets = services.create_dependencies(
                request.user, issue, relation_type, request.data.get("work_item_ids"), origin=origin(request)
            )
        except services.BulkError as exc:
            return _refusal_v1(exc)
        annotated = services.related_issues_annotated([t.id for t in targets])
        return Response(
            [_with_relation_type(annotated[str(t.id)], relation_type) for t in targets], status=status.HTTP_201_CREATED
        )


class V1DependencyDetailEndpoint(_WorkItemEndpoint):
    """DELETE api/v1/…/work-items/<id>/dependencies/<id de l'autre tâche>/"""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, issue_id, related_id):
        try:
            issue = self.work_item(slug, project_id, issue_id)
            services.remove_relation(request.user, issue, related_id, origin=origin(request))
        except services.BulkError as exc:
            return _refusal_v1(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class V1CustomRelationsEndpoint(_WorkItemEndpoint):
    """GET / POST api/v1/…/work-items/<id>/work-item-relations/

    Plane open source n'a pas de relations personnalisées : la lecture renvoie ses deux relations hors
    dépendances (« relates_to », « duplicate ») sous leur nom ; la création est refusée avec une
    explication (les dépendances passent par dependencies/, les autres relations par Plane).
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, issue_id):
        try:
            issue = self.work_item(slug, project_id, issue_id)
        except services.BulkError as exc:
            return _refusal_v1(exc)
        return Response(_grouped(issue, services.OTHER_RELATIONS, detailed=True))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, issue_id):
        return _error(
            "plane-plus n'a pas de relations personnalisées : utilisez relation_type (blocking, blocked_by, "
            "start_before, start_after, finish_before, finish_after) pour une dépendance."
        )


class V1CustomRelationDetailEndpoint(_WorkItemEndpoint):
    """DELETE api/v1/…/work-items/<id>/work-item-relations/<id de l'autre tâche>/ (relates_to, duplicate)"""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, issue_id, related_id):
        try:
            issue = self.work_item(slug, project_id, issue_id)
            services.remove_relation(request.user, issue, related_id, services.OTHER_RELATIONS, origin=origin(request))
        except services.BulkError as exc:
            return _refusal_v1(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class V1RelationDefinitionsEndpoint(PlusAPIView):
    """GET api/v1/workspaces/<slug>/work-item-relation-definitions/ : aucune définition personnalisée."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def get(self, request, slug):
        return Response(
            {
                "grouped_by": None,
                "sub_grouped_by": None,
                "total_count": 0,
                "next_cursor": "",
                "prev_cursor": "",
                "next_page_results": False,
                "prev_page_results": False,
                "count": 0,
                "total_pages": 0,
                "total_results": 0,
                "extra_stats": None,
                "results": [],
            }
        )


# --- v2 ----------------------------------------------------------------------------------


class V2DependenciesEndpoint(_WorkItemEndpoint):
    """GET / POST api/v2/workspaces/<slug>/projects/<id>/work-items/<id>/dependencies/ (identifiants)"""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, work_item_id):
        try:
            issue = self.work_item(slug, project_id, work_item_id)
        except services.BulkError as exc:
            return _refusal_v2(exc)
        return Response(_grouped(issue, services.STORED_DEPENDENCIES, detailed=False))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, work_item_id):
        try:
            issue = self.work_item(slug, project_id, work_item_id)
            services.create_dependencies(
                request.user,
                issue,
                request.data.get("relation_type"),
                request.data.get("work_item_ids"),
                origin=origin(request),
            )
        except services.BulkError as exc:
            return _refusal_v2(exc)
        return Response(_grouped(issue, services.STORED_DEPENDENCIES, detailed=False), status=status.HTTP_201_CREATED)


class V2DependencyDetailEndpoint(_WorkItemEndpoint):
    """DELETE api/v2/…/work-items/<id>/dependencies/<id de l'autre tâche>/"""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, work_item_id, related_id):
        try:
            issue = self.work_item(slug, project_id, work_item_id)
            services.remove_relation(request.user, issue, related_id, origin=origin(request))
        except services.BulkError as exc:
            return _refusal_v2(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


def _bulk_response(rows, *, success):
    """BulkWriteResponse du SDK : toujours 200, une ligne par élément."""
    results = []
    for row in rows:
        if row.result == "failed":
            results.append(
                {
                    "index": row.index,
                    "result": "failed",
                    "type": row.code,
                    "code": row.code,
                    "detail": row.detail,
                    "id": row.id,
                }
            )
        else:
            results.append({"index": row.index, "result": success, "id": row.id})
    failed = sum(1 for row in rows if row.result == "failed")
    return {"results": results, "succeeded": len(rows) - failed, "failed": failed}


def _bulk_body(request, key):
    items = request.data.get(key) if isinstance(request.data, dict) else None
    if not isinstance(items, list) or not items:
        raise services.BulkError(f"Fournir une liste « {key} » non vide.")
    if len(items) > V2_MAX_ITEMS:
        raise services.BulkError(f"Au plus {V2_MAX_ITEMS} éléments par appel ({len(items)} reçus).")
    return items


def _v2_changes(item):
    if not isinstance(item, dict) or not item.get("id"):
        return "", services.BulkError("Chaque élément doit être un objet avec son « id ».")
    unknown = [key for key in item if key != "id" and key not in V2_FIELDS]
    if unknown:
        return str(item["id"]), services.BulkError(
            f"Champ non pris en charge en modification en masse : {', '.join(sorted(unknown))}."
        )
    values = {V2_FIELDS[key]: value for key, value in item.items() if key != "id"}
    try:
        return str(item["id"]), services.parse_changes(values)
    except services.BulkError as exc:
        return str(item["id"]), exc


class _V2BulkEndpoint(PlusAPIView):
    def run(self, request, slug, project_id, operation, success):
        project = find_project(slug, project_id)
        if project is None:
            return _problem(404, "not_found", "Projet introuvable.")
        try:
            rows = operation(project)
        except services.AllOrNoneFailed as exc:
            return _problem(409, "conflict", str(exc), **_bulk_response(exc.rows, success=success))
        except services.BulkError as exc:
            return _refusal_v2(exc)
        return Response(_bulk_response(rows, success=success))


class V2BulkUpdateEndpoint(_V2BulkEndpoint):
    """POST api/v2/…/projects/<id>/work-items/bulk-update/ {"items": [{"id": …, …}], "all_or_none": false}

    Comme une modification (PATCH) de l'API v2 : les listes données remplacent les valeurs existantes.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        def operation(project):
            items = [_v2_changes(item) for item in _bulk_body(request, "items")]
            return services.bulk_update_rows(
                request.user,
                project,
                items,
                all_or_none=flag(request.data.get("all_or_none")),
                origin=origin(request),
                maximum=V2_MAX_ITEMS,
            )

        return self.run(request, slug, project_id, operation, "updated")


class V2BulkDeleteEndpoint(_V2BulkEndpoint):
    """POST api/v2/…/projects/<id>/work-items/bulk-delete/ {"ids": [...], "all_or_none": false}"""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        def operation(project):
            return services.bulk_delete(
                request.user,
                project,
                [str(i) for i in _bulk_body(request, "ids")],
                all_or_none=flag(request.data.get("all_or_none")),
                origin=origin(request),
                maximum=V2_MAX_ITEMS,
            )

        return self.run(request, slug, project_id, operation, "deleted")
