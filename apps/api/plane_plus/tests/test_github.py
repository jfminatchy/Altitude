# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 11 (7.4) : intégration GitHub (plane_plus.github), avec des charges utiles GitHub enregistrées."""

import hashlib
import hmac
import json
from pathlib import Path
from urllib.parse import urlencode
from uuid import uuid4

import pytest
from django.conf import settings
from rest_framework.test import APIClient

from .lot11_helpers import client_for, make_issue, make_project, other_workspace_admin

pytestmark = pytest.mark.skipif(
    "plane_plus.github" not in settings.PLANE_EXTRA_APPS,
    reason="lancer avec PLANE_EXTRA_APPS=...,plane_plus.events,plane_plus.github",
)

if "plane_plus.github" in settings.PLANE_EXTRA_APPS:
    from plane_plus.events import flow
    from plane_plus.events.models import Event
    from plane_plus.github import services
    from plane_plus.github.models import GithubDelivery, GithubReference, GithubRepository

# Charges utiles GitHub enregistrées (aussi rejouées par les données de démonstration)
PAYLOADS = Path(__file__).resolve().parent.parent / "github" / "samples"


def payload(name) -> bytes:
    return (PAYLOADS / f"{name}.json").read_bytes()


@pytest.fixture
def project(db, workspace, create_user):
    return make_project(workspace, create_user)


@pytest.fixture
def issues(project):
    return make_issue(project, name="Formulaire de contact"), make_issue(project, name="Page des tarifs")


@pytest.fixture
def repo(project, create_user):
    return services.link_repository(
        project, create_user, {"repository": "https://github.com/Acme/site-web.git", "merged_state_id": None}
    )


def deliver(repo, event, body, *, secret=None, delivery=None, content_type="application/json"):
    secret = repo.webhook_secret if secret is None else secret
    sign = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return APIClient().post(
        f"/api/plus/github/hooks/{repo.id}/",
        body,
        content_type=content_type,
        HTTP_X_GITHUB_EVENT=event,
        HTTP_X_GITHUB_DELIVERY=delivery or str(uuid4()),
        HTTP_X_HUB_SIGNATURE_256=sign,
    )


def refs(issue, kind=None):
    qs = GithubReference.objects.filter(issue=issue)
    return list(qs.filter(kind=kind) if kind else qs)


def plus(workspace, project, suffix=""):
    return f"/api/plus/github/workspaces/{workspace.slug}/projects/{project.id}/{suffix}"


@pytest.mark.unit
class TestReconnaissance:
    @pytest.mark.parametrize(
        "value, expected",
        [
            ("Acme/site-web", "acme/site-web"),
            ("https://github.com/Acme/site-web.git", "acme/site-web"),
            ("https://github.exemple.fr/equipe/app/", "equipe/app"),
        ],
    )
    def test_nom_du_depot(self, value, expected):
        assert services.normalize_repository(value) == expected

    def test_nom_invalide(self):
        with pytest.raises(services.GithubError):
            services.normalize_repository("pas un dépôt")

    def test_identifiants(self, project, issues):
        first, second = issues
        found = services.find_issues(project, "web-1 et WEB-2, pas WEB-10 ni XWEB-1", f"WEB-{second.sequence_id}")
        assert [i.id for i in found] == [first.id, second.id]


@pytest.mark.unit
class TestWebhook:
    def test_ping(self, repo):
        response = deliver(repo, "ping", payload("ping"))
        assert response.status_code == 200 and response.json()["status"] == "processed"
        assert GithubDelivery.objects.get().message == "Webhook relié."

    def test_signature_invalide(self, repo):
        response = deliver(repo, "ping", payload("ping"), secret="mauvais")
        assert response.status_code == 401
        assert not GithubDelivery.objects.exists()

    def test_push_lie_le_commit_cite(self, repo, issues):
        first, second = issues
        response = deliver(repo, "push", payload("push"))
        assert response.json() == {"status": "processed", "message": "2 commit(s) lu(s).", "linked": 1}
        commit = refs(first, "commit")[0]
        assert commit.ref == "0d1a26e67d8f5eaf1f6ba5c57fc3c7d91ac0fd1c"
        assert commit.title == "WEB-1 : valider l'adresse e-mail du formulaire de contact"
        assert commit.author == "jmartin" and commit.extra["branch"] == "web-1-formulaire-contact"
        assert not refs(second)
        event = Event.objects.get(event_name="github.commit_linked")
        assert event.target_id == first.id and event.category == "integration"

    def test_creation_de_branche(self, repo, issues):
        _first, second = issues
        deliver(repo, "create", payload("create_branch"))
        branch = refs(second, "branch")[0]
        assert branch.ref == "web-2-page-tarifs"
        assert branch.url == "https://github.com/Acme/site-web/tree/web-2-page-tarifs"

    def test_pull_request_ouverte_puis_fusionnee(self, project, repo, issues, create_user):
        first, second = issues
        services.update_repository(repo, create_user, {"merged_state_id": str(project.states["done"].id)})
        deliver(repo, "pull_request", payload("pull_request_opened"))
        pr = refs(first, "pull_request")[0]
        assert (pr.ref, pr.state, pr.url) == ("42", "open", "https://github.com/Acme/site-web/pull/42")
        assert refs(second, "pull_request")  # cité dans la description (« web-2 »)
        assert Event.objects.filter(event_name="github.pull_request_opened").count() == 2

        response = deliver(repo, "pull_request", payload("pull_request_closed_merged"))
        assert "2 passée(s) à l'état choisi" in response.json()["message"]
        first.refresh_from_db()
        second.refresh_from_db()
        assert first.state_id == second.state_id == project.states["done"].id  # WEB-2 suivi par le lien connu
        assert refs(first, "pull_request")[0].state == "merged"
        update = Event.objects.filter(event_name="work_item.updated", target_id=first.id).latest("sequence_number")
        assert update.actor.display_name == "GitHub" and update.actor.is_bot

    def test_sans_etat_choisi_la_tache_ne_bouge_pas(self, project, repo, issues):
        first, _ = issues
        deliver(repo, "pull_request", payload("pull_request_closed_merged"))
        first.refresh_from_db()
        assert first.state_id == project.states["todo"].id
        assert Event.objects.filter(event_name="github.pull_request_merged").exists()

    def test_meme_livraison_ignoree(self, repo, issues):
        deliver(repo, "push", payload("push"), delivery="abc")
        second = deliver(repo, "push", payload("push"), delivery="abc")
        assert second.json()["status"] == "ignored"
        assert GithubReference.objects.count() == 1

    def test_autre_depot_ignore(self, repo, issues):
        body = json.loads(payload("push"))
        body["repository"]["full_name"] = "Pirate/site-web"
        response = deliver(repo, "push", json.dumps(body).encode())
        assert response.json()["status"] == "ignored" and not GithubReference.objects.exists()

    def test_contenu_formulaire(self, repo, issues):
        body = urlencode({"payload": payload("push").decode()}).encode()
        response = deliver(repo, "push", body, content_type="application/x-www-form-urlencoded")
        assert response.json()["linked"] == 1

    def test_evenement_non_suivi(self, repo):
        response = deliver(repo, "issues", b'{"action": "opened"}')
        assert response.json()["status"] == "ignored"

    def test_liaison_desactivee(self, repo, issues, create_user):
        services.update_repository(repo, create_user, {"is_active": False})
        assert deliver(repo, "push", payload("push")).json()["status"] == "ignored"

    @pytest.mark.skipif("plane_plus.automations" not in settings.PLANE_EXTRA_APPS, reason="automatisations absentes")
    def test_automatisation_sur_pr_fusionnee(self, project, repo, issues, create_user, monkeypatch):
        from plane.db.models import IssueComment

        from plane_plus.automations import services as automations

        monkeypatch.setattr(flow, "SYNC_DISPATCH", True)
        automations.save_rule(
            project.workspace,
            project,
            create_user,
            {
                "name": "Recette",
                "trigger": {"handler_name": "pull_request_merged"},
                "actions": [{"handler_name": "add_comment", "config": {"text": "Fusionnée : à recetter."}}],
                "is_enabled": True,
            },
        )
        deliver(repo, "pull_request", payload("pull_request_closed_merged"))
        first, _ = issues
        assert list(IssueComment.objects.filter(issue=first).values_list("comment_stripped", flat=True)) == [
            "Fusionnée : à recetter."
        ]


@pytest.mark.unit
class TestRoutes:
    def test_depots(self, workspace, project, session_client):
        created = session_client.post(
            plus(workspace, project, "repositories/"),
            {"repository": "Acme/site-web", "merged_state_id": str(project.states["done"].id)},
            format="json",
        )
        assert created.status_code == 201, created.content
        data = created.json()
        assert data["webhook_path"] == f"/api/plus/github/hooks/{data['id']}/"
        assert len(data["webhook_secret"]) == 40 and data["has_token"] is False
        again = session_client.post(plus(workspace, project, "repositories/"), {"repository": "acme/SITE-web"})
        assert again.status_code == 400 and "déjà relié" in again.json()["error"]
        repo_url = plus(workspace, project, f"repositories/{data['id']}/")
        patched = session_client.patch(repo_url, {"regenerate_secret": True, "token": "ghp_x"}, format="json").json()
        assert patched["webhook_secret"] != data["webhook_secret"] and patched["has_token"] is True
        assert "token" not in patched
        bad_state = session_client.patch(repo_url, {"merged_state_id": str(uuid4())}, format="json")
        assert bad_state.status_code == 400
        assert session_client.get(repo_url + "deliveries/").json() == []
        assert session_client.delete(repo_url).status_code == 204
        names = set(Event.objects.filter(category="integration").values_list("event_name", flat=True))
        assert {"github.repository_linked", "github.repository_updated", "github.repository_unlinked"} <= names

    def test_verification_avec_jeton(self, workspace, project, session_client, repo, monkeypatch):
        check = plus(workspace, project, f"repositories/{repo.id}/check/")
        assert "jeton" in session_client.post(check).json()["error"]
        repo.token = "ghp_secret"
        repo.save()
        seen = {}

        class Answer:
            status_code = 200

            def json(self):
                return {"full_name": "Acme/site-web", "private": True, "default_branch": "main"}

        def fake_fetch(method, url, **kwargs):
            seen.update(url=url, auth=kwargs["headers"]["Authorization"])
            return Answer()

        monkeypatch.setattr("plane.utils.url_security.pinned_fetch", fake_fetch)
        result = session_client.post(check).json()
        assert result["ok"] and result["default_branch"] == "main"
        assert seen == {"url": "https://api.github.com/repos/acme/site-web", "auth": "Bearer ghp_secret"}

    def test_liens_d_une_tache(self, workspace, project, repo, issues):
        first, _ = issues
        deliver(repo, "push", payload("push"))
        deliver(repo, "pull_request", payload("pull_request_opened"))
        member = client_for(workspace, project, 15, 15)
        data = member.get(plus(workspace, project, f"work-items/{first.id}/github/")).json()
        assert data["repository_linked"] is True
        assert [r["kind"] for r in data["references"]] == ["pull_request", "commit"]
        guest = client_for(workspace, project, 5, 5)
        assert guest.get(plus(workspace, project, f"work-items/{first.id}/github/")).status_code == 403

    def test_droits(self, workspace, project, repo, api_key_client):
        member = client_for(workspace, project, 15, 15)
        assert member.get(plus(workspace, project, "repositories/")).status_code == 403
        assert member.post(plus(workspace, project, "repositories/"), {"repository": "a/b"}).status_code == 403
        assert other_workspace_admin().get(plus(workspace, project, "repositories/")).status_code == 403
        listed = api_key_client.get(plus(workspace, project, "repositories/"))
        assert listed.status_code == 200 and listed.json()[0]["repository"] == "acme/site-web"
        assert GithubRepository.objects.count() == 1
