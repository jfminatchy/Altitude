# SPDX-License-Identifier: AGPL-3.0-only
from django.apps import AppConfig


class BulkConfig(AppConfig):
    """Lot 5 : opérations sur les tâches — modifications en masse (1.8), dépendances dans le Gantt (1.11).

    Pas de table à nous : tout passe par les modèles de Plane (Issue, IssueRelation, CycleIssue, ModuleIssue).
    """

    name = "plane_plus.bulk"
    label = "plus_bulk"
    default_auto_field = "django.db.models.BigAutoField"
