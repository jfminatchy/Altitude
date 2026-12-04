# SPDX-License-Identifier: AGPL-3.0-only
"""Règles métier du lot 4. Les vues ne font qu'appeler ces fonctions.

Refus métier : PilotageError (400) ou PilotageNotFound (404), message en français.
"""

import re
import uuid
from datetime import date

from django.db import transaction
from django.db.models import Count, Max
from django.utils import timezone

from plane.db.models import Cycle, Intake, Issue, IssueAssignee, Module, ProjectMember

from .models import (
    STATE_GROUPS,
    UPDATE_STATUSES,
    Milestone,
    MilestoneWorkItem,
    ProjectPilotage,
    ProjectState,
    StatusUpdate,
    UpdateComment,
)

ISSUE_GROUPS = ("backlog", "unstarted", "started", "completed", "cancelled")
GROUP_KEYS = {key for key, _ in STATE_GROUPS}
STATUS_KEYS = {key for key, _ in UPDATE_STATUSES}
PROJECT_ADMIN = 20

# États créés à la première consultation d'un espace (personnalisables ensuite).
DEFAULT_STATES = (
    ("Planifié", "planned", "#60a5fa", False),
    ("En cours", "started", "#f59e0b", True),
    ("En pause", "paused", "#a3a3a3", False),
    ("Terminé", "completed", "#22c55e", False),
    ("Annulé", "cancelled", "#ef4444", False),
)


class PilotageError(Exception):
    """Action refusée : le message est renvoyé tel quel à l'utilisateur (400)."""


class PilotageNotFound(PilotageError):
    """Objet introuvable (404)."""


# --- Outils --------------------------------------------------------------------------------


def parse_date(value, label="La date"):
    """None, "" ou "AAAA-MM-JJ" (une date-heure ISO est tronquée au jour)."""
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        raise PilotageError(f"{label} doit être au format AAAA-MM-JJ.") from None


def parse_uuid(value, label="Identifiant"):
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        raise PilotageError(f"{label} invalide : « {value} ».") from None


def _text(data, key, label, required=True, max_length=None):
    value = data.get(key)
    value = "" if value is None else str(value).strip()
    if required and not value:
        raise PilotageError(f"{label} ne peut pas être vide.")
    if max_length and len(value) > max_length:
        raise PilotageError(f"{label} ne doit pas dépasser {max_length} caractères.")
    return value


def is_project_admin(user, project_id):
    return ProjectMember.objects.filter(project_id=project_id, member=user, role=PROJECT_ADMIN, is_active=True).exists()


def _with_percent(counts):
    total = sum(counts[g] for g in ISSUE_GROUPS)
    useful = total - counts["cancelled"]
    counts["total"] = total
    counts["percent"] = round(100 * counts["completed"] / useful) if useful else (100 if total else 0)
    return counts


def progress(issues):
    """Nombre de tâches par groupe d'état, total et pourcentage terminé (tâches annulées exclues)."""
    counts = dict.fromkeys(ISSUE_GROUPS, 0)
    for row in issues.order_by().values("state__group").annotate(n=Count("id", distinct=True)):
        if row["state__group"] in counts:
            counts[row["state__group"]] = row["n"]
    return _with_percent(counts)


def project_issues(project_id):
    return Issue.issue_objects.filter(project_id=project_id)


def cycle_issues(cycle):
    return Issue.issue_objects.filter(issue_cycle__cycle_id=cycle.id, issue_cycle__deleted_at__isnull=True)


def module_issues(module):
    return Issue.issue_objects.filter(issue_module__module_id=module.id, issue_module__deleted_at__isnull=True)


# --- 1.15 États de projet -----------------------------------------------------------------


def workspace_states(workspace_id):
    """États de l'espace ; les cinq états par défaut sont créés à la première consultation."""
    if not ProjectState.objects.filter(workspace_id=workspace_id).exists():
        with transaction.atomic():
            for i, (name, group, color, default) in enumerate(DEFAULT_STATES):
                ProjectState.objects.get_or_create(
                    workspace_id=workspace_id,
                    name=name,
                    defaults={"group": group, "color": color, "default": default, "sequence": (i + 1) * 1000},
                )
    return ProjectState.objects.filter(workspace_id=workspace_id)


def default_state(workspace_id):
    states = workspace_states(workspace_id)
    return states.filter(default=True).first() or states.first()


def _state_fields(data, state=None):
    fields = {}
    if state is None or "name" in data:
        fields["name"] = _text(data, "name", "Le nom de l'état", max_length=100)
    if data.get("color") not in (None, ""):
        color = str(data["color"]).strip()
        if not re.fullmatch(r"#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?", color):
            raise PilotageError("La couleur doit être au format #RRVVBB.")
        fields["color"] = color
    if data.get("group") not in (None, ""):
        if data["group"] not in GROUP_KEYS:
            raise PilotageError("Groupe inconnu : choisissez planned, started, paused, completed ou cancelled.")
        fields["group"] = data["group"]
    if "description" in data:
        fields["description"] = _text(data, "description", "La description", required=False)
    if data.get("sequence") is not None:
        try:
            fields["sequence"] = float(data["sequence"])
        except (TypeError, ValueError):
            raise PilotageError("La position (sequence) doit être un nombre.") from None
    return fields


def _check_unique_name(workspace_id, name, exclude_id=None):
    qs = ProjectState.objects.filter(workspace_id=workspace_id, name__iexact=name)
    if exclude_id:
        qs = qs.exclude(id=exclude_id)
    if qs.exists():
        raise PilotageError(f"Un état « {name} » existe déjà dans cet espace.")


@transaction.atomic
def create_state(workspace_id, data):
    workspace_states(workspace_id)
    fields = _state_fields(data)
    _check_unique_name(workspace_id, fields["name"])
    if "sequence" not in fields:
        last = ProjectState.objects.filter(workspace_id=workspace_id).aggregate(m=Max("sequence"))["m"] or 0
        fields["sequence"] = last + 1000
    state = ProjectState.objects.create(workspace_id=workspace_id, **fields)
    if data.get("default") is True:
        make_default(state)
    return state


@transaction.atomic
def update_state(state, data):
    if data.get("default") is False and state.default:
        raise PilotageError("Choisissez un autre état par défaut au lieu de retirer celui-ci.")
    fields = _state_fields(data, state)
    if "name" in fields:
        _check_unique_name(state.workspace_id, fields["name"], exclude_id=state.id)
    for key, value in fields.items():
        setattr(state, key, value)
    state.save()
    if data.get("default") is True:
        make_default(state)
    return state


def make_default(state):
    ProjectState.objects.filter(workspace_id=state.workspace_id).exclude(id=state.id).update(default=False)
    if not state.default:
        state.default = True
        state.save(update_fields=["default", "updated_at"])


@transaction.atomic
def delete_state(state):
    """Les projets qui étaient dans cet état reprennent l'état par défaut."""
    if state.default:
        raise PilotageError(
            "L'état par défaut ne peut pas être supprimé : choisissez d'abord un autre état par défaut."
        )
    state.delete()


# --- Projet : état, dates, réglages --------------------------------------------------------


def pilotage_of(project):
    found = ProjectPilotage.objects.filter(project_id=project.id).select_related("state").first()
    return found or ProjectPilotage(project=project)


def effective_state(pilotage, workspace_id, default=None):
    return pilotage.state or default or default_state(workspace_id)


@transaction.atomic
def update_pilotage(project, data):
    pilotage = pilotage_of(project)
    if "state_id" in data:
        state_id = data.get("state_id")
        if state_id in (None, ""):
            pilotage.state = None
        else:
            state = ProjectState.objects.filter(
                workspace_id=project.workspace_id, id=parse_uuid(state_id, "État")
            ).first()
            if state is None:
                raise PilotageError("Cet état n'existe pas dans l'espace de travail.")
            pilotage.state = state
    if "start_date" in data:
        pilotage.start_date = parse_date(data.get("start_date"), "La date de début")
    if "target_date" in data:
        pilotage.target_date = parse_date(data.get("target_date"), "La date cible")
    if pilotage.start_date and pilotage.target_date and pilotage.start_date > pilotage.target_date:
        raise PilotageError("La date de début doit précéder la date cible.")
    if "updates_enabled" in data:
        pilotage.updates_enabled = bool(data["updates_enabled"])
    pilotage.save()
    return pilotage


# Fonctionnalités d'un projet au format du SDK (ProjectFeature) : celles de Plane, plus project_updates.
PLANE_FEATURES = {
    "cycles": "cycle_view",
    "modules": "module_view",
    "views": "issue_views_view",
    "pages": "page_view",
    "intakes": "intake_view",
}
UNAVAILABLE_FEATURES = ("epics", "work_item_types", "workflows", "parallel_cycles")


def features(project):
    data = {key: getattr(project, field) for key, field in PLANE_FEATURES.items()}
    data.update(dict.fromkeys(UNAVAILABLE_FEATURES, False))
    data["project_updates"] = pilotage_of(project).updates_enabled
    return data


@transaction.atomic
def update_features(project, data):
    for key in UNAVAILABLE_FEATURES:
        if data.get(key):
            raise PilotageError(f"La fonctionnalité « {key} » n'existe pas dans plane-plus.")
    if project.archived_at:
        raise PilotageError("Un projet archivé ne peut pas être modifié.")
    changed = []
    for key, field in PLANE_FEATURES.items():
        if data.get(key) is not None:
            setattr(project, field, bool(data[key]))
            changed.append(field)
    if changed:
        project.save(update_fields=changed)
    # Comme Plane quand on active l'intake : il faut une boîte de réception par défaut.
    if project.intake_view and not Intake.objects.filter(project=project, is_default=True).exists():
        Intake.objects.create(name=f"{project.name} Intake", project=project, is_default=True)
    if data.get("project_updates") is not None:
        update_pilotage(project, {"updates_enabled": data["project_updates"]})
    return features(project)


# --- 1.17 Jalons ---------------------------------------------------------------------------


def _milestone_fields(data, creating):
    fields = {}
    if creating or "title" in data:
        fields["title"] = _text(data, "title", "Le titre du jalon", max_length=255)
    if "target_date" in data:
        fields["target_date"] = parse_date(data.get("target_date"), "La date cible")
    if "description" in data:
        fields["description"] = _text(data, "description", "La description", required=False)
    for key in ("external_source", "external_id"):
        if key in data:
            fields[key] = _text(data, key, key, required=False, max_length=255) or None
    return fields


def create_milestone(user, project, data):
    return Milestone.objects.create(
        workspace_id=project.workspace_id, project=project, created_by=user, **_milestone_fields(data, True)
    )


def update_milestone(milestone, data):
    for key, value in _milestone_fields(data, False).items():
        setattr(milestone, key, value)
    milestone.save()
    return milestone


def milestones_progress(milestone_ids):
    """{milestone_id: avancement} en une requête."""
    result = {mid: dict.fromkeys(ISSUE_GROUPS, 0) for mid in milestone_ids}
    rows = (
        Issue.issue_objects.filter(plus_milestone_link__milestone_id__in=milestone_ids)
        .order_by()
        .values("plus_milestone_link__milestone_id", "state__group")
        .annotate(n=Count("id"))
    )
    for row in rows:
        counts = result.get(row["plus_milestone_link__milestone_id"])
        if counts is not None and row["state__group"] in counts:
            counts[row["state__group"]] = row["n"]
    return {mid: _with_percent(counts) for mid, counts in result.items()}


def _issue_ids(project, ids):
    if not isinstance(ids, list) or not ids:
        raise PilotageError('Donnez la liste des tâches : {"issues": ["<id>", …]}.')
    wanted = {parse_uuid(i, "Tâche") for i in ids}
    found = set(
        Issue.objects.filter(project_id=project.id, id__in=wanted, deleted_at__isnull=True).values_list("id", flat=True)
    )
    missing = wanted - found
    if missing:
        raise PilotageError("Tâches introuvables dans ce projet : " + ", ".join(sorted(str(m) for m in missing)))
    return found


@transaction.atomic
def add_work_items(milestone, ids):
    """Rattache les tâches au jalon ; une tâche déjà rattachée à un autre jalon y est déplacée."""
    issue_ids = _issue_ids(milestone.project, ids)
    for issue_id in issue_ids:
        MilestoneWorkItem.objects.update_or_create(issue_id=issue_id, defaults={"milestone": milestone})
    return issue_ids


def remove_work_items(milestone, ids):
    issue_ids = _issue_ids(milestone.project, ids)
    MilestoneWorkItem.objects.filter(milestone=milestone, issue_id__in=issue_ids).delete()
    return issue_ids


def is_overdue(milestone, counts, today=None):
    today = today or timezone.now().date()
    return bool(milestone.target_date and milestone.target_date < today and counts["percent"] < 100)


# --- 1.16 Mises à jour -------------------------------------------------------------------


def create_update(user, project, data):
    if not pilotage_of(project).updates_enabled:
        raise PilotageError("Les mises à jour sont désactivées pour ce projet.")
    status_ = data.get("status")
    if status_ not in STATUS_KEYS:
        raise PilotageError("Statut inconnu : choisissez on_track (en bonne voie), at_risk (à risque) ou off_track.")
    description = _text(data, "description", "Le texte de la mise à jour")
    cycle = module = None
    if data.get("cycle_id") and data.get("module_id"):
        raise PilotageError("Une mise à jour porte sur un cycle ou sur un module, pas les deux.")
    if data.get("cycle_id"):
        cycle = Cycle.objects.filter(project_id=project.id, id=parse_uuid(data["cycle_id"], "Cycle")).first()
        if cycle is None:
            raise PilotageError("Ce cycle n'existe pas dans le projet.")
    if data.get("module_id"):
        module = Module.objects.filter(project_id=project.id, id=parse_uuid(data["module_id"], "Module")).first()
        if module is None:
            raise PilotageError("Ce module n'existe pas dans le projet.")
    return StatusUpdate.objects.create(
        workspace_id=project.workspace_id,
        project=project,
        cycle=cycle,
        module=module,
        status=status_,
        description=description,
        created_by=user,
    )


def can_edit_update(user, update):
    return update.created_by_id == user.id


def can_delete(user, obj, project_id):
    return obj.created_by_id == user.id or is_project_admin(user, project_id)


def edit_update(user, update, data):
    if not can_edit_update(user, update):
        raise PilotageError("Seul l'auteur d'une mise à jour peut la modifier.")
    if "status" in data:
        if data["status"] not in STATUS_KEYS:
            raise PilotageError("Statut inconnu : choisissez on_track, at_risk ou off_track.")
        update.status = data["status"]
    if "description" in data:
        update.description = _text(data, "description", "Le texte de la mise à jour")
    update.edited_at = timezone.now()
    update.save()
    return update


def delete_update(user, update):
    if not can_delete(user, update, update.project_id):
        raise PilotageError("Seuls l'auteur et les administrateurs du projet peuvent supprimer une mise à jour.")
    update.delete()


def add_comment(user, update, data):
    return UpdateComment.objects.create(
        update=update, created_by=user, description=_text(data, "description", "Le commentaire")
    )


def delete_comment(user, comment):
    if not can_delete(user, comment, comment.update.project_id):
        raise PilotageError("Seuls l'auteur et les administrateurs du projet peuvent supprimer un commentaire.")
    comment.delete()


def updates_of(project_id, cycle_id=None, module_id=None, scope=None):
    """Mises à jour d'un projet, les plus récentes d'abord.

    cycle_id / module_id : celles de ce cycle ou module ; scope="project" : celles du projet seul ;
    sinon toutes (projet, cycles et modules).
    """
    qs = StatusUpdate.objects.filter(project_id=project_id).select_related("created_by", "cycle", "module")
    if cycle_id:
        qs = qs.filter(cycle_id=parse_uuid(cycle_id, "Cycle"))
    elif module_id:
        qs = qs.filter(module_id=parse_uuid(module_id, "Module"))
    elif scope == "project":
        qs = qs.filter(cycle__isnull=True, module__isnull=True)
    return qs.annotate(comment_count=Count("comments")).order_by("-created_at", "-id")


# --- 1.12 et 1.13 Vues d'ensemble ---------------------------------------------------------


def current_or_next_cycle(project_id, now=None):
    """(cycle, en_cours) : le cycle en cours, sinon le prochain cycle à venir, sinon (None, False)."""
    now = now or timezone.now()
    cycles = Cycle.objects.filter(project_id=project_id, archived_at__isnull=True)
    current = cycles.filter(start_date__lte=now, end_date__gte=now).order_by("start_date").first()
    if current:
        return current, True
    return cycles.filter(start_date__gt=now).order_by("start_date").first(), False


def modules_by_status(project_id):
    rows = (
        Module.objects.filter(project_id=project_id, archived_at__isnull=True)
        .order_by()
        .values("status")
        .annotate(n=Count("id"))
    )
    counts = {row["status"]: row["n"] for row in rows}
    return {"total": sum(counts.values()), "by_status": counts}


def members_of(project_id):
    rows = (
        ProjectMember.objects.filter(project_id=project_id, is_active=True, member__is_bot=False)
        .order_by("-role", "member__display_name")
        .values("member_id", "member__display_name", "role")
    )
    return [{"id": str(r["member_id"]), "display_name": r["member__display_name"], "role": r["role"]} for r in rows]


def progress_by_assignee(issues):
    """Tâches par personne assignée : total et terminées (vue d'ensemble d'un module)."""
    links = IssueAssignee.objects.filter(issue__in=issues, deleted_at__isnull=True)
    people = {}
    rows = (
        links.order_by().values("assignee_id", "assignee__display_name", "issue__state__group").annotate(n=Count("id"))
    )
    for row in rows:
        person = people.setdefault(
            row["assignee_id"],
            {"id": str(row["assignee_id"]), "display_name": row["assignee__display_name"], "total": 0, "completed": 0},
        )
        person["total"] += row["n"]
        if row["issue__state__group"] == "completed":
            person["completed"] += row["n"]
    result = sorted(people.values(), key=lambda p: (-p["total"], p["display_name"] or ""))
    unassigned = issues.exclude(id__in=links.values("issue_id"))
    count = unassigned.count()
    if count:
        done = unassigned.filter(state__group="completed").count()
        result.append({"id": None, "display_name": "Sans responsable", "total": count, "completed": done})
    return result
