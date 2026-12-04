# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 7 : éditeur de pages (plane_plus.editor) — versions, tâches dans les pages, Draw.io."""

from datetime import timedelta
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from django.conf import settings
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import (
    FileAsset,
    Issue,
    IssueAssignee,
    Page,
    PageVersion,
    Project,
    ProjectMember,
    State,
    User,
    WorkspaceMember,
)
from plane.bgtasks.page_version_task import track_page_version

from . import sdk_models_editor as sdk

pytestmark = pytest.mark.skipif(
    "plane_plus.editor" not in settings.PLANE_EXTRA_APPS,
    reason="lancer avec PLANE_EXTRA_APPS=plane_plus.core,plane_plus.wiki,plane_plus.editor",
)

if "plane_plus.editor" in settings.PLANE_EXTRA_APPS:
    from plane_plus.editor import services
    from plane_plus.editor.models import EMBED, MANUAL, PageDiagram, PageVersionRestore, PageWorkItemLink
    from plane_plus.wiki import services as wiki
    from plane_plus.wiki.models import VIEW


SECRET = "secret-de-test-du-lot-7"


# --- Données de test ------------------------------------------------------------------


@pytest.fixture(autouse=True)
def live_env(monkeypatch):
    monkeypatch.setenv("PLUS_LIVE_URL", "http://live.test/live")
    monkeypatch.setenv("LIVE_SERVER_SECRET_KEY", SECRET)


@pytest.fixture
def make_user(db, workspace):
    def make(role=15, label="membre"):
        uid = uuid4().hex[:8]
        user = User.objects.create(email=f"{label}-{uid}@exemple.fr", username=f"{label}_{uid}", display_name=label)
        if role is not None:
            WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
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
def project(db, workspace, create_user, member):
    project = Project.objects.create(name="Projet", identifier="PRJ", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    ProjectMember.objects.create(project=project, member=member, role=15, is_active=True)
    return project


@pytest.fixture
def other_project(db, workspace, create_user):
    project = Project.objects.create(name="Secret", identifier="SEC", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def make_issue(workspace, create_user):
    def make(project, name="Tâche", **extra):
        state = State.objects.filter(project=project).first() or State.objects.create(
            name="À faire", color="#3a3a3a", group="unstarted", project=project, workspace=workspace
        )
        return Issue.objects.create(
            name=name, project=project, workspace=workspace, state=state, created_by=create_user, **extra
        )

    return make


@pytest.fixture
def wiki_page(workspace, create_user):
    def make(name="Page", owner=None, **data):
        return wiki.create_page(owner or create_user, workspace, {"name": name, **data})

    return make


def set_content(page, html, user):
    """Enregistre un contenu comme le ferait le serveur temps réel (puis la version de Plane)."""
    import json

    old = json.dumps({"description_html": page.description_html})
    page.description_html = html
    page.description_binary = html.encode()
    page.save()
    track_page_version(page_id=page.id, existing_instance=old, user_id=user.id)
    page.refresh_from_db()
    return PageVersion.objects.filter(page=page).order_by("-last_saved_at").first()


def age(version, minutes=30):
    """Vieillit une version : la suivante en créera une nouvelle au lieu de s'y fusionner."""
    PageVersion.objects.filter(pk=version.pk).update(last_saved_at=timezone.now() - timedelta(minutes=minutes))


def editor(workspace, suffix=""):
    return f"/api/plus/editor/workspaces/{workspace.slug}/{suffix}"


def live_ok(*args, **kwargs):
    response = MagicMock()
    response.status_code = 200
    return response


# --- 4.4 Versions : liste, détail, comparaison ----------------------------------------------


@pytest.mark.unit
class TestVersions:
    def test_liste_avec_auteur(self, wiki_page, create_user, member, workspace):
        page = wiki_page("Procédure")
        v1 = set_content(page, "<p>Première version</p>", create_user)
        age(v1)
        set_content(page, "<p>Deuxième version</p>", member)
        response = client_for(member).get(editor(workspace, f"pages/{page.id}/versions/"))
        assert response.status_code == 200
        rows = response.json()
        assert [r["owned_by_name"] for r in rows] == ["membre", create_user.display_name or create_user.email]
        assert rows[0]["restored_from"] is None

    def test_detail_et_droits(self, wiki_page, create_user, member, outsider, guest, workspace):
        page = wiki_page("Privée", access=Page.PRIVATE_ACCESS)
        version = set_content(page, "<p>Secret</p>", create_user)
        url = editor(workspace, f"pages/{page.id}/versions/{version.id}/")
        assert client_for(create_user).get(url).json()["description_html"] == "<p>Secret</p>"
        for user in (member, guest, outsider):
            assert client_for(user).get(url).status_code in (403, 404)

    def test_version_d_une_autre_page(self, wiki_page, create_user, workspace):
        a, b = wiki_page("A"), wiki_page("B")
        version = set_content(a, "<p>A</p>", create_user)
        response = client_for(create_user).get(editor(workspace, f"pages/{b.id}/versions/{version.id}/"))
        assert response.status_code == 404

    def test_comparaison_avec_la_version_actuelle(self, wiki_page, create_user, workspace):
        page = wiki_page()
        old = set_content(page, "<h1>Titre</h1><p>Le chat dort.</p><p>Paragraphe retiré</p>", create_user)
        age(old)
        set_content(page, "<h1>Titre</h1><p>Le chat mange.</p><ul><li><p>Nouveau point</p></li></ul>", create_user)
        data = client_for(create_user).get(editor(workspace, f"pages/{page.id}/versions/{old.id}/compare/")).json()
        ops = [(b["op"], b["kind"]) for b in data["blocks"]]
        assert ("equal", "heading") in ops
        changed = next(b for b in data["blocks"] if b["op"] == "changed")
        assert {"op": "removed", "text": "dort."} in changed["segments"]
        assert {"op": "added", "text": "mange."} in changed["segments"]
        assert data["stats"]["added"] >= 1 and data["stats"]["removed"] >= 1
        assert data["against"] == "current"

    def test_comparaison_entre_deux_versions(self, wiki_page, create_user, workspace):
        page = wiki_page()
        v1 = set_content(page, "<p>Un</p>", create_user)
        age(v1)
        v2 = set_content(page, "<p>Un</p><p>Deux</p>", create_user)
        url = editor(workspace, f"pages/{page.id}/versions/{v1.id}/compare/?against={v2.id}")
        data = client_for(create_user).get(url).json()
        assert data["blocks"] == [
            {"op": "equal", "kind": "paragraph", "text": "Un"},
            {"op": "added", "kind": "paragraph", "text": "Deux"},
        ]

    def test_blocs_comparables(self, project, make_issue):
        issue = make_issue(project, "Corriger la connexion")
        html = (
            '<ul data-type="taskList"><li data-type="taskItem" data-checked="true"><p>Fait</p></li></ul>'
            f'<issue-embed-component entity_identifier="{issue.id}"></issue-embed-component>'
            '<drawio-component diagram_id="12345678-aaaa"></drawio-component>'
            "<table><tbody><tr><td><p>A</p></td><td><p>B</p></td></tr></tbody></table>"
        )
        blocks = services.html_blocks(html, services._issue_labels(html))
        assert blocks == [
            ("list_item", "☑ Fait"),
            ("work_item", f"Tâche PRJ-{issue.sequence_id} Corriger la connexion"),
            ("diagram", "Diagramme (12345678)"),
            ("table_row", "A | B"),
        ]


# --- 4.4 Restauration -----------------------------------------------------------------------


@pytest.mark.unit
class TestRestauration:
    @pytest.fixture
    def history(self, wiki_page, create_user):
        page = wiki_page("Historique")
        old = set_content(page, "<p>Ancien texte</p>", create_user)
        age(old)
        set_content(page, "<p>Texte actuel</p>", create_user)
        return page, old

    def test_restauration_par_le_serveur_temps_reel(self, history, create_user, workspace):
        page, old = history
        with patch("plane_plus.editor.services.requests.post", side_effect=live_ok) as post:
            response = client_for(create_user).post(editor(workspace, f"pages/{page.id}/versions/{old.id}/restore/"))
        assert response.status_code == 201, response.content
        restore = PageVersionRestore.objects.get(pk=response.json()["id"])
        url, kwargs = post.call_args.args[0], post.call_args.kwargs
        assert url == f"http://live.test/live/plus/pages/{page.id}/replace-content/"
        assert kwargs["headers"] == {"live-server-secret-key": SECRET}
        assert kwargs["json"]["token"] == restore.token
        assert kwargs["json"]["document_type"] == "workspace_page"
        assert kwargs["json"]["description_html"] == "<p>Ancien texte</p>"
        # Le contenu d'avant est gardé, la version restaurée est la dernière.
        assert restore.before.description_html == "<p>Texte actuel</p>"
        assert restore.after.description_html == "<p>Ancien texte</p>"
        latest = PageVersion.objects.filter(page=page).order_by("-last_saved_at").first()
        assert latest.id == restore.after_id
        # La liste signale la restauration.
        rows = client_for(create_user).get(editor(workspace, f"pages/{page.id}/versions/")).json()
        assert rows[0]["restored_from"]["version_id"] == str(old.id)

    def test_la_version_d_avant_survit_aux_enregistrements_suivants(self, history, create_user):
        """Plane fusionne les enregistrements dans la dernière version : jamais dans celle d'avant."""
        page, old = history
        with patch("plane_plus.editor.services.requests.post", side_effect=live_ok):
            restore = services.restore_version(create_user, page, old)
        set_content(page, "<p>Ancien texte</p><p>suite</p>", create_user)
        restore.before.refresh_from_db()
        restore.after.refresh_from_db()
        assert restore.before.description_html == "<p>Texte actuel</p>"
        assert restore.after.description_html == "<p>Ancien texte</p><p>suite</p>"

    def test_page_de_projet(self, workspace, project, create_user):
        page = wiki.create_page(create_user, workspace, {"name": "Spécifications"}, project=project)
        old = set_content(page, "<p>v1</p>", create_user)
        age(old)
        set_content(page, "<p>v2</p>", create_user)
        with patch("plane_plus.editor.services.requests.post", side_effect=live_ok) as post:
            services.restore_version(create_user, page, old)
        assert post.call_args.kwargs["json"]["document_type"] == "project_page"
        assert post.call_args.kwargs["json"]["project_id"] == str(project.id)

    def test_refus_metier(self, history, create_user, member, workspace):
        page, old = history
        url = editor(workspace, f"pages/{page.id}/versions/{old.id}/restore/")
        # Lecture seule (partage en lecture d'une page privée)
        private = wiki.create_page(create_user, workspace, {"name": "Privée", "access": Page.PRIVATE_ACCESS})
        v = set_content(private, "<p>x</p>", create_user)
        age(v)
        set_content(private, "<p>y</p>", create_user)
        wiki.share_page(create_user, private, member.id, VIEW)
        response = client_for(member).post(editor(workspace, f"pages/{private.id}/versions/{v.id}/restore/"))
        assert response.status_code == 400 and "modifier" in response.json()["error"]
        # Page verrouillée
        Page.objects.filter(pk=page.pk).update(is_locked=True)
        response = client_for(create_user).post(url)
        assert response.status_code == 400 and "verrouillée" in response.json()["error"]

    def test_version_identique(self, wiki_page, create_user, workspace):
        page = wiki_page()
        version = set_content(page, "<p>Pareil</p>", create_user)
        with pytest.raises(services.EditorError, match="identique"):
            services.restore_version(create_user, page, version)

    def test_serveur_temps_reel_injoignable(self, history, create_user, workspace):
        page, old = history
        count = PageVersion.objects.filter(page=page).count()
        failing = MagicMock(status_code=500)
        with patch("plane_plus.editor.services.requests.post", return_value=failing):
            response = client_for(create_user).post(editor(workspace, f"pages/{page.id}/versions/{old.id}/restore/"))
        assert response.status_code == 400 and "temps réel" in response.json()["error"]
        assert not PageVersionRestore.objects.filter(page=page).exists()
        assert PageVersion.objects.filter(page=page).count() == count

    def test_sans_serveur_temps_reel_configure(self, history, create_user, monkeypatch, settings):
        page, old = history
        monkeypatch.delenv("PLUS_LIVE_URL")
        settings.LIVE_URL = None
        with pytest.raises(services.EditorError, match="pas configuré"):
            services.restore_version(create_user, page, old)


@pytest.mark.unit
class TestTicketDuServeurTempsReel:
    @pytest.fixture
    def restore(self, wiki_page, create_user):
        page = wiki_page("Ticket")
        old = set_content(page, "<p>Ancien</p>", create_user)
        age(old)
        set_content(page, "<p>Actuel</p>", create_user)
        with patch("plane_plus.editor.services.requests.post", side_effect=live_ok):
            return services.restore_version(create_user, page, old)

    def headers(self, restore, secret=SECRET):
        return {"HTTP_LIVE_SERVER_SECRET_KEY": secret, "HTTP_X_PLUS_RESTORE_TOKEN": restore.token}

    def test_lecture_et_enregistrement(self, restore, create_user):
        client = APIClient()
        base = f"/api/plus/editor/live/pages/{restore.page_id}/"
        assert client.get(base, **self.headers(restore)).json()["name"] == "Ticket"
        assert client.get(base + "description/", **self.headers(restore)).status_code == 200
        with (
            patch("plane_plus.editor.views.track_page_version.delay") as track,
            patch("plane_plus.editor.views.page_transaction.delay"),
        ):
            response = client.patch(
                base + "description/",
                {"description_html": "<p>Ancien</p>", "description_binary": "AQEAAAAAAAA="},
                format="json",
                **self.headers(restore),
            )
        assert response.status_code == 200, response.content
        assert track.call_args.kwargs["user_id"] == create_user.id
        restore.refresh_from_db()
        assert restore.applied_at is not None
        page = Page.objects.get(pk=restore.page_id)
        assert page.description_html == "<p>Ancien</p>"
        assert page.updated_by_id == create_user.id

    def test_refus_sans_secret_ou_ticket(self, restore, wiki_page):
        client = APIClient()
        base = f"/api/plus/editor/live/pages/{restore.page_id}/"
        assert client.get(base).status_code == 403
        assert client.get(base, **self.headers(restore, secret="faux")).status_code == 403
        other = wiki_page("Autre")
        assert client.get(f"/api/plus/editor/live/pages/{other.id}/", **self.headers(restore)).status_code == 403

    def test_ticket_expire(self, restore):
        PageVersionRestore.objects.filter(pk=restore.pk).update(created_at=timezone.now() - timedelta(hours=1))
        response = APIClient().get(f"/api/plus/editor/live/pages/{restore.page_id}/", **self.headers(restore))
        assert response.status_code == 403

    def test_secret_vide_refuse(self, restore, monkeypatch):
        monkeypatch.setenv("LIVE_SERVER_SECRET_KEY", "")
        response = APIClient().get(f"/api/plus/editor/live/pages/{restore.page_id}/", **self.headers(restore, ""))
        assert response.status_code == 403


# --- 4.5 Tâches dans les pages ------------------------------------------------------------------


def embed(issue):
    return (
        f'<issue-embed-component id="{uuid4()}" entity_identifier="{issue.id}" project_identifier="{issue.project_id}"'
        f' workspace_identifier="{issue.workspace.slug}" entity_name="issue"></issue-embed-component>'
    )


@pytest.mark.unit
class TestTachesDansLesPages:
    def test_les_blocs_deviennent_des_liens(self, wiki_page, project, make_issue, create_user):
        a, b = make_issue(project, "A"), make_issue(project, "B")
        page = wiki_page()
        set_content(page, f"<p>Voir</p>{embed(a)}{embed(b)}{embed(a)}", create_user)
        assert set(PageWorkItemLink.objects.filter(page=page, source=EMBED).values_list("issue_id", flat=True)) == {
            a.id,
            b.id,
        }
        set_content(page, f"<p>Voir</p>{embed(b)}", create_user)
        assert list(PageWorkItemLink.objects.filter(page=page).values_list("issue_id", flat=True)) == [b.id]

    def test_tache_d_un_autre_espace_ignoree(self, wiki_page, create_user):
        page = wiki_page()
        foreign = MagicMock(id=uuid4(), project_id=uuid4(), workspace=MagicMock(slug="x"))
        set_content(page, embed(foreign), create_user)
        assert not PageWorkItemLink.objects.filter(page=page).exists()

    def test_recherche(self, workspace, project, other_project, make_issue, member):
        bug = make_issue(project, "Corriger la connexion")
        make_issue(project, "Écrire la doc")
        make_issue(other_project, "Corriger le secret")
        client = client_for(member)
        found = client.get(editor(workspace, "work-items/search/?search=corriger")).json()
        assert [i["id"] for i in found] == [str(bug.id)]
        by_key = client.get(editor(workspace, f"work-items/search/?search=prj-{bug.sequence_id}")).json()
        assert by_key[0]["identifier"] == f"PRJ-{bug.sequence_id}"
        assert by_key[0]["state"]["group"] == "unstarted"

    def test_resume_et_droits(self, workspace, project, other_project, make_issue, member, create_user):
        issue = make_issue(project, "Visible")
        IssueAssignee.objects.create(issue=issue, assignee=member, project=project, workspace=workspace)
        hidden = make_issue(other_project, "Cachée")
        data = client_for(member).get(editor(workspace, f"work-items/{issue.id}/summary/")).json()
        assert data["priority"] == "none"
        assert [a["id"] for a in data["assignees"]] == [str(member.id)]
        assert data["url"].endswith(f"/browse/PRJ-{issue.sequence_id}/")
        assert client_for(member).get(editor(workspace, f"work-items/{hidden.id}/summary/")).status_code == 404

    def test_pages_qui_citent_la_tache(self, workspace, project, make_issue, wiki_page, create_user, member):
        issue = make_issue(project)
        public, private = wiki_page("Publique"), wiki_page("Privée", access=Page.PRIVATE_ACCESS)
        set_content(public, embed(issue), create_user)
        set_content(private, embed(issue), create_user)
        rows = client_for(member).get(editor(workspace, f"work-items/{issue.id}/pages/")).json()
        assert [(r["name"], r["sources"], r["is_wiki"]) for r in rows] == [("Publique", ["embed"], True)]
        assert rows[0]["url"] == f"/{workspace.slug}/wiki/{public.id}"
        mine = client_for(create_user).get(editor(workspace, f"work-items/{issue.id}/pages/")).json()
        assert {r["name"] for r in mine} == {"Publique", "Privée"}


@pytest.mark.unit
class TestLiensSdk:
    """Chemins de plane-sdk : client.work_items.pages (outil MCP officiel « page »)."""

    def url(self, workspace, project, issue, suffix=""):
        return f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/work-items/{issue.id}/pages/{suffix}"

    def test_cycle_complet_par_cle_d_api(self, api_key_client, workspace, project, make_issue, wiki_page, create_user):
        issue = make_issue(project)
        page = wiki_page("Spécification")
        created = api_key_client.post(
            self.url(workspace, project, issue),
            sdk.CreateWorkItemPage(page_id=str(page.id)).model_dump(),
            format="json",
        )
        assert created.status_code == 201, created.content
        link = sdk.WorkItemPage.model_validate(created.json())
        assert link.page.name == "Spécification" and link.issue == str(issue.id)

        listed = api_key_client.get(self.url(workspace, project, issue))
        assert listed.status_code == 200
        paginated = sdk.PaginatedWorkItemPageResponse.model_validate(listed.json())
        assert [r.id for r in paginated.results] == [link.id]

        one = api_key_client.get(self.url(workspace, project, issue, f"{link.id}/"))
        assert sdk.WorkItemPage.model_validate(one.json()).id == link.id
        assert api_key_client.delete(self.url(workspace, project, issue, f"{link.id}/")).status_code == 204
        assert not PageWorkItemLink.objects.filter(source=MANUAL).exists()

    def test_lien_de_bloc_non_supprimable(self, session_client, workspace, project, make_issue, wiki_page, create_user):
        issue = make_issue(project)
        page = wiki_page()
        set_content(page, embed(issue), create_user)
        link = PageWorkItemLink.objects.get(page=page)
        response = session_client.delete(self.url(workspace, project, issue, f"{link.id}/"))
        assert response.status_code == 400 and "bloc" in response.json()["error"]

    def test_droits(self, workspace, project, other_project, make_issue, wiki_page, make_user, outsider):
        issue = make_issue(project)
        page = wiki_page()
        guest = make_user(5, "invite")
        ProjectMember.objects.create(project=project, member=guest, role=5, is_active=True)
        url = self.url(workspace, project, issue)
        assert client_for(guest).post(url, {"page_id": str(page.id)}, format="json").status_code == 403
        assert client_for(outsider).get(url).status_code in (403, 404)
        # Tâche d'un autre projet sous ce chemin
        hidden = make_issue(other_project)
        assert client_for(make_user(15)).get(self.url(workspace, project, hidden)).status_code in (403, 404)

    def test_page_illisible(self, workspace, project, make_issue, wiki_page, member, create_user):
        issue = make_issue(project)
        private = wiki_page("Privée", access=Page.PRIVATE_ACCESS)
        response = client_for(member).post(self.url(workspace, project, issue), {"page_id": str(private.id)})
        assert response.status_code == 404


# --- 7.8 Diagrammes ---------------------------------------------------------------------------

SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" onload="alert(1)">'
    '<script>alert(1)</script><a href="javascript:alert(1)"><rect width="10" height="10"/></a></svg>'
)
XML = '<mxfile><diagram name="Page-1"><mxGraphModel><root><mxCell id="0"/></root></mxGraphModel></diagram></mxfile>'


@pytest.mark.unit
class TestDiagrammes:
    def test_configuration(self, session_client, workspace, monkeypatch):
        assert session_client.get(editor(workspace, "config/")).json() == {"drawio_url": "https://embed.diagrams.net"}
        monkeypatch.setenv("PLUS_DRAWIO_URL", "https://drawio.interne.local/")
        assert session_client.get(editor(workspace, "config/")).json()["drawio_url"] == "https://drawio.interne.local"

    def test_enregistrer_lire_afficher(self, session_client, workspace, wiki_page, create_user):
        page = wiki_page("Architecture")
        response = session_client.post(
            editor(workspace, f"pages/{page.id}/diagrams/"), {"xml": XML, "svg": SVG, "title": "Flux"}, format="json"
        )
        assert response.status_code == 201, response.content
        data = response.json()
        diagram = PageDiagram.objects.get(pk=data["id"])
        asset = FileAsset.objects.get(pk=diagram.image_id)
        assert asset.page_id == page.id and asset.entity_type == "PAGE_DESCRIPTION" and asset.is_uploaded
        assert session_client.get(editor(workspace, f"diagrams/{diagram.id}/")).json()["xml"] == XML

        image = session_client.get(data["image_url"])
        assert image.status_code == 200
        assert image["Content-Type"] == "image/svg+xml"
        assert "sandbox" in image["Content-Security-Policy"]
        body = image.content.decode()
        assert "<script" not in body and "onload" not in body and "javascript:" not in body and "<rect" in body

        # Nouvelle révision : l'ancienne reste (une ancienne version de la page la retrouve).
        second = session_client.post(
            editor(workspace, f"pages/{page.id}/diagrams/"),
            {"xml": XML.replace("Page-1", "Page-2"), "svg": SVG, "previous_id": data["id"]},
            format="json",
        ).json()
        assert second["previous"] == data["id"] and second["title"] == "Flux"
        set_content(page, f'<drawio-component diagram_id="{second["id"]}"></drawio-component>', create_user)
        listed = session_client.get(editor(workspace, f"pages/{page.id}/diagrams/")).json()
        assert {(d["id"], d["in_page"]) for d in listed} == {(data["id"], False), (second["id"], True)}

    def test_refus(self, session_client, workspace, wiki_page, create_user, member):
        page = wiki_page("Privée", access=Page.PRIVATE_ACCESS)
        url = editor(workspace, f"pages/{page.id}/diagrams/")
        assert session_client.post(url, {"xml": "", "svg": SVG}, format="json").status_code == 400
        assert session_client.post(url, {"xml": XML, "svg": "<p>pas un svg</p>"}, format="json").status_code == 400
        assert client_for(member).post(url, {"xml": XML, "svg": SVG}, format="json").status_code == 404
        diagram = services.create_diagram(create_user, page, {"xml": XML, "svg": SVG})
        assert client_for(member).get(editor(workspace, f"diagrams/{diagram.id}/")).status_code == 404

    def test_par_cle_d_api(self, api_key_client, workspace, wiki_page):
        page = wiki_page()
        response = api_key_client.post(
            editor(workspace, f"pages/{page.id}/diagrams/"), {"xml": XML, "svg": SVG}, format="json"
        )
        assert response.status_code == 201
        assert api_key_client.get(editor(workspace, f"pages/{page.id}/versions/")).status_code == 200


@pytest.mark.unit
def test_donnees_de_demonstration(workspace, project, create_user):
    from plane_plus.editor import demo

    ids = demo.run(create_user, workspace, [project])
    again = demo.run(create_user, workspace, [project])
    assert ids == again
    plan = Page.objects.get(pk=ids["page_plan"])
    assert PageWorkItemLink.objects.filter(page=plan, source=EMBED).count() == 3
    assert PageVersion.objects.filter(page=plan).count() == 4
    assert ids["diagram_id"] and ids["diagram_id"] in Page.objects.get(pk=ids["page_architecture"]).description_html
    compare = services.compare(plan, PageVersion.objects.get(pk=ids["version_oldest"]))
    assert compare["stats"]["added"] >= 3
