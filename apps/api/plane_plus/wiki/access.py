# SPDX-License-Identifier: AGPL-3.0-only
"""Qui voit et qui modifie une page (lot 6).

Niveaux : None (aucun accès), VIEW (0), COMMENT (1, traité comme la lecture) ou EDIT (2).
Attention : VIEW vaut 0, il faut donc toujours comparer à None, jamais tester la vérité.

Page de projet : règles de Plane (membre actif du projet ; page privée réservée à son
propriétaire ; invité en lecture seule, et seulement si le projet l'autorise), plus les partages.

Page du wiki : le propriétaire modifie toujours. Une page privée n'est visible que de son
propriétaire et des personnes avec qui elle est partagée. Une page publique est modifiable par
les administrateurs et membres de l'espace, sauf si elle est rangée dans une collection privée :
seuls le propriétaire de la collection (modification) et ses membres (à leur niveau) la voient.
Les invités de l'espace ne voient que ce qu'on leur partage et les collections dont ils sont membres.

Un partage (4.9) s'ajoute toujours à ces droits, sans jamais en retirer.
"""

from django.db.models import Exists, OuterRef, Q

from plane.db.models import Page, ProjectMember, ProjectPage, WorkspaceMember

from .models import COMMENT, EDIT, PUBLIC, VIEW, PageShare, WikiCollection, WikiCollectionMember, WikiPageCollection

ROLE_ADMIN, ROLE_MEMBER, ROLE_GUEST = 20, 15, 5

ACCESS_NAMES = {VIEW: "view", COMMENT: "comment", EDIT: "edit"}


def best(*levels):
    """Le plus haut des niveaux donnés (None = aucun accès)."""
    present = [level for level in levels if level is not None]
    return max(present) if present else None


def workspace_role(user, workspace_id):
    return (
        WorkspaceMember.objects.filter(workspace_id=workspace_id, member=user, is_active=True)
        .values_list("role", flat=True)
        .first()
    )


def active_project_links():
    return ProjectPage.objects.filter(deleted_at__isnull=True, project__deleted_at__isnull=True)


def page_project_ids(page):
    return list(active_project_links().filter(page=page).values_list("project_id", flat=True))


def wiki_pages(workspace_id):
    """Pages du wiki de l'espace (non supprimées), sans filtre de droits."""
    return Page.objects.filter(workspace_id=workspace_id, is_global=True).exclude(
        Exists(active_project_links().filter(page_id=OuterRef("pk")))
    )


def is_wiki_page(page):
    return bool(page.is_global) and not active_project_links().filter(page=page).exists()


def share_level(user, page):
    return PageShare.objects.filter(page=page, member=user).values_list("access", flat=True).first()


def collection_level(user, collection, role):
    """Niveau d'un utilisateur sur les pages publiques rangées dans une collection."""
    if collection.owned_by_id == user.id:
        return EDIT
    member = (
        WikiCollectionMember.objects.filter(collection=collection, member=user).values_list("access", flat=True).first()
    )
    if collection.access == PUBLIC:
        return best(EDIT if role is not None and role >= ROLE_MEMBER else None, member)
    return member


def can_see_collection(user, collection, role=None):
    role = workspace_role(user, collection.workspace_id) if role is None else role
    if role is None:
        return False
    return collection_level(user, collection, role) is not None


def can_file_in_collection(user, collection, role=None):
    """Ranger une page dans la collection (ou l'en retirer) : modification sur la collection."""
    role = workspace_role(user, collection.workspace_id) if role is None else role
    return role is not None and collection_level(user, collection, role) == EDIT


def can_manage_collection(user, collection, role=None):
    """Renommer, supprimer, gérer les membres : le propriétaire de la collection, ou un administrateur
    de l'espace pour une collection publique (une collection privée reste à son propriétaire)."""
    role = workspace_role(user, collection.workspace_id) if role is None else role
    if role is None:
        return False
    if collection.owned_by_id == user.id:
        return True
    return collection.access == PUBLIC and role == ROLE_ADMIN


def page_collection_link(page):
    return WikiPageCollection.objects.select_related("collection").filter(page=page).first()


def _wiki_page_level(user, page, role):
    if page.owned_by_id == user.id:
        return EDIT
    if page.access != Page.PUBLIC_ACCESS:
        return None
    link = page_collection_link(page)
    if link is None:
        return EDIT if role >= ROLE_MEMBER else None
    return collection_level(user, link.collection, role)


def _project_page_level(user, page, project_ids):
    """Règles de Plane pour une page de projet (voir PageLiveAccessEndpoint)."""
    memberships = list(
        ProjectMember.objects.filter(
            project_id__in=project_ids, member=user, is_active=True, deleted_at__isnull=True
        ).values_list("role", "project__guest_view_all_features")
    )
    if not memberships:
        return None, False
    if page.owned_by_id == user.id:
        return EDIT, True
    level = None
    if page.access == Page.PUBLIC_ACCESS:
        for role, guest_view_all in memberships:
            if role == ROLE_GUEST:
                level = best(level, VIEW if guest_view_all else None)
            else:
                level = EDIT
    return level, True


def page_access(user, page):
    """Niveau d'accès effectif de l'utilisateur à la page, ou None."""
    if page is None or page.deleted_at is not None:
        return None
    role = workspace_role(user, page.workspace_id)
    if role is None:
        return None
    shared = share_level(user, page)
    project_ids = page_project_ids(page)
    if project_ids:
        level, is_project_member = _project_page_level(user, page, project_ids)
        # Un partage sur une page de projet ne vaut que pour un membre actif de ce projet.
        return best(level, shared) if is_project_member else None
    if not page.is_global:
        return None
    return best(_wiki_page_level(user, page, role), shared)


def can_edit(level):
    return level == EDIT


def can_manage_page(user, page):
    """Changer la visibilité, archiver, supprimer : le propriétaire, ou un administrateur
    (de l'espace pour une page publique du wiki, d'un de ses projets pour une page de projet)."""
    if page.owned_by_id == user.id:
        return True
    project_ids = page_project_ids(page)
    if project_ids:
        return ProjectMember.objects.filter(
            project_id__in=project_ids, member=user, is_active=True, role=ROLE_ADMIN
        ).exists()
    if page.access != Page.PUBLIC_ACCESS:
        return False
    return workspace_role(user, page.workspace_id) == ROLE_ADMIN and page_access(user, page) is not None


def can_share(user, page, level=None):
    """Partager : le propriétaire, ou toute personne qui peut modifier une page publique."""
    if page.owned_by_id == user.id:
        return True
    level = page_access(user, page) if level is None else level
    return page.access == Page.PUBLIC_ACCESS and can_edit(level)


def visible_wiki_pages(user, workspace_id):
    """Pages du wiki que l'utilisateur peut ouvrir (même règle que page_access, en une requête)."""
    role = workspace_role(user, workspace_id)
    if role is None:
        return Page.objects.none()
    shared = PageShare.objects.filter(member=user, page_id=OuterRef("pk"))
    collection_member = WikiCollectionMember.objects.filter(
        member=user, collection_id=OuterRef("plus_collection_link__collection_id")
    )
    via_collection = Q(plus_collection_link__collection__owned_by=user) | Exists(collection_member)
    if role >= ROLE_MEMBER:
        via_collection |= Q(plus_collection_link__isnull=True) | Q(plus_collection_link__collection__access=PUBLIC)
    condition = Q(owned_by=user) | Exists(shared) | (Q(access=Page.PUBLIC_ACCESS) & via_collection)
    return wiki_pages(workspace_id).filter(condition)


def visible_collections(user, workspace_id):
    role = workspace_role(user, workspace_id)
    if role is None:
        return WikiCollection.objects.none()
    condition = Q(owned_by=user) | Exists(WikiCollectionMember.objects.filter(member=user, collection=OuterRef("pk")))
    if role >= ROLE_MEMBER:
        condition |= Q(access=PUBLIC)
    return WikiCollection.objects.filter(workspace_id=workspace_id).filter(condition)
