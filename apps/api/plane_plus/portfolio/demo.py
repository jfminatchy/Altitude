# SPDX-License-Identifier: AGPL-3.0-only
"""Données de démonstration du lot 10 (appelées par plane_plus.seed_demo).

    from plane_plus.portfolio.demo import run
    ids = run(user, workspace, projects)

`projects` : [Application mobile, Site vitrine] de seed_demo. Crée (sans doublon si on relance) :
l'équipe « Équipe produit » (les deux projets), l'initiative « Lancement 2027 » avec une étiquette,
des tâches rattachées et deux mises à jour, le tableau de bord « Pilotage du portefeuille » et ses
widgets, et deux versions (« Version 0.9 » publiée, « Version 1.0 » à venir) avec étiquettes,
tâches, notes de version, un lien et un commentaire. Renvoie les identifiants utilisés par
docs/plane-plus/scenarios/lot-10.py.
"""

from datetime import timedelta

from django.apps import apps as django_apps
from django.utils import timezone

from plane.db.models import Issue, User, WorkspaceMember

from . import charts, services
from .models import (
    Dashboard,
    Initiative,
    InitiativeLabel,
    InitiativeUpdate,
    Release,
    ReleaseLabel,
    ReleaseTag,
    Teamspace,
)

COLLEAGUE_EMAIL = "camille@plane-plus.local"  # créée par la démo du lot 6 si elle est passée avant


def _issues(projects, names):
    found = {i.name: i for i in Issue.issue_objects.filter(project__in=projects, name__in=names)}
    return [str(found[n].id) for n in names if n in found]


WIDGETS = [
    # (nom, type, modèle, champs, x, y, largeur, hauteur)
    ("Tâches ouvertes", "NUMBER", "BASIC", {"y_axis_metric": "PENDING_WORK_ITEM_COUNT"}, 0, 0, 3, 2),
    ("Terminées", "NUMBER", "BASIC", {"y_axis_metric": "COMPLETED_WORK_ITEM_COUNT"}, 3, 0, 3, 2),
    ("Échéance cette semaine", "NUMBER", "BASIC", {"y_axis_metric": "WORK_ITEM_DUE_THIS_WEEK_COUNT"}, 6, 0, 3, 2),
    ("En cours", "NUMBER", "BASIC", {"y_axis_metric": "IN_PROGRESS_WORK_ITEM_COUNT"}, 9, 0, 3, 2),
    ("Répartition par état", "DONUT_CHART", "BASIC", {"x_axis_property": "STATE_GROUPS"}, 0, 2, 4, 4),
    ("Par priorité", "BAR_CHART", "BASIC", {"x_axis_property": "PRIORITY"}, 4, 2, 4, 4),
    (
        "Par responsable et état",
        "BAR_CHART",
        "STACKED",
        {"x_axis_property": "ASSIGNEES", "group_by": "STATE_GROUPS"},
        8,
        2,
        4,
        4,
    ),
    ("Cycles en cours", "ACTIVE_CYCLE_PROGRESS_BAR", "BASIC", {}, 0, 6, 6, 4),
    ("Tâches en retard", "WORK_ITEMS_TABLE", "BASIC", {"config": {"preset": "overdue", "page_size": 8}}, 6, 6, 6, 4),
    ("Temps passé (30 jours)", "PLUS_TIME_SPENT", "BASIC", {"x_axis_property": "ASSIGNEES"}, 0, 10, 6, 4),
    ("Dernières mises à jour", "PLUS_PROJECT_UPDATES", "BASIC", {"config": {"limit": 5}}, 6, 10, 6, 4),
]


def run(user, workspace, projects):
    app, site = projects[0], projects[1]
    project_ids = [str(app.id), str(site.id)]
    colleague = User.objects.filter(email=COLLEAGUE_EMAIL).first()
    if colleague and not WorkspaceMember.objects.filter(workspace=workspace, member=colleague).exists():
        colleague = None
    today = timezone.now().date()

    # 2.7 Équipe
    team = Teamspace.objects.filter(workspace=workspace, name="Équipe produit").first()
    if team is None:
        members = [str(user.id)] + ([str(colleague.id)] if colleague else [])
        team = services.create_team(
            user,
            workspace,
            {
                "name": "Équipe produit",
                "description_html": "<p>Application mobile et site vitrine.</p>",
                "member_ids": members,
                "project_ids": project_ids,
                "logo_props": {"in_use": "emoji", "emoji": {"value": "128640"}},
            },
        )

    # 1.19 Initiative
    label, _ = InitiativeLabel.objects.get_or_create(
        workspace=workspace, name="Stratégie 2027", defaults={"color": "#7c3aed", "created_by": user}
    )
    initiative = Initiative.objects.filter(workspace=workspace, name="Lancement 2027").first()
    if initiative is None:
        initiative = services.create_initiative(
            user,
            workspace,
            {
                "name": "Lancement 2027",
                "description_html": "<p>Sortir l'application mobile et le nouveau site avant l'été.</p>",
                "state": "ACTIVE",
                "start_date": (today - timedelta(days=30)).isoformat(),
                "end_date": (today + timedelta(days=120)).isoformat(),
                "project_ids": [str(app.id)],
                "label_ids": [str(label.id)],
            },
        )
        services.initiative_bridge(initiative, "work_items", add=_issues([site], ["Maquette", "Intégration"]))
        for status_, text, days, author in (
            ("on_track", "Cadrage terminé, équipes au complet.", 14, user),
            ("at_risk", "Le paiement par carte prend du retard : arbitrage à faire en comité.", 2, colleague or user),
        ):
            update = services.create_initiative_update(author, initiative, {"status": status_, "description": text})
            InitiativeUpdate.objects.filter(id=update.id).update(created_at=timezone.now() - timedelta(days=days))

    # 2.8 Tableau de bord
    dashboard = Dashboard.objects.filter(workspace=workspace, name="Pilotage du portefeuille").first()
    if dashboard is None:
        dashboard = charts.create_dashboard(
            user,
            workspace,
            {"name": "Pilotage du portefeuille", "access": 1, "teamspace_id": str(team.id), "logo_props": {}},
        )
        for name, chart_type, model, fields, x, y, w, h in WIDGETS:
            if chart_type == "PLUS_TIME_SPENT" and not django_apps.is_installed("plane_plus.worklogs"):
                continue
            if chart_type == "PLUS_PROJECT_UPDATES" and not django_apps.is_installed("plane_plus.pilotage"):
                continue
            charts.create_widget(
                user,
                dashboard,
                {
                    "name": name,
                    "chart_type": chart_type,
                    "chart_model": model,
                    "x_axis_coord": x,
                    "y_axis_coord": y,
                    "width": w,
                    "height": h,
                    **fields,
                },
            )

    # 1.20 Versions
    for name, color in (("Nouveauté", "#16a34a"), ("Correctif", "#dc2626"), ("Sécurité", "#f59e0b")):
        ReleaseLabel.objects.get_or_create(
            workspace=workspace, name=name, defaults={"color": color, "created_by": user}
        )
    labels = {lb.name: str(lb.id) for lb in ReleaseLabel.objects.filter(workspace=workspace)}
    tags = {}
    for version in ("v0.9.0", "v1.0.0"):
        tags[version], _ = ReleaseTag.objects.get_or_create(
            workspace=workspace, version=version, defaults={"git_tag": version, "created_by": user}
        )
    previous = Release.objects.filter(workspace=workspace, name="Version 0.9").first()
    if previous is None:
        previous = services.create_release(
            user,
            workspace,
            {
                "name": "Version 0.9",
                "status": "released",
                "release_date": (today - timedelta(days=10)).isoformat(),
                "is_latest": True,
                "tag_id": str(tags["v0.9.0"].id),
                "lead_id": str(user.id),
                "label_ids": [labels["Nouveauté"]],
                "description_html": "<p>Bêta privée de l'application mobile.</p>",
            },
        )
        services.release_bridge(
            previous, "work_items", add=_issues([app], ["Écran de connexion", "Notifications push"])
        )
        services.update_changelog(user, previous, {"description_html": services.generate_changelog(user, previous)})
    current = Release.objects.filter(workspace=workspace, name="Version 1.0").first()
    if current is None:
        current = services.create_release(
            user,
            workspace,
            {
                "name": "Version 1.0",
                "status": "unreleased",
                "release_date": (today + timedelta(days=20)).isoformat(),
                "target_date": (today + timedelta(days=20)).isoformat(),
                "tag_id": str(tags["v1.0.0"].id),
                "lead_id": str((colleague or user).id),
                "label_ids": [labels["Nouveauté"], labels["Sécurité"]],
                "description_html": "<p>Première version publique : application et site.</p>",
                "project_ids": project_ids,
            },
        )
        services.release_bridge(
            current,
            "work_items",
            add=_issues(
                [app, site],
                ["Paiement par carte", "Mode hors ligne", "Profil utilisateur", "Recherche", "Partage", "Maquette"],
            ),
        )
        services.update_changelog(user, current, {"description_html": services.generate_changelog(user, current)})
        services.create_link(user, current, {"title": "Note de lancement", "url": "https://exemple.fr/lancement-1-0"})
        services.create_comment(
            colleague or user, current, {"comment_html": "<p>Recette prévue la semaine prochaine.</p>"}
        )

    return {
        "portfolio_teamspace_id": str(team.id),
        "portfolio_initiative_id": str(initiative.id),
        "portfolio_dashboard_id": str(dashboard.id),
        "portfolio_release_id": str(current.id),
        "portfolio_release_previous_id": str(previous.id),
        "portfolio_project_id": str(app.id),
        "portfolio_workspace_slug": workspace.slug,
    }
