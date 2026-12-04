# SPDX-License-Identifier: AGPL-3.0-only
# Reprend les fixtures de Plane (utilisateur, client connecté) sans les recopier.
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
