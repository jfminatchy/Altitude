# SPDX-License-Identifier: AGPL-3.0-only
from django.apps import AppConfig


class WikiConfig(AppConfig):
    """Lot 6 : wiki de l'espace de travail, collections, pages imbriquées, pages partagées."""

    name = "plane_plus.wiki"
    label = "plus_wiki"
    default_auto_field = "django.db.models.BigAutoField"
