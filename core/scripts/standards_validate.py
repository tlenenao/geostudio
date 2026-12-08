# SPDX-License-Identifier: Apache-2.0
"""GEO-01 : validations de standards hors-ligne (schémas et shapes vendus dans tests/fixtures),
partagées par pytest et le job CI `ogc-conformance` (contre un core vivant).

    uv run python scripts/standards_validate.py --base http://localhost:8200 \
        --collection ogc_ci_points
"""

import argparse
import functools
import sys
import urllib.request
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
SCHEMAS = FIXTURES / "ogc_schemas"
_REMOTE = {
    "http://schemas.opengis.net/": SCHEMAS / "schemas.opengis.net",
    "https://schemas.opengis.net/": SCHEMAS / "schemas.opengis.net",
    "http://www.w3.org/1999/": SCHEMAS / "www.w3.org" / "1999",
}


def _local(uri: str) -> str:
    for prefix, root in _REMOTE.items():
        if uri.startswith(prefix):
            return (root / uri[len(prefix) :]).as_uri()
    return uri


@functools.cache
def _iso_schema():
    import xmlschema

    gmd = SCHEMAS / "schemas.opengis.net/iso/19139/20070417/gmd/gmd.xsd"
    return xmlschema.XMLSchema(str(gmd), uri_mapper=_local, allow="local")


@functools.cache
def _shapes():
    import rdflib

    g = rdflib.Graph()
    g.parse(FIXTURES / "dcat" / "dcat-ap-SHACL.ttl", format="turtle")
    return g


def validate_iso19139(xml_text: str) -> list[str]:
    return [str(e.reason or e) for e in _iso_schema().iter_errors(xml_text)]


def validate_dcat(jsonld_text: str) -> list[str]:
    import rdflib
    from pyshacl import validate

    g = rdflib.Graph()
    g.parse(data=jsonld_text, format="json-ld")
    conforms, _graph, text = validate(g, shacl_graph=_shapes())
    return [] if conforms else [text]


def _get(url: str) -> str:
    with urllib.request.urlopen(url, timeout=30) as r:  # noqa: S310 (URL du job CI)
        return r.read().decode()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--base", required=True)
    p.add_argument("--collection", required=True)
    a = p.parse_args(argv)
    errors = {
        "dcat catalog": validate_dcat(_get(f"{a.base}/v1/dcat/catalog")),
        "dcat dataset": validate_dcat(_get(f"{a.base}/v1/dcat/datasets/{a.collection}")),
        "iso19139": validate_iso19139(_get(f"{a.base}/v1/collections/{a.collection}/metadata")),
    }
    for name, errs in errors.items():
        print(f"{name}: {'OK' if not errs else f'{len(errs)} violation(s)'}")
        for e in errs[:20]:
            print(f"  - {e}")
    return 1 if any(errors.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
