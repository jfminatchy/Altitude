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


class Template(TimestampedModel):
    """Modèle réutilisable : une tâche (2.5), une page (4.3) ou un projet (2.6).

    `template_data` contient ce qui est recopié à la création (voir services.py pour
    le format de chaque type). Sans projet, le modèle appartient à l'espace de travail.
    """

    WORK_ITEM = "work_item"
    PAGE = "page"
    PROJECT = "project"
    TYPE_CHOICES = ((WORK_ITEM, "Tâche"), (PAGE, "Page"), (PROJECT, "Projet"))

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plus_templates")
    project = models.ForeignKey(
        "db.Project", null=True, blank=True, on_delete=models.CASCADE, related_name="plus_templates"
    )
    template_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    name = models.CharField(max_length=255)
    short_description = models.TextField(blank=True, default="")
    description_html = models.TextField(blank=True, default="")
    template_data = models.JSONField(default=dict, blank=True)
    logo_props = models.JSONField(default=dict, blank=True)
    is_published = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "plus_templates"
        ordering = ("name", "created_at")
        indexes = [models.Index(fields=["workspace", "template_type"], name="plus_tpl_ws_type_idx")]


class Recurrence(TimestampedModel):
    """Tâche récurrente (1.18) : le contenu d'un modèle de tâche + un calendrier."""

    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    FREQUENCY_CHOICES = ((DAILY, "Tous les jours"), (WEEKLY, "Toutes les semaines"), (MONTHLY, "Tous les mois"))

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plus_recurrences")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="plus_recurrences")
    # Modèle d'origine, pour information : le contenu est recopié dans template_data.
    template = models.ForeignKey(Template, null=True, blank=True, on_delete=models.SET_NULL, related_name="recurrences")
    template_data = models.JSONField(default=dict)
    frequency = models.CharField(max_length=10, choices=FREQUENCY_CHOICES, default=WEEKLY)
    interval = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(52)])
    # Jours de la semaine (0 = lundi … 6 = dimanche), pour la fréquence hebdomadaire.
    weekdays = models.JSONField(default=list, blank=True)
    # Jour du mois (1 à 31 ; ramené au dernier jour pour les mois plus courts), pour la fréquence mensuelle.
    month_day = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(31)]
    )
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    occurrence_limit = models.PositiveIntegerField(null=True, blank=True, validators=[MinValueValidator(1)])
    # Échéance de chaque tâche créée : date de l'occurrence + N jours (aucune si vide).
    due_in_days = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MaxValueValidator(365)])
    is_active = models.BooleanField(default=True)
    # Auteur des tâches créées : la personne qui a enregistré la récurrence en dernier.
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    next_date = models.DateField(null=True, blank=True)
    occurrences_count = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "plus_recurrences"
        ordering = ("next_date", "created_at")


class RecurrenceOccurrence(TimestampedModel):
    """Une date traitée : jamais deux tâches pour la même occurrence (contrainte d'unicité)."""

    CREATED = "created"
    SKIPPED = "skipped"
    STATUS_CHOICES = ((CREATED, "Créée"), (SKIPPED, "Sautée (rattrapage)"))

    recurrence = models.ForeignKey(Recurrence, on_delete=models.CASCADE, related_name="occurrences")
    date = models.DateField()
    issue = models.ForeignKey("db.Issue", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=CREATED)

    class Meta:
        db_table = "plus_recurrence_occurrences"
        ordering = ("-date",)
        constraints = [models.UniqueConstraint(fields=["recurrence", "date"], name="plus_recurrence_unique_occurrence")]
