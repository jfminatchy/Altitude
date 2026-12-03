# SPDX-License-Identifier: AGPL-3.0-only
from django.db.models import F
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.app.views.base import BaseAPIView
from plane.db.models import Cycle, Project, ProjectMember

from . import services
from .models import CycleAutomationSettings, CycleDailySnapshot
from .serializers import (
    CycleAutomationSettingsSerializer,
    CycleDailySnapshotSerializer,
    CycleTransferLogSerializer,
)


def _cycle(slug, project_id, cycle_id):
    return (
        Cycle.objects.select_related("project", "workspace")
        .filter(workspace__slug=slug, project_id=project_id, id=cycle_id)
        .first()
    )


def _cycle_dates(cycle):
    return {"id": str(cycle.id), "start_date": cycle.start_date, "end_date": cycle.end_date}


def _error(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({"error": message}, status=code)


class WorkspaceActiveCyclesEndpoint(BaseAPIView):
    """1.1 : cycles en cours de tous les projets dont l'utilisateur est membre."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        project_ids = ProjectMember.objects.filter(workspace__slug=slug, member=request.user, is_active=True).values(
            "project_id"
        )
        cycles = (
            services.current_cycles()
            .filter(workspace__slug=slug, project_id__in=project_ids)
            .annotate(project_name=F("project__name"), project_identifier=F("project__identifier"))
            .order_by("project__name", "start_date")
            .values("id", "name", "project_id", "project_name", "project_identifier", "start_date", "end_date")
        )
        return Response(list(cycles), status=status.HTTP_200_OK)


class CycleAutomationSettingsEndpoint(BaseAPIView):
    """1.3 et 1.4 : réglages d'automatisation des cycles d'un projet."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        settings_ = CycleAutomationSettings.objects.filter(project_id=project_id).first()
        data = CycleAutomationSettingsSerializer(settings_ or CycleAutomationSettings()).data
        return Response(data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN])
    def patch(self, request, slug, project_id):
        project = Project.objects.filter(workspace__slug=slug, id=project_id).first()
        if project is None:
            return _error("Projet introuvable.", status.HTTP_404_NOT_FOUND)
        settings_ = CycleAutomationSettings.objects.filter(project=project).first() or CycleAutomationSettings(
            project=project
        )
        was_transferring = settings_.auto_transfer
        serializer = CycleAutomationSettingsSerializer(settings_, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        settings_ = serializer.save(owner=request.user)
        if settings_.auto_transfer and not was_transferring:
            settings_.auto_transfer_since = timezone.now()
            settings_.save(update_fields=["auto_transfer_since", "updated_at"])
        try:
            created = services.ensure_upcoming_cycles(settings_)
        except services.CycleActionError as exc:
            return _error(str(exc))
        data = CycleAutomationSettingsSerializer(settings_).data
        data["created_cycle_ids"] = [str(c.id) for c in created]
        return Response(data, status=status.HTTP_200_OK)


class CycleStartEndpoint(BaseAPIView):
    """1.2 : démarrer maintenant un cycle à venir."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, cycle_id):
        cycle = _cycle(slug, project_id, cycle_id)
        if cycle is None:
            return _error("Cycle introuvable.", status.HTTP_404_NOT_FOUND)
        try:
            services.start_cycle(cycle)
        except services.CycleActionError as exc:
            return _error(str(exc))
        return Response(_cycle_dates(cycle), status=status.HTTP_200_OK)


class CycleStopEndpoint(BaseAPIView):
    """1.2 : arrêter maintenant un cycle en cours, avec report éventuel des tâches non terminées."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, cycle_id):
        cycle = _cycle(slug, project_id, cycle_id)
        if cycle is None:
            return _error("Cycle introuvable.", status.HTTP_404_NOT_FOUND)
        transfer_to = None
        target_id = request.data.get("transfer_to_cycle_id")
        if target_id:
            transfer_to = _cycle(slug, project_id, target_id)
            if transfer_to is None:
                return _error("Cycle de destination introuvable.", status.HTTP_404_NOT_FOUND)
        try:
            cycle, log = services.stop_cycle(cycle, request.user.id, transfer_to=transfer_to)
        except services.CycleActionError as exc:
            return _error(str(exc))
        data = _cycle_dates(cycle)
        data["transfer"] = CycleTransferLogSerializer(log).data if log else None
        return Response(data, status=status.HTTP_200_OK)


class CycleDailyProgressEndpoint(BaseAPIView):
    """1.5 : relevés quotidiens par groupe d'état, plus l'état du moment pour un cycle en cours."""

    # Mêmes rôles que le détail d'un cycle dans Plane : les invités ne voient pas les comptes globaux.
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, cycle_id):
        cycle = _cycle(slug, project_id, cycle_id)
        if cycle is None:
            return _error("Cycle introuvable.", status.HTTP_404_NOT_FOUND)
        days = CycleDailySnapshotSerializer(CycleDailySnapshot.objects.filter(cycle=cycle), many=True).data
        now = timezone.now()
        if cycle.start_date and cycle.end_date and cycle.start_date <= now <= cycle.end_date:
            live = services.count_by_state_group(cycle)
            today = {
                "date": services.project_today(cycle.project, now).isoformat(),
                **live,
                "total": sum(live.values()),
            }
            days = [d for d in days if d["date"] != today["date"]] + [today]
        return Response(
            {"cycle_id": str(cycle.id), "start_date": cycle.start_date, "end_date": cycle.end_date, "days": days},
            status=status.HTTP_200_OK,
        )
