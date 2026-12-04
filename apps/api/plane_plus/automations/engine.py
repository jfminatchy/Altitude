# SPDX-License-Identifier: AGPL-3.0-only
"""Exécution des automatisations, abonnée au flux d'événements (plane_plus.events).

Un événement arrive dans la tâche Celery du flux -> `handle(event)` : pour chaque automatisation active
du projet (ou de l'espace) dont un déclencheur correspond, on parcourt le graphe depuis ce déclencheur
(liens triés par execution_order) : une condition fausse arrête sa branche, une action s'exécute puis
passe la main à ses successeurs. Tout est tracé (AutomationRun + AutomationActivity).

Protection contre les boucles :
- les modifications faites par une automatisation produisent des événements qui portent la chaîne des
  automatisations en cours (metadata.automation.chain) : une automatisation ne se redéclenche jamais
  sur ses propres effets, et la chaîne s'arrête à MAX_DEPTH automatisations ;
- en dernier recours, une automatisation ne s'exécute pas plus de RATE_LIMIT fois par minute sur la
  même tâche (cas des effets relus de façon asynchrone, comme les responsables et les libellés).
"""

import logging
from collections import deque
from datetime import timedelta

from django.db.models import F, Q
from django.utils import timezone

from plane_plus.events import flow
from plane_plus.events.bots import get_bot
from plane_plus.events.services import event_label

from . import handlers
from .models import Automation, AutomationActivity, AutomationRun

logger = logging.getLogger("plane.plus.automations")

MAX_DEPTH = 3
RATE_LIMIT = 5
RATE_WINDOW = timedelta(minutes=1)


def active_automations(workspace_id, project_id):
    qs = Automation.objects.filter(workspace_id=workspace_id, is_enabled=True, status="published")
    candidates = []
    for automation in qs.filter(Q(project_id=project_id) | Q(project__isnull=True)):
        if automation.project_id is None and automation.project_ids and str(project_id) not in automation.project_ids:
            continue
        candidates.append(automation)
    return candidates


def wants(event) -> bool:
    if event.project_id is None or event.event_name not in handlers.TRIGGER_EVENTS:
        return False
    return (
        Automation.objects.filter(workspace_id=event.workspace_id, is_enabled=True, status="published")
        .filter(Q(project_id=event.project_id) | Q(project__isnull=True))
        .exists()
    )


def handle(event) -> list:
    runs = []
    for automation in active_automations(event.workspace_id, event.project_id):
        try:
            run = run_automation(automation, event)
        except Exception:
            logger.exception("Automatisation %s sur l'événement %s", automation.id, event.id)
            continue
        if run is not None:
            runs.append(run)
    return runs


def work_item_id(event):
    if event.target_type == "work_item" and event.target_id:
        return event.target_id
    return (event.metadata or {}).get("work_item_id")


def _step(run, verb, *, node=None, edge=None, field="", old="", new="", actor=None):
    return AutomationActivity.objects.create(
        automation_id=run.automation_id,
        run=run,
        node=node,
        edge=edge,
        actor=actor,
        verb=verb,
        field=field,
        old_value=str(old or "")[:2000],
        new_value=str(new or "")[:2000],
        epoch=timezone.now().timestamp(),
    )


def _finish(run, status, message=""):
    run.status = status
    run.message = message
    run.finished_at = timezone.now()
    run.save(update_fields=["status", "message", "finished_at", "actions_done"])
    return run


def _skip(automation, event, issue_id, label, message):
    run = AutomationRun.objects.create(
        automation=automation,
        event_id=event.id,
        event_name=event.event_name,
        work_item_id=issue_id,
        work_item_label=label,
        status="skipped",
        message=message,
        finished_at=timezone.now(),
    )
    _step(run, "run.skipped", new=message)
    return run


def run_automation(automation, event):
    """Exécute l'automatisation pour cet événement ; None si aucun déclencheur ne correspond."""
    nodes = {node.id: node for node in automation.nodes.filter(is_enabled=True)}
    triggers = [n for n in nodes.values() if n.node_type == "trigger" and handlers.trigger_matches(n, event)]
    if not triggers:
        return None
    issue_id = work_item_id(event)
    if not issue_id:
        return None
    label = (
        event.target_display_name if event.target_type == "work_item" else (event.metadata or {}).get("identifier", "")
    )
    chain = [str(i) for i in ((event.metadata or {}).get("automation") or {}).get("chain") or []]
    if str(automation.id) in chain:
        return None  # ses propres effets : on ne trace rien, c'est le cas normal
    if len(chain) >= MAX_DEPTH:
        return _skip(
            automation,
            event,
            issue_id,
            label,
            f"Chaîne de {len(chain)} automatisations : arrêt pour éviter une boucle.",
        )
    recent = AutomationRun.objects.filter(
        automation=automation, work_item_id=issue_id, started_at__gte=timezone.now() - RATE_WINDOW
    ).exclude(status="skipped")
    if recent.count() >= RATE_LIMIT:
        return _skip(
            automation,
            event,
            issue_id,
            label,
            f"Déjà {RATE_LIMIT} exécutions en une minute sur cette tâche : arrêt pour éviter une boucle.",
        )

    project = automation.project or event.project
    from plane_plus.bulk import services as bulk

    issue = bulk._load(project, issue_id) if project is not None else None
    run = AutomationRun.objects.create(
        automation=automation,
        event_id=event.id,
        event_name=event.event_name,
        work_item_id=issue_id,
        work_item_label=label,
        depth=len(chain) + 1,
    )
    _step(run, "run.started", field="event", new=event.event_name)
    if issue is None:
        return _finish(run, "skipped", "Tâche introuvable (supprimée ou archivée).")

    bot = get_bot(automation.workspace, "automation")
    context = {
        "id": str(automation.id),
        "run_id": str(run.id),
        "chain": [*chain, str(automation.id)],
        "depth": len(chain) + 1,
    }
    info = {
        "event_name": event.event_name,
        "event_label": event_label(event.event_name),
        "actor_name": event.actor_display_name,
        "automation_id": str(automation.id),
        "automation_name": automation.name,
    }
    errors = []
    now = timezone.now()
    edges = list(automation.edges.all())
    outgoing = {}
    for edge in edges:
        outgoing.setdefault(edge.source_node_id, []).append(edge)

    try:
        from crum import impersonate
    except ImportError:  # pragma: no cover
        impersonate = None

    with flow.acting(bot, automation=context):
        guard = impersonate(bot) if impersonate else _null()
        with guard:
            for trigger in triggers:
                trigger.last_triggered_at = now
                trigger.save(update_fields=["last_triggered_at"])
                _step(run, "trigger.matched", node=trigger, field=trigger.handler_name)
                queue = deque((edge, trigger) for edge in outgoing.get(trigger.id, []))
                visited = {trigger.id}
                while queue:
                    edge, _source = queue.popleft()
                    node = nodes.get(edge.target_node_id)
                    if node is None or node.id in visited:
                        continue
                    visited.add(node.id)
                    if node.node_type == "condition":
                        issue = bulk._load(project, issue_id) or issue
                        if not handlers.condition_holds(node, issue):
                            _step(run, "condition.failed", node=node, edge=edge)
                            continue
                        _step(run, "condition.passed", node=node, edge=edge)
                    elif node.node_type == "action":
                        issue = bulk._load(project, issue_id)
                        if issue is None:
                            errors.append("Tâche disparue pendant l'exécution.")
                            break
                        try:
                            result = handlers.execute_action(node, issue, bot, info)
                        except handlers.HandlerError as exc:
                            errors.append(f"{node.name} : {exc}")
                            _step(run, "action.failed", node=node, edge=edge, field=node.handler_name, new=str(exc))
                            continue
                        except Exception as exc:  # erreur inattendue : tracée, la suite continue
                            logger.exception("Action %s", node.id)
                            errors.append(f"{node.name} : erreur inattendue ({exc.__class__.__name__}).")
                            _step(run, "action.failed", node=node, edge=edge, field=node.handler_name, new="erreur")
                            continue
                        run.actions_done += 1
                        _step(run, "action.executed", node=node, edge=edge, field=node.handler_name, new=result)
                    queue.extend((next_edge, node) for next_edge in outgoing.get(node.id, []))

    Automation.objects.filter(pk=automation.pk).update(run_count=F("run_count") + 1, last_run_at=now)
    if errors:
        return _finish(run, "failed", " ; ".join(errors))
    message = f"{run.actions_done} action(s) exécutée(s)." if run.actions_done else "Conditions non remplies."
    return _finish(run, "succeeded", message)


class _null:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def register():
    flow.register_consumer("automations", handle, wants)
