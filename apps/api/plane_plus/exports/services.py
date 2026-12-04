# SPDX-License-Identifier: AGPL-3.0-only
"""File d'export : demande, production (appelée par la tâche Celery), ménage."""

import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from . import registry, storage, writers
from .models import ExportJob
from .registry import ExportError

logger = logging.getLogger("plane.plus.exports")

RETENTION_DAYS = 7
# Une personne ne peut pas avoir plus de N exports en attente à la fois.
MAX_PENDING_PER_USER = 5


def request_export(user, workspace, kind_key: str, file_format: str, params: dict | None) -> ExportJob:
    """Contrôle la demande, l'enregistre et la met en file (après validation de la transaction)."""
    kind = registry.get(kind_key)
    if kind is None:
        raise ExportError(f"Type d'export inconnu : « {kind_key} ».")
    file_format = (file_format or "").lower()
    if file_format not in kind.formats:
        raise ExportError(f"Format « {file_format} » non proposé pour cet export ({', '.join(kind.formats)}).")
    if not isinstance(params or {}, dict):
        raise ExportError("Les paramètres de l'export doivent être un objet.")
    pending = ExportJob.objects.filter(
        workspace=workspace,
        requested_by=user,
        status__in=(ExportJob.STATUS_QUEUED, ExportJob.STATUS_PROCESSING),
    ).count()
    if pending >= MAX_PENDING_PER_USER:
        raise ExportError(f"Vous avez déjà {pending} exports en cours : attendez qu'ils se terminent.")
    cleaned = kind.validate(user, workspace, dict(params or {}))
    job = ExportJob.objects.create(
        workspace=workspace, requested_by=user, kind=kind.key, format=file_format, params=cleaned
    )
    from .tasks import run_export

    transaction.on_commit(lambda: run_export.delay(str(job.id)))
    return job


def produce(job: ExportJob) -> ExportJob:
    """Produit le fichier d'une demande et le dépose dans le stockage. Ne lève pas d'exception."""
    kind = registry.get(job.kind)
    job.status = ExportJob.STATUS_PROCESSING
    job.started_at = timezone.now()
    job.save(update_fields=["status", "started_at", "updated_at"])
    try:
        if kind is None:
            raise ExportError(f"Type d'export « {job.kind} » non disponible sur ce serveur.")
        if kind.render is not None:
            rendered = kind.render(job)
        else:
            tables = kind.build(job)
            tables = tables if isinstance(tables, list) else [tables]
            stem = kind.file_stem(job) if kind.file_stem else f"{kind.key}-{timezone.now():%Y%m%d-%H%M}"
            rendered = writers.write_tables(tables, job.format, stem)
        key = f"{job.workspace_id}/plus-exports/{job.id}/{rendered.file_name}"
        if not storage.upload(key, rendered.content, rendered.content_type):
            raise ExportError("Le fichier n'a pas pu être déposé dans le stockage.")
    except Exception as exc:  # noqa: BLE001 — toute erreur doit finir en « échec » lisible
        logger.exception("Export %s en échec", job.id)
        job.status = ExportJob.STATUS_FAILED
        job.error = str(exc) if isinstance(exc, ExportError) else "Erreur inattendue pendant la production du fichier."
        job.completed_at = timezone.now()
        job.save(update_fields=["status", "error", "completed_at", "updated_at"])
        return job
    now = timezone.now()
    job.status = ExportJob.STATUS_COMPLETED
    job.file_key = key
    job.file_name = rendered.file_name
    job.content_type = rendered.content_type
    job.file_size = len(rendered.content)
    job.row_count = rendered.row_count
    job.completed_at = now
    job.expires_at = now + timedelta(days=RETENTION_DAYS)
    job.error = ""
    job.save()
    return job


def download_link(job: ExportJob, request=None) -> str:
    if job.status == ExportJob.STATUS_EXPIRED:
        raise ExportError("Ce fichier a expiré : relancez l'export.")
    if job.status != ExportJob.STATUS_COMPLETED or not job.file_key:
        raise ExportError("Le fichier n'est pas encore prêt.")
    url = storage.download_url(job.file_key, job.file_name, request=request)
    if not url:
        raise ExportError("Lien de téléchargement indisponible : réessayez.")
    return url


def purge_expired(now=None) -> int:
    """Supprime les fichiers expirés du stockage et marque les demandes comme expirées."""
    now = now or timezone.now()
    jobs = list(ExportJob.objects.filter(status=ExportJob.STATUS_COMPLETED, expires_at__lte=now))
    if not jobs:
        return 0
    storage.delete([j.file_key for j in jobs if j.file_key])
    ExportJob.objects.filter(id__in=[j.id for j in jobs]).update(status=ExportJob.STATUS_EXPIRED, file_key="")
    return len(jobs)
