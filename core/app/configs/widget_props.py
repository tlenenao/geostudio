# SPDX-License-Identifier: Apache-2.0
"""SHELL-10 : schéma des props de chaque widget natif du shell.

Une prop scalaire accepte aussi une liaison `{"$expr": "<CEL>"}` évaluée côté shell
(shell/src/builder/exprBindings.ts). v0.5 : clé inconnue tolérée (extra="allow") ; le gel
strict arrive avec le contrat 1.0 (v0.6). Validé à l'écriture par document_validation ;
publié dans /schemas/app-config (x-widgetProps) et dans l'OpenAPI (types TS du shell).
`map` est absent : D13 (le widget carte référence un item map), couloir v0.5-F.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError


class ExprBinding(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    expr: str = Field(alias="$expr")


BStr = str | ExprBinding
BNum = float | ExprBinding
BInt = int | ExprBinding
BBool = bool | ExprBinding
Objs = list[dict[str, Any]]
TableColumns = list[str | dict[str, Any]]  # shell: TableColumn = string | CalculatedColumn


class WidgetProps(BaseModel):
    model_config = ConfigDict(extra="allow")


class TextWidgetProps(WidgetProps):
    text: BStr = ""
    dataSourceId: str = ""


class ImageWidgetProps(WidgetProps):
    src: BStr = ""
    alt: BStr = ""


class ButtonWidgetProps(WidgetProps):
    label: BStr = ""
    href: BStr = ""


class ListWidgetProps(WidgetProps):
    dataSourceId: str = ""
    titleField: str = ""


class TableWidgetProps(WidgetProps):
    dataSourceId: str = ""
    columns: TableColumns = Field(default_factory=list)
    pageSize: BInt | None = None


class ChartWidgetProps(WidgetProps):
    dataSourceId: str = ""
    chartType: str = "bar"
    categoryField: str = ""
    valueField: str = ""
    stack: BBool = False
    legend: BBool = True
    zoom: BBool = False
    xAxisType: str = "category"
    yAxisType: str = "value"
    yAxisFormat: str = ""
    yAxisUnit: BStr = ""
    title: BStr = ""
    advancedOption: str = ""
    compareEnabled: BBool = False
    comparePeriod: str | None = None
    encodings: dict[str, Any] | None = None


class IndicatorWidgetProps(WidgetProps):
    dataSourceId: str = ""
    label: BStr = ""
    agg: str = "count"
    field: str = ""
    referencePeriod: str | None = None
    sparkline: BBool = False
    criticalWhen: str | None = None
    warningWhen: str | None = None


class PivotWidgetProps(WidgetProps):
    dataSourceId: str = ""
    encodings: dict[str, Any] = Field(default_factory=dict)
    title: BStr = ""


class FilterWidgetProps(WidgetProps):
    field: str = ""
    label: BStr = ""


class SourceFilterWidgetProps(WidgetProps):
    dataSourceId: str = ""
    field: str = ""
    label: BStr = ""


class DateRangeFilterWidgetProps(WidgetProps):
    label: BStr = ""
    presets: list[Literal["last7", "last30", "monthToDate", "yearToDate"]] | None = None


class TimePlayerWidgetProps(WidgetProps):
    from_: str | None = Field(default=None, alias="from")
    to: str | None = None
    stepDays: BInt = 1
    windowDays: BInt = 7
    intervalMs: BInt = 1000
    model_config = ConfigDict(extra="allow", populate_by_name=True)


class VariableInputWidgetProps(WidgetProps):
    variableId: str = ""
    label: BStr = ""


class FormWidgetProps(WidgetProps):
    dataSourceId: str = ""
    fields: Objs = Field(default_factory=list)
    submitLabel: BStr = ""
    geometryType: str | None = None
    mobile: bool = False
    showMyEntries: bool = False


class DrawerWidgetProps(WidgetProps):
    title: BStr = ""
    items: Objs = Field(default_factory=list)
    side: str = "right"


class ModalWidgetProps(WidgetProps):
    title: BStr = ""
    items: Objs = Field(default_factory=list)
    wide: bool = False


class TabsWidgetProps(WidgetProps):
    tabs: Objs = Field(default_factory=list)


class NavWidgetProps(WidgetProps):
    direction: str = "horizontal"


class GalleryWidgetProps(WidgetProps):
    type: str = ""
    tag: str = ""
    limit: BInt = 12
    columns: BInt = 3


class HeroWidgetProps(WidgetProps):
    title: BStr = ""
    subtitle: BStr = ""
    backgroundImageUrl: BStr = ""
    ctaLabel: BStr = ""
    ctaHref: BStr = ""
    align: str = "left"


class RichSectionWidgetProps(WidgetProps):
    markdown: BStr = ""


class DatasetCardWidgetProps(WidgetProps):
    dataSourceId: str = ""
    showDownload: BBool = True
    title: BStr = ""


class FeatureReportWidgetProps(WidgetProps):
    titleTemplate: BStr = ""
    fields: Objs = Field(default_factory=list)


class BasemapGalleryWidgetProps(WidgetProps):
    title: BStr = ""


class SwipeWidgetProps(WidgetProps):
    leftStyle: str = ""
    rightStyle: str = ""
    layers: Objs = Field(default_factory=list)
    center: list[float] | None = None
    zoom: BNum | None = None


class EmptyWidgetProps(WidgetProps):
    """addressSearch, analysis, directions : aucune prop configurable."""


WIDGET_PROPS: dict[str, type[WidgetProps]] = {
    "addressSearch": EmptyWidgetProps,
    "analysis": EmptyWidgetProps,
    "basemapGallery": BasemapGalleryWidgetProps,
    "button": ButtonWidgetProps,
    "chart": ChartWidgetProps,
    "datasetCard": DatasetCardWidgetProps,
    "dateRangeFilter": DateRangeFilterWidgetProps,
    "directions": EmptyWidgetProps,
    "drawer": DrawerWidgetProps,
    "featureReport": FeatureReportWidgetProps,
    "filter": FilterWidgetProps,
    "form": FormWidgetProps,
    "gallery": GalleryWidgetProps,
    "hero": HeroWidgetProps,
    "image": ImageWidgetProps,
    "indicator": IndicatorWidgetProps,
    "list": ListWidgetProps,
    "modal": ModalWidgetProps,
    "nav": NavWidgetProps,
    "pivot": PivotWidgetProps,
    "richSection": RichSectionWidgetProps,
    "selectFilter": SourceFilterWidgetProps,
    "sliderFilter": SourceFilterWidgetProps,
    "swipe": SwipeWidgetProps,
    "table": TableWidgetProps,
    "tabs": TabsWidgetProps,
    "text": TextWidgetProps,
    "timePlayer": TimePlayerWidgetProps,
    "variableInput": VariableInputWidgetProps,
}

WidgetPropsCatalog = type(
    "WidgetPropsCatalog",
    (BaseModel,),
    {
        "__annotations__": {k: v | None for k, v in WIDGET_PROPS.items()},
        **{k: None for k in WIDGET_PROPS},
        "__doc__": "Props de chaque widget natif, par type (SHELL-10).",
    },
)


def widget_props_errors(node: dict) -> list[str]:
    model = WIDGET_PROPS.get(str(node.get("widget")))
    if model is None:  # type d'extension ou `map` : validé ailleurs
        return []
    try:
        model.model_validate(node.get("props") or {})
    except ValidationError as exc:
        name = node.get("id") or node.get("widget")
        return [
            f"widget '{name}' props.{'.'.join(str(p) for p in e['loc'])}: {e['msg']}"
            for e in exc.errors()
        ]
    return []


def widget_props_json_schema() -> dict:
    return TypeAdapter(WidgetPropsCatalog).json_schema()


def widget_props_openapi_components() -> dict[str, dict]:
    schema = TypeAdapter(WidgetPropsCatalog).json_schema(
        ref_template="#/components/schemas/{model}"
    )
    defs = schema.pop("$defs", {})
    defs["WidgetPropsCatalog"] = schema
    return defs
