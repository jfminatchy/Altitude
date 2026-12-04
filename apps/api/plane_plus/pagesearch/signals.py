# SPDX-License-Identifier: AGPL-3.0-only
"""Réagir aux modifications des pages de Plane sans toucher à son code : signaux Django.

Toute page enregistrée par `save()` (création, titre, contenu depuis l'éditeur temps réel ou
l'API, corbeille) est réindexée après la validation de la transaction. Les mises à jour en masse
de Plane (`queryset.update`, ex. archivage des sous-pages) ne changent ni le titre ni le contenu ;
le rattrapage nocturne (tasks.reindex_stale_pages) couvre le reste.
"""

import logging

from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from plane.db.models import Page

from .indexing import index_page_id

logger = logging.getLogger("plane.plus.pagesearch")

# Champs dont un changement modifie l'index (un save(update_fields=[...]) sans eux est ignoré).
INDEXED_FIELDS = {"name", "description_html", "deleted_at", "workspace", "workspace_id"}


def _safe_index(page_id):
    try:
        index_page_id(page_id)
    except Exception:  # noqa: BLE001 — l'index ne doit jamais faire échouer l'enregistrement d'une page
        logger.exception("Indexation de la page %s impossible", page_id)


@receiver(post_save, sender=Page, dispatch_uid="plus_pagesearch_index_page")
def reindex_page(sender, instance, created, update_fields=None, raw=False, **kwargs):
    if raw:
        return
    if update_fields is not None and not (set(update_fields) & INDEXED_FIELDS):
        return
    page_id = instance.pk
    transaction.on_commit(lambda: _safe_index(page_id))
