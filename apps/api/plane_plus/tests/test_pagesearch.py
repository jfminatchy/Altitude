# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 8 : recherche plein texte (4.7), exports de pages (4.11), statistiques (4.12)."""

import io
import zipfile
from datetime import timedelta
from unittest import mock
from uuid import uuid4

import pytest
from django.conf import settings
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import Page, PageVersion, Project, ProjectMember, User, Workspace, WorkspaceMember

REQUIRED = {"plane_plus.wiki", "plane_plus.pagesearch", "plane_plus.exports"}
pytestmark = pytest.mark.skipif(
    not REQUIRED <= set(settings.PLANE_EXTRA_APPS),
    reason="lancer avec PLANE_EXTRA_APPS=plane_plus.core,plane_plus.wiki,plane_plus.exports,plane_plus.pagesearch",
)

if REQUIRED <= set(settings.PLANE_EXTRA_APPS):
    from plane_plus.exports import registry
    from plane_plus.exports import services as export_services
    from plane_plus.exports import storage
    from plane_plus.exports.models import ExportJob
    from plane_plus.exports.registry import ExportError
    from plane_plus.pagesearch import access, convert, indexing, services, text
    from plane_plus.pagesearch.models import PageSearchIndex, PageView
    from plane_plus.pagesearch.pdf import render_pdf
    from plane_plus.wiki import services as wiki
    from plane_plus.wiki.models import EDIT, PRIVATE, VIEW, PageShare


# --- Données de test ------------------------------------------------------------------------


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
def page(workspace, create_user):
    """Crée une page (wiki par défaut, ou de projet) et l'indexe comme le ferait le signal."""

    def make(name="Page", html="<p></p>", owner=None, project=None, **data):
        created = wiki.create_page(
            owner or create_user, workspace, {"name": name, "description_html": html, **data}, project=project
        )
        indexing.index_page(created)
        return created

    return make


def ids(result):
    return [r["id"] for r in result["results"]]


def search(user, workspace, q, **params):
    return services.search_pages(user, workspace, {"q": q, **params})


def url(workspace, suffix=""):
    return f"/api/plus/pagesearch/workspaces/{workspace.slug}/{suffix}"


# --- Texte -------------------------------------------------------------------------------------


@pytest.mark.unit
class TestTexte:
    def test_les_blocs_sont_separes(self):
        assert text.html_to_text("<h1>Titre</h1><p>Fin.</p><p>Début <b>gras</b></p><ul><li>un</li></ul>") == (
            "Titre\nFin.\nDébut gras\nun"
        )

    def test_repli_des_accents(self):
        assert text.fold("Équipe Élève ÇA") == "equipe eleve ca"

    def test_termes_sans_caracteres_speciaux(self):
        assert text.terms("  l'équipe & (proc|édure):* !x  ") == ["l", "équipe", "proc", "édure", "x"]
        assert text.terms("") == []

    def test_extrait_echappe_le_html(self):
        markup, parts = text.headline_payload(f"a <b> {text.START}mot{text.STOP} fin")
        assert markup == "a &lt;b&gt; <mark>mot</mark> fin"
        assert parts == [
            {"text": "a <b> ", "match": False},
            {"text": "mot", "match": True},
            {"text": " fin", "match": False},
        ]


# --- Index ---------------------------------------------------------------------------------------


@pytest.mark.unit
class TestIndex:
    def test_signal_indexe_a_la_validation(self, workspace, create_user, django_capture_on_commit_callbacks):
        with django_capture_on_commit_callbacks(execute=True):
            created = wiki.create_page(create_user, workspace, {"name": "Signal", "description_html": "<p>alpha</p>"})
        row = PageSearchIndex.objects.get(page=created)
        assert row.content == "alpha" and row.search_vector is not None
        with django_capture_on_commit_callbacks(execute=True):
            created.description_html = "<p>beta</p>"
            created.save()
        assert PageSearchIndex.objects.get(page=created).content == "beta"

    def test_save_sans_champ_indexe_ignore(self, workspace, create_user, django_capture_on_commit_callbacks):
        created = wiki.create_page(create_user, workspace, {"name": "X"})
        with django_capture_on_commit_callbacks(execute=False) as callbacks:
            created.save(update_fields=["sort_order"])
        assert callbacks == []

    def test_page_supprimee_retiree_de_l_index(self, page):
        p = page("Éphémère", "<p>texte</p>")
        p.deleted_at = timezone.now()
        p.save()
        indexing.index_page(p)
        assert not PageSearchIndex.objects.filter(page_id=p.id).exists()

    def test_rattrapage_des_pages_en_retard(self, workspace, create_user):
        created = wiki.create_page(create_user, workspace, {"name": "Oubliée", "description_html": "<p>zèbre</p>"})
        PageSearchIndex.objects.filter(page=created).delete()
        assert indexing.reindex_stale(workspace.id) >= 1
        assert PageSearchIndex.objects.filter(page=created).exists()
        assert indexing.reindex_stale(workspace.id) == 0

    def test_la_recherche_rattrape_les_pages_non_indexees(self, workspace, create_user):
        wiki.create_page(create_user, workspace, {"name": "Neuve", "description_html": "<p>girafe</p>"})
        assert search(create_user, workspace, "girafe")["count"] == 1


# --- 4.7 Recherche -----------------------------------------------------------------------------


@pytest.mark.unit
class TestRecherche:
    def test_trouve_le_contenu_et_surligne(self, page, workspace, create_user):
        p = page("Procédures", "<p>Les serveurs sont sauvegardés chaque nuit.</p><p>Autre paragraphe.</p>")
        page("Autre", "<p>rien à voir</p>")
        result = search(create_user, workspace, "sauvegardés")
        assert ids(result) == [str(p.id)]
        hit = result["results"][0]
        assert "<mark>sauvegardés</mark>" in hit["headline"]
        assert any(part["match"] for part in hit["headline_parts"])
        assert hit["is_wiki"] is True and hit["workspace__slug"] == workspace.slug

    def test_racines_prefixes_et_accents(self, page, workspace, create_user):
        p = page("Note", "<p>La procédure de déploiement de l'équipe.</p>")
        for query in ("procédures", "procéd", "deploiement", "EQUIPE", "equi"):
            assert ids(search(create_user, workspace, query)) == [str(p.id)], query

    def test_tous_les_mots_sont_requis(self, page, workspace, create_user):
        page("A", "<p>pomme poire</p>")
        b = page("B", "<p>pomme cerise</p>")
        assert ids(search(create_user, workspace, "pomme cerise")) == [str(b.id)]

    def test_titre_plus_pertinent_que_contenu(self, page, workspace, create_user):
        in_content = page("Divers", "<p>Un mot sur la facturation.</p>")
        in_title = page("Facturation", "<p>Détails.</p>")
        assert ids(search(create_user, workspace, "facturation")) == [str(in_title.id), str(in_content.id)]

    def test_titre_surligne(self, page, workspace, create_user):
        page("Guide d'accueil", "<p>x</p>")
        parts = search(create_user, workspace, "accueil")["results"][0]["name_parts"]
        assert {"text": "accueil", "match": True} in parts

    def test_extrait_de_repli_pour_un_mot_sans_accent(self, page, workspace, create_user):
        page("Z", "<p>Début. Le café est servi à l'étage.</p>")
        hit = search(create_user, workspace, "etage")["results"][0]
        assert "<mark>étage</mark>" in hit["headline"]

    def test_contenu_echappe(self, page, workspace, create_user):
        page("Code", "<pre><code>&lt;script&gt;alert(1)&lt;/script&gt; danger</code></pre>")
        hit = search(create_user, workspace, "danger")["results"][0]
        assert "<script" not in hit["headline"] and "<mark>danger</mark>" in hit["headline"]

    def test_recherche_vide(self, workspace, create_user):
        assert search(create_user, workspace, " !! ")["results"] == []

    def test_pagination(self, page, workspace, create_user):
        for i in range(5):
            page(f"Lot {i}", "<p>commun</p>")
        result = search(create_user, workspace, "commun", limit=2, offset=2)
        assert result["count"] == 5 and len(result["results"]) == 2

    def test_parametres_invalides(self, workspace, create_user):
        with pytest.raises(services.PageSearchError):
            search(create_user, workspace, "x", scope="tout")
        with pytest.raises(services.PageSearchError):
            search(create_user, workspace, "x", limit=500)

    def test_archives_exclues_par_defaut(self, page, workspace, create_user):
        p = page("Vieille", "<p>archive</p>")
        Page.objects.filter(pk=p.pk).update(archived_at=timezone.now().date())
        assert search(create_user, workspace, "archive")["count"] == 0
        assert search(create_user, workspace, "archive", include_archived="true")["count"] == 1


@pytest.mark.unit
class TestDroitsRecherche:
    def test_page_privee_du_wiki(self, page, workspace, create_user, member):
        private = page("Secret", "<p>confidentiel</p>", access=Page.PRIVATE_ACCESS)
        assert search(member, workspace, "confidentiel")["count"] == 0
        wiki.share_page(create_user, private, member.id, VIEW)
        assert ids(search(member, workspace, "confidentiel")) == [str(private.id)]

    def test_collection_privee(self, page, workspace, create_user, member):
        collection = wiki.create_collection(create_user, workspace, {"name": "Direction", "access": PRIVATE})
        p = page("Budget", "<p>enveloppe</p>", collection_id=collection.id)
        assert search(member, workspace, "enveloppe")["count"] == 0
        wiki.add_collection_member(create_user, collection, member.id, VIEW)
        assert ids(search(member, workspace, "enveloppe")) == [str(p.id)]

    def test_invite_ne_voit_que_ses_partages(self, page, workspace, create_user, guest):
        p = page("Publique", "<p>ouverte</p>")
        assert search(guest, workspace, "ouverte")["count"] == 0
        wiki.share_page(create_user, p, guest.id, VIEW)
        assert search(guest, workspace, "ouverte")["count"] == 1

    def test_pages_de_projet(self, page, workspace, project, create_user, member, make_user):
        p = page("Spécifications", "<p>authentification</p>", project=project)
        stranger = make_user(15, "autre")
        hit = search(member, workspace, "authentification")["results"][0]
        assert hit["id"] == str(p.id) and hit["project_id"] == str(project.id) and hit["is_wiki"] is False
        assert hit["project__identifiers"] == ["PRJ"]
        assert search(stranger, workspace, "authentification")["count"] == 0

    def test_page_privee_de_projet_et_partage(self, page, workspace, project, create_user, member):
        p = page("Rétro", "<p>rétrospective</p>", project=project, access=Page.PRIVATE_ACCESS)
        assert search(member, workspace, "rétrospective")["count"] == 0
        wiki.share_page(create_user, p, member.id, VIEW)
        assert search(member, workspace, "rétrospective")["count"] == 1

    def test_invite_de_projet(self, page, workspace, project, guest):
        ProjectMember.objects.create(project=project, member=guest, role=5, is_active=True)
        page("Projet public", "<p>visible</p>", project=project)
        assert search(guest, workspace, "visible")["count"] == 0
        Project.objects.filter(pk=project.pk).update(guest_view_all_features=True)
        assert search(guest, workspace, "visible")["count"] == 1

    def test_projet_archive_ecarte(self, page, workspace, project, member):
        page("Archivée", "<p>lointain</p>", project=project)
        Project.objects.filter(pk=project.pk).update(archived_at=timezone.now())
        assert search(member, workspace, "lointain")["count"] == 0

    def test_portee_et_projet(self, page, workspace, project, create_user):
        w = page("Wiki", "<p>commun</p>")
        p = page("Projet", "<p>commun</p>", project=project)
        assert ids(search(create_user, workspace, "commun", scope="wiki")) == [str(w.id)]
        assert ids(search(create_user, workspace, "commun", scope="projects")) == [str(p.id)]
        assert ids(search(create_user, workspace, "commun", project_id=str(project.id))) == [str(p.id)]

    def test_projet_d_un_autre(self, workspace, project, make_user):
        stranger = make_user(15, "autre")
        with pytest.raises(services.PageNotFound):
            search(stranger, workspace, "x", project_id=str(project.id))

    def test_autre_espace(self, page, workspace, create_user):
        page("Ici", "<p>isolé</p>")
        other = Workspace.objects.create(name="Autre", slug="autre-espace", owner=create_user)
        WorkspaceMember.objects.create(workspace=other, member=create_user, role=20)
        assert search(create_user, other, "isolé")["count"] == 0

    def test_coherent_avec_page_access(self, page, workspace, project, create_user, member, guest):
        from plane_plus.wiki import access as wiki_access

        pages = [
            page("A"),
            page("B", access=Page.PRIVATE_ACCESS),
            page("C", owner=member, access=Page.PRIVATE_ACCESS),
            page("D", project=project),
            page("E", project=project, access=Page.PRIVATE_ACCESS),
        ]
        wiki.share_page(create_user, pages[1], guest.id, VIEW)
        for user in (create_user, member, guest):
            expected = {p.id for p in pages if wiki_access.page_access(user, p) is not None}
            assert set(access.readable_pages(user, workspace.id).values_list("id", flat=True)) == expected


@pytest.mark.unit
class TestApiRecherche:
    def test_session(self, page, session_client, workspace):
        page("Accueil", "<p>bienvenue</p>")
        response = session_client.get(url(workspace, "search/"), {"q": "bienvenue"})
        assert response.status_code == 200 and response.data["count"] == 1

    def test_cle_d_api(self, page, api_key_client, workspace):
        page("Accueil", "<p>bienvenue</p>")
        response = api_key_client.get(url(workspace, "search/"), {"q": "bienvenue"})
        assert response.status_code == 200 and response.data["results"][0]["name"] == "Accueil"

    def test_non_membre_refuse(self, outsider, workspace):
        assert client_for(outsider).get(url(workspace, "search/"), {"q": "x"}).status_code == 403

    def test_erreur_metier(self, session_client, workspace):
        response = session_client.get(url(workspace, "search/"), {"q": "x", "scope": "nul"})
        assert response.status_code == 400 and "scope" in response.data["error"]

    def test_projet_inconnu(self, session_client, workspace):
        response = session_client.get(url(workspace, "search/"), {"q": "x", "project_id": str(uuid4())})
        assert response.status_code == 404


# --- 4.12 Statistiques -------------------------------------------------------------------------


@pytest.mark.unit
class TestConsultations:
    def test_une_vue_par_jour(self, page, workspace, create_user):
        p = page("Lue")
        assert services.record_view(create_user, p)["recorded"] is True
        assert services.record_view(create_user, p)["recorded"] is False
        assert PageView.objects.filter(page=p).count() == 1

    def test_jour_dans_le_fuseau_de_la_personne(self, page, create_user):
        create_user.user_timezone = "Pacific/Kiritimati"  # UTC+14
        create_user.save()
        p = page("Fuseau")
        assert services.record_view(create_user, p)["date"] == services.user_today(create_user)

    def test_route(self, page, session_client, workspace):
        p = page("Lue")
        response = session_client.post(url(workspace, f"pages/{p.id}/view/"))
        assert response.status_code == 200 and response.data["recorded"] is True

    def test_page_illisible_404(self, page, workspace, member):
        p = page("Privée", access=Page.PRIVATE_ACCESS)
        assert client_for(member).post(url(workspace, f"pages/{p.id}/view/")).status_code == 404
        assert client_for(member).get(url(workspace, f"pages/{p.id}/stats/")).status_code == 404

    def test_invite_peut_enregistrer_sa_vue_d_une_page_partagee(self, page, workspace, create_user, guest):
        p = page("Partagée")
        wiki.share_page(create_user, p, guest.id, VIEW)
        assert client_for(guest).post(url(workspace, f"pages/{p.id}/view/")).status_code == 200


def add_views(p, user, days_ago):
    today = services.user_today(user)
    now = timezone.now()
    for d in days_ago:
        PageView.objects.create(
            page=p,
            user=user,
            workspace_id=p.workspace_id,
            date=today - timedelta(days=d),
            viewed_at=now - timedelta(days=d),
            last_viewed_at=now - timedelta(days=d),
        )


@pytest.mark.unit
class TestStatistiques:
    def test_statistiques_d_une_page(self, page, workspace, create_user, member):
        p = page("Procédure")
        add_views(p, create_user, [0, 1, 2])
        add_views(p, member, [0, 40])
        PageVersion.objects.create(page=p, workspace=workspace, owned_by=member, last_saved_at=timezone.now())
        PageVersion.objects.create(page=p, workspace=workspace, owned_by=member, last_saved_at=timezone.now())
        stats = services.page_stats(create_user, workspace, p, {"days": 7})
        assert stats["total_views"] == 5 and stats["total_readers"] == 2
        assert stats["period_views"] == 4 and stats["period_readers"] == 2
        assert len(stats["per_day"]) == 7
        assert stats["per_day"][-1] == {"date": services.user_today(create_user), "views": 2, "readers": 2}
        assert stats["recent_views"][0]["user"]["id"] in (str(create_user.id), str(member.id))
        assert stats["modifications"] == 2
        first = stats["contributors"][0]
        assert first["user"]["id"] == str(member.id) and first["modifications"] == 2
        assert any(c["is_owner"] and c["user"]["id"] == str(create_user.id) for c in stats["contributors"])

    def test_route_stats_par_cle_d_api(self, page, api_key_client, workspace):
        p = page("Stat")
        response = api_key_client.get(url(workspace, f"pages/{p.id}/stats/"), {"days": 14})
        assert response.status_code == 200 and len(response.data["per_day"]) == 14

    def test_jours_invalides(self, page, session_client, workspace):
        p = page("Stat")
        assert session_client.get(url(workspace, f"pages/{p.id}/stats/"), {"days": 0}).status_code == 400

    def test_espace_plus_lues_et_orphelines(self, page, workspace, create_user, member):
        a, b, c = page("A"), page("B"), page("C")
        add_views(a, create_user, [0, 1, 2])
        add_views(a, member, [0])
        add_views(b, member, [3])
        add_views(c, member, [100])
        stats = services.workspace_stats(create_user, workspace, {"days": 30, "orphan_days": 60})
        assert [p["id"] for p in stats["most_read"]] == [str(a.id), str(b.id)]
        assert stats["most_read"][0]["views"] == 4 and stats["most_read"][0]["readers"] == 2
        assert [p["id"] for p in stats["orphans"]] == [str(c.id)]
        assert stats["orphans"][0]["last_viewed_at"] is not None
        assert stats["period_views"] == 5 and stats["page_count"] == 3

    def test_orpheline_jamais_lue_en_premier(self, page, workspace, create_user):
        never, old = page("Jamais"), page("Ancienne")
        add_views(old, create_user, [200])
        orphans = services.workspace_stats(create_user, workspace, {"orphan_days": 30})["orphans"]
        assert [o["id"] for o in orphans] == [str(never.id), str(old.id)]

    def test_espace_sans_les_pages_illisibles(self, page, workspace, create_user, member):
        secret = page("Secret", access=Page.PRIVATE_ACCESS)
        add_views(secret, create_user, [0, 1])
        stats = services.workspace_stats(member, workspace, {})
        assert stats["most_read"] == [] and stats["period_views"] == 0
        assert str(secret.id) not in [o["id"] for o in stats["orphans"]]

    def test_route_espace(self, session_client, guest, outsider, workspace):
        assert session_client.get(url(workspace, "stats/")).status_code == 200
        assert client_for(guest).get(url(workspace, "stats/")).status_code == 200
        assert client_for(outsider).get(url(workspace, "stats/")).status_code == 403


# --- 4.11 Exports -------------------------------------------------------------------------------

RICH = (
    "<h2>Étapes</h2><ol><li><p>Prévenir</p></li><li><p>Lancer <strong>la</strong> sauvegarde</p></li></ol>"
    '<pre><code class="language-bash">./sauvegarde.sh</code></pre>'
    "<table><tbody><tr><th><p>Type</p></th><th><p>Durée</p></th></tr><tr><td><p>Jour</p></td>"
    "<td><p>14</p></td></tr></tbody></table>"
    '<ul data-type="taskList"><li data-type="taskItem" data-checked="true"><p>Fait</p></li></ul>'
    "<blockquote><p>Citation</p></blockquote>"
)


@pytest.mark.unit
class TestConversion:
    def test_markdown(self):
        md = convert.html_to_markdown(RICH)
        assert "### Étapes" in md
        assert "1. Prévenir\n2. Lancer **la** sauvegarde" in md
        assert "```bash\n./sauvegarde.sh\n```" in md
        assert "| Type | Durée |\n|---|---|\n| Jour | 14 |" in md
        assert "- [x] Fait" in md and "> Citation" in md

    def test_mentions(self, create_user):
        html = f'<p>Voir <mention-component entity_identifier="{create_user.id}" entity_name="user_mention">'
        html += "</mention-component></p>"
        assert "@Alice" in convert.html_to_markdown(html, {str(create_user.id): "Alice"})

    def test_html_nettoye(self):
        doc = convert.html_document("T", '<p onclick="x()">ok</p><script>alert(1)</script>')
        assert "onclick" not in doc and "<script>" not in doc and "<p>ok</p>" in doc

    def test_pdf(self):
        blocks = convert.html_to_blocks(RICH + "<p>" + "mot " * 4000 + "</p>")
        pdf = render_pdf("Procédure d'été", blocks, "Auteur : moi")
        assert pdf.startswith(b"%PDF-1.4") and pdf.rstrip().endswith(b"%%EOF")
        assert pdf.count(b"/Type /Page ") >= 2  # le long paragraphe passe sur plusieurs pages


@pytest.fixture
def uploaded():
    files = {}

    def fake_upload(key, content, content_type):
        files[key] = (content, content_type)
        return True

    with mock.patch.object(storage, "upload", side_effect=fake_upload):
        yield files


def produce(user, workspace, file_format, params):
    with mock.patch("plane_plus.exports.tasks.run_export.delay"):
        job = export_services.request_export(user, workspace, "pages", file_format, params)
    return export_services.produce(job)


def archive_of(files, job):
    content, content_type = files[job.file_key]
    assert content_type == "application/zip"
    return zipfile.ZipFile(io.BytesIO(content))


@pytest.mark.unit
class TestExports:
    def test_type_declare(self):
        kind = registry.get("pages")
        assert kind is not None and kind.formats == ("md", "html", "pdf")

    def test_page_et_sous_pages_en_markdown(self, page, workspace, create_user, uploaded):
        root = page("Accueil", RICH)
        child = page("Arrivée", "<p>bienvenue</p>", parent_id=root.id)
        page("Checklist", "<p>badge</p>", parent_id=child.id)
        job = produce(create_user, workspace, "md", {"scope": "page", "page_id": str(root.id)})
        assert job.status == ExportJob.STATUS_COMPLETED and job.row_count == 3
        assert job.file_name.endswith(".zip")
        names = set(archive_of(uploaded, job).namelist())
        assert names == {"Accueil.md", "Accueil/Arrivée.md", "Accueil/Arrivée/Checklist.md", "README.md"}
        content = archive_of(uploaded, job).read("Accueil.md").decode()
        assert content.startswith("# Accueil") and "```bash" in content

    def test_sans_sous_pages(self, page, workspace, create_user, uploaded):
        root = page("Seule")
        page("Enfant", parent_id=root.id)
        job = produce(create_user, workspace, "html", {"page_id": str(root.id), "include_children": False})
        assert set(archive_of(uploaded, job).namelist()) == {"Seule.html", "index.html"}

    def test_sous_page_privee_d_un_autre_exclue(self, page, workspace, create_user, member, uploaded):
        root = page("Racine")
        page("Privée", owner=create_user, parent_id=root.id, access=Page.PRIVATE_ACCESS)
        job = produce(member, workspace, "md", {"scope": "page", "page_id": str(root.id)})
        assert archive_of(uploaded, job).namelist() == ["Racine.md", "README.md"]

    def test_collection_en_pdf(self, page, workspace, create_user, uploaded):
        collection = wiki.create_collection(create_user, workspace, {"name": "Procédures", "access": 0})
        page("Sauvegarde", RICH, collection_id=collection.id)
        page("Hors collection")
        job = produce(create_user, workspace, "pdf", {"scope": "collection", "collection_id": str(collection.id)})
        archive = archive_of(uploaded, job)
        assert set(archive.namelist()) == {"Sauvegarde.pdf", "README.md"}
        assert archive.read("Sauvegarde.pdf").startswith(b"%PDF")

    def test_projet_entier(self, page, workspace, project, create_user, uploaded):
        page("Spécifications", project=project)
        page("Plan de tests", project=project)
        page("Wiki")
        job = produce(create_user, workspace, "md", {"scope": "project", "project_id": str(project.id)})
        assert job.row_count == 2 and "pages-projet-md-" in job.file_name

    def test_noms_en_double(self, page, workspace, create_user, uploaded):
        page("Même nom")
        page("Même nom")
        job = produce(create_user, workspace, "md", {"scope": "wiki"})
        assert set(archive_of(uploaded, job).namelist()) == {"Même nom.md", "Même nom (2).md", "README.md"}

    def test_refus(self, page, workspace, create_user, member, project, make_user):
        private = page("Privée", access=Page.PRIVATE_ACCESS)
        with pytest.raises(ExportError, match="introuvable"):
            produce(member, workspace, "md", {"scope": "page", "page_id": str(private.id)})
        with pytest.raises(ExportError, match="scope"):
            produce(create_user, workspace, "md", {"scope": "tout"})
        with pytest.raises(ExportError, match="page_id"):
            produce(create_user, workspace, "md", {"scope": "page", "page_id": "x"})
        with pytest.raises(ExportError, match="Format"):
            produce(create_user, workspace, "docx", {"scope": "wiki"})
        with pytest.raises(ExportError, match="Projet introuvable"):
            produce(make_user(15, "autre"), workspace, "md", {"scope": "project", "project_id": str(project.id)})
        Page.objects.filter(pk=private.pk).update(archived_at=timezone.now().date())
        with pytest.raises(ExportError, match="Aucune page"):
            produce(create_user, workspace, "md", {"scope": "wiki"})

    def test_droits_reappliques_a_la_production(self, page, workspace, create_user, member, uploaded):
        p = page("Partagée", access=Page.PRIVATE_ACCESS)
        wiki.share_page(create_user, p, member.id, EDIT)
        with mock.patch("plane_plus.exports.tasks.run_export.delay"):
            job = export_services.request_export(member, workspace, "pages", "md", {"page_id": str(p.id)})
        wiki.unshare_page(create_user, p, PageShare.objects.get(page=p, member=member))
        job = export_services.produce(job)
        assert job.status == ExportJob.STATUS_FAILED and "accès" in job.error

    def test_par_l_api_avec_cle(self, page, api_key_client, workspace):
        p = page("Par l'API")
        with mock.patch("plane_plus.exports.tasks.run_export.delay"):
            response = api_key_client.post(
                f"/api/plus/exports/workspaces/{workspace.slug}/jobs/",
                {"kind": "pages", "format": "pdf", "params": {"scope": "page", "page_id": str(p.id)}},
                format="json",
            )
        assert response.status_code == 201, response.data
        assert response.data["kind_label"] == "Pages" and response.data["params"]["title"] == "Par l'API"


@pytest.mark.unit
class TestDemo:
    def test_demo_relancable(self, workspace, create_user, project):
        from plane_plus.pagesearch.demo import run

        first = run(create_user, workspace, [project])
        second = run(create_user, workspace, [project])
        assert first == second
        assert ids(search(create_user, workspace, first["search_query"]))[0] == first["page_backup"]
        assert search(create_user, workspace, first["search_query_unaccented"])["count"] >= 1
        stats = services.workspace_stats(create_user, workspace, {"orphan_days": 90})
        assert stats["most_read"][0]["id"] == first["page_home"]
        assert first["page_old"] in [o["id"] for o in stats["orphans"]]
        page_stats = services.page_stats(create_user, workspace, Page.objects.get(pk=first["page_backup"]), {})
        assert page_stats["modifications"] == 5 and len(page_stats["contributors"]) == 2


@pytest.mark.unit
def test_pdf_pas_d_espace_avant_la_ponctuation_apres_du_gras():
    from plane_plus.pagesearch.pdf import _merge, _words, _wrap

    words = _words([("sauvegardés ", False), ("chaque nuit", True), (". Une", False)])
    line = _merge(_wrap(words, 10.5, 500)[0])
    assert line == [("sauvegardés ", "F1"), ("chaque nuit", "F2"), (". Une", "F1")]


@pytest.mark.unit
def test_statistiques_avec_l_utilisateur_paresseux_de_la_session(workspace, create_user):
    """Avec la session, request.user est un SimpleLazyObject (le test client force_authenticate ne l'est pas)."""
    from django.utils.functional import SimpleLazyObject

    page = wiki.create_page(create_user, workspace, {"name": "Paresseux"})
    stats = services.page_stats(SimpleLazyObject(lambda: create_user), workspace, page, {})
    assert stats["contributors"][0]["user"]["id"] == str(create_user.id)
