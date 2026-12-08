# SPDX-License-Identifier: Apache-2.0
"""Corpus 0.2 (GEO-04) : documents tels que la v0.2.0 les écrivait en base, figés pour prouver les
migrateurs. Exécuté UNE fois avec le code de la v0.2.0, jamais par pytest :

    git worktree add "$SCRATCH/v020" v0.2.0
    cd "$SCRATCH/v020/core" && uv sync --frozen
    PYTHONPATH=. CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" \
      uv run python <dépôt>/core/tests/fixtures/documents_v0_2/_dump.py \
        <dépôt>/core/tests/fixtures/documents_v0_2
    cd - && git worktree remove "$SCRATCH/v020"

Chaque document est validé STRICTEMENT par le BuilderConfig de la 0.2, puis écrit sous la forme
stockée par son repository (`model_dump(by_alias=True)`, sérialisée en JSON).
"""

import json
import pathlib
import sys

from app.configs.builder_templates import build_config_from_template
from app.configs.schemas import BuilderConfig
from app.mcp.form_app import build_config

OUT = pathlib.Path(sys.argv[1])
TEMPLATES = json.loads(
    (pathlib.Path("app/configs/builder_templates.json")).read_text(encoding="utf-8")
)
CORE = "http://localhost:8200/v1"
REFRESH = {"enabled": False, "cron": "0 * * * *"}
WEBHOOK = [{"kind": "webhook", "url": "https://example.invalid/hook"}]

HAND_WRITTEN: dict[str, dict] = {
    "map-vector": {
        "version": 1,
        "kind": "map",
        "map": {
            "basemap": {"style": "https://example.org/style.json"},
            "view": {"center": [2.4, 46.6], "zoom": 5.0},
            "layers": [
                {
                    "id": "incidents",
                    "title": "Incidents",
                    "visible": True,
                    "kind": "vector",
                    "tilesUrl": CORE + "/collections/incidents/tiles/{z}/{x}/{y}.mvt",
                    "sourceLayer": "incidents",
                    "pkColumn": "id",
                    "collectionId": "incidents",
                    "geometryKind": "point",
                    "renderAs": "circle",
                }
            ],
        },
    },
    "dataset-collection": {
        "version": 1,
        "kind": "dataset",
        "dataset": {"source": "collection", "collectionId": "incidents", "timeField": "date"},
    },
    "pipeline-export": {
        "version": 1,
        "kind": "pipeline",
        "pipeline": {
            "nodes": [
                {
                    "id": "lecture",
                    "kind": "reader",
                    "op": "reader.collection",
                    "params": {"collectionId": "incidents"},
                },
                {
                    "id": "export",
                    "kind": "writer",
                    "op": "writer.export",
                    "x": 260,
                    "params": {"format": "geojson", "key": "demo/incidents.geojson"},
                },
            ],
            "edges": [{"id": "e1", "from": "lecture", "to": "export"}],
        },
    },
    "alert-inactive": {
        "version": 1,
        "kind": "alert",
        "alert": {
            "datasetItemId": "item-dataset",
            "query": {"agg": "count"},
            "condition": {"expr": "value > 100"},
            "refreshPolicy": REFRESH,
            "channels": WEBHOOK,
        },
    },
    "bookmark-flat-crossfilter": {  # forme plate antérieure à AUD-059, encore acceptée en 0.2
        "version": 1,
        "kind": "bookmark",
        "bookmark": {
            "appId": "item-app",
            "pageId": "p1",
            "timeRange": {"from": "2026-01-01", "to": "2026-02-01"},
            "extent": [1.0, 45.0, 3.0, 47.0],
            "crossFilter": {"ds-1": {"field": "type", "value": "feu", "originSourceId": "w-chart"}},
        },
    },
    "report-pdf": {
        "version": 1,
        "kind": "report",
        "report": {
            "bookmarkItemId": "item-bookmark",
            "refreshPolicy": REFRESH,
            "channels": WEBHOOK,
        },
    },
    "tileset3d": {
        "version": 1,
        "kind": "tileset3d",
        "tileset3d": {
            "sourceKey": "t/abc.zip",
            "tilesetJsonPath": "tileset.json",
            "totalBytes": 1024,
            "entryCount": 3,
        },
    },
    "terrain3d": {
        "version": 1,
        "kind": "terrain3d",
        "terrain3d": {"sourceKey": "dem/abc.tif", "originalFilename": "mnt.tif"},
    },
    "site-landing": {
        "version": 1,
        "kind": "site",
        "layout": {
            "type": "grid",
            "items": [
                {
                    "id": "h1",
                    "widget": "hero",
                    "x": 0,
                    "y": 0,
                    "w": 12,
                    "h": 3,
                    "props": {"title": "Portail", "ctaHref": "/public"},
                }
            ],
        },
    },
    "app-inline-map-and-variables": {  # carte inline (avant D13), variables, messages
        "version": 1,
        "kind": "app",
        "dataSources": [
            {"id": "ds-1", "type": "features", "service": "core", "layer": "incidents", "query": {}}
        ],
        "variables": [{"id": "seuil", "name": "seuil", "type": "number", "initialValue": 10}],
        "layout": {
            "type": "grid",
            "items": [
                {
                    "id": "m1",
                    "widget": "map",
                    "x": 0,
                    "y": 0,
                    "w": 8,
                    "h": 6,
                    "props": {"dataSourceId": "ds-1", "center": [2.4, 46.6], "zoom": 5},
                },
                {
                    "id": "t1",
                    "widget": "table",
                    "x": 8,
                    "y": 0,
                    "w": 4,
                    "h": 6,
                    "props": {"dataSourceId": "ds-1"},
                    "visibleWhen": "vars.seuil > 5",
                },
            ],
        },
        "messages": [
            {"id": "msg1", "from": "t1", "event": "rowSelected", "to": "m1", "action": "zoomTo"}
        ],
        "pages": [],
    },
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    docs: dict[str, BuilderConfig] = {
        f"template-{t['id']}": build_config_from_template(t["id"]) for t in TEMPLATES
    }
    docs["app-form"] = build_config(
        collection_id="incidents",
        schema={
            "fields": [
                {"name": "type", "type": "string", "required": True},
                {"name": "date", "type": "date", "required": False},
            ],
            "geometry": None,
        },
        include_form=True,
    )
    for name, raw in HAND_WRITTEN.items():
        docs[name] = BuilderConfig.model_validate(raw)  # strict : la 0.2 l'aurait accepté
    for name, cfg in docs.items():
        (OUT / f"{name}.json").write_text(
            json.dumps(
                cfg.model_dump(mode="json", by_alias=True),
                indent=2,
                sort_keys=True,
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )
    print(f"{len(docs)} documents écrits dans {OUT}")


if __name__ == "__main__":
    main()
