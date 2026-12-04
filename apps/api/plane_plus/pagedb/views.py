# SPDX-License-Identifier: AGPL-3.0-only
"""Vues du lot 12. Une même vue sert le front (session), l'API et le MCP (clé d'API).

allow_permission vérifie l'appartenance à l'espace ; le droit sur la base est celui de sa page
(plane_plus.wiki.access, dans services). Un refus de lecture répond 404.
"""

import json
import re

from django.http import HttpResponse
from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission

from plane_plus.core.api import PlusAPIView

from . import services

ALL_ROLES = [ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST]


class PageDbView(PlusAPIView):
    """Convertit les refus métier en réponses : 400 {"error": ...} ou 404."""

    def handle_exception(self, exc):
        if isinstance(exc, services.PageDbNotFound):
            return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        if isinstance(exc, services.PageDbError):
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return super().handle_exception(exc)


def _json_param(request, name):
    raw = request.query_params.get(name)
    if not raw:
        return None
    try:
        value = json.loads(raw)
    except ValueError as exc:
        raise services.PageDbError(f"Paramètre « {name} » : JSON invalide.") from exc
    if not isinstance(value, list):
        raise services.PageDbError(f"Paramètre « {name} » : une liste est attendue.")
    return value


def _truthy(request, name):
    return request.query_params.get(name, "").lower() in ("1", "true", "oui")


def _payload(request, database, level):
    """Base avec ses lignes. ?apply_view=true applique la vue enregistrée ; ?sorts=[…]&filters=[…] (JSON)
    appliquent un tri ou des filtres ponctuels, sans changer la vue."""
    sorts, filters = _json_param(request, "sorts"), _json_param(request, "filters")
    if sorts is not None or filters is not None:
        view = services.clean_view(request.user, database, {"sorts": sorts or [], "filters": filters or []})
        return services.database_payload(request.user, database, level, sorts=view["sorts"], filters=view["filters"])
    return services.database_payload(request.user, database, level, apply_view=_truthy(request, "apply_view"))


class PageDatabasesEndpoint(PageDbView):
    """Bases d'une page (in_page : le bloc est dans le contenu actuel) / crée une base."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, page_id):
        page, _ = services.readable_page(request.user, slug, page_id)
        return Response(services.databases_of_page(page))

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def post(self, request, slug, page_id):
        page, level = services.editable_page(request.user, slug, page_id)
        database = services.create_database(request.user, page, request.data)
        return Response(services.database_payload(request.user, database, level), status=status.HTTP_201_CREATED)


class DatabaseDetailEndpoint(PageDbView):
    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, database_id):
        database, level = services.get_database(request.user, slug, database_id)
        return Response(_payload(request, database, level))

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def patch(self, request, slug, database_id):
        database, level = services.get_database(request.user, slug, database_id, edit=True)
        services.update_database(request.user, database, request.data)
        return Response(services.database_payload(request.user, database, level, apply_view=True))

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def delete(self, request, slug, database_id):
        database, _ = services.get_database(request.user, slug, database_id, edit=True)
        services.delete_database(request.user, database)
        return Response(status=status.HTTP_204_NO_CONTENT)


class DatabaseDuplicateEndpoint(PageDbView):
    """Copie la base (colonnes, lignes, vue) dans une page que l'on peut modifier : {"page_id"}."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def post(self, request, slug, database_id):
        database, _ = services.get_database(request.user, slug, database_id)
        page, level = services.editable_page(request.user, slug, request.data.get("page_id") or database.page_id)
        copy = services.duplicate_database(request.user, database, page)
        return Response(services.database_payload(request.user, copy, level), status=status.HTTP_201_CREATED)


class DatabaseColumnsEndpoint(PageDbView):
    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def post(self, request, slug, database_id):
        database, _ = services.get_database(request.user, slug, database_id, edit=True)
        column = services.add_column(request.user, database, request.data)
        return Response(services.column_payload(column), status=status.HTTP_201_CREATED)


class DatabaseColumnDetailEndpoint(PageDbView):
    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def patch(self, request, slug, database_id, column_id):
        database, _ = services.get_database(request.user, slug, database_id, edit=True)
        column = services.update_column(request.user, database, services.get_column(database, column_id), request.data)
        return Response(services.column_payload(column))

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def delete(self, request, slug, database_id, column_id):
        database, _ = services.get_database(request.user, slug, database_id, edit=True)
        services.delete_column(request.user, database, services.get_column(database, column_id))
        return Response(status=status.HTTP_204_NO_CONTENT)


class DatabaseRowsEndpoint(PageDbView):
    """Lignes (mêmes paramètres que la base) / ajoute {"values": {colonne: valeur}} ou {"rows": [...]}."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, database_id):
        database, level = services.get_database(request.user, slug, database_id)
        return Response(_payload(request, database, level)["rows"])

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def post(self, request, slug, database_id):
        database, _ = services.get_database(request.user, slug, database_id, edit=True)
        many = "rows" in request.data
        rows = services.add_rows(request.user, database, request.data["rows"] if many else [dict(request.data)])
        payload = [services.single_row_payload(row) for row in rows]
        return Response(payload if many else payload[0], status=status.HTTP_201_CREATED)


class DatabaseRowsDeleteEndpoint(PageDbView):
    """Supprime plusieurs lignes : {"ids": [...]}."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def post(self, request, slug, database_id):
        database, _ = services.get_database(request.user, slug, database_id, edit=True)
        return Response({"deleted": services.delete_rows(request.user, database, request.data.get("ids"))})


class DatabaseRowDetailEndpoint(PageDbView):
    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, database_id, row_id):
        database, _ = services.get_database(request.user, slug, database_id)
        return Response(services.single_row_payload(services.get_row(database, row_id)))

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def patch(self, request, slug, database_id, row_id):
        database, _ = services.get_database(request.user, slug, database_id, edit=True)
        row = services.update_row(request.user, database, services.get_row(database, row_id), request.data)
        return Response(services.single_row_payload(row))

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def delete(self, request, slug, database_id, row_id):
        database, _ = services.get_database(request.user, slug, database_id, edit=True)
        services.delete_rows(request.user, database, [services.get_row(database, row_id).id])
        return Response(status=status.HTTP_204_NO_CONTENT)


class DatabaseExportEndpoint(PageDbView):
    """CSV de la base. ?delimiter=; (Excel en français), ?apply_view=true, ?format=json → {"name", "csv"}."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, database_id):
        database, _ = services.get_database(request.user, slug, database_id)
        delimiter = request.query_params.get("delimiter") or ","
        delimiter = "\t" if delimiter in ("tab", "\\t") else delimiter
        text = services.export_csv(
            request.user, database, delimiter=delimiter, apply_view=_truthy(request, "apply_view")
        )
        if request.query_params.get("format") == "json":
            return Response({"name": database.name, "csv": text})
        filename = re.sub(r"[^\w\- ]+", "_", database.name).strip() or "base"
        response = HttpResponse("﻿" + text, content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{filename}.csv"'
        return response


class DatabaseImportEndpoint(PageDbView):
    """Ajoute les lignes d'un CSV : {"csv": "...", "create_columns"?: true} ou un fichier « file »."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def post(self, request, slug, database_id):
        database, _ = services.get_database(request.user, slug, database_id, edit=True)
        upload = request.FILES.get("file")
        if upload is not None and upload.size > services.MAX_CSV_BYTES:
            raise services.PageDbError("Le CSV dépasse 2 Mo.")
        text = upload.read().decode("utf-8-sig", errors="replace") if upload else request.data.get("csv")
        create = request.data.get("create_columns", True) not in (False, "false", "0")
        result = services.import_csv(request.user, database, text, create_columns=create)
        return Response(result, status=status.HTTP_201_CREATED)


class DatabasePeopleEndpoint(PageDbView):
    """Membres de l'espace pour une colonne « personne » (?search=)."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, database_id):
        database, _ = services.get_database(request.user, slug, database_id)
        return Response(services.search_people(database, request.query_params.get("search", "").strip()))


class DatabaseWorkItemsEndpoint(PageDbView):
    """Tâches lisibles pour une colonne « tâche » (?search=PRJ-12 ou mot du titre)."""

    @allow_permission(ALL_ROLES, level="WORKSPACE")
    def get(self, request, slug, database_id):
        database, _ = services.get_database(request.user, slug, database_id)
        return Response(services.search_work_items(request.user, database, request.query_params.get("search", "")))
