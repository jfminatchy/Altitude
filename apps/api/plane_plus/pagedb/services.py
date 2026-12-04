# SPDX-License-Identifier: AGPL-3.0-only
"""Logique métier du lot 12 (4.13) : bases de données dans les pages.

Droits : ceux de la page qui contient la base (plane_plus.wiki.access, lot 6) — lire la page permet
de lire la base, modifier la page permet de modifier la base (colonnes, lignes, valeurs, vue). Une
page verrouillée ou archivée garde ses bases en lecture seule. Refus de lecture : 404.

Valeurs (JSON) selon le type de colonne :
- text, url : chaîne ; number : nombre ; date : "AAAA-MM-JJ" ; checkbox : booléen ;
- select : identifiant d'un choix ; multi_select : liste d'identifiants de choix ;
- person : identifiant d'un membre de l'espace ; work_item : identifiant d'une tâche.
En entrée, on accepte aussi les formes lisibles (libellé d'un choix, e-mail ou nom d'une personne,
« PRJ-12 » pour une tâche, « 12,5 », « 31/12/2026 », « oui »…), ce qui sert à l'API, au MCP et à
l'import CSV.
"""

import csv
import io
import math
import re
import uuid
from datetime import date, datetime

from django.db import transaction
from django.db.models import Count, Max, Q

from plane.db.models import Issue, Page, ProjectMember, User, WorkspaceMember
from plane_plus.wiki import access as acl

from .models import (
    CHECKBOX,
    COLUMN_TYPES,
    DATE,
    MULTI_SELECT,
    NUMBER,
    PERSON,
    SELECT,
    TEXT,
    URL,
    WORK_ITEM,
    PageDatabase,
    PageDatabaseColumn,
    PageDatabaseRow,
    PageDatabaseValue,
)

TYPES = {key for key, _ in COLUMN_TYPES}
# « workitem » : vocabulaire du serveur MCP (qui n'écrit jamais work_item).
TYPE_ALIASES = {"workitem": WORK_ITEM}


def _column_type(value):
    return TYPE_ALIASES.get(value, value) if isinstance(value, str) else value


CHOICE_TYPES = (SELECT, MULTI_SELECT)
ROLE_MEMBER = 15

MAX_COLUMNS = 50
MAX_ROWS = 5000
MAX_OPTIONS = 100
MAX_TEXT = 10_000
MAX_URL = 2000
MAX_CSV_BYTES = 2 * 1024 * 1024
MAX_SORTS = 5
MAX_FILTERS = 10
DEFAULT_NAME = "Base sans titre"
LAYOUTS = ("table", "board")
COLORS = ("#3b82f6", "#22c55e", "#f59e0b", "#ef4444", "#a855f7", "#06b6d4", "#ec4899", "#64748b")
HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
ISSUE_KEY = re.compile(r"^\s*([A-Za-z0-9]{1,12})-(\d+)\s*$")
DATABASE_ATTR = re.compile(r'database_id="([0-9a-fA-F-]{36})"')
TRUE_WORDS = {"true", "1", "oui", "vrai", "x", "yes", "o", "coché", "coche"}
FALSE_WORDS = {"false", "0", "non", "faux", "no", "n", ""}

EMPTY_OPS = ("is_empty", "is_not_empty")
OPERATORS = {
    TEXT: ("contains", "not_contains", "is", "is_not") + EMPTY_OPS,
    URL: ("contains", "not_contains", "is", "is_not") + EMPTY_OPS,
    NUMBER: ("is", "is_not", "gt", "gte", "lt", "lte") + EMPTY_OPS,
    DATE: ("is", "is_not", "gt", "gte", "lt", "lte") + EMPTY_OPS,
    CHECKBOX: ("checked", "unchecked"),
    SELECT: ("is", "is_not") + EMPTY_OPS,
    MULTI_SELECT: ("contains", "not_contains") + EMPTY_OPS,
    PERSON: ("is", "is_not") + EMPTY_OPS,
    WORK_ITEM: ("contains", "is") + EMPTY_OPS,
}


class PageDbError(Exception):
    """Refus métier : 400 {"error": message}."""


class PageDbNotFound(PageDbError):
    """Introuvable ou non autorisé : 404 (on ne confirme jamais qu'une page privée existe)."""


# --- Droits -------------------------------------------------------------------------------------


def readable_page(user, slug, page_id):
    page_id = _uuid(page_id)
    page = (
        Page.objects.filter(pk=page_id, workspace__slug=slug).select_related("workspace").first() if page_id else None
    )
    level = acl.page_access(user, page) if page is not None else None
    if level is None:
        raise PageDbNotFound("Page introuvable.")
    return page, level


def edit_refusal(page, level):
    """Pourquoi on ne peut pas modifier les bases de cette page (None : on peut)."""
    if not acl.can_edit(level):
        return "Vous pouvez lire cette base mais pas la modifier : il faut pouvoir modifier sa page."
    if page.archived_at:
        return "La page est archivée : ses bases sont en lecture seule."
    if page.is_locked:
        return "La page est verrouillée : ses bases sont en lecture seule."
    return None


def editable_page(user, slug, page_id):
    page, level = readable_page(user, slug, page_id)
    if refusal := edit_refusal(page, level):
        raise PageDbError(refusal)
    return page, level


def get_database(user, slug, database_id, *, edit=False):
    """La base et le niveau d'accès à sa page ; edit=True refuse si on ne peut pas la modifier."""
    database = (
        PageDatabase.objects.filter(pk=database_id, workspace__slug=slug).select_related("page", "workspace").first()
    )
    level = acl.page_access(user, database.page) if database is not None else None
    if level is None:
        raise PageDbNotFound("Base introuvable.")
    if edit and (refusal := edit_refusal(database.page, level)):
        raise PageDbError(refusal)
    return database, level


def get_column(database, column_id):
    column = database.columns.filter(pk=_uuid(column_id)).first() if _uuid(column_id) else None
    if column is None:
        raise PageDbNotFound("Colonne introuvable.")
    return column


def get_row(database, row_id):
    row = database.rows.filter(pk=_uuid(row_id)).first() if _uuid(row_id) else None
    if row is None:
        raise PageDbNotFound("Ligne introuvable.")
    return row


def _uuid(value):
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError, AttributeError):
        return None


def readable_project_ids(user, workspace_id):
    """Projets dont l'utilisateur peut lire les tâches (membre, ou invité si le projet l'autorise)."""
    rows = ProjectMember.objects.filter(
        workspace_id=workspace_id,
        member=user,
        is_active=True,
        deleted_at__isnull=True,
        project__deleted_at__isnull=True,
    ).values_list("project_id", "role", "project__guest_view_all_features")
    return [pid for pid, role, guest_all in rows if role >= ROLE_MEMBER or guest_all]


def readable_issues(user, workspace_id):
    return Issue.issue_objects.filter(
        workspace_id=workspace_id, project_id__in=readable_project_ids(user, workspace_id)
    )


# --- Colonnes ----------------------------------------------------------------------------------


def _clean_name(value, label="Le nom"):
    name = str(value or "").strip()
    if not name:
        raise PageDbError(f"{label} est obligatoire.")
    if len(name) > 255:
        raise PageDbError(f"{label} ne doit pas dépasser 255 caractères.")
    return name


def clean_options(raw, existing=()):
    """Choix d'une colonne « sélection » : [{"id", "label", "color"}] (on accepte aussi des libellés seuls)."""
    if raw is None:
        return list(existing)
    if not isinstance(raw, list):
        raise PageDbError("Les choix d'une sélection sont une liste.")
    if len(raw) > MAX_OPTIONS:
        raise PageDbError(f"Une sélection a au plus {MAX_OPTIONS} choix.")
    known = {o["id"]: o for o in existing}
    options, labels = [], set()
    for index, item in enumerate(raw):
        item = {"label": item} if isinstance(item, str) else item
        if not isinstance(item, dict):
            raise PageDbError("Chaque choix est un libellé ou un objet {label, color}.")
        label = _clean_name(item.get("label"), "Le libellé d'un choix")[:100]
        if label.casefold() in labels:
            raise PageDbError(f"Le choix « {label} » est en double.")
        labels.add(label.casefold())
        option_id = str(item.get("id") or "")
        if option_id not in known:
            option_id = uuid.uuid4().hex[:12] if not option_id or len(option_id) > 36 else option_id
        color = str(item.get("color") or "")
        if not HEX_COLOR.match(color):
            color = known.get(option_id, {}).get("color") or COLORS[index % len(COLORS)]
        options.append({"id": option_id, "label": label, "color": color})
    return options


def _check_column_name(database, name, column=None):
    others = database.columns.exclude(pk=column.pk) if column else database.columns.all()
    if any(c.name.casefold() == name.casefold() for c in others):
        raise PageDbError(f"Une colonne « {name} » existe déjà dans cette base.")


def _next_position(queryset):
    top = queryset.aggregate(top=Max("position"))["top"]
    return (top or 0) + 1


def add_column(user, database, data):
    if database.columns.count() >= MAX_COLUMNS:
        raise PageDbError(f"Une base a au plus {MAX_COLUMNS} colonnes.")
    name = _clean_name(data.get("name"), "Le nom de la colonne")
    _check_column_name(database, name)
    column_type = _column_type(data.get("type")) or TEXT
    if column_type not in TYPES:
        raise PageDbError(f"Type de colonne inconnu : « {column_type} » ({', '.join(sorted(TYPES))}).")
    options = clean_options(data.get("options") or []) if column_type in CHOICE_TYPES else []
    position = data.get("position")
    column = PageDatabaseColumn.objects.create(
        database=database,
        name=name,
        type=column_type,
        options=options,
        position=float(position) if isinstance(position, (int, float)) else _next_position(database.columns),
        width=_clean_width(data.get("width")),
        created_by=user,
    )
    touch(database, user)
    return column


def _clean_width(value):
    if value in (None, ""):
        return None
    if not isinstance(value, int) or not 60 <= value <= 1200:
        raise PageDbError("La largeur d'une colonne est un entier de 60 à 1200 pixels.")
    return value


@transaction.atomic
def update_column(user, database, column, data):
    """Renomme, change le type (les valeurs sont converties, celles qui ne passent pas sont vidées),
    les choix, la position ou la largeur d'une colonne."""
    if "name" in data:
        column.name = _clean_name(data["name"], "Le nom de la colonne")
        _check_column_name(database, column.name, column)
    if "width" in data:
        column.width = _clean_width(data["width"])
    if "position" in data:
        if not isinstance(data["position"], (int, float)) or isinstance(data["position"], bool):
            raise PageDbError("La position est un nombre.")
        column.position = float(data["position"])
    new_type = _column_type(data.get("type")) or column.type
    if new_type not in TYPES:
        raise PageDbError(f"Type de colonne inconnu : « {new_type} » ({', '.join(sorted(TYPES))}).")
    if "options" in data:
        if new_type not in CHOICE_TYPES:
            raise PageDbError("Seules les colonnes « sélection » et « multi-sélection » ont des choix.")
        column.options = clean_options(data["options"], column.options)
        _drop_missing_options(column)
    if new_type != column.type:
        _convert_column(user, database, column, new_type)
    column.save()
    if "type" in data or "options" in data:
        _prune_view(database)
    touch(database, user)
    return column


def _drop_missing_options(column):
    """Un choix retiré disparaît des cellules qui l'utilisaient."""
    ids = {o["id"] for o in column.options}
    for cell in PageDatabaseValue.objects.filter(column=column):
        if column.type == SELECT and cell.value not in ids:
            cell.delete()
        elif column.type == MULTI_SELECT and isinstance(cell.value, list):
            kept = [v for v in cell.value if v in ids]
            if not kept:
                cell.delete()
            elif kept != cell.value:
                cell.value = kept
                cell.save(update_fields=["value"])


def _convert_column(user, database, column, new_type):
    """Change le type : chaque valeur passe par son texte, puis est relue dans le nouveau type."""
    cells = list(PageDatabaseValue.objects.filter(column=column))
    refs = references(user, database, [c.value for c in cells], column)
    texts = {cell.id: display_text(column, cell.value, refs) for cell in cells}
    old_options = column.options
    column.type = new_type
    if new_type in CHOICE_TYPES:
        labels = []
        for text in texts.values():
            parts = _split_multi(text) if new_type == MULTI_SELECT else [text]
            labels += [p for p in parts if p and p.casefold() not in {x.casefold() for x in labels}]
        kept = [o for o in old_options if o["label"].casefold() in {x.casefold() for x in labels}]
        new = [x for x in labels if x.casefold() not in {o["label"].casefold() for o in kept}]
        column.options = clean_options(kept + new[: max(0, MAX_OPTIONS - len(kept))])
    else:
        column.options = []
    context = ValueContext(user, database, allow_new_options=False)
    for cell in cells:
        try:
            value = clean_value(column, texts[cell.id], context)
        except PageDbError:
            value = None
        if value is None:
            cell.delete()
        else:
            cell.value = value
            cell.save(update_fields=["value"])


@transaction.atomic
def delete_column(user, database, column):
    if database.columns.count() <= 1:
        raise PageDbError("Une base garde au moins une colonne.")
    column.delete()
    _prune_view(database)
    touch(database, user)


# --- Valeurs -----------------------------------------------------------------------------------


class ValueContext:
    """Ce qu'il faut pour lire une valeur : l'espace (personnes), les tâches lisibles, les choix à créer."""

    def __init__(self, user, database, allow_new_options=False):
        self.user = user
        self.database = database
        self.allow_new_options = allow_new_options
        self._members = None
        self._projects = None
        self.changed_columns = set()

    def members(self):
        if self._members is None:
            self._members = list(
                WorkspaceMember.objects.filter(
                    workspace_id=self.database.workspace_id, is_active=True, member__is_active=True
                ).values_list(
                    "member_id", "member__email", "member__display_name", "member__first_name", "member__last_name"
                )
            )
        return self._members

    def project_ids(self):
        if self._projects is None:
            self._projects = readable_project_ids(self.user, self.database.workspace_id)
        return self._projects


def _split_multi(text):
    return [part.strip() for part in re.split(r"[,;\n]", str(text or "")) if part.strip()]


def _parse_number(raw):
    if isinstance(raw, bool):
        raise ValueError
    if isinstance(raw, (int, float)):
        number = raw
    else:
        text = str(raw).strip().replace(" ", "").replace("\xa0", "").replace(" ", "")
        if text.count(",") == 1 and "." not in text:
            text = text.replace(",", ".")
        number = float(text)
        if number.is_integer() and re.fullmatch(r"-?\d+", text):
            number = int(text)
    if isinstance(number, float) and (math.isnan(number) or math.isinf(number)):
        raise ValueError
    return number


def _parse_date(raw):
    text = str(raw).strip()
    for parse in (
        lambda t: date.fromisoformat(t[:10]),
        lambda t: datetime.strptime(t, "%d/%m/%Y").date(),
        lambda t: datetime.strptime(t, "%d/%m/%y").date(),
    ):
        try:
            return parse(text).isoformat()
        except ValueError:
            continue
    raise ValueError


def _resolve_option(column, raw, context):
    text = str(raw).strip()
    for option in column.options:
        if option["id"] == text:
            return option["id"]
    for option in column.options:
        if option["label"].casefold() == text.casefold():
            return option["id"]
    if context.allow_new_options and text:
        if len(column.options) >= MAX_OPTIONS:
            raise PageDbError(f"La colonne « {column.name} » a déjà {MAX_OPTIONS} choix.")
        column.options = clean_options([*column.options, {"label": text}], column.options)
        context.changed_columns.add(column)
        return column.options[-1]["id"]
    raise PageDbError(f"« {text} » n'est pas un choix de la colonne « {column.name} ».")


def _resolve_person(column, raw, context):
    text = str(raw).strip()
    if text == "me":
        text = str(context.user.id)
    matches = []
    for member_id, email, display_name, first, last in context.members():
        full = f"{first or ''} {last or ''}".strip().casefold()
        if text == str(member_id):
            return str(member_id)
        if text.casefold() in {(email or "").casefold(), (display_name or "").casefold(), full}:
            matches.append(str(member_id))
    if len(set(matches)) == 1:
        return matches[0]
    if matches:
        raise PageDbError(f"« {text} » désigne plusieurs personnes : indiquez l'e-mail.")
    raise PageDbError(f"« {text} » n'est pas un membre de l'espace (colonne « {column.name} »).")


def _resolve_work_item(column, raw, context):
    text = str(raw).strip()
    issues = Issue.issue_objects.filter(
        workspace_id=context.database.workspace_id, project_id__in=context.project_ids()
    )
    match = ISSUE_KEY.match(text)
    if match:
        issue = issues.filter(project__identifier__iexact=match.group(1), sequence_id=int(match.group(2))).first()
    else:
        issue = issues.filter(pk=_uuid(text)).first() if _uuid(text) else None
    if issue is None:
        raise PageDbError(f"Tâche « {text} » introuvable (colonne « {column.name} »).")
    return str(issue.id)


def clean_value(column, raw, context):
    """Valeur à enregistrer pour une cellule (None : cellule vide), ou PageDbError."""
    if raw is None or (isinstance(raw, str) and not raw.strip() and column.type != TEXT) or raw == []:
        return None
    kind = column.type
    try:
        if kind == TEXT:
            text = str(raw)
            if len(text) > MAX_TEXT:
                raise PageDbError(f"Un texte a au plus {MAX_TEXT} caractères (colonne « {column.name} »).")
            return text if text.strip() else None
        if kind == NUMBER:
            return _parse_number(raw)
        if kind == DATE:
            return _parse_date(raw)
        if kind == CHECKBOX:
            if isinstance(raw, bool):
                return raw
            word = str(raw).strip().casefold()
            if word in TRUE_WORDS:
                return True
            if word in FALSE_WORDS:
                return False
            raise ValueError
        if kind == SELECT:
            return _resolve_option(column, raw, context)
        if kind == MULTI_SELECT:
            items = raw if isinstance(raw, list) else _split_multi(raw)
            ids = []
            for item in items:
                option_id = _resolve_option(column, item, context)
                if option_id not in ids:
                    ids.append(option_id)
            return ids or None
        if kind == PERSON:
            return _resolve_person(column, raw, context)
        if kind == WORK_ITEM:
            return _resolve_work_item(column, raw, context)
        if kind == URL:
            text = str(raw).strip()
            if not re.match(r"^(https?://|mailto:)", text, re.IGNORECASE):
                if " " in text or "." not in text:
                    raise ValueError
                text = f"https://{text}"
            if len(text) > MAX_URL:
                raise ValueError
            return text
    except (ValueError, TypeError) as exc:
        raise PageDbError(f"Valeur « {raw} » invalide pour la colonne « {column.name} » ({type_label(kind)}).") from exc
    raise PageDbError(f"Type de colonne inconnu : « {kind} ».")


def type_label(kind):
    return dict(COLUMN_TYPES).get(kind, kind)


def _column_by_key(columns, key):
    """Colonne désignée par son identifiant ou son nom (sans tenir compte de la casse)."""
    for column in columns:
        if str(column.id) == str(key):
            return column
    for column in columns:
        if column.name.casefold() == str(key).strip().casefold():
            return column
    raise PageDbError(f"Colonne « {key} » introuvable dans cette base.")


def _write_values(row, columns, values, context):
    if not isinstance(values, dict):
        raise PageDbError("Les valeurs d'une ligne sont un objet {colonne: valeur}.")
    for key, raw in values.items():
        column = _column_by_key(columns, key)
        value = clean_value(column, raw, context)
        if value is None:
            PageDatabaseValue.objects.filter(row=row, column=column).delete()
        else:
            PageDatabaseValue.objects.update_or_create(row=row, column=column, defaults={"value": value})


def _save_new_options(context):
    for column in context.changed_columns:
        column.save(update_fields=["options", "updated_at"])
    context.changed_columns.clear()


# --- Lignes ------------------------------------------------------------------------------------


@transaction.atomic
def add_rows(user, database, rows, *, allow_new_options=False):
    """Ajoute des lignes [{"values": {...}, "position"?}] ; renvoie les lignes créées."""
    if not isinstance(rows, list) or not rows:
        raise PageDbError("Indiquez au moins une ligne.")
    if database.rows.count() + len(rows) > MAX_ROWS:
        raise PageDbError(f"Une base a au plus {MAX_ROWS} lignes.")
    columns = list(database.columns.all())
    context = ValueContext(user, database, allow_new_options=allow_new_options)
    position = _next_position(database.rows)
    created = []
    for index, data in enumerate(rows, start=1):
        data = data if isinstance(data, dict) else {}
        values = data.get("values", {k: v for k, v in data.items() if k != "position"})
        given = data.get("position")
        row = PageDatabaseRow.objects.create(
            database=database,
            position=float(given) if isinstance(given, (int, float)) and not isinstance(given, bool) else position,
            created_by=user,
            updated_by=user,
        )
        position = max(position, row.position) + 1
        try:
            _write_values(row, columns, values, context)
        except PageDbError as exc:
            raise PageDbError(f"Ligne {index} : {exc}" if len(rows) > 1 else str(exc)) from exc
        created.append(row)
    _save_new_options(context)
    touch(database, user)
    return created


@transaction.atomic
def update_row(user, database, row, data):
    if "position" in data:
        if not isinstance(data["position"], (int, float)) or isinstance(data["position"], bool):
            raise PageDbError("La position est un nombre.")
        row.position = float(data["position"])
    context = ValueContext(user, database)
    _write_values(row, list(database.columns.all()), data.get("values", {}), context)
    row.updated_by = user
    row.save()
    touch(database, user)
    return row


@transaction.atomic
def delete_rows(user, database, row_ids):
    ids = [_uuid(i) for i in row_ids or []]
    if not ids or None in ids:
        raise PageDbError("Indiquez les identifiants des lignes à supprimer.")
    deleted, _ = PageDatabaseRow.objects.filter(database=database, pk__in=ids).delete()
    touch(database, user)
    return len(ids) if deleted else 0


# --- Base --------------------------------------------------------------------------------------

DEFAULT_COLUMNS = (
    {"name": "Nom", "type": TEXT},
    {
        "name": "État",
        "type": SELECT,
        "options": [
            {"label": "À faire", "color": "#64748b"},
            {"label": "En cours", "color": "#3b82f6"},
            {"label": "Terminé", "color": "#22c55e"},
        ],
    },
    {"name": "Date", "type": DATE},
)


def touch(database, user):
    PageDatabase.objects.filter(pk=database.pk).update(updated_by=user, updated_at=_now())


def _now():
    from django.utils import timezone

    return timezone.now()


@transaction.atomic
def create_database(user, page, data):
    """Crée une base dans la page : {"name"?, "columns"?: [...], "rows"?: [...], "csv"?: "..."}.

    Sans colonnes ni CSV : « Nom » (texte), « État » (sélection), « Date ».
    """
    if not isinstance(data, dict):
        raise PageDbError("Corps de requête invalide.")
    name = _clean_name(data.get("name") or DEFAULT_NAME, "Le nom de la base")
    database = PageDatabase.objects.create(
        workspace_id=page.workspace_id, page=page, name=name, view={"layout": "table"}, created_by=user, updated_by=user
    )
    if data.get("csv"):
        if data.get("columns"):
            raise PageDbError("Indiquez des colonnes ou un CSV, pas les deux.")
        import_csv(user, database, data["csv"], create_columns=True)
        return database
    columns = data.get("columns") or [dict(c) for c in DEFAULT_COLUMNS]
    if not isinstance(columns, list):
        raise PageDbError("Les colonnes sont une liste.")
    for column in columns:
        add_column(user, database, column if isinstance(column, dict) else {"name": column})
    if data.get("rows"):
        add_rows(user, database, data["rows"])
    if data.get("view"):
        update_database(user, database, {"view": data["view"]})
    return database


def update_database(user, database, data):
    if "name" in data:
        database.name = _clean_name(data["name"], "Le nom de la base")
    if "view" in data:
        database.view = clean_view(user, database, data["view"])
    database.updated_by = user
    database.save()
    return database


def clean_view(user, database, raw):
    """Vue enregistrée : disposition, tris, filtres, colonne de regroupement du tableau en colonnes."""
    if not isinstance(raw, dict):
        raise PageDbError("La vue est un objet {layout, sorts, filters, group_by}.")
    columns = {str(c.id): c for c in database.columns.all()}
    view = dict(database.view or {})
    if "layout" in raw:
        if raw["layout"] not in LAYOUTS:
            raise PageDbError("Disposition inconnue : « table » (tableau) ou « board » (colonnes).")
        view["layout"] = raw["layout"]
    if "sorts" in raw:
        sorts = raw["sorts"] or []
        if not isinstance(sorts, list) or len(sorts) > MAX_SORTS:
            raise PageDbError(f"Au plus {MAX_SORTS} tris.")
        clean = []
        for sort in sorts:
            column = _column_by_key(columns.values(), (sort or {}).get("column", ""))
            direction = sort.get("direction", "asc")
            if direction not in ("asc", "desc"):
                raise PageDbError("Sens du tri : « asc » ou « desc ».")
            clean.append({"column": str(column.id), "direction": direction})
        view["sorts"] = clean
    if "filters" in raw:
        filters = raw["filters"] or []
        if not isinstance(filters, list) or len(filters) > MAX_FILTERS:
            raise PageDbError(f"Au plus {MAX_FILTERS} filtres.")
        clean = []
        for item in filters:
            column = _column_by_key(columns.values(), (item or {}).get("column", ""))
            operator = item.get("operator")
            if operator not in OPERATORS[column.type]:
                raise PageDbError(
                    f"Filtre « {operator} » impossible sur la colonne « {column.name} » "
                    f"({', '.join(OPERATORS[column.type])})."
                )
            value = item.get("value")
            if operator not in EMPTY_OPS + ("checked", "unchecked") and value not in (None, ""):
                value = _filter_value(ValueContext(user, database), column, value)
            clean.append({"column": str(column.id), "operator": operator, "value": value})
        view["filters"] = clean
    if "group_by" in raw:
        group_by = raw["group_by"]
        if group_by:
            column = _column_by_key(columns.values(), group_by)
            if column.type != SELECT:
                raise PageDbError("Le tableau en colonnes se regroupe par une colonne « sélection ».")
            group_by = str(column.id)
        view["group_by"] = group_by or None
    return view


def _filter_value(context, column, value):
    """Valeur d'un filtre : libellé d'un choix → son identifiant, e-mail d'une personne → son identifiant."""
    if column.type in CHOICE_TYPES:
        return _resolve_option(column, value, context)
    if column.type == PERSON:
        return "me" if value == "me" else _resolve_person(column, value, context)
    if isinstance(value, (dict, list)):
        raise PageDbError(f"Valeur de filtre invalide pour la colonne « {column.name} ».")
    return value


def _prune_view(database):
    """Retire de la vue ce qui vise une colonne supprimée ou qui a changé de type."""
    database.refresh_from_db(fields=["view"])
    columns = {str(c.id): c for c in database.columns.all()}
    view = dict(database.view or {})
    view["sorts"] = [s for s in view.get("sorts", []) if s.get("column") in columns]
    view["filters"] = [
        f
        for f in view.get("filters", [])
        if f.get("column") in columns and f.get("operator") in OPERATORS[columns[f["column"]].type]
    ]
    group = view.get("group_by")
    if group and (group not in columns or columns[group].type != SELECT):
        view["group_by"] = None
    database.view = view
    database.save(update_fields=["view"])


def delete_database(user, database):
    database.delete()


def database_ids_in(html):
    return set(DATABASE_ATTR.findall(html or ""))


def databases_of_page(page):
    in_page = database_ids_in(page.description_html)
    rows = PageDatabase.objects.filter(page=page).annotate(
        column_count=Count("columns", distinct=True), row_count=Count("rows", distinct=True)
    )
    return [
        {
            "id": d.id,
            "name": d.name,
            "column_count": d.column_count,
            "row_count": d.row_count,
            "in_page": str(d.id) in in_page,
            "created_at": d.created_at,
            "updated_at": d.updated_at,
        }
        for d in rows
    ]


# --- Lecture : références, tri, filtres --------------------------------------------------------


def references(user, database, values, *columns):
    """Personnes et tâches citées par des valeurs : {"people": {id: …}, "work_items": {id: … ou None}}.

    Une tâche que la personne ne peut pas lire vaut None (« Tâche inaccessible »).
    """
    kinds = {c.type for c in columns}
    person_ids, issue_ids = set(), set()
    for value in values:
        if PERSON in kinds and isinstance(value, str):
            person_ids.add(value)
        if WORK_ITEM in kinds and isinstance(value, str):
            issue_ids.add(value)
    people = {
        str(u.id): {"id": str(u.id), "display_name": u.display_name, "email": u.email, "avatar_url": u.avatar_url}
        for u in User.objects.filter(pk__in=[i for i in person_ids if _uuid(i)])
    }
    work_items = {i: None for i in issue_ids}
    if issue_ids:
        readable = readable_issues(user, database.workspace_id).filter(pk__in=[i for i in issue_ids if _uuid(i)])
        for issue in readable.select_related("project", "state", "workspace"):
            work_items[str(issue.id)] = {
                "id": str(issue.id),
                "identifier": f"{issue.project.identifier}-{issue.sequence_id}",
                "name": issue.name,
                "state": {"name": issue.state.name, "group": issue.state.group, "color": issue.state.color}
                if issue.state
                else None,
                "url": f"/{issue.workspace.slug}/browse/{issue.project.identifier}-{issue.sequence_id}/",
            }
    return {"people": people, "work_items": work_items}


def display_text(column, value, refs):
    """Texte lisible d'une valeur (export CSV, tri, conversion de type, filtres « contient »)."""
    if value is None:
        return ""
    kind = column.type
    if kind == CHECKBOX:
        return "Oui" if value else "Non"
    if kind == NUMBER:
        return str(value)
    if kind in CHOICE_TYPES:
        labels = {o["id"]: o["label"] for o in column.options}
        ids = value if isinstance(value, list) else [value]
        return ", ".join(labels[i] for i in ids if i in labels)
    if kind == PERSON:
        person = refs["people"].get(value)
        return (person["email"] or person["display_name"]) if person else ""
    if kind == WORK_ITEM:
        item = refs["work_items"].get(value)
        return item["identifier"] if item else ""
    return str(value)


def _sort_key(column, value, refs):
    """(vide ?, clé) : les cellules vides vont toujours à la fin."""
    if value is None or value == []:
        return None
    kind = column.type
    if kind in (NUMBER, DATE):
        return value
    if kind == CHECKBOX:
        return 1 if value else 0
    if kind in CHOICE_TYPES:
        order = {o["id"]: i for i, o in enumerate(column.options)}
        ids = value if isinstance(value, list) else [value]
        return tuple(order.get(i, MAX_OPTIONS) for i in ids)
    if kind == PERSON:
        person = refs["people"].get(value)
        return (person["display_name"] or "").casefold() if person else ""
    return display_text(column, value, refs).casefold()


def _matches(column, operator, expected, value, refs, user):
    empty = value is None or value == [] or value == ""
    if operator == "is_empty":
        return empty
    if operator == "is_not_empty":
        return not empty
    if operator == "checked":
        return value is True
    if operator == "unchecked":
        return value is not True
    kind = column.type
    if kind == PERSON and expected == "me":
        expected = str(user.id)
    if operator in ("contains", "not_contains"):
        if kind == MULTI_SELECT:
            found = expected in (value or [])
        else:
            text = display_text(column, value, refs)
            if kind == WORK_ITEM and (item := refs["work_items"].get(value)):
                text = f"{item['identifier']} {item['name']}"
            found = str(expected or "").casefold() in text.casefold()
        return found if operator == "contains" else not found
    if empty:
        return operator == "is_not"
    if kind == NUMBER:
        try:
            expected = _parse_number(expected)
        except (ValueError, TypeError):
            return False
    elif kind == DATE:
        try:
            expected = _parse_date(expected)
        except (ValueError, TypeError):
            return False
    elif kind in (TEXT, URL):
        value, expected = str(value).casefold(), str(expected or "").casefold()
    else:
        value, expected = str(value), str(expected or "")
    compare = {
        "is": lambda a, b: a == b,
        "is_not": lambda a, b: a != b,
        "gt": lambda a, b: a > b,
        "gte": lambda a, b: a >= b,
        "lt": lambda a, b: a < b,
        "lte": lambda a, b: a <= b,
    }[operator]
    return compare(value, expected)


def query_rows(user, database, *, sorts=None, filters=None):
    """Lignes de la base (avec leurs valeurs), filtrées et triées ; renvoie (lignes, colonnes, références)."""
    columns = {str(c.id): c for c in database.columns.all()}
    rows = list(database.rows.all())
    cells = {}
    for row_id, column_id, value in PageDatabaseValue.objects.filter(row__database=database).values_list(
        "row_id", "column_id", "value"
    ):
        cells.setdefault(row_id, {})[str(column_id)] = value
    all_values = [(columns[c], v) for values in cells.values() for c, v in values.items() if c in columns]
    refs = {"people": {}, "work_items": {}}
    for kind in (PERSON, WORK_ITEM):
        typed = [c for c in columns.values() if c.type == kind]
        if typed:
            found = references(user, database, [v for c, v in all_values if c.type == kind], *typed)
            refs["people"].update(found["people"])
            refs["work_items"].update(found["work_items"])
    for item in filters or []:
        column = columns.get(item.get("column"))
        if column is None or item.get("operator") not in OPERATORS[column.type]:
            continue
        if item["operator"] not in (*EMPTY_OPS, "checked", "unchecked") and item.get("value") in (None, ""):
            continue  # filtre en cours de saisie : pas encore de valeur
        rows = [
            r
            for r in rows
            if _matches(
                column, item["operator"], item.get("value"), cells.get(r.id, {}).get(str(column.id)), refs, user
            )
        ]
    for sort in reversed(sorts or []):
        column = columns.get(sort.get("column"))
        if column is None:
            continue
        desc = sort.get("direction") == "desc"
        keyed = [(_sort_key(column, cells.get(r.id, {}).get(str(column.id)), refs), r) for r in rows]
        filled = sorted((k for k in keyed if k[0] is not None), key=lambda k: k[0], reverse=desc)
        rows = [r for _, r in filled] + [r for k, r in keyed if k is None]
    return [(row, cells.get(row.id, {})) for row in rows], list(columns.values()), refs


def column_payload(column):
    return {
        "id": column.id,
        "name": column.name,
        "type": column.type,
        "options": column.options,
        "position": column.position,
        "width": column.width,
    }


def row_payload(row, values):
    return {
        "id": row.id,
        "position": row.position,
        "values": values,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
        "created_by": row.created_by_id,
        "updated_by": row.updated_by_id,
    }


def single_row_payload(row):
    values = {str(c): v for c, v in PageDatabaseValue.objects.filter(row=row).values_list("column_id", "value")}
    return row_payload(row, values)


def page_url(page):
    slug = page.workspace.slug
    project_ids = acl.page_project_ids(page)
    if project_ids:
        return f"/{slug}/projects/{project_ids[0]}/pages/{page.id}/"
    return f"/{slug}/wiki/{page.id}"


def database_payload(user, database, level, *, apply_view=False, sorts=None, filters=None):
    view = database.view or {}
    if apply_view:
        sorts, filters = view.get("sorts"), view.get("filters")
    rows, columns, refs = query_rows(user, database, sorts=sorts, filters=filters)
    return {
        "id": database.id,
        "name": database.name,
        "page": {"id": database.page_id, "name": database.page.name, "url": page_url(database.page)},
        "view": {"layout": "table", "sorts": [], "filters": [], "group_by": None, **view},
        "columns": [column_payload(c) for c in columns],
        "rows": [row_payload(row, values) for row, values in rows],
        "row_count": database.rows.count(),
        "people": refs["people"],
        "work_items": refs["work_items"],
        "can_edit": edit_refusal(database.page, level) is None,
        "created_at": database.created_at,
        "updated_at": database.updated_at,
        "updated_by": database.updated_by_id,
    }


# --- Recherche pour les cellules ----------------------------------------------------------------


def search_people(database, query, limit=20):
    members = WorkspaceMember.objects.filter(
        workspace_id=database.workspace_id, is_active=True, member__is_active=True
    ).select_related("member")
    if query:
        members = members.filter(
            Q(member__display_name__icontains=query)
            | Q(member__email__icontains=query)
            | Q(member__first_name__icontains=query)
            | Q(member__last_name__icontains=query)
        )
    return [
        {
            "id": m.member.id,
            "display_name": m.member.display_name,
            "email": m.member.email,
            "avatar_url": m.member.avatar_url,
        }
        for m in members.order_by("member__display_name")[:limit]
    ]


def search_work_items(user, database, query, limit=10):
    issues = readable_issues(user, database.workspace_id)
    query = (query or "").strip()
    match = ISSUE_KEY.match(query)
    if match:
        issues = issues.filter(project__identifier__iexact=match.group(1), sequence_id=int(match.group(2)))
    elif query:
        condition = Q(name__icontains=query)
        if query.isdigit():
            condition |= Q(sequence_id=int(query))
        issues = issues.filter(condition)
    issues = issues.select_related("project", "state").order_by("-updated_at")[:limit]
    return [
        {
            "id": i.id,
            "identifier": f"{i.project.identifier}-{i.sequence_id}",
            "name": i.name,
            "state": {"name": i.state.name, "group": i.state.group, "color": i.state.color} if i.state else None,
        }
        for i in issues
    ]


# --- CSV ---------------------------------------------------------------------------------------


def export_csv(user, database, *, delimiter=",", apply_view=False):
    """CSV lisible : une ligne d'en-têtes (noms des colonnes), puis une ligne par ligne de la base."""
    if delimiter not in (",", ";", "\t"):
        raise PageDbError("Séparateur accepté : « , », « ; » ou tabulation.")
    view = database.view or {}
    rows, columns, refs = query_rows(
        user,
        database,
        sorts=view.get("sorts") if apply_view else None,
        filters=view.get("filters") if apply_view else None,
    )
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=delimiter, lineterminator="\r\n")
    writer.writerow([c.name for c in columns])
    for _row, values in rows:
        writer.writerow([display_text(c, values.get(str(c.id)), refs) for c in columns])
    return buffer.getvalue()


def _guess_type(samples):
    filled = [s for s in samples if s.strip()]
    if not filled:
        return TEXT
    for kind, check in (
        (CHECKBOX, lambda s: s.strip().casefold() in {"oui", "non", "true", "false", "vrai", "faux"}),
        (NUMBER, _parse_number),
        (DATE, _parse_date),
    ):
        try:
            if all(check(s) is not False for s in filled):
                return kind
        except (ValueError, TypeError):
            continue
    if all(re.match(r"^https?://\S+$", s.strip()) for s in filled):
        return URL
    return TEXT


@transaction.atomic
def import_csv(user, database, text, *, create_columns=True):
    """Ajoute les lignes d'un CSV (première ligne : noms des colonnes). Tout ou rien.

    Les en-têtes inconnus deviennent de nouvelles colonnes (type deviné) si create_columns ;
    un libellé inconnu dans une colonne « sélection » devient un nouveau choix.
    """
    if not isinstance(text, str) or not text.strip():
        raise PageDbError("Le CSV est vide.")
    if len(text.encode("utf-8")) > MAX_CSV_BYTES:
        raise PageDbError("Le CSV dépasse 2 Mo.")
    text = text.lstrip("﻿")
    first = text.splitlines()[0]
    delimiter = max((";", ",", "\t"), key=first.count)
    reader = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    header = [h.strip() for h in reader[0]]
    records = [r for r in reader[1:] if any(cell.strip() for cell in r)]
    if not any(header):
        raise PageDbError("La première ligne du CSV doit donner les noms des colonnes.")
    seen = set()
    for name in header:
        if not name:
            raise PageDbError("Une colonne du CSV n'a pas de nom.")
        if name.casefold() in seen:
            raise PageDbError(f"La colonne « {name} » apparaît deux fois dans le CSV.")
        seen.add(name.casefold())
    existing = {c.name.casefold(): c for c in database.columns.all()}
    created = []
    for index, name in enumerate(header):
        if name.casefold() in existing:
            continue
        if not create_columns:
            raise PageDbError(f"La colonne « {name} » n'existe pas dans cette base.")
        samples = [r[index] if index < len(r) else "" for r in records]
        existing[name.casefold()] = add_column(user, database, {"name": name, "type": _guess_type(samples)})
        created.append(name)
    rows = []
    for record in records:
        if len(record) > len(header):
            raise PageDbError(f"Ligne {len(rows) + 2} du CSV : plus de valeurs que de colonnes.")
        rows.append({"values": {header[i]: (v if v.strip() else None) for i, v in enumerate(record)}})
    if rows:
        try:
            add_rows(user, database, rows, allow_new_options=True)
        except PageDbError as exc:
            message = str(exc)
            match = re.match(r"^Ligne (\d+) : (.*)$", message, re.DOTALL)
            if match:
                message = f"Ligne {int(match.group(1)) + 1} du CSV : {match.group(2)}"
            raise PageDbError(message) from exc
    return {"created_rows": len(rows), "created_columns": created}


# --- Copie d'une base (bloc dupliqué) ----------------------------------------------------------


@transaction.atomic
def duplicate_database(user, database, page):
    """Copie une base (colonnes, lignes, valeurs, vue) dans une page que l'on peut modifier."""
    copy = PageDatabase.objects.create(
        workspace_id=page.workspace_id,
        page=page,
        name=database.name,
        view={},
        created_by=user,
        updated_by=user,
    )
    column_map = {}
    for column in database.columns.all():
        column_map[column.id] = PageDatabaseColumn.objects.create(
            database=copy,
            name=column.name,
            type=column.type,
            options=column.options,
            position=column.position,
            width=column.width,
            created_by=user,
        )
    view = dict(database.view or {})
    remap = {str(k): str(v.id) for k, v in column_map.items()}
    view["sorts"] = [{**s, "column": remap[s["column"]]} for s in view.get("sorts", []) if s.get("column") in remap]
    view["filters"] = [{**f, "column": remap[f["column"]]} for f in view.get("filters", []) if f.get("column") in remap]
    view["group_by"] = remap.get(view.get("group_by") or "")
    copy.view = view
    copy.save(update_fields=["view"])
    values = []
    for row in database.rows.all():
        new_row = PageDatabaseRow.objects.create(database=copy, position=row.position, created_by=user, updated_by=user)
        for cell in PageDatabaseValue.objects.filter(row=row):
            values.append(PageDatabaseValue(row=new_row, column=column_map[cell.column_id], value=cell.value))
    PageDatabaseValue.objects.bulk_create(values)
    return copy
