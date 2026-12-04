# SPDX-License-Identifier: AGPL-3.0-only
"""Aides communes aux tests du lot 11 (flux d'événements, automatisations, GitHub)."""

from uuid import uuid4

from rest_framework.test import APIClient

from plane.db.models import Issue, Label, Project, ProjectMember, State, User, Workspace, WorkspaceMember


def make_project(workspace, owner, identifier="WEB", name="Site web"):
    project = Project.objects.create(name=name, identifier=identifier, workspace=workspace, created_by=owner)
    ProjectMember.objects.create(project=project, member=owner, role=20, is_active=True)
    states = {
        key: State.objects.create(name=label, project=project, workspace=workspace, group=group, default=default)
        for key, label, group, default in (
            ("todo", "À faire", "unstarted", True),
            ("doing", "En cours", "started", False),
            ("review", "En revue", "started", False),
            ("done", "Terminé", "completed", False),
        )
    }
    project.states = states
    project.label_bug = Label.objects.create(name="Bogue", project=project, workspace=workspace)
    return project


def make_issue(project, name="Corriger le formulaire de contact", **values):
    return Issue.objects.create(
        name=name, project=project, workspace=project.workspace, state=project.states["todo"], **values
    )


def client_for(workspace, project, ws_role, project_role):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"u-{uid}@exemple.fr", username=f"u_{uid}", display_name=f"Personne {uid}")
    if ws_role:
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=ws_role)
    if project_role and project is not None:
        ProjectMember.objects.create(project=project, member=user, role=project_role, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    client.user = user
    return client


def other_workspace_admin():
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"o-{uid}@exemple.fr", username=f"o_{uid}")
    other = Workspace.objects.create(name="Autre", owner=user, slug=f"autre-{uid}")
    WorkspaceMember.objects.create(workspace=other, member=user, role=20)
    client = APIClient()
    client.force_authenticate(user=user)
    client.user = user
    return client
