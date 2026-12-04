# SPDX-License-Identifier: AGPL-3.0-only
"""Moteur de modèles du lot 2 : un seul mécanisme « instantané → création ».

- snapshot_*() : lit une tâche, une page ou un projet existant et renvoie un `template_data` ;
- create_*() : crée une tâche, une page ou un projet à partir d'un `template_data`.

Les tâches récurrentes (recurrence.py) réutilisent create_work_item() telle quelle.

Format de `template_data` :

- tâche : name, description_html, priority, state, labels, assignees, estimate_point, modules,
  sub_work_items (liste de tâches au même format, un seul niveau). Les références (état,
  libellés, responsables, modules) sont des identifiants ou, à défaut, des noms (adresse
  électronique pour les responsables). Une référence qui n'existe plus est ignorée : un
  modèle ancien reste utilisable.
- page : name, description_html, logo_props, access (0 publique, 1 privée).
- projet : réglages (network, timezone, archive_in, close_in), fonctions (cycle_view,
  module_view, issue_views_view, page_view, intake_view, guest_view_all_features), states,
  labels, modules, work_items, pages. Les tâches de départ désignent états et libellés par nom.
"""

import json
import logging
import uuid

import pytz
from crum import impersonate
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.utils import timezone
from django.utils.html import strip_tags

from plane.db.models import EstimatePoint, Intake, Issue, Label, Module, ModuleIssue, ProjectMember, State
from plane.db.models.state import DEFAULT_STATES

from .models import Template

logger = logging.getLogger("plane.plus.templates")

PRIORITIES = ("urgent", "high", "medium", "low", "none")
STATE_GROUPS = ("backlog", "unstarted", "started", "completed", "cancelled")
PROJECT_FEATURES = (
    "cycle_view",
    "module_view",
    "issue_views_view",
    "page_view",
    "intake_view",
    "guest_view_all_features",
)
PROJECT_SETTINGS = ("network", "timezone", "archive_in", "close_in")
MAX_SUB_ITEMS = 50
MAX_PROJECT_ITEMS = 200
MAX_PROJECT_ENTRIES = 100
ROLE_ADMIN = 20
ROLE_MEMBER = 15


class TemplateError(Exception):
    """Refus métier : le message est renvoyé tel quel à l'utilisateur."""


# --- Validation de template_data ------------------------------------------------------


def _text(value, field, required=False, max_length=None):
    if value is None:
        if required:
            raise TemplateError(f"« {field} » est obligatoire.")
        return None
    if not isinstance(value, str):
        raise TemplateError(f"« {field} » doit être un texte.")
    value = value.strip()
    if required and not value:
        raise TemplateError(f"« {field} » est obligatoire.")
    if max_length and len(value) > max_length:
        raise TemplateError(f"« {field} » ne doit pas dépasser {max_length} caractères.")
    return value


def _list(value, field):
    if value is None:
        return []
    if not isinstance(value, list):
        raise TemplateError(f"« {field} » doit être une liste.")
    return value


def _ref_list(value, field):
    """Liste de références (identifiants ou noms) ; une valeur seule est acceptée telle quelle."""
    if isinstance(value, (str, uuid.UUID)):
        value = [value]
    return [str(v) for v in _list(value, field) if v not in (None, "")]


def _work_item_data(data, field="template_data", allow_children=True, required_name=False):
    if not isinstance(data, dict):
        raise TemplateError(f"« {field} » doit être un objet JSON.")
    result = dict(data)  # les clés inconnues (type, properties…) sont conservées telles quelles
    name = _text(data.get("name"), f"{field}.name", required=required_name, max_length=255)
    if name is not None:
        result["name"] = name
    if data.get("description_html") is not None:
        result["description_html"] = _text(data["description_html"], f"{field}.description_html")
    priority = data.get("priority")
    if priority is not None and priority not in PRIORITIES:
        raise TemplateError(f"Priorité inconnue « {priority} » : {', '.join(PRIORITIES)}.")
    for key in ("labels", "assignees", "modules"):
        if key in data:
            result[key] = _ref_list(data[key], f"{field}.{key}")
    for key in ("state", "estimate_point"):
        if data.get(key) is not None and not isinstance(data[key], (str, uuid.UUID)):
            raise TemplateError(f"« {field}.{key} » doit être un identifiant ou un nom.")
    children = _list(data.get("sub_work_items"), f"{field}.sub_work_items")
    if children and not allow_children:
        raise TemplateError("Une sous-tâche ne peut pas avoir elle-même de sous-tâches dans un modèle.")
    if len(children) > MAX_SUB_ITEMS:
        raise TemplateError(f"{MAX_SUB_ITEMS} sous-tâches au plus par modèle.")
    if "sub_work_items" in data:
        result["sub_work_items"] = [
            _work_item_data(child, f"{field}.sub_work_items[{i}]", allow_children=False, required_name=True)
            for i, child in enumerate(children)
        ]
    return result


def _page_data(data):
    if not isinstance(data, dict):
        raise TemplateError("« template_data » doit être un objet JSON.")
    result = dict(data)
    if data.get("name") is not None:
        result["name"] = _text(data["name"], "template_data.name", max_length=255)
    if data.get("description_html") is not None:
        result["description_html"] = _text(data["description_html"], "template_data.description_html")
    if data.get("access") not in (None, 0, 1):
        raise TemplateError("« access » vaut 0 (page publique) ou 1 (page privée).")
    return result


def _named_entries(data, key, label):
    entries = _list(data[key], key)
    if len(entries) > MAX_PROJECT_ENTRIES:
        raise TemplateError(f"{MAX_PROJECT_ENTRIES} {label} au plus.")
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise TemplateError(f"« {key}[{i}] » doit être un objet.")
        entry["name"] = _text(entry.get("name"), f"{key}[{i}].name", required=True, max_length=255)
    return entries


def _project_data(data):
    if not isinstance(data, dict):
        raise TemplateError("« template_data » doit être un objet JSON.")
    result = dict(data)
    for key in PROJECT_FEATURES:
        if key in data and not isinstance(data[key], bool):
            raise TemplateError(f"« {key} » doit valoir true ou false.")
    if "network" in data and data["network"] not in (0, 2):
        raise TemplateError("« network » vaut 0 (projet privé) ou 2 (projet public).")
    if data.get("timezone") is not None and data["timezone"] not in pytz.all_timezones_set:
        raise TemplateError(f"Fuseau horaire inconnu « {data['timezone']} ».")
    for key in ("archive_in", "close_in"):
        if key in data and (not isinstance(data[key], int) or not 0 <= data[key] <= 12):
            raise TemplateError(f"« {key} » est un nombre de mois entre 0 et 12.")

    if "states" in data:
        states = _named_entries(data, "states", "états")
        names = set()
        for state in states:
            if state.get("group") not in STATE_GROUPS:
                raise TemplateError(f"Groupe d'état inconnu pour « {state['name']} » : {', '.join(STATE_GROUPS)}.")
            if state["name"].lower() in names:
                raise TemplateError(f"L'état « {state['name']} » est en double.")
            names.add(state["name"].lower())
        if sum(1 for s in states if s.get("default")) > 1:
            raise TemplateError("Un seul état peut être l'état par défaut.")
        result["states"] = states

    if "labels" in data:
        labels = _named_entries(data, "labels", "libellés")
        names = {lbl["name"].lower() for lbl in labels}
        for lbl in labels:
            if lbl.get("parent") and str(lbl["parent"]).lower() not in names:
                raise TemplateError(f"Le libellé parent « {lbl['parent']} » n'est pas dans le modèle.")
        result["labels"] = labels

    if "modules" in data:
        result["modules"] = _named_entries(data, "modules", "modules")
    if "pages" in data:
        result["pages"] = [_page_data(page) for page in _named_entries(data, "pages", "pages")]

    if "work_items" in data:
        items = _list(data["work_items"], "work_items")
        if len(items) > MAX_PROJECT_ITEMS:
            raise TemplateError(f"{MAX_PROJECT_ITEMS} tâches de départ au plus.")
        result["work_items"] = [
            _work_item_data(item, f"work_items[{i}]", required_name=True) for i, item in enumerate(items)
        ]
    return result


def normalize_template_data(template_type, data):
    """Vérifie et nettoie un template_data ; lève TemplateError avec un message en français."""
    if data is None:
        data = {}
    if template_type == Template.WORK_ITEM:
        return _work_item_data(data)
    if template_type == Template.PAGE:
        return _page_data(data)
    if template_type == Template.PROJECT:
        return _project_data(data)
    raise TemplateError(f"Type de modèle inconnu « {template_type} » : work_item, page ou project.")


def merge_template_data(current, changes):
    """Fusion superficielle (comportement attendu par l'outil MCP officiel) ; null retire la clé."""
    merged = dict(current or {})
    for key, value in (changes or {}).items():
        if value is None:
            merged.pop(key, None)
        else:
            merged[key] = value
    return merged


# --- Résolution des références ---------------------------------------------------------


def is_uuid(value):
    try:
        uuid.UUID(str(value))
        return True
    except (TypeError, ValueError):
        return False


def _by_id_or_name(queryset, value, name_field="name"):
    if value in (None, ""):
        return None
    if is_uuid(value):
        found = queryset.filter(id=value).first()
        if found:
            return found
    return queryset.filter(**{f"{name_field}__iexact": str(value).strip()}).first()


def resolve_state(project, value):
    return _by_id_or_name(State.objects.filter(project=project), value)


def resolve_labels(project, values):
    labels = [_by_id_or_name(Label.objects.filter(project=project), v) for v in values or []]
    return list(dict.fromkeys(str(label.id) for label in labels if label))


def resolve_assignees(project, values):
    members = ProjectMember.objects.filter(project=project, is_active=True, role__gte=ROLE_MEMBER)
    result = []
    for value in values or []:
        if is_uuid(value):
            member = members.filter(member_id=value).first()
        else:
            member = members.filter(member__email__iexact=str(value).strip()).first()
        if member:
            result.append(str(member.member_id))
    return list(dict.fromkeys(result))


def resolve_modules(project, values):
    modules = [_by_id_or_name(Module.objects.filter(project=project), v) for v in values or []]
    return list(dict.fromkeys(m.id for m in modules if m))


def resolve_estimate_point(project, value):
    if value in (None, "") or not project.estimate_id:
        return None
    points = EstimatePoint.objects.filter(project=project, estimate_id=project.estimate_id)
    return _by_id_or_name(points, value, name_field="value")


# --- Création : tâches -----------------------------------------------------------------


def _first_error(errors):
    """Premier message d'erreur lisible d'un sérialiseur DRF."""
    if isinstance(errors, dict):
        for key, value in errors.items():
            message = _first_error(value)
            return message if key in ("non_field_errors", "error") else f"{key} : {message}"
    if isinstance(errors, list) and errors:
        return _first_error(errors[0])
    return str(errors)


def _on_commit(task, **kwargs):
    transaction.on_commit(lambda: task.delay(**kwargs))


def create_work_item(project, data, user, *, name=None, parent=None, start_date=None, target_date=None, children=True):
    """Crée une tâche (et ses sous-tâches) à partir d'un template_data de tâche.

    Passe par le sérialiseur de l'API de Plane : numérotation, responsable par défaut,
    nettoyage du HTML et contrôles d'appartenance au projet restent ceux de Plane.
    """
    from plane.api.serializers import IssueSerializer
    from plane.bgtasks.issue_activities_task import issue_activity

    data = data or {}
    title = (name or data.get("name") or "").strip()
    if not title:
        raise TemplateError("Le titre de la tâche est obligatoire.")
    payload = {
        "name": title[:255],
        "description_html": data.get("description_html") or "<p></p>",
        "priority": data.get("priority") if data.get("priority") in PRIORITIES else "none",
        "labels": resolve_labels(project, data.get("labels")),
        "assignees": resolve_assignees(project, data.get("assignees")),
    }
    state = resolve_state(project, data.get("state"))
    if state:
        payload["state"] = str(state.id)
    point = resolve_estimate_point(project, data.get("estimate_point"))
    if point:
        payload["estimate_point"] = str(point.id)
    if parent is not None:
        payload["parent"] = str(parent.id)
    if start_date:
        payload["start_date"] = start_date.isoformat()
    if target_date:
        payload["target_date"] = target_date.isoformat()

    with transaction.atomic(), impersonate(user):
        serializer = IssueSerializer(
            data=payload,
            context={
                "project_id": project.id,
                "workspace_id": project.workspace_id,
                "default_assignee_id": project.default_assignee_id,
            },
        )
        if not serializer.is_valid():
            raise TemplateError(f"Tâche non créée : {_first_error(serializer.errors)}")
        issue = serializer.save()
        for module_id in resolve_modules(project, data.get("modules")):
            ModuleIssue.objects.get_or_create(
                module_id=module_id, issue=issue, project=project, workspace_id=project.workspace_id
            )
        _on_commit(
            issue_activity,
            type="issue.activity.created",
            requested_data=json.dumps(payload, cls=DjangoJSONEncoder),
            actor_id=str(user.id),
            issue_id=str(issue.id),
            project_id=str(project.id),
            current_instance=None,
            epoch=int(timezone.now().timestamp()),
            notification=True,
        )
        if children:
            for child in data.get("sub_work_items") or []:
                create_work_item(project, child, user, parent=issue, children=False)
    return issue


def create_sub_work_items(template, parent, user):
    """Ajoute à une tâche déjà créée les sous-tâches d'un modèle (formulaire de création de Plane)."""
    if template.template_type != Template.WORK_ITEM:
        raise TemplateError("Ce modèle n'est pas un modèle de tâche.")
    check_scope(template, parent.project)
    with transaction.atomic():
        return [
            create_work_item(parent.project, child, user, parent=parent, children=False)
            for child in (template.template_data or {}).get("sub_work_items") or []
        ]


def use_work_item_template(template, project, user, name=None):
    if template.template_type != Template.WORK_ITEM:
        raise TemplateError("Ce modèle n'est pas un modèle de tâche.")
    check_scope(template, project)
    data = dict(template.template_data or {})
    data["name"] = data.get("name") or template.name
    return create_work_item(project, data, user, name=name)


# --- Création : pages ------------------------------------------------------------------


def create_page(project, data, user, name=None):
    from plane.app.serializers import PageSerializer
    from plane.bgtasks.page_transaction_task import page_transaction

    data = data or {}
    payload = {"name": (name or data.get("name") or "").strip()[:255], "access": data.get("access") or 0}
    if isinstance(data.get("logo_props"), dict):
        payload["logo_props"] = data["logo_props"]
    with transaction.atomic(), impersonate(user):
        serializer = PageSerializer(
            data=payload,
            context={
                "project_id": project.id,
                "owned_by_id": user.id,
                "description_json": {},
                "description_binary": None,
                "description_html": data.get("description_html") or "<p></p>",
            },
        )
        if not serializer.is_valid():
            raise TemplateError(f"Page non créée : {_first_error(serializer.errors)}")
        page = serializer.save()
        _on_commit(
            page_transaction,
            new_description_html=page.description_html,
            old_description_html=None,
            page_id=str(page.id),
        )
    return page


def use_page_template(template, project, user, name=None):
    if template.template_type != Template.PAGE:
        raise TemplateError("Ce modèle n'est pas un modèle de page.")
    check_scope(template, project)
    data = dict(template.template_data or {})
    data["name"] = data.get("name") or template.name
    return create_page(project, data, user, name=name)


# --- Création : projets ----------------------------------------------------------------


class ProjectCreationError(TemplateError):
    """Refus de Plane à la création du projet (nom ou identifiant déjà pris…), avec ses codes d'erreur."""

    def __init__(self, message, fields):
        super().__init__(message)
        self.fields = fields


PROJECT_ERRORS = {
    "PROJECT_NAME_ALREADY_EXIST": "Ce nom de projet est déjà utilisé.",
    "PROJECT_IDENTIFIER_ALREADY_EXIST": "Cet identifiant de projet est déjà utilisé.",
    "PROJECT_NAME_CANNOT_CONTAIN_SPECIAL_CHARACTERS": "Le nom du projet contient des caractères interdits.",
    "PROJECT_IDENTIFIER_CANNOT_CONTAIN_SPECIAL_CHARACTERS": "Caractères interdits dans l'identifiant.",
}

PROJECT_INPUT_FIELDS = (
    "name",
    "identifier",
    "description",
    "logo_props",
    "cover_image",
    "cover_image_url",
    "network",
    "project_lead",
    "timezone",
)


def create_project(workspace, template, user, fields):
    """Crée un projet comme Plane (créateur administrateur, chef de projet) puis y applique le modèle."""
    from plane.app.serializers import ProjectSerializer
    from plane.bgtasks.webhook_task import model_activity

    if template.template_type != Template.PROJECT:
        raise TemplateError("Ce modèle n'est pas un modèle de projet.")
    if template.workspace_id != workspace.id:
        raise TemplateError("Ce modèle appartient à un autre espace de travail.")
    data = template.template_data or {}
    payload = {key: data[key] for key in PROJECT_FEATURES + PROJECT_SETTINGS if key in data}
    payload.update({key: fields[key] for key in PROJECT_INPUT_FIELDS if fields.get(key) not in (None, "")})
    if not payload.get("name") or not payload.get("identifier"):
        raise TemplateError("Le nom et l'identifiant du projet sont obligatoires.")
    payload["identifier"] = str(payload["identifier"]).upper()
    if "logo_props" not in payload and template.logo_props:
        payload["logo_props"] = template.logo_props

    with transaction.atomic(), impersonate(user):
        serializer = ProjectSerializer(data=payload, context={"workspace_id": workspace.id})
        if not serializer.is_valid():
            codes = [
                str(code)
                for values in serializer.errors.values()
                for code in (values if isinstance(values, list) else [values])
            ]
            message = next((PROJECT_ERRORS[c] for c in codes if c in PROJECT_ERRORS), None)
            raise ProjectCreationError(
                message or f"Projet non créé : {_first_error(serializer.errors)}", serializer.errors
            )
        project = serializer.save()
        ProjectMember.objects.create(project=project, member=user, role=ROLE_ADMIN)
        if project.project_lead_id and project.project_lead_id != user.id:
            ProjectMember.objects.create(project=project, member_id=project.project_lead_id, role=ROLE_ADMIN)
        apply_project_template(project, data, user)
        _on_commit(
            model_activity,
            model_name="project",
            model_id=str(project.id),
            requested_data=json.loads(json.dumps(payload, cls=DjangoJSONEncoder)),
            current_instance=None,
            actor_id=user.id,
            slug=workspace.slug,
            origin=None,
        )
    return project


def apply_project_template(project, data, user):
    """États, libellés, modules, tâches et pages de départ d'un projet qui vient d'être créé."""
    template_states = data.get("states") or []
    states = template_states or DEFAULT_STATES
    created = State.objects.bulk_create(
        [
            State(
                name=state["name"],
                color=state.get("color") or "#60646C",
                group=state["group"],
                sequence=state.get("sequence") or (i + 1) * 10000,
                default=bool(state.get("default")),
                description=state.get("description") or "",
                project=project,
                workspace_id=project.workspace_id,
                created_by=user,
            )
            for i, state in enumerate(states)
        ]
    )
    if template_states:
        # Sans état par défaut dans le modèle : le premier état « backlog » ou « à faire ».
        if not any(s.default for s in created):
            fallback = next((s for s in created if s.group in ("backlog", "unstarted")), created[0])
            State.objects.filter(id=fallback.id).update(default=True)
        # L'état de triage, que Plane utilise pour l'accueil (intake), est toujours ajouté.
        triage = next(s for s in DEFAULT_STATES if s["group"] == "triage")
        State.objects.create(
            name=triage["name"],
            color=triage["color"],
            group=triage["group"],
            sequence=triage["sequence"],
            project=project,
            workspace_id=project.workspace_id,
            created_by=user,
        )

    by_name = {}
    for i, label in enumerate(sorted(data.get("labels") or [], key=lambda lbl: bool(lbl.get("parent")))):
        by_name[label["name"].lower()] = Label.objects.create(
            name=label["name"],
            color=label.get("color") or "#60646C",
            description=label.get("description") or "",
            parent=by_name.get(str(label.get("parent") or "").lower()),
            sort_order=(i + 1) * 10000,
            project=project,
            workspace_id=project.workspace_id,
        )

    for module in data.get("modules") or []:
        Module.objects.create(
            name=module["name"][:255],
            description=module.get("description") or "",
            project=project,
            workspace_id=project.workspace_id,
        )

    if project.intake_view:
        Intake.objects.get_or_create(project=project, is_default=True, defaults={"name": f"{project.name} Intake"})

    for item in data.get("work_items") or []:
        create_work_item(project, item, user)
    for page in data.get("pages") or []:
        create_page(project, page, user)


# --- Instantanés : objet existant → template_data --------------------------------------


def snapshot_work_item(issue, children=True):
    data = {
        "name": issue.name,
        "description_html": issue.description_html or "<p></p>",
        "priority": issue.priority or "none",
        "state": str(issue.state_id) if issue.state_id else None,
        "labels": [
            str(i) for i in issue.label_issue.filter(deleted_at__isnull=True).values_list("label_id", flat=True)
        ],
        "assignees": [
            str(i) for i in issue.issue_assignee.filter(deleted_at__isnull=True).values_list("assignee_id", flat=True)
        ],
        "estimate_point": str(issue.estimate_point_id) if issue.estimate_point_id else None,
        "modules": [
            str(i) for i in issue.issue_module.filter(deleted_at__isnull=True).values_list("module_id", flat=True)
        ],
    }
    data = {key: value for key, value in data.items() if value is not None}
    if children:
        subs = Issue.issue_objects.filter(parent=issue).order_by("sequence_id")[:MAX_SUB_ITEMS]
        data["sub_work_items"] = [snapshot_work_item(sub, children=False) for sub in subs]
    return data


def snapshot_page(page):
    data = {"name": page.name, "description_html": page.description_html or "<p></p>", "access": page.access}
    if page.logo_props:
        data["logo_props"] = page.logo_props
    return data


def snapshot_project(project, include_work_items=False):
    data = {key: getattr(project, key) for key in PROJECT_FEATURES + PROJECT_SETTINGS}
    data["states"] = [
        {"name": s.name, "color": s.color, "group": s.group, "sequence": s.sequence, "default": s.default}
        for s in State.objects.filter(project=project).order_by("sequence")
    ]
    labels = Label.objects.filter(project=project).select_related("parent").order_by("sort_order")
    data["labels"] = [
        {"name": lbl.name, "color": lbl.color, **({"parent": lbl.parent.name} if lbl.parent_id else {})}
        for lbl in labels
    ]
    data["modules"] = [
        {"name": m.name, "description": m.description or ""}
        for m in Module.objects.filter(project=project).order_by("sort_order")
    ]
    if include_work_items:
        data["work_items"] = []
        issues = (
            Issue.issue_objects.filter(project=project, parent__isnull=True)
            .select_related("state")
            .order_by("sequence_id")
        )
        for issue in issues[:MAX_PROJECT_ITEMS]:
            item = snapshot_work_item(issue)
            # Dans un autre projet, les identifiants n'ont pas de sens : états et libellés par leur nom.
            item["state"] = issue.state.name if issue.state_id else None
            item["labels"] = list(
                Label.objects.filter(label_issue__issue=issue, label_issue__deleted_at__isnull=True).values_list(
                    "name", flat=True
                )
            )
            for key in ("assignees", "modules", "estimate_point"):
                item.pop(key, None)
            for child in item.get("sub_work_items", []):
                for key in ("state", "labels", "assignees", "modules", "estimate_point"):
                    child.pop(key, None)
            data["work_items"].append({k: v for k, v in item.items() if v is not None})
    return data


# --- Modèles : création et modification --------------------------------------------------


def check_scope(template, project):
    """Un modèle de projet ne s'utilise que dans son projet ; un modèle d'espace, partout dans l'espace."""
    if template.workspace_id != project.workspace_id:
        raise TemplateError("Ce modèle appartient à un autre espace de travail.")
    if template.project_id and template.project_id != project.id:
        raise TemplateError("Ce modèle appartient à un autre projet.")


def template_input(data, partial=False):
    """Champs d'un modèle tels que les envoient le SDK (v1 et v2), le MCP et le front."""
    if not isinstance(data, dict):
        raise TemplateError("Le corps de la requête doit être un objet JSON.")
    fields = {}
    if "name" in data or not partial:
        fields["name"] = _text(data.get("name"), "name", required=True, max_length=255)
    summary = data.get("short_description")
    if summary is None and isinstance(data.get("description"), str):
        summary = data["description"]
    # L'outil MCP officiel range le résumé d'un modèle de l'espace dans description_html.
    if summary is None and isinstance(data.get("description_html"), str) and not partial:
        summary = strip_tags(data["description_html"])
    if summary is not None:
        fields["short_description"] = _text(summary, "short_description") or ""
    if data.get("description_html") is not None:
        fields["description_html"] = _text(data["description_html"], "description_html") or ""
    if data.get("logo_props") is not None:
        if not isinstance(data["logo_props"], dict):
            raise TemplateError("« logo_props » doit être un objet JSON.")
        fields["logo_props"] = data["logo_props"]
    if data.get("is_published") is not None:
        if not isinstance(data["is_published"], bool):
            raise TemplateError("« is_published » doit valoir true ou false.")
        fields["is_published"] = data["is_published"]
    if data.get("template_data") is not None:
        if not isinstance(data["template_data"], dict):
            raise TemplateError("« template_data » doit être un objet JSON.")
        fields["template_data"] = data["template_data"]
    elif not partial:
        fields["template_data"] = {}
    return fields


def create_template(workspace, project, template_type, data, user):
    fields = template_input(data)
    if template_type == Template.PROJECT and project is not None:
        raise TemplateError("Un modèle de projet appartient à l'espace de travail, pas à un projet.")
    fields["template_data"] = normalize_template_data(template_type, fields["template_data"])
    return Template.objects.create(
        workspace=workspace,
        project=project,
        template_type=template_type,
        created_by=user,
        updated_by=user,
        **fields,
    )


def update_template(template, data, user):
    fields = template_input(data, partial=True)
    if "template_data" in fields:
        fields["template_data"] = normalize_template_data(
            template.template_type, merge_template_data(template.template_data, fields["template_data"])
        )
    for key, value in fields.items():
        setattr(template, key, value)
    template.updated_by = user
    template.save()
    return template


def project_for_user(workspace_slug, project_id, user, roles=(ROLE_ADMIN, ROLE_MEMBER)):
    """Projet (non archivé) de l'espace dont l'utilisateur est membre actif avec l'un des rôles, sinon None."""
    if not is_uuid(project_id):
        return None
    member = (
        ProjectMember.objects.filter(
            project_id=project_id,
            project__workspace__slug=workspace_slug,
            project__archived_at__isnull=True,
            member=user,
            is_active=True,
            role__in=roles,
        )
        .select_related("project")
        .first()
    )
    return member.project if member else None


def project_today(project, now=None):
    """Date du jour dans le fuseau du projet."""
    now = now or timezone.now()
    try:
        tz = pytz.timezone(project.timezone or "UTC")
    except pytz.UnknownTimeZoneError:
        tz = pytz.UTC
    return now.astimezone(tz).date()
