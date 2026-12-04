# SPDX-License-Identifier: AGPL-3.0-only
"""Données de démonstration du lot 12 (appelées par plane_plus.seed_demo, après plane_plus.wiki).

    from plane_plus.pagedb.demo import run
    ids = run(user, workspace, projects)

Crée (sans doublon si on relance) :
- dans le premier projet, la page « Suivi des livrables » avec la base « Livrables » : une colonne de
  chaque type (texte, sélection, personne, date, nombre, case à cocher, tâche, URL, multi-sélection),
  six lignes, triée par échéance ;
- dans le wiki, la page « Veille fournisseurs » avec la base « Fournisseurs » affichée en colonnes
  (groupées par « Statut »).
Renvoie les identifiants utiles au scénario de captures (docs/plane-plus/scenarios/lot-12.py).
"""

from datetime import timedelta

from django.utils import timezone

from plane.db.models import Issue, Page, State, User
from plane_plus.wiki import services as wiki

from . import services
from .models import PageDatabase

COLLEAGUE_EMAIL = "camille@plane-plus.local"
ISSUE_NAMES = ["Maquettes du portail", "Recette de l'export comptable"]


def _page(user, workspace, name, project=None):
    query = Page.objects.filter(workspace=workspace, name=name)
    query = query.filter(project_pages__project=project) if project else query.filter(is_global=True)
    return query.first() or wiki.create_page(user, workspace, {"name": name}, project=project)


def _issues(project, user):
    state = State.objects.filter(project=project).first()
    issues = []
    for name in ISSUE_NAMES:
        issue = Issue.issue_objects.filter(project=project, name=name).first() or Issue.objects.create(
            name=name, project=project, workspace=project.workspace, state=state, created_by=user, priority="medium"
        )
        issues.append(issue)
    return issues


def _block(database):
    return f'<database-component id="demo-db-{database.id}" database_id="{database.id}"></database-component>'


def _put_in_page(page, before, database, after):
    if str(database.id) not in (page.description_html or ""):
        page.description_html = before + _block(database) + after
        page.description_binary = None  # le serveur temps réel reconstruit le document depuis le HTML
        page.save()


def _deliverables(user, colleague, workspace, project):
    page = _page(user, workspace, "Suivi des livrables", project=project)
    database = PageDatabase.objects.filter(page=page, name="Livrables").first()
    if database is None:
        issues = _issues(project, user)
        day = timezone.localdate()
        key = f"{project.identifier}-"
        database = services.create_database(
            user,
            page,
            {
                "name": "Livrables",
                "columns": [
                    {"name": "Livrable", "type": "text"},
                    {
                        "name": "État",
                        "type": "select",
                        "options": [
                            {"label": "À faire", "color": "#64748b"},
                            {"label": "En cours", "color": "#3b82f6"},
                            {"label": "En recette", "color": "#f59e0b"},
                            {"label": "Livré", "color": "#22c55e"},
                        ],
                    },
                    {"name": "Responsable", "type": "person"},
                    {"name": "Échéance", "type": "date"},
                    {"name": "Charge (j)", "type": "number"},
                    {"name": "Validé client", "type": "checkbox"},
                    {"name": "Tâche", "type": "work_item"},
                    {"name": "Lien", "type": "url"},
                    {"name": "Étiquettes", "type": "multi_select", "options": ["Front", "API", "Données", "Recette"]},
                ],
                "rows": [
                    {
                        "Livrable": "Maquettes validées",
                        "État": "Livré",
                        "Responsable": colleague.email,
                        "Échéance": (day - timedelta(days=12)).isoformat(),
                        "Charge (j)": 4,
                        "Validé client": True,
                        "Tâche": f"{key}{issues[0].sequence_id}",
                        "Lien": "https://www.figma.com/",
                        "Étiquettes": ["Front"],
                    },
                    {
                        "Livrable": "API de facturation",
                        "État": "En cours",
                        "Responsable": user.email,
                        "Échéance": (day + timedelta(days=9)).isoformat(),
                        "Charge (j)": 12.5,
                        "Étiquettes": ["API", "Données"],
                    },
                    {
                        "Livrable": "Export comptable",
                        "État": "En recette",
                        "Responsable": colleague.email,
                        "Échéance": (day + timedelta(days=3)).isoformat(),
                        "Charge (j)": 6,
                        "Tâche": f"{key}{issues[1].sequence_id}",
                        "Étiquettes": ["Données", "Recette"],
                    },
                    {
                        "Livrable": "Guide utilisateur",
                        "État": "À faire",
                        "Échéance": (day + timedelta(days=30)).isoformat(),
                        "Charge (j)": 3,
                        "Lien": "https://docs.exemple.fr/guide",
                    },
                    {
                        "Livrable": "Formation des équipes",
                        "État": "À faire",
                        "Responsable": user.email,
                        "Échéance": (day + timedelta(days=21)).isoformat(),
                        "Charge (j)": 2,
                    },
                    {
                        "Livrable": "Mise en production",
                        "État": "À faire",
                        "Charge (j)": 1,
                        "Étiquettes": ["Front", "API"],
                    },
                ],
                "view": {"sorts": [{"column": "Échéance", "direction": "asc"}]},
            },
        )
    _put_in_page(
        page,
        "<h2>Livrables du projet</h2><p>Suivi partagé avec le client : une ligne par livrable.</p>",
        database,
        "<p>Mise à jour chaque vendredi après le point d'avancement.</p>",
    )
    return page, database


def _suppliers(user, colleague, workspace):
    page = _page(user, workspace, "Veille fournisseurs")
    database = PageDatabase.objects.filter(page=page, name="Fournisseurs").first()
    if database is None:
        database = services.create_database(
            user,
            page,
            {
                "name": "Fournisseurs",
                "columns": [
                    {"name": "Fournisseur", "type": "text"},
                    {
                        "name": "Statut",
                        "type": "select",
                        "options": [
                            {"label": "À contacter", "color": "#64748b"},
                            {"label": "Devis demandé", "color": "#f59e0b"},
                            {"label": "Retenu", "color": "#22c55e"},
                            {"label": "Écarté", "color": "#ef4444"},
                        ],
                    },
                    {"name": "Suivi par", "type": "person"},
                    {"name": "Budget (€)", "type": "number"},
                    {"name": "Site", "type": "url"},
                ],
                "rows": [
                    {
                        "Fournisseur": "Hébergeur Caraïbes",
                        "Statut": "Retenu",
                        "Suivi par": user.email,
                        "Budget (€)": 4800,
                    },
                    {
                        "Fournisseur": "Atelier Design",
                        "Statut": "Devis demandé",
                        "Suivi par": colleague.email,
                        "Budget (€)": 7200,
                        "Site": "https://atelier.exemple.fr",
                    },
                    {"Fournisseur": "Traductions Express", "Statut": "Devis demandé", "Budget (€)": 1500},
                    {"Fournisseur": "Cloud Nord", "Statut": "Écarté", "Suivi par": user.email, "Budget (€)": 9900},
                    {"Fournisseur": "Studio Vidéo Sud", "Statut": "À contacter"},
                ],
                "view": {"layout": "board", "group_by": "Statut"},
            },
        )
    _put_in_page(
        page,
        "<p>Prestataires consultés pour le portail client.</p>",
        database,
        "<p>Un fournisseur retenu passe en commande dans la semaine.</p>",
    )
    return page, database


def run(user, workspace, projects):
    project = projects[0]
    colleague = User.objects.filter(email=COLLEAGUE_EMAIL).first() or user
    page, deliverables = _deliverables(user, colleague, workspace, project)
    wiki_page, suppliers = _suppliers(user, colleague, workspace)
    return {
        "project_id": str(project.id),
        "page_deliverables": str(page.id),
        "database_deliverables": str(deliverables.id),
        "page_suppliers": str(wiki_page.id),
        "database_suppliers": str(suppliers.id),
    }
