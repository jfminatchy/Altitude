# SPDX-License-Identifier: AGPL-3.0-only
import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

MAX_MINUTES_PER_ENTRY = 24 * 60


class TimestampedModel(models.Model):
    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class WorkLog(TimestampedModel):
    """Temps passé sur une tâche (3.1). Durée en minutes."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plus_worklogs")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="plus_worklogs")
    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="plus_worklogs")
    # La personne dont c'est le temps (par défaut celle qui saisit ; un administrateur peut saisir pour un membre).
    logged_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="plus_worklogs")
    date = models.DateField()
    duration = models.PositiveIntegerField(validators=[MinValueValidator(1), MaxValueValidator(MAX_MINUTES_PER_ENTRY)])
    description = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "plus_worklogs"
        ordering = ("-date", "-created_at")
        indexes = [
            models.Index(fields=["issue", "-date"], name="plus_worklog_issue_idx"),
            models.Index(fields=["workspace", "logged_by", "date"], name="plus_worklog_user_day_idx"),
            models.Index(fields=["project", "date"], name="plus_worklog_project_day_idx"),
        ]


class TimesheetSubmission(TimestampedModel):
    """Semaine d'une personne sur un projet, soumise à la validation des administrateurs du projet (3.2).

    Absente = semaine non soumise (brouillon). Une semaine soumise ou validée n'est plus modifiable.
    """

    STATUS_DRAFT = "draft"
    STATUS_SUBMITTED = "submitted"
    STATUS_APPROVED = "approved"
    STATUS_REJECTED = "rejected"
    STATUS_CHOICES = (
        (STATUS_DRAFT, "Non soumise"),
        (STATUS_SUBMITTED, "En attente de validation"),
        (STATUS_APPROVED, "Validée"),
        (STATUS_REJECTED, "Refusée"),
    )
    LOCKED_STATUSES = (STATUS_SUBMITTED, STATUS_APPROVED)

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plus_timesheets")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="plus_timesheets")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="plus_timesheets")
    week_start = models.DateField()  # lundi
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    # Total de la semaine au moment de la soumission : l'administrateur valide ce chiffre.
    total_minutes = models.PositiveIntegerField(default=0)
    submitted_at = models.DateTimeField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    reason = models.TextField(blank=True, default="")

    class Meta:
        db_table = "plus_timesheet_submissions"
        ordering = ("-week_start", "project_id")
        constraints = [
            models.UniqueConstraint(fields=["project", "user", "week_start"], name="plus_timesheet_unique_week")
        ]


class TimesheetDecision(TimestampedModel):
    """Historique d'une semaine : soumission, retrait, validation, refus, réouverture."""

    ACTION_SUBMIT = "submit"
    ACTION_WITHDRAW = "withdraw"
    ACTION_APPROVE = "approve"
    ACTION_REJECT = "reject"
    ACTION_REOPEN = "reopen"
    ACTION_CHOICES = (
        (ACTION_SUBMIT, "Soumise"),
        (ACTION_WITHDRAW, "Retirée"),
        (ACTION_APPROVE, "Validée"),
        (ACTION_REJECT, "Refusée"),
        (ACTION_REOPEN, "Rouverte"),
    )

    submission = models.ForeignKey(TimesheetSubmission, on_delete=models.CASCADE, related_name="decisions")
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    reason = models.TextField(blank=True, default="")
    total_minutes = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "plus_timesheet_decisions"
        ordering = ("created_at",)
