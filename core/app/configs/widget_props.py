# SPDX-License-Identifier: Apache-2.0
"""SHELL-10 : schéma des props de chaque widget natif du shell.

Une prop scalaire accepte aussi une liaison `{"$expr": "<CEL>"}` évaluée côté shell
(shell/src/builder/exprBindings.ts). v0.6 (contrat 1.0, ADR 0030) : props gelées, clé inconnue
refusée à l'écriture ; les documents 0.2 sont nettoyés par document_migrations._v1_to_v2.
Validé à l'écriture par document_validation ; publié dans /schemas/app-config (x-widgetProps) et
dans l'OpenAPI (types TS du shell).
`map` : `mapItemId` sans liaison `$expr` (D13).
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


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class CalculatedColumn(_Strict):
    """Colonne calculée CEL d'un tableau (data.tsx `CalculatedColumn`)."""

    label: str
    expr: str


TableColumn = str | CalculatedColumn


class Tab(_Strict):
    id: str
    label: BStr = ""
    items: Objs = Field(default_factory=list)  # nœuds widget, validés un par un


class FormFieldOption(_Strict):
    value: str | int | float
    label: str


class FormField(_Strict):
    """Champ du widget Formulaire (form.tsx `FormField`). Défauts tolérants : les documents 0.2
    n'écrivaient pas toujours order/hidden/required."""

    name: str
    type: str
    label: str = ""
    order: int = 0
    hidden: bool = False
    required: bool = False
    maxLength: int | None = None
    values: list[str] | None = None
    min: float | None = None
    max: float | None = None
    pattern: str | None = None
    hint: str | None = None
    labels: dict[str, str] | None = None
    hints: dict[str, str] | None = None
    visibleWhen: str | None = None
    options: list[FormFieldOption] | None = None  # recalculé à l'affichage, toléré si persisté
    multiple: bool | None = None
    kind: str | None = None


class WidgetProps(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TextWidgetProps(WidgetProps):
    text: BStr = ""
    dataSourceId: BStr = ""


class ImageWidgetProps(WidgetProps):
    src: BStr = ""
    alt: BStr = ""


class ButtonWidgetProps(WidgetProps):
    label: BStr = ""
    href: BStr = ""


class ListWidgetProps(WidgetProps):
    dataSourceId: BStr = ""
    titleField: BStr = ""


class TableWidgetProps(WidgetProps):
    dataSourceId: BStr = ""
    columns: list[TableColumn] = Field(default_factory=list)
    pageSize: BInt | None = None


class ChartWidgetProps(WidgetProps):
    dataSourceId: BStr = ""
    chartType: BStr = "bar"
    categoryField: BStr = ""
    valueField: BStr = ""
    stack: BBool = False
    legend: BBool = True
    zoom: BBool = False
    xAxisType: BStr = "category"
    yAxisType: BStr = "value"
    yAxisFormat: BStr = ""
    yAxisUnit: BStr = ""
    title: BStr = ""
    advancedOption: BStr = ""
    compareEnabled: BBool = False
    comparePeriod: BStr | None = None
    encodings: dict[str, Any] | None = None


class IndicatorWidgetProps(WidgetProps):
    dataSourceId: BStr = ""
    label: BStr = ""
    agg: BStr = "count"
    field: BStr = ""
    referencePeriod: BStr | None = None
    sparkline: BBool = False
    criticalWhen: BStr | None = None
    warningWhen: BStr | None = None


class PivotWidgetProps(WidgetProps):
    dataSourceId: BStr = ""
    encodings: dict[str, Any] = Field(default_factory=dict)
    title: BStr = ""


class FilterWidgetProps(WidgetProps):
    field: BStr = ""
    label: BStr = ""


class SourceFilterWidgetProps(WidgetProps):
    dataSourceId: BStr = ""
    field: BStr = ""
    label: BStr = ""


class DateRangeFilterWidgetProps(WidgetProps):
    label: BStr = ""
    presets: list[Literal["last7", "last30", "monthToDate", "yearToDate"]] | None = None


class TimePlayerWidgetProps(WidgetProps):
    from_: BStr | None = Field(default=None, alias="from")
    to: BStr | None = None
    stepDays: BInt = 1
    windowDays: BInt = 7
    intervalMs: BInt = 1000
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class VariableInputWidgetProps(WidgetProps):
    variableId: BStr = ""
    label: BStr = ""


class FormWidgetProps(WidgetProps):
    dataSourceId: BStr = ""
    fields: list[FormField] = Field(default_factory=list)
    submitLabel: BStr = ""
    geometryType: BStr | None = None
    mobile: BBool = False
    showMyEntries: BBool = False


class DrawerWidgetProps(WidgetProps):
    title: BStr = ""
    items: Objs = Field(default_factory=list)
    side: BStr = "right"


class ModalWidgetProps(WidgetProps):
    title: BStr = ""
    items: Objs = Field(default_factory=list)
    wide: BBool = False


class TabsWidgetProps(WidgetProps):
    tabs: list[Tab] = Field(default_factory=list)


class NavWidgetProps(WidgetProps):
    direction: BStr = "horizontal"


class GalleryWidgetProps(WidgetProps):
    type: BStr = ""
    tag: BStr = ""
    limit: BInt = 12
    columns: BInt = 3


class HeroWidgetProps(WidgetProps):
    title: BStr = ""
    subtitle: BStr = ""
    backgroundImageUrl: BStr = ""
    ctaLabel: BStr = ""
    ctaHref: BStr = ""
    align: BStr = "left"


class RichSectionWidgetProps(WidgetProps):
    markdown: BStr = ""


class DatasetCardWidgetProps(WidgetProps):
    dataSourceId: BStr = ""
    showDownload: BBool = True
    title: BStr = ""


class FeatureReportWidgetProps(WidgetProps):
    titleTemplate: BStr = ""
    fields: Objs = Field(default_factory=list)


class BasemapGalleryWidgetProps(WidgetProps):
    title: BStr = ""


class SwipeWidgetProps(WidgetProps):
    leftStyle: BStr = ""
    rightStyle: BStr = ""
    layers: Objs = Field(default_factory=list)
    center: list[float] | None = None
    zoom: BNum | None = None


class MapWidgetProps(WidgetProps):
    """D13 : le widget carte référence un item `map`. `mapItemId` n'accepte PAS de liaison
    `$expr` : une référence calculée échapperait à `map_item_ids` (validate_map_references,
    garde de suppression 409, portée des liens invités). Les réglages inline (configs importées
    ou écrites par un agent avant 0251) restent tolérés et typés."""

    dataSourceId: BStr = ""
    mapItemId: str | None = None
    basemapStyle: BStr | None = None
    terrain: dict[str, Any] | None = None
    center: list[float] | None = None
    zoom: BNum | None = None
    cameraPitch: BNum | None = None
    cameraBearing: BNum | None = None
    layers: Objs = Field(default_factory=list)
    popup: dict[str, Any] | None = None
    symbology: dict[str, Any] | None = None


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
    "map": MapWidgetProps,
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
    if model is None:  # type d'extension : validé ailleurs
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
