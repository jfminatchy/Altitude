# SPDX-License-Identifier: AGPL-3.0-only
"""Données de démonstration du lot 8 (appelées par plane_plus.seed_demo).

    from plane_plus.pagesearch.demo import run
    ids = run(user, workspace, projects)

S'appuie sur la démo du wiki (lot 6, relancée sans doublon) et ajoute : une procédure riche en
contenu (titres, liste, tableau, code) pour la recherche et l'export, une page de projet qui en
parle, un mois de consultations par trois personnes, des versions (contributeurs), et une page
oubliée depuis quatre mois (page orpheline). Relançable : rien n'est créé deux fois.
"""

from datetime import timedelta

from django.utils import timezone

from plane.db.models import Page, PageVersion, User

from plane_plus.wiki import services as wiki_services
from plane_plus.wiki.demo import run as wiki_demo

from .indexing import reindex_all
from .models import PageView
from .services import user_today

BACKUP_HTML = (
    "<h2>Quand sauvegarder</h2>"
    "<p>Les serveurs de production sont sauvegardés <strong>chaque nuit à 2 h</strong>. "
    "Une sauvegarde manuelle est obligatoire avant toute mise à jour de PHP ou de la base de données.</p>"
    "<h2>Étapes</h2>"
    "<ol><li><p>Prévenir l'équipe d'astreinte dans le canal #exploitation.</p></li>"
    "<li><p>Lancer la sauvegarde complète :</p></li>"
    "<li><p>Vérifier la taille de l'archive et la copier sur le stockage externe.</p></li></ol>"
    '<pre><code class="language-bash">./sauvegarde.sh --complete --destination /mnt/externe</code></pre>'
    "<h2>Rétention</h2>"
    "<table><tbody><tr><th><p>Type</p></th><th><p>Durée</p></th></tr>"
    "<tr><td><p>Quotidienne</p></td><td><p>14 jours</p></td></tr>"
    "<tr><td><p>Mensuelle</p></td><td><p>12 mois</p></td></tr></tbody></table>"
    "<blockquote><p>Une sauvegarde qui n'a jamais été restaurée n'est pas une sauvegarde : "
    "testez la restauration une fois par trimestre.</p></blockquote>"
    '<ul data-type="taskList"><li data-type="taskItem" data-checked="true"><p>Sauvegarde de novembre testée</p></li>'
    '<li data-type="taskItem" data-checked="false"><p>Sauvegarde de décembre à tester</p></li></ul>'
)


def _page(user, workspace, name, project=None, **data):
    query = Page.objects.filter(workspace=workspace, name=name)
    query = query.filter(project_pages__project=project) if project else query.filter(is_global=True)
    return query.first() or wiki_services.create_page(user, workspace, {"name": name, **data}, project=project)


def _views(page, user, days_ago, now, today):
    """Consultations de `user` sur `page` aux jours donnés (relançable : get_or_create)."""
    for days in days_ago:
        moment = now - timedelta(days=days, hours=days % 5)
        PageView.objects.get_or_create(
            page=page,
            user=user,
            date=today - timedelta(days=days),
            defaults={"workspace_id": page.workspace_id, "viewed_at": moment, "last_viewed_at": moment},
        )


def _versions(page, user, count, now, start_days):
    existing = PageVersion.objects.filter(page=page, owned_by=user).count()
    for i in range(existing, count):
        PageVersion.objects.create(
            page=page,
            workspace_id=page.workspace_id,
            owned_by=user,
            last_saved_at=now - timedelta(days=start_days - 3 * i),
            description_html=page.description_html,
            description_stripped=page.description_stripped,
        )


def run(user, workspace, projects):
    wiki_ids = wiki_demo(user, workspace, projects)
    camille = User.objects.get(email=wiki_ids["colleague_email"])
    awa = User.objects.filter(email="awa@plane-plus.local").first()

    incidents = Page.objects.get(workspace=workspace, name="Astreinte et incidents", is_global=True)
    backup = _page(
        user,
        workspace,
        "Procédure de sauvegarde des serveurs",
        parent_id=incidents.id,
        description_html=BACKUP_HTML,
    )
    old = _page(
        user,
        workspace,
        "Ancienne procédure de déploiement",
        description_html="<p>Déploiement par FTP, remplacé par l'intégration continue en 2025. "
        "Conservée pour mémoire.</p>",
    )
    ids = {
        "search_query": "sauvegarde",
        "search_query_unaccented": "procedure deploiement",
        "page_backup": str(backup.id),
        "page_incidents": str(incidents.id),
        "page_home": wiki_ids["wiki_home"],
        "page_old": str(old.id),
        "collection_procedures": wiki_ids["collection_procedures"],
    }
    if projects:
        project = projects[0]
        plan = _page(
            user,
            workspace,
            "Plan de tests de la version 2.0",
            project=project,
            description_html="<p>Avant la mise en production : vérifier la <strong>sauvegarde</strong> de la base, "
            "puis dérouler les scénarios de paiement et de connexion.</p>",
        )
        ids.update({"project_id": str(project.id), "page_project_plan": str(plan.id)})

    now = timezone.now()
    today = user_today(user)
    home = Page.objects.get(pk=wiki_ids["wiki_home"])
    checklist = Page.objects.get(pk=wiki_ids["wiki_checklist"])
    glossary = Page.objects.get(pk=wiki_ids["wiki_glossary"])
    readers = [user, camille] + ([awa] if awa else [])
    # Accueil : lu presque tous les jours ; la procédure : régulièrement ; le glossaire : parfois.
    for index, reader in enumerate(readers):
        _views(home, reader, [d for d in range(30) if (d + index) % 3 != 0], now, today)
        _views(backup, reader, [d for d in range(30) if (d + index) % 4 == 0], now, today)
        _views(checklist, reader, [d for d in range(0, 30, 6 + index)], now, today)
    _views(glossary, camille, [2, 9, 23], now, today)
    if projects:
        _views(Page.objects.get(pk=ids["page_project_plan"]), user, [0, 1, 5], now, today)
    # Page orpheline : dernière consultation il y a quatre mois.
    _views(old, user, [120], now, today)
    Page.objects.filter(pk=old.pk).update(created_at=now - timedelta(days=200))

    _versions(backup, user, 3, now, 20)
    _versions(backup, camille, 2, now, 8)

    reindex_all(workspace.id)
    return ids
