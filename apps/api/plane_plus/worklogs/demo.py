# SPDX-License-Identifier: AGPL-3.0-only
"""Données de démonstration du lot 3 (appelé par seed_demo, jamais en production).

    from plane_plus.worklogs.demo import run
    ids = run(user, workspace, projects)

Crée une collègue (Awa) membre des projets, deux semaines de temps passés pour elle et pour
l'utilisateur de démonstration, puis une semaine validée, une semaine en attente de validation
et une semaine refusée avec son motif. Idempotent : relancé, il ne recrée rien.
"""

from datetime import timedelta

from plane.db.models import Issue, ProjectMember, State, User, WorkspaceMember

from . import services
from .models import TimesheetDecision, TimesheetSubmission, WorkLog

COLLEAGUE_EMAIL = "awa@plane-plus.local"
PASSWORD = "DemoPlanePlus2026!"

# (jour de la semaine, minutes, description) pour chaque personne, semaine par semaine
DEMO_PLAN = [
    (0, 120, "Analyse du besoin"),
    (0, 90, "Réunion de cadrage"),
    (1, 240, "Développement"),
    (2, 180, "Développement"),
    (3, 150, "Revue de code"),
    (4, 210, "Tests et corrections"),
]


def _colleague(workspace, projects):
    user, created = User.objects.get_or_create(
        email=COLLEAGUE_EMAIL,
        defaults={"username": "awa", "first_name": "Awa", "last_name": "Diallo", "display_name": "awa"},
    )
    if created:
        user.set_password(PASSWORD)
        user.is_password_autoset = False
        user.save()
    WorkspaceMember.objects.get_or_create(workspace=workspace, member=user, defaults={"role": 15})
    for project in projects:
        ProjectMember.objects.get_or_create(project=project, member=user, defaults={"role": 15, "is_active": True})
    return user


def _issues(project, count=3):
    issues = list(Issue.issue_objects.filter(project=project).order_by("sequence_id")[:count])
    if not issues:
        state = State.objects.filter(project=project, default=True).first()
        issues = [
            Issue.objects.create(name=name, project=project, workspace=project.workspace, state=state)
            for name in ("Maquettes", "Intégration", "Recette")
        ]
    return issues[:count]


def _fill_week(user, monday, issues, today):
    for index, (weekday, minutes, description) in enumerate(DEMO_PLAN):
        day = monday + timedelta(days=weekday)
        if day > today:
            continue
        issue = issues[index % len(issues)]
        if not WorkLog.objects.filter(issue=issue, logged_by=user, date=day, description=description).exists():
            WorkLog.objects.create(
                workspace_id=issue.workspace_id,
                project_id=issue.project_id,
                issue=issue,
                logged_by=user,
                date=day,
                duration=minutes,
                description=description,
                created_by=user,
                updated_by=user,
            )


def _submit(workspace, user, monday, project):
    sub = TimesheetSubmission.objects.filter(project=project, user=user, week_start=monday).first()
    if sub and sub.status != TimesheetSubmission.STATUS_DRAFT:
        return sub
    return services.submit_week(workspace, user, monday, project_id=project.id)[0]


def run(user, workspace, projects):
    projects = list(projects)
    colleague = _colleague(workspace, projects)
    main = projects[0]
    today = services.project_today(main)
    this_monday = services.week_start(today)
    last_monday = this_monday - timedelta(days=7)
    older_monday = this_monday - timedelta(days=14)

    main_issues = _issues(main)
    for person in (user, colleague):
        for monday in (older_monday, last_monday, this_monday):
            _fill_week(person, monday, main_issues, today)
    if len(projects) > 1:
        other_issues = _issues(projects[1], 2)
        _fill_week(colleague, last_monday, other_issues, today)

    # Semaine d'il y a deux semaines : validée par l'utilisateur de démonstration (administrateur).
    approved = _submit(workspace, colleague, older_monday, main)
    if approved.status == TimesheetSubmission.STATUS_SUBMITTED:
        services.decide(approved, user, TimesheetDecision.ACTION_APPROVE)
    # Semaine dernière : en attente de validation sur le projet principal...
    pending = _submit(workspace, colleague, last_monday, main)
    # ... et refusée avec motif sur le second projet.
    rejected = None
    if len(projects) > 1:
        rejected = _submit(workspace, colleague, last_monday, projects[1])
        if rejected.status == TimesheetSubmission.STATUS_SUBMITTED:
            services.decide(rejected, user, TimesheetDecision.ACTION_REJECT, "Il manque le détail du jeudi.")

    return {
        "worklogs_workspace_slug": workspace.slug,
        "worklogs_issue_identifier": f"{main.identifier}-{main_issues[0].sequence_id}",
        "worklogs_colleague_id": str(colleague.id),
        "worklogs_colleague_email": COLLEAGUE_EMAIL,
        "worklogs_issue_id": str(main_issues[0].id),
        "worklogs_project_id": str(main.id),
        "worklogs_week": last_monday.isoformat(),
        "worklogs_pending_submission_id": str(pending.id),
        "worklogs_approved_submission_id": str(approved.id),
        "worklogs_rejected_submission_id": str(rejected.id) if rejected else None,
    }
