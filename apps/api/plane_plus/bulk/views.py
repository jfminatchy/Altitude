# SPDX-License-Identifier: AGPL-3.0-only
"""Routes api/plus/bulk/ (front de plane-plus, API, outil MCP plus_work) et route du front de Plane.

Plane appelle déjà api/workspaces/<slug>/projects/<id>/bulk-operation-issues/ pour sa modification
en masse (réservée à sa version payante, que Plane open source ne sert pas) : on la sert ici, avec le
même format, pour que son magasin de tâches (bulkUpdateProperties) fonctionne tel quel.
"""

from dataclasses import asdict

from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Project
from plane.utils.host import base_host

from plane_plus.core.api import PlusAPIView

from . import services


def _error(message, code=status.HTTP_400_BAD_REQUEST, **extra):
    return Response({"error": message, **extra}, status=code)


def _refusal(exc):
    if isinstance(exc, services.AllOrNoneFailed):
        return _error(str(exc), **_rows_payload(exc.rows))
    if isinstance(exc, services.BulkForbidden):
        return _error(str(exc), status.HTTP_403_FORBIDDEN)
    if isinstance(exc, services.BulkNotFound):
        return _error(str(exc), status.HTTP_404_NOT_FOUND)
    return _error(str(exc))


def origin(request):
    return base_host(request=request, is_app=True)


def flag(value) -> bool:
    return value in (True, 1, "1", "true", "True", "oui")


def find_project(slug, project_id):
    return Project.objects.filter(workspace__slug=slug, pk=project_id, archived_at__isnull=True).first()


def _rows_payload(rows):
    results = []
    for row in rows:
        data = {key: value for key, value in asdict(row).items() if value not in ("", None)}
        results.append(data)
    failed = sum(1 for row in rows if row.result == "failed")
    return {"results": results, "succeeded": len(rows) - failed, "failed": failed}


class _ProjectEndpoint(PlusAPIView):
    def project_or_404(self, slug, project_id):
        project = find_project(slug, project_id)
        if project is None:
            raise services.BulkNotFound("Projet introuvable.")
        return project


class BulkUpdateEndpoint(_ProjectEndpoint):
    """1.8 : POST {"issue_ids": [...], "set": {...}, "add": {...}, "remove": {...}, "all_or_none": false}"""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        try:
            project = self.project_or_404(slug, project_id)
            changes = services.parse_changes(
                request.data.get("set"), request.data.get("add"), request.data.get("remove")
            )
            rows = services.bulk_update(
                request.user,
                project,
                request.data.get("issue_ids"),
                changes,
                all_or_none=flag(request.data.get("all_or_none")),
                origin=origin(request),
            )
        except services.BulkError as exc:
            return _refusal(exc)
        return Response(_rows_payload(rows))


class BulkArchiveEndpoint(_ProjectEndpoint):
    """1.8 : POST {"issue_ids": [...], "all_or_none": false} — tâches terminées ou annulées seulement."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        try:
            project = self.project_or_404(slug, project_id)
            rows = services.bulk_archive(
                request.user,
                project,
                request.data.get("issue_ids"),
                all_or_none=flag(request.data.get("all_or_none")),
                origin=origin(request),
            )
        except services.BulkError as exc:
            return _refusal(exc)
        return Response(_rows_payload(rows))


class BulkDeleteEndpoint(_ProjectEndpoint):
    """1.8 : POST {"issue_ids": [...], "all_or_none": false} — un membre ne supprime que ses tâches."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        try:
            project = self.project_or_404(slug, project_id)
            rows = services.bulk_delete(
                request.user,
                project,
                request.data.get("issue_ids"),
                all_or_none=flag(request.data.get("all_or_none")),
                origin=origin(request),
            )
        except services.BulkError as exc:
            return _refusal(exc)
        return Response(_rows_payload(rows))


class DependencyGraphEndpoint(_ProjectEndpoint):
    """1.11 : dépendances du projet pour le Gantt, avec les contraintes de dates non respectées.

    GET ?conflicts_only=true pour ne garder que les dépendances non respectées.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        try:
            project = self.project_or_404(slug, project_id)
        except services.BulkError as exc:
            return _refusal(exc)
        return Response(
            services.dependency_graph(project, conflicts_only=flag(request.query_params.get("conflicts_only")))
        )


class IssueDependenciesEndpoint(_ProjectEndpoint):
    """1.11 : POST {"relation_type": "blocking", "work_item_ids": [...]} — dépendances créées depuis le Gantt.

    Mêmes contrôles que les routes du SDK : pas de boucle « bloque / bloqué par », pas de lien en double.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, issue_id):
        try:
            issue = services.find_issue(self.project_or_404(slug, project_id), issue_id)
            services.create_dependencies(
                request.user,
                issue,
                request.data.get("relation_type"),
                request.data.get("work_item_ids"),
                origin=origin(request),
            )
        except services.BulkError as exc:
            return _refusal(exc)
        return Response(services.dependency_graph(issue.project), status=status.HTTP_201_CREATED)


class IssueDependencyDetailEndpoint(_ProjectEndpoint):
    """1.11 : DELETE …/issues/<id>/dependencies/<id de l'autre tâche>/"""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, issue_id, related_id):
        try:
            issue = services.find_issue(self.project_or_404(slug, project_id), issue_id)
            services.remove_relation(request.user, issue, related_id, origin=origin(request))
        except services.BulkError as exc:
            return _refusal(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PlaneBulkOperationEndpoint(_ProjectEndpoint):
    """Route du front de Plane : POST {"issue_ids": [...], "properties": {...}}.

    Comme le magasin de Plane l'attend : les listes (responsables, libellés, modules) s'ajoutent aux
    valeurs existantes, et tout est appliqué ou rien (il met à jour toutes les tâches après succès).
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        try:
            project = self.project_or_404(slug, project_id)
            changes = services.from_plane_properties(request.data.get("properties"))
            rows = services.bulk_update(
                request.user,
                project,
                request.data.get("issue_ids"),
                changes,
                all_or_none=True,
                origin=origin(request),
            )
        except services.BulkError as exc:
            return _refusal(exc)
        return Response({"message": f"{len(rows)} tâche(s) modifiée(s).", **_rows_payload(rows)})
