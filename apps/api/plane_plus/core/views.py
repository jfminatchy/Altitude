# SPDX-License-Identifier: AGPL-3.0-only
from django.conf import settings
from rest_framework.response import Response
from rest_framework.views import APIView


class StatusView(APIView):
    """GET api/plus/core/status/ : extensions plane-plus activées sur l'instance.

    Réservé aux utilisateurs connectés (permission par défaut de Plane).
    Le front s'en sert pour n'afficher que les fonctionnalités activées.
    """

    def get(self, request):
        return Response({"extensions": [name.removeprefix("plane_plus.") for name in settings.PLANE_EXTRA_APPS]})
