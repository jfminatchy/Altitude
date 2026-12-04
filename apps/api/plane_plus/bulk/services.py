# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 5 : opérations sur les tâches.

1.8  Modifications en masse. Chaque tâche est modifiée comme par l'écran de Plane : mêmes contrôles
     (sérialiseur IssueCreateSerializer de Plane, plus des refus explicites là où Plane ignore en
     silence), même trace dans l'activité de la tâche (tâche de fond issue_activity, mêmes types
     d'événements et mêmes données que les vues de Plane), mêmes webhooks (model_activity).
     Les événements partent après validation de la transaction : un lot annulé ne laisse aucune trace.
1.11 Dépendances. Les relations IssueRelation de Plane (« bloqué par », « commence avant »,
     « finit avant ») sont lues pour le Gantt, avec la détection des dépendances non respectées.
"""

import json
import uuid
from dataclasses import dataclass, field
from datetime import date

from django.contrib.postgres.aggregates import ArrayAgg
from django.contrib.postgres.fields import ArrayField
from django.core import serializers as django_serializers
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.db.models import Q, Subquery, OuterRef, UUIDField, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from plane.app.serializers import IssueCreateSerializer, IssueDetailSerializer, IssueRelationSerializer, IssueSerializer
from plane.bgtasks.issue_activities_task import issue_activity
from plane.bgtasks.webhook_task import model_activity
from plane.db.models import (
    Cycle,
    CycleIssue,
    EstimatePoint,
    Issue,
    IssueRelation,
    Label,
    Module,
    ModuleIssue,
    ProjectMember,
    State,
    UserRecentVisit,
    WorkspaceMember,
)
from plane.utils.issue_relation_mapper import get_actual_relation, get_inverse_relation
from plane.utils.serializers import writable_data

ADMIN, MEMBER, GUEST = 20, 15, 5
MAX_ITEMS = 500

LIST_FIELDS = ("assignee_ids", "label_ids", "module_ids")
SCALAR_FIELDS = ("name", "state_id", "priority", "start_date", "target_date", "estimate_point", "parent_id", "cycle_id")
FIELDS = SCALAR_FIELDS + LIST_FIELDS
PRIORITIES = ("urgent", "high", "medium", "low", "none")
ARCHIVABLE_GROUPS = ("completed", "cancelled")

# Dépendances : sens vu depuis une tâche -> type enregistré par Plane (IssueRelation.relation_type)
DEPENDENCY_TYPES = ("blocking", "blocked_by", "start_before", "start_after", "finish_before", "finish_after")
STORED_DEPENDENCIES = ("blocked_by", "start_before", "finish_before")
OTHER_RELATIONS = ("relates_to", "duplicate")
# Prédécesseur et successeur d'une relation enregistrée, et la contrainte de dates qu'elle porte
KINDS = {
    "blocked_by": "finish_to_start",  # issue bloquée par related_issue : related_issue finit, puis issue commence
    "start_before": "start_to_start",  # issue commence avant related_issue
    "finish_before": "finish_to_finish",  # issue finit avant related_issue
}


RELATION_LABELS = {
    "blocked_by": "bloque",
    "start_before": "commence avant",
    "finish_before": "finit avant",
    "relates_to": "liées",
    "duplicate": "doublon",
    "implemented_by": "implémente",
}


class BulkError(Exception):
    """Refus métier, message en français destiné à l'utilisateur."""


class BulkForbidden(BulkError):
    pass


class BulkNotFound(BulkError):
    pass


# --- Droits ---------------------------------------------------------------------------------


def project_role(user_id, project) -> int | None:
    """Rôle effectif dans le projet, comme allow_permission de Plane : un administrateur de l'espace
    membre du projet compte comme administrateur. None si la personne n'est pas membre actif."""
    role = (
        ProjectMember.objects.filter(project_id=project.id, member_id=user_id, is_active=True)
        .values_list("role", flat=True)
        .first()
    )
    if role is None:
        return None
    if WorkspaceMember.objects.filter(
        workspace_id=project.workspace_id, member_id=user_id, role=ADMIN, is_active=True
    ).exists():
        return ADMIN
    return role


def can_delete(user_id, issue, role) -> bool:
    """Supprimer une tâche : administrateur du projet, ou son auteur (règle de Plane)."""
    return role == ADMIN or issue.created_by_id == user_id


# --- Lecture --------------------------------------------------------------------------------


def _annotated(queryset):
    """Mêmes annotations que la vue de modification de Plane (pour l'activité et le front)."""
    return queryset.annotate(
        label_ids=Coalesce(
            ArrayAgg(
                "labels__id",
                distinct=True,
                filter=Q(~Q(labels__id__isnull=True) & Q(label_issue__deleted_at__isnull=True)),
            ),
            Value([], output_field=ArrayField(UUIDField())),
        ),
        assignee_ids=Coalesce(
            ArrayAgg(
                "assignees__id",
                distinct=True,
                filter=Q(
                    ~Q(assignees__id__isnull=True)
                    & Q(assignees__member_project__is_active=True)
                    & Q(issue_assignee__deleted_at__isnull=True)
                ),
            ),
            Value([], output_field=ArrayField(UUIDField())),
        ),
        module_ids=Coalesce(
            ArrayAgg(
                "issue_module__module_id",
                distinct=True,
                filter=Q(
                    ~Q(issue_module__module_id__isnull=True)
                    & Q(issue_module__module__archived_at__isnull=True)
                    & Q(issue_module__deleted_at__isnull=True)
                ),
            ),
            Value([], output_field=ArrayField(UUIDField())),
        ),
        cycle_id=Subquery(
            CycleIssue.objects.filter(issue=OuterRef("id"), deleted_at__isnull=True).values("cycle_id")[:1]
        ),
    )


def as_uuid(value):
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError, AttributeError):
        return None


def _load(project, issue_id, *, archived=False):
    if as_uuid(issue_id) is None:
        return None
    manager = Issue.objects if archived else Issue.issue_objects
    queryset = manager.filter(project_id=project.id, pk=issue_id, deleted_at__isnull=True)
    return _annotated(queryset).select_related("state", "project", "workspace").first()


def find_issue(project, issue_id):
    """Tâche du projet (non archivée), ou BulkNotFound."""
    issue = _load(project, issue_id)
    if issue is None:
        raise BulkNotFound("Tâche introuvable dans ce projet (ou archivée).")
    return issue


def issue_label(issue) -> str:
    return f"{issue.project.identifier}-{issue.sequence_id}"


def issue_state(issue) -> dict:
    """État final d'une tâche, renvoyé au front pour mettre son magasin à jour."""
    return {
        "id": str(issue.id),
        "name": issue.name,
        "state_id": str(issue.state_id) if issue.state_id else None,
        "priority": issue.priority,
        "start_date": issue.start_date.isoformat() if issue.start_date else None,
        "target_date": issue.target_date.isoformat() if issue.target_date else None,
        "estimate_point": str(issue.estimate_point_id) if issue.estimate_point_id else None,
        "parent_id": str(issue.parent_id) if issue.parent_id else None,
        "cycle_id": str(issue.cycle_id) if getattr(issue, "cycle_id", None) else None,
        "assignee_ids": sorted(str(i) for i in issue.assignee_ids),
        "label_ids": sorted(str(i) for i in issue.label_ids),
        "module_ids": sorted(str(i) for i in issue.module_ids),
        "archived_at": issue.archived_at.isoformat() if issue.archived_at else None,
    }


# --- Changements demandés -------------------------------------------------------------------


@dataclass
class Changes:
    """Ce qu'il faut faire sur chaque tâche : valeurs à poser, et ajouts / retraits dans les listes."""

    set: dict = field(default_factory=dict)
    add: dict = field(default_factory=dict)
    remove: dict = field(default_factory=dict)

    def is_empty(self):
        return not (self.set or any(self.add.values()) or any(self.remove.values()))


def _id_list(value, key):
    if value is None:
        return []
    if not isinstance(value, (list, tuple)):
        raise BulkError(f"« {key} » doit être une liste d'identifiants.")
    return [str(v) for v in value if v]


def parse_changes(set_values=None, add=None, remove=None) -> Changes:
    """Valide la forme de la demande (pas encore les valeurs, qui dépendent de chaque tâche)."""
    changes = Changes()
    for name, values in (("set", set_values), ("add", add), ("remove", remove)):
        if values is None:
            continue
        if not isinstance(values, dict):
            raise BulkError(f"« {name} » doit être un objet.")
        for key, value in values.items():
            if key not in FIELDS:
                raise BulkError(f"Propriété inconnue ou non modifiable en masse : « {key} ».")
            if name != "set" and key not in LIST_FIELDS:
                raise BulkError(f"« {name} » ne s'applique qu'aux listes : {', '.join(LIST_FIELDS)}.")
            if key in LIST_FIELDS:
                getattr(changes, name)[key] = _id_list(value, key)
            else:
                changes.set[key] = value
    if changes.is_empty():
        raise BulkError("Aucune modification demandée.")
    return changes


def from_plane_properties(properties) -> Changes:
    """Format du front de Plane (bulk-operation-issues) : les listes s'ajoutent aux valeurs existantes."""
    if not isinstance(properties, dict) or not properties:
        raise BulkError("Aucune modification demandée.")
    set_values = {k: v for k, v in properties.items() if k not in LIST_FIELDS}
    add = {k: v for k, v in properties.items() if k in LIST_FIELDS}
    return parse_changes(set_values, add, None)


def _parse_date(value, key):
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        raise BulkError(f"« {key} » : date invalide, format AAAA-MM-JJ attendu.") from None


def _differs(current, new) -> bool:
    return (str(current) if current is not None else None) != (str(new) if new not in (None, "") else None)


# --- 1.8 Modifications en masse : une tâche -------------------------------------------------


def _check_values(issue, changes: Changes, final_lists):
    """Refus explicites (Plane ignore certaines valeurs en silence : on préfère prévenir)."""
    project_id = issue.project_id
    values = changes.set
    if "name" in values and not str(values["name"] or "").strip():
        raise BulkError("Le titre ne peut pas être vide.")
    if "priority" in values and values["priority"] not in PRIORITIES:
        raise BulkError(f"Priorité inconnue : « {values['priority']} » ({', '.join(PRIORITIES)}).")
    if (
        values.get("state_id") is not None
        and not State.objects.filter(project_id=project_id, pk=values["state_id"]).exists()
    ):
        raise BulkError("Cet état n'appartient pas au projet.")
    if "state_id" in values and values["state_id"] is None:
        raise BulkError("Une tâche a toujours un état.")
    if (
        values.get("estimate_point")
        and not EstimatePoint.objects.filter(project_id=project_id, pk=values["estimate_point"]).exists()
    ):
        raise BulkError("Cette estimation n'appartient pas au projet.")
    start = _parse_date(values["start_date"], "start_date") if "start_date" in values else issue.start_date
    target = _parse_date(values["target_date"], "target_date") if "target_date" in values else issue.target_date
    if start and target and start > target:
        raise BulkError(f"La date de début ({start:%d/%m/%Y}) serait après l'échéance ({target:%d/%m/%Y}).")
    parent_id = values.get("parent_id")
    if parent_id:
        _check_parent(issue, parent_id)
    added = set(final_lists["assignee_ids"]) - {str(i) for i in issue.assignee_ids}
    if added:
        members = set(
            str(m)
            for m in ProjectMember.objects.filter(
                project_id=project_id, member_id__in=added, is_active=True, role__gte=MEMBER
            ).values_list("member_id", flat=True)
        )
        if added - members:
            raise BulkError("Un responsable choisi n'est pas administrateur ou membre du projet.")
    added = set(final_lists["label_ids"]) - {str(i) for i in issue.label_ids}
    if added and Label.objects.filter(project_id=project_id, id__in=added).count() != len(added):
        raise BulkError("Un libellé choisi n'appartient pas au projet.")
    added = set(final_lists["module_ids"]) - {str(i) for i in issue.module_ids}
    if added and Module.objects.filter(project_id=project_id, id__in=added, archived_at__isnull=True).count() != len(
        added
    ):
        raise BulkError("Un module choisi n'appartient pas au projet (ou il est archivé).")
    cycle_id = values.get("cycle_id")
    if cycle_id:
        cycle = Cycle.objects.filter(project_id=project_id, pk=cycle_id, archived_at__isnull=True).first()
        if cycle is None:
            raise BulkError("Ce cycle n'appartient pas au projet.")
        if cycle.end_date is not None and cycle.end_date < timezone.now() and _differs(issue.cycle_id, cycle_id):
            raise BulkError(f"Le cycle « {cycle.name} » est terminé : on ne peut plus y ajouter de tâches.")


def _check_parent(issue, parent_id):
    if str(parent_id) == str(issue.id):
        raise BulkError(f"{issue_label(issue)} ne peut pas être sa propre tâche parente.")
    parent = Issue.issue_objects.filter(project_id=issue.project_id, pk=parent_id).first()
    if parent is None:
        raise BulkError("La tâche parente doit appartenir au projet.")
    # Pas de boucle : la future parente ne doit pas descendre de la tâche.
    seen, current = set(), parent
    while current is not None and current.parent_id and current.id not in seen:
        seen.add(current.id)
        if current.parent_id == issue.id:
            raise BulkError(
                f"{issue_label(parent)} est une sous-tâche de {issue_label(issue)} : elle ne peut pas être sa parente."
            )
        current = Issue.objects.filter(pk=current.parent_id).only("id", "parent_id").first()


def _final_lists(issue, changes: Changes):
    result = {}
    for key in LIST_FIELDS:
        current = [str(i) for i in getattr(issue, key)]
        base = changes.set[key] if key in changes.set else current
        values = list(dict.fromkeys([*base, *changes.add.get(key, [])]))
        removed = set(changes.remove.get(key, []))
        result[key] = [v for v in values if v not in removed]
    return result


def _queue(task, **kwargs):
    """Les événements d'activité partent après la validation : un lot annulé ne laisse aucune trace."""
    transaction.on_commit(lambda: task.delay(**kwargs))


def update_issue(user, issue, changes: Changes, *, origin=None) -> bool:
    """Modifie une tâche (instance annotée par _annotated). Renvoie True si quelque chose a changé."""
    final_lists = _final_lists(issue, changes)
    _check_values(issue, changes, final_lists)

    payload = {}
    for key in ("name", "state_id", "priority", "start_date", "target_date", "estimate_point", "parent_id"):
        if key not in changes.set:
            continue
        attribute = {"estimate_point": "estimate_point_id"}.get(key, key)
        new = changes.set[key]
        if key in ("start_date", "target_date"):
            new = _parse_date(new, key)
            new = new.isoformat() if new else None
        if _differs(getattr(issue, attribute), new):
            payload[key] = new
    for key in ("assignee_ids", "label_ids"):
        if set(final_lists[key]) != {str(i) for i in getattr(issue, key)}:
            payload[key] = final_lists[key]

    changed = False
    epoch = int(timezone.now().timestamp())
    if payload:
        current_instance = json.dumps(IssueDetailSerializer(issue).data, cls=DjangoJSONEncoder)
        serializer = IssueCreateSerializer(issue, data=payload, partial=True, context={"project_id": issue.project_id})
        if not serializer.is_valid():
            raise BulkError(_serializer_message(serializer.errors))
        serializer.save()
        accepted = writable_data(serializer, payload)
        _queue(
            issue_activity,
            type="issue.activity.updated",
            requested_data=json.dumps(accepted, cls=DjangoJSONEncoder),
            actor_id=str(user.id),
            issue_id=str(issue.id),
            project_id=str(issue.project_id),
            current_instance=current_instance,
            epoch=epoch,
            notification=True,
            origin=origin,
        )
        _queue(
            model_activity,
            model_name="issue",
            model_id=str(issue.id),
            requested_data=accepted,
            current_instance=current_instance,
            actor_id=user.id,
            slug=issue.workspace.slug,
            origin=origin,
        )
        changed = True

    if "cycle_id" in changes.set and _differs(issue.cycle_id, changes.set["cycle_id"]):
        _set_cycle(user, issue, changes.set["cycle_id"] or None, origin, epoch)
        changed = True

    current_modules = {str(i) for i in issue.module_ids}
    wanted_modules = set(final_lists["module_ids"])
    if current_modules != wanted_modules:
        _set_modules(user, issue, wanted_modules - current_modules, current_modules - wanted_modules, origin, epoch)
        changed = True
    return changed


def _serializer_message(errors) -> str:
    texts = {
        "Start date cannot exceed target date": "La date de début ne peut pas être après l'échéance.",
        "State is not valid please pass a valid state_id": "Cet état n'appartient pas au projet.",
        "Parent is not valid issue_id please pass a valid issue_id": "La tâche parente doit appartenir au projet.",
        "Estimate point is not valid please pass a valid estimate_point_id": (
            "Cette estimation n'appartient pas au projet."
        ),
    }
    flat = []
    for key, value in errors.items() if isinstance(errors, dict) else [("", errors)]:
        for message in value if isinstance(value, list) else [value]:
            message = str(message)
            flat.append(texts.get(message, f"{key} : {message}" if key and key != "non_field_errors" else message))
    return " ".join(flat) or "Modification refusée."


def _set_cycle(user, issue, cycle_id, origin, epoch):
    """Même logique et même activité que CycleIssueViewSet (ajout) et sa suppression dans Plane."""
    existing = CycleIssue.objects.filter(issue_id=issue.id, project_id=issue.project_id).first()
    if cycle_id is None:
        if existing is None:
            return
        _queue(
            issue_activity,
            type="cycle.activity.deleted",
            requested_data=json.dumps({"cycle_id": str(existing.cycle_id), "issues": [str(issue.id)]}),
            actor_id=str(user.id),
            issue_id=str(issue.id),
            project_id=str(issue.project_id),
            current_instance=None,
            epoch=epoch,
            notification=True,
            origin=origin,
        )
        CycleIssue.objects.filter(issue_id=issue.id, project_id=issue.project_id).delete()
        return
    updated, created = [], []
    if existing is not None:
        updated.append(
            {"old_cycle_id": str(existing.cycle_id), "new_cycle_id": str(cycle_id), "issue_id": str(issue.id)}
        )
        existing.cycle_id = cycle_id
        existing.save(update_fields=["cycle_id", "updated_at"])
    else:
        created.append(
            CycleIssue.objects.create(
                project_id=issue.project_id,
                workspace_id=issue.workspace_id,
                created_by_id=user.id,
                updated_by_id=user.id,
                cycle_id=cycle_id,
                issue_id=issue.id,
            )
        )
    _queue(
        issue_activity,
        type="cycle.activity.created",
        requested_data=json.dumps({"cycles_list": [str(issue.id)]}),
        actor_id=str(user.id),
        issue_id=None,
        project_id=str(issue.project_id),
        current_instance=json.dumps(
            {"updated_cycle_issues": updated, "created_cycle_issues": django_serializers.serialize("json", created)}
        ),
        epoch=epoch,
        notification=True,
        origin=origin,
    )


def _set_modules(user, issue, added, removed, origin, epoch):
    """Même logique et même activité que ModuleIssueViewSet.create_issue_modules de Plane."""
    for module_id in sorted(added):
        ModuleIssue.objects.bulk_create(
            [
                ModuleIssue(
                    issue_id=issue.id,
                    module_id=module_id,
                    project_id=issue.project_id,
                    workspace_id=issue.workspace_id,
                    created_by=user,
                    updated_by=user,
                )
            ],
            ignore_conflicts=True,
        )
        _queue(
            issue_activity,
            type="module.activity.created",
            requested_data=json.dumps({"module_id": str(module_id)}),
            actor_id=str(user.id),
            issue_id=str(issue.id),
            project_id=str(issue.project_id),
            current_instance=None,
            epoch=epoch,
            notification=True,
            origin=origin,
        )
    for module_id in sorted(removed):
        links = ModuleIssue.objects.filter(project_id=issue.project_id, module_id=module_id, issue_id=issue.id)
        first = links.select_related("module").first()
        _queue(
            issue_activity,
            type="module.activity.deleted",
            requested_data=json.dumps({"module_id": str(module_id)}),
            actor_id=str(user.id),
            issue_id=str(issue.id),
            project_id=str(issue.project_id),
            current_instance=json.dumps({"module_name": first.module.name if first and first.module else None}),
            epoch=epoch,
            notification=True,
            origin=origin,
        )
        links.delete()


# --- 1.8 Modifications en masse : un lot ----------------------------------------------------


@dataclass
class Row:
    index: int
    id: str
    result: str  # updated, unchanged, archived, deleted, failed
    detail: str = ""
    issue: dict | None = None
    code: str = ""  # en cas d'échec : invalid_request, not_found, permission_denied


class AllOrNoneFailed(BulkError):
    def __init__(self, rows):
        failed = next(row for row in rows if row.result == "failed")
        super().__init__(failed.detail)
        self.rows = rows


def error_code(exc) -> str:
    if isinstance(exc, BulkNotFound):
        return "not_found"
    if isinstance(exc, BulkForbidden):
        return "permission_denied"
    return "invalid_request"


def _check_ids(issue_ids, maximum=MAX_ITEMS):
    if not isinstance(issue_ids, (list, tuple)) or not issue_ids:
        raise BulkError("Aucune tâche sélectionnée.")
    if len(issue_ids) > maximum:
        raise BulkError(f"Au plus {maximum} tâches à la fois ({len(issue_ids)} demandées).")
    return [str(i) for i in issue_ids]


def _run(issue_ids, all_or_none, operation, maximum=MAX_ITEMS):
    """Applique operation(index, issue_id) -> Row à chaque tâche, chacune dans son point de reprise.

    Sans all_or_none, une tâche refusée n'empêche pas les autres. Avec, le premier refus annule tout.
    """
    ids = _check_ids(issue_ids, maximum)
    rows = []
    with transaction.atomic():
        for index, issue_id in enumerate(ids):
            try:
                with transaction.atomic():
                    rows.append(operation(index, issue_id))
            except BulkError as exc:
                rows.append(Row(index, issue_id, "failed", str(exc), code=error_code(exc)))
                if all_or_none:
                    transaction.set_rollback(True)
                    raise AllOrNoneFailed(rows) from exc
    return rows


def _row_issue(project, issue_id, *, archived=False):
    issue = _load(project, issue_id, archived=archived)
    if issue is None:
        raise BulkNotFound("Tâche introuvable dans ce projet (ou archivée).")
    return issue


def _update_one(user, project, index, issue_id, changes, origin):
    issue = _row_issue(project, issue_id)
    try:
        changed = update_issue(user, issue, changes, origin=origin)
    except BulkError as exc:
        raise BulkError(f"{issue_label(issue)} : {exc}") from exc
    return Row(index, issue_id, "updated" if changed else "unchanged", issue=issue_state(_load(project, issue_id)))


def bulk_update(user, project, issue_ids, changes: Changes, *, all_or_none=False, origin=None, maximum=MAX_ITEMS):
    """La même modification sur chaque tâche."""

    def operation(index, issue_id):
        return _update_one(user, project, index, issue_id, changes, origin)

    return _run(issue_ids, all_or_none, operation, maximum)


def bulk_update_rows(user, project, items, *, all_or_none=False, origin=None, maximum=MAX_ITEMS):
    """Une modification par tâche : [(issue_id, Changes ou BulkError déjà levée à la lecture)] (SDK v2)."""
    items = list(items)

    def operation(index, issue_id):
        changes = items[index][1]
        if isinstance(changes, BulkError):
            raise changes
        return _update_one(user, project, index, issue_id, changes, origin)

    return _run([issue_id for issue_id, _ in items], all_or_none, operation, maximum)


def archive_issue(user, issue, *, origin=None):
    """Même contrôle et même activité que l'archivage en masse de Plane."""
    if issue.state is None or issue.state.group not in ARCHIVABLE_GROUPS:
        raise BulkError(f"{issue_label(issue)} : seules les tâches terminées ou annulées peuvent être archivées.")
    today = timezone.now().date()
    _queue(
        issue_activity,
        type="issue.activity.updated",
        requested_data=json.dumps({"archived_at": str(today), "automation": False}),
        actor_id=str(user.id),
        issue_id=str(issue.id),
        project_id=str(issue.project_id),
        current_instance=json.dumps(IssueSerializer(issue).data, cls=DjangoJSONEncoder),
        epoch=int(timezone.now().timestamp()),
        notification=True,
        origin=origin,
    )
    Issue.objects.filter(pk=issue.id).update(archived_at=today, updated_at=timezone.now(), updated_by_id=user.id)
    return today


def bulk_archive(user, project, issue_ids, *, all_or_none=False, origin=None):
    def operation(index, issue_id):
        issue = _row_issue(project, issue_id)
        archived_at = archive_issue(user, issue, origin=origin)
        return Row(index, issue_id, "archived", issue={"id": issue_id, "archived_at": archived_at.isoformat()})

    return _run(issue_ids, all_or_none, operation)


def delete_issue(user, issue, role, *, origin=None):
    """Même règle (administrateur ou auteur) et même activité que la suppression d'une tâche dans Plane."""
    if not can_delete(user.id, issue, role):
        raise BulkForbidden(
            f"{issue_label(issue)} : seuls un administrateur du projet ou l'auteur peuvent la supprimer."
        )
    issue_id = issue.id
    Issue.objects.get(pk=issue_id).delete()
    UserRecentVisit.objects.filter(
        project_id=issue.project_id, workspace_id=issue.workspace_id, entity_identifier=issue_id, entity_name="issue"
    ).delete(soft=False)
    _queue(
        issue_activity,
        type="issue.activity.deleted",
        requested_data=json.dumps({"issue_id": str(issue_id)}),
        actor_id=str(user.id),
        issue_id=str(issue_id),
        project_id=str(issue.project_id),
        current_instance={},
        epoch=int(timezone.now().timestamp()),
        notification=True,
        origin=origin,
        subscriber=False,
    )


def bulk_delete(user, project, issue_ids, *, all_or_none=False, origin=None, maximum=MAX_ITEMS):
    role = project_role(user.id, project)

    def operation(index, issue_id):
        # Une tâche archivée peut aussi être supprimée (comme dans Plane).
        issue = _row_issue(project, issue_id, archived=True)
        delete_issue(user, issue, role, origin=origin)
        return Row(index, issue_id, "deleted")

    return _run(issue_ids, all_or_none, operation, maximum)


# --- 1.11 Dépendances -----------------------------------------------------------------------


def _relations_of(issue, types):
    return (
        IssueRelation.objects.filter(Q(issue_id=issue.id) | Q(related_issue_id=issue.id), relation_type__in=types)
        .filter(issue__deleted_at__isnull=True, related_issue__deleted_at__isnull=True)
        .select_related("issue", "related_issue")
    )


def issue_relations(issue, types=STORED_DEPENDENCIES):
    """Relations d'une tâche, vues depuis elle : {sens: [(autre tâche, relation)]}."""
    keys = DEPENDENCY_TYPES if types == STORED_DEPENDENCIES else OTHER_RELATIONS
    grouped = {key: [] for key in keys}
    for relation in _relations_of(issue, types):
        if relation.issue_id == issue.id:
            key, other = relation.relation_type, relation.related_issue
        else:
            key, other = get_inverse_relation(relation.relation_type), relation.issue
        grouped.setdefault(key, []).append((other, relation))
    return grouped


def related_issues_annotated(issue_ids):
    return {
        str(i.id): i
        for i in _annotated(Issue.objects.filter(pk__in=issue_ids, deleted_at__isnull=True)).select_related("project")
    }


def _blocked_by_graph(workspace_id):
    """issue -> tâches qui la bloquent (relations « bloqué par » de l'espace)."""
    graph = {}
    for issue_id, related_id in IssueRelation.objects.filter(
        workspace_id=workspace_id, relation_type="blocked_by"
    ).values_list("issue_id", "related_issue_id"):
        graph.setdefault(issue_id, set()).add(related_id)
    return graph


def _creates_cycle(workspace_id, blocked, blocker):
    """Vrai si « blocked bloqué par blocker » ferait une boucle : blocker attend déjà (de proche en proche) blocked."""
    graph = _blocked_by_graph(workspace_id)
    stack, seen = [blocker], set()
    while stack:
        current = stack.pop()
        if current == blocked:
            return True
        if current in seen:
            continue
        seen.add(current)
        stack.extend(graph.get(current, ()))
    return False


def create_dependencies(user, issue, relation_type, work_item_ids, *, origin=None):
    """Crée des dépendances depuis issue (même enregistrement et même activité que Plane).

    relation_type est vu depuis issue : « blocking » = issue bloque les autres. Renvoie les tâches liées.
    """
    if relation_type not in DEPENDENCY_TYPES:
        raise BulkError(f"Type de dépendance inconnu : « {relation_type} » ({', '.join(DEPENDENCY_TYPES)}).")
    ids = _check_ids(work_item_ids, 50)
    if any(as_uuid(i) is None for i in ids):
        raise BulkError("Identifiant de tâche invalide.")
    targets = list(Issue.issue_objects.filter(workspace_id=issue.workspace_id, pk__in=ids).select_related("project"))
    if len(targets) != len(set(ids)):
        raise BulkNotFound("Une des tâches à lier est introuvable dans l'espace.")
    stored = get_actual_relation(relation_type)
    reverse = relation_type in ("blocking", "start_after", "finish_after")
    to_create = []
    for target in targets:
        if target.id == issue.id:
            raise BulkError("Une tâche ne peut pas dépendre d'elle-même.")
        source, related = (target, issue) if reverse else (issue, target)
        existing = IssueRelation.objects.filter(
            Q(issue_id=issue.id, related_issue_id=target.id) | Q(issue_id=target.id, related_issue_id=issue.id)
        ).first()
        if existing is not None:
            if (existing.issue_id, existing.related_issue_id, existing.relation_type) == (
                source.id,
                related.id,
                stored,
            ):
                continue
            raise BulkError(
                f"{issue_label(issue)} et {issue_label(target)} sont déjà liées "
                f"({RELATION_LABELS.get(existing.relation_type, existing.relation_type)})."
            )
        if stored == "blocked_by" and _creates_cycle(issue.workspace_id, source.id, related.id):
            raise BulkError(
                f"Dépendance circulaire : {issue_label(related)} attend déjà {issue_label(source)}, directement ou non."
            )
        to_create.append(
            IssueRelation(
                issue_id=source.id,
                related_issue_id=related.id,
                relation_type=stored,
                project_id=issue.project_id,
                workspace_id=issue.workspace_id,
                created_by=user,
                updated_by=user,
            )
        )
    if to_create:
        IssueRelation.objects.bulk_create(to_create, ignore_conflicts=True)
        created_ids = [str(r.related_issue_id if not reverse else r.issue_id) for r in to_create]
        _queue(
            issue_activity,
            type="issue_relation.activity.created",
            requested_data=json.dumps({"relation_type": relation_type, "issues": created_ids}, cls=DjangoJSONEncoder),
            actor_id=str(user.id),
            issue_id=str(issue.id),
            project_id=str(issue.project_id),
            current_instance=None,
            epoch=int(timezone.now().timestamp()),
            notification=True,
            origin=origin,
        )
    return targets


def remove_relation(user, issue, related_issue_id, types=STORED_DEPENDENCIES, *, origin=None):
    """Supprime la relation (d'un des types donnés) entre deux tâches, avec l'activité de Plane."""
    relation = (
        IssueRelation.objects.filter(relation_type__in=types, workspace_id=issue.workspace_id)
        .filter(
            Q(issue_id=issue.id, related_issue_id=related_issue_id)
            | Q(issue_id=related_issue_id, related_issue_id=issue.id)
        )
        .first()
    )
    if relation is None:
        raise BulkNotFound("Aucune relation de ce genre entre ces deux tâches.")
    current_instance = json.dumps(IssueRelationSerializer(relation).data, cls=DjangoJSONEncoder)
    relation.delete()
    _queue(
        issue_activity,
        type="issue_relation.activity.deleted",
        requested_data=json.dumps({"related_issue": str(related_issue_id)}),
        actor_id=str(user.id),
        issue_id=str(issue.id),
        project_id=str(issue.project_id),
        current_instance=current_instance,
        epoch=int(timezone.now().timestamp()),
        notification=True,
        origin=origin,
    )


def _brief(issue):
    return {
        "id": str(issue.id),
        "identifier": issue_label(issue),
        "name": issue.name,
        "project_id": str(issue.project_id),
        "start_date": issue.start_date.isoformat() if issue.start_date else None,
        "target_date": issue.target_date.isoformat() if issue.target_date else None,
        "archived": issue.archived_at is not None,
    }


def _fr(day):
    return day.strftime("%d/%m/%Y")


def dependency_conflict(kind, predecessor, successor) -> str | None:
    """Message si la contrainte de dates n'est pas respectée, None sinon (ou si une date manque).

    Les dates de Plane sont des jours entiers : une tâche qui finit le 5 occupe toute la journée du 5,
    donc celle qu'elle bloque doit commencer le 6 au plus tôt.
    """
    p_start, p_end, s_start, s_end = (
        predecessor.start_date,
        predecessor.target_date,
        successor.start_date,
        successor.target_date,
    )
    if kind == "finish_to_start" and p_end and s_start and s_start <= p_end:
        return (
            f"{issue_label(successor)} commence le {_fr(s_start)}, avant la fin de "
            f"{issue_label(predecessor)} qui la bloque ({_fr(p_end)})."
        )
    if kind == "start_to_start" and p_start and s_start and s_start < p_start:
        return (
            f"{issue_label(successor)} commence le {_fr(s_start)}, avant {issue_label(predecessor)} "
            f"qui doit commencer d'abord ({_fr(p_start)})."
        )
    if kind == "finish_to_finish" and p_end and s_end and s_end < p_end:
        return (
            f"{issue_label(successor)} finit le {_fr(s_end)}, avant {issue_label(predecessor)} "
            f"qui doit finir d'abord ({_fr(p_end)})."
        )
    return None


def dependency_graph(project, *, conflicts_only=False):
    """Dépendances touchant le projet (une tâche au moins dans le projet), avec leur état.

    Chaque entrée donne le prédécesseur et le successeur selon la contrainte : « bloqué par »
    (finish_to_start), « commence avant » (start_to_start), « finit avant » (finish_to_finish).
    """
    relations = (
        IssueRelation.objects.filter(relation_type__in=STORED_DEPENDENCIES)
        .filter(Q(issue__project_id=project.id) | Q(related_issue__project_id=project.id))
        .filter(issue__deleted_at__isnull=True, related_issue__deleted_at__isnull=True)
        .select_related("issue__project", "related_issue__project")
        .order_by("created_at")
    )
    entries = []
    for relation in relations:
        kind = KINDS[relation.relation_type]
        if relation.relation_type == "blocked_by":
            predecessor, successor = relation.related_issue, relation.issue
        else:
            predecessor, successor = relation.issue, relation.related_issue
        message = dependency_conflict(kind, predecessor, successor)
        if conflicts_only and not message:
            continue
        entries.append(
            {
                "id": str(relation.id),
                "relation_type": relation.relation_type,
                "kind": kind,
                "predecessor": _brief(predecessor),
                "successor": _brief(successor),
                "conflict": message is not None,
                "message": message,
            }
        )
    return {"dependencies": entries, "conflict_count": sum(1 for e in entries if e["conflict"])}
