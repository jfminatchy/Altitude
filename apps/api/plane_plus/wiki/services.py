# SPDX-License-Identifier: AGPL-3.0-only
"""Logique métier du lot 6 : pages du wiki, hiérarchie, collections, partages.

Les vues restent minces : elles vérifient le rôle dans l'espace (allow_permission) puis
appellent ces fonctions, qui lèvent WikiError avec un message en français.
"""

from crum import impersonate
from django.apps import apps
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from plane.bgtasks.page_transaction_task import page_transaction
from plane.db.models import Page, ProjectMember, ProjectPage, UserFavorite, WorkspaceMember
from plane.utils.content_validator import validate_html_content

from . import access as acl
from .models import (
    COMMENT,
    DEFAULT_SORT_ORDER,
    EDIT,
    PRIVATE,
    PUBLIC,
    VIEW,
    PageShare,
    WikiCollection,
    WikiCollectionMember,
    WikiPageCollection,
)

MAX_DEPTH = 50
PAGE_FIELDS = ("name", "description_html", "access", "color", "logo_props", "view_props", "is_locked")
PAGE_FIELDS_EXTERNAL = ("external_id", "external_source")


class WikiError(Exception):
    """Refus métier : renvoyé tel quel à l'utilisateur (400)."""


class WikiNotFound(WikiError):
    """Objet introuvable ou invisible pour l'utilisateur (404, sans confirmer qu'il existe)."""


class LiveUnavailable(WikiError):
    """Le serveur temps réel n'a pas écrit le contenu de la page : 502, rien n'a été enregistré."""


# --- Outils ------------------------------------------------------------------------------


def clean_html(value):
    if value is None:
        return "<p></p>"
    if not isinstance(value, str):
        raise WikiError("Le contenu de la page doit être du HTML.")
    is_valid, error, sanitized = validate_html_content(value)
    if not is_valid:
        raise WikiError(f"Contenu refusé : {error}")
    return sanitized if sanitized is not None else value


def parse_access(value, allowed=(Page.PUBLIC_ACCESS, Page.PRIVATE_ACCESS), label="La visibilité"):
    try:
        value = int(value)
    except (TypeError, ValueError):
        raise WikiError(f"{label} doit valoir {' ou '.join(str(a) for a in allowed)}.")
    if value not in allowed:
        raise WikiError(f"{label} doit valoir {' ou '.join(str(a) for a in allowed)}.")
    return value


def parse_level(value):
    """Niveau d'un partage ou d'un membre : 0 lecture, 1 commentaire, 2 modification (ou view / comment / edit)."""
    names = {name: level for level, name in acl.ACCESS_NAMES.items()}
    if isinstance(value, str) and value in names:
        return names[value]
    return parse_access(value, (VIEW, COMMENT, EDIT), "Le niveau d'accès")


def ancestors(page):
    """Pages parentes, de la racine à la parente directe (fil d'Ariane)."""
    chain, seen, current = [], {page.id}, page
    while current.parent_id and len(chain) < MAX_DEPTH:
        parent = Page.objects.filter(pk=current.parent_id).first()
        if parent is None or parent.id in seen:
            break
        chain.append(parent)
        seen.add(parent.id)
        current = parent
    return list(reversed(chain))


def descendant_ids(page_id):
    """Identifiants de toutes les sous-pages (à toute profondeur), sans la page elle-même."""
    found, frontier = set(), {page_id}
    for _ in range(MAX_DEPTH):
        children = set(Page.objects.filter(parent_id__in=frontier).values_list("id", flat=True)) - found - {page_id}
        if not children:
            break
        found |= children
        frontier = children
    return found


def _same_scope(page, other):
    """Deux pages peuvent être parente et enfant : toutes deux du wiki du même espace, ou d'un même projet."""
    if page.workspace_id != other.workspace_id:
        return False
    page_projects, other_projects = set(acl.page_project_ids(page)), set(acl.page_project_ids(other))
    if not page_projects and not other_projects:
        return acl.is_wiki_page(page) and acl.is_wiki_page(other)
    return bool(page_projects & other_projects)


def _assign_collection(page_ids, collection, workspace_id, user):
    """Range les pages dans la collection (ou les retire de toute collection si collection est None)."""
    WikiPageCollection.objects.filter(page_id__in=page_ids).exclude(
        collection=collection if collection is not None else None
    ).delete()
    if collection is None:
        return []
    existing = set(WikiPageCollection.objects.filter(page_id__in=page_ids).values_list("page_id", flat=True))
    links = [
        WikiPageCollection(
            page_id=page_id,
            collection=collection,
            workspace_id=workspace_id,
            sort_order=next_sort_order(WikiPageCollection.objects.filter(collection=collection)),
            created_by=user,
            updated_by=user,
        )
        for page_id in page_ids
        if page_id not in existing
    ]
    WikiPageCollection.objects.bulk_create(links)
    return links


def next_sort_order(queryset):
    current = queryset.aggregate(value=Max("sort_order"))["value"]
    return DEFAULT_SORT_ORDER if current is None else current + 10000


# --- Pages -------------------------------------------------------------------------------


@transaction.atomic
def create_page(user, workspace, data, project=None):
    """Crée une page du wiki (project=None) ou d'un projet.

    data : name, description_html, access, color, logo_props, view_props, is_locked,
    external_id, external_source, parent_id, collection_id (wiki seulement).
    """
    parent_id, collection_id = data.get("parent_id") or data.get("parent"), data.get("collection_id")
    if parent_id and collection_id:
        raise WikiError("Indiquez une page parente ou une collection, pas les deux : une sous-page suit sa parente.")
    if collection_id and project is not None:
        raise WikiError("Les collections ne rangent que des pages du wiki, pas des pages de projet.")
    if project is None and acl.workspace_role(user, workspace.id) not in (acl.ROLE_ADMIN, acl.ROLE_MEMBER):
        raise WikiError("Les invités ne peuvent pas créer de page dans le wiki.")

    parent = None
    if parent_id:
        parent = Page.objects.filter(pk=parent_id, workspace=workspace).first()
        level = acl.page_access(user, parent)
        if level is None:
            raise WikiNotFound("Page parente introuvable.")
        if not acl.can_edit(level):
            raise WikiError("Vous devez pouvoir modifier la page parente pour y ajouter une sous-page.")
        if parent.archived_at:
            raise WikiError("Impossible d'ajouter une sous-page à une page archivée.")
        parent_projects = set(acl.page_project_ids(parent))
        if project is None and parent_projects:
            raise WikiError("La page parente appartient à un projet : créez la sous-page dans ce projet.")
        if project is not None and project.id not in parent_projects:
            raise WikiError("La page parente n'appartient pas à ce projet.")

    collection = None
    if collection_id:
        collection = get_collection(user, workspace.id, collection_id)
        if not acl.can_file_in_collection(user, collection):
            raise WikiError("Vous ne pouvez pas ajouter de page à cette collection.")
    elif parent is not None and project is None:
        link = acl.page_collection_link(parent)
        collection = link.collection if link else None

    access = parse_access(data.get("access", Page.PUBLIC_ACCESS))
    page = Page.objects.create(
        workspace=workspace,
        name=(data.get("name") or "").strip(),
        description_html=clean_html(data.get("description_html", "<p></p>")),
        owned_by=user,
        access=access,
        parent=parent,
        is_global=project is None,
        color=data.get("color") or "",
        logo_props=data.get("logo_props") or {},
        view_props=data.get("view_props") or {"full_width": False},
        is_locked=bool(data.get("is_locked", False)),
        external_id=data.get("external_id"),
        external_source=data.get("external_source"),
    )
    if project is not None:
        ProjectPage.objects.create(project=project, page=page, workspace=workspace)
    if collection is not None:
        _assign_collection([page.id], collection, workspace.id, user)
    page_transaction.delay(new_description_html=page.description_html, old_description_html=None, page_id=page.id)
    return page


def update_page(user, page, data, *, title_through_live=False):
    """Modifie une page (accès EDIT vérifié par l'appelant). Mise à jour partielle : seules les clés
    présentes dans `data` changent.

    Le contenu (description_html) appartient au document du serveur temps réel : il est écrit par
    lui (plane_plus.editor.services.write_through_live), qui enregistre ensuite la page ; s'il ne
    répond pas, LiveUnavailable est levée et rien n'est écrit. Le titre suit le même chemin quand
    le contenu change, ou toujours si `title_through_live` (PUT du SDK). Le PATCH seul d'un titre
    reste une écriture en base : c'est aussi le chemin du serveur temps réel quand on renomme la
    page dans l'éditeur, qui ne doit pas le rappeler.
    """
    if page.archived_at:
        raise WikiError("La page est archivée : restaurez-la avant de la modifier.")
    changes = {key: data[key] for key in PAGE_FIELDS + PAGE_FIELDS_EXTERNAL if key in data}
    if page.is_locked and set(changes) - {"is_locked"}:
        raise WikiError("La page est verrouillée : déverrouillez-la avant de la modifier.")
    if "access" in changes:
        changes["access"] = parse_access(changes["access"])
        if changes["access"] != page.access and not acl.can_manage_page(user, page):
            raise WikiError("Seul le propriétaire de la page peut changer sa visibilité.")
    if "description_html" in changes:
        changes["description_html"] = clean_html(changes["description_html"])
    if "name" in changes:
        changes["name"] = (changes["name"] or "").strip()
    if "is_locked" in changes:
        changes["is_locked"] = bool(changes["is_locked"])

    html = changes.pop("description_html", None)
    body_changed = html is not None and html != page.description_html
    title_changed = "name" in changes and changes["name"] != page.name
    if body_changed or (title_through_live and title_changed):
        if not apps.is_installed("plane_plus.editor"):
            raise LiveUnavailable("L'écriture du contenu passe par le serveur temps réel : activez plane_plus.editor.")
        # Import local : plane_plus.editor dépend de plane_plus.wiki, pas l'inverse.
        from plane_plus.editor.services import write_through_live

        # Tout est vérifié : le serveur temps réel écrit le contenu, puis on relit la page enregistrée.
        write_through_live(
            user,
            page,
            html=html if body_changed else None,
            title=changes["name"] if title_changed else None,
        )
        page.refresh_from_db()
    if changes:
        # Au nom de la personne, même appelée par clé d'API (sinon Plane efface created_by et updated_by).
        with transaction.atomic(), impersonate(user):
            for key, value in changes.items():
                setattr(page, key, value)
            page.save()
    return page


@transaction.atomic
def move_page(user, page, parent_id):
    """4.8 : place la page sous une autre page (ou à la racine si parent_id est vide).

    Dans le wiki, la page et ses sous-pages rejoignent la collection de leur nouvelle parente.
    """
    parent = None
    if parent_id:
        parent = Page.objects.filter(pk=parent_id, workspace_id=page.workspace_id).first()
        level = acl.page_access(user, parent)
        if level is None:
            raise WikiNotFound("Page parente introuvable.")
        if parent.id == page.id or parent.id in descendant_ids(page.id):
            raise WikiError("Une page ne peut pas être rangée sous elle-même ni sous une de ses sous-pages.")
        if not _same_scope(page, parent):
            raise WikiError("La page parente doit être dans le même wiki ou le même projet que la page.")
        if not acl.can_edit(level):
            raise WikiError("Vous devez pouvoir modifier la page parente pour y ranger une sous-page.")
        if parent.archived_at:
            raise WikiError("Impossible de ranger une page sous une page archivée.")
    if page.parent_id == (parent.id if parent else None):
        return page
    page.parent = parent
    page.save(update_fields=["parent", "updated_at"])
    if parent is not None and acl.is_wiki_page(page):
        link = acl.page_collection_link(parent)
        subtree = [page.id, *descendant_ids(page.id)]
        _assign_collection(subtree, link.collection if link else None, page.workspace_id, user)
    return page


@transaction.atomic
def set_page_collection(user, page, collection):
    """4.2 : range une page du wiki (et ses sous-pages) dans une collection, ou l'en sort (collection=None).

    Une sous-page rangée ailleurs que sa parente est détachée de celle-ci (elle devient une page racine).
    """
    if not acl.is_wiki_page(page):
        raise WikiError("Les collections ne rangent que des pages du wiki, pas des pages de projet.")
    current = acl.page_collection_link(page)
    if current is not None and not acl.can_file_in_collection(user, current.collection):
        raise WikiError("Vous ne pouvez pas retirer de page de sa collection actuelle.")
    if collection is not None and not acl.can_file_in_collection(user, collection):
        raise WikiError("Vous ne pouvez pas ajouter de page à cette collection.")
    if page.parent_id:
        parent_link = WikiPageCollection.objects.filter(page_id=page.parent_id).first()
        if (parent_link.collection_id if parent_link else None) != (collection.id if collection else None):
            page.parent = None
            page.save(update_fields=["parent", "updated_at"])
    subtree = [page.id, *descendant_ids(page.id)]
    _assign_collection(subtree, collection, page.workspace_id, user)
    return WikiPageCollection.objects.filter(page=page).first()


def _set_archived(page_ids, value):
    Page.objects.filter(pk__in=page_ids).update(archived_at=value)


@transaction.atomic
def archive_page(user, page):
    if not acl.can_manage_page(user, page):
        raise WikiError("Seul le propriétaire ou un administrateur peut archiver la page.")
    today = timezone.now().date()
    _set_archived([page.id, *descendant_ids(page.id)], today)
    page.archived_at = today
    UserFavorite.objects.filter(entity_type="page", entity_identifier=page.id).delete()
    return today


@transaction.atomic
def unarchive_page(user, page):
    if not acl.can_manage_page(user, page):
        raise WikiError("Seul le propriétaire ou un administrateur peut restaurer la page.")
    if page.parent_id and Page.objects.filter(pk=page.parent_id, archived_at__isnull=False).exists():
        # Comme Plane : une page restaurée sous une parente encore archivée remonte à la racine.
        page.parent = None
        page.save(update_fields=["parent", "updated_at"])
    _set_archived([page.id, *descendant_ids(page.id)], None)
    page.archived_at = None


@transaction.atomic
def delete_page(user, page):
    if page.archived_at is None:
        raise WikiError("Archivez la page avant de la supprimer.")
    if not acl.can_manage_page(user, page):
        raise WikiError("Seul le propriétaire ou un administrateur peut supprimer la page.")
    # Comme Plane : les sous-pages remontent d'un niveau au lieu d'être supprimées.
    Page.objects.filter(parent=page).update(parent=page.parent_id)
    PageShare.objects.filter(page=page).delete()
    WikiPageCollection.objects.filter(page=page).delete()
    UserFavorite.objects.filter(entity_type="page", entity_identifier=page.id).delete()
    page.delete()


# --- Arborescences -----------------------------------------------------------------------

TREE_FIELDS = ("id", "name", "parent_id", "access", "logo_props", "archived_at", "owned_by_id", "updated_at")


def wiki_tree(user, workspace_id, archived=False):
    """Pages du wiki visibles, à plat, avec parent_id et collection_id : le front construit l'arbre.

    Une page dont la parente n'est pas visible est présentée à la racine (parent_id à None).
    """
    pages = acl.visible_wiki_pages(user, workspace_id).filter(archived_at__isnull=not archived)
    rows = list(
        pages.values(*TREE_FIELDS, "plus_collection_link__collection_id", "plus_collection_link__sort_order").order_by(
            "plus_collection_link__sort_order", "name", "created_at"
        )
    )
    return _flatten(rows)


def project_tree(user, project_id):
    """Pages d'un projet visibles (avec les sous-pages, que la liste de Plane cache), pour l'arborescence."""
    from django.db.models import Q

    pages = (
        Page.objects.filter(
            project_pages__project_id=project_id,
            project_pages__deleted_at__isnull=True,
            archived_at__isnull=True,
        )
        .filter(Q(owned_by=user) | Q(access=Page.PUBLIC_ACCESS) | Q(plus_shares__member=user))
        .distinct()
    )
    rows = list(pages.values(*TREE_FIELDS).order_by("name", "created_at"))
    return _flatten(rows)


def _flatten(rows):
    visible = {row["id"] for row in rows}
    result = []
    for row in rows:
        parent_id = row["parent_id"] if row["parent_id"] in visible else None
        result.append(
            {
                "id": row["id"],
                "name": row["name"],
                "parent_id": parent_id,
                "collection_id": row.get("plus_collection_link__collection_id"),
                "access": row["access"],
                "logo_props": row["logo_props"],
                "archived_at": row["archived_at"],
                "owned_by": row["owned_by_id"],
                "updated_at": row["updated_at"],
            }
        )
    return result


# --- Collections -------------------------------------------------------------------------


def get_collection(user, workspace_id, collection_id):
    collection = WikiCollection.objects.filter(pk=collection_id, workspace_id=workspace_id).first()
    if collection is None or not acl.can_see_collection(user, collection):
        raise WikiNotFound("Collection introuvable.")
    return collection


def create_collection(user, workspace, data):
    name = (data.get("name") or "").strip()
    if not name:
        raise WikiError("Le nom de la collection est obligatoire.")
    if acl.workspace_role(user, workspace.id) not in (acl.ROLE_ADMIN, acl.ROLE_MEMBER):
        raise WikiError("Les invités ne peuvent pas créer de collection.")
    access = PUBLIC if data.get("access") is None else parse_access(data["access"], (PUBLIC, PRIVATE))
    return WikiCollection.objects.create(
        workspace=workspace,
        name=name[:255],
        access=access,
        owned_by=user,
        logo_props=data.get("logo_props") or {},
        sort_order=next_sort_order(WikiCollection.objects.filter(workspace=workspace)),
        created_by=user,
        updated_by=user,
    )


def update_collection(user, collection, data):
    if not acl.can_manage_collection(user, collection):
        raise WikiError("Seul le propriétaire de la collection ou un administrateur peut la modifier.")
    if "access" in data and data["access"] is not None and int(data["access"]) != collection.access:
        raise WikiError("La visibilité d'une collection est fixée à sa création et ne peut plus changer.")
    if "name" in data:
        name = (data.get("name") or "").strip()
        if not name:
            raise WikiError("Le nom de la collection est obligatoire.")
        collection.name = name[:255]
    if "logo_props" in data:
        collection.logo_props = data.get("logo_props") or {}
    if data.get("sort_order") is not None:
        try:
            collection.sort_order = float(data["sort_order"])
        except (TypeError, ValueError):
            raise WikiError("La position doit être un nombre.")
    collection.updated_by = user
    collection.save()
    return collection


@transaction.atomic
def delete_collection(user, collection, archive_pages=True):
    """Supprime la collection. Ses pages sont archivées (par défaut) ou simplement retirées de la collection."""
    if not acl.can_manage_collection(user, collection):
        raise WikiError("Seul le propriétaire de la collection ou un administrateur peut la supprimer.")
    page_ids = list(collection.page_links.values_list("page_id", flat=True))
    if archive_pages and page_ids:
        _set_archived(page_ids, timezone.now().date())
    collection.delete()


def collection_payload(collection, user):
    role = acl.workspace_role(user, collection.workspace_id)
    level = acl.collection_level(user, collection, role) if role is not None else None
    return {
        "id": collection.id,
        "name": collection.name,
        "owned_by_id": collection.owned_by_id,
        "access": collection.access,
        "current_user_access": level,
        "can_manage": acl.can_manage_collection(user, collection, role),
        "has_pages": collection.page_links.filter(page__deleted_at__isnull=True).exists(),
        "is_default": False,
        "is_global": True,
        "logo_props": collection.logo_props,
        "sort_order": collection.sort_order,
        "workspace": collection.workspace_id,
        "created_at": collection.created_at,
        "updated_at": collection.updated_at,
        "created_by": collection.created_by_id,
        "updated_by": collection.updated_by_id,
    }


@transaction.atomic
def add_pages_to_collection(user, collection, page_ids):
    """Range des pages existantes du wiki dans la collection ; renvoie les rangements créés ou déplacés."""
    if not page_ids:
        raise WikiError("Indiquez au moins une page.")
    if len(page_ids) > 100:
        raise WikiError("100 pages au plus à la fois.")
    links = []
    for page_id in page_ids:
        page = Page.objects.filter(pk=page_id, workspace_id=collection.workspace_id).first()
        level = acl.page_access(user, page)
        if level is None or not acl.is_wiki_page(page):
            raise WikiNotFound(f"Page du wiki introuvable : {page_id}.")
        if not acl.can_edit(level):
            raise WikiError(f"Vous ne pouvez pas modifier la page « {page.name or 'Sans titre'} ».")
        current = WikiPageCollection.objects.filter(page=page).first()
        if current is not None and current.collection_id == collection.id:
            continue
        links.append(set_page_collection(user, page, collection))
    return links


def remove_page_from_collection(user, collection, link):
    set_page_collection(user, link.page, None)


def update_page_link(user, collection, link, data):
    """Déplace un rangement vers une autre collection (« collection ») ou change sa position (« sort_order »)."""
    target_id = data.get("collection")
    if target_id and str(target_id) != str(collection.id):
        target = get_collection(user, collection.workspace_id, target_id)
        link = set_page_collection(user, link.page, target)
    elif not acl.can_file_in_collection(user, collection):
        raise WikiError("Vous ne pouvez pas réorganiser cette collection.")
    if data.get("sort_order") is not None:
        try:
            link.sort_order = float(data["sort_order"])
        except (TypeError, ValueError):
            raise WikiError("La position doit être un nombre.")
        link.updated_by = user
        link.save(update_fields=["sort_order", "updated_by", "updated_at"])
    return link


def _require_workspace_member(workspace_id, member_id):
    member = WorkspaceMember.objects.filter(workspace_id=workspace_id, member_id=member_id, is_active=True).first()
    if member is None:
        raise WikiError("Cette personne n'est pas membre de l'espace de travail.")
    return member


def add_collection_member(user, collection, member_id, level):
    if not acl.can_manage_collection(user, collection):
        raise WikiError("Seul le propriétaire de la collection ou un administrateur peut gérer ses membres.")
    if member_id is None or member_id == "":
        raise WikiError("Indiquez la personne à ajouter.")
    _require_workspace_member(collection.workspace_id, member_id)
    level = parse_level(level)
    member, _ = WikiCollectionMember.objects.update_or_create(
        collection=collection,
        member_id=member_id,
        defaults={"access": level, "workspace_id": collection.workspace_id, "updated_by": user},
    )
    if member.created_by_id is None:
        member.created_by = user
        member.save(update_fields=["created_by"])
    return member


def update_collection_member(user, collection, member, level):
    if not acl.can_manage_collection(user, collection):
        raise WikiError("Seul le propriétaire de la collection ou un administrateur peut gérer ses membres.")
    member.access = parse_level(level)
    member.updated_by = user
    member.save(update_fields=["access", "updated_by", "updated_at"])
    return member


def remove_collection_member(user, collection, member):
    if not acl.can_manage_collection(user, collection) and member.member_id != user.id:
        raise WikiError("Seul le propriétaire de la collection ou un administrateur peut retirer un membre.")
    member.delete()


# --- Partages (4.9) ----------------------------------------------------------------------


def share_page(user, page, member_id, level):
    """Partage la page avec une personne (ou change son niveau)."""
    if not acl.can_share(user, page):
        raise WikiError(
            "Seul le propriétaire de la page, ou quelqu'un qui peut modifier une page publique, peut la partager."
        )
    if not member_id:
        raise WikiError("Indiquez la personne avec qui partager la page.")
    if str(member_id) == str(page.owned_by_id):
        raise WikiError("Le propriétaire a déjà tous les droits sur sa page.")
    _require_workspace_member(page.workspace_id, member_id)
    project_ids = acl.page_project_ids(page)
    if (
        project_ids
        and not ProjectMember.objects.filter(project_id__in=project_ids, member_id=member_id, is_active=True).exists()
    ):
        raise WikiError("Cette personne n'est pas membre du projet de la page : ajoutez-la d'abord au projet.")
    level = parse_level(level)
    share, created = PageShare.objects.update_or_create(
        page=page,
        member_id=member_id,
        defaults={"access": level, "workspace_id": page.workspace_id, "updated_by": user},
    )
    if created:
        share.created_by = user
        share.save(update_fields=["created_by"])
    return share


def unshare_page(user, page, share):
    # La personne peut toujours retirer un partage qui la concerne.
    if share.member_id != user.id and not acl.can_share(user, page):
        raise WikiError("Vous ne pouvez pas retirer ce partage.")
    share.delete()


def shared_with_me(user, workspace_id):
    """Pages (du wiki ou de projets) partagées avec l'utilisateur et qu'il peut encore ouvrir."""
    shares = PageShare.objects.filter(
        member=user, workspace_id=workspace_id, page__deleted_at__isnull=True
    ).select_related("page")
    result = []
    for share in shares:
        level = acl.page_access(user, share.page)
        if level is None:
            continue
        result.append((share, level))
    return result
