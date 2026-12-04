# SPDX-License-Identifier: AGPL-3.0-only
from django.apps import AppConfig
from django.core.exceptions import ImproperlyConfigured


class AutomationsConfig(AppConfig):
    """Lot 11 (3.5) : automatisations déclencheur -> conditions -> actions, abonnées au flux d'événements.

    Demande plane_plus.events (le flux). Les actions réutilisent les fonctions de modification du lot 5
    (module plane_plus.bulk.services, simple import : l'application bulk n'a pas besoin d'être activée).
    """

    name = "plane_plus.automations"
    label = "plus_automations"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from django.conf import settings

        if "plane_plus.events" not in settings.INSTALLED_APPS:
            raise ImproperlyConfigured("plane_plus.automations demande plane_plus.events dans PLANE_EXTRA_APPS.")
        from .engine import register

        register()
