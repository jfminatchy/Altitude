# SPDX-License-Identifier: AGPL-3.0-only
"""Vues du lot 4. Une même vue sert le front (session), l'API et le MCP (clé d'API).

Le rôle est vérifié par allow_permission de Plane ; les règles fines (auteur d'une mise à jour,
administrateur du projet) par les services.
"""

from django.db.models import Count, Q
from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Module, Project, ProjectMember, Workspace

from plane_plus.core.api import PlusAPIView

from . import services
from .models import Milestone, MilestoneWorkItem, ProjectPilotage, ProjectState, StatusUpdate, UpdateComment
from .serializers import (
    comment_payload,
    cycle_summary,
    milestone_payload,
    milestone_work_item_payload,
    milestones_payload,
    pilotage_payload,
    state_payload,
    update_payload,
)

ALL_ROLES = [ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST]
TEAM = [ROLE.ADMIN, ROLE.MEMBER]


class PilotageView(PlusAPIView):
    """Convertit les refus métier en réponses : 400 {"error": ...} ou 404."""

    def handle_exception(self, exc):
        if isinstance(exc, services.PilotageNotFound):
            return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        if isinstance(exc, services.PilotageError):
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return super().handle_exception(exc)

    @staticmethod
    def workspace(slug):
        workspace = Workspace.objects.filter(slug=slug).first()
        if workspace is None:
            raise services.PilotageNotFound("Espace de travail introuvable.")
        return workspace

    @staticmethod
    def project(slug, project_id):
        project = Project.objects.filter(workspace__slug=slug, id=project_id).first()
        if project is None:
            raise services.PilotageNotFound("Projet introuvable.")
        return project

    @staticmethod
    def milestone(slug, project_id, milestone_id):
        milestone = (
            Milestone.objects.select_related("project")
            .filter(workspace__slug=slug, project_id=project_id, id=milestone_id)
            .first()
        )
        if milestone is None:
            raise services.PilotageNotFound("Jalon introuvable.")
        return milestone

    @staticmethod
    def update(slug, project_id, update_id):
        update = (
            StatusUpdate.objects.select_related("created_by", "cycle", "module")
            .filter(workspace__slug=slug, project_id=project_id, id=update_id)
            .annotate(comment_count=Count("comments"))
            .first()
        )
        if update is None:
            raise services.PilotageNotFound("Mise à jour introuvable.")
        return update


# --- 1.15 États de projet (chemins du SDK : WorkspaceProjectStates) ------------------------


class ProjectStatesEndpoint(PilotageView):
    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug):
        workspace = self.workspace(slug)
        states = services.workspace_states(workspace.id)
        default = states.filter(default=True).first()
        counts = dict(
            ProjectPilotage.objects.filter(project__workspace=workspace, project__archived_at__isnull=True)
            .exclude(state__isnull=True)
            .values_list("state_id")
            .annotate(n=Count("id"))
        )
        # Les projets sans état reçu sont dans l'état par défaut.
        without = (
            Project.objects.filter(workspace=workspace, archived_at__isnull=True)
            .filter(Q(plus_pilotage__isnull=True) | Q(plus_pilotage__state__isnull=True))
            .count()
        )
        return Response(
            [state_payload(s, counts.get(s.id, 0) + (without if default and s.id == default.id else 0)) for s in states]
        )

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        state = services.create_state(self.workspace(slug).id, request.data)
        return Response(state_payload(state), status=status.HTTP_201_CREATED)


class ProjectStateDetailEndpoint(PilotageView):
    def state(self, slug, state_id):
        state = ProjectState.objects.filter(workspace__slug=slug, id=state_id).first()
        if state is None:
            raise services.PilotageNotFound("État de projet introuvable.")
        return state

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, state_id):
        return Response(state_payload(self.state(slug, state_id)))

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug, state_id):
        return Response(state_payload(services.update_state(self.state(slug, state_id), request.data)))

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, state_id):
        services.delete_state(self.state(slug, state_id))
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceProjectsPilotageEndpoint(PilotageView):
    """État et dates de chaque projet visible (liste des projets, filtre par état)."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug):
        workspace = self.workspace(slug)
        default = services.default_state(workspace.id)
        member_of = ProjectMember.objects.filter(workspace=workspace, member=request.user, is_active=True).values(
            "project_id"
        )
        projects = Project.objects.filter(workspace=workspace).filter(Q(id__in=member_of) | Q(network=2))
        pilotages = {
            p.project_id: p for p in ProjectPilotage.objects.filter(project__in=projects).select_related("state")
        }
        rows = []
        for project in projects.order_by("name"):
            pilotage = pilotages.get(project.id) or ProjectPilotage(project=project)
            rows.append(pilotage_payload(pilotage, services.effective_state(pilotage, workspace.id, default)))
        state_id = request.query_params.get("state_id")
        group = request.query_params.get("group")
        if state_id:
            rows = [r for r in rows if r["state_id"] == state_id]
        if group:
            rows = [r for r in rows if r["state"] and r["state"]["group"] == group]
        return Response(rows)


class ProjectPilotageEndpoint(PilotageView):
    """État et dates d'un projet. PATCH : {"state_id", "start_date", "target_date", "updates_enabled"}."""

    @allow_permission(ALL_ROLES)
    def get(self, request, slug, project_id):
        project = self.project(slug, project_id)
        pilotage = services.pilotage_of(project)
        return Response(pilotage_payload(pilotage, services.effective_state(pilotage, project.workspace_id)))

    @allow_permission([ROLE.ADMIN])
    def patch(self, request, slug, project_id):
        project = self.project(slug, project_id)
        pilotage = services.update_pilotage(project, request.data)
        return Response(pilotage_payload(pilotage, services.effective_state(pilotage, project.workspace_id)))


class ProjectFeaturesEndpoint(PilotageView):
    """Chemin du SDK (projects.get_features / update_features) : fonctionnalités d'un projet."""

    @allow_permission(ALL_ROLES)
    def get(self, request, slug, project_id):
        return Response(services.features(self.project(slug, project_id)))

    @allow_permission([ROLE.ADMIN])
    def patch(self, request, slug, project_id):
        return Response(services.update_features(self.project(slug, project_id), request.data))


# --- 1.12 et 1.13 Vues d'ensemble --------------------------------------------------------


def _latest_updates(user, project_id, limit=3, **filters):
    return [update_payload(u, user) for u in services.updates_of(project_id, **filters)[:limit]]


class ProjectOverviewEndpoint(PilotageView):
    @allow_permission(TEAM)
    def get(self, request, slug, project_id):
        project = self.project(slug, project_id)
        pilotage = services.pilotage_of(project)
        cycle, is_current = services.current_or_next_cycle(project.id)
        health = services.updates_of(project.id, scope="project").first()
        lead = project.project_lead
        return Response(
            {
                "project": {
                    "id": str(project.id),
                    "name": project.name,
                    "identifier": project.identifier,
                    "description": project.description,
                    "network": project.network,
                    "created_at": project.created_at,
                    "archived_at": project.archived_at,
                },
                "lead": {"id": str(lead.id), "display_name": lead.display_name} if lead else None,
                "pilotage": pilotage_payload(pilotage, services.effective_state(pilotage, project.workspace_id)),
                "health": health.status if health else None,
                "progress": services.progress(services.project_issues(project.id)),
                "cycle": cycle_summary(cycle, is_current) if project.cycle_view else None,
                "modules": services.modules_by_status(project.id) if project.module_view else None,
                "milestones": milestones_payload(project.plus_milestones.all()),
                "latest_updates": _latest_updates(request.user, project.id) if pilotage.updates_enabled else [],
                "members": services.members_of(project.id),
            }
        )


class ModuleOverviewEndpoint(PilotageView):
    @allow_permission(TEAM)
    def get(self, request, slug, project_id, module_id):
        project = self.project(slug, project_id)
        module = Module.objects.filter(project=project, id=module_id).select_related("lead").first()
        if module is None:
            raise services.PilotageNotFound("Module introuvable.")
        issues = services.module_issues(module)
        member_ids = [str(i) for i in module.members.values_list("id", flat=True)]
        pilotage = services.pilotage_of(project)
        return Response(
            {
                "module": {
                    "id": str(module.id),
                    "name": module.name,
                    "description": module.description,
                    "status": module.status,
                    "start_date": module.start_date,
                    "target_date": module.target_date,
                    "archived_at": module.archived_at,
                },
                "project": {"id": str(project.id), "name": project.name, "identifier": project.identifier},
                "lead": {"id": str(module.lead.id), "display_name": module.lead.display_name} if module.lead else None,
                "member_ids": member_ids,
                "progress": services.progress(issues),
                "by_assignee": services.progress_by_assignee(issues),
                "health": (
                    services.updates_of(project.id, module_id=module.id).values_list("status", flat=True).first()
                ),
                "updates_enabled": pilotage.updates_enabled,
                "latest_updates": _latest_updates(request.user, project.id, module_id=module.id),
            }
        )


# --- 1.17 Jalons (chemins du SDK : Milestones) -------------------------------------------


class MilestonesEndpoint(PilotageView):
    @allow_permission(TEAM)
    def get(self, request, slug, project_id):
        project = self.project(slug, project_id)
        return self.paginate(
            request=request,
            queryset=Milestone.objects.filter(project=project).order_by("target_date", "created_at", "id"),
            on_results=milestones_payload,
            default_per_page=100,
            max_per_page=100,
        )

    @allow_permission(TEAM)
    def post(self, request, slug, project_id):
        milestone = services.create_milestone(request.user, self.project(slug, project_id), request.data)
        return Response(milestone_payload(milestone), status=status.HTTP_201_CREATED)


class MilestoneDetailEndpoint(PilotageView):
    @allow_permission(TEAM)
    def get(self, request, slug, project_id, milestone_id):
        return Response(milestone_payload(self.milestone(slug, project_id, milestone_id)))

    @allow_permission(TEAM)
    def patch(self, request, slug, project_id, milestone_id):
        milestone = services.update_milestone(self.milestone(slug, project_id, milestone_id), request.data)
        return Response(milestone_payload(milestone))

    @allow_permission(TEAM)
    def delete(self, request, slug, project_id, milestone_id):
        milestone = self.milestone(slug, project_id, milestone_id)
        if not services.can_delete(request.user, milestone, project_id):
            raise services.PilotageError(
                "Seuls l'auteur du jalon et les administrateurs du projet peuvent le supprimer."
            )
        milestone.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MilestoneWorkItemsEndpoint(PilotageView):
    """GET : tâches du jalon (paginées). POST / DELETE : {"issues": [<id>, …]}."""

    @allow_permission(TEAM)
    def get(self, request, slug, project_id, milestone_id):
        milestone = self.milestone(slug, project_id, milestone_id)
        links = (
            MilestoneWorkItem.objects.filter(milestone=milestone, issue__deleted_at__isnull=True)
            .select_related("issue", "issue__state", "issue__project")
            .order_by("issue__sequence_id", "id")
        )
        return self.paginate(
            request=request,
            queryset=links,
            on_results=lambda rows: [milestone_work_item_payload(link) for link in rows],
            default_per_page=100,
            max_per_page=100,
        )

    @allow_permission(TEAM)
    def post(self, request, slug, project_id, milestone_id):
        milestone = self.milestone(slug, project_id, milestone_id)
        issue_ids = services.add_work_items(milestone, request.data.get("issues"))
        links = MilestoneWorkItem.objects.filter(issue_id__in=issue_ids).select_related(
            "issue", "issue__state", "issue__project"
        )
        return Response([milestone_work_item_payload(link) for link in links], status=status.HTTP_201_CREATED)

    @allow_permission(TEAM)
    def delete(self, request, slug, project_id, milestone_id):
        services.remove_work_items(self.milestone(slug, project_id, milestone_id), request.data.get("issues"))
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- 1.16 Mises à jour -------------------------------------------------------------------


class UpdatesEndpoint(PilotageView):
    """GET ?cycle_id= | ?module_id= | ?scope=project, ?limit= (50 par défaut). POST : publie."""

    @allow_permission(TEAM)
    def get(self, request, slug, project_id):
        project = self.project(slug, project_id)
        params = request.query_params
        try:
            limit = max(1, min(int(params.get("limit", 50)), 200))
        except ValueError:
            raise services.PilotageError("limit doit être un nombre.") from None
        updates = services.updates_of(
            project.id, cycle_id=params.get("cycle_id"), module_id=params.get("module_id"), scope=params.get("scope")
        )[:limit]
        return Response([update_payload(u, request.user) for u in updates])

    @allow_permission(TEAM)
    def post(self, request, slug, project_id):
        update = services.create_update(request.user, self.project(slug, project_id), request.data)
        update.comment_count = 0
        return Response(update_payload(update, request.user), status=status.HTTP_201_CREATED)


class UpdateDetailEndpoint(PilotageView):
    @allow_permission(TEAM)
    def get(self, request, slug, project_id, update_id):
        return Response(update_payload(self.update(slug, project_id, update_id), request.user))

    @allow_permission(TEAM)
    def patch(self, request, slug, project_id, update_id):
        update = services.edit_update(request.user, self.update(slug, project_id, update_id), request.data)
        return Response(update_payload(update, request.user))

    @allow_permission(TEAM)
    def delete(self, request, slug, project_id, update_id):
        services.delete_update(request.user, self.update(slug, project_id, update_id))
        return Response(status=status.HTTP_204_NO_CONTENT)


class UpdateCommentsEndpoint(PilotageView):
    @allow_permission(TEAM)
    def get(self, request, slug, project_id, update_id):
        update = self.update(slug, project_id, update_id)
        comments = update.comments.select_related("created_by")
        return Response([comment_payload(c, request.user, update.project_id) for c in comments])

    @allow_permission(TEAM)
    def post(self, request, slug, project_id, update_id):
        update = self.update(slug, project_id, update_id)
        comment = services.add_comment(request.user, update, request.data)
        return Response(comment_payload(comment, request.user, update.project_id), status=status.HTTP_201_CREATED)


class UpdateCommentDetailEndpoint(PilotageView):
    @allow_permission(TEAM)
    def delete(self, request, slug, project_id, update_id, comment_id):
        comment = (
            UpdateComment.objects.select_related("update")
            .filter(update__workspace__slug=slug, update__project_id=project_id, update_id=update_id, id=comment_id)
            .first()
        )
        if comment is None:
            raise services.PilotageNotFound("Commentaire introuvable.")
        services.delete_comment(request.user, comment)
        return Response(status=status.HTTP_204_NO_CONTENT)
