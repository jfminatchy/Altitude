# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 6 : wiki (plane_plus.wiki)."""

from uuid import uuid4

import pytest
from django.conf import settings
from rest_framework.test import APIClient

from plane.db.models import Page, Project, ProjectMember, ProjectPage, User, Workspace, WorkspaceMember

from . import sdk_models as sdk

pytestmark = pytest.mark.skipif(
    "plane_plus.wiki" not in settings.PLANE_EXTRA_APPS,
    reason="lancer avec PLANE_EXTRA_APPS=plane_plus.core,plane_plus.wiki",
)

if "plane_plus.wiki" in settings.PLANE_EXTRA_APPS:
    from plane_plus.wiki import access as acl
    from plane_plus.wiki import services
    from plane_plus.wiki.models import EDIT, PRIVATE, VIEW, PageShare, WikiCollection, WikiPageCollection


# --- Données de test ------------------------------------------------------------------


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
def wiki_page(workspace, create_user):
    def make(name="Page", owner=None, **data):
        return services.create_page(owner or create_user, workspace, {"name": name, **data})

    return make


def wiki(workspace, suffix=""):
    return f"/api/plus/wiki/workspaces/{workspace.slug}/{suffix}"


def v1(workspace, suffix=""):
    return f"/api/v1/workspaces/{workspace.slug}/{suffix}"


# --- 4.1 Pages du wiki : droits ------------------------------------------------------------


@pytest.mark.unit
class TestDroitsWiki:
    def test_page_du_wiki_reutilise_le_modele_de_plane(self, wiki_page, workspace):
        page = wiki_page("Accueil")
        assert page.is_global is True
        assert not ProjectPage.objects.filter(page=page).exists()
        assert acl.is_wiki_page(page)
        assert list(acl.wiki_pages(workspace.id)) == [page]

    def test_page_publique_modifiable_par_les_membres(self, wiki_page, member, guest, outsider):
        page = wiki_page()
        assert acl.page_access(member, page) == EDIT
        assert acl.page_access(guest, page) is None
        assert acl.page_access(outsider, page) is None

    def test_page_privee_reservee_au_proprietaire(self, wiki_page, create_user, member):
        page = wiki_page(access=Page.PRIVATE_ACCESS)
        assert acl.page_access(create_user, page) == EDIT
        assert acl.page_access(member, page) is None

    def test_les_invites_ne_creent_pas_de_page(self, workspace, guest):
        with pytest.raises(services.WikiError, match="invités"):
            services.create_page(guest, workspace, {"name": "X"})

    def test_liste_visible_coherente_avec_page_access(self, workspace, wiki_page, create_user, member, guest):
        pages = [wiki_page("A"), wiki_page("B", access=1), wiki_page("C", owner=member, access=1)]
        for user in (create_user, member, guest):
            expected = {p.id for p in pages if acl.page_access(user, p) is not None}
            assert set(acl.visible_wiki_pages(user, workspace.id).values_list("id", flat=True)) == expected

    def test_les_pages_de_projet_ne_sont_pas_dans_le_wiki(self, workspace, project, create_user):
        services.create_page(create_user, workspace, {"name": "Projet"}, project=project)
        assert not acl.wiki_pages(workspace.id).exists()


# --- 4.8 Pages imbriquées ----------------------------------------------------------------


@pytest.mark.unit
class TestImbrication:
    def test_sous_page_et_fil_d_ariane(self, wiki_page, create_user, workspace):
        root = wiki_page("Racine")
        child = services.create_page(create_user, workspace, {"name": "Enfant", "parent_id": root.id})
        leaf = services.create_page(create_user, workspace, {"name": "Feuille", "parent_id": child.id})
        assert [p.id for p in services.ancestors(leaf)] == [root.id, child.id]
        assert services.descendant_ids(root.id) == {child.id, leaf.id}

    def test_deplacer_sous_une_autre_page(self, wiki_page, create_user):
        a, b = wiki_page("A"), wiki_page("B")
        services.move_page(create_user, b, a.id)
        b.refresh_from_db()
        assert b.parent_id == a.id
        services.move_page(create_user, b, None)
        b.refresh_from_db()
        assert b.parent_id is None

    def test_refuse_une_boucle(self, wiki_page, create_user, workspace):
        root = wiki_page("Racine")
        child = services.create_page(create_user, workspace, {"name": "Enfant", "parent_id": root.id})
        with pytest.raises(services.WikiError, match="elle-même"):
            services.move_page(create_user, root, child.id)
        with pytest.raises(services.WikiError, match="elle-même"):
            services.move_page(create_user, root, root.id)

    def test_refuse_de_melanger_wiki_et_projet(self, wiki_page, create_user, workspace, project):
        wiki_root = wiki_page("Wiki")
        project_page = services.create_page(create_user, workspace, {"name": "P"}, project=project)
        with pytest.raises(services.WikiError, match="même wiki ou le même projet"):
            services.move_page(create_user, project_page, wiki_root.id)
        with pytest.raises(services.WikiError, match="appartient à un projet"):
            services.create_page(create_user, workspace, {"name": "X", "parent_id": project_page.id})

    def test_sous_page_de_projet(self, create_user, workspace, project):
        parent = services.create_page(create_user, workspace, {"name": "Parent"}, project=project)
        data = {"name": "Enfant", "parent_id": parent.id}
        child = services.create_page(create_user, workspace, data, project=project)
        assert child.parent_id == parent.id
        tree = services.project_tree(create_user, project.id)
        assert {(r["id"], r["parent_id"]) for r in tree} == {(parent.id, None), (child.id, parent.id)}

    def test_parente_en_lecture_seule_refusee(self, wiki_page, workspace, member, create_user):
        collection = services.create_collection(create_user, workspace, {"name": "Équipe", "access": PRIVATE})
        services.add_collection_member(create_user, collection, member.id, VIEW)
        parent = services.create_page(create_user, workspace, {"name": "P", "collection_id": collection.id})
        with pytest.raises(services.WikiError, match="modifier la page parente"):
            services.create_page(member, workspace, {"name": "X", "parent_id": parent.id})

    def test_archiver_archive_la_descendance(self, wiki_page, create_user, workspace):
        root = wiki_page("Racine")
        child = services.create_page(create_user, workspace, {"name": "Enfant", "parent_id": root.id})
        services.archive_page(create_user, root)
        child.refresh_from_db()
        assert child.archived_at is not None
        services.unarchive_page(create_user, root)
        child.refresh_from_db()
        assert child.archived_at is None

    def test_supprimer_remonte_les_sous_pages(self, wiki_page, create_user, workspace):
        root = wiki_page("Racine")
        child = services.create_page(create_user, workspace, {"name": "Enfant", "parent_id": root.id})
        with pytest.raises(services.WikiError, match="Archivez"):
            services.delete_page(create_user, root)
        services.archive_page(create_user, root)
        services.delete_page(create_user, root)
        child.refresh_from_db()
        assert child.parent_id is None


# --- 4.2 Collections ---------------------------------------------------------------------


@pytest.mark.unit
class TestCollections:
    def test_collection_privee_cache_ses_pages(self, workspace, create_user, member, guest):
        collection = services.create_collection(create_user, workspace, {"name": "Direction", "access": PRIVATE})
        page = services.create_page(create_user, workspace, {"name": "Budget", "collection_id": collection.id})
        assert acl.page_access(member, page) is None
        services.add_collection_member(create_user, collection, member.id, VIEW)
        assert acl.page_access(member, page) == VIEW
        services.add_collection_member(create_user, collection, guest.id, EDIT)
        assert acl.page_access(guest, page) == EDIT
        assert set(acl.visible_collections(member, workspace.id)) == {collection}

    def test_sous_page_suit_la_collection(self, workspace, create_user):
        collection = services.create_collection(create_user, workspace, {"name": "Doc"})
        root = services.create_page(create_user, workspace, {"name": "R", "collection_id": collection.id})
        child = services.create_page(create_user, workspace, {"name": "E", "parent_id": root.id})
        assert WikiPageCollection.objects.get(page=child).collection == collection
        other = services.create_collection(create_user, workspace, {"name": "Autre"})
        services.set_page_collection(create_user, root, other)
        assert WikiPageCollection.objects.get(page=child).collection == other

    def test_ranger_une_sous_page_ailleurs_la_detache(self, workspace, create_user):
        a = services.create_collection(create_user, workspace, {"name": "A"})
        b = services.create_collection(create_user, workspace, {"name": "B"})
        root = services.create_page(create_user, workspace, {"name": "R", "collection_id": a.id})
        child = services.create_page(create_user, workspace, {"name": "E", "parent_id": root.id})
        services.set_page_collection(create_user, child, b)
        child.refresh_from_db()
        assert child.parent_id is None

    def test_visibilite_figee(self, workspace, create_user):
        collection = services.create_collection(create_user, workspace, {"name": "Doc"})
        with pytest.raises(services.WikiError, match="fixée"):
            services.update_collection(create_user, collection, {"access": PRIVATE})

    def test_suppression_archive_les_pages_par_defaut(self, workspace, create_user):
        collection = services.create_collection(create_user, workspace, {"name": "Doc"})
        page = services.create_page(create_user, workspace, {"name": "R", "collection_id": collection.id})
        services.delete_collection(create_user, collection)
        page.refresh_from_db()
        assert page.archived_at is not None
        assert not WikiPageCollection.objects.filter(page=page).exists()

    def test_seul_le_proprietaire_gere_une_collection_privee(self, workspace, create_user, member):
        collection = services.create_collection(member, workspace, {"name": "Perso", "access": PRIVATE})
        with pytest.raises(services.WikiError):
            services.update_collection(create_user, collection, {"name": "X"})

    def test_membre_hors_espace_refuse(self, workspace, create_user, outsider):
        collection = services.create_collection(create_user, workspace, {"name": "Doc"})
        with pytest.raises(services.WikiError, match="membre de l'espace"):
            services.add_collection_member(create_user, collection, outsider.id, VIEW)


# --- 4.9 Partages ------------------------------------------------------------------------


@pytest.mark.unit
class TestPartages:
    def test_page_privee_partagee_en_lecture_puis_modification(self, wiki_page, create_user, member):
        page = wiki_page(access=Page.PRIVATE_ACCESS)
        services.share_page(create_user, page, member.id, "view")
        assert acl.page_access(member, page) == VIEW
        services.share_page(create_user, page, member.id, "edit")
        assert acl.page_access(member, page) == EDIT
        assert PageShare.objects.filter(page=page).count() == 1
        assert [s.page for s, _ in services.shared_with_me(member, page.workspace_id)] == [page]

    def test_partage_a_un_invite(self, wiki_page, create_user, guest):
        page = wiki_page()
        assert acl.page_access(guest, page) is None
        services.share_page(create_user, page, guest.id, VIEW)
        assert acl.page_access(guest, page) == VIEW

    def test_page_privee_de_projet_partagee(self, workspace, project, create_user, member):
        page = services.create_page(create_user, workspace, {"name": "Notes", "access": 1}, project=project)
        assert acl.page_access(member, page) is None
        services.share_page(create_user, page, member.id, EDIT)
        assert acl.page_access(member, page) == EDIT

    def test_partage_de_projet_reserve_aux_membres_du_projet(self, workspace, project, create_user, make_user):
        page = services.create_page(create_user, workspace, {"name": "Notes"}, project=project)
        hors_projet = make_user(15, "hors-projet")
        with pytest.raises(services.WikiError, match="membre du projet"):
            services.share_page(create_user, page, hors_projet.id, VIEW)

    def test_seul_le_proprietaire_partage_une_page_privee(self, wiki_page, create_user, member, make_user):
        page = wiki_page(access=Page.PRIVATE_ACCESS)
        services.share_page(create_user, page, member.id, EDIT)
        with pytest.raises(services.WikiError, match="propriétaire"):
            services.share_page(member, page, make_user().id, VIEW)

    def test_partage_perdu_hors_de_l_espace(self, wiki_page, create_user, member, workspace):
        page = wiki_page(access=Page.PRIVATE_ACCESS)
        services.share_page(create_user, page, member.id, EDIT)
        WorkspaceMember.objects.filter(member=member).update(is_active=False)
        assert acl.page_access(member, page) is None

    def test_le_proprietaire_ne_se_partage_pas(self, wiki_page, create_user):
        with pytest.raises(services.WikiError, match="propriétaire"):
            services.share_page(create_user, wiki_page(), create_user.id, VIEW)


# --- API du front (api/plus/wiki/) ----------------------------------------------------------


@pytest.mark.contract
class TestApiFront:
    def test_creer_lire_modifier(self, session_client, workspace):
        response = session_client.post(wiki(workspace, "pages/"), {"name": "Accueil"}, format="json")
        assert response.status_code == 201, response.json()
        page_id = response.json()["id"]
        assert response.json()["current_user_access"] == EDIT
        response = session_client.patch(wiki(workspace, f"pages/{page_id}/"), {"name": "Bienvenue"}, format="json")
        assert response.status_code == 200, response.json()
        assert session_client.get(wiki(workspace, f"pages/{page_id}/")).json()["name"] == "Bienvenue"

    def test_arborescence(self, session_client, workspace, wiki_page, create_user):
        root = wiki_page("Racine")
        child = services.create_page(create_user, workspace, {"name": "Enfant", "parent_id": root.id})
        data = session_client.get(wiki(workspace, "tree/")).json()
        expected = {(str(root.id), None), (str(child.id), str(root.id))}
        assert {(p["id"], p["parent_id"]) for p in data["pages"]} == expected
        assert data["can_create"] is True

    def test_page_privee_invisible_en_404(self, workspace, wiki_page, member):
        page = wiki_page(access=Page.PRIVATE_ACCESS)
        assert client_for(member).get(wiki(workspace, f"pages/{page.id}/")).status_code == 404

    def test_lecture_seule_refuse_la_modification(self, workspace, wiki_page, create_user, member):
        page = wiki_page(access=Page.PRIVATE_ACCESS)
        services.share_page(create_user, page, member.id, VIEW)
        response = client_for(member).patch(wiki(workspace, f"pages/{page.id}/"), {"name": "X"}, format="json")
        assert response.status_code == 400
        assert "pas la modifier" in response.json()["error"]

    def test_deplacer_et_fil_d_ariane(self, session_client, workspace, wiki_page):
        a, b = wiki_page("A"), wiki_page("B")
        response = session_client.post(wiki(workspace, f"pages/{b.id}/move/"), {"parent_id": str(a.id)}, format="json")
        assert response.status_code == 200, response.json()
        crumbs = session_client.get(wiki(workspace, f"pages/{b.id}/breadcrumb/")).json()
        assert [c["name"] for c in crumbs] == ["A"]
        children = session_client.get(wiki(workspace, f"pages/{a.id}/children/")).json()
        assert [c["name"] for c in children] == ["B"]

    def test_boucle_refusee_en_400(self, session_client, workspace, wiki_page):
        a = wiki_page("A")
        response = session_client.post(wiki(workspace, f"pages/{a.id}/move/"), {"parent_id": str(a.id)}, format="json")
        assert response.status_code == 400

    def test_partager_par_l_api(self, session_client, workspace, wiki_page, member):
        page = wiki_page(access=Page.PRIVATE_ACCESS)
        response = session_client.post(
            wiki(workspace, f"pages/{page.id}/shares/"), {"member": str(member.id), "access": 2}, format="json"
        )
        assert response.status_code == 201, response.json()
        share_id = response.json()["id"]
        shared = client_for(member).get(wiki(workspace, "shared-pages/")).json()
        assert [p["id"] for p in shared] == [str(page.id)]
        response = session_client.patch(
            wiki(workspace, f"pages/{page.id}/shares/{share_id}/"), {"access": 0}, format="json"
        )
        assert response.json()["access"] == 0
        assert session_client.delete(wiki(workspace, f"pages/{page.id}/shares/{share_id}/")).status_code == 204
        assert client_for(member).get(wiki(workspace, f"pages/{page.id}/")).status_code == 404

    def test_contenu_binaire(self, session_client, workspace, wiki_page):
        import base64

        page = wiki_page()
        binary = b"\x01\x02\x03\x04\x05"
        body = {"description_binary": base64.b64encode(binary).decode(), "description_html": "<p>Bonjour</p>"}
        response = session_client.patch(wiki(workspace, f"pages/{page.id}/description/"), body, format="json")
        assert response.status_code == 200, response.content
        response = session_client.get(wiki(workspace, f"pages/{page.id}/description/"))
        assert b"".join(response.streaming_content) == binary
        page.refresh_from_db()
        assert page.description_html == "<p>Bonjour</p>"

    def test_acces_temps_reel(self, workspace, wiki_page, create_user, member, guest):
        page = wiki_page(access=Page.PRIVATE_ACCESS)
        url = wiki(workspace, f"pages/{page.id}/live-access/")
        assert client_for(create_user).get(url, {"action": "view"}).json() == {"project_id": None, "read_only": False}
        assert client_for(member).get(url, {"action": "view"}).status_code == 404
        services.share_page(create_user, page, member.id, VIEW)
        assert client_for(member).get(url, {"action": "view"}).json()["read_only"] is True
        assert client_for(member).get(url, {"action": "edit"}).status_code == 404
        assert client_for(guest).get(url, {"action": "view"}).status_code == 404

    def test_acces_temps_reel_page_de_projet_partagee(self, workspace, project, create_user, member):
        page = services.create_page(create_user, workspace, {"name": "Notes", "access": 1}, project=project)
        services.share_page(create_user, page, member.id, EDIT)
        data = client_for(member).get(wiki(workspace, f"pages/{page.id}/live-access/"), {"action": "view"}).json()
        assert data == {"project_id": str(project.id), "read_only": False}

    def test_arborescence_d_un_projet(self, session_client, workspace, project, create_user):
        parent = services.create_page(create_user, workspace, {"name": "Parent"}, project=project)
        services.create_page(create_user, workspace, {"name": "Enfant", "parent_id": parent.id}, project=project)
        rows = session_client.get(wiki(workspace, f"projects/{project.id}/page-tree/")).json()
        assert sorted(r["name"] for r in rows) == ["Enfant", "Parent"]

    def test_plane_ouvre_une_sous_page_de_projet(self, session_client, workspace, project, create_user):
        """Accroche dans PageViewSet : la sous-page s'ouvre, mais reste hors de la liste de Plane."""
        parent = services.create_page(create_user, workspace, {"name": "Parent"}, project=project)
        data = {"name": "Enfant", "parent_id": parent.id}
        child = services.create_page(create_user, workspace, data, project=project)
        base = f"/api/workspaces/{workspace.slug}/projects/{project.id}/pages/"
        assert session_client.get(f"{base}{child.id}/").status_code == 200
        assert [p["id"] for p in session_client.get(base).json()] == [str(parent.id)]

    def test_non_membre_de_l_espace_refuse(self, workspace, wiki_page, outsider):
        page = wiki_page()
        assert client_for(outsider).get(wiki(workspace, f"pages/{page.id}/")).status_code == 403

    def test_autre_espace_introuvable(self, workspace, wiki_page, create_user):
        other = Workspace.objects.create(name="Autre", owner=create_user, slug="autre-espace")
        WorkspaceMember.objects.create(workspace=other, member=create_user, role=20)
        page = wiki_page()
        response = client_for(create_user).get(f"/api/plus/wiki/workspaces/{other.slug}/pages/{page.id}/")
        assert response.status_code == 404


# --- API compatible SDK (api/v1/...), avec la clé d'API ------------------------------------------


@pytest.mark.contract
class TestApiSdk:
    def test_pages_d_espace(self, api_key_client, workspace, create_user):
        response = api_key_client.post(
            v1(workspace, "pages/"), {"name": "Guide", "description_html": "<p>Texte</p>"}, format="json"
        )
        assert response.status_code == 201, response.json()
        page = sdk.Page.model_validate(response.json())
        child = api_key_client.post(
            v1(workspace, "pages/"),
            {"name": "Chapitre", "description_html": "<p></p>", "parent_id": page.id},
            format="json",
        ).json()
        assert sdk.Page.model_validate(child).parent_id == page.id
        listing = sdk.PaginatedPageResponse.model_validate(api_key_client.get(v1(workspace, "pages/")).json())
        assert {p.id for p in listing.results} == {page.id, child["id"]}
        detail = sdk.Page.model_validate(api_key_client.get(v1(workspace, f"pages/{page.id}/")).json())
        assert detail.description_html == "<p>Texte</p>"
        response = api_key_client.patch(v1(workspace, f"pages/{page.id}/"), {"name": "Guide 2"}, format="json")
        assert sdk.Page.model_validate(response.json()).name == "Guide 2"
        assert api_key_client.post(v1(workspace, f"pages/{page.id}/archive/")).status_code == 200
        assert api_key_client.delete(v1(workspace, f"pages/{page.id}/")).status_code == 204
        assert not Page.objects.filter(pk=page.id).exists()

    def test_page_de_projet_absente_des_pages_d_espace(self, api_key_client, workspace, project, create_user):
        page = services.create_page(create_user, workspace, {"name": "P"}, project=project)
        assert api_key_client.get(v1(workspace, f"pages/{page.id}/")).status_code == 404
        response = api_key_client.get(v1(workspace, f"projects/{project.id}/pages/{page.id}/"))
        assert sdk.Page.model_validate(response.json()).projects == [str(project.id)]

    def test_pages_de_projet(self, api_key_client, workspace, project):
        url = v1(workspace, f"projects/{project.id}/pages/")
        parent = api_key_client.post(url, {"name": "P", "description_html": "<p></p>"}, format="json").json()
        response = api_key_client.post(
            url, {"name": "E", "description_html": "<p></p>", "parent_id": parent["id"]}, format="json"
        )
        assert response.status_code == 201, response.json()
        listing = sdk.PaginatedPageResponse.model_validate(api_key_client.get(url).json())
        assert len(listing.results) == 2

    def test_collections(self, api_key_client, workspace, create_user, member):
        response = api_key_client.post(v1(workspace, "collections/"), {"name": "Produit", "access": 1}, format="json")
        assert response.status_code == 201, response.json()
        collection = sdk.Collection.model_validate(response.json())
        assert collection.access == sdk.CollectionAccessEnum.PRIVATE
        listing = [sdk.Collection.model_validate(c) for c in api_key_client.get(v1(workspace, "collections/")).json()]
        assert [c.id for c in listing] == [collection.id]
        base = v1(workspace, f"collections/{collection.id}/")
        response = api_key_client.patch(base, {"name": "Produit 2", "sort_order": 3.5}, format="json")
        assert sdk.Collection.model_validate(response.json()).name == "Produit 2"
        assert api_key_client.patch(base, {"access": 0}, format="json").status_code == 400

        # Pages
        page = services.create_page(create_user, workspace, {"name": "Feuille de route"})
        search = api_key_client.get(base + "pages-search/").json()
        assert [sdk.CollectionPageSearchResult.model_validate(r).id for r in search] == [str(page.id)]
        added = api_key_client.post(base + "pages/", {"page_ids": [str(page.id)]}, format="json")
        assert added.status_code == 201, added.json()
        link = sdk.CollectionPage.model_validate(added.json()[0])
        listing = sdk.PaginatedCollectionPageResponse.model_validate(api_key_client.get(base + "pages/").json())
        assert listing.results[0].page_collection_id == link.id
        assert listing.results[0].page["id"] == str(page.id)
        retrieved = sdk.Page.model_validate(api_key_client.get(v1(workspace, f"pages/{page.id}/")).json())
        assert (retrieved.collection_id, retrieved.page_collection_id) == (collection.id, link.id)
        response = api_key_client.patch(base + f"pages/{link.id}/", {"sort_order": 10}, format="json")
        assert sdk.CollectionPage.model_validate(response.json()).sort_order == 10

        # Membres
        response = api_key_client.post(base + "members/", {"member": str(member.id), "access": 2}, format="json")
        assert response.status_code == 201, response.json()
        membership = sdk.CollectionMember.model_validate(response.json())
        rows = [sdk.CollectionMember.model_validate(m) for m in api_key_client.get(base + "members/").json()]
        assert [m.member for m in rows] == [str(member.id)]
        response = api_key_client.patch(base + f"members/{membership.id}/", {"access": 0}, format="json")
        assert sdk.CollectionMember.model_validate(response.json()).access == sdk.CollectionMemberAccessEnum.VIEW
        assert api_key_client.delete(base + f"members/{membership.id}/").status_code == 204

        # Retrait puis suppression sans archiver
        assert api_key_client.delete(base + f"pages/{link.id}/").status_code == 204
        assert not WikiPageCollection.objects.filter(page=page).exists()
        assert api_key_client.delete(base + "?archive_pages=false").status_code == 204
        assert not WikiCollection.objects.filter(pk=collection.id).exists()

    def test_deplacer_entre_collections(self, api_key_client, workspace, create_user):
        a = services.create_collection(create_user, workspace, {"name": "A"})
        b = services.create_collection(create_user, workspace, {"name": "B"})
        page = services.create_page(create_user, workspace, {"name": "P", "collection_id": a.id})
        link = WikiPageCollection.objects.get(page=page)
        response = api_key_client.patch(
            v1(workspace, f"collections/{a.id}/pages/{link.id}/"), {"collection": str(b.id)}, format="json"
        )
        assert response.status_code == 200, response.json()
        assert sdk.CollectionPage.model_validate(response.json()).collection == str(b.id)

    def test_collection_privee_invisible(self, workspace, create_user, member):
        collection = services.create_collection(create_user, workspace, {"name": "Secret", "access": PRIVATE})
        response = client_for(member).get(v1(workspace, f"collections/{collection.id}/"))
        assert response.status_code == 404

    def test_sans_authentification_refuse(self, api_client, workspace):
        assert api_client.get(v1(workspace, "pages/")).status_code in (401, 403)

    def test_cle_invalide_refusee(self, api_client, workspace):
        api_client.credentials(HTTP_X_API_KEY="plane_api_cle_inexistante")
        assert api_client.get(v1(workspace, "collections/")).status_code in (401, 403)

    def test_cle_api_sur_les_routes_plus(self, api_key_client, workspace, wiki_page):
        page = wiki_page()
        response = api_key_client.get(wiki(workspace, "tree/"))
        assert response.status_code == 200
        assert [p["id"] for p in response.json()["pages"]] == [str(page.id)]


# --- Données de démonstration ------------------------------------------------------------


@pytest.mark.unit
def test_donnees_de_demonstration(workspace, create_user, project):
    from plane_plus.wiki.demo import run

    ids = run(create_user, workspace, [project])
    assert run(create_user, workspace, [project]) == ids  # relançable sans doublon
    checklist = Page.objects.get(pk=ids["wiki_checklist"])
    assert [p.name for p in services.ancestors(checklist)] == [
        "Accueil de l'équipe",
        "Arrivée d'un nouveau collaborateur",
    ]
    colleague = User.objects.get(email=ids["colleague_email"])
    assert acl.page_access(colleague, Page.objects.get(pk=ids["wiki_shared"])) == EDIT
    assert acl.page_access(colleague, Page.objects.get(pk=ids["wiki_budget"])) == VIEW
    assert acl.page_access(colleague, Page.objects.get(pk=ids["project_retro"])) == VIEW
