# SPDX-License-Identifier: AGPL-3.0-only
"""Routes api/plus/automations/ : règles « quand / si / alors » de l'écran et du MCP, historique, appel entrant.

Le format complet (graphe de nœuds et de liens) est servi aux chemins du SDK (public_views.py).
"""

import hashlib
import hmac
import json
import re

from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Issue, Project, Workspace

from plane_plus.core.api import PlusAPIView
from plane_plus.events.flow import emit
from plane_plus.events.signals import issue_display

from . import handlers, services
from .models import Automation, AutomationNode, AutomationRun


def _error(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({"error": message}, status=code)


class CatalogEndpoint(PlusAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        return Response(handlers.catalog())


class _RuleBase(PlusAPIView):
    def project(self, slug, project_id):
        return Project.objects.filter(workspace__slug=slug, id=project_id).select_related("workspace").first()

    def rule(self, slug, project_id, automation_id):
        return (
            Automation.objects.filter(workspace__slug=slug, project_id=project_id, id=automation_id)
            .select_related("project", "workspace")
            .first()
        )


class RulesEndpoint(_RuleBase):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        rules = Automation.objects.filter(workspace__slug=slug, project_id=project_id).order_by("created_at")
        return Response([services.to_rule(a) for a in rules])

    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id):
        project = self.project(slug, project_id)
        if project is None:
            return _error("Projet introuvable.", status.HTTP_404_NOT_FOUND)
        try:
            automation = services.save_rule(project.workspace, project, request.user, request.data)
        except services.AutomationError as exc:
            return _error(str(exc))
        return Response(services.to_rule(automation), status=status.HTTP_201_CREATED)


class RuleDetailEndpoint(_RuleBase):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, automation_id):
        automation = self.rule(slug, project_id, automation_id)
        if automation is None:
            return _error("Automatisation introuvable.", status.HTTP_404_NOT_FOUND)
        return Response(services.to_rule(automation))

    @allow_permission([ROLE.ADMIN])
    def put(self, request, slug, project_id, automation_id):
        automation = self.rule(slug, project_id, automation_id)
        if automation is None:
            return _error("Automatisation introuvable.", status.HTTP_404_NOT_FOUND)
        try:
            automation = services.save_rule(
                automation.workspace, automation.project, request.user, request.data, automation=automation
            )
        except services.AutomationError as exc:
            return _error(str(exc))
        return Response(services.to_rule(automation))

    @allow_permission([ROLE.ADMIN])
    def delete(self, request, slug, project_id, automation_id):
        automation = self.rule(slug, project_id, automation_id)
        if automation is None:
            return _error("Automatisation introuvable.", status.HTTP_404_NOT_FOUND)
        services.delete_automation(automation, request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class RuleStatusEndpoint(_RuleBase):
    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id, automation_id):
        automation = self.rule(slug, project_id, automation_id)
        if automation is None:
            return _error("Automatisation introuvable.", status.HTTP_404_NOT_FOUND)
        try:
            services.set_status(automation, request.user, request.data.get("is_enabled"))
        except services.AutomationError as exc:
            return _error(str(exc))
        return Response(services.to_rule(automation))


class RunsEndpoint(_RuleBase):
    """Historique d'exécution du projet (ou d'une règle avec ?automation_id=), le plus récent d'abord."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        runs = AutomationRun.objects.filter(
            automation__workspace__slug=slug, automation__project_id=project_id
        ).select_related("automation")
        params = request.query_params
        if params.get("automation_id"):
            try:
                runs = runs.filter(automation_id=handlers._uuid(params["automation_id"], "automation_id"))
            except handlers.HandlerError as exc:
                return _error(str(exc))
        if params.get("status"):
            runs = runs.filter(status=params["status"])
        if params.get("work_item_id"):
            try:
                runs = runs.filter(work_item_id=handlers._uuid(params["work_item_id"], "work_item_id"))
            except handlers.HandlerError as exc:
                return _error(str(exc))
        try:
            limit = max(1, min(200, int(params.get("limit") or 50)))
        except ValueError:
            return _error("« limit » doit être un nombre entier.")
        data = []
        for run in runs.order_by("-started_at")[:limit]:
            row = services.run_data(run)
            row["automation_name"] = run.automation.name
            data.append(row)
        return Response(data)


IDENTIFIER = re.compile(r"^([A-Za-z0-9]{1,12})-(\d+)$")


@method_decorator(csrf_exempt, name="dispatch")
class WebhookTriggerEndpoint(APIView):
    """POST api/plus/automations/hooks/<node_id>/ : déclenche une automatisation depuis l'extérieur.

    Corps JSON : {"work_item_id": "<uuid>"} ou {"identifier": "PRJ-12"}, plus "data" libre (gardé dans
    l'événement). En-tête obligatoire : X-Plane-Plus-Signature: sha256=<HMAC-SHA256 du corps avec le secret
    du nœud> (secret donné par regenerate-webhook-secret). Répond 202 : l'exécution passe par la file.
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request, node_id):
        node = (
            AutomationNode.objects.filter(id=node_id, handler_name="webhook_received", is_enabled=True)
            .select_related("automation", "automation__project")
            .first()
        )
        raw = request.body or b""
        signature = request.headers.get("X-Plane-Plus-Signature", "")
        if node is None or not node.webhook_secret:
            return _error("Déclencheur introuvable.", status.HTTP_404_NOT_FOUND)
        expected = "sha256=" + hmac.new(node.webhook_secret.encode(), raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature):
            return _error("Signature invalide.", status.HTTP_401_UNAUTHORIZED)
        automation = node.automation
        if automation.project_id is None:
            return _error("Ce déclencheur n'est disponible que pour une automatisation de projet.")
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            return _error("Corps JSON attendu.")
        issue = None
        if body.get("work_item_id"):
            try:
                issue = Issue.issue_objects.filter(
                    project_id=automation.project_id, id=handlers._uuid(body["work_item_id"], "work_item_id")
                ).first()
            except handlers.HandlerError as exc:
                return _error(str(exc))
        elif body.get("identifier"):
            match = IDENTIFIER.match(str(body["identifier"]).strip())
            if match and match.group(1).upper() == automation.project.identifier.upper():
                issue = Issue.issue_objects.filter(
                    project_id=automation.project_id, sequence_id=int(match.group(2))
                ).first()
        if issue is None:
            return _error("Tâche introuvable dans le projet de l'automatisation.", status.HTTP_404_NOT_FOUND)
        workspace = Workspace.objects.get(pk=automation.workspace_id)
        event = emit(
            workspace_id=workspace.id,
            project_id=automation.project_id,
            event_name="automation.webhook_received",
            category="integration",
            target_type="work_item",
            target_id=issue.id,
            target_display_name=issue_display(issue),
            metadata={
                "node_id": str(node.id),
                "automation_id": str(automation.id),
                "work_item_id": str(issue.id),
                "data": body.get("data"),
            },
            source="api",
        )
        return Response({"accepted": True, "event_id": str(event.id) if event else None}, status=202)
