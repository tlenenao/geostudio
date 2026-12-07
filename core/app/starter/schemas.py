# SPDX-License-Identifier: Apache-2.0
from typing import Literal

from pydantic import BaseModel, Field

from app.configs.schemas import ConfigKind

TargetType = Literal["item", "collection"]


class SampleInfo(BaseModel):
    id: str
    title: str
    description: str
    geometryType: str
    featureCount: int
    loaded: bool


class LoadedSample(BaseModel):
    sampleId: str
    collectionId: str
    mapItemId: str | None


class TemplateInstanceRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    withSample: bool = False
    slug: str | None = Field(default=None, max_length=100)


class CreatedItem(BaseModel):
    itemId: str
    kind: ConfigKind


class DerivedDashboardRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class PropagatedTarget(BaseModel):
    type: TargetType
    id: str
    title: str


class SkippedTarget(BaseModel):
    type: TargetType
    id: str
    reason: Literal["not_shareable", "publish_rights_required", "not_found"]


class PropagationReport(BaseModel):
    shared: list[PropagatedTarget]
    skipped: list[SkippedTarget]
