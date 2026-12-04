# SPDX-License-Identifier: AGPL-3.0-only
import uuid

from django.conf import settings
from django.db import models

# Groupes d'états de projet (1.15). Les noms et couleurs des états sont libres ; le groupe dit ce que
# l'état veut dire, pour les filtres et les comptes.
STATE_GROUPS = (
    ("planned", "Planifié"),
    ("started", "En cours"),
    ("paused", "En pause"),
    ("completed", "Terminé"),
    ("cancelled", "Annulé"),
)

# Statut d'une mise à jour (1.16).
ON_TRACK, AT_RISK, OFF_TRACK = "on_track", "at_risk", "off_track"
UPDATE_STATUSES = ((ON_TRACK, "En bonne voie"), (AT_RISK, "À risque"), (OFF_TRACK, "En retard"))


class TimestampedModel(models.Model):
    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class ProjectState(TimestampedModel):
    """Un état de projet, propre à un espace de travail (1.15)."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plus_project_states")
    name = models.CharField(max_length=100)
    color = models.CharField(max_length=20, default="#94a3b8")
    group = models.CharField(max_length=20, choices=STATE_GROUPS, default="started")
    description = models.TextField(blank=True, default="")
    sequence = models.FloatField(default=65535)
    # État des projets qui n'en ont pas reçu : un seul par espace.
    default = models.BooleanField(default=False)

    class Meta:
        db_table = "plus_project_states"
        ordering = ("sequence", "created_at")
        constraints = [models.UniqueConstraint(fields=["workspace", "name"], name="plus_project_state_unique_name")]


class ProjectPilotage(TimestampedModel):
    """Ce que plane-plus ajoute à un projet, sans toucher à la table de Plane : état, dates, réglages."""

    project = models.OneToOneField("db.Project", on_delete=models.CASCADE, related_name="plus_pilotage")
    # Vide : l'état par défaut de l'espace s'applique.
    state = models.ForeignKey(ProjectState, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    start_date = models.DateField(null=True, blank=True)
    target_date = models.DateField(null=True, blank=True)
    # Fonctionnalité « mises à jour » du projet (project_updates dans le SDK).
    updates_enabled = models.BooleanField(default=True)

    class Meta:
        db_table = "plus_project_pilotage"


class Milestone(TimestampedModel):
    """Jalon d'un projet (1.17)."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="+")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="plus_milestones")
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    target_date = models.DateField(null=True, blank=True)
    external_source = models.CharField(max_length=255, null=True, blank=True)
    external_id = models.CharField(max_length=255, null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "plus_milestones"
        ordering = ("target_date", "created_at")


class MilestoneWorkItem(TimestampedModel):
    """Rattachement d'une tâche à un jalon : un jalon au plus par tâche."""

    milestone = models.ForeignKey(Milestone, on_delete=models.CASCADE, related_name="work_items")
    issue = models.OneToOneField("db.Issue", on_delete=models.CASCADE, related_name="plus_milestone_link")

    class Meta:
        db_table = "plus_milestone_work_items"
        ordering = ("created_at",)


class StatusUpdate(TimestampedModel):
    """Mise à jour publiée sur un projet, un cycle ou un module (1.16)."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="+")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="plus_updates")
    cycle = models.ForeignKey("db.Cycle", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    module = models.ForeignKey("db.Module", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    status = models.CharField(max_length=20, choices=UPDATE_STATUSES)
    description = models.TextField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    edited_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "plus_updates"
        ordering = ("-created_at",)


class UpdateComment(TimestampedModel):
    """Commentaire sur une mise à jour."""

    update = models.ForeignKey(StatusUpdate, on_delete=models.CASCADE, related_name="comments")
    description = models.TextField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "plus_update_comments"
        ordering = ("created_at",)
