# SPDX-License-Identifier: AGPL-3.0-only
"""Routes api/plus/github/ : dépôts reliés (administrateurs du projet), liens d'une tâche, webhook entrant."""

import json
from urllib.parse import parse_qs

from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Issue, Project

from plane_plus.core.api import PlusAPIView

from . import services
from .models import GithubRepository


def _error(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({"error": message}, status=code)


class _Base(PlusAPIView):
    def repo(self, slug, project_id, repository_id):
        return (
            GithubRepository.objects.filter(workspace__slug=slug, project_id=project_id, id=repository_id)
            .select_related("project", "workspace")
            .first()
        )


class RepositoriesEndpoint(_Base):
    @allow_permission([ROLE.ADMIN])
    def get(self, request, slug, project_id):
        repos = GithubRepository.objects.filter(workspace__slug=slug, project_id=project_id)
        return Response([services.repository_data(r) for r in repos])

    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id):
        project = Project.objects.filter(workspace__slug=slug, id=project_id).first()
        if project is None:
            return _error("Projet introuvable.", status.HTTP_404_NOT_FOUND)
        try:
            repo = services.link_repository(project, request.user, request.data)
        except services.GithubError as exc:
            return _error(str(exc))
        return Response(services.repository_data(repo), status=status.HTTP_201_CREATED)


class RepositoryDetailEndpoint(_Base):
    @allow_permission([ROLE.ADMIN])
    def get(self, request, slug, project_id, repository_id):
        repo = self.repo(slug, project_id, repository_id)
        if repo is None:
            return _error("Dépôt introuvable.", status.HTTP_404_NOT_FOUND)
        return Response(services.repository_data(repo))

    @allow_permission([ROLE.ADMIN])
    def patch(self, request, slug, project_id, repository_id):
        repo = self.repo(slug, project_id, repository_id)
        if repo is None:
            return _error("Dépôt introuvable.", status.HTTP_404_NOT_FOUND)
        try:
            repo = services.update_repository(repo, request.user, request.data)
        except services.GithubError as exc:
            return _error(str(exc))
        return Response(services.repository_data(repo))

    @allow_permission([ROLE.ADMIN])
    def delete(self, request, slug, project_id, repository_id):
        repo = self.repo(slug, project_id, repository_id)
        if repo is None:
            return _error("Dépôt introuvable.", status.HTTP_404_NOT_FOUND)
        services.unlink_repository(repo, request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class RepositoryCheckEndpoint(_Base):
    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id, repository_id):
        repo = self.repo(slug, project_id, repository_id)
        if repo is None:
            return _error("Dépôt introuvable.", status.HTTP_404_NOT_FOUND)
        try:
            return Response(services.check_repository(repo))
        except services.GithubError as exc:
            return _error(str(exc))


class DeliveriesEndpoint(_Base):
    @allow_permission([ROLE.ADMIN])
    def get(self, request, slug, project_id, repository_id):
        repo = self.repo(slug, project_id, repository_id)
        if repo is None:
            return _error("Dépôt introuvable.", status.HTTP_404_NOT_FOUND)
        return Response([services.delivery_data(d) for d in repo.deliveries.all()[:50]])


class WorkItemReferencesEndpoint(PlusAPIView):
    """Commits, branches et pull requests liés à une tâche (détail de la tâche)."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, issue_id):
        issue = Issue.issue_objects.filter(workspace__slug=slug, project_id=project_id, id=issue_id).first()
        if issue is None:
            return _error("Tâche introuvable.", status.HTTP_404_NOT_FOUND)
        linked = GithubRepository.objects.filter(project_id=project_id, is_active=True).exists()
        return Response({"repository_linked": linked, "references": services.issue_references(issue)})


@method_decorator(csrf_exempt, name="dispatch")
class GithubHookEndpoint(APIView):
    """POST api/plus/github/hooks/<repository_id>/ : webhook GitHub (signature X-Hub-Signature-256 vérifiée).

    Types de contenu acceptés : application/json ou application/x-www-form-urlencoded (champ payload).
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request, repository_id):
        repo = GithubRepository.objects.filter(id=repository_id).select_related("project", "workspace").first()
        raw = request.body or b""
        if repo is None:
            return _error("Dépôt introuvable.", status.HTTP_404_NOT_FOUND)
        if not services.signature_ok(repo.webhook_secret, raw, request.headers.get("X-Hub-Signature-256", "")):
            return _error("Signature invalide : vérifiez le secret du webhook.", status.HTTP_401_UNAUTHORIZED)
        try:
            if (request.content_type or "").startswith("application/x-www-form-urlencoded"):
                payload = json.loads(parse_qs(raw.decode()).get("payload", ["{}"])[0])
            else:
                payload = json.loads(raw or b"{}")
        except (ValueError, UnicodeDecodeError):
            return _error("Contenu JSON attendu.")
        event = request.headers.get("X-GitHub-Event", "")
        delivery = services.process(repo, event, request.headers.get("X-GitHub-Delivery", ""), payload)
        return Response({"status": delivery.status, "message": delivery.message, "linked": delivery.linked})
