# SPDX-License-Identifier: AGPL-3.0-only
"""Routes du lot 10, déclarées une fois pour les trois façades (v1, v2 du SDK, front plane-plus)."""

from django.urls import path

from . import views as v

V1, V2, PLUS = "v1", "v2", "plus"


def patterns(prefix, api, name):
    """prefix : « api/v1/workspaces/<str:slug>/ », « api/v2/… » ou « workspaces/<str:slug>/ »."""
    team = "teamspaces/<uuid:team_id>/"
    ini = "initiatives/<uuid:initiative_id>/"
    board = "dashboards/<uuid:dashboard_id>/"
    rel = "releases/<uuid:release_id>/"
    routes = [
        # (chemin, vue, options, façades)
        ("features/", v.WorkspaceFeaturesEndpoint, {}, (V1, PLUS)),
        # 2.7 Équipes
        ("teamspaces/", v.TeamspacesEndpoint, {}, (V1, V2, PLUS)),
        (team, v.TeamspaceDetailEndpoint, {}, (V1, V2, PLUS)),
        (team + "members/", v.TeamspaceBridgeEndpoint, {"kind": "members"}, (V1, PLUS)),
        (team + "projects/", v.TeamspaceBridgeEndpoint, {"kind": "projects"}, (V1, PLUS)),
        (team + "overview/", v.TeamspaceOverviewEndpoint, {}, (PLUS,)),
        # 1.19 Initiatives (le catalogue d'étiquettes avant le détail)
        ("initiatives/labels/", v.InitiativeLabelsEndpoint, {}, (V1, V2, PLUS)),
        ("initiatives/labels/<uuid:label_id>/", v.InitiativeLabelDetailEndpoint, {}, (V1, V2, PLUS)),
        ("initiatives/", v.InitiativesEndpoint, {}, (V1, V2, PLUS)),
        (ini, v.InitiativeDetailEndpoint, {}, (V1, V2, PLUS)),
        (ini + "projects/", v.InitiativeBridgeEndpoint, {"kind": "projects"}, (V1, V2, PLUS)),
        (ini + "work-items/", v.InitiativeBridgeEndpoint, {"kind": "work-items"}, (V1, V2, PLUS)),
        (ini + "labels/", v.InitiativeBridgeEndpoint, {"kind": "labels"}, (V1, V2, PLUS)),
        (ini + "epics/", v.InitiativeEpicsEndpoint, {}, (V1,)),
        (ini + "overview/", v.InitiativeOverviewEndpoint, {}, (PLUS,)),
        (ini + "updates/", v.InitiativeUpdatesEndpoint, {}, (PLUS,)),
        (ini + "updates/<uuid:update_id>/", v.InitiativeUpdateDetailEndpoint, {}, (PLUS,)),
        # 2.8 Tableaux de bord (v2 seulement dans le SDK)
        ("dashboards/", v.DashboardsEndpoint, {}, (V2, PLUS)),
        ("dashboards/widget-types/", v.WidgetTypesEndpoint, {}, (V2, PLUS)),
        (board, v.DashboardDetailEndpoint, {}, (V2, PLUS)),
        (board + "copy/", v.DashboardCopyEndpoint, {}, (V2, PLUS)),
        (board + "widgets/", v.WidgetsEndpoint, {}, (V2, PLUS)),
        (board + "widgets/charts/", v.WidgetChartsEndpoint, {}, (V2, PLUS)),
        (board + "widgets/<uuid:widget_id>/", v.WidgetDetailEndpoint, {}, (V2, PLUS)),
        (board + "widgets/<uuid:widget_id>/chart/", v.WidgetChartEndpoint, {}, (V2, PLUS)),
        # 1.20 Versions (catalogues avant le détail)
        ("releases/tags/", v.ReleaseTagsEndpoint, {}, (V1, V2, PLUS)),
        ("releases/tags/<str:tag>/", v.ReleaseTagDetailEndpoint, {}, (V1, V2, PLUS)),
        ("releases/labels/", v.ReleaseLabelsEndpoint, {}, (V1, V2, PLUS)),
        ("releases/labels/<uuid:label_id>/", v.ReleaseLabelDetailEndpoint, {}, (V1, V2, PLUS)),
        ("releases/", v.ReleasesEndpoint, {}, (V1, V2, PLUS)),
        (rel, v.ReleaseDetailEndpoint, {}, (V1, V2, PLUS)),
        (rel + "changelog/", v.ReleaseChangelogEndpoint, {}, (V1, V2, PLUS)),
        (rel + "work-items/", v.ReleaseWorkItemsEndpoint, {}, (V1, V2, PLUS)),
        (rel + "labels/", v.ReleaseItemLabelsEndpoint, {}, (V1, V2, PLUS)),
        (rel + "comments/", v.ReleaseCommentsEndpoint, {}, (V1, V2, PLUS)),
        (rel + "comments/<uuid:comment_id>/", v.ReleaseCommentDetailEndpoint, {}, (V1, V2, PLUS)),
        (rel + "links/", v.ReleaseLinksEndpoint, {}, (V1, V2, PLUS)),
        (rel + "links/<uuid:link_id>/", v.ReleaseLinkDetailEndpoint, {}, (V1, V2, PLUS)),
    ]
    return [
        path(prefix + route, view.as_view(api=api, **options), name=f"{name}-{i}")
        for i, (route, view, options, apis) in enumerate(routes)
        if api in apis
    ]
