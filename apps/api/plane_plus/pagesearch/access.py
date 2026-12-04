# SPDX-License-Identifier: AGPL-3.0-only
"""Pages qu'une personne peut lire, en une requête : pour la recherche, les statistiques et les exports.

Mêmes règles que plane_plus.wiki.access.page_access (une page à la fois) :
- page du wiki : visible_wiki_pages du lot 6 (pages publiques, collections, pages privées, partages) ;
- page de projet : membre actif du projet ; page publique (invité : seulement si le projet le
  permet) ou dont on est propriétaire ; ou page partagée avec soi (4.9), si l'on est membre du projet.
Comme la recherche de Plane (Ctrl+K), les projets archivés sont écartés.
"""

from django.db.models import Exists, OuterRef, Q

from plane.db.models import Page, ProjectMember

from plane_plus.wiki import access as wiki_access
from plane_plus.wiki.models import PageShare

ROLE_GUEST = wiki_access.ROLE_GUEST


def _memberships(user, workspace_id):
    return ProjectMember.objects.filter(
        workspace_id=workspace_id,
        member=user,
        is_active=True,
        deleted_at__isnull=True,
        project__deleted_at__isnull=True,
        project__archived_at__isnull=True,
    )


def readable_project_ids(user, workspace_id):
    return _memberships(user, workspace_id).values("project_id")


def readable_pages(user, workspace_id, scope="all", project_id=None):
    """QuerySet des pages lisibles (non supprimées). scope : "all", "wiki" ou "projects" ;
    project_id limite aux pages de ce projet."""
    if wiki_access.workspace_role(user, workspace_id) is None:
        return Page.objects.none()
    memberships = _memberships(user, workspace_id)
    full_projects = memberships.filter(Q(role__gt=ROLE_GUEST) | Q(project__guest_view_all_features=True)).values(
        "project_id"
    )
    links = wiki_access.active_project_links()
    in_my_project = Exists(links.filter(page_id=OuterRef("pk"), project_id__in=memberships.values("project_id")))
    in_full_project = Exists(links.filter(page_id=OuterRef("pk"), project_id__in=full_projects))
    shared = Exists(PageShare.objects.filter(member=user, page_id=OuterRef("pk")))
    project_condition = in_my_project & (Q(owned_by=user) | shared | (Q(access=Page.PUBLIC_ACCESS) & in_full_project))
    wiki_condition = Q(id__in=wiki_access.visible_wiki_pages(user, workspace_id).values("id"))

    if project_id is not None:
        condition = project_condition & Exists(links.filter(page_id=OuterRef("pk"), project_id=project_id))
    elif scope == "wiki":
        condition = wiki_condition
    elif scope == "projects":
        condition = project_condition
    else:
        condition = wiki_condition | project_condition
    return Page.objects.filter(workspace_id=workspace_id, deleted_at__isnull=True).filter(condition)
