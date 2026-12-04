# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 9 (5.1, 5.2) : demandes entrantes par formulaire public et par e-mail (plane_plus.intake)."""

from email.message import EmailMessage
from uuid import uuid4

import pytest
from django.conf import settings
from rest_framework.test import APIClient

from plane.db.models import FileAsset, IntakeIssue, Issue, Project, ProjectMember, State, User, WorkspaceMember

pytestmark = pytest.mark.skipif(
    "plane_plus.intake" not in settings.PLANE_EXTRA_APPS,
    reason="lancer avec PLANE_EXTRA_APPS=plane_plus.core,plane_plus.customers,plane_plus.intake",
)

if "plane_plus.intake" in settings.PLANE_EXTRA_APPS:
    from plane_plus.intake import mail, services
    from plane_plus.intake.apps import PERIODIC_TASK_NAME, register_periodic_task
    from plane_plus.intake.models import IntakeEmailMessage, IntakeForm


BASE = "demandes@exemple.fr"


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Support", identifier="SUP", workspace=workspace, created_by=create_user, intake_view=True
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    State.objects.create(name="À faire", project=project, workspace=workspace, group="unstarted", default=True)
    return project


@pytest.fixture
def form(project, create_user):
    return services.create_form(
        project,
        {
            "name": "Signaler un problème",
            "description": "Décrivez le problème rencontré.",
            "fields": [
                {"label": "Numéro de commande", "type": "text", "required": True},
                {"label": "Navigateur", "type": "select", "options": ["Firefox", "Chrome"]},
            ],
        },
        create_user,
    )


@pytest.fixture
def fast_ok(monkeypatch):
    """Pas d'attente minimale entre l'affichage et l'envoi (sinon l'envoi passe pour un robot)."""
    monkeypatch.setattr(services, "MIN_FILL_SECONDS", 0)


@pytest.fixture
def anon():
    return APIClient()


def _client_for(workspace, project, ws_role, project_role):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"u-{uid}@exemple.fr", username=f"u_{uid}")
    if ws_role:
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=ws_role)
    if project_role:
        ProjectMember.objects.create(project=project, member=user, role=project_role, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def purl(workspace, project, suffix=""):
    return f"/api/plus/intake/workspaces/{workspace.slug}/projects/{project.id}/{suffix}"


def public(form, suffix=""):
    return f"/api/plus/intake/public/forms/{form.token}/{suffix}"


def valid_post(form, **extra):
    return {
        "ticket": services.form_ticket(form),
        "title": "La page de paiement plante",
        "description": "Erreur 500 après validation.\n\nDepuis ce matin.",
        "name": "Jean Dupont",
        "email": "Jean@Acme.fr",
        "priority": "high",
        "numero_de_commande": "CMD-42",
        "navigateur": "Firefox",
        **extra,
    }


# --- Formulaires : réglages ----------------------------------------------------------------------


@pytest.mark.unit
class TestReglagesDesFormulaires:
    def test_creer_modifier_supprimer(self, session_client, workspace, project):
        created = session_client.post(
            purl(workspace, project, "forms/"),
            {"name": "Contact", "fields": [{"label": "Téléphone", "type": "text"}]},
            format="json",
        )
        assert created.status_code == 201, created.data
        data = created.json()
        assert data["public_path"] == f"/api/plus/intake/public/forms/{data['token']}/"
        assert data["fields"][0]["key"] == "telephone" and data["is_available"]
        detail = purl(workspace, project, f"forms/{data['id']}/")
        regenerated = session_client.patch(detail, {"is_active": False, "regenerate_token": True}, format="json")
        assert not regenerated.json()["is_available"] and regenerated.json()["token"] != data["token"]
        assert session_client.delete(detail).status_code == 204

    @pytest.mark.parametrize(
        "data, message",
        [
            ({"name": ""}, "nom du formulaire"),
            ({"name": "X", "fields": [{"label": "Choix", "type": "select"}]}, "choix"),
            ({"name": "X", "fields": [{"label": "Y", "type": "fichier"}]}, "Type de champ"),
            ({"name": "X", "default_priority": "énorme"}, "default_priority"),
        ],
    )
    def test_refus(self, session_client, workspace, project, data, message):
        response = session_client.post(purl(workspace, project, "forms/"), data, format="json")
        assert response.status_code == 400 and message in response.json()["error"]

    def test_droits(self, workspace, project, form):
        member = _client_for(workspace, project, 15, 15)
        guest = _client_for(workspace, project, 5, 5)
        outsider = _client_for(workspace, project, 15, None)
        assert member.get(purl(workspace, project, "forms/")).status_code == 200
        assert member.post(purl(workspace, project, "forms/"), {"name": "X"}, format="json").status_code == 403
        assert member.patch(purl(workspace, project, f"forms/{form.id}/"), {"name": "Y"}).status_code == 403
        assert guest.get(purl(workspace, project, "forms/")).status_code == 403
        assert outsider.get(purl(workspace, project, "forms/")).status_code == 403
        assert member.get(purl(workspace, project, "email/")).status_code == 403

    def test_cle_api(self, api_key_client, workspace, project):
        response = api_key_client.post(purl(workspace, project, "forms/"), {"name": "Par l'API"}, format="json")
        assert response.status_code == 201


# --- Formulaire public ---------------------------------------------------------------------------


@pytest.mark.unit
class TestFormulairePublic:
    def test_page_affichee_sans_connexion(self, anon, form):
        response = anon.get(public(form))
        html = response.content.decode()
        assert response.status_code == 200 and response["Content-Type"].startswith("text/html")
        assert "Signaler un problème" in html and "Numéro de commande" in html
        assert 'name="site_web"' in html and 'name="ticket"' in html

    def test_envoi_cree_une_demande_intake(self, anon, form, fast_ok):
        response = anon.post(public(form), valid_post(form))
        assert response.status_code == 201 and "Demande envoyée" in response.content.decode()
        intake_issue = IntakeIssue.objects.get()
        issue = intake_issue.issue
        assert (intake_issue.source, intake_issue.source_email, intake_issue.status) == ("FORMS", "jean@acme.fr", -2)
        assert (issue.name, issue.priority, issue.state.group) == ("La page de paiement plante", "high", "triage")
        assert issue.created_by_id is None
        assert "CMD-42" in issue.description_html and "Jean Dupont &lt;jean@acme.fr&gt;" in issue.description_html
        assert intake_issue.extra["requester_name"] == "Jean Dupont"
        assert intake_issue.extra["fields"][0] == {
            "key": "numero_de_commande",
            "label": "Numéro de commande",
            "value": "CMD-42",
        }
        form.refresh_from_db()
        assert form.submission_count == 1

    def test_erreurs_affichees(self, anon, form, fast_ok):
        response = anon.post(public(form), valid_post(form, email="", numero_de_commande=""))
        html = response.content.decode()
        assert response.status_code == 400
        assert "Votre adresse e-mail est obligatoire." in html and "« Numéro de commande » est obligatoire." in html
        assert "La page de paiement plante" in html  # saisie conservée
        assert not IntakeIssue.objects.exists()

    def test_champ_piege_rempli(self, anon, form, fast_ok):
        response = anon.post(public(form), valid_post(form, site_web="http://spam.example"))
        assert response.status_code == 201  # le robot croit avoir réussi
        assert not IntakeIssue.objects.exists()

    def test_envoi_trop_rapide(self, anon, form):
        response = anon.post(public(form), valid_post(form))
        assert response.status_code == 201 and not IntakeIssue.objects.exists()

    def test_ticket_absent_ou_faux(self, anon, form, fast_ok):
        response = anon.post(public(form), valid_post(form, ticket="faux"))
        assert response.status_code == 400 and "expiré" in response.content.decode()

    def test_limitation_de_debit(self, anon, form, fast_ok, monkeypatch):
        monkeypatch.setenv("PLANE_PLUS_INTAKE_FORM_MAX_PER_HOUR", "2")
        assert anon.post(public(form), valid_post(form), REMOTE_ADDR="10.9.9.1").status_code == 201
        assert anon.post(public(form), valid_post(form), REMOTE_ADDR="10.9.9.1").status_code == 201
        blocked = anon.post(public(form), valid_post(form), REMOTE_ADDR="10.9.9.1")
        assert blocked.status_code == 429 and "Réessayez dans une heure" in blocked.content.decode()
        assert anon.post(public(form), valid_post(form), REMOTE_ADDR="10.9.9.2").status_code == 201
        assert IntakeIssue.objects.count() == 3

    @pytest.mark.parametrize("how", ["inactive", "intake_off", "global_off"])
    def test_desactivable(self, anon, form, fast_ok, monkeypatch, how):
        if how == "inactive":
            form.is_active = False
            form.save()
        elif how == "intake_off":
            Project.objects.filter(id=form.project_id).update(intake_view=False)
        else:
            monkeypatch.setenv("PLANE_PLUS_INTAKE_FORMS_ENABLED", "false")
        form = IntakeForm.objects.select_related("project").get(id=form.id)
        assert anon.get(public(form)).status_code == 410
        assert anon.post(public(form), valid_post(form)).status_code == 410
        assert not IntakeIssue.objects.exists()

    def test_jeton_inconnu(self, db, anon):
        assert anon.get("/api/plus/intake/public/forms/inconnu/").status_code == 404

    def test_version_json(self, anon, form, fast_ok):
        definition = anon.get(public(form, "submit/")).json()
        assert definition["honeypot"] == "site_web" and definition["fields"][1]["options"] == ["Firefox", "Chrome"]
        body = valid_post(form, ticket=definition["ticket"])
        response = anon.post(public(form, "submit/"), body, format="json")
        assert response.status_code == 201 and IntakeIssue.objects.count() == 1
        invalid = anon.post(public(form, "submit/"), {**body, "navigateur": "Lynx"}, format="json")
        assert invalid.status_code == 400
        assert invalid.json()["fields"] == {"navigateur": "« Navigateur » : choix inconnu."}

    def test_demande_rattachee_au_client(self, anon, form, fast_ok, workspace, create_user):
        if "plane_plus.customers" not in settings.PLANE_EXTRA_APPS:
            pytest.skip("application clients non activée")
        from plane_plus.customers import services as customers
        from plane_plus.customers.models import CustomerRequest

        customer, _ = customers.upsert_customer(workspace, {"name": "Acme", "email_domains": ["acme.fr"]}, create_user)
        anon.post(public(form), valid_post(form))
        request = CustomerRequest.objects.get(customer=customer)
        assert request.intake_issue.source == "FORMS"


# --- E-mail ------------------------------------------------------------------------------------------


def make_mail(
    to, subject="Imprimante en panne", sender="Marie Durand <marie@acme.fr>", message_id=None, attachment=None
):
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to
    msg["Subject"] = subject
    msg["Message-ID"] = message_id or f"<{uuid4().hex}@acme.fr>"
    msg.set_content("Bonjour,\n\nL'imprimante du 2e étage ne répond plus.\n\nMarie")
    msg.add_alternative("<p>Bonjour,</p><p>L'imprimante <b>du 2e</b> ne répond plus.</p>", subtype="html")
    if attachment:
        msg.add_attachment(attachment[1], maintype="application", subtype="pdf", filename=attachment[0])
    return msg.as_bytes()


@pytest.fixture
def mailbox(monkeypatch, project, create_user):
    monkeypatch.setenv("PLANE_PLUS_INTAKE_EMAIL_ADDRESS", BASE)
    monkeypatch.setenv("PLANE_PLUS_INTAKE_IMAP_HOST", "imap.exemple.fr")
    monkeypatch.setenv("PLANE_PLUS_INTAKE_IMAP_USER", BASE)
    email_settings = services.email_settings_for(project, create_user)
    email_settings.is_enabled = True
    email_settings.save()
    return email_settings


class FakeIMAP:
    """Faux serveur IMAP en mémoire : messages {uid: octets}, drapeaux \\Seen."""

    def __init__(self, messages):
        self.messages = messages
        self.seen = set()
        self.calls = []

    def __call__(self, config):
        self.config = config
        return self

    def login(self, user, password):
        self.calls.append(("login", user))
        return "OK", [b"OK"]

    def select(self, folder):
        return ("OK", [b"1"]) if folder == "INBOX" else ("NO", [b"inconnu"])

    def uid(self, command, *args):
        if command == "SEARCH":
            unseen = [uid for uid in self.messages if uid not in self.seen]
            return "OK", [b" ".join(unseen)]
        if command == "FETCH":
            return "OK", [(args[0] + b" (BODY[] {1}", self.messages[args[0]]), b")"]
        if command == "STORE":
            self.seen.add(args[0])
            return "OK", []
        raise AssertionError(command)

    def logout(self):
        self.calls.append(("logout",))


@pytest.mark.unit
class TestEmail:
    def test_adresse_du_projet(self, mailbox):
        assert mailbox.tag.startswith("sup-")
        assert services.project_addresses(mailbox) == [f"demandes+{mailbox.tag}@exemple.fr"]

    def test_lecture_d_un_message(self):
        parsed = mail.parse_message(make_mail("Support <demandes+sup-1@exemple.fr>", attachment=("devis.pdf", b"%PDF")))
        assert parsed["sender_email"] == "marie@acme.fr" and parsed["sender_name"] == "Marie Durand"
        assert parsed["recipients"] == ["demandes+sup-1@exemple.fr"]
        assert "imprimante du 2e étage" in parsed["text"]
        assert parsed["attachments"] == [("devis.pdf", "application/pdf", b"%PDF")]

    def test_une_demande_par_message_sans_doublon(self, mailbox, monkeypatch):
        uploads = []
        monkeypatch.setattr(
            "plane.settings.storage.S3Storage.upload_file",
            lambda self, file_obj, object_name, content_type=None, extra_args=None: uploads.append(object_name) or True,
        )
        monkeypatch.setattr("plane.settings.storage.S3Storage.__init__", lambda self, request=None: None)
        raw = make_mail(
            f"demandes+{mailbox.tag}@exemple.fr", message_id="<m1@acme.fr>", attachment=("devis.pdf", b"%PDF-1.4")
        )
        [entry] = mail.process_message(raw)
        assert entry.status == "created" and entry.attachment_count == 1
        intake_issue = entry.intake_issue
        assert (intake_issue.source, intake_issue.source_email) == ("EMAIL", "marie@acme.fr")
        assert intake_issue.issue.name == "Imprimante en panne"
        assert "ne répond plus" in intake_issue.issue.description_html
        assert "Reçu par e-mail de Marie Durand" in intake_issue.issue.description_html
        asset = FileAsset.objects.get(issue=intake_issue.issue)
        assert (asset.entity_type, asset.attributes["name"], asset.is_uploaded) == (
            "ISSUE_ATTACHMENT",
            "devis.pdf",
            True,
        )
        assert uploads == [asset.asset.name]
        # même Message-ID relu : rien de plus
        assert mail.process_message(raw) == []
        assert IntakeIssue.objects.count() == 1

    def test_adresse_dediee(self, mailbox):
        mailbox.custom_address = "support@acme-services.fr"
        mailbox.save()
        [entry] = mail.process_message(make_mail("support@acme-services.fr"))
        assert entry.status == "created"

    def test_aucun_projet(self, mailbox):
        [entry] = mail.process_message(make_mail("quelquun@exemple.fr", message_id="<perdu@acme.fr>"))
        assert entry.status == "ignored" and entry.project is None
        assert mail.process_message(make_mail("quelquun@exemple.fr", message_id="<perdu@acme.fr>")) == []

    def test_intake_desactive(self, mailbox, project):
        Project.objects.filter(id=project.id).update(intake_view=False)
        [entry] = mail.process_message(make_mail(f"demandes+{mailbox.tag}@exemple.fr"))
        assert entry.status == "refused" and "désactivée" in entry.reason
        assert not IntakeIssue.objects.exists()

    def test_adresse_desactivee(self, mailbox):
        mailbox.is_enabled = False
        mailbox.save()
        [entry] = mail.process_message(make_mail(f"demandes+{mailbox.tag}@exemple.fr"))
        assert entry.status == "ignored"

    def test_releve_imap(self, mailbox):
        fake = FakeIMAP(
            {
                b"1": make_mail(f"demandes+{mailbox.tag}@exemple.fr", subject="Premier"),
                b"2": make_mail(f"demandes+{mailbox.tag}@exemple.fr", subject="Second"),
                b"3": make_mail("autre@exemple.fr"),
            }
        )
        summary = mail.poll_mailbox(connect=fake)
        assert summary == {"fetched": 3, "created": 2, "ignored": 1, "refused": 0, "errors": 0}
        assert fake.seen == {b"1", b"2", b"3"} and fake.calls[0] == ("login", BASE)
        assert sorted(IntakeIssue.objects.values_list("issue__name", flat=True)) == ["Premier", "Second"]
        assert mail.poll_mailbox(connect=fake)["fetched"] == 0

    def test_boite_non_configuree(self, monkeypatch, session_client, workspace, project):
        monkeypatch.delenv("PLANE_PLUS_INTAKE_IMAP_HOST", raising=False)
        with pytest.raises(mail.MailboxNotConfigured):
            mail.poll_mailbox()
        response = session_client.post(purl(workspace, project, "email/poll/"))
        assert response.status_code == 400 and "configurée" in response.json()["error"]

    def test_reglages_par_l_api(self, session_client, workspace, project, mailbox):
        url = purl(workspace, project, "email/")
        data = session_client.get(url).json()
        assert data["address"] == f"demandes+{mailbox.tag}@exemple.fr" and data["mailbox_configured"]
        updated = session_client.patch(url, {"custom_address": "Support@Acme-Services.fr"}, format="json").json()
        assert updated["addresses"] == [data["address"], "support@acme-services.fr"]
        refused = session_client.patch(url, {"custom_address": "pas une adresse"}, format="json")
        assert refused.status_code == 400
        mail.process_message(make_mail(data["address"]))
        assert session_client.get(url).json()["recent_messages"][0]["status_label"] == "Demande créée"

    def test_demandeur_d_une_tache(self, session_client, workspace, project, mailbox):
        [entry] = mail.process_message(make_mail(f"demandes+{mailbox.tag}@exemple.fr"))
        url = purl(workspace, project, f"issues/{entry.intake_issue.issue_id}/requester/")
        data = session_client.get(url).json()
        assert (data["source_label"], data["source_email"], data["requester_name"]) == (
            "E-mail",
            "marie@acme.fr",
            "Marie Durand",
        )


@pytest.mark.unit
def test_tache_planifiee_inscrite(db):
    from django_celery_beat.models import PeriodicTask

    register_periodic_task(sender=None)
    register_periodic_task(sender=None)
    task = PeriodicTask.objects.get(name=PERIODIC_TASK_NAME)
    assert task.task == "plane_plus.intake.tasks.poll_intake_mailbox" and task.crontab.minute == "*/2"


@pytest.mark.unit
def test_tache_sans_configuration_ne_fait_rien(db, monkeypatch):
    from plane_plus.intake.tasks import poll_intake_mailbox

    monkeypatch.delenv("PLANE_PLUS_INTAKE_IMAP_HOST", raising=False)
    assert poll_intake_mailbox() is None
    assert not IntakeEmailMessage.objects.exists()


@pytest.mark.unit
def test_donnees_de_demonstration(workspace, project, create_user):
    from plane_plus.intake import demo

    other = Project.objects.create(name="Site", identifier="WEB", workspace=workspace)
    for name in ("Tâche A", "Tâche B"):
        Issue.objects.create(name=name, project=project, workspace=workspace)
    ids = demo.run(create_user, workspace, [project, other])
    again = demo.run(create_user, workspace, [project, other])
    assert ids["intake_form_token"] == again["intake_form_token"]
    assert IntakeIssue.objects.filter(project=project).count() == 3
    if "plane_plus.customers" in settings.PLANE_EXTRA_APPS:
        from plane_plus.customers.models import Customer, CustomerRequest

        acme = Customer.objects.get(id=ids["customer_acme_id"])
        # demande du formulaire rattachée par domaine + demande saisie à la main
        assert set(CustomerRequest.objects.filter(customer=acme).values_list("name", flat=True)) == {
            "La synchronisation des commandes échoue",
            "Tableau de bord des ventes",
        }
        assert CustomerRequest.objects.get(customer_id=ids["customer_tipain_id"]).intake_issue.source == "EMAIL"
        assert ids["customer_issue_identifier"] == "SUP-1"
    first = IntakeIssue.objects.get(project=project, issue__name="La synchronisation des commandes échoue")
    assert [f["value"] for f in first.extra["fields"]] == ["4.2.0", "Android"]
