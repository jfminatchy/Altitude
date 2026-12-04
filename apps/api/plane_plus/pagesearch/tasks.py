# SPDX-License-Identifier: AGPL-3.0-only
from celery import shared_task

from .indexing import reindex_stale


@shared_task
def reindex_stale_pages():
    """Chaque nuit : indexe les pages absentes de l'index ou modifiées sans signal."""
    return reindex_stale()
