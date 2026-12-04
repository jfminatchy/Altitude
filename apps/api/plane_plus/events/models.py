# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 11 : flux d'événements commun et journal d'audit (6.10).

Chaque action repérée dans Plane (signaux Django, fin de la tâche d'activité de Plane, connexions)
devient une ligne normalisée de `plus_events`. C'est à la fois :
- le journal d'audit de l'espace de travail (format AuditLog du SDK plane-sdk, api/v2/.../audit-logs/) ;
- la source des automatisations (plane_plus.automations) et de l'intégration GitHub (plane_plus.github),
  qui reçoivent les événements par une tâche Celery après validation de la transaction.
"""

import uuid

from django.conf import settings
from django.db import models

# Valeurs reprises du SDK (models/v2/audit_logs.py) : le SDK refuse toute autre valeur.
ACTOR_TYPES = ("user", "api_token", "system", "anonymous")
CATEGORIES = ("auth", "member", "role", "settings", "integration", "webhook", "security", "instance", "project")
OUTCOMES = ("success", "failure")
SOURCES = ("platform", "api", "graphql", "auth", "system")

DEFAULT_RETENTION_DAYS = 365
MIN_RETENTION_DAYS = 30
MAX_RETENTION_DAYS = 3650


class Event(models.Model):
    # Numéro croissant : ordre stable et curseur de pagination (sequence_number du SDK).
    sequence_number = models.BigAutoField(primary_key=True)
    id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plus_events")
    project = models.ForeignKey(
        "db.Project", null=True, blank=True, on_delete=models.SET_NULL, related_name="plus_events", db_constraint=False
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    # Qui : l'utilisateur, plus son nom et son e-mail recopiés (le journal survit à la suppression du compte).
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        db_constraint=False,
    )
    actor_type = models.CharField(max_length=20, default="user")
    actor_display_name = models.CharField(max_length=255, blank=True, default="")
    actor_email = models.CharField(max_length=255, blank=True, default="")

    # Quoi : « work_item.updated », « member.role_changed », « user.login »…
    event_name = models.CharField(max_length=100, db_index=True)
    category = models.CharField(max_length=20, default="project")
    outcome = models.CharField(max_length=10, default="success")
    reason = models.TextField(blank=True, default="")
    source = models.CharField(max_length=20, default="platform")

    # Sur quoi
    target_type = models.CharField(max_length=50, blank=True, default="")
    target_id = models.UUIDField(null=True, blank=True, db_index=True)
    target_display_name = models.CharField(max_length=255, blank=True, default="")

    # Avant / après (seulement les champs modifiés) et contexte
    old_value = models.JSONField(null=True, blank=True)
    new_value = models.JSONField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=512, blank=True, default="")
    # Évite d'enregistrer deux fois la même activité de Plane (ex. « issue_activity:<id> »).
    source_key = models.CharField(max_length=100, null=True, blank=True, unique=True)

    class Meta:
        db_table = "plus_events"
        ordering = ("-sequence_number",)
        indexes = [
            models.Index(fields=["workspace", "-sequence_number"], name="plus_events_ws_seq"),
            models.Index(fields=["workspace", "project", "-sequence_number"], name="plus_events_ws_proj_seq"),
            models.Index(fields=["workspace", "category", "-sequence_number"], name="plus_events_ws_cat_seq"),
        ]

    def __str__(self):
        return f"{self.event_name} {self.target_display_name}"


class AuditSettings(models.Model):
    """Réglages du journal d'audit d'un espace (créés au premier enregistrement)."""

    workspace = models.OneToOneField("db.Workspace", on_delete=models.CASCADE, related_name="plus_audit_settings")
    retention_days = models.PositiveIntegerField(default=DEFAULT_RETENTION_DAYS)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        db_table = "plus_audit_settings"
