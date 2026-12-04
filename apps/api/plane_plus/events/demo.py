# SPDX-License-Identifier: AGPL-3.0-only
"""Données de démonstration du lot 11 (appelé par seed_demo, jamais en production).

    from plane_plus.events.demo import run
    ids = run(user, workspace, projects)

Projet principal (projects[0], « Application mobile ») :
- journal d'audit : quelques actions de la personne de démonstration (états, priorités, rôle d'un membre,
  connexion), en plus de tout ce que seed_demo a créé ;
- si plane_plus.automations est activé : quatre règles (dont une désactivée), et des exécutions réelles ;
- si plane_plus.github est activé : le dépôt « acme/application-mobile » relié (état « Terminé » à la
  fusion), avec des appels GitHub rejoués (commit, branche, pull request ouverte puis fusionnée).
Idempotent : relancé, il ne recrée ni les règles ni le dépôt.
"""

import json
from pathlib import Path

from django.apps import apps

from plane.db.models import Issue, State, User, WorkspaceMember

from . import flow

PAYLOADS = Path(__file__).resolve().parent.parent / "github" / "samples"
REPOSITORY = "acme/application-mobile"


def _issue(project, name):
    issue = Issue.issue_objects.filter(project=project, name=name).first()
    if issue is None:
        state = State.objects.filter(project=project, group="unstarted").first()
        issue = Issue.objects.create(name=name, project=project, workspace=project.workspace, state=state)
    return issue


def _states(project):
    return {s.group: s for s in State.objects.filter(project=project).order_by("sequence")}


def _audit_actions(user, workspace, project, states):
    """Ce que la personne de démonstration « a fait » : visible dans le journal d'audit."""
    with flow.acting(user, source="platform"):
        issue = _issue(project, "Lien de réinitialisation du mot de passe expiré")
        issue.priority = "high"
        issue.state = states.get("started") or issue.state
        issue.save()
        colleague, _ = User.objects.get_or_create(
            email="lea.khan@plane-plus.local",
            defaults={"username": "lea.khan", "display_name": "Léa Khan", "first_name": "Léa", "last_name": "Khan"},
        )
        membership, created = WorkspaceMember.objects.get_or_create(
            workspace=workspace, member=colleague, defaults={"role": 15}
        )
        if not created and membership.role == 15:
            membership.role = 20
            membership.save()
        elif created:
            membership.role = 20
            membership.save()
    flow.emit(
        workspace_id=workspace.id,
        event_name="user.login",
        category="auth",
        source="auth",
        actor=user,
        target_type="user",
        target_id=user.id,
        target_display_name=user.display_name,
        metadata={"medium": "email"},
    )
    return issue


def _rules(user, workspace, project, states):
    from plane_plus.automations import services
    from plane_plus.automations.models import Automation

    from plane.db.models import Label

    bug, _ = Label.objects.get_or_create(
        project=project, name="Bogue", defaults={"workspace": workspace, "color": "#dc2626"}
    )
    started = states.get("started")
    rules = [
        {
            "name": "Bogue urgent : prendre en charge",
            "description": "Une tâche urgente marquée « Bogue » est confiée au responsable et passe en cours.",
            "trigger": {"handler_name": "record_created"},
            "conditions": {
                "match": "all",
                "conditions": [
                    {"field": "label_ids", "operator": "contains", "value": [str(bug.id)]},
                    {"field": "priority", "operator": "is", "value": "urgent"},
                ],
            },
            "actions": [
                {"handler_name": "change_assignees", "config": {"mode": "add", "assignee_ids": [str(user.id)]}},
                {"handler_name": "change_state", "config": {"state_id": str(started.id)}},
                {"handler_name": "add_comment", "config": {"text": "Bogue urgent pris en charge automatiquement."}},
            ],
            "is_enabled": True,
        },
        {
            "name": "Tâche terminée : remercier et baisser la priorité",
            "description": "",
            "trigger": {"handler_name": "state_changed", "config": {"to_state_groups": ["completed"]}},
            "actions": [
                {"handler_name": "add_comment", "config": {"text": "{identifier} terminée, merci {actor} !"}},
                {"handler_name": "change_priority", "config": {"priority": "low"}},
            ],
            "is_enabled": True,
        },
        {
            "name": "Pull request fusionnée : à recetter",
            "description": "Complète l'intégration GitHub : la tâche passe à « Terminé » et un commentaire le signale.",
            "trigger": {"handler_name": "pull_request_merged"},
            "actions": [
                {"handler_name": "add_comment", "config": {"text": "Code fusionné : à recetter sur la préproduction."}}
            ],
            "is_enabled": True,
        },
        {
            "name": "Prévenir le canal de l'équipe",
            "description": "Désactivée tant que l'adresse du webhook n'est pas fournie.",
            "trigger": {"handler_name": "comment_created"},
            "actions": [
                {
                    "handler_name": "call_webhook",
                    "config": {"url": "https://hooks.exemple.fr/equipe-mobile", "secret": ""},
                }
            ],
            "is_enabled": False,
        },
    ]
    ids = []
    for data in rules:
        existing = Automation.objects.filter(project=project, name=data["name"]).first()
        if existing is None:
            existing = services.save_rule(workspace, project, user, data)
        ids.append(str(existing.id))
    return ids, bug


def _play_rules(user, project, states, bug):
    """Déclenche les règles une fois, pour que l'historique ne soit pas vide."""
    from plane_plus.automations.models import AutomationRun

    if AutomationRun.objects.filter(automation__project=project).exists():
        return
    previous = flow.SYNC_DISPATCH
    flow.SYNC_DISPATCH = True
    try:
        with flow.acting(user, source="platform"):
            urgent = Issue.objects.create(
                name="Plantage au lancement sur Android 15",
                project=project,
                workspace=project.workspace,
                state=states.get("unstarted"),
                priority="urgent",
            )
            from plane.db.models import IssueLabel

            IssueLabel.objects.get_or_create(
                issue=urgent, label=bug, defaults={"project": project, "workspace": project.workspace}
            )
            # La règle se lit à la création : on rejoue l'événement une fois le libellé posé.
            from plane_plus.automations import engine
            from plane_plus.events.models import Event

            event = Event.objects.filter(target_id=urgent.id, event_name="work_item.created").first()
            if event is not None:
                engine.handle(event)
            finished = _issue(project, "Traduire l'écran d'accueil")
            finished.priority = "medium"
            finished.save()
            finished.state = states.get("completed")
            finished.save()
    finally:
        flow.SYNC_DISPATCH = previous


def _github(user, project, states):
    from plane_plus.github import services
    from plane_plus.github.models import GithubRepository

    repo = GithubRepository.objects.filter(project=project, repository=REPOSITORY).first()
    if repo is not None:
        return repo, None
    repo = services.link_repository(
        project, user, {"repository": REPOSITORY, "merged_state_id": str(states["completed"].id)}
    )
    issue = _issue(project, "Valider l'adresse e-mail à l'inscription")
    other = _issue(project, "Page des conditions d'utilisation")
    ident = project.identifier
    replace = {
        "Acme/site-web": "Acme/application-mobile",
        "WEB-1": f"{ident}-{issue.sequence_id}",
        "web-1": f"{ident.lower()}-{issue.sequence_id}",
        "web-2": f"{ident.lower()}-{other.sequence_id}",
        "WEB-2": f"{ident}-{other.sequence_id}",
        "formulaire de contact": "formulaire d'inscription",
        "site-web": "application-mobile",
    }

    def payload(name):
        text = (PAYLOADS / f"{name}.json").read_text()
        for old, new in replace.items():
            text = text.replace(old, new)
        return json.loads(text)

    previous = flow.SYNC_DISPATCH
    flow.SYNC_DISPATCH = True
    try:
        for event, name in (
            ("ping", "ping"),
            ("create", "create_branch"),
            ("push", "push"),
            ("pull_request", "pull_request_opened"),
            ("pull_request", "pull_request_closed_merged"),
        ):
            services.process(repo, event, f"demo-{name}", payload(name))
    finally:
        flow.SYNC_DISPATCH = previous
    return repo, issue


def run(user, workspace, projects):
    project = projects[0]
    states = _states(project)
    audited = _audit_actions(user, workspace, project, states)
    ids = {
        "events_workspace_slug": workspace.slug,
        "events_project_id": str(project.id),
        "events_audited_issue_id": str(audited.id),
    }
    if apps.is_installed("plane_plus.automations"):
        rule_ids, bug = _rules(user, workspace, project, states)
        _play_rules(user, project, states, bug)
        ids["events_rule_ids"] = rule_ids
    if apps.is_installed("plane_plus.github"):
        repo, issue = _github(user, project, states)
        ids["events_repository_id"] = str(repo.id)
        from plane_plus.github.models import GithubReference

        linked = issue or GithubReference.objects.filter(repository=repo, kind="pull_request").first().issue
        ids["events_github_issue_id"] = str(linked.id)
        ids["events_github_issue_identifier"] = f"{project.identifier}-{linked.sequence_id}"
    return ids
