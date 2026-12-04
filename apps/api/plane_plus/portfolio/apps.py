# SPDX-License-Identifier: AGPL-3.0-only
from django.apps import AppConfig


class PortfolioConfig(AppConfig):
    """Lot 10 : équipes, initiatives, tableaux de bord à widgets, versions (vues sur plusieurs projets)."""

    name = "plane_plus.portfolio"
    label = "plus_portfolio"
    default_auto_field = "django.db.models.BigAutoField"
