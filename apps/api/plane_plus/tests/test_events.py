# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 11 : flux d'événements (plane_plus.events) et journal d'audit (6.10), route du SDK audit-logs."""

from datetime import timedelta
from uuid import uuid4

import pytest
from django.conf import settings
from django.contrib.auth.signals import user_logged_in
from django.test import RequestFactory
from django.utils import timezone

from plane.db.models import IssueActivity, IssueComment, ProjectMember, User, WorkspaceMember

from .lot11_helpers import client_for, make_issue, make_project, other_workspace_admin

pytestmark = pytest.mark.skipif(
    "plane_plus.events" not in settings.PLANE_EXTRA_APPS,
    reason="lancer avec PLANE_EXTRA_APPS=...,plane_plus.events",
)

if "plane_plus.events" in settings.PLANE_EXTRA_APPS:
    from plane_plus.events import flow, services, signals
    from plane_plus.events.models import AuditSettings, Event

    from .sdk_models_events import AuditLog, CursorPage


@pytest.fixture
def project(db, workspace, create_user):
    return make_project(workspace, create_user)


def events(workspace, name=None):
    qs = Event.objects.filter(workspace=workspace).order_by("sequence_number")
    return list(qs.filter(event_name=name) if name else qs)


def audit_url(workspace, suffix=""):
    return f"/api/v2/workspaces/{workspace.slug}/audit-logs/{suffix}"


# --- Sources du flux ---------------------------------------------------------------------


@pytest.mark.unit
class TestSignaux:
    def test_creation_modification_suppression_d_une_tache(self, workspace, project, create_user):
        with flow.acting(create_user, source="platform"):
            issue = make_issue(project)
        created = events(workspace, "work_item.created")
        assert len(created) == 1
        assert created[0].target_id == issue.id
        assert created[0].target_display_name == f"WEB-{issue.sequence_id} {issue.name}"
        assert created[0].new_value["name"] == issue.name
        assert created[0].metadata["identifier"] == f"WEB-{issue.sequence_id}"
        assert created[0].actor == create_user

        issue.state = project.states["doing"]
        issue.priority = "high"
        issue.save()
        updated = events(workspace, "work_item.updated")[-1]
        assert set(updated.metadata["changed_fields"]) == {"state_id", "priority"}
        assert updated.old_value == {"state_id": str(project.states["todo"].id), "priority": "none"}
        assert updated.new_value["priority"] == "high"
        assert updated.metadata["display"]["state_id"] == {"old": "À faire", "new": "En cours"}
        assert updated.project_id == project.id

        issue.delete()  # suppression « douce » de Plane
        assert len(events(workspace, "work_item.deleted")) == 1

    def test_enregistrement_sans_champ_suivi_ignore(self, workspace, project):
        issue = make_issue(project)
        before = Event.objects.count()
        issue.sort_order = 12345
        issue.save()
        issue.save(update_fields=["updated_at"])
        assert Event.objects.count() == before

    def test_description_tronquee(self, workspace, project):
        issue = make_issue(project)
        issue.description_html = "<p>" + "x" * 2000 + "</p>"
        issue.save()
        event = events(workspace, "work_item.updated")[-1]
        assert event.metadata["changed_fields"] == ["description"]
        assert len(event.new_value["description"]) == signals.TEXT_LIMIT

    def test_commentaire(self, workspace, project, create_user):
        issue = make_issue(project)
        comment = IssueComment.objects.create(
            issue=issue,
            project=project,
            workspace=workspace,
            actor=create_user,
            comment_html="<p>Vu avec le client</p>",
        )
        event = events(workspace, "comment.created")[0]
        assert event.target_type == "work_item_comment"
        assert event.metadata["work_item_id"] == str(issue.id)
        assert event.new_value == {"comment": "Vu avec le client"}
        comment.delete()
        assert events(workspace, "comment.deleted")

    def test_membres_et_roles(self, workspace, project):
        user = User.objects.create(email="marie@exemple.fr", username="marie", display_name="Marie")
        membership = WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
        assert events(workspace, "member.added")[-1].target_display_name == "Marie"
        membership.role = 20
        membership.save()
        changed = events(workspace, "member.role_changed")[0]
        assert changed.category == "role"
        assert (changed.old_value, changed.new_value) == ({"role": "member"}, {"role": "admin"})
        pm = ProjectMember.objects.create(project=project, member=user, role=15, is_active=True)
        pm.is_active = False
        pm.save()
        removed = events(workspace, "project_member.removed")[0]
        assert removed.project_id == project.id and removed.category == "member"

    def test_connexion(self, workspace, create_user):
        request = RequestFactory().get("/auth/sign-in/", HTTP_USER_AGENT="Navigateur de test")
        request.META["REMOTE_ADDR"] = "10.1.2.3"
        user_logged_in.send(sender=User, request=request, user=create_user)
        login = events(workspace, "user.login")[0]
        assert login.category == "auth" and login.source == "auth"
        assert login.actor == create_user

    def test_activite_de_plane_relue_une_seule_fois(self, workspace, project, create_user):
        issue = make_issue(project)
        since = timezone.now() - timedelta(seconds=1)
        IssueActivity.objects.bulk_create(
            [
                IssueActivity(
                    issue=issue,
                    project=project,
                    workspace=workspace,
                    actor=create_user,
                    verb="updated",
                    field="assignees",
                    old_value="",
                    new_value=create_user.display_name,
                    new_identifier=create_user.id,
                ),
                IssueActivity(
                    issue=issue,
                    project=project,
                    workspace=workspace,
                    actor=create_user,
                    verb="updated",
                    field="labels",
                    old_value=project.label_bug.name,
                    new_value="",
                    old_identifier=project.label_bug.id,
                ),
                IssueActivity(
                    issue=issue, project=project, workspace=workspace, actor=create_user, verb="updated", field="name"
                ),
            ]
        )
        assert signals.record_issue_activities(project.id, create_user.id, since) == 2
        assert signals.record_issue_activities(project.id, create_user.id, since) == 0  # déjà vues
        added = events(workspace, "work_item.assignee_added")[0]
        assert added.new_value["assignee_id"] == str(create_user.id)
        assert events(workspace, "work_item.label_removed")[0].old_value["name"] == "Bogue"

    def test_fin_de_la_tache_celery(self, workspace, project, create_user):
        issue = make_issue(project)

        class Task:
            name = signals.ACTIVITY_TASK

            def run(self, type, requested_data, current_instance, issue_id, actor_id, project_id, epoch, **kw):
                pass

        task_id = uuid4().hex
        signals._on_task_prerun(task_id=task_id, task=Task())
        IssueActivity.objects.create(
            issue=issue,
            project=project,
            workspace=workspace,
            actor=create_user,
            verb="created",
            field="cycles",
            new_value="Sprint 4",
            new_identifier=uuid4(),
        )
        signals._on_task_postrun(
            task_id=task_id,
            task=Task(),
            kwargs={"project_id": str(project.id), "actor_id": str(create_user.id), "issue_id": str(issue.id)},
        )
        assert events(workspace, "work_item.cycle_added")[0].new_value["name"] == "Sprint 4"

    def test_muet(self, workspace, project):
        with flow.muted():
            make_issue(project)
        assert not events(workspace, "work_item.created")


@pytest.mark.unit
class TestAbonnes:
    def test_abonne_appele_seulement_si_interesse(self, workspace, project, monkeypatch):
        seen = []
        monkeypatch.setattr(flow, "SYNC_DISPATCH", True)
        monkeypatch.setattr(flow, "_CONSUMERS", {})
        flow.register_consumer("test", seen.append, lambda e: e.event_name == "work_item.created")
        issue = make_issue(project)
        issue.name = "Nouveau titre"
        issue.save()
        assert [e.event_name for e in seen] == ["work_item.created"]

    def test_abonne_en_erreur_n_empeche_rien(self, workspace, project, monkeypatch):
        monkeypatch.setattr(flow, "SYNC_DISPATCH", True)
        monkeypatch.setattr(flow, "_CONSUMERS", {})

        def boom(event):
            raise RuntimeError("panne")

        flow.register_consumer("panne", boom)
        issue = make_issue(project)
        assert issue.pk and events(workspace, "work_item.created")


# --- Requête : auteur, adresse IP, origine -----------------------------------------------


@pytest.mark.unit
class TestContexteDeRequete:
    def test_creation_par_cle_d_api(self, workspace, project, create_user, api_key_client):
        response = api_key_client.post(
            f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/work-items/",
            {"name": "Créée par l'API"},
            format="json",
            HTTP_USER_AGENT="client-sdk/1.0",
            REMOTE_ADDR="203.0.113.7",
        )
        assert response.status_code == 201, response.content
        event = events(workspace, "work_item.created")[-1]
        assert event.actor_id == create_user.id
        assert (event.actor_type, event.source) == ("api_token", "api")
        assert event.ip_address == "203.0.113.7"
        assert event.user_agent == "client-sdk/1.0"


# --- Route du SDK : api/v2/workspaces/<slug>/audit-logs/ ---------------------------------


@pytest.mark.unit
class TestRouteAuditLogs:
    def test_liste_par_curseur_au_format_du_sdk(self, workspace, project, session_client):
        for n in range(5):
            make_issue(project, name=f"Tâche {n}")
        response = session_client.get(audit_url(workspace), {"paginate": "cursor", "per_page": 3})
        assert response.status_code == 200, response.content
        page = CursorPage[AuditLog].model_validate(response.json())
        assert len(page.data) == 3 and page.has_more
        assert page.data[0].sequence_number > page.data[1].sequence_number  # plus récent d'abord
        nxt = session_client.get(
            audit_url(workspace), {"paginate": "cursor", "per_page": 3, "cursor": page.next_cursor}
        )
        rest = CursorPage[AuditLog].model_validate(nxt.json())
        ids = {e.id for e in page.data} | {e.id for e in rest.data}
        assert len(ids) == len(page.data) + len(rest.data)
        assert response.json()["data"][0]["event_label"] == "Tâche créée"

    def test_pagination_par_decalage_refusee_comme_plane(self, workspace, session_client):
        response = session_client.get(audit_url(workspace))
        assert response.status_code == 400
        assert response.json()["code"] == "count_pagination_disabled"

    def test_filtres(self, workspace, project, session_client, create_user):
        issue = make_issue(project)
        issue.priority = "urgent"
        issue.save()
        WorkspaceMember.objects.create(
            workspace=workspace, member=User.objects.create(email="x@exemple.fr", username="x"), role=15
        )
        params = {"paginate": "cursor"}
        member = session_client.get(audit_url(workspace), {**params, "category": "member"}).json()["data"]
        assert {e["event_name"] for e in member} == {"member.added", "project_member.added"}
        updated = session_client.get(audit_url(workspace), {**params, "event_name": "work_item.updated"}).json()
        assert len(updated["data"]) == 1
        prefix = session_client.get(audit_url(workspace), {**params, "event_name": "work_item.*"}).json()
        assert {e["event_name"] for e in prefix["data"]} == {"work_item.created", "work_item.updated"}
        target = session_client.get(audit_url(workspace), {**params, "target_id": str(issue.id)}).json()
        assert len(target["data"]) == 2
        future = (timezone.now() + timedelta(days=1)).date().isoformat()
        assert not session_client.get(audit_url(workspace), {**params, "created_after": future}).json()["data"]
        bad = session_client.get(audit_url(workspace), {**params, "category": "nimporte"})
        assert bad.status_code == 400
        fields = session_client.get(audit_url(workspace), {**params, "fields": "event_name"}).json()["data"][0]
        assert set(fields) == {"id", "event_name"}

    def test_detail(self, workspace, project, session_client):
        make_issue(project)
        event = events(workspace)[0]
        response = session_client.get(audit_url(workspace, f"{event.id}/"))
        assert AuditLog.model_validate(response.json()).id == str(event.id)
        assert session_client.get(audit_url(workspace, f"{uuid4()}/")).status_code == 404

    def test_cle_d_api(self, workspace, project, api_key_client):
        make_issue(project)
        response = api_key_client.get(audit_url(workspace), {"paginate": "cursor"})
        assert response.status_code == 200
        CursorPage[AuditLog].model_validate(response.json())

    def test_droits(self, workspace, project):
        assert (
            client_for(workspace, project, 15, 15).get(audit_url(workspace), {"paginate": "cursor"}).status_code == 403
        )
        assert client_for(workspace, project, 5, 5).get(audit_url(workspace), {"paginate": "cursor"}).status_code == 403
        assert other_workspace_admin().get(audit_url(workspace), {"paginate": "cursor"}).status_code == 403
        assert (
            client_for(workspace, None, 20, None).get(audit_url(workspace), {"paginate": "cursor"}).status_code == 200
        )


# --- Réglages, purge, export -------------------------------------------------------------


@pytest.mark.unit
class TestConservation:
    def settings_url(self, workspace):
        return f"/api/plus/events/workspaces/{workspace.slug}/audit/settings/"

    def test_reglage(self, workspace, session_client):
        assert session_client.get(self.settings_url(workspace)).json()["retention_days"] == 365
        response = session_client.patch(self.settings_url(workspace), {"retention_days": 90}, format="json")
        assert response.status_code == 200 and response.json()["retention_days"] == 90
        assert events(workspace, "audit.settings_updated")[0].new_value == {"retention_days": 90}
        refused = session_client.patch(self.settings_url(workspace), {"retention_days": 3}, format="json")
        assert refused.status_code == 400 and "entre 30 et 3650" in refused.json()["error"]

    def test_reglage_reserve_aux_administrateurs(self, workspace, project):
        member = client_for(workspace, project, 15, 15)
        assert member.get(self.settings_url(workspace)).status_code == 403
        assert member.patch(self.settings_url(workspace), {"retention_days": 60}, format="json").status_code == 403

    def test_purge(self, workspace, project):
        make_issue(project)
        AuditSettings.objects.create(workspace=workspace, retention_days=30)
        old = events(workspace)[0]
        Event.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=31))
        recent = Event.objects.filter(workspace=workspace).count() - 1
        assert services.purge_expired() == 1
        assert Event.objects.filter(workspace=workspace).count() == recent

    def test_facettes(self, workspace, project, session_client, create_user):
        with flow.acting(create_user, source="platform"):
            make_issue(project)
        data = session_client.get(f"/api/plus/events/workspaces/{workspace.slug}/audit/facets/").json()
        assert {"key": "work_item.created", "label": "Tâche créée"} in data["events"]
        assert data["actors"][0]["id"] == str(create_user.id)

    @pytest.mark.skipif("plane_plus.exports" not in settings.PLANE_EXTRA_APPS, reason="file d'export absente")
    def test_export(self, workspace, project, create_user):
        from types import SimpleNamespace

        from plane_plus.events import exports
        from plane_plus.exports.registry import ExportError

        issue = make_issue(project)
        issue.state = project.states["done"]
        issue.save()
        params = exports.validate_params(create_user, workspace, {"event_name": "work_item.*", "nope": 1})
        assert params == {"event_name": "work_item.*"}
        job = SimpleNamespace(requested_by_id=create_user.id, workspace_id=workspace.id, params=params)
        table = exports.build(job)
        assert len(table.rows) == 2
        assert "État : À faire → Terminé" in table.rows[0][9]
        member = client_for(workspace, project, 15, 15).user
        with pytest.raises(ExportError):
            exports.validate_params(member, workspace, {})


@pytest.mark.unit
@pytest.mark.skipif(
    not {"plane_plus.automations", "plane_plus.github"} <= set(settings.PLANE_EXTRA_APPS),
    reason="démonstration complète : automatisations et GitHub activés",
)
def test_donnees_de_demonstration(workspace, project, create_user):
    from plane_plus.automations.models import Automation, AutomationRun
    from plane_plus.events.demo import run
    from plane_plus.github.models import GithubReference

    other = make_project(workspace, create_user, identifier="APP", name="Appli")
    ids = run(create_user, workspace, [project, other])
    again = run(create_user, workspace, [project, other])  # idempotent
    assert ids["events_rule_ids"] == again["events_rule_ids"]
    assert Automation.objects.filter(project=project).count() == 4
    assert AutomationRun.objects.filter(automation__project=project, status="succeeded").exists()
    refs = GithubReference.objects.filter(repository_id=ids["events_repository_id"])
    assert {r.kind for r in refs} == {"commit", "branch", "pull_request"}
    assert refs.filter(kind="pull_request", state="merged").exists()
    assert Event.objects.filter(workspace=workspace, actor=create_user, event_name="member.role_changed").exists()
