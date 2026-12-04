# SPDX-License-Identifier: AGPL-3.0-only
"""Logique métier du lot 7 : versions de pages (4.4), tâches dans les pages (4.5), Draw.io (7.8).

Les droits sur une page sont ceux du lot 6 (plane_plus.wiki.access) : une même règle pour les pages
de projet, les pages du wiki et les pages partagées.
"""

import base64
import hmac
import io
import logging
import os
import re
import uuid
from datetime import timedelta
from difflib import SequenceMatcher

import requests
from bs4 import BeautifulSoup, NavigableString, Tag
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from plane.db.models import FileAsset, Issue, Page, PageVersion, ProjectMember
from plane_plus.wiki import access as acl
from plane_plus.wiki.services import LiveUnavailable

from .models import EMBED, MANUAL, PageContentWrite, PageDiagram, PageVersionRestore, PageWorkItemLink

logger = logging.getLogger("plane.plus.editor")

ROLE_MEMBER, ROLE_GUEST = 15, 5
# Durée pendant laquelle le serveur temps réel peut utiliser le ticket d'une restauration.
RESTORE_TICKET_LIFETIME = timedelta(minutes=10)
LIVE_TIMEOUT_SECONDS = 30
MAX_DIAGRAM_BYTES = 5 * 1024 * 1024
DEFAULT_DRAWIO_URL = "https://embed.diagrams.net"

EMBED_TAG = "issue-embed-component"
DIAGRAM_TAG = "drawio-component"


class EditorError(Exception):
    """Refus métier : 400 {"error": message}."""


class EditorNotFound(EditorError):
    """Introuvable ou non autorisé : 404 (on ne confirme jamais qu'une page privée existe)."""


# --- Pages ------------------------------------------------------------------------------------


def readable_page(user, slug, page_id):
    page = Page.objects.filter(pk=page_id, workspace__slug=slug).first()
    level = acl.page_access(user, page) if page is not None else None
    if level is None:
        raise EditorNotFound("Page introuvable.")
    return page, level


def editable_page(user, slug, page_id):
    page, level = readable_page(user, slug, page_id)
    if not acl.can_edit(level):
        raise EditorError("Vous pouvez lire cette page mais pas la modifier.")
    return page, level


def page_url(page):
    """Adresse de la page dans le front (wiki ou projet)."""
    slug = page.workspace.slug
    project_ids = acl.page_project_ids(page)
    if project_ids:
        return f"/{slug}/projects/{project_ids[0]}/pages/{page.id}/"
    return f"/{slug}/wiki/{page.id}"


def document_type(page):
    """Type de document du serveur temps réel : "project_page" (Plane) ou "workspace_page" (lot 6)."""
    return "project_page" if acl.page_project_ids(page) else "workspace_page"


# --- 4.4 Versions : liste, détail ------------------------------------------------------------


def versions_of(page):
    return PageVersion.objects.filter(page=page).select_related("owned_by").order_by("-last_saved_at")


def get_version(page, version_id):
    version = PageVersion.objects.filter(page=page, pk=version_id).select_related("owned_by").first()
    if version is None:
        raise EditorNotFound("Version introuvable.")
    return version


def restores_by_after_version(page):
    """Restaurations de la page, indexées par la version qui a reçu le contenu restauré."""
    return {
        r.after_id: r for r in PageVersionRestore.objects.filter(page=page, after__isnull=False).order_by("created_at")
    }


def version_payload(version, *, detail=False, restore=None):
    owner = version.owned_by
    data = {
        "id": version.id,
        "page": version.page_id,
        "workspace": version.workspace_id,
        "last_saved_at": version.last_saved_at,
        "owned_by": version.owned_by_id,
        "owned_by_name": (owner.display_name or owner.email) if owner else None,
        "created_at": version.created_at,
        "updated_at": version.updated_at,
        "restored_from": (
            {"version_id": restore.version_id, "version_saved_at": restore.version_saved_at} if restore else None
        ),
    }
    if detail:
        data["description_html"] = version.description_html
        data["description_stripped"] = version.description_stripped
    return data


# --- 4.4 Comparaison -----------------------------------------------------------------------

LEAF_BLOCKS = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "pre"}
LIST_TAGS = {"ul", "ol"}
BLOCK_KINDS = {"h1": "heading", "h2": "heading", "h3": "heading", "h4": "heading", "h5": "heading", "h6": "heading"}


def _text(node):
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()


def _embed_label(tag, issue_labels):
    issue_id = tag.get("entity_identifier") or ""
    return f"Tâche {issue_labels.get(issue_id, '(supprimée ou inaccessible)')}"


def _walk(node, out, issue_labels):
    for child in node.children:
        if isinstance(child, NavigableString):
            text = re.sub(r"\s+", " ", str(child)).strip()
            if text:
                out.append(("paragraph", text))
            continue
        if not isinstance(child, Tag):
            continue
        name = child.name
        if name in LEAF_BLOCKS:
            text = _text(child)
            if text:
                out.append((BLOCK_KINDS.get(name, "code" if name == "pre" else "paragraph"), text))
        elif name == "li":
            own = "".join(
                _text(c) if isinstance(c, Tag) else str(c)
                for c in child.children
                if not (isinstance(c, Tag) and c.name in LIST_TAGS)
            ).strip()
            if child.get("data-type") == "taskItem":
                own = ("☑ " if child.get("data-checked") == "true" else "☐ ") + own
            if own:
                out.append(("list_item", re.sub(r"\s+", " ", own)))
            for sub in child.find_all(LIST_TAGS, recursive=False):
                _walk(sub, out, issue_labels)
        elif name == "tr":
            cells = [_text(c) for c in child.find_all(["td", "th"], recursive=False)]
            if any(cells):
                out.append(("table_row", " | ".join(cells)))
        elif name == EMBED_TAG:
            out.append(("work_item", _embed_label(child, issue_labels)))
        elif name == DIAGRAM_TAG:
            title = child.get("title") or ""
            out.append(("diagram", f"Diagramme {title}".strip() + f" ({(child.get('diagram_id') or '')[:8]})"))
        elif name in ("image-component", "img"):
            out.append(("image", "Image"))
        elif name == "hr":
            out.append(("divider", "———"))
        else:
            _walk(child, out, issue_labels)


def html_blocks(html, issue_labels=None):
    """Découpe un contenu de page en blocs comparables : (genre, texte)."""
    soup = BeautifulSoup(html or "", "html.parser")
    out = []
    _walk(soup, out, issue_labels or {})
    return out


def _issue_labels(*htmls):
    ids = set()
    for html in htmls:
        ids |= set(embedded_issue_ids(html))
    issues = Issue.all_objects.filter(id__in=ids).select_related("project")
    return {str(i.id): f"{i.project.identifier}-{i.sequence_id} {i.name}" for i in issues}


def _word_segments(old, new):
    old_tokens = re.findall(r"\S+|\s+", old)
    new_tokens = re.findall(r"\S+|\s+", new)
    segments = []
    for tag, i1, i2, j1, j2 in SequenceMatcher(a=old_tokens, b=new_tokens, autojunk=False).get_opcodes():
        if tag == "equal":
            segments.append({"op": "equal", "text": "".join(old_tokens[i1:i2])})
            continue
        if i2 > i1:
            segments.append({"op": "removed", "text": "".join(old_tokens[i1:i2])})
        if j2 > j1:
            segments.append({"op": "added", "text": "".join(new_tokens[j1:j2])})
    return segments


def diff_blocks(old_blocks, new_blocks):
    """Différences bloc par bloc ; un bloc modifié détaille les mots ajoutés et retirés."""
    keys_old = [f"{k}:{t}" for k, t in old_blocks]
    keys_new = [f"{k}:{t}" for k, t in new_blocks]
    result = []
    matcher = SequenceMatcher(a=keys_old, b=keys_new, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            result += [{"op": "equal", "kind": k, "text": t} for k, t in old_blocks[i1:i2]]
            continue
        olds, news = old_blocks[i1:i2], new_blocks[j1:j2]
        paired = 0
        if tag == "replace":
            for (ok, ot), (nk, nt) in zip(olds, news):
                if ok == nk and SequenceMatcher(a=ot, b=nt, autojunk=False).ratio() >= 0.4:
                    result.append(
                        {"op": "changed", "kind": nk, "old_text": ot, "text": nt, "segments": _word_segments(ot, nt)}
                    )
                    paired += 1
                else:
                    break
        result += [{"op": "removed", "kind": k, "text": t} for k, t in olds[paired:]]
        result += [{"op": "added", "kind": k, "text": t} for k, t in news[paired:]]
    stats = {op: sum(1 for b in result if b["op"] == op) for op in ("added", "removed", "changed")}
    return {"blocks": result, "stats": stats, "identical": not any(stats.values())}


def compare(page, version, against=None):
    """Compare une version (l'ancien texte) à la version `against`, ou à la page actuelle."""
    new_html = against.description_html if against is not None else page.description_html
    labels = _issue_labels(version.description_html, new_html)
    data = diff_blocks(html_blocks(version.description_html, labels), html_blocks(new_html, labels))
    data["version"] = version_payload(version)
    data["against"] = version_payload(against) if against is not None else "current"
    return data


# --- 4.4 Restauration ----------------------------------------------------------------------


def live_url():
    """Adresse du serveur temps réel vue depuis l'API (PLUS_LIVE_URL, sinon LIVE_BASE_URL + LIVE_BASE_PATH)."""
    return (os.environ.get("PLUS_LIVE_URL") or getattr(settings, "LIVE_URL", None) or "").rstrip("/")


def live_secret():
    return os.environ.get("LIVE_SERVER_SECRET_KEY", "")


def _copy_version(page, source, owner, *, html=None, binary=None, json_content=None, stripped=None):
    """Nouvelle ligne de PageVersion (dernière en date) avec le contenu donné."""
    return PageVersion.objects.create(
        page=page,
        workspace_id=page.workspace_id,
        owned_by=owner,
        last_saved_at=timezone.now(),
        description_html=html if source is None else source.description_html,
        description_binary=binary if source is None else source.description_binary,
        description_json=json_content if source is None else source.description_json,
        description_stripped=stripped if source is None else source.description_stripped,
    )


def _freeze_current(page, user):
    """Garde le contenu d'avant la restauration dans une version qui ne bougera plus.

    Plane fusionne chaque enregistrement dans la dernière version si elle est de la même personne et
    a moins de 10 minutes : on ajoute donc toujours la version restaurée APRÈS celle-ci.
    """
    latest = PageVersion.objects.filter(page=page).order_by("-last_saved_at").first()
    if latest is not None and latest.description_html == page.description_html:
        return latest
    return _copy_version(
        page,
        None,
        page.updated_by or page.owned_by or user,
        html=page.description_html,
        binary=page.description_binary,
        json_content=page.description_json,
        stripped=page.description_stripped,
    )


def restore_version(user, page, version):
    """Restaure une version en passant par le serveur temps réel.

    Le serveur temps réel remplace le contenu du document Yjs (sans toucher au titre) : les personnes
    qui éditent la page voient la restauration aussitôt, et rien n'est écrasé par un enregistrement
    ultérieur de leur éditeur. Il enregistre ensuite la page par les routes « ticket » de cette
    application (voir views.LiveTicket*), avec les droits de la personne qui restaure.
    """
    if page.is_locked:
        raise EditorError("La page est verrouillée : déverrouillez-la pour restaurer une version.")
    if page.archived_at:
        raise EditorError("La page est archivée : restaurez-la d'abord.")
    if version.page_id != page.id:
        raise EditorNotFound("Version introuvable.")
    if version.description_html == page.description_html:
        raise EditorError("Cette version est identique au contenu actuel de la page.")
    base = live_url()
    if not base:
        raise EditorError("Le serveur temps réel n'est pas configuré (LIVE_BASE_URL) : restauration impossible.")

    with transaction.atomic():
        before = _freeze_current(page, user)
        after = _copy_version(page, version, user)
        restore = PageVersionRestore.objects.create(
            workspace_id=page.workspace_id,
            page=page,
            version=version,
            version_saved_at=version.last_saved_at,
            before=before,
            after=after,
            created_by=user,
        )

    project_ids = acl.page_project_ids(page)
    payload = {
        "token": restore.token,
        "document_type": document_type(page),
        "workspace_slug": page.workspace.slug,
        "project_id": str(project_ids[0]) if project_ids else None,
        "user_id": str(user.id),
        "description_binary": base64.b64encode(bytes(version.description_binary)).decode()
        if version.description_binary
        else "",
        "description_html": version.description_html or "<p></p>",
    }
    try:
        response = requests.post(
            f"{base}/plus/pages/{page.id}/replace-content/",
            json=payload,
            headers={"live-server-secret-key": live_secret()},
            timeout=LIVE_TIMEOUT_SECONDS,
        )
        ok = response.status_code == 200
    except requests.RequestException as exc:
        logger.error("Restauration : serveur temps réel injoignable (%s)", exc)
        ok = False
    if not ok:
        # Rien n'a été appliqué : on retire la version préparée (celle d'avant reste, elle est juste).
        after.delete()
        restore.delete()
        raise EditorError("Le serveur temps réel n'a pas pu appliquer la restauration. Réessayez dans un instant.")
    restore.refresh_from_db()
    return restore


def restore_for_ticket(page_id, token, secret):
    """Ticket valide pour le serveur temps réel, ou None (secret ou ticket invalide).

    Le ticket est une restauration de version (PageVersionRestore) ou une écriture du contenu par
    l'API (PageContentWrite) : les deux portent la page, la personne (created_by) et applied_at.
    """
    expected = live_secret()
    if not expected or not secret or not hmac.compare_digest(str(secret), expected):
        return None
    if not token:
        return None
    for model in (PageVersionRestore, PageContentWrite):
        ticket = (
            model.objects.select_related("page", "created_by", "page__workspace")
            .filter(page_id=page_id, token=token)
            .first()
        )
        if ticket is not None:
            if timezone.now() - ticket.created_at > RESTORE_TICKET_LIFETIME:
                return None
            return ticket
    return None


def write_through_live(user, page, *, html=None, title=None):
    """Écrit le corps (`html`) et/ou le titre (`title`) d'une page par le serveur temps réel.

    Comme pour une restauration, le serveur temps réel remplace le corps du document Yjs (converti
    depuis le HTML par le convertisseur de l'éditeur, celui qu'il emploie pour ouvrir une page qui
    n'a qu'un HTML) puis enregistre la page par les routes « ticket » : document Yjs,
    description_binary et description_html restent cohérents, y compris si la page est ouverte dans
    un éditeur. S'il ne répond pas ou n'a pas enregistré la page : LiveUnavailable, et rien n'est
    écrit en base.

    Appelée hors de toute transaction : le serveur temps réel rappelle l'API avec le ticket, qui
    doit donc être déjà enregistré.
    """
    if html is None and title is None:
        return
    base = live_url()
    if not base:
        raise LiveUnavailable(
            "Le serveur temps réel n'est pas configuré (LIVE_BASE_URL) : le contenu de la page n'a pas été modifié."
        )
    ticket = PageContentWrite.objects.create(workspace_id=page.workspace_id, page=page, created_by=user)
    project_ids = acl.page_project_ids(page)
    payload = {
        "token": ticket.token,
        "document_type": document_type(page),
        "workspace_slug": page.workspace.slug,
        "project_id": str(project_ids[0]) if project_ids else None,
        "user_id": str(user.id),
        "description_binary": "",
        "description_html": html if html is not None else "<p></p>",
        "replace_body": html is not None,
    }
    if title is not None:
        payload["title"] = title
    stored = False
    try:
        response = requests.post(
            f"{base}/plus/pages/{page.id}/replace-content/",
            json=payload,
            headers={"live-server-secret-key": live_secret()},
            timeout=LIVE_TIMEOUT_SECONDS,
        )
        stored = response.status_code == 200 and response.json().get("stored") is True
        if not stored:
            logger.error("Écriture de la page %s : le serveur temps réel a répondu %s", page.id, response.status_code)
    except (requests.RequestException, ValueError) as exc:
        logger.error("Écriture de la page %s : serveur temps réel injoignable (%s)", page.id, exc)
    finally:
        ticket.delete()
    if not stored:
        raise LiveUnavailable(
            "Le serveur temps réel n'a pas pu écrire le contenu de la page : rien n'a été modifié. "
            "Réessayez dans un instant."
        )


def restore_payload(restore):
    return {
        "id": restore.id,
        "page": restore.page_id,
        "version": restore.version_id,
        "version_saved_at": restore.version_saved_at,
        "before_version": restore.before_id,
        "after_version": restore.after_id,
        "restored_by": restore.created_by_id,
        "created_at": restore.created_at,
        "applied_at": restore.applied_at,
    }


# --- 4.5 Tâches dans les pages ---------------------------------------------------------------


def _uuid_or_none(value):
    try:
        return str(uuid.UUID(str(value)))
    except (TypeError, ValueError):
        return None


def embedded_issue_ids(html):
    if not html or EMBED_TAG not in html:
        return []
    soup = BeautifulSoup(html, "html.parser")
    ids = []
    for tag in soup.find_all(EMBED_TAG):
        issue_id = _uuid_or_none(tag.get("entity_identifier"))
        if issue_id and issue_id not in ids:
            ids.append(issue_id)
    return ids


def sync_embedded_links(page):
    """Tient à jour les liens « bloc dans la page » d'après le contenu enregistré de la page."""
    ids = embedded_issue_ids(page.description_html)
    existing = PageWorkItemLink.objects.filter(page=page, source=EMBED)
    if not ids and not existing.exists():
        return
    issues = {
        str(i.id): i
        for i in Issue.all_objects.filter(id__in=ids, workspace_id=page.workspace_id, deleted_at__isnull=True)
    }
    existing.exclude(issue_id__in=list(issues)).delete()
    present = {str(i) for i in existing.values_list("issue_id", flat=True)}
    PageWorkItemLink.objects.bulk_create(
        [
            PageWorkItemLink(
                workspace_id=page.workspace_id,
                page=page,
                issue=issue,
                project_id=issue.project_id,
                source=EMBED,
                created_by_id=page.updated_by_id,
            )
            for issue_id, issue in issues.items()
            if issue_id not in present
        ],
        ignore_conflicts=True,
    )


def readable_project_ids(user, workspace_id):
    """Projets dont l'utilisateur peut lire les tâches (membre, ou invité si le projet l'autorise)."""
    rows = ProjectMember.objects.filter(
        workspace_id=workspace_id,
        member=user,
        is_active=True,
        deleted_at__isnull=True,
        project__deleted_at__isnull=True,
    ).values_list("project_id", "role", "project__guest_view_all_features")
    return [pid for pid, role, guest_all in rows if role >= ROLE_MEMBER or guest_all]


def can_read_issue(user, issue):
    member = (
        ProjectMember.objects.filter(project_id=issue.project_id, member=user, is_active=True, deleted_at__isnull=True)
        .values_list("role", "project__guest_view_all_features")
        .first()
    )
    if member is None:
        return False
    role, guest_all = member
    return role >= ROLE_MEMBER or guest_all or issue.created_by_id == user.id


def readable_issue(user, slug, issue_id):
    issue = (
        Issue.all_objects.filter(pk=issue_id, workspace__slug=slug, deleted_at__isnull=True)
        .select_related("project", "state", "workspace")
        .first()
    )
    if issue is None or not can_read_issue(user, issue):
        raise EditorNotFound("Tâche introuvable.")
    return issue


ISSUE_KEY = re.compile(r"^\s*([A-Za-z0-9]{1,12})-(\d+)\s*$")


def search_work_items(user, workspace, query, limit=10):
    """Recherche par identifiant (« PRJ-12 ») ou dans le titre, parmi les projets lisibles."""
    issues = Issue.issue_objects.filter(project_id__in=readable_project_ids(user, workspace.id))
    query = (query or "").strip()
    match = ISSUE_KEY.match(query)
    if match:
        issues = issues.filter(project__identifier__iexact=match.group(1), sequence_id=int(match.group(2)))
    elif query:
        condition = Q(name__icontains=query)
        if query.isdigit():
            condition |= Q(sequence_id=int(query))
        issues = issues.filter(condition)
    issues = issues.select_related("project", "state", "workspace").order_by("-updated_at")
    return [work_item_summary(i) for i in issues[:limit]]


def work_item_summary(issue):
    state = issue.state
    return {
        "id": issue.id,
        "name": issue.name,
        "sequence_id": issue.sequence_id,
        "project_id": issue.project_id,
        "project_identifier": issue.project.identifier,
        "identifier": f"{issue.project.identifier}-{issue.sequence_id}",
        "workspace_slug": issue.workspace.slug,
        "priority": issue.priority,
        "state": {"id": state.id, "name": state.name, "group": state.group, "color": state.color} if state else None,
        "assignees": [
            {"id": u.id, "display_name": u.display_name, "avatar_url": u.avatar_url}
            for u in issue.assignees.filter(issue_assignee__deleted_at__isnull=True).distinct()
        ],
        "archived": issue.archived_at is not None,
        "url": f"/{issue.workspace.slug}/browse/{issue.project.identifier}-{issue.sequence_id}/",
    }


def pages_of_issue(user, issue):
    """Pages que l'utilisateur peut lire et qui citent la tâche (bloc ou lien posé à la main)."""
    pages = {}
    links = PageWorkItemLink.objects.filter(issue=issue, page__deleted_at__isnull=True).select_related(
        "page", "page__workspace"
    )
    for link in links:
        entry = pages.get(link.page_id)
        if entry is None:
            if acl.page_access(user, link.page) is None:
                pages[link.page_id] = None
                continue
            page = link.page
            entry = pages[link.page_id] = {
                "id": page.id,
                "name": page.name,
                "is_wiki": not acl.page_project_ids(page),
                "archived_at": page.archived_at,
                "url": page_url(page),
                "sources": [],
                "manual_link_id": None,
            }
        if entry is None:
            continue
        entry["sources"].append(link.source)
        if link.source == MANUAL:
            entry["manual_link_id"] = link.id
    return sorted((e for e in pages.values() if e), key=lambda e: e["name"].lower())


def link_page(user, issue, page_id):
    page = Page.objects.filter(pk=page_id, workspace_id=issue.workspace_id).first()
    if page is None or acl.page_access(user, page) is None:
        raise EditorNotFound("Page introuvable.")
    link, _ = PageWorkItemLink.objects.get_or_create(
        page=page,
        issue=issue,
        source=MANUAL,
        defaults={"workspace_id": issue.workspace_id, "project_id": issue.project_id, "created_by": user},
    )
    return link


def unlink_page(link):
    if link.source == EMBED:
        raise EditorError(
            "Ce lien vient d'un bloc « tâche » de la page : retirez le bloc de la page pour le supprimer."
        )
    link.delete()


def work_item_page_payload(link):
    page = link.page
    return {
        "id": link.id,
        "page": {
            "id": page.id,
            "name": page.name,
            "created_at": page.created_at,
            "updated_at": page.updated_at,
            "created_by": page.created_by_id,
            "is_global": page.is_global,
            "logo_props": page.logo_props,
        },
        "issue": link.issue_id,
        "project": link.project_id,
        "workspace": link.workspace_id,
        "source": link.source,
        "created_at": link.created_at,
        "updated_at": link.updated_at,
        "created_by": link.created_by_id,
    }


# --- 7.8 Diagrammes Draw.io -------------------------------------------------------------------


def drawio_url():
    """URL de l'éditeur diagrams.net (PLUS_DRAWIO_URL pour une instance hors ligne)."""
    return (os.environ.get("PLUS_DRAWIO_URL") or DEFAULT_DRAWIO_URL).rstrip("/")


DANGEROUS_ATTR = re.compile(r"^on", re.IGNORECASE)


def sanitize_svg(svg):
    """Retire scripts, gestionnaires d'événements et liens javascript: d'une image SVG."""
    soup = BeautifulSoup(svg, "html.parser")
    root = soup.find("svg")
    if root is None:
        raise EditorError("L'image du diagramme doit être un SVG.")
    for tag in soup.find_all(["script", "iframe", "embed", "object"]):
        tag.decompose()
    for tag in soup.find_all(True):
        for attr in list(tag.attrs):
            value = str(tag.attrs[attr])
            if DANGEROUS_ATTR.match(attr) or (
                attr.lower() in ("href", "xlink:href", "src") and value.strip().lower().startswith("javascript:")
            ):
                del tag.attrs[attr]
    return str(root)


def _storage():
    from plane.settings.storage import S3Storage

    return S3Storage()


def create_diagram(user, page, data):
    xml = (data.get("xml") or "").strip()
    svg = (data.get("svg") or "").strip()
    if not xml:
        raise EditorError("Le diagramme est vide (XML manquant).")
    if not svg:
        raise EditorError("L'image du diagramme (SVG) manque.")
    if len(xml.encode()) > MAX_DIAGRAM_BYTES or len(svg.encode()) > MAX_DIAGRAM_BYTES:
        raise EditorError("Le diagramme est trop volumineux (5 Mo au plus).")
    previous = None
    if data.get("previous_id"):
        previous = PageDiagram.objects.filter(
            pk=_uuid_or_none(data["previous_id"]), workspace_id=page.workspace_id
        ).first()
    content = sanitize_svg(svg).encode()
    title = (data.get("title") or (previous.title if previous else "") or "").strip()[:255]
    key = f"{page.workspace_id}/{uuid.uuid4().hex}-diagramme.drawio.svg"
    if not _storage().upload_file(io.BytesIO(content), key, content_type="image/svg+xml", extra_args={}):
        raise EditorError("Le stockage des fichiers n'a pas accepté le diagramme. Réessayez.")
    project_ids = acl.page_project_ids(page)
    asset = FileAsset.objects.create(
        attributes={"name": "diagramme.drawio.svg", "type": "image/svg+xml", "size": len(content)},
        asset=key,
        size=len(content),
        workspace_id=page.workspace_id,
        project_id=project_ids[0] if project_ids else None,
        page=page,
        entity_type=FileAsset.EntityTypeContext.PAGE_DESCRIPTION,
        entity_identifier=str(page.id),
        is_uploaded=True,
        created_by=user,
        updated_by=user,
    )
    return PageDiagram.objects.create(
        workspace_id=page.workspace_id,
        page=page,
        title=title,
        xml=xml,
        image=asset,
        previous=previous,
        created_by=user,
    )


def readable_diagram(user, slug, diagram_id):
    diagram = PageDiagram.objects.filter(pk=diagram_id, workspace__slug=slug).select_related("page", "image").first()
    if diagram is None or acl.page_access(user, diagram.page) is None:
        raise EditorNotFound("Diagramme introuvable.")
    return diagram


def diagram_ids_in(html):
    if not html or DIAGRAM_TAG not in html:
        return []
    soup = BeautifulSoup(html, "html.parser")
    return [t.get("diagram_id") for t in soup.find_all(DIAGRAM_TAG) if t.get("diagram_id")]


def diagram_payload(diagram, slug, *, detail=False, in_page=None):
    data = {
        "id": diagram.id,
        "page": diagram.page_id,
        "title": diagram.title,
        "previous": diagram.previous_id,
        "image_url": f"/api/plus/editor/workspaces/{slug}/diagrams/{diagram.id}/image/",
        "image_asset": diagram.image_id,
        "created_at": diagram.created_at,
        "created_by": diagram.created_by_id,
    }
    if in_page is not None:
        data["in_page"] = in_page
    if detail:
        data["xml"] = diagram.xml
    return data


def diagram_image(diagram):
    """Contenu SVG du fichier joint du diagramme."""
    if diagram.image is None:
        raise EditorNotFound("Image du diagramme introuvable.")
    storage = _storage()
    try:
        obj = storage.s3_client.get_object(Bucket=storage.aws_storage_bucket_name, Key=str(diagram.image.asset))
    except Exception as exc:  # noqa: BLE001 — stockage indisponible ou fichier effacé
        logger.error("Diagramme %s : lecture du fichier impossible (%s)", diagram.id, exc)
        raise EditorNotFound("Image du diagramme introuvable.") from exc
    return obj["Body"].read()
