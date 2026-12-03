# SPDX-License-Identifier: AGPL-3.0-only
from django.apps import AppConfig
from django.db.models.signals import post_migrate

PERIODIC_TASK_NAME = "plane-plus-cycles-automations"
TASK_PATH = "plane_plus.cycles.tasks.run_cycle_automations"


def register_periodic_task(sender, **kwargs):
    """Inscrit la tâche horaire dans django_celery_beat (idempotent).

    Plane utilise le DatabaseScheduler : la planification vit en base, pas dans
    beat_schedule. Toutes les heures, car les cycles se terminent à minuit dans
    le fuseau de chaque projet.
    """
    from django_celery_beat.models import CrontabSchedule, PeriodicTask

    schedule, _ = CrontabSchedule.objects.get_or_create(
        minute="5", hour="*", day_of_week="*", day_of_month="*", month_of_year="*", timezone="UTC"
    )
    PeriodicTask.objects.update_or_create(
        name=PERIODIC_TASK_NAME,
        defaults={"task": TASK_PATH, "crontab": schedule, "interval": None, "enabled": True},
    )


class CyclesConfig(AppConfig):
    """Lot 1 : cycles en cours, démarrage et arrêt manuels, report et planification automatiques, avancement."""

    name = "plane_plus.cycles"
    label = "plus_cycles"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        post_migrate.connect(register_periodic_task, sender=self)
