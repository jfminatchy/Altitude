# SPDX-License-Identifier: AGPL-3.0-only
"""Modèles pydantic du SDK plane-sdk 0.3.3 pour le lot 4, recopiés à l'identique pour les tests.

Source : plane/models/workspace_project_states.py, milestones.py et projects.py (ProjectFeature)
du paquet plane-sdk==0.3.3 (~/apps/plane-sdk-ref/plane/). Voir sdk_models.py pour la raison.
"""

from pydantic import BaseModel, ConfigDict

from .sdk_models import PaginatedResponse


class WorkspaceProjectState(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    name: str | None = None
    color: str | None = None
    group: str | None = None
    sequence: float | None = None
    default: bool | None = None
    description: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    workspace: str | None = None


class CreateWorkspaceProjectState(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    name: str
    color: str | None = None
    group: str | None = None
    sequence: float | None = None
    default: bool | None = None
    description: str | None = None


class Milestone(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    title: str
    target_date: str | None = None
    external_source: str | None = None
    external_id: str | None = None
    created_at: str | None = None
    updated_at: str | None = None


class CreateMilestone(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    title: str
    target_date: str | None = None
    external_source: str | None = None
    external_id: str | None = None


class UpdateMilestone(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    title: str | None = None
    target_date: str | None = None
    external_source: str | None = None
    external_id: str | None = None


class MilestoneWorkItem(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: str | None = None
    issue: str | None = None
    milestone: str | None = None


class PaginatedMilestoneResponse(PaginatedResponse):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    results: list[Milestone]


class PaginatedMilestoneWorkItemResponse(PaginatedResponse):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    results: list[MilestoneWorkItem]


class ProjectFeature(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    epics: bool | None = None
    modules: bool | None = None
    cycles: bool | None = None
    views: bool | None = None
    pages: bool | None = None
    intakes: bool | None = None
    work_item_types: bool | None = None
    workflows: bool | None = None
    parallel_cycles: bool | None = None
    project_updates: bool | None = None
