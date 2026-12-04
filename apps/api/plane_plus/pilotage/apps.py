# SPDX-License-Identifier: AGPL-3.0-only
from django.apps import AppConfig


class PilotageConfig(AppConfig):
    """Lot 4 : états de projet, vues d'ensemble (projet, module), mises à jour, jalons."""

    name = "plane_plus.pilotage"
    label = "plus_pilotage"
    default_auto_field = "django.db.models.BigAutoField"
