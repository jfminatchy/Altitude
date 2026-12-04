# SPDX-License-Identifier: AGPL-3.0-only
from django.apps import AppConfig
from django.core.exceptions import ImproperlyConfigured


class GithubConfig(AppConfig):
    """Lot 11 (7.4) : intégration GitHub par webhook entrant ; ses liens alimentent le flux d'événements."""

    name = "plane_plus.github"
    label = "plus_github"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from django.conf import settings

        if "plane_plus.events" not in settings.INSTALLED_APPS:
            raise ImproperlyConfigured("plane_plus.github demande plane_plus.events dans PLANE_EXTRA_APPS.")
