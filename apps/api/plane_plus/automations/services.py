# SPDX-License-Identifier: AGPL-3.0-only
"""3.5 : création et modification des automatisations (format du SDK et règles « quand / si / alors »)."""

import secrets

from django.db import transaction
from django.utils import timezone

from plane_plus.events.flow import emit

from . import handlers
from .models import Automation, AutomationActivity, AutomationEdge, AutomationNode

SCOPES = ("WorkItem",)
MAX_NODES = 30


class AutomationError(Exception):
    """Refus métier, message en français."""


# --- Format du SDK -----------------------------------------------------------------------


def _iso(value):
    return value.isoformat() if value else None


def _str(value):
    return str(value) if value else None


def automation_data(a: Automation) -> dict:
    return {
        "id": str(a.id),
        "bot_user_id": None,
        "created_at": _iso(a.created_at),
        "created_by_id": _str(a.created_by_id),
        "current_version_id": None,
        "description": a.description,
        "is_enabled": a.is_enabled,
        "is_global": a.project_id is None,
        "last_run_at": _iso(a.last_run_at),
        "name": a.name,
        "project_ids": [str(a.project_id)] if a.project_id else [str(p) for p in a.project_ids],
        "run_count": a.run_count,
        "scope": a.scope,
        "status": a.status,
        "updated_at": _iso(a.updated_at),
    }


def node_data(n: AutomationNode) -> dict:
    return {
        "id": str(n.id),
        "automation_id": str(n.automation_id),
        "config": n.config or {},
        "created_at": _iso(n.created_at),
        "created_by_id": _str(n.created_by_id),
        "handler_name": n.handler_name,
        "is_enabled": n.is_enabled,
        "last_triggered_at": _iso(n.last_triggered_at),
        "name": n.name,
        "next_scheduled_at": None,
        "node_type": n.node_type,
        "updated_at": _iso(n.updated_at),
        "version_id": None,
        "has_webhook_secret": bool(n.webhook_secret),
    }


def edge_data(e: AutomationEdge) -> dict:
    return {
        "id": str(e.id),
        "automation_id": str(e.automation_id),
        "created_at": _iso(e.created_at),
        "created_by_id": _str(e.created_by_id),
        "execution_order": e.execution_order,
        "source_node_id": str(e.source_node_id),
        "target_node_id": str(e.target_node_id),
        "updated_at": _iso(e.updated_at),
        "version_id": None,
    }


def activity_data(x: AutomationActivity) -> dict:
    return {
        "id": str(x.id),
        "actor_id": _str(x.actor_id),
        "automation_edge_id": _str(x.edge_id),
        "automation_id": str(x.automation_id),
        "automation_node_id": _str(x.node_id),
        "automation_run_id": _str(x.run_id),
        "automation_scope": "WorkItem",
        "automation_version_id": None,
        "created_at": _iso(x.created_at),
        "epoch": x.epoch,
        "field": x.field or None,
        "new_identifier": _str(x.new_identifier),
        "new_value": x.new_value or None,
        "node_execution_id": None,
        "old_identifier": _str(x.old_identifier),
        "old_value": x.old_value or None,
        "verb": x.verb,
    }


def run_data(run) -> dict:
    return {
        "id": str(run.id),
        "automation_id": str(run.automation_id),
        "event_name": run.event_name,
        "work_item_id": _str(run.work_item_id),
        "work_item": run.work_item_label,
        "status": run.status,
        "message": run.message,
        "depth": run.depth,
        "actions_done": run.actions_done,
        "started_at": _iso(run.started_at),
        "finished_at": _iso(run.finished_at),
        "steps": [
            {
                "verb": s.verb,
                "node_id": _str(s.node_id),
                "node_name": s.node.name if s.node_id and s.node else "",
                "field": s.field,
                "detail": s.new_value,
                "created_at": _iso(s.created_at),
            }
            for s in run.steps.all().select_related("node").order_by("created_at")
        ],
    }


# --- Journal -----------------------------------------------------------------------------


def _log(automation, user, verb, field="", old="", new=""):
    AutomationActivity.objects.create(
        automation=automation,
        actor=user,
        verb=verb,
        field=field,
        old_value=str(old if old is not None else "")[:2000],
        new_value=str(new if new is not None else "")[:2000],
        epoch=timezone.now().timestamp(),
    )


def _audit(automation, user, name, old=None, new=None):
    emit(
        workspace_id=automation.workspace_id,
        project_id=automation.project_id,
        event_name=name,
        category="integration",
        target_type="automation",
        target_id=automation.id,
        target_display_name=automation.name,
        old_value=old,
        new_value=new,
        actor=user,
    )


# --- Automatisations ---------------------------------------------------------------------


def _clean_project_ids(workspace, value):
    from plane.db.models import Project

    if value in (None, ""):
        return []
    if not isinstance(value, list):
        raise AutomationError("« project_ids » doit être une liste d'identifiants de projets.")
    ids = [handlers._uuid(v, "project_ids") for v in value]
    if Project.objects.filter(workspace=workspace, id__in=ids).count() != len(set(ids)):
        raise AutomationError("Un projet de « project_ids » n'appartient pas à l'espace.")
    return ids


def create_automation(workspace, project, user, data) -> Automation:
    name = str(data.get("name") or "").strip()
    if not name:
        raise AutomationError("Le nom de l'automatisation est obligatoire.")
    scope = data.get("scope") or "WorkItem"
    if scope not in SCOPES:
        raise AutomationError("Seules les automatisations de tâches sont prises en charge (scope « WorkItem »).")
    automation = Automation.objects.create(
        workspace=workspace,
        project=project,
        project_ids=[] if project else _clean_project_ids(workspace, data.get("project_ids")),
        name=name[:255],
        description=str(data.get("description") or ""),
        scope=scope,
        created_by=user,
        updated_by=user,
    )
    _log(automation, user, "created", "name", "", automation.name)
    _audit(automation, user, "automation.created", new={"name": automation.name})
    return automation


def update_automation(automation, user, data) -> Automation:
    changes = {}
    if "name" in data:
        name = str(data.get("name") or "").strip()
        if not name:
            raise AutomationError("Le nom de l'automatisation est obligatoire.")
        changes["name"] = name[:255]
    if "description" in data:
        changes["description"] = str(data.get("description") or "")
    if "scope" in data and data["scope"] not in SCOPES:
        raise AutomationError("Seules les automatisations de tâches sont prises en charge (scope « WorkItem »).")
    if "project_ids" in data and automation.project_id is None:
        changes["project_ids"] = _clean_project_ids(automation.workspace, data["project_ids"])
    old = {}
    for key, value in changes.items():
        if getattr(automation, key) != value:
            old[key] = getattr(automation, key)
            _log(automation, user, "updated", key, getattr(automation, key), value)
            setattr(automation, key, value)
    if old:
        automation.updated_by = user
        automation.save()
        _audit(automation, user, "automation.updated", old=old, new={k: changes[k] for k in old})
    return automation


def delete_automation(automation, user):
    _audit(automation, user, "automation.deleted", old={"name": automation.name})
    automation.delete()


def check_graph(automation):
    """Une automatisation publiée doit avoir un déclencheur suivi d'au moins une action atteignable."""
    nodes = {n.id: n for n in automation.nodes.filter(is_enabled=True)}
    triggers = [n for n in nodes.values() if n.node_type == "trigger"]
    if not triggers:
        raise AutomationError("Ajoutez un déclencheur (« quand ») avant d'activer l'automatisation.")
    outgoing = {}
    for edge in automation.edges.all():
        outgoing.setdefault(edge.source_node_id, []).append(edge.target_node_id)
    seen, todo = set(), [t.id for t in triggers]
    while todo:
        current = todo.pop()
        if current in seen:
            continue
        seen.add(current)
        todo.extend(outgoing.get(current, []))
    if not any(nodes[i].node_type == "action" for i in seen if i in nodes):
        raise AutomationError("Aucune action n'est reliée au déclencheur : l'automatisation ne ferait rien.")
    for node in nodes.values():
        try:
            handlers.validate_node(node.node_type, node.handler_name, node.config, automation.project)
        except handlers.HandlerError as exc:
            raise AutomationError(f"« {node.name} » : {exc}") from None


def set_status(automation, user, is_enabled) -> Automation:
    if not isinstance(is_enabled, bool):
        raise AutomationError("« is_enabled » vaut true ou false.")
    if is_enabled:
        check_graph(automation)
    new_status = "published" if is_enabled else "disabled"
    if automation.is_enabled != is_enabled or automation.status != new_status:
        _log(automation, user, "updated", "status", automation.status, new_status)
        automation.is_enabled = is_enabled
        automation.status = new_status
        automation.updated_by = user
        automation.save(update_fields=["is_enabled", "status", "updated_by", "updated_at"])
        _audit(automation, user, "automation.enabled" if is_enabled else "automation.disabled")
    return automation


# --- Nœuds et liens ----------------------------------------------------------------------


def _node_fields(automation, data, node=None):
    node_type = data.get("node_type", node.node_type if node else None)
    handler_name = data.get("handler_name", node.handler_name if node else None)
    config = data["config"] if "config" in data else (node.config if node else {})
    try:
        config = handlers.validate_node(node_type, handler_name, config, automation.project)
    except handlers.HandlerError as exc:
        raise AutomationError(str(exc)) from None
    name = str(data.get("name", node.name if node else "") or "").strip()
    if not name:
        raise AutomationError("Le nom du nœud est obligatoire.")
    return node_type, handler_name, config, name[:255]


def _after_graph_change(automation, user):
    """Un graphe modifié est revérifié ; s'il n'est plus valable, l'automatisation est désactivée."""
    if automation.is_enabled:
        try:
            check_graph(automation)
        except AutomationError:
            set_status(automation, user, False)


def create_node(automation, user, data) -> AutomationNode:
    if automation.nodes.count() >= MAX_NODES:
        raise AutomationError(f"Une automatisation compte au plus {MAX_NODES} nœuds.")
    node_type, handler_name, config, name = _node_fields(automation, data)
    node = AutomationNode.objects.create(
        automation=automation,
        node_type=node_type,
        handler_name=handler_name,
        config=config,
        name=name,
        is_enabled=bool(data.get("is_enabled", True)),
        created_by=user,
    )
    _log(automation, user, "node.created", node_type, "", handler_name)
    return node


def update_node(node, user, data) -> AutomationNode:
    node_type, handler_name, config, name = _node_fields(node.automation, data, node)
    old = node.handler_name
    node.node_type, node.handler_name, node.config, node.name = node_type, handler_name, config, name
    if "is_enabled" in data:
        node.is_enabled = bool(data["is_enabled"])
    node.save()
    _log(node.automation, user, "node.updated", node_type, old, handler_name)
    _after_graph_change(node.automation, user)
    return node


def delete_node(node, user):
    automation = node.automation
    _log(automation, user, "node.deleted", node.node_type, node.handler_name, "")
    node.delete()
    _after_graph_change(automation, user)


def regenerate_secret(node, user) -> str:
    if node.handler_name != "webhook_received":
        raise AutomationError("Seul un déclencheur « webhook_received » a un secret.")
    node.webhook_secret = secrets.token_hex(24)
    node.save(update_fields=["webhook_secret", "updated_at"])
    _log(node.automation, user, "node.secret_regenerated", "webhook_secret")
    return node.webhook_secret


def _node_of(automation, node_id, field):
    node = automation.nodes.filter(id=handlers._uuid(node_id, field)).first() if node_id else None
    if node is None:
        raise AutomationError(f"« {field} » : nœud introuvable dans cette automatisation.")
    return node


def _edge_fields(automation, data, edge=None):
    source = _node_of(automation, data.get("source_node_id", edge.source_node_id if edge else None), "source_node_id")
    target = _node_of(automation, data.get("target_node_id", edge.target_node_id if edge else None), "target_node_id")
    if source.id == target.id:
        raise AutomationError("Un lien doit relier deux nœuds différents.")
    if target.node_type == "trigger":
        raise AutomationError("Un déclencheur ne peut pas être la cible d'un lien.")
    try:
        order = int(data.get("execution_order", edge.execution_order if edge else 0) or 0)
    except (TypeError, ValueError):
        raise AutomationError("« execution_order » doit être un nombre entier.") from None
    return source, target, order


def create_edge(automation, user, data) -> AutomationEdge:
    source, target, order = _edge_fields(automation, data)
    if automation.edges.filter(source_node=source, target_node=target).exists():
        raise AutomationError("Ces deux nœuds sont déjà reliés.")
    edge = AutomationEdge.objects.create(
        automation=automation, source_node=source, target_node=target, execution_order=order, created_by=user
    )
    _log(automation, user, "edge.created", "", "", f"{source.name} → {target.name}")
    return edge


def update_edge(edge, user, data) -> AutomationEdge:
    source, target, order = _edge_fields(edge.automation, data, edge)
    edge.source_node, edge.target_node, edge.execution_order = source, target, order
    edge.save()
    _log(edge.automation, user, "edge.updated", "", "", f"{source.name} → {target.name}")
    _after_graph_change(edge.automation, user)
    return edge


def delete_edge(edge, user):
    automation = edge.automation
    _log(automation, user, "edge.deleted")
    edge.delete()
    _after_graph_change(automation, user)


# --- Règles de l'écran (graphe linéaire) ---------------------------------------------------


def _parse_rule(raw) -> dict:
    import json

    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raise AutomationError(
                "« rule » doit être un objet JSON {trigger, conditions, actions} (voir le catalogue)."
            ) from None
    if not isinstance(raw, dict):
        raise AutomationError("« rule » doit être un objet JSON {trigger, conditions, actions} (voir le catalogue).")
    return {key: raw[key] for key in ("trigger", "conditions", "actions") if key in raw}


def to_rule(automation) -> dict:
    """Règle « quand / si / alors » ; `editable` faux si le graphe a été construit autrement (API)."""
    nodes = list(automation.nodes.all())
    edges = list(automation.edges.all())
    data = automation_data(automation)
    data["project_id"] = str(automation.project_id) if automation.project_id else None
    triggers = [n for n in nodes if n.node_type == "trigger"]
    conditions = [n for n in nodes if n.node_type == "condition"]
    actions_by_id = {n.id: n for n in nodes if n.node_type == "action"}
    rule = {"trigger": None, "conditions": None, "actions": [], "editable": False}
    if len(triggers) == 1 and len(conditions) <= 1:
        nexts = {}
        for edge in edges:
            nexts.setdefault(edge.source_node_id, []).append(edge.target_node_id)
        if all(len(v) == 1 for v in nexts.values()):
            chain, current, seen = [], triggers[0].id, set()
            while current in nexts and current not in seen:
                seen.add(current)
                current = nexts[current][0]
                chain.append(current)
            by_id = {n.id: n for n in nodes}
            ordered = [by_id[i] for i in chain if i in by_id]
            if len(ordered) == len(nodes) - 1:
                cond = [n for n in ordered if n.node_type == "condition"]
                acts = [n for n in ordered if n.node_type == "action"]
                if not cond or ordered[0].node_type == "condition":
                    rule = {
                        "trigger": {"handler_name": triggers[0].handler_name, "config": triggers[0].config},
                        "conditions": cond[0].config if cond else None,
                        "actions": [{"handler_name": a.handler_name, "config": a.config} for a in acts],
                        "editable": True,
                    }
    if not rule["editable"]:
        rule["actions"] = [{"handler_name": a.handler_name, "config": a.config} for a in actions_by_id.values()]
    data.update(rule)
    return data


@transaction.atomic
def save_rule(workspace, project, user, data, automation=None) -> Automation:
    """Crée ou remplace une règle : déclencheur, conditions facultatives, actions dans l'ordre.

    `rule` (facultatif) : la règle en texte JSON {trigger, conditions, actions}, comme l'envoie le MCP.
    """
    if "rule" in data:
        data = {**{k: v for k, v in data.items() if k != "rule"}, **_parse_rule(data["rule"])}
    trigger = data.get("trigger") or {}
    actions = data.get("actions") or []
    conditions = data.get("conditions")
    if not isinstance(trigger, dict) or not trigger.get("handler_name"):
        raise AutomationError("Choisissez un déclencheur (« quand »).")
    if not isinstance(actions, list) or not actions:
        raise AutomationError("Ajoutez au moins une action (« alors »).")
    if len(actions) > 10:
        raise AutomationError("Une règle compte au plus 10 actions.")
    if automation is None:
        automation = create_automation(workspace, project, user, data)
    else:
        update_automation(automation, user, {k: data[k] for k in ("name", "description") if k in data})
    labels = {**{k: v[0] for k, v in handlers.TRIGGERS.items()}, **{k: v[0] for k, v in handlers.ACTIONS.items()}}
    specs = [("trigger", trigger.get("handler_name"), trigger.get("config"))]
    if conditions:
        specs.append(("condition", "work_item_matches", conditions))
    specs += [("action", (a or {}).get("handler_name"), (a or {}).get("config")) for a in actions]
    cleaned = []
    for index, (node_type, handler_name, config) in enumerate(specs):
        try:
            cleaned.append((node_type, handler_name, handlers.validate_node(node_type, handler_name, config, project)))
        except handlers.HandlerError as exc:
            where = "Déclencheur" if index == 0 else ("Conditions" if node_type == "condition" else "Action")
            raise AutomationError(f"{where} : {exc}") from None
    automation.edges.all().delete()
    automation.nodes.all().delete()
    previous = None
    for order, (node_type, handler_name, config) in enumerate(cleaned):
        node = AutomationNode.objects.create(
            automation=automation,
            node_type=node_type,
            handler_name=handler_name,
            name=labels.get(handler_name, "Conditions"),
            config=config,
            created_by=user,
        )
        if previous is not None:
            AutomationEdge.objects.create(
                automation=automation, source_node=previous, target_node=node, execution_order=order, created_by=user
            )
        previous = node
    _log(automation, user, "rule.saved", "", "", f"{len(cleaned)} nœuds")
    if "is_enabled" in data:
        set_status(automation, user, bool(data["is_enabled"]))
    elif automation.is_enabled:
        check_graph(automation)
    return automation
