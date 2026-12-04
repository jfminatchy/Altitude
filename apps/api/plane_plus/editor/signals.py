# SPDX-License-Identifier: AGPL-3.0-only
"""Réactions aux actions de Plane (sans modifier ses vues)."""

import logging

from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from plane.db.models import Page

from . import services

logger = logging.getLogger("plane.plus.editor")


@receiver(post_save, sender=Page, dispatch_uid="plus_editor_sync_embedded_links")
def sync_embedded_links(sender, instance, raw=False, **kwargs):
    """4.5 : à chaque enregistrement d'une page, les blocs « tâche » de son contenu deviennent des liens."""
    if raw:
        return
    try:
        with transaction.atomic():
            services.sync_embedded_links(instance)
    except Exception:  # noqa: BLE001 — un lien manqué ne doit jamais empêcher d'enregistrer la page
        logger.exception("Liens page ↔ tâche : mise à jour impossible pour la page %s", instance.pk)
