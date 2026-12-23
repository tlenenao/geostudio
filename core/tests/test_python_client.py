# SPDX-License-Identifier: Apache-2.0
"""X02 : client Python généré depuis l'OpenAPI, versionné et publié avec le cœur."""

import json
import os
import shutil
import subprocess
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "clients/python/src"))
sys.path.insert(0, str(ROOT / "core/scripts"))

import gen_python_client  # noqa: E402
from geostudio_client import ApiError, Client, __version__  # noqa: E402

SPEC = json.loads((ROOT / "core/openapi.json").read_text())


def test_generated_client_is_fresh():
    assert gen_python_client.main([]) == 0, "python3 core/scripts/gen_python_client.py --write"


def test_every_operation_has_a_method():
    ops = [o for item in SPEC["paths"].values() for v, o in item.items() if v != "parameters"]
    names = {gen_python_client._method_name(o["operationId"]) for o in ops}
    assert len(names) == len(ops)
    assert all(callable(getattr(Client, name, None)) for name in names)


def test_client_version_is_the_core_version():
    assert __version__ == SPEC["info"]["version"]
    assert "clients/python/pyproject.toml" in (ROOT / "scripts/check_versions.py").read_text()


def test_release_attaches_the_client_to_the_github_release():
    steps = yaml.safe_load((ROOT / ".github/workflows/release.yml").read_text())["jobs"][
        "github-release"
    ]["steps"]
    runs = [s.get("run", "") for s in steps]
    build = next(i for i, r in enumerate(runs) if "uv build clients/python" in r)
    create = next(i for i, r in enumerate(runs) if "gh release create" in r)
    assert "--out-dir assets" in runs[build] and build < create


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv absent")
def test_release_client_step_accepts_a_prerelease_tag(tmp_path: Path):
    # uv_build normalise « 1.0.0-rc1 » en « 1.0.0rc1 » (PEP 440) : l'étape ne doit pas
    # attendre la version brute du tag, sinon toute pré-version bloque la release.
    steps = yaml.safe_load((ROOT / ".github/workflows/release.yml").read_text())["jobs"][
        "github-release"
    ]["steps"]
    run = next(s["run"] for s in steps if "uv build clients/python" in s.get("run", ""))
    shutil.copytree(
        ROOT / "clients/python",
        tmp_path / "clients/python",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    pyproject = tmp_path / "clients/python/pyproject.toml"
    pyproject.write_text(
        pyproject.read_text().replace(f'version = "{__version__}"', 'version = "1.0.0-rc1"')
    )
    env = {**os.environ, "GITHUB_REF_NAME": "v1.0.0-rc1"}
    res = subprocess.run(
        ["bash", "-eo", "pipefail", "-c", run],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stderr
    assert (tmp_path / "assets/geostudio_client-1.0.0rc1-py3-none-any.whl").is_file()


class _Handler(BaseHTTPRequestHandler):
    seen: list[dict] = []

    def log_message(self, *args: object) -> None:
        pass

    def _reply(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length)
        self.seen.append(
            {"method": self.command, "path": self.path, "headers": self.headers, "body": body}
        )
        if self.path.startswith("/redirect"):
            self.send_response(302)
            self.send_header("Location", "/elsewhere")
            self.end_headers()
            return
        if self.path.startswith("/v1/items/missing"):
            payload, status, ctype = b'{"title": "Not Found"}', 404, "application/problem+json"
        elif "/tiles/" in self.path:
            payload, status, ctype = b"\x1a\x00", 200, "application/vnd.mapbox-vector-tile"
        else:
            payload, status, ctype = b'{"ok": true}', 200, "application/json"
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _reply


@pytest.fixture
def client() -> Iterator[Client]:
    _Handler.seen = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield Client(f"http://127.0.0.1:{server.server_port}/", token="gsk_test")
    finally:
        server.shutdown()


def test_query_path_and_auth_are_encoded_as_the_api_expects(client: Client):
    assert client.list_items_v1_items_get(q="a b", page_size=5, keyword=["x", "y"]) == {"ok": True}
    req = _Handler.seen[-1]
    assert req["path"] == "/v1/items?q=a+b&pageSize=5&keyword=x&keyword=y"
    assert req["headers"]["Authorization"] == "Bearer gsk_test"
    client.get_item_v1_items__item_id__get("a/b")
    assert _Handler.seen[-1]["path"] == "/v1/items/a%2Fb"


def test_binary_responses_are_returned_as_bytes(client: Client):
    tile = client.collection_vector_getTile("c", "WebMercatorQuad", 1, 2, 3)
    assert tile == b"\x1a\x00"
    assert _Handler.seen[-1]["path"] == "/v1/collections/c/tiles/WebMercatorQuad/1/2/3"


def test_json_body_and_headers(client: Client):
    client.update_config_v1_configs__config_id__put("c1", if_match='"3"', body={"a": 1})
    req = _Handler.seen[-1]
    assert req["method"] == "PUT" and req["path"] == "/v1/configs/c1"
    assert json.loads(req["body"]) == {"a": 1}
    assert req["headers"]["Content-Type"] == "application/json"
    assert req["headers"]["If-Match"] == '"3"'


def test_multipart_upload(client: Client):
    client.upload_thumbnail_v1_items__item_id__thumbnail_post(
        "i1", files={"file": ("t.png", b"\x89PNG", "image/png")}
    )
    req = _Handler.seen[-1]
    assert req["headers"]["Content-Type"].startswith("multipart/form-data; boundary=")
    assert b'name="file"; filename="t.png"' in req["body"] and b"\x89PNG" in req["body"]


def test_errors_raise_api_error_with_the_problem(client: Client):
    with pytest.raises(ApiError) as err:
        client.get_item_v1_items__item_id__get("missing")
    assert err.value.status == 404 and err.value.problem == {"title": "Not Found"}


def test_redirects_are_not_followed_so_the_token_never_leaves(client: Client):
    with pytest.raises(ApiError) as err:
        client._request("GET", "/redirect")
    assert err.value.status == 302
    assert [r["path"] for r in _Handler.seen] == ["/redirect"]


def test_base_url_must_be_http():
    with pytest.raises(ValueError):
        Client("file:///etc/passwd")
