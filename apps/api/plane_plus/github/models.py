# SPDX-License-Identifier: AGPL-3.0-only
"""7.4 : intégration GitHub (GitHub.com ou GitHub Enterprise) par webhook entrant.

Un dépôt relié à un projet reçoit une adresse de webhook et un secret. Les commits, branches et pull
requests dont le message, le nom ou le titre cite une tâche du projet (« WEB-12 ») y sont liés ; une
pull request fusionnée peut faire passer ses tâches dans un état choisi.
"""

import uuid

from django.conf import settings
from django.db import models

KINDS = ("commit", "branch", "pull_request")


class GithubRepository(models.Model):
    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plus_github_repositories")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="plus_github_repositories")
    # « propriétaire/nom », en minuscules
    repository = models.CharField(max_length=200)
    webhook_secret = models.CharField(max_length=64)
    # Jeton facultatif : seulement pour « Vérifier le dépôt » (aucun appel sortant sinon). Jamais renvoyé.
    token = models.CharField(max_length=255, blank=True, default="")
    api_url = models.CharField(max_length=255, blank=True, default="https://api.github.com")
    merged_state = models.ForeignKey(
        "db.State", null=True, blank=True, on_delete=models.SET_NULL, related_name="+", db_constraint=False
    )
    is_active = models.BooleanField(default=True)
    last_delivery_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "plus_github_repositories"
        ordering = ("repository",)
        constraints = [
            models.UniqueConstraint(fields=["project", "repository"], name="plus_github_repo_unique_per_project")
        ]


class GithubReference(models.Model):
    """Un commit, une branche ou une pull request lié à une tâche."""

    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    repository = models.ForeignKey(GithubRepository, on_delete=models.CASCADE, related_name="references")
    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="plus_github_references")
    kind = models.CharField(max_length=20)
    # SHA du commit, nom de la branche ou numéro de la pull request
    ref = models.CharField(max_length=255)
    title = models.CharField(max_length=500, blank=True, default="")
    url = models.CharField(max_length=800, blank=True, default="")
    # pull request : open, closed, merged ; brouillon dans extra
    state = models.CharField(max_length=20, blank=True, default="")
    author = models.CharField(max_length=255, blank=True, default="")
    extra = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "plus_github_references"
        ordering = ("-updated_at",)
        constraints = [
            models.UniqueConstraint(fields=["repository", "issue", "kind", "ref"], name="plus_github_ref_unique")
        ]


class GithubDelivery(models.Model):
    """Journal des appels reçus (les 200 derniers par dépôt sont gardés)."""

    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    repository = models.ForeignKey(GithubRepository, on_delete=models.CASCADE, related_name="deliveries")
    delivery_id = models.CharField(max_length=100, blank=True, default="")
    event = models.CharField(max_length=50)
    action = models.CharField(max_length=50, blank=True, default="")
    status = models.CharField(max_length=20)  # processed, ignored, error
    message = models.TextField(blank=True, default="")
    linked = models.PositiveIntegerField(default=0)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "plus_github_deliveries"
        ordering = ("-received_at",)
        indexes = [models.Index(fields=["repository", "delivery_id"], name="plus_github_delivery_id")]
