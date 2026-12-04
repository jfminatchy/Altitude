# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 11 (3.5) : automatisations (plane_plus.automations) — moteur, boucles, routes du SDK et de l'écran."""

import hashlib
import hmac
import json
from uuid import uuid4

import pytest
from django.conf import settings

from plane.db.models import Issue, IssueComment, ProjectMember, User

from .lot11_helpers import client_for, make_issue, make_project, other_workspace_admin

pytestmark = pytest.mark.skipif(
    "plane_plus.automations" not in settings.PLANE_EXTRA_APPS,
    reason="lancer avec PLANE_EXTRA_APPS=...,plane_plus.events,plane_plus.automations",
)

if "plane_plus.automations" in settings.PLANE_EXTRA_APPS:
    from plane_plus.automations import engine, handlers, services
    from plane_plus.automations.models import Automation, AutomationRun
    from plane_plus.events import flow
    from plane_plus.events.models import Event

    from .sdk_models_events import (
        Automation as SdkAutomation,
        AutomationActivity,
        AutomationEdge,
        AutomationNode,
        AutomationWebhookSecret,
        CreateAutomation,
        CreateAutomationEdge,
        CreateAutomationNode,
        CursorPage,
        OffsetPage,
        SetAutomationStatus,
    )


@pytest.fixture
def project(db, workspace, create_user):
    return make_project(workspace, create_user)


@pytest.fixture
def sync(monkeypatch):
    """Les événements sont remis tout de suite aux automatisations (sans Celery)."""
    monkeypatch.setattr(flow, "SYNC_DISPATCH", True)


def rule(project, user, trigger, actions, conditions=None, enabled=True, name="Règle"):
    return services.save_rule(
        project.workspace,
        project,
        user,
        {
            "name": name,
            "trigger": trigger,
            "conditions": conditions,
            "actions": actions,
            "is_enabled": enabled,
        },
    )


def comments(issue):
    return list(IssueComment.objects.filter(issue=issue).values_list("comment_stripped", flat=True))


def v2(workspace, project=None, suffix=""):
    base = f"/api/v2/workspaces/{workspace.slug}/"
    return f"{base}projects/{project.id}/automations/{suffix}" if project else f"{base}automations/{suffix}"


def plus(workspace, project, suffix=""):
    return f"/api/plus/automations/workspaces/{workspace.slug}/projects/{project.id}/{suffix}"


# --- Réglages des nœuds ------------------------------------------------------------------


@pytest.mark.unit
class TestValidation:
    def test_noeud_inconnu(self, project):
        with pytest.raises(handlers.HandlerError, match="n'est pas un nœud action connu"):
            handlers.validate_node("action", "send_email", {}, project)

    def test_etat_d_un_autre_projet(self, workspace, project, create_user):
        other = make_project(workspace, create_user, identifier="APP", name="Appli")
        with pytest.raises(handlers.HandlerError, match="n'appartient pas au projet"):
            handlers.validate_node("action", "change_state", {"state_id": str(other.states["done"].id)}, project)

    def test_responsable_non_membre(self, project):
        user = User.objects.create(email="n@exemple.fr", username="n")
        with pytest.raises(handlers.HandlerError, match="membre du projet"):
            handlers.validate_node("action", "change_assignees", {"assignee_ids": [str(user.id)]}, project)

    def test_conditions(self, project):
        with pytest.raises(handlers.HandlerError, match="Champ de condition inconnu"):
            handlers.validate_node("condition", "work_item_matches", {"conditions": [{"field": "x"}]}, project)
        clean = handlers.validate_node(
            "condition",
            "work_item_matches",
            {"conditions": [{"field": "priority", "operator": "in", "value": ["high", "urgent"]}]},
            project,
        )
        assert clean["match"] == "all"

    def test_webhook_adresse(self, project):
        with pytest.raises(handlers.HandlerError, match="http"):
            handlers.validate_node("action", "call_webhook", {"url": "ftp://exemple.fr"}, project)

    def test_regle_sans_action_refusee(self, project, create_user):
        with pytest.raises(services.AutomationError, match="au moins une action"):
            rule(project, create_user, {"handler_name": "record_created"}, [])

    def test_activation_d_un_graphe_sans_action_refusee(self, workspace, project, create_user):
        automation = services.create_automation(workspace, project, create_user, {"name": "Vide"})
        services.create_node(
            automation, create_user, {"node_type": "trigger", "handler_name": "record_created", "name": "Quand"}
        )
        with pytest.raises(services.AutomationError, match="Aucune action"):
            services.set_status(automation, create_user, True)

    def test_regle_lineaire_relue(self, project, create_user):
        automation = rule(
            project,
            create_user,
            {"handler_name": "state_changed", "config": {"to_state_groups": ["completed"]}},
            [{"handler_name": "add_comment", "config": {"text": "Merci !"}}],
            conditions={"conditions": [{"field": "priority", "operator": "is", "value": "high"}]},
        )
        data = services.to_rule(automation)
        assert data["editable"] and data["status"] == "published"
        assert data["trigger"]["handler_name"] == "state_changed"
        assert data["conditions"]["conditions"][0]["field"] == "priority"
        assert [a["handler_name"] for a in data["actions"]] == ["add_comment"]


# --- Exécution ---------------------------------------------------------------------------


@pytest.mark.unit
class TestMoteur:
    def test_etat_termine_commentaire_et_priorite(self, project, create_user, sync):
        rule(
            project,
            create_user,
            {"handler_name": "state_changed", "config": {"to_state_groups": ["completed"]}},
            [
                {"handler_name": "add_comment", "config": {"text": "{identifier} terminée ({event})."}},
                {"handler_name": "change_priority", "config": {"priority": "low"}},
            ],
        )
        issue = make_issue(project, priority="high")
        issue.state = project.states["done"]
        issue.save()
        issue.refresh_from_db()
        assert issue.priority == "low"
        assert comments(issue) == [f"WEB-{issue.sequence_id} terminée (Tâche modifiée)."]
        run = AutomationRun.objects.get()
        assert run.status == "succeeded" and run.actions_done == 2
        assert [s.verb for s in run.steps.order_by("created_at")] == [
            "run.started",
            "trigger.matched",
            "action.executed",
            "action.executed",
        ]
        # Les effets sont attribués au robot et portent la chaîne de l'automatisation
        effect = Event.objects.filter(event_name="work_item.updated").order_by("-sequence_number").first()
        assert effect.actor.is_bot and effect.actor.display_name == "Automatisations"
        assert effect.metadata["automation"]["chain"] == [str(run.automation_id)]
        assert effect.actor_type == "system"

    def test_condition_non_remplie(self, project, create_user, sync):
        rule(
            project,
            create_user,
            {"handler_name": "record_created"},
            [{"handler_name": "change_priority", "config": {"priority": "urgent"}}],
            conditions={"conditions": [{"field": "name", "operator": "contains", "value": "urgent"}]},
        )
        calm = make_issue(project, name="Relire la page d'accueil")
        hot = make_issue(project, name="Panne URGENT du paiement")
        calm.refresh_from_db()
        hot.refresh_from_db()
        assert (calm.priority, hot.priority) == ("none", "urgent")
        statuses = sorted(AutomationRun.objects.values_list("message", flat=True))
        assert statuses == ["1 action(s) exécutée(s).", "Conditions non remplies."]

    def test_responsables_et_libelles(self, project, create_user, sync):
        rule(
            project,
            create_user,
            {"handler_name": "record_created"},
            [
                {"handler_name": "change_assignees", "config": {"mode": "add", "assignee_ids": [str(create_user.id)]}},
                {"handler_name": "change_labels", "config": {"mode": "set", "label_ids": [str(project.label_bug.id)]}},
            ],
        )
        issue = make_issue(project)
        assert list(issue.assignees.values_list("id", flat=True)) == [create_user.id]
        assert list(issue.labels.values_list("id", flat=True)) == [project.label_bug.id]

    def test_regle_desactivee(self, project, create_user, sync):
        rule(
            project,
            create_user,
            {"handler_name": "record_created"},
            [{"handler_name": "change_priority", "config": {"priority": "urgent"}}],
            enabled=False,
        )
        issue = make_issue(project)
        issue.refresh_from_db()
        assert issue.priority == "none" and not AutomationRun.objects.exists()

    def test_pas_de_boucle_sur_ses_propres_effets(self, project, create_user, sync):
        rule(
            project,
            create_user,
            {"handler_name": "record_updated"},
            [{"handler_name": "change_priority", "config": {"priority": "urgent"}}],
        )
        issue = make_issue(project)
        issue.name = "Titre corrigé"
        issue.save()
        assert AutomationRun.objects.count() == 1

    def test_deux_regles_qui_se_renvoient_la_balle(self, project, create_user, sync):
        """A : priorité -> état « En cours » ; B : état -> priorité « basse ». Chacune ne joue qu'une fois."""
        a = rule(
            project,
            create_user,
            {"handler_name": "priority_changed"},
            [{"handler_name": "change_state", "config": {"state_id": str(project.states["doing"].id)}}],
            name="A",
        )
        b = rule(
            project,
            create_user,
            {"handler_name": "state_changed"},
            [{"handler_name": "change_priority", "config": {"priority": "low"}}],
            name="B",
        )
        issue = make_issue(project)
        issue.priority = "high"
        issue.save()
        assert a.runs.count() == 1 and b.runs.count() == 1
        issue.refresh_from_db()
        assert (issue.priority, issue.state_id) == ("low", project.states["doing"].id)

    def test_profondeur_maximale(self, workspace, project, create_user):
        automation = rule(
            project,
            create_user,
            {"handler_name": "record_updated"},
            [{"handler_name": "change_priority", "config": {"priority": "urgent"}}],
        )
        issue = make_issue(project)
        event = Event.objects.create(
            workspace=workspace,
            project=project,
            event_name="work_item.updated",
            target_type="work_item",
            target_id=issue.id,
            metadata={"changed_fields": ["name"], "automation": {"chain": [str(uuid4()) for _ in range(3)]}},
        )
        run = engine.run_automation(automation, event)
        assert run.status == "skipped" and "boucle" in run.message

    def test_limite_par_minute(self, workspace, project, create_user):
        automation = rule(
            project,
            create_user,
            {"handler_name": "record_updated"},
            [{"handler_name": "add_comment", "config": {"text": "Vu"}}],
        )
        issue = make_issue(project)
        for _ in range(engine.RATE_LIMIT):
            AutomationRun.objects.create(automation=automation, work_item_id=issue.id, status="succeeded")
        event = Event.objects.create(
            workspace=workspace,
            project=project,
            event_name="work_item.updated",
            target_type="work_item",
            target_id=issue.id,
            metadata={"changed_fields": ["name"]},
        )
        assert engine.run_automation(automation, event).status == "skipped"
        assert comments(issue) == []

    def test_action_en_echec_tracee(self, project, create_user, sync):
        automation = rule(
            project,
            create_user,
            {"handler_name": "record_created"},
            [{"handler_name": "move_to_cycle", "config": {"cycle_id": "current"}}],
        )
        make_issue(project)
        run = automation.runs.get()
        assert run.status == "failed" and "Aucun cycle en cours" in run.message

    def test_webhook_signe(self, project, create_user, sync, monkeypatch):
        calls = []

        class Answer:
            status_code = 200

        def fake_fetch(method, url, **kwargs):
            calls.append((url, kwargs))
            return Answer()

        monkeypatch.setattr("plane.utils.url_security.pinned_fetch", fake_fetch)
        rule(
            project,
            create_user,
            {"handler_name": "record_created"},
            [{"handler_name": "call_webhook", "config": {"url": "https://hooks.exemple.fr/plane", "secret": "s3cr3t"}}],
        )
        issue = make_issue(project)
        url, kwargs = calls[0]
        body = kwargs["data"]
        assert url == "https://hooks.exemple.fr/plane"
        assert json.loads(body)["work_item"]["identifier"] == f"WEB-{issue.sequence_id}"
        expected = "sha256=" + hmac.new(b"s3cr3t", body, hashlib.sha256).hexdigest()
        assert kwargs["headers"]["X-Plane-Plus-Signature"] == expected

    def test_automatisation_de_l_espace_limitee_a_des_projets(self, workspace, project, create_user, sync):
        other = make_project(workspace, create_user, identifier="APP", name="Appli")
        automation = services.create_automation(
            workspace, None, create_user, {"name": "Partout", "project_ids": [str(other.id)]}
        )
        trigger = services.create_node(
            automation, create_user, {"node_type": "trigger", "handler_name": "record_created", "name": "Quand"}
        )
        action = services.create_node(
            automation,
            create_user,
            {"node_type": "action", "handler_name": "add_comment", "name": "Alors", "config": {"text": "Bienvenue"}},
        )
        services.create_edge(automation, create_user, {"source_node_id": trigger.id, "target_node_id": action.id})
        services.set_status(automation, create_user, True)
        here, there = make_issue(project), make_issue(other)
        assert comments(here) == [] and comments(there) == ["Bienvenue"]


# --- Routes du SDK (api/v2/.../automations) ----------------------------------------------


@pytest.mark.unit
class TestRoutesSdk:
    def test_cycle_complet_avec_les_corps_du_sdk(self, workspace, project, session_client, create_user, sync):
        body = CreateAutomation(name="Clôture", scope="WorkItem", description="Commentaire à la clôture")
        response = session_client.post(v2(workspace, project), body.model_dump(exclude_none=True), format="json")
        assert response.status_code == 201, response.content
        automation = SdkAutomation.model_validate(response.json())
        assert automation.status == "draft" and automation.project_ids == [str(project.id)]
        base = f"{automation.id}/"
        trigger = AutomationNode.model_validate(
            session_client.post(
                v2(workspace, project, base + "nodes/"),
                CreateAutomationNode(
                    handler_name="state_changed",
                    name="Quand c'est fini",
                    node_type="trigger",
                    config={"to_state_groups": ["completed"]},
                ).model_dump(exclude_none=True),
                format="json",
            ).json()
        )
        action = AutomationNode.model_validate(
            session_client.post(
                v2(workspace, project, base + "nodes/"),
                CreateAutomationNode(
                    handler_name="add_comment", name="Remercier", node_type="action", config={"text": "Bravo"}
                ).model_dump(exclude_none=True),
                format="json",
            ).json()
        )
        edge = session_client.post(
            v2(workspace, project, base + "edges/"),
            CreateAutomationEdge(source_node_id=trigger.id, target_node_id=action.id).model_dump(exclude_none=True),
            format="json",
        )
        assert edge.status_code == 201
        AutomationEdge.model_validate(edge.json())
        status = session_client.post(
            v2(workspace, project, base + "status/"), SetAutomationStatus(is_enabled=True).model_dump(), format="json"
        )
        assert status.status_code == 204
        listed = session_client.get(v2(workspace, project), {"is_enabled": "true"})
        page = OffsetPage[SdkAutomation].model_validate(listed.json())
        assert page.total_count == 1 and page.data[0].status == "published"
        cursor = session_client.get(v2(workspace, project, base + "nodes/"), {"paginate": "cursor", "per_page": 1})
        nodes = CursorPage[AutomationNode].model_validate(cursor.json())
        assert nodes.has_more and nodes.next_cursor == "1"

        issue = make_issue(project)
        issue.state = project.states["done"]
        issue.save()
        assert comments(issue) == ["Bravo"]
        activities = session_client.get(v2(workspace, project, base + "activities/"), {"verb": "action.executed"})
        page = OffsetPage[AutomationActivity].model_validate(activities.json())
        assert page.data and page.data[0].automation_node_id == action.id
        detail = session_client.get(v2(workspace, project, base))
        assert SdkAutomation.model_validate(detail.json()).run_count == 1

        patched = session_client.patch(v2(workspace, project, base), {"name": "Clôture des tâches"}, format="json")
        assert patched.json()["name"] == "Clôture des tâches"
        assert session_client.delete(v2(workspace, project, base + f"edges/{edge.json()['id']}/")).status_code == 204
        # Le lien retiré, plus aucune action n'est atteignable : l'automatisation est désactivée
        assert session_client.get(v2(workspace, project, base)).json()["is_enabled"] is False
        assert session_client.delete(v2(workspace, project, base)).status_code == 204
        assert not Automation.objects.exists()

    def test_erreurs_au_format_problem(self, workspace, project, session_client):
        response = session_client.post(v2(workspace, project), {"name": "X", "scope": "Cycle"}, format="json")
        assert response.status_code == 400 and response["Content-Type"] == "application/problem+json"
        assert "WorkItem" in response.json()["detail"]
        missing = session_client.get(v2(workspace, project, f"{uuid4()}/"))
        assert missing.status_code == 404

    def test_secret_du_declencheur_webhook(self, workspace, project, session_client, create_user, sync):
        automation = rule(
            project,
            create_user,
            {"handler_name": "webhook_received"},
            [{"handler_name": "add_comment", "config": {"text": "Appel reçu"}}],
        )
        node = automation.nodes.get(node_type="trigger")
        response = session_client.post(
            v2(workspace, project, f"{automation.id}/nodes/{node.id}/regenerate-webhook-secret/")
        )
        secret = AutomationWebhookSecret.model_validate(response.json()).secret
        assert secret and len(secret) == 48
        issue = make_issue(project)
        raw = json.dumps({"identifier": f"web-{issue.sequence_id}", "data": {"source": "ci"}}).encode()
        sign = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
        from rest_framework.test import APIClient

        anonymous = APIClient()
        hook = f"/api/plus/automations/hooks/{node.id}/"
        bad = anonymous.post(hook, raw, content_type="application/json", HTTP_X_PLANE_PLUS_SIGNATURE="sha256=00")
        assert bad.status_code == 401
        ok = anonymous.post(hook, raw, content_type="application/json", HTTP_X_PLANE_PLUS_SIGNATURE=sign)
        assert ok.status_code == 202, ok.content
        assert comments(issue) == ["Appel reçu"]

    def test_droits(self, workspace, project, create_user):
        automation = services.create_automation(workspace, project, create_user, {"name": "R"})
        member = client_for(workspace, project, 15, 15)
        assert member.get(v2(workspace, project)).status_code == 200
        assert member.post(v2(workspace, project), {"name": "X", "scope": "WorkItem"}, format="json").status_code == 403
        assert member.post(v2(workspace, project, f"{automation.id}/status/"), {"is_enabled": True}).status_code == 403
        guest = client_for(workspace, project, 5, 5)
        assert guest.get(v2(workspace, project)).status_code == 403
        assert other_workspace_admin().get(v2(workspace, project)).status_code == 403
        assert client_for(workspace, project, 15, None).get(v2(workspace, project)).status_code == 403
        # Automatisations de l'espace : administrateurs de l'espace seulement
        assert member.get(v2(workspace)).status_code == 403
        assert client_for(workspace, None, 20, None).get(v2(workspace)).status_code == 200

    def test_cle_d_api(self, workspace, project, api_key_client):
        response = api_key_client.post(
            v2(workspace, project), {"name": "Par l'API", "scope": "WorkItem"}, format="json"
        )
        assert response.status_code == 201
        SdkAutomation.model_validate(response.json())
        assert api_key_client.get(v2(workspace, project)).status_code == 200

    def test_automatisations_de_l_espace(self, workspace, project, session_client):
        response = session_client.post(
            v2(workspace), {"name": "Globale", "scope": "WorkItem", "project_ids": [str(project.id)]}, format="json"
        )
        automation = SdkAutomation.model_validate(response.json())
        assert automation.is_global and automation.project_ids == [str(project.id)]
        assert OffsetPage[SdkAutomation].model_validate(session_client.get(v2(workspace)).json()).total_count == 1
        assert session_client.get(v2(workspace, project)).json()["total_count"] == 0


# --- Routes de l'écran (api/plus/automations/) -------------------------------------------


@pytest.mark.unit
class TestRoutesRegles:
    def test_regles_et_historique(self, workspace, project, session_client, sync):
        body = {
            "name": "Urgences",
            "trigger": {"handler_name": "record_created"},
            "conditions": {"conditions": [{"field": "name", "operator": "contains", "value": "panne"}]},
            "actions": [{"handler_name": "change_priority", "config": {"priority": "urgent"}}],
            "is_enabled": True,
        }
        created = session_client.post(plus(workspace, project, "rules/"), body, format="json")
        assert created.status_code == 201, created.content
        rule_id = created.json()["id"]
        make_issue(project, name="Panne du serveur")
        runs = session_client.get(plus(workspace, project, "runs/"), {"automation_id": rule_id}).json()
        assert runs[0]["status"] == "succeeded" and runs[0]["automation_name"] == "Urgences"
        assert [s["verb"] for s in runs[0]["steps"]][-1] == "action.executed"
        body["actions"] = [{"handler_name": "add_comment", "config": {"text": "Vu"}}]
        updated = session_client.put(plus(workspace, project, f"rules/{rule_id}/"), body, format="json")
        assert updated.json()["actions"][0]["handler_name"] == "add_comment"
        off = session_client.post(
            plus(workspace, project, f"rules/{rule_id}/status/"), {"is_enabled": False}, format="json"
        )
        assert off.json()["is_enabled"] is False
        listed = session_client.get(plus(workspace, project, "rules/")).json()
        assert listed[0]["editable"] is True
        refused = session_client.post(plus(workspace, project, "rules/"), {"name": "x", "trigger": {}}, format="json")
        assert refused.status_code == 400 and "déclencheur" in refused.json()["error"]
        assert session_client.delete(plus(workspace, project, f"rules/{rule_id}/")).status_code == 204

    def test_regle_en_texte_json_comme_le_mcp(self, workspace, project, api_key_client):
        rule_text = json.dumps(
            {
                "trigger": {"handler_name": "comment_created"},
                "actions": [{"handler_name": "change_state", "config": {"state_id": str(project.states["doing"].id)}}],
            }
        )
        body = {"name": "Commentaire = en cours", "rule": rule_text, "is_enabled": True}
        created = api_key_client.post(plus(workspace, project, "rules/"), body, format="json")
        assert created.status_code == 201, created.content
        assert created.json()["trigger"]["handler_name"] == "comment_created"
        bad = api_key_client.post(
            plus(workspace, project, "rules/"), {"name": "x", "rule": "pas du json"}, format="json"
        )
        assert bad.status_code == 400 and "objet JSON" in bad.json()["error"]

    def test_catalogue_et_droits(self, workspace, project):
        member = client_for(workspace, project, 15, 15)
        catalog = member.get(f"/api/plus/automations/workspaces/{workspace.slug}/catalog/").json()
        assert {"handler_name": "add_comment", "label": "Ajouter un commentaire"} in catalog["actions"]
        assert member.get(plus(workspace, project, "rules/")).status_code == 200
        assert member.post(plus(workspace, project, "rules/"), {}, format="json").status_code == 403
        assert client_for(workspace, project, 5, 5).get(plus(workspace, project, "runs/")).status_code == 403

    def test_journal_d_audit(self, workspace, project, session_client):
        session_client.post(
            plus(workspace, project, "rules/"),
            {
                "name": "Audit",
                "trigger": {"handler_name": "record_created"},
                "actions": [{"handler_name": "add_comment", "config": {"text": "x"}}],
                "is_enabled": True,
            },
            format="json",
        )
        names = set(Event.objects.filter(category="integration").values_list("event_name", flat=True))
        assert {"automation.created", "automation.enabled"} <= names


@pytest.mark.unit
def test_membre_retire_puis_tache_creee_par_robot(project, create_user, sync):
    """Un responsable qui n'est plus membre fait échouer l'action, proprement."""
    other = User.objects.create(email="ex@exemple.fr", username="ex")
    pm = ProjectMember.objects.create(project=project, member=other, role=15, is_active=True)
    automation = rule(
        project,
        create_user,
        {"handler_name": "record_created"},
        [{"handler_name": "change_assignees", "config": {"mode": "add", "assignee_ids": [str(other.id)]}}],
    )
    pm.is_active = False
    pm.save()
    issue = make_issue(project)
    run = automation.runs.get()
    assert run.status == "failed" and "membre du projet" in run.message
    assert not Issue.objects.get(pk=issue.pk).assignees.exists()
