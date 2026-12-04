# SPDX-License-Identifier: AGPL-3.0-only
from django.apps import AppConfig
from django.db.models.signals import post_migrate

PERIODIC_TASK_NAME = "plane-plus-intake-mailbox"
TASK_PATH = "plane_plus.intake.tasks.poll_intake_mailbox"


def register_periodic_task(sender, **kwargs):
    """Inscrit la relève de la boîte (toutes les 2 minutes) dans django_celery_beat (idempotent)."""
    from django_celery_beat.models import CrontabSchedule, PeriodicTask

    schedule, _ = CrontabSchedule.objects.get_or_create(
        minute="*/2", hour="*", day_of_week="*", day_of_month="*", month_of_year="*", timezone="UTC"
    )
    PeriodicTask.objects.update_or_create(
        name=PERIODIC_TASK_NAME,
        defaults={"task": TASK_PATH, "crontab": schedule, "interval": None, "enabled": True},
    )


class IntakeConfig(AppConfig):
    """Lot 9 : demandes entrantes par formulaire public (5.1) et par e-mail (5.2)."""

    name = "plane_plus.intake"
    label = "plus_intake"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        post_migrate.connect(register_periodic_task, sender=self)
