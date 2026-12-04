# SPDX-License-Identifier: AGPL-3.0-only
"""Données du lot 6.

Une page du wiki est une page de Plane (table `pages`) avec `is_global = True` et sans lien
`project_pages` : on réutilise le modèle, l'éditeur et le serveur temps réel de Plane. La
hiérarchie (4.8) utilise la colonne `pages.parent_id` qui existe déjà dans Plane.

Les tables ci-dessous ne portent que ce que Plane n'a pas : collections, rangement des pages
dans les collections, partages nominatifs. Aucune colonne n'est ajoutée aux tables de Plane.
"""

import uuid

from django.conf import settings
from django.db import models

# Niveaux d'accès, même échelle que le SDK plane-sdk (CollectionMemberAccessEnum).
VIEW, COMMENT, EDIT = 0, 1, 2
ACCESS_LEVEL_CHOICES = ((VIEW, "Lecture"), (COMMENT, "Commentaire"), (EDIT, "Modification"))

# Visibilité d'une collection (CollectionAccessEnum du SDK).
PUBLIC, PRIVATE = 0, 1
COLLECTION_ACCESS_CHOICES = ((PUBLIC, "Publique"), (PRIVATE, "Privée"))

DEFAULT_SORT_ORDER = 65535


class TimestampedModel(models.Model):
    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        abstract = True


class WikiCollection(TimestampedModel):
    """4.2 : collection du wiki, qui regroupe des pages de l'espace de travail.

    Publique : visible de tous les membres de l'espace. Privée : visible de son propriétaire et
    de ses membres seulement. La visibilité est fixée à la création (comme dans le SDK).
    """

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plus_wiki_collections")
    name = models.CharField(max_length=255)
    access = models.PositiveSmallIntegerField(choices=COLLECTION_ACCESS_CHOICES, default=PUBLIC)
    owned_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    logo_props = models.JSONField(default=dict, blank=True)
    sort_order = models.FloatField(default=DEFAULT_SORT_ORDER)

    class Meta:
        db_table = "plus_wiki_collections"
        ordering = ("sort_order", "created_at")

    def __str__(self):
        return self.name


class WikiCollectionMember(TimestampedModel):
    """4.2 : membre d'une collection, avec son niveau d'accès aux pages publiques qu'elle contient."""

    collection = models.ForeignKey(WikiCollection, on_delete=models.CASCADE, related_name="members")
    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    access = models.PositiveSmallIntegerField(choices=ACCESS_LEVEL_CHOICES, default=VIEW)
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="+")

    class Meta:
        db_table = "plus_wiki_collection_members"
        constraints = [
            models.UniqueConstraint(fields=["collection", "member"], name="plus_wiki_collection_member_unique")
        ]
        ordering = ("created_at",)


class WikiPageCollection(TimestampedModel):
    """4.2 : rangement d'une page du wiki dans une collection (une collection au plus par page).

    Une sous-page est toujours rangée dans la collection de sa page parente : déplacer une page
    d'une collection à l'autre déplace toute sa descendance.
    """

    page = models.OneToOneField("db.Page", on_delete=models.CASCADE, related_name="plus_collection_link")
    collection = models.ForeignKey(WikiCollection, on_delete=models.CASCADE, related_name="page_links")
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="+")
    sort_order = models.FloatField(default=DEFAULT_SORT_ORDER)

    class Meta:
        db_table = "plus_wiki_page_collections"
        ordering = ("sort_order", "created_at")


class PageShare(TimestampedModel):
    """4.9 : page (du wiki ou d'un projet) partagée avec une personne précise, en lecture ou en modification.

    Le partage s'ajoute aux droits de Plane, il ne les retire jamais. Il ne vaut que tant que la
    personne reste membre de l'espace (et du projet, pour une page de projet).
    """

    page = models.ForeignKey("db.Page", on_delete=models.CASCADE, related_name="plus_shares")
    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    access = models.PositiveSmallIntegerField(choices=ACCESS_LEVEL_CHOICES, default=VIEW)
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="+")

    class Meta:
        db_table = "plus_page_shares"
        constraints = [models.UniqueConstraint(fields=["page", "member"], name="plus_page_share_unique")]
        ordering = ("created_at",)
