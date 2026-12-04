# SPDX-License-Identifier: AGPL-3.0-only
from celery import shared_task

from . import recurrence


@shared_task
def run_recurrences():
    """Toutes les heures : crée les occurrences dues des tâches récurrentes."""
    return recurrence.run_all()
