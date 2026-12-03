# SPDX-License-Identifier: AGPL-3.0-only
from celery import shared_task

from . import services


@shared_task
def run_cycle_automations():
    """Toutes les heures : report automatique, cycles à venir, relevés d'avancement."""
    return services.run_all()
