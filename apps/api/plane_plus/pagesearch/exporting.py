# SPDX-License-Identifier: AGPL-3.0-only
"""4.11 : export de pages en Markdown, HTML ou PDF, dans une archive zip, par la file du lot 3.

Type d'export « pages » déclaré dans le registre de plane_plus.exports. Paramètres (`params`) :

- `{"scope": "page", "page_id": "…", "include_children": true}` : une page (et ses sous-pages) ;
- `{"scope": "collection", "collection_id": "…"}` : les pages d'une collection du wiki ;
- `{"scope": "project", "project_id": "…"}` : toutes les pages d'un projet ;
- `{"scope": "wiki"}` : tout le wiki visible ;
- `include_archived` (faux par défaut) : ajoute les pages archivées.

Les droits sont contrôlés à la demande puis réappliqués au moment de produire le fichier : seules
les pages que la personne peut lire à cet instant entrent dans l'archive.
"""

import io
import re
import zipfile
from html import escape

from django.utils import timezone

from plane.db.models import Page, Project, User

from plane_plus.wiki import access as wiki_access
from plane_plus.wiki.models import WikiCollection, WikiPageCollection

from . import access
from .convert import html_document, html_to_blocks, html_to_markdown
from .pdf import render_pdf

KIND = "pages"
FORMATS = ("md", "html", "pdf")
SCOPES = ("page", "collection", "project", "wiki")
MAX_PAGES = 1000
EXTENSIONS = {"md": "md", "html": "html", "pdf": "pdf"}


def _error(message):
    from plane_plus.exports.registry import ExportError

    return ExportError(message)


def _bool(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).lower() in ("1", "true", "oui", "yes")


def _uuid(params, key):
    value = str(params.get(key) or "").strip()
    if not re.fullmatch(r"[0-9a-fA-F-]{32,36}", value):
        raise _error(f"Indiquez « {key} » (identifiant).")
    return value


# --- Choix des pages ----------------------------------------------------------------------------


def validate(user, workspace, params) -> dict:
    """Contrôle la demande (dans la requête HTTP) ; renvoie les paramètres nettoyés."""
    scope = params.get("scope") or ("page" if params.get("page_id") else "")
    if scope not in SCOPES:
        raise _error("« scope » doit valoir page, collection, project ou wiki.")
    cleaned = {"scope": scope, "include_archived": _bool(params.get("include_archived"))}
    if scope == "page":
        page_id = _uuid(params, "page_id")
        page = Page.objects.filter(pk=page_id, workspace=workspace).first()
        if page is None or wiki_access.page_access(user, page) is None:
            raise _error("Page introuvable.")
        cleaned.update(page_id=page_id, include_children=_bool(params.get("include_children"), True), title=page.name)
    elif scope == "collection":
        collection_id = _uuid(params, "collection_id")
        collection = WikiCollection.objects.filter(pk=collection_id, workspace=workspace).first()
        if collection is None or not wiki_access.can_see_collection(user, collection):
            raise _error("Collection introuvable.")
        cleaned.update(collection_id=collection_id, title=collection.name)
    elif scope == "project":
        project_id = _uuid(params, "project_id")
        if not access.readable_project_ids(user, workspace.id).filter(project_id=project_id).exists():
            raise _error("Projet introuvable.")
        cleaned.update(project_id=project_id, title=Project.objects.get(pk=project_id).name)
    else:
        if wiki_access.workspace_role(user, workspace.id) is None:
            raise _error("Espace introuvable.")
        cleaned["title"] = "Wiki"
    if not collect_pages(user, workspace, cleaned):
        raise _error("Aucune page à exporter : cette sélection est vide ou vous n'y avez pas accès.")
    return cleaned


def _descendants(root, include_archived):
    """La page et toutes ses sous-pages (même espace, non supprimées)."""
    found, frontier = [root], [root.id]
    seen = {root.id}
    while frontier and len(found) < MAX_PAGES:
        children = Page.objects.filter(parent_id__in=frontier, workspace_id=root.workspace_id)
        if not include_archived:
            children = children.filter(archived_at__isnull=True)
        frontier = []
        for child in children:
            if child.id not in seen:
                seen.add(child.id)
                found.append(child)
                frontier.append(child.id)
    return found


def collect_pages(user, workspace, params) -> list:
    """Pages de l'export lisibles par la personne maintenant, dans l'ordre de l'arborescence."""
    scope = params["scope"]
    include_archived = params.get("include_archived", False)
    if scope == "page":
        root = Page.objects.filter(pk=params["page_id"], workspace=workspace).first()
        if root is None or wiki_access.page_access(user, root) is None:
            return []
        pages = _descendants(root, include_archived) if params.get("include_children", True) else [root]
        return [p for p in pages if p.id == root.id or wiki_access.page_access(user, p) is not None]
    if scope == "collection":
        collection = WikiCollection.objects.filter(pk=params["collection_id"], workspace=workspace).first()
        if collection is None or not wiki_access.can_see_collection(user, collection):
            return []
        linked = WikiPageCollection.objects.filter(collection=collection).values("page_id")
        pages = access.readable_pages(user, workspace.id, scope="wiki").filter(id__in=linked)
    elif scope == "project":
        pages = access.readable_pages(user, workspace.id, project_id=params["project_id"])
    else:
        pages = access.readable_pages(user, workspace.id, scope="wiki")
    if not include_archived:
        pages = pages.filter(archived_at__isnull=True)
    return list(pages.order_by("sort_order", "created_at")[:MAX_PAGES])


# --- Fichiers -----------------------------------------------------------------------------------


def _safe_name(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", name or "").strip(" .")
    return re.sub(r"\s+", " ", cleaned)[:80] or "Sans titre"


def file_paths(pages) -> dict:
    """Chemin de chaque page dans l'archive : sous-pages dans le dossier de leur parente
    (si la parente est dans l'export), noms uniques."""
    by_id = {p.id: p for p in pages}
    names: dict = {}
    used: set = set()

    def base(page):
        if page.id in names:
            return names[page.id]
        parent = by_id.get(page.parent_id) if page.parent_id != page.id else None
        prefix = base(parent) + "/" if parent is not None else ""
        candidate = prefix + _safe_name(page.name)
        unique, n = candidate, 2
        while unique.lower() in used:
            unique, n = f"{candidate} ({n})", n + 1
        used.add(unique.lower())
        names[page.id] = unique
        return unique

    for page in pages:
        base(page)
    return names


def _mentions(pages) -> dict:
    ids = set()
    for page in pages:
        ids.update(re.findall(r'entity_identifier="([0-9a-fA-F-]{36})"', page.description_html or ""))
    return {str(u.id): u.display_name for u in User.objects.filter(id__in=ids)} if ids else {}


def _meta(page, owners) -> str:
    owner = owners.get(page.owned_by_id)
    when = timezone.localtime(page.updated_at).strftime("%d/%m/%Y %H:%M") if page.updated_at else ""
    parts = [f"Auteur : {owner}" if owner else "", f"Modifiée le {when}" if when else ""]
    if page.archived_at:
        parts.append("Archivée")
    return " · ".join(p for p in parts if p)


def build_archive(pages, file_format: str, title: str) -> bytes:
    """Archive zip : un fichier par page, plus un sommaire (README.md ou index.html)."""
    paths = file_paths(pages)
    mentions = _mentions(pages)
    owners = {u.id: u.display_name for u in User.objects.filter(id__in={p.owned_by_id for p in pages})}
    ext = EXTENSIONS[file_format]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for page in pages:
            name = page.name or "Sans titre"
            meta = _meta(page, owners)
            path = f"{paths[page.id]}.{ext}"
            if file_format == "md":
                body = html_to_markdown(page.description_html, mentions)
                content = f"# {name}\n\n" + (f"_{meta}_\n\n" if meta else "") + body
                archive.writestr(path, content.encode("utf-8"))
            elif file_format == "html":
                depth = paths[page.id].count("/")
                nav = f'<nav><a href="{"../" * depth}index.html">← Sommaire</a></nav>\n'
                archive.writestr(path, html_document(name, page.description_html, meta, mentions, nav).encode("utf-8"))
            else:
                archive.writestr(path, render_pdf(name, html_to_blocks(page.description_html, mentions), meta))
        archive.writestr(*_summary(pages, paths, file_format, title))
    return buffer.getvalue()


def _summary(pages, paths, file_format, title):
    now = timezone.localtime().strftime("%d/%m/%Y %H:%M")
    ordered = sorted(pages, key=lambda p: paths[p.id].lower())
    ext = EXTENSIONS[file_format]
    if file_format == "html":
        items = "\n".join(
            f'<li style="margin-left:{paths[p.id].count("/") * 1.25}rem">'
            f'<a href="{escape(paths[p.id])}.{ext}">{escape(p.name or "Sans titre")}</a></li>'
            for p in ordered
        )
        body = f"<p>{len(pages)} page(s), exportées le {now}.</p><ul>{items}</ul>"
        return "index.html", html_document(f"Export : {title}", body).encode("utf-8")
    lines = [f"# Export : {title}", "", f"{len(pages)} page(s), exportées le {now}.", ""]
    for p in ordered:
        indent = "  " * paths[p.id].count("/")
        target = f"{paths[p.id]}.{ext}".replace(" ", "%20")
        lines.append(f"{indent}- [{p.name or 'Sans titre'}]({target})")
    return "README.md", ("\n".join(lines) + "\n").encode("utf-8")


def render(job):
    """Produit l'archive (worker Celery). Relit les droits de la personne au moment de produire."""
    from plane_plus.exports.registry import RenderedFile

    pages = collect_pages(job.requested_by, job.workspace, job.params)
    if not pages:
        raise _error("Aucune page à exporter : cette sélection est vide ou vous n'y avez plus accès.")
    content = build_archive(pages, job.format, job.params.get("title") or "Pages")
    return RenderedFile(
        file_name=f"{file_stem(job)}.zip", content=content, content_type="application/zip", row_count=len(pages)
    )


def file_stem(job) -> str:
    title = re.sub(r"[^\w-]+", "-", (job.params.get("title") or "pages").lower(), flags=re.UNICODE).strip("-")
    return f"pages-{title[:40] or 'export'}-{job.format}-{timezone.now():%Y%m%d-%H%M}"


def register_export_kind():
    from plane_plus.exports.registry import ExportKind, register

    register(
        ExportKind(
            key=KIND,
            label="Pages",
            formats=FORMATS,
            validate=validate,
            render=render,
            file_stem=file_stem,
            description="Pages du wiki ou d'un projet en Markdown, HTML ou PDF, dans une archive zip.",
        )
    )
