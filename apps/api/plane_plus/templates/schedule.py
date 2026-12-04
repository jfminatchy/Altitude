# SPDX-License-Identifier: AGPL-3.0-only
"""Calendrier des tâches récurrentes (1.18) : fonctions pures, sans base de données.

Une règle est un objet (ou dict) avec frequency, interval, weekdays, month_day,
start_date, end_date. Les dates sont des `date` (jour dans le fuseau du projet).
"""

import calendar
from datetime import date, timedelta

DAILY, WEEKLY, MONTHLY = "daily", "weekly", "monthly"
WEEKDAY_NAMES = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")


def _get(rule, key, default=None):
    if isinstance(rule, dict):
        return rule.get(key, default)
    return getattr(rule, key, default)


def _month_date(year, month, day):
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def _add_months(year, month, months):
    index = year * 12 + (month - 1) + months
    return index // 12, index % 12 + 1


def iter_dates(rule, from_date=None):
    """Dates d'occurrence dans l'ordre, à partir de from_date (incluse), sans tenir compte de la fin."""
    start = _get(rule, "start_date")
    interval = max(1, int(_get(rule, "interval") or 1))
    frequency = _get(rule, "frequency")
    lower = max(start, from_date) if from_date else start

    if frequency == DAILY:
        offset = (lower - start).days
        steps = -(-offset // interval)  # arrondi supérieur
        current = start + timedelta(days=steps * interval)
        while True:
            yield current
            current += timedelta(days=interval)

    elif frequency == WEEKLY:
        days = sorted({int(d) for d in (_get(rule, "weekdays") or [start.weekday()])})
        first_monday = start - timedelta(days=start.weekday())
        week = max(0, (lower - first_monday).days // 7)
        week -= week % interval
        while True:
            monday = first_monday + timedelta(weeks=week)
            for day in days:
                current = monday + timedelta(days=day)
                if current >= lower:
                    yield current
            week += interval

    elif frequency == MONTHLY:
        day = int(_get(rule, "month_day") or start.day)
        months = (lower.year - start.year) * 12 + lower.month - start.month
        months = max(0, months - months % interval)
        while True:
            year, month = _add_months(start.year, start.month, months)
            current = _month_date(year, month, day)
            if current >= lower:
                yield current
            months += interval

    else:
        raise ValueError(f"Fréquence inconnue : {frequency}")


def next_date(rule, from_date, already_created=0):
    """Prochaine occurrence à partir de from_date (incluse), ou None si la récurrence est finie."""
    limit = _get(rule, "occurrence_limit")
    if limit is not None and already_created >= limit:
        return None
    current = next(iter_dates(rule, from_date))
    end = _get(rule, "end_date")
    return None if end and current > end else current


def upcoming(rule, from_date, count=5, already_created=0):
    """Les `count` prochaines dates (pour l'aperçu dans l'interface et l'API)."""
    limit = _get(rule, "occurrence_limit")
    remaining = count if limit is None else max(0, min(count, limit - already_created))
    end = _get(rule, "end_date")
    result = []
    if remaining == 0:
        return result
    for current in iter_dates(rule, from_date):
        if end and current > end:
            break
        result.append(current)
        if len(result) >= remaining:
            break
    return result


def describe(rule):
    """Résumé lisible en français : « Toutes les 2 semaines, le lundi et le jeudi »."""
    frequency = _get(rule, "frequency")
    interval = max(1, int(_get(rule, "interval") or 1))
    if frequency == DAILY:
        text = "Tous les jours" if interval == 1 else f"Tous les {interval} jours"
    elif frequency == WEEKLY:
        days = sorted({int(d) for d in (_get(rule, "weekdays") or [])})
        names = [WEEKDAY_NAMES[d] for d in days]
        joined = " et ".join([", ".join(names[:-1]), names[-1]]) if len(names) > 1 else "".join(names)
        text = "Toutes les semaines" if interval == 1 else f"Toutes les {interval} semaines"
        if joined:
            text += f", le {joined}"
    elif frequency == MONTHLY:
        day = _get(rule, "month_day") or _get(rule, "start_date").day
        text = "Tous les mois" if interval == 1 else f"Tous les {interval} mois"
        text += f", le {day}" + (" (ou le dernier jour du mois)" if int(day) > 28 else "")
    else:
        return ""
    end = _get(rule, "end_date")
    limit = _get(rule, "occurrence_limit")
    if end:
        text += f", jusqu'au {end.strftime('%d/%m/%Y')}"
    if limit:
        text += f", {limit} fois au plus"
    return text
