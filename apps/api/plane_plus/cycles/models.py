# SPDX-License-Identifier: AGPL-3.0-only
import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class TimestampedModel(models.Model):
    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class CycleAutomationSettings(TimestampedModel):
    """Réglages d'automatisation des cycles d'un projet (1.3 et 1.4)."""

    project = models.OneToOneField("db.Project", on_delete=models.CASCADE, related_name="plus_cycle_settings")
    # 1.3 : report des tâches non terminées au cycle suivant
    auto_transfer = models.BooleanField(default=False)
    # Seuls les cycles terminés après l'activation sont reportés, jamais l'historique.
    auto_transfer_since = models.DateTimeField(null=True, blank=True)
    # 1.4 : création automatique des cycles à venir
    auto_schedule = models.BooleanField(default=False)
    cycle_duration_days = models.PositiveSmallIntegerField(
        default=14, validators=[MinValueValidator(1), MaxValueValidator(90)]
    )
    gap_days = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(30)])
    upcoming_count = models.PositiveSmallIntegerField(
        default=2, validators=[MinValueValidator(1), MaxValueValidator(10)]
    )
    name_template = models.CharField(max_length=100, default="Cycle {n}")
    # Propriétaire des cycles créés automatiquement : dernier administrateur à avoir enregistré les réglages.
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "plus_cycle_automation_settings"


class CycleTransferLog(TimestampedModel):
    """Un cycle terminé dont les tâches ont été traitées : jamais deux reports pour le même cycle."""

    MODE_AUTO = "auto"
    MODE_STOP = "stop"
    MODE_CHOICES = ((MODE_AUTO, "Report automatique"), (MODE_STOP, "Arrêt manuel"))

    cycle = models.OneToOneField("db.Cycle", on_delete=models.CASCADE, related_name="plus_transfer_log")
    target_cycle = models.ForeignKey("db.Cycle", null=True, on_delete=models.SET_NULL, related_name="+")
    mode = models.CharField(max_length=10, choices=MODE_CHOICES)
    transferred_count = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "plus_cycle_transfer_logs"


class CycleDailySnapshot(TimestampedModel):
    """Nombre de tâches d'un cycle par groupe d'état, relevé chaque jour (1.5)."""

    cycle = models.ForeignKey("db.Cycle", on_delete=models.CASCADE, related_name="plus_daily_snapshots")
    date = models.DateField()
    backlog = models.PositiveIntegerField(default=0)
    unstarted = models.PositiveIntegerField(default=0)
    started = models.PositiveIntegerField(default=0)
    completed = models.PositiveIntegerField(default=0)
    cancelled = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "plus_cycle_daily_snapshots"
        constraints = [models.UniqueConstraint(fields=["cycle", "date"], name="plus_cycle_snapshot_unique_day")]
        ordering = ("date",)

    @property
    def total(self):
        return self.backlog + self.unstarted + self.started + self.completed + self.cancelled
