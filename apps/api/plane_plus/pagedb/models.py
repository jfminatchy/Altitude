# SPDX-License-Identifier: AGPL-3.0-only
"""Données du lot 12 : une base = un tableau typé rattaché à une page.

Le contenu de la base n'est pas dans le document Yjs de la page : le bloc de l'éditeur ne porte que
l'identifiant de la base (`<database-component database_id="…">`). Deux personnes qui modifient la
base en même temps écrivent donc des valeurs (une cellule = une ligne de `plus_page_database_values`),
sans conflit de fusion du document. Aucune colonne n'est ajoutée aux tables de Plane.
"""

import uuid

from django.conf import settings
from django.db import models

TEXT, NUMBER, DATE, CHECKBOX = "text", "number", "date", "checkbox"
SELECT, MULTI_SELECT, PERSON, WORK_ITEM, URL = "select", "multi_select", "person", "work_item", "url"
COLUMN_TYPES = (
    (TEXT, "Texte"),
    (NUMBER, "Nombre"),
    (DATE, "Date"),
    (CHECKBOX, "Case à cocher"),
    (SELECT, "Sélection"),
    (MULTI_SELECT, "Multi-sélection"),
    (PERSON, "Personne"),
    (WORK_ITEM, "Tâche"),
    (URL, "URL"),
)


class TimestampedModel(models.Model):
    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        abstract = True


class PageDatabase(TimestampedModel):
    """Une base, rattachée à une page (ses droits sont ceux de la page).

    `view` : vue enregistrée, partagée par tous les lecteurs — {"layout": "table" | "board",
    "sorts": [{"column", "direction"}], "filters": [{"column", "operator", "value"}], "group_by"}.
    """

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="+")
    page = models.ForeignKey("db.Page", on_delete=models.CASCADE, related_name="plus_databases")
    name = models.CharField(max_length=255)
    view = models.JSONField(default=dict, blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "plus_page_databases"
        ordering = ("created_at",)


class PageDatabaseColumn(TimestampedModel):
    """Une colonne typée. `options` : choix d'une sélection [{"id", "label", "color"}]."""

    database = models.ForeignKey(PageDatabase, on_delete=models.CASCADE, related_name="columns")
    name = models.CharField(max_length=255)
    type = models.CharField(max_length=20, choices=COLUMN_TYPES, default=TEXT)
    options = models.JSONField(default=list, blank=True)
    position = models.FloatField(default=0)
    width = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        db_table = "plus_page_database_columns"
        ordering = ("position", "created_at")


class PageDatabaseRow(TimestampedModel):
    database = models.ForeignKey(PageDatabase, on_delete=models.CASCADE, related_name="rows")
    position = models.FloatField(default=0)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "plus_page_database_rows"
        ordering = ("position", "created_at")


class PageDatabaseValue(models.Model):
    """Une cellule : la valeur (JSON) d'une ligne pour une colonne. Pas de ligne = cellule vide."""

    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    row = models.ForeignKey(PageDatabaseRow, on_delete=models.CASCADE, related_name="values")
    column = models.ForeignKey(PageDatabaseColumn, on_delete=models.CASCADE, related_name="values")
    value = models.JSONField(null=True)

    class Meta:
        db_table = "plus_page_database_values"
        constraints = [models.UniqueConstraint(fields=["row", "column"], name="plus_page_database_value_unique")]
