# SPDX-License-Identifier: AGPL-3.0-only
"""Règles métier du lot 1. Les vues et la tâche planifiée ne font qu'appeler ces fonctions."""

import logging
from datetime import timedelta

import pytz
from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from plane.db.models import Cycle, CycleIssue, Project
from plane.utils.cycle_transfer_issues import transfer_cycle_issues
from plane.utils.timezone_converter import convert_to_utc

from .models import CycleAutomationSettings, CycleDailySnapshot, CycleTransferLog

logger = logging.getLogger("plane.plus.cycles")

STATE_GROUPS = ("backlog", "unstarted", "started", "completed", "cancelled")
INCOMPLETE_GROUPS = ("backlog", "unstarted", "started")


class CycleActionError(Exception):
    """Action refusée : le message est renvoyé tel quel à l'utilisateur."""


# --- Requêtes -----------------------------------------------------------------


def live_cycles(project_id):
    return Cycle.objects.filter(project_id=project_id, archived_at__isnull=True)


def current_cycles(now=None):
    now = now or timezone.now()
    return Cycle.objects.filter(
        archived_at__isnull=True,
        project__archived_at__isnull=True,
        start_date__lte=now,
        end_date__gte=now,
    )


def overlaps(project_id, start, end, exclude_id=None):
    qs = live_cycles(project_id).filter(start_date__lte=end, end_date__gte=start)
    if exclude_id:
        qs = qs.exclude(id=exclude_id)
    return qs.exists()


def next_cycle(cycle, now=None):
    """Cycle qui reçoit les tâches non terminées : le prochain cycle non terminé du projet."""
    now = now or timezone.now()
    return (
        live_cycles(cycle.project_id)
        .exclude(id=cycle.id)
        .filter(start_date__isnull=False, end_date__gt=now)
        .order_by("start_date")
        .first()
    )


def cycle_issues(cycle):
    return CycleIssue.objects.filter(
        cycle_id=cycle.id,
        issue__archived_at__isnull=True,
        issue__is_draft=False,
        issue__deleted_at__isnull=True,
    )


def count_by_state_group(cycle):
    counts = dict.fromkeys(STATE_GROUPS, 0)
    for row in cycle_issues(cycle).values("issue__state__group").annotate(n=Count("id")):
        if row["issue__state__group"] in counts:
            counts[row["issue__state__group"]] = row["n"]
    return counts


def project_today(project, now=None):
    now = now or timezone.now()
    return now.astimezone(pytz.timezone(project.timezone or "UTC")).date()


# --- 1.2 Démarrage et arrêt manuels -----------------------------------------------


def start_cycle(cycle, now=None):
    """Démarre un cycle à venir maintenant ; sa date de fin ne change pas."""
    now = now or timezone.now()
    if cycle.archived_at:
        raise CycleActionError("Un cycle archivé ne peut pas être démarré.")
    if cycle.start_date and cycle.start_date <= now:
        raise CycleActionError("Ce cycle a déjà commencé.")
    if not cycle.end_date or cycle.end_date <= now:
        raise CycleActionError("Donnez d'abord au cycle une date de fin dans le futur.")
    if overlaps(cycle.project_id, now, cycle.end_date, exclude_id=cycle.id):
        raise CycleActionError("Un autre cycle du projet est en cours sur cette période : arrêtez-le d'abord.")
    cycle.start_date = now
    cycle.save(update_fields=["start_date", "updated_at"])
    return cycle


def stop_cycle(cycle, user_id, transfer_to=None, now=None):
    """Termine un cycle en cours maintenant, puis reporte ses tâches non terminées.

    Destination : `transfer_to` si donné, sinon le cycle suivant quand le report
    automatique est activé sur le projet, sinon aucun report.
    """
    now = now or timezone.now()
    if cycle.archived_at:
        raise CycleActionError("Un cycle archivé ne peut pas être arrêté.")
    if not (cycle.start_date and cycle.end_date and cycle.start_date <= now <= cycle.end_date):
        raise CycleActionError("Seul un cycle en cours peut être arrêté.")
    if transfer_to is not None:
        if transfer_to.project_id != cycle.project_id or transfer_to.id == cycle.id:
            raise CycleActionError("Le cycle de destination doit être un autre cycle du même projet.")
        if transfer_to.archived_at or (transfer_to.end_date and transfer_to.end_date <= now):
            raise CycleActionError("Le cycle de destination est terminé ou archivé.")

    with transaction.atomic():
        snapshot(cycle, now=now)
        cycle.end_date = now
        cycle.save(update_fields=["end_date", "updated_at"])

    target = transfer_to
    if target is None and auto_transfer_enabled(cycle.project_id):
        target = next_cycle(cycle, now=now)
    log = transfer(cycle, target, user_id, CycleTransferLog.MODE_STOP) if target else None
    return cycle, log


# --- 1.3 Report automatique ------------------------------------------------------


def auto_transfer_enabled(project_id):
    return CycleAutomationSettings.objects.filter(project_id=project_id, auto_transfer=True).exists()


def transfer(cycle, target, user_id, mode):
    """Reporte les tâches non terminées de `cycle` vers `target` et le note dans le journal."""
    count = cycle_issues(cycle).filter(issue__state__group__in=INCOMPLETE_GROUPS).count()
    if count:
        result = transfer_cycle_issues(
            slug=cycle.workspace.slug,
            project_id=cycle.project_id,
            cycle_id=cycle.id,
            new_cycle_id=target.id,
            request=None,  # base_host n'utilise que les réglages APP_BASE_URL / WEB_URL
            user_id=user_id,
        )
        if result.get("error"):
            raise CycleActionError(result["error"])
    log, _ = CycleTransferLog.objects.update_or_create(
        cycle=cycle, defaults={"target_cycle": target, "mode": mode, "transferred_count": count}
    )
    return log


def run_auto_transfer(settings_, now=None):
    """Reporte les cycles terminés depuis l'activation et pas encore traités."""
    now = now or timezone.now()
    if not settings_.auto_transfer or not settings_.auto_transfer_since:
        return []
    ended = (
        live_cycles(settings_.project_id)
        .filter(end_date__lt=now, end_date__gte=settings_.auto_transfer_since, plus_transfer_log__isnull=True)
        .order_by("end_date")
    )
    user_id = settings_.owner_id
    logs = []
    for cycle in ended:
        target = next_cycle(cycle, now=now)
        if target is None:
            # Rien à recevoir pour l'instant : nouvel essai à l'heure suivante.
            if not cycle_issues(cycle).filter(issue__state__group__in=INCOMPLETE_GROUPS).exists():
                logs.append(
                    CycleTransferLog.objects.create(cycle=cycle, mode=CycleTransferLog.MODE_AUTO, transferred_count=0)
                )
            continue
        logs.append(transfer(cycle, target, user_id or cycle.owned_by_id, CycleTransferLog.MODE_AUTO))
    return logs


# --- 1.4 Planification automatique ---------------------------------------------------


def cycle_name(template, number):
    return (template or "Cycle {n}").replace("{n}", str(number))


def ensure_upcoming_cycles(settings_, now=None):
    """Crée des cycles jusqu'à en avoir `upcoming_count` à venir (qui n'ont pas commencé)."""
    now = now or timezone.now()
    if not settings_.auto_schedule:
        return []
    project = Project.objects.select_related("workspace").get(id=settings_.project_id)
    owner_id = settings_.owner_id or project.created_by_id
    if owner_id is None:
        raise CycleActionError("Aucun propriétaire pour les cycles créés automatiquement.")
    tz = pytz.timezone(project.timezone or "UTC")
    today = project_today(project, now)
    cycles = live_cycles(project.id).filter(start_date__isnull=False, end_date__isnull=False)
    upcoming = cycles.filter(start_date__gt=now).count()
    last = cycles.order_by("-end_date").first()
    if last and last.end_date.astimezone(tz).date() >= today:
        next_start = last.end_date.astimezone(tz).date() + timedelta(days=1 + settings_.gap_days)
    else:
        next_start = today
    number = Cycle.all_objects.filter(project_id=project.id).count()
    created = []
    # Au plus un cycle en cours en plus des cycles à venir.
    for _ in range(settings_.upcoming_count + 1):
        if upcoming >= settings_.upcoming_count:
            break
        end = next_start + timedelta(days=settings_.cycle_duration_days - 1)
        start_utc = convert_to_utc(str(next_start), project.id, is_start_date=True)
        end_utc = convert_to_utc(str(end), project.id)
        if overlaps(project.id, start_utc, end_utc):
            break  # un cycle saisi à la main occupe déjà la période : on ne force rien
        number += 1
        cycle = Cycle.objects.create(
            name=cycle_name(settings_.name_template, number),
            project=project,
            workspace=project.workspace,
            owned_by_id=owner_id,
            start_date=start_utc,
            end_date=end_utc,
        )
        created.append(cycle)
        # Comparer les jours, pas les instants : un cycle qui commence aujourd'hui est en cours,
        # même si convert_to_utc lui donne un instant postérieur à `now`.
        if next_start > today:
            upcoming += 1
        next_start = end + timedelta(days=1 + settings_.gap_days)
    return created


# --- 1.5 Avancement ---------------------------------------------------------------------


def snapshot(cycle, now=None):
    """Enregistre (ou met à jour) le relevé du jour, dans le fuseau du projet."""
    day = project_today(cycle.project, now)
    snap, _ = CycleDailySnapshot.objects.update_or_create(cycle=cycle, date=day, defaults=count_by_state_group(cycle))
    return snap


# --- Tâche horaire --------------------------------------------------------------------


def run_all(now=None):
    """Point d'entrée de la tâche planifiée. Une erreur sur un projet n'arrête pas les autres."""
    now = now or timezone.now()
    report = {"created": 0, "transferred": 0, "snapshots": 0, "errors": 0}
    for settings_ in CycleAutomationSettings.objects.filter(project__archived_at__isnull=True).exclude(
        auto_transfer=False, auto_schedule=False
    ):
        try:
            report["transferred"] += len(run_auto_transfer(settings_, now=now))
            report["created"] += len(ensure_upcoming_cycles(settings_, now=now))
        except Exception:
            report["errors"] += 1
            logger.exception("Automatisation des cycles en échec pour le projet %s", settings_.project_id)
    # Un cycle créé ci-dessus pour aujourd'hui commence à l'instant de sa création (convert_to_utc) :
    # on relit l'heure pour qu'il ait son premier relevé dès ce passage.
    now = max(now, timezone.now())
    for cycle in current_cycles(now).select_related("project"):
        try:
            snapshot(cycle, now=now)
            report["snapshots"] += 1
        except Exception:
            report["errors"] += 1
            logger.exception("Relevé d'avancement en échec pour le cycle %s", cycle.id)
    return report
