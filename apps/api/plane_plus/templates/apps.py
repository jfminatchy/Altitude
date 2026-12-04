# SPDX-License-Identifier: AGPL-3.0-only
from django.apps import AppConfig
from django.db.models.signals import post_migrate

PERIODIC_TASK_NAME = "plane-plus-recurring-work-items"
TASK_PATH = "plane_plus.templates.tasks.run_recurrences"


def register_periodic_task(sender, **kwargs):
    """Inscrit la tâche horaire des tâches récurrentes dans django_celery_beat (idempotent).

    Toutes les heures : chaque projet a son fuseau, une occurrence est due quand
    le jour commence dans le fuseau du projet.
    """
    from django_celery_beat.models import CrontabSchedule, PeriodicTask

    schedule, _ = CrontabSchedule.objects.get_or_create(
        minute="10", hour="*", day_of_week="*", day_of_month="*", month_of_year="*", timezone="UTC"
    )
    PeriodicTask.objects.update_or_create(
        name=PERIODIC_TASK_NAME,
        defaults={"task": TASK_PATH, "crontab": schedule, "interval": None, "enabled": True},
    )


class TemplatesConfig(AppConfig):
    """Lot 2 : modèles de tâches, de pages et de projets ; tâches récurrentes."""

    name = "plane_plus.templates"
    label = "plus_templates"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        post_migrate.connect(register_periodic_task, sender=self)
