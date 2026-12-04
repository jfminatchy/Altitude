# SPDX-License-Identifier: AGPL-3.0-only
"""Données de démonstration du lot 5 (appelé par seed_demo, jamais en production).

    from plane_plus.bulk.demo import run
    ids = run(user, workspace, projects)

- Premier projet (Application mobile) : trois libellés et un module, pour essayer les modifications
  en masse sur les tâches existantes.
- Second projet (Site vitrine) : un planning daté de cinq tâches reliées par des dépendances, dont
  une non respectée (la recette commence avant la fin de l'intégration qui la bloque), pour le Gantt.
Idempotent : relancé, il ne recrée rien.
"""

from datetime import timedelta

from django.utils import timezone

from plane.db.models import Issue, IssueRelation, Label, Module, State

from . import services

# Couleurs des états de Plane, posées seulement là où l'état n'en a pas (sinon les barres du Gantt sont invisibles)
STATE_COLORS = {
    "backlog": "#60646C",
    "unstarted": "#60646C",
    "started": "#F59E0B",
    "completed": "#46A758",
    "cancelled": "#9AA4BC",
}
LABELS = [("Front", "#3b82f6"), ("Back", "#10b981"), ("Demande client", "#f97316")]
# (nom, groupe d'état, début, fin) en jours à partir d'aujourd'hui
PLANNING = [
    ("Maquette", "completed", -10, -4),
    ("Intégration", "started", -3, 6),
    ("Contenus", "started", -2, 3),
    ("Recette", "unstarted", 4, 9),
    ("Mise en ligne", "unstarted", 10, 10),
]
# (tâche, sens vu depuis elle, autre tâche)
DEPENDENCIES = [
    ("Maquette", "blocking", "Intégration"),
    ("Intégration", "blocking", "Recette"),  # non respectée : Recette commence le 4e jour, Intégration finit le 6e
    ("Contenus", "start_before", "Mise en ligne"),
    ("Recette", "blocking", "Mise en ligne"),
]


def _issue(project, name, group, start, end, today):
    state = State.objects.filter(project=project, group=group).first()
    issue = Issue.objects.filter(project=project, name=name).first()
    if issue is None:
        issue = Issue.objects.create(name=name, project=project, workspace=project.workspace, state=state)
    issue.start_date = today + timedelta(days=start)
    issue.target_date = today + timedelta(days=end)
    issue.save(update_fields=["start_date", "target_date"])
    return issue


def run(user, workspace, projects):
    app, site = projects[0], projects[1]
    for group, color in STATE_COLORS.items():
        State.objects.filter(project__in=projects, group=group, color="").update(color=color)
    for name, color in LABELS:
        Label.objects.get_or_create(project=app, name=name, defaults={"workspace": workspace, "color": color})
    module, _ = Module.objects.get_or_create(project=app, name="Paiements", defaults={"workspace": workspace})

    today = timezone.now().date()
    planning = {name: _issue(site, name, group, start, end, today) for name, group, start, end in PLANNING}
    for source, relation_type, target in DEPENDENCIES:
        a, b = planning[source], planning[target]
        if not IssueRelation.objects.filter(issue__in=[a, b], related_issue__in=[a, b]).exists():
            services.create_dependencies(user, a, relation_type, [str(b.id)])

    bulk_issues = list(Issue.issue_objects.filter(project=app).order_by("sequence_id")[:4])
    return {
        "bulk_workspace_slug": workspace.slug,
        "bulk_project_id": str(app.id),
        "bulk_issue_ids": [str(i.id) for i in bulk_issues],
        "bulk_module_id": str(module.id),
        "gantt_project_id": str(site.id),
        "gantt_conflict_issue_id": str(planning["Recette"].id),
        "gantt_issue_ids": {name: str(issue.id) for name, issue in planning.items()},
    }
