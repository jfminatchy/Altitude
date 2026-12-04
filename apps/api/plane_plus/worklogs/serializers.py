# SPDX-License-Identifier: AGPL-3.0-only
"""Formats de réponse d'une saisie de temps.

- `plus_worklog` : routes api/plus/worklogs/ (front et MCP), avec le nom de la personne et les droits.
- `v1_worklog` : format WorkItemWorkLog du SDK plane-sdk (api/v1, outil MCP officiel `work_log`).
- `v2_worklog` : format WorkItemWorklog du SDK (api/v2).
Les trois portent aussi `date` (jour du temps passé) et l'identifiant de la tâche.
"""

from . import services


def _iso(value):
    return value.isoformat() if value else None


def _id(value):
    return str(value) if value else None


def v1_worklog(log) -> dict:
    return {
        "id": str(log.id),
        "created_at": _iso(log.created_at),
        "updated_at": _iso(log.updated_at),
        "description": log.description,
        "duration": log.duration,
        "created_by": _id(log.created_by_id),
        "updated_by": _id(log.updated_by_id),
        "project_id": str(log.project_id),
        "workspace_id": str(log.workspace_id),
        "logged_by": str(log.logged_by_id),
        "issue_id": str(log.issue_id),
        "date": log.date.isoformat(),
    }


V2_FIELDS = (
    "id",
    "created_at",
    "created_by_id",
    "description",
    "duration",
    "logged_by_id",
    "updated_at",
    "work_item_id",
    "date",
    "project_id",
)


def v2_worklog(log, fields=None) -> dict:
    data = {
        "id": str(log.id),
        "created_at": _iso(log.created_at),
        "created_by_id": _id(log.created_by_id),
        "description": log.description,
        "duration": log.duration,
        "logged_by_id": str(log.logged_by_id),
        "updated_at": _iso(log.updated_at),
        "work_item_id": str(log.issue_id),
        "date": log.date.isoformat(),
        "project_id": str(log.project_id),
    }
    if fields and "all" not in fields:
        data = {k: v for k, v in data.items() if k in fields or k == "id"}
    return data


def plus_worklog(log, viewer_id, is_admin: bool, locked_weeks: set) -> dict:
    """`locked_weeks` : couples (personne, lundi) des semaines soumises ou validées du projet."""
    data = v1_worklog(log)
    locked = (log.logged_by_id, services.week_start(log.date)) in locked_weeks
    data.update(
        {
            "logged_by_name": services.user_label(log.logged_by),
            "locked": locked,
            "can_edit": not locked and (is_admin or log.logged_by_id == viewer_id),
        }
    )
    return data
