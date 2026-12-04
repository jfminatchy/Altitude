# SPDX-License-Identifier: AGPL-3.0-only
"""Tâches récurrentes (1.18) : un modèle de tâche + un calendrier.

Règles :
- une occurrence est due quand sa date (dans le fuseau du projet) est arrivée ;
- jamais deux tâches pour la même occurrence : verrou sur la récurrence pendant le
  traitement et contrainte d'unicité (récurrence, date) en base ;
- rattrapage : si plusieurs occurrences sont dues d'un coup (serveur arrêté quelques jours),
  seule la plus récente crée une tâche ; les autres sont notées « sautées ».
"""

import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from plane.db.models import ProjectMember

from . import schedule, services
from .models import Recurrence, RecurrenceOccurrence, Template

logger = logging.getLogger("plane.plus.templates")

RULE_FIELDS = (
    "frequency",
    "interval",
    "weekdays",
    "month_day",
    "start_date",
    "end_date",
    "occurrence_limit",
    "due_in_days",
)


class RecurrenceError(services.TemplateError):
    """Refus métier sur une récurrence."""


def validate_rule(rule):
    """Contrôles de cohérence du calendrier (les bornes simples sont dans le sérialiseur)."""
    frequency = rule.get("frequency")
    if frequency not in (schedule.DAILY, schedule.WEEKLY, schedule.MONTHLY):
        raise RecurrenceError("Fréquence inconnue : daily, weekly ou monthly.")
    if not rule.get("start_date"):
        raise RecurrenceError("La date de début est obligatoire.")
    if rule.get("end_date") and rule["end_date"] < rule["start_date"]:
        raise RecurrenceError("La date de fin doit être postérieure à la date de début.")
    if frequency == schedule.WEEKLY:
        days = rule.get("weekdays") or []
        if not days:
            raise RecurrenceError("Choisissez au moins un jour de la semaine.")
        if any(not isinstance(d, int) or not 0 <= d <= 6 for d in days):
            raise RecurrenceError("Les jours de la semaine vont de 0 (lundi) à 6 (dimanche).")
    if frequency == schedule.MONTHLY and not rule.get("month_day"):
        raise RecurrenceError("Choisissez le jour du mois.")


def compute_next_date(recurrence, today):
    """Prochaine occurrence non encore traitée, à partir d'aujourd'hui ou de la dernière traitée."""
    last = recurrence.occurrences.order_by("-date").values_list("date", flat=True).first()
    from_date = max(today, last + timedelta(days=1)) if last else today
    return schedule.next_date(recurrence, from_date, recurrence.occurrences_count)


def save_recurrence(recurrence, user):
    """Enregistre une récurrence créée ou modifiée et recalcule sa prochaine date."""
    validate_rule({key: getattr(recurrence, key) for key in RULE_FIELDS})
    recurrence.template_data = services.normalize_template_data(Template.WORK_ITEM, recurrence.template_data)
    if not (recurrence.template_data.get("name") or "").strip():
        raise RecurrenceError("Le titre de la tâche est obligatoire.")
    recurrence.owner = user
    recurrence.workspace_id = recurrence.project.workspace_id
    today = services.project_today(recurrence.project)
    recurrence.next_date = (
        compute_next_date(recurrence, today) if recurrence.pk else schedule.next_date(recurrence, today)
    )
    recurrence.save()
    return recurrence


def occurrence_name(recurrence, day):
    """Titre de la tâche : {date} est remplacé par la date de l'occurrence (jj/mm/aaaa)."""
    name = (recurrence.template_data or {}).get("name") or ""
    return name.replace("{date}", day.strftime("%d/%m/%Y"))


def process(recurrence_id, now=None):
    """Traite une récurrence : crée la tâche de l'occurrence due, s'il y en a une.

    Renvoie l'occurrence créée ou None. Sûr en cas d'appels concurrents (verrou de ligne).
    """
    now = now or timezone.now()
    with transaction.atomic():
        recurrence = (
            Recurrence.objects.select_for_update(of=("self",))
            .select_related("project", "owner")
            .filter(id=recurrence_id, is_active=True, project__archived_at__isnull=True)
            .first()
        )
        if recurrence is None or recurrence.next_date is None:
            return None
        today = services.project_today(recurrence.project, now)
        if recurrence.next_date > today:
            return None
        owner_is_member = (
            recurrence.owner_id is not None
            and ProjectMember.objects.filter(
                project_id=recurrence.project_id,
                member_id=recurrence.owner_id,
                is_active=True,
                role__gte=services.ROLE_MEMBER,
            ).exists()
        )
        if not owner_is_member:
            # Jamais de tâche au nom de quelqu'un qui a quitté le projet : la récurrence attend
            # qu'un membre la réenregistre (elle devient alors son auteur).
            logger.warning("Récurrence %s : son auteur n'est plus membre du projet, mise en pause", recurrence.id)
            recurrence.is_active = False
            recurrence.save(update_fields=["is_active", "updated_at"])
            return None

        due = []
        current = recurrence.next_date
        while current is not None and current <= today:
            due.append(current)
            current = schedule.next_date(recurrence, current + timedelta(days=1), recurrence.occurrences_count)
        for skipped in due[:-1]:
            RecurrenceOccurrence.objects.get_or_create(
                recurrence=recurrence, date=skipped, defaults={"status": RecurrenceOccurrence.SKIPPED}
            )

        occurrence = None
        day = due[-1] if due else None
        if day and not RecurrenceOccurrence.objects.filter(recurrence=recurrence, date=day).exists():
            target = day + timedelta(days=recurrence.due_in_days) if recurrence.due_in_days is not None else None
            issue = services.create_work_item(
                recurrence.project,
                recurrence.template_data,
                recurrence.owner,
                name=occurrence_name(recurrence, day),
                start_date=day,
                target_date=target,
            )
            occurrence = RecurrenceOccurrence.objects.create(recurrence=recurrence, date=day, issue=issue)
            recurrence.occurrences_count += 1

        recurrence.next_date = compute_next_date(recurrence, today + timedelta(days=1))
        recurrence.save(update_fields=["next_date", "occurrences_count", "updated_at"])
        return occurrence


def run_all(now=None):
    """Toutes les récurrences dues. Une erreur sur l'une n'empêche pas de traiter les autres."""
    now = now or timezone.now()
    # Le jour peut être déjà commencé dans le fuseau le plus avancé (UTC+14).
    horizon = (now + timedelta(hours=14)).date()
    ids = Recurrence.objects.filter(
        is_active=True, next_date__isnull=False, next_date__lte=horizon, project__archived_at__isnull=True
    ).values_list("id", flat=True)
    created = 0
    for recurrence_id in ids:
        try:
            if process(recurrence_id, now) is not None:
                created += 1
        except Exception:  # noqa: BLE001 — on journalise et on passe à la suivante
            logger.exception("Récurrence %s : création impossible", recurrence_id)
    return {"created": created}
