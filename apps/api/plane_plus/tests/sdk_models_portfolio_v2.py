# SPDX-License-Identifier: AGPL-3.0-only
# ruff: noqa
"""Modèles pydantic v2 du SDK plane-sdk 0.3.3 pour le lot 10, recopiés à l'identique par un script depuis
plane/models/v2/ (common.py sans les erreurs, teamspaces.py, initiatives.py, dashboards.py, releases.py)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T", bound=BaseModel)


# v2/common.py
T = TypeVar("T", bound=BaseModel)


# v2/common.py
class OffsetStyle(BaseModel):
    style: Literal["offset"]


# v2/common.py
class OffsetPage(BaseModel, Generic[T]):
    """Default list envelope. `total_count` is absent when the caller sent ?count=false."""

    model_config = ConfigDict(extra="allow")

    data: list[T]
    pagination: OffsetStyle
    next: int | None = None
    previous: int | None = None
    total_count: int | None = None


# v2/common.py
class CursorStyle(BaseModel):
    style: Literal["cursor"]


# v2/common.py
class CursorPage(BaseModel, Generic[T]):
    """Keyset envelope, returned when the caller sent ?paginate=cursor."""

    model_config = ConfigDict(extra="allow")

    data: list[T]
    pagination: CursorStyle
    has_more: bool = False
    next_cursor: str | None = None


# v2/teamspaces.py
class Teamspace(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str | None = None
    description_html: str | None = None
    lead_id: str | None = None
    logo_props: object | None = None
    member_ids: list[str] | None = None
    project_ids: list[str] | None = None
    created_at: datetime | None = None
    created_by_id: str | None = None


# v2/teamspaces.py
class CreateTeamspace(BaseModel):
    """POST body. `name` is required by the API."""

    model_config = ConfigDict(extra="ignore")

    name: str
    description_html: str | None = None
    lead_id: str | None = None
    logo_props: object | None = None
    member_ids: list[str] | None = None
    project_ids: list[str] | None = None


# v2/initiatives.py
InitiativeState = Literal["DRAFT", "PLANNED", "ACTIVE", "COMPLETED", "CLOSED"]


# v2/initiatives.py
class Initiative(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str | None = None
    description: str | None = None
    description_html: str | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None
    state: InitiativeState | None = None
    lead_id: str | None = None
    label_ids: list[str] | None = None
    project_ids: list[str] | None = None
    logo_props: Any | None = None
    archived_at: datetime | None = None
    created_at: datetime | None = None
    created_by_id: str | None = None


# v2/initiatives.py
class CreateInitiative(BaseModel):
    """POST body. `name` is the only field the API requires. `end_date` must not
    be earlier than `start_date` (server-enforced)."""

    model_config = ConfigDict(extra="ignore")

    name: str
    description: str | None = None
    description_html: str | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None
    state: InitiativeState | None = None
    lead_id: str | None = None
    project_ids: list[str] | None = None
    logo_props: Any | None = None


# v2/initiatives.py
class InitiativeLabel(BaseModel):
    """A workspace-level initiative label -- see the module docstring for why this
    is not nested under an initiative id."""

    model_config = ConfigDict(extra="allow")

    id: str
    name: str | None = None
    color: str | None = None
    description: str | None = None
    sort_order: float | None = None
    created_at: datetime | None = None
    created_by_id: str | None = None


# v2/initiatives.py
class InitiativeChildManageResponse(BaseModel):
    """The ids actually added/removed by an initiative membership bridge
    (`InitiativeLabels`, `InitiativeProjects`, `InitiativeWorkItems`)."""

    model_config = ConfigDict(extra="allow")

    added: list[str] = []
    removed: list[str] = []


# v2/dashboards.py
class Dashboard(BaseModel):
    """`access` is `0` (private) or `1` (public) on every dashboard written today. It is a plain
    integer here, not the choice a write accepts, because older dashboards can still carry the
    retired `2` ("shared")."""

    model_config = ConfigDict(extra="allow")

    id: str
    access: int | None = None
    archived_at: datetime | None = None
    created_at: datetime | None = None
    created_by_id: str | None = None
    filters: dict[str, Any] | None = None
    is_published: bool | None = None
    is_shared: bool | None = None
    logo_props: dict[str, Any] | None = None
    name: str | None = None
    owned_by_id: str | None = None
    pql_filters: dict[str, Any] | None = None
    project_ids: list[str] | None = None
    updated_at: datetime | None = None
    updated_by_id: str | None = None


# v2/dashboards.py
DashboardAccess = Literal[0, 1]


# v2/dashboards.py
class CreateDashboard(BaseModel):
    """POST body. `pql_filters` is `{"stripped": "<PQL>"}` (an optional `json` key holds the web
    app's editor state; charts never read it); `filters` is a filter object such as
    `{"priority__in": "urgent"}`. Both are validated on save. `access` defaults to `1` (public:
    the whole workspace can see it); send `0` for a private dashboard."""

    model_config = ConfigDict(extra="ignore")

    name: str = Field(min_length=1, max_length=255)
    access: DashboardAccess | None = None
    project_ids: list[str] | None = None
    pql_filters: dict[str, Any] | None = None
    filters: dict[str, Any] | None = None
    logo_props: dict[str, Any] | None = None


# v2/dashboards.py
class UpdateDashboard(BaseModel):
    """PATCH body -- every field optional. v2 has no PUT. `project_ids` replaces the whole list.

    A field left as `None` is not sent. None of these fields can be null on the server, so clear
    them with an empty value instead: `project_ids=[]`, `filters={}`, `logo_props={}`, and
    `pql_filters={"json": {}, "stripped": ""}` (the server's own empty state)."""

    model_config = ConfigDict(extra="ignore")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    access: DashboardAccess | None = None
    project_ids: list[str] | None = None
    pql_filters: dict[str, Any] | None = None
    filters: dict[str, Any] | None = None
    logo_props: dict[str, Any] | None = None


# v2/dashboards.py
class CopyDashboard(BaseModel):
    """POST body for `copy` -- every field optional; each one sent replaces the copied value and is
    validated like a create. The source's own values are copied as stored, so an older dashboard
    always copies. `name` defaults to `"<source name> (Copy)"` server-side (shortened to fit 255
    characters), and a source with the retired `access` `2` copies as private."""

    model_config = ConfigDict(extra="ignore")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    access: DashboardAccess | None = None
    project_ids: list[str] | None = None
    pql_filters: dict[str, Any] | None = None
    filters: dict[str, Any] | None = None
    logo_props: dict[str, Any] | None = None


# v2/dashboards.py
class WidgetType(BaseModel):
    """One row of `Dashboards.widget_types`. A type with `available=False` isn't on the
    workspace's plan and answers 402 on create and on `chart`."""

    model_config = ConfigDict(extra="allow")

    chart_type: str
    name: str | None = None
    chart_models: list[str] | None = None
    available: bool | None = None


# v2/dashboards.py
class WidgetTypeList(BaseModel):
    """The `widget-types/` envelope, unwrapped by `Dashboards.widget_types`."""

    model_config = ConfigDict(extra="allow")

    data: list[WidgetType] = []


# v2/dashboards.py
class Widget(BaseModel):
    """For axis charts the axis fields are mirrored into `config`.

    `last_used_filter`, `x_axis_date_grouping` and `y_axis_metric` are plain strings here, not the
    choices a write accepts: the server stores free text and leaves them `""` on charts that don't
    use them. `last_used_filter` picks the filter the chart applies: `filters` when it is
    `rich_filters` (the server default), `pql_filters.stripped` when it is `pql_filters`.
    `rich_filters` is stored but never read by a chart. `chart_type` and `chart_model` are plain
    strings too, so a chart type the server adds later doesn't break reading the page."""

    model_config = ConfigDict(extra="allow")

    id: str
    chart_model: str | None = None
    chart_type: str | None = None
    config: dict[str, Any] | None = None
    created_at: datetime | None = None
    created_by_id: str | None = None
    dashboard_id: str | None = None
    filters: dict[str, Any] | None = None
    group_by: str | None = None
    height: int | None = None
    last_used_filter: str | None = None
    name: str | None = None
    pql_filters: dict[str, Any] | None = None
    rich_filters: dict[str, Any] | None = None
    updated_at: datetime | None = None
    updated_by_id: str | None = None
    width: int | None = None
    x_axis_coord: int | None = None
    x_axis_date_grouping: str | None = None
    x_axis_property: str | None = None
    y_axis_coord: int | None = None
    y_axis_metric: str | None = None


# v2/dashboards.py
WidgetWriteChartType = Literal[
    "BAR_CHART",
    "LINE_CHART",
    "AREA_CHART",
    "PIE_CHART",
    "DONUT_CHART",
    "NUMBER",
    "TABLE_CHART",
    "WORK_ITEMS_TABLE",
    "ASSIGNED_WORK_ITEMS_TABLE",
    "WORK_ITEMS_STATISTICS",
    "WORK_ITEM_TYPE_PROGRESS",
    "WORK_ITEMS_SMART_COUNTER",
    "WORK_ITEMS_SMART_GAUGE",
    "CYCLE_PROGRESS_BAR",
    "ACTIVE_CYCLE_PROGRESS_BAR",
    "INTAKE_VOLUME_BY_SOURCE",
    "INTAKE_ITEMS_AGEING",
    "INTAKE_ACCEPT_VS_DECLINE_AVERAGE",
    "INTAKE_ACCEPT_VS_DECLINE",
    "INTAKE_BREAKDOWN",
]


# v2/dashboards.py
WidgetChartModel = Literal["BASIC", "STACKED", "GROUPED", "MULTI_LINE", "COMPARISON", "PROGRESS"]


# v2/dashboards.py
WidgetDateGrouping = Literal["DAY", "WEEK", "MONTH", "YEAR"]


# v2/dashboards.py
WidgetMetric = Literal[
    "WORK_ITEM_COUNT",
    "ESTIMATE_POINT_COUNT",
    "PENDING_WORK_ITEM_COUNT",
    "COMPLETED_WORK_ITEM_COUNT",
    "IN_PROGRESS_WORK_ITEM_COUNT",
    "WORK_ITEM_DUE_THIS_WEEK_COUNT",
    "WORK_ITEM_DUE_TODAY_COUNT",
    "BLOCKED_WORK_ITEM_COUNT",
]


# v2/dashboards.py
WidgetLastUsedFilter = Literal["pql_filters", "rich_filters"]


# v2/dashboards.py
class CreateWidget(BaseModel):
    """POST body. Checked against its chart type before it's saved: a missing required setting or
    a model the chart type doesn't support is refused with 400. `x_axis_property`/`group_by` take
    an axis property (`PRIORITY`, `STATE_GROUPS`, ...) or a custom property as `cp_<id>`.

    `last_used_filter` picks the filter the chart applies: `filters` when it is `rich_filters`
    (the default), `pql_filters.stripped` when it is `pql_filters`. Sending non-empty
    `pql_filters` with neither `filters` nor `last_used_filter` stores `pql_filters`
    automatically. `rich_filters` is stored but never read by a chart."""

    model_config = ConfigDict(extra="ignore")

    name: str = Field(min_length=1, max_length=255)
    chart_type: WidgetWriteChartType
    chart_model: WidgetChartModel
    config: dict[str, Any] | None = None
    x_axis_property: str | None = None
    x_axis_date_grouping: WidgetDateGrouping | None = None
    y_axis_metric: WidgetMetric | None = None
    group_by: str | None = None
    width: int | None = Field(default=None, ge=0)
    height: int | None = Field(default=None, ge=0)
    x_axis_coord: int | None = Field(default=None, ge=0)
    y_axis_coord: int | None = Field(default=None, ge=0)
    pql_filters: dict[str, Any] | None = None
    filters: dict[str, Any] | None = None
    rich_filters: dict[str, Any] | None = None
    last_used_filter: WidgetLastUsedFilter | None = None


# v2/dashboards.py
class UpdateWidget(BaseModel):
    """PATCH body -- every field optional. A change that would leave the widget unable to show
    data is refused with 400 and nothing is saved.

    Only the fields you set are sent. Setting one of the four axis fields (`x_axis_property`,
    `x_axis_date_grouping`, `y_axis_metric`, `group_by`) to `None` sends `null`, which clears it
    (e.g. `UpdateWidget(group_by=None)`). The server can't store `null` in any other field, so a
    `None` there is not sent: clear filters with `{}` instead. `last_used_filter` works as on
    `CreateWidget`. (The server also takes `""` there, meaning the default; this model doesn't, so
    leave it unset for the same effect.)"""

    model_config = ConfigDict(extra="ignore")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    chart_type: WidgetWriteChartType | None = None
    chart_model: WidgetChartModel | None = None
    config: dict[str, Any] | None = None
    x_axis_property: str | None = None
    x_axis_date_grouping: WidgetDateGrouping | None = None
    y_axis_metric: WidgetMetric | None = None
    group_by: str | None = None
    width: int | None = Field(default=None, ge=0)
    height: int | None = Field(default=None, ge=0)
    x_axis_coord: int | None = Field(default=None, ge=0)
    y_axis_coord: int | None = Field(default=None, ge=0)
    pql_filters: dict[str, Any] | None = None
    filters: dict[str, Any] | None = None
    rich_filters: dict[str, Any] | None = None
    last_used_filter: WidgetLastUsedFilter | None = None


# v2/dashboards.py
class WidgetChart(BaseModel):
    """A widget's chart data. The shape depends on the chart type, so only the keys most charts
    share are declared; every other key (`x_axis_schema_key`, `group_keys`, `columns`, `value`,
    `results`, ...) is kept and readable as an attribute or via `model_dump()`.

    `chart_schema` is the response's `schema` key, which maps the ids in `data` to display
    details keyed by entity (`state`, `priority`, ...). It is renamed because `schema` would
    shadow pydantic's `BaseModel.schema`; `model_dump(by_alias=True)` gives `schema` back. The
    pagination fields are present only on paginated chart types."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    chart_schema: dict[str, Any] | None = Field(default=None, alias="schema")
    data: Any = None
    total_count: int | None = None
    total_pages: int | None = None
    page: int | None = None
    per_page: int | None = None
    next_page: int | None = None
    prev_page: int | None = None


# v2/dashboards.py
class WidgetChartResult(BaseModel):
    """One widget's entry in `Widgets.charts`. On success `status` is 200 and `chart` is set;
    otherwise `chart` is `None` and `error` holds the problem-details body that `chart` alone
    would have answered with, under the same `status`."""

    model_config = ConfigDict(extra="allow")

    widget_id: str
    chart_type: str | None = None
    status: int | None = None
    chart: WidgetChart | None = None
    error: dict[str, Any] | None = None


# v2/dashboards.py
class WidgetChartResultList(BaseModel):
    """The `charts/` envelope, unwrapped by `Widgets.charts`."""

    model_config = ConfigDict(extra="allow")

    data: list[WidgetChartResult] = []


# v2/releases.py
ReleaseStatus = Literal["unreleased", "released", "cancelled"]


# v2/releases.py
class Release(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str | None = None
    status: ReleaseStatus | None = None
    description_html: str | None = None
    description_id: str | None = None
    release_date: date | None = None
    target_date: date | None = None
    is_latest: bool | None = None
    is_prerelease: bool | None = None
    lead_id: str | None = None
    tag_id: str | None = None
    label_ids: list[str] | None = None
    external_id: str | None = None
    external_source: str | None = None
    created_at: datetime | None = None
    created_by_id: str | None = None


# v2/releases.py
class CreateRelease(BaseModel):
    """POST body. `name` is the only field the API requires."""

    model_config = ConfigDict(extra="ignore")

    name: str
    status: ReleaseStatus | None = None
    description_html: str | None = None
    description_json: object | None = None
    release_date: date | None = None
    target_date: date | None = None
    is_latest: bool | None = None
    is_prerelease: bool | None = None
    lead_id: str | None = None
    tag_id: str | None = None
    external_id: str | None = None
    external_source: str | None = None


# v2/releases.py
class ReleaseLabel(BaseModel):
    """A workspace-level release-label catalog entry -- not the per-release
    association (see `ReleaseLabels.add`/`.remove`)."""

    model_config = ConfigDict(extra="allow")

    id: str
    name: str | None = None
    color: str | None = None
    sort_order: int | None = None
    created_at: datetime | None = None
    created_by_id: str | None = None


# v2/releases.py
class ReleaseTag(BaseModel):
    """A workspace-level release-tag catalog entry; detail routes accept either its UUID or a
    `version:<value>`-prefixed lookup."""

    model_config = ConfigDict(extra="allow")

    id: str
    version: str | None = None
    description: str | None = None
    git_tag: str | None = None
    commit_hash: str | None = None
    created_at: datetime | None = None
    created_by_id: str | None = None


# v2/releases.py
class ReleaseComment(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    release_id: str | None = None
    comment_id: str | None = None
    comment_html: str | None = None
    is_resolved: bool | None = None
    is_hidden: bool | None = None
    parent_id: str | None = None
    edited_at: datetime | None = None
    created_at: datetime | None = None
    created_by_id: str | None = None


# v2/releases.py
class ReleaseLink(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    release_id: str | None = None
    title: str | None = None
    url: str | None = None
    metadata: dict[str, object] | None = None
    created_at: datetime | None = None
    created_by_id: str | None = None


# v2/releases.py
class ReleaseChangelog(BaseModel):
    """One changelog per release, created implicitly with the release. There is
    no create/delete -- only `Releases.changelog.retrieve`/`.update`."""

    model_config = ConfigDict(extra="allow")

    id: str
    release_id: str | None = None
    changelog_id: str | None = None
    description_html: str | None = None
    description_json: object | None = None


# v2/releases.py
class ReleaseChildManageResult(BaseModel):
    """The ids actually added/removed by a `.work_items`/`ReleaseLabels`
    bridge call."""

    model_config = ConfigDict(extra="allow")

    added: list[str] = []
    removed: list[str] = []


OffsetStyle.model_rebuild()
OffsetPage.model_rebuild()
CursorStyle.model_rebuild()
CursorPage.model_rebuild()
Teamspace.model_rebuild()
CreateTeamspace.model_rebuild()
Initiative.model_rebuild()
CreateInitiative.model_rebuild()
InitiativeLabel.model_rebuild()
InitiativeChildManageResponse.model_rebuild()
Dashboard.model_rebuild()
CreateDashboard.model_rebuild()
UpdateDashboard.model_rebuild()
CopyDashboard.model_rebuild()
WidgetType.model_rebuild()
WidgetTypeList.model_rebuild()
Widget.model_rebuild()
CreateWidget.model_rebuild()
UpdateWidget.model_rebuild()
WidgetChart.model_rebuild()
WidgetChartResult.model_rebuild()
WidgetChartResultList.model_rebuild()
Release.model_rebuild()
CreateRelease.model_rebuild()
ReleaseLabel.model_rebuild()
ReleaseTag.model_rebuild()
ReleaseComment.model_rebuild()
ReleaseLink.model_rebuild()
ReleaseChangelog.model_rebuild()
ReleaseChildManageResult.model_rebuild()

