# SPDX-License-Identifier: AGPL-3.0-only
"""2.8 Tableaux de bord : droits, portée, filtres (objet et sous-ensemble de PQL), données des widgets.

Vocabulaire du SDK plane-sdk (models/v2/dashboards.py) : types de graphiques, modèles, axes, mesures.
Les types de la version payante que le fork ne calcule pas sont listés « available: false » et refusés
à la création. Deux types propres au fork lisent les autres lots : PLUS_TIME_SPENT (temps passé, lot 3)
et PLUS_PROJECT_UPDATES (mises à jour, lot 4).
"""

import math
import re
from datetime import date, timedelta

from django.apps import apps as django_apps
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDay, TruncMonth, TruncWeek, TruncYear
from django.utils import timezone

from plane.db.models import Cycle, Issue, IssueAssignee, IssueRelation, Label, Module, Project, State, User

from . import services
from .models import PRIVATE, PUBLIC, Dashboard, Widget
from .services import OPEN_GROUPS, PortfolioError, PortfolioNotFound

AXIS_CHARTS = ("BAR_CHART", "LINE_CHART", "AREA_CHART", "PIE_CHART", "DONUT_CHART")
CHART_MODELS = {
    "BAR_CHART": ("BASIC", "STACKED", "GROUPED"),
    "LINE_CHART": ("BASIC", "MULTI_LINE"),
    "AREA_CHART": ("BASIC", "STACKED", "COMPARISON"),
    "PIE_CHART": ("BASIC",),
    "DONUT_CHART": ("BASIC", "PROGRESS"),
    "NUMBER": ("BASIC",),
    "WORK_ITEMS_TABLE": ("BASIC",),
    "ASSIGNED_WORK_ITEMS_TABLE": ("BASIC",),
    "WORK_ITEMS_STATISTICS": ("BASIC",),
    "CYCLE_PROGRESS_BAR": ("BASIC",),
    "ACTIVE_CYCLE_PROGRESS_BAR": ("BASIC",),
    "PLUS_TIME_SPENT": ("BASIC",),
    "PLUS_PROJECT_UPDATES": ("BASIC",),
}
GROUPED_MODELS = ("STACKED", "GROUPED", "MULTI_LINE", "COMPARISON")
CHART_NAMES = {
    "BAR_CHART": "Barres",
    "LINE_CHART": "Courbe",
    "AREA_CHART": "Aire",
    "PIE_CHART": "Camembert",
    "DONUT_CHART": "Anneau",
    "NUMBER": "Compteur",
    "TABLE_CHART": "Tableau croisé",
    "WORK_ITEMS_TABLE": "Liste de tâches",
    "ASSIGNED_WORK_ITEMS_TABLE": "Mes tâches",
    "WORK_ITEMS_STATISTICS": "Statistiques des tâches",
    "WORK_ITEM_TYPE_PROGRESS": "Avancement par type de tâche",
    "WORK_ITEMS_SMART_COUNTER": "Compteur intelligent",
    "WORK_ITEMS_SMART_GAUGE": "Jauge intelligente",
    "CYCLE_PROGRESS_BAR": "Avancement des cycles",
    "ACTIVE_CYCLE_PROGRESS_BAR": "Avancement des cycles en cours",
    "INTAKE_VOLUME_BY_SOURCE": "Demandes par origine",
    "INTAKE_ITEMS_AGEING": "Ancienneté des demandes",
    "INTAKE_ACCEPT_VS_DECLINE_AVERAGE": "Demandes acceptées / refusées (moyenne)",
    "INTAKE_ACCEPT_VS_DECLINE": "Demandes acceptées / refusées",
    "INTAKE_BREAKDOWN": "Répartition des demandes",
    "PLUS_TIME_SPENT": "Temps passé",
    "PLUS_PROJECT_UPDATES": "Mises à jour des projets",
}
SDK_WRITE_TYPES = (
    "BAR_CHART", "LINE_CHART", "AREA_CHART", "PIE_CHART", "DONUT_CHART", "NUMBER", "TABLE_CHART",
    "WORK_ITEMS_TABLE", "ASSIGNED_WORK_ITEMS_TABLE", "WORK_ITEMS_STATISTICS", "WORK_ITEM_TYPE_PROGRESS",
    "WORK_ITEMS_SMART_COUNTER", "WORK_ITEMS_SMART_GAUGE", "CYCLE_PROGRESS_BAR", "ACTIVE_CYCLE_PROGRESS_BAR",
    "INTAKE_VOLUME_BY_SOURCE", "INTAKE_ITEMS_AGEING", "INTAKE_ACCEPT_VS_DECLINE_AVERAGE",
    "INTAKE_ACCEPT_VS_DECLINE", "INTAKE_BREAKDOWN",
)  # fmt: skip
METRICS = (
    "WORK_ITEM_COUNT",
    "PENDING_WORK_ITEM_COUNT",
    "COMPLETED_WORK_ITEM_COUNT",
    "IN_PROGRESS_WORK_ITEM_COUNT",
    "WORK_ITEM_DUE_THIS_WEEK_COUNT",
    "WORK_ITEM_DUE_TODAY_COUNT",
    "BLOCKED_WORK_ITEM_COUNT",
)
DATE_GROUPINGS = {"DAY": TruncDay, "WEEK": TruncWeek, "MONTH": TruncMonth, "YEAR": TruncYear}
# Propriété d'axe -> champ de la tâche.
AXES = {
    "STATE_GROUPS": "state__group",
    "STATES": "state_id",
    "PRIORITY": "priority",
    "ASSIGNEES": "issue_assignee__assignee_id",
    "LABELS": "label_issue__label_id",
    "PROJECTS": "project_id",
    "CYCLES": "issue_cycle__cycle_id",
    "MODULES": "issue_module__module_id",
    "CREATED_BY": "created_by_id",
}
DATE_AXES = {
    "CREATED_AT": "created_at",
    "START_DATE": "start_date",
    "TARGET_DATE": "target_date",
    "COMPLETED_AT": "completed_at",
}
GROUP_LABELS = {
    "backlog": ("Backlog", "#a3a3a3"),
    "unstarted": ("À faire", "#3b82f6"),
    "started": ("En cours", "#f59e0b"),
    "completed": ("Terminées", "#16a34a"),
    "cancelled": ("Annulées", "#ef4444"),
}
PRIORITY_LABELS = {
    "urgent": ("Urgente", "#dc2626"),
    "high": ("Haute", "#f97316"),
    "medium": ("Moyenne", "#eab308"),
    "low": ("Basse", "#3b82f6"),
    "none": ("Aucune", "#a3a3a3"),
}
TABLE_PRESETS = ("open", "overdue", "due_this_week", "all")
MAX_CHARTS = 50


# --- Droits et portée ----------------------------------------------------------------------


def dashboards_for(user, workspace):
    """Tableaux visibles : les siens, les publics (membres et administrateurs), ceux partagés avec soi."""
    role = services.workspace_role(user, workspace.id)
    if role is None or role < services.MEMBER:
        return Dashboard.objects.none()
    return (
        Dashboard.objects.filter(workspace=workspace, archived_at__isnull=True)
        .filter(Q(owned_by=user) | Q(access=PUBLIC) | Q(shared_with=user))
        .distinct()
    )


def dashboard_for(user, workspace, dashboard_id):
    dashboard = dashboards_for(user, workspace).filter(id=dashboard_id).first()
    if dashboard is None:
        raise PortfolioNotFound("Tableau de bord introuvable.")
    return dashboard


def can_edit(user, dashboard):
    return dashboard.owned_by_id == user.id


def require_edit(user, dashboard):
    if not can_edit(user, dashboard):
        raise PortfolioError("Seul le propriétaire du tableau de bord peut le modifier.")


def scope_project_ids(user, dashboard):
    """Projets lus par les widgets : ceux du tableau et de son équipe, sinon tous ; toujours visibles."""
    visible = services.visible_project_ids(user, dashboard.workspace_id)
    chosen = set(dashboard.projects.values_list("id", flat=True))
    if dashboard.teamspace_id:
        chosen |= set(dashboard.teamspace.project_links.values_list("project_id", flat=True))
    return visible & chosen if chosen or dashboard.teamspace_id else visible


# --- Filtres -------------------------------------------------------------------------------

FILTER_FIELDS = {
    "priority": "priority",
    "state_group": "state__group",
    "state_id": "state_id",
    "assignee_id": "issue_assignee__assignee_id",
    "label_id": "label_issue__label_id",
    "project_id": "project_id",
    "cycle_id": "issue_cycle__cycle_id",
    "module_id": "issue_module__module_id",
    "created_by_id": "created_by_id",
}


def _values(value):
    if isinstance(value, list | tuple):
        return [str(v) for v in value]
    return [part.strip() for part in str(value).split(",") if part.strip()]


def filters_q(filters):
    """Objet de filtres : {"priority__in": "urgent,high", "state_group": "started", "is_overdue": true…}."""
    if not filters:
        return Q()
    if not isinstance(filters, dict):
        raise PortfolioError("filters doit être un objet JSON.")
    q = Q()
    for key, value in filters.items():
        if key in ("is_overdue", "overdue"):
            if services.to_bool(value, key):
                q &= services.overdue_q()
            continue
        if key in ("target_date__lt", "target_date__gte", "target_date__lte", "start_date__gte", "start_date__lte"):
            q &= Q(**{key: services.parse_date(value, key)})
            continue
        base = key.removesuffix("__in")
        if base not in FILTER_FIELDS:
            raise PortfolioError(f"Filtre inconnu « {key} » : {', '.join(sorted(FILTER_FIELDS))} (avec ou sans __in).")
        q &= Q(**{f"{FILTER_FIELDS[base]}__in": _values(value)})
    return q


# Sous-ensemble de PQL : clauses reliées par AND ; =, !=, IN, NOT IN, ~, <, <=, >, >= ;
# fonctions currentUser(), openStates(), closedStates(), activeCycle(), today(), isOverdue().
PQL_FIELDS = {
    "priority": "priority",
    "stateGroup": "state__group",
    "state": "state_id",
    "label": "label_issue__label_id",
    "assignee": "issue_assignee__assignee_id",
    "project": "project_id",
    "cycle": "issue_cycle__cycle_id",
    "module": "issue_module__module_id",
    "createdBy": "created_by_id",
    "title": "name",
    "dueDate": "target_date",
    "startDate": "start_date",
}
_TOKEN = re.compile(r'\s*(?:(?P<str>"[^"]*"|\'[^\']*\')|(?P<op><=|>=|!=|=|<|>|~|\(|\)|,)|(?P<word>[A-Za-z_][\w.]*))')


def _tokens(text):
    pos, out = 0, []
    text = text.strip()
    while pos < len(text):
        match = _TOKEN.match(text, pos)
        if not match or match.end() == pos:
            raise PortfolioError(f"PQL : je ne comprends pas « {text[pos : pos + 20]} ».")
        pos = match.end()
        if match.group("str") is not None:
            out.append(("str", match.group("str")[1:-1]))
        elif match.group("op") is not None:
            out.append(("op", match.group("op")))
        else:
            out.append(("word", match.group("word")))
    return out


def pql_q(pql, user):
    if not pql or not str(pql).strip():
        return Q()
    tokens = _tokens(str(pql))
    i = 0

    def peek(n=0):
        return tokens[i + n] if i + n < len(tokens) else (None, None)

    def take():
        nonlocal i
        token = peek()
        if token == (None, None):
            raise PortfolioError("PQL : la requête s'arrête trop tôt.")
        i += 1
        return token

    def function_values(name):
        take(), take()  # "(" ")"
        if name == "currentUser":
            return [str(user.id)]
        if name == "openStates":
            return list(OPEN_GROUPS)
        if name == "closedStates":
            return ["completed", "cancelled"]
        if name == "activeCycle":
            now = timezone.now()
            return [
                str(c)
                for c in Cycle.objects.filter(start_date__lte=now, end_date__gte=now).values_list("id", flat=True)
            ]
        if name == "today":
            return [timezone.now().date().isoformat()]
        raise PortfolioError(f"PQL : fonction « {name}() » non prise en charge.")

    def value():
        kind, text = take()
        if kind == "str":
            return [text]
        if kind == "word" and peek() == ("op", "("):
            return function_values(text)
        if kind == "word" and text.lower() in ("true", "false"):
            return [text.lower()]
        if kind == "word":
            return [text]
        raise PortfolioError(f"PQL : valeur attendue, pas « {text} ».")

    def values_list():
        if peek() != ("op", "("):
            return value()
        take()
        out = []
        while True:
            out += value()
            kind, text = take()
            if text == ")":
                return out
            if text != ",":
                raise PortfolioError("PQL : liste mal formée, séparez les valeurs par des virgules.")

    def clause():
        kind, name = take()
        if kind != "word":
            raise PortfolioError(f"PQL : champ attendu, pas « {name} ».")
        if peek() == ("op", "("):
            take(), take()
            if name == "isOverdue":
                return services.overdue_q()
            raise PortfolioError(f"PQL : prédicat « {name}() » non pris en charge (isOverdue()).")
        if name not in PQL_FIELDS:
            raise PortfolioError(f"PQL : champ « {name} » non pris en charge ({', '.join(PQL_FIELDS)}).")
        field = PQL_FIELDS[name]
        kind, op = take()
        negate = False
        if kind == "word" and op.upper() == "NOT":
            negate, (kind, op) = True, take()
        op = op.upper() if kind == "word" else op
        if op == "~":
            q = Q(**{f"{field}__icontains": value()[0]})
        elif op in ("=", "!=", "IN"):
            values = values_list()
            q = Q(**{f"{field}__in": values}) if len(values) != 1 else Q(**{field: values[0]})
            negate = negate or op == "!="
        elif op in ("<", "<=", ">", ">=") and field in ("target_date", "start_date"):
            suffix = {"<": "lt", "<=": "lte", ">": "gt", ">=": "gte"}[op]
            q = Q(**{f"{field}__{suffix}": services.parse_date(value()[0], name)})
        else:
            raise PortfolioError(f"PQL : opérateur « {op} » non pris en charge pour {name}.")
        return ~q if negate else q

    result = clause()
    while i < len(tokens):
        kind, word = take()
        if kind != "word" or word.upper() != "AND":
            raise PortfolioError("PQL : seules les clauses reliées par AND sont prises en charge.")
        result &= clause()
    return result


def check_filters(user, filters, pql_filters):
    filters_q(filters)
    if pql_filters and not isinstance(pql_filters, dict):
        raise PortfolioError('pql_filters doit être un objet : {"stripped": "<PQL>"}.')
    pql_q((pql_filters or {}).get("stripped"), user)


# --- Tableaux de bord ----------------------------------------------------------------------


def _dashboard_fields(user, workspace, data, creating):
    fields = {}
    if creating or "name" in data:
        fields["name"] = services.text(data, "name", "Le nom du tableau de bord")
    if "access" in data and data["access"] is not None:
        if data["access"] not in (PRIVATE, PUBLIC, "0", "1"):
            raise PortfolioError("access vaut 0 (privé) ou 1 (public : tout l'espace).")
        fields["access"] = int(data["access"])
    if "filters" in data:
        fields["filters"] = data.get("filters") or {}
    if "pql_filters" in data:
        fields["pql_filters"] = data.get("pql_filters") or {}
    if "logo_props" in data:
        fields["logo_props"] = data.get("logo_props") or {}
    if "teamspace_id" in data:
        team_id = data.get("teamspace_id")
        if team_id:
            from .models import Teamspace

            if not Teamspace.objects.filter(workspace=workspace, id=services.parse_uuid(team_id, "Équipe")).exists():
                raise PortfolioError("Équipe introuvable dans cet espace.")
        fields["teamspace_id"] = team_id or None
    check_filters(user, fields.get("filters"), fields.get("pql_filters"))
    return fields


@transaction.atomic
def create_dashboard(user, workspace, data):
    fields = _dashboard_fields(user, workspace, data, True)
    dashboard = Dashboard.objects.create(workspace=workspace, owned_by=user, created_by=user, updated_by=user, **fields)
    _set_relations(dashboard, data)
    return dashboard


def _set_relations(dashboard, data):
    if data.get("project_ids") is not None:
        dashboard.projects.set(services.workspace_project_ids(dashboard.workspace_id, data["project_ids"]))
    if data.get("shared_member_ids") is not None:
        ids = services.workspace_member_ids(dashboard.workspace_id, data["shared_member_ids"])
        dashboard.shared_with.set([i for i in ids if i != dashboard.owned_by_id])


@transaction.atomic
def update_dashboard(user, dashboard, data):
    require_edit(user, dashboard)
    for key, value in _dashboard_fields(user, dashboard.workspace, data, False).items():
        setattr(dashboard, key, value)
    dashboard.updated_by = user
    dashboard.save()
    _set_relations(dashboard, data)
    return dashboard


@transaction.atomic
def copy_dashboard(user, dashboard, data):
    data = data or {}
    name = data.get("name") or f"{dashboard.name} (copie)"[:255]
    copy = Dashboard.objects.create(
        workspace=dashboard.workspace,
        name=name,
        owned_by=user,
        created_by=user,
        updated_by=user,
        access=PRIVATE if dashboard.access not in (PRIVATE, PUBLIC) else dashboard.access,
        teamspace_id=dashboard.teamspace_id,
        filters=dashboard.filters,
        pql_filters=dashboard.pql_filters,
        logo_props=dashboard.logo_props,
    )
    copy.projects.set(dashboard.projects.all())
    for widget in dashboard.widgets.all():
        widget.pk = None
        widget.id = None
        widget._state.adding = True
        widget.dashboard = copy
        widget.created_by = user
        widget.save()
    fields = _dashboard_fields(user, copy.workspace, {k: v for k, v in data.items() if k != "name"}, False)
    for key, value in fields.items():
        setattr(copy, key, value)
    copy.save()
    _set_relations(copy, data)
    return copy


# --- Widgets -------------------------------------------------------------------------------

WIDGET_INT_FIELDS = ("width", "height", "x_axis_coord", "y_axis_coord")
CLEARABLE = ("x_axis_property", "x_axis_date_grouping", "y_axis_metric", "group_by")


def widget_types():
    available = list(CHART_MODELS)
    rows = []
    for chart_type in (*SDK_WRITE_TYPES, "PLUS_TIME_SPENT", "PLUS_PROJECT_UPDATES"):
        if chart_type == "PLUS_TIME_SPENT" and not django_apps.is_installed("plane_plus.worklogs"):
            ok = False
        elif chart_type == "PLUS_PROJECT_UPDATES" and not django_apps.is_installed("plane_plus.pilotage"):
            ok = False
        else:
            ok = chart_type in available
        rows.append(
            {
                "chart_type": chart_type,
                "name": CHART_NAMES.get(chart_type, chart_type),
                "chart_models": list(CHART_MODELS.get(chart_type, ("BASIC",))),
                "available": ok,
            }
        )
    return rows


def _axis_ok(value, label, allow_date=True):
    allowed = {*AXES, *(DATE_AXES if allow_date else ())}
    if value not in allowed:
        raise PortfolioError(f"{label} « {value} » non pris en charge : {', '.join(sorted(allowed))}.")


def validate_widget(user, widget):
    """Refuse (400) un widget incapable d'afficher des données ; rien n'est enregistré."""
    available = {row["chart_type"] for row in widget_types() if row["available"]}
    if widget.chart_type not in available:
        raise PortfolioError(f"Type de widget « {widget.chart_type} » non disponible dans plane-plus.")
    if widget.chart_model not in CHART_MODELS[widget.chart_type]:
        raise PortfolioError(
            f"Le modèle « {widget.chart_model} » ne convient pas à {widget.chart_type} : "
            f"{', '.join(CHART_MODELS[widget.chart_type])}."
        )
    if widget.y_axis_metric and widget.y_axis_metric not in METRICS:
        raise PortfolioError(f"Mesure « {widget.y_axis_metric} » non prise en charge : {', '.join(METRICS)}.")
    if widget.x_axis_date_grouping and widget.x_axis_date_grouping not in DATE_GROUPINGS:
        raise PortfolioError("x_axis_date_grouping vaut DAY, WEEK, MONTH ou YEAR.")
    if widget.chart_type in AXIS_CHARTS and widget.chart_model != "PROGRESS":
        if not widget.x_axis_property:
            raise PortfolioError("Un graphique à axes demande x_axis_property (ex. STATE_GROUPS, PRIORITY).")
        _axis_ok(widget.x_axis_property, "x_axis_property")
    if widget.chart_type == "NUMBER" and not widget.y_axis_metric:
        raise PortfolioError("Un compteur demande y_axis_metric (ex. WORK_ITEM_COUNT).")
    if widget.chart_model in GROUPED_MODELS:
        if not widget.group_by:
            raise PortfolioError(f"Le modèle {widget.chart_model} demande group_by.")
        _axis_ok(widget.group_by, "group_by", allow_date=False)
    elif widget.group_by:
        _axis_ok(widget.group_by, "group_by", allow_date=False)
    if widget.chart_type == "PLUS_TIME_SPENT" and widget.x_axis_property not in (None, "", "ASSIGNEES", "PROJECTS"):
        raise PortfolioError("Le temps passé se regroupe par ASSIGNEES (personne) ou PROJECTS.")
    preset = (widget.config or {}).get("preset")
    if widget.chart_type == "WORK_ITEMS_TABLE" and preset and preset not in TABLE_PRESETS:
        raise PortfolioError(f"config.preset vaut {', '.join(TABLE_PRESETS)}.")
    if widget.last_used_filter not in ("", "rich_filters", "pql_filters"):
        raise PortfolioError("last_used_filter vaut rich_filters ou pql_filters.")
    check_filters(user, widget.filters, widget.pql_filters)


def _apply_widget_fields(widget, data):
    for key in ("name", "chart_type", "chart_model"):
        if key in data and data[key] is not None:
            setattr(widget, key, services.text(data, key, key))
    for key in CLEARABLE:
        if key in data:
            setattr(widget, key, data[key] or None)
    for key in WIDGET_INT_FIELDS:
        if key in data and data[key] is not None:
            try:
                value = int(data[key])
            except (TypeError, ValueError):
                raise PortfolioError(f"{key} doit être un entier positif.") from None
            if value < 0:
                raise PortfolioError(f"{key} doit être un entier positif.")
            setattr(widget, key, value)
    for key in ("config", "filters", "pql_filters", "rich_filters"):
        if key in data and data[key] is not None:
            if not isinstance(data[key], dict):
                raise PortfolioError(f"{key} doit être un objet JSON.")
            setattr(widget, key, data[key])
    if "last_used_filter" in data:
        widget.last_used_filter = data.get("last_used_filter") or "rich_filters"
    elif data.get("pql_filters") and "filters" not in data and (data["pql_filters"] or {}).get("stripped"):
        widget.last_used_filter = "pql_filters"


def create_widget(user, dashboard, data):
    require_edit(user, dashboard)
    for key in ("name", "chart_type", "chart_model"):
        services.text(data, key, key)
    widget = Widget(dashboard=dashboard, created_by=user, updated_by=user)
    if "y_axis_coord" not in data:
        last = dashboard.widgets.order_by("-y_axis_coord").first()
        widget.y_axis_coord = (last.y_axis_coord + last.height) if last else 0
    _apply_widget_fields(widget, data)
    validate_widget(user, widget)
    widget.save()
    return widget


def update_widget(user, dashboard, widget, data):
    require_edit(user, dashboard)
    _apply_widget_fields(widget, data)
    widget.updated_by = user
    validate_widget(user, widget)
    widget.save()
    return widget


# --- Données d'un widget -------------------------------------------------------------------


def widget_issues(user, widget, scope=None):
    dashboard = widget.dashboard
    scope = scope_project_ids(user, dashboard) if scope is None else scope
    issues = Issue.issue_objects.filter(project_id__in=scope)
    issues = issues.filter(filters_q(dashboard.filters)).filter(
        pql_q((dashboard.pql_filters or {}).get("stripped"), user)
    )
    if widget.last_used_filter == "pql_filters":
        issues = issues.filter(pql_q((widget.pql_filters or {}).get("stripped"), user))
    else:
        issues = issues.filter(filters_q(widget.filters))
    return issues.distinct()


def metric_q(metric, today=None):
    today = today or timezone.now().date()
    week_end = today + timedelta(days=6 - today.weekday())
    return {
        None: Q(),
        "": Q(),
        "WORK_ITEM_COUNT": Q(),
        "PENDING_WORK_ITEM_COUNT": Q(state__group__in=OPEN_GROUPS),
        "COMPLETED_WORK_ITEM_COUNT": Q(state__group="completed"),
        "IN_PROGRESS_WORK_ITEM_COUNT": Q(state__group="started"),
        "WORK_ITEM_DUE_THIS_WEEK_COUNT": Q(target_date__gte=today, target_date__lte=week_end)
        & Q(state__group__in=OPEN_GROUPS),
        "WORK_ITEM_DUE_TODAY_COUNT": Q(target_date=today) & Q(state__group__in=OPEN_GROUPS),
        "BLOCKED_WORK_ITEM_COUNT": Q(
            id__in=IssueRelation.objects.filter(
                relation_type="blocked_by", related_issue__state__group__in=OPEN_GROUPS
            ).values("issue_id")
        )
        & Q(state__group__in=OPEN_GROUPS),
    }[metric]


def _axis_field(prop):
    return AXES.get(prop) or DATE_AXES[prop]


def _axis_filter(prop):
    """Les lignes de liaison supprimées (désassignation, retrait d'un cycle…) ne comptent pas."""
    return {
        "ASSIGNEES": Q(issue_assignee__deleted_at__isnull=True),
        "LABELS": Q(label_issue__deleted_at__isnull=True),
        "CYCLES": Q(issue_cycle__deleted_at__isnull=True),
        "MODULES": Q(issue_module__deleted_at__isnull=True),
    }.get(prop, Q())


def schema_for(prop, keys):
    """Nom et couleur de chaque valeur d'un axe."""
    keys = [k for k in keys if k not in (None, "", NONE_KEY)]
    if prop == "STATE_GROUPS":
        return {
            k: {"name": GROUP_LABELS.get(k, (k, None))[0], "color": GROUP_LABELS.get(k, (k, None))[1]} for k in keys
        }
    if prop == "PRIORITY":
        return {
            k: {"name": PRIORITY_LABELS.get(k, (k, None))[0], "color": PRIORITY_LABELS.get(k, (k, None))[1]}
            for k in keys
        }
    if prop == "STATES":
        return {
            str(s.id): {"name": s.name, "color": s.color, "group": s.group} for s in State.objects.filter(id__in=keys)
        }
    if prop in ("ASSIGNEES", "CREATED_BY"):
        return {
            str(u.id): {"name": u.display_name, "avatar_url": u.avatar_url or ""}
            for u in User.objects.filter(id__in=keys)
        }
    if prop == "LABELS":
        return {str(lb.id): {"name": lb.name, "color": lb.color} for lb in Label.objects.filter(id__in=keys)}
    if prop == "PROJECTS":
        return {str(p.id): {"name": p.name, "identifier": p.identifier} for p in Project.objects.filter(id__in=keys)}
    if prop == "CYCLES":
        return {str(c.id): {"name": c.name} for c in Cycle.objects.filter(id__in=keys)}
    if prop == "MODULES":
        return {str(m.id): {"name": m.name} for m in Module.objects.filter(id__in=keys)}
    return {str(k): {"name": str(k)} for k in keys}


NONE_KEY = "none"


def _key(value):
    if value is None:
        return NONE_KEY
    if hasattr(value, "date") and callable(value.date):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def axis_chart(widget, issues):
    prop, group = widget.x_axis_property, widget.group_by
    q = metric_q(widget.y_axis_metric)
    if widget.chart_model == "PROGRESS":
        total = issues.exclude(state__group="cancelled").count()
        done = issues.filter(state__group="completed").count()
        return {
            "data": [
                {"key": "completed", "name": "Terminées", "count": done},
                {"key": "remaining", "name": "Restantes", "count": total - done},
            ],
            "schema": {},
            "percent": round(100 * done / total) if total else 0,
        }
    qs = issues.filter(q).filter(_axis_filter(prop))
    if prop in DATE_AXES:
        trunc = DATE_GROUPINGS.get(widget.x_axis_date_grouping or "WEEK")
        qs = qs.annotate(x=trunc(DATE_AXES[prop])).exclude(x__isnull=True)
        x_field = "x"
    else:
        x_field = _axis_field(prop)
    fields = [x_field]
    if group:
        qs = qs.filter(_axis_filter(group))
        fields.append(_axis_field(group))
    rows = qs.order_by().values(*fields).annotate(n=Count("id", distinct=True))
    buckets, group_keys = {}, []
    for row in rows:
        key = _key(row[x_field])
        bucket = buckets.setdefault(key, {"key": key, "count": 0})
        bucket["count"] += row["n"]
        if group:
            gkey = _key(row[_axis_field(group)])
            bucket[gkey] = bucket.get(gkey, 0) + row["n"]
            if gkey not in group_keys:
                group_keys.append(gkey)
    x_schema = schema_for(prop, list(buckets)) if prop not in DATE_AXES else {}
    data = (
        sorted(buckets.values(), key=lambda b: b["key"])
        if prop in DATE_AXES
        else sorted(buckets.values(), key=lambda b: (-b["count"], b["key"]))
    )
    for bucket in data:
        bucket["name"] = x_schema.get(bucket["key"], {}).get("name") or (
            "Aucun" if bucket["key"] == NONE_KEY else bucket["key"]
        )
    return {
        "data": data,
        "schema": {"x_axis": x_schema, "group": schema_for(group, group_keys) if group else {}},
        "x_axis_schema_key": prop,
        "group_keys": group_keys,
    }


def _page(rows_qs, widget, page, to_row):
    per_page = max(1, min(int((widget.config or {}).get("page_size", 10) or 10), 50))
    total = rows_qs.count()
    pages = max(1, math.ceil(total / per_page))
    page = max(1, min(page or 1, pages))
    start = (page - 1) * per_page
    return {
        "data": [to_row(r) for r in rows_qs[start : start + per_page]],
        "total_count": total,
        "total_pages": pages,
        "page": page,
        "per_page": per_page,
        "next_page": page + 1 if page < pages else None,
        "prev_page": page - 1 if page > 1 else None,
    }


def cycles_chart(user, widget, scope, active_only):
    now = timezone.now()
    cycles = Cycle.objects.filter(project_id__in=scope, archived_at__isnull=True).select_related("project")
    ids = (widget.config or {}).get("cycle_ids")
    if ids:
        cycles = cycles.filter(id__in=_values(ids))
    elif active_only:
        cycles = cycles.filter(start_date__lte=now, end_date__gte=now)
    else:
        cycles = cycles.filter(Q(end_date__gte=now - timedelta(days=30)) | Q(end_date__isnull=True))
    data = []
    for cycle in cycles.order_by("start_date")[:20]:
        counts = services.progress(
            widget_issues(user, widget, scope).filter(
                issue_cycle__cycle_id=cycle.id, issue_cycle__deleted_at__isnull=True
            )
        )
        data.append(
            {
                "cycle_id": str(cycle.id),
                "name": cycle.name,
                "project_id": str(cycle.project_id),
                "project_name": cycle.project.name,
                "start_date": cycle.start_date.date().isoformat() if cycle.start_date else None,
                "end_date": cycle.end_date.date().isoformat() if cycle.end_date else None,
                "is_active": bool(cycle.start_date and cycle.end_date and cycle.start_date <= now <= cycle.end_date),
                **counts,
            }
        )
    return {"data": data, "schema": {}}


def time_chart(widget, scope):
    from plane_plus.worklogs.models import WorkLog

    days = max(1, min(int((widget.config or {}).get("days", 30) or 30), 366))
    since = timezone.now().date() - timedelta(days=days - 1)
    logs = WorkLog.objects.filter(project_id__in=scope, date__gte=since, issue__deleted_at__isnull=True)
    by_project = widget.x_axis_property == "PROJECTS"
    field = "project_id" if by_project else "logged_by_id"
    rows = logs.order_by().values(field).annotate(minutes=Sum("duration"))
    schema = schema_for("PROJECTS" if by_project else "ASSIGNEES", [r[field] for r in rows])
    data = sorted(
        (
            {"key": str(r[field]), "name": schema.get(str(r[field]), {}).get("name", ""), "minutes": r["minutes"]}
            for r in rows
        ),
        key=lambda r: -r["minutes"],
    )
    return {
        "data": data,
        "schema": {"x_axis": schema},
        "total_minutes": sum(r["minutes"] for r in data),
        "since": since.isoformat(),
        "days": days,
    }


def updates_chart(widget, scope):
    from plane_plus.pilotage.models import StatusUpdate

    limit = max(1, min(int((widget.config or {}).get("limit", 8) or 8), 50))
    updates = (
        StatusUpdate.objects.filter(project_id__in=scope)
        .select_related("project", "created_by", "cycle", "module")
        .order_by("-created_at")[:limit]
    )
    return {
        "data": [
            {
                "id": str(u.id),
                "project_id": str(u.project_id),
                "project_name": u.project.name,
                "scope": u.cycle.name if u.cycle_id else (u.module.name if u.module_id else None),
                "status": u.status,
                "description": u.description,
                "author_name": u.created_by.display_name if u.created_by_id else "",
                "created_at": u.created_at.isoformat(),
            }
            for u in updates
        ],
        "schema": {},
    }


def chart_data(user, widget, page=None):
    scope = scope_project_ids(user, widget.dashboard)
    issues = widget_issues(user, widget, scope)
    today = timezone.now().date()
    kind = widget.chart_type
    if kind == "NUMBER":
        value = issues.filter(metric_q(widget.y_axis_metric, today)).count()
        return {"data": {"value": value}, "value": value, "schema": {}}
    if kind in AXIS_CHARTS:
        return axis_chart(widget, issues)
    if kind in ("WORK_ITEMS_TABLE", "ASSIGNED_WORK_ITEMS_TABLE"):
        preset = (widget.config or {}).get("preset", "open")
        if kind == "ASSIGNED_WORK_ITEMS_TABLE":
            issues = issues.filter(issue_assignee__assignee_id=user.id, issue_assignee__deleted_at__isnull=True).filter(
                state__group__in=OPEN_GROUPS
            )
        elif preset == "overdue":
            issues = issues.filter(services.overdue_q(today))
        elif preset == "due_this_week":
            issues = issues.filter(metric_q("WORK_ITEM_DUE_THIS_WEEK_COUNT", today))
        elif preset == "open":
            issues = issues.filter(state__group__in=OPEN_GROUPS)
        ordered = issues.select_related("project", "state").order_by("target_date", "sequence_id")
        return {**_page(ordered, widget, page, lambda i: services.issue_row(i, today)), "schema": {}}
    if kind == "WORK_ITEMS_STATISTICS":
        return {
            "data": {
                "progress": services.progress(issues),
                "overdue": issues.filter(services.overdue_q(today)).count(),
                "due_this_week": issues.filter(metric_q("WORK_ITEM_DUE_THIS_WEEK_COUNT", today)).count(),
                "unassigned": issues.filter(state__group__in=OPEN_GROUPS)
                .exclude(id__in=IssueAssignee.objects.filter(deleted_at__isnull=True).values("issue_id"))
                .count(),
            },
            "schema": {},
        }
    if kind in ("CYCLE_PROGRESS_BAR", "ACTIVE_CYCLE_PROGRESS_BAR"):
        return cycles_chart(user, widget, scope, kind == "ACTIVE_CYCLE_PROGRESS_BAR")
    if kind == "PLUS_TIME_SPENT":
        return time_chart(widget, scope)
    if kind == "PLUS_PROJECT_UPDATES":
        return updates_chart(widget, scope)
    raise PortfolioError(f"Type de widget « {kind} » non disponible dans plane-plus.")


def charts(user, dashboard, widget_ids=None):
    widgets = list(dashboard.widgets.all())
    if widget_ids is not None:
        wanted = {str(w) for w in widget_ids}
        widgets = [w for w in widgets if str(w.id) in wanted]
    if len(widgets) > MAX_CHARTS:
        raise PortfolioError(f"{MAX_CHARTS} widgets au plus par appel : passez widget_ids par lots.")
    out = []
    for widget in widgets:
        try:
            out.append(
                {
                    "widget_id": str(widget.id),
                    "chart_type": widget.chart_type,
                    "status": 200,
                    "chart": chart_data(user, widget),
                    "error": None,
                }
            )
        except PortfolioError as exc:
            out.append(
                {
                    "widget_id": str(widget.id),
                    "chart_type": widget.chart_type,
                    "status": 400,
                    "chart": None,
                    "error": {"error": str(exc), "detail": str(exc)},
                }
            )
    return out
