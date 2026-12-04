# SPDX-License-Identifier: AGPL-3.0-only
"""Règles métier du lot 3 (temps passé et validation). Les vues ne font qu'appeler ces fonctions."""

from collections import OrderedDict
from datetime import date, datetime, timedelta
from uuid import UUID

import pytz
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from plane.db.models import Issue, ProjectMember, WorkspaceMember

from .models import MAX_MINUTES_PER_ENTRY, TimesheetDecision, TimesheetSubmission, WorkLog

ADMIN, MEMBER = 20, 15
DAY = timedelta(days=1)


class WorklogError(Exception):
    """Action refusée : le message est renvoyé tel quel à l'utilisateur (400)."""


class WorklogForbidden(WorklogError):
    """Action refusée faute de droits (403)."""


# --- Dates ----------------------------------------------------------------------------


def week_start(day: date) -> date:
    """Lundi de la semaine du jour donné."""
    return day - timedelta(days=day.weekday())


def week_days(start: date) -> list[date]:
    return [start + i * DAY for i in range(7)]


def parse_date(value, field="date") -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError as exc:
        raise WorklogError(f"Date invalide pour « {field} » : attendu AAAA-MM-JJ.") from exc


def parse_uuid(value, field):
    """Identifiant facultatif reçu de l'extérieur : None s'il est vide, refus lisible s'il est mal formé."""
    if value in (None, ""):
        return None
    try:
        return UUID(str(value))
    except ValueError as exc:
        raise WorklogError(f"Identifiant invalide pour « {field} ».") from exc


def fr_date(day: date) -> str:
    return day.strftime("%d/%m/%Y")


def project_today(project, now=None) -> date:
    tz = pytz.timezone(getattr(project, "timezone", None) or "UTC")
    return (now or timezone.now()).astimezone(tz).date()


# --- Droits -----------------------------------------------------------------------------


def _is_workspace_admin(user_id, workspace_id) -> bool:
    return WorkspaceMember.objects.filter(
        workspace_id=workspace_id, member_id=user_id, role=ADMIN, is_active=True
    ).exists()


def admin_project_ids(user_id, workspace_id) -> set:
    """Projets où la personne a les droits d'administrateur (comme allow_permission de Plane :
    administrateur du projet, ou administrateur de l'espace membre du projet)."""
    members = ProjectMember.objects.filter(workspace_id=workspace_id, member_id=user_id, is_active=True)
    if not _is_workspace_admin(user_id, workspace_id):
        members = members.filter(role=ADMIN)
    return set(members.values_list("project_id", flat=True))


def member_project_ids(user_id, workspace_id) -> set:
    """Projets où la personne peut saisir du temps (administrateur ou membre, pas invité)."""
    members = ProjectMember.objects.filter(workspace_id=workspace_id, member_id=user_id, is_active=True)
    if not _is_workspace_admin(user_id, workspace_id):
        members = members.filter(role__gte=MEMBER)
    return set(members.values_list("project_id", flat=True))


def is_project_admin(user_id, project) -> bool:
    return project.id in admin_project_ids(user_id, project.workspace_id)


def can_manage(log: WorkLog, user_id) -> bool:
    """Modifier ou supprimer une saisie : la sienne, ou n'importe laquelle pour un administrateur du projet."""
    return log.logged_by_id == user_id or is_project_admin(user_id, log.project)


def visible_worklogs(user_id, workspace_id):
    """Temps visibles dans les feuilles de temps et les exports : tous ceux des projets que la personne
    administre, et les siens dans les projets dont elle est membre."""
    return WorkLog.objects.filter(
        Q(project_id__in=admin_project_ids(user_id, workspace_id))
        | Q(logged_by_id=user_id, project_id__in=member_project_ids(user_id, workspace_id)),
        workspace_id=workspace_id,
        issue__deleted_at__isnull=True,
        project__archived_at__isnull=True,
    )


def issue_worklogs(issue):
    return WorkLog.objects.filter(issue=issue).select_related("logged_by")


# --- Verrou des semaines soumises ou validées ---------------------------------------------


def locked_status(project_id, user_id, day: date) -> str | None:
    return (
        TimesheetSubmission.objects.filter(
            project_id=project_id,
            user_id=user_id,
            week_start=week_start(day),
            status__in=TimesheetSubmission.LOCKED_STATUSES,
        )
        .values_list("status", flat=True)
        .first()
    )


def ensure_unlocked(project_id, user_id, day: date):
    status = locked_status(project_id, user_id, day)
    monday = fr_date(week_start(day))
    if status == TimesheetSubmission.STATUS_APPROVED:
        raise WorklogError(f"La semaine du {monday} est validée : son temps n'est plus modifiable.")
    if status == TimesheetSubmission.STATUS_SUBMITTED:
        raise WorklogError(
            f"La semaine du {monday} est en attente de validation : retirez-la de la validation pour la modifier."
        )


def locked_weeks(project_id) -> set:
    """Couples (personne, lundi) des semaines verrouillées d'un projet (pour marquer les saisies)."""
    return set(
        TimesheetSubmission.objects.filter(
            project_id=project_id, status__in=TimesheetSubmission.LOCKED_STATUSES
        ).values_list("user_id", "week_start")
    )


def is_locked(log: WorkLog) -> bool:
    return locked_status(log.project_id, log.logged_by_id, log.date) is not None


# --- 3.1 Saisie du temps ---------------------------------------------------------------


def _clean_duration(value) -> int:
    try:
        minutes = int(value)
    except (TypeError, ValueError) as exc:
        raise WorklogError("La durée doit être un nombre entier de minutes.") from exc
    if not 1 <= minutes <= MAX_MINUTES_PER_ENTRY:
        raise WorklogError("La durée doit être comprise entre 1 minute et 24 heures.")
    return minutes


def _check_day_total(workspace_id, user_id, day: date, minutes: int, exclude_id=None):
    logs = WorkLog.objects.filter(workspace_id=workspace_id, logged_by_id=user_id, date=day)
    if exclude_id:
        logs = logs.exclude(id=exclude_id)
    already = logs.aggregate(total=Sum("duration"))["total"] or 0
    if already + minutes > MAX_MINUTES_PER_ENTRY:
        raise WorklogError(
            f"Le {fr_date(day)}, cette personne a déjà {format_minutes(already)} saisies : "
            "le total d'une journée ne peut pas dépasser 24 heures."
        )


def _check_date(project, day: date):
    if day > project_today(project):
        raise WorklogError("Impossible de saisir du temps à une date future.")


def create_worklog(issue, actor, duration, description="", day=None, logged_by_id=None) -> WorkLog:
    project = issue.project
    if issue.deleted_at is not None or issue.archived_at is not None:
        raise WorklogError("Impossible de saisir du temps sur une tâche archivée ou supprimée.")
    minutes = _clean_duration(duration)
    target_id = parse_uuid(logged_by_id, "logged_by") or actor.id
    if target_id != actor.id:
        if not is_project_admin(actor.id, project):
            raise WorklogForbidden("Seul un administrateur du projet peut saisir du temps pour une autre personne.")
        if project.id not in member_project_ids(target_id, project.workspace_id):
            raise WorklogError("Cette personne n'est pas membre du projet.")
    day = parse_date(day) or project_today(project)
    _check_date(project, day)
    with transaction.atomic():
        ensure_unlocked(project.id, target_id, day)
        _check_day_total(project.workspace_id, target_id, day, minutes)
        return WorkLog.objects.create(
            workspace_id=project.workspace_id,
            project=project,
            issue=issue,
            logged_by_id=target_id,
            date=day,
            duration=minutes,
            description=(description or "").strip(),
            created_by=actor,
            updated_by=actor,
        )


def update_worklog(log: WorkLog, actor, data: dict) -> WorkLog:
    if not can_manage(log, actor.id):
        raise WorklogForbidden("Vous ne pouvez modifier que votre propre temps.")
    new_day = parse_date(data.get("date")) if "date" in data else log.date
    new_minutes = _clean_duration(data["duration"]) if data.get("duration") not in (None, "") else log.duration
    with transaction.atomic():
        ensure_unlocked(log.project_id, log.logged_by_id, log.date)
        if new_day != log.date:
            _check_date(log.project, new_day)
            ensure_unlocked(log.project_id, log.logged_by_id, new_day)
        _check_day_total(log.workspace_id, log.logged_by_id, new_day, new_minutes, exclude_id=log.id)
        log.date = new_day
        log.duration = new_minutes
        if "description" in data and data["description"] is not None:
            log.description = str(data["description"]).strip()
        log.updated_by = actor
        log.save()
    return log


def delete_worklog(log: WorkLog, actor):
    if not can_manage(log, actor.id):
        raise WorklogForbidden("Vous ne pouvez supprimer que votre propre temps.")
    ensure_unlocked(log.project_id, log.logged_by_id, log.date)
    log.delete()


def project_issue_totals(project_id) -> list[dict]:
    """Total des minutes par tâche d'un projet (chemins total-worklogs et worklogs/summary du SDK)."""
    rows = (
        WorkLog.objects.filter(project_id=project_id, issue__deleted_at__isnull=True)
        .values("issue_id")
        .annotate(duration=Sum("duration"))
        .order_by("issue_id")
    )
    return [{"issue_id": str(r["issue_id"]), "duration": r["duration"]} for r in rows]


def find_issue(slug, project_id, issue_id):
    return (
        Issue.objects.select_related("project")
        .filter(workspace__slug=slug, project_id=project_id, id=issue_id, deleted_at__isnull=True)
        .first()
    )


# --- Présentation -------------------------------------------------------------------------


def format_minutes(minutes: int) -> str:
    hours, rest = divmod(int(minutes or 0), 60)
    if not hours:
        return f"{rest} min"
    return f"{hours} h {rest:02d}" if rest else f"{hours} h"


def user_label(user) -> str:
    if user is None:
        return ""
    full = f"{user.first_name or ''} {user.last_name or ''}".strip()
    return user.display_name or full or user.email


def submission_data(sub: TimesheetSubmission | None, with_history=False) -> dict | None:
    if sub is None:
        return None
    data = {
        "id": str(sub.id),
        "project_id": str(sub.project_id),
        "project_name": sub.project.name,
        "project_identifier": sub.project.identifier,
        "user_id": str(sub.user_id),
        "user_name": user_label(sub.user),
        "week_start": sub.week_start.isoformat(),
        "status": sub.status,
        "status_label": sub.get_status_display(),
        "total_minutes": sub.total_minutes,
        "submitted_at": sub.submitted_at,
        "decided_at": sub.decided_at,
        "decided_by": str(sub.decided_by_id) if sub.decided_by_id else None,
        "decided_by_name": user_label(sub.decided_by),
        "reason": sub.reason,
    }
    if with_history:
        data["history"] = [
            {
                "action": d.action,
                "action_label": d.get_action_display(),
                "actor_id": str(d.actor_id) if d.actor_id else None,
                "actor_name": user_label(d.actor),
                "reason": d.reason,
                "total_minutes": d.total_minutes,
                "created_at": d.created_at,
            }
            for d in sub.decisions.select_related("actor").all()
        ]
    return data


def _submissions(**filters):
    return TimesheetSubmission.objects.select_related("project", "user", "decided_by").filter(**filters)


# --- 3.1 Feuilles de temps ----------------------------------------------------------------


def user_timesheet(workspace, viewer, user, day: date) -> dict:
    """Semaine d'une personne : une ligne par tâche, sept colonnes (lundi à dimanche)."""
    start = week_start(day)
    days = week_days(start)
    logs = WorkLog.objects.filter(
        workspace=workspace,
        logged_by=user,
        date__range=(days[0], days[-1]),
        issue__deleted_at__isnull=True,
    ).select_related("issue", "project")
    allowed = None
    if viewer.id != user.id:
        allowed = admin_project_ids(viewer.id, workspace.id)
        if not allowed:
            raise WorklogForbidden(
                "Vous ne pouvez voir que vos propres temps, ou ceux des projets que vous administrez."
            )
        logs = logs.filter(project_id__in=allowed)

    rows: OrderedDict = OrderedDict()
    projects: OrderedDict = OrderedDict()
    for log in logs.order_by("project__name", "issue__sequence_id", "date"):
        row = rows.setdefault(
            log.issue_id,
            {
                "issue_id": str(log.issue_id),
                "issue_name": log.issue.name,
                "sequence_id": log.issue.sequence_id,
                "project_id": str(log.project_id),
                "project_identifier": log.project.identifier,
                "minutes": [0] * 7,
                "total": 0,
            },
        )
        row["minutes"][(log.date - start).days] += log.duration
        row["total"] += log.duration
        proj = projects.setdefault(
            log.project_id,
            {
                "project_id": str(log.project_id),
                "project_name": log.project.name,
                "project_identifier": log.project.identifier,
                "total": 0,
            },
        )
        proj["total"] += log.duration

    subs = _submissions(workspace=workspace, user=user, week_start=start)
    if allowed is not None:
        subs = subs.filter(project_id__in=allowed)
    for sub in subs:
        projects.setdefault(
            sub.project_id,
            {
                "project_id": str(sub.project_id),
                "project_name": sub.project.name,
                "project_identifier": sub.project.identifier,
                "total": 0,
            },
        )["submission"] = submission_data(sub)
    for proj in projects.values():
        proj.setdefault("submission", None)

    day_totals = [sum(r["minutes"][i] for r in rows.values()) for i in range(7)]
    return {
        "week_start": start.isoformat(),
        "days": [d.isoformat() for d in days],
        "user_id": str(user.id),
        "user_name": user_label(user),
        "rows": list(rows.values()),
        "day_totals": day_totals,
        "total": sum(day_totals),
        "projects": list(projects.values()),
    }


def project_timesheet(project, day: date) -> dict:
    """Semaine d'un projet : une ligne par personne, avec l'état de validation de sa semaine."""
    start = week_start(day)
    days = week_days(start)
    logs = WorkLog.objects.filter(
        project=project, date__range=(days[0], days[-1]), issue__deleted_at__isnull=True
    ).select_related("logged_by")
    rows: dict = {}
    for log in logs:
        row = rows.setdefault(
            log.logged_by_id,
            {
                "user_id": str(log.logged_by_id),
                "user_name": user_label(log.logged_by),
                "minutes": [0] * 7,
                "total": 0,
                "submission": None,
            },
        )
        row["minutes"][(log.date - start).days] += log.duration
        row["total"] += log.duration
    for sub in _submissions(project=project, week_start=start):
        rows.setdefault(
            sub.user_id,
            {"user_id": str(sub.user_id), "user_name": user_label(sub.user), "minutes": [0] * 7, "total": 0},
        )["submission"] = submission_data(sub)
    ordered = sorted(rows.values(), key=lambda r: r["user_name"].lower())
    day_totals = [sum(r["minutes"][i] for r in ordered) for i in range(7)]
    return {
        "project_id": str(project.id),
        "project_name": project.name,
        "week_start": start.isoformat(),
        "days": [d.isoformat() for d in days],
        "rows": ordered,
        "day_totals": day_totals,
        "total": sum(day_totals),
    }


# --- 3.2 Validation ----------------------------------------------------------------------


def _record(sub, action, actor, reason=""):
    TimesheetDecision.objects.create(
        submission=sub, action=action, actor=actor, reason=reason, total_minutes=sub.total_minutes
    )


def submit_week(workspace, user, day: date, project_id=None) -> list[TimesheetSubmission]:
    start = week_start(day)
    project_id = parse_uuid(project_id, "project_id")
    if start > week_start(timezone.now().date() + DAY):
        raise WorklogError("Impossible de soumettre une semaine à venir.")
    logs = WorkLog.objects.filter(
        workspace=workspace,
        logged_by=user,
        date__range=(start, start + 6 * DAY),
        issue__deleted_at__isnull=True,
        project_id__in=member_project_ids(user.id, workspace.id),
    )
    if project_id:
        logs = logs.filter(project_id=project_id)
    totals = {r["project_id"]: r["total"] for r in logs.values("project_id").annotate(total=Sum("duration"))}
    if not totals:
        raise WorklogError(f"Aucun temps saisi la semaine du {fr_date(start)} : rien à soumettre.")
    submitted = []
    with transaction.atomic():
        for pid, total in totals.items():
            sub, _ = TimesheetSubmission.objects.select_for_update().get_or_create(
                project_id=pid, user=user, week_start=start, defaults={"workspace": workspace}
            )
            if sub.status in TimesheetSubmission.LOCKED_STATUSES:
                continue
            sub.status = TimesheetSubmission.STATUS_SUBMITTED
            sub.total_minutes = total
            sub.submitted_at = timezone.now()
            sub.decided_at = None
            sub.decided_by = None
            sub.reason = ""
            sub.save()
            _record(sub, TimesheetDecision.ACTION_SUBMIT, user)
            submitted.append(sub)
    if not submitted:
        raise WorklogError(f"La semaine du {fr_date(start)} est déjà soumise ou validée.")
    return submitted


def withdraw_week(workspace, user, day: date, project_id=None) -> list[TimesheetSubmission]:
    start = week_start(day)
    project_id = parse_uuid(project_id, "project_id")
    subs = TimesheetSubmission.objects.filter(
        workspace=workspace, user=user, week_start=start, status=TimesheetSubmission.STATUS_SUBMITTED
    )
    if project_id:
        subs = subs.filter(project_id=project_id)
    withdrawn = []
    with transaction.atomic():
        for sub in subs.select_for_update():
            sub.status = TimesheetSubmission.STATUS_DRAFT
            sub.submitted_at = None
            sub.save()
            _record(sub, TimesheetDecision.ACTION_WITHDRAW, user)
            withdrawn.append(sub)
    if not withdrawn:
        raise WorklogError("Aucune semaine en attente de validation à retirer.")
    return withdrawn


def decide(sub: TimesheetSubmission, actor, action: str, reason: str = "") -> TimesheetSubmission:
    """Validation, refus (motif obligatoire) ou réouverture d'une semaine validée, par un administrateur."""
    reason = (reason or "").strip()
    if not is_project_admin(actor.id, sub.project):
        raise WorklogForbidden("Seul un administrateur du projet peut valider ou refuser une feuille de temps.")
    if action in (TimesheetDecision.ACTION_APPROVE, TimesheetDecision.ACTION_REJECT):
        if sub.status != TimesheetSubmission.STATUS_SUBMITTED:
            raise WorklogError("Cette semaine n'est pas en attente de validation.")
        if sub.user_id == actor.id and len(project_admin_ids(sub.project)) > 1:
            raise WorklogError(
                "Vous ne pouvez pas valider votre propre semaine : un autre administrateur du projet doit le faire."
            )
        if action == TimesheetDecision.ACTION_REJECT and not reason:
            raise WorklogError("Indiquez le motif du refus.")
        sub.status = (
            TimesheetSubmission.STATUS_APPROVED
            if action == TimesheetDecision.ACTION_APPROVE
            else TimesheetSubmission.STATUS_REJECTED
        )
    elif action == TimesheetDecision.ACTION_REOPEN:
        if sub.status != TimesheetSubmission.STATUS_APPROVED:
            raise WorklogError("Seule une semaine validée peut être rouverte.")
        sub.status = TimesheetSubmission.STATUS_DRAFT
    else:
        raise WorklogError(f"Action inconnue : « {action} ».")
    sub.decided_at = timezone.now()
    sub.decided_by = actor
    sub.reason = reason
    with transaction.atomic():
        sub.save()
        _record(sub, action, actor, reason)
    return sub


def project_admin_ids(project) -> set:
    """Personnes ayant les droits d'administrateur sur un projet."""
    ws_admins = set(
        WorkspaceMember.objects.filter(workspace_id=project.workspace_id, role=ADMIN, is_active=True).values_list(
            "member_id", flat=True
        )
    )
    members = ProjectMember.objects.filter(project=project, is_active=True).values_list("member_id", "role")
    return {mid for mid, role in members if role == ADMIN or mid in ws_admins}


def approvals(workspace, viewer, status=None, project_id=None, user_id=None, day=None):
    """Semaines soumises dans les projets que la personne administre (par défaut : en attente)."""
    subs = _submissions(workspace=workspace, project_id__in=admin_project_ids(viewer.id, workspace.id))
    if status == "all":
        # Brouillons exclus : ce sont des semaines retirées ou rouvertes, sans rien à décider.
        subs = subs.exclude(status=TimesheetSubmission.STATUS_DRAFT)
    else:
        subs = subs.filter(status=status or TimesheetSubmission.STATUS_SUBMITTED)
    project_id = parse_uuid(project_id, "project_id")
    user_id = parse_uuid(user_id, "user")
    if project_id:
        subs = subs.filter(project_id=project_id)
    if user_id:
        subs = subs.filter(user_id=user_id)
    if day:
        subs = subs.filter(week_start=week_start(day))
    return subs.order_by("-week_start", "project__name", "user__display_name")


def find_submission(workspace, viewer, submission_id):
    """Une semaine soumise, visible par la personne concernée et les administrateurs du projet."""
    sub = _submissions(workspace=workspace, id=submission_id).first()
    if sub is None:
        return None
    if sub.user_id != viewer.id and sub.project_id not in admin_project_ids(viewer.id, workspace.id):
        return None
    return sub
