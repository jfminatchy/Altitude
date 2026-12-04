# SPDX-License-Identifier: AGPL-3.0-only
from django.apps import AppConfig
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db.models.signals import post_migrate

PERIODIC_TASK_NAME = "plane-plus-pagesearch-reindex"
TASK_PATH = "plane_plus.pagesearch.tasks.reindex_stale_pages"


def register_periodic_task(sender, **kwargs):
    """Inscrit le rattrapage nocturne de l'index dans django_celery_beat (idempotent)."""
    from django_celery_beat.models import CrontabSchedule, PeriodicTask

    schedule, _ = CrontabSchedule.objects.get_or_create(
        minute="40", hour="3", day_of_week="*", day_of_month="*", month_of_year="*", timezone="UTC"
    )
    PeriodicTask.objects.update_or_create(
        name=PERIODIC_TASK_NAME,
        defaults={"task": TASK_PATH, "crontab": schedule, "interval": None, "enabled": True},
    )


class PageSearchConfig(AppConfig):
    """Lot 8 : recherche plein texte des pages (4.7), exports de pages (4.11), statistiques (4.12).

    S'appuie sur les droits du wiki (plane_plus.wiki.access) et, si elle est activée, sur la file
    d'export du lot 3 (plane_plus.exports) où il déclare le type d'export « pages ».
    """

    name = "plane_plus.pagesearch"
    label = "plus_pagesearch"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        if "plane_plus.wiki" not in settings.INSTALLED_APPS:
            raise ImproperlyConfigured(
                "plane_plus.pagesearch a besoin de plane_plus.wiki (droits des pages) : "
                "ajoutez-le à PLANE_EXTRA_APPS, avant plane_plus.pagesearch."
            )
        from . import signals  # noqa: F401 — branche la mise à jour de l'index

        post_migrate.connect(register_periodic_task, sender=self)
        if "plane_plus.exports" in settings.INSTALLED_APPS:
            from .exporting import register_export_kind

            register_export_kind()
