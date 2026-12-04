# SPDX-License-Identifier: AGPL-3.0-only
"""Routes api/plus/worklogs/ : front de plane-plus et outil MCP plus_timesheet."""

from django.db.models import Sum
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Project, User, Workspace

from plane_plus.core.api import PlusAPIView

from . import services
from .models import TimesheetDecision, TimesheetSubmission, WorkLog
from .serializers import plus_worklog


def _error(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({"error": message}, status=code)


def _refusal(exc: services.WorklogError):
    code = status.HTTP_403_FORBIDDEN if isinstance(exc, services.WorklogForbidden) else status.HTTP_400_BAD_REQUEST
    return _error(str(exc), code)


def _week(request):
    """Paramètre ?week=AAAA-MM-JJ (n'importe quel jour de la semaine) ; par défaut la semaine en cours."""
    return services.parse_date(request.query_params.get("week") or request.data.get("week"), "week") or (
        timezone.now().date()
    )


def _issue_payload(issue, request):
    logs = list(services.issue_worklogs(issue))
    is_admin = services.is_project_admin(request.user.id, issue.project)
    locked = services.locked_weeks(issue.project_id)
    return {
        "issue_id": str(issue.id),
        "total": sum(log.duration for log in logs),
        "can_log": issue.project_id in services.member_project_ids(request.user.id, issue.workspace_id),
        "is_admin": is_admin,
        "today": services.project_today(issue.project).isoformat(),
        "logs": [plus_worklog(log, request.user.id, is_admin, locked) for log in logs],
    }


class IssueWorklogsEndpoint(PlusAPIView):
    """3.1 : temps passé sur une tâche (liste, total, saisie)."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, issue_id):
        issue = services.find_issue(slug, project_id, issue_id)
        if issue is None:
            return _error("Tâche introuvable.", status.HTTP_404_NOT_FOUND)
        return Response(_issue_payload(issue, request))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, issue_id):
        issue = services.find_issue(slug, project_id, issue_id)
        if issue is None:
            return _error("Tâche introuvable.", status.HTTP_404_NOT_FOUND)
        try:
            log = services.create_worklog(
                issue,
                request.user,
                request.data.get("duration"),
                request.data.get("description", ""),
                day=request.data.get("date"),
                logged_by_id=request.data.get("logged_by") or None,
            )
        except services.WorklogError as exc:
            return _refusal(exc)
        is_admin = services.is_project_admin(request.user.id, issue.project)
        return Response(plus_worklog(log, request.user.id, is_admin, set()), status=status.HTTP_201_CREATED)


class IssueWorklogDetailEndpoint(PlusAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, issue_id, worklog_id):
        log = WorkLog.objects.filter(
            workspace__slug=slug, project_id=project_id, issue_id=issue_id, id=worklog_id
        ).first()
        if log is None:
            return _error("Saisie introuvable.", status.HTTP_404_NOT_FOUND)
        try:
            log = services.update_worklog(log, request.user, request.data)
        except services.WorklogError as exc:
            return _refusal(exc)
        is_admin = services.is_project_admin(request.user.id, log.project)
        return Response(plus_worklog(log, request.user.id, is_admin, set()))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, issue_id, worklog_id):
        log = WorkLog.objects.filter(
            workspace__slug=slug, project_id=project_id, issue_id=issue_id, id=worklog_id
        ).first()
        if log is None:
            return _error("Saisie introuvable.", status.HTTP_404_NOT_FOUND)
        try:
            services.delete_worklog(log, request.user)
        except services.WorklogError as exc:
            return _refusal(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AccessEndpoint(PlusAPIView):
    """Projets où l'utilisateur saisit du temps et projets qu'il administre (pour le front)."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        admin_ids = services.admin_project_ids(request.user.id, workspace.id)
        member_ids = services.member_project_ids(request.user.id, workspace.id)
        projects = Project.objects.filter(id__in=member_ids, archived_at__isnull=True).order_by("name")
        return Response(
            {
                "projects": [
                    {"id": str(p.id), "name": p.name, "identifier": p.identifier, "is_admin": p.id in admin_ids}
                    for p in projects
                ],
                "pending_approvals": services.approvals(workspace, request.user).count(),
            }
        )


class TimesheetEndpoint(PlusAPIView):
    """3.1 : feuille de temps hebdomadaire d'une personne (?user=, par défaut soi-même)."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        user = request.user
        try:
            user_id = services.parse_uuid(request.query_params.get("user"), "user")
            if user_id and user_id != request.user.id:
                user = User.objects.filter(id=user_id).first()
                if user is None:
                    return _error("Personne introuvable.", status.HTTP_404_NOT_FOUND)
            return Response(services.user_timesheet(workspace, request.user, user, _week(request)))
        except services.WorklogError as exc:
            return _refusal(exc)


class TimesheetSubmitEndpoint(PlusAPIView):
    """3.2 : soumettre sa semaine (tous ses projets, ou project_id)."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        try:
            subs = services.submit_week(workspace, request.user, _week(request), request.data.get("project_id"))
        except services.WorklogError as exc:
            return _refusal(exc)
        return Response([services.submission_data(s) for s in subs])


class TimesheetWithdrawEndpoint(PlusAPIView):
    """3.2 : retirer de la validation une semaine pas encore traitée."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        try:
            subs = services.withdraw_week(workspace, request.user, _week(request), request.data.get("project_id"))
        except services.WorklogError as exc:
            return _refusal(exc)
        return Response([services.submission_data(s) for s in subs])


class ProjectTimesheetEndpoint(PlusAPIView):
    """3.1 : feuille de temps d'un projet (une ligne par personne), pour ses administrateurs."""

    @allow_permission([ROLE.ADMIN])
    def get(self, request, slug, project_id):
        project = Project.objects.filter(workspace__slug=slug, id=project_id).first()
        if project is None:
            return _error("Projet introuvable.", status.HTTP_404_NOT_FOUND)
        try:
            day = _week(request)
        except services.WorklogError as exc:
            return _refusal(exc)
        return Response(services.project_timesheet(project, day))


STATUS_FILTERS = {"all", *dict(TimesheetSubmission.STATUS_CHOICES)}


class ApprovalsEndpoint(PlusAPIView):
    """3.2 : semaines à valider dans les projets que l'utilisateur administre."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        wanted = request.query_params.get("status") or TimesheetSubmission.STATUS_SUBMITTED
        if wanted not in STATUS_FILTERS:
            return _error(f"Statut inconnu : « {wanted} ».")
        try:
            subs = services.approvals(
                workspace,
                request.user,
                status=wanted,
                project_id=request.query_params.get("project_id"),
                user_id=request.query_params.get("user"),
                day=services.parse_date(request.query_params.get("week"), "week"),
            )[:200]
        except services.WorklogError as exc:
            return _refusal(exc)
        return Response([services.submission_data(s, with_history=True) for s in subs])


class SubmissionEndpoint(PlusAPIView):
    """3.2 : une semaine soumise avec son historique (personne concernée ou administrateur du projet)."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, submission_id):
        workspace = Workspace.objects.get(slug=slug)
        sub = services.find_submission(workspace, request.user, submission_id)
        if sub is None:
            return _error("Feuille de temps introuvable.", status.HTTP_404_NOT_FOUND)
        data = services.submission_data(sub, with_history=True)
        logs = WorkLog.objects.filter(
            project_id=sub.project_id,
            logged_by_id=sub.user_id,
            date__range=(sub.week_start, services.week_days(sub.week_start)[-1]),
            issue__deleted_at__isnull=True,
        ).select_related("issue")
        data["current_total_minutes"] = logs.aggregate(total=Sum("duration"))["total"] or 0
        data["logs"] = [
            {
                "id": str(log.id),
                "date": log.date.isoformat(),
                "duration": log.duration,
                "description": log.description,
                "issue_id": str(log.issue_id),
                "issue_name": log.issue.name,
                "issue_identifier": f"{sub.project.identifier}-{log.issue.sequence_id}",
            }
            for log in logs.order_by("date", "created_at")
        ]
        return Response(data)


ACTIONS = {
    "approve": TimesheetDecision.ACTION_APPROVE,
    "reject": TimesheetDecision.ACTION_REJECT,
    "reopen": TimesheetDecision.ACTION_REOPEN,
}


class SubmissionDecisionEndpoint(PlusAPIView):
    """3.2 : valider, refuser (motif obligatoire) ou rouvrir une semaine."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug, submission_id, action):
        if action not in ACTIONS:
            return _error("Action inconnue.", status.HTTP_404_NOT_FOUND)
        workspace = Workspace.objects.get(slug=slug)
        sub = services.find_submission(workspace, request.user, submission_id)
        if sub is None:
            return _error("Feuille de temps introuvable.", status.HTTP_404_NOT_FOUND)
        try:
            sub = services.decide(sub, request.user, ACTIONS[action], request.data.get("reason", ""))
        except services.WorklogError as exc:
            return _refusal(exc)
        return Response(services.submission_data(sub, with_history=True))
