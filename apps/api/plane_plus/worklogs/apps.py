# SPDX-License-Identifier: AGPL-3.0-only
from django.apps import AppConfig
from django.conf import settings


class WorklogsConfig(AppConfig):
    """Lot 3 : suivi du temps (3.1), validation des feuilles de temps (3.2), exports des temps (3.6)."""

    name = "plane_plus.worklogs"
    label = "plus_worklogs"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        # Les exports des temps passent par la file d'export, si elle est activée.
        if "plane_plus.exports" in settings.INSTALLED_APPS:
            from .exports import register_kinds

            register_kinds()
