# SPDX-License-Identifier: AGPL-3.0-only
"""Lot 9 (5.4) : fiches clients de l'espace de travail.

Les champs reprennent le format du SDK plane-sdk (models/customers.py) pour que le SDK et les
outils MCP officiels `customer`, `customer_property` et `customer_request` fonctionnent tels quels.
Champs propres au fork : contact_name, phone, email_domains (rapprochement des demandes entrantes).
"""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class TimestampedModel(models.Model):
    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        abstract = True


class Customer(TimestampedModel):
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plus_customers")
    name = models.CharField(max_length=255)
    # Notes libres (éditeur de Plane) ; description_stripped : texte brut pour la recherche.
    description_html = models.TextField(blank=True, default="")
    description_stripped = models.TextField(blank=True, default="")
    email = models.CharField(max_length=255, blank=True, default="")
    website_url = models.CharField(max_length=800, blank=True, default="")
    logo_props = models.JSONField(default=dict, blank=True)
    # « domain » est le secteur d'activité dans Plane (libellé « Industry »), pas un nom de domaine.
    domain = models.CharField(max_length=255, blank=True, default="")
    employees = models.PositiveIntegerField(null=True, blank=True)
    stage = models.CharField(max_length=50, blank=True, default="")
    contract_status = models.CharField(max_length=50, blank=True, default="")
    revenue = models.CharField(max_length=100, blank=True, default="")
    external_source = models.CharField(max_length=255, null=True, blank=True)
    external_id = models.CharField(max_length=255, null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    # Propres au fork
    contact_name = models.CharField(max_length=255, blank=True, default="")
    phone = models.CharField(max_length=50, blank=True, default="")
    # Domaines de messagerie rattachés au client (« acme.fr ») : une demande dont le demandeur
    # écrit depuis l'un d'eux (ou un sous-domaine) est rattachée au client.
    email_domains = models.JSONField(default=list, blank=True)

    class Meta:
        db_table = "plus_customers"
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "external_source", "external_id"],
                condition=Q(external_source__isnull=False, external_id__isnull=False),
                name="plus_customer_unique_external",
            )
        ]


class CustomerProperty(TimestampedModel):
    TEXT = "TEXT"
    DATETIME = "DATETIME"
    DECIMAL = "DECIMAL"
    BOOLEAN = "BOOLEAN"
    OPTION = "OPTION"
    RELATION = "RELATION"
    URL = "URL"
    EMAIL = "EMAIL"
    FILE = "FILE"
    TYPES = (TEXT, DATETIME, DECIMAL, BOOLEAN, OPTION, RELATION, URL, EMAIL, FILE)
    RELATION_TYPES = ("ISSUE", "USER")

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plus_customer_properties")
    name = models.CharField(max_length=255)
    display_name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    logo_props = models.JSONField(default=dict, blank=True)
    sort_order = models.FloatField(default=65535)
    property_type = models.CharField(max_length=20, choices=[(t, t) for t in TYPES])
    relation_type = models.CharField(max_length=20, null=True, blank=True)
    is_required = models.BooleanField(default=False)
    default_value = models.JSONField(default=list, blank=True)
    settings = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)
    is_multi = models.BooleanField(default=False)
    validation_rules = models.JSONField(default=dict, blank=True)
    external_source = models.CharField(max_length=255, null=True, blank=True)
    external_id = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        db_table = "plus_customer_properties"
        ordering = ("sort_order", "created_at")


class CustomerPropertyOption(TimestampedModel):
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="+")
    property = models.ForeignKey(CustomerProperty, on_delete=models.CASCADE, related_name="options")
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    sort_order = models.FloatField(default=65535)
    logo_props = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)
    is_default = models.BooleanField(default=False)
    external_source = models.CharField(max_length=255, null=True, blank=True)
    external_id = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        db_table = "plus_customer_property_options"
        ordering = ("sort_order", "created_at")


class CustomerPropertyValue(TimestampedModel):
    """Valeurs d'un client pour une propriété : liste de chaînes, quel que soit le type (format du SDK)."""

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="property_values")
    property = models.ForeignKey(CustomerProperty, on_delete=models.CASCADE, related_name="values")
    values = models.JSONField(default=list)

    class Meta:
        db_table = "plus_customer_property_values"
        constraints = [models.UniqueConstraint(fields=["customer", "property"], name="plus_customer_value_unique")]


class CustomerRequest(TimestampedModel):
    """Demande d'un client : saisie à la main, ou créée quand une demande entrante est rattachée au client."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="+")
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="requests")
    name = models.CharField(max_length=255)
    description_html = models.TextField(blank=True, default="")
    link = models.CharField(max_length=800, blank=True, default="")
    # Demande entrante (Intake de Plane) d'origine, si elle vient d'un formulaire ou d'un e-mail.
    intake_issue = models.ForeignKey(
        "db.IntakeIssue", null=True, blank=True, on_delete=models.SET_NULL, related_name="plus_customer_requests"
    )
    source_email = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "plus_customer_requests"
        ordering = ("-created_at",)


class CustomerWorkItem(TimestampedModel):
    """Lien client ↔ tâche, éventuellement par l'une de ses demandes."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="+")
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="work_item_links")
    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="plus_customer_links")
    customer_request = models.ForeignKey(
        CustomerRequest, null=True, blank=True, on_delete=models.CASCADE, related_name="work_item_links"
    )

    class Meta:
        db_table = "plus_customer_work_items"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "issue"],
                condition=Q(customer_request__isnull=True),
                name="plus_customer_issue_unique",
            ),
            models.UniqueConstraint(
                fields=["customer", "issue", "customer_request"],
                condition=Q(customer_request__isnull=False),
                name="plus_customer_request_issue_unique",
            ),
        ]
