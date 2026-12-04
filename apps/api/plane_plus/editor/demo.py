# SPDX-License-Identifier: AGPL-3.0-only
"""Données de démonstration du lot 7 (appelées par plane_plus.seed_demo, après plane_plus.wiki).

    from plane_plus.editor.demo import run
    ids = run(user, workspace, projects)

Crée (sans doublon si on relance) :
- dans le premier projet, la page « Plan de livraison » avec trois blocs « tâche » et un historique de
  quatre versions (deux auteurs), dont on peut comparer et restaurer la plus ancienne ;
- dans le wiki, la page « Architecture du service » avec un diagramme Draw.io ;
- un lien posé à la main entre la première tâche et la page du wiki (chemin du SDK).
Renvoie les identifiants utiles au scénario de captures (docs/plane-plus/scenarios/lot-7.py).
"""

import logging
from datetime import timedelta

from django.utils import timezone

from plane.db.models import Issue, Page, PageVersion, State, User
from plane_plus.wiki import services as wiki

from . import services
from .models import MANUAL, PageDiagram, PageWorkItemLink

logger = logging.getLogger("plane.plus.editor")

COLLEAGUE_EMAIL = "camille@plane-plus.local"

ISSUE_NAMES = ["Écran de connexion", "Export des factures en PDF", "Notifications par e-mail"]

DIAGRAM_XML = (
    '<mxfile host="plane-plus"><diagram name="Architecture" id="demo"><mxGraphModel><root>'
    '<mxCell id="0"/><mxCell id="1" parent="0"/>'
    '<mxCell id="web" value="Application web" style="rounded=1;whiteSpace=wrap;" vertex="1" parent="1">'
    '<mxGeometry x="20" y="40" width="140" height="60" as="geometry"/></mxCell>'
    '<mxCell id="api" value="API" style="rounded=1;whiteSpace=wrap;" vertex="1" parent="1">'
    '<mxGeometry x="220" y="40" width="140" height="60" as="geometry"/></mxCell>'
    '<mxCell id="db" value="Base de données" style="shape=cylinder3;whiteSpace=wrap;" vertex="1" parent="1">'
    '<mxGeometry x="420" y="30" width="120" height="80" as="geometry"/></mxCell>'
    '<mxCell id="e1" edge="1" parent="1" source="web" target="api"><mxGeometry relative="1" as="geometry"/></mxCell>'
    '<mxCell id="e2" edge="1" parent="1" source="api" target="db"><mxGeometry relative="1" as="geometry"/></mxCell>'
    "</root></mxGraphModel></diagram></mxfile>"
)

DIAGRAM_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="560" height="140" viewBox="0 0 560 140" '
    'font-family="Helvetica, Arial, sans-serif" font-size="14">'
    '<defs><marker id="a" markerWidth="10" markerHeight="10" refX="9" refY="5" orient="auto">'
    '<path d="M0,0 L10,5 L0,10 z" fill="#444"/></marker></defs>'
    '<rect x="20" y="40" width="140" height="60" rx="9" fill="#dae8fc" stroke="#6c8ebf"/>'
    '<text x="90" y="75" text-anchor="middle">Application web</text>'
    '<rect x="220" y="40" width="140" height="60" rx="9" fill="#d5e8d4" stroke="#82b366"/>'
    '<text x="290" y="75" text-anchor="middle">API</text>'
    '<ellipse cx="480" cy="40" rx="60" ry="10" fill="#fff2cc" stroke="#d6b656"/>'
    '<path d="M420,40 L420,100 A60,10 0 0 0 540,100 L540,40" fill="#fff2cc" stroke="#d6b656"/>'
    '<text x="480" y="80" text-anchor="middle">Base de données</text>'
    '<line x1="160" y1="70" x2="218" y2="70" stroke="#444" marker-end="url(#a)"/>'
    '<line x1="360" y1="70" x2="418" y2="70" stroke="#444" marker-end="url(#a)"/>'
    "</svg>"
)


def _issues(project, user):
    issues = []
    state = State.objects.filter(project=project).first()
    for name in ISSUE_NAMES:
        issue = Issue.issue_objects.filter(project=project, name=name).first()
        if issue is None:
            issue = Issue.objects.create(
                name=name, project=project, workspace=project.workspace, state=state, created_by=user, priority="high"
            )
        issues.append(issue)
    return issues


def _embed(issue):
    return (
        f'<issue-embed-component id="demo-{issue.id}" entity_identifier="{issue.id}" '
        f'project_identifier="{issue.project_id}" workspace_identifier="{issue.workspace.slug}" '
        'entity_name="issue"></issue-embed-component>'
    )


def _page(user, workspace, name, project=None):
    query = Page.objects.filter(workspace=workspace, name=name)
    query = query.filter(project_pages__project=project) if project else query.filter(is_global=True)
    return query.first() or wiki.create_page(user, workspace, {"name": name}, project=project)


def _history(page, steps):
    """Versions datées dans le passé (auteur, il y a N heures, contenu) ; la dernière est le contenu actuel."""
    if PageVersion.objects.filter(page=page).exists():
        return list(PageVersion.objects.filter(page=page).order_by("last_saved_at"))
    versions = []
    for owner, hours_ago, html in steps:
        versions.append(
            PageVersion.objects.create(
                page=page,
                workspace_id=page.workspace_id,
                owned_by=owner,
                last_saved_at=timezone.now() - timedelta(hours=hours_ago),
                description_html=html,
            )
        )
    page.description_html = steps[-1][2]
    page.description_binary = None  # le serveur temps réel reconstruit le document depuis le HTML
    page.save()
    return versions


def run(user, workspace, projects):
    project = projects[0]
    colleague = User.objects.filter(email=COLLEAGUE_EMAIL).first() or user
    issues = _issues(project, user)
    blocks = "".join(_embed(i) for i in issues)

    plan = _page(user, workspace, "Plan de livraison", project=project)
    intro = "<h2>Objectif</h2><p>Livrer la version 2.0 du portail client avant la fin du trimestre.</p>"
    versions = _history(
        plan,
        [
            (user, 50, intro + "<h2>Lots</h2><p>Lot 1 : connexion. Lot 2 : factures.</p>"),
            (colleague, 30, intro + "<h2>Lots</h2><p>Lot 1 : connexion et profil. Lot 2 : factures.</p>"),
            (
                user,
                6,
                intro + "<h2>Lots</h2><p>Lot 1 : connexion et profil. Lot 2 : factures et relances.</p>"
                "<h2>Tâches suivies</h2>" + blocks,
            ),
            (
                colleague,
                1,
                intro.replace("avant la fin du trimestre", "le 15 mars")
                + "<h2>Lots</h2><p>Lot 1 : connexion et profil. Lot 2 : factures et relances.</p>"
                "<h2>Tâches suivies</h2>" + blocks + "<p>Point d'étape chaque lundi avec le client.</p>",
            ),
        ],
    )
    services.sync_embedded_links(plan)

    architecture = _page(user, workspace, "Architecture du service")
    diagram = PageDiagram.objects.filter(page=architecture).first()
    if diagram is None:
        try:
            diagram = services.create_diagram(
                user, architecture, {"xml": DIAGRAM_XML, "svg": DIAGRAM_SVG, "title": "Architecture"}
            )
        except services.EditorError as exc:  # stockage indisponible : la démo continue sans diagramme
            logger.warning("Démo du lot 7 : diagramme non créé (%s)", exc)
    if diagram is not None and str(diagram.id) not in architecture.description_html:
        architecture.description_html = (
            "<p>Vue d'ensemble des composants du portail client.</p>"
            f'<drawio-component id="demo-diagram" diagram_id="{diagram.id}" title="Architecture"></drawio-component>'
            "<p>L'API est la seule à accéder à la base de données.</p>"
        )
        architecture.description_binary = None
        architecture.save()

    PageWorkItemLink.objects.get_or_create(
        page=architecture,
        issue=issues[0],
        source=MANUAL,
        defaults={"workspace": workspace, "project": project, "created_by": user},
    )

    return {
        "project_id": str(project.id),
        "page_plan": str(plan.id),
        "page_architecture": str(architecture.id),
        "version_oldest": str(versions[0].id),
        "version_previous": str(versions[-2].id),
        "diagram_id": str(diagram.id) if diagram else None,
        "issue_id": str(issues[0].id),
        "issue_key": f"{project.identifier}-{issues[0].sequence_id}",
        "issue_search": issues[2].name.split()[0],
    }
