# SPDX-License-Identifier: AGPL-3.0-only
"""Modèles pydantic du SDK plane-sdk 0.3.3, recopiés à l'identique (lot 11).

Sources : plane/models/v2/common.py (enveloppes), audit_logs.py, automations.py du paquet plane-sdk==0.3.3
(~/apps/plane-sdk-ref/plane/). Le SDK s'appelle « plane » comme l'API : il ne peut pas être importé ici.
"""

from datetime import datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T", bound=BaseModel)


class OffsetStyle(BaseModel):
    style: Literal["offset"]


class CursorStyle(BaseModel):
    style: Literal["cursor"]


class OffsetPage(BaseModel, Generic[T]):
    model_config = ConfigDict(extra="allow")

    data: list[T]
    pagination: OffsetStyle
    next: int | None = None
    previous: int | None = None
    total_count: int | None = None


class CursorPage(BaseModel, Generic[T]):
    model_config = ConfigDict(extra="allow")

    data: list[T]
    pagination: CursorStyle
    has_more: bool = False
    next_cursor: str | None = None


ActorType = Literal["user", "api_token", "system", "anonymous"]
AuditCategory = Literal[
    "auth", "member", "role", "settings", "integration", "webhook", "security", "instance", "project"
]
AuditOutcome = Literal["success", "failure"]
AuditLogSource = Literal["platform", "api", "graphql", "auth", "system"]


class AuditLog(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    actor_display_name: str | None = None
    actor_email: str | None = None
    actor_id: str | None = None
    actor_type: ActorType | None = None
    category: AuditCategory | None = None
    created_at: datetime | None = None
    event_id: str | None = None
    event_name: str | None = None
    ip_address: str | None = None
    metadata: Any | None = None
    new_value: Any | None = None
    old_value: Any | None = None
    outcome: AuditOutcome | None = None
    project_id: str | None = None
    reason: str | None = None
    sequence_number: int | None = None
    source: AuditLogSource | None = None
    target_display_name: str | None = None
    target_id: str | None = None
    target_type: str | None = None
    user_agent: str | None = None
    workspace_id: str | None = None


AutomationStatus = Literal["draft", "published", "disabled"]
NodeType = Literal["trigger", "action", "condition"]


class Automation(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    bot_user_id: str | None = None
    created_at: datetime | None = None
    created_by_id: str | None = None
    current_version_id: str | None = None
    description: str | None = None
    is_enabled: bool | None = None
    is_global: bool | None = None
    last_run_at: datetime | None = None
    name: str | None = None
    project_ids: list[str] | None = None
    run_count: int | None = None
    scope: str | None = None
    status: AutomationStatus | None = None
    updated_at: datetime | None = None


class CreateAutomation(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    scope: str
    description: str | None = None
    project_ids: list[str] | None = None


class SetAutomationStatus(BaseModel):
    model_config = ConfigDict(extra="ignore")

    is_enabled: bool


class AutomationEdge(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    created_at: datetime | None = None
    created_by_id: str | None = None
    execution_order: int | None = None
    source_node_id: str | None = None
    target_node_id: str | None = None
    updated_at: datetime | None = None
    version_id: str | None = None


class CreateAutomationEdge(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source_node_id: str
    target_node_id: str
    execution_order: int | None = None


class AutomationNode(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    config: Any = None
    created_at: datetime | None = None
    created_by_id: str | None = None
    handler_name: str | None = None
    is_enabled: bool | None = None
    last_triggered_at: datetime | None = None
    name: str | None = None
    next_scheduled_at: datetime | None = None
    node_type: NodeType | None = None
    updated_at: datetime | None = None
    version_id: str | None = None


class CreateAutomationNode(BaseModel):
    model_config = ConfigDict(extra="ignore")

    handler_name: str
    name: str
    node_type: NodeType
    config: Any = None
    is_enabled: bool | None = None


class AutomationWebhookSecret(BaseModel):
    model_config = ConfigDict(extra="allow")

    secret: str | None = None


class AutomationActivity(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    actor_id: str | None = None
    automation_edge_id: str | None = None
    automation_id: str | None = None
    automation_node_id: str | None = None
    automation_run_id: str | None = None
    automation_scope: str | None = None
    automation_version_id: str | None = None
    created_at: datetime | None = None
    epoch: float | None = None
    field: str | None = None
    new_identifier: str | None = None
    new_value: str | None = None
    node_execution_id: str | None = None
    old_identifier: str | None = None
    old_value: str | None = None
    verb: str | None = None
