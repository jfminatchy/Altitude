# SPDX-License-Identifier: AGPL-3.0-only
"""Données de démonstration du lot 9 (appelé par seed_demo, jamais en production).

    from plane_plus.intake.demo import run
    ids = run(user, workspace, projects)

Projet principal (projects[0]) : Intake activé, formulaire public « Signaler un problème » avec deux
champs libres, adresse e-mail activée, et quatre demandes entrantes (deux par le formulaire, une par
e-mail, une saisie dans Plane). Si plane_plus.customers est activé : trois clients avec contact,
domaines et propriétés (offre, licences, renouvellement) ; les demandes venant de leurs domaines leur
sont rattachées automatiquement, et deux tâches du projet sont liées au premier. Idempotent.
"""

from datetime import date, timedelta

from django.apps import apps

from plane.db.models import Intake, IntakeIssue, Issue

from . import services
from .models import IntakeEmailMessage, IntakeForm

FORM_NAME = "Signaler un problème"

REQUESTS = [
    # (titre, source, e-mail, nom, priorité, description, champs du formulaire)
    (
        "La synchronisation des commandes échoue",
        "FORMS",
        "jean.martin@acme-industrie.fr",
        "Jean Martin",
        "high",
        "Depuis la mise à jour de lundi, les commandes saisies hors ligne ne remontent plus.",
        {"Version de l'application": "4.2.0", "Appareil": "Android"},
    ),
    (
        "Proposer l'export des factures en PDF",
        "FORMS",
        "lea.k@gmail.com",
        "Léa K.",
        "low",
        "Ce serait pratique pour ma comptabilité.",
        {"Version de l'application": "4.2.0", "Appareil": "iPhone"},
    ),
    (
        "Commande du matin non reçue",
        "EMAIL",
        "contact@tipain.gp",
        "Boulangerie Ti Pain",
        "medium",
        "Bonjour,\n\nNotre commande de 6 h n'apparaît pas dans l'application.\n\nMerci, Ti Pain",
        None,
    ),
]

CUSTOMERS = [
    {
        "name": "Acme Industrie",
        "contact_name": "Jean Martin",
        "email": "contact@acme-industrie.fr",
        "phone": "0590 12 34 56",
        "website_url": "https://www.acme-industrie.fr",
        "domain": "Industrie",
        "employees": 120,
        "stage": "closed_won",
        "contract_status": "active",
        "revenue": "12 M€",
        "email_domains": ["acme-industrie.fr"],
        "description_html": "<p>Client historique. Rendez-vous trimestriel avec la direction des achats.</p>",
    },
    {
        "name": "Boulangerie Ti Pain",
        "contact_name": "Marie-Line Pierre",
        "email": "contact@tipain.gp",
        "phone": "0590 98 76 54",
        "domain": "Commerce",
        "employees": 8,
        "stage": "closed_won",
        "contract_status": "signed",
        "email_domains": ["tipain.gp"],
        "description_html": "<p>Utilise l'application pour les commandes des restaurants du bourg.</p>",
    },
    {
        "name": "Mairie de Basse-Terre",
        "contact_name": "Service informatique",
        "email": "dsi@ville-basseterre.fr",
        "phone": "0590 81 00 00",
        "domain": "Collectivité",
        "stage": "contract_negotiation",
        "contract_status": "pre_contract",
        "email_domains": ["ville-basseterre.fr"],
        "description_html": "<p>Appel d'offres en cours pour 2027.</p>",
    },
]


def _form(project, user):
    form = IntakeForm.objects.filter(project=project, name=FORM_NAME).first()
    if form:
        return form
    return services.create_form(
        project,
        {
            "name": FORM_NAME,
            "description": "Un bogue, une idée ? Décrivez-le : l'équipe de l'application mobile vous répond sous 48 h.",
            "fields": [
                {"label": "Version de l'application", "type": "text"},
                {"label": "Appareil", "type": "select", "options": ["Android", "iPhone", "Tablette"]},
            ],
            "success_message": "Merci ! Votre demande est enregistrée ; vous recevrez une réponse par e-mail.",
        },
        user,
    )


def _customers(workspace, user):
    from plane_plus.customers import services as customers
    from plane_plus.customers.models import CustomerProperty

    found = {}
    for data in CUSTOMERS:
        found[data["name"]], _ = customers.upsert_customer(workspace, data, user)
    props = {p.display_name: p for p in CustomerProperty.objects.filter(workspace=workspace)}
    if "Offre" not in props:
        props["Offre"] = customers.create_property(
            workspace,
            {
                "display_name": "Offre",
                "property_type": "OPTION",
                "options": [{"name": "Essentiel"}, {"name": "Pro"}, {"name": "Entreprise"}],
            },
            user,
        )
    if "Licences" not in props:
        props["Licences"] = customers.create_property(
            workspace, {"display_name": "Licences", "property_type": "DECIMAL"}, user
        )
    if "Renouvellement" not in props:
        props["Renouvellement"] = customers.create_property(
            workspace,
            {
                "display_name": "Renouvellement",
                "property_type": "DATETIME",
                "settings": {"display_format": "dd/MM/yyyy"},
            },
            user,
        )
    options = {o.name: str(o.id) for o in props["Offre"].options.all()}
    renewal = (date.today() + timedelta(days=75)).isoformat()
    for name, offer, licences in (("Acme Industrie", "Entreprise", "45"), ("Boulangerie Ti Pain", "Essentiel", "3")):
        customers.set_values(
            found[name],
            {
                str(props["Offre"].id): [options[offer]],
                str(props["Licences"].id): [licences],
                str(props["Renouvellement"].id): [renewal],
            },
            user,
        )
    return found


def _requests(project, form):
    created = []
    for title, source, email, name, priority, text, values in REQUESTS:
        existing = IntakeIssue.objects.filter(project=project, issue__name=title).first()
        if existing:
            created.append(existing)
            continue
        if source == "FORMS":
            # valeurs des champs par libellé -> par clé (la clé est dérivée du libellé à la création)
            values = {f["key"]: values.get(f["label"], "") for f in form.fields}
            cleaned = {"description": text, "name": name, "email": email, "fields": values}
            intake_issue = services.create_intake_request(
                project,
                name=title,
                description_html=services.submission_html(form, cleaned),
                priority=priority,
                source="FORMS",
                source_email=email,
                extra={
                    "plus_form_id": str(form.id),
                    "plus_form_name": form.name,
                    "requester_name": name,
                    "fields": [
                        {"key": f["key"], "label": f["label"], "value": values.get(f["key"], "")} for f in form.fields
                    ],
                },
            )
            IntakeForm.objects.filter(id=form.id).update(submission_count=form.submission_count + 1)
        else:
            intake_issue = services.create_intake_request(
                project,
                name=title,
                description_html=services.text_to_html(text) + services.text_to_html(f"Reçu par e-mail de {email}"),
                priority=priority,
                source="EMAIL",
                source_email=email,
                extra={"requester_name": name, "message_id": f"<demo-{project.id}@tipain.gp>"},
            )
            IntakeEmailMessage.objects.get_or_create(
                message_id=f"<demo-{project.id}@tipain.gp>",
                project=project,
                defaults={
                    "workspace_id": project.workspace_id,
                    "sender": email,
                    "subject": title,
                    "status": IntakeEmailMessage.CREATED,
                    "intake_issue": intake_issue,
                },
            )
        created.append(intake_issue)
    return created


def run(user, workspace, projects):
    main = projects[0]
    if not main.intake_view:
        main.intake_view = True
        main.save(update_fields=["intake_view"])
    if not Intake.objects.filter(project=main).exists():
        Intake.objects.create(name=f"{main.name} Intake", project=main, is_default=True)

    form = _form(main, user)
    email_settings = services.email_settings_for(main, user)
    if not email_settings.is_enabled:
        email_settings.is_enabled = True
        email_settings.save(update_fields=["is_enabled"])

    has_customers = apps.is_installed("plane_plus.customers")
    customers = _customers(workspace, user) if has_customers else {}
    intake_issues = _requests(main, form)

    ids = {
        "intake_workspace_slug": workspace.slug,
        "intake_project_id": str(main.id),
        "intake_project_identifier": main.identifier,
        "intake_form_id": str(form.id),
        "intake_form_token": form.token,
        "intake_form_path": f"/api/plus/intake/public/forms/{form.token}/",
        "intake_email_tag": email_settings.tag,
        "intake_issue_ids": [str(i.issue_id) for i in intake_issues],
        "intake_request_title": REQUESTS[0][0],
    }
    if has_customers:
        from plane_plus.customers import services as customer_services

        acme = customers["Acme Industrie"]
        tasks = list(
            Issue.issue_objects.filter(project=main).exclude(issue_intake__isnull=False).order_by("sequence_id")[:2]
        )
        if tasks:
            customer_services.link_work_items(acme, [str(t.id) for t in tasks], user)
        if not acme.requests.filter(name="Tableau de bord des ventes").exists():
            customer_services.create_request(
                acme,
                {
                    "name": "Tableau de bord des ventes",
                    "description_html": "<p>Demandé lors du comité de novembre.</p>",
                    "work_item_ids": [str(tasks[0].id)] if tasks else [],
                },
                user,
            )
        ids.update(
            {
                "customer_acme_id": str(acme.id),
                "customer_tipain_id": str(customers["Boulangerie Ti Pain"].id),
                "customer_mairie_id": str(customers["Mairie de Basse-Terre"].id),
                "customer_issue_identifier": f"{main.identifier}-{tasks[0].sequence_id}" if tasks else None,
            }
        )
    return ids
