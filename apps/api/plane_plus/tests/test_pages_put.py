# SPDX-License-Identifier: AGPL-3.0-only
"""Modification d'une page par l'API (PUT du SDK, PATCH) : le contenu est écrit par le serveur temps réel.

Le serveur temps réel est simulé : il reçoit la demande de remplacement, puis enregistre la page par
les routes « ticket » de l'API, comme le fait apps/live/src/plus/restore.controller.ts.
"""

import base64
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
import requests
from django.conf import settings
from rest_framework.test import APIClient

from plane.db.models import Page, Project, ProjectMember, User, WorkspaceMember

from . import sdk_models as sdk

pytestmark = pytest.mark.skipif(
    "plane_plus.editor" not in settings.PLANE_EXTRA_APPS,
    reason="lancer avec PLANE_EXTRA_APPS=plane_plus.core,plane_plus.wiki,plane_plus.editor",
)

if "plane_plus.editor" in settings.PLANE_EXTRA_APPS:
    from plane_plus.editor.models import PageContentWrite
    from plane_plus.wiki import services as wiki
    from plane_plus.wiki.models import VIEW

SECRET = "secret-de-test-des-pages"
LIVE_POST = "plane_plus.editor.services.requests.post"
# Mise à jour Yjs valide (celle des tests du lot 7) : le binaire n'est pas relu ici.
BINARY = "AQEAAAAAAAA="


@pytest.fixture(autouse=True)
def live_env(monkeypatch):
    monkeypatch.setenv("PLUS_LIVE_URL", "http://live.test/live")
    monkeypatch.setenv("LIVE_SERVER_SECRET_KEY", SECRET)


@pytest.fixture
def member(db, workspace):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"membre-{uid}@exemple.fr", username=f"membre_{uid}", display_name="membre")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    return user


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Projet", identifier="PRJ", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


def v1(workspace, suffix=""):
    return f"/api/v1/workspaces/{workspace.slug}/{suffix}"


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def update_body(**fields):
    """Corps tel que le SDK l'envoie (update_workspace_page / update_project_page)."""
    return sdk.UpdatePage(**fields).model_dump(exclude_none=True, mode="json")


class FakeLive:
    """Serveur temps réel simulé : enregistre la page par les routes « ticket », avec le ticket reçu."""

    def __init__(self, stored=True):
        self.calls = []
        self.stored = stored
        self.tickets_seen = []

    def __call__(self, url, json=None, headers=None, timeout=None):
        self.calls.append({"url": url, "json": json, "headers": headers})
        page_id = url.rstrip("/").split("/")[-2]
        self.tickets_seen.append(PageContentWrite.objects.filter(token=json["token"]).exists())
        ticket_headers = {"HTTP_LIVE_SERVER_SECRET_KEY": SECRET, "HTTP_X_PLUS_RESTORE_TOKEN": json["token"]}
        client = APIClient()
        # Le serveur temps réel charge le document, puis l'enregistre.
        assert client.get(f"/api/plus/editor/live/pages/{page_id}/", **ticket_headers).status_code == 200
        if self.stored and json["replace_body"]:
            response = client.patch(
                f"/api/plus/editor/live/pages/{page_id}/description/",
                {"description_html": json["description_html"], "description_binary": BINARY},
                format="json",
                **ticket_headers,
            )
            assert response.status_code == 200, response.content
        return MagicMock(status_code=200, json=lambda: {"stored": self.stored})

    @property
    def payload(self):
        return self.calls[-1]["json"]


@pytest.mark.contract
class TestPutDuSdk:
    def test_page_du_wiki(self, api_key_client, workspace, create_user):
        page = wiki.create_page(create_user, workspace, {"name": "Guide", "description_html": "<p>Avant</p>"})
        live = FakeLive()
        with patch(LIVE_POST, side_effect=live):
            response = api_key_client.put(
                v1(workspace, f"pages/{page.id}/"),
                update_body(name="Guide v2", description_html="<p>Après</p>"),
                format="json",
            )
        assert response.status_code == 200, response.content
        result = sdk.Page.model_validate(response.json())
        assert result.name == "Guide v2"
        assert result.description_html == "<p>Après</p>"
        # Le serveur temps réel a reçu le corps et le titre, avec un ticket valable pendant l'écriture.
        assert live.calls[0]["url"] == f"http://live.test/live/plus/pages/{page.id}/replace-content/"
        assert live.calls[0]["headers"] == {"live-server-secret-key": SECRET}
        assert live.payload["document_type"] == "workspace_page"
        assert live.payload["project_id"] is None
        assert live.payload["replace_body"] is True
        assert live.payload["description_html"] == "<p>Après</p>"
        assert live.payload["description_binary"] == ""
        assert live.payload["title"] == "Guide v2"
        assert live.tickets_seen == [True]
        assert not PageContentWrite.objects.exists()
        page.refresh_from_db()
        assert page.name == "Guide v2"
        assert page.description_html == "<p>Après</p>"
        assert bytes(page.description_binary) == base64.b64decode(BINARY)
        assert page.updated_by_id == create_user.id

    def test_page_de_projet(self, api_key_client, workspace, project, create_user):
        page = wiki.create_page(create_user, workspace, {"name": "Spécifications"}, project=project)
        live = FakeLive()
        with patch(LIVE_POST, side_effect=live):
            response = api_key_client.put(
                v1(workspace, f"projects/{project.id}/pages/{page.id}/"),
                update_body(description_html="<h2>Objectifs</h2><p>Livrer</p>"),
                format="json",
            )
        assert response.status_code == 200, response.content
        result = sdk.Page.model_validate(response.json())
        assert result.description_html == "<h2>Objectifs</h2><p>Livrer</p>"
        assert result.projects == [str(project.id)]
        assert result.name == "Spécifications"
        assert live.payload["document_type"] == "project_page"
        assert live.payload["project_id"] == str(project.id)
        assert "title" not in live.payload

    def test_titre_seul_par_le_serveur_temps_reel(self, api_key_client, workspace, create_user):
        page = wiki.create_page(create_user, workspace, {"name": "Ancien", "description_html": "<p>Texte</p>"})
        live = FakeLive()
        with patch(LIVE_POST, side_effect=live):
            response = api_key_client.put(
                v1(workspace, f"pages/{page.id}/"), update_body(name="Nouveau"), format="json"
            )
        assert response.status_code == 200, response.content
        assert sdk.Page.model_validate(response.json()).name == "Nouveau"
        assert live.payload["replace_body"] is False
        assert live.payload["title"] == "Nouveau"
        page.refresh_from_db()
        assert page.description_html == "<p>Texte</p>"

    def test_mise_a_jour_partielle(self, api_key_client, workspace, create_user):
        page = wiki.create_page(create_user, workspace, {"name": "Garde", "description_html": "<p>Texte</p>"})
        with patch(LIVE_POST) as post:
            response = api_key_client.put(
                v1(workspace, f"pages/{page.id}/"), update_body(color="#ff0000"), format="json"
            )
        assert response.status_code == 200, response.content
        post.assert_not_called()
        page.refresh_from_db()
        assert (page.name, page.description_html, page.color) == ("Garde", "<p>Texte</p>", "#ff0000")

    def test_contenu_identique_sans_appel(self, api_key_client, workspace, create_user):
        page = wiki.create_page(create_user, workspace, {"name": "P", "description_html": "<p>Même</p>"})
        with patch(LIVE_POST) as post:
            response = api_key_client.put(
                v1(workspace, f"pages/{page.id}/"), update_body(name="P", description_html="<p>Même</p>"), format="json"
            )
        assert response.status_code == 200
        post.assert_not_called()

    def test_page_verrouillee_refusee(self, api_key_client, workspace, create_user):
        page = wiki.create_page(create_user, workspace, {"name": "Figée", "description_html": "<p>Texte</p>"})
        Page.objects.filter(pk=page.pk).update(is_locked=True)
        with patch(LIVE_POST) as post:
            response = api_key_client.put(
                v1(workspace, f"pages/{page.id}/"), update_body(description_html="<p>Non</p>"), format="json"
            )
        assert response.status_code == 400 and "verrouillée" in response.json()["error"]
        post.assert_not_called()
        page.refresh_from_db()
        assert page.description_html == "<p>Texte</p>"

    def test_page_archivee_refusee(self, api_key_client, workspace, project, create_user):
        page = wiki.create_page(create_user, workspace, {"name": "Ancienne"}, project=project)
        wiki.archive_page(create_user, page)
        with patch(LIVE_POST) as post:
            response = api_key_client.put(
                v1(workspace, f"projects/{project.id}/pages/{page.id}/"), update_body(name="Non"), format="json"
            )
        assert response.status_code == 400 and "archivée" in response.json()["error"]
        post.assert_not_called()
        page.refresh_from_db()
        assert page.name == "Ancienne"

    def test_lecture_seule_refusee(self, workspace, create_user, member):
        page = wiki.create_page(create_user, workspace, {"name": "Privée", "access": Page.PRIVATE_ACCESS})
        wiki.share_page(create_user, page, member.id, VIEW)
        with patch(LIVE_POST) as post:
            response = client_for(member).put(
                f"/api/plus/wiki/workspaces/{workspace.slug}/pages/{page.id}/",
                {"description_html": "<p>Non</p>"},
                format="json",
            )
        assert response.status_code == 400 and "modifier" in response.json()["error"]
        post.assert_not_called()


@pytest.mark.unit
class TestServeurTempsReelIndisponible:
    @pytest.fixture
    def page(self, workspace, create_user):
        return wiki.create_page(create_user, workspace, {"name": "Stable", "description_html": "<p>Texte</p>"})

    def assert_rien_ecrit(self, page):
        before = (page.name, page.description_html, page.description_binary, page.color)
        page.refresh_from_db()
        assert (page.name, page.description_html, page.description_binary, page.color) == before
        assert not PageContentWrite.objects.exists()

    def put(self, client, workspace, page):
        body = update_body(name="Changé", description_html="<p>Nouveau</p>", color="#00ff00")
        return client.put(v1(workspace, f"pages/{page.id}/"), body, format="json")

    def test_injoignable(self, api_key_client, workspace, page):
        with patch(LIVE_POST, side_effect=requests.ConnectionError("refusé")):
            response = self.put(api_key_client, workspace, page)
        assert response.status_code == 502 and "temps réel" in response.json()["error"]
        self.assert_rien_ecrit(page)

    def test_erreur_du_serveur(self, api_key_client, workspace, page):
        with patch(LIVE_POST, return_value=MagicMock(status_code=500)):
            response = self.put(api_key_client, workspace, page)
        assert response.status_code == 502
        self.assert_rien_ecrit(page)

    def test_page_non_enregistree(self, api_key_client, workspace, page):
        with patch(LIVE_POST, side_effect=FakeLive(stored=False)):
            response = self.put(api_key_client, workspace, page)
        assert response.status_code == 502
        self.assert_rien_ecrit(page)

    def test_non_configure(self, api_key_client, workspace, page, monkeypatch, settings):
        monkeypatch.delenv("PLUS_LIVE_URL")
        settings.LIVE_URL = None
        with patch(LIVE_POST) as post:
            response = self.put(api_key_client, workspace, page)
        assert response.status_code == 502 and "pas configuré" in response.json()["error"]
        post.assert_not_called()
        self.assert_rien_ecrit(page)


@pytest.mark.unit
class TestPatch:
    def test_contenu_par_le_front(self, workspace, create_user):
        page = wiki.create_page(create_user, workspace, {"name": "Front", "description_html": "<p>Avant</p>"})
        live = FakeLive()
        with patch(LIVE_POST, side_effect=live):
            response = client_for(create_user).patch(
                f"/api/plus/wiki/workspaces/{workspace.slug}/pages/{page.id}/",
                {"description_html": "<p>Après</p>"},
                format="json",
            )
        assert response.status_code == 200, response.content
        assert len(live.calls) == 1 and "title" not in live.payload
        page.refresh_from_db()
        assert page.description_html == "<p>Après</p>"

    def test_contenu_et_titre_par_l_api(self, api_key_client, workspace, create_user):
        page = wiki.create_page(create_user, workspace, {"name": "A", "description_html": "<p>Avant</p>"})
        live = FakeLive()
        with patch(LIVE_POST, side_effect=live):
            response = api_key_client.patch(
                v1(workspace, f"pages/{page.id}/"), {"name": "B", "description_html": "<p>Après</p>"}, format="json"
            )
        assert response.status_code == 200, response.content
        assert live.payload["title"] == "B"
        assert sdk.Page.model_validate(response.json()).description_html == "<p>Après</p>"

    def test_titre_seul_ecrit_en_base(self, workspace, create_user):
        """Chemin du serveur temps réel quand on renomme la page dans l'éditeur : il ne doit pas être rappelé."""
        page = wiki.create_page(create_user, workspace, {"name": "Avant"})
        with patch(LIVE_POST) as post:
            response = client_for(create_user).patch(
                f"/api/plus/wiki/workspaces/{workspace.slug}/pages/{page.id}/", {"name": "Après"}, format="json"
            )
        assert response.status_code == 200
        post.assert_not_called()
        page.refresh_from_db()
        assert page.name == "Après"

    def test_injoignable(self, workspace, create_user):
        page = wiki.create_page(create_user, workspace, {"name": "P", "description_html": "<p>Avant</p>"})
        with patch(LIVE_POST, side_effect=requests.Timeout("lent")):
            response = client_for(create_user).patch(
                f"/api/plus/wiki/workspaces/{workspace.slug}/pages/{page.id}/",
                {"name": "Q", "description_html": "<p>Après</p>"},
                format="json",
            )
        assert response.status_code == 502
        page.refresh_from_db()
        assert (page.name, page.description_html) == ("P", "<p>Avant</p>")


@pytest.mark.unit
def test_ticket_d_ecriture_refuse_apres_usage(workspace, create_user):
    """Le ticket ne vaut que pendant l'écriture : le serveur temps réel ne peut plus s'en servir ensuite."""
    page = wiki.create_page(create_user, workspace, {"name": "P", "description_html": "<p>Avant</p>"})
    live = FakeLive()
    with patch(LIVE_POST, side_effect=live):
        wiki.update_page(create_user, page, {"description_html": "<p>Après</p>"})
    headers = {"HTTP_LIVE_SERVER_SECRET_KEY": SECRET, "HTTP_X_PLUS_RESTORE_TOKEN": live.payload["token"]}
    assert APIClient().get(f"/api/plus/editor/live/pages/{page.id}/", **headers).status_code == 403


MERMAID_API = '<pre><code class="language-mermaid">flowchart LR\n  A[Demande] --> B{Validée ?}\n  C <-- D</code></pre>'
MERMAID_EDITOR = (
    '<pre data-type="mermaid"><code class="language-mermaid">sequenceDiagram\n  Client-&gt;&gt;API: PUT</code></pre>'
)


@pytest.mark.unit
class TestDiagrammeMermaid:
    """Le nettoyage HTML de l'API garde les blocs Mermaid (et échappe le texte pour le serveur temps réel)."""

    def test_nettoyage_garde_le_bloc(self):
        cleaned = wiki.clean_html(MERMAID_API)
        assert '<code class="language-mermaid">' in cleaned
        # « > » et « < » échappés : l'analyseur HTML du serveur temps réel dupliquerait un « --> » brut.
        assert "A[Demande] --&gt; B{Validée ?}" in cleaned
        assert "C &lt;-- D" in cleaned
        assert wiki.clean_html(MERMAID_EDITOR) == MERMAID_EDITOR

    def test_page_creee_et_modifiee_par_le_sdk(self, api_key_client, workspace):
        response = api_key_client.post(
            v1(workspace, "pages/"), {"name": "Schéma", "description_html": MERMAID_API}, format="json"
        )
        assert response.status_code == 201, response.content
        page = sdk.Page.model_validate(response.json())
        assert '<code class="language-mermaid">flowchart LR' in page.description_html
        live = FakeLive()
        with patch(LIVE_POST, side_effect=live):
            response = api_key_client.put(
                v1(workspace, f"pages/{page.id}/"), update_body(description_html=MERMAID_EDITOR), format="json"
            )
        assert response.status_code == 200, response.content
        assert live.payload["description_html"] == MERMAID_EDITOR
        assert sdk.Page.model_validate(response.json()).description_html == MERMAID_EDITOR
