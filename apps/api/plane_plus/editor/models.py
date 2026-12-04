# SPDX-License-Identifier: AGPL-3.0-only
"""Données du lot 7. Aucune colonne n'est ajoutée aux tables de Plane.

- Les versions des pages restent celles de Plane (`page_versions`, modèle PageVersion) ; on n'y
  ajoute qu'un journal des restaurations, qui sert aussi de « ticket » au serveur temps réel.
- Les liens page ↔ tâche : ceux qui viennent d'un bloc « tâche » de la page (tenus à jour à chaque
  enregistrement de la page) et ceux posés à la main par l'API (chemin du SDK plane-sdk).
- Les diagrammes Draw.io : une révision par enregistrement, jamais modifiée ensuite, pour qu'une
  ancienne version de la page retrouve le diagramme tel qu'il était.
"""

import secrets
import uuid

from django.conf import settings
from django.db import models

EMBED, MANUAL = "embed", "manual"
LINK_SOURCES = ((EMBED, "Bloc dans la page"), (MANUAL, "Lien posé à la main"))


def new_token():
    return secrets.token_urlsafe(32)


class TimestampedModel(models.Model):
    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        abstract = True


class PageVersionRestore(TimestampedModel):
    """4.4 : une restauration de version.

    `before` est la version qui garde le contenu d'avant la restauration ; `after` celle qui reçoit
    le contenu restauré (les enregistrements suivants de la même personne s'y ajoutent, comme Plane
    le fait pour toute version). `token` autorise le serveur temps réel, quelques minutes, à lire et
    enregistrer cette page pour appliquer la restauration.
    """

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="+")
    page = models.ForeignKey("db.Page", on_delete=models.CASCADE, related_name="plus_version_restores")
    version = models.ForeignKey("db.PageVersion", null=True, on_delete=models.SET_NULL, related_name="+")
    version_saved_at = models.DateTimeField()
    before = models.ForeignKey("db.PageVersion", null=True, on_delete=models.SET_NULL, related_name="+")
    after = models.ForeignKey("db.PageVersion", null=True, on_delete=models.SET_NULL, related_name="+")
    token = models.CharField(max_length=64, unique=True, default=new_token)
    applied_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "plus_page_version_restores"
        ordering = ("-created_at",)


class PageContentWrite(TimestampedModel):
    """Écriture du contenu d'une page par l'API (SDK, MCP, routes du wiki).

    Le contenu d'une page appartient au document du serveur temps réel : l'API lui demande de
    remplacer le corps (et le titre) du document, et il enregistre la page par les routes « ticket »
    (voir views.LiveTicket*), avec ce `token`, au nom de `created_by`. La ligne est effacée dès la
    réponse du serveur temps réel : elle ne sert que pendant l'écriture.
    """

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="+")
    page = models.ForeignKey("db.Page", on_delete=models.CASCADE, related_name="plus_content_writes")
    token = models.CharField(max_length=64, unique=True, default=new_token)
    applied_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "plus_page_content_writes"
        ordering = ("-created_at",)


class PageWorkItemLink(TimestampedModel):
    """4.5 : une page cite une tâche (bloc « tâche » dans son contenu, ou lien posé à la main)."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="+")
    page = models.ForeignKey("db.Page", on_delete=models.CASCADE, related_name="plus_work_item_links")
    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="plus_page_links")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="+")
    source = models.CharField(max_length=10, choices=LINK_SOURCES)

    class Meta:
        db_table = "plus_page_work_item_links"
        ordering = ("created_at",)
        constraints = [
            models.UniqueConstraint(fields=["page", "issue", "source"], name="plus_page_work_item_link_unique")
        ]


class PageDiagram(TimestampedModel):
    """7.8 : une révision d'un diagramme Draw.io d'une page.

    Le bloc de la page ne porte que l'identifiant de la révision. Le XML (source du diagramme) est
    ici ; l'image (SVG modifiable, qui contient aussi le XML) est un fichier joint de la page
    (`file_assets`, comme les images de l'éditeur).
    """

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="+")
    page = models.ForeignKey("db.Page", on_delete=models.CASCADE, related_name="plus_diagrams")
    title = models.CharField(max_length=255, blank=True, default="")
    xml = models.TextField()
    image = models.ForeignKey("db.FileAsset", null=True, on_delete=models.SET_NULL, related_name="+")
    previous = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "plus_page_diagrams"
        ordering = ("-created_at",)
