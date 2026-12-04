# SPDX-License-Identifier: AGPL-3.0-only
"""Données de démonstration du lot 4 (appelées par plane_plus.seed_demo).

    from plane_plus.pilotage.demo import run
    ids = run(user, workspace, projects)

`projects` : [Application mobile, Site vitrine] de seed_demo (l'application mobile a les sprints 11 à 13).
Crée (sans doublon si on relance) : l'état et les dates des projets, trois jalons, un module
« Paiement » avec ses tâches, des mises à jour du projet, d'un cycle et du module, et un commentaire.
Renvoie les identifiants utiles au scénario de captures (docs/plane-plus/scenarios/lot-4.py).
"""

from datetime import timedelta

from django.utils import timezone

from plane.db.models import Cycle, Issue, Module, ModuleIssue, ModuleMember, User

from . import services
from .models import Milestone, StatusUpdate, UpdateComment

COLLEAGUE_EMAIL = "camille@plane-plus.local"  # créée par la démo du lot 6 si elle est passée avant


def _issues(project, names):
    found = {i.name: i for i in Issue.issue_objects.filter(project=project, name__in=names)}
    return [found[n] for n in names if n in found]


def _milestone(user, project, title, days, issue_names):
    milestone = Milestone.objects.filter(project=project, title=title).first()
    if milestone is None:
        target = (timezone.now() + timedelta(days=days)).date().isoformat()
        milestone = services.create_milestone(user, project, {"title": title, "target_date": target})
        issues = _issues(project, issue_names)
        if issues:
            services.add_work_items(milestone, [str(i.id) for i in issues])
    return milestone


def _update(user, project, text, status, days_ago, **scope):
    update = StatusUpdate.objects.filter(project=project, description=text).first()
    if update is None:
        data = {"status": status, "description": text}
        data.update({key: str(value.id) for key, value in scope.items()})
        update = services.create_update(user, project, data)
        # Dater la mise à jour dans le passé, pour un fil réaliste.
        StatusUpdate.objects.filter(id=update.id).update(created_at=timezone.now() - timedelta(days=days_ago))
    return update


def run(user, workspace, projects):
    app, site = projects[0], projects[1]
    colleague = User.objects.filter(email=COLLEAGUE_EMAIL).first() or user
    today = timezone.now().date()

    # 1.15 États et dates
    states = {s.name: s for s in services.workspace_states(workspace.id)}
    for project in (app, site):
        if project.project_lead_id is None:
            project.project_lead = user
            project.save(update_fields=["project_lead"])
    services.update_pilotage(
        app,
        {
            "state_id": str(states["En cours"].id),
            "start_date": (today - timedelta(days=40)).isoformat(),
            "target_date": (today + timedelta(days=45)).isoformat(),
        },
    )
    services.update_pilotage(
        site,
        {
            "state_id": str(states["Planifié"].id),
            "start_date": (today + timedelta(days=7)).isoformat(),
            "target_date": (today + timedelta(days=90)).isoformat(),
        },
    )

    # 1.17 Jalons de l'application mobile
    beta = _milestone(user, app, "Bêta privée", -4, ["Écran de connexion", "Notifications push"])
    v1 = _milestone(
        user,
        app,
        "Version 1.0",
        20,
        ["Paiement par carte", "Mode hors ligne", "Profil utilisateur", "Recherche", "Partage"],
    )
    _milestone(user, app, "Lancement public", 45, [])

    # 1.13 Module « Paiement »
    module, created = Module.objects.get_or_create(
        project=app,
        name="Paiement",
        defaults={
            "workspace": workspace,
            "status": "in-progress",
            "lead": user,
            "start_date": today - timedelta(days=10),
            "target_date": today + timedelta(days=15),
            "description": "Paiement par carte et portefeuille dans l'application.",
        },
    )
    if created:
        for member in {user, colleague}:
            ModuleMember.objects.get_or_create(module=module, member=member, project=app, workspace=workspace)
        for issue in _issues(app, ["Paiement par carte", "Profil utilisateur", "Partage"]):
            ModuleIssue.objects.get_or_create(module=module, issue=issue, project=app, workspace=workspace)
        card = _issues(app, ["Paiement par carte"])
        if card:
            card[0].assignees.add(user, through_defaults={"project": app, "workspace": workspace})

    # 1.16 Mises à jour
    sprint = Cycle.objects.filter(project=app, name="Sprint 12").first()
    _update(
        user,
        app,
        "Démarrage réussi : la bêta privée est entre les mains de 40 testeurs. Prochaine étape : le paiement.",
        "on_track",
        12,
    )
    risk = _update(
        user,
        app,
        "Le prestataire de paiement a décalé l'ouverture de son environnement de test d'une semaine. "
        "La version 1.0 reste tenable si la recette commence au plus tard le 15.",
        "at_risk",
        2,
    )
    if not UpdateComment.objects.filter(update=risk).exists():
        services.add_comment(colleague, risk, {"description": "Je relance le prestataire demain matin."})
    if sprint:
        _update(
            user,
            app,
            "Sprint 12 à mi-parcours : 2 tâches terminées sur 7, rythme conforme.",
            "on_track",
            1,
            cycle=sprint,
        )
    module_update = _update(
        user,
        app,
        "Intégration du paiement bloquée par l'environnement de test du prestataire.",
        "off_track",
        1,
        module=module,
    )

    return {
        "project_id": str(app.id),
        "site_project_id": str(site.id),
        "module_id": str(module.id),
        "milestone_beta": str(beta.id),
        "milestone_v1": str(v1.id),
        "update_at_risk": str(risk.id),
        "module_update": str(module_update.id),
        "cycle_id": str(sprint.id) if sprint else None,
    }
