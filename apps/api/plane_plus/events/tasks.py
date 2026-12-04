# SPDX-License-Identifier: AGPL-3.0-only
from celery import shared_task

from . import flow, services


@shared_task
def dispatch_event(event_id):
    """Remet un événement du flux à ses abonnés (automatisations…), après validation de la transaction."""
    return flow.dispatch(event_id)


@shared_task
def purge_events():
    """Chaque nuit : supprime les événements plus anciens que la durée de conservation de leur espace."""
    return services.purge_expired()
