# SPDX-License-Identifier: AGPL-3.0-only
"""6.10 : consultation du journal d'audit (filtres, format du SDK), réglages, purge."""

from datetime import datetime, time, timedelta
from datetime import timezone as dt_timezone

from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from .models import (
    CATEGORIES,
    DEFAULT_RETENTION_DAYS,
    MAX_RETENTION_DAYS,
    MIN_RETENTION_DAYS,
    AuditSettings,
    Event,
)


class AuditError(Exception):
    """Refus métier, message en français."""


# Libellés français des événements (écran, export). Un événement inconnu garde son nom technique.
EVENT_LABELS = {
    "work_item.created": "Tâche créée",
    "work_item.updated": "Tâche modifiée",
    "work_item.deleted": "Tâche supprimée",
    "work_item.restored": "Tâche restaurée",
    "work_item.archived": "Tâche archivée",
    "work_item.unarchived": "Tâche désarchivée",
    "work_item.assignee_added": "Responsable ajouté",
    "work_item.assignee_removed": "Responsable retiré",
    "work_item.label_added": "Libellé ajouté",
    "work_item.label_removed": "Libellé retiré",
    "work_item.cycle_added": "Ajoutée à un cycle",
    "work_item.cycle_changed": "Changée de cycle",
    "work_item.cycle_removed": "Retirée d'un cycle",
    "work_item.module_added": "Ajoutée à un module",
    "work_item.module_removed": "Retirée d'un module",
    "comment.created": "Commentaire ajouté",
    "comment.updated": "Commentaire modifié",
    "comment.deleted": "Commentaire supprimé",
    "cycle.created": "Cycle créé",
    "cycle.updated": "Cycle modifié",
    "cycle.deleted": "Cycle supprimé",
    "cycle.archived": "Cycle archivé",
    "cycle.unarchived": "Cycle désarchivé",
    "module.created": "Module créé",
    "module.updated": "Module modifié",
    "module.deleted": "Module supprimé",
    "module.archived": "Module archivé",
    "page.created": "Page créée",
    "page.updated": "Page modifiée",
    "page.deleted": "Page supprimée",
    "page.archived": "Page archivée",
    "page.unarchived": "Page désarchivée",
    "project.created": "Projet créé",
    "project.updated": "Réglages du projet modifiés",
    "project.deleted": "Projet supprimé",
    "project.archived": "Projet archivé",
    "project.unarchived": "Projet désarchivé",
    "member.added": "Membre ajouté à l'espace",
    "member.removed": "Membre retiré de l'espace",
    "member.role_changed": "Rôle changé dans l'espace",
    "project_member.added": "Membre ajouté au projet",
    "project_member.removed": "Membre retiré du projet",
    "project_member.role_changed": "Rôle changé dans le projet",
    "user.login": "Connexion",
    "user.logout": "Déconnexion",
    "api_token.created": "Jeton d'API créé",
    "api_token.revoked": "Jeton d'API révoqué",
    "webhook.created": "Webhook créé",
    "webhook.updated": "Webhook modifié",
    "webhook.deleted": "Webhook supprimé",
    "audit.settings_updated": "Conservation du journal modifiée",
    "automation.created": "Automatisation créée",
    "automation.updated": "Automatisation modifiée",
    "automation.deleted": "Automatisation supprimée",
    "automation.enabled": "Automatisation activée",
    "automation.disabled": "Automatisation désactivée",
    "github.repository_linked": "Dépôt GitHub relié",
    "github.repository_updated": "Dépôt GitHub modifié",
    "github.repository_unlinked": "Dépôt GitHub délié",
    "github.commit_linked": "Commit GitHub lié",
    "github.branch_linked": "Branche GitHub liée",
    "github.pull_request_opened": "Pull request ouverte",
    "github.pull_request_updated": "Pull request mise à jour",
    "github.pull_request_closed": "Pull request fermée",
    "github.pull_request_merged": "Pull request fusionnée",
}

CATEGORY_LABELS = {
    "auth": "Connexions",
    "member": "Membres",
    "role": "Rôles",
    "settings": "Réglages",
    "integration": "Intégrations",
    "webhook": "Webhooks",
    "security": "Sécurité",
    "instance": "Instance",
    "project": "Contenu des projets",
}

FIELD_LABELS = {
    "name": "Titre",
    "state_id": "État",
    "priority": "Priorité",
    "start_date": "Début",
    "target_date": "Échéance",
    "end_date": "Fin",
    "parent_id": "Tâche parente",
    "estimate_point_id": "Estimation",
    "type_id": "Type",
    "description": "Description",
    "comment": "Commentaire",
    "is_draft": "Brouillon",
    "role": "Rôle",
    "status": "Statut",
    "lead_id": "Responsable",
    "owned_by_id": "Propriétaire",
    "access": "Accès",
    "is_locked": "Verrouillée",
    "identifier": "Identifiant",
    "network": "Visibilité",
    "timezone": "Fuseau horaire",
    "url": "Adresse",
    "is_active": "Actif",
}

SDK_FIELDS = (
    "id",
    "actor_display_name",
    "actor_email",
    "actor_id",
    "actor_type",
    "category",
    "created_at",
    "event_id",
    "event_name",
    "ip_address",
    "metadata",
    "new_value",
    "old_value",
    "outcome",
    "project_id",
    "reason",
    "sequence_number",
    "source",
    "target_display_name",
    "target_id",
    "target_type",
    "user_agent",
    "workspace_id",
)
# Champs ajoutés par plane-plus (le modèle du SDK accepte les champs supplémentaires).
EXTRA_FIELDS = ("event_label", "category_label", "project_name", "project_identifier")


def event_label(name: str) -> str:
    return EVENT_LABELS.get(name, name)


def audit_log(event: Event, fields=None) -> dict:
    """Format AuditLog du SDK (models/v2/audit_logs.py), plus quelques libellés français."""
    project = event.project if event.project_id else None
    data = {
        "id": str(event.id),
        "actor_display_name": event.actor_display_name or None,
        "actor_email": event.actor_email or None,
        "actor_id": str(event.actor_id) if event.actor_id else None,
        "actor_type": event.actor_type,
        "category": event.category,
        "created_at": event.created_at.isoformat() if event.created_at else None,
        "event_id": str(event.id),
        "event_name": event.event_name,
        "ip_address": event.ip_address,
        "metadata": event.metadata or {},
        "new_value": event.new_value,
        "old_value": event.old_value,
        "outcome": event.outcome,
        "project_id": str(event.project_id) if event.project_id else None,
        "reason": event.reason or None,
        "sequence_number": event.sequence_number,
        "source": event.source,
        "target_display_name": event.target_display_name or None,
        "target_id": str(event.target_id) if event.target_id else None,
        "target_type": event.target_type or None,
        "user_agent": event.user_agent or None,
        "workspace_id": str(event.workspace_id),
        "event_label": event_label(event.event_name),
        "category_label": CATEGORY_LABELS.get(event.category, event.category),
        "project_name": getattr(project, "name", None),
        "project_identifier": getattr(project, "identifier", None),
    }
    if fields and "all" not in fields:
        return {key: value for key, value in data.items() if key == "id" or key in fields}
    return data


def _moment(value, field, *, end=False):
    if value in (None, ""):
        return None
    moment = parse_datetime(str(value))
    if moment is None:
        day = parse_date(str(value))
        if day is None:
            raise AuditError(f"« {field} » : date attendue (AAAA-MM-JJ ou date et heure ISO 8601).")
        moment = datetime.combine(day + timedelta(days=1) if end else day, time.min)
    if timezone.is_naive(moment):
        moment = timezone.make_aware(moment, dt_timezone.utc)
    return moment


def filtered(workspace, params):
    """Événements de l'espace filtrés par les paramètres du SDK (et ceux de l'écran)."""
    qs = Event.objects.filter(workspace=workspace)
    get = params.get
    if get("category"):
        values = [c for c in str(get("category")).split(",") if c]
        unknown = set(values) - set(CATEGORIES)
        if unknown:
            raise AuditError(f"Catégorie inconnue : {', '.join(sorted(unknown))}.")
        qs = qs.filter(category__in=values)
    for key in ("actor_id", "project_id", "target_id"):
        if get(key):
            try:
                qs = qs.filter(**{key: str(get(key))})
            except Exception:
                raise AuditError(f"« {key} » : identifiant invalide.") from None
    if get("target_type"):
        qs = qs.filter(target_type=get("target_type"))
    if get("event_name"):
        name = str(get("event_name"))
        qs = qs.filter(event_name__startswith=name[:-1]) if name.endswith("*") else qs.filter(event_name=name)
    if get("outcome"):
        qs = qs.filter(outcome=get("outcome"))
    if get("source"):
        qs = qs.filter(source=get("source"))
    if get("actor_type"):
        qs = qs.filter(actor_type=get("actor_type"))
    if get("ip_address"):
        qs = qs.filter(ip_address=get("ip_address"))
    after = _moment(get("created_after"), "created_after")
    before = _moment(get("created_before"), "created_before", end=True)
    if after:
        qs = qs.filter(created_at__gte=after)
    if before:
        qs = qs.filter(created_at__lt=before)
    if get("search"):
        term = str(get("search")).strip()
        qs = qs.filter(
            Q(target_display_name__icontains=term)
            | Q(actor_display_name__icontains=term)
            | Q(actor_email__icontains=term)
            | Q(event_name__icontains=term)
        )
    try:
        str(qs.query)  # identifiants mal formés : erreur ici plutôt qu'à l'exécution
    except Exception:
        raise AuditError("Filtre invalide.") from None
    return qs


def facets(workspace) -> dict:
    """Valeurs proposées par les filtres de l'écran."""
    base = Event.objects.filter(workspace=workspace)
    actors = (
        base.exclude(actor_id=None)
        .values("actor_id", "actor_display_name", "actor_email")
        .order_by("actor_display_name")
        .distinct()
    )
    seen, people = set(), []
    for row in actors:
        if row["actor_id"] in seen:
            continue
        seen.add(row["actor_id"])
        people.append(
            {"id": str(row["actor_id"]), "display_name": row["actor_display_name"], "email": row["actor_email"]}
        )
    names = sorted(set(base.values_list("event_name", flat=True).distinct()))
    return {
        "categories": [{"key": key, "label": CATEGORY_LABELS[key]} for key in CATEGORIES],
        "actors": people,
        "events": [{"key": name, "label": event_label(name)} for name in names],
        "field_labels": FIELD_LABELS,
    }


def get_settings(workspace) -> dict:
    row = AuditSettings.objects.filter(workspace=workspace).first()
    return {
        "retention_days": row.retention_days if row else DEFAULT_RETENTION_DAYS,
        "min_retention_days": MIN_RETENTION_DAYS,
        "max_retention_days": MAX_RETENTION_DAYS,
        "updated_at": row.updated_at.isoformat() if row else None,
        "oldest_event_at": (
            Event.objects.filter(workspace=workspace)
            .order_by("sequence_number")
            .values_list("created_at", flat=True)
            .first()
        ),
        "event_count": Event.objects.filter(workspace=workspace).count(),
    }


def update_settings(workspace, user, data) -> dict:
    from .flow import emit

    raw = data.get("retention_days")
    try:
        days = int(raw)
    except (TypeError, ValueError):
        raise AuditError("La durée de conservation doit être un nombre de jours.") from None
    if not MIN_RETENTION_DAYS <= days <= MAX_RETENTION_DAYS:
        raise AuditError(
            f"La durée de conservation doit être comprise entre {MIN_RETENTION_DAYS} et {MAX_RETENTION_DAYS} jours."
        )
    row, _ = AuditSettings.objects.get_or_create(workspace=workspace)
    old = row.retention_days
    if old != days:
        row.retention_days = days
        row.updated_by = user
        row.save()
        emit(
            workspace_id=workspace.id,
            event_name="audit.settings_updated",
            category="settings",
            target_type="workspace",
            target_id=workspace.id,
            target_display_name=workspace.name,
            old_value={"retention_days": old},
            new_value={"retention_days": days},
            actor=user,
        )
    return get_settings(workspace)


def purge_expired(now=None) -> int:
    """Supprime les événements trop anciens de chaque espace. Renvoie le nombre supprimé."""
    now = now or timezone.now()
    custom = dict(AuditSettings.objects.values_list("workspace_id", "retention_days"))
    removed = 0
    for workspace_id in Event.objects.values_list("workspace_id", flat=True).distinct():
        days = custom.get(workspace_id, DEFAULT_RETENTION_DAYS)
        removed += Event.objects.filter(workspace_id=workspace_id, created_at__lt=now - timedelta(days=days)).delete()[
            0
        ]
    return removed
