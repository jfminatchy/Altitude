# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 12 (4.13) : bases de données dans les pages (plane_plus.pagedb)."""

import json
from uuid import uuid4

import pytest
from django.conf import settings
from rest_framework.test import APIClient

from plane.db.models import Issue, Project, ProjectMember, State, User, Workspace, WorkspaceMember

pytestmark = pytest.mark.skipif(
    "plane_plus.pagedb" not in settings.PLANE_EXTRA_APPS,
    reason="lancer avec PLANE_EXTRA_APPS=plane_plus.core,plane_plus.wiki,plane_plus.pagedb",
)

if "plane_plus.pagedb" in settings.PLANE_EXTRA_APPS:
    from plane_plus.pagedb import demo, services
    from plane_plus.pagedb.models import PageDatabase, PageDatabaseValue
    from plane_plus.wiki import services as wiki
    from plane_plus.wiki.models import EDIT, VIEW


# --- Données de test ------------------------------------------------------------------------


@pytest.fixture
def make_user(db, workspace):
    def make(role=15, label="membre"):
        uid = uuid4().hex[:8]
        user = User.objects.create(
            email=f"{label}-{uid}@exemple.fr", username=f"{label}_{uid}", display_name=f"{label}-{uid}"
        )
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
def admin_client(create_user):
    return client_for(create_user)


@pytest.fixture
def project(db, workspace, create_user, member):
    project = Project.objects.create(name="Projet", identifier="PRJ", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    ProjectMember.objects.create(project=project, member=member, role=15, is_active=True)
    return project


@pytest.fixture
def issue(workspace, project, create_user):
    state = State.objects.create(
        name="À faire", color="#3a3a3a", group="unstarted", project=project, workspace=workspace
    )
    return Issue.objects.create(name="Écran de connexion", project=project, workspace=workspace, state=state)


@pytest.fixture
def wiki_page(workspace, create_user):
    def make(name="Page", owner=None, **data):
        return wiki.create_page(owner or create_user, workspace, {"name": name, **data})

    return make


def base(workspace, suffix=""):
    return f"/api/plus/pagedb/workspaces/{workspace.slug}/{suffix}"


def db_url(workspace, database, suffix=""):
    return base(workspace, f"databases/{database.id if hasattr(database, 'id') else database}/{suffix}")


ALL_TYPES = [
    {"name": "Titre", "type": "text"},
    {"name": "Prix", "type": "number"},
    {"name": "Échéance", "type": "date"},
    {"name": "Fait", "type": "checkbox"},
    {"name": "État", "type": "select", "options": ["À faire", {"label": "Fait", "color": "#22c55e"}]},
    {"name": "Tags", "type": "multi_select", "options": ["Front", "API"]},
    {"name": "Qui", "type": "person"},
    {"name": "Tâche", "type": "work_item"},
    {"name": "Lien", "type": "url"},
]


@pytest.fixture
def typed_db(create_user, wiki_page):
    page = wiki_page("Suivi")
    return services.create_database(create_user, page, {"name": "Suivi", "columns": ALL_TYPES})


def col(database, name):
    return database.columns.get(name=name)


def values_by_name(database, row_payload):
    names = {str(c.id): c.name for c in database.columns.all()}
    return {names[k]: v for k, v in row_payload["values"].items()}


# --- Création, lecture ----------------------------------------------------------------------


@pytest.mark.django_db
class TestDatabases:
    def test_creation_par_defaut_et_liste_de_la_page(self, admin_client, workspace, wiki_page):
        page = wiki_page("Projet X")
        response = admin_client.post(base(workspace, f"pages/{page.id}/databases/"), {}, format="json")
        assert response.status_code == 201, response.data
        data = response.data
        assert data["name"] == "Base sans titre"
        assert [c["name"] for c in data["columns"]] == ["Nom", "État", "Date"]
        assert [o["label"] for o in data["columns"][1]["options"]] == ["À faire", "En cours", "Terminé"]
        assert data["can_edit"] is True and data["rows"] == [] and data["view"]["layout"] == "table"

        listed = admin_client.get(base(workspace, f"pages/{page.id}/databases/")).data
        assert listed[0]["id"] == data["id"] and listed[0]["in_page"] is False
        page.description_html = f'<database-component database_id="{data["id"]}"></database-component>'
        page.save()
        assert admin_client.get(base(workspace, f"pages/{page.id}/databases/")).data[0]["in_page"] is True

    def test_valeurs_de_chaque_type(self, admin_client, workspace, typed_db, issue, member):
        response = admin_client.post(
            db_url(workspace, typed_db, "rows/"),
            {
                "values": {
                    "Titre": "Ligne 1",
                    "Prix": "12,5",
                    "Échéance": "31/12/2026",
                    "Fait": "oui",
                    "État": "fait",
                    "tags": "Front, API",
                    "Qui": member.email,
                    "Tâche": "prj-1",
                    "Lien": "exemple.fr/doc",
                }
            },
            format="json",
        )
        assert response.status_code == 201, response.data
        values = values_by_name(typed_db, response.data)
        state = col(typed_db, "État")
        tags = col(typed_db, "Tags")
        assert values == {
            "Titre": "Ligne 1",
            "Prix": 12.5,
            "Échéance": "2026-12-31",
            "Fait": True,
            "État": state.options[1]["id"],
            "Tags": [tags.options[0]["id"], tags.options[1]["id"]],
            "Qui": str(member.id),
            "Tâche": str(issue.id),
            "Lien": "https://exemple.fr/doc",
        }
        data = admin_client.get(db_url(workspace, typed_db)).data
        assert data["people"][str(member.id)]["email"] == member.email
        assert data["work_items"][str(issue.id)]["identifier"] == "PRJ-1"

        row_id = response.data["id"]
        patched = admin_client.patch(
            db_url(workspace, typed_db, f"rows/{row_id}/"), {"values": {"Prix": None, "Fait": False}}, format="json"
        )
        assert patched.status_code == 200
        values = values_by_name(typed_db, patched.data)
        assert "Prix" not in values and values["Fait"] is False

    @pytest.mark.parametrize(
        "column,value,message",
        [
            ("Prix", "douze", "invalide pour la colonne « Prix »"),
            ("Échéance", "32/13/2026", "invalide pour la colonne « Échéance »"),
            ("Fait", "peut-être", "invalide"),
            ("État", "Inconnu", "n'est pas un choix de la colonne « État »"),
            ("Qui", "personne@ailleurs.fr", "n'est pas un membre de l'espace"),
            ("Tâche", "PRJ-999", "Tâche « PRJ-999 » introuvable"),
            ("Lien", "pas une url", "invalide"),
            ("Inconnue", "x", "Colonne « Inconnue » introuvable"),
        ],
    )
    def test_refus_des_valeurs_invalides(self, admin_client, workspace, typed_db, column, value, message):
        response = admin_client.post(db_url(workspace, typed_db, "rows/"), {"values": {column: value}}, format="json")
        assert response.status_code == 400
        assert message in response.data["error"]
        assert typed_db.rows.count() == 0

    def test_ajout_de_plusieurs_lignes_tout_ou_rien(self, admin_client, workspace, typed_db):
        response = admin_client.post(
            db_url(workspace, typed_db, "rows/"),
            {"rows": [{"Titre": "A", "Prix": 1}, {"Titre": "B", "Prix": "x"}]},
            format="json",
        )
        assert response.status_code == 400 and response.data["error"].startswith("Ligne 2 :")
        assert typed_db.rows.count() == 0
        ok = admin_client.post(
            db_url(workspace, typed_db, "rows/"), {"rows": [{"Titre": "A"}, {"Titre": "B"}]}, format="json"
        )
        assert ok.status_code == 201 and len(ok.data) == 2
        assert ok.data[0]["position"] < ok.data[1]["position"]
        deleted = admin_client.post(
            db_url(workspace, typed_db, "rows/delete/"), {"ids": [r["id"] for r in ok.data]}, format="json"
        )
        assert deleted.data == {"deleted": 2} and typed_db.rows.count() == 0

    def test_tache_illisible_masquee(self, workspace, typed_db, issue, create_user, member, make_user):
        services.add_rows(create_user, typed_db, [{"Tâche": f"PRJ-{issue.sequence_id}"}])
        # Le partage du lot 6 donne la page à une personne qui n'est pas membre du projet.
        stranger = make_user(15, "autre")
        wiki.share_page(create_user, typed_db.page, stranger.id, EDIT)
        data = client_for(stranger).get(db_url(workspace, typed_db)).data
        assert data["work_items"] == {str(issue.id): None}
        assert client_for(stranger).get(db_url(workspace, typed_db, "work-items/?search=PRJ-1")).data == []
        assert client_for(member).get(db_url(workspace, typed_db, "work-items/?search=PRJ-1")).data[0]["name"] == (
            "Écran de connexion"
        )

    def test_personnes_proposees(self, admin_client, workspace, typed_db, member, outsider):
        found = admin_client.get(db_url(workspace, typed_db, f"people/?search={member.email[:8]}")).data
        assert [p["id"] for p in found] == [member.id]
        assert not admin_client.get(db_url(workspace, typed_db, f"people/?search={outsider.email[:8]}")).data


# --- Colonnes et vue ------------------------------------------------------------------------


@pytest.mark.django_db
class TestColumnsAndView:
    def test_colonnes_ajout_renommage_doublon_suppression(self, admin_client, workspace, typed_db):
        added = admin_client.post(db_url(workspace, typed_db, "columns/"), {"name": "Note"}, format="json")
        assert added.status_code == 201 and added.data["type"] == "text"
        dup = admin_client.post(db_url(workspace, typed_db, "columns/"), {"name": "note"}, format="json")
        assert dup.status_code == 400 and "existe déjà" in dup.data["error"]
        bad = admin_client.post(
            db_url(workspace, typed_db, "columns/"), {"name": "X", "type": "formule"}, format="json"
        )
        assert bad.status_code == 400 and "Type de colonne inconnu" in bad.data["error"]
        renamed = admin_client.patch(
            db_url(workspace, typed_db, f"columns/{added.data['id']}/"),
            {"name": "Remarque", "width": 240},
            format="json",
        )
        assert renamed.data["name"] == "Remarque" and renamed.data["width"] == 240
        alias = admin_client.post(
            db_url(workspace, typed_db, "columns/"), {"name": "T", "type": "workitem"}, format="json"
        )
        assert alias.data["type"] == "work_item"  # vocabulaire du MCP
        assert admin_client.delete(db_url(workspace, typed_db, f"columns/{added.data['id']}/")).status_code == 204

    def test_conversion_de_type(self, create_user, workspace, typed_db):
        services.add_rows(
            create_user, typed_db, [{"Titre": "Rouge"}, {"Titre": "Vert"}, {"Titre": "rouge"}, {"Prix": 3}]
        )
        title = services.update_column(create_user, typed_db, col(typed_db, "Titre"), {"type": "select"})
        assert [o["label"] for o in title.options] == ["Rouge", "Vert"]
        cells = PageDatabaseValue.objects.filter(column=title)
        assert sorted(c.value for c in cells) == sorted(
            [title.options[0]["id"], title.options[1]["id"], title.options[0]["id"]]
        )
        price = services.update_column(create_user, typed_db, col(typed_db, "Prix"), {"type": "text"})
        assert PageDatabaseValue.objects.get(column=price).value == "3"
        back = services.update_column(create_user, typed_db, price, {"type": "date"})
        assert not PageDatabaseValue.objects.filter(column=back).exists()  # « 3 » n'est pas une date : vidé

    def test_retirer_un_choix_vide_les_cellules(self, create_user, typed_db):
        services.add_rows(create_user, typed_db, [{"État": "Fait", "Tags": ["Front", "API"]}])
        state, tags = col(typed_db, "État"), col(typed_db, "Tags")
        api_id = tags.options[1]["id"]
        services.update_column(create_user, typed_db, state, {"options": [state.options[0]]})
        services.update_column(create_user, typed_db, tags, {"options": [{"id": api_id, "label": "Back"}]})
        assert not PageDatabaseValue.objects.filter(column=state).exists()
        cell = PageDatabaseValue.objects.get(column=tags)
        assert cell.value == [api_id]
        tags.refresh_from_db()
        assert tags.options[0]["label"] == "Back"

    def test_tri_filtres_et_vue_enregistree(self, admin_client, workspace, typed_db, create_user, member):
        services.add_rows(
            create_user,
            typed_db,
            [
                {"Titre": "B", "Prix": 10, "État": "À faire", "Qui": member.email},
                {"Titre": "A", "Prix": 2, "État": "Fait", "Qui": create_user.email},
                {"Titre": "C", "État": "Fait"},
                {"Titre": "D", "Prix": 7, "Fait": True},
            ],
        )

        def titles(rows):
            return [values_by_name(typed_db, r).get("Titre") for r in rows]

        url = db_url(workspace, typed_db, "rows/")
        desc = admin_client.get(url, {"sorts": json.dumps([{"column": "Prix", "direction": "desc"}])}).data
        assert titles(desc) == ["B", "D", "A", "C"]  # cellule vide toujours à la fin
        done = admin_client.get(url, {"filters": json.dumps([{"column": "État", "operator": "is", "value": "Fait"}])})
        assert titles(done.data) == ["A", "C"]
        mine = admin_client.get(url, {"filters": json.dumps([{"column": "Qui", "operator": "is", "value": "me"}])})
        assert titles(mine.data) == ["A"]
        expensive = [{"column": "Prix", "operator": "gte", "value": "7"}, {"column": "Fait", "operator": "unchecked"}]
        assert titles(admin_client.get(url, {"filters": json.dumps(expensive)}).data) == ["B"]
        pending = [{"column": "Titre", "operator": "is", "value": None}]  # valeur pas encore saisie : ignoré
        assert len(admin_client.get(url, {"filters": json.dumps(pending)}).data) == 4
        text = [{"column": "Titre", "operator": "contains", "value": "a"}]
        assert titles(admin_client.get(url, {"filters": json.dumps(text)}).data) == ["A"]

        saved = admin_client.patch(
            db_url(workspace, typed_db),
            {"view": {"layout": "board", "group_by": "État", "sorts": [{"column": "Titre", "direction": "desc"}]}},
            format="json",
        )
        assert saved.status_code == 200
        assert saved.data["view"]["group_by"] == str(col(typed_db, "État").id)
        assert titles(saved.data["rows"]) == ["D", "C", "B", "A"]
        assert titles(admin_client.get(db_url(workspace, typed_db)).data["rows"]) == ["B", "A", "C", "D"]
        applied = admin_client.get(db_url(workspace, typed_db), {"apply_view": "true"}).data
        assert titles(applied["rows"]) == ["D", "C", "B", "A"]

        bad_group = admin_client.patch(db_url(workspace, typed_db), {"view": {"group_by": "Titre"}}, format="json")
        assert bad_group.status_code == 400 and "sélection" in bad_group.data["error"]
        bad_op = admin_client.patch(
            db_url(workspace, typed_db),
            {"view": {"filters": [{"column": "Fait", "operator": "gt", "value": 1}]}},
            format="json",
        )
        assert bad_op.status_code == 400 and "impossible" in bad_op.data["error"]

        # Supprimer la colonne de regroupement la retire de la vue.
        services.delete_column(create_user, typed_db, col(typed_db, "État"))
        typed_db.refresh_from_db()
        assert typed_db.view["group_by"] is None

    def test_une_base_garde_une_colonne(self, create_user, wiki_page):
        database = services.create_database(create_user, wiki_page("P"), {"columns": ["Seule"]})
        with pytest.raises(services.PageDbError, match="au moins une colonne"):
            services.delete_column(create_user, database, database.columns.get())


# --- Droits ---------------------------------------------------------------------------------


@pytest.mark.django_db
class TestRights:
    def test_page_publique_du_wiki(self, workspace, wiki_page, member, guest, outsider):
        database = services.create_database(member, wiki_page("Publique"), {})
        url = db_url(workspace, database)
        assert client_for(member).get(url).status_code == 200
        assert client_for(guest).get(url).status_code == 404  # un invité de l'espace ne voit pas le wiki
        assert client_for(outsider).get(url).status_code == 403  # pas membre de l'espace
        other = Workspace.objects.create(name="Autre", slug="autre-espace", owner=outsider)
        WorkspaceMember.objects.create(workspace=other, member=outsider, role=20)
        assert (
            client_for(outsider).get(f"/api/plus/pagedb/workspaces/autre-espace/databases/{database.id}/").status_code
            == 404
        )

    def test_page_privee_et_partages(self, workspace, wiki_page, create_user, member, guest):
        page = wiki_page("Privée", access=1)
        database = services.create_database(create_user, page, {})
        url = db_url(workspace, database)
        rows = db_url(workspace, database, "rows/")
        assert client_for(member).get(url).status_code == 404
        assert client_for(member).post(rows, {"values": {"Nom": "x"}}, format="json").status_code == 404

        wiki.share_page(create_user, page, member.id, VIEW)
        data = client_for(member).get(url).data
        assert data["can_edit"] is False
        refused = client_for(member).post(rows, {"values": {"Nom": "x"}}, format="json")
        assert refused.status_code == 400 and "pas la modifier" in refused.data["error"]

        wiki.share_page(create_user, page, guest.id, EDIT)  # un partage donne la modification à un invité
        assert client_for(guest).post(rows, {"values": {"Nom": "x"}}, format="json").status_code == 201
        assert client_for(guest).get(url).data["can_edit"] is True

    def test_page_verrouillee_ou_archivee(self, admin_client, workspace, wiki_page, create_user):
        page = wiki_page("Verrou")
        database = services.create_database(create_user, page, {})
        page.is_locked = True
        page.save()
        response = admin_client.patch(db_url(workspace, database), {"name": "X"}, format="json")
        assert response.status_code == 400 and "verrouillée" in response.data["error"]
        assert admin_client.get(db_url(workspace, database)).data["can_edit"] is False
        refused = admin_client.post(base(workspace, f"pages/{page.id}/databases/"), {}, format="json")
        assert refused.status_code == 400

    def test_page_de_projet(self, workspace, project, create_user, member, make_user):
        page = wiki.create_page(create_user, workspace, {"name": "Specs"}, project=project)
        database = services.create_database(member, page, {})
        assert (
            client_for(member).patch(db_url(workspace, database), {"name": "Livrables"}, format="json").status_code
            == 200
        )
        not_in_project = make_user(15, "horsprojet")
        assert client_for(not_in_project).get(db_url(workspace, database)).status_code == 404
        project_guest = make_user(5, "invite-projet")
        ProjectMember.objects.create(project=project, member=project_guest, role=5, is_active=True)
        project.guest_view_all_features = True
        project.save()
        guest_client = client_for(project_guest)
        assert guest_client.get(db_url(workspace, database)).data["can_edit"] is False
        assert guest_client.delete(db_url(workspace, database)).status_code == 400

    def test_acces_par_cle_d_api(self, api_key_client, workspace, wiki_page, create_user):
        page = wiki_page("API")
        created = api_key_client.post(
            base(workspace, f"pages/{page.id}/databases/"),
            {"name": "Stock", "columns": [{"name": "Article"}, {"name": "Quantité", "type": "number"}]},
            format="json",
        )
        assert created.status_code == 201, created.data
        database_id = created.data["id"]
        row = api_key_client.post(
            db_url(workspace, database_id, "rows/"), {"values": {"Article": "Vis", "Quantité": 40}}, format="json"
        )
        assert row.status_code == 201
        exported = api_key_client.get(db_url(workspace, database_id, "export/"), {"format": "json"})
        assert exported.data["csv"] == "Article,Quantité\r\nVis,40\r\n"
        assert api_key_client.delete(db_url(workspace, database_id)).status_code == 204
        assert not PageDatabase.objects.filter(pk=database_id).exists()


# --- CSV, copie, démo -----------------------------------------------------------------------


@pytest.mark.django_db
class TestCsvAndMore:
    def test_export_puis_import(self, admin_client, workspace, typed_db, create_user, member, issue):
        services.add_rows(
            create_user,
            typed_db,
            [
                {
                    "Titre": "Ligne; avec séparateur",
                    "Prix": 1.5,
                    "Échéance": "2026-12-01",
                    "Fait": True,
                    "État": "Fait",
                    "Tags": ["API", "Front"],
                    "Qui": member.email,
                    "Tâche": "PRJ-1",
                    "Lien": "https://exemple.fr",
                }
            ],
        )
        response = admin_client.get(db_url(workspace, typed_db, "export/"), {"delimiter": ";"})
        assert response["Content-Type"].startswith("text/csv")
        text = response.content.decode("utf-8-sig")
        assert text.splitlines()[0] == "Titre;Prix;Échéance;Fait;État;Tags;Qui;Tâche;Lien"
        assert (
            f'"Ligne; avec séparateur";1.5;2026-12-01;Oui;Fait;API, Front;{member.email};PRJ-1;https://exemple.fr'
            in text
        )

        imported = admin_client.post(db_url(workspace, typed_db, "import/"), {"csv": text}, format="json")
        assert imported.status_code == 201, imported.data
        assert imported.data == {"created_rows": 1, "created_columns": []}
        rows = admin_client.get(db_url(workspace, typed_db, "rows/")).data
        assert rows[0]["values"] == rows[1]["values"]

    def test_import_cree_colonnes_et_choix(self, create_user, wiki_page):
        database = services.create_database(
            create_user, wiki_page("Import"), {"columns": [{"name": "Statut", "type": "select"}]}
        )
        csv_text = 'Nom,Statut,Montant,Date,Payé,Site\nA,Nouveau,"1 200,50",01/02/2027,oui,https://a.fr\nB,Clos,3,2027-03-04,non,\n'
        result = services.import_csv(create_user, database, csv_text)
        assert result == {"created_rows": 2, "created_columns": ["Nom", "Montant", "Date", "Payé", "Site"]}
        types = {c.name: c.type for c in database.columns.all()}
        assert types == {
            "Statut": "select",
            "Nom": "text",
            "Montant": "number",
            "Date": "date",
            "Payé": "checkbox",
            "Site": "url",
        }
        assert [o["label"] for o in database.columns.get(name="Statut").options] == ["Nouveau", "Clos"]
        rows, _, _ = services.query_rows(create_user, database)
        amount = str(database.columns.get(name="Montant").id)
        assert [values[amount] for _, values in rows] == [1200.5, 3]

    def test_import_refuse_tout_ou_rien(self, create_user, wiki_page):
        database = services.create_database(
            create_user, wiki_page("Import"), {"columns": [{"name": "N", "type": "number"}]}
        )
        with pytest.raises(services.PageDbError, match="Ligne 3 du CSV"):
            services.import_csv(create_user, database, "N\n1\ndeux\n")
        assert database.rows.count() == 0
        with pytest.raises(services.PageDbError, match="n'existe pas"):
            services.import_csv(create_user, database, "Autre\nx\n", create_columns=False)

    def test_creation_depuis_un_csv(self, admin_client, workspace, wiki_page):
        page = wiki_page("CSV")
        created = admin_client.post(
            base(workspace, f"pages/{page.id}/databases/"),
            {"name": "Contacts", "csv": "Nom;Âge\nAlice;30\n"},
            format="json",
        )
        assert created.status_code == 201
        assert [(c["name"], c["type"]) for c in created.data["columns"]] == [("Nom", "text"), ("Âge", "number")]
        assert len(created.data["rows"]) == 1

    def test_copie_dans_une_autre_page(self, admin_client, workspace, typed_db, create_user, wiki_page):
        services.add_rows(create_user, typed_db, [{"Titre": "X", "État": "Fait"}])
        services.update_database(create_user, typed_db, {"view": {"layout": "board", "group_by": "État"}})
        bad = admin_client.post(db_url(workspace, typed_db, "duplicate/"), {"page_id": "pas-un-id"}, format="json")
        assert bad.status_code == 404
        target = wiki_page("Copie")
        copy = admin_client.post(db_url(workspace, typed_db, "duplicate/"), {"page_id": str(target.id)}, format="json")
        assert copy.status_code == 201
        assert copy.data["page"]["id"] == target.id and copy.data["id"] != typed_db.id
        state = next(c for c in copy.data["columns"] if c["name"] == "État")
        assert copy.data["view"]["group_by"] == str(state["id"])
        assert copy.data["rows"][0]["values"][str(state["id"])] == state["options"][1]["id"]

    def test_donnees_de_demonstration(self, workspace, project, create_user):
        ids = demo.run(create_user, workspace, [project])
        assert demo.run(create_user, workspace, [project]) == ids  # relançable sans doublon
        deliverables = PageDatabase.objects.get(pk=ids["database_deliverables"])
        assert deliverables.rows.count() == 6 and deliverables.columns.count() == 9
        assert ids["database_deliverables"] in deliverables.page.description_html
        suppliers = PageDatabase.objects.get(pk=ids["database_suppliers"])
        assert suppliers.view["layout"] == "board" and suppliers.view["group_by"]
