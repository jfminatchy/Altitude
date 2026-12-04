# SPDX-License-Identifier: AGPL-3.0-only
"""Données du lot 10 (portefeuille). Aucune table de Plane n'est modifiée : clés étrangères seulement."""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

# 1.19 États d'une initiative (vocabulaire du SDK : InitiativeState).
INITIATIVE_STATES = (
    ("DRAFT", "Brouillon"),
    ("PLANNED", "Planifiée"),
    ("ACTIVE", "En cours"),
    ("COMPLETED", "Terminée"),
    ("CLOSED", "Clôturée"),
)

# Statut d'une mise à jour d'initiative (mêmes valeurs que les mises à jour du lot 4).
UPDATE_STATUSES = (("on_track", "En bonne voie"), ("at_risk", "À risque"), ("off_track", "En retard"))

# 1.20 Statut d'une version (vocabulaire du SDK : ReleaseStatus).
RELEASE_STATUSES = (("unreleased", "À venir"), ("released", "Publiée"), ("cancelled", "Annulée"))

# 2.8 Accès à un tableau de bord (SDK : DashboardAccess).
PRIVATE, PUBLIC = 0, 1


class TimestampedModel(models.Model):
    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        abstract = True


class WorkspaceFeatures(TimestampedModel):
    """Interrupteurs des fonctionnalités du lot 10 dans un espace (SDK : WorkspaceFeature)."""

    workspace = models.OneToOneField("db.Workspace", on_delete=models.CASCADE, related_name="plus_features")
    teams = models.BooleanField(default=True)
    initiatives = models.BooleanField(default=True)
    releases = models.BooleanField(default=True)
    dashboards = models.BooleanField(default=True)

    class Meta:
        db_table = "plus_workspace_features"


# --- 2.7 Équipes ------------------------------------------------------------------------


class Teamspace(TimestampedModel):
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plus_teamspaces")
    name = models.CharField(max_length=255)
    description_html = models.TextField(blank=True, default="")
    lead = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    logo_props = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "plus_teamspaces"
        ordering = ("name", "created_at")
        constraints = [models.UniqueConstraint(fields=["workspace", "name"], name="plus_teamspace_unique_name")]


class TeamspaceMember(models.Model):
    teamspace = models.ForeignKey(Teamspace, on_delete=models.CASCADE, related_name="memberships")
    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "plus_teamspace_members"
        constraints = [models.UniqueConstraint(fields=["teamspace", "member"], name="plus_teamspace_member_unique")]


class TeamspaceProject(models.Model):
    teamspace = models.ForeignKey(Teamspace, on_delete=models.CASCADE, related_name="project_links")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "plus_teamspace_projects"
        constraints = [models.UniqueConstraint(fields=["teamspace", "project"], name="plus_teamspace_project_unique")]


# --- 1.19 Initiatives -------------------------------------------------------------------


class InitiativeLabel(TimestampedModel):
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plus_initiative_labels")
    name = models.CharField(max_length=255)
    color = models.CharField(max_length=20, blank=True, default="#6366f1")
    description = models.TextField(blank=True, default="")
    sort_order = models.FloatField(default=65535)

    class Meta:
        db_table = "plus_initiative_labels"
        ordering = ("sort_order", "name")
        constraints = [models.UniqueConstraint(fields=["workspace", "name"], name="plus_initiative_label_unique")]


class Initiative(TimestampedModel):
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plus_initiatives")
    name = models.CharField(max_length=255)
    description_html = models.TextField(blank=True, default="")
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    state = models.CharField(max_length=20, choices=INITIATIVE_STATES, default="DRAFT")
    lead = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    logo_props = models.JSONField(default=dict, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    labels = models.ManyToManyField(
        InitiativeLabel, blank=True, related_name="initiatives", db_table="plus_initiative_label_links"
    )

    class Meta:
        db_table = "plus_initiatives"
        ordering = ("-created_at",)


class InitiativeProject(models.Model):
    initiative = models.ForeignKey(Initiative, on_delete=models.CASCADE, related_name="project_links")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "plus_initiative_projects"
        constraints = [models.UniqueConstraint(fields=["initiative", "project"], name="plus_initiative_project_unique")]


class InitiativeWorkItem(models.Model):
    """Tâche rattachée à une initiative (Plane CE n'a pas d'épopées : on rattache des tâches)."""

    initiative = models.ForeignKey(Initiative, on_delete=models.CASCADE, related_name="work_item_links")
    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "plus_initiative_work_items"
        constraints = [models.UniqueConstraint(fields=["initiative", "issue"], name="plus_initiative_issue_unique")]


class InitiativeUpdate(TimestampedModel):
    initiative = models.ForeignKey(Initiative, on_delete=models.CASCADE, related_name="updates")
    status = models.CharField(max_length=20, choices=UPDATE_STATUSES)
    description = models.TextField()
    edited_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "plus_initiative_updates"
        ordering = ("-created_at",)


# --- 2.8 Tableaux de bord ---------------------------------------------------------------


class Dashboard(TimestampedModel):
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plus_dashboards")
    name = models.CharField(max_length=255)
    owned_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    access = models.PositiveSmallIntegerField(default=PUBLIC)
    projects = models.ManyToManyField("db.Project", blank=True, related_name="+", db_table="plus_dashboard_projects")
    # Filtre par équipe (extension plane-plus) : les projets de l'équipe s'ajoutent à la portée.
    teamspace = models.ForeignKey(Teamspace, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    filters = models.JSONField(default=dict, blank=True)
    pql_filters = models.JSONField(default=dict, blank=True)
    logo_props = models.JSONField(default=dict, blank=True)
    # Partage avec des membres précis (en plus de l'accès public à tout l'espace).
    shared_with = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name="+", db_table="plus_dashboard_members"
    )
    archived_at = models.DateTimeField(null=True, blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "plus_dashboards"
        ordering = ("name", "created_at")


class Widget(TimestampedModel):
    dashboard = models.ForeignKey(Dashboard, on_delete=models.CASCADE, related_name="widgets")
    name = models.CharField(max_length=255)
    chart_type = models.CharField(max_length=50)
    chart_model = models.CharField(max_length=20, default="BASIC")
    config = models.JSONField(default=dict, blank=True)
    x_axis_property = models.CharField(max_length=100, null=True, blank=True)
    x_axis_date_grouping = models.CharField(max_length=10, null=True, blank=True)
    y_axis_metric = models.CharField(max_length=50, null=True, blank=True)
    group_by = models.CharField(max_length=100, null=True, blank=True)
    width = models.PositiveIntegerField(default=6)
    height = models.PositiveIntegerField(default=4)
    x_axis_coord = models.PositiveIntegerField(default=0)
    y_axis_coord = models.PositiveIntegerField(default=0)
    filters = models.JSONField(default=dict, blank=True)
    pql_filters = models.JSONField(default=dict, blank=True)
    rich_filters = models.JSONField(default=dict, blank=True)
    last_used_filter = models.CharField(max_length=20, blank=True, default="rich_filters")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "plus_dashboard_widgets"
        ordering = ("y_axis_coord", "x_axis_coord", "created_at")


# --- 1.20 Versions ----------------------------------------------------------------------


class ReleaseTag(TimestampedModel):
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plus_release_tags")
    version = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    git_tag = models.CharField(max_length=255, blank=True, default="")
    commit_hash = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "plus_release_tags"
        ordering = ("-created_at",)
        constraints = [models.UniqueConstraint(fields=["workspace", "version"], name="plus_release_tag_unique")]


class ReleaseLabel(TimestampedModel):
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plus_release_labels")
    name = models.CharField(max_length=255)
    color = models.CharField(max_length=20, blank=True, default="#0ea5e9")
    sort_order = models.IntegerField(default=65535)

    class Meta:
        db_table = "plus_release_labels"
        ordering = ("sort_order", "name")
        constraints = [models.UniqueConstraint(fields=["workspace", "name"], name="plus_release_label_unique")]


class Release(TimestampedModel):
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plus_releases")
    name = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=RELEASE_STATUSES, default="unreleased")
    description_html = models.TextField(blank=True, default="")
    description_json = models.JSONField(null=True, blank=True)
    release_date = models.DateField(null=True, blank=True)
    target_date = models.DateField(null=True, blank=True)
    is_latest = models.BooleanField(default=False)
    is_prerelease = models.BooleanField(default=False)
    lead = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    tag = models.ForeignKey(ReleaseTag, null=True, blank=True, on_delete=models.SET_NULL, related_name="releases")
    labels = models.ManyToManyField(
        ReleaseLabel, blank=True, related_name="releases", db_table="plus_release_label_links"
    )
    # Projets de la version (extension plane-plus : le SDK ne les porte pas, une version peut en couvrir plusieurs).
    projects = models.ManyToManyField("db.Project", blank=True, related_name="+", db_table="plus_release_projects")
    external_source = models.CharField(max_length=255, null=True, blank=True)
    external_id = models.CharField(max_length=255, null=True, blank=True)
    # Notes de version (changelog du SDK : un par version, créé avec elle).
    changelog_html = models.TextField(blank=True, default="")
    changelog_json = models.JSONField(null=True, blank=True)
    changelog_updated_at = models.DateTimeField(null=True, blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "plus_releases"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "external_source", "external_id"],
                condition=Q(external_id__isnull=False),
                name="plus_release_external_unique",
            )
        ]


class ReleaseWorkItem(models.Model):
    release = models.ForeignKey(Release, on_delete=models.CASCADE, related_name="work_item_links")
    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "plus_release_work_items"
        constraints = [models.UniqueConstraint(fields=["release", "issue"], name="plus_release_issue_unique")]


class ReleaseComment(TimestampedModel):
    release = models.ForeignKey(Release, on_delete=models.CASCADE, related_name="comments")
    comment_html = models.TextField()
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="replies")
    is_resolved = models.BooleanField(default=False)
    edited_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "plus_release_comments"
        ordering = ("created_at",)


class ReleaseLink(TimestampedModel):
    release = models.ForeignKey(Release, on_delete=models.CASCADE, related_name="links")
    title = models.CharField(max_length=255, blank=True, default="")
    url = models.URLField(max_length=2000)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "plus_release_links"
        ordering = ("created_at",)
