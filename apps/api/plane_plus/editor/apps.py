# SPDX-License-Identifier: AGPL-3.0-only
from django.apps import AppConfig
from django.core.exceptions import ImproperlyConfigured


class EditorConfig(AppConfig):
    """Lot 7 : historique des versions de pages, tâches intégrées dans les pages, diagrammes Draw.io.

    S'appuie sur les droits des pages du lot 6 (plane_plus.wiki.access) : les deux applications
    doivent être activées ensemble.
    """

    name = "plane_plus.editor"
    label = "plus_editor"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from django.conf import settings

        if "plane_plus.wiki" not in settings.INSTALLED_APPS:
            raise ImproperlyConfigured("plane_plus.editor demande plane_plus.wiki dans PLANE_EXTRA_APPS.")
        from . import signals  # noqa: F401
