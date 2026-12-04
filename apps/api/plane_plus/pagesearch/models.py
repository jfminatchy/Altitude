# SPDX-License-Identifier: AGPL-3.0-only
import uuid

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVectorField
from django.db import models


class PageSearchIndex(models.Model):
    """Texte indexé d'une page (wiki ou projet) pour la recherche plein texte (4.7).

    Une ligne par page, tenue à jour par signal quand la page change (plane_plus.pagesearch.signals),
    rattrapée chaque nuit. Aucune colonne n'est ajoutée à la table `pages` de Plane.

    Le vecteur réunit deux configurations de PostgreSQL :
    - `french` sur le texte d'origine : racines des mots (« procédures » trouve « procédure ») ;
    - `simple` sur le texte sans accents ni majuscules : mots exacts, insensible aux accents
      (« equipe » trouve « équipe »).
    Le titre pèse plus que le contenu (poids A contre B).
    """

    page = models.OneToOneField("db.Page", on_delete=models.CASCADE, primary_key=True, related_name="plus_search_index")
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="+")
    title = models.TextField(blank=True, default="")
    content = models.TextField(blank=True, default="")
    title_folded = models.TextField(blank=True, default="")
    content_folded = models.TextField(blank=True, default="")
    search_vector = SearchVectorField(null=True)
    indexed_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "plus_page_search_index"
        indexes = [
            GinIndex(fields=["search_vector"], name="plus_page_search_vector_idx"),
            models.Index(fields=["workspace"], name="plus_page_search_ws_idx"),
        ]


class PageView(models.Model):
    """Consultation d'une page par une personne, un jour donné (4.12).

    Au plus une ligne par page, personne et jour (dans le fuseau de la personne) : rouvrir la page
    le même jour met seulement à jour `last_viewed_at`.
    """

    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    page = models.ForeignKey("db.Page", on_delete=models.CASCADE, related_name="plus_views")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="+")
    date = models.DateField()
    viewed_at = models.DateTimeField()
    last_viewed_at = models.DateTimeField()

    class Meta:
        db_table = "plus_page_views"
        constraints = [models.UniqueConstraint(fields=["page", "user", "date"], name="plus_page_view_unique_day")]
        indexes = [
            models.Index(fields=["workspace", "date"], name="plus_page_view_ws_date_idx"),
            models.Index(fields=["page", "date"], name="plus_page_view_page_date_idx"),
        ]
