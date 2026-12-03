# SPDX-License-Identifier: AGPL-3.0-only
from django.apps import AppConfig


class CoreConfig(AppConfig):
    """Socle de plane-plus : état des extensions activées."""

    name = "plane_plus.core"
    label = "plus_core"
    default_auto_field = "django.db.models.BigAutoField"
