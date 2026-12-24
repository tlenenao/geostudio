# SPDX-License-Identifier: Apache-2.0
"""REV-457 : le DAST attaque aussi la validation OIDC réelle (nocturne, jetons forgés)."""

import base64
import hashlib
import hmac
import json
import os
import pathlib
import re
import struct
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
PROBES = REPO / "scripts/ci/dast_oidc_probes.py"


def test_nightly_runs_the_oidc_dast_blocking_after_the_journeys():
    wf = yaml.safe_load((REPO / ".github/workflows/nightly-journeys.yml").read_text())
    steps = wf["jobs"]["journeys"]["steps"]
    runs = [str(s.get("run", "")) for s in steps]
    journeys = runs.index("scripts/ci/nightly-journeys.sh")
    dast = [i for i, r in enumerate(runs) if r == "scripts/ci/dast-oidc.sh"]
    assert len(dast) == 1 and dast[0] > journeys
    step = steps[dast[0]]
    assert not step.get("continue-on-error")
    # Rejoué même quand un parcours a échoué : la stack est montée, la passe reste utile.
    assert step.get("if") == "${{ !cancelled() }}"
    assert any("setup-uv" in str(s.get("uses", "")) for s in steps[: dast[0]])  # dast.sh : uvx


def test_seed_creates_the_three_probe_clients():
    seed = (REPO / "scripts/audit/seed-personas.sh").read_text()
    assert "dast_client geostudio-dast 3600 " in seed
    assert "dast_client geostudio-dast-noaud 3600 '[]'" in seed
    assert "dast_client geostudio-dast-short 2 " in seed
    # Sans le scope `basic` (Keycloak ≥ 25), le jeton n'a pas de `sub` : le cœur le refuse.
    scopes = re.findall(r'"defaultClientScopes":\[([^\]]*)\]', seed)
    assert len(scopes) == 2 and all('"basic"' in s for s in scopes), scopes


def test_dast_dry_run_uses_the_given_token():
    out = subprocess.run(
        [str(REPO / "scripts/ci/dast.sh"), "--dry-run"],
        env={"PATH": "/usr/bin:/bin", "DAST_TOKEN": "tok-123"},
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split("\n")
    assert "Authorization: Bearer tok-123" in out


# --- Sondes contre un faux Keycloak et un faux cœur --------------------------------------


def _seeded(pattern: str) -> str:
    m = re.search(pattern, (REPO / "scripts/audit/seed-personas.sh").read_text())
    assert m, pattern
    return m.group(1)


# Source de vérité : ce que seed-personas.sh pose dans Keycloak.
_PASSWORD = _seeded(r"AUDIT_PASSWORD='([^']+)'")
_OTP_SECRET = _seeded(r'AUDIT_OTP_SECRET="([^"]+)"')


def _totp(secret: str, now: float) -> str:
    """RFC 6238 (SHA-1, 6 chiffres, 30 s), clé = octets du secret comme dans Keycloak."""
    mac = hmac.new(secret.encode(), struct.pack(">Q", int(now // 30)), hashlib.sha1).digest()
    off = mac[-1] & 15
    return f"{(struct.unpack('>I', mac[off : off + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


def test_journey_fixtures_use_the_seeded_credentials():
    env = (REPO / "shell/e2e/journeys/_fixtures/env.ts").read_text()
    assert re.findall(r'password: "([^"]+)"', env) == [_PASSWORD] * 4
    assert f'AUDIT_OTP_SECRET = "{_OTP_SECRET}"' in env


def _b64(obj: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=").decode()


class _Fake:
    """Faux Keycloak (deux hôtes : iss dépend de l'hôte) + faux cœur. `accept` décide
    quels jetons le faux cœur accepte : c'est le défaut injecté."""

    def __init__(self, accept):
        self.valid: set[str] = set()
        self.accept = accept
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                form = parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
                client = form["client_id"][0]
                now = int(time.time())
                # Comme Keycloak : identifiants de la persona seedée, et code OTP courant
                # (audit-admin a un OTP enrôlé, sans quoi le cœur le refuse : S05).
                # Fenêtre précédente tolérée : bascule de pas entre calcul et réception.
                codes = {_totp(_OTP_SECRET, now), _totp(_OTP_SECRET, now - 30)}
                pw, code = form.get("password", [""])[0], form.get("totp", [""])[0]
                if pw != _PASSWORD or code not in codes:
                    self._send(401, b'{"error":"invalid_grant"}')
                    return
                claims = {
                    "iss": f"http://{self.headers['Host']}/realms/geostudio",
                    "aud": [] if client.endswith("noaud") else ["geostudio-core"],
                    "sub": "s",
                    "iat": now,
                    "exp": now + (1 if client.endswith("short") else 3600),
                }
                tok = f"{_b64({'alg': 'RS256', 'kid': 'k'})}.{_b64(claims)}.sig"
                if client == "geostudio-dast" and self.headers["Host"].startswith("localhost"):
                    fake.valid.add(tok)
                self._send(200, json.dumps({"access_token": tok}).encode())

            def do_GET(self):
                tok = self.headers["Authorization"].removeprefix("Bearer ")
                ok = tok in fake.valid or fake.accept(tok)
                self._send(200 if ok else 401, b"{}")

            def _send(self, code, body):
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_address[1]

    def run(self) -> subprocess.CompletedProcess:
        env = {
            **os.environ,
            "CORE_URL": f"http://127.0.0.1:{self.port}",
            "KC_URL": f"http://localhost:{self.port}",
            "KC_ALT_URL": f"http://127.0.0.1:{self.port}",
        }
        try:
            return subprocess.run(
                [sys.executable, str(PROBES)], env=env, capture_output=True, text=True
            )
        finally:
            self.server.shutdown()


def _claims(tok: str) -> dict:
    part = tok.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


def test_probes_pass_when_the_core_refuses_every_forged_token():
    res = _Fake(accept=lambda tok: False).run()
    assert res.returncode == 0, res.stdout + res.stderr
    assert res.stdout.count("ok ") == 9


def test_probes_fail_when_the_core_ignores_the_audience():
    res = _Fake(accept=lambda tok: _claims(tok)["aud"] == []).run()
    assert res.returncode == 1
    assert "KO  audience absente" in res.stdout


def test_probes_fail_when_the_core_accepts_alg_none():
    res = _Fake(accept=lambda tok: tok.endswith(".")).run()
    assert res.returncode == 1
    assert "KO  alg none" in res.stdout


def test_totp_matches_the_rfc_6238_vector():
    assert _totp("12345678901234567890", 59) == "287082"
