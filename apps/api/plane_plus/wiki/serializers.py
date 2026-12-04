# SPDX-License-Identifier: AGPL-3.0-only
"""Formats de réponse du lot 6.

Les pages suivent le modèle `Page` du SDK plane-sdk (plane/models/pages.py) et reprennent les
champs du `TPage` du front de Plane, pour qu'une même réponse serve le SDK, le MCP et le front.
Les collections suivent `Collection`, `CollectionMember`, `CollectionPage` et
`CollectionBranchPage` (plane/models/collections.py).
"""

from plane.db.models import User

from . import access as acl


def page_payload(page, user, *, detail=False, level=None, include_access=True):
    link = acl.page_collection_link(page)
    project_ids = acl.page_project_ids(page)
    data = {
        "id": page.id,
        "name": page.name,
        "owned_by": page.owned_by_id,
        "access": page.access,
        "color": page.color,
        "parent": page.parent_id,
        "parent_id": page.parent_id,
        "is_favorite": False,
        "is_locked": page.is_locked,
        "archived_at": page.archived_at,
        "workspace": page.workspace_id,
        "created_at": page.created_at,
        "updated_at": page.updated_at,
        "created_by": page.created_by_id,
        "updated_by": page.updated_by_id,
        "view_props": page.view_props,
        "logo_props": page.logo_props,
        "label_ids": [],
        "project_ids": project_ids,
        "projects": project_ids,
        "description_stripped": page.description_stripped,
        "external_id": page.external_id,
        "external_source": page.external_source,
        # plane-plus : où la page est rangée (null si elle n'est dans aucune collection).
        "collection_id": link.collection_id if link else None,
        "page_collection_id": link.id if link else None,
        "is_wiki": not project_ids and page.is_global,
    }
    if include_access:
        level = acl.page_access(user, page) if level is None else level
        data["current_user_access"] = level
        data["can_manage"] = acl.can_manage_page(user, page)
        data["can_share"] = acl.can_share(user, page, level)
    if detail:
        data["description_html"] = page.description_html
    return data


def collection_member_payload(member):
    return {
        "id": member.id,
        "collection": member.collection_id,
        "member": member.member_id,
        "access": member.access,
        "workspace": member.workspace_id,
        "created_at": member.created_at,
        "updated_at": member.updated_at,
        "created_by": member.created_by_id,
        "updated_by": member.updated_by_id,
    }


def page_link_payload(link):
    """CollectionPage du SDK : le rangement d'une page dans une collection."""
    return {
        "id": link.id,
        "collection": link.collection_id,
        "page": link.page_id,
        "workspace": link.workspace_id,
        "sort_order": link.sort_order,
        "created_at": link.created_at,
        "updated_at": link.updated_at,
        "created_by": link.created_by_id,
        "updated_by": link.updated_by_id,
    }


def branch_payload(link, user):
    """CollectionBranchPage du SDK : une ligne de la liste des pages d'une collection."""
    return {
        "page_collection_id": link.id,
        "collection_id": link.collection_id,
        "parent_id": link.page.parent_id,
        "sort_order": link.sort_order,
        "page": page_payload(link.page, user, include_access=False),
    }


def share_payload(share):
    user = share.member
    return {
        "id": share.id,
        "page": share.page_id,
        "member": share.member_id,
        "member_display_name": user.display_name,
        "member_email": user.email,
        "member_avatar_url": user.avatar_url,
        "access": share.access,
        "workspace": share.workspace_id,
        "created_at": share.created_at,
        "updated_at": share.updated_at,
        "created_by": share.created_by_id,
    }


def user_mentions(page):
    from plane.db.models import PageLog

    ids = PageLog.objects.filter(page=page, entity_name="user_mention").values_list("entity_identifier", flat=True)
    users = User.objects.filter(pk__in=list(ids))
    return [{"id": u.id, "display_name": u.display_name, "avatar_url": u.avatar_url} for u in users]
