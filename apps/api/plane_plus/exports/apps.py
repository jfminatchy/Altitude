# SPDX-License-Identifier: AGPL-3.0-only
from django.apps import AppConfig
from django.db.models.signals import post_migrate

PERIODIC_TASK_NAME = "plane-plus-exports-cleanup"
TASK_PATH = "plane_plus.exports.tasks.purge_expired_exports"


def register_periodic_task(sender, **kwargs):
    """Inscrit le ménage quotidien des fichiers expirés dans django_celery_beat (idempotent)."""
    from django_celery_beat.models import CrontabSchedule, PeriodicTask

    schedule, _ = CrontabSchedule.objects.get_or_create(
        minute="20", hour="3", day_of_week="*", day_of_month="*", month_of_year="*", timezone="UTC"
    )
    PeriodicTask.objects.update_or_create(
        name=PERIODIC_TASK_NAME,
        defaults={"task": TASK_PATH, "crontab": schedule, "interval": None, "enabled": True},
    )


class ExportsConfig(AppConfig):
    """Lot 3 (3.6) : file d'export en tâche de fond, réutilisable par les autres lots.

    Les types d'export sont déclarés par les applications qui les fournissent
    (voir plane_plus.exports.registry et docs/plane-plus/lot-3-temps.md).
    """

    name = "plane_plus.exports"
    label = "plus_exports"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        post_migrate.connect(register_periodic_task, sender=self)
