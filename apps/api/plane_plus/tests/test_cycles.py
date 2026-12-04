# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 1 : cycles (plane_plus.cycles)."""

from datetime import timedelta
from uuid import uuid4

import pytest
import pytz
from django.conf import settings
from django.utils import timezone

from plane.db.models import Cycle, CycleIssue, Issue, Project, ProjectMember, State, User, WorkspaceMember

pytestmark = pytest.mark.skipif(
    "plane_plus.cycles" not in settings.PLANE_EXTRA_APPS,
    reason="lancer avec PLANE_EXTRA_APPS=plane_plus.core,plane_plus.cycles",
)

if "plane_plus.cycles" in settings.PLANE_EXTRA_APPS:
    from plane_plus.cycles import services
    from plane_plus.cycles.apps import PERIODIC_TASK_NAME, register_periodic_task
    from plane_plus.cycles.models import CycleAutomationSettings, CycleDailySnapshot, CycleTransferLog

DAY = timedelta(days=1)


# --- Données de test ------------------------------------------------------------------


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Projet", identifier="PRJ", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def states(project):
    return {
        group: State.objects.create(name=group, project=project, workspace=project.workspace, group=group)
        for group in services.STATE_GROUPS
    }


@pytest.fixture
def make_cycle(project, create_user):
    def make(start_days, end_days, name=None):
        now = timezone.now()
        return Cycle.objects.create(
            name=name or f"C{uuid4().hex[:6]}",
            project=project,
            workspace=project.workspace,
            owned_by=create_user,
            start_date=None if start_days is None else now + start_days * DAY,
            end_date=None if end_days is None else now + end_days * DAY,
        )

    return make


@pytest.fixture
def add_issue(project, states):
    def add(cycle, group):
        issue = Issue.objects.create(
            name=f"Tâche {group}", project=project, workspace=project.workspace, state=states[group]
        )
        CycleIssue.objects.create(cycle=cycle, issue=issue, project=project, workspace=project.workspace)
        return issue

    return add


def groups_in(cycle):
    return sorted(CycleIssue.objects.filter(cycle=cycle).values_list("issue__state__group", flat=True))


@pytest.fixture
def member_client(db, workspace, project):
    """Client connecté en simple membre (rôle 15) du projet."""
    from rest_framework.test import APIClient

    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"membre-{uid}@exemple.fr", username=f"membre_{uid}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    ProjectMember.objects.create(project=project, member=user, role=15, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def url(workspace, project, suffix):
    return f"/api/plus/cycles/workspaces/{workspace.slug}/projects/{project.id}/{suffix}"


# --- 1.2 Démarrage et arrêt manuels ----------------------------------------------------


@pytest.mark.unit
class TestStartCycle:
    def test_demarre_un_cycle_a_venir(self, make_cycle):
        cycle = make_cycle(3, 10)
        services.start_cycle(cycle)
        cycle.refresh_from_db()
        assert cycle.start_date <= timezone.now()

    def test_refuse_un_cycle_deja_commence(self, make_cycle):
        with pytest.raises(services.CycleActionError, match="déjà commencé"):
            services.start_cycle(make_cycle(-1, 5))

    def test_refuse_sans_date_de_fin(self, make_cycle):
        with pytest.raises(services.CycleActionError, match="date de fin"):
            services.start_cycle(make_cycle(3, None))

    def test_refuse_si_un_autre_cycle_est_en_cours(self, make_cycle):
        make_cycle(-2, 5)
        with pytest.raises(services.CycleActionError, match="en cours"):
            services.start_cycle(make_cycle(6, 12))


@pytest.mark.unit
class TestStopCycle:
    def test_arrete_et_releve_l_avancement(self, make_cycle, add_issue, create_user):
        cycle = make_cycle(-3, 4)
        add_issue(cycle, "completed")
        cycle, log = services.stop_cycle(cycle, create_user.id)
        assert cycle.end_date <= timezone.now()
        assert log is None
        assert CycleDailySnapshot.objects.get(cycle=cycle).completed == 1

    def test_refuse_un_cycle_pas_en_cours(self, make_cycle, create_user):
        with pytest.raises(services.CycleActionError, match="en cours"):
            services.stop_cycle(make_cycle(2, 6), create_user.id)

    def test_reporte_vers_le_cycle_choisi(self, make_cycle, add_issue, create_user):
        cycle, target = make_cycle(-3, 4), make_cycle(5, 12)
        for group in ("backlog", "started", "completed", "cancelled"):
            add_issue(cycle, group)
        _, log = services.stop_cycle(cycle, create_user.id, transfer_to=target)
        assert groups_in(target) == ["backlog", "started"]
        assert groups_in(cycle) == ["cancelled", "completed"]
        assert (log.mode, log.transferred_count, log.target_cycle_id) == (CycleTransferLog.MODE_STOP, 2, target.id)

    def test_refuse_une_destination_terminee(self, make_cycle, create_user):
        with pytest.raises(services.CycleActionError, match="destination"):
            services.stop_cycle(make_cycle(-3, 4), create_user.id, transfer_to=make_cycle(-10, -5))

    def test_report_automatique_vers_le_cycle_suivant(self, project, make_cycle, add_issue, create_user):
        CycleAutomationSettings.objects.create(project=project, auto_transfer=True, auto_transfer_since=timezone.now())
        cycle, target = make_cycle(-3, 4), make_cycle(5, 12)
        add_issue(cycle, "unstarted")
        services.stop_cycle(cycle, create_user.id)
        assert groups_in(target) == ["unstarted"]


# --- 1.3 Report automatique ------------------------------------------------------------


@pytest.mark.unit
class TestAutoTransfer:
    @pytest.fixture
    def auto(self, project, create_user):
        return CycleAutomationSettings.objects.create(
            project=project, auto_transfer=True, auto_transfer_since=timezone.now() - 5 * DAY, owner=create_user
        )

    def test_reporte_un_cycle_termine_une_seule_fois(self, auto, make_cycle, add_issue):
        ended, target = make_cycle(-10, -1), make_cycle(0, 7)
        add_issue(ended, "started")
        add_issue(ended, "completed")
        assert len(services.run_auto_transfer(auto)) == 1
        assert groups_in(target) == ["started"]
        assert services.run_auto_transfer(auto) == []

    def test_ignore_les_cycles_termines_avant_l_activation(self, auto, make_cycle, add_issue):
        old = make_cycle(-20, -10)
        make_cycle(0, 7)
        add_issue(old, "started")
        assert services.run_auto_transfer(auto) == []
        assert groups_in(old) == ["started"]

    def test_sans_destination_reessaie_plus_tard(self, auto, make_cycle, add_issue):
        ended = make_cycle(-10, -1)
        add_issue(ended, "started")
        assert services.run_auto_transfer(auto) == []
        assert not CycleTransferLog.objects.filter(cycle=ended).exists()

    def test_sans_destination_ni_tache_ouverte_classe_le_cycle(self, auto, make_cycle, add_issue):
        ended = make_cycle(-10, -1)
        add_issue(ended, "completed")
        (log,) = services.run_auto_transfer(auto)
        assert (log.target_cycle, log.transferred_count) == (None, 0)

    def test_desactive_ne_fait_rien(self, auto, make_cycle, add_issue):
        auto.auto_transfer = False
        ended = make_cycle(-10, -1)
        make_cycle(0, 7)
        add_issue(ended, "started")
        assert services.run_auto_transfer(auto) == []


# --- 1.4 Planification automatique ---------------------------------------------------------


@pytest.mark.unit
class TestAutoSchedule:
    @pytest.fixture
    def auto(self, project, create_user):
        return CycleAutomationSettings.objects.create(
            project=project, auto_schedule=True, cycle_duration_days=14, upcoming_count=2, owner=create_user
        )

    def test_sans_cycle_cree_le_cycle_en_cours_et_deux_a_venir(self, auto, project):
        created = services.ensure_upcoming_cycles(auto)
        assert [c.name for c in created] == ["Cycle 1", "Cycle 2", "Cycle 3"]
        now = timezone.now()
        assert created[0].start_date <= now <= created[0].end_date
        assert all(c.start_date > now for c in created[1:])
        for previous, nxt in zip(created, created[1:]):
            assert nxt.start_date > previous.end_date
            assert (nxt.start_date - previous.end_date) < DAY
        assert services.ensure_upcoming_cycles(auto) == []

    def test_enchaine_apres_le_dernier_cycle_avec_ecart(self, auto, make_cycle, project):
        auto.gap_days, auto.upcoming_count = 2, 1
        current = make_cycle(-3, 4)
        (created,) = services.ensure_upcoming_cycles(auto)
        tz = pytz.timezone(project.timezone)

        def tz_day(dt):
            return dt.astimezone(tz).date()

        assert (tz_day(created.start_date) - tz_day(current.end_date)).days == 3
        assert (tz_day(created.end_date) - tz_day(created.start_date)).days == 13

    def test_desactive_ne_cree_rien(self, auto):
        auto.auto_schedule = False
        assert services.ensure_upcoming_cycles(auto) == []

    def test_modele_de_nom(self):
        assert services.cycle_name("Sprint {n} - équipe", 4) == "Sprint 4 - équipe"


# --- 1.5 Avancement et tâche horaire ------------------------------------------------------


@pytest.mark.unit
class TestSnapshotsEtTache:
    def test_releve_par_groupe_d_etat_mis_a_jour_dans_la_journee(self, make_cycle, add_issue):
        cycle = make_cycle(-2, 5)
        add_issue(cycle, "started")
        services.snapshot(cycle)
        add_issue(cycle, "completed")
        snap = services.snapshot(cycle)
        assert CycleDailySnapshot.objects.filter(cycle=cycle).count() == 1
        assert (snap.started, snap.completed, snap.total) == (1, 1, 2)

    def test_run_all(self, project, make_cycle, add_issue, create_user):
        CycleAutomationSettings.objects.create(project=project, auto_schedule=True, upcoming_count=1, owner=create_user)
        report = services.run_all()
        assert report["created"] == 2 and report["errors"] == 0
        assert report["snapshots"] >= 1

    def test_tache_planifiee_inscrite_une_seule_fois(self, db):
        from django_celery_beat.models import PeriodicTask

        register_periodic_task(sender=None)
        register_periodic_task(sender=None)
        task = PeriodicTask.objects.get(name=PERIODIC_TASK_NAME)
        assert task.task == "plane_plus.cycles.tasks.run_cycle_automations" and task.enabled


# --- API -------------------------------------------------------------------------------------


@pytest.mark.contract
class TestApi:
    def test_cycles_en_cours_de_l_espace(self, session_client, workspace, project, make_cycle, create_user):
        current = make_cycle(-1, 5, name="En cours")
        make_cycle(6, 12, name="À venir")
        other = Project.objects.create(name="Autre", identifier="AUT", workspace=workspace, created_by=create_user)
        Cycle.objects.create(
            name="Hors projet",
            project=other,
            workspace=workspace,
            owned_by=create_user,
            start_date=timezone.now() - DAY,
            end_date=timezone.now() + DAY,
        )
        response = session_client.get(f"/api/plus/cycles/workspaces/{workspace.slug}/active-cycles/")
        assert response.status_code == 200
        assert [(c["id"], c["project_identifier"]) for c in response.json()] == [(str(current.id), "PRJ")]

    def test_reglages_par_defaut_puis_activation(self, session_client, workspace, project):
        assert session_client.get(url(workspace, project, "settings/")).json()["auto_schedule"] is False
        response = session_client.patch(
            url(workspace, project, "settings/"),
            {"auto_schedule": True, "auto_transfer": True, "upcoming_count": 1},
            format="json",
        )
        assert response.status_code == 200, response.json()
        assert response.json()["auto_transfer_since"] is not None
        assert len(response.json()["created_cycle_ids"]) == 2

    def test_reglages_reserves_aux_administrateurs(self, member_client, workspace, project):
        response = member_client.patch(url(workspace, project, "settings/"), {"auto_schedule": True}, format="json")
        assert response.status_code == 403

    def test_reglages_valides(self, session_client, workspace, project):
        response = session_client.patch(url(workspace, project, "settings/"), {"cycle_duration_days": 0}, format="json")
        assert response.status_code == 400

    def test_demarrer_puis_arreter(self, member_client, workspace, project, make_cycle, add_issue):
        cycle, target = make_cycle(2, 9), make_cycle(10, 20)
        add_issue(cycle, "started")
        assert member_client.post(url(workspace, project, f"cycles/{cycle.id}/start/")).status_code == 200
        response = member_client.post(
            url(workspace, project, f"cycles/{cycle.id}/stop/"), {"transfer_to_cycle_id": str(target.id)}, format="json"
        )
        assert response.status_code == 200, response.json()
        assert response.json()["transfer"]["transferred_count"] == 1

    def test_erreur_metier_en_400(self, session_client, workspace, project, make_cycle):
        cycle = make_cycle(-1, 5)
        response = session_client.post(url(workspace, project, f"cycles/{cycle.id}/start/"))
        assert response.status_code == 400
        assert "déjà commencé" in response.json()["error"]

    def test_avancement_quotidien(self, session_client, workspace, project, make_cycle, add_issue):
        cycle = make_cycle(-2, 5)
        add_issue(cycle, "completed")
        add_issue(cycle, "backlog")
        days = session_client.get(url(workspace, project, f"cycles/{cycle.id}/daily-progress/")).json()["days"]
        assert (days[-1]["completed"], days[-1]["total"]) == (1, 2)

    def test_cycle_d_un_autre_projet_introuvable(self, session_client, workspace, project, create_user):
        other = Project.objects.create(name="Autre", identifier="AUT", workspace=workspace, created_by=create_user)
        foreign = Cycle.objects.create(name="X", project=other, workspace=workspace, owned_by=create_user)
        response = session_client.post(url(workspace, project, f"cycles/{foreign.id}/start/"))
        assert response.status_code == 404


@pytest.mark.contract
class TestApiParCleApi:
    """Les mêmes routes servent l'API publique et le MCP, avec la clé d'API de Plane (X-API-Key)."""

    def test_cle_api_acceptee(self, api_key_client, workspace, project, make_cycle):
        make_cycle(-1, 5, name="En cours")
        response = api_key_client.get(f"/api/plus/cycles/workspaces/{workspace.slug}/active-cycles/")
        assert response.status_code == 200
        assert [c["name"] for c in response.json()] == ["En cours"]

    def test_cle_api_ecriture(self, api_key_client, workspace, project, make_cycle):
        cycle = make_cycle(2, 9)
        response = api_key_client.post(url(workspace, project, f"cycles/{cycle.id}/start/"))
        assert response.status_code == 200

    def test_sans_authentification_refuse(self, api_client, workspace, project):
        response = api_client.get(url(workspace, project, "settings/"))
        assert response.status_code in (401, 403)

    def test_cle_invalide_refusee(self, api_client, workspace, project):
        api_client.credentials(HTTP_X_API_KEY="plane_api_cle_inexistante")
        response = api_client.get(url(workspace, project, "settings/"))
        assert response.status_code in (401, 403)
