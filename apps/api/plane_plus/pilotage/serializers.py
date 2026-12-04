# SPDX-License-Identifier: AGPL-3.0-only
"""Réponses du lot 4. Les formats des ressources du SDK plane-sdk 0.3.3 sont respectés à la lettre
(WorkspaceProjectState, Milestone, MilestoneWorkItem, ProjectFeature) ; les champs en plus sont
acceptés par ses modèles (extra="allow")."""

from django.utils import timezone

from . import services


def _iso(value):
    return value.isoformat() if value else None


def state_payload(state, project_count=None):
    data = {
        "id": str(state.id),
        "name": state.name,
        "color": state.color,
        "group": state.group,
        "sequence": state.sequence,
        "default": state.default,
        "description": state.description,
        "created_at": _iso(state.created_at),
        "updated_at": _iso(state.updated_at),
        "workspace": str(state.workspace_id),
    }
    if project_count is not None:
        data["project_count"] = project_count
    return data


def pilotage_payload(pilotage, state):
    return {
        "project_id": str(pilotage.project_id),
        "state_id": str(state.id) if state else None,
        "state": state_payload(state) if state else None,
        "start_date": _iso(pilotage.start_date),
        "target_date": _iso(pilotage.target_date),
        "updates_enabled": pilotage.updates_enabled,
    }


def milestone_payload(milestone, counts=None, today=None):
    if counts is None:
        counts = services.milestones_progress([milestone.id])[milestone.id]
    return {
        "id": str(milestone.id),
        "title": milestone.title,
        "target_date": _iso(milestone.target_date),
        "external_source": milestone.external_source,
        "external_id": milestone.external_id,
        "created_at": _iso(milestone.created_at),
        "updated_at": _iso(milestone.updated_at),
        # Champs plane-plus
        "project": str(milestone.project_id),
        "description": milestone.description,
        "progress": counts,
        "is_overdue": services.is_overdue(milestone, counts, today or timezone.now().date()),
    }


def milestones_payload(milestones):
    milestones = list(milestones)
    progress = services.milestones_progress([m.id for m in milestones])
    today = timezone.now().date()
    return [milestone_payload(m, progress[m.id], today) for m in milestones]


def milestone_work_item_payload(link):
    issue = link.issue
    return {
        "id": str(link.id),
        "issue": str(link.issue_id),
        "milestone": str(link.milestone_id),
        # Champs plane-plus : de quoi afficher la tâche sans autre appel
        "name": issue.name,
        "sequence_id": issue.sequence_id,
        "project_identifier": issue.project.identifier,
        "state_id": str(issue.state_id) if issue.state_id else None,
        "state_group": issue.state.group if issue.state_id else None,
    }


def _user(user):
    if user is None:
        return None
    return {"id": str(user.id), "display_name": user.display_name}


def update_payload(update, user):
    return {
        "id": str(update.id),
        "project": str(update.project_id),
        "cycle": str(update.cycle_id) if update.cycle_id else None,
        "cycle_name": update.cycle.name if update.cycle_id else None,
        "module": str(update.module_id) if update.module_id else None,
        "module_name": update.module.name if update.module_id else None,
        "status": update.status,
        "description": update.description,
        "created_by": _user(update.created_by),
        "created_at": _iso(update.created_at),
        "edited_at": _iso(update.edited_at),
        "comment_count": getattr(update, "comment_count", None),
        "can_edit": services.can_edit_update(user, update),
        "can_delete": services.can_delete(user, update, update.project_id),
    }


def comment_payload(comment, user, project_id):
    return {
        "id": str(comment.id),
        "update": str(comment.update_id),
        "description": comment.description,
        "created_by": _user(comment.created_by),
        "created_at": _iso(comment.created_at),
        "can_delete": services.can_delete(user, comment, project_id),
    }


def cycle_summary(cycle, is_current):
    if cycle is None:
        return None
    return {
        "id": str(cycle.id),
        "name": cycle.name,
        "start_date": _iso(cycle.start_date),
        "end_date": _iso(cycle.end_date),
        "is_current": is_current,
        "progress": services.progress(services.cycle_issues(cycle)),
    }
