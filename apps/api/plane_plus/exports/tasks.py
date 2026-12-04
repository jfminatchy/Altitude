# SPDX-License-Identifier: AGPL-3.0-only
from celery import shared_task

from .models import ExportJob
from .services import produce, purge_expired


@shared_task
def run_export(job_id: str):
    """Produit le fichier d'une demande d'export (worker Celery de Plane)."""
    job = ExportJob.objects.filter(id=job_id, status=ExportJob.STATUS_QUEUED).first()
    if job is not None:
        produce(job)


@shared_task
def purge_expired_exports():
    """Chaque nuit : retire du stockage les fichiers de plus de 7 jours."""
    return purge_expired()
