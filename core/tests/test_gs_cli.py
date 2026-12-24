# SPDX-License-Identifier: Apache-2.0
"""X03 : CLI `gs` (santé, import, export via l'API ; sauvegarde/restauration via compose)."""

import json
import sys
import threading
import tomllib
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "clients/python/src"))

from geostudio_client import cli  # noqa: E402


class _Api(BaseHTTPRequestHandler):
    seen: list[dict] = []
    state: dict = {}

    def log_message(self, *args: object) -> None:
        pass

    def _json(self, payload: object, status: int = 200) -> None:
        raw = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _reply(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.seen.append(
            {"method": self.command, "path": self.path, "headers": self.headers, "body": body}
        )
        base = f"http://127.0.0.1:{self.server.server_port}"
        st = self.state
        if self.path == "/health":
            return self._json({"status": "ok", "database": st.get("db", "ok")})
        if self.path == "/v1/uploads/presign":
            return self._json({"uploadUrl": f"{base}/s3/put", "key": "t/k-data.csv"})
        if self.path == "/s3/put":
            return self._json({})
        if self.path == "/v1/uploads":
            return self._json({"jobId": "j1"}, 201)
        if self.path == "/v1/uploads/j1":
            st["polls"] = st.get("polls", 0) + 1
            status = "running" if st["polls"] < 2 else st.get("final", "done")
            return self._json({"status": status, "errorMessage": None, "collectionId": "c1"})
        if self.path.startswith("/v1/collections/c1/export/items"):
            if st.get("async"):
                return self._json({"jobId": "e1"}, 202)
            return self._json({"type": "FeatureCollection", "features": []})
        if self.path == "/v1/collections/c1/export/jobs/e1":
            return self._json({"id": "e1", "status": "done", "resultUrl": st["result_url"]})
        if self.path == "/s3/result":
            self.send_response(200)
            self.send_header("Content-Type", "application/geopackage+sqlite3")
            self.end_headers()
            return self.wfile.write(b"GPKG")
        return self._json({"title": "Not Found"}, 404)

    do_GET = do_POST = do_PUT = _reply


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    _Api.seen, _Api.state = [], {}
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Api)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setenv("GS_URL", url)
    monkeypatch.setenv("GS_TOKEN", "gsk_test")
    monkeypatch.setattr(cli, "POLL_SECONDS", 0.01)
    try:
        yield url
    finally:
        server.shutdown()


def test_console_script_is_gs():
    project = tomllib.loads((ROOT / "clients/python/pyproject.toml").read_text())
    assert project["project"]["scripts"]["gs"] == "geostudio_client.cli:main"


def test_health_exit_code_follows_the_database(api: str):
    assert cli.main(["health"]) == 0
    assert "Authorization" not in _Api.seen[-1]["headers"]
    _Api.state["db"] = "unreachable"
    assert cli.main(["health"]) == 1


def test_import_uploads_to_presigned_url_then_waits_for_the_job(api: str, tmp_path: Path):
    src = tmp_path / "data.csv"
    src.write_bytes(b"a,b\n1,2\n")
    assert cli.main(["import", str(src), "--title", "Routes"]) == 0
    presign, put, create = _Api.seen[0], _Api.seen[1], _Api.seen[2]
    assert json.loads(presign["body"]) == {
        "filename": "data.csv",
        "contentType": "text/csv",
        "size": 8,
    }
    assert put["method"] == "PUT" and put["body"] == b"a,b\n1,2\n"
    assert put["headers"]["Content-Type"] == "text/csv"
    assert "Authorization" not in put["headers"]  # le jeton ne part pas vers S3
    assert json.loads(create["body"]) == {
        "key": "t/k-data.csv",
        "filename": "data.csv",
        "collectionTitle": "Routes",
    }
    assert create["headers"]["Authorization"] == "Bearer gsk_test"
    assert _Api.state["polls"] == 2


def test_import_failure_is_a_non_zero_exit(api: str, tmp_path: Path):
    src = tmp_path / "data.csv"
    src.write_bytes(b"x")
    _Api.state["final"] = "error"
    assert cli.main(["import", str(src), "--collection", "c9"]) == 1
    assert json.loads(_Api.seen[2]["body"])["collectionId"] == "c9"


def test_export_sync_writes_the_response(api: str, tmp_path: Path):
    out = tmp_path / "out.geojson"
    assert cli.main(["export", "c1", "--format", "geojson", "-o", str(out)]) == 0
    assert json.loads(out.read_text()) == {"type": "FeatureCollection", "features": []}
    assert _Api.seen[0]["path"] == "/v1/collections/c1/export/items?format=geojson"


def test_export_async_polls_then_downloads(api: str, tmp_path: Path):
    _Api.state.update({"async": True, "result_url": f"{api}/s3/result"})
    out = tmp_path / "out.gpkg"
    assert cli.main(["export", "c1", "--format", "gpkg", "-o", str(out)]) == 0
    assert out.read_bytes() == b"GPKG"
    assert "Authorization" not in _Api.seen[-1]["headers"]


def test_export_refuses_a_non_http_result_url(api: str, tmp_path: Path):
    secret = tmp_path / "secret"
    secret.write_text("s3cr3t")
    _Api.state.update({"async": True, "result_url": secret.as_uri()})
    out = tmp_path / "out.gpkg"
    assert cli.main(["export", "c1", "--format", "gpkg", "-o", str(out)]) == 1
    assert not out.exists()


def _capture(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    calls: list[list[str]] = []
    monkeypatch.setattr(cli, "_run", lambda argv: calls.append(argv) or 0)
    monkeypatch.delenv("COMPOSE_FILE", raising=False)
    return calls


def test_backup_runs_the_backup_script_in_the_backup_service(monkeypatch: pytest.MonkeyPatch):
    calls = _capture(monkeypatch)
    assert cli.main(["backup"]) == 0
    assert calls == [
        [
            "docker",
            "compose",
            "-f",
            "docker-compose.yml",
            "-f",
            "docker-compose.prod.yml",
            "run",
            "--rm",
            "--entrypoint",
            "/usr/local/bin/backup.sh",
            "backup",
        ]
    ]
    monkeypatch.setenv("COMPOSE_FILE", "a.yml:b.yml")
    cli.main(["backup"])
    assert calls[-1][:3] == ["docker", "compose", "run"]


def test_restore_requires_confirmation_and_a_dump(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    calls = _capture(monkeypatch)
    archive = tmp_path / "20261223-030000"
    archive.mkdir()
    assert cli.main(["restore", str(archive), "--yes"]) == 2  # pas de postgres.dump
    (archive / "postgres.dump").write_bytes(b"x")
    assert cli.main(["restore", str(archive)]) == 2  # pas de --yes : restauration destructive
    assert calls == []
    assert cli.main(["restore", str(archive), "--yes"]) == 0
    assert calls[0][-6:] == [
        "-v",
        f"{archive}:/backup/restore:ro",
        "--entrypoint",
        "/usr/local/bin/restore.sh",
        "backup",
        "20261223-030000",
    ]


def test_commands_match_the_restore_runbook():
    runbook = (ROOT / "docs/runbooks/2026-07-24-restauration-sauvegardes.md").read_text()
    assert "--entrypoint /usr/local/bin/restore.sh backup <horodatage>" in runbook
    assert ":/backup/restore:ro" in runbook
    assert "--entrypoint /usr/local/bin/backup.sh backup" in runbook
