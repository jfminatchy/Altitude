# SPDX-License-Identifier: AGPL-3.0-only
"""Données de démonstration du lot 2 (captures du guide). Appelé par plane_plus.seed_demo.

run(user, workspace, projects) est idempotent : relancé, il ne crée rien en double.
Renvoie les identifiants utiles au scénario de captures (docs/plane-plus/scenarios/lot-2.py).
"""

from datetime import datetime, time, timedelta

import pytz

from . import recurrence, services
from .models import Recurrence, Template

BUG_REPORT = {
    "name": "Anomalie : ",
    "description_html": (
        "<h3>Ce qui se passe</h3><p></p><h3>Ce qui devrait se passer</h3><p></p>"
        "<h3>Étapes pour reproduire</h3><ol><li><p></p></li></ol>"
    ),
    "priority": "high",
    "state": "À faire",
    "sub_work_items": [
        {"name": "Reproduire l'anomalie", "priority": "high"},
        {"name": "Corriger et ajouter un test"},
        {"name": "Vérifier en recette"},
    ],
}

FEATURE = {
    "name": "Fonctionnalité : ",
    "description_html": "<h3>Besoin</h3><p></p><h3>Critères d'acceptation</h3><ul><li><p></p></li></ul>",
    "priority": "medium",
    "state": "Backlog",
}

MEETING_PAGE = {
    "description_html": (
        "<h2>Participants</h2><ul><li><p></p></li></ul><h2>Ordre du jour</h2><ol><li><p></p></li></ol>"
        '<h2>Décisions</h2><p></p><h2>Actions</h2><ul data-type="taskList"><li data-type="taskItem" '
        'data-checked="false"><p></p></li></ul>'
    ),
}

CLIENT_PROJECT = {
    "cycle_view": True,
    "module_view": True,
    "page_view": True,
    "intake_view": True,
    "issue_views_view": True,
    "timezone": "America/Guadeloupe",
    "states": [
        {"name": "À qualifier", "group": "backlog", "color": "#94a3b8", "default": True},
        {"name": "Planifié", "group": "unstarted", "color": "#3b82f6"},
        {"name": "En réalisation", "group": "started", "color": "#f59e0b"},
        {"name": "En recette", "group": "started", "color": "#a855f7"},
        {"name": "Livré", "group": "completed", "color": "#22c55e"},
        {"name": "Abandonné", "group": "cancelled", "color": "#ef4444"},
    ],
    "labels": [
        {"name": "Demande client", "color": "#0ea5e9"},
        {"name": "Anomalie", "color": "#ef4444"},
        {"name": "Évolution", "color": "#22c55e"},
    ],
    "modules": [{"name": "Cadrage"}, {"name": "Réalisation"}, {"name": "Mise en production"}],
    "work_items": [
        {"name": "Réunion de lancement", "state": "Planifié", "priority": "high"},
        {"name": "Recueillir les besoins", "state": "À qualifier", "labels": ["Demande client"]},
        {"name": "Préparer l'environnement de recette", "state": "À qualifier"},
    ],
    "pages": [{"name": "Fiche projet", "description_html": "<h2>Contexte</h2><p></p><h2>Contacts</h2><p></p>"}],
}


def _template(workspace, project, template_type, name, data, user, summary=""):
    template = Template.objects.filter(
        workspace=workspace, project=project, template_type=template_type, name=name
    ).first()
    return template or services.create_template(
        workspace, project, template_type, {"name": name, "short_description": summary, "template_data": data}, user
    )


def run(user, workspace, projects):
    app = projects[0]
    bug = _template(workspace, app, "work_item", "Rapport d'anomalie", BUG_REPORT, user, "Anomalie avec ses 3 étapes")
    feature = _template(workspace, app, "work_item", "Nouvelle fonctionnalité", FEATURE, user, "Besoin et critères")
    review = _template(
        workspace,
        None,
        "work_item",
        "Revue de code",
        {"name": "Revue de code : ", "priority": "medium", "description_html": "<p>Lien de la demande de fusion :</p>"},
        user,
        "Commun à tous les projets",
    )
    meeting = _template(
        workspace, app, "page", "Compte rendu de réunion", MEETING_PAGE, user, "Participants, décisions"
    )
    scoping = _template(
        workspace,
        None,
        "page",
        "Note de cadrage",
        {"description_html": "<h2>Objectif</h2><p></p><h2>Périmètre</h2><p></p><h2>Risques</h2><p></p>"},
        user,
        "Pour tous les projets",
    )
    client = _template(
        workspace, None, "project", "Projet client", CLIENT_PROJECT, user, "Pour démarrer un projet client"
    )

    # Tâches récurrentes : un point hebdomadaire et une vérification quotidienne avec trois jours d'historique.
    today = services.project_today(app)
    weekly = Recurrence.objects.filter(project=app, template_data__name="Revue hebdomadaire {date}").first()
    if weekly is None:
        weekly = recurrence.save_recurrence(
            Recurrence(
                project=app,
                workspace=workspace,
                frequency=Recurrence.WEEKLY,
                weekdays=[0],
                start_date=today + timedelta(days=(7 - today.weekday()) % 7 or 7),
                due_in_days=2,
                template_data={"name": "Revue hebdomadaire {date}", "priority": "medium", "state": "À faire"},
            ),
            user,
        )
    daily = Recurrence.objects.filter(project=app, template_data__name="Vérifier les sauvegardes").first()
    if daily is None:
        daily = recurrence.save_recurrence(
            Recurrence(
                project=app,
                workspace=workspace,
                template=None,
                frequency=Recurrence.DAILY,
                start_date=today - timedelta(days=3),
                template_data={"name": "Vérifier les sauvegardes", "priority": "high", "state": "À faire"},
            ),
            user,
        )
        Recurrence.objects.filter(id=daily.id).update(next_date=today - timedelta(days=3))
        tz = pytz.timezone(app.timezone or "UTC")
        for offset in range(3, -1, -1):
            moment = tz.localize(datetime.combine(today - timedelta(days=offset), time(8, 0)))
            recurrence.process(daily.id, now=moment)
        daily.refresh_from_db()

    last = daily.occurrences.filter(issue__isnull=False).select_related("issue").order_by("-date").first()
    return {
        "templates_workspace_slug": workspace.slug,
        "templates_project_id": str(app.id),
        "templates_work_item_template_ids": [str(bug.id), str(feature.id), str(review.id)],
        "templates_bug_template_id": str(bug.id),
        "templates_page_template_ids": [str(meeting.id), str(scoping.id)],
        "templates_project_template_id": str(client.id),
        "templates_recurrence_ids": [str(weekly.id), str(daily.id)],
        "templates_issue_identifier": f"{app.identifier}-{last.issue.sequence_id}" if last else None,
    }
