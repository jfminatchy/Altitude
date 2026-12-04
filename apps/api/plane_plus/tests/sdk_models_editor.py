# SPDX-License-Identifier: AGPL-3.0-only
"""Modèles pydantic recopiés de plane-sdk 0.3.3 (plane/models/work_item_pages.py et pagination.py).

Le SDK s'installe sous le nom de paquet `plane`, le même que l'API : on recopie ses modèles pour
vérifier que nos réponses s'y valident exactement comme le SDK le fera.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict

from .sdk_models import PaginatedResponse


class WorkItemPageLite(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    name: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    created_by: str | None = None
    is_global: bool | None = None
    logo_props: Any | None = None


class WorkItemPage(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    page: WorkItemPageLite | None = None
    issue: str | None = None
    project: str | None = None
    workspace: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    created_by: str | None = None


class CreateWorkItemPage(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    page_id: str


class PaginatedWorkItemPageResponse(PaginatedResponse):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    results: list[WorkItemPage]
