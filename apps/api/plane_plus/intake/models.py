# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 9 : demandes entrantes par formulaire public (5.1) et par e-mail (5.2).

Chaque demande reçue devient une demande de la boîte « Intake » de Plane (IntakeIssue, source FORMS
ou EMAIL, e-mail du demandeur dans source_email). Nos tables ne gardent que la configuration et le
journal des messages relevés (pour ne jamais créer deux fois la même demande).
"""

import secrets
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


def new_token():
    return secrets.token_urlsafe(16)


class TimestampedModel(models.Model):
    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class IntakeForm(TimestampedModel):
    """Formulaire public d'un projet : un lien sans connexion, désactivable."""

    PRIORITIES = ("none", "low", "medium", "high", "urgent")

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plus_intake_forms")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="plus_intake_forms")
    name = models.CharField(max_length=255)
    # Texte d'accueil affiché en haut du formulaire public.
    description = models.TextField(blank=True, default="")
    token = models.CharField(max_length=64, unique=True, default=new_token)
    is_active = models.BooleanField(default=True)
    # Le demandeur peut choisir la priorité ; sinon default_priority est appliquée.
    ask_priority = models.BooleanField(default=True)
    default_priority = models.CharField(max_length=10, default="none")
    # Champs libres : [{"key", "label", "type": text|textarea|email|number|date|select, "required", "options"}]
    fields = models.JSONField(default=list, blank=True)
    success_message = models.TextField(blank=True, default="")
    submission_count = models.PositiveIntegerField(default=0)
    last_submission_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "plus_intake_forms"
        ordering = ("created_at",)


class IntakeEmailSettings(TimestampedModel):
    """Adresse de réception d'un projet : <boîte>+<tag>@<domaine>, ou une adresse dédiée (alias)."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="+")
    project = models.OneToOneField("db.Project", on_delete=models.CASCADE, related_name="plus_intake_email")
    is_enabled = models.BooleanField(default=False)
    tag = models.CharField(max_length=64, unique=True)
    # Adresse dédiée qui arrive dans la même boîte (alias chez l'hébergeur), facultative.
    custom_address = models.CharField(max_length=255, blank=True, default="")
    default_priority = models.CharField(max_length=10, default="none")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "plus_intake_email_settings"


class IntakeEmailMessage(TimestampedModel):
    """Journal des messages relevés : un message (Message-ID) ne crée qu'une demande par projet."""

    CREATED = "created"
    IGNORED = "ignored"
    REFUSED = "refused"
    ERROR = "error"
    STATUS_CHOICES = (
        (CREATED, "Demande créée"),
        (IGNORED, "Aucun projet ne correspond"),
        (REFUSED, "Refusé"),
        (ERROR, "Erreur"),
    )

    workspace = models.ForeignKey("db.Workspace", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    project = models.ForeignKey("db.Project", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    message_id = models.CharField(max_length=998)
    sender = models.CharField(max_length=255, blank=True, default="")
    subject = models.CharField(max_length=255, blank=True, default="")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    reason = models.TextField(blank=True, default="")
    intake_issue = models.ForeignKey(
        "db.IntakeIssue", null=True, blank=True, on_delete=models.SET_NULL, related_name="plus_email_messages"
    )
    attachment_count = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "plus_intake_email_messages"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["message_id", "project"], condition=Q(project__isnull=False), name="plus_intake_email_unique"
            ),
            models.UniqueConstraint(
                fields=["message_id"], condition=Q(project__isnull=True), name="plus_intake_email_unique_unrouted"
            ),
        ]
