# ruff: noqa: E501  (faux `docker` en shell : lignes longues)
# SPDX-License-Identifier: Apache-2.0
"""Comportement de scripts/install.sh (spec 2026-09-14, volet C.1).

Même patron que test_restore_script.py (SP-59) : pas de framework de test
shell dans ce dépôt, donc double de test — un exécutable `docker` et un
exécutable `jq` factices sur un PATH de test, qui journalisent leurs
arguments et renvoient des réponses canned plutôt que de toucher un vrai
Docker/Keycloak. install.sh porte déjà toutes les échappatoires
non-interactives nécessaires (INSTALL_YES, INSTALL_PROFILES/
INSTALL_SEED_DEMO, GEOSTUDIO_PUBLIC_HOST, BACKUP_S3_ENDPOINT,
INSTALL_ADMIN_EMAIL) — posées pour un usage de test jamais écrit avant ce
fichier (le commentaire de confirm() le dit littéralement) ; aucune
modification du script de production n'a été nécessaire (vérifié en
lisant le script en entier avant d'écrire ces tests)."""

import os
import pathlib
import re
import shutil
import stat
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
INSTALL_SH = REPO / "scripts/install.sh"
ENV_EXAMPLE = REPO / ".env.example"

_FAKE_DOCKER = r"""#!/bin/sh
echo "docker $*" >> "$FAKE_BIN_LOG"
if [ "$1" = "compose" ]; then
  shift
  while [ "$1" = "-f" ] || [ "$1" = "--profile" ]; do shift; shift; done
  case "$1" in
    run)
      if printf '%s' "$*" | grep -q "keycloak-db-check"; then
        [ "${FAKE_KC_LEGACY:-0}" = "1" ] && exit 3
      fi
      if printf '%s' "$*" | grep -q "age-keygen"; then
        echo "# created: 2026-12-06T00:00:00Z"
        echo "# public key: age1fakepublickey0123456789"
        echo "AGE-SECRET-KEY-1FAKEPRIVATE"
      fi
      exit 0
      ;;
    config)
      # Comme le vrai compose : une variable `:?` absente de .env fait échouer `config`.
      for v in MINIO_APP_PASSWORD MINIO_EXPORT_PASSWORD MINIO_CDC_PASSWORD MINIO_TITILER_PASSWORD; do
        grep -q "^$v=." .env 2>/dev/null || { echo "required variable $v is missing a value" >&2; exit 1; }
      done
      echo "${FAKE_COMPOSE_PROFILES:-}"
      exit 0
      ;;
    up)
      [ "${FAKE_COMPOSE_UP_FAILS:-0}" = "1" ] && printf '%s' "$*" | grep -q postgis && exit 1
      echo "up GEOSTUDIO_PUBLIC_HOST=${GEOSTUDIO_PUBLIC_HOST-<unset>}" >> "$FAKE_BIN_LOG"
      exit 0
      ;;
    exec)
      shift
      shift
      service="$1"
      shift
      if [ "$service" = "keycloak" ]; then
        if [ -n "${FAKE_KC_FAIL_ON:-}" ]; then
          case "$*" in *"$FAKE_KC_FAIL_ON"*) echo "boom" >&2; exit 1 ;; esac
        fi
        # Authentification kcadm via `sh -c` (Keycloak 26 : mot de passe lu
        # sur stdin par le shell du conteneur, passé par KC_CLI_PASSWORD).
        if [ "$1" = "sh" ]; then
          [ "${FAKE_KC_AUTH_FAILS:-0}" = "1" ] && exit 1
          # S02 : le client de service n'authentifie qu'une fois créé.
          case "$*" in *"--client geostudio-automation"*)
            [ "${FAKE_KC_AUTOMATION_OK:-0}" = "1" ] && exit 0
            grep -q "kcadm.sh create clients -r master" "$FAKE_BIN_LOG" 2>/dev/null && exit 0
            exit 1 ;;
          esac
          exit 0
        fi
        sub="$2"
        if [ "$sub" = "get" ] && [ "$3" = "components" ]; then
          [ "${FAKE_KC_RSA4096_EXISTS:-0}" = "1" ] && echo '[{"id":"rsa-4096-id"}]' || echo "[]"
          exit 0
        fi
        if [ "$sub" = "get" ] && printf '%s' "$*" | grep -q -- "-r master"; then
          case "$3" in
            clients)
              { [ "${FAKE_KC_AUTOMATION_OK:-0}" = "1" ] || grep -q "kcadm.sh create clients -r master" "$FAKE_BIN_LOG" 2>/dev/null; } \
                && echo '[{"id":"automation-client-id"}]' || echo "[]" ;;
            client-scopes) echo '[{"id":"master-admin-api-id","name":"kc-admin-api"}]' ;;
            users) echo '[{"id":"master-admin-id"}]' ;;
            users/master-admin-id/credentials)
              if [ "${FAKE_KC_MASTER_OTP:-0}" = "1" ]; then echo '[{"type":"password"},{"type":"otp"}]'
              else echo '[{"type":"password"}]'; fi ;;
            users/master-admin-id) echo '{"id":"master-admin-id","requiredActions":["UPDATE_PASSWORD"]}' ;;
          esac
          exit 0
        fi
        case "$sub" in
          config)
            [ "${FAKE_KC_AUTH_FAILS:-0}" = "1" ] && exit 1
            exit 0
            ;;
          get)
            resource="$3"
            if printf '%s' "$*" | grep -q "clientId=geostudio-identity-sync"; then
              { [ "${FAKE_KC_SYNC_CLIENT_EXISTS:-0}" = "1" ] || grep -q "kcadm.sh create clients -r geostudio" "$FAKE_BIN_LOG" 2>/dev/null; } && echo '[{"id":"sync-client-id"}]' || echo "[]"
            elif [ "$resource" = "clients" ]; then
              if [ "${FAKE_KC_SHELL_CLIENT_MISSING:-0}" = "1" ]; then
                echo "[]"
              else
                echo "[{\"id\":\"shell-client-fake-id\"}]"
              fi
            elif [ "$resource" = "client-scopes" ]; then
              if [ "${FAKE_KC_MCP_WRITE_EXISTS:-0}" = "1" ]; then
                echo '[{"id":"existing-mcp-write-id","name":"mcp:write"},{"id":"kc-admin-api-id","name":"kc-admin-api"},{"id":"acr-scope-id","name":"acr"}]'
              else
                echo '[{"id":"kc-admin-api-id","name":"kc-admin-api"},{"id":"acr-scope-id","name":"acr"}]'
              fi
            elif printf '%s' "$resource" | grep -q "protocol-mappers/models$"; then
              echo '[{"protocolMapper":"oidc-acr-mapper"}]'
            elif [ "$resource" = "authentication/flows" ]; then
              if [ "${FAKE_KC_FLOW_EXISTS:-0}" = "1" ]; then
                echo '[{"alias":"geostudio browser"}]'
              else
                echo '[{"alias":"browser"}]'
              fi
            elif printf '%s' "$resource" | grep -q "^authentication/flows/.*/executions$"; then
              # S05 : les sous-flux OTP (« … OTP/executions ») ont leurs exécutions, créées ou non.
              if [ "${FAKE_KC_FLOW_EXISTS:-0}" = "1" ] || printf '%s' "$resource" | grep -q "OTP/executions$"; then
                cfg='"authenticationConfig":"cfg-id"'
                [ "${FAKE_KC_OTP_INCOMPLETE:-0}" = "1" ] && cfg='"authenticationConfig":null'
                amr=null; [ "${FAKE_KC_AMR_EXISTS:-0}" = "1" ] && amr='"amr-cfg-id"'
                echo "[{\"id\":\"exec-admin\",\"displayName\":\"geostudio admin OTP\",\"requirement\":\"CONDITIONAL\"},{\"id\":\"cond-exec-id\",\"displayName\":\"Condition - user role\",\"requirement\":\"REQUIRED\",${cfg}},{\"id\":\"otp-exec-id\",\"displayName\":\"OTP Form\",\"requirement\":\"REQUIRED\",\"authenticationConfig\":${amr}}]"
                exit 0
              fi
              echo '[{"id":"exec-forms","displayName":"geostudio browser forms"},{"id":"exec-user-otp","displayName":"geostudio browser Browser - Conditional OTP"}]'
            elif printf '%s' "$*" | grep -q "username=alice"; then
              echo "[{\"id\":\"alice-fake-id\"}]"
            elif printf '%s' "$*" | grep -q "username=bob"; then
              echo "[{\"id\":\"bob-fake-id\"}]"
            elif grep -q "kcadm.sh create users" "$FAKE_BIN_LOG" 2>/dev/null; then
              echo "[{\"id\":\"created-fake-id\"}]"
            elif [ -n "${FAKE_KC_EXISTING_USER_ID:-}" ]; then
              echo "[{\"id\":\"${FAKE_KC_EXISTING_USER_ID}\"}]"
            else
              echo "[]"
            fi
            exit 0
            ;;
          update)
            prev=""
            for a in "$@"; do
              if [ "$prev" = "-f" ] && [ "$a" = "-" ]; then
                echo "STDIN_BODY: $(cat)" >> "$FAKE_BIN_LOG"
              fi
              prev="$a"
            done
            exit 0
            ;;
          create)
            if printf '%s' "$*" | grep -q "client-scopes"; then
              cat >/dev/null
              echo "mcp-write-fake-id"
              exit 0
            fi
            prev=""
            for a in "$@"; do
              if [ "$prev" = "-f" ] && [ "$a" = "-" ]; then
                echo "STDIN_BODY: $(cat)" >> "$FAKE_BIN_LOG"
              fi
              prev="$a"
            done
            exit 0
            ;;
          *)
            exit 0
            ;;
        esac
      elif [ "$service" = "core" ]; then
        if printf '%s' "$*" | grep -q "scripts.seed_demo"; then
          exit 0
        fi
        echo 401
        exit 0
      elif [ "$service" = "tunnel" ] && [ "$1" = "tailscale" ] && [ "$2" = "status" ]; then
        if [ -n "${FAKE_TS_DISCOVERED_HOST:-}" ]; then
          printf '{"Self":{"DNSName":"%s."}}\n' "$FAKE_TS_DISCOVERED_HOST"
        fi
        exit 0
      else
        exit 0
      fi
      ;;
    *)
      exit 0
      ;;
  esac
fi
exit 0
"""

_FAKE_JQ = """#!/usr/bin/env python3
import sys, json

args = sys.argv[1:]
if args == ["--version"]:
    print("fake-jq-1.0")
    sys.exit(0)
filt = args[-1]
data = json.load(sys.stdin)


def first_id(d):
    return d[0]["id"] if d else None


if filt == ".[0].id // empty":
    value = first_id(data)
    print(value if value is not None else "")
elif filt == ".[0].id":
    value = first_id(data)
    print(value if value is not None else "null")
elif filt == ".Self.DNSName // empty":
    value = data.get("Self", {}).get("DNSName")
    print(value if value else "")
elif filt == '.[] | select(.name == "mcp:write") | .id':
    print("\\n".join(s["id"] for s in data if s.get("name") == "mcp:write"))
elif filt == '.[] | select(.name == "kc-admin-api") | .id':
    print("\\n".join(s["id"] for s in data if s.get("name") == "kc-admin-api"))
elif filt == '[.[].alias] | index("geostudio browser") != null':
    print("true" if any(f.get("alias") == "geostudio browser" for f in data) else "false")
elif filt == '[.[].displayName] | index("geostudio admin OTP") != null':
    print("true" if any(f.get("displayName") == "geostudio admin OTP" for f in data) else "false")
elif filt == 'any(.[]; .displayName == "geostudio admin OTP" and .requirement == "CONDITIONAL")':
    ok = any(e.get("displayName") == "geostudio admin OTP" and e.get("requirement") == "CONDITIONAL" for e in data)
    print("true" if ok else "false")
elif filt == 'any(.[]; .displayName == "Condition - user role" and .requirement == "REQUIRED" and (.authenticationConfig // "") != "")':
    ok = any(
        e.get("displayName") == "Condition - user role"
        and e.get("requirement") == "REQUIRED"
        and e.get("authenticationConfig")
        for e in data
    )
    print("true" if ok else "false")
elif filt == 'any(.[]; .displayName == "OTP Form" and .requirement == "REQUIRED")':
    ok = any(e.get("displayName") == "OTP Form" and e.get("requirement") == "REQUIRED" for e in data)
    print("true" if ok else "false")
elif filt == '[.[].type] | index("otp") != null':
    print("true" if any(c.get("type") == "otp" for c in data) else "false")
elif filt == '{requiredActions: ((.requiredActions // []) + ["CONFIGURE_TOTP"] | unique)}':
    actions = sorted(set(data.get("requiredActions") or []) | {"CONFIGURE_TOTP"})
    print(json.dumps({"requiredActions": actions}))
elif filt == '.[] | select(.name | IN("address", "phone", "offline_access", "microprofile-jwt")) | .id':
    out = {"address", "phone", "offline_access", "microprofile-jwt"}
    print("\\n".join(s["id"] for s in data if s.get("name") in out))
elif filt == '.[] | select(.displayName == $n) | .authenticationConfig // empty':
    n = args[args.index("--arg") + 2]
    print("\\n".join(e.get("authenticationConfig") or "" for e in data if e["displayName"] == n))
elif filt == '.[] | select(.name == "acr") | .id':
    print("\\n".join(s["id"] for s in data if s.get("name") == "acr"))
elif filt == '[.[].protocolMapper] | index("oidc-amr-mapper") != null':
    print("true" if any(m.get("protocolMapper") == "oidc-amr-mapper" for m in data) else "false")
elif filt == ".[] | select(.displayName == $n) | .id":
    n = args[args.index("--arg") + 2]
    print("\\n".join(e["id"] for e in data if e["displayName"] == n))
else:
    sys.exit(f"fake jq: unsupported filter {filt!r}")
"""


_FAKE_CURL = r"""#!/bin/sh
echo "curl $*" >> "$FAKE_BIN_LOG"
[ "${FAKE_CURL_FAIL:-0}" = "1" ] && exit 22
# Bundle M01 : curl sans -f, -w '%{http_code}' ; 404 = absent, 000 + code d'erreur = réseau.
case "$*" in *.sigstore.json*)
  [ "${FAKE_CURL_NO_BUNDLE:-0}" = "1" ] && { printf 404; exit 0; }
  [ "${FAKE_CURL_BUNDLE_NETERR:-0}" = "1" ] && { printf 000; exit 6; } ;;
esac
out=""; prev=""
for a in "$@"; do [ "$prev" = "-o" ] && out="$a"; prev="$a"; done
v=$(printf '%s' "$*" | sed -n 's|.*/download/\([^/]*\)/.*|\1|p')
img=ghcr.io/tlenenao/geostudio
[ -n "$out" ] && printf '%s\n' "# geostudio-version: $v" services: \
  "  backup:" "    image: $img-backup@sha256:$(printf %064d 1)" \
  "  core:" "    image: $img-core@sha256:$(printf %064d 0)" > "$out"
case "$*" in *http_code*) printf 200 ;; esac
exit 0
"""

_FAKE_COSIGN = r"""#!/bin/sh
echo "cosign $*" >> "$FAKE_BIN_LOG"
# FAKE_COSIGN_FAIL = images non signées ; FAKE_COSIGN_BLOB_FAIL = compose épinglé (M01).
if [ "$1" = "verify-blob" ]; then [ "${FAKE_COSIGN_BLOB_FAIL:-0}" = "1" ] && exit 1; exit 0; fi
[ "${FAKE_COSIGN_FAIL:-0}" = "1" ] && exit 1
exit 0
"""


@pytest.fixture()
def install_workdir(tmp_path):
    work = tmp_path / "repo"
    (work / "scripts").mkdir(parents=True)
    shutil.copy(INSTALL_SH, work / "scripts/install.sh")
    (work / "scripts/lib").mkdir()
    shutil.copy(REPO / "scripts/lib/common.sh", work / "scripts/lib/common.sh")
    shutil.copy(REPO / "scripts/verify-images.sh", work / "scripts/verify-images.sh")
    mover = work / "scripts/keycloak-move-db.sh"
    mover.write_text('#!/bin/sh\necho "keycloak-move-db $*" >> "$FAKE_BIN_LOG"\n')
    for name in ("docker-compose.yml", "docker-compose.prod.yml"):
        shutil.copy(REPO / name, work / name)
    text = ENV_EXAMPLE.read_text()
    for var in ("PG_PASSWORD", "MINIO_PASSWORD", "KC_PASSWORD"):
        text = re.sub(rf"^{var}=.*$", f"{var}=fixture-{var.lower()}-0123456789", text, flags=re.M)
    # Un .env d'avant la v0.4 n'a pas les mots de passe des rôles Postgres séparés (SEC-02).
    text = re.sub(
        r"^(PG_APP|PG_MIGRATOR|PG_CDC|PG_MONITOR)_PASSWORD=.*\n|^KC_DB_PASSWORD=.*\n",
        "",
        text,
        flags=re.M,
    )
    (work / ".env").write_text(text)
    (work / "deploy/sizing").mkdir(parents=True)
    shutil.copy(REPO / "deploy/sizing/presets.env", work / "deploy/sizing/presets.env")
    return work


@pytest.fixture()
def fake_bin_path(tmp_path):
    bin_dir = tmp_path / "fakebin"
    bin_dir.mkdir()
    log_file = tmp_path / "fake-bin.log"
    log_file.write_text("")

    docker = bin_dir / "docker"
    docker.write_text(_FAKE_DOCKER)
    docker.chmod(docker.stat().st_mode | stat.S_IEXEC)

    jq = bin_dir / "jq"
    jq.write_text(_FAKE_JQ)
    jq.chmod(jq.stat().st_mode | stat.S_IEXEC)

    for name, body in (("curl", _FAKE_CURL), ("cosign", _FAKE_COSIGN)):
        fake = bin_dir / name
        fake.write_text(body)
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)

    return bin_dir, log_file


def _run_install(install_workdir, fake_bin_path, *, extra_env=None, unset_env=None, timeout=30):
    bin_dir, log_file = fake_bin_path
    env = dict(os.environ)
    env["PATH"] = f"{bin_dir}:{env['PATH']}"
    env["FAKE_BIN_LOG"] = str(log_file)
    env["INSTALL_YES"] = "1"
    env["INSTALL_PROFILES"] = ""
    env["INSTALL_SEED_DEMO"] = "0"
    env["INSTALL_CORE_ETL_ENABLED"] = "0"
    env["GEOSTUDIO_PUBLIC_HOST"] = "geostudio-test.example"
    env["TS_AUTHKEY"] = "tskey-test-fake"
    env["INSTALL_INGRESS"] = "tailscale"
    env["BACKUP_S3_ENDPOINT"] = ""
    env["INSTALL_ADMIN_EMAIL"] = "admin@test.example"
    env["INSTALL_ALERT_WEBHOOK_URL"] = "https://hooks.test.example/alert"
    if extra_env:
        env.update(extra_env)
    if unset_env:
        for name in unset_env:
            env.pop(name, None)
    result = subprocess.run(
        ["bash", str(install_workdir / "scripts/install.sh")],
        cwd=install_workdir,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return result, log_file.read_text()


def test_install_creates_an_admin_account_and_writes_core_admin_subs(
    install_workdir, fake_bin_path
):
    result, log = _run_install(install_workdir, fake_bin_path)

    assert result.returncode == 0, result.stderr
    assert "kcadm.sh create users" in log
    env_lines = (install_workdir / ".env").read_text().splitlines()
    assert "CORE_ADMIN_SUBS=created-fake-id" in env_lines


def test_install_reuses_an_existing_admin_account_idempotently(install_workdir, fake_bin_path):
    result, log = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"FAKE_KC_EXISTING_USER_ID": "existing-user-42"},
    )

    assert result.returncode == 0, result.stderr
    assert "kcadm.sh create users" not in log
    env_lines = (install_workdir / ".env").read_text().splitlines()
    assert "CORE_ADMIN_SUBS=existing-user-42" in env_lines


def test_install_fails_cleanly_when_keycloak_never_authenticates(install_workdir, fake_bin_path):
    # La boucle de retry réelle du script (30 tentatives × 2s) s'exécute en
    # entier — ~60s, volontairement non raccourcie (pas de knob dédié dans
    # install.sh, et en ajouter un romprait le patron déjà en place pour ne
    # pas modifier le script de production dans ce volet).
    result, _ = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"FAKE_KC_AUTH_FAILS": "1"},
        timeout=90,
    )

    assert result.returncode == 1
    assert "Échec d'authentification" in result.stderr
    env_lines = (install_workdir / ".env").read_text().splitlines()
    assert "CORE_ADMIN_SUBS=" in env_lines  # jamais écrit


def test_install_selects_profiles_and_launches_the_stack_with_them(install_workdir, fake_bin_path):
    result, log = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={
            "INSTALL_PROFILES": "observability",
            "FAKE_COMPOSE_PROFILES": "observability\netl",
        },
    )

    assert result.returncode == 0, result.stderr
    assert "--profile observability up -d" in log


def test_install_enables_the_core_etl_engine_independently_of_the_qgis_profile(
    install_workdir, fake_bin_path
):
    result, _ = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"INSTALL_CORE_ETL_ENABLED": "1"},
    )

    assert result.returncode == 0, result.stderr
    env_lines = (install_workdir / ".env").read_text().splitlines()
    assert "CORE_ETL_ENABLED=true" in env_lines


def test_install_leaves_the_core_etl_engine_disabled_when_explicitly_set_to_zero(
    install_workdir, fake_bin_path
):
    result, _ = _run_install(install_workdir, fake_bin_path)

    assert result.returncode == 0, result.stderr
    env_lines = (install_workdir / ".env").read_text().splitlines()
    assert "CORE_ETL_ENABLED=false" in env_lines


def test_install_enables_the_core_etl_engine_by_default_when_unset(install_workdir, fake_bin_path):
    # D8 : en non-interactif sans INSTALL_CORE_ETL_ENABLED, le moteur est activé
    result, _ = _run_install(
        install_workdir,
        fake_bin_path,
        unset_env={"INSTALL_CORE_ETL_ENABLED"},
    )

    assert result.returncode == 0, result.stderr
    env_lines = (install_workdir / ".env").read_text().splitlines()
    assert "CORE_ETL_ENABLED=true" in env_lines


def test_install_keeps_an_existing_core_etl_choice_in_non_interactive_mode(
    install_workdir, fake_bin_path
):
    # revue T8 I1 : relancer l'installeur ne réactive jamais un moteur coupé à la main
    env_file = install_workdir / ".env"
    env_file.write_text(
        re.sub(r"^CORE_ETL_ENABLED=.*$", "CORE_ETL_ENABLED=false", env_file.read_text(), flags=re.M)
    )
    result, _ = _run_install(install_workdir, fake_bin_path, unset_env={"INSTALL_CORE_ETL_ENABLED"})

    assert result.returncode == 0, result.stderr
    assert "CORE_ETL_ENABLED=false" in env_file.read_text().splitlines()


def test_install_prompt_defaults_to_the_existing_core_etl_choice():
    # Mode interactif : Entrée garde la valeur courante (la question pose l'inverse du défaut).
    text = INSTALL_SH.read_text()
    body = text[text.index("prompt_etl_engine() {") : text.index("prompt_etl_engine\n")]
    assert 'etl_enabled="$(env_value CORE_ETL_ENABLED)"' in body
    assert 'elif [ "$etl_enabled" = false ]; then' in body
    assert 'confirm "Moteur de pipelines no-code désactivé' in body


_LLM = {
    "INSTALL_LLM_PROVIDER": "openai",
    "INSTALL_LLM_API_URL": "https://user@llm.example.org:8443/v1",
    "INSTALL_LLM_API_KEY": "sk-test-secret",
    "INSTALL_LLM_MODEL": "gpt-test",
}


def test_install_writes_the_llm_provider_with_its_egress_allowlist(install_workdir, fake_bin_path):
    result, log = _run_install(install_workdir, fake_bin_path, extra_env=_LLM)

    assert result.returncode == 0, result.stderr
    lines = (install_workdir / ".env").read_text().splitlines()
    assert "CORE_LLM_PROVIDER=openai" in lines
    assert "CORE_LLM_API_URL=https://user@llm.example.org:8443/v1" in lines
    assert "CORE_LLM_API_KEY=sk-test-secret" in lines
    assert "CORE_LLM_MODEL=gpt-test" in lines
    assert "CORE_LLM_EGRESS_ALLOWLIST=llm.example.org" in lines  # hôte seul (egress_guard)
    assert "sk-test-secret" not in result.stdout + result.stderr + log


_VLLM = {
    "INSTALL_LLM_PROVIDER": "vllm",
    "INSTALL_LLM_API_URL": "http://vllm:8000/v1/chat/completions",
    "INSTALL_LLM_MODEL": "qwen-test",
}


def test_install_configures_a_self_hosted_vllm_provider(install_workdir, fake_bin_path):
    # REV-487 (D7b) : vLLM = API compatible OpenAI sur le réseau privé, clé facultative.
    result, _ = _run_install(install_workdir, fake_bin_path, extra_env=_VLLM)

    assert result.returncode == 0, result.stderr
    lines = (install_workdir / ".env").read_text().splitlines()
    assert "CORE_LLM_PROVIDER=openai" in lines
    assert "CORE_LLM_API_URL=http://vllm:8000/v1/chat/completions" in lines
    assert "CORE_LLM_API_KEY=" in lines
    assert "CORE_LLM_MODEL=qwen-test" in lines
    assert "CORE_LLM_ALLOW_PRIVATE_ENDPOINT=true" in lines
    assert "CORE_LLM_EGRESS_ALLOWLIST=vllm" in lines


def test_install_keeps_private_llm_endpoints_refused_outside_vllm(install_workdir, fake_bin_path):
    # Repasser de vllm à openai puis à none referme l'exception d'adresse privée.
    _run_install(install_workdir, fake_bin_path, extra_env=_VLLM)
    result, _ = _run_install(install_workdir, fake_bin_path, extra_env=_LLM)
    assert result.returncode == 0, result.stderr
    assert (
        "CORE_LLM_ALLOW_PRIVATE_ENDPOINT=false"
        in (install_workdir / ".env").read_text().splitlines()
    )

    _run_install(install_workdir, fake_bin_path, extra_env=_VLLM)
    result, _ = _run_install(
        install_workdir, fake_bin_path, extra_env={"INSTALL_LLM_PROVIDER": "none"}
    )
    assert result.returncode == 0, result.stderr
    lines = (install_workdir / ".env").read_text().splitlines()
    assert "CORE_LLM_PROVIDER=" in lines
    assert "CORE_LLM_ALLOW_PRIVATE_ENDPOINT=false" in lines


def test_install_leaves_the_llm_off_by_default_and_keeps_an_existing_choice(
    install_workdir, fake_bin_path
):
    result, _ = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert "CORE_LLM_PROVIDER=" in (install_workdir / ".env").read_text().splitlines()

    _run_install(install_workdir, fake_bin_path, extra_env=_LLM)
    result, _ = _run_install(install_workdir, fake_bin_path)  # relance sans variable
    assert result.returncode == 0, result.stderr
    assert "CORE_LLM_PROVIDER=openai" in (install_workdir / ".env").read_text().splitlines()


def test_install_fails_loudly_on_an_incomplete_or_unknown_llm_provider(
    install_workdir, fake_bin_path
):
    result, _ = _run_install(
        install_workdir, fake_bin_path, extra_env={"INSTALL_LLM_PROVIDER": "openai"}
    )
    assert result.returncode != 0
    assert "INSTALL_LLM_API_URL" in result.stderr

    result, _ = _run_install(
        install_workdir, fake_bin_path, extra_env={"INSTALL_LLM_PROVIDER": "bogus"}
    )
    assert result.returncode != 0
    assert "INSTALL_LLM_PROVIDER inconnu" in result.stderr


def test_install_refreshes_the_shell_client_redirect_uris_every_run(install_workdir, fake_bin_path):
    """§1.5 de la spec 2026-09-19 : le realm Keycloak n'est importé qu'une
    seule fois par Keycloak lui-même (`--import-realm` n'écrase jamais un
    realm déjà existant, vérifié empiriquement en session) — si le tout
    premier import s'est produit avec un GEOSTUDIO_PUBLIC_HOST différent
    (vide, ancien domaine...), les redirectUris restent périmés pour
    toujours sans ce correctif. install.sh doit donc les réappliquer via
    `kcadm.sh update` à CHAQUE lancement, pas seulement à la création."""
    result, log = _run_install(install_workdir, fake_bin_path)

    assert result.returncode == 0, result.stderr
    assert "get clients -r geostudio -q clientId=geostudio-shell" in log
    assert (
        "update clients/shell-client-fake-id -r geostudio "
        '-s redirectUris=["https://geostudio-test.example/"] -s webOrigins=["+"] '
        "-s directAccessGrantsEnabled=false -s fullScopeAllowed=false"
    ) in log


def test_install_closes_anonymous_dcr(install_workdir, fake_bin_path):
    """REV-415 : l'installeur (re)pose la politique Trusted Hosts fermée (aucun hôte)."""
    result, log = _run_install(install_workdir, fake_bin_path)

    assert result.returncode == 0, result.stderr
    assert (
        "-s subType=anonymous "
        '-s config."host-sending-registration-request-must-match"=["true"] '
        '-s config."client-uris-must-match"=["true"] -s config."trusted-hosts"=[]'
    ) in log


def test_install_disables_demo_accounts_and_the_password_grant(install_workdir, fake_bin_path):
    """AUD-132 : le realm importé en production crée alice/bob (Demo1234!) et
    laisse le flux mot de passe ouvert sur le client public du shell."""
    result, log = _run_install(install_workdir, fake_bin_path)

    assert result.returncode == 0, result.stderr
    assert "-s directAccessGrantsEnabled=false" in log
    for user in ("alice", "bob"):
        assert f"get users -r geostudio -q username={user} -q exact=true" in log
        assert f"update users/{user}-fake-id -r geostudio -s enabled=false" in log


def test_install_refreshes_redirect_uris_even_when_admin_account_already_exists(
    install_workdir, fake_bin_path
):
    """Le rafraîchissement ne doit pas dépendre de la branche "création de
    compte" de prompt_admin — il doit aussi jouer quand le compte admin
    existe déjà (relance normale d'un déploiement stable)."""
    result, log = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"FAKE_KC_EXISTING_USER_ID": "existing-user-42"},
    )

    assert result.returncode == 0, result.stderr
    assert (
        "update clients/shell-client-fake-id -r geostudio "
        '-s redirectUris=["https://geostudio-test.example/"] -s webOrigins=["+"] '
        "-s directAccessGrantsEnabled=false -s fullScopeAllowed=false"
    ) in log


def test_install_fails_explicitly_when_the_shell_client_is_missing(install_workdir, fake_bin_path):
    """Si `geostudio-shell` n'existe pas dans le realm, jq renvoie `null`
    (jq -r '.[0].id' sur une liste vide) — sans garde, la commande update
    suivante deviendrait `update clients/null`, qui échoue côté Keycloak
    réel de façon silencieuse pour ce script (code de sortie non vérifié).
    install.sh doit détecter ce cas et échouer explicitement AVANT de
    tenter le moindre update."""
    result, log = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"FAKE_KC_SHELL_CLIENT_MISSING": "1"},
    )

    assert result.returncode != 0
    assert "clients/null" not in log
    assert "update clients/shell-client-fake-id" not in log


def test_install_refreshes_post_logout_redirect_uris_every_run(install_workdir, fake_bin_path):
    """Même mal que redirectUris (§1.5) mais sur post.logout.redirect.uris,
    utilisé par shell/src/auth/AuthProvider.tsx (post_logout_redirect_uri) —
    sans ce rafraîchissement, la déconnexion resterait cassée sur tout
    déploiement où PUBLIC_HOST diffère du tout premier import du realm."""
    result, log = _run_install(install_workdir, fake_bin_path)

    assert result.returncode == 0, result.stderr
    assert (
        'STDIN_BODY: {"attributes":{"post.logout.redirect.uris":"https://geostudio-test.example/"}}'
    ) in log


def test_install_points_the_shell_client_backchannel_logout_at_the_core(
    install_workdir, fake_bin_path
):
    """REV-423 : sans cette URL sur le client Keycloak du shell, l'endpoint du cœur existe mais
    Keycloak ne l'appelle jamais (livré + testé != câblé)."""
    result, log = _run_install(install_workdir, fake_bin_path)

    assert result.returncode == 0, result.stderr
    assert (
        'STDIN_BODY: {"attributes":{"backchannel.logout.url":'
        '"http://core:8200/v1/auth/backchannel-logout"}}'
    ) in log


def test_install_enables_otel_export_when_observability_profile_is_selected(
    install_workdir, fake_bin_path
):
    """§1.7 de la spec 2026-09-19 : core/worker/cdc-worker exportent vers
    otel-lgtm inconditionnellement dans docker-compose.yml. Sans le profil
    `observability` démarré, ça boucle en échec réseau indéfiniment
    (`Failed to resolve 'otel-lgtm'`, constaté en session, plusieurs
    lignes de log par minute). install.sh doit positionner l'endpoint
    seulement quand ce profil est sélectionné."""
    result, _ = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={
            "INSTALL_PROFILES": "observability",
            "FAKE_COMPOSE_PROFILES": "observability\netl",
        },
    )

    assert result.returncode == 0, result.stderr
    env_lines = (install_workdir / ".env").read_text().splitlines()
    assert "OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-lgtm:4318" in env_lines


def test_install_disables_otel_export_when_observability_profile_is_not_selected(
    install_workdir, fake_bin_path
):
    result, _ = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={
            "INSTALL_PROFILES": "",
            "FAKE_COMPOSE_PROFILES": "observability\netl",
        },
    )

    assert result.returncode == 0, result.stderr
    env_lines = (install_workdir / ".env").read_text().splitlines()
    assert "OTEL_EXPORTER_OTLP_ENDPOINT=" in env_lines
    assert "OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-lgtm:4318" not in env_lines


def test_install_adds_a_missing_env_var_instead_of_silently_skipping_it(
    install_workdir, fake_bin_path
):
    """set_env_var faisait un `sed` pur remplacement — no-op silencieux si la
    ligne n'existe pas encore dans `.env`. `ensure_env_file` conserve un
    `.env` existant tel quel (idempotent), donc un déploiement antérieur à
    l'ajout d'une variable (ex. OTEL_EXPORTER_OTLP_ENDPOINT) ne l'obtenait
    jamais en relançant install.sh, même avec le bon profil sélectionné —
    trouvé en revue finale, reproduit ici en retirant la ligne du `.env`
    avant de lancer l'installeur."""
    env_path = install_workdir / ".env"
    lines = [
        line
        for line in env_path.read_text().splitlines()
        if not line.startswith("OTEL_EXPORTER_OTLP_ENDPOINT=")
    ]
    env_path.write_text("\n".join(lines) + "\n")

    result, _ = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={
            "INSTALL_PROFILES": "observability",
            "FAKE_COMPOSE_PROFILES": "observability\netl",
        },
    )

    assert result.returncode == 0, result.stderr
    env_lines = env_path.read_text().splitlines()
    assert "OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-lgtm:4318" in env_lines


def test_install_exports_the_discovered_public_host_before_launching_the_stack(
    install_workdir, fake_bin_path
):
    """Trouvé en redéploiement Proxmox réel (2026-09-20) : Ansible passe
    GEOSTUDIO_PUBLIC_HOST="" (chaîne vide, mais bien définie) dans
    l'environnement d'install.sh pour déclencher la découverte automatique.
    `set_env_var` n'écrit le nom d'hôte découvert que dans `.env` — jamais
    dans l'environnement du process — et Docker Compose priorise une
    variable de shell déjà définie (même vide) sur `.env` pour la
    substitution `${GEOSTUDIO_PUBLIC_HOST}`. Résultat en production :
    `launch_stack` démarrait Keycloak avec KC_HOSTNAME vide ("Strict
    hostname resolution configured but no hostname setting provided"),
    crash-loop, puis timeout d'authentification à l'API Admin."""
    result, log = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={
            "GEOSTUDIO_PUBLIC_HOST": "",
            "FAKE_TS_DISCOVERED_HOST": "discovered.tailc68a0c.ts.net",
        },
    )

    assert result.returncode == 0, result.stderr
    env_lines = (install_workdir / ".env").read_text().splitlines()
    assert "GEOSTUDIO_PUBLIC_HOST=discovered.tailc68a0c.ts.net" in env_lines
    assert "up GEOSTUDIO_PUBLIC_HOST=discovered.tailc68a0c.ts.net" in log


def test_install_writes_env_values_literally_whatever_their_content(install_workdir, fake_bin_path):
    """P08.02 : `sed "s|^K=.*|K=${v}|"` interprétait `&`, `\\1`, `|` de la valeur
    (clé Tailscale, secret S3) ; l'écriture doit être littérale."""
    tricky = "ab&cd/ef\\1|gh$x"
    result, _ = _run_install(install_workdir, fake_bin_path, extra_env={"TS_AUTHKEY": tricky})
    assert result.returncode == 0, result.stderr
    assert f"TS_AUTHKEY={tricky}" in (install_workdir / ".env").read_text().splitlines()


def test_install_generates_empty_hmac_secrets_in_an_existing_env_and_keeps_set_ones(
    install_workdir, fake_bin_path
):
    """P08.06 : un .env antérieur à bootstrap-env.sh a les secrets HMAC vides
    (défaut compose `:-`) -> liens de partage / export / passerelle admin morts."""
    env_path = install_workdir / ".env"
    text = env_path.read_text().replace(
        "CORE_ADMIN_TOOLS_TOKEN_SECRET=\n", "CORE_ADMIN_TOOLS_TOKEN_SECRET=deja-pose\n"
    )
    env_path.write_text(text)
    result, _ = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    values = dict(line.split("=", 1) for line in env_path.read_text().splitlines() if "=" in line)
    assert len(values["CORE_EXPORT_TOKEN_SECRET"]) >= 32
    assert len(values["CORE_SHARE_LINK_TOKEN_SECRET"]) >= 32
    assert values["CORE_ADMIN_TOOLS_TOKEN_SECRET"] == "deja-pose"


def test_install_locks_down_an_existing_env_and_generates_the_minio_accounts(
    install_workdir, fake_bin_path
):
    """REV-438 : un .env d'avant les comptes MinIO par service reçoit leurs mots de passe, et
    n'est plus lisible que par son propriétaire (install.sh ET upgrade.sh, via common.sh)."""
    env_path = install_workdir / ".env"
    env_path.write_text(
        "".join(
            line + "\n"
            for line in env_path.read_text().splitlines()
            if not line.startswith("MINIO_") or line.startswith(("MINIO_USER", "MINIO_PASSWORD"))
        )
    )
    env_path.chmod(0o644)
    result, _ = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert stat.S_IMODE(env_path.stat().st_mode) == 0o600
    values = dict(line.split("=", 1) for line in env_path.read_text().splitlines() if "=" in line)
    for var in (
        "MINIO_APP_PASSWORD",
        "MINIO_EXPORT_PASSWORD",
        "MINIO_CDC_PASSWORD",
        "MINIO_TITILER_PASSWORD",
    ):
        assert len(values[var]) >= 32, var


def test_install_on_a_blank_machine_generates_env_before_reading_compose(
    install_workdir, fake_bin_path
):
    """Installation à froid v0.6.1 : `compose config` (liste des profils) était lu avant la
    création de .env, donc refusé par les `${MINIO_*_PASSWORD:?}` (REV-438)."""
    (install_workdir / ".env").unlink()
    shutil.copy(ENV_EXAMPLE, install_workdir / ".env.example")
    shutil.copy(REPO / "scripts/bootstrap-env.sh", install_workdir / "scripts/bootstrap-env.sh")
    result, _ = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr


def test_install_pins_the_image_tag_passed_by_the_caller(install_workdir, fake_bin_path):
    """P08.01 : GEOSTUDIO_VERSION (le tag que le playbook vient de checkout)
    l'emporte sur la valeur de .env ; `latest` est signalé."""
    result, _ = _run_install(
        install_workdir, fake_bin_path, extra_env={"GEOSTUDIO_VERSION": "v9.9.9"}
    )
    assert result.returncode == 0, result.stderr
    assert "GEOSTUDIO_VERSION=v9.9.9" in (install_workdir / ".env").read_text().splitlines()
    result, _ = _run_install(
        install_workdir, fake_bin_path, extra_env={"GEOSTUDIO_VERSION": "latest"}
    )
    assert "non reproductibles" in result.stderr


def test_install_never_passes_the_keycloak_admin_password_as_an_argument(
    install_workdir, fake_bin_path
):
    """P08.04 : visible dans `ps` / l'audit Docker sinon ; le mot de passe passe par stdin."""
    env_path = install_workdir / ".env"
    env_path.write_text(env_path.read_text() + "KC_PASSWORD=kcpw-marker-123\n")
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert "config credentials" in log
    assert "kcpw-marker-123" not in log


def test_install_sets_the_public_s3_host_and_endpoint_url(install_workdir, fake_bin_path):
    """REV-315 : sans hôte S3 public, les liens présignés pointent sur minio:9000."""
    result, _ = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"GEOSTUDIO_S3_PUBLIC_HOST": "s3.geostudio-test.example"},
    )
    assert result.returncode == 0, result.stderr
    env_lines = (install_workdir / ".env").read_text().splitlines()
    assert "S3_PUBLIC_HOST=s3.geostudio-test.example" in env_lines
    assert "S3_PUBLIC_ENDPOINT_URL=https://s3.geostudio-test.example" in env_lines


def test_install_warns_when_no_public_s3_host_is_configured(install_workdir, fake_bin_path):
    result, _ = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert "S3_PUBLIC_ENDPOINT_URL non défini" in result.stderr


def test_install_sets_core_env_production_for_a_public_host(install_workdir, fake_bin_path):
    """REV-315 : `.env.example` copie CORE_ENV=development, ce qui neutralise la garde
    S3 ; un hôte public non local doit produire un `.env` de production."""
    assert "CORE_ENV=development" in (install_workdir / ".env").read_text().splitlines()
    result, _ = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    env_lines = (install_workdir / ".env").read_text().splitlines()
    assert "CORE_ENV=production" in env_lines
    assert "CORE_ENV=development" not in env_lines


def test_install_keeps_development_and_warns_on_a_local_host(install_workdir, fake_bin_path):
    result, _ = _run_install(
        install_workdir, fake_bin_path, extra_env={"GEOSTUDIO_PUBLIC_HOST": "localhost"}
    )
    assert result.returncode == 0, result.stderr
    assert "CORE_ENV=development" in (install_workdir / ".env").read_text().splitlines()
    assert "CORE_ENV=development conservé" in result.stderr


def test_install_creates_and_attaches_the_mcp_write_scope(install_workdir, fake_bin_path):
    """GEO-05 : le realm n'est importé qu'au premier boot ; une instance existante doit
    recevoir le scope mcp:write, sinon le copilote perd l'écriture."""
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert "get client-scopes -r geostudio" in log
    assert "create client-scopes -r geostudio -f - -i" in log
    assert (
        "update clients/shell-client-fake-id/optional-client-scopes/mcp-write-fake-id -r geostudio"
        in log
    )
    assert "update default-optional-client-scopes/mcp-write-fake-id -r geostudio" in log


def test_install_reuses_an_existing_mcp_write_scope(install_workdir, fake_bin_path):
    result, log = _run_install(
        install_workdir, fake_bin_path, extra_env={"FAKE_KC_MCP_WRITE_EXISTS": "1"}
    )
    assert result.returncode == 0, result.stderr
    assert "create client-scopes -r" not in log  # S05 : seul le mappeur amr s'ajoute à `acr`
    assert "optional-client-scopes/existing-mcp-write-id -r geostudio" in log


def test_install_enables_raster_and_routing_with_their_profiles(install_workdir, fake_bin_path):
    result, log = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={
            "INSTALL_PROFILES": "raster,routing",
            "FAKE_COMPOSE_PROFILES": "raster\nrouting",
        },
    )
    assert result.returncode == 0, result.stderr
    env_lines = (install_workdir / ".env").read_text().splitlines()
    assert "CORE_RASTER_ENABLED=true" in env_lines
    assert "CORE_ROUTING_URL=http://valhalla:8002" in env_lines
    assert "--profile raster --profile routing up -d" in log


def test_install_keeps_raster_off_without_its_profile(install_workdir, fake_bin_path):
    result, _ = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert "CORE_RASTER_ENABLED=false" in (install_workdir / ".env").read_text().splitlines()


def _seed_env(install_workdir, **kv):
    env = install_workdir / ".env"
    env.write_text(env.read_text() + "".join(f"\n{k}={v}" for k, v in kv.items()) + "\n")


def test_install_rerun_warns_and_adds_raster_profile_instead_of_flipping_the_flag(
    install_workdir, fake_bin_path
):
    _seed_env(install_workdir, CORE_RASTER_ENABLED="true", CORE_TERRAIN3D_ENABLED="true")
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert "profil raster ajouté" in result.stderr
    lines = (install_workdir / ".env").read_text().splitlines()
    assert "CORE_RASTER_ENABLED=true" in lines
    assert "CORE_TERRAIN3D_ENABLED=true" in lines
    assert "--profile raster" in log


def test_install_turns_terrain3d_off_without_raster(install_workdir, fake_bin_path):
    result, _ = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    lines = (install_workdir / ".env").read_text().splitlines()
    assert "CORE_TERRAIN3D_ENABLED=false" in lines


def test_install_clears_valhalla_url_when_routing_profile_is_unchecked(
    install_workdir, fake_bin_path
):
    _seed_env(install_workdir, CORE_ROUTING_URL="http://valhalla:8002")
    result, _ = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    lines = (install_workdir / ".env").read_text().splitlines()
    assert "CORE_ROUTING_URL=" in lines
    assert "CORE_ROUTING_URL=http://valhalla:8002" not in lines


def test_install_keeps_an_external_routing_url(install_workdir, fake_bin_path):
    _seed_env(install_workdir, CORE_ROUTING_URL="http://routing.example:8002")
    result, _ = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert "CORE_ROUTING_URL=http://routing.example:8002" in (
        (install_workdir / ".env").read_text().splitlines()
    )


def _env_of(work):
    return dict(
        line.split("=", 1)
        for line in (work / ".env").read_text().splitlines()
        if "=" in line and not line.startswith("#")
    )


def _preset(name):
    out = {}
    for line in (REPO / "deploy/sizing/presets.env").read_text().splitlines():
        if line.startswith(f"{name}.") and not line.startswith(f"{name}.BUDGET_MIB="):
            key, value = line[len(name) + 1 :].split("=", 1)
            out[key] = value
    return out


def test_install_writes_the_standard_preset_values(install_workdir, fake_bin_path):
    """OPS-12 : GEOSTUDIO_SIZE=standard écrit TOUTES les valeurs du préréglage dans .env."""
    result, _ = _run_install(
        install_workdir, fake_bin_path, extra_env={"GEOSTUDIO_SIZE": "standard"}
    )
    assert result.returncode == 0, result.stderr
    env = _env_of(install_workdir)
    expected = _preset("standard")
    assert expected["PG_MEM_LIMIT"] != _preset("mini")["PG_MEM_LIMIT"]
    assert {k: env.get(k) for k in expected} == expected
    assert env["GEOSTUDIO_SIZE"] == "standard"


def test_install_rewrites_the_caps_when_the_preset_changes_and_keeps_manual_tuning_otherwise(
    install_workdir, fake_bin_path
):
    _run_install(install_workdir, fake_bin_path, extra_env={"GEOSTUDIO_SIZE": "standard"})
    # Même préréglage : un réglage manuel survit.
    env_file = install_workdir / ".env"
    env_file.write_text(env_file.read_text().replace("PG_MEM_LIMIT=3g", "PG_MEM_LIMIT=5g"))
    _run_install(install_workdir, fake_bin_path, extra_env={"GEOSTUDIO_SIZE": "standard"})
    assert _env_of(install_workdir)["PG_MEM_LIMIT"] == "5g"
    # Bascule : toutes les valeurs de `mini` reviennent.
    result, _ = _run_install(install_workdir, fake_bin_path, extra_env={"GEOSTUDIO_SIZE": "mini"})
    assert result.returncode == 0, result.stderr
    env = _env_of(install_workdir)
    expected = _preset("mini")
    assert {k: env.get(k) for k in expected} == expected
    assert env["GEOSTUDIO_SIZE"] == "mini"
    # INSTALL_YES sans GEOSTUDIO_SIZE : le préréglage courant est gardé.
    _run_install(install_workdir, fake_bin_path)
    assert _env_of(install_workdir)["GEOSTUDIO_SIZE"] == "mini"


def test_install_completes_the_missing_keys_of_an_unchanged_standard_preset(
    install_workdir, fake_bin_path
):
    """OPS I1 (revue T5) : une instance standard sans les clés ETL les reçoit au relancement ;
    une valeur déjà posée n'est pas touchée."""
    _run_install(install_workdir, fake_bin_path, extra_env={"GEOSTUDIO_SIZE": "standard"})
    env_file = install_workdir / ".env"
    lines = [
        ln
        for ln in env_file.read_text().splitlines()
        if not ln.startswith(("ETL_WORKER_MEM_LIMIT=", "CORE_ETL_DUCKDB_MEMORY_LIMIT="))
    ]
    env_file.write_text("\n".join(lines).replace("PG_MEM_LIMIT=3g", "PG_MEM_LIMIT=5g") + "\n")
    result, _ = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    env = _env_of(install_workdir)
    assert env["ETL_WORKER_MEM_LIMIT"] == "2560m"
    assert env["CORE_ETL_DUCKDB_MEMORY_LIMIT"] == "1GB"
    assert env["PG_MEM_LIMIT"] == "5g"


def test_install_keeps_the_caps_of_an_env_older_than_the_presets(install_workdir, fake_bin_path):
    """Revue finale OPS I2 : un .env d'avant v0.4 (sans GEOSTUDIO_SIZE) relancé sans préréglage
    explicite garde ses plafonds ; seules les clés absentes reçoivent les valeurs de `mini`."""
    env_file = install_workdir / ".env"
    lines = [
        ln
        for ln in env_file.read_text().splitlines()
        if not ln.startswith(("GEOSTUDIO_SIZE=", "PG_MEM_LIMIT=", "WORKER_MEM_LIMIT="))
    ]
    env_file.write_text("\n".join([*lines, "PG_MEM_LIMIT=4g", "CDC_WORKER_MEM_LIMIT=2g", ""]))
    result, _ = _run_install(install_workdir, fake_bin_path, unset_env=["GEOSTUDIO_SIZE"])
    assert result.returncode == 0, result.stderr
    env = _env_of(install_workdir)
    assert env["PG_MEM_LIMIT"] == "4g" and env["CDC_WORKER_MEM_LIMIT"] == "2g"
    assert env["WORKER_MEM_LIMIT"] == _preset("mini")["WORKER_MEM_LIMIT"]
    assert env["GEOSTUDIO_SIZE"] == "mini"
    assert "conservés" in result.stdout + result.stderr
    # Demande explicite : le préréglage est appliqué en entier.
    env_file.write_text(env_file.read_text().replace("GEOSTUDIO_SIZE=mini\n", ""))
    _run_install(install_workdir, fake_bin_path, extra_env={"GEOSTUDIO_SIZE": "standard"})
    assert _env_of(install_workdir)["PG_MEM_LIMIT"] == _preset("standard")["PG_MEM_LIMIT"]


def test_install_rejects_an_unknown_preset(install_workdir, fake_bin_path):
    result, _ = _run_install(install_workdir, fake_bin_path, extra_env={"GEOSTUDIO_SIZE": "xxl"})
    assert result.returncode == 1
    assert "GEOSTUDIO_SIZE" in result.stderr


def _env(install_workdir):
    return (install_workdir / ".env").read_text().splitlines()


def test_install_acme_mode_needs_no_tailscale_and_persists_compose_file(
    install_workdir, fake_bin_path
):
    result, log = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"INSTALL_INGRESS": "acme", "INSTALL_ACME_EMAIL": "ops@test.example"},
        unset_env=["TS_AUTHKEY"],
    )
    assert result.returncode == 0, result.stderr
    env = _env(install_workdir)
    compose_file = next(line for line in env if line.startswith("COMPOSE_FILE="))
    assert compose_file.startswith(
        "COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml:deploy/ingress/acme.yml"
    )
    assert "ACME_EMAIL=ops@test.example" in env
    assert "-f deploy/ingress/acme.yml" in log
    assert "tunnel" not in log and "funnel" not in log


def test_install_proxy_mode_sets_bind_and_trusted_upstreams(install_workdir, fake_bin_path):
    result, log = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={
            "INSTALL_INGRESS": "proxy",
            "INSTALL_HTTP_BIND": "0.0.0.0:8081",
            "INSTALL_TRUSTED_PROXY_IPS": "10.1.2.3/32",
        },
        unset_env=["TS_AUTHKEY"],
    )
    assert result.returncode == 0, result.stderr
    env = _env(install_workdir)
    assert "GEOSTUDIO_HTTP_BIND=0.0.0.0:8081" in env
    assert "TRUSTED_PROXY_IPS=10.1.2.3/32" in env
    assert "-f deploy/ingress/proxy.yml" in log
    assert "X-Forwarded-Proto" in result.stdout


def test_install_refuses_an_unknown_ingress_mode(install_workdir, fake_bin_path):
    result, _ = _run_install(install_workdir, fake_bin_path, extra_env={"INSTALL_INGRESS": "ngrok"})
    assert result.returncode == 1
    assert "INSTALL_INGRESS inconnu" in result.stderr


def test_install_requires_a_public_host_outside_tailscale(install_workdir, fake_bin_path):
    result, _ = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={
            "INSTALL_INGRESS": "acme",
            "INSTALL_ACME_EMAIL": "ops@test.example",
            "GEOSTUDIO_PUBLIC_HOST": "",
        },
    )
    assert result.returncode == 1
    assert "Nom d'hôte public requis" in result.stderr


def test_install_persists_the_selected_profiles(install_workdir, fake_bin_path):
    result, _ = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={
            "INSTALL_PROFILES": "observability,raster",
            "FAKE_COMPOSE_PROFILES": "observability\nraster",
        },
    )
    assert result.returncode == 0, result.stderr
    assert "COMPOSE_PROFILES=observability,raster" in _env(install_workdir)


def test_install_refuses_the_example_acme_email(install_workdir, fake_bin_path):
    result, _ = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"INSTALL_INGRESS": "acme", "INSTALL_ACME_EMAIL": "admin@votre-domaine.fr"},
        unset_env=["TS_AUTHKEY"],
    )
    assert result.returncode == 1
    assert "Email ACME réel requis" in result.stderr


def test_install_proxy_open_bind_requires_the_exact_proxy_ip(install_workdir, fake_bin_path):
    result, _ = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"INSTALL_INGRESS": "proxy", "INSTALL_HTTP_BIND": "0.0.0.0:8080"},
        unset_env=["TS_AUTHKEY"],
    )
    assert result.returncode == 1
    assert "INSTALL_TRUSTED_PROXY_IPS requis" in result.stderr


def test_install_proxy_default_trusts_loopback_and_docker_bridges_only(
    install_workdir, fake_bin_path
):
    result, _ = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"INSTALL_INGRESS": "proxy"},
        unset_env=["TS_AUTHKEY"],
    )
    assert result.returncode == 0, result.stderr
    assert "TRUSTED_PROXY_IPS=127.0.0.1/32,172.16.0.0/12" in _env(install_workdir)


def test_install_refuses_example_secrets_left_in_env(install_workdir, fake_bin_path):
    env_path = install_workdir / ".env"
    env_path.write_text(
        re.sub(
            r"^PG_PASSWORD=.*$",
            "PG_PASSWORD=ChangezMoiImmediatement!",
            env_path.read_text(),
            flags=re.M,
        )
    )
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 1
    assert "PG_PASSWORD vaut une valeur d'exemple" in result.stderr
    assert " up " not in log


def test_install_generates_a_grafana_admin_password(install_workdir, fake_bin_path):
    result, _ = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    lines = (install_workdir / ".env").read_text().splitlines()
    values = dict(line.split("=", 1) for line in lines if "=" in line)
    assert len(values["GRAFANA_ADMIN_PASSWORD"]) >= 32


def test_install_generates_the_backup_key_and_shows_the_private_key_once(
    install_workdir, fake_bin_path
):
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    env_text = (install_workdir / ".env").read_text()
    assert "BACKUP_AGE_RECIPIENT=age1fakepublickey0123456789" in env_text.splitlines()
    assert "AGE-SECRET-KEY-1FAKEPRIVATE" not in env_text
    assert result.stdout.count("AGE-SECRET-KEY-1FAKEPRIVATE") == 1
    assert "--entrypoint age-keygen backup" in log


def test_install_keeps_an_existing_backup_key(install_workdir, fake_bin_path):
    env_path = install_workdir / ".env"
    env_path.write_text(
        env_path.read_text().replace(
            "BACKUP_AGE_RECIPIENT=\n", "BACKUP_AGE_RECIPIENT=age1alreadyset\n"
        )
    )
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert "age-keygen" not in log
    assert "AGE-SECRET-KEY" not in result.stdout


def test_install_wires_the_alert_webhook_to_backup_and_grafana(install_workdir, fake_bin_path):
    result, _ = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    env = (install_workdir / ".env").read_text().splitlines()
    assert "BACKUP_ALERT_WEBHOOK_URL=https://hooks.test.example/alert" in env
    assert "GRAFANA_ALERT_WEBHOOK_URL=https://hooks.test.example/alert" in env


def test_install_refuses_to_run_without_alert_contact(install_workdir, fake_bin_path):
    result, log = _run_install(
        install_workdir, fake_bin_path, extra_env={"INSTALL_ALERT_WEBHOOK_URL": ""}
    )
    assert result.returncode == 1
    assert "webhook d'alerte est requis" in result.stderr
    assert "up -d postgis" not in log


def test_install_accepts_an_explicit_no_alert_waiver(install_workdir, fake_bin_path):
    result, _ = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"INSTALL_ALERT_WEBHOOK_URL": "", "INSTALL_NO_ALERT_WEBHOOK": "1"},
    )
    assert result.returncode == 0, result.stderr
    assert "ne préviendra personne" in result.stderr


def test_install_rerun_keeps_ingress_profiles_and_proxy_settings(install_workdir, fake_bin_path):
    """I1 (revue T5) : un 2e passage minimal reprend l'état persisté au lieu de le réécrire."""
    first, _ = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={
            "INSTALL_INGRESS": "proxy",
            "INSTALL_HTTP_BIND": "0.0.0.0:8081",
            "INSTALL_TRUSTED_PROXY_IPS": "10.1.2.3/32",
            "INSTALL_PROFILES": "observability,raster",
            "FAKE_COMPOSE_PROFILES": "observability\nraster",
        },
        unset_env=["TS_AUTHKEY"],
    )
    assert first.returncode == 0, first.stderr
    second, _ = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"FAKE_COMPOSE_PROFILES": "observability\nraster"},
        unset_env=["TS_AUTHKEY", "INSTALL_INGRESS", "INSTALL_PROFILES"],
    )
    assert second.returncode == 0, second.stderr
    env = _env(install_workdir)
    assert (
        "COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml:deploy/ingress/proxy.yml"
        ":docker-compose.digests.yml"
    ) in env
    assert "COMPOSE_PROFILES=observability,raster" in env
    assert "GEOSTUDIO_HTTP_BIND=0.0.0.0:8081" in env
    assert "TRUSTED_PROXY_IPS=10.1.2.3/32" in env


def test_install_rerun_keeps_the_acme_email(install_workdir, fake_bin_path):
    acme = {"INSTALL_INGRESS": "acme", "INSTALL_ACME_EMAIL": "ops@test.example"}
    first, _ = _run_install(
        install_workdir, fake_bin_path, extra_env=acme, unset_env=["TS_AUTHKEY"]
    )
    assert first.returncode == 0, first.stderr
    second, _ = _run_install(
        install_workdir,
        fake_bin_path,
        unset_env=["TS_AUTHKEY", "INSTALL_ACME_EMAIL"],
        extra_env={"INSTALL_INGRESS": "acme"},
    )
    assert second.returncode == 0, second.stderr
    assert "ACME_EMAIL=ops@test.example" in _env(install_workdir)


def test_install_non_interactive_without_ingress_fails_instead_of_blocking(
    install_workdir, fake_bin_path
):
    result, _ = _run_install(install_workdir, fake_bin_path, unset_env=["INSTALL_INGRESS"])
    assert result.returncode == 1
    assert "INSTALL_INGRESS requis" in result.stderr


@pytest.mark.parametrize("trusted", ["*", "0.0.0.0/0", "::/0", "10.0.0.1/32,0.0.0.0/0"])
def test_install_refuses_a_wide_open_trusted_proxy_list(install_workdir, fake_bin_path, trusted):
    result, _ = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"INSTALL_INGRESS": "proxy", "INSTALL_TRUSTED_PROXY_IPS": trusted},
        unset_env=["TS_AUTHKEY"],
    )
    assert result.returncode == 1
    assert "ne peut pas faire confiance à tout le monde" in result.stderr


def test_ingress_overlays_declare_no_profiles():
    """I3 (revue T5) : prompt_profiles ne lit que base+prod, un profil d overlay serait caché."""
    overlays = sorted((REPO / "deploy/ingress").glob("*.yml"))
    assert overlays
    for overlay in overlays:
        assert not re.search(r"^\s*profiles\s*:", overlay.read_text(), re.M), overlay.name


@pytest.mark.parametrize(
    "doc",
    [
        "docs/runbooks/2026-07-24-restauration-sauvegardes.md",
        "docs/runbooks/2026-10-12-haute-disponibilite-bornee.md",
        "docs/supply-chain.md",
        "deploy/proxmox/README.md",
        "deploy/oci/README.md",
        "deploy/backup/restore.sh",
    ],
)
def test_ops_docs_do_not_bypass_compose_file(doc):
    """I2 (revue T5) : `-f` fait ignorer COMPOSE_FILE, donc l'overlay d'entrée réseau."""
    assert "-f docker-compose.prod.yml" not in (REPO / doc).read_text()


def test_install_refuses_an_example_secret_whatever_its_case(install_workdir, fake_bin_path):
    env_path = install_workdir / ".env"
    env_path.write_text(
        re.sub(
            r"^MINIO_PASSWORD=.*$",
            "MINIO_PASSWORD=changezmoi-plus-tard",
            env_path.read_text(),
            flags=re.M,
        )
    )
    result, _ = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 1
    assert "MINIO_PASSWORD vaut une valeur d'exemple" in result.stderr


def test_backup_private_key_is_shown_even_if_the_install_fails_afterwards(
    install_workdir, fake_bin_path
):
    """Revue T7 : échec après ensure_backup_key -> la clé est déjà affichée (la relance dira
    « déjà configurée » et ne la remontrera plus)."""
    result, _ = _run_install(
        install_workdir, fake_bin_path, extra_env={"FAKE_COMPOSE_UP_FAILS": "1"}
    )
    assert result.returncode != 0
    assert "AGE-SECRET-KEY-1FAKEPRIVATE" in result.stdout


def test_alert_waiver_is_persisted_for_unattended_reruns(install_workdir, fake_bin_path):
    first, _ = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"INSTALL_ALERT_WEBHOOK_URL": "", "INSTALL_NO_ALERT_WEBHOOK": "1"},
    )
    assert first.returncode == 0, first.stderr
    again, _ = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"INSTALL_ALERT_WEBHOOK_URL": "", "INSTALL_YES": "1"},
    )
    assert again.returncode == 0, again.stderr


def test_install_rerun_keeps_compose_files_it_does_not_manage(install_workdir, fake_bin_path):
    """Revue T8 (I1) : une relance ne retire pas la surcouche PITR (ni toute surcouche ajoutée à la
    main) ; l'entrée réseau, elle, reste celle choisie."""
    _seed_env(
        install_workdir,
        COMPOSE_FILE="docker-compose.yml:docker-compose.prod.yml:deploy/ingress/acme.yml"
        ":deploy/pitr/docker-compose.pitr.yml",
    )
    (install_workdir / "deploy/pitr").mkdir(parents=True)
    (install_workdir / "deploy/pitr/docker-compose.pitr.yml").write_text("services: {}\n")
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    compose_file = [line for line in _env(install_workdir) if line.startswith("COMPOSE_FILE=")]
    assert compose_file == [
        "COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml:deploy/ingress/tailscale.yml"
        ":deploy/pitr/docker-compose.pitr.yml:docker-compose.digests.yml"
        ":docker-compose.pitr-digests.yml"
    ]
    assert "-f deploy/pitr/docker-compose.pitr.yml" in log


def test_install_rerun_drops_a_kept_compose_file_that_no_longer_exists(
    install_workdir, fake_bin_path
):
    """Revue T8 (Minor 4) : une entrée non gérée dont le fichier a disparu ferait échouer toute
    commande compose (« no such file »), y compris la relance de réparation : retirée, avertie."""
    _seed_env(
        install_workdir,
        COMPOSE_FILE="docker-compose.yml:docker-compose.prod.yml:deploy/ingress/acme.yml:deploy/old/gone.yml",
    )
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert "deploy/old/gone.yml n'existe plus" in result.stderr
    assert "gone.yml" not in log
    compose_file = next(line for line in _env(install_workdir) if line.startswith("COMPOSE_FILE="))
    assert "gone.yml" not in compose_file


def test_install_refuses_the_example_webhook_of_the_ansible_vault(install_workdir, fake_bin_path):
    """Revue finale OPS M2 : vault.yml.example recopié tel quel publierait les alertes sur un
    sujet ntfy public."""
    result, _ = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"INSTALL_ALERT_WEBHOOK_URL": "https://ntfy.sh/CHANGEME-geostudio-alertes"},
    )
    assert result.returncode == 1
    assert "valeur d'exemple" in result.stderr


def test_install_keeps_a_distinct_grafana_webhook(install_workdir, fake_bin_path):
    """Revue T9 : un webhook Grafana réglé à la main (≠ celui de la sauvegarde) n'est pas écrasé."""
    env = install_workdir / ".env"
    env.write_text(
        re.sub(
            r"^GRAFANA_ALERT_WEBHOOK_URL=.*$",
            "GRAFANA_ALERT_WEBHOOK_URL=https://grafana-only.test.example/hook",
            env.read_text(),
            flags=re.M,
        )
    )
    result, _ = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    lines = _env(install_workdir)
    assert "GRAFANA_ALERT_WEBHOOK_URL=https://grafana-only.test.example/hook" in lines
    assert "BACKUP_ALERT_WEBHOOK_URL=https://hooks.test.example/alert" in lines


def test_install_rerun_with_a_new_webhook_moves_grafana_along(install_workdir, fake_bin_path):
    """Le webhook commun (Grafana = sauvegarde) suit un changement de webhook à la relance."""
    assert _run_install(install_workdir, fake_bin_path)[0].returncode == 0
    result, _ = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"INSTALL_ALERT_WEBHOOK_URL": "https://hooks.test.example/new"},
    )
    assert result.returncode == 0, result.stderr
    lines = _env(install_workdir)
    assert "GRAFANA_ALERT_WEBHOOK_URL=https://hooks.test.example/new" in lines
    assert "BACKUP_ALERT_WEBHOOK_URL=https://hooks.test.example/new" in lines


def test_install_pins_images_by_digest_and_verifies_them(install_workdir, fake_bin_path):
    result, log = _run_install(
        install_workdir, fake_bin_path, extra_env={"GEOSTUDIO_VERSION": "v0.4.0"}
    )
    assert result.returncode == 0, result.stderr
    assert "releases/download/v0.4.0/docker-compose.digests.yml" in log
    assert (install_workdir / "docker-compose.digests.yml").exists()
    env = (install_workdir / ".env").read_text().splitlines()
    assert next(x for x in env if x.startswith("COMPOSE_FILE=")).endswith(
        ":docker-compose.digests.yml"
    )
    assert "cosign verify" in log and "@sha256:" + "0" * 64 in log
    assert log.index("cosign verify") < log.index("up -d postgis")


def test_install_refuses_unsigned_images(install_workdir, fake_bin_path):
    result, log = _run_install(install_workdir, fake_bin_path, extra_env={"FAKE_COSIGN_FAIL": "1"})
    assert result.returncode == 1
    assert "Signatures d'images invalides" in result.stderr
    assert " up " not in log


def test_install_refuses_a_release_without_pinned_compose(install_workdir, fake_bin_path):
    result, _ = _run_install(install_workdir, fake_bin_path, extra_env={"FAKE_CURL_FAIL": "1"})
    assert result.returncode == 1
    assert "docker-compose.digests.yml introuvable" in result.stderr


def test_install_can_explicitly_run_unpinned_and_unverified(install_workdir, fake_bin_path):
    result, log = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={
            "FAKE_CURL_FAIL": "1",
            "GEOSTUDIO_ALLOW_UNPINNED": "1",
            "GEOSTUDIO_VERIFY_SIGNATURES": "0",
        },
    )
    assert result.returncode == 0, result.stderr
    assert "cosign" not in log
    assert "tirées par tag" in result.stderr and "désactivée" in result.stderr


def test_install_rerun_does_not_duplicate_the_digests_overlay(install_workdir, fake_bin_path):
    for _ in range(2):
        result, _ = _run_install(install_workdir, fake_bin_path)
        assert result.returncode == 0, result.stderr
    env = (install_workdir / ".env").read_text().splitlines()
    line = next(x for x in env if x.startswith("COMPOSE_FILE="))
    assert line.count("docker-compose.digests.yml") == 1


def test_install_pins_pg_wal_ship_only_with_the_pitr_overlay(install_workdir, fake_bin_path):
    """Revue T11 (I1) : sans PITR, aucun fichier ne déclare pg-wal-ship (conteneur fantôme) ; avec,
    docker-compose.pitr-digests.yml l'épingle au digest de l'image backup, après la surcouche."""
    result, _ = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert not (install_workdir / "docker-compose.pitr-digests.yml").exists()
    assert "pitr-digests" not in next(
        x for x in _env(install_workdir) if x.startswith("COMPOSE_FILE=")
    )
    _seed_env(
        install_workdir,
        COMPOSE_FILE="docker-compose.yml:docker-compose.prod.yml:deploy/ingress/tailscale.yml"
        ":deploy/pitr/docker-compose.pitr.yml",
    )
    (install_workdir / "deploy/pitr").mkdir(parents=True)
    (install_workdir / "deploy/pitr/docker-compose.pitr.yml").write_text("services: {}\n")
    for _ in range(2):  # relance : pas de doublon
        result, _ = _run_install(install_workdir, fake_bin_path)
        assert result.returncode == 0, result.stderr
    compose_file = next(x for x in _env(install_workdir) if x.startswith("COMPOSE_FILE="))
    assert compose_file.endswith(
        ":deploy/pitr/docker-compose.pitr.yml:docker-compose.digests.yml:docker-compose.pitr-digests.yml"
    )
    pinned = (install_workdir / "docker-compose.pitr-digests.yml").read_text()
    assert (
        "  pg-wal-ship:\n    image: ghcr.io/tlenenao/geostudio-backup@sha256:" + "0" * 63 + "1"
        in pinned
    )


def test_install_persists_the_signature_opt_out(install_workdir, fake_bin_path):
    """Revue T11 (Minor) : l'opt-out explicite est gardé à la relance (et dit à chaque fois)."""
    result, _ = _run_install(
        install_workdir, fake_bin_path, extra_env={"GEOSTUDIO_VERIFY_SIGNATURES": "0"}
    )
    assert result.returncode == 0, result.stderr
    assert "GEOSTUDIO_VERIFY_SIGNATURES=0" in _env(install_workdir)
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert "cosign" not in log and "désactivée" in result.stderr


def test_install_stops_with_an_actionable_message_without_cosign(install_workdir, fake_bin_path):
    bin_dir, _ = fake_bin_path
    (bin_dir / "cosign").unlink()
    if shutil.which("cosign", path=os.environ["PATH"]):
        pytest.skip("cosign réel installé sur ce poste")
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 1
    assert "cosign introuvable" in result.stderr and "docs.sigstore.dev" in result.stderr
    assert " up " not in log


def test_fetch_digests_says_curl_is_missing(tmp_path):
    result = subprocess.run(
        [
            "bash",
            "-c",
            f'source "{REPO}/scripts/lib/common.sh"; PATH=/nonexistent; fetch_digests v1',
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1 and "curl introuvable" in result.stderr


def _fetch(tmp_path, fake_bin_path, version="v1.2.3", **env):
    bin_dir, log = fake_bin_path
    full = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "FAKE_BIN_LOG": str(log)}
    full.pop("GEOSTUDIO_VERIFY_SIGNATURES", None)
    full.pop("GEOSTUDIO_ALLOW_UNSIGNED_DIGESTS", None)
    result = subprocess.run(
        ["bash", "-c", f'source "{REPO}/scripts/lib/common.sh"; fetch_digests {version}'],
        cwd=tmp_path,
        env={**full, **env},
        capture_output=True,
        text=True,
    )
    return result, log.read_text()


def test_fetch_digests_verifies_the_cosign_bundle_of_the_pinned_compose(tmp_path, fake_bin_path):
    """M01 : le compose épinglé est signé par release.yml ; vérifié avant d'être adopté."""
    result, log = _fetch(tmp_path, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert "releases/download/v1.2.3/docker-compose.digests.yml.sigstore.json" in log
    blob = next(line for line in log.splitlines() if line.startswith("cosign verify-blob"))
    assert "--bundle docker-compose.digests.yml.sigstore.json" in blob
    assert "release\\.yml@refs/tags/v" in blob and "docker-compose.digests.yml.new" in blob
    assert (tmp_path / "docker-compose.digests.yml").exists()
    assert not list(tmp_path.glob("*.sigstore.json")) and not list(tmp_path.glob("*.new"))


def test_fetch_digests_refuses_a_compose_whose_bundle_does_not_verify(tmp_path, fake_bin_path):
    (tmp_path / "docker-compose.digests.yml").write_text("# previous\n")
    result, _ = _fetch(tmp_path, fake_bin_path, FAKE_COSIGN_BLOB_FAIL="1")
    assert result.returncode == 1
    assert "Signature" in result.stderr and "docs.sigstore.dev" in result.stderr
    assert not (tmp_path / "docker-compose.digests.yml").exists()
    assert not list(tmp_path.glob("*.sigstore.json")) and not list(tmp_path.glob("*.new"))


@pytest.mark.parametrize("version", ["v0.6.0", "v0.2.0-rc4"])
def test_fetch_digests_warns_on_a_release_older_than_the_signed_assets(
    tmp_path, fake_bin_path, version
):
    """Releases antérieures à M01 (<= v0.6.0) : pas de bundle, avertissement."""
    result, log = _fetch(tmp_path, fake_bin_path, version, FAKE_CURL_NO_BUNDLE="1")
    assert result.returncode == 0, result.stderr
    assert "non signé" in result.stderr and "verify-blob" not in log
    assert (tmp_path / "docker-compose.digests.yml").exists()


def test_fetch_digests_refuses_a_recent_release_without_bundle(tmp_path, fake_bin_path):
    """Revue M01 : bundle supprimé + compose aux anciens digests = rétrogradation, refusée."""
    (tmp_path / "docker-compose.digests.yml").write_text("# previous\n")
    result, log = _fetch(tmp_path, fake_bin_path, "v0.6.1", FAKE_CURL_NO_BUNDLE="1")
    assert result.returncode == 1
    assert "GEOSTUDIO_ALLOW_UNSIGNED_DIGESTS" in result.stderr and "verify-blob" not in log
    assert not (tmp_path / "docker-compose.digests.yml").exists()
    assert not list(tmp_path.glob("*.sigstore.json")) and not list(tmp_path.glob("*.new"))


def test_fetch_digests_accepts_a_recent_release_without_bundle_on_explicit_opt_out(
    tmp_path, fake_bin_path
):
    result, _ = _fetch(
        tmp_path,
        fake_bin_path,
        "v0.7.0",
        FAKE_CURL_NO_BUNDLE="1",
        GEOSTUDIO_ALLOW_UNSIGNED_DIGESTS="1",
    )
    assert result.returncode == 0, result.stderr
    assert "non signé" in result.stderr


def test_fetch_digests_does_not_take_a_network_error_for_a_missing_bundle(tmp_path, fake_bin_path):
    """Erreur réseau / 5xx sur le bundle : arrêt, même avec l'opt-out des releases non signées."""
    for version in ("v0.6.0", "v0.7.0"):
        result, log = _fetch(
            tmp_path,
            fake_bin_path,
            version,
            FAKE_CURL_BUNDLE_NETERR="1",
            GEOSTUDIO_ALLOW_UNSIGNED_DIGESTS="1",
        )
        assert result.returncode == 1, version
        assert "injoignable" in result.stderr and "verify-blob" not in log
        assert not (tmp_path / "docker-compose.digests.yml").exists()


def test_fetch_digests_skips_the_bundle_check_when_signatures_are_disabled(tmp_path, fake_bin_path):
    result, log = _fetch(tmp_path, fake_bin_path, GEOSTUDIO_VERIFY_SIGNATURES="0")
    assert result.returncode == 0, result.stderr
    assert "verify-blob" not in log


def test_install_generates_the_database_role_passwords(install_workdir, fake_bin_path):
    """SEC-02 : un .env antérieur à la v0.4 n'a pas les mots de passe des rôles séparés."""
    result, _ = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    values = dict(
        line.split("=", 1)
        for line in (install_workdir / ".env").read_text().splitlines()
        if "=" in line
    )
    for var in (
        "PG_APP_PASSWORD",
        "PG_MIGRATOR_PASSWORD",
        "PG_CDC_PASSWORD",
        "PG_MONITOR_PASSWORD",
        "KC_DB_PASSWORD",
    ):
        assert len(values[var]) >= 32 and values[var].isalnum(), var


def test_install_moves_legacy_keycloak_data_before_starting_keycloak(
    install_workdir, fake_bin_path
):
    result, log = _run_install(install_workdir, fake_bin_path, extra_env={"FAKE_KC_LEGACY": "1"})
    assert result.returncode == 0, result.stderr
    assert "keycloak-move-db --yes" in log
    assert log.index("keycloak-move-db") < log.index("up -d postgis pgbouncer minio keycloak")


def test_install_skips_the_move_on_a_fresh_instance(install_workdir, fake_bin_path):
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert "keycloak-move-db" not in log


def test_install_resyncs_realm_hardening_every_run(install_workdir, fake_bin_path):
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert "update realms/geostudio -s sslRequired=external" in log
    assert "passwordPolicy=length(15)" in log and "passwordBlacklist(" in log
    assert "create roles -r geostudio -s name=geostudio-admin" in log
    assert "add-roles -r geostudio --uid created-fake-id --rolename geostudio-admin" in log


def test_install_rotates_in_a_4096_bit_signing_key_once(install_workdir, fake_bin_path):
    """REV-425 : une instance existante reçoit une clé RSA 4096 prioritaire ; pas de doublon."""
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert "create components -r geostudio -s name=rsa-4096-generated" in log
    assert 'config.keySize=["4096"]' in log
    fake_bin_path[1].write_text("")
    _, log2 = _run_install(
        install_workdir, fake_bin_path, extra_env={"FAKE_KC_RSA4096_EXISTS": "1"}
    )
    assert "create components" not in log2


def _env_values(workdir) -> dict[str, str]:
    lines = (workdir / ".env").read_text().splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line)


def test_install_bootstraps_the_automation_client_then_imposes_otp_on_master_admin(
    install_workdir, fake_bin_path
):
    """REV-414 : premier passage par le mot de passe admin, qui crée le client de service du
    realm master ; puis l'action requise CONFIGURE_TOTP est posée sur `admin` (grant mot de
    passe refusé ensuite : « Account is not fully set up », vérifié sur Keycloak 26.8.2)."""
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    secret = _env_values(install_workdir)["KC_AUTOMATION_CLIENT_SECRET"]
    assert len(secret) >= 32
    assert "create clients -r master -f -" in log
    assert "--uusername service-account-geostudio-automation --rolename admin" in log
    assert "update clients/automation-client-id/default-client-scopes/master-admin-api-id" in log
    assert "update users/master-admin-id -r master -f -" in log
    assert 'STDIN_BODY: {"requiredActions": ["CONFIGURE_TOTP", "UPDATE_PASSWORD"]}' in log
    assert not any(secret in line for line in log.splitlines() if line.startswith("docker "))


def test_install_uses_the_automation_client_and_keeps_a_configured_otp(
    install_workdir, fake_bin_path
):
    result, log = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"FAKE_KC_AUTOMATION_OK": "1", "FAKE_KC_MASTER_OTP": "1"},
    )
    assert result.returncode == 0, result.stderr
    assert "--user admin" not in log
    assert "create clients -r master" not in log
    assert "update users/master-admin-id" not in log


def test_install_creates_the_admin_otp_flow_once(install_workdir, fake_bin_path):
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert (
        "create authentication/flows/browser/copy -r geostudio -s newName=geostudio browser" in log
    )
    assert "provider=conditional-user-role" in log and "condUserRole" in log
    assert "-s browserFlow=geostudio browser" in log
    fake_bin_path[1].write_text("")
    _, log2 = _run_install(install_workdir, fake_bin_path, extra_env={"FAKE_KC_FLOW_EXISTS": "1"})
    assert "flows/browser/copy" not in log2
    assert "-s browserFlow=geostudio browser" in log2


def test_install_requires_otp_by_role_and_puts_amr_in_tokens(install_workdir, fake_bin_path):
    """S05/REV-419 : OTP imposé au rôle geostudio-mfa-required (inclus dans geostudio-admin),
    référence `otp` sur le formulaire OTP, mappeur `amr` sur la portée `acr`, sans anticipation."""
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert "-s otpPolicyLookAheadWindow=0" in log
    assert "create roles -r geostudio -s name=geostudio-mfa-required" in log
    assert "--rname geostudio-admin --rolename geostudio-mfa-required" in log
    assert "update authentication/config/cfg-id -r geostudio -f -" in log
    assert '"condUserRole":"geostudio-mfa-required","negate":"false"' in log
    assert '"condUserRole":"geostudio-mfa-required","negate":"true"' in log
    assert "create authentication/executions/otp-exec-id/config -r geostudio -f -" in log
    amr = '"alias":"geostudio-admin-otp-amr","config":{"default.reference.value":"otp","default.reference.maxAge":"36000"}}'
    assert "{" + amr in log
    assert "create client-scopes/acr-scope-id/protocol-mappers/models" in log
    assert "-s protocolMapper=oidc-amr-mapper" in log
    assert log.index("oidc-amr-mapper") < log.index("-s browserFlow=geostudio browser")


def test_install_repairs_the_amr_lifetime_of_an_existing_realm(install_workdir, fake_bin_path):
    """Realm posé par v0.6.0/v0.6.1 : référence `otp` sans maxAge, donc 403 pour tout admin dès la
    seconde suivante. La relance (et upgrade.sh) met la configuration à jour, sans la recréer."""
    result, log = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"FAKE_KC_FLOW_EXISTS": "1", "FAKE_KC_AMR_EXISTS": "1"},
    )
    assert result.returncode == 0, result.stderr
    assert "update authentication/config/amr-cfg-id -r geostudio -f -" in log
    assert '{"id":"amr-cfg-id","alias":"geostudio-admin-otp-amr"' in log
    assert "authentication/executions/otp-exec-id/config" not in log


def test_install_refuses_a_half_created_admin_otp_flow(install_workdir, fake_bin_path):
    """Re-revue T10-12 I1 : sous-flux présent mais condition sans configuration (passage
    interrompu) : la relance échoue au lieu d'annoncer un realm durci."""
    result, log = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"FAKE_KC_FLOW_EXISTS": "1", "FAKE_KC_OTP_INCOMPLETE": "1"},
    )
    assert result.returncode != 0
    assert "Sous-flux OTP admin incomplet" in result.stderr
    assert "-s browserFlow=geostudio browser" not in log


def test_install_tolerates_only_an_already_granted_view_users_role(install_workdir, fake_bin_path):
    """Re-revue T10-12 m5 : `add-roles … view-users` ne doit plus avaler un échec réel."""
    ko, _ = _run_install(
        install_workdir, fake_bin_path, extra_env={"FAKE_KC_FAIL_ON": "--rolename view-users"}
    )
    assert ko.returncode != 0


def test_install_provisions_the_identity_sync_client_without_leaking_its_secret(
    install_workdir, fake_bin_path
):
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    values = dict(
        line.split("=", 1)
        for line in (install_workdir / ".env").read_text().splitlines()
        if "=" in line
    )
    secret = values["CORE_IDENTITY_SYNC_CLIENT_SECRET"]
    assert len(secret) >= 32
    assert "create clients -r geostudio -f -" in log
    assert "STDIN_BODY:" in log and secret in log.split("STDIN_BODY:", 1)[1]
    assert not any(secret in line for line in log.splitlines() if line.startswith("docker "))
    assert "--cclientid realm-management --rolename view-users" in log
    # Keycloak 26.8 : sans la portée kc-admin-api, le jeton client_credentials reçoit 401.
    assert "update clients/sync-client-id/default-client-scopes/kc-admin-api-id -r geostudio" in log


def test_install_temporary_admin_password_satisfies_the_policy(install_workdir, fake_bin_path):
    result, _ = _run_install(install_workdir, fake_bin_path)
    password = result.stdout.split("mot de passe temporaire : ", 1)[1].split()[0]
    assert 15 <= len(password) <= 128  # REV-418 : length(15) and maxLength(128)


def test_install_fails_when_the_sync_client_secret_rotation_fails(install_workdir, fake_bin_path):
    """Revue T10 I1 : `ensure_identity_sync_client … || exit 1` neutralisait `set -e` ; une
    rotation du secret en échec laissait `.env` et Keycloak désaccordés."""
    result, _ = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={
            "FAKE_KC_SYNC_CLIENT_EXISTS": "1",
            "FAKE_KC_FAIL_ON": "update clients/sync-client-id -r",
        },
    )
    assert result.returncode != 0


@pytest.mark.parametrize(
    ("url", "host"),
    [
        ("https://LLM.Example.org/v1", "llm.example.org"),
        ("https://[::1]:8080/v1", "::1"),
        ("https://llm.example.org?x=1", "llm.example.org"),
        ("https://u:p@llm.example.org#frag", "llm.example.org"),
    ],
)
def test_install_extracts_the_llm_host_in_lowercase_for_the_egress_allowlist(
    install_workdir, fake_bin_path, url, host
):
    env = {**_LLM, "INSTALL_LLM_API_URL": url}
    result, _ = _run_install(install_workdir, fake_bin_path, extra_env=env)
    assert result.returncode == 0, result.stderr
    lines = (install_workdir / ".env").read_text().splitlines()
    assert f"CORE_LLM_EGRESS_ALLOWLIST={host}" in lines


def test_install_escapes_dollar_in_the_llm_key_and_locks_down_env(install_workdir, fake_bin_path):
    """compose interpole `$` dans .env ; la clé est un secret (.env en 600)."""
    env = {**_LLM, "INSTALL_LLM_API_KEY": "sk-$ab&c/d\"e'$$f"}
    result, _ = _run_install(install_workdir, fake_bin_path, extra_env=env)
    assert result.returncode == 0, result.stderr
    path = install_workdir / ".env"
    assert "CORE_LLM_API_KEY=sk-$$ab&c/d\"e'$$$$f" in path.read_text().splitlines()
    assert path.stat().st_mode & 0o777 == 0o600


def test_install_warns_when_llm_settings_come_without_a_provider(install_workdir, fake_bin_path):
    env = {k: v for k, v in _LLM.items() if k != "INSTALL_LLM_PROVIDER"}
    result, _ = _run_install(install_workdir, fake_bin_path, extra_env=env)
    assert result.returncode == 0, result.stderr
    assert "INSTALL_LLM_PROVIDER n'est pas défini" in result.stderr
    assert "CORE_LLM_PROVIDER=openai" not in (install_workdir / ".env").read_text()


@pytest.mark.parametrize("guide", ["docs/guides/deploiement.md", "docs/guides/deploiement.en.md"])
def test_every_installer_env_knob_is_documented_in_the_deployment_guide(guide):
    """#272 : guide et installeur racontent la même chose. Une variable lue par l'installeur
    (ex. INSTALL_ALERT_WEBHOOK_URL, rendue obligatoire en non interactif par OPS-10) et absente
    du guide = une installation automatisée qui échoue sans que la doc l'annonce."""
    sources = [INSTALL_SH, *sorted((REPO / "scripts/lib").glob("*.sh"))]
    knobs = {k for p in sources for k in re.findall(r"\$\{(INSTALL_[A-Z_]+)", p.read_text())}
    assert "INSTALL_ALERT_WEBHOOK_URL" in knobs  # le motif suit toujours le script
    text = (REPO / guide).read_text(encoding="utf-8")
    assert sorted(k for k in knobs if k not in text) == []


@pytest.mark.parametrize("guide", ["docs/guides/deploiement.md", "docs/guides/deploiement.en.md"])
def test_deployment_guide_warns_the_backup_private_key_is_shown_once(guide):
    """OPS-02 : la clé privée age n'est stockée nulle part ; le guide doit le dire avant l'install."""
    assert "AGE-SECRET-KEY-" in (REPO / guide).read_text(encoding="utf-8")


def test_install_wires_clamd_with_the_antivirus_profile(install_workdir, fake_bin_path):
    """REV-451 : le profil démarre clamd ET pose son adresse (piège n°2)."""
    result, log = _run_install(
        install_workdir,
        fake_bin_path,
        extra_env={"INSTALL_PROFILES": "antivirus", "FAKE_COMPOSE_PROFILES": "antivirus"},
    )
    assert result.returncode == 0, result.stderr
    assert "CORE_CLAMAV_ADDRESS=clamav:3310" in (install_workdir / ".env").read_text().splitlines()
    assert "--profile antivirus up -d" in log


def test_install_clears_the_clamd_address_when_the_antivirus_profile_is_unchecked(
    install_workdir, fake_bin_path
):
    """Sans le profil, une adresse clamd restée posée refuserait tout téléversement (fermé)."""
    _seed_env(install_workdir, CORE_CLAMAV_ADDRESS="clamav:3310")
    result, _ = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    lines = (install_workdir / ".env").read_text().splitlines()
    assert "CORE_CLAMAV_ADDRESS=" in lines
    assert "CORE_CLAMAV_ADDRESS=clamav:3310" not in lines
