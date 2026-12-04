# SPDX-License-Identifier: AGPL-3.0-only
"""Modèles pydantic du SDK plane-sdk 0.3.3, recopiés à l'identique pour les tests.

Le SDK s'installe sous le nom de paquet `plane`, le même que l'API de Plane : on ne peut pas
l'importer dans le conteneur de l'API. Source : plane/models/pagination.py, pages.py et
collections.py du paquet plane-sdk==0.3.3 (~/apps/plane-sdk-ref/plane/).
"""

from enum import IntEnum
from typing import Any

from pydantic import BaseModel, ConfigDict


class PaginatedResponse(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    grouped_by: str | None = None
    sub_grouped_by: str | None = None
    total_count: int
    next_cursor: str
    prev_cursor: str
    next_page_results: bool
    prev_page_results: bool
    count: int
    total_pages: int
    total_results: int
    extra_stats: str | None = None


class Page(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    name: str | None = None
    description_stripped: str | None = None
    description_html: str | None = None
    description_binary: str | None = None
    description: dict | str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    owned_by: str | None = None
    anchor: str | None = None
    workspace: str | None = None
    projects: list[str] | None = None
    access: int | None = None
    is_locked: bool | None = None
    archived_at: str | None = None
    parent_id: str | None = None
    collection_id: str | None = None
    page_collection_id: str | None = None


class UpdatePage(BaseModel):
    """Corps de update_workspace_page / update_project_page (PUT), envoyé par
    model_dump(exclude_none=True, mode="json")."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    name: str | None = None
    description_html: str | None = None
    access: int | None = None
    color: str | None = None
    is_locked: bool | None = None
    archived_at: str | None = None
    view_props: Any | None = None
    logo_props: Any | None = None
    external_id: str | None = None
    external_source: str | None = None


class PaginatedPageResponse(PaginatedResponse):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    results: list[Page]


class CollectionAccessEnum(IntEnum):
    PUBLIC = 0
    PRIVATE = 1


class CollectionMemberAccessEnum(IntEnum):
    VIEW = 0
    COMMENT = 1
    EDIT = 2


class Collection(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    name: str | None = None
    owned_by_id: str | None = None
    access: CollectionAccessEnum | None = None
    current_user_access: CollectionMemberAccessEnum | None = None
    has_pages: bool | None = None
    is_default: bool | None = None
    is_global: bool | None = None
    logo_props: Any | None = None
    sort_order: float | None = None
    workspace: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    created_by: str | None = None
    updated_by: str | None = None


class CollectionMember(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    collection: str | None = None
    member: str | None = None
    access: CollectionMemberAccessEnum | None = None
    workspace: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    created_by: str | None = None
    updated_by: str | None = None


class CollectionPage(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    collection: str | None = None
    page: str | None = None
    workspace: str | None = None
    sort_order: float | None = None
    created_at: str | None = None
    updated_at: str | None = None
    created_by: str | None = None
    updated_by: str | None = None


class CollectionBranchPage(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    page_collection_id: str | None = None
    collection_id: str | None = None
    parent_id: str | None = None
    sort_order: float | None = None
    page: dict[str, Any] | None = None


class CollectionPageSearchResult(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    name: str | None = None
    logo_props: Any | None = None


class PaginatedCollectionPageResponse(PaginatedResponse):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    results: list[CollectionBranchPage]
