# SPDX-License-Identifier: AGPL-3.0-only
"""3.6 : types d'export des temps passés, déclarés dans la file d'export (plane_plus.exports).

Filtres communs (tous facultatifs) : project_ids, user_ids, date_from, date_to (AAAA-MM-JJ).
Les droits sont ceux des feuilles de temps : tous les temps des projets que la personne administre,
et seulement les siens dans les projets dont elle est membre. Ils sont contrôlés à la demande
et appliqués à nouveau au moment de produire le fichier.
"""

from uuid import UUID

from django.db.models import Count, Max, Sum
from django.utils import timezone

from plane.db.models import Issue

from plane_plus.exports.registry import ExportError, ExportKind, ExportTable

from . import services
from .models import TimesheetSubmission

WORKLOGS = "worklogs"
WORK_ITEMS_TIME = "work_items_time"


def _uuid_list(value, field):
    if value in (None, "", []):
        return []
    if isinstance(value, str):
        value = [v for v in value.split(",") if v.strip()]
    if not isinstance(value, list):
        raise ExportError(f"« {field} » doit être une liste d'identifiants.")
    try:
        return sorted({str(UUID(str(v).strip())) for v in value})
    except ValueError:
        raise ExportError(f"« {field} » contient un identifiant invalide.") from None


def validate_params(user, workspace, params: dict) -> dict:
    try:
        date_from = services.parse_date(params.get("date_from"), "date_from")
        date_to = services.parse_date(params.get("date_to"), "date_to")
    except services.WorklogError as exc:
        raise ExportError(str(exc)) from None
    if date_from and date_to and date_from > date_to:
        raise ExportError("La date de début doit précéder la date de fin.")
    project_ids = _uuid_list(params.get("project_ids"), "project_ids")
    allowed = {str(pid) for pid in services.member_project_ids(user.id, workspace.id)}
    if not allowed:
        raise ExportError("Vous n'êtes membre d'aucun projet de cet espace.")
    if set(project_ids) - allowed:
        raise ExportError("Vous n'avez pas accès à l'un des projets demandés.")
    return {
        "project_ids": project_ids,
        "user_ids": _uuid_list(params.get("user_ids"), "user_ids"),
        "date_from": date_from.isoformat() if date_from else None,
        "date_to": date_to.isoformat() if date_to else None,
        "include_without_time": bool(params.get("include_without_time", False)),
    }


def _logs(job):
    params = job.params
    logs = services.visible_worklogs(job.requested_by_id, job.workspace_id)
    if params.get("project_ids"):
        logs = logs.filter(project_id__in=params["project_ids"])
    if params.get("user_ids"):
        logs = logs.filter(logged_by_id__in=params["user_ids"])
    if params.get("date_from"):
        logs = logs.filter(date__gte=params["date_from"])
    if params.get("date_to"):
        logs = logs.filter(date__lte=params["date_to"])
    return logs


def _hours(minutes):
    return round((minutes or 0) / 60, 2)


def build_worklogs(job) -> ExportTable:
    logs = list(
        _logs(job).select_related("project", "issue", "logged_by").order_by("date", "project__name", "created_at")
    )
    statuses = {}
    if logs:
        weeks = {services.week_start(log.date) for log in logs}
        for sub in TimesheetSubmission.objects.filter(workspace_id=job.workspace_id, week_start__in=weeks):
            statuses[(sub.project_id, sub.user_id, sub.week_start)] = sub.get_status_display()
    draft = dict(TimesheetSubmission.STATUS_CHOICES)[TimesheetSubmission.STATUS_DRAFT]
    rows = []
    for log in logs:
        monday = services.week_start(log.date)
        rows.append(
            [
                log.date,
                monday,
                log.project.name,
                f"{log.project.identifier}-{log.issue.sequence_id}",
                log.issue.name,
                services.user_label(log.logged_by),
                log.logged_by.email,
                log.duration,
                _hours(log.duration),
                log.description,
                statuses.get((log.project_id, log.logged_by_id, monday), draft),
            ]
        )
    columns = (
        "Date",
        "Semaine du",
        "Projet",
        "Tâche",
        "Titre de la tâche",
        "Personne",
        "Courriel",
        "Durée (min)",
        "Durée (h)",
        "Description",
        "Validation",
    )
    return ExportTable("Temps passés", columns, rows)


def build_work_items_time(job) -> ExportTable:
    params = job.params
    per_issue = {
        r["issue_id"]: r
        for r in _logs(job)
        .values("issue_id")
        .annotate(
            total=Sum("duration"), entries=Count("id"), last=Max("date"), people=Count("logged_by", distinct=True)
        )
    }
    if params.get("include_without_time"):
        project_ids = params.get("project_ids") or [
            str(pid) for pid in services.member_project_ids(job.requested_by_id, job.workspace_id)
        ]
        issues = Issue.issue_objects.filter(workspace_id=job.workspace_id, project_id__in=project_ids)
    else:
        issues = Issue.objects.filter(id__in=list(per_issue))
    issues = (
        issues.select_related("project", "state").prefetch_related("assignees").order_by("project__name", "sequence_id")
    )
    rows = []
    for issue in issues:
        stats = per_issue.get(issue.id, {})
        rows.append(
            [
                f"{issue.project.identifier}-{issue.sequence_id}",
                issue.name,
                issue.project.name,
                issue.state.name if issue.state else "",
                issue.priority or "",
                [services.user_label(u) for u in issue.assignees.all()],
                issue.start_date,
                issue.target_date,
                stats.get("total", 0),
                _hours(stats.get("total", 0)),
                stats.get("entries", 0),
                stats.get("people", 0),
                stats.get("last"),
            ]
        )
    columns = (
        "Tâche",
        "Titre",
        "Projet",
        "État",
        "Priorité",
        "Responsables",
        "Début",
        "Échéance",
        "Temps passé (min)",
        "Temps passé (h)",
        "Saisies",
        "Personnes",
        "Dernière saisie",
    )
    return ExportTable("Tâches et temps", columns, rows)


def _stem(prefix):
    return lambda job: f"{prefix}-{job.workspace.slug}-{timezone.now():%Y%m%d-%H%M}"


def register_kinds():
    from plane_plus.exports.registry import register

    register(
        ExportKind(
            key=WORKLOGS,
            label="Temps passés",
            description="Une ligne par saisie de temps (date, tâche, personne, durée, état de validation).",
            validate=validate_params,
            build=build_worklogs,
            file_stem=_stem("temps-passes"),
        )
    )
    register(
        ExportKind(
            key=WORK_ITEMS_TIME,
            label="Tâches avec leurs temps",
            description="Une ligne par tâche avec le total du temps passé sur la période.",
            validate=validate_params,
            build=build_work_items_time,
            file_stem=_stem("taches-temps"),
        )
    )
