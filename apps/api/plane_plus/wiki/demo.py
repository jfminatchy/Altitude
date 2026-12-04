# SPDX-License-Identifier: AGPL-3.0-only
"""Données de démonstration du lot 6 (appelées par plane_plus.seed_demo).

    from plane_plus.wiki.demo import run
    ids = run(user, workspace, projects)

Crée (sans doublon si on relance) une seconde personne, deux collections, une arborescence de
pages du wiki, une page privée partagée, et une page de projet avec une sous-page.
Renvoie les identifiants utiles au scénario de captures (docs/plane-plus/scenarios/lot-6.py).
"""

from plane.db.models import Page, ProjectMember, User, WorkspaceMember

from . import services
from .models import EDIT, PRIVATE, PUBLIC, VIEW, WikiCollection

COLLEAGUE_EMAIL = "camille@plane-plus.local"


def _html(*paragraphs):
    return "".join(f"<p>{p}</p>" for p in paragraphs)


def _colleague(workspace, projects):
    user, created = User.objects.get_or_create(
        email=COLLEAGUE_EMAIL,
        defaults={"username": "camille", "first_name": "Camille", "last_name": "Martin", "display_name": "camille"},
    )
    if created:
        user.set_password("DemoPlanePlus2026!")
        user.save()
    WorkspaceMember.objects.get_or_create(workspace=workspace, member=user, defaults={"role": 15})
    for project in projects:
        ProjectMember.objects.get_or_create(project=project, member=user, defaults={"role": 15, "is_active": True})
    return user


def _collection(user, workspace, name, access):
    existing = WikiCollection.objects.filter(workspace=workspace, name=name).first()
    return existing or services.create_collection(user, workspace, {"name": name, "access": access})


def _page(user, workspace, name, project=None, **data):
    query = Page.objects.filter(workspace=workspace, name=name)
    query = query.filter(project_pages__project=project) if project else query.filter(is_global=True)
    return query.first() or services.create_page(user, workspace, {"name": name, **data}, project=project)


def run(user, workspace, projects):
    colleague = _colleague(workspace, projects)

    procedures = _collection(user, workspace, "Procédures", PUBLIC)
    direction = _collection(user, workspace, "Direction", PRIVATE)
    services.add_collection_member(user, direction, colleague.id, VIEW)

    home = _page(
        user,
        workspace,
        "Accueil de l'équipe",
        collection_id=procedures.id,
        description_html=_html(
            "Bienvenue dans le wiki de l'équipe. Les procédures sont rangées par thème dans les sous-pages.",
            "Une question ? Ajoutez-la en bas de la page concernée.",
        ),
    )
    onboarding = _page(
        user,
        workspace,
        "Arrivée d'un nouveau collaborateur",
        parent_id=home.id,
        description_html=_html("Comptes à créer, matériel à préparer, personnes à rencontrer la première semaine."),
    )
    checklist = _page(
        user,
        workspace,
        "Checklist du premier jour",
        parent_id=onboarding.id,
        description_html=_html("Badge, poste de travail, accès à Plane, présentation à l'équipe."),
    )
    _page(
        user,
        workspace,
        "Astreinte et incidents",
        parent_id=home.id,
        description_html=_html("Qui appeler, comment ouvrir un incident, où noter le compte rendu."),
    )
    budget = _page(
        user,
        workspace,
        "Budget 2027",
        collection_id=direction.id,
        description_html=_html("Hypothèses de chiffre d'affaires et enveloppes par équipe."),
    )
    glossary = _page(
        user,
        workspace,
        "Glossaire",
        description_html=_html("Les termes et sigles employés dans l'entreprise, par ordre alphabétique."),
    )
    private_notes = _page(
        user,
        workspace,
        "Notes de réunion client",
        access=Page.PRIVATE_ACCESS,
        description_html=_html("Points d'attention avant le comité de pilotage du mois prochain."),
    )
    services.share_page(user, private_notes, colleague.id, EDIT)

    ids = {
        "colleague_email": COLLEAGUE_EMAIL,
        "collection_procedures": str(procedures.id),
        "collection_direction": str(direction.id),
        "wiki_home": str(home.id),
        "wiki_onboarding": str(onboarding.id),
        "wiki_checklist": str(checklist.id),
        "wiki_budget": str(budget.id),
        "wiki_glossary": str(glossary.id),
        "wiki_shared": str(private_notes.id),
    }

    if projects:
        project = projects[0]
        specs = _page(
            user,
            workspace,
            "Spécifications",
            project=project,
            description_html=_html("Vue d'ensemble des spécifications ; le détail est dans les sous-pages."),
        )
        auth = _page(
            user,
            workspace,
            "API d'authentification",
            project=project,
            parent_id=specs.id,
            description_html=_html("Jetons, durée de session, renouvellement."),
        )
        retro = _page(
            user,
            workspace,
            "Rétrospective du sprint 12",
            project=project,
            access=Page.PRIVATE_ACCESS,
            description_html=_html("Ce qui a bien marché, ce qui est à améliorer, actions décidées."),
        )
        services.share_page(user, retro, colleague.id, VIEW)
        ids.update(
            {
                "project_id": str(project.id),
                "project_specs": str(specs.id),
                "project_auth": str(auth.id),
                "project_retro": str(retro.id),
            }
        )
    return ids
