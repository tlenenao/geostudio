# SPDX-License-Identifier: Apache-2.0
"""Corpus 0.2 (GEO-04) : documents tels que la v0.2.0 les écrivait en base, figés pour prouver les
migrateurs. Exécuté UNE fois avec le code de la v0.2.0, jamais par pytest :

    git worktree add "$SCRATCH/v020" v0.2.0
    cd "$SCRATCH/v020/core"
    PYTHONPATH=. CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" \
      uv run --project <dépôt>/core python <dépôt>/core/tests/fixtures/documents_v0_2/_dump.py \
        <dépôt>/core/tests/fixtures/documents_v0_2
    cd - && git worktree remove "$SCRATCH/v020"

Environnement réellement utilisé : le venv du dépôt courant (`uv run --project`), avec
`PYTHONPATH=.` sur les sources du tag v0.2.0 (pas de `uv sync --frozen` dans le worktree du tag).
`git diff v0.2.0 HEAD -- core/uv.lock` ne change ni `pydantic` ni `pydantic-core` : la
sérialisation `model_dump(mode="json")` est identique.

Chaque document est validé STRICTEMENT par le BuilderConfig de la 0.2, puis écrit sous la forme
stockée par son repository (`model_dump(by_alias=True)`, sérialisée en JSON). Les documents de
`SPARSE` sont écrits tels quels (champs minimaux, forme d'un 0.1.x/0.2.0 plus ancien) après la
même validation stricte.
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

HAND_WRITTEN_2: dict[str, dict] = {
    "app-bindings-expr-extension": {  # bindings $expr, variables typées, modale, widget d'extension
        "version": 1,
        "kind": "app",
        "theme": {"primary": "#0a5", "font": "Inter"},
        "dataSources": [
            {
                "id": "ds-1",
                "type": "features",
                "service": "core",
                "layer": "incidents",
                "query": {},
                "refreshSeconds": 30,
            },
            {"id": "ds-2", "type": "dataset", "service": "core", "layer": "", "datasetId": "ds-9"},
        ],
        "variables": [
            {"id": "v1", "name": "nom", "type": "string", "initialValue": "Paris"},
            {"id": "v2", "name": "seuil", "type": "number", "initialValue": 3},
            {"id": "v3", "name": "actif", "type": "bool", "initialValue": True},
            {"id": "v4", "name": "jour", "type": "date", "initialValue": "2026-01-01"},
            {"id": "v5", "name": "sel", "type": "record", "initialValue": {"a": 1}},
            {"id": "v6", "name": "liste", "type": "list", "initialValue": ["x", "y"]},
        ],
        "layout": {
            "type": "grid",
            "items": [
                {
                    "id": "w-text",
                    "widget": "text",
                    "x": 0,
                    "y": 0,
                    "w": 4,
                    "h": 2,
                    "props": {"text": {"$expr": "'Bonjour ' + vars.nom"}},
                },
                {
                    "id": "w-ind",
                    "widget": "indicator",
                    "x": 4,
                    "y": 0,
                    "w": 4,
                    "h": 2,
                    "props": {
                        "dataSourceId": "ds-1",
                        "label": {"$expr": "vars.nom"},
                        "agg": "count",
                        "criticalWhen": {"$expr": "value > vars.seuil"},
                    },
                    "visibleWhen": "vars.actif",
                },
                {
                    "id": "w-modal",
                    "widget": "modal",
                    "x": 0,
                    "y": 2,
                    "w": 4,
                    "h": 2,
                    "props": {"title": "Détail", "open": {"$expr": "vars.actif"}},
                },
                {
                    "id": "w-ext",
                    "widget": "acme-gauge",
                    "x": 4,
                    "y": 2,
                    "w": 4,
                    "h": 3,
                    "props": {"dataSourceId": "ds-1", "max": 100, "unit": "%"},
                    "layouts": {"sm": {"x": 0, "y": 0, "w": 12, "h": 3}},
                    "ordinal": 1,
                },
            ],
        },
        "messages": [
            {
                "id": "m1",
                "from": "w-ind",
                "event": "click",
                "to": "w-modal",
                "action": "open",
                "when": "vars.actif",
                "payload": {"k": "v"},
            }
        ],
        "navigationMode": "tabs",
        "interactions": "manual",
    },
    "map-multi-layers": {  # raster, feature URL, deck, tiles3d, terrain, lecteur temps
        "version": 1,
        "kind": "map",
        "map": {
            "basemap": {"style": "https://example.org/style.json"},
            "view": {"center": [2.4, 46.6], "zoom": 6.0, "pitch": 45.0, "bearing": 10.0},
            "layers": [
                {
                    "id": "ortho",
                    "title": "Ortho",
                    "kind": "raster",
                    "tilesUrl": "https://example.org/tiles/{z}/{x}/{y}.png",
                    "opacity": 0.6,
                    "minZoom": 3,
                    "maxZoom": 18,
                },
                {
                    "id": "url-geojson",
                    "title": "GeoJSON distant",
                    "kind": "feature",
                    "url": "https://example.org/data.geojson",
                    "geometryKind": "point",
                    "renderAs": "circle",
                    "timeField": "date",
                    "cluster": {"radius": 40, "maxZoom": 12, "label": True},
                    "filter": [
                        {"field": "type", "op": "in", "value": ["feu", "crue"]},
                        {"field": "gravite", "op": "gte", "value": 2},
                    ],
                    "popup": {
                        "titleField": "nom",
                        "fields": [{"name": "type", "label": "Type"}],
                        "attachmentField": "photo",
                    },
                    "paint": {"circle-color": "#e00"},
                },
                {
                    "id": "heat",
                    "title": "Densité",
                    "kind": "deck",
                    "deckType": "heatmap",
                    "dataUrl": "https://example.org/points.json",
                    "props": {"radiusPixels": 30},
                },
                {
                    "id": "bati3d",
                    "title": "Bâtiments 3D",
                    "kind": "tiles3d",
                    "url": "https://example.org/tileset.json",
                    "visible": False,
                },
                {
                    "id": "zones",
                    "title": "Zones",
                    "kind": "vector",
                    "tilesUrl": CORE + "/collections/zones/tiles/{z}/{x}/{y}.mvt",
                    "sourceLayer": "zones",
                    "pkColumn": "id",
                    "collectionId": "zones",
                    "geometryKind": "polygon",
                    "renderAs": "fill",
                    "symbology": {
                        "mode": "categorized",
                        "field": "type",
                        "categories": [{"value": "a", "color": "#f00"}],
                    },
                    "popup": {"template": "{{ props.nom }}"},
                },
            ],
            "terrain": {
                "tilesUrl": "https://example.org/terrain/{z}/{x}/{y}.png",
                "exaggeration": 1.5,
            },
            "timePlayer": {"start": "2026-01-01", "end": "2026-03-01", "stepDays": 2},
        },
        "printLayout": {"pageSize": "a3", "orientation": "landscape", "dpi": 300},
    },
    "pipeline-rich": {  # transform, secret référencé, paramètres, retry, cron, zone annotée
        "version": 1,
        "kind": "pipeline",
        "pipeline": {
            "nodes": [
                {
                    "id": "lecture",
                    "kind": "reader",
                    "op": "reader.connector.rest",
                    "x": 0,
                    "y": 0,
                    "title": "API météo",
                    "params": {"secretName": "meteo_api", "path": "/v1/obs"},
                },
                {
                    "id": "autre",
                    "kind": "reader",
                    "op": "reader.collection",
                    "x": 0,
                    "y": 120,
                    "params": {"collectionId": "{{param.collection}}"},
                },
                {
                    "id": "filtre",
                    "kind": "transform",
                    "op": "transform.filter",
                    "x": 240,
                    "y": 40,
                    "params": {"expr": "temp > {{param.seuil}}"},
                },
                {
                    "id": "jointure",
                    "kind": "transform",
                    "op": "transform.join",
                    "x": 480,
                    "y": 60,
                    "params": {"on": "id"},
                },
                {
                    "id": "ecriture",
                    "kind": "writer",
                    "op": "writer.collection",
                    "x": 720,
                    "y": 60,
                    "params": {"collectionId": "obs", "mode": "replace"},
                },
            ],
            "edges": [
                {"id": "e1", "from": "lecture", "to": "filtre"},
                {"id": "e2", "from": "filtre", "to": "jointure"},
                {"id": "e3", "from": "autre", "to": "jointure", "role": "secondary"},
                {"id": "e4", "from": "jointure", "to": "ecriture", "when": "true"},
            ],
            "refreshPolicy": {"enabled": True, "cron": "0 6 * * *", "timezone": "Europe/Paris"},
            "notes": [{"id": "n1", "label": "Ingestion", "x": 10, "y": 10}],
            "parameters": [
                {"name": "seuil", "type": "number", "default": 10, "required": True},
                {"name": "collection", "type": "string", "default": "stations"},
            ],
            "retry": {"max": 3, "backoff": "fixed", "delaySeconds": 60},
        },
    },
    "alert-email-active": {
        "version": 1,
        "kind": "alert",
        "alert": {
            "datasetItemId": "item-dataset",
            "query": {"agg": "percentile", "field": "temp", "p": 95},
            "condition": {"expr": "value > 30"},
            "refreshPolicy": {"enabled": True, "cron": "*/15 * * * *", "timezone": "Europe/Paris"},
            "channels": [
                {"kind": "email", "to": "ops@example.org", "smtpSecretName": "smtp_ops"},
                {
                    "kind": "webhook",
                    "url": "https://example.invalid/hook",
                    "signingSecretName": "hook_key",
                },
            ],
            "messageTemplate": "{ruleName} : {value} ({state}) sur {datasetName}",
        },
    },
    "report-cron-active": {
        "version": 1,
        "kind": "report",
        "report": {
            "bookmarkItemId": "item-bookmark",
            "format": "png",
            "retry": {"maxAttempts": 3, "delayMinutes": 30},
            "refreshPolicy": {"enabled": True, "cron": "0 8 * * 1", "timezone": "Europe/Paris"},
            "channels": [{"kind": "email", "to": "dir@example.org", "smtpSecretName": "smtp_ops"}],
        },
    },
    "dataset-arcgis-metrics": {  # source non-collection, métriques, liens de cross-filter
        "version": 1,
        "kind": "dataset",
        "dataset": {
            "source": "arcgis",
            "arcgisItemId": "item-ext",
            "columns": {"pop": {"label": "Population", "format": "percent"}},
            "timeField": "date",
            "reactsToExtent": True,
            "crossFilterLinks": [
                {
                    "mode": "attribute",
                    "targetDatasetId": "ds-9",
                    "sourceField": "insee",
                    "targetField": "code",
                },
                {"mode": "spatial", "targetDatasetId": "ds-9", "precision": "exact"},
            ],
            "metrics": {
                "popTotale": {"field": "pop", "agg": "sum", "label": "Population", "unit": "hab"},
                "nb": {"agg": "count"},
            },
        },
    },
    "dataset-from-pipeline": {
        "version": 1,
        "kind": "dataset",
        "dataset": {
            "source": "collection",
            "collectionId": "resultat",
            "sourcePipelineId": "item-pipeline",
        },
    },
    "bookmark-nested-crossfilter": {  # forme imbriquée AUD-059, plage et géométrie
        "version": 1,
        "kind": "bookmark",
        "bookmark": {
            "appId": "item-app",
            "pageId": "p1",
            "timeRange": {"from": "2026-01-01", "to": "2026-02-01"},
            "crossFilter": {
                "ds-1": {
                    "w-chart": {
                        "field": "type",
                        "value": ["feu", "crue"],
                        "originSourceId": "w-chart",
                    },
                    "w-slider": {
                        "field": "date",
                        "value": {"from": "2026-01-01", "to": "2026-01-15"},
                        "originSourceId": "w-slider",
                    },
                    "w-map": {
                        "field": "geom",
                        "value": "bbox",
                        "originSourceId": "w-map",
                        "geometry": {"type": "Point", "coordinates": [2.0, 46.0]},
                    },
                }
            },
        },
    },
}

# Documents ÉPARS : champs minimaux acceptés par la 0.2.0, écrits tels quels (pas de model_dump).
SPARSE: dict[str, dict] = {
    "sparse-app": {"version": 1, "kind": "app", "layout": {"type": "grid"}},
    "sparse-map": {
        "kind": "map",
        "map": {"basemap": {"style": "s"}, "view": {"center": [0, 0], "zoom": 1}},
    },
    "sparse-pipeline": {
        "kind": "pipeline",
        "pipeline": {
            "nodes": [
                {"id": "r", "kind": "reader", "op": "reader.collection"},
                {"id": "w", "kind": "writer", "op": "writer.export"},
            ]
        },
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
    for name, raw in {**HAND_WRITTEN, **HAND_WRITTEN_2}.items():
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
    for name, raw in SPARSE.items():
        BuilderConfig.model_validate(raw)
        (OUT / f"{name}.json").write_text(
            json.dumps(raw, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    print(f"{len(docs) + len(SPARSE)} documents écrits dans {OUT}")


if __name__ == "__main__":
    main()
