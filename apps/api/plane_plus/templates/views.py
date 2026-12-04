# SPDX-License-Identifier: AGPL-3.0-only
"""Routes du lot 2. Trois familles de chemins, une seule logique (services.py) :

- api/plus/templates/... : le front, l'API et l'outil MCP plus_template ;
- api/v1/... : chemins du SDK plane-sdk v1 (project_templates, workspace_templates), utilisés par
  l'outil MCP officiel `template` ;
- api/v2/... : chemins du SDK v2 (work_item_templates, avec l'action `use`).
"""

from django.db.models import Q
from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Issue, Page, Project, ProjectMember, Workspace

from plane_plus.core.api import PlusAPIView

from . import recurrence as recurrences
from . import services
from .models import Recurrence, Template
from .serializers import (
    RecurrenceSerializer,
    page_to_dict,
    project_to_dict,
    template_to_dict,
    work_item_to_v2,
)

TYPES = (Template.WORK_ITEM, Template.PAGE, Template.PROJECT)
V2_ORDERING = {"name", "-name", "created_at", "-created_at", "updated_at", "-updated_at"}
V2_MAX_PER_PAGE = 100


def _error(message, code=status.HTTP_400_BAD_REQUEST, **extra):
    return Response({"error": message, **extra}, status=code)


def _not_found(what="Modèle"):
    return _error(f"{what} introuvable.", status.HTTP_404_NOT_FOUND)


def _workspace(slug):
    return Workspace.objects.filter(slug=slug).first()


def _member_project_ids(slug, user):
    return ProjectMember.objects.filter(
        workspace__slug=slug, member=user, is_active=True, project__archived_at__isnull=True
    ).values("project_id")


def _project(slug, project_id):
    return Project.objects.filter(workspace__slug=slug, id=project_id, archived_at__isnull=True).first()


def _type_param(request):
    value = request.query_params.get("type")
    if value and value not in TYPES:
        return None, _error(f"Type de modèle inconnu « {value} » : work_item, page ou project.")
    return value, None


def _bool_param(request, name):
    return str(request.query_params.get(name, "")).lower() in ("1", "true", "yes", "oui")


def _render_list(templates, envelope, request):
    if envelope != "v2":
        return Response([template_to_dict(t) for t in templates], status=status.HTTP_200_OK)
    # Enveloppe « offset » de l'API v2 (models/v2/common.py:OffsetPage du SDK).
    if request.query_params.get("is_published") in ("true", "false"):
        templates = templates.filter(is_published=request.query_params["is_published"] == "true")
    order = request.query_params.get("order_by")
    if order in V2_ORDERING:
        templates = templates.order_by(order)
    try:
        per_page = min(max(int(request.query_params.get("per_page", 20)), 1), V2_MAX_PER_PAGE)
        offset = max(int(request.query_params.get("offset", 0)), 0)
    except ValueError:
        return _error("per_page et offset sont des nombres entiers.")
    total = templates.count()
    rows = [template_to_dict(t) for t in templates[offset : offset + per_page]]
    return Response(
        {
            "data": rows,
            "pagination": {"style": "offset"},
            "next": offset + per_page if offset + per_page < total else None,
            "previous": max(offset - per_page, 0) if offset > 0 else None,
            "total_count": total,
        },
        status=status.HTTP_200_OK,
    )


# --- Modèles de l'espace de travail ---------------------------------------------------------


class WorkspaceTemplatesEndpoint(PlusAPIView):
    """Modèles de l'espace (sans projet). La liste peut inclure ceux des projets de l'utilisateur.

    template_type : fixé par la route (SDK) ou choisi par ?type= / « template_type » (route plus).
    """

    template_type = None
    envelope = "list"
    # v1 : la liste de l'espace est « la vue large » (modèles des projets compris, champ project non nul).
    include_projects = False

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        template_type, error = (self.template_type, None) if self.template_type else _type_param(request)
        if error:
            return error
        scope = Q(project__isnull=True)
        if self.include_projects or _bool_param(request, "include_projects"):
            scope |= Q(project_id__in=_member_project_ids(slug, request.user))
        templates = Template.objects.filter(scope, workspace__slug=slug)
        if template_type:
            templates = templates.filter(template_type=template_type)
        return _render_list(templates, self.envelope, request)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        template_type = self.template_type or request.data.get("template_type")
        try:
            template = services.create_template(_workspace(slug), None, template_type, request.data, request.user)
        except services.TemplateError as exc:
            return _error(str(exc))
        return Response(template_to_dict(template), status=status.HTTP_201_CREATED)


class WorkspaceTemplateDetailEndpoint(PlusAPIView):
    template_type = None

    def _get(self, slug, template_id, reader=None):
        """Modèle de l'espace ; en lecture, aussi ceux des projets dont le lecteur est membre."""
        scope = Q(project__isnull=True)
        if reader is not None:
            scope |= Q(project_id__in=_member_project_ids(slug, reader))
        templates = Template.objects.filter(scope, workspace__slug=slug, id=template_id)
        if self.template_type:
            templates = templates.filter(template_type=self.template_type)
        return templates.first()

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, template_id):
        template = self._get(slug, template_id, reader=request.user)
        return Response(template_to_dict(template)) if template else _not_found()

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug, template_id):
        template = self._get(slug, template_id)
        if template is None:
            return _not_found()
        try:
            template = services.update_template(template, request.data, request.user)
        except services.TemplateError as exc:
            return _error(str(exc))
        return Response(template_to_dict(template))

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, template_id):
        template = self._get(slug, template_id)
        if template is None:
            return _not_found()
        template.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceTemplateUseEndpoint(PlusAPIView):
    """Créer depuis un modèle de l'espace : une tâche ou une page (project_id obligatoire), ou un projet."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug, template_id):
        template = Template.objects.filter(workspace__slug=slug, id=template_id).first()
        if template is None or (
            template.project_id
            and not _member_project_ids(slug, request.user).filter(project_id=template.project_id).exists()
        ):
            return _not_found()
        try:
            if template.template_type == Template.PROJECT:
                project = services.create_project(template.workspace, template, request.user, request.data)
                return Response(project_to_dict(project), status=status.HTTP_201_CREATED)
            project = services.project_for_user(slug, request.data.get("project_id"), request.user)
            if project is None:
                return _error("Choisissez un projet dont vous êtes membre (project_id).")
            return _use_in_project(template, project, request)
        except services.ProjectCreationError as exc:
            return _error(str(exc), **{k: v for k, v in exc.fields.items() if k != "error"})
        except services.TemplateError as exc:
            return _error(str(exc))


def _use_in_project(template, project, request):
    name = request.data.get("name") or None
    if template.template_type == Template.WORK_ITEM:
        issue = services.use_work_item_template(template, project, request.user, name=name)
        return Response(work_item_to_v2(issue), status=status.HTTP_201_CREATED)
    if template.template_type == Template.PAGE:
        page = services.use_page_template(template, project, request.user, name=name)
        return Response(page_to_dict(page, project.id), status=status.HTTP_201_CREATED)
    return _error("Un modèle de projet crée un projet : utilisez la route de l'espace de travail.")


class ProjectSaveAsTemplateEndpoint(PlusAPIView):
    """2.6 : enregistrer un projet existant comme modèle de projet (modèle de l'espace)."""

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug, project_id):
        project = services.project_for_user(slug, project_id, request.user)
        if project is None:
            return _not_found("Projet")
        data = {
            "name": request.data.get("name") or project.name,
            "short_description": request.data.get("short_description") or "",
            "logo_props": project.logo_props or {},
            "template_data": services.snapshot_project(
                project, include_work_items=bool(request.data.get("include_work_items"))
            ),
        }
        try:
            template = services.create_template(project.workspace, None, Template.PROJECT, data, request.user)
        except services.TemplateError as exc:
            return _error(str(exc))
        return Response(template_to_dict(template), status=status.HTTP_201_CREATED)


# --- Modèles d'un projet ----------------------------------------------------------------


class ProjectTemplatesEndpoint(PlusAPIView):
    template_type = None
    envelope = "list"

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        template_type, error = (self.template_type, None) if self.template_type else _type_param(request)
        if error:
            return error
        scope = Q(project_id=project_id)
        if _bool_param(request, "include_workspace"):
            scope |= Q(project__isnull=True)
        templates = Template.objects.filter(scope, workspace__slug=slug)
        if template_type:
            templates = templates.filter(template_type=template_type)
        return _render_list(templates, self.envelope, request)

    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id):
        project = _project(slug, project_id)
        if project is None:
            return _not_found("Projet")
        template_type = self.template_type or request.data.get("template_type")
        try:
            template = services.create_template(project.workspace, project, template_type, request.data, request.user)
        except services.TemplateError as exc:
            return _error(str(exc))
        return Response(template_to_dict(template), status=status.HTTP_201_CREATED)


def _project_template(slug, project_id, template_id, template_type=None, with_workspace=False):
    scope = Q(project_id=project_id) | Q(project__isnull=True) if with_workspace else Q(project_id=project_id)
    templates = Template.objects.filter(scope, workspace__slug=slug, id=template_id)
    if template_type:
        templates = templates.filter(template_type=template_type)
    return templates.first()


class ProjectTemplateDetailEndpoint(PlusAPIView):
    template_type = None

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, template_id):
        template = _project_template(slug, project_id, template_id, self.template_type, with_workspace=True)
        return Response(template_to_dict(template)) if template else _not_found()

    @allow_permission([ROLE.ADMIN])
    def patch(self, request, slug, project_id, template_id):
        template = _project_template(slug, project_id, template_id, self.template_type)
        if template is None:
            return _not_found()
        try:
            template = services.update_template(template, request.data, request.user)
        except services.TemplateError as exc:
            return _error(str(exc))
        return Response(template_to_dict(template))

    @allow_permission([ROLE.ADMIN])
    def delete(self, request, slug, project_id, template_id):
        template = _project_template(slug, project_id, template_id, self.template_type)
        if template is None:
            return _not_found()
        template.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProjectTemplateUseEndpoint(PlusAPIView):
    """2.5 et 4.3 : créer une tâche ou une page dans ce projet depuis un modèle (du projet ou de l'espace).

    Même route que l'action `use` du SDK v2 ; « project_id » dans le corps choisit un autre projet.
    """

    template_type = None

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, template_id):
        project = _project(slug, project_id)
        target_id = request.data.get("project_id")
        if target_id and str(target_id) != str(project_id):
            project = services.project_for_user(slug, target_id, request.user)
            if project is None:
                return _error("Projet de destination introuvable ou vous n'en êtes pas membre.")
        template = _project_template(slug, project_id, template_id, self.template_type, with_workspace=True)
        if template is None or project is None:
            return _not_found()
        try:
            return _use_in_project(template, project, request)
        except services.TemplateError as exc:
            return _error(str(exc))


class TemplateSubWorkItemsEndpoint(PlusAPIView):
    """Sous-tâches d'un modèle ajoutées à une tâche que le formulaire de Plane vient de créer."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, template_id):
        template = _project_template(slug, project_id, template_id, Template.WORK_ITEM, with_workspace=True)
        parent_id = request.data.get("parent_id")
        parent = (
            Issue.issue_objects.filter(project_id=project_id, workspace__slug=slug, id=parent_id).first()
            if services.is_uuid(parent_id)
            else None
        )
        if template is None:
            return _not_found()
        if parent is None:
            return _not_found("Tâche parente")
        try:
            created = services.create_sub_work_items(template, parent, request.user)
        except services.TemplateError as exc:
            return _error(str(exc))
        return Response([work_item_to_v2(issue) for issue in created], status=status.HTTP_201_CREATED)


class WorkItemSaveAsTemplateEndpoint(PlusAPIView):
    """2.5 : enregistrer une tâche existante (et ses sous-tâches) comme modèle du projet."""

    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id, issue_id):
        issue = Issue.issue_objects.filter(project_id=project_id, workspace__slug=slug, id=issue_id).first()
        if issue is None:
            return _not_found("Tâche")
        data = {
            "name": request.data.get("name") or issue.name,
            "short_description": request.data.get("short_description") or "",
            "template_data": services.snapshot_work_item(issue),
        }
        try:
            template = services.create_template(issue.workspace, issue.project, Template.WORK_ITEM, data, request.user)
        except services.TemplateError as exc:
            return _error(str(exc))
        return Response(template_to_dict(template), status=status.HTTP_201_CREATED)


class PageSaveAsTemplateEndpoint(PlusAPIView):
    """4.3 : enregistrer une page existante comme modèle de page du projet."""

    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id, page_id):
        page = Page.objects.filter(
            workspace__slug=slug,
            id=page_id,
            projects__id=project_id,
            project_pages__deleted_at__isnull=True,
        ).first()
        # Une page privée n'est lisible que par son propriétaire : on ne la recopie pas pour un autre.
        if page is None or (page.access == 1 and page.owned_by_id != request.user.id):
            return _not_found("Page")
        project = _project(slug, project_id)
        data = {
            "name": request.data.get("name") or page.name or "Page sans titre",
            "short_description": request.data.get("short_description") or "",
            "template_data": services.snapshot_page(page),
        }
        try:
            template = services.create_template(project.workspace, project, Template.PAGE, data, request.user)
        except services.TemplateError as exc:
            return _error(str(exc))
        return Response(template_to_dict(template), status=status.HTTP_201_CREATED)


# --- Tâches récurrentes ----------------------------------------------------------------


def _recurrence_response(recurrence, code=status.HTTP_200_OK, occurrence=None):
    data = RecurrenceSerializer(recurrence).data
    data["created_issue_id"] = str(occurrence.issue_id) if occurrence and occurrence.issue_id else None
    return Response(data, status=code)


def _save_recurrence(request, recurrence, partial):
    serializer = RecurrenceSerializer(recurrence, data=request.data, partial=partial)
    serializer.is_valid(raise_exception=True)
    template_id = serializer.validated_data.pop("template_id", None)
    for key, value in serializer.validated_data.items():
        setattr(recurrence, key, value)
    if template_id:
        template = Template.objects.filter(
            Q(project_id=recurrence.project_id) | Q(project__isnull=True),
            workspace_id=recurrence.project.workspace_id,
            id=template_id,
            template_type=Template.WORK_ITEM,
        ).first()
        if template is None:
            raise services.TemplateError("Modèle de tâche introuvable.")
        recurrence.template = template
        if "template_data" not in serializer.validated_data:
            recurrence.template_data = {
                **template.template_data,
                "name": template.template_data.get("name") or template.name,
            }
    recurrences.save_recurrence(recurrence, request.user)
    # Si une occurrence est déjà due (début aujourd'hui), la tâche est créée tout de suite.
    return recurrences.process(recurrence.id)


class RecurrencesEndpoint(PlusAPIView):
    """1.18 : tâches récurrentes d'un projet."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        items = Recurrence.objects.filter(project_id=project_id, workspace__slug=slug).select_related("project")
        return Response(RecurrenceSerializer(items, many=True).data)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        project = _project(slug, project_id)
        if project is None:
            return _not_found("Projet")
        recurrence = Recurrence(project=project, workspace_id=project.workspace_id, template_data={})
        try:
            occurrence = _save_recurrence(request, recurrence, partial=False)
        except services.TemplateError as exc:
            return _error(str(exc))
        recurrence.refresh_from_db()
        return _recurrence_response(recurrence, status.HTTP_201_CREATED, occurrence)


class RecurrenceDetailEndpoint(PlusAPIView):
    def _get(self, slug, project_id, recurrence_id):
        return (
            Recurrence.objects.filter(project_id=project_id, workspace__slug=slug, id=recurrence_id)
            .select_related("project")
            .first()
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, recurrence_id):
        recurrence = self._get(slug, project_id, recurrence_id)
        return _recurrence_response(recurrence) if recurrence else _not_found("Récurrence")

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, recurrence_id):
        recurrence = self._get(slug, project_id, recurrence_id)
        if recurrence is None:
            return _not_found("Récurrence")
        try:
            occurrence = _save_recurrence(request, recurrence, partial=True)
        except services.TemplateError as exc:
            return _error(str(exc))
        recurrence.refresh_from_db()
        return _recurrence_response(recurrence, occurrence=occurrence)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, recurrence_id):
        recurrence = self._get(slug, project_id, recurrence_id)
        if recurrence is None:
            return _not_found("Récurrence")
        recurrence.delete()  # les tâches déjà créées restent
        return Response(status=status.HTTP_204_NO_CONTENT)
