# SPDX-License-Identifier: AGPL-3.0-only
from django.core.management.base import BaseCommand

from plane.db.models import Workspace

from plane_plus.pagesearch.indexing import reindex_all, reindex_stale


class Command(BaseCommand):
    help = "Réindexe les pages pour la recherche plein texte (toutes avec --all, sinon celles en retard)."

    def add_arguments(self, parser):
        parser.add_argument("--all", action="store_true", help="tout réindexer")
        parser.add_argument("--workspace", help="slug d'un espace de travail")

    def handle(self, *args, **options):
        workspace_id = None
        if options.get("workspace"):
            workspace_id = Workspace.objects.get(slug=options["workspace"]).id
        count = reindex_all(workspace_id) if options["all"] else reindex_stale(workspace_id)
        self.stdout.write(f"{count} page(s) indexée(s).")
