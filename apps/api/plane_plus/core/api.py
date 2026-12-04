# SPDX-License-Identifier: AGPL-3.0-only
"""Vue de base des routes plane-plus : une seule route sert le front ET l'API.

- Le front de Plane s'authentifie par la session (cookie), comme pour api/.
- L'API publique et le serveur MCP s'authentifient par la clé d'API de Plane
  (en-tête X-API-Key), comme pour api/v1/, avec la même limitation de débit.

Les droits restent ceux de Plane : décorateur allow_permission sur chaque méthode.
"""

from plane.api.middleware.api_authentication import APIKeyAuthentication
from plane.api.rate_limit import ApiKeyRateThrottle
from plane.app.views.base import BaseAPIView
from plane.authentication.session import BaseSessionAuthentication


class PlusAPIView(BaseAPIView):
    authentication_classes = [BaseSessionAuthentication, APIKeyAuthentication]
    # Ne limite que les appels par clé d'API (sans clé, la règle ne s'applique pas).
    throttle_classes = [ApiKeyRateThrottle]
