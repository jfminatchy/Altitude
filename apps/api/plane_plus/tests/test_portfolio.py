# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 10 : portefeuille (plane_plus.portfolio) — équipes, initiatives, tableaux de bord, versions."""

from datetime import timedelta
from uuid import uuid4

import pytest
from django.conf import settings
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import Cycle, CycleIssue, Issue, IssueAssignee, Project, ProjectMember, State, User
from plane.db.models import Workspace, WorkspaceMember

from . import sdk_models_portfolio as v1sdk
from . import sdk_models_portfolio_v2 as v2sdk

pytestmark = pytest.mark.skipif(
    "plane_plus.portfolio" not in settings.PLANE_EXTRA_APPS,
    reason="lancer avec PLANE_EXTRA_APPS=…,plane_plus.portfolio",
)

if "plane_plus.portfolio" in settings.PLANE_EXTRA_APPS:
    from plane_plus.portfolio import charts, services
    from plane_plus.portfolio.models import Dashboard, Initiative, Release, Teamspace


# --- Données de test ------------------------------------------------------------------


@pytest.fixture(autouse=True)
def sans_limite_de_debit(monkeypatch):
    """Les tests SDK enchaînent plus d'appels par clé d'API que la limite de Plane n'en permet par minute."""
    from plane.api.rate_limit import ApiKeyRateThrottle

    monkeypatch.setattr(ApiKeyRateThrottle, "allow_request", lambda self, request, view: True)


@pytest.fixture
def make_user(db, workspace):
    def make(role=15, label="membre", ws=None):
        uid = uuid4().hex[:8]
        user = User.objects.create(email=f"{label}-{uid}@exemple.fr", username=f"{label}_{uid}", display_name=label)
        if role is not None:
            WorkspaceMember.objects.create(workspace=ws or workspace, member=user, role=role)
        return user

    return make


@pytest.fixture
def member(make_user):
    return make_user(15, "membre")


@pytest.fixture
def guest(make_user):
    return make_user(5, "invite")


@pytest.fixture
def outsider(make_user):
    return make_user(None, "externe")


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def make_project(workspace, owner, name, identifier, members=()):
    project = Project.objects.create(name=name, identifier=identifier, workspace=workspace, created_by=owner)
    ProjectMember.objects.create(project=project, member=owner, role=20, is_active=True)
    for user, role in members:
        ProjectMember.objects.create(project=project, member=user, role=role, is_active=True)
    for i, g in enumerate(("backlog", "unstarted", "started", "completed", "cancelled")):
        State.objects.create(project=project, workspace=workspace, name=g, group=g, sequence=i)
    return project


@pytest.fixture
def projects(db, workspace, create_user, member, guest):
    a = make_project(workspace, create_user, "Application", "APP", [(member, 15), (guest, 5)])
    b = make_project(workspace, create_user, "Site", "WEB", [(member, 15)])
    secret = make_project(workspace, create_user, "Secret", "SEC")
    return a, b, secret


def issue(project, name="Tâche", group="unstarted", **kw):
    state = State.objects.get(project=project, group=group)
    return Issue.objects.create(name=name, project=project, workspace=project.workspace, state=state, **kw)


def assign(task, user):
    IssueAssignee.objects.create(issue=task, assignee=user, project=task.project, workspace=task.workspace)


def plus(workspace, suffix=""):
    return f"/api/plus/portfolio/workspaces/{workspace.slug}/{suffix}"


def v1(workspace, suffix=""):
    return f"/api/v1/workspaces/{workspace.slug}/{suffix}"


def v2(workspace, suffix=""):
    return f"/api/v2/workspaces/{workspace.slug}/{suffix}"


# --- Fonctionnalités de l'espace --------------------------------------------------------


@pytest.mark.unit
class TestFonctionnalites:
    def test_get_features_sdk(self, api_key_client, workspace):
        response = api_key_client.get(v1(workspace, "features/"))
        assert response.status_code == 200
        feature = v1sdk.WorkspaceFeature.model_validate(response.json())
        assert feature.initiatives and feature.teams and feature.releases
        assert feature.work_item_types is False

    def test_desactiver_les_initiatives_ferme_les_routes(self, api_key_client, workspace):
        response = api_key_client.patch(v1(workspace, "features/"), {"initiatives": False}, format="json")
        assert response.json()["initiatives"] is False
        assert api_key_client.get(v1(workspace, "initiatives/")).status_code == 404
        api_key_client.patch(v1(workspace, "features/"), {"initiatives": True}, format="json")
        assert api_key_client.get(v1(workspace, "initiatives/")).status_code == 200

    def test_fonctionnalite_non_reglable_refusee(self, api_key_client, workspace):
        response = api_key_client.patch(v1(workspace, "features/"), {"work_item_types": True}, format="json")
        assert response.status_code == 400
        assert "ne se règle pas" in response.json()["error"]

    def test_membre_ne_change_pas_les_fonctionnalites(self, workspace, member):
        assert (
            client_for(member).patch(plus(workspace, "features/"), {"teams": False}, format="json").status_code == 403
        )


# --- 2.7 Équipes ------------------------------------------------------------------------


@pytest.mark.unit
class TestEquipes:
    def test_creer_une_equipe(self, workspace, create_user, member, projects):
        team = services.create_team(
            create_user,
            workspace,
            {"name": "Mobile", "member_ids": [str(member.id)], "project_ids": [str(projects[0].id)]},
        )
        assert team.lead_id == create_user.id
        assert set(team.memberships.values_list("member_id", flat=True)) == {create_user.id, member.id}

    def test_nom_unique(self, workspace, create_user):
        services.create_team(create_user, workspace, {"name": "Mobile"})
        with pytest.raises(services.PortfolioError, match="déjà"):
            services.create_team(create_user, workspace, {"name": "mobile"})

    def test_membre_hors_espace_refuse(self, workspace, create_user, outsider):
        with pytest.raises(services.PortfolioError, match="n'est pas membre"):
            services.create_team(create_user, workspace, {"name": "X", "member_ids": [str(outsider.id)]})

    def test_responsable_non_retirable(self, workspace, create_user):
        team = services.create_team(create_user, workspace, {"name": "Mobile"})
        with pytest.raises(services.PortfolioError, match="responsable"):
            services.team_bridge(team, "members", remove=[str(create_user.id)])

    def test_page_d_equipe(self, workspace, create_user, member, projects):
        app, site, secret = projects
        team = services.create_team(
            create_user,
            workspace,
            {"name": "Mobile", "member_ids": [str(member.id)], "project_ids": [str(p.id) for p in projects]},
        )
        late = issue(app, "En retard", "started", target_date=timezone.now().date() - timedelta(days=2))
        assign(late, member)
        assign(issue(site, "À faire"), member)
        issue(app, "Finie", "completed")
        now = timezone.now()
        cycle = Cycle.objects.create(
            name="Sprint",
            owned_by=create_user,
            project=app,
            workspace=workspace,
            start_date=now - timedelta(days=3),
            end_date=now + timedelta(days=4),
        )
        CycleIssue.objects.create(cycle=cycle, issue=late, project=app, workspace=workspace)
        data = services.team_overview(member, team)
        # Le projet « Secret » n'est pas visible par le membre.
        assert {p["identifier"] for p in data["projects"]} == {"APP", "WEB"}
        assert [c["name"] for c in data["cycles"]] == ["Sprint"]
        load = {row["member_id"]: row for row in data["workload"]}[str(member.id)]
        assert load["open"] == 2 and load["overdue"] == 1
        assert {row["name"] for row in data["work_items"]} == {"En retard", "À faire"}
        assert data["overdue_count"] == 1

    def test_droits(self, workspace, create_user, member, guest, outsider):
        body = {"name": "Équipe"}
        assert client_for(member).post(plus(workspace, "teamspaces/"), body, format="json").status_code == 400
        assert client_for(guest).get(plus(workspace, "teamspaces/")).status_code == 403
        assert client_for(outsider).get(plus(workspace, "teamspaces/")).status_code == 403
        created = client_for(create_user).post(plus(workspace, "teamspaces/"), body, format="json")
        assert created.status_code == 201
        team_id = created.json()["id"]
        # Un membre ne modifie pas une équipe dont il n'est pas responsable.
        response = client_for(member).patch(plus(workspace, f"teamspaces/{team_id}/"), {"name": "Autre"}, format="json")
        assert response.status_code == 400
        # Autre espace : introuvable.
        other = Workspace.objects.create(name="Autre", owner=create_user, slug="autre-lot10")
        WorkspaceMember.objects.create(workspace=other, member=create_user, role=20)
        assert (
            client_for(create_user).get(f"/api/plus/portfolio/workspaces/autre-lot10/teamspaces/{team_id}/").status_code
            == 404
        )

    def test_sdk_v1_et_v2(self, api_key_client, workspace, create_user, member, projects):
        url = v1(workspace, "teamspaces/")
        created = v1sdk.Teamspace.model_validate(api_key_client.post(url, {"name": "Plateforme"}, format="json").json())
        listing = v1sdk.PaginatedTeamspaceResponse.model_validate(api_key_client.get(url).json())
        assert [t.name for t in listing.results] == ["Plateforme"]
        added = api_key_client.post(f"{url}{created.id}/members/", {"member_ids": [str(member.id)]}, format="json")
        assert [v1sdk.UserLite.model_validate(u).id for u in added.json()] == [str(member.id)]
        members = v1sdk.PaginatedUserLiteResponse.model_validate(
            api_key_client.get(f"{url}{created.id}/members/").json()
        )
        assert len(members.results) == 2
        response = api_key_client.post(
            f"{url}{created.id}/projects/", {"project_ids": [str(projects[0].id)]}, format="json"
        )
        assert v1sdk.Project.model_validate(response.json()[0]).identifier == "APP"
        v1sdk.PaginatedProjectResponse.model_validate(api_key_client.get(f"{url}{created.id}/projects/").json())
        body = {"member_ids": [str(member.id)]}
        assert api_key_client.delete(f"{url}{created.id}/members/", body, format="json").status_code == 204
        # v2 : enveloppe offset et curseur, member_ids / project_ids dans le PATCH.
        page = v2sdk.OffsetPage[v2sdk.Teamspace].model_validate(api_key_client.get(v2(workspace, "teamspaces/")).json())
        assert page.data[0].project_ids == [str(projects[0].id)]
        cursor = v2sdk.CursorPage[v2sdk.Teamspace].model_validate(
            api_key_client.get(v2(workspace, "teamspaces/?paginate=cursor&per_page=1")).json()
        )
        assert cursor.has_more is False
        body = v2sdk.CreateTeamspace(name="Données", project_ids=[str(projects[1].id)]).model_dump(exclude_none=True)
        made = v2sdk.Teamspace.model_validate(
            api_key_client.post(v2(workspace, "teamspaces/"), body, format="json").json()
        )
        patched = api_key_client.patch(v2(workspace, f"teamspaces/{made.id}/"), {"project_ids": []}, format="json")
        assert v2sdk.Teamspace.model_validate(patched.json()).project_ids == []
        assert api_key_client.delete(v2(workspace, f"teamspaces/{made.id}/")).status_code == 204


# --- 1.19 Initiatives -------------------------------------------------------------------


@pytest.mark.unit
class TestInitiatives:
    def test_avancement_agrege(self, workspace, create_user, member, projects):
        app, site, secret = projects
        issue(app, "a", "completed")
        issue(app, "b", "started")
        issue(app, "c", "cancelled")
        hidden = issue(secret, "secret", "completed")
        loose = issue(site, "Tâche liée", "completed")
        issue(site, "Pas liée")
        initiative = services.create_initiative(
            create_user, workspace, {"name": "Lancement", "project_ids": [str(app.id), str(secret.id)]}
        )
        services.initiative_bridge(initiative, "work_items", add=[str(loose.id), str(hidden.id)])
        mine = services.initiatives_progress(create_user, [initiative])[initiative.id]
        assert (mine["total"], mine["completed"], mine["percent"]) == (5, 3, 75)
        # Le membre ne voit pas le projet « Secret » : ni ses tâches, ni la tâche liée qui en vient.
        theirs = services.initiatives_progress(member, [initiative])[initiative.id]
        assert (theirs["total"], theirs["completed"], theirs["percent"]) == (4, 2, 67)

    def test_dates_et_etat(self, workspace, create_user):
        with pytest.raises(services.PortfolioError, match="précéder"):
            services.create_initiative(
                create_user, workspace, {"name": "X", "start_date": "2027-02-01", "end_date": "2027-01-01"}
            )
        with pytest.raises(services.PortfolioError, match="inconnu"):
            services.create_initiative(create_user, workspace, {"name": "X", "state": "FINI"})

    def test_mises_a_jour(self, workspace, create_user, member):
        initiative = services.create_initiative(create_user, workspace, {"name": "X"})
        update = services.create_initiative_update(member, initiative, {"status": "at_risk", "description": "Retard"})
        with pytest.raises(services.PortfolioError, match="auteur"):
            services.edit_initiative_update(create_user, update, {"status": "on_track"})
        services.edit_initiative_update(member, update, {"status": "on_track"})
        overview = services.initiative_overview(create_user, initiative)
        assert overview["health"] == "on_track"
        url = plus(workspace, f"initiatives/{initiative.id}/updates/{update.id}/")
        assert client_for(member).delete(url).status_code == 204

    def test_tache_d_un_autre_espace_refusee(self, workspace, create_user):
        other = Workspace.objects.create(name="Autre", owner=create_user, slug="autre-ini")
        foreign = make_project(other, create_user, "Ailleurs", "AIL")
        task = issue(foreign)
        initiative = services.create_initiative(create_user, workspace, {"name": "X"})
        with pytest.raises(services.PortfolioError, match="n'existe pas"):
            services.initiative_bridge(initiative, "work_items", add=[str(task.id)])

    def test_droits(self, workspace, create_user, member, guest):
        created = client_for(member).post(plus(workspace, "initiatives/"), {"name": "Init"}, format="json")
        assert created.status_code == 201 and "progress" in created.json()
        assert client_for(guest).get(plus(workspace, "initiatives/")).status_code == 403
        other = client_for(create_user).post(plus(workspace, "initiatives/"), {"name": "Admin"}, format="json").json()
        assert client_for(member).delete(plus(workspace, f"initiatives/{other['id']}/")).status_code == 400
        assert (
            client_for(create_user).delete(plus(workspace, f"initiatives/{created.json()['id']}/")).status_code == 204
        )

    def test_sdk_v1(self, api_key_client, workspace, projects):
        url = v1(workspace, "initiatives/")
        body = v1sdk.CreateInitiative(name="Q1", state="ACTIVE", start_date="2027-01-01").model_dump(
            exclude_none=True, mode="json"
        )
        created = v1sdk.Initiative.model_validate(api_key_client.post(url, body, format="json").json())
        assert created.state.value == "ACTIVE"
        v1sdk.PaginatedInitiativeResponse.model_validate(api_key_client.get(url).json())
        v1sdk.Initiative.model_validate(
            api_key_client.patch(f"{url}{created.id}/", {"end_date": "2027-03-31"}, format="json").json()
        )
        projects_url = f"{url}{created.id}/projects/"
        added = api_key_client.post(projects_url, {"project_ids": [str(projects[0].id)]}, format="json").json()
        assert v1sdk.Project.model_validate(added[0]).identifier == "APP"
        assert len(v1sdk.PaginatedProjectResponse.model_validate(api_key_client.get(projects_url).json()).results) == 1
        assert (
            api_key_client.delete(projects_url, {"project_ids": [str(projects[0].id)]}, format="json").status_code
            == 204
        )
        task = issue(projects[1])
        items_url = f"{url}{created.id}/work-items/"
        added = api_key_client.post(items_url, {"work_item_ids": [str(task.id)]}, format="json").json()
        v1sdk.WorkItem.model_validate(added[0])
        listing = v1sdk.PaginatedWorkItemResponse.model_validate(api_key_client.get(items_url).json())
        assert listing.results[0].id == str(task.id)
        label = v1sdk.InitiativeLabel.model_validate(
            api_key_client.post(f"{url}labels/", {"name": "Stratégie", "color": "#ff0000"}, format="json").json()
        )
        v1sdk.PaginatedInitiativeLabelResponse.model_validate(api_key_client.get(f"{url}labels/").json())
        added = api_key_client.post(f"{url}{created.id}/labels/", {"label_ids": [label.id]}, format="json").json()
        assert v1sdk.InitiativeLabel.model_validate(added[0]).name == "Stratégie"
        v1sdk.PaginatedInitiativeLabelResponse.model_validate(api_key_client.get(f"{url}{created.id}/labels/").json())
        assert api_key_client.delete(f"{url}{created.id}/").status_code == 204

    def test_sdk_v2(self, api_key_client, workspace, projects):
        body = v2sdk.CreateInitiative(name="Q2", state="PLANNED", project_ids=[str(projects[0].id)]).model_dump(
            mode="json", exclude_none=True
        )
        created = v2sdk.Initiative.model_validate(
            api_key_client.post(v2(workspace, "initiatives/"), body, format="json").json()
        )
        assert created.project_ids == [str(projects[0].id)]
        page = v2sdk.OffsetPage[v2sdk.Initiative].model_validate(
            api_key_client.get(v2(workspace, "initiatives/?state__in=PLANNED,ACTIVE")).json()
        )
        assert page.total_count == 1
        bridge = api_key_client.post(
            v2(workspace, f"initiatives/{created.id}/projects/"), {"add": [str(projects[1].id)]}, format="json"
        )
        assert v2sdk.InitiativeChildManageResponse.model_validate(bridge.json()).added == [str(projects[1].id)]
        bridge = api_key_client.post(
            v2(workspace, f"initiatives/{created.id}/projects/"), {"remove": [str(projects[1].id)]}, format="json"
        )
        assert bridge.json()["removed"] == [str(projects[1].id)]
        label = v2sdk.InitiativeLabel.model_validate(
            api_key_client.post(v2(workspace, "initiatives/labels/"), {"name": "Croissance"}, format="json").json()
        )
        v2sdk.OffsetPage[v2sdk.InitiativeLabel].model_validate(
            api_key_client.get(v2(workspace, "initiatives/labels/")).json()
        )
        bridge = api_key_client.post(
            v2(workspace, f"initiatives/{created.id}/labels/"), {"add": [label.id]}, format="json"
        )
        assert bridge.json()["added"] == [label.id]


# --- 2.8 Tableaux de bord ---------------------------------------------------------------


@pytest.fixture
def board_data(workspace, create_user, member, projects):
    app, site, secret = projects
    today = timezone.now().date()
    a = issue(app, "Urgente en retard", "started", priority="urgent", target_date=today - timedelta(days=1))
    assign(a, member)
    issue(app, "Haute", "unstarted", priority="high", target_date=today)
    issue(site, "Finie", "completed", priority="low")
    issue(secret, "Secrète", "started", priority="urgent")
    dashboard = charts.create_dashboard(create_user, workspace, {"name": "Direction"})
    return dashboard, a


@pytest.mark.unit
class TestTableauxDeBord:
    def widget(self, user, dashboard, **data):
        return charts.create_widget(user, dashboard, {"name": "W", "chart_model": "BASIC", **data})

    def test_compteurs_et_repartitions(self, create_user, member, board_data):
        dashboard, _ = board_data
        count = self.widget(create_user, dashboard, chart_type="NUMBER", y_axis_metric="PENDING_WORK_ITEM_COUNT")
        assert charts.chart_data(create_user, count)["value"] == 3
        # Le membre ne voit pas le projet « Secret ».
        assert charts.chart_data(member, count)["value"] == 2
        today = self.widget(create_user, dashboard, chart_type="NUMBER", y_axis_metric="WORK_ITEM_DUE_TODAY_COUNT")
        assert charts.chart_data(create_user, today)["value"] == 1
        pie = self.widget(create_user, dashboard, chart_type="PIE_CHART", x_axis_property="PRIORITY")
        data = {row["key"]: row["count"] for row in charts.chart_data(create_user, pie)["data"]}
        assert data == {"urgent": 2, "high": 1, "low": 1}
        bar = self.widget(
            create_user,
            dashboard,
            chart_type="BAR_CHART",
            chart_model="STACKED",
            x_axis_property="STATE_GROUPS",
            group_by="PROJECTS",
        )
        chart = charts.chart_data(create_user, bar)
        started = next(row for row in chart["data"] if row["key"] == "started")
        assert started["name"] == "En cours" and started["count"] == 2 and len(chart["group_keys"]) == 3
        people = self.widget(create_user, dashboard, chart_type="BAR_CHART", x_axis_property="ASSIGNEES")
        rows = charts.chart_data(create_user, people)["data"]
        assert {row["name"] for row in rows} == {"membre", "Aucun"}

    def test_taches_en_retard_et_filtres(self, create_user, board_data, projects):
        dashboard, late = board_data
        table = self.widget(create_user, dashboard, chart_type="WORK_ITEMS_TABLE", config={"preset": "overdue"})
        chart = charts.chart_data(create_user, table)
        assert [row["id"] for row in chart["data"]] == [str(late.id)] and chart["total_count"] == 1
        charts.update_dashboard(create_user, dashboard, {"project_ids": [str(projects[1].id)]})
        assert charts.chart_data(create_user, table)["total_count"] == 0
        charts.update_dashboard(create_user, dashboard, {"project_ids": [], "filters": {"priority__in": "urgent"}})
        count = self.widget(create_user, dashboard, chart_type="NUMBER", y_axis_metric="WORK_ITEM_COUNT")
        assert charts.chart_data(create_user, count)["value"] == 2

    def test_pql(self, create_user, member, board_data):
        dashboard, _ = board_data
        widget = self.widget(
            create_user,
            dashboard,
            chart_type="NUMBER",
            y_axis_metric="WORK_ITEM_COUNT",
            pql_filters={"stripped": 'priority IN ("urgent", "high") AND stateGroup IN openStates()'},
        )
        assert widget.last_used_filter == "pql_filters"
        assert charts.chart_data(create_user, widget)["value"] == 3
        mine = self.widget(
            create_user,
            dashboard,
            chart_type="NUMBER",
            y_axis_metric="WORK_ITEM_COUNT",
            pql_filters={"stripped": "assignee = currentUser() AND isOverdue()"},
        )
        assert charts.chart_data(member, mine)["value"] == 1
        with pytest.raises(services.PortfolioError, match="AND"):
            charts.pql_q('priority = "urgent" OR priority = "high"', create_user)
        with pytest.raises(services.PortfolioError, match="non pris en charge"):
            charts.pql_q('estimate = "3"', create_user)

    def test_cycles_temps_et_mises_a_jour(self, workspace, create_user, member, board_data, projects):
        dashboard, late = board_data
        now = timezone.now()
        cycle = Cycle.objects.create(
            name="Sprint",
            owned_by=create_user,
            project=projects[0],
            workspace=workspace,
            start_date=now - timedelta(days=1),
            end_date=now + timedelta(days=6),
        )
        CycleIssue.objects.create(cycle=cycle, issue=late, project=projects[0], workspace=workspace)
        cycles = self.widget(create_user, dashboard, chart_type="ACTIVE_CYCLE_PROGRESS_BAR")
        row = charts.chart_data(create_user, cycles)["data"][0]
        assert (row["name"], row["total"], row["started"]) == ("Sprint", 1, 1)
        from plane_plus.worklogs.models import WorkLog

        WorkLog.objects.create(
            workspace=workspace,
            project=projects[0],
            issue=late,
            logged_by=member,
            date=now.date(),
            duration=90,
            created_by=member,
        )
        time = self.widget(create_user, dashboard, chart_type="PLUS_TIME_SPENT", x_axis_property="ASSIGNEES")
        chart = charts.chart_data(create_user, time)
        assert chart["total_minutes"] == 90 and chart["data"][0]["name"] == "membre"
        from plane_plus.pilotage.models import StatusUpdate

        StatusUpdate.objects.create(
            workspace=workspace, project=projects[0], status="at_risk", description="Retard", created_by=create_user
        )
        updates = self.widget(create_user, dashboard, chart_type="PLUS_PROJECT_UPDATES")
        assert charts.chart_data(create_user, updates)["data"][0]["status"] == "at_risk"

    def test_equipe_comme_filtre(self, create_user, workspace, board_data, projects):
        dashboard, _ = board_data
        team = services.create_team(create_user, workspace, {"name": "Web", "project_ids": [str(projects[1].id)]})
        charts.update_dashboard(create_user, dashboard, {"teamspace_id": str(team.id)})
        count = self.widget(create_user, dashboard, chart_type="NUMBER", y_axis_metric="WORK_ITEM_COUNT")
        assert charts.chart_data(create_user, count)["value"] == 1

    def test_widgets_refuses(self, create_user, board_data):
        dashboard, _ = board_data
        with pytest.raises(services.PortfolioError, match="x_axis_property"):
            self.widget(create_user, dashboard, chart_type="BAR_CHART")
        with pytest.raises(services.PortfolioError, match="group_by"):
            self.widget(
                create_user, dashboard, chart_type="BAR_CHART", chart_model="STACKED", x_axis_property="PRIORITY"
            )
        with pytest.raises(services.PortfolioError, match="non disponible"):
            self.widget(create_user, dashboard, chart_type="INTAKE_BREAKDOWN")
        with pytest.raises(services.PortfolioError, match="Filtre inconnu"):
            self.widget(create_user, dashboard, chart_type="NUMBER", y_axis_metric="WORK_ITEM_COUNT", filters={"x": 1})
        assert dashboard.widgets.count() == 0

    def test_partage_et_droits(self, workspace, create_user, member, guest, make_user):
        other = make_user(15, "autre")
        private = charts.create_dashboard(create_user, workspace, {"name": "Privé", "access": 0})
        assert not charts.dashboards_for(member, workspace).filter(id=private.id).exists()
        charts.update_dashboard(create_user, private, {"shared_member_ids": [str(member.id)]})
        assert charts.dashboards_for(member, workspace).filter(id=private.id).exists()
        assert not charts.dashboards_for(other, workspace).filter(id=private.id).exists()
        url = plus(workspace, f"dashboards/{private.id}/")
        assert client_for(other).get(url).status_code == 404
        assert client_for(member).patch(url, {"name": "Moi"}, format="json").status_code == 400
        assert client_for(guest).get(plus(workspace, "dashboards/")).status_code == 403
        copy = client_for(member).post(url + "copy/", {}, format="json")
        assert copy.status_code == 201 and copy.json()["name"] == "Privé (copie)" and copy.json()["can_edit"]

    def test_sdk_v2(self, api_key_client, workspace, create_user, projects):
        board = v2sdk.CreateDashboard(name="Pilotage", access=1, project_ids=[str(projects[0].id)])
        created = v2sdk.Dashboard.model_validate(
            api_key_client.post(
                v2(workspace, "dashboards/"), board.model_dump(mode="json", exclude_none=True), format="json"
            ).json()
        )
        cursor = v2sdk.CursorPage[v2sdk.Dashboard].model_validate(
            api_key_client.get(v2(workspace, "dashboards/?paginate=cursor&search=pilo")).json()
        )
        assert [d.id for d in cursor.data] == [created.id]
        types = v2sdk.WidgetTypeList.model_validate(
            api_key_client.get(v2(workspace, "dashboards/widget-types/")).json()
        )
        assert {t.chart_type for t in types.data if t.available} >= {"BAR_CHART", "NUMBER", "WORK_ITEMS_TABLE"}
        base = v2(workspace, f"dashboards/{created.id}/widgets/")
        body = v2sdk.CreateWidget(
            name="Par priorité",
            chart_type="BAR_CHART",
            chart_model="BASIC",
            x_axis_property="PRIORITY",
            y_axis_metric="WORK_ITEM_COUNT",
            pql_filters={"stripped": "stateGroup IN openStates()"},
            last_used_filter="pql_filters",
        )
        widget = v2sdk.Widget.model_validate(
            api_key_client.post(base, body.model_dump(mode="json", exclude_none=True), format="json").json()
        )
        issue(projects[0], priority="high")
        chart = v2sdk.WidgetChart.model_validate(api_key_client.get(f"{base}{widget.id}/chart/").json())
        assert chart.data[0]["key"] == "high"
        charts_list = v2sdk.WidgetChartResultList.model_validate(api_key_client.get(f"{base}charts/").json())
        assert charts_list.data[0].status == 200
        update = v2sdk.UpdateWidget(group_by=None)
        patched = api_key_client.patch(
            f"{base}{widget.id}/", update.model_dump(mode="json", exclude_unset=True), format="json"
        )
        assert v2sdk.Widget.model_validate(patched.json()).group_by == ""
        v2sdk.OffsetPage[v2sdk.Widget].model_validate(api_key_client.get(base).json())
        refused = api_key_client.post(
            base, {"name": "X", "chart_type": "BAR_CHART", "chart_model": "BASIC"}, format="json"
        )
        assert refused.status_code == 400 and "detail" in refused.json()
        copy = api_key_client.post(v2(workspace, f"dashboards/{created.id}/copy/"), {"name": "Copie"}, format="json")
        assert v2sdk.Dashboard.model_validate(copy.json()).name == "Copie"
        assert api_key_client.delete(v2(workspace, f"dashboards/{created.id}/")).status_code == 204


# --- 1.20 Versions ----------------------------------------------------------------------


@pytest.mark.unit
class TestVersions:
    def test_avancement_et_changements(self, workspace, create_user, member, projects):
        app, site, secret = projects
        done = issue(app, "Connexion", "completed")
        todo = issue(site, "Paiement", "started")
        hidden = issue(secret, "Secret", "completed")
        release = services.create_release(create_user, workspace, {"name": "1.0"})
        services.release_bridge(release, "work_items", add=[str(done.id), str(todo.id), str(hidden.id)])
        assert set(release.projects.values_list("id", flat=True)) == {app.id, site.id, secret.id}
        assert services.releases_progress(create_user, [release])[release.id]["percent"] == 67
        changes = services.release_changes(member, release)
        assert {row["name"] for row in changes["work_items"]} == {"Connexion", "Paiement"}
        notes = services.generate_changelog(member, release)
        assert "APP-" in notes and "Connexion" in notes and "Paiement" not in notes

    def test_derniere_version_unique(self, workspace, create_user):
        first = services.create_release(create_user, workspace, {"name": "1.0", "is_latest": True})
        services.create_release(create_user, workspace, {"name": "1.1", "is_latest": True})
        first.refresh_from_db()
        assert first.is_latest is False

    def test_publier_date_la_version(self, workspace, create_user):
        release = services.create_release(create_user, workspace, {"name": "1.0"})
        services.update_release(create_user, release, {"status": "released"})
        assert release.release_date == timezone.now().date()
        with pytest.raises(services.PortfolioError, match="inconnu"):
            services.update_release(create_user, release, {"status": "fini"})

    def test_droits(self, workspace, create_user, member, guest):
        created = client_for(create_user).post(plus(workspace, "releases/"), {"name": "1.0"}, format="json").json()
        assert client_for(member).delete(plus(workspace, f"releases/{created['id']}/")).status_code == 400
        assert client_for(guest).get(plus(workspace, "releases/")).status_code == 403
        comment = (
            client_for(member)
            .post(plus(workspace, f"releases/{created['id']}/comments/"), {"comment_html": "<p>Vu</p>"}, format="json")
            .json()
        )
        url = plus(workspace, f"releases/{created['id']}/comments/{comment['id']}/")
        assert client_for(create_user).patch(url, {"comment_html": "<p>Non</p>"}, format="json").status_code == 400
        assert client_for(create_user).delete(url).status_code == 204

    def test_sdk_v1(self, api_key_client, workspace, projects):
        tag = v1sdk.ReleaseTag.model_validate(
            api_key_client.post(
                v1(workspace, "releases/tags/"), {"version": "v1.0.0", "git_tag": "v1.0.0"}, format="json"
            ).json()
        )
        v1sdk.ReleaseTag.model_validate(api_key_client.get(v1(workspace, "releases/tags/version:v1.0.0/")).json())
        v1sdk.PaginatedReleaseTagResponse.model_validate(api_key_client.get(v1(workspace, "releases/tags/")).json())
        body = v1sdk.CreateRelease(
            name="Printemps", tag=tag.id, status="unreleased", release_date="2027-04-01"
        ).model_dump(exclude_none=True)
        url = v1(workspace, "releases/")
        release = v1sdk.Release.model_validate(api_key_client.post(url, body, format="json").json())
        assert release.tag == tag.id and release.release_date == "2027-04-01"
        v1sdk.PaginatedReleaseResponse.model_validate(api_key_client.get(url).json())
        task = issue(projects[0])
        items = f"{url}{release.id}/work-items/"
        body = v1sdk.AddReleaseWorkItems(work_item_ids=[str(task.id)]).model_dump()
        assert api_key_client.post(items, body, format="json").status_code == 201
        listing = v1sdk.PaginatedReleaseWorkItemResponse.model_validate(api_key_client.get(items).json())
        assert listing.results[0].project_id == str(projects[0].id)
        assert api_key_client.delete(items, body, format="json").status_code == 204
        label = v1sdk.ReleaseLabel.model_validate(
            api_key_client.post(
                url + "labels/", v1sdk.CreateReleaseLabel(name="Sécurité").model_dump(exclude_none=True), format="json"
            ).json()
        )
        v1sdk.PaginatedReleaseLabelResponse.model_validate(api_key_client.get(url + "labels/").json())
        body = v1sdk.AddReleaseItemLabel(label_ids=[label.id]).model_dump()
        attached = api_key_client.post(f"{url}{release.id}/labels/", body, format="json").json()
        assert v1sdk.ReleaseLabel.model_validate(attached[0]).name == "Sécurité"
        v1sdk.PaginatedReleaseLabelResponse.model_validate(api_key_client.get(f"{url}{release.id}/labels/").json())
        changelog = v1sdk.ReleaseChangelog.model_validate(api_key_client.get(f"{url}{release.id}/changelog/").json())
        assert changelog.release == release.id
        body = v1sdk.UpdateReleaseChangelog(description_html="<p>Nouveautés</p>").model_dump(exclude_none=True)
        changed = api_key_client.patch(f"{url}{release.id}/changelog/", body, format="json").json()
        assert v1sdk.ReleaseChangelog.model_validate(changed).changelog["description_html"] == "<p>Nouveautés</p>"
        comment = api_key_client.post(
            f"{url}{release.id}/comments/", {"comment_html": "<p>OK</p>"}, format="json"
        ).json()
        v1sdk.ReleaseComment.model_validate(comment)
        v1sdk.PaginatedReleaseCommentResponse.model_validate(api_key_client.get(f"{url}{release.id}/comments/").json())
        link = api_key_client.post(
            f"{url}{release.id}/links/", {"url": "https://exemple.fr/notes"}, format="json"
        ).json()
        v1sdk.ReleaseLink.model_validate(link)
        v1sdk.PaginatedReleaseLinkResponse.model_validate(api_key_client.get(f"{url}{release.id}/links/").json())
        refused = api_key_client.post(f"{url}{release.id}/links/", {"url": "ftp://x"}, format="json")
        assert refused.status_code == 400

    def test_sdk_v2(self, api_key_client, workspace, projects):
        body = v2sdk.CreateRelease(name="Été", status="released", is_prerelease=True).model_dump(
            mode="json", exclude_none=True
        )
        release = v2sdk.Release.model_validate(
            api_key_client.post(v2(workspace, "releases/"), body, format="json").json()
        )
        assert release.release_date is not None
        page = v2sdk.OffsetPage[v2sdk.Release].model_validate(
            api_key_client.get(v2(workspace, "releases/?status__in=released&is_prerelease=true")).json()
        )
        assert page.total_count == 1
        task = issue(projects[1])
        bridge = api_key_client.post(
            v2(workspace, f"releases/{release.id}/work-items/"), {"add": [str(task.id)]}, format="json"
        )
        assert v2sdk.ReleaseChildManageResult.model_validate(bridge.json()).added == [str(task.id)]
        label = v2sdk.ReleaseLabel.model_validate(
            api_key_client.post(
                v2(workspace, "releases/labels/"), {"name": "UI", "sort_order": 3}, format="json"
            ).json()
        )
        bridge = api_key_client.post(
            v2(workspace, f"releases/{release.id}/labels/"), {"add": [label.id]}, format="json"
        )
        assert bridge.json()["added"] == [label.id]
        v2sdk.ReleaseTag.model_validate(
            api_key_client.post(v2(workspace, "releases/tags/"), {"version": "2.0"}, format="json").json()
        )
        v2sdk.OffsetPage[v2sdk.ReleaseTag].model_validate(
            api_key_client.get(v2(workspace, "releases/tags/?version=2.0")).json()
        )
        v2sdk.ReleaseChangelog.model_validate(
            api_key_client.get(v2(workspace, f"releases/{release.id}/changelog/")).json()
        )
        comment = api_key_client.post(
            v2(workspace, f"releases/{release.id}/comments/"), {"comment_html": "<p>Go</p>"}, format="json"
        ).json()
        reply = api_key_client.post(
            v2(workspace, f"releases/{release.id}/comments/"),
            {"comment_html": "<p>Ok</p>", "parent_id": comment["id"]},
            format="json",
        ).json()
        assert v2sdk.ReleaseComment.model_validate(reply).parent_id == comment["id"]
        v2sdk.ReleaseLink.model_validate(
            api_key_client.post(
                v2(workspace, f"releases/{release.id}/links/"), {"title": "Notes", "url": "https://x.fr"}, format="json"
            ).json()
        )
        v2sdk.CursorPage[v2sdk.ReleaseLink].model_validate(
            api_key_client.get(v2(workspace, f"releases/{release.id}/links/?paginate=cursor")).json()
        )


# --- Clé d'API sur les routes plus et données de démonstration -------------------------------


@pytest.mark.unit
class TestDivers:
    def test_cle_d_api_sur_les_routes_plus(self, api_key_client, workspace, projects):
        team = api_key_client.post(plus(workspace, "teamspaces/"), {"name": "API"}, format="json").json()
        assert api_key_client.get(plus(workspace, f"teamspaces/{team['id']}/overview/")).status_code == 200
        release = api_key_client.post(plus(workspace, "releases/"), {"name": "API"}, format="json").json()
        assert "progress" in release
        assert api_key_client.post(plus(workspace, f"releases/{release['id']}/changelog/")).status_code == 200

    def test_sans_authentification(self, api_client, workspace):
        assert api_client.get(v1(workspace, "initiatives/")).status_code in (401, 403)

    def test_demo_relancable(self, workspace, create_user):
        from plane_plus.portfolio import demo

        app = make_project(workspace, create_user, "Application mobile", "MOB")
        site = make_project(workspace, create_user, "Site vitrine", "VIT")
        ids = demo.run(create_user, workspace, [app, site])
        again = demo.run(create_user, workspace, [app, site])
        assert ids == again
        assert Teamspace.objects.filter(workspace=workspace).count() == 1
        assert Initiative.objects.filter(workspace=workspace).count() == 1
        assert Release.objects.filter(workspace=workspace).count() == 2
        dashboard = Dashboard.objects.get(id=ids["portfolio_dashboard_id"])
        for result in charts.charts(create_user, dashboard):
            assert result["status"] == 200, result
