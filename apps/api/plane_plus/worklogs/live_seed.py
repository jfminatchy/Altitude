# SPDX-License-Identifier: AGPL-3.0-only
"""Jeu minimal pour essayer les routes du lot 3 avec le SDK et le MCP (base de test jetable).

    python manage.py shell -c "from plane_plus.worklogs.live_seed import run; run()"

Affiche les identifiants à passer au SDK ou au MCP (clé d'API « plane-plus-lot3-essai »).
"""

import json

from plane.db.models import APIToken, Issue, Project, ProjectMember, State, User, Workspace, WorkspaceMember

TOKEN = "plane-plus-lot3-essai"


def run():
    user, _ = User.objects.get_or_create(
        email="essai@plane-plus.local", defaults={"username": "essai", "display_name": "essai"}
    )
    workspace, _ = Workspace.objects.get_or_create(slug="essai", defaults={"name": "Essai", "owner": user})
    WorkspaceMember.objects.get_or_create(workspace=workspace, member=user, defaults={"role": 20})
    project, _ = Project.objects.get_or_create(
        workspace=workspace, identifier="ESS", defaults={"name": "Essai", "created_by": user}
    )
    ProjectMember.objects.get_or_create(project=project, member=user, defaults={"role": 20, "is_active": True})
    State.objects.get_or_create(
        project=project, workspace=workspace, group="unstarted", defaults={"name": "À faire", "default": True}
    )
    issue = Issue.issue_objects.filter(project=project).first() or Issue.objects.create(
        name="Tâche d'essai", project=project, workspace=workspace
    )
    APIToken.objects.get_or_create(token=TOKEN, defaults={"user": user, "label": "Essai lot 3"})
    print(json.dumps({"workspace": workspace.slug, "project_id": str(project.id), "issue_id": str(issue.id)}))
