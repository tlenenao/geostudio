# SPDX-License-Identifier: Apache-2.0
from typing import Literal

from pydantic import BaseModel

from app.input_model import InputModel
from app.items.schemas import ResourceType

# REV-464 : genres et issues écrits par create_notification (jobs/common.py, webhooks, collecte).
NotificationKind = Literal[
    "ingestion",
    "pipeline",
    "export",
    "appexport",
    "report",
    "alert",
    "harvest",
    "tileset3d",
    "terrain3d",
    "raster",
    "data_export",
    "submission",
    "webhook_disabled",
]
NotificationStatus = Literal["success", "failure"]


class NotificationRead(BaseModel):
    id: str
    kind: NotificationKind
    status: NotificationStatus
    itemId: str | None
    itemResourceType: ResourceType | None
    itemTitle: str
    errorMessage: str | None
    createdAt: str
    readAt: str | None


class NotificationPage(BaseModel):
    notifications: list[NotificationRead]
    total: int
    page: int
    pageSize: int


class UnreadCount(BaseModel):
    count: int


class NotificationPreferenceRead(BaseModel):
    value: str


class NotificationPreferencePatch(InputModel):
    value: str
