# SPDX-License-Identifier: AGPL-3.0-only
from rest_framework import serializers, status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Workspace

from plane_plus.core.api import PlusAPIView

from . import registry, services
from .models import ExportJob
from .registry import ExportError


class ExportJobSerializer(serializers.ModelSerializer):
    kind_label = serializers.SerializerMethodField()

    class Meta:
        model = ExportJob
        fields = (
            "id",
            "kind",
            "kind_label",
            "format",
            "params",
            "status",
            "error",
            "file_name",
            "file_size",
            "row_count",
            "created_at",
            "started_at",
            "completed_at",
            "expires_at",
        )

    def get_kind_label(self, obj):
        kind = registry.get(obj.kind)
        return kind.label if kind else obj.kind


def _error(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({"error": message}, status=code)


def _job(slug, user, job_id):
    return ExportJob.objects.filter(workspace__slug=slug, requested_by=user, id=job_id).first()


class ExportKindsEndpoint(PlusAPIView):
    """Types d'export disponibles sur l'instance et leurs formats."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        return Response(
            [
                {"key": k.key, "label": k.label, "formats": list(k.formats), "description": k.description}
                for k in registry.all_kinds()
            ]
        )


class ExportJobsEndpoint(PlusAPIView):
    """Exports demandés par l'utilisateur dans l'espace ; POST met un nouvel export en file."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        jobs = ExportJob.objects.filter(workspace__slug=slug, requested_by=request.user)
        kind = request.query_params.get("kind")
        if kind:
            jobs = jobs.filter(kind=kind)
        return Response(ExportJobSerializer(jobs[:50], many=True).data)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        try:
            job = services.request_export(
                request.user,
                workspace,
                request.data.get("kind", ""),
                request.data.get("format", ""),
                request.data.get("params") or {},
            )
        except ExportError as exc:
            return _error(str(exc))
        return Response(ExportJobSerializer(job).data, status=status.HTTP_201_CREATED)


class ExportJobDetailEndpoint(PlusAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, job_id):
        job = _job(slug, request.user, job_id)
        if job is None:
            return _error("Export introuvable.", status.HTTP_404_NOT_FOUND)
        return Response(ExportJobSerializer(job).data)


class ExportJobDownloadEndpoint(PlusAPIView):
    """Lien de téléchargement temporaire (15 minutes) du fichier produit."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, job_id):
        job = _job(slug, request.user, job_id)
        if job is None:
            return _error("Export introuvable.", status.HTTP_404_NOT_FOUND)
        try:
            url = services.download_link(job, request=request)
        except ExportError as exc:
            return _error(str(exc))
        return Response({"url": url, "file_name": job.file_name, "expires_in": services.storage.LINK_SECONDS})
