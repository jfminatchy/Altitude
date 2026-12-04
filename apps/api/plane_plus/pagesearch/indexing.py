# SPDX-License-Identifier: AGPL-3.0-only
"""Mise à jour de l'index plein texte des pages (table plus_page_search_index)."""

from django.contrib.postgres.search import SearchVector
from django.db.models import F, OuterRef, Q, Subquery

from plane.db.models import Page

from .models import PageSearchIndex
from .text import fold, html_to_text


def search_vector_expression():
    """Vecteur d'une ligne d'index, calculé par PostgreSQL à partir de ses colonnes de texte."""
    return (
        SearchVector("title", config="french", weight="A")
        + SearchVector("content", config="french", weight="B")
        + SearchVector("title_folded", config="simple", weight="A")
        + SearchVector("content_folded", config="simple", weight="B")
    )


def index_page(page) -> None:
    """(Ré)indexe une page ; retire de l'index une page supprimée."""
    if page.deleted_at is not None:
        PageSearchIndex.objects.filter(page_id=page.pk).delete()
        return
    title = page.name or ""
    content = html_to_text(page.description_html)
    PageSearchIndex.objects.update_or_create(
        page_id=page.pk,
        defaults={
            "workspace_id": page.workspace_id,
            "title": title,
            "content": content,
            "title_folded": fold(title),
            "content_folded": fold(content),
        },
    )
    PageSearchIndex.objects.filter(page_id=page.pk).update(search_vector=search_vector_expression())


def index_page_id(page_id) -> None:
    page = Page.all_objects.filter(pk=page_id).first()
    if page is None:
        PageSearchIndex.objects.filter(page_id=page_id).delete()
    else:
        index_page(page)


def stale_pages(workspace_id=None):
    """Pages absentes de l'index ou modifiées depuis leur dernière indexation."""
    indexed_at = PageSearchIndex.objects.filter(page_id=OuterRef("pk")).values("indexed_at")[:1]
    pages = Page.objects.filter(deleted_at__isnull=True).annotate(plus_indexed_at=Subquery(indexed_at))
    if workspace_id is not None:
        pages = pages.filter(workspace_id=workspace_id)
    return pages.filter(Q(plus_indexed_at__isnull=True) | Q(updated_at__gt=F("plus_indexed_at")))


def reindex_stale(workspace_id=None, limit=None) -> int:
    """Rattrape l'index (pages créées avant l'installation, modifiées sans signal...).

    limit : nombre maximal de pages traitées (la recherche n'en rattrape que quelques-unes à la fois).
    Renvoie le nombre de pages réindexées.
    """
    pages = stale_pages(workspace_id).order_by("updated_at")
    if limit is not None:
        pages = pages[:limit]
    count = 0
    for page in pages.iterator(chunk_size=200):
        index_page(page)
        count += 1
    # Pages supprimées (corbeille de Plane) restées dans l'index.
    gone = PageSearchIndex.objects.filter(page__deleted_at__isnull=False)
    if workspace_id is not None:
        gone = gone.filter(workspace_id=workspace_id)
    gone.delete()
    return count


def reindex_all(workspace_id=None) -> int:
    pages = Page.objects.filter(deleted_at__isnull=True)
    if workspace_id is not None:
        pages = pages.filter(workspace_id=workspace_id)
    count = 0
    for page in pages.iterator(chunk_size=500):
        index_page(page)
        count += 1
    return count
