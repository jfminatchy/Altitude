# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 5 : opérations sur les tâches (plane_plus.bulk) — modifications en masse, dépendances, routes du SDK."""

from datetime import date, timedelta
from typing import Literal
from uuid import uuid4

import pytest
from django.conf import settings
from django.urls import resolve
from django.utils import timezone
from pydantic import BaseModel, ConfigDict, Field
from rest_framework.test import APIClient

from plane.db.models import (
    Cycle,
    CycleIssue,
    EstimatePoint,
    Estimate,
    Issue,
    IssueActivity,
    IssueAssignee,
    IssueLabel,
    IssueRelation,
    Label,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
    State,
    User,
    Workspace,
    WorkspaceMember,
)

pytestmark = pytest.mark.skipif(
    "plane_plus.bulk" not in settings.PLANE_EXTRA_APPS,
    reason="lancer avec PLANE_EXTRA_APPS=...,plane_plus.bulk",
)

if "plane_plus.bulk" in settings.PLANE_EXTRA_APPS:
    from plane_plus.bulk import services

D = date(2026, 12, 7)
DAY = timedelta(days=1)


# --- Modèles pydantic du SDK plane-sdk 0.3.3, recopiés à l'identique ---------------------
# (le SDK s'appelle aussi « plane » : il ne peut pas être installé à côté de Plane)


class WorkItemWithRelationType(BaseModel):  # plane/models/work_items.py (v1)
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    name: str | None = None
    sequence_id: int | None = None
    project_id: str | None = None
    state_id: str | None = None
    priority: str | None = None
    type_id: str | None = None
    is_epic: bool | None = None
    label_ids: list[str] = Field(default_factory=list)
    assignee_ids: list[str] = Field(default_factory=list)
    sort_order: float | None = None
    created_at: str | None = None
    updated_at: str | None = None
    created_by: str | None = None
    updated_by: str | None = None
    relation_type: str | None = None


class WorkItemDependencyResponse(BaseModel):  # plane/models/work_items.py (v1)
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    blocking: list[WorkItemWithRelationType] = Field(default_factory=list)
    blocked_by: list[WorkItemWithRelationType] = Field(default_factory=list)
    start_before: list[WorkItemWithRelationType] = Field(default_factory=list)
    start_after: list[WorkItemWithRelationType] = Field(default_factory=list)
    finish_before: list[WorkItemWithRelationType] = Field(default_factory=list)
    finish_after: list[WorkItemWithRelationType] = Field(default_factory=list)


class CreateWorkItemDependency(BaseModel):  # plane/models/work_items.py (v1)
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    relation_type: Literal["blocking", "blocked_by", "start_before", "start_after", "finish_before", "finish_after"]
    work_item_ids: list[str] = Field(..., min_length=1)


class PaginatedResponse(BaseModel):  # plane/models/pagination.py
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    grouped_by: str | None = None
    sub_grouped_by: str | None = None
    total_count: int
    next_cursor: str
    prev_cursor: str
    next_page_results: bool
    prev_page_results: bool
    count: int
    total_pages: int
    total_results: int
    extra_stats: str | None = None


class PaginatedWorkItemRelationDefinitionResponse(PaginatedResponse):  # work_item_relation_definitions.py
    results: list[dict]


class WorkItemDependencyList(BaseModel):  # plane/models/v2/work_items.py
    model_config = ConfigDict(extra="allow")

    blocked_by: list[str] = []
    blocking: list[str] = []
    start_after: list[str] = []
    start_before: list[str] = []
    finish_after: list[str] = []
    finish_before: list[str] = []


class BulkRowSuccess(BaseModel):  # plane/models/v2/common.py
    model_config = ConfigDict(extra="allow")

    index: int
    result: Literal["created", "updated", "deleted"]
    id: str


class BulkRowFailure(BaseModel):  # plane/models/v2/common.py
    model_config = ConfigDict(extra="allow")

    index: int
    result: Literal["failed"]
    type: str = "invalid_request"
    code: str = "invalid_request"
    detail: str = ""
    errors: list | None = None
    id: str | None = None


class BulkWriteResponse(BaseModel):  # plane/models/v2/common.py
    model_config = ConfigDict(extra="allow")

    results: list[BulkRowSuccess | BulkRowFailure] = Field(default_factory=list)
    succeeded: int = 0
    failed: int = 0


# --- Données de test ------------------------------------------------------------------


def make_user(prefix="membre"):
    uid = uuid4().hex[:8]
    return User.objects.create(
        email=f"{prefix}-{uid}@exemple.fr", username=f"{prefix}_{uid}", display_name=f"{prefix}-{uid}"
    )


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def admin(create_user):
    return create_user


@pytest.fixture
def states(db, workspace, admin):
    return {}


@pytest.fixture
def project(db, workspace, admin, states):
    project = Project.objects.create(name="Projet", identifier="PRJ", workspace=workspace, created_by=admin)
    ProjectMember.objects.create(project=project, member=admin, role=20, is_active=True)
    states["todo"] = State.objects.create(
        name="À faire", project=project, workspace=workspace, group="unstarted", default=True
    )
    states["doing"] = State.objects.create(name="En cours", project=project, workspace=workspace, group="started")
    states["done"] = State.objects.create(name="Terminé", project=project, workspace=workspace, group="completed")
    return project


@pytest.fixture
def other_project(db, workspace, admin):
    project = Project.objects.create(name="Autre", identifier="AUT", workspace=workspace, created_by=admin)
    ProjectMember.objects.create(project=project, member=admin, role=20, is_active=True)
    State.objects.create(name="À faire", project=project, workspace=workspace, group="unstarted", default=True)
    return project


@pytest.fixture
def add_member(workspace, project):
    def add(role=15, target_project=None, workspace_role=15):
        user = make_user({20: "admin", 15: "membre", 5: "invite"}[role])
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=workspace_role)
        ProjectMember.objects.create(project=target_project or project, member=user, role=role, is_active=True)
        return user

    return add


@pytest.fixture
def member(add_member):
    return add_member(15)


def tag(issue, label):
    IssueLabel.objects.create(issue=issue, label=label, project=issue.project, workspace=issue.workspace)


def new_issue(project, name="Tâche", created_by=None, **kwargs):
    issue = Issue.objects.create(name=name, project=project, workspace=project.workspace, **kwargs)
    if created_by is not None:  # BaseModel.save remplace l'auteur par l'utilisateur de la requête (aucun ici)
        Issue.objects.filter(pk=issue.id).update(created_by=created_by)
        issue.created_by = created_by
    return issue


def labels_of(issue):
    return set(IssueLabel.objects.filter(issue=issue).values_list("label__name", flat=True))


def assignees_of(issue):
    return set(IssueAssignee.objects.filter(issue=issue).values_list("assignee_id", flat=True))


@pytest.fixture
def issues(project, admin):
    return [new_issue(project, f"Tâche {i}", created_by=admin) for i in range(1, 4)]


@pytest.fixture
def run_activities(monkeypatch, django_capture_on_commit_callbacks):
    """Exécute l'activité de Plane tout de suite (au lieu du worker Celery) et capture les webhooks."""
    from plane.bgtasks.issue_activities_task import issue_activity

    webhooks = []
    monkeypatch.setattr(services.issue_activity, "delay", lambda **kw: issue_activity(**kw))
    monkeypatch.setattr(services.model_activity, "delay", lambda **kw: webhooks.append(kw))

    class Runner:
        def __call__(self):
            return django_capture_on_commit_callbacks(execute=True)

        sent_webhooks = webhooks

    return Runner()


def plus(workspace, project, suffix):
    return f"/api/plus/bulk/workspaces/{workspace.slug}/projects/{project.id}/{suffix}"


def v1(workspace, project, suffix):
    return f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/{suffix}"


def v2(workspace, project, suffix):
    return f"/api/v2/workspaces/{workspace.slug}/projects/{project.id}/{suffix}"


def ids(items):
    return [str(i.id) for i in items]


def activities(issue, field):
    return list(IssueActivity.objects.filter(issue_id=issue.id, field=field).order_by("created_at"))


# --- 1.8 Modifications en masse -----------------------------------------------------------


@pytest.mark.unit
class TestModificationEnMasse:
    def test_etat_et_priorite_avec_activite_par_tache(
        self, session_client, workspace, project, issues, states, run_activities
    ):
        with run_activities():
            response = session_client.post(
                plus(workspace, project, "issues/bulk-update/"),
                {"issue_ids": ids(issues), "set": {"state_id": str(states["doing"].id), "priority": "high"}},
                format="json",
            )
        assert response.status_code == 200, response.data
        assert response.data["succeeded"] == 3 and response.data["failed"] == 0
        for issue in issues:
            issue.refresh_from_db()
            assert (issue.state_id, issue.priority) == (states["doing"].id, "high")
            # Même trace qu'une modification à la main : une activité par champ et par tâche
            assert [a.new_value for a in activities(issue, "state")] == ["En cours"]
            assert [a.new_value for a in activities(issue, "priority")] == ["high"]
        assert len(run_activities.sent_webhooks) == 3

    def test_libelles_ajout_retrait_remplacement(self, admin, project, issues):
        a, b, c = (Label.objects.create(name=n, project=project, workspace=project.workspace) for n in "ABC")
        tag(issues[0], a)
        changes = services.parse_changes(add={"label_ids": [str(b.id)]})
        services.bulk_update(admin, project, ids(issues), changes)
        assert labels_of(issues[0]) == {"A", "B"}
        assert labels_of(issues[1]) == {"B"}

        services.bulk_update(admin, project, ids(issues), services.parse_changes(remove={"label_ids": [str(a.id)]}))
        assert labels_of(issues[0]) == {"B"}

        services.bulk_update(admin, project, ids(issues[:1]), services.parse_changes({"label_ids": [str(c.id)]}))
        assert labels_of(issues[0]) == {"C"}

    def test_libelle_dun_autre_projet_refuse(self, admin, project, other_project, issues):
        label = Label.objects.create(name="Ailleurs", project=other_project, workspace=project.workspace)
        rows = services.bulk_update(
            admin, project, ids(issues[:1]), services.parse_changes(add={"label_ids": [str(label.id)]})
        )
        assert rows[0].result == "failed" and "libellé" in rows[0].detail

    def test_responsables(self, admin, project, issues, member, add_member, workspace):
        guest = add_member(5)
        outsider = make_user("dehors")
        services.bulk_update(
            admin, project, ids(issues), services.parse_changes(add={"assignee_ids": [str(member.id)]})
        )
        assert all(assignees_of(i) == {member.id} for i in issues)
        for refused in (guest, outsider):
            rows = services.bulk_update(
                admin, project, ids(issues[:1]), services.parse_changes(add={"assignee_ids": [str(refused.id)]})
            )
            assert rows[0].result == "failed" and "responsable" in rows[0].detail
        services.bulk_update(
            admin, project, ids(issues), services.parse_changes(remove={"assignee_ids": [str(member.id)]})
        )
        assert not any(assignees_of(i) for i in issues)

    def test_cycle_ajout_deplacement_retrait(self, admin, project, issues, run_activities):
        now = timezone.now()
        sprint1 = Cycle.objects.create(
            owned_by=admin,
            name="Sprint 1",
            project=project,
            workspace=project.workspace,
            start_date=now,
            end_date=now + 7 * DAY,
        )
        sprint2 = Cycle.objects.create(
            owned_by=admin,
            name="Sprint 2",
            project=project,
            workspace=project.workspace,
            start_date=now + 8 * DAY,
            end_date=now + 14 * DAY,
        )
        with run_activities():
            services.bulk_update(admin, project, ids(issues), services.parse_changes({"cycle_id": str(sprint1.id)}))
        assert CycleIssue.objects.filter(cycle=sprint1).count() == 3
        assert activities(issues[0], "cycles")
        with run_activities():
            services.bulk_update(admin, project, ids(issues[:2]), services.parse_changes({"cycle_id": str(sprint2.id)}))
        assert CycleIssue.objects.filter(cycle=sprint2).count() == 2
        assert CycleIssue.objects.filter(cycle=sprint1).count() == 1
        with run_activities():
            services.bulk_update(admin, project, ids(issues), services.parse_changes({"cycle_id": None}))
        assert not CycleIssue.objects.filter(issue__in=issues).exists()

    def test_cycle_termine_refuse(self, admin, project, issues):
        now = timezone.now()
        old = Cycle.objects.create(
            owned_by=admin,
            name="Ancien",
            project=project,
            workspace=project.workspace,
            start_date=now - 20 * DAY,
            end_date=now - 10 * DAY,
        )
        rows = services.bulk_update(admin, project, ids(issues[:1]), services.parse_changes({"cycle_id": str(old.id)}))
        assert rows[0].result == "failed" and "terminé" in rows[0].detail

    def test_modules(self, admin, project, issues, run_activities):
        m1, m2 = (Module.objects.create(name=n, project=project, workspace=project.workspace) for n in ("M1", "M2"))
        with run_activities():
            services.bulk_update(
                admin, project, ids(issues), services.parse_changes(add={"module_ids": [str(m1.id), str(m2.id)]})
            )
        assert ModuleIssue.objects.filter(issue__in=issues).count() == 6
        assert activities(issues[0], "modules")
        with run_activities():
            services.bulk_update(
                admin, project, ids(issues), services.parse_changes(remove={"module_ids": [str(m1.id)]})
            )
        assert set(ModuleIssue.objects.filter(issue__in=issues).values_list("module__name", flat=True)) == {"M2"}

    def test_dates_et_coherence(self, admin, project, issues):
        issues[0].target_date = D
        issues[0].save()
        rows = services.bulk_update(admin, project, ids(issues), services.parse_changes({"start_date": str(D + DAY)}))
        assert [r.result for r in rows] == ["failed", "updated", "updated"]
        assert "après l'échéance" in rows[0].detail and rows[0].detail.startswith("PRJ-")
        issues[1].refresh_from_db()
        assert issues[1].start_date == D + DAY

    def test_tout_ou_rien_annule_tout(self, admin, project, issues):
        issues[0].target_date = D
        issues[0].save()
        with pytest.raises(services.AllOrNoneFailed):
            services.bulk_update(
                admin, project, ids(issues), services.parse_changes({"start_date": str(D + DAY)}), all_or_none=True
            )
        assert not Issue.objects.filter(pk__in=ids(issues), start_date__isnull=False).exists()

    def test_parente(self, admin, project, issues):
        parent, child, grandchild = issues
        services.bulk_update(admin, project, [str(child.id)], services.parse_changes({"parent_id": str(parent.id)}))
        services.bulk_update(admin, project, [str(grandchild.id)], services.parse_changes({"parent_id": str(child.id)}))
        child.refresh_from_db()
        assert child.parent_id == parent.id
        rows = services.bulk_update(
            admin, project, [str(parent.id)], services.parse_changes({"parent_id": str(grandchild.id)})
        )
        assert rows[0].result == "failed" and "sous-tâche" in rows[0].detail
        rows = services.bulk_update(
            admin, project, [str(parent.id)], services.parse_changes({"parent_id": str(parent.id)})
        )
        assert "propre" in rows[0].detail
        services.bulk_update(admin, project, [str(child.id)], services.parse_changes({"parent_id": None}))
        child.refresh_from_db()
        assert child.parent_id is None

    def test_estimation_dun_autre_projet_refusee(self, admin, project, other_project, issues):
        estimate = Estimate.objects.create(name="Points", project=other_project, workspace=project.workspace)
        point = EstimatePoint.objects.create(
            estimate=estimate, key=1, value="1", project=other_project, workspace=project.workspace
        )
        rows = services.bulk_update(
            admin, project, ids(issues[:1]), services.parse_changes({"estimate_point": str(point.id)})
        )
        assert rows[0].result == "failed" and "estimation" in rows[0].detail

    def test_demandes_mal_formees(self):
        for kwargs, message in (
            ({}, "Aucune modification"),
            ({"set_values": {"couleur": "rouge"}}, "inconnue"),
            ({"add": {"priority": ["high"]}}, "listes"),
            ({"set_values": {"label_ids": "abc"}}, "liste"),
        ):
            with pytest.raises(services.BulkError, match=message):
                services.parse_changes(**kwargs)
        with pytest.raises(services.BulkError, match="Priorité"):
            services._check_values(
                type("I", (), {"project_id": None, "start_date": None, "target_date": None})(),
                services.Changes(set={"priority": "énorme"}),
                {"assignee_ids": [], "label_ids": [], "module_ids": []},
            )

    def test_tache_inconnue_ou_dun_autre_projet(self, admin, project, other_project):
        foreign = new_issue(other_project)
        rows = services.bulk_update(
            admin, project, [str(foreign.id), "pas-un-id"], services.parse_changes({"priority": "low"})
        )
        assert [r.code for r in rows] == ["not_found", "not_found"]
        foreign.refresh_from_db()
        assert foreign.priority == "none"

    def test_trop_de_taches(self, admin, project):
        with pytest.raises(services.BulkError, match="Au plus"):
            services.bulk_update(admin, project, [str(uuid4())] * 501, services.parse_changes({"priority": "low"}))


@pytest.mark.unit
class TestArchivageEtSuppression:
    def test_archive_seulement_les_taches_terminees(
        self, session_client, workspace, project, issues, states, run_activities
    ):
        issues[0].state = states["done"]
        issues[0].save()
        with run_activities():
            response = session_client.post(
                plus(workspace, project, "issues/bulk-archive/"), {"issue_ids": ids(issues[:2])}, format="json"
            )
        assert response.status_code == 200
        assert [r["result"] for r in response.data["results"]] == ["archived", "failed"]
        assert "terminées ou annulées" in response.data["results"][1]["detail"]
        assert Issue.objects.get(pk=issues[0].id).archived_at is not None
        assert activities(issues[0], "archived_at")

    def test_membre_ne_supprime_que_ses_taches(self, project, member, issues, run_activities):
        own = new_issue(project, "La mienne", created_by=member)
        with run_activities():
            rows = services.bulk_delete(member, project, [str(own.id), str(issues[0].id)])
        assert [r.result for r in rows] == ["deleted", "failed"] and rows[1].code == "permission_denied"
        assert not Issue.issue_objects.filter(pk=own.id).exists()
        assert Issue.issue_objects.filter(pk=issues[0].id).exists()
        assert (
            IssueActivity.objects.filter(issue_id=own.id, verb="deleted").exists()
            or IssueActivity.objects.filter(project_id=project.id, verb="deleted").exists()
        )

    def test_administrateur_supprime_tout(self, admin, project, issues):
        rows = services.bulk_delete(admin, project, ids(issues))
        assert all(r.result == "deleted" for r in rows)
        assert not Issue.issue_objects.filter(pk__in=ids(issues)).exists()


@pytest.mark.unit
class TestDroitsEtRoutes:
    def test_invite_non_membre_autre_espace(self, workspace, project, issues, add_member):
        url = plus(workspace, project, "issues/bulk-update/")
        body = {"issue_ids": ids(issues), "set": {"priority": "low"}}
        guest = add_member(5)
        outsider = make_user("dehors")
        WorkspaceMember.objects.create(workspace=workspace, member=outsider, role=15)
        for user in (guest, outsider):
            assert client_for(user).post(url, body, format="json").status_code == 403
        stranger = make_user("ailleurs")
        other_ws = Workspace.objects.create(name="Ailleurs", slug=f"ailleurs-{uuid4().hex[:6]}", owner=stranger)
        WorkspaceMember.objects.create(workspace=other_ws, member=stranger, role=20)
        other_url = f"/api/plus/bulk/workspaces/{other_ws.slug}/projects/{project.id}/issues/bulk-update/"
        assert client_for(stranger).post(other_url, body, format="json").status_code == 403
        assert not Issue.objects.filter(pk__in=ids(issues), priority="low").exists()

    def test_membre_autorise(self, workspace, project, issues, member):
        response = client_for(member).post(
            plus(workspace, project, "issues/bulk-update/"),
            {"issue_ids": ids(issues), "set": {"priority": "low"}},
            format="json",
        )
        assert response.status_code == 200 and response.data["succeeded"] == 3

    def test_cle_api_acceptee(self, api_key_client, workspace, project, issues):
        response = api_key_client.post(
            plus(workspace, project, "issues/bulk-update/"),
            {"issue_ids": ids(issues), "set": {"priority": "urgent"}, "all_or_none": True},
            format="json",
        )
        assert response.status_code == 200, response.data
        assert response.data["results"][0]["issue"]["priority"] == "urgent"

    def test_erreur_tout_ou_rien_en_400(self, session_client, workspace, project, issues):
        issues[0].target_date = D
        issues[0].save()
        response = session_client.post(
            plus(workspace, project, "issues/bulk-update/"),
            {"issue_ids": ids(issues), "set": {"start_date": str(D + DAY)}, "all_or_none": True},
            format="json",
        )
        assert response.status_code == 400 and "après l'échéance" in response.data["error"]

    def test_route_du_front_de_plane(self, session_client, workspace, project, issues, states):
        """Format de IssueService.bulkOperations : les listes s'ajoutent, tout ou rien."""
        label = Label.objects.create(name="Front", project=project, workspace=workspace)
        old = Label.objects.create(name="Ancien", project=project, workspace=workspace)
        tag(issues[0], old)
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/bulk-operation-issues/"
        assert resolve(url).func.view_class.__module__ == "plane_plus.bulk.views"
        response = session_client.post(
            url,
            {
                "issue_ids": ids(issues),
                "properties": {"state_id": str(states["doing"].id), "label_ids": [str(label.id)]},
            },
            format="json",
        )
        assert response.status_code == 200, response.data
        assert labels_of(issues[0]) == {"Ancien", "Front"}
        issues[0].refresh_from_db()
        assert issues[0].state_id == states["doing"].id


# --- 1.11 Dépendances -----------------------------------------------------------------------


@pytest.fixture
def chain(project, admin):
    """Maquettes (1-5 déc.) bloque Intégration (4-10 déc. : conflit), qui bloque Recette (11-12 : respecté)."""
    a = new_issue(project, "Maquettes", start_date=date(2026, 12, 1), target_date=date(2026, 12, 5))
    b = new_issue(project, "Intégration", start_date=date(2026, 12, 4), target_date=date(2026, 12, 10))
    c = new_issue(project, "Recette", start_date=date(2026, 12, 11), target_date=date(2026, 12, 12))
    services.create_dependencies(admin, a, "blocking", [str(b.id)])
    services.create_dependencies(admin, c, "blocked_by", [str(b.id)])
    return a, b, c


@pytest.mark.unit
class TestDependances:
    def test_enregistrement_comme_plane(self, chain):
        a, b, c = chain
        assert IssueRelation.objects.filter(issue=b, related_issue=a, relation_type="blocked_by").exists()
        assert IssueRelation.objects.filter(issue=c, related_issue=b, relation_type="blocked_by").exists()

    def test_conflits_de_dates(self, session_client, workspace, project, chain):
        response = session_client.get(plus(workspace, project, "dependencies/"))
        assert response.status_code == 200
        entries = response.data["dependencies"]
        assert response.data["conflict_count"] == 1 and len(entries) == 2
        conflict = next(e for e in entries if e["conflict"])
        assert conflict["kind"] == "finish_to_start"
        assert (conflict["predecessor"]["name"], conflict["successor"]["name"]) == ("Maquettes", "Intégration")
        assert "commence le 04/12/2026, avant la fin de PRJ-" in conflict["message"]
        only = session_client.get(plus(workspace, project, "dependencies/?conflicts_only=true")).data
        assert [e["id"] for e in only["dependencies"]] == [conflict["id"]]

    def test_meme_jour_est_un_conflit(self, project):
        a = new_issue(project, "A", start_date=D, target_date=D)
        b = new_issue(project, "B", start_date=D, target_date=D + DAY)
        assert services.dependency_conflict("finish_to_start", a, b)
        b.start_date = D + DAY
        assert services.dependency_conflict("finish_to_start", a, b) is None
        assert services.dependency_conflict("start_to_start", b, a)
        assert services.dependency_conflict("finish_to_finish", b, a)
        a.start_date = None
        assert services.dependency_conflict("start_to_start", b, a) is None

    def test_boucle_et_soi_meme_refuses(self, admin, chain):
        a, b, c = chain
        with pytest.raises(services.BulkError, match="circulaire"):
            services.create_dependencies(admin, a, "blocked_by", [str(c.id)])
        with pytest.raises(services.BulkError, match="elle-même"):
            services.create_dependencies(admin, a, "blocking", [str(a.id)])
        with pytest.raises(services.BulkError, match="déjà liées"):
            services.create_dependencies(admin, a, "start_before", [str(b.id)])
        # Recréer la même relation ne fait rien
        services.create_dependencies(admin, a, "blocking", [str(b.id)])
        assert IssueRelation.objects.filter(issue=b, related_issue=a).count() == 1

    def test_activite_creation_et_suppression(self, admin, project, run_activities):
        a, b = new_issue(project, "A"), new_issue(project, "B")
        with run_activities():
            services.create_dependencies(admin, a, "blocking", [str(b.id)])
        assert IssueActivity.objects.filter(issue_id=a.id, field="blocking").exists()
        with run_activities():
            services.remove_relation(admin, a, b.id)
        assert not IssueRelation.objects.filter(issue=b, related_issue=a).exists()


@pytest.mark.unit
class TestRoutesDuGantt:
    """Routes du front (api/plus/bulk/) : tirer une dépendance d'une barre à l'autre, la supprimer."""

    def test_creer_puis_supprimer(self, session_client, workspace, project, issues):
        a, b, c = issues
        url = plus(workspace, project, f"issues/{a.id}/dependencies/")
        created = session_client.post(url, {"relation_type": "blocking", "work_item_ids": [str(b.id)]}, format="json")
        assert created.status_code == 201, created.data
        assert [(d["predecessor"]["id"], d["successor"]["id"]) for d in created.data["dependencies"]] == [
            (str(a.id), str(b.id))
        ]
        session_client.post(
            plus(workspace, project, f"issues/{b.id}/dependencies/"),
            {"relation_type": "blocking", "work_item_ids": [str(c.id)]},
            format="json",
        )
        loop = session_client.post(
            plus(workspace, project, f"issues/{c.id}/dependencies/"),
            {"relation_type": "blocking", "work_item_ids": [str(a.id)]},
            format="json",
        )
        assert loop.status_code == 400 and "circulaire" in loop.data["error"]
        twice = session_client.post(
            plus(workspace, project, f"issues/{b.id}/dependencies/"),
            {"relation_type": "start_before", "work_item_ids": [str(a.id)]},
            format="json",
        )
        assert twice.status_code == 400 and "déjà liées (bloque)" in twice.data["error"]
        # La relation « bloqué par » est enregistrée sur la tâche bloquée
        assert session_client.delete(plus(workspace, project, f"issues/{b.id}/dependencies/{a.id}/")).status_code == 204
        assert not IssueRelation.objects.filter(issue=b, related_issue=a).exists()

    def test_invite_refuse(self, workspace, project, issues, add_member):
        guest = add_member(5)
        url = plus(workspace, project, f"issues/{issues[0].id}/dependencies/")
        body = {"relation_type": "blocking", "work_item_ids": [str(issues[1].id)]}
        assert client_for(guest).post(url, body, format="json").status_code == 403
        assert client_for(guest).get(plus(workspace, project, "dependencies/")).status_code == 403

    def test_tache_archivee_ou_inconnue(self, session_client, workspace, project, issues):
        url = plus(workspace, project, f"issues/{uuid4()}/dependencies/")
        response = session_client.post(
            url, {"relation_type": "blocking", "work_item_ids": [str(issues[1].id)]}, format="json"
        )
        assert response.status_code == 404


@pytest.mark.unit
class TestSdk:
    """Requêtes exactes du SDK plane-sdk 0.3.3 et réponses validées par ses modèles pydantic."""

    def test_routes_servies_par_plane_plus(self, workspace, project, issues):
        i = issues[0].id
        for url in (
            v1(workspace, project, f"work-items/{i}/dependencies/"),
            v1(workspace, project, f"work-items/{i}/dependencies/{uuid4()}/"),
            v1(workspace, project, f"work-items/{i}/work-item-relations/"),
            v1(workspace, project, f"work-items/{i}/work-item-relations/{uuid4()}/"),
            f"/api/v1/workspaces/{workspace.slug}/work-item-relation-definitions/",
            v2(workspace, project, "work-items/bulk-update/"),
            v2(workspace, project, "work-items/bulk-delete/"),
            v2(workspace, project, f"work-items/{i}/dependencies/"),
            v2(workspace, project, f"work-items/{i}/dependencies/{uuid4()}/"),
        ):
            assert resolve(url).func.view_class.__module__ == "plane_plus.bulk.public_views", url

    def test_v1_dependances_outil_workitem_relation(self, api_key_client, workspace, project, issues):
        a, b, c = issues
        base = v1(workspace, project, f"work-items/{a.id}/dependencies/")
        body = CreateWorkItemDependency(relation_type="blocking", work_item_ids=[str(b.id), str(c.id)])
        created = api_key_client.post(base, body.model_dump(exclude_none=True), format="json")
        assert created.status_code == 201, created.data
        rows = [WorkItemWithRelationType.model_validate(r) for r in created.json()]
        assert {r.id for r in rows} == {str(b.id), str(c.id)} and rows[0].relation_type == "blocking"

        listing = WorkItemDependencyResponse.model_validate(api_key_client.get(base).json())
        assert {r.id for r in listing.blocking} == {str(b.id), str(c.id)} and not listing.blocked_by
        other = WorkItemDependencyResponse.model_validate(
            api_key_client.get(v1(workspace, project, f"work-items/{b.id}/dependencies/")).json()
        )
        assert [r.id for r in other.blocked_by] == [str(a.id)]

        assert api_key_client.delete(f"{base}{b.id}/").status_code == 204
        assert api_key_client.delete(f"{base}{b.id}/").status_code == 404
        listing = WorkItemDependencyResponse.model_validate(api_key_client.get(base).json())
        assert [r.id for r in listing.blocking] == [str(c.id)]

    def test_v1_relations_hors_dependances_et_definitions(self, api_key_client, workspace, project, issues, admin):
        a, b, _ = issues
        IssueRelation.objects.create(
            issue=a, related_issue=b, relation_type="relates_to", project=project, workspace=workspace
        )
        base = v1(workspace, project, f"work-items/{a.id}/work-item-relations/")
        grouped = api_key_client.get(base).json()
        assert {k: [WorkItemWithRelationType.model_validate(i).id for i in v] for k, v in grouped.items()} == {
            "relates_to": [str(b.id)],
            "duplicate": [],
        }
        refused = api_key_client.post(base, {"relation_definition_id": str(uuid4())}, format="json")
        assert refused.status_code == 400 and "relation_type" in refused.data["error"]
        definitions = api_key_client.get(f"/api/v1/workspaces/{workspace.slug}/work-item-relation-definitions/")
        assert PaginatedWorkItemRelationDefinitionResponse.model_validate(definitions.json()).results == []
        assert api_key_client.delete(f"{base}{b.id}/").status_code == 204
        assert not IssueRelation.objects.filter(issue=a, related_issue=b).exists()

    def test_v2_dependances(self, api_key_client, workspace, project, issues):
        a, b, _ = issues
        base = v2(workspace, project, f"work-items/{a.id}/dependencies/")
        created = api_key_client.post(
            base, {"relation_type": "start_before", "work_item_ids": [str(b.id)]}, format="json"
        )
        assert created.status_code == 201
        assert WorkItemDependencyList.model_validate(created.json()).start_before == [str(b.id)]
        assert WorkItemDependencyList.model_validate(
            api_key_client.get(v2(workspace, project, f"work-items/{b.id}/dependencies/")).json()
        ).start_after == [str(a.id)]
        refused = api_key_client.post(
            base, {"relation_type": "relates_to", "work_item_ids": [str(b.id)]}, format="json"
        )
        assert refused.status_code == 400 and refused["Content-Type"] == "application/problem+json"
        assert api_key_client.delete(f"{base}{b.id}/").status_code == 204

    def test_v2_modification_en_masse(self, api_key_client, workspace, project, issues, states):
        a, b, c = issues
        label = Label.objects.create(name="L", project=project, workspace=workspace)
        items = [
            {"id": str(a.id), "state_id": str(states["done"].id), "label_ids": [str(label.id)]},
            {"id": str(b.id), "priority": "low", "target_date": "2026-12-24"},
            {"id": str(c.id), "type": "bug"},
            {"id": str(uuid4()), "priority": "low"},
        ]
        response = api_key_client.post(
            v2(workspace, project, "work-items/bulk-update/"), {"items": items, "all_or_none": False}, format="json"
        )
        assert response.status_code == 200, response.data
        model = BulkWriteResponse.model_validate(response.json())
        assert (model.succeeded, model.failed) == (2, 2)
        assert [r.result for r in model.results] == ["updated", "updated", "failed", "failed"]
        assert "type" in model.results[2].detail and model.results[3].code == "not_found"
        a.refresh_from_db()
        assert a.state_id == states["done"].id and labels_of(a) == {"L"}

        aborted = api_key_client.post(
            v2(workspace, project, "work-items/bulk-update/"), {"items": items, "all_or_none": True}, format="json"
        )
        assert aborted.status_code == 409 and aborted["Content-Type"] == "application/problem+json"
        too_many = api_key_client.post(
            v2(workspace, project, "work-items/bulk-update/"), {"items": [{"id": str(a.id)}] * 51}, format="json"
        )
        assert too_many.status_code == 400

    def test_v2_suppression_en_masse(self, api_key_client, workspace, project, issues):
        response = api_key_client.post(
            v2(workspace, project, "work-items/bulk-delete/"),
            {"ids": ids(issues[:2]), "all_or_none": False},
            format="json",
        )
        model = BulkWriteResponse.model_validate(response.json())
        assert [r.result for r in model.results] == ["deleted", "deleted"]
        assert Issue.issue_objects.filter(project=project).count() == 1


@pytest.mark.unit
def test_donnees_de_demonstration(admin, workspace, project, other_project):
    from plane_plus.bulk.demo import run

    ids = run(admin, workspace, [project, other_project])
    assert run(admin, workspace, [project, other_project]) == ids  # idempotent
    graph = services.dependency_graph(other_project)
    assert len(graph["dependencies"]) == 4 and graph["conflict_count"] == 1
    assert graph["dependencies"][1]["successor"]["id"] == ids["gantt_conflict_issue_id"]
