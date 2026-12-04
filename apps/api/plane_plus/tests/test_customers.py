# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 9 (5.4) : clients (plane_plus.customers), routes compatibles SDK plane-sdk v1."""

from typing import Any
from uuid import uuid4

import pytest
from django.conf import settings
from django.urls import resolve
from pydantic import BaseModel, ConfigDict, Field, RootModel

from plane.db.models import Intake, IntakeIssue, Issue, Project, ProjectMember, State, User, WorkspaceMember

from .sdk_models import PaginatedResponse

pytestmark = pytest.mark.skipif(
    "plane_plus.customers" not in settings.PLANE_EXTRA_APPS,
    reason="lancer avec PLANE_EXTRA_APPS=plane_plus.core,plane_plus.customers",
)

if "plane_plus.customers" in settings.PLANE_EXTRA_APPS:
    from plane_plus.customers import services
    from plane_plus.customers.models import Customer, CustomerRequest, CustomerWorkItem


# --- Modèles pydantic du SDK plane-sdk 0.3.3 (plane/models/customers.py, copie conforme) ---------------
# Le paquet du SDK s'appelle « plane » comme celui de Plane : il ne peut pas être importé ici.


class SdkCustomer(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    deleted_at: str | None = None
    customer_request_count: int | None = None
    logo_url: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    name: str
    description: Any | None = None
    description_html: str | None = None
    description_stripped: str | None = None
    description_binary: str | None = None
    email: str | None = None
    website_url: str | None = None
    logo_props: Any | None = None
    domain: str | None = None
    employees: int | None = None
    stage: str | None = None
    contract_status: str | None = None
    revenue: str | None = None
    external_source: str | None = None
    external_id: str | None = None
    archived_at: str | None = None
    created_by: str | None = None
    updated_by: str | None = None
    logo_asset: str | None = None
    workspace: str | None = None


class SdkCustomerPropertyOption(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    name: str
    sort_order: float | None = None
    description: str | None = None
    is_active: bool | None = None
    is_default: bool | None = None
    property: str | None = None


class SdkCustomerProperty(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    name: str | None = None
    display_name: str
    description: str | None = None
    sort_order: float | None = None
    property_type: str  # CustomerPropertyType (TEXT, DATETIME, DECIMAL, BOOLEAN, OPTION, RELATION, URL, EMAIL, FILE)
    relation_type: str | None = None
    is_required: bool | None = None
    default_value: list[str] | None = None
    settings: dict | None = None
    is_active: bool | None = None
    is_multi: bool | None = None
    workspace: str | None = None
    options: list[SdkCustomerPropertyOption] | None = None


class SdkCustomerRequest(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    name: str
    description: Any | None = None
    description_html: str | None = None
    link: str | None = None
    work_item_ids: list[str] | None = None
    attachment_count: int | None = None
    created_at: str | None = None


class SdkCustomerWorkItem(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str
    name: str | None = None
    state_id: str | None = None
    priority: str | None = None
    sequence_id: int | None = None
    project_id: str | None = None
    project_identifier: str | None = Field(None, alias="project__identifier")
    created_at: str | None = None
    updated_at: str | None = None


class SdkLinkedCustomerWorkItem(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str
    name: str | None = None
    sequence_id: int | None = None
    project_id: str | None = None
    project_identifier: str | None = Field(None, alias="project__identifier")


class SdkLinkResponse(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    message: str | None = None
    linked_work_items: list[SdkLinkedCustomerWorkItem] = Field(default_factory=list, alias="linked_issues")


class SdkValues(RootModel[dict[str, list[str]]]):
    root: dict[str, list[str]]


class SdkPaginatedCustomers(PaginatedResponse):
    results: list[SdkCustomer]


class SdkPaginatedProperties(PaginatedResponse):
    results: list[SdkCustomerProperty]


class SdkPaginatedRequests(PaginatedResponse):
    results: list[SdkCustomerRequest]


# --- Données de test ---------------------------------------------------------------------------


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Projet", identifier="PRJ", workspace=workspace, created_by=create_user, intake_view=True
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    State.objects.create(name="À faire", project=project, workspace=workspace, group="unstarted", default=True)
    return project


@pytest.fixture
def issue(project):
    return Issue.objects.create(name="Bogue d'affichage", project=project, workspace=project.workspace)


def _client_for(workspace, project, ws_role, project_role):
    from rest_framework.test import APIClient

    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"u-{uid}@exemple.fr", username=f"u_{uid}")
    if ws_role:
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=ws_role)
    if project_role:
        ProjectMember.objects.create(project=project, member=user, role=project_role, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    client.user = user
    return client


@pytest.fixture
def member_client(db, workspace, project):
    return _client_for(workspace, project, 15, 15)


@pytest.fixture
def outsider_member_client(db, workspace, project):
    """Membre de l'espace, pas du projet."""
    return _client_for(workspace, project, 15, None)


@pytest.fixture
def guest_client(db, workspace, project):
    return _client_for(workspace, project, 5, 5)


@pytest.fixture
def stranger_client(db, workspace, project):
    return _client_for(workspace, project, None, None)


def v1(workspace, suffix=""):
    return f"/api/v1/workspaces/{workspace.slug}/{suffix}"


def plus(workspace, suffix=""):
    return f"/api/plus/customers/workspaces/{workspace.slug}/{suffix}"


def make_customer(workspace, user, **data):
    customer, _ = services.upsert_customer(workspace, {"name": "Acme", **data}, user)
    return customer


# --- Services ----------------------------------------------------------------------------------


@pytest.mark.unit
class TestDomaines:
    @pytest.mark.parametrize(
        "value, expected",
        [
            ("acme.fr", "acme.fr"),
            ("@Acme.FR", "acme.fr"),
            ("https://www.acme.fr/contact", "acme.fr"),
            ("jean@support.acme.fr", "support.acme.fr"),
            ("pas un domaine", None),
            ("", None),
        ],
    )
    def test_normalisation(self, value, expected):
        assert services.normalize_domain(value) == expected

    def test_domaines_du_client(self, workspace, create_user):
        customer = make_customer(
            workspace, create_user, email="contact@acme.fr", website_url="www.acme-group.com", email_domains="acme.io"
        )
        assert services.customer_domains(customer) == {"acme.fr", "acme-group.com", "acme.io"}

    def test_messagerie_publique_jamais_retenue(self, workspace, create_user):
        customer = make_customer(workspace, create_user, email="acme@gmail.com")
        assert services.customer_domains(customer) == set()
        assert services.customers_for_email(workspace.id, "x@gmail.com") == []
        with pytest.raises(services.CustomerError, match="grand public"):
            services.update_customer(customer, {"email_domains": ["gmail.com"]}, create_user)

    def test_sous_domaine_reconnu(self, workspace, create_user):
        customer = make_customer(workspace, create_user, email_domains=["acme.fr"])
        make_customer(workspace, create_user, name="Autre", email_domains=["autre.fr"])
        assert services.customers_for_email(workspace.id, "jean@support.acme.fr") == [customer]
        assert services.customers_for_email(workspace.id, "jean@notacme.fr") == []


@pytest.mark.unit
class TestServicesClients:
    def test_creation_puis_correspondance_par_nom(self, workspace, create_user):
        customer, created = services.upsert_customer(workspace, {"name": "Acme", "phone": "0590 00 00 00"}, create_user)
        again, created_again = services.upsert_customer(workspace, {"name": "ACME", "stage": "lead"}, create_user)
        assert created and not created_again and again.id == customer.id
        assert (again.stage, again.phone) == ("lead", "0590 00 00 00")

    def test_correspondance_par_reference_externe(self, workspace, create_user):
        first, _ = services.upsert_customer(
            workspace, {"name": "Acme", "external_source": "crm", "external_id": "42"}, create_user
        )
        renamed, created = services.upsert_customer(
            workspace, {"name": "Acme SA", "external_source": "crm", "external_id": "42"}, create_user
        )
        assert not created and renamed.id == first.id and renamed.name == "Acme SA"

    @pytest.mark.parametrize(
        "data, message",
        [
            ({"name": ""}, "nom du client"),
            ({"name": "A", "email": "pas-une-adresse"}, "adresse e-mail"),
            ({"name": "A", "employees": "beaucoup"}, "entier"),
            ({"name": "A", "email_domains": ["???"]}, "nom de domaine"),
        ],
    )
    def test_refus(self, workspace, create_user, data, message):
        with pytest.raises(services.CustomerError, match=message):
            services.upsert_customer(workspace, data, create_user)

    def test_notes_nettoyees(self, workspace, create_user):
        customer = make_customer(workspace, create_user, description_html="<p>Client <script>x()</script>fidèle</p>")
        assert "<script>" not in customer.description_html
        assert "fidèle" in customer.description_stripped


@pytest.mark.unit
class TestRattachementDesDemandes:
    def _intake_issue(self, project, email):
        intake = Intake.objects.create(name="Intake", project=project, is_default=True)
        issue = Issue.objects.create(name="Panne du portail", project=project, workspace=project.workspace)
        return IntakeIssue.objects.create(
            intake=intake, project=project, issue=issue, source="EMAIL", source_email=email
        )

    def test_demande_rattachee_au_client_du_domaine(self, workspace, project, create_user):
        customer = make_customer(workspace, create_user, email_domains=["acme.fr"])
        intake_issue = self._intake_issue(project, "jean@acme.fr")
        request = CustomerRequest.objects.get(customer=customer)
        assert (request.intake_issue_id, request.name, request.source_email) == (
            intake_issue.id,
            "Panne du portail",
            "jean@acme.fr",
        )
        link = CustomerWorkItem.objects.get(customer=customer)
        assert (link.issue_id, link.customer_request_id) == (intake_issue.issue_id, request.id)

    def test_demande_sans_client(self, workspace, project, create_user):
        make_customer(workspace, create_user, email_domains=["acme.fr"])
        self._intake_issue(project, "jean@inconnu.fr")
        assert not CustomerRequest.objects.exists()

    def test_idempotent(self, workspace, project, create_user):
        make_customer(workspace, create_user, email_domains=["acme.fr"])
        intake_issue = self._intake_issue(project, "jean@acme.fr")
        assert services.link_intake_issue(intake_issue) == []
        assert CustomerRequest.objects.count() == 1


@pytest.mark.unit
class TestProprietes:
    def test_valeurs_controlees_selon_le_type(self, workspace, create_user):
        customer = make_customer(workspace, create_user)
        size = services.create_property(workspace, {"display_name": "Effectif", "property_type": "DECIMAL"}, None)
        plan = services.create_property(
            workspace,
            {"display_name": "Offre", "property_type": "OPTION", "options": [{"name": "Pro"}, {"name": "Entreprise"}]},
            None,
        )
        pro = plan.options.get(name="Pro")
        values = services.set_values(customer, {str(size.id): ["12,5"], str(plan.id): [str(pro.id)]}, create_user)
        assert values == {str(size.id): ["12.5"], str(plan.id): [str(pro.id)]}
        with pytest.raises(services.CustomerError, match="pas un nombre"):
            services.set_values(customer, {str(size.id): ["douze"]}, create_user)
        with pytest.raises(services.CustomerError, match="une seule valeur"):
            services.set_values(customer, {str(plan.id): [str(pro.id), str(pro.id)]}, create_user)
        with pytest.raises(services.CustomerError, match="option inconnue"):
            services.set_values(customer, {str(plan.id): [str(uuid4())]}, create_user)

    def test_vider_une_valeur_obligatoire_refuse(self, workspace, create_user):
        customer = make_customer(workspace, create_user)
        prop = services.create_property(
            workspace, {"display_name": "Code client", "property_type": "TEXT", "is_required": True}, None
        )
        services.set_values(customer, {str(prop.id): ["C-001"]}, create_user)
        with pytest.raises(services.CustomerError, match="obligatoire"):
            services.set_values(customer, {str(prop.id): []}, create_user)

    def test_nom_unique_et_type_fichier_refuse(self, workspace):
        services.create_property(workspace, {"display_name": "Secteur", "property_type": "TEXT"}, None)
        with pytest.raises(services.CustomerError, match="existe déjà"):
            services.create_property(workspace, {"display_name": "secteur", "property_type": "TEXT"}, None)
        with pytest.raises(services.CustomerError, match="fichier"):
            services.create_property(workspace, {"display_name": "Contrat", "property_type": "FILE"}, None)


# --- API compatible SDK v1 (outils MCP officiels customer, customer_property, customer_request) ----------


@pytest.mark.unit
class TestSdkV1:
    def test_routes_servies_par_plane_plus(self, workspace):
        for suffix in (
            "customers/",
            f"customers/{uuid4()}/",
            f"customers/{uuid4()}/issues/",
            f"customers/{uuid4()}/requests/",
            f"customers/{uuid4()}/property-values/{uuid4()}/",
            "customer-properties/",
        ):
            assert resolve(v1(workspace, suffix)).func.__module__ == "plane_plus.customers.views"

    def test_clients_avec_cle_api(self, api_key_client, workspace):
        # customer create : CreateCustomer.model_dump(exclude_none=True), POST sur …/customers/
        created = api_key_client.post(
            v1(workspace, "customers/"),
            {"name": "Acme", "email": "contact@acme.fr", "stage": "lead", "employees": 40},
            format="json",
        )
        assert created.status_code == 201, created.data
        customer = SdkCustomer.model_validate(created.json())
        assert (customer.name, customer.employees, customer.customer_request_count) == ("Acme", 40, 0)

        # même nom : mise à jour, pas de doublon
        again = api_key_client.post(v1(workspace, "customers/"), {"name": "acme", "revenue": "1 M€"}, format="json")
        assert again.status_code == 200 and again.json()["id"] == customer.id

        page = api_key_client.get(v1(workspace, "customers/"), {"query": "acm", "per_page": 10})
        listing = SdkPaginatedCustomers.model_validate(page.json())
        assert [c.id for c in listing.results] == [customer.id]
        assert listing.total_count == 1 and not listing.next_page_results

        detail = v1(workspace, f"customers/{customer.id}/")
        patched = api_key_client.patch(detail, {"contract_status": "signed", "phone": "0590 11 22 33"}, format="json")
        assert SdkCustomer.model_validate(patched.json()).contract_status == "signed"
        assert api_key_client.get(detail).json()["phone"] == "0590 11 22 33"
        assert api_key_client.delete(detail).status_code == 204
        assert not Customer.objects.exists()

    def test_suppression_par_reference_externe(self, api_key_client, workspace, create_user):
        make_customer(workspace, create_user, external_source="crm", external_id="7")
        response = api_key_client.delete(v1(workspace, "customers/"), QUERY_STRING="external_source=crm&external_id=7")
        assert response.status_code == 204 and not Customer.objects.exists()
        silent = api_key_client.delete(v1(workspace, "customers/"), QUERY_STRING="external_source=crm&external_id=8")
        assert silent.status_code == 204

    def test_pagination(self, api_key_client, workspace, create_user):
        for i in range(3):
            make_customer(workspace, create_user, name=f"Client {i}")
        first = SdkPaginatedCustomers.model_validate(
            api_key_client.get(v1(workspace, "customers/"), {"per_page": 2}).json()
        )
        assert (first.count, first.total_pages, first.next_page_results) == (2, 2, True)
        second = SdkPaginatedCustomers.model_validate(
            api_key_client.get(v1(workspace, "customers/"), {"cursor": first.next_cursor}).json()
        )
        assert [c.name for c in second.results] == ["Client 2"] and not second.next_page_results

    def test_proprietes_et_valeurs(self, api_key_client, workspace, create_user):
        customer = make_customer(workspace, create_user)
        # customer_property create (outil MCP) : TEXT avec settings.display_format
        text = api_key_client.post(
            v1(workspace, "customer-properties/"),
            {
                "name": "Secteur",
                "display_name": "Secteur",
                "property_type": "TEXT",
                "settings": {"display_format": "single-line"},
            },
            format="json",
        )
        assert text.status_code == 201, text.data
        prop = SdkCustomerProperty.model_validate(text.json())
        option = api_key_client.post(
            v1(workspace, "customer-properties/"),
            {
                "name": "Offre",
                "display_name": "Offre",
                "property_type": "OPTION",
                "options": [{"name": "Pro", "is_default": True}, {"name": "Entreprise"}],
            },
            format="json",
        )
        offer = SdkCustomerProperty.model_validate(option.json())
        assert [o.name for o in offer.options] == ["Pro", "Entreprise"]
        listing = SdkPaginatedProperties.model_validate(
            api_key_client.get(v1(workspace, "customer-properties/")).json()
        )
        assert {p.display_name for p in listing.results} == {"Secteur", "Offre"}

        values_url = v1(workspace, f"customers/{customer.id}/property-values/")
        body = {"customer_property_values": {prop.id: ["Industrie"], offer.id: [offer.options[1].id]}}
        assert api_key_client.post(values_url, body, format="json").status_code == 200
        values = SdkValues.model_validate(api_key_client.get(values_url).json()).root
        assert values == {prop.id: ["Industrie"], offer.id: [offer.options[1].id]}
        one = api_key_client.get(f"{values_url}{prop.id}/")
        assert SdkValues.model_validate(one.json()).root.get(prop.id) == ["Industrie"]
        patched = api_key_client.patch(f"{values_url}{prop.id}/", {"values": ["Services"]}, format="json")
        assert patched.status_code == 200 and patched.json() == {prop.id: ["Services"]}
        refused = api_key_client.post(values_url, {"customer_property_values": {offer.id: ["x"]}}, format="json")
        assert refused.status_code == 400 and "valide" in refused.json()["error"]

    def test_demandes_et_taches(self, api_key_client, workspace, project, issue, create_user):
        customer = make_customer(workspace, create_user)
        base = v1(workspace, f"customers/{customer.id}/")
        # customer_request create avec work_item_ids (écriture seule)
        created = api_key_client.post(
            base + "requests/",
            {"name": "Export comptable", "description_html": "<p>Mensuel</p>", "work_item_ids": [str(issue.id)]},
            format="json",
        )
        assert created.status_code == 201, created.data
        request = SdkCustomerRequest.model_validate(created.json())
        page = SdkPaginatedRequests.model_validate(api_key_client.get(base + "requests/").json())
        assert [r.id for r in page.results] == [request.id]
        assert (
            api_key_client.patch(f"{base}requests/{request.id}/", {"name": "Export"}, format="json").json()["name"]
            == "Export"
        )

        # customer list_workitems
        items = [SdkCustomerWorkItem.model_validate(i) for i in api_key_client.get(base + "issues/").json()]
        assert [(i.id, i.project_identifier) for i in items] == [(str(issue.id), "PRJ")]
        by_request = api_key_client.get(base + "issues/", {"customer_request_id": request.id}).json()
        assert len(by_request) == 1

        # customer manage_workitems : LinkCustomerWorkItems(by_alias) -> {"issue_ids": [...]}
        other = Issue.objects.create(name="Autre", project=project, workspace=workspace)
        linked = api_key_client.post(base + "issues/", {"issue_ids": [str(other.id)]}, format="json")
        assert linked.status_code == 200
        response = SdkLinkResponse.model_validate(linked.json())
        assert [w.id for w in response.linked_work_items] == [str(other.id)]
        assert api_key_client.get(base + "issues/", {"search": "autre"}).json()[0]["id"] == str(other.id)
        assert api_key_client.delete(f"{base}issues/{other.id}/").status_code == 204
        assert api_key_client.delete(f"{base}issues/{other.id}/").status_code == 404

    def test_demande_de_la_reception_liable(self, api_key_client, workspace, project, create_user):
        """Une tâche encore dans la réception (état Triage) se lie et se liste comme les autres."""
        triage = State.objects.create(name="Triage", project=project, workspace=workspace, group="triage")
        pending = Issue.objects.create(name="En attente", project=project, workspace=workspace, state=triage)
        customer = make_customer(workspace, create_user)
        url = v1(workspace, f"customers/{customer.id}/issues/")
        assert api_key_client.post(url, {"issue_ids": [str(pending.id)]}, format="json").status_code == 200
        assert [i["id"] for i in api_key_client.get(url).json()] == [str(pending.id)]

    def test_lien_refuse_si_tache_inconnue(self, api_key_client, workspace, issue, create_user):
        customer = make_customer(workspace, create_user)
        response = api_key_client.post(
            v1(workspace, f"customers/{customer.id}/issues/"),
            {"issue_ids": [str(issue.id), str(uuid4())]},
            format="json",
        )
        assert response.status_code == 400 and "introuvable" in response.json()["error"]
        assert not CustomerWorkItem.objects.exists()


# --- Droits ------------------------------------------------------------------------------------


@pytest.mark.unit
class TestDroits:
    def test_membre(self, member_client, workspace, create_user):
        customer = make_customer(workspace, create_user)
        assert member_client.get(v1(workspace, "customers/")).status_code == 200
        assert member_client.post(v1(workspace, "customers/"), {"name": "Neuf"}, format="json").status_code == 201
        assert member_client.patch(v1(workspace, f"customers/{customer.id}/"), {"stage": "lead"}).status_code == 200
        # schéma des propriétés et suppression : administrateurs
        response = member_client.post(
            v1(workspace, "customer-properties/"), {"display_name": "X", "property_type": "TEXT"}, format="json"
        )
        assert response.status_code == 403
        assert member_client.delete(v1(workspace, f"customers/{customer.id}/")).status_code == 403

    @pytest.mark.parametrize("who", ["guest_client", "stranger_client"])
    def test_invite_et_personne_exterieure(self, request, who, workspace, create_user):
        client = request.getfixturevalue(who)
        customer = make_customer(workspace, create_user)
        assert client.get(v1(workspace, "customers/")).status_code == 403
        assert client.get(v1(workspace, f"customers/{customer.id}/")).status_code == 403
        assert client.post(v1(workspace, "customers/"), {"name": "X"}, format="json").status_code == 403

    def test_taches_hors_de_mes_projets_invisibles(self, outsider_member_client, workspace, issue, create_user):
        customer = make_customer(workspace, create_user)
        services.link_work_items(customer, [str(issue.id)], create_user)
        url = v1(workspace, f"customers/{customer.id}/issues/")
        assert outsider_member_client.get(url).json() == []
        refused = outsider_member_client.post(url, {"issue_ids": [str(issue.id)]}, format="json")
        assert refused.status_code == 400

    def test_autre_espace(self, api_key_client, create_user):
        from plane.db.models import Workspace

        other = Workspace.objects.create(name="Autre", slug="autre-espace", owner=create_user)
        customer = make_customer(other, create_user)
        # create_user n'est pas membre de l'autre espace
        assert api_key_client.get(f"/api/v1/workspaces/{other.slug}/customers/{customer.id}/").status_code == 403


# --- Clients d'une tâche (front, plus_project) ---------------------------------------------------------


@pytest.mark.unit
class TestClientsDUneTache:
    def test_lier_lister_delier(self, session_client, workspace, issue, create_user):
        customer = make_customer(workspace, create_user)
        url = plus(workspace, f"issues/{issue.id}/customers/")
        assert session_client.get(url).json() == []
        linked = session_client.post(url, {"customer_id": str(customer.id)}, format="json")
        assert [c["name"] for c in linked.json()] == ["Acme"]
        assert session_client.delete(f"{url}{customer.id}/").status_code == 204
        assert session_client.get(url).json() == []

    def test_front_par_les_routes_plus(self, session_client, workspace, create_user):
        make_customer(workspace, create_user, name="Bêta")
        page = session_client.get(plus(workspace, "customers/")).json()
        assert [c["name"] for c in page["results"]] == ["Bêta"]
        assert page["results"][0]["work_item_count"] == 0
