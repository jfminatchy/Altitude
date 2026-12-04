# SPDX-License-Identifier: AGPL-3.0-only
"""Données de démonstration locales pour essayer plane-plus (jamais en production).

    docker compose -f docker-compose-local.yml -p plane-plus-dev exec api \
        python manage.py shell -c "from plane_plus.seed_demo import run; run()"

Compte : demo@plane-plus.local / DemoPlanePlus2026!  — espace « demo ».
"""

import os
from datetime import timedelta

from django.utils import timezone

from plane.db.models import (
    Cycle,
    CycleIssue,
    Issue,
    Profile,
    Project,
    ProjectMember,
    State,
    User,
    Workspace,
    WorkspaceMember,
)
from plane.license.models import Instance, InstanceAdmin

EMAIL = "demo@plane-plus.local"
PASSWORD = "DemoPlanePlus2026!"
STATES = [
    ("Backlog", "backlog"),
    ("À faire", "unstarted"),
    ("En cours", "started"),
    ("Terminé", "completed"),
    ("Annulé", "cancelled"),
]
# Couleurs des groupes d'état de Plane (packages/constants/src/state.ts).
COLORS = {
    "backlog": "#d9d9d9",
    "unstarted": "#3f76ff",
    "started": "#f59e0b",
    "completed": "#16a34a",
    "cancelled": "#dc2626",
}


def _project(workspace, user, name, identifier):
    project, _ = Project.objects.get_or_create(
        workspace=workspace,
        identifier=identifier,
        defaults={"name": name, "created_by": user, "timezone": "America/Guadeloupe"},
    )
    project.cycle_view = True
    project.module_view = True
    project.save(update_fields=["cycle_view", "module_view"])
    ProjectMember.objects.get_or_create(project=project, member=user, defaults={"role": 20, "is_active": True})
    states = {}
    for i, (label, group) in enumerate(STATES):
        states[group], _ = State.objects.get_or_create(
            project=project,
            workspace=workspace,
            group=group,
            defaults={"name": label, "default": i == 1, "sequence": i * 1000, "color": COLORS[group]},
        )
        if not states[group].color:  # couleur indispensable aux barres du Gantt
            states[group].color = COLORS[group]
            states[group].save(update_fields=["color"])
    return project, states


def _cycle(project, user, name, start_days, end_days, issues, states):
    now = timezone.now()
    cycle, created = Cycle.objects.get_or_create(
        project=project,
        name=name,
        defaults={
            "workspace": project.workspace,
            "owned_by": user,
            "start_date": now + timedelta(days=start_days),
            "end_date": now + timedelta(days=end_days),
        },
    )
    if created:
        for title, group in issues:
            issue = Issue.objects.create(name=title, project=project, workspace=project.workspace, state=states[group])
            CycleIssue.objects.create(cycle=cycle, issue=issue, project=project, workspace=project.workspace)
    return cycle


def run():
    instance = Instance.objects.first()
    instance.is_setup_done = True
    instance.is_signup_screen_visited = True
    instance.save()

    user, created = User.objects.get_or_create(
        email=EMAIL,
        defaults={"username": "demo", "first_name": "Démo", "last_name": "Plane-plus", "display_name": "demo"},
    )
    if created:
        user.set_password(PASSWORD)
        user.is_password_autoset = False
        user.save()
    InstanceAdmin.objects.get_or_create(user=user, instance=instance)

    workspace, _ = Workspace.objects.get_or_create(slug="demo", defaults={"name": "Démo", "owner": user})
    WorkspaceMember.objects.get_or_create(workspace=workspace, member=user, defaults={"role": 20})
    profile, _ = Profile.objects.get_or_create(user=user)
    profile.is_onboarded = True
    profile.is_tour_completed = True
    profile.last_workspace_id = workspace.id
    profile.language = "fr"  # interface en français, comme le guide
    profile.onboarding_step = {k: True for k in (profile.onboarding_step or {})} or profile.onboarding_step
    profile.save()

    app, s1 = _project(workspace, user, "Application mobile", "APP")
    site, s2 = _project(workspace, user, "Site vitrine", "WEB")

    _cycle(
        app, user, "Sprint 11", -19, -6, [("Écran de connexion", "completed"), ("Notifications push", "started")], s1
    )
    _cycle(
        app,
        user,
        "Sprint 12",
        -5,
        8,
        [
            ("Paiement par carte", "completed"),
            ("Mode hors ligne", "completed"),
            ("Profil utilisateur", "started"),
            ("Recherche", "started"),
            ("Partage", "unstarted"),
            ("Thème sombre", "unstarted"),
            ("Export PDF", "backlog"),
            ("Ancien module", "cancelled"),
        ],
        s1,
    )
    _cycle(app, user, "Sprint 13", 9, 22, [("Statistiques", "backlog")], s1)
    _cycle(site, user, "Refonte accueil", -2, 11, [("Maquette", "completed"), ("Intégration", "started")], s2)

    # Relevés des jours passés du Sprint 12, pour voir le graphique tout de suite.
    from plane_plus.cycles.models import CycleDailySnapshot

    sprint = Cycle.objects.get(project=app, name="Sprint 12")
    # (terminées, annulées, en cours, à faire, backlog) ; le périmètre passe de 6 à 7 tâches en cours de route.
    history = [(0, 0, 2, 3, 1), (1, 0, 2, 3, 1), (1, 1, 2, 2, 1), (2, 1, 2, 2, 1)]
    today = timezone.now().date()
    for offset, (completed, cancelled, started, unstarted, backlog) in enumerate(history):
        CycleDailySnapshot.objects.update_or_create(
            cycle=sprint,
            date=today - timedelta(days=len(history) - offset),
            defaults={
                "completed": completed,
                "cancelled": cancelled,
                "started": started,
                "unstarted": unstarted,
                "backlog": backlog,
            },
        )
    # Automatisations des cycles activées sur le Site vitrine (écran de réglages du guide).
    from plane_plus.cycles.models import CycleAutomationSettings

    CycleAutomationSettings.objects.update_or_create(
        project=site,
        defaults={"auto_transfer": True, "auto_transfer_since": timezone.now(), "auto_schedule": True, "owner": user},
    )

    ids = {
        "plane_plus.cycles": {
            "project_app": str(app.id),
            "project_site": str(site.id),
            **{
                f"cycle_{c.name.lower().replace(' ', '_')}": str(c.id)
                for c in Cycle.objects.filter(project__in=[app, site])
            },
        }
    }

    # Données de chaque lot : plane_plus/<nom>/demo.py:run(user, workspace, projects) -> identifiants.
    import importlib
    import importlib.util
    import json

    from django.conf import settings

    for name in settings.PLANE_EXTRA_APPS:
        if importlib.util.find_spec(f"{name}.demo") is None:
            continue
        ids[name] = importlib.import_module(f"{name}.demo").run(user, workspace, [app, site]) or {}
        print(f"  démo {name} : {len(ids[name])} identifiant(s)")

    # Lu par les scénarios de captures (docs/plane-plus/scenarios/lot-N.py) : un fichier par application.
    out = os.environ.get("PLANE_PLUS_DEMO_IDS", "/tmp/plane_plus_demo_ids.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(ids, f, ensure_ascii=False, indent=2, default=str)
    print(f"OK : {EMAIL} / {PASSWORD} — espace « demo » — identifiants dans {out}")
