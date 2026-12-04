# SPDX-License-Identifier: AGPL-3.0-only
"""Routes api/plus/events/ : réglages et filtres de l'écran du journal d'audit (administrateurs de l'espace).

La liste elle-même est servie par la route du SDK (public_views.py), que le front appelle aussi.
"""

from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Workspace

from plane_plus.core.api import PlusAPIView

from . import services


def _error(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({"error": message}, status=code)


class AuditSettingsEndpoint(PlusAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def get(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        return Response(services.get_settings(workspace))

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        try:
            return Response(services.update_settings(workspace, request.user, request.data))
        except services.AuditError as exc:
            return _error(str(exc))


class AuditFacetsEndpoint(PlusAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def get(self, request, slug):
        return Response(services.facets(Workspace.objects.get(slug=slug)))
