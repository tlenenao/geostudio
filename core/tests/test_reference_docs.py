# SPDX-License-Identifier: Apache-2.0
"""QDC-15 / V12 : références générées depuis le code, jamais éditées à la main."""

import pathlib
import re

import pytest

from scripts import gen_reference_docs as gen

REF = pathlib.Path(__file__).resolve().parents[2] / "docs/reference"


@pytest.mark.parametrize(("name", "render"), list(gen.RENDERERS.items()))
def test_committed_reference_matches_code(name, render):
    assert (REF / name).read_text(encoding="utf-8") == render(), (
        f"docs/reference/{name} périmé : cd core && PYTHONPATH=. uv run python "
        "scripts/gen_reference_docs.py --write"
    )


def test_check_mode_detects_a_stale_file(tmp_path, monkeypatch):
    monkeypatch.setattr(gen, "OUT", tmp_path)
    assert gen.main(["--check"]) == 1
    assert gen.main(["--write"]) == 0
    assert gen.main(["--check"]) == 0
    (tmp_path / "cel.md").write_text("périmé", encoding="utf-8")
    assert gen.main(["--check"]) == 1


def test_every_setting_is_documented_and_no_secret_default_leaks():
    from app.settings import Settings

    text = gen.render_env()
    assert all(f"`{name.upper()}`" in text for name in Settings.model_fields)
    rows = {x.split("`")[1]: x for x in text.splitlines() if x.startswith("| `")}
    secret_like = [
        n.upper()
        for n in Settings.model_fields
        if re.search(r"secret|password|passphrase|(^|_)(token|key)$", n)
    ]
    assert "CORE_SECRETS_MASTER_KEY" in secret_like and "CORE_EXPORT_TOKEN_SECRET" in secret_like
    assert all("jamais documenté" in rows[n] for n in secret_like)


def test_env_descriptions_come_only_from_the_adjacent_comment():
    comments = gen._env_comments()
    assert comments["CORE_EXPORT_TOKEN_SECRET"].startswith(
        "Secret HMAC signant les jetons d'export"
    )
    assert "items par tenant" not in comments["CORE_EXPORT_TOKEN_SECRET"]
    # variables « listées pour être découvrables » : l en-tête n est collé qu à la 1re
    assert comments["S3_RASTER_BUCKET"] == ""
    assert comments["OTEL_SERVICE_NAME"] == ""
    assert "découvrables" not in gen.render_env().split("`OTEL_SERVICE_NAME`")[1].split("\n")[0]


def test_every_op_is_listed():
    from app.pipelines.ops.contracts import OPERATIONS

    text = gen.render_ops()
    assert all(f"`{op}`" in text for op in OPERATIONS)


def test_cel_examples_parse_and_stay_in_their_context():
    from app.configs.document_validation import _cel_syntax_error
    from app.mcp.tools.query_generation import _CEL_CONTEXT_ROOTS, _cel_refs

    for context, examples in gen.CEL_EXAMPLES.items():
        roots = _CEL_CONTEXT_ROOTS[context]
        for expr, _ in examples:
            assert _cel_syntax_error(expr) is None, expr
            refs = _cel_refs(expr, roots)
            assert not any("non autorisée" in r for r in refs), (expr, refs)


def test_union_types_render_the_same_on_every_python():
    """`Optional[int]` vaut `Union` en 3.14 et `Optional` avant : rendu unique `int | None`."""
    from typing import Annotated, Optional, Union

    assert gen._type_name(Optional[int]) == "int | None"  # noqa: UP045
    assert gen._type_name(int | None) == "int | None"
    assert gen._type_name(Union[int, str]) == "int | str"  # noqa: UP007
    assert gen._type_name(str) == "str"
    assert gen._type_name(Optional[Annotated[int, "x"]]) == "int | None"  # noqa: UP045
