# SPDX-License-Identifier: AGPL-3.0-only
"""Flux d'événements : écriture d'un événement normalisé, contexte de l'auteur, abonnés.

    from plane_plus.events.flow import emit, register_consumer

- `emit(...)` enregistre un événement (même transaction que l'action : une action annulée ne laisse pas
  de trace) puis, après validation, le confie à la tâche Celery `dispatch_event` si un abonné le veut.
- `register_consumer(name, handle, wants)` : un abonné (automatisations, GitHub…) reçoit les événements
  dont `wants(event)` dit qu'ils l'intéressent. `wants` doit être rapide : il est appelé dans la requête.
- `acting(user, automation=...)` : pendant le bloc, les événements produits sont attribués à `user`
  (un robot) et portent la chaîne des automatisations en cours (protection contre les boucles).

Aucune erreur du flux ne doit empêcher l'action de Plane : tout est protégé et journalisé.
"""

import contextvars
import ipaddress
import json
import logging
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Callable

from django.core.serializers.json import DjangoJSONEncoder
from django.db import IntegrityError, transaction

logger = logging.getLogger("plane.plus.events")

# Réglé à True par les tests : l'abonné est appelé tout de suite, sans Celery ni on_commit.
SYNC_DISPATCH = False

_acting = contextvars.ContextVar("plus_events_acting", default=None)
_muted = contextvars.ContextVar("plus_events_muted", default=False)


@dataclass(frozen=True)
class Consumer:
    name: str
    handle: Callable[[Any], None]
    wants: Callable[[Any], bool]


_CONSUMERS: dict[str, Consumer] = {}


def register_consumer(name: str, handle, wants=None) -> None:
    """Idempotent : ready() peut être rappelé."""
    _CONSUMERS[name] = Consumer(name, handle, wants or (lambda event: True))


def consumers() -> list[Consumer]:
    return list(_CONSUMERS.values())


@contextmanager
def acting(user=None, *, automation: dict | None = None, source: str = "system"):
    """Attribue les événements du bloc à `user` ; `automation` : {"id", "run_id", "chain", "depth"}."""
    token = _acting.set({"user": user, "automation": automation, "source": source})
    try:
        yield
    finally:
        _acting.reset(token)


@contextmanager
def muted():
    """Aucun événement pendant le bloc (données de démonstration, migrations de données)."""
    token = _muted.set(True)
    try:
        yield
    finally:
        _muted.reset(token)


def current_automation() -> dict | None:
    ctx = _acting.get()
    return ctx["automation"] if ctx else None


def jsonable(value):
    """Valeur enregistrable en JSON (UUID, dates, Decimal deviennent du texte)."""
    if value is None:
        return None
    return json.loads(json.dumps(value, cls=DjangoJSONEncoder))


def _request():
    try:
        from crum import get_current_request

        return get_current_request()
    except Exception:  # crum absent ou hors requête
        return None


def _client_ip(request):
    raw = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip() or request.META.get("REMOTE_ADDR")
    try:
        return str(ipaddress.ip_address(raw)) if raw else None
    except ValueError:
        return None


def _is_api_call(request) -> bool:
    path = getattr(request, "path", "") or ""
    return bool(request.headers.get("X-Api-Key")) or path.startswith(("/api/v1/", "/api/v2/"))


def _authenticated(user):
    return user if user is not None and getattr(user, "is_authenticated", False) and getattr(user, "pk", None) else None


def _resolve_actor(actor, request):
    if actor is not None:
        return actor
    ctx = _acting.get()
    if ctx and ctx.get("user") is not None:
        return ctx["user"]
    if request is not None:
        user = _authenticated(getattr(request, "user", None))
        if user is not None:
            return user
    try:
        from crum import get_current_user

        return _authenticated(get_current_user())
    except Exception:
        return None


def _describe_origin(actor, request, source):
    """(actor_type, source) selon le contexte."""
    ctx = _acting.get()
    if ctx is not None:
        robot = ctx.get("automation") or actor is None or getattr(actor, "is_bot", False)
        return ("system" if robot else "user"), source or ctx.get("source") or "system"
    if actor is not None and getattr(actor, "is_bot", False):
        return "system", source or "system"
    if request is None:
        return ("user" if actor else "system"), source or "system"
    path = getattr(request, "path", "") or ""
    if _is_api_call(request):
        return ("api_token" if actor else "anonymous"), source or "api"
    if path.startswith("/auth/"):
        return ("user" if actor else "anonymous"), source or "auth"
    return ("user" if actor else "anonymous"), source or "platform"


def emit(
    *,
    workspace_id,
    event_name: str,
    category: str = "project",
    target_type: str = "",
    target_id=None,
    target_display_name: str = "",
    project_id=None,
    old_value=None,
    new_value=None,
    metadata: dict | None = None,
    actor=None,
    outcome: str = "success",
    reason: str = "",
    source: str | None = None,
    source_key: str | None = None,
):
    """Enregistre un événement et le confie aux abonnés. Renvoie l'événement, ou None (muet, doublon, erreur)."""
    if _muted.get() or workspace_id is None:
        return None
    try:
        from .models import Event

        request = _request()
        actor = _resolve_actor(actor, request)
        actor_type, source = _describe_origin(actor, request, source)
        meta = dict(metadata or {})
        automation = current_automation()
        if automation:
            meta["automation"] = jsonable(automation)
        event = Event(
            workspace_id=workspace_id,
            project_id=project_id,
            actor=actor,
            actor_type=actor_type,
            actor_display_name=(getattr(actor, "display_name", "") or "")[:255] if actor else "",
            actor_email=(getattr(actor, "email", "") or "")[:255] if actor else "",
            event_name=event_name,
            category=category,
            outcome=outcome,
            reason=reason or "",
            source=source,
            target_type=target_type,
            target_id=target_id,
            target_display_name=(target_display_name or "")[:255],
            old_value=jsonable(old_value),
            new_value=jsonable(new_value),
            metadata=jsonable(meta),
            ip_address=_client_ip(request) if request is not None else None,
            user_agent=(request.headers.get("User-Agent", "") if request is not None else "")[:512],
            source_key=source_key,
        )
        with transaction.atomic():  # point de sauvegarde : un doublon ne casse pas la transaction de Plane
            event.save()
    except IntegrityError:
        return None  # source_key déjà enregistrée
    except Exception:
        logger.exception("Événement « %s » non enregistré", event_name)
        return None
    _dispatch_later(event)
    return event


def _dispatch_later(event) -> None:
    try:
        interested = [c.name for c in consumers() if c.wants(event)]
    except Exception:
        logger.exception("Abonnés de l'événement %s", event.id)
        return
    if not interested:
        return
    if SYNC_DISPATCH:
        dispatch(event.id)
        return
    from .tasks import dispatch_event

    event_id = str(event.id)
    transaction.on_commit(lambda: dispatch_event.delay(event_id))


def dispatch(event_id) -> list[str]:
    """Remet l'événement à chaque abonné intéressé (dans le worker Celery). Renvoie les abonnés appelés."""
    from .models import Event

    event = Event.objects.filter(id=event_id).select_related("workspace").first()
    if event is None:
        return []
    called = []
    for consumer in consumers():
        try:
            if not consumer.wants(event):
                continue
            consumer.handle(event)
            called.append(consumer.name)
        except Exception:
            logger.exception("Abonné « %s » en échec sur l'événement %s", consumer.name, event.id)
    return called
