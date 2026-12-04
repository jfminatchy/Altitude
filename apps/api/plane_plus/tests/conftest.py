# SPDX-License-Identifier: AGPL-3.0-only
# Reprend les fixtures de Plane (utilisateur, client connecté) sans les recopier.
import pytest

from plane.tests.conftest import (  # noqa: F401
    api_client,
    api_key_client,
    api_token,
    create_user,
    django_db_setup,
    session_client,
    user_data,
    workspace,
)


@pytest.fixture(autouse=True)
def _reset_api_key_throttle():
    """La limite de débit par clé d'API (ApiKeyRateThrottle) compte dans le cache partagé, et tous les
    tests utilisent la même clé : sans remise à zéro, la suite dépasse la limite et reçoit des 429."""
    from django.core.cache import cache

    cache.clear()
    yield
