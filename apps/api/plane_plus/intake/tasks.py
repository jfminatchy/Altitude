# SPDX-License-Identifier: AGPL-3.0-only
import logging

from celery import shared_task

logger = logging.getLogger("plane.plus.intake")


@shared_task
def poll_intake_mailbox():
    """Relève la boîte des demandes par e-mail (toutes les 2 minutes) ; sans configuration, ne fait rien."""
    from . import mail, services

    if not services.mailbox_configured():
        return None
    try:
        summary = mail.poll_mailbox()
    except Exception:
        logger.exception("Relève de la boîte des demandes impossible")
        return None
    if summary["fetched"]:
        logger.info("Demandes par e-mail : %s", summary)
    return summary
