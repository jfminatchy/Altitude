# SPDX-License-Identifier: AGPL-3.0-only
"""3.5 : automatisations « quand (déclencheur + conditions) alors (actions) ».

Même structure que l'API de la version payante de Plane (SDK plane-sdk, api/v2/automations) : une
automatisation est un petit graphe de nœuds (déclencheur, condition, action) reliés par des liens.
Les règles de l'écran (« quand… si… alors… ») sont un graphe linéaire : déclencheur -> condition -> actions.
"""

import uuid

from django.conf import settings
from django.db import models

STATUSES = ("draft", "published", "disabled")
NODE_TYPES = ("trigger", "condition", "action")
RUN_STATUSES = ("running", "succeeded", "failed", "skipped")


class Stamped(models.Model):
    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        abstract = True


class Automation(Stamped):
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plus_automations")
    # Automatisation d'un projet ; sans projet, automatisation de l'espace (limitée à project_ids si non vide).
    project = models.ForeignKey(
        "db.Project", null=True, blank=True, on_delete=models.CASCADE, related_name="plus_automations"
    )
    project_ids = models.JSONField(default=list, blank=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    scope = models.CharField(max_length=30, default="WorkItem")
    status = models.CharField(max_length=20, default="draft")
    is_enabled = models.BooleanField(default=False)
    run_count = models.PositiveIntegerField(default=0)
    last_run_at = models.DateTimeField(null=True, blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "plus_automations"
        ordering = ("created_at",)
        indexes = [models.Index(fields=["workspace", "project", "is_enabled"], name="plus_autom_ws_proj_on")]

    def __str__(self):
        return self.name


class AutomationNode(Stamped):
    automation = models.ForeignKey(Automation, on_delete=models.CASCADE, related_name="nodes")
    node_type = models.CharField(max_length=20)
    handler_name = models.CharField(max_length=60)
    name = models.CharField(max_length=255)
    config = models.JSONField(default=dict, blank=True)
    is_enabled = models.BooleanField(default=True)
    last_triggered_at = models.DateTimeField(null=True, blank=True)
    # Secret du déclencheur « webhook_received » (jamais renvoyé, sauf à sa régénération).
    webhook_secret = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        db_table = "plus_automation_nodes"
        ordering = ("created_at",)


class AutomationEdge(Stamped):
    automation = models.ForeignKey(Automation, on_delete=models.CASCADE, related_name="edges")
    source_node = models.ForeignKey(AutomationNode, on_delete=models.CASCADE, related_name="outgoing")
    target_node = models.ForeignKey(AutomationNode, on_delete=models.CASCADE, related_name="incoming")
    execution_order = models.IntegerField(default=0)

    class Meta:
        db_table = "plus_automation_edges"
        ordering = ("execution_order", "created_at")


class AutomationRun(models.Model):
    """Une exécution (historique) : l'événement déclencheur, la tâche concernée, le résultat."""

    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    automation = models.ForeignKey(Automation, on_delete=models.CASCADE, related_name="runs")
    event_id = models.UUIDField(null=True, blank=True)
    event_name = models.CharField(max_length=100, blank=True, default="")
    work_item = models.ForeignKey(
        "db.Issue", null=True, blank=True, on_delete=models.SET_NULL, related_name="+", db_constraint=False
    )
    work_item_label = models.CharField(max_length=300, blank=True, default="")
    status = models.CharField(max_length=20, default="running")
    message = models.TextField(blank=True, default="")
    depth = models.PositiveSmallIntegerField(default=1)
    actions_done = models.PositiveSmallIntegerField(default=0)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "plus_automation_runs"
        ordering = ("-started_at",)
        indexes = [models.Index(fields=["automation", "work_item", "started_at"], name="plus_autom_run_item")]


class AutomationActivity(models.Model):
    """Journal d'une automatisation : ses modifications et chaque étape de ses exécutions (format du SDK)."""

    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    automation = models.ForeignKey(Automation, on_delete=models.CASCADE, related_name="activities")
    run = models.ForeignKey(AutomationRun, null=True, blank=True, on_delete=models.CASCADE, related_name="steps")
    node = models.ForeignKey(AutomationNode, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    edge = models.ForeignKey(AutomationEdge, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    verb = models.CharField(max_length=60)
    field = models.CharField(max_length=60, blank=True, default="")
    old_value = models.TextField(blank=True, default="")
    new_value = models.TextField(blank=True, default="")
    old_identifier = models.UUIDField(null=True, blank=True)
    new_identifier = models.UUIDField(null=True, blank=True)
    epoch = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "plus_automation_activities"
        ordering = ("-created_at",)
