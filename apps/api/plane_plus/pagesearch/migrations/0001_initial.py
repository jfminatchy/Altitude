# SPDX-License-Identifier: AGPL-3.0-only

import uuid

import django.contrib.postgres.indexes
import django.contrib.postgres.search
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def index_existing_pages(apps, schema_editor):
    """Indexe les pages qui existent déjà (le signal ne couvre que les pages enregistrées ensuite)."""
    from django.contrib.postgres.search import SearchVector

    from plane_plus.pagesearch.text import fold, html_to_text

    Page = apps.get_model("db", "Page")
    PageSearchIndex = apps.get_model("plus_pagesearch", "PageSearchIndex")
    rows = []
    for page in Page.objects.filter(deleted_at__isnull=True).iterator(chunk_size=500):
        content = html_to_text(page.description_html)
        rows.append(
            PageSearchIndex(
                page_id=page.pk,
                workspace_id=page.workspace_id,
                title=page.name or "",
                content=content,
                title_folded=fold(page.name or ""),
                content_folded=fold(content),
            )
        )
        if len(rows) >= 500:
            PageSearchIndex.objects.bulk_create(rows, ignore_conflicts=True)
            rows = []
    if rows:
        PageSearchIndex.objects.bulk_create(rows, ignore_conflicts=True)
    PageSearchIndex.objects.update(
        search_vector=SearchVector("title", config="french", weight="A")
        + SearchVector("content", config="french", weight="B")
        + SearchVector("title_folded", config="simple", weight="A")
        + SearchVector("content_folded", config="simple", weight="B")
    )


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("db", "0125_reset_project_deploy_board_identity"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="PageSearchIndex",
            fields=[
                (
                    "page",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        primary_key=True,
                        related_name="plus_search_index",
                        serialize=False,
                        to="db.page",
                    ),
                ),
                ("title", models.TextField(blank=True, default="")),
                ("content", models.TextField(blank=True, default="")),
                ("title_folded", models.TextField(blank=True, default="")),
                ("content_folded", models.TextField(blank=True, default="")),
                ("search_vector", django.contrib.postgres.search.SearchVectorField(null=True)),
                ("indexed_at", models.DateTimeField(auto_now=True)),
                (
                    "workspace",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE, related_name="+", to="db.workspace"
                    ),
                ),
            ],
            options={
                "db_table": "plus_page_search_index",
                "indexes": [
                    django.contrib.postgres.indexes.GinIndex(
                        fields=["search_vector"], name="plus_page_search_vector_idx"
                    ),
                    models.Index(fields=["workspace"], name="plus_page_search_ws_idx"),
                ],
            },
        ),
        migrations.CreateModel(
            name="PageView",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("date", models.DateField()),
                ("viewed_at", models.DateTimeField()),
                ("last_viewed_at", models.DateTimeField()),
                (
                    "page",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE, related_name="plus_views", to="db.page"
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE, related_name="+", to=settings.AUTH_USER_MODEL
                    ),
                ),
                (
                    "workspace",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE, related_name="+", to="db.workspace"
                    ),
                ),
            ],
            options={
                "db_table": "plus_page_views",
                "indexes": [
                    models.Index(fields=["workspace", "date"], name="plus_page_view_ws_date_idx"),
                    models.Index(fields=["page", "date"], name="plus_page_view_page_date_idx"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("page", "user", "date"), name="plus_page_view_unique_day")
                ],
            },
        ),
        migrations.RunPython(index_existing_pages, migrations.RunPython.noop),
    ]
