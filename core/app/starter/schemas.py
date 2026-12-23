# SPDX-License-Identifier: Apache-2.0

from pydantic import BaseModel, Field

from app.configs.schemas import ConfigKind
from app.input_model import InputModel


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


class TemplateInstanceRequest(InputModel):
    title: str = Field(min_length=1, max_length=200)
    withSample: bool = False
    slug: str | None = Field(default=None, max_length=100)


class CreatedItem(BaseModel):
    itemId: str
    kind: ConfigKind


class DerivedDashboardRequest(InputModel):
    title: str | None = Field(default=None, max_length=200)
