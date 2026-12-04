# SPDX-License-Identifier: AGPL-3.0-only
# ruff: noqa
"""Modèles pydantic v1 du SDK plane-sdk 0.3.3 pour le lot 10, recopiés à l'identique (avec leurs dépendances)
par un script depuis plane/models/ (~/apps/plane-sdk-ref/plane/). Voir sdk_models.py pour la raison."""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, ConfigDict, Field


# enums.py
class InitiativeState(Enum):
    """Initiative state enumeration."""

    DRAFT = "DRAFT"
    PLANNED = "PLANNED"
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    CLOSED = "CLOSED"


# initiatives.py
class Initiative(BaseModel):
    """Initiative model."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str
    name: str
    description: str | None = None
    description_html: str | None = None
    description_stripped: str | None = None
    description_binary: bytes | None = None
    start_date: str | None = None
    end_date: str | None = None
    logo_props: dict
    state: InitiativeState | None = None
    lead: str | None = None
    workspace: str
    created_at: str | None = None
    updated_at: str | None = None
    deleted_at: str | None = None


# pagination.py
class PaginatedResponse(BaseModel):
    """Base class for all paginated responses with common pagination properties."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    grouped_by: str | None = None
    sub_grouped_by: str | None = None
    total_count: int
    next_cursor: str
    prev_cursor: str
    next_page_results: bool
    prev_page_results: bool
    count: int
    total_pages: int
    total_results: int
    extra_stats: str | None = None


# initiatives.py
class PaginatedInitiativeResponse(PaginatedResponse):
    """Paginated initiative response model."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    results: list[Initiative]


# initiatives.py
class InitiativeLabel(BaseModel):
    """Initiative label model."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str
    name: str
    description: str | None = None
    color: str | None = None
    sort_order: float | None = None
    workspace: str
    created_at: str | None = None
    updated_at: str | None = None
    deleted_at: str | None = None


# initiatives.py
class PaginatedInitiativeLabelResponse(PaginatedResponse):
    """Paginated initiative label response model."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    results: list[InitiativeLabel]


# teamspaces.py
class Teamspace(BaseModel):
    """Teamspace model."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str
    name: str
    description_json: dict | str | None = None
    description_html: str | None = None
    description_stripped: str | None = None
    description_binary: bytes | None = None
    logo_props: dict | None = None
    lead: str | None = None
    workspace: str
    created_at: str
    updated_at: str
    deleted_at: str | None = None


# teamspaces.py
class PaginatedTeamspaceResponse(BaseModel):
    """Paginated teamspace response model."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    results: list[Teamspace]


# releases.py
class Release(BaseModel):
    """Release response model.

    `description` is returned as a nested object ({description_html, description_json,
    ...}), not a plain string. Write it with `description_html` / `description_json`
    on create/update.
    """

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    name: str | None = None
    description: Any | None = None
    status: str | None = None
    target_date: str | None = None
    release_date: str | None = None
    lead: str | None = None
    tag: str | None = None
    is_latest: bool | None = None
    is_prerelease: bool | None = None
    external_source: str | None = None
    external_id: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    created_by: str | None = None
    updated_by: str | None = None
    workspace: str | None = None

    # Deprecated: never populated by the API. Kept so existing callers do not break.
    start_date: str | None = None
    logo_props: Any | None = None


# releases.py
class PaginatedReleaseResponse(PaginatedResponse):
    """Paginated response for the releases list endpoint."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    results: list[Release]


# releases.py
class ReleaseTag(BaseModel):
    """Release tag response model.

    A tag is a version marker (version + optional git metadata), not a label.
    """

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    version: str | None = None
    description: str | None = None
    commit_hash: str | None = None
    git_tag: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    workspace: str | None = None

    # Deprecated: a tag has no name/color/sort_order. Kept so old readers do not break.
    name: str | None = None
    color: str | None = None
    sort_order: float | None = None


# releases.py
class PaginatedReleaseTagResponse(PaginatedResponse):
    """Paginated response for the release tags list endpoint."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    results: list[ReleaseTag]


# releases.py
class ReleaseLabel(BaseModel):
    """Release label response model."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    name: str | None = None
    color: str | None = None
    sort_order: float | None = None
    workspace: str | None = None


# releases.py
class PaginatedReleaseLabelResponse(PaginatedResponse):
    """Paginated response for the release labels list endpoint."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    results: list[ReleaseLabel]


# releases.py
class ReleaseWorkItem(BaseModel):
    """A work item linked to a release, as returned by the list endpoint."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str
    name: str | None = None
    project_id: str | None = None


# releases.py
class PaginatedReleaseWorkItemResponse(PaginatedResponse):
    """Paginated response for the release work-items list endpoint."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    results: list[ReleaseWorkItem]


# releases.py
class ReleaseComment(BaseModel):
    """Release comment response model.

    `comment` is a nested object ({description_html, ...}). Write it with
    `comment_html`.
    """

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    comment: Any | None = None
    is_hidden: bool | None = None
    is_resolved: bool | None = None
    parent: str | None = None
    edited_at: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    created_by: str | None = None
    updated_by: str | None = None
    workspace: str | None = None
    release: str | None = None


# releases.py
class PaginatedReleaseCommentResponse(PaginatedResponse):
    """Paginated response for the release comments list endpoint."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    results: list[ReleaseComment]


# releases.py
class ReleaseLink(BaseModel):
    """Release link response model."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    title: str | None = None
    url: str | None = None
    metadata: Any | None = None
    created_at: str | None = None
    updated_at: str | None = None
    workspace: str | None = None
    release: str | None = None


# releases.py
class PaginatedReleaseLinkResponse(PaginatedResponse):
    """Paginated response for the release links list endpoint."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    results: list[ReleaseLink]


# releases.py
class ReleaseChangelog(BaseModel):
    """Release changelog response model."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    changelog: Any | None = None
    created_at: str | None = None
    updated_at: str | None = None
    created_by: str | None = None
    updated_by: str | None = None
    workspace: str | None = None
    release: str | None = None


# workspaces.py
class WorkspaceFeature(BaseModel):
    """Workspace feature model.

    All fields are optional so a caller can toggle a single feature; the update
    endpoint is a partial (PATCH) that only applies the fields that are sent.
    """

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    project_grouping: bool | None = None
    initiatives: bool | None = None
    teams: bool | None = None
    customers: bool | None = None
    wiki: bool | None = None
    pi: bool | None = None
    work_item_types: bool | None = None
    releases: bool | None = None
    # Read-only: reports whether states and workflows live at the workspace
    # level (workspace governance). Only the governance migration can change
    # it — the update endpoint rejects it as an input.
    states_owned_by_workspace: bool | None = None


# enums.py
NetworkEnum = int


# enums.py
TimezoneEnum = Literal[
    "Africa/Abidjan",
    "Africa/Accra",
    "Africa/Addis_Ababa",
    "Africa/Algiers",
    "Africa/Asmara",
    "Africa/Bamako",
    "Africa/Bangui",
    "Africa/Banjul",
    "Africa/Bissau",
    "Africa/Blantyre",
    "Africa/Brazzaville",
    "Africa/Bujumbura",
    "Africa/Cairo",
    "Africa/Casablanca",
    "Africa/Ceuta",
    "Africa/Conakry",
    "Africa/Dakar",
    "Africa/Dar_es_Salaam",
    "Africa/Djibouti",
    "Africa/Douala",
    "Africa/El_Aaiun",
    "Africa/Freetown",
    "Africa/Gaborone",
    "Africa/Harare",
    "Africa/Johannesburg",
    "Africa/Juba",
    "Africa/Kampala",
    "Africa/Khartoum",
    "Africa/Kigali",
    "Africa/Kinshasa",
    "Africa/Lagos",
    "Africa/Libreville",
    "Africa/Lome",
    "Africa/Luanda",
    "Africa/Lubumbashi",
    "Africa/Lusaka",
    "Africa/Malabo",
    "Africa/Maputo",
    "Africa/Maseru",
    "Africa/Mbabane",
    "Africa/Mogadishu",
    "Africa/Monrovia",
    "Africa/Nairobi",
    "Africa/Ndjamena",
    "Africa/Niamey",
    "Africa/Nouakchott",
    "Africa/Ouagadougou",
    "Africa/Porto-Novo",
    "Africa/Sao_Tome",
    "Africa/Tripoli",
    "Africa/Tunis",
    "Africa/Windhoek",
    "America/Adak",
    "America/Anchorage",
    "America/Anguilla",
    "America/Antigua",
    "America/Araguaina",
    "America/Argentina/Buenos_Aires",
    "America/Argentina/Catamarca",
    "America/Argentina/Cordoba",
    "America/Argentina/Jujuy",
    "America/Argentina/La_Rioja",
    "America/Argentina/Mendoza",
    "America/Argentina/Rio_Gallegos",
    "America/Argentina/Salta",
    "America/Argentina/San_Juan",
    "America/Argentina/San_Luis",
    "America/Argentina/Tucuman",
    "America/Argentina/Ushuaia",
    "America/Aruba",
    "America/Asuncion",
    "America/Atikokan",
    "America/Bahia",
    "America/Bahia_Banderas",
    "America/Barbados",
    "America/Belem",
    "America/Belize",
    "America/Blanc-Sablon",
    "America/Boa_Vista",
    "America/Bogota",
    "America/Boise",
    "America/Cambridge_Bay",
    "America/Campo_Grande",
    "America/Cancun",
    "America/Caracas",
    "America/Cayenne",
    "America/Cayman",
    "America/Chicago",
    "America/Chihuahua",
    "America/Ciudad_Juarez",
    "America/Costa_Rica",
    "America/Creston",
    "America/Cuiaba",
    "America/Curacao",
    "America/Danmarkshavn",
    "America/Dawson",
    "America/Dawson_Creek",
    "America/Denver",
    "America/Detroit",
    "America/Dominica",
    "America/Edmonton",
    "America/Eirunepe",
    "America/El_Salvador",
    "America/Fort_Nelson",
    "America/Fortaleza",
    "America/Glace_Bay",
    "America/Goose_Bay",
    "America/Grand_Turk",
    "America/Grenada",
    "America/Guadeloupe",
    "America/Guatemala",
    "America/Guayaquil",
    "America/Guyana",
    "America/Halifax",
    "America/Havana",
    "America/Hermosillo",
    "America/Indiana/Indianapolis",
    "America/Indiana/Knox",
    "America/Indiana/Marengo",
    "America/Indiana/Petersburg",
    "America/Indiana/Tell_City",
    "America/Indiana/Vevay",
    "America/Indiana/Vincennes",
    "America/Indiana/Winamac",
    "America/Inuvik",
    "America/Iqaluit",
    "America/Jamaica",
    "America/Juneau",
    "America/Kentucky/Louisville",
    "America/Kentucky/Monticello",
    "America/Kralendijk",
    "America/La_Paz",
    "America/Lima",
    "America/Los_Angeles",
    "America/Lower_Princes",
    "America/Maceio",
    "America/Managua",
    "America/Manaus",
    "America/Marigot",
    "America/Martinique",
    "America/Matamoros",
    "America/Mazatlan",
    "America/Menominee",
    "America/Merida",
    "America/Metlakatla",
    "America/Mexico_City",
    "America/Miquelon",
    "America/Moncton",
    "America/Monterrey",
    "America/Montevideo",
    "America/Montserrat",
    "America/Nassau",
    "America/New_York",
    "America/Nome",
    "America/Noronha",
    "America/North_Dakota/Beulah",
    "America/North_Dakota/Center",
    "America/North_Dakota/New_Salem",
    "America/Nuuk",
    "America/Ojinaga",
    "America/Panama",
    "America/Paramaribo",
    "America/Phoenix",
    "America/Port-au-Prince",
    "America/Port_of_Spain",
    "America/Porto_Velho",
    "America/Puerto_Rico",
    "America/Punta_Arenas",
    "America/Rankin_Inlet",
    "America/Recife",
    "America/Regina",
    "America/Resolute",
    "America/Rio_Branco",
    "America/Santarem",
    "America/Santiago",
    "America/Santo_Domingo",
    "America/Sao_Paulo",
    "America/Scoresbysund",
    "America/Sitka",
    "America/St_Barthelemy",
    "America/St_Johns",
    "America/St_Kitts",
    "America/St_Lucia",
    "America/St_Thomas",
    "America/St_Vincent",
    "America/Swift_Current",
    "America/Tegucigalpa",
    "America/Thule",
    "America/Tijuana",
    "America/Toronto",
    "America/Tortola",
    "America/Vancouver",
    "America/Whitehorse",
    "America/Winnipeg",
    "America/Yakutat",
    "Antarctica/Casey",
    "Antarctica/Davis",
    "Antarctica/DumontDUrville",
    "Antarctica/Macquarie",
    "Antarctica/Mawson",
    "Antarctica/McMurdo",
    "Antarctica/Palmer",
    "Antarctica/Rothera",
    "Antarctica/Syowa",
    "Antarctica/Troll",
    "Antarctica/Vostok",
    "Arctic/Longyearbyen",
    "Asia/Aden",
    "Asia/Almaty",
    "Asia/Amman",
    "Asia/Anadyr",
    "Asia/Aqtau",
    "Asia/Aqtobe",
    "Asia/Ashgabat",
    "Asia/Atyrau",
    "Asia/Baghdad",
    "Asia/Bahrain",
    "Asia/Baku",
    "Asia/Bangkok",
    "Asia/Barnaul",
    "Asia/Beirut",
    "Asia/Bishkek",
    "Asia/Brunei",
    "Asia/Chita",
    "Asia/Choibalsan",
    "Asia/Colombo",
    "Asia/Damascus",
    "Asia/Dhaka",
    "Asia/Dili",
    "Asia/Dubai",
    "Asia/Dushanbe",
    "Asia/Famagusta",
    "Asia/Gaza",
    "Asia/Hebron",
    "Asia/Ho_Chi_Minh",
    "Asia/Hong_Kong",
    "Asia/Hovd",
    "Asia/Irkutsk",
    "Asia/Jakarta",
    "Asia/Jayapura",
    "Asia/Jerusalem",
    "Asia/Kabul",
    "Asia/Kamchatka",
    "Asia/Karachi",
    "Asia/Kathmandu",
    "Asia/Khandyga",
    "Asia/Kolkata",
    "Asia/Krasnoyarsk",
    "Asia/Kuala_Lumpur",
    "Asia/Kuching",
    "Asia/Kuwait",
    "Asia/Macau",
    "Asia/Magadan",
    "Asia/Makassar",
    "Asia/Manila",
    "Asia/Muscat",
    "Asia/Nicosia",
    "Asia/Novokuznetsk",
    "Asia/Novosibirsk",
    "Asia/Omsk",
    "Asia/Oral",
    "Asia/Phnom_Penh",
    "Asia/Pontianak",
    "Asia/Pyongyang",
    "Asia/Qatar",
    "Asia/Qostanay",
    "Asia/Qyzylorda",
    "Asia/Riyadh",
    "Asia/Sakhalin",
    "Asia/Samarkand",
    "Asia/Seoul",
    "Asia/Shanghai",
    "Asia/Singapore",
    "Asia/Srednekolymsk",
    "Asia/Taipei",
    "Asia/Tashkent",
    "Asia/Tbilisi",
    "Asia/Tehran",
    "Asia/Thimphu",
    "Asia/Tokyo",
    "Asia/Tomsk",
    "Asia/Ulaanbaatar",
    "Asia/Urumqi",
    "Asia/Ust-Nera",
    "Asia/Vientiane",
    "Asia/Vladivostok",
    "Asia/Yakutsk",
    "Asia/Yangon",
    "Asia/Yekaterinburg",
    "Asia/Yerevan",
    "Atlantic/Azores",
    "Atlantic/Bermuda",
    "Atlantic/Canary",
    "Atlantic/Cape_Verde",
    "Atlantic/Faroe",
    "Atlantic/Madeira",
    "Atlantic/Reykjavik",
    "Atlantic/South_Georgia",
    "Atlantic/St_Helena",
    "Atlantic/Stanley",
    "Australia/Adelaide",
    "Australia/Brisbane",
    "Australia/Broken_Hill",
    "Australia/Darwin",
    "Australia/Eucla",
    "Australia/Hobart",
    "Australia/Lindeman",
    "Australia/Lord_Howe",
    "Australia/Melbourne",
    "Australia/Perth",
    "Australia/Sydney",
    "Canada/Atlantic",
    "Canada/Central",
    "Canada/Eastern",
    "Canada/Mountain",
    "Canada/Newfoundland",
    "Canada/Pacific",
    "Europe/Amsterdam",
    "Europe/Andorra",
    "Europe/Astrakhan",
    "Europe/Athens",
    "Europe/Belgrade",
    "Europe/Berlin",
    "Europe/Bratislava",
    "Europe/Brussels",
    "Europe/Bucharest",
    "Europe/Budapest",
    "Europe/Busingen",
    "Europe/Chisinau",
    "Europe/Copenhagen",
    "Europe/Dublin",
    "Europe/Gibraltar",
    "Europe/Guernsey",
    "Europe/Helsinki",
    "Europe/Isle_of_Man",
    "Europe/Istanbul",
    "Europe/Jersey",
    "Europe/Kaliningrad",
    "Europe/Kirov",
    "Europe/Kyiv",
    "Europe/Lisbon",
    "Europe/Ljubljana",
    "Europe/London",
    "Europe/Luxembourg",
    "Europe/Madrid",
    "Europe/Malta",
    "Europe/Mariehamn",
    "Europe/Minsk",
    "Europe/Monaco",
    "Europe/Moscow",
    "Europe/Oslo",
    "Europe/Paris",
    "Europe/Podgorica",
    "Europe/Prague",
    "Europe/Riga",
    "Europe/Rome",
    "Europe/Samara",
    "Europe/San_Marino",
    "Europe/Sarajevo",
    "Europe/Saratov",
    "Europe/Simferopol",
    "Europe/Skopje",
    "Europe/Sofia",
    "Europe/Stockholm",
    "Europe/Tallinn",
    "Europe/Tirane",
    "Europe/Ulyanovsk",
    "Europe/Vaduz",
    "Europe/Vatican",
    "Europe/Vienna",
    "Europe/Vilnius",
    "Europe/Volgograd",
    "Europe/Warsaw",
    "Europe/Zagreb",
    "Europe/Zurich",
    "GMT",
    "Indian/Antananarivo",
    "Indian/Chagos",
    "Indian/Christmas",
    "Indian/Cocos",
    "Indian/Comoro",
    "Indian/Kerguelen",
    "Indian/Mahe",
    "Indian/Maldives",
    "Indian/Mauritius",
    "Indian/Mayotte",
    "Indian/Reunion",
    "Pacific/Apia",
    "Pacific/Auckland",
    "Pacific/Bougainville",
    "Pacific/Chatham",
    "Pacific/Chuuk",
    "Pacific/Easter",
    "Pacific/Efate",
    "Pacific/Fakaofo",
    "Pacific/Fiji",
    "Pacific/Funafuti",
    "Pacific/Galapagos",
    "Pacific/Gambier",
    "Pacific/Guadalcanal",
    "Pacific/Guam",
    "Pacific/Honolulu",
    "Pacific/Kanton",
    "Pacific/Kiritimati",
    "Pacific/Kosrae",
    "Pacific/Kwajalein",
    "Pacific/Majuro",
    "Pacific/Marquesas",
    "Pacific/Midway",
    "Pacific/Nauru",
    "Pacific/Niue",
    "Pacific/Norfolk",
    "Pacific/Noumea",
    "Pacific/Pago_Pago",
    "Pacific/Palau",
    "Pacific/Pitcairn",
    "Pacific/Pohnpei",
    "Pacific/Port_Moresby",
    "Pacific/Rarotonga",
    "Pacific/Saipan",
    "Pacific/Tahiti",
    "Pacific/Tarawa",
    "Pacific/Tongatapu",
    "Pacific/Wake",
    "Pacific/Wallis",
    "US/Alaska",
    "US/Arizona",
    "US/Central",
    "US/Eastern",
    "US/Hawaii",
    "US/Mountain",
    "US/Pacific",
    "UTC",
]


# projects.py
class Project(BaseModel):
    """Project model."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    total_members: int | None = None
    total_cycles: int | None = None
    total_modules: int | None = None
    is_member: bool | None = None
    sort_order: float | None = None
    member_role: int | None = None
    is_deployed: bool | None = None
    cover_image_url: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    deleted_at: str | None = None
    name: str
    description: str | None = None
    description_text: Any | None = None
    description_html: Any | None = None
    network: NetworkEnum | None = None
    identifier: str
    emoji: str | None = None
    icon_prop: Any | None = None
    module_view: bool | None = None
    cycle_view: bool | None = None
    issue_views_view: bool | None = None
    page_view: bool | None = None
    intake_view: bool | None = None
    is_time_tracking_enabled: bool | None = None
    is_issue_type_enabled: bool | None = None
    guest_view_all_features: bool | None = None
    cover_image: str | None = None
    archive_in: int | None = None
    close_in: int | None = None
    logo_props: Any | None = None
    archived_at: str | None = None
    timezone: TimezoneEnum | None = None
    external_source: str | None = None
    external_id: str | None = None
    created_by: str | None = None
    updated_by: str | None = None
    workspace: str | None = None
    default_assignee: str | None = None
    project_lead: str | None = None
    cover_image_asset: str | None = None
    estimate: str | None = None
    default_state: str | None = None


# projects.py
class PaginatedProjectResponse(PaginatedResponse):
    """Paginated response for projects."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    results: list[Project]


# users.py
class UserLite(BaseModel):
    """Lite user information."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    email: str | None = None
    avatar: str | None = None
    avatar_url: str | None = Field(None, description="Avatar URL")
    display_name: str | None = None


# users.py
class PaginatedUserLiteResponse(PaginatedResponse):
    """Paginated response for user lite."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    results: list[UserLite]


# enums.py
PriorityEnum = Literal["urgent", "high", "medium", "low", "none"]


# enums.py
GroupEnum = Literal[
    "backlog",
    "unstarted",
    "started",
    "completed",
    "cancelled",
    "triage",
]


# states.py
class StateLite(BaseModel):
    """Lite state information."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    name: str | None = None
    color: str | None = None
    group: GroupEnum | None = None


# work_items.py
class WorkItem(BaseModel):
    """Work item model."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    type_id: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    deleted_at: str | None = None
    point: int | None = None
    name: str | None = None
    description_html: str | None = None
    description_stripped: str | None = None
    description_binary: str | None = None
    priority: PriorityEnum | None = None
    start_date: str | None = None
    target_date: str | None = None
    sequence_id: int | None = None
    sort_order: float | None = None
    completed_at: str | None = None
    archived_at: str | None = None
    is_draft: bool | None = None
    external_source: str | None = None
    external_id: str | None = None
    created_by: str | None = None
    updated_by: str | None = None
    project: str | dict | None = None
    workspace: str | None = None
    parent: str | None = None
    state: str | StateLite | None = None
    estimate_point: str | None = None
    type: str | dict | None = None


# work_items.py
class PaginatedWorkItemResponse(PaginatedResponse):
    """Paginated response for work items."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    results: list[WorkItem]


# initiatives.py
class CreateInitiative(BaseModel):
    """Create initiative model."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    name: str
    description_html: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    logo_props: dict | None = None
    state: InitiativeState | None = None
    lead: str | None = None


# releases.py
class CreateRelease(BaseModel):
    """Request model for creating a release.

    Set the body with `description_html` / `description_json`. `status` is one of
    "unreleased" (default), "released", "cancelled".
    """

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    name: str
    description_html: str | None = None
    description_json: Any | None = None
    status: str | None = None
    target_date: str | None = None
    release_date: str | None = None
    lead: str | None = None
    tag: str | None = None
    is_prerelease: bool | None = None
    external_source: str | None = None
    external_id: str | None = None

    # Deprecated: ignored by the API. Kept for backward compatibility.
    description: str | None = None
    start_date: str | None = None
    logo_props: Any | None = None


# teamspaces.py
class CreateTeamspace(BaseModel):
    """Create teamspace model."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    name: str
    description_html: str | None = None
    logo_props: dict | None = None
    lead: str | None = None


# releases.py
class CreateReleaseTag(BaseModel):
    """Request model for creating a release tag.

    `version` must be unique in the workspace. `name` and `color` are ignored (a
    tag is not a label) and kept only for backward compatibility.
    """

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    version: str
    description: str | None = None
    commit_hash: str | None = None
    git_tag: str | None = None

    # Deprecated: ignored by the API. Kept for backward compatibility.
    name: str | None = None
    color: str | None = None


# releases.py
class CreateReleaseLabel(BaseModel):
    """Request model for creating a release label."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    name: str
    color: str | None = None
    sort_order: int | None = None


# releases.py
class UpdateReleaseChangelog(BaseModel):
    """Request model for updating a release changelog body."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    description_html: str | None = None
    description_json: Any | None = None


# releases.py
class AddReleaseWorkItems(BaseModel):
    """Request model for linking work items to a release."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    work_item_ids: list[str]


# releases.py
class AddReleaseItemLabel(BaseModel):
    """Request model for attaching labels to a release."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    label_ids: list[str]


Initiative.model_rebuild()
PaginatedResponse.model_rebuild()
PaginatedInitiativeResponse.model_rebuild()
InitiativeLabel.model_rebuild()
PaginatedInitiativeLabelResponse.model_rebuild()
Teamspace.model_rebuild()
PaginatedTeamspaceResponse.model_rebuild()
Release.model_rebuild()
PaginatedReleaseResponse.model_rebuild()
ReleaseTag.model_rebuild()
PaginatedReleaseTagResponse.model_rebuild()
ReleaseLabel.model_rebuild()
PaginatedReleaseLabelResponse.model_rebuild()
ReleaseWorkItem.model_rebuild()
PaginatedReleaseWorkItemResponse.model_rebuild()
ReleaseComment.model_rebuild()
PaginatedReleaseCommentResponse.model_rebuild()
ReleaseLink.model_rebuild()
PaginatedReleaseLinkResponse.model_rebuild()
ReleaseChangelog.model_rebuild()
WorkspaceFeature.model_rebuild()
Project.model_rebuild()
PaginatedProjectResponse.model_rebuild()
UserLite.model_rebuild()
PaginatedUserLiteResponse.model_rebuild()
StateLite.model_rebuild()
WorkItem.model_rebuild()
PaginatedWorkItemResponse.model_rebuild()
CreateInitiative.model_rebuild()
CreateRelease.model_rebuild()
CreateTeamspace.model_rebuild()
CreateReleaseTag.model_rebuild()
CreateReleaseLabel.model_rebuild()
UpdateReleaseChangelog.model_rebuild()
AddReleaseWorkItems.model_rebuild()
AddReleaseItemLabel.model_rebuild()

