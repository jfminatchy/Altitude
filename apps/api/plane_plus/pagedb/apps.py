# SPDX-License-Identifier: AGPL-3.0-only
from django.apps import AppConfig
from django.core.exceptions import ImproperlyConfigured


class PageDbConfig(AppConfig):
    """Lot 12 (4.13) : bases de données dans les pages.

    Les droits d'une base sont ceux de sa page (plane_plus.wiki.access) : les deux applications
    doivent être activées ensemble.
    """

    name = "plane_plus.pagedb"
    label = "plus_pagedb"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from django.conf import settings

        if "plane_plus.wiki" not in settings.INSTALLED_APPS:
            raise ImproperlyConfigured("plane_plus.pagedb demande plane_plus.wiki dans PLANE_EXTRA_APPS.")
