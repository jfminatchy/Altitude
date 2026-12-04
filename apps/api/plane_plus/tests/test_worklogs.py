# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 3 : temps passé (plane_plus.worklogs) — saisie, feuilles de temps, validation, routes du SDK."""

from datetime import datetime, timedelta
from typing import Generic, Literal, TypeVar
from uuid import uuid4

import pytest
from django.conf import settings
from django.urls import resolve
from pydantic import BaseModel, ConfigDict, Field
from rest_framework.test import APIClient

from plane.db.models import Issue, Project, ProjectMember, State, User, Workspace, WorkspaceMember

pytestmark = pytest.mark.skipif(
    "plane_plus.worklogs" not in settings.PLANE_EXTRA_APPS,
    reason="lancer avec PLANE_EXTRA_APPS=...,plane_plus.worklogs",
)

if "plane_plus.worklogs" in settings.PLANE_EXTRA_APPS:
    from plane_plus.worklogs import services
    from plane_plus.worklogs.models import TimesheetDecision, TimesheetSubmission, WorkLog

DAY = timedelta(days=1)


# --- Modèles pydantic du SDK plane-sdk 0.3.3, recopiés à l'identique ---------------------
# (le SDK s'appelle aussi « plane » : il ne peut pas être installé à côté de Plane)


class WorkItemWorkLog(BaseModel):  # plane/models/work_items.py (v1)
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    description: str | None = None
    duration: int | None = None
    created_by: str | None = None
    updated_by: str | None = None
    project_id: str | None = None
    workspace_id: str | None = None
    logged_by: str | None = None


class ProjectWorklogSummary(BaseModel):  # plane/models/projects.py (v1)
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    issue_id: str = Field(...)
    duration: int = Field(...)


class WorkItemWorklog(BaseModel):  # plane/models/v2/work_items.py
    model_config = ConfigDict(extra="allow")

    id: str
    created_at: datetime | None = None
    created_by_id: str | None = None
    description: str | None = None
    duration: int | None = None
    logged_by_id: str | None = None
    updated_at: datetime | None = None
    work_item_id: str | None = None


class WorklogSummaryEntry(BaseModel):  # plane/models/v2/worklogs_summary.py
    model_config = ConfigDict(extra="allow")

    work_item_id: str
    duration: int


T = TypeVar("T", bound=BaseModel)


class OffsetStyle(BaseModel):  # plane/models/v2/common.py
    style: Literal["offset"]


class CursorStyle(BaseModel):
    style: Literal["cursor"]


class OffsetPage(BaseModel, Generic[T]):
    model_config = ConfigDict(extra="allow")

    data: list[T]
    pagination: OffsetStyle
    next: int | None = None
    previous: int | None = None
    total_count: int | None = None


class CursorPage(BaseModel, Generic[T]):
    model_config = ConfigDict(extra="allow")

    data: list[T]
    pagination: CursorStyle
    has_more: bool = False
    next_cursor: str | None = None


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
def project(db, workspace, admin):
    project = Project.objects.create(name="Projet", identifier="PRJ", workspace=workspace, created_by=admin)
    ProjectMember.objects.create(project=project, member=admin, role=20, is_active=True)
    State.objects.create(name="À faire", project=project, workspace=workspace, group="unstarted", default=True)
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


@pytest.fixture
def issue(project):
    return Issue.objects.create(name="Écran de connexion", project=project, workspace=project.workspace)


@pytest.fixture
def today(project):
    return services.project_today(project)


@pytest.fixture
def last_week(today):
    return services.week_start(today) - 7 * DAY


def log(issue, user, minutes=60, day=None, **kwargs):
    return services.create_worklog(issue, user, minutes, kwargs.pop("description", "Travail"), day=day, **kwargs)


def plus(workspace, suffix):
    return f"/api/plus/worklogs/workspaces/{workspace.slug}/{suffix}"


def v1(workspace, project, suffix):
    return f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/{suffix}"


def v2(workspace, project, suffix):
    return f"/api/v2/workspaces/{workspace.slug}/projects/{project.id}/{suffix}"


# --- 3.1 Saisie ---------------------------------------------------------------------------


@pytest.mark.unit
class TestSaisie:
    def test_saisie_par_defaut_aujourdhui_pour_soi(self, issue, admin, today):
        entry = log(issue, admin, 90)
        assert (entry.date, entry.duration, entry.logged_by_id) == (today, 90, admin.id)
        assert entry.project_id == issue.project_id and entry.created_by_id == admin.id

    def test_refuse_une_date_future(self, issue, admin, today):
        with pytest.raises(services.WorklogError, match="future"):
            log(issue, admin, 30, day=today + DAY)

    @pytest.mark.parametrize("minutes", [0, -5, 1441, "abc"])
    def test_refuse_une_duree_invalide(self, issue, admin, minutes):
        with pytest.raises(services.WorklogError, match="durée"):
            log(issue, admin, minutes)

    def test_total_dune_journee_limite_a_24_heures(self, issue, admin, today):
        log(issue, admin, 1000, day=today)
        with pytest.raises(services.WorklogError, match="24 heures"):
            log(issue, admin, 500, day=today)

    def test_refuse_une_tache_archivee(self, issue, admin):
        from django.utils import timezone

        Issue.objects.filter(id=issue.id).update(archived_at=timezone.now())
        issue.refresh_from_db()
        with pytest.raises(services.WorklogError, match="archivée"):
            log(issue, admin)

    def test_un_membre_ne_saisit_pas_pour_un_autre(self, issue, member, admin):
        with pytest.raises(services.WorklogForbidden):
            log(issue, member, logged_by_id=admin.id)

    def test_un_administrateur_saisit_pour_un_membre(self, issue, member, admin):
        entry = log(issue, admin, logged_by_id=member.id)
        assert entry.logged_by_id == member.id and entry.created_by_id == admin.id

    def test_un_administrateur_ne_saisit_pas_pour_un_non_membre(self, issue, admin, workspace):
        outsider = make_user("externe")
        WorkspaceMember.objects.create(workspace=workspace, member=outsider, role=15)
        with pytest.raises(services.WorklogError, match="pas membre"):
            log(issue, admin, logged_by_id=outsider.id)

    def test_un_membre_ne_modifie_pas_le_temps_dun_autre(self, issue, member, admin):
        entry = log(issue, admin)
        with pytest.raises(services.WorklogForbidden):
            services.update_worklog(entry, member, {"duration": 10})
        with pytest.raises(services.WorklogForbidden):
            services.delete_worklog(entry, member)

    def test_un_administrateur_modifie_le_temps_dun_membre(self, issue, member, admin, today):
        entry = log(issue, member, 30)
        services.update_worklog(entry, admin, {"duration": 45, "description": " Revu ", "date": today - DAY})
        entry.refresh_from_db()
        assert (entry.duration, entry.description, entry.date, entry.updated_by_id) == (
            45,
            "Revu",
            today - DAY,
            admin.id,
        )

    def test_totaux_par_tache_du_projet(self, issue, project, admin, member):
        second = Issue.objects.create(name="Autre", project=project, workspace=project.workspace)
        log(issue, admin, 30)
        log(issue, member, 45)
        log(second, admin, 15)
        totals = {r["issue_id"]: r["duration"] for r in services.project_issue_totals(project.id)}
        assert totals == {str(issue.id): 75, str(second.id): 15}

    def test_tache_supprimee_exclue_des_totaux(self, issue, project, admin):
        from django.utils import timezone

        log(issue, admin, 30)
        Issue.all_objects.filter(id=issue.id).update(deleted_at=timezone.now())
        assert services.project_issue_totals(project.id) == []


# --- 3.1 Feuilles de temps ----------------------------------------------------------------


@pytest.mark.unit
class TestFeuilles:
    def test_semaine_dune_personne(self, workspace, issue, admin, last_week):
        log(issue, admin, 60, day=last_week)
        log(issue, admin, 30, day=last_week)
        log(issue, admin, 120, day=last_week + 2 * DAY)
        sheet = services.user_timesheet(workspace, admin, admin, last_week + 3 * DAY)
        assert sheet["week_start"] == last_week.isoformat() and len(sheet["days"]) == 7
        assert sheet["rows"][0]["minutes"] == [90, 0, 120, 0, 0, 0, 0]
        assert sheet["day_totals"][0] == 90 and sheet["total"] == 210
        assert sheet["projects"][0]["total"] == 210 and sheet["projects"][0]["submission"] is None

    def test_un_membre_ne_voit_pas_la_semaine_dun_autre(self, workspace, member, admin):
        with pytest.raises(services.WorklogForbidden):
            services.user_timesheet(workspace, member, admin, services.project_today(Project.objects.first()))

    def test_un_administrateur_ne_voit_que_ses_projets(self, workspace, project, add_member, admin, today):
        # « chef » administre project ; le membre a aussi du temps sur other (que chef n'administre pas)
        other = Project.objects.create(name="Autre", identifier="AUT", workspace=workspace, created_by=admin)
        State.objects.create(name="À faire", project=other, workspace=workspace, group="unstarted", default=True)
        chef = add_member(20)
        worker = add_member(15)
        ProjectMember.objects.create(project=other, member=worker, role=15, is_active=True)
        log(Issue.objects.create(name="A", project=project, workspace=workspace), worker, 30, day=today)
        log(Issue.objects.create(name="B", project=other, workspace=workspace), worker, 45, day=today)
        sheet = services.user_timesheet(workspace, chef, worker, today)
        assert sheet["total"] == 30 and [p["project_identifier"] for p in sheet["projects"]] == ["PRJ"]

    def test_semaine_dun_projet(self, project, issue, admin, member, last_week):
        log(issue, admin, 60, day=last_week)
        log(issue, member, 30, day=last_week + DAY)
        services.submit_week(project.workspace, member, last_week)
        sheet = services.project_timesheet(project, last_week)
        by_user = {r["user_id"]: r for r in sheet["rows"]}
        assert by_user[str(member.id)]["minutes"][1] == 30
        assert by_user[str(member.id)]["submission"]["status"] == "submitted"
        assert by_user[str(admin.id)]["submission"] is None
        assert sheet["total"] == 90

    def test_temps_visibles(self, workspace, issue, admin, member):
        mine = log(issue, member, 30)
        theirs = log(issue, admin, 45)
        assert set(services.visible_worklogs(member.id, workspace.id)) == {mine}
        assert set(services.visible_worklogs(admin.id, workspace.id)) == {mine, theirs}


# --- 3.2 Validation ------------------------------------------------------------------------


@pytest.mark.unit
class TestValidation:
    def test_soumission_verrouille_la_semaine(self, workspace, issue, member, last_week):
        entry = log(issue, member, 60, day=last_week)
        [sub] = services.submit_week(workspace, member, last_week)
        assert (sub.status, sub.total_minutes) == ("submitted", 60)
        with pytest.raises(services.WorklogError, match="attente de validation"):
            log(issue, member, 10, day=last_week + DAY)
        with pytest.raises(services.WorklogError, match="attente de validation"):
            services.update_worklog(entry, member, {"duration": 30})
        with pytest.raises(services.WorklogError, match="attente de validation"):
            services.delete_worklog(entry, member)

    def test_retrait_deverrouille(self, workspace, issue, member, last_week):
        log(issue, member, 60, day=last_week)
        services.submit_week(workspace, member, last_week)
        [sub] = services.withdraw_week(workspace, member, last_week)
        assert sub.status == "draft"
        log(issue, member, 10, day=last_week)

    def test_semaine_validee_non_modifiable_puis_rouverte(self, workspace, issue, member, admin, last_week, today):
        entry = log(issue, member, 60, day=last_week)
        [sub] = services.submit_week(workspace, member, last_week)
        services.decide(sub, admin, TimesheetDecision.ACTION_APPROVE)
        with pytest.raises(services.WorklogError, match="validée"):
            services.update_worklog(entry, admin, {"duration": 30})
        # déplacer une saisie vers une semaine validée est refusé aussi
        other = log(issue, member, 15, day=today)
        with pytest.raises(services.WorklogError, match="validée"):
            services.update_worklog(other, member, {"date": last_week.isoformat()})
        services.decide(sub, admin, TimesheetDecision.ACTION_REOPEN, "Correction demandée")
        services.update_worklog(entry, member, {"duration": 30})
        actions = list(sub.decisions.values_list("action", flat=True))
        assert actions == ["submit", "approve", "reopen"]

    def test_refus_avec_motif_obligatoire_puis_nouvelle_soumission(self, workspace, issue, member, admin, last_week):
        log(issue, member, 60, day=last_week)
        [sub] = services.submit_week(workspace, member, last_week)
        with pytest.raises(services.WorklogError, match="motif"):
            services.decide(sub, admin, TimesheetDecision.ACTION_REJECT, "  ")
        services.decide(sub, admin, TimesheetDecision.ACTION_REJECT, "Il manque le vendredi")
        sub.refresh_from_db()
        assert (sub.status, sub.reason, sub.decided_by_id) == ("rejected", "Il manque le vendredi", admin.id)
        log(issue, member, 30, day=last_week + 4 * DAY)  # semaine refusée : de nouveau modifiable
        [again] = services.submit_week(workspace, member, last_week)
        assert again.id == sub.id and again.total_minutes == 90 and again.reason == ""
        history = services.submission_data(again, with_history=True)["history"]
        assert [h["action"] for h in history] == ["submit", "reject", "submit"]
        assert history[1]["reason"] == "Il manque le vendredi"

    def test_rien_a_soumettre(self, workspace, member, last_week):
        with pytest.raises(services.WorklogError, match="rien à soumettre"):
            services.submit_week(workspace, member, last_week)

    def test_semaine_a_venir(self, workspace, member, today):
        with pytest.raises(services.WorklogError, match="à venir"):
            services.submit_week(workspace, member, today + 14 * DAY)

    def test_double_soumission(self, workspace, issue, member, last_week):
        log(issue, member, 60, day=last_week)
        services.submit_week(workspace, member, last_week)
        with pytest.raises(services.WorklogError, match="déjà soumise"):
            services.submit_week(workspace, member, last_week)

    def test_soumission_par_projet(self, workspace, issue, member, other_project, last_week):
        ProjectMember.objects.create(project=other_project, member=member, role=15, is_active=True)
        log(issue, member, 60, day=last_week)
        log(Issue.objects.create(name="X", project=other_project, workspace=workspace), member, 30, day=last_week)
        [sub] = services.submit_week(workspace, member, last_week, project_id=other_project.id)
        assert sub.project_id == other_project.id
        assert TimesheetSubmission.objects.filter(user=member).count() == 1
        assert len(services.submit_week(workspace, member, last_week)) == 1  # le reste de la semaine

    def test_un_membre_ne_decide_pas(self, workspace, issue, member, admin, last_week):
        log(issue, admin, 60, day=last_week)
        [sub] = services.submit_week(workspace, admin, last_week)
        with pytest.raises(services.WorklogForbidden):
            services.decide(sub, member, TimesheetDecision.ACTION_APPROVE)

    def test_pas_dauto_validation_sil_y_a_un_autre_administrateur(self, workspace, issue, admin, add_member, last_week):
        log(issue, admin, 60, day=last_week)
        [sub] = services.submit_week(workspace, admin, last_week)
        services.decide(sub, admin, TimesheetDecision.ACTION_APPROVE)  # seul administrateur : permis
        services.decide(sub, admin, TimesheetDecision.ACTION_REOPEN)
        add_member(20)
        [sub] = services.submit_week(workspace, admin, last_week)
        with pytest.raises(services.WorklogError, match="propre semaine"):
            services.decide(sub, admin, TimesheetDecision.ACTION_APPROVE)

    def test_decision_sur_une_semaine_non_soumise(self, workspace, issue, member, admin, last_week):
        log(issue, member, 60, day=last_week)
        [sub] = services.submit_week(workspace, member, last_week)
        services.withdraw_week(workspace, member, last_week)
        sub.refresh_from_db()
        with pytest.raises(services.WorklogError, match="pas en attente"):
            services.decide(sub, admin, TimesheetDecision.ACTION_APPROVE)
        with pytest.raises(services.WorklogError, match="Seule une semaine validée"):
            services.decide(sub, admin, TimesheetDecision.ACTION_REOPEN)

    def test_file_de_validation_dun_administrateur(self, workspace, issue, member, admin, add_member, last_week):
        log(issue, member, 60, day=last_week)
        services.submit_week(workspace, member, last_week)
        assert services.approvals(workspace, admin).count() == 1
        assert services.approvals(workspace, member).count() == 0
        assert services.approvals(workspace, admin, status="approved").count() == 0


# --- API : routes plus (front et MCP) -----------------------------------------------------


@pytest.mark.unit
class TestApiPlus:
    def test_saisie_et_liste_dans_le_detail_dune_tache(self, session_client, workspace, project, issue, today):
        url = plus(workspace, f"projects/{project.id}/issues/{issue.id}/worklogs/")
        created = session_client.post(url, {"duration": 75, "description": "Maquette"}, format="json")
        assert created.status_code == 201, created.data
        assert created.data["date"] == today.isoformat() and created.data["can_edit"] is True
        listing = session_client.get(url)
        assert listing.status_code == 200
        assert listing.data["total"] == 75 and listing.data["can_log"] and listing.data["is_admin"]
        assert listing.data["logs"][0]["logged_by_name"]

        detail = f"{url}{created.data['id']}/"
        assert session_client.patch(detail, {"duration": 80}, format="json").data["duration"] == 80
        assert session_client.delete(detail).status_code == 204
        assert not WorkLog.objects.exists()

    def test_refus_metier_en_400_lisible(self, session_client, workspace, project, issue):
        url = plus(workspace, f"projects/{project.id}/issues/{issue.id}/worklogs/")
        response = session_client.post(url, {"duration": 0}, format="json")
        assert response.status_code == 400 and "durée" in response.data["error"]

    def test_modifier_le_temps_dun_autre_en_403(self, workspace, project, issue, admin, member):
        entry = log(issue, admin)
        url = plus(workspace, f"projects/{project.id}/issues/{issue.id}/worklogs/{entry.id}/")
        response = client_for(member).patch(url, {"duration": 5}, format="json")
        assert response.status_code == 403
        listing = client_for(member).get(plus(workspace, f"projects/{project.id}/issues/{issue.id}/worklogs/"))
        assert listing.data["logs"][0]["can_edit"] is False

    @pytest.mark.parametrize("role", [5])
    def test_invite_refuse(self, workspace, project, issue, add_member, role):
        guest = add_member(role, workspace_role=5)
        url = plus(workspace, f"projects/{project.id}/issues/{issue.id}/worklogs/")
        assert client_for(guest).get(url).status_code == 403
        assert client_for(guest).post(url, {"duration": 5}, format="json").status_code == 403

    def test_non_membre_du_projet_refuse(self, workspace, project, issue):
        outsider = make_user("externe")
        WorkspaceMember.objects.create(workspace=workspace, member=outsider, role=15)
        url = plus(workspace, f"projects/{project.id}/issues/{issue.id}/worklogs/")
        assert client_for(outsider).get(url).status_code == 403

    def test_autre_espace_refuse(self, workspace, project, issue):
        stranger = make_user("ailleurs")
        other = Workspace.objects.create(name="Ailleurs", owner=stranger, slug=f"ailleurs-{uuid4().hex[:6]}")
        WorkspaceMember.objects.create(workspace=other, member=stranger, role=20)
        client = client_for(stranger)
        assert client.get(plus(workspace, "timesheet/")).status_code == 403
        assert client.get(plus(workspace, f"projects/{project.id}/issues/{issue.id}/worklogs/")).status_code == 403
        # même avec son propre espace dans l'URL, la tâche d'un autre espace est introuvable
        url = f"/api/plus/worklogs/workspaces/{other.slug}/projects/{project.id}/issues/{issue.id}/worklogs/"
        assert client.get(url).status_code == 403

    def test_feuille_soumission_validation(self, workspace, project, issue, admin, member, last_week):
        log(issue, member, 120, day=last_week)
        client = client_for(member)
        sheet = client.get(plus(workspace, f"timesheet/?week={last_week.isoformat()}"))
        assert sheet.status_code == 200 and sheet.data["total"] == 120
        submitted = client.post(plus(workspace, "timesheet/submit/"), {"week": last_week.isoformat()}, format="json")
        assert submitted.status_code == 200 and submitted.data[0]["status"] == "submitted"
        sub_id = submitted.data[0]["id"]

        admin_client = client_for(admin)
        queue = admin_client.get(plus(workspace, "approvals/"))
        assert [s["id"] for s in queue.data] == [sub_id] and queue.data[0]["history"][0]["action"] == "submit"
        assert client.get(plus(workspace, "approvals/")).data == []
        assert client.post(plus(workspace, f"submissions/{sub_id}/approve/")).status_code == 403

        refused = admin_client.post(plus(workspace, f"submissions/{sub_id}/reject/"), {}, format="json")
        assert refused.status_code == 400 and "motif" in refused.data["error"]
        rejected = admin_client.post(
            plus(workspace, f"submissions/{sub_id}/reject/"), {"reason": "Détail manquant"}, format="json"
        )
        assert rejected.status_code == 200 and rejected.data["status"] == "rejected"

        detail = client.get(plus(workspace, f"submissions/{sub_id}/"))
        assert detail.status_code == 200 and detail.data["reason"] == "Détail manquant"
        assert detail.data["logs"][0]["issue_identifier"] == f"PRJ-{issue.sequence_id}"
        assert detail.data["current_total_minutes"] == 120

        resubmitted = client.post(plus(workspace, "timesheet/submit/"), {"week": last_week.isoformat()}, format="json")
        assert resubmitted.status_code == 200
        approved = admin_client.post(plus(workspace, f"submissions/{sub_id}/approve/"))
        assert approved.data["status"] == "approved" and len(approved.data["history"]) == 4
        assert admin_client.get(plus(workspace, "approvals/?status=all")).data[0]["status"] == "approved"
        assert admin_client.get(plus(workspace, "approvals/?status=bidon")).status_code == 400

    def test_semaine_dun_autre_membre_masquee(self, workspace, project, issue, member, add_member, last_week):
        log(issue, member, 60, day=last_week)
        [sub] = services.submit_week(workspace, member, last_week)
        colleague = add_member(15)
        client = client_for(colleague)
        assert client.get(plus(workspace, f"submissions/{sub.id}/")).status_code == 404
        assert client.get(plus(workspace, f"timesheet/?user={member.id}")).status_code == 403

    def test_retrait(self, workspace, issue, member, last_week):
        log(issue, member, 60, day=last_week)
        client = client_for(member)
        client.post(plus(workspace, "timesheet/submit/"), {"week": last_week.isoformat()}, format="json")
        response = client.post(plus(workspace, "timesheet/withdraw/"), {"week": last_week.isoformat()}, format="json")
        assert response.status_code == 200 and response.data[0]["status"] == "draft"
        again = client.post(plus(workspace, "timesheet/withdraw/"), {"week": last_week.isoformat()}, format="json")
        assert again.status_code == 400

    def test_feuille_du_projet_reservee_aux_administrateurs(self, workspace, project, issue, admin, member, today):
        log(issue, member, 30)
        url = plus(workspace, f"projects/{project.id}/timesheet/?week={today.isoformat()}")
        assert client_for(member).get(url).status_code == 403
        response = client_for(admin).get(url)
        assert response.status_code == 200 and response.data["total"] == 30

    def test_acces(self, workspace, project, other_project, member):
        response = client_for(member).get(plus(workspace, "access/"))
        assert response.status_code == 200
        assert [(p["identifier"], p["is_admin"]) for p in response.data["projects"]] == [("PRJ", False)]
        assert response.data["pending_approvals"] == 0

    def test_date_invalide(self, session_client, workspace):
        response = session_client.get(plus(workspace, "timesheet/?week=demain"))
        assert response.status_code == 400 and "AAAA-MM-JJ" in response.data["error"]

    def test_cle_api_acceptee(self, api_key_client, workspace, project, issue):
        url = plus(workspace, f"projects/{project.id}/issues/{issue.id}/worklogs/")
        assert api_key_client.post(url, {"duration": 15}, format="json").status_code == 201
        assert api_key_client.get(plus(workspace, "timesheet/")).data["total"] == 15


# --- API compatible SDK plane-sdk (v1 et v2) ---------------------------------------------


@pytest.mark.unit
class TestSdkV1:
    """Requêtes exactes de plane.api.work_items.work_logs.WorkLogs et Projects.get_worklog_summary."""

    def test_routes_servies_par_plane_plus_et_pas_par_plane(self, workspace, project, issue):
        for url in (
            v1(workspace, project, f"work-items/{issue.id}/worklogs/"),
            v1(workspace, project, f"issues/{issue.id}/worklogs/{uuid4()}/"),
            v1(workspace, project, "total-worklogs/"),
            v2(workspace, project, f"work-items/{issue.id}/worklogs/"),
            v2(workspace, project, "worklogs/summary/"),
        ):
            assert resolve(url).func.view_class.__module__ == "plane_plus.worklogs.public_views"

    def test_cycle_complet_avec_cle_api(self, api_key_client, workspace, project, issue, admin):
        base = v1(workspace, project, f"work-items/{issue.id}/worklogs/")
        # create : data = {"duration": ..., "description": ...} (outil MCP work_log)
        created = api_key_client.post(base, {"duration": 45, "description": "Revue"}, format="json")
        assert created.status_code == 201, created.data
        model = WorkItemWorkLog.model_validate(created.json())
        assert (model.duration, model.logged_by, model.project_id) == (45, str(admin.id), str(project.id))

        listing = api_key_client.get(base, {"per_page": 20})
        assert listing.status_code == 200
        assert [WorkItemWorkLog.model_validate(i).id for i in listing.json()] == [model.id]

        detail = f"{base}{model.id}/"
        updated = api_key_client.patch(detail, {"duration": 50}, format="json")
        assert WorkItemWorkLog.model_validate(updated.json()).duration == 50
        assert api_key_client.delete(detail).status_code == 204

    def test_alias_issues(self, api_key_client, workspace, project, issue):
        response = api_key_client.post(
            v1(workspace, project, f"issues/{issue.id}/worklogs/"), {"duration": 5}, format="json"
        )
        assert response.status_code == 201

    def test_resume_du_projet(self, api_key_client, workspace, project, issue, admin, member):
        log(issue, admin, 30)
        log(issue, member, 15)
        response = api_key_client.get(v1(workspace, project, "total-worklogs/"))
        rows = [ProjectWorklogSummary.model_validate(r) for r in response.json()]
        assert [(r.issue_id, r.duration) for r in rows] == [(str(issue.id), 45)]

    def test_refus_metier(self, api_key_client, workspace, project, issue):
        response = api_key_client.post(
            v1(workspace, project, f"work-items/{issue.id}/worklogs/"), {"duration": 2000}, format="json"
        )
        assert response.status_code == 400 and "durée" in response.json()["error"]

    def test_tache_inconnue(self, api_key_client, workspace, project):
        response = api_key_client.get(v1(workspace, project, f"work-items/{uuid4()}/worklogs/"))
        assert response.status_code == 404


@pytest.mark.unit
class TestSdkV2:
    """Requêtes exactes de plane.api.v2.work_items.worklogs.WorkItemWorklogs et ProjectWorklogs."""

    def test_creation_et_page(self, api_key_client, workspace, project, issue, admin, today):
        base = v2(workspace, project, f"work-items/{issue.id}/worklogs/")
        for minutes in (10, 20, 30):
            created = api_key_client.post(base, {"duration": minutes, "description": f"n{minutes}"}, format="json")
            assert created.status_code == 201
            WorkItemWorklog.model_validate(created.json())
        page = OffsetPage[WorkItemWorklog].model_validate(api_key_client.get(base, {"per_page": 2}).json())
        assert len(page.data) == 2 and page.next == 2 and page.total_count == 3
        assert page.data[0].description == "n30"  # tri par défaut : -created_at
        last = OffsetPage[WorkItemWorklog].model_validate(api_key_client.get(base, {"per_page": 2, "offset": 2}).json())
        assert len(last.data) == 1 and last.next is None and last.previous == 0
        assert last.data[0].work_item_id == str(issue.id) and last.data[0].logged_by_id == str(admin.id)

    def test_curseur_filtres_champs_tri(self, api_key_client, workspace, project, issue, admin):
        base = v2(workspace, project, f"work-items/{issue.id}/worklogs/")
        for minutes in (10, 20, 30):
            log(issue, admin, minutes, description=f"tâche {minutes}")
        cursor = CursorPage[WorkItemWorklog].model_validate(
            api_key_client.get(base, {"paginate": "cursor", "per_page": 2, "order_by": "created_at"}).json()
        )
        assert cursor.has_more and cursor.next_cursor == "2" and cursor.data[0].duration == 10
        rest = CursorPage[WorkItemWorklog].model_validate(
            api_key_client.get(
                base, {"paginate": "cursor", "per_page": 2, "cursor": "2", "order_by": "created_at"}
            ).json()
        )
        assert not rest.has_more and rest.data[0].duration == 30
        filtered = api_key_client.get(base, {"duration__gte": 15, "search": "30"}).json()
        assert [r["duration"] for r in filtered["data"]] == [30]
        assert filtered["data"][0].keys() >= {"id", "duration", "work_item_id"}
        only = api_key_client.get(base, {"fields": "duration"}).json()["data"][0]
        assert set(only) == {"id", "duration"}
        assert api_key_client.get(base, {"fields": "bidon"}).status_code == 400
        assert api_key_client.get(base, {"order_by": "duration"}).status_code == 400
        assert "total_count" not in api_key_client.get(base, {"count": "false"}).json()

    def test_detail_modification_suppression(self, api_key_client, workspace, project, issue, admin):
        entry = log(issue, admin, 25)
        url = v2(workspace, project, f"work-items/{issue.id}/worklogs/{entry.id}/")
        assert WorkItemWorklog.model_validate(api_key_client.get(url).json()).duration == 25
        updated = api_key_client.patch(url, {"description": "Changé"}, format="json")
        assert WorkItemWorklog.model_validate(updated.json()).description == "Changé"
        assert api_key_client.delete(url).status_code == 204

    def test_erreurs_au_format_problem_json(self, api_key_client, workspace, project, issue):
        base = v2(workspace, project, f"work-items/{issue.id}/worklogs/")
        missing = api_key_client.post(base, {}, format="json")
        assert missing.status_code == 422 and missing["Content-Type"].startswith("application/problem+json")
        assert missing.json()["errors"][0]["field"] == "duration"
        invalid = api_key_client.post(base, {"duration": 5000}, format="json")
        assert invalid.status_code == 400 and invalid.json()["code"] == "invalid"
        unknown = api_key_client.get(v2(workspace, project, f"work-items/{uuid4()}/worklogs/"))
        assert unknown.status_code == 404 and unknown.json()["status"] == 404

    def test_resume(self, api_key_client, workspace, project, issue, admin):
        log(issue, admin, 30)
        rows = [
            WorklogSummaryEntry.model_validate(r)
            for r in api_key_client.get(v2(workspace, project, "worklogs/summary/")).json()
        ]
        assert [(r.work_item_id, r.duration) for r in rows] == [(str(issue.id), 30)]

    def test_invite_refuse(self, workspace, project, issue, add_member):
        guest = add_member(5, workspace_role=5)
        assert client_for(guest).get(v2(workspace, project, "worklogs/summary/")).status_code == 403


@pytest.mark.unit
def test_donnees_de_demonstration(workspace, project, other_project, admin):
    from plane_plus.worklogs.demo import run

    ids = run(admin, workspace, [project, other_project])
    count = WorkLog.objects.count()
    assert run(admin, workspace, [project, other_project]) == ids  # idempotent
    assert WorkLog.objects.count() == count > 0
    statuses = {str(s.id): s.status for s in TimesheetSubmission.objects.filter(user_id=ids["worklogs_colleague_id"])}
    assert statuses[ids["worklogs_pending_submission_id"]] == "submitted"
    assert statuses[ids["worklogs_approved_submission_id"]] == "approved"
    assert statuses[ids["worklogs_rejected_submission_id"]] == "rejected"


@pytest.mark.unit
def test_identifiants_mal_formes_refuses_sans_erreur_500(session_client, workspace, project, issue):
    url = plus(workspace, f"projects/{project.id}/issues/{issue.id}/worklogs/")
    bad = session_client.post(url, {"duration": 30, "logged_by": "pas-un-id"}, format="json")
    assert bad.status_code == 400 and "logged_by" in bad.data["error"]
    assert session_client.get(plus(workspace, "timesheet/?user=pas-un-id")).status_code == 400
    assert session_client.get(plus(workspace, "approvals/?project_id=x")).status_code == 400
    response = session_client.post(plus(workspace, "timesheet/submit/"), {"project_id": "x"}, format="json")
    assert response.status_code == 400 and "project_id" in response.data["error"]
