# SPDX-License-Identifier: AGPL-3.0-only
from django.apps import AppConfig
from django.db.models.signals import post_save


def link_new_intake_issue(sender, instance, created, **kwargs):
    """Une demande entrante dont le demandeur écrit depuis le domaine d'un client lui est rattachée."""
    if not created or not instance.source_email:
        return
    import logging

    from django.db import transaction

    from .services import link_intake_issue

    try:
        with transaction.atomic():  # point de sauvegarde : une erreur ne casse pas la transaction appelante
            link_intake_issue(instance)
    except Exception:  # le rattachement ne doit jamais empêcher la création de la demande
        logging.getLogger("plane.plus.customers").exception("Rattachement de la demande %s impossible", instance.id)


class CustomersConfig(AppConfig):
    """Lot 9 (5.4) : fiches clients, liens avec les tâches et les demandes entrantes."""

    name = "plane_plus.customers"
    label = "plus_customers"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from plane.db.models import IntakeIssue

        post_save.connect(link_new_intake_issue, sender=IntakeIssue, dispatch_uid="plus_customers_intake_link")
