# SPDX-License-Identifier: AGPL-3.0-only
"""Catalogue des nœuds : déclencheurs, condition, actions. Validation des réglages, évaluation, exécution.

Chaque nœud a un `handler_name` (nom du SDK : « record_created »…) et un `config` (JSON libre dans le SDK,
dont la forme est fixée ici). Les actions modifient la tâche comme l'écran de Plane : mêmes contrôles,
même activité dans l'historique de la tâche, mêmes webhooks (fonctions du lot 5, plane_plus.bulk.services).
"""

import hashlib
import hmac
import json
import re
import uuid

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.utils import timezone

PRIORITIES = ("urgent", "high", "medium", "low", "none")
STATE_GROUPS = ("backlog", "unstarted", "started", "completed", "cancelled", "triage")
LIST_MODES = ("add", "remove", "set")


class HandlerError(Exception):
    """Réglage refusé ou action impossible : message en français."""


def _uuid(value, field) -> str:
    try:
        return str(uuid.UUID(str(value)))
    except (TypeError, ValueError):
        raise HandlerError(f"« {field} » : identifiant invalide.") from None


def _uuid_list(config, key, *, required=False) -> list[str]:
    value = config.get(key) or []
    if isinstance(value, str):
        value = [v for v in value.split(",") if v.strip()]
    if not isinstance(value, list):
        raise HandlerError(f"« {key} » doit être une liste d'identifiants.")
    if required and not value:
        raise HandlerError(f"« {key} » : choisissez au moins une valeur.")
    return [_uuid(v, key) for v in value]


def _choice_list(config, key, choices) -> list[str]:
    value = config.get(key) or []
    if isinstance(value, str):
        value = [v for v in value.split(",") if v.strip()]
    unknown = set(value) - set(choices)
    if unknown:
        raise HandlerError(f"« {key} » : valeur inconnue {', '.join(sorted(unknown))} ({', '.join(choices)}).")
    return list(value)


# --- Déclencheurs ------------------------------------------------------------------------


def _changed(event, field) -> bool:
    return field in ((event.metadata or {}).get("changed_fields") or [])


def _new(event, key):
    return (event.new_value or {}).get(key)


def _old(event, key):
    return (event.old_value or {}).get(key)


def _state_group(state_id):
    from plane.db.models import State

    return State.all_state_objects.filter(pk=state_id).values_list("group", flat=True).first() if state_id else None


def _check_state_changed(config, project):
    clean = {
        "from_state_ids": _uuid_list(config, "from_state_ids"),
        "to_state_ids": _uuid_list(config, "to_state_ids"),
        "to_state_groups": _choice_list(config, "to_state_groups", STATE_GROUPS),
    }
    _check_states(project, clean["from_state_ids"] + clean["to_state_ids"])
    return clean


def _match_state_changed(config, event):
    if event.event_name != "work_item.updated" or not _changed(event, "state_id"):
        return False
    old, new = str(_old(event, "state_id") or ""), str(_new(event, "state_id") or "")
    if config.get("from_state_ids") and old not in config["from_state_ids"]:
        return False
    if config.get("to_state_ids") and new not in config["to_state_ids"]:
        return False
    if config.get("to_state_groups") and _state_group(new) not in config["to_state_groups"]:
        return False
    return True


def _check_record_updated(config, project):
    fields = config.get("fields") or []
    if not isinstance(fields, list):
        raise HandlerError("« fields » doit être une liste de champs.")
    return {"fields": [str(f) for f in fields]}


def _match_record_updated(config, event):
    if event.event_name != "work_item.updated":
        return False
    wanted = config.get("fields") or []
    return not wanted or any(_changed(event, f) for f in wanted)


def _check_priority_changed(config, project):
    return {"to_priorities": _choice_list(config, "to_priorities", PRIORITIES)}


def _match_priority_changed(config, event):
    if event.event_name != "work_item.updated" or not _changed(event, "priority"):
        return False
    return not config.get("to_priorities") or _new(event, "priority") in config["to_priorities"]


def _id_filter(key, event_names, value_key):
    def check(config, project):
        return {key: _uuid_list(config, key)}

    def match(config, event):
        if event.event_name not in event_names:
            return False
        wanted = config.get(key) or []
        return not wanted or str(_new(event, value_key) or "") in wanted

    return check, match


def _no_config(config, project):
    return {}


def _simple(*event_names):
    return lambda config, event: event.event_name in event_names


_check_assignee, _match_assignee = _id_filter("assignee_ids", ("work_item.assignee_added",), "assignee_id")
_check_label, _match_label = _id_filter("label_ids", ("work_item.label_added",), "label_id")
_check_cycle, _match_cycle = _id_filter("cycle_ids", ("work_item.cycle_added", "work_item.cycle_changed"), "cycle_id")


def _check_webhook_trigger(config, project):
    return {}


TRIGGERS = {
    "record_created": ("Une tâche est créée", ("work_item.created",), _no_config, _simple("work_item.created")),
    "record_updated": ("Une tâche est modifiée", ("work_item.updated",), _check_record_updated, _match_record_updated),
    "state_changed": ("L'état d'une tâche change", ("work_item.updated",), _check_state_changed, _match_state_changed),
    "priority_changed": (
        "La priorité d'une tâche change",
        ("work_item.updated",),
        _check_priority_changed,
        _match_priority_changed,
    ),
    "assignee_added": ("Un responsable est ajouté", ("work_item.assignee_added",), _check_assignee, _match_assignee),
    "label_added": ("Un libellé est ajouté", ("work_item.label_added",), _check_label, _match_label),
    "comment_created": ("Un commentaire est ajouté", ("comment.created",), _no_config, _simple("comment.created")),
    "added_to_cycle": (
        "La tâche entre dans un cycle",
        ("work_item.cycle_added", "work_item.cycle_changed"),
        _check_cycle,
        _match_cycle,
    ),
    "pull_request_opened": (
        "Une pull request GitHub liée est ouverte",
        ("github.pull_request_opened",),
        _no_config,
        _simple("github.pull_request_opened"),
    ),
    "pull_request_merged": (
        "Une pull request GitHub liée est fusionnée",
        ("github.pull_request_merged",),
        _no_config,
        _simple("github.pull_request_merged"),
    ),
    "webhook_received": (
        "Appel entrant (webhook) sur l'automatisation",
        ("automation.webhook_received",),
        _check_webhook_trigger,
        _simple("automation.webhook_received"),
    ),
}

TRIGGER_EVENTS = {name for _label, names, _check, _match in TRIGGERS.values() for name in names}


def trigger_matches(node, event) -> bool:
    entry = TRIGGERS.get(node.handler_name)
    if not entry or not entry[3](node.config or {}, event):
        return False
    if node.handler_name == "webhook_received":  # l'appel vise un nœud précis
        return str((event.metadata or {}).get("node_id")) == str(node.id)
    return True


# --- Condition ---------------------------------------------------------------------------

CONDITION_FIELDS = {
    "state_id": "État",
    "state_group": "Groupe d'état",
    "priority": "Priorité",
    "assignee_ids": "Responsables",
    "label_ids": "Libellés",
    "cycle_id": "Cycle",
    "module_ids": "Modules",
    "parent_id": "Tâche parente",
    "name": "Titre",
    "created_by_id": "Créée par",
}
OPERATORS = ("is", "is_not", "in", "not_in", "contains", "not_contains", "is_empty", "is_not_empty")


def _check_condition(config, project):
    match = config.get("match") or "all"
    if match not in ("all", "any"):
        raise HandlerError("« match » vaut all (toutes les conditions) ou any (au moins une).")
    rows = config.get("conditions")
    if not isinstance(rows, list) or not rows:
        raise HandlerError("Une condition doit contenir au moins une règle (« conditions »).")
    clean = []
    for row in rows:
        if not isinstance(row, dict):
            raise HandlerError("Chaque règle est un objet {field, operator, value}.")
        field, operator = row.get("field"), row.get("operator") or "is"
        if field not in CONDITION_FIELDS:
            raise HandlerError(f"Champ de condition inconnu : « {field} » ({', '.join(CONDITION_FIELDS)}).")
        if operator not in OPERATORS:
            raise HandlerError(f"Opérateur inconnu : « {operator} » ({', '.join(OPERATORS)}).")
        value = row.get("value")
        if operator not in ("is_empty", "is_not_empty") and value in (None, "", []):
            raise HandlerError(f"Condition sur « {CONDITION_FIELDS[field]} » : valeur manquante.")
        if field == "priority" and value not in (None, ""):
            values = value if isinstance(value, list) else [value]
            if set(values) - set(PRIORITIES):
                raise HandlerError(f"Priorité inconnue ({', '.join(PRIORITIES)}).")
        if field == "state_group" and value not in (None, ""):
            values = value if isinstance(value, list) else [value]
            if set(values) - set(STATE_GROUPS):
                raise HandlerError(f"Groupe d'état inconnu ({', '.join(STATE_GROUPS)}).")
        clean.append({"field": field, "operator": operator, "value": value})
    return {"match": match, "conditions": clean}


def _work_item_values(issue) -> dict:
    return {
        "state_id": str(issue.state_id) if issue.state_id else None,
        "state_group": issue.state.group if issue.state_id and issue.state else None,
        "priority": issue.priority,
        "assignee_ids": [str(i) for i in issue.assignee_ids],
        "label_ids": [str(i) for i in issue.label_ids],
        "cycle_id": str(issue.cycle_id) if getattr(issue, "cycle_id", None) else None,
        "module_ids": [str(i) for i in issue.module_ids],
        "parent_id": str(issue.parent_id) if issue.parent_id else None,
        "name": issue.name or "",
        "created_by_id": str(issue.created_by_id) if issue.created_by_id else None,
    }


def _rule_holds(rule, values) -> bool:
    actual = values.get(rule["field"])
    operator, expected = rule["operator"], rule.get("value")
    expected_list = [str(v) for v in expected] if isinstance(expected, list) else [str(expected)]
    is_list = isinstance(actual, list)
    if operator == "is_empty":
        return not actual
    if operator == "is_not_empty":
        return bool(actual)
    if rule["field"] == "name":
        text = str(actual or "").lower()
        hit = any(e.lower() in text for e in expected_list)
        if operator in ("contains", "is", "in"):
            return hit if operator == "contains" else text in [e.lower() for e in expected_list]
        return not hit if operator == "not_contains" else text not in [e.lower() for e in expected_list]
    if is_list:
        present = set(actual) & set(expected_list)
        if operator in ("contains", "in", "is"):
            return bool(present)
        return not present
    value = str(actual) if actual is not None else ""
    if operator in ("is", "in", "contains"):
        return value in expected_list
    return value not in expected_list


def condition_holds(node, issue) -> bool:
    config = node.config or {}
    values = _work_item_values(issue)
    results = [_rule_holds(rule, values) for rule in config.get("conditions") or []]
    if not results:
        return True
    return all(results) if config.get("match", "all") == "all" else any(results)


CONDITIONS = {"work_item_matches": ("La tâche remplit des conditions", _check_condition)}


# --- Actions -----------------------------------------------------------------------------


def _check_states(project, state_ids):
    from plane.db.models import State

    if state_ids and State.objects.filter(project=project, id__in=state_ids).count() != len(set(state_ids)):
        raise HandlerError("Un état choisi n'appartient pas au projet.")


def _check_change_state(config, project):
    state_id = _uuid(config.get("state_id"), "state_id")
    if project is not None:
        _check_states(project, [state_id])
    return {"state_id": state_id}


def _check_change_priority(config, project):
    if config.get("priority") not in PRIORITIES:
        raise HandlerError(f"« priority » : {', '.join(PRIORITIES)}.")
    return {"priority": config["priority"]}


def _list_check(key, model_check):
    def check(config, project):
        mode = config.get("mode") or "add"
        if mode not in LIST_MODES:
            raise HandlerError("« mode » vaut add (ajouter), remove (retirer) ou set (remplacer).")
        values = _uuid_list(config, key, required=mode != "set")
        if project is not None:
            model_check(project, values)
        return {"mode": mode, key: values}

    return check


def _check_members(project, user_ids):
    from plane.db.models import ProjectMember

    found = ProjectMember.objects.filter(project=project, member_id__in=user_ids, is_active=True, role__gte=15).count()
    if found != len(set(user_ids)):
        raise HandlerError("Un responsable choisi n'est pas administrateur ou membre du projet.")


def _check_labels(project, label_ids):
    from plane.db.models import Label

    if Label.objects.filter(project=project, id__in=label_ids).count() != len(set(label_ids)):
        raise HandlerError("Un libellé choisi n'appartient pas au projet.")


def _check_comment(config, project):
    text = str(config.get("text") or "").strip()
    if not text:
        raise HandlerError("Le texte du commentaire est vide.")
    if len(text) > 5000:
        raise HandlerError("Le commentaire ne doit pas dépasser 5 000 caractères.")
    return {"text": text}


def _check_cycle_target(config, project):
    from plane.db.models import Cycle

    value = config.get("cycle_id")
    if value in ("current", "next"):
        return {"cycle_id": value}
    cycle_id = _uuid(value, "cycle_id")
    if project is not None and not Cycle.objects.filter(project=project, id=cycle_id).exists():
        raise HandlerError("Ce cycle n'appartient pas au projet.")
    return {"cycle_id": cycle_id}


def _check_webhook(config, project):
    url = str(config.get("url") or "").strip()
    if not re.match(r"^https?://", url):
        raise HandlerError("L'adresse du webhook doit commencer par http:// ou https://.")
    secret = str(config.get("secret") or "")
    if len(secret) > 200:
        raise HandlerError("Le secret du webhook est trop long (200 caractères au plus).")
    return {"url": url, "secret": secret}


ACTIONS = {
    "change_state": ("Changer l'état", _check_change_state),
    "change_priority": ("Changer la priorité", _check_change_priority),
    "change_assignees": ("Changer les responsables", _list_check("assignee_ids", _check_members)),
    "change_labels": ("Changer les libellés", _list_check("label_ids", _check_labels)),
    "add_comment": ("Ajouter un commentaire", _check_comment),
    "move_to_cycle": ("Déplacer dans un cycle", _check_cycle_target),
    "call_webhook": ("Appeler un webhook", _check_webhook),
}

NODE_HANDLERS = {
    "trigger": {name: entry[2] for name, entry in TRIGGERS.items()},
    "condition": {name: entry[1] for name, entry in CONDITIONS.items()},
    "action": {name: entry[1] for name, entry in ACTIONS.items()},
}


def validate_node(node_type, handler_name, config, project):
    """Réglages nettoyés, ou HandlerError."""
    if node_type not in NODE_HANDLERS:
        raise HandlerError("« node_type » vaut trigger, condition ou action.")
    checker = NODE_HANDLERS[node_type].get(handler_name)
    if checker is None:
        known = ", ".join(NODE_HANDLERS[node_type])
        raise HandlerError(f"« {handler_name} » n'est pas un nœud {node_type} connu ({known}).")
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise HandlerError("« config » doit être un objet JSON.")
    return checker(config, project)


def catalog() -> dict:
    """Ce que l'écran, l'API et le MCP proposent."""
    return {
        "triggers": [{"handler_name": k, "label": v[0], "events": list(v[1])} for k, v in TRIGGERS.items()],
        "conditions": [{"handler_name": k, "label": v[0]} for k, v in CONDITIONS.items()],
        "actions": [{"handler_name": k, "label": v[0]} for k, v in ACTIONS.items()],
        "condition_fields": CONDITION_FIELDS,
        "operators": list(OPERATORS),
        "priorities": list(PRIORITIES),
        "state_groups": list(STATE_GROUPS),
    }


# --- Exécution des actions ---------------------------------------------------------------


def _bulk():
    from plane_plus.bulk import services as bulk

    return bulk


def _current_cycle_id(project, which):
    from plane.db.models import Cycle

    now = timezone.now()
    cycles = Cycle.objects.filter(project=project, archived_at__isnull=True)
    if which == "current":
        cycle = cycles.filter(start_date__lte=now, end_date__gte=now).order_by("start_date").first()
    else:
        cycle = cycles.filter(start_date__gt=now).order_by("start_date").first()
    if cycle is None:
        raise HandlerError("Aucun cycle en cours dans le projet." if which == "current" else "Aucun cycle à venir.")
    return str(cycle.id)


def execute_action(node, issue, bot, context) -> str:
    """Exécute une action sur la tâche (instance annotée du lot 5). Renvoie un compte rendu en français."""
    bulk = _bulk()
    config = node.config or {}
    handler = node.handler_name
    try:
        if handler == "change_state":
            changed = bulk.update_issue(bot, issue, bulk.Changes(set={"state_id": config["state_id"]}))
            return "État modifié." if changed else "État déjà à cette valeur."
        if handler == "change_priority":
            changed = bulk.update_issue(bot, issue, bulk.Changes(set={"priority": config["priority"]}))
            return "Priorité modifiée." if changed else "Priorité déjà à cette valeur."
        if handler in ("change_assignees", "change_labels"):
            key = "assignee_ids" if handler == "change_assignees" else "label_ids"
            mode, values = config.get("mode", "add"), config.get(key) or []
            changes = (
                bulk.Changes(set={key: values})
                if mode == "set"
                else bulk.Changes(**{"add" if mode == "add" else "remove": {key: values}})
            )
            changed = bulk.update_issue(bot, issue, changes)
            noun = "Responsables" if key == "assignee_ids" else "Libellés"
            return f"{noun} modifiés." if changed else f"{noun} inchangés."
        if handler == "move_to_cycle":
            cycle_id = config["cycle_id"]
            if cycle_id in ("current", "next"):
                cycle_id = _current_cycle_id(issue.project, cycle_id)
            changed = bulk.update_issue(bot, issue, bulk.Changes(set={"cycle_id": cycle_id}))
            return "Tâche déplacée dans le cycle." if changed else "Tâche déjà dans ce cycle."
        if handler == "add_comment":
            add_comment(issue, bot, render_text(config["text"], issue, context))
            return "Commentaire ajouté."
        if handler == "call_webhook":
            return call_webhook(config, issue, context)
    except bulk.BulkError as exc:
        raise HandlerError(str(exc)) from None
    raise HandlerError(f"Action inconnue : « {handler} ».")


def render_text(text, issue, context) -> str:
    values = {
        "identifier": f"{issue.project.identifier}-{issue.sequence_id}",
        "name": issue.name,
        "actor": context.get("actor_name") or "",
        "event": context.get("event_label") or "",
    }
    return re.sub(r"\{(identifier|name|actor|event)\}", lambda m: str(values[m.group(1)]), text)


def add_comment(issue, user, text):
    """Même enregistrement et même activité que la création d'un commentaire dans Plane."""
    from html import escape

    from django.db import transaction

    from plane.app.serializers import IssueCommentSerializer
    from plane.bgtasks.issue_activities_task import issue_activity
    from plane.db.models import IssueComment

    html = "".join(f"<p>{escape(line)}</p>" for line in text.splitlines() if line.strip()) or "<p></p>"
    comment = IssueComment.objects.create(
        issue=issue,
        project_id=issue.project_id,
        workspace_id=issue.workspace_id,
        actor=user,
        comment_html=html,
        comment_stripped=text,
        created_by=user,
        updated_by=user,
    )
    payload = json.dumps(IssueCommentSerializer(comment).data, cls=DjangoJSONEncoder)
    kwargs = {
        "type": "comment.activity.created",
        "requested_data": payload,
        "actor_id": str(user.id),
        "issue_id": str(issue.id),
        "project_id": str(issue.project_id),
        "current_instance": None,
        "epoch": int(timezone.now().timestamp()),
        "notification": True,
        "origin": None,
    }
    transaction.on_commit(lambda: issue_activity.delay(**kwargs))
    return comment


def call_webhook(config, issue, context) -> str:
    """POST JSON signé (X-Plane-Plus-Signature : sha256=<hmac>), sans redirection ni adresse interne."""
    import requests

    from plane.utils.url_security import pinned_fetch

    body = {
        "event": context.get("event_name"),
        "automation": {"id": context.get("automation_id"), "name": context.get("automation_name")},
        "work_item": {
            "id": str(issue.id),
            "identifier": f"{issue.project.identifier}-{issue.sequence_id}",
            "name": issue.name,
            "project_id": str(issue.project_id),
            "state_id": str(issue.state_id) if issue.state_id else None,
            "priority": issue.priority,
            "assignee_ids": [str(i) for i in issue.assignee_ids],
            "label_ids": [str(i) for i in issue.label_ids],
        },
        "sent_at": timezone.now().isoformat(),
    }
    raw = json.dumps(body, cls=DjangoJSONEncoder).encode()
    headers = {"Content-Type": "application/json", "User-Agent": "plane-plus-automations"}
    if config.get("secret"):
        digest = hmac.new(config["secret"].encode(), raw, hashlib.sha256).hexdigest()
        headers["X-Plane-Plus-Signature"] = f"sha256={digest}"
    try:
        response = pinned_fetch(
            "POST",
            config["url"],
            allowed_ips=getattr(settings, "WEBHOOK_ALLOWED_IPS", None),
            allowed_hosts=getattr(settings, "WEBHOOK_ALLOWED_HOSTS", None),
            headers=headers,
            data=raw,
            timeout=10,
        )
    except ValueError as exc:
        raise HandlerError(f"Adresse refusée : {exc}") from None
    except requests.RequestException as exc:
        raise HandlerError(f"Webhook injoignable : {exc.__class__.__name__}") from None
    if not 200 <= response.status_code < 300:
        raise HandlerError(f"Le webhook a répondu {response.status_code}.")
    return f"Webhook appelé ({response.status_code})."
