# SPDX-License-Identifier: AGPL-3.0-only
from django.apps import AppConfig
from django.db.models.signals import post_migrate

PERIODIC_TASK_NAME = "plane-plus-events-purge"
TASK_PATH = "plane_plus.events.tasks.purge_events"


def register_periodic_task(sender, **kwargs):
    """Purge nocturne du journal (durée de conservation de chaque espace), inscrite dans django_celery_beat."""
    from django_celery_beat.models import CrontabSchedule, PeriodicTask

    schedule, _ = CrontabSchedule.objects.get_or_create(
        minute="20", hour="3", day_of_week="*", day_of_month="*", month_of_year="*", timezone="UTC"
    )
    PeriodicTask.objects.update_or_create(
        name=PERIODIC_TASK_NAME,
        defaults={"task": TASK_PATH, "crontab": schedule, "interval": None, "enabled": True},
    )


class EventsConfig(AppConfig):
    """Lot 11 : flux d'événements commun (signaux Django -> plus_events -> abonnés) et journal d'audit (6.10)."""

    name = "plane_plus.events"
    label = "plus_events"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from django.conf import settings

        from . import signals

        signals.connect()
        post_migrate.connect(register_periodic_task, sender=self)
        if "plane_plus.exports" in settings.INSTALLED_APPS:
            from .exports import register_kinds

            register_kinds()
