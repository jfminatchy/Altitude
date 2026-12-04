# SPDX-License-Identifier: AGPL-3.0-only
import uuid

from django.conf import settings
from django.db import models


class ExportJob(models.Model):
    """Une demande d'export : mise en file, produite par Celery, téléchargeable quelques jours."""

    STATUS_QUEUED = "queued"
    STATUS_PROCESSING = "processing"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"
    STATUS_EXPIRED = "expired"
    STATUS_CHOICES = (
        (STATUS_QUEUED, "En file"),
        (STATUS_PROCESSING, "En cours"),
        (STATUS_COMPLETED, "Prêt"),
        (STATUS_FAILED, "Échec"),
        (STATUS_EXPIRED, "Expiré"),
    )

    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plus_export_jobs")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    # Type d'export déclaré dans le registre (ex. « worklogs ») et format de fichier (ex. « xlsx »).
    kind = models.CharField(max_length=60)
    format = models.CharField(max_length=20)
    # Paramètres validés par le type d'export (filtres) : relus tels quels par la tâche Celery.
    params = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_QUEUED)
    error = models.TextField(blank=True, default="")
    file_key = models.CharField(max_length=500, blank=True, default="")
    file_name = models.CharField(max_length=255, blank=True, default="")
    content_type = models.CharField(max_length=120, blank=True, default="")
    file_size = models.PositiveIntegerField(default=0)
    row_count = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "plus_export_jobs"
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["workspace", "requested_by", "-created_at"], name="plus_export_ws_user_idx")]
