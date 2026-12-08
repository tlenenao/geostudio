# SPDX-License-Identifier: Apache-2.0
"""Gabarits d'app/dashboard/site (ARC-26) — données déclaratives tenues en parité
avec le catalogue du shell (`shell/src/builder/templates.data.json`, copie
identique vérifiée par shell/src/builder/templates.test.ts). Sert à l'outil MCP
`create_item` avec `template` : même configuration que celle que l'utilisateur
obtient en choisissant le gabarit dans le catalogue du builder."""

import json
from pathlib import Path

from app.configs.document_validation import widget_nodes
from app.configs.schemas import BuilderConfig

_TEMPLATES: dict[str, dict] = {
    t["id"]: t
    for t in json.loads(
        (Path(__file__).parent / "builder_templates.json").read_text(encoding="utf-8")
    )
}


def template_ids() -> list[str]:
    return sorted(_TEMPLATES)


def _template(template_id: str) -> dict:
    tpl = _TEMPLATES.get(template_id)
    if tpl is None:
        raise ValueError(f"unknown template '{template_id}' (known: {', '.join(template_ids())})")
    return tpl


def _is_collection_source(ds: dict) -> bool:
    return ds.get("type") == "features" and ds.get("service") == "core"


def template_data_sources(template_id: str) -> list[str]:
    """AUD-022 : slugs de collection fictifs (`layer` d'une source `features` du cœur)
    à lier à de vraies collections à l'instanciation."""
    found: list[str] = []
    for ds in _template(template_id).get("dataSources") or []:
        if _is_collection_source(ds) and ds.get("layer") and ds["layer"] not in found:
            found.append(ds["layer"])
    return found


def template_sample(template_id: str) -> dict | None:
    """Bloc `sample` d'un gabarit vedette (UX-05), None pour les autres."""
    tpl = _template(template_id)
    return tpl.get("sample") if tpl.get("featured") else None


def _apply_sample_props(raw: dict, props_by_widget: dict, sample_maps: dict[str, str]) -> None:
    """Pose les props d'exemple ; une référence `$map:<jeu>` dont la carte n'existe plus
    (supprimée par l'utilisateur, `map_item_id` NULL) est omise : le widget garde sa valeur
    par défaut du gabarit au lieu de bloquer l'instanciation."""
    for node in widget_nodes(raw):
        extra = props_by_widget.get(node.get("id"))
        if not extra:
            continue
        resolved = {}
        for k, v in extra.items():
            if isinstance(v, str) and v.startswith("$map:"):
                target = sample_maps.get(v.removeprefix("$map:"))
                if target is None:
                    continue
                v = target
            resolved[k] = v
        node["props"] = {**(node.get("props") or {}), **resolved}


def build_config_from_template(
    template_id: str,
    bindings: dict[str, str] | None = None,
    *,
    sample_maps: dict[str, str] | None = None,
) -> BuilderConfig:
    """Config complète du gabarit. ValueError si l'id est inconnu. Reproduit ce
    que fait `createConfigItem` côté shell (page 1 d'un gabarit à pages).
    `bindings` : slug de source du gabarit → id de collection réelle (AUD-022)."""
    tpl = _template(template_id)
    bindings = bindings or {}
    known = template_data_sources(template_id)
    if unknown := sorted(set(bindings) - set(known)):
        raise ValueError(f"source de gabarit inconnue : {', '.join(unknown)}")
    data_sources = [
        {**ds, "layer": bindings.get(ds["layer"], ds["layer"])}
        if _is_collection_source(ds) and ds.get("layer")
        else ds
        for ds in tpl.get("dataSources") or []
    ]
    pages = tpl.get("pages") or []
    raw = {
        "version": 1,
        "kind": tpl["kind"],
        "theme": tpl.get("theme") or {},
        "dataSources": data_sources,
        "layout": pages[0]["layout"] if pages else tpl["layout"],
        "messages": tpl.get("messages") or [],
        "pages": pages,
        "navigationMode": tpl.get("navigationMode", "tabs"),
        "interactions": "auto",
    }
    if tpl.get("printLayout"):
        raw["printLayout"] = tpl["printLayout"]
    if sample_maps is not None and (sample := template_sample(template_id)):
        raw = json.loads(json.dumps(raw))  # copie profonde : _TEMPLATES reste intact
        _apply_sample_props(raw, sample.get("props") or {}, sample_maps)
    return BuilderConfig.model_validate(raw)
