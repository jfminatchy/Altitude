# SPDX-License-Identifier: AGPL-3.0-only
"""Sources du flux d'événements : signaux Django sur les modèles de Plane, sans toucher à son code.

1. pre_save / post_save / post_delete sur les objets suivis (tâches, commentaires, cycles, modules, pages,
   projets, membres, webhooks, jetons d'API) : création, modification (avant / après des seuls champs
   modifiés), archivage, suppression (Plane supprime « en douceur » : deleted_at renseigné).
2. Fin de la tâche Celery `issue_activity` de Plane : responsables, libellés, cycles et modules d'une tâche.
   Plane les modifie sans enregistrer la tâche et écrit son activité en bulk_create (aucun signal) :
   on relit les lignes d'activité qu'elle vient d'écrire.
3. Connexions et déconnexions (user_logged_in / user_logged_out de Django, appelés par Plane).

Limite : les modifications faites par QuerySet.update() ou bulk_update() (sans signal) ne sont pas vues,
sauf quand Plane écrit leur activité (cas des responsables, libellés, cycles, modules).
"""

import inspect
import logging
from dataclasses import dataclass, field
from typing import Any, Callable

from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.db.models.signals import post_delete, post_save, pre_save
from django.utils import timezone

from .flow import emit

logger = logging.getLogger("plane.plus.events")

TEXT_LIMIT = 500
ROLES = {20: "admin", 15: "member", 5: "guest"}


def _short(text) -> str:
    text = (text or "").strip()
    return text if len(text) <= TEXT_LIMIT else text[: TEXT_LIMIT - 1] + "…"


def issue_identifier(issue) -> str:
    try:
        return f"{issue.project.identifier}-{issue.sequence_id}"
    except Exception:
        return ""


def issue_display(issue) -> str:
    ident = issue_identifier(issue)
    return f"{ident} {issue.name}".strip()


@dataclass
class Spec:
    """Ce qu'on suit d'un modèle de Plane."""

    prefix: str
    fields: tuple[str, ...]
    category: str = "project"
    update_category: str | None = None
    target_type: str = ""
    display: Callable[[Any], str] = lambda obj: getattr(obj, "name", "") or ""
    project_id: Callable[[Any], Any] = lambda obj: getattr(obj, "project_id", None)
    workspace_id: Callable[[Any], Any] = lambda obj: getattr(obj, "workspace_id", None)
    metadata: Callable[[Any], dict] = lambda obj: {}
    # Champs longs : on ne garde qu'un extrait (clé renommée dans le journal).
    texts: dict[str, str] = field(default_factory=dict)
    # Champs dont on enregistre aussi le libellé lisible (ex. state_id -> nom de l'état).
    labels: dict[str, Callable[[Any], str]] = field(default_factory=dict)


def _state_name(state_id):
    from plane.db.models import State

    return State.all_state_objects.filter(pk=state_id).values_list("name", flat=True).first() or ""


def _issue_name(issue_id):
    from plane.db.models import Issue

    row = Issue.all_objects.filter(pk=issue_id).values("project__identifier", "sequence_id", "name").first()
    return f"{row['project__identifier']}-{row['sequence_id']} {row['name']}" if row else ""


def _user_name(user_id):
    from plane.db.models import User

    return User.objects.filter(pk=user_id).values_list("display_name", flat=True).first() or ""


def _point_name(point_id):
    from plane.db.models import EstimatePoint

    return EstimatePoint.objects.filter(pk=point_id).values_list("value", flat=True).first() or ""


def _page_project_id(page):
    from plane.db.models import ProjectPage

    return ProjectPage.objects.filter(page_id=page.id).values_list("project_id", flat=True).first()


def _issue_meta(issue):
    return {"work_item_id": str(issue.id), "identifier": issue_identifier(issue)}


SPECS: dict[str, Spec] = {}


def _build_specs():
    from plane.db.models import Cycle, Issue, IssueComment, Module, Page, Project, Webhook

    return {
        Issue: Spec(
            prefix="work_item",
            target_type="work_item",
            fields=(
                "name",
                "state_id",
                "priority",
                "start_date",
                "target_date",
                "parent_id",
                "estimate_point_id",
                "type_id",
                "description_stripped",
                "is_draft",
                "archived_at",
                "deleted_at",
            ),
            display=issue_display,
            metadata=_issue_meta,
            texts={"description_stripped": "description"},
            labels={"state_id": _state_name, "parent_id": _issue_name, "estimate_point_id": _point_name},
        ),
        IssueComment: Spec(
            prefix="comment",
            target_type="work_item_comment",
            fields=("comment_stripped", "deleted_at"),
            display=lambda c: issue_display(c.issue),
            metadata=lambda c: {**_issue_meta(c.issue), "comment_id": str(c.id)},
            texts={"comment_stripped": "comment"},
        ),
        Cycle: Spec(
            prefix="cycle",
            target_type="cycle",
            fields=("name", "start_date", "end_date", "owned_by_id", "archived_at", "deleted_at"),
            labels={"owned_by_id": _user_name},
        ),
        Module: Spec(
            prefix="module",
            target_type="module",
            fields=("name", "status", "start_date", "target_date", "lead_id", "archived_at", "deleted_at"),
            labels={"lead_id": _user_name},
        ),
        Page: Spec(
            prefix="page",
            target_type="page",
            fields=("name", "access", "parent_id", "is_locked", "archived_at", "deleted_at"),
            project_id=_page_project_id,
        ),
        Project: Spec(
            prefix="project",
            target_type="project",
            update_category="settings",
            fields=(
                "name",
                "identifier",
                "network",
                "module_view",
                "cycle_view",
                "issue_views_view",
                "page_view",
                "intake_view",
                "is_time_tracking_enabled",
                "guest_view_all_features",
                "archive_in",
                "close_in",
                "default_assignee_id",
                "project_lead_id",
                "default_state_id",
                "estimate_id",
                "timezone",
                "archived_at",
                "deleted_at",
            ),
            project_id=lambda p: p.id,
            labels={"default_assignee_id": _user_name, "project_lead_id": _user_name, "default_state_id": _state_name},
        ),
        Webhook: Spec(
            prefix="webhook",
            target_type="webhook",
            category="webhook",
            fields=("url", "is_active", "project", "issue", "module", "cycle", "issue_comment", "deleted_at"),
            display=lambda w: w.url,
            project_id=lambda w: None,
        ),
    }


def _values(instance, spec: Spec) -> dict:
    return {name: getattr(instance, name, None) for name in spec.fields}


def _concerned(spec: Spec, update_fields) -> bool:
    """save(update_fields=[...]) qui ne touche aucun champ suivi : rien à faire (ex. updated_at seul)."""
    if not update_fields:
        return True
    names = set(update_fields)
    return any(name in names or name.removesuffix("_id") in names for name in spec.fields)


def _on_pre_save(sender, instance, raw=False, update_fields=None, **kwargs):
    spec = SPECS.get(sender)
    if spec is None or raw:
        return
    instance._plus_events_old = None
    instance._plus_events_skip = not _concerned(spec, update_fields)
    if instance._state.adding or instance.pk is None or instance._plus_events_skip:
        return
    try:
        instance._plus_events_old = sender._base_manager.filter(pk=instance.pk).values(*spec.fields).first()
    except Exception:
        logger.exception("Lecture de l'état précédent de %s %s", sender.__name__, instance.pk)


def _readable(spec: Spec, key: str) -> str:
    return spec.texts.get(key, key)


def _shape(spec: Spec, values: dict) -> dict:
    out = {}
    for key, value in values.items():
        out[_readable(spec, key)] = _short(value) if key in spec.texts else value
    return out


def _display_labels(spec: Spec, old: dict, new: dict) -> dict:
    labels = {}
    for key, resolver in spec.labels.items():
        if key not in old and key not in new:
            continue
        try:
            labels[key] = {
                "old": resolver(old[key]) if old.get(key) else "",
                "new": resolver(new[key]) if new.get(key) else "",
            }
        except Exception:
            logger.exception("Libellé de %s", key)
    return labels


def _emit_for(spec: Spec, instance, event_name, *, old=None, new=None, extra_meta=None, category=None):
    workspace_id = spec.workspace_id(instance)
    if workspace_id is None:
        return None
    meta = dict(spec.metadata(instance))
    if extra_meta:
        meta.update(extra_meta)
    if (old or new) and spec.labels:
        labels = _display_labels(spec, old or {}, new or {})
        if labels:
            meta["display"] = labels
    return emit(
        workspace_id=workspace_id,
        project_id=spec.project_id(instance),
        event_name=event_name,
        category=category or spec.category,
        target_type=spec.target_type,
        target_id=instance.pk,
        target_display_name=spec.display(instance),
        old_value=_shape(spec, old) if old else None,
        new_value=_shape(spec, new) if new else None,
        metadata=meta,
    )


def _on_post_save(sender, instance, created=False, raw=False, **kwargs):
    spec = SPECS.get(sender)
    if spec is None or raw or getattr(instance, "_plus_events_skip", False):
        return
    try:
        current = _values(instance, spec)
        if created:
            new = {k: v for k, v in current.items() if v not in (None, "", False) and k != "deleted_at"}
            _emit_for(spec, instance, f"{spec.prefix}.created", new=new)
            return
        old = getattr(instance, "_plus_events_old", None)
        if old is None:
            return
        changed = [k for k in spec.fields if str(old.get(k)) != str(current.get(k))]
        if not changed:
            return
        before = {k: old.get(k) for k in changed}
        after = {k: current.get(k) for k in changed}
        if "deleted_at" in changed:
            name = "deleted" if current.get("deleted_at") else "restored"
            _emit_for(spec, instance, f"{spec.prefix}.{name}")
            return
        if "archived_at" in changed:
            name = "archived" if current.get("archived_at") else "unarchived"
            _emit_for(spec, instance, f"{spec.prefix}.{name}")
            changed.remove("archived_at")
            before.pop("archived_at")
            after.pop("archived_at")
            if not changed:
                return
        _emit_for(
            spec,
            instance,
            f"{spec.prefix}.updated",
            old=before,
            new=after,
            extra_meta={"changed_fields": [_readable(spec, k) for k in changed]},
            category=spec.update_category,
        )
    except Exception:
        logger.exception("Événement %s %s", sender.__name__, instance.pk)


def _on_post_delete(sender, instance, **kwargs):
    spec = SPECS.get(sender)
    if spec is None:
        return
    try:
        _emit_for(spec, instance, f"{spec.prefix}.deleted")
    except Exception:
        logger.exception("Suppression de %s %s", sender.__name__, instance.pk)


# --- Membres : ajout, changement de rôle, retrait -----------------------------------------


def _member_pre_save(sender, instance, raw=False, **kwargs):
    instance._plus_events_old = None
    if raw or instance._state.adding or instance.pk is None:
        return
    instance._plus_events_old = sender._base_manager.filter(pk=instance.pk).values("role", "is_active").first()


def _member_post_save(sender, instance, created=False, raw=False, **kwargs):
    if raw:
        return
    try:
        from plane.db.models import ProjectMember

        is_project = sender is ProjectMember
        prefix = "project_member" if is_project else "member"
        member = instance.member
        base = {
            "workspace_id": instance.workspace_id,
            "project_id": instance.project_id if is_project else None,
            "target_type": "user",
            "target_id": instance.member_id,
            "target_display_name": member.display_name if member else "",
            "metadata": {"email": member.email if member else "", "is_bot": bool(member and member.is_bot)},
        }
        if member is not None and member.is_bot:
            return
        role = {"role": ROLES.get(instance.role, instance.role)}
        if created:
            if instance.is_active:
                emit(event_name=f"{prefix}.added", category="member", new_value=role, **base)
            return
        old = getattr(instance, "_plus_events_old", None)
        if not old:
            return
        if old["is_active"] and not instance.is_active:
            emit(event_name=f"{prefix}.removed", category="member", old_value=role, **base)
        elif not old["is_active"] and instance.is_active:
            emit(event_name=f"{prefix}.added", category="member", new_value=role, **base)
        elif old["role"] != instance.role:
            emit(
                event_name=f"{prefix}.role_changed",
                category="role",
                old_value={"role": ROLES.get(old["role"], old["role"])},
                new_value=role,
                **base,
            )
    except Exception:
        logger.exception("Événement de membre %s", instance.pk)


# --- Jetons d'API -------------------------------------------------------------------------


def _user_workspace_ids(user_id):
    from plane.db.models import WorkspaceMember

    return list(
        WorkspaceMember.objects.filter(member_id=user_id, is_active=True).values_list("workspace_id", flat=True)
    )


def _token_pre_save(sender, instance, raw=False, **kwargs):
    instance._plus_events_old = None
    if not raw and not instance._state.adding and instance.pk:
        instance._plus_events_old = (
            sender._base_manager.filter(pk=instance.pk).values("is_active", "deleted_at").first()
        )


def _token_post_save(sender, instance, created=False, raw=False, **kwargs):
    if raw:
        return
    try:
        if instance.user_id is None or getattr(instance.user, "is_bot", False):
            return
        old = getattr(instance, "_plus_events_old", None)
        if created:
            name = "api_token.created"
        elif old and (old["is_active"] and not instance.is_active or not old["deleted_at"] and instance.deleted_at):
            name = "api_token.revoked"
        else:
            return
        workspaces = [instance.workspace_id] if instance.workspace_id else _user_workspace_ids(instance.user_id)
        for workspace_id in workspaces:
            emit(
                workspace_id=workspace_id,
                event_name=name,
                category="security",
                target_type="api_token",
                target_id=instance.pk,
                target_display_name=instance.label or "",
                metadata={"owner_id": str(instance.user_id), "expired_at": instance.expired_at},
            )
    except Exception:
        logger.exception("Événement de jeton d'API %s", instance.pk)


# --- Connexions ---------------------------------------------------------------------------


def _on_login(sender, request, user, **kwargs):
    _session_event("user.login", request, user)


def _on_logout(sender, request, user, **kwargs):
    _session_event("user.logout", request, user)


def _session_event(name, request, user):
    if user is None or getattr(user, "is_bot", False):
        return
    try:
        medium = getattr(user, "last_login_medium", "") or ""
        for workspace_id in _user_workspace_ids(user.id):
            emit(
                workspace_id=workspace_id,
                event_name=name,
                category="auth",
                source="auth",
                actor=user,
                target_type="user",
                target_id=user.id,
                target_display_name=user.display_name or "",
                metadata={"medium": medium} if name == "user.login" and medium else {},
            )
    except Exception:
        logger.exception("Événement de session")


# --- Fin de la tâche d'activité de Plane --------------------------------------------------

ACTIVITY_TASK = "plane.bgtasks.issue_activities_task.issue_activity"
ACTIVITY_FIELDS = ("assignees", "labels", "cycles", "modules")
_started: dict[str, Any] = {}


def _activity_args(task, args, kwargs) -> dict:
    try:
        return dict(inspect.signature(task.run).bind_partial(*(args or ()), **(kwargs or {})).arguments)
    except (TypeError, ValueError):
        return dict(kwargs or {})


def _on_task_prerun(sender=None, task_id=None, task=None, **extra):
    if getattr(task, "name", None) == ACTIVITY_TASK:
        _started[task_id] = timezone.now()


def _on_task_postrun(sender=None, task_id=None, task=None, args=None, kwargs=None, **extra):
    if getattr(task, "name", None) != ACTIVITY_TASK:
        return
    since = _started.pop(task_id, None)
    params = _activity_args(task, args, kwargs)
    if since is None or not params.get("project_id"):
        return
    record_issue_activities(params["project_id"], params.get("actor_id"), since)


def record_issue_activities(project_id, actor_id, since) -> int:
    """Événements des lignes d'activité écrites depuis `since` (responsables, libellés, cycles, modules)."""
    from plane.db.models import IssueActivity

    count = 0
    rows = (
        IssueActivity.objects.filter(project_id=project_id, created_at__gte=since, field__in=ACTIVITY_FIELDS)
        .select_related("issue", "issue__project", "actor")
        .order_by("created_at")
    )
    if actor_id:
        rows = rows.filter(actor_id=actor_id)
    for activity in rows:
        try:
            count += bool(_activity_event(activity))
        except Exception:
            logger.exception("Activité %s", activity.id)
    return count


ACTIVITY_EVENTS = {
    "assignees": ("assignee", "assignee_id"),
    "labels": ("label", "label_id"),
    "cycles": ("cycle", "cycle_id"),
    "modules": ("module", "module_id"),
}


def _activity_event(activity):
    issue = activity.issue
    if issue is None:
        return None
    noun, key = ACTIVITY_EVENTS[activity.field]
    added = activity.new_identifier is not None
    removed = activity.old_identifier is not None
    if activity.verb == "deleted":
        added = False
    if added and removed:
        name = f"work_item.{noun}_changed"
    elif added:
        name = f"work_item.{noun}_added"
    elif removed:
        name = f"work_item.{noun}_removed"
    else:
        return None
    old = {key: activity.old_identifier, "name": activity.old_value} if removed else None
    new = {key: activity.new_identifier, "name": activity.new_value} if added else None
    return emit(
        workspace_id=activity.workspace_id,
        project_id=activity.project_id,
        event_name=name,
        category="project",
        target_type="work_item",
        target_id=issue.id,
        target_display_name=issue_display(issue),
        old_value=old,
        new_value=new,
        metadata=_issue_meta(issue),
        actor=activity.actor,
        source="system" if activity.actor is None or activity.actor.is_bot else "platform",
        source_key=f"issue_activity:{activity.id}",
    )


def connect():
    """Branche tous les signaux (appelé par EventsConfig.ready)."""
    from celery.signals import task_postrun, task_prerun

    from plane.db.models import APIToken, ProjectMember, WorkspaceMember

    SPECS.update(_build_specs())
    for model in SPECS:
        uid = f"plus_events_{model.__name__}"
        pre_save.connect(_on_pre_save, sender=model, dispatch_uid=f"{uid}_pre")
        post_save.connect(_on_post_save, sender=model, dispatch_uid=f"{uid}_post")
        post_delete.connect(_on_post_delete, sender=model, dispatch_uid=f"{uid}_delete")
    for model in (WorkspaceMember, ProjectMember):
        uid = f"plus_events_{model.__name__}"
        pre_save.connect(_member_pre_save, sender=model, dispatch_uid=f"{uid}_pre")
        post_save.connect(_member_post_save, sender=model, dispatch_uid=f"{uid}_post")
    pre_save.connect(_token_pre_save, sender=APIToken, dispatch_uid="plus_events_token_pre")
    post_save.connect(_token_post_save, sender=APIToken, dispatch_uid="plus_events_token_post")
    user_logged_in.connect(_on_login, dispatch_uid="plus_events_login")
    user_logged_out.connect(_on_logout, dispatch_uid="plus_events_logout")
    task_prerun.connect(_on_task_prerun, weak=False, dispatch_uid="plus_events_task_prerun")
    task_postrun.connect(_on_task_postrun, weak=False, dispatch_uid="plus_events_task_postrun")
