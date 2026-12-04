# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 4 : pilotage des projets (plane_plus.pilotage)."""

from datetime import timedelta
from uuid import uuid4

import pytest
from django.conf import settings
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import Cycle, CycleIssue, Issue, Module, ModuleIssue, Project, ProjectMember, State, User
from plane.db.models import Workspace, WorkspaceMember

from . import sdk_models_pilotage as sdk

pytestmark = pytest.mark.skipif(
    "plane_plus.pilotage" not in settings.PLANE_EXTRA_APPS,
    reason="lancer avec PLANE_EXTRA_APPS=plane_plus.core,plane_plus.pilotage",
)

if "plane_plus.pilotage" in settings.PLANE_EXTRA_APPS:
    from plane_plus.pilotage import services
    from plane_plus.pilotage.models import Milestone, MilestoneWorkItem, ProjectState, StatusUpdate


# --- Données de test ------------------------------------------------------------------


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


@pytest.fixture
def project(db, workspace, create_user, member, guest):
    project = Project.objects.create(
        name="Projet", identifier="PRJ", workspace=workspace, created_by=create_user, project_lead=create_user
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    ProjectMember.objects.create(project=project, member=member, role=15, is_active=True)
    ProjectMember.objects.create(project=project, member=guest, role=5, is_active=True)
    return project


@pytest.fixture
def states(project):
    groups = ("backlog", "unstarted", "started", "completed", "cancelled")
    return {
        g: State.objects.create(project=project, workspace=project.workspace, name=g, group=g, sequence=i)
        for i, g in enumerate(groups)
    }


@pytest.fixture
def issue(project, states):
    def make(name="Tâche", group="unstarted"):
        return Issue.objects.create(name=name, project=project, workspace=project.workspace, state=states[group])

    return make


def plus(workspace, suffix=""):
    return f"/api/plus/pilotage/workspaces/{workspace.slug}/{suffix}"


def v1(workspace, suffix=""):
    return f"/api/v1/workspaces/{workspace.slug}/{suffix}"


# --- 1.15 États de projet -------------------------------------------------------------


@pytest.mark.unit
class TestEtatsDeProjet:
    def test_etats_par_defaut_crees_a_la_premiere_lecture(self, workspace):
        states = list(services.workspace_states(workspace.id))
        assert [s.name for s in states] == ["Planifié", "En cours", "En pause", "Terminé", "Annulé"]
        assert [s.name for s in states if s.default] == ["En cours"]
        assert services.workspace_states(workspace.id).count() == 5  # pas de doublon

    def test_projet_sans_etat_dans_l_etat_par_defaut(self, project):
        pilotage = services.pilotage_of(project)
        assert services.effective_state(pilotage, project.workspace_id).name == "En cours"

    def test_changer_l_etat_et_les_dates(self, project, workspace):
        paused = services.workspace_states(workspace.id).get(name="En pause")
        services.update_pilotage(
            project, {"state_id": str(paused.id), "start_date": "2026-01-05", "target_date": "2026-06-30"}
        )
        pilotage = services.pilotage_of(project)
        assert pilotage.state == paused
        assert str(pilotage.target_date) == "2026-06-30"

    def test_dates_incoherentes_refusees(self, project):
        with pytest.raises(services.PilotageError, match="précéder"):
            services.update_pilotage(project, {"start_date": "2026-06-30", "target_date": "2026-01-01"})

    def test_etat_d_un_autre_espace_refuse(self, project, create_user):
        other = Workspace.objects.create(name="Autre", owner=create_user, slug="autre-espace")
        foreign = services.workspace_states(other.id).first()
        with pytest.raises(services.PilotageError, match="n'existe pas"):
            services.update_pilotage(project, {"state_id": str(foreign.id)})

    def test_personnaliser_les_etats(self, workspace):
        state = services.create_state(workspace.id, {"name": "En recette", "group": "started", "color": "#123456"})
        assert state.sequence > services.workspace_states(workspace.id).get(name="Annulé").sequence
        services.update_state(state, {"default": True})
        assert list(ProjectState.objects.filter(workspace=workspace, default=True)) == [state]
        with pytest.raises(services.PilotageError, match="existe déjà"):
            services.create_state(workspace.id, {"name": "en recette"})
        with pytest.raises(services.PilotageError, match="Groupe inconnu"):
            services.create_state(workspace.id, {"name": "X", "group": "zzz"})
        with pytest.raises(services.PilotageError, match="couleur"):
            services.create_state(workspace.id, {"name": "Y", "color": "rouge"})

    def test_supprimer_un_etat_renvoie_ses_projets_a_l_etat_par_defaut(self, workspace, project):
        paused = services.workspace_states(workspace.id).get(name="En pause")
        services.update_pilotage(project, {"state_id": str(paused.id)})
        services.delete_state(paused)
        pilotage = services.pilotage_of(project)
        assert pilotage.state is None
        assert services.effective_state(pilotage, workspace.id).default
        with pytest.raises(services.PilotageError, match="par défaut"):
            services.delete_state(services.default_state(workspace.id))

    def test_api_liste_et_filtre_des_projets(self, session_client, workspace, project, create_user):
        other = Project.objects.create(name="Autre", identifier="AUT", workspace=workspace, created_by=create_user)
        ProjectMember.objects.create(project=other, member=create_user, role=20, is_active=True)
        done = services.workspace_states(workspace.id).get(name="Terminé")
        services.update_pilotage(other, {"state_id": str(done.id)})
        rows = session_client.get(plus(workspace, "projects-pilotage/")).json()
        assert {r["project_id"]: r["state"]["name"] for r in rows} == {
            str(project.id): "En cours",
            str(other.id): "Terminé",
        }
        filtered = session_client.get(plus(workspace, "projects-pilotage/?group=completed")).json()
        assert [r["project_id"] for r in filtered] == [str(other.id)]
        counts = {s["name"]: s["project_count"] for s in session_client.get(plus(workspace, "project-states/")).json()}
        assert counts["Terminé"] == 1 and counts["En cours"] == 1

    def test_droits_sur_les_etats(self, workspace, member, guest, outsider):
        assert client_for(guest).get(plus(workspace, "project-states/")).status_code == 200
        assert client_for(outsider).get(plus(workspace, "project-states/")).status_code == 403
        assert client_for(member).post(plus(workspace, "project-states/"), {"name": "X"}).status_code == 403

    def test_droits_sur_l_etat_d_un_projet(self, workspace, project, member, guest):
        url = plus(workspace, f"projects/{project.id}/pilotage/")
        assert client_for(guest).get(url).status_code == 200
        assert client_for(member).patch(url, {"start_date": "2026-01-01"}, format="json").status_code == 403

    def test_message_d_erreur_en_francais(self, session_client, workspace, project):
        url = plus(workspace, f"projects/{project.id}/pilotage/")
        response = session_client.patch(url, {"target_date": "31/12/2026"}, format="json")
        assert response.status_code == 400
        assert response.json() == {"error": "La date cible doit être au format AAAA-MM-JJ."}


# --- 1.17 Jalons -------------------------------------------------------------------------


@pytest.mark.unit
class TestJalons:
    def test_avancement_d_un_jalon(self, project, create_user, issue):
        milestone = services.create_milestone(create_user, project, {"title": "Version 1", "target_date": "2026-03-01"})
        items = [issue("A", "completed"), issue("B", "started"), issue("C", "cancelled")]
        services.add_work_items(milestone, [str(i.id) for i in items])
        counts = services.milestones_progress([milestone.id])[milestone.id]
        assert counts["total"] == 3 and counts["completed"] == 1
        assert counts["percent"] == 50  # les tâches annulées ne comptent pas

    def test_une_tache_n_a_qu_un_jalon(self, project, create_user, issue):
        first = services.create_milestone(create_user, project, {"title": "M1"})
        second = services.create_milestone(create_user, project, {"title": "M2"})
        task = issue()
        services.add_work_items(first, [str(task.id)])
        services.add_work_items(second, [str(task.id)])
        assert MilestoneWorkItem.objects.get(issue=task).milestone == second

    def test_tache_d_un_autre_projet_refusee(self, project, workspace, create_user):
        other = Project.objects.create(name="Autre", identifier="AUT", workspace=workspace, created_by=create_user)
        state = State.objects.create(project=other, workspace=workspace, name="s", group="unstarted")
        foreign = Issue.objects.create(name="X", project=other, workspace=workspace, state=state)
        milestone = services.create_milestone(create_user, project, {"title": "M"})
        with pytest.raises(services.PilotageError, match="introuvables"):
            services.add_work_items(milestone, [str(foreign.id)])

    def test_jalon_en_retard(self, project, create_user, issue):
        past = (timezone.now() - timedelta(days=3)).date().isoformat()
        milestone = services.create_milestone(create_user, project, {"title": "M", "target_date": past})
        services.add_work_items(milestone, [str(issue("A", "started").id)])
        counts = services.milestones_progress([milestone.id])[milestone.id]
        assert services.is_overdue(milestone, counts)

    def test_titre_obligatoire(self, project, create_user):
        with pytest.raises(services.PilotageError, match="titre"):
            services.create_milestone(create_user, project, {"title": "  "})

    def test_droits(self, workspace, project, member, guest, outsider, create_user):
        url = plus(workspace, f"projects/{project.id}/milestones/")
        assert client_for(member).post(url, {"title": "M"}, format="json").status_code == 201
        assert client_for(guest).get(url).status_code == 403
        assert client_for(outsider).get(url).status_code == 403
        milestone = services.create_milestone(create_user, project, {"title": "De l'admin"})
        response = client_for(member).delete(f"{url}{milestone.id}/")
        assert response.status_code == 400 and "administrateurs" in response.json()["error"]

    def test_autre_espace_404(self, project, create_user, make_user):
        other = Workspace.objects.create(name="Autre", owner=create_user, slug="autre-espace")
        milestone = services.create_milestone(create_user, project, {"title": "M"})
        response = client_for(create_user).get(
            f"/api/plus/pilotage/workspaces/{other.slug}/projects/{project.id}/milestones/{milestone.id}/"
        )
        assert response.status_code in (403, 404)


# --- 1.16 Mises à jour -------------------------------------------------------------------


@pytest.mark.unit
class TestMisesAJour:
    def test_publier_et_lister(self, project, create_user):
        services.create_update(create_user, project, {"status": "on_track", "description": "Tout va bien"})
        services.create_update(create_user, project, {"status": "at_risk", "description": "Retard fournisseur"})
        assert [u.status for u in services.updates_of(project.id)] == ["at_risk", "on_track"]

    def test_mise_a_jour_d_un_cycle_et_d_un_module(self, project, create_user):
        cycle = Cycle.objects.create(name="C", project=project, workspace=project.workspace, owned_by=create_user)
        module = Module.objects.create(name="M", project=project, workspace=project.workspace)
        services.create_update(
            create_user, project, {"status": "on_track", "description": "x", "cycle_id": str(cycle.id)}
        )
        services.create_update(
            create_user, project, {"status": "off_track", "description": "y", "module_id": str(module.id)}
        )
        services.create_update(create_user, project, {"status": "on_track", "description": "z"})
        assert services.updates_of(project.id, cycle_id=cycle.id).get().description == "x"
        assert services.updates_of(project.id, module_id=module.id).get().status == "off_track"
        assert services.updates_of(project.id, scope="project").get().description == "z"
        assert services.updates_of(project.id).count() == 3
        with pytest.raises(services.PilotageError, match="pas les deux"):
            services.create_update(
                create_user,
                project,
                {"status": "on_track", "description": "w", "cycle_id": str(cycle.id), "module_id": str(module.id)},
            )

    def test_refus_metier(self, project, create_user):
        with pytest.raises(services.PilotageError, match="Statut inconnu"):
            services.create_update(create_user, project, {"status": "vert", "description": "x"})
        with pytest.raises(services.PilotageError, match="vide"):
            services.create_update(create_user, project, {"status": "on_track", "description": ""})
        services.update_pilotage(project, {"updates_enabled": False})
        with pytest.raises(services.PilotageError, match="désactivées"):
            services.create_update(create_user, project, {"status": "on_track", "description": "x"})

    def test_seul_l_auteur_modifie_l_admin_supprime(self, workspace, project, create_user, member):
        update = services.create_update(member, project, {"status": "on_track", "description": "x"})
        url = plus(workspace, f"projects/{project.id}/updates/{update.id}/")
        assert client_for(create_user).patch(url, {"status": "at_risk"}, format="json").status_code == 400
        response = client_for(member).patch(url, {"status": "at_risk"}, format="json")
        assert response.json()["status"] == "at_risk" and response.json()["edited_at"]
        assert client_for(create_user).delete(url).status_code == 204

    def test_un_membre_ne_supprime_pas_la_mise_a_jour_d_un_autre(self, workspace, project, create_user, member):
        update = services.create_update(create_user, project, {"status": "on_track", "description": "x"})
        url = plus(workspace, f"projects/{project.id}/updates/{update.id}/")
        assert client_for(member).delete(url).status_code == 400
        assert StatusUpdate.objects.filter(id=update.id).exists()

    def test_commentaires(self, workspace, project, create_user, member):
        update = services.create_update(create_user, project, {"status": "on_track", "description": "x"})
        url = plus(workspace, f"projects/{project.id}/updates/{update.id}/comments/")
        comment = client_for(member).post(url, {"description": "D'accord"}, format="json").json()
        assert comment["created_by"]["display_name"] == "membre"
        assert [c["description"] for c in client_for(create_user).get(url).json()] == ["D'accord"]
        listing = client_for(create_user).get(plus(workspace, f"projects/{project.id}/updates/")).json()
        assert listing[0]["comment_count"] == 1
        assert client_for(create_user).delete(f"{url}{comment['id']}/").status_code == 204
        assert client_for(member).post(url, {"description": " "}, format="json").status_code == 400

    def test_droits(self, workspace, project, guest, outsider):
        url = plus(workspace, f"projects/{project.id}/updates/")
        assert client_for(guest).post(url, {"status": "on_track", "description": "x"}, format="json").status_code == 403
        assert client_for(outsider).get(url).status_code == 403


# --- 1.12 et 1.13 Vues d'ensemble -------------------------------------------------------


@pytest.mark.unit
class TestVuesDEnsemble:
    def test_vue_d_ensemble_du_projet(self, session_client, workspace, project, create_user, issue):
        project.cycle_view = True
        project.module_view = True
        project.save()
        tasks = [issue("A", "completed"), issue("B", "started"), issue("C", "backlog")]
        now = timezone.now()
        cycle = Cycle.objects.create(
            name="Sprint",
            project=project,
            workspace=workspace,
            owned_by=create_user,
            start_date=now - timedelta(days=2),
            end_date=now + timedelta(days=5),
        )
        CycleIssue.objects.create(cycle=cycle, issue=tasks[0], project=project, workspace=workspace)
        Module.objects.create(name="Mod", project=project, workspace=workspace, status="in-progress")
        milestone = services.create_milestone(create_user, project, {"title": "V1"})
        services.add_work_items(milestone, [str(tasks[0].id)])
        services.create_update(create_user, project, {"status": "at_risk", "description": "Attention"})

        data = session_client.get(plus(workspace, f"projects/{project.id}/overview/")).json()
        assert data["progress"]["total"] == 3 and data["progress"]["completed"] == 1
        assert data["pilotage"]["state"]["name"] == "En cours"
        assert data["lead"]["id"] == str(create_user.id)
        assert data["cycle"]["name"] == "Sprint" and data["cycle"]["is_current"]
        assert data["cycle"]["progress"]["percent"] == 100
        assert data["modules"] == {"total": 1, "by_status": {"in-progress": 1}}
        assert data["milestones"][0]["progress"]["percent"] == 100
        assert data["health"] == "at_risk"
        assert data["latest_updates"][0]["description"] == "Attention"
        assert {m["role"] for m in data["members"]} == {20, 15, 5}

    def test_vue_d_ensemble_du_module(self, session_client, workspace, project, create_user, member, issue):
        module = Module.objects.create(name="Paiement", project=project, workspace=workspace, lead=member)
        tasks = [issue("A", "completed"), issue("B", "started")]
        for task in tasks:
            ModuleIssue.objects.create(module=module, issue=task, project=project, workspace=workspace)
        tasks[0].assignees.add(member, through_defaults={"project": project, "workspace": workspace})
        services.create_update(
            create_user, project, {"status": "off_track", "description": "x", "module_id": str(module.id)}
        )

        data = session_client.get(plus(workspace, f"projects/{project.id}/modules/{module.id}/overview/")).json()
        assert data["module"]["name"] == "Paiement"
        assert data["lead"]["display_name"] == "membre"
        assert data["progress"]["percent"] == 50
        assert data["health"] == "off_track"
        people = {p["display_name"]: (p["total"], p["completed"]) for p in data["by_assignee"]}
        assert people == {"membre": (1, 1), "Sans responsable": (1, 0)}

    def test_droits(self, workspace, project, guest, outsider):
        url = plus(workspace, f"projects/{project.id}/overview/")
        assert client_for(guest).get(url).status_code == 403
        assert client_for(outsider).get(url).status_code == 403


# --- API par clé et compatibilité SDK -----------------------------------------------------


@pytest.mark.unit
class TestSDK:
    def test_cle_d_api_sur_les_routes_plus(self, api_key_client, workspace, project):
        response = api_key_client.get(plus(workspace, f"projects/{project.id}/overview/"))
        assert response.status_code == 200
        response = api_key_client.post(
            plus(workspace, f"projects/{project.id}/updates/"),
            {"status": "on_track", "description": "Par l'API"},
            format="json",
        )
        assert response.status_code == 201

    def test_etats_de_projet_workspace_project_states(self, api_key_client, workspace):
        url = v1(workspace, "project-states/")
        listing = [sdk.WorkspaceProjectState.model_validate(s) for s in api_key_client.get(url).json()]
        assert len(listing) == 5
        body = sdk.CreateWorkspaceProjectState(name="Recette", group="started", color="#112233").model_dump(
            exclude_none=True
        )
        created = sdk.WorkspaceProjectState.model_validate(api_key_client.post(url, body, format="json").json())
        assert created.workspace == str(workspace.id)
        updated = api_key_client.patch(f"{url}{created.id}/", {"name": "Recette client"}, format="json").json()
        assert sdk.WorkspaceProjectState.model_validate(updated).name == "Recette client"
        assert api_key_client.delete(f"{url}{created.id}/").status_code == 204

    def test_jalons_milestones(self, api_key_client, workspace, project, issue):
        url = v1(workspace, f"projects/{project.id}/milestones/")
        body = sdk.CreateMilestone(title="Livraison", target_date="2026-12-31").model_dump(exclude_none=True)
        created = sdk.Milestone.model_validate(api_key_client.post(url, body, format="json").json())
        assert created.target_date == "2026-12-31"
        listing = sdk.PaginatedMilestoneResponse.model_validate(api_key_client.get(url).json())
        assert [m.id for m in listing.results] == [created.id]
        detail = f"{url}{created.id}/"
        assert sdk.Milestone.model_validate(api_key_client.get(detail).json()).title == "Livraison"
        patch = sdk.UpdateMilestone(title="Livraison V1").model_dump(exclude_none=True)
        assert sdk.Milestone.model_validate(api_key_client.patch(detail, patch, format="json").json()).title == (
            "Livraison V1"
        )

        tasks = [str(issue("A").id), str(issue("B").id)]
        items_url = f"{detail}work-items/"
        assert api_key_client.post(items_url, {"issues": tasks}, format="json").status_code == 201
        items = sdk.PaginatedMilestoneWorkItemResponse.model_validate(api_key_client.get(items_url).json())
        assert {i.issue for i in items.results} == set(tasks)
        assert all(i.milestone == created.id for i in items.results)
        assert api_key_client.delete(items_url, {"issues": tasks[:1]}, format="json").status_code == 204
        items = sdk.PaginatedMilestoneWorkItemResponse.model_validate(api_key_client.get(items_url).json())
        assert [i.issue for i in items.results] == tasks[1:]

        assert api_key_client.delete(detail).status_code == 204
        assert not Milestone.objects.filter(id=created.id).exists()

    def test_fonctionnalites_du_projet(self, api_key_client, workspace, project):
        url = v1(workspace, f"projects/{project.id}/features/")
        features = sdk.ProjectFeature.model_validate(api_key_client.get(url).json())
        assert features.project_updates is True and features.epics is False
        body = sdk.ProjectFeature(project_updates=False, cycles=True).model_dump(exclude_none=True)
        updated = sdk.ProjectFeature.model_validate(api_key_client.patch(url, body, format="json").json())
        assert updated.project_updates is False and updated.cycles is True
        project.refresh_from_db()
        assert project.cycle_view is True
        response = api_key_client.patch(url, {"epics": True}, format="json")
        assert response.status_code == 400


# --- Données de démonstration -------------------------------------------------------------


@pytest.mark.unit
class TestDemo:
    def test_demo_relancable_sans_doublon(self, workspace, create_user, project, issue):
        from plane_plus.pilotage import demo

        site = Project.objects.create(name="Site", identifier="WEB", workspace=workspace, created_by=create_user)
        for name, group in (
            ("Paiement par carte", "completed"),
            ("Profil utilisateur", "started"),
            ("Partage", "unstarted"),
        ):
            issue(name, group)
        ids = demo.run(create_user, workspace, [project, site])
        again = demo.run(create_user, workspace, [project, site])
        assert ids == again
        assert Milestone.objects.filter(project=project).count() == 3
        assert StatusUpdate.objects.filter(project=project).count() == 3  # pas de cycle « Sprint 12 » ici
        assert services.pilotage_of(site).state.name == "Planifié"
        module = Module.objects.get(id=ids["module_id"])
        assert services.progress(services.module_issues(module))["total"] == 3
