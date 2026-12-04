# SPDX-License-Identifier: AGPL-3.0-only
"""Vues du lot 10. Une même classe sert trois façades, choisies à la déclaration de la route :

- api="v1" : chemins et formats du SDK v1 (outils MCP officiels initiative, release, release_label,
  release_tag, workspace get_features) — listes paginées par curseur de Plane ;
- api="v2" : chemins et formats du SDK v2 (outil MCP officiel dashboard, client v2) — enveloppes
  `{data, pagination: {style}}`, ponts `{add|remove}` -> `{added|removed}` ;
- api="plus" : routes du front de plane-plus (api/plus/portfolio/), listes simples.

Droits : administrateurs et membres de l'espace (les invités n'ont pas accès) ; règles fines
(responsable d'équipe, auteur, propriétaire d'un tableau) dans services.py et charts.py.
"""

from django.db.models import Q
from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Issue, Project, User, Workspace

from plane_plus.core.api import PlusAPIView

from . import charts, services
from . import serializers as out
from .models import (
    Initiative,
    InitiativeLabel,
    InitiativeUpdate,
    Release,
    ReleaseComment,
    ReleaseLabel,
    ReleaseLink,
    ReleaseWorkItem,
    Teamspace,
    Widget,
)
from .services import PortfolioError, PortfolioNotFound

TEAM = [ROLE.ADMIN, ROLE.MEMBER]
ALL_ROLES = [ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST]
V2_MAX_PER_PAGE = 100
TRUE = ("true", "1", "yes")


def _deny(message):
    raise PortfolioError(message)


class PortfolioView(PlusAPIView):
    api = "plus"
    feature = None  # (nom, libellé) de l'interrupteur de l'espace qui ouvre la ressource
    v2_filters = {}  # paramètre ?x= -> recherche ORM
    v2_search = "name__icontains"
    v2_ordering = ("created_at", "-created_at", "id", "-id")

    def handle_exception(self, exc):
        if isinstance(exc, PortfolioError):
            code = status.HTTP_404_NOT_FOUND if isinstance(exc, PortfolioNotFound) else status.HTTP_400_BAD_REQUEST
            return Response({"error": str(exc), "detail": str(exc), "code": "invalid_request"}, status=code)
        return super().handle_exception(exc)

    def ws(self, slug):
        workspace = Workspace.objects.filter(slug=slug).first()
        if workspace is None:
            raise PortfolioNotFound("Espace de travail introuvable.")
        if self.feature:
            services.require_feature(workspace, *self.feature)
        return workspace

    @staticmethod
    def body(request):
        if not isinstance(request.data, dict):
            raise PortfolioError("Le corps doit être un objet JSON.")
        return request.data

    # Listes ---------------------------------------------------------------------------------

    def listing(self, request, queryset, to_dict):
        if self.api == "v1":
            return self.paginate(
                request=request,
                queryset=queryset,
                on_results=lambda rows: [to_dict(r) for r in rows],
                default_per_page=100,
                max_per_page=100,
            )
        if self.api == "plus":
            return Response([to_dict(r) for r in queryset])
        return self.v2_listing(request, queryset, to_dict)

    def v2_listing(self, request, queryset, to_dict):
        params = request.query_params
        for name, lookup in {**self.v2_filters, "search": self.v2_search}.items():
            raw = params.get(name)
            if raw in (None, ""):
                continue
            if name.endswith("__in"):
                value = [v for v in raw.split(",") if v]
            elif raw.lower() in ("true", "false") and not name == "search":
                value = raw.lower() == "true"
            else:
                value = raw
            queryset = queryset.filter(**{lookup: value})
        order = params.get("order_by")
        if order:
            if order not in self.v2_ordering:
                raise PortfolioError(f"order_by inconnu « {order} » : {', '.join(self.v2_ordering)}.")
            queryset = queryset.order_by(order, "id")
        try:
            per_page = min(max(int(params.get("per_page") or 20), 1), V2_MAX_PER_PAGE)
            offset = max(int(params.get("cursor") or params.get("offset") or 0), 0)
        except ValueError:
            raise PortfolioError("per_page, offset et cursor sont des nombres entiers.") from None
        rows = list(queryset[offset : offset + per_page + 1])
        more = len(rows) > per_page
        data = [to_dict(r) for r in rows[:per_page]]
        if params.get("paginate") == "cursor":
            return Response(
                {
                    "data": data,
                    "pagination": {"style": "cursor"},
                    "has_more": more,
                    "next_cursor": str(offset + per_page) if more else None,
                }
            )
        page = {
            "data": data,
            "pagination": {"style": "offset"},
            "next": offset + per_page if more else None,
            "previous": max(offset - per_page, 0) if offset > 0 else None,
        }
        if str(params.get("count", "true")).lower() != "false":
            page["total_count"] = queryset.count()
        return Response(page)

    # Ponts (rattacher / détacher) -----------------------------------------------------------

    def bridge(self, request, apply, v1_key, v1_rows):
        """POST : v1 {v1_key: [...]} -> 201 [objets] ; v2 et plus {add|remove: [...]} -> {added, removed}."""
        data = self.body(request)
        if self.api == "v1":
            added, _ = apply(add=data.get(v1_key) or _deny(f'Donnez la liste : {{"{v1_key}": ["<id>", …]}}.'))
            return Response(v1_rows(added), status=status.HTTP_201_CREATED)
        if data.get("add") is None and data.get("remove") is None:
            raise PortfolioError('Donnez {"add": [...]} et/ou {"remove": [...]}.')
        added, removed = apply(add=data.get("add") or [], remove=data.get("remove") or [])
        return Response({"added": added, "removed": removed})

    def unbridge(self, request, apply, v1_key):
        """DELETE (v1) : {v1_key: [...]} dans le corps."""
        ids = self.body(request).get(v1_key)
        if not ids:
            raise PortfolioError(f'Donnez la liste : {{"{v1_key}": ["<id>", …]}}.')
        apply(remove=ids)
        return Response(status=status.HTTP_204_NO_CONTENT)


def _projects_rows(ids):
    return [out.project_lite(p) for p in Project.objects.filter(id__in=ids)]


def _issues_rows(ids):
    return [out.work_item_lite(i) for i in Issue.issue_objects.filter(id__in=ids)]


# --- Fonctionnalités de l'espace (SDK v1 : workspaces.get_features / update_features) ---------


class WorkspaceFeaturesEndpoint(PortfolioView):
    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug):
        return Response(services.features_payload(self.ws(slug)))

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug):
        return Response(services.update_features(self.ws(slug), self.body(request)))


# --- 2.7 Équipes ------------------------------------------------------------------------------


class TeamView(PortfolioView):
    feature = ("teams", "Équipes")
    v2_filters = {"lead_id": "lead_id", "name": "name"}

    def team(self, slug, team_id):
        team = Teamspace.objects.filter(workspace__slug=slug, id=team_id).first()
        if team is None:
            raise PortfolioNotFound("Équipe introuvable.")
        return team

    def manage(self, request, team):
        if not services.can_manage_team(request.user, team):
            raise PortfolioError(
                "Seuls le responsable de l'équipe et les administrateurs de l'espace peuvent la modifier."
            )


class TeamspacesEndpoint(TeamView):
    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug):
        return self.listing(request, Teamspace.objects.filter(workspace=self.ws(slug)).order_by("name"), out.teamspace)

    @allow_permission(TEAM, level="WORKSPACE")
    def post(self, request, slug):
        workspace = self.ws(slug)
        if not services.is_workspace_admin(request.user, workspace.id):
            raise PortfolioError("Seuls les administrateurs de l'espace peuvent créer une équipe.")
        team = services.create_team(request.user, workspace, self.body(request))
        return Response(out.teamspace(team), status=status.HTTP_201_CREATED)


class TeamspaceDetailEndpoint(TeamView):
    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, team_id):
        self.ws(slug)
        return Response(out.teamspace(self.team(slug, team_id)))

    @allow_permission(TEAM, level="WORKSPACE")
    def patch(self, request, slug, team_id):
        self.ws(slug)
        team = self.team(slug, team_id)
        self.manage(request, team)
        return Response(out.teamspace(services.update_team(team, self.body(request))))

    @allow_permission(TEAM, level="WORKSPACE")
    def delete(self, request, slug, team_id):
        workspace = self.ws(slug)
        team = self.team(slug, team_id)
        if not services.is_workspace_admin(request.user, workspace.id):
            raise PortfolioError("Seuls les administrateurs de l'espace peuvent supprimer une équipe.")
        team.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class TeamspaceBridgeEndpoint(TeamView):
    """members/ ou projects/ d'une équipe (v1 : GET paginé, POST, DELETE ; plus : POST add/remove)."""

    kind = "members"

    def _v1_key(self):
        return "member_ids" if self.kind == "members" else "project_ids"

    def _rows(self, ids):
        if self.kind == "members":
            return [out.user_lite(u) for u in User.objects.filter(id__in=ids)]
        return _projects_rows(ids)

    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, team_id):
        self.ws(slug)
        team = self.team(slug, team_id)
        if self.kind == "members":
            qs = User.objects.filter(id__in=team.memberships.values("member_id")).order_by("display_name")
            return self.listing(request, qs, out.user_lite)
        qs = Project.objects.filter(id__in=team.project_links.values("project_id")).order_by("name")
        return self.listing(request, qs, out.project_lite)

    @allow_permission(TEAM, level="WORKSPACE")
    def post(self, request, slug, team_id):
        self.ws(slug)
        team = self.team(slug, team_id)
        self.manage(request, team)
        return self.bridge(
            request, lambda **kw: services.team_bridge(team, self.kind, **kw), self._v1_key(), self._rows
        )

    @allow_permission(TEAM, level="WORKSPACE")
    def delete(self, request, slug, team_id):
        self.ws(slug)
        team = self.team(slug, team_id)
        self.manage(request, team)
        return self.unbridge(request, lambda **kw: services.team_bridge(team, self.kind, **kw), self._v1_key())


class TeamspaceOverviewEndpoint(TeamView):
    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, team_id):
        self.ws(slug)
        team = self.team(slug, team_id)
        return Response(
            {
                "teamspace": out.teamspace(team),
                "can_manage": services.can_manage_team(request.user, team),
                **services.team_overview(request.user, team),
            }
        )


# --- 1.19 Initiatives -------------------------------------------------------------------------


class InitiativeView(PortfolioView):
    feature = ("initiatives", "Initiatives")
    v2_filters = {"lead_id": "lead_id", "name": "name", "state": "state", "state__in": "state__in"}

    def initiative(self, slug, initiative_id):
        obj = Initiative.objects.filter(workspace__slug=slug, id=initiative_id).first()
        if obj is None:
            raise PortfolioNotFound("Initiative introuvable.")
        return obj

    def label(self, slug, label_id):
        label = InitiativeLabel.objects.filter(workspace__slug=slug, id=label_id).first()
        if label is None:
            raise PortfolioNotFound("Étiquette d'initiative introuvable.")
        return label

    def payload(self, request, initiative):
        if self.api == "plus":
            progress = services.initiatives_progress(request.user, [initiative])[initiative.id]
            return out.initiative(initiative, progress)
        return out.initiative(initiative)


class InitiativeLabelsEndpoint(InitiativeView):
    v2_filters = {"name": "name"}
    v2_ordering = ("created_at", "-created_at", "id", "-id", "name", "-name", "sort_order", "-sort_order")

    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug):
        return self.listing(request, InitiativeLabel.objects.filter(workspace=self.ws(slug)), out.initiative_label)

    @allow_permission(TEAM, level="WORKSPACE")
    def post(self, request, slug):
        label = services.create_initiative_label(self.ws(slug), request.user, self.body(request))
        return Response(out.initiative_label(label), status=status.HTTP_201_CREATED)


class InitiativeLabelDetailEndpoint(InitiativeView):
    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, label_id):
        self.ws(slug)
        return Response(out.initiative_label(self.label(slug, label_id)))

    @allow_permission(TEAM, level="WORKSPACE")
    def patch(self, request, slug, label_id):
        self.ws(slug)
        return Response(out.initiative_label(services.update_label(self.label(slug, label_id), self.body(request))))

    @allow_permission(TEAM, level="WORKSPACE")
    def delete(self, request, slug, label_id):
        workspace = self.ws(slug)
        label = self.label(slug, label_id)
        if not services.can_delete(request.user, label, workspace.id):
            raise PortfolioError(
                "Seuls l'auteur de l'étiquette et les administrateurs de l'espace peuvent la supprimer."
            )
        label.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class InitiativesEndpoint(InitiativeView):
    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug):
        qs = Initiative.objects.filter(workspace=self.ws(slug), archived_at__isnull=True)
        if self.api == "plus":
            rows = list(qs.order_by("end_date", "name"))
            progress = services.initiatives_progress(request.user, rows)
            return Response([out.initiative(i, progress[i.id]) for i in rows])
        return self.listing(request, qs.order_by("-created_at"), out.initiative)

    @allow_permission(TEAM, level="WORKSPACE")
    def post(self, request, slug):
        initiative = services.create_initiative(request.user, self.ws(slug), self.body(request))
        return Response(self.payload(request, initiative), status=status.HTTP_201_CREATED)


class InitiativeDetailEndpoint(InitiativeView):
    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, initiative_id):
        self.ws(slug)
        return Response(self.payload(request, self.initiative(slug, initiative_id)))

    @allow_permission(TEAM, level="WORKSPACE")
    def patch(self, request, slug, initiative_id):
        self.ws(slug)
        initiative = services.update_initiative(self.initiative(slug, initiative_id), self.body(request))
        return Response(self.payload(request, initiative))

    @allow_permission(TEAM, level="WORKSPACE")
    def delete(self, request, slug, initiative_id):
        workspace = self.ws(slug)
        initiative = self.initiative(slug, initiative_id)
        if not (initiative.lead_id == request.user.id or services.can_delete(request.user, initiative, workspace.id)):
            raise PortfolioError(
                "Seuls l'auteur, le responsable et les administrateurs de l'espace peuvent supprimer l'initiative."
            )
        initiative.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class InitiativeBridgeEndpoint(InitiativeView):
    """projects/, work-items/ ou labels/ d'une initiative."""

    kind = "projects"
    V1_KEYS = {"projects": "project_ids", "work-items": "work_item_ids", "labels": "label_ids"}

    def _kind(self):
        return "work_items" if self.kind == "work-items" else self.kind

    def _rows(self, ids):
        if self.kind == "projects":
            return _projects_rows(ids)
        if self.kind == "work-items":
            return _issues_rows(ids)
        return [out.initiative_label(lb) for lb in InitiativeLabel.objects.filter(id__in=ids)]

    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, initiative_id):
        self.ws(slug)
        initiative = self.initiative(slug, initiative_id)
        if self.kind == "projects":
            qs = Project.objects.filter(id__in=initiative.project_links.values("project_id")).order_by("name")
            return self.listing(request, qs, out.project_lite)
        if self.kind == "work-items":
            qs = Issue.issue_objects.filter(id__in=initiative.work_item_links.values("issue_id")).order_by(
                "project_id", "sequence_id"
            )
            return self.listing(request, qs, out.work_item_lite)
        return self.listing(request, initiative.labels.all(), out.initiative_label)

    def _apply(self, initiative):
        return lambda **kw: services.initiative_bridge(initiative, self._kind(), **kw)

    @allow_permission(TEAM, level="WORKSPACE")
    def post(self, request, slug, initiative_id):
        self.ws(slug)
        initiative = self.initiative(slug, initiative_id)
        return self.bridge(request, self._apply(initiative), self.V1_KEYS[self.kind], self._rows)

    @allow_permission(TEAM, level="WORKSPACE")
    def delete(self, request, slug, initiative_id):
        self.ws(slug)
        initiative = self.initiative(slug, initiative_id)
        return self.unbridge(request, self._apply(initiative), self.V1_KEYS[self.kind])


class InitiativeEpicsEndpoint(InitiativeView):
    """v1 epics/ : Plane CE n'a pas d'épopées (fonctionnalité « epics » d'un projet toujours false)."""

    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, initiative_id):
        self.ws(slug)
        self.initiative(slug, initiative_id)
        return self.listing(request, Issue.objects.none(), out.work_item_lite)

    @allow_permission(TEAM, level="WORKSPACE")
    def post(self, request, slug, initiative_id):
        raise PortfolioError("Plane CE n'a pas d'épopées : rattachez des tâches (work-items/) à l'initiative.")


class InitiativeOverviewEndpoint(InitiativeView):
    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, initiative_id):
        self.ws(slug)
        initiative = self.initiative(slug, initiative_id)
        labels = [out.initiative_label(lb) for lb in initiative.labels.all()]
        return Response(
            {
                "initiative": out.initiative(initiative),
                "labels": labels,
                **services.initiative_overview(request.user, initiative),
            }
        )


class InitiativeUpdatesEndpoint(InitiativeView):
    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, initiative_id):
        self.ws(slug)
        initiative = self.initiative(slug, initiative_id)
        updates = initiative.updates.select_related("created_by")[:200]
        return Response([services.update_payload(u) for u in updates])

    @allow_permission(TEAM, level="WORKSPACE")
    def post(self, request, slug, initiative_id):
        self.ws(slug)
        update = services.create_initiative_update(
            request.user, self.initiative(slug, initiative_id), self.body(request)
        )
        return Response(services.update_payload(update), status=status.HTTP_201_CREATED)


class InitiativeUpdateDetailEndpoint(InitiativeView):
    def update(self, slug, initiative_id, update_id):
        update = (
            InitiativeUpdate.objects.select_related("created_by", "initiative")
            .filter(initiative__workspace__slug=slug, initiative_id=initiative_id, id=update_id)
            .first()
        )
        if update is None:
            raise PortfolioNotFound("Mise à jour introuvable.")
        return update

    @allow_permission(TEAM, level="WORKSPACE")
    def patch(self, request, slug, initiative_id, update_id):
        self.ws(slug)
        update = services.edit_initiative_update(
            request.user, self.update(slug, initiative_id, update_id), self.body(request)
        )
        return Response(services.update_payload(update))

    @allow_permission(TEAM, level="WORKSPACE")
    def delete(self, request, slug, initiative_id, update_id):
        workspace = self.ws(slug)
        update = self.update(slug, initiative_id, update_id)
        if not services.can_delete(request.user, update, workspace.id):
            raise PortfolioError("Seuls l'auteur et les administrateurs de l'espace peuvent supprimer une mise à jour.")
        update.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- 2.8 Tableaux de bord ---------------------------------------------------------------------


class DashboardView(PortfolioView):
    feature = ("dashboards", "Tableaux de bord")
    v2_filters = {"access": "access", "owned_by_id": "owned_by_id"}
    v2_ordering = ("created_at", "-created_at", "id", "-id", "name", "-name")

    def dashboard(self, request, slug, dashboard_id):
        return charts.dashboard_for(request.user, self.ws(slug), dashboard_id)

    def widget(self, dashboard, widget_id):
        widget = Widget.objects.filter(dashboard=dashboard, id=widget_id).select_related("dashboard").first()
        if widget is None:
            raise PortfolioNotFound("Widget introuvable.")
        return widget

    def v2_listing(self, request, queryset, to_dict):
        shared = request.query_params.get("is_shared")
        if shared in ("true", "false"):
            has = Q(shared_with__isnull=False)
            queryset = queryset.filter(has if shared == "true" else ~has).distinct()
        return super().v2_listing(request, queryset, to_dict)


class DashboardsEndpoint(DashboardView):
    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug):
        qs = charts.dashboards_for(request.user, self.ws(slug)).order_by("name", "id")
        return self.listing(request, qs, lambda d: out.dashboard(d, request.user))

    @allow_permission(TEAM, level="WORKSPACE")
    def post(self, request, slug):
        dashboard = charts.create_dashboard(request.user, self.ws(slug), self.body(request))
        return Response(out.dashboard(dashboard, request.user), status=status.HTTP_201_CREATED)


class DashboardDetailEndpoint(DashboardView):
    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, dashboard_id):
        return Response(out.dashboard(self.dashboard(request, slug, dashboard_id), request.user))

    @allow_permission(TEAM, level="WORKSPACE")
    def patch(self, request, slug, dashboard_id):
        dashboard = charts.update_dashboard(
            request.user, self.dashboard(request, slug, dashboard_id), self.body(request)
        )
        return Response(out.dashboard(dashboard, request.user))

    @allow_permission(TEAM, level="WORKSPACE")
    def delete(self, request, slug, dashboard_id):
        dashboard = self.dashboard(request, slug, dashboard_id)
        if not (
            charts.can_edit(request.user, dashboard)
            or services.is_workspace_admin(request.user, dashboard.workspace_id)
        ):
            raise PortfolioError(
                "Seuls le propriétaire et les administrateurs de l'espace peuvent supprimer un tableau de bord."
            )
        dashboard.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class DashboardCopyEndpoint(DashboardView):
    @allow_permission(TEAM, level="WORKSPACE")
    def post(self, request, slug, dashboard_id):
        copy = charts.copy_dashboard(request.user, self.dashboard(request, slug, dashboard_id), self.body(request))
        return Response(out.dashboard(copy, request.user), status=status.HTTP_201_CREATED)


class WidgetTypesEndpoint(DashboardView):
    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug):
        self.ws(slug)
        return Response({"data": charts.widget_types()})


class WidgetsEndpoint(DashboardView):
    v2_filters = {"chart_type": "chart_type", "chart_model": "chart_model"}

    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, dashboard_id):
        dashboard = self.dashboard(request, slug, dashboard_id)
        return self.listing(request, dashboard.widgets.all(), out.widget)

    @allow_permission(TEAM, level="WORKSPACE")
    def post(self, request, slug, dashboard_id):
        widget = charts.create_widget(request.user, self.dashboard(request, slug, dashboard_id), self.body(request))
        return Response(out.widget(widget), status=status.HTTP_201_CREATED)


class WidgetDetailEndpoint(DashboardView):
    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, dashboard_id, widget_id):
        return Response(out.widget(self.widget(self.dashboard(request, slug, dashboard_id), widget_id)))

    @allow_permission(TEAM, level="WORKSPACE")
    def patch(self, request, slug, dashboard_id, widget_id):
        dashboard = self.dashboard(request, slug, dashboard_id)
        widget = charts.update_widget(request.user, dashboard, self.widget(dashboard, widget_id), self.body(request))
        return Response(out.widget(widget))

    @allow_permission(TEAM, level="WORKSPACE")
    def delete(self, request, slug, dashboard_id, widget_id):
        dashboard = self.dashboard(request, slug, dashboard_id)
        charts.require_edit(request.user, dashboard)
        self.widget(dashboard, widget_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class WidgetChartEndpoint(DashboardView):
    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, dashboard_id, widget_id):
        widget = self.widget(self.dashboard(request, slug, dashboard_id), widget_id)
        try:
            page = int(request.query_params.get("page") or 1)
        except ValueError:
            raise PortfolioError("page est un nombre entier.") from None
        return Response(charts.chart_data(request.user, widget, page))


class WidgetChartsEndpoint(DashboardView):
    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, dashboard_id):
        dashboard = self.dashboard(request, slug, dashboard_id)
        raw = request.query_params.get("widget_ids")
        ids = [part for part in raw.split(",") if part] if raw else None
        return Response({"data": charts.charts(request.user, dashboard, ids)})


# --- 1.20 Versions -----------------------------------------------------------------------------


class ReleaseView(PortfolioView):
    feature = ("releases", "Versions")
    v2_filters = {
        "is_latest": "is_latest",
        "is_prerelease": "is_prerelease",
        "lead_id": "lead_id",
        "name": "name",
        "release_date": "release_date",
        "status": "status",
        "status__in": "status__in",
        "tag_id": "tag_id",
        "target_date": "target_date",
    }
    v2_ordering = (
        "created_at", "-created_at", "id", "-id", "name", "-name",
        "release_date", "-release_date", "target_date", "-target_date",
    )  # fmt: skip

    def release(self, slug, release_id):
        obj = Release.objects.filter(workspace__slug=slug, id=release_id).select_related("tag").first()
        if obj is None:
            raise PortfolioNotFound("Version introuvable.")
        return obj

    def payload(self, request, release):
        if self.api == "plus":
            return out.release(release, services.releases_progress(request.user, [release])[release.id])
        return out.release(release)


class ReleaseTagsEndpoint(ReleaseView):
    v2_filters = {"version": "version"}
    v2_search = "version__icontains"

    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug):
        from .models import ReleaseTag

        return self.listing(request, ReleaseTag.objects.filter(workspace=self.ws(slug)), out.release_tag)

    @allow_permission(TEAM, level="WORKSPACE")
    def post(self, request, slug):
        tag = services.create_tag(self.ws(slug), request.user, self.body(request))
        return Response(out.release_tag(tag), status=status.HTTP_201_CREATED)


class ReleaseTagDetailEndpoint(ReleaseView):
    """Le SDK désigne une étiquette par son UUID ou par « version:<valeur> »."""

    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, tag):
        workspace = self.ws(slug)
        return Response(out.release_tag(services.tag_lookup(workspace.id, tag)))

    @allow_permission(TEAM, level="WORKSPACE")
    def patch(self, request, slug, tag):
        workspace = self.ws(slug)
        return Response(
            out.release_tag(services.update_tag(services.tag_lookup(workspace.id, tag), self.body(request)))
        )

    @allow_permission(TEAM, level="WORKSPACE")
    def delete(self, request, slug, tag):
        workspace = self.ws(slug)
        obj = services.tag_lookup(workspace.id, tag)
        if not services.can_delete(request.user, obj, workspace.id):
            raise PortfolioError("Seuls l'auteur et les administrateurs de l'espace peuvent supprimer cette étiquette.")
        obj.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReleaseLabelsEndpoint(ReleaseView):
    v2_filters = {"name": "name"}
    v2_ordering = ("created_at", "-created_at", "id", "-id", "name", "-name", "sort_order", "-sort_order")

    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug):
        return self.listing(request, ReleaseLabel.objects.filter(workspace=self.ws(slug)), out.release_label)

    @allow_permission(TEAM, level="WORKSPACE")
    def post(self, request, slug):
        label = services.create_release_label(self.ws(slug), request.user, self.body(request))
        return Response(out.release_label(label), status=status.HTTP_201_CREATED)


class ReleaseLabelDetailEndpoint(ReleaseView):
    def label(self, slug, label_id):
        label = ReleaseLabel.objects.filter(workspace__slug=slug, id=label_id).first()
        if label is None:
            raise PortfolioNotFound("Étiquette de version introuvable.")
        return label

    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, label_id):
        self.ws(slug)
        return Response(out.release_label(self.label(slug, label_id)))

    @allow_permission(TEAM, level="WORKSPACE")
    def patch(self, request, slug, label_id):
        self.ws(slug)
        return Response(out.release_label(services.update_label(self.label(slug, label_id), self.body(request))))

    @allow_permission(TEAM, level="WORKSPACE")
    def delete(self, request, slug, label_id):
        workspace = self.ws(slug)
        label = self.label(slug, label_id)
        if not services.can_delete(request.user, label, workspace.id):
            raise PortfolioError("Seuls l'auteur et les administrateurs de l'espace peuvent supprimer cette étiquette.")
        label.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReleasesEndpoint(ReleaseView):
    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug):
        qs = Release.objects.filter(workspace=self.ws(slug)).select_related("tag")
        if self.api == "plus":
            project = request.query_params.get("project_id")
            if project:
                qs = qs.filter(projects__id=services.parse_uuid(project, "Projet"))
            rows = list(qs.order_by("status", "release_date", "name"))
            progress = services.releases_progress(request.user, rows)
            return Response([out.release(r, progress[r.id]) for r in rows])
        return self.listing(request, qs.order_by("-created_at"), out.release)

    @allow_permission(TEAM, level="WORKSPACE")
    def post(self, request, slug):
        release = services.create_release(request.user, self.ws(slug), self.body(request))
        return Response(self.payload(request, release), status=status.HTTP_201_CREATED)


class ReleaseDetailEndpoint(ReleaseView):
    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, release_id):
        self.ws(slug)
        return Response(self.payload(request, self.release(slug, release_id)))

    @allow_permission(TEAM, level="WORKSPACE")
    def patch(self, request, slug, release_id):
        self.ws(slug)
        release = services.update_release(request.user, self.release(slug, release_id), self.body(request))
        return Response(self.payload(request, release))

    @allow_permission(TEAM, level="WORKSPACE")
    def delete(self, request, slug, release_id):
        workspace = self.ws(slug)
        release = self.release(slug, release_id)
        if not services.can_delete(request.user, release, workspace.id):
            raise PortfolioError("Seuls l'auteur et les administrateurs de l'espace peuvent supprimer une version.")
        release.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReleaseChangelogEndpoint(ReleaseView):
    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, release_id):
        self.ws(slug)
        return Response(out.changelog(self.release(slug, release_id)))

    @allow_permission(TEAM, level="WORKSPACE")
    def patch(self, request, slug, release_id):
        self.ws(slug)
        release = services.update_changelog(request.user, self.release(slug, release_id), self.body(request))
        return Response(out.changelog(release))

    @allow_permission(TEAM, level="WORKSPACE")
    def post(self, request, slug, release_id):
        """plus : brouillon des notes de version à partir des tâches terminées (rien n'est enregistré)."""
        self.ws(slug)
        return Response({"description_html": services.generate_changelog(request.user, self.release(slug, release_id))})


class ReleaseWorkItemsEndpoint(ReleaseView):
    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, release_id):
        self.ws(slug)
        release = self.release(slug, release_id)
        if self.api == "plus":
            return Response(services.release_changes(request.user, release))
        qs = Issue.issue_objects.filter(
            id__in=ReleaseWorkItem.objects.filter(release=release).values("issue_id")
        ).order_by("project_id", "sequence_id")
        return self.listing(request, qs, out.work_item_lite)

    def _apply(self, release):
        return lambda **kw: services.release_bridge(release, "work_items", **kw)

    @allow_permission(TEAM, level="WORKSPACE")
    def post(self, request, slug, release_id):
        self.ws(slug)
        return self.bridge(request, self._apply(self.release(slug, release_id)), "work_item_ids", _issues_rows)

    @allow_permission(TEAM, level="WORKSPACE")
    def delete(self, request, slug, release_id):
        self.ws(slug)
        return self.unbridge(request, self._apply(self.release(slug, release_id)), "work_item_ids")


class ReleaseItemLabelsEndpoint(ReleaseView):
    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, release_id):
        self.ws(slug)
        return self.listing(request, self.release(slug, release_id).labels.all(), out.release_label)

    def _apply(self, release):
        return lambda **kw: services.release_bridge(release, "labels", **kw)

    @allow_permission(TEAM, level="WORKSPACE")
    def post(self, request, slug, release_id):
        self.ws(slug)
        return self.bridge(
            request,
            self._apply(self.release(slug, release_id)),
            "label_ids",
            lambda ids: [out.release_label(lb) for lb in ReleaseLabel.objects.filter(id__in=ids)],
        )

    @allow_permission(TEAM, level="WORKSPACE")
    def delete(self, request, slug, release_id):
        self.ws(slug)
        return self.unbridge(request, self._apply(self.release(slug, release_id)), "label_ids")


class ReleaseCommentsEndpoint(ReleaseView):
    v2_filters = {"is_resolved": "is_resolved", "parent_id": "parent_id"}
    v2_search = "comment_html__icontains"

    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, release_id):
        self.ws(slug)
        qs = self.release(slug, release_id).comments.select_related("created_by", "release")
        return self.listing(request, qs, out.release_comment)

    @allow_permission(TEAM, level="WORKSPACE")
    def post(self, request, slug, release_id):
        self.ws(slug)
        comment = services.create_comment(request.user, self.release(slug, release_id), self.body(request))
        return Response(out.release_comment(comment), status=status.HTTP_201_CREATED)


class ReleaseCommentDetailEndpoint(ReleaseView):
    def comment(self, slug, release_id, comment_id):
        comment = (
            ReleaseComment.objects.select_related("created_by", "release")
            .filter(release__workspace__slug=slug, release_id=release_id, id=comment_id)
            .first()
        )
        if comment is None:
            raise PortfolioNotFound("Commentaire introuvable.")
        return comment

    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, release_id, comment_id):
        self.ws(slug)
        return Response(out.release_comment(self.comment(slug, release_id, comment_id)))

    @allow_permission(TEAM, level="WORKSPACE")
    def patch(self, request, slug, release_id, comment_id):
        self.ws(slug)
        comment = services.update_comment(request.user, self.comment(slug, release_id, comment_id), self.body(request))
        return Response(out.release_comment(comment))

    @allow_permission(TEAM, level="WORKSPACE")
    def delete(self, request, slug, release_id, comment_id):
        workspace = self.ws(slug)
        comment = self.comment(slug, release_id, comment_id)
        if not services.can_delete(request.user, comment, workspace.id):
            raise PortfolioError("Seuls l'auteur et les administrateurs de l'espace peuvent supprimer un commentaire.")
        comment.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReleaseLinksEndpoint(ReleaseView):
    v2_filters = {}
    v2_search = "title__icontains"

    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, release_id):
        self.ws(slug)
        return self.listing(request, self.release(slug, release_id).links.select_related("release"), out.release_link)

    @allow_permission(TEAM, level="WORKSPACE")
    def post(self, request, slug, release_id):
        self.ws(slug)
        link = services.create_link(request.user, self.release(slug, release_id), self.body(request))
        return Response(out.release_link(link), status=status.HTTP_201_CREATED)


class ReleaseLinkDetailEndpoint(ReleaseView):
    def link(self, slug, release_id, link_id):
        link = (
            ReleaseLink.objects.select_related("release")
            .filter(release__workspace__slug=slug, release_id=release_id, id=link_id)
            .first()
        )
        if link is None:
            raise PortfolioNotFound("Lien introuvable.")
        return link

    @allow_permission(TEAM, level="WORKSPACE")
    def get(self, request, slug, release_id, link_id):
        self.ws(slug)
        return Response(out.release_link(self.link(slug, release_id, link_id)))

    @allow_permission(TEAM, level="WORKSPACE")
    def patch(self, request, slug, release_id, link_id):
        self.ws(slug)
        link = self.link(slug, release_id, link_id)
        for key, value in services.link_fields(self.body(request), False).items():
            setattr(link, key, value)
        link.save()
        return Response(out.release_link(link))

    @allow_permission(TEAM, level="WORKSPACE")
    def delete(self, request, slug, release_id, link_id):
        workspace = self.ws(slug)
        link = self.link(slug, release_id, link_id)
        if not services.can_delete(request.user, link, workspace.id):
            raise PortfolioError("Seuls l'auteur et les administrateurs de l'espace peuvent supprimer un lien.")
        link.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
