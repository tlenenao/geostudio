# SPDX-License-Identifier: Apache-2.0
# ruff: noqa: E501
"""Équivalent de `test_deployability.py` pour le chart Helm (ARC-29).

Piège n°2 (« livré ≠ câblé ») : on vérifie la **valeur rendue** par `helm template`, jamais la simple
présence d'un nom dans un template. Chaque variable d'environnement d'un service du compose a sa contrepartie
dans le workload homonyme, avec la même valeur par défaut (exceptions justifiées ci-dessous) ; les secrets ne
passent que par `secretKeyRef` ; tout conteneur est non-root, sondé, et ses commandes de sonde sont celles du
healthcheck du compose.

Nécessite le binaire `helm`. Sans lui : skip, sauf si GEOSTUDIO_REQUIRE_HELM=1 (CI) — un skip silencieux
est exactement le piège SP-43.
"""

import os
import pathlib
import re
import shutil
import subprocess

import pytest
import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
CHART = REPO / "deploy/helm/geostudio"
COMPOSE = yaml.safe_load((REPO / "docker-compose.yml").read_text())["services"]

HELM = os.environ.get("HELM_BIN") or shutil.which("helm")
if not HELM and os.environ.get("GEOSTUDIO_REQUIRE_HELM") == "1":
    raise RuntimeError("GEOSTUDIO_REQUIRE_HELM=1 mais `helm` est introuvable")
pytestmark = pytest.mark.skipif(not HELM, reason="helm absent")

SECRET_NAME = re.compile(r"(SECRET|PASSWORD|_API_KEY|MASTER_KEY|ACCESS_KEY|DATABASE_URL)")
# Écarts volontaires compose → chart, avec la raison.
ALLOWED_DIFF = {
    "CORE_AUTH_MODE": "core refuse mock hors CORE_ENV=development ; défaut oidc en cluster",
    "CORE_ADMIN_TOOLS_GATEWAY_URL": "passerelle admin = Traefik compose uniquement (https://${DOMAIN})",
    "SHELL_BASE_URL": "calculé : service shell du release",
    "EXPORT_CORE_INTERNAL_URL": "calculé : service core du release",
    "SHELL_CORE_INTERNAL_URL": "calculé : service core du release (P10)",
    "VITE_AUTH_MODE": "idem CORE_AUTH_MODE",
    "CORE_CORS_ALLOWED_ORIGINS": "compose : shell :8300 du démarrage rapide ; cluster : même hôte",
    "CORE_MIGRATION_DATABASE_URL": "compose : core lance alembic au démarrage ; chart : Job de migration dédié (be449f45)",
    "CORE_DUCKDB_MEMORY_LIMIT": "chart = préréglage standard (1GB) ; défaut compose = mini (512MB)",
    "CORE_IDENTITY_SYNC_CLIENT_SECRET": "worker seul (synchro Keycloak, file maintenance) ; vidé dans etl-worker",
    "GEOSTUDIO_VERSION": "calculé : tag d'image du release (compose : variable d'opérateur)",
    "CORE_CSP_MODE": "chart = enforce comme l'overlay prod (REV-432) ; compose de base (dev) = report-only",
}
# compose service -> (workload suffixe, valeurs --set pour l'activer)
WORKLOADS = {
    "core": ("core", []),
    "worker": ("worker", []),
    "cdc-worker": ("cdc-worker", []),
    "etl-worker": ("etl-worker", []),
    "export-worker": ("export-worker", ["exportWorker.enabled=true"]),
    "shell": ("shell", []),
}


def render(*sets: str, secret: bool = True) -> list[dict]:
    args = [HELM, "template", "rel", str(CHART)]
    if secret:
        args += ["--set", "secrets.existingSecret=gs-secrets"]
    for s in sets:
        args += ["--set", s]
    out = subprocess.run(args, check=True, capture_output=True, text=True).stdout
    return [d for d in yaml.safe_load_all(out) if d]


@pytest.fixture(scope="module")
def docs() -> list[dict]:
    return render("exportWorker.enabled=true")


def _deployment(docs: list[dict], suffix: str) -> dict:
    (d,) = [
        d
        for d in docs
        if d["kind"] == "Deployment" and d["metadata"]["name"] == f"rel-geostudio-{suffix}"
    ]
    return d


def _container(docs: list[dict], suffix: str) -> dict:
    return _deployment(docs, suffix)["spec"]["template"]["spec"]["containers"][0]


def _compose_default(raw: object) -> str:
    raw = str(raw)
    m = re.fullmatch(r"\$\{[A-Z_0-9]+(?::-(.*))?\}", raw)
    return (m.group(1) or "") if m else raw


def _rendered_env(docs: list[dict], suffix: str) -> tuple[dict[str, str], dict[str, dict]]:
    """(valeurs en clair = ConfigMap + env littéraux, secretKeyRef par nom)."""
    c = _container(docs, suffix)
    plain: dict[str, str] = {}
    for ef in c.get("envFrom", []):
        cm = next(
            d
            for d in docs
            if d["kind"] == "ConfigMap" and d["metadata"]["name"] == ef["configMapRef"]["name"]
        )
        plain.update(cm["data"])
    refs: dict[str, dict] = {}
    for e in c.get("env", []):
        if "value" in e:
            plain[e["name"]] = e["value"]
        else:
            refs[e["name"]] = e["valueFrom"]["secretKeyRef"]
    return plain, refs


@pytest.mark.parametrize("service", list(WORKLOADS))
def test_every_compose_env_var_has_its_rendered_counterpart(docs, service):
    suffix = WORKLOADS[service][0]
    plain, refs = _rendered_env(docs, suffix)
    for name, raw in COMPOSE[service].get("environment", {}).items():
        if name in ALLOWED_DIFF and name not in plain and name not in refs:
            continue  # écart justifié et absent du chart (ex. migrateur : Job de migration)
        if SECRET_NAME.search(name):
            assert name in refs, f"{service}: secret {name} absent du chart (secretKeyRef)"
            assert refs[name]["key"] == name and refs[name]["name"] == "gs-secrets"
            assert name not in plain, f"{service}: secret {name} rendu en clair"
            continue
        assert name in plain, f"{service}: {name} du compose n'est pas rendu"
        if name not in ALLOWED_DIFF:
            assert plain[name] == _compose_default(raw), (
                f"{service}: {name} = {plain[name]!r} (chart) vs {_compose_default(raw)!r} (compose)"
            )


def test_secrets_never_in_values_and_required():
    values = yaml.safe_load((CHART / "values.yaml").read_text())
    flat = list(values["config"]) + list(values["shell"]["env"])
    assert not [k for k in flat if SECRET_NAME.search(k)], "un secret est défini dans values.yaml"
    assert values["secrets"]["existingSecret"] == ""
    failed = subprocess.run([HELM, "template", "rel", str(CHART)], capture_output=True, text=True)
    assert failed.returncode != 0 and "existingSecret" in failed.stderr


def test_every_workload_is_non_root_hardened_and_probed(docs):
    for kind_suffix in ["core", "worker", "cdc-worker", "export-worker", "shell"]:
        c = _container(docs, kind_suffix)
        sc = c["securityContext"]
        assert (
            sc["runAsNonRoot"] is True and isinstance(sc["runAsUser"], int) and sc["runAsUser"] > 0
        )
        assert sc["allowPrivilegeEscalation"] is False and sc["capabilities"] == {"drop": ["ALL"]}
        assert "livenessProbe" in c, kind_suffix
        assert "readinessProbe" in c or "startupProbe" in c, kind_suffix


@pytest.mark.parametrize("service", ["cdc-worker"])
def test_exec_probes_run_the_compose_healthcheck_command(docs, service):
    compose_test = COMPOSE[service]["healthcheck"]["test"]
    expected = compose_test[1:] if compose_test[0] == "CMD" else ["sh", "-c", compose_test[1]]
    probe = _container(docs, service)["livenessProbe"]["exec"]["command"]
    assert probe == expected


@pytest.mark.parametrize("service", ["worker", "etl-worker", "export-worker"])
def test_worker_liveness_is_the_local_heartbeat_and_the_compose_status_includes_it(docs, service):
    """OPS-14 : liveness = battement local seul (une panne Postgres ne redémarre pas tous les
    workers) ; le healthcheck compose (statut, ne redémarre rien) le contient en plus."""
    alive = ["python", "-m", "scripts.healthcheck_worker_alive"]
    c = _container(docs, service)
    assert c["livenessProbe"]["exec"]["command"] == alive
    assert c["startupProbe"]["exec"]["command"] == alive
    assert "scripts.healthcheck_worker_alive" in " ".join(COMPOSE[service]["healthcheck"]["test"])


def test_http_probes_target_the_compose_healthcheck_endpoints(docs):
    core = _container(docs, "core")
    assert "localhost:8200/health" in COMPOSE["core"]["healthcheck"]["test"][-1]
    assert core["livenessProbe"]["httpGet"]["path"] == "/health"
    # start_period 180s (migrations) du compose : le startupProbe tolère au moins autant
    sp = core["startupProbe"]
    assert sp["periodSeconds"] * sp["failureThreshold"] >= 180
    assert "127.0.0.1:8300/" in " ".join(COMPOSE["shell"]["healthcheck"]["test"])
    assert _container(docs, "shell")["livenessProbe"]["httpGet"]["path"] == "/"


def test_commands_match_the_compose(docs):
    worker_cmd = " ".join(_container(docs, "worker")["command"])
    queues = re.search(r"-q ([a-z0-9,]+)", COMPOSE["worker"]["command"]).group(1)
    assert f"-q {queues}" in worker_cmd and "-c 4" in worker_cmd
    assert "scripts.ensure_procrastinate_schema" in worker_cmd
    assert " ".join(_container(docs, "export-worker")["command"]) == re.sub(
        r"\$\{[A-Z_]+:-([^}]*)\}", r"\1", COMPOSE["export-worker"]["command"]
    )
    assert " ".join(_container(docs, "cdc-worker")["command"]) == COMPOSE["cdc-worker"]["command"]
    # Compose : alembic puis uvicorn ; chart : uvicorn seul, alembic dans le Job hook (AUD-033).
    assert COMPOSE["core"]["command"].endswith(
        'alembic upgrade head && exec env -u CORE_MIGRATION_DATABASE_URL uvicorn app.main:app --host 0.0.0.0 --port 8200"'
    )
    core_cmd = _container(docs, "core")["command"]
    assert core_cmd == ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8200"]


def test_migrations_run_once_in_a_pre_upgrade_hook_with_secret_only_env(docs):
    """AUD-033 : le hook passe avant le ConfigMap (pré-install) — aucune
    référence à celui-ci, sinon le Job reste bloqué en CreateContainerConfigError."""
    (job,) = [d for d in docs if d["kind"] == "Job"]
    assert job["metadata"]["name"] == "rel-geostudio-migrations"
    assert job["metadata"]["annotations"]["helm.sh/hook"] == "pre-install,pre-upgrade"
    c = job["spec"]["template"]["spec"]["containers"][0]
    assert c["command"] == ["alembic", "upgrade", "head"]
    assert "envFrom" not in c
    assert {e["name"] for e in c["env"]} == {"DATABASE_URL", "CORE_MIGRATION_DATABASE_URL"}
    assert all(e["valueFrom"]["secretKeyRef"]["name"] == "gs-secrets" for e in c["env"])
    assert c["securityContext"]["runAsNonRoot"] is True


def test_shell_security_headers_follow_the_csp_mode():
    """AUD-030 : sans Traefik, nginx pose HSTS, X-Frame-Options et la CSP ;
    /embed/ reste encadrable (GAP-19)."""

    def headers(*sets: str) -> dict:
        docs = render(*sets)
        (cm,) = [d for d in docs if d["metadata"]["name"] == "rel-geostudio-shell-headers"]
        shell = _deployment(docs, "shell")["spec"]["template"]["spec"]
        assert {
            "name": "security-headers",
            "mountPath": "/etc/nginx/snippets",
            "readOnly": True,
        } in (shell["containers"][0]["volumeMounts"])
        return cm["data"]

    data = headers()
    main, embed = data["security-headers.conf"], data["security-headers-embed.conf"]
    assert "Strict-Transport-Security" in main and "Strict-Transport-Security" in embed
    assert "add_header X-Frame-Options DENY always;" in main
    # REV-432 : CSP en `enforce` par défaut, HSTS sur les sous-domaines, `base-uri 'none'`.
    assert "add_header Content-Security-Policy " in main
    assert "includeSubDomains" in main and "includeSubDomains" in embed
    assert "base-uri 'none'" in main and "form-action 'self'" in main
    assert "frame-ancestors 'none'" in main
    assert "X-Frame-Options" not in embed and "frame-ancestors" not in embed
    # D6 : /sandbox/ (frame des extensions) encadrable par le shell et par /embed/ chez un
    # tiers ; origine explicite du shell (jamais 'self', document d'origine opaque).
    sandbox = data["security-headers-sandbox.conf"]
    assert "X-Frame-Options" not in sandbox and "frame-ancestors" not in sandbox
    assert "'self'" not in sandbox
    assert "script-src http://localhost https:;" in sandbox
    assert "sandbox allow-scripts" in sandbox and "default-src 'none'" in sandbox
    assert (
        "add_header Content-Security-Policy-Report-Only "
        in (headers("config.CORE_CSP_MODE=report-only")["security-headers.conf"])
    )
    enforced_all = headers(
        "config.CORE_CSP_MODE=enforce",
        "ingress.enabled=true",
        "ingress.host=geo.example",
        "ingress.apiHost=api.example",
        "ingress.tlsSecretName=tls",
    )
    enforced = enforced_all["security-headers.conf"]
    assert "add_header Content-Security-Policy " in enforced
    assert "script-src https://geo.example https:;" in enforced_all["security-headers-sandbox.conf"]
    # Les deux snippets nommés par shell/nginx.conf existent dans le ConfigMap.
    nginx = (REPO / "shell/nginx.conf").read_text()
    for name in set(re.findall(r"snippets/([\w-]+\.conf)", nginx)):
        assert name in data, name


def test_images_are_released_multiarch_images_pinned_to_the_env_version(docs):
    env_version = re.search(
        r"^GEOSTUDIO_VERSION=(.+)$", (REPO / ".env.example").read_text(), re.M
    ).group(1)
    chart = yaml.safe_load((CHART / "Chart.yaml").read_text())
    assert chart["appVersion"] == env_version, "Chart.appVersion doit suivre GEOSTUDIO_VERSION"
    prod = (REPO / "docker-compose.yml").read_text() + (
        REPO / "docker-compose.prod.yml"
    ).read_text()
    for suffix, img in [
        ("core", "core"),
        ("worker", "core"),
        ("cdc-worker", "core"),
        ("export-worker", "export-worker"),
        ("shell", "shell"),
    ]:
        image = _container(docs, suffix)["image"]
        assert image == f"ghcr.io/tlenenao/geostudio-{img}:{env_version}"
        assert f"ghcr.io/tlenenao/geostudio-{img}:" in prod


def test_optional_workloads_render_only_when_enabled():
    base = render()
    names = {d["metadata"]["name"] for d in base if d["kind"] == "Deployment"}
    assert names == {
        f"rel-geostudio-{s}" for s in ("core", "worker", "etl-worker", "cdc-worker", "shell")
    }
    full = render(
        "exportWorker.enabled=true", "observability.enabled=true", "cdcWorker.enabled=false"
    )
    names = {d["metadata"]["name"] for d in full if d["kind"] == "Deployment"}
    assert "rel-geostudio-export-worker" in names and "rel-geostudio-otel-lgtm" in names
    assert "rel-geostudio-cdc-worker" not in names
    plain, _ = _rendered_env(full, "core")
    assert plain["OTEL_EXPORTER_OTLP_ENDPOINT"] == "http://rel-geostudio-otel-lgtm:4318"


def test_otel_lgtm_data_volume_and_version_wiring():
    """AUD-038 : /data monté (PVC si existingClaim) ; AUD-040 : la version des
    traces suit le tag d'image."""
    spec = _deployment(render("observability.enabled=true"), "otel-lgtm")["spec"]["template"]
    assert {"name": "data", "mountPath": "/data"} in spec["spec"]["containers"][0]["volumeMounts"]
    assert spec["spec"]["volumes"] == [{"name": "data", "emptyDir": {}}]
    claimed = render("observability.enabled=true", "observability.existingClaim=lgtm")
    vol = _deployment(claimed, "otel-lgtm")["spec"]["template"]["spec"]["volumes"][0]
    assert vol["persistentVolumeClaim"] == {"claimName": "lgtm"}
    assert _rendered_env(render("image.tag=v7.7.7"), "worker")[0]["GEOSTUDIO_VERSION"] == "v7.7.7"


def test_otel_lgtm_grafana_is_not_default_admin_nor_anonymous():
    """Revue T6 : sans env, Grafana restait admin/admin avec accès anonyme Admin."""
    c = _deployment(render("observability.enabled=true"), "otel-lgtm")["spec"]["template"]["spec"][
        "containers"
    ][0]
    env = {e["name"]: e for e in c["env"]}
    ref = env["GF_SECURITY_ADMIN_PASSWORD"]["valueFrom"]["secretKeyRef"]
    assert ref == {"name": "gs-secrets", "key": "GRAFANA_ADMIN_PASSWORD"}
    assert env["GF_AUTH_ANONYMOUS_ENABLED"]["value"] == "false"


def test_cors_allows_the_shell_host_when_core_has_its_own_api_host():
    """AUD-132 : l'Ingress sert le shell (host) et le cœur (apiHost) sur deux
    origines ; sans CORS, le navigateur bloque tout appel au cœur."""
    ingress = ("ingress.enabled=true", "ingress.host=geo.example", "ingress.apiHost=api.example")
    env = _rendered_env(render(*ingress, "ingress.tlsSecretName=tls"), "core")[0]
    assert env["CORE_CORS_ALLOWED_ORIGINS"] == "https://geo.example"
    assert (
        _rendered_env(render(*ingress), "core")[0]["CORE_CORS_ALLOWED_ORIGINS"]
        == "http://geo.example"
    )
    assert _rendered_env(render(), "core")[0]["CORE_CORS_ALLOWED_ORIGINS"] == ""


def test_shell_csp_connect_src_allows_the_core_and_oidc_origins():
    """Revue finale SP-L3 (M5) : `connect-src 'self'` seul bloquait, en mode
    enforce, tout appel du shell au cœur (apiHost) et à Keycloak."""
    docs = render(
        "ingress.enabled=true",
        "ingress.host=geo.example",
        "ingress.apiHost=api.example",
        "ingress.tlsSecretName=tls",
        "config.CORE_OIDC_ISSUER=https://sso.example/realms/geostudio",
    )
    (cm,) = [d for d in docs if d["metadata"]["name"] == "rel-geostudio-shell-headers"]
    for name, conf in cm["data"].items():
        if name == "security-headers-sandbox.conf":
            continue  # frame des extensions : n'appelle jamais le cœur (connect-src https:)
        connect = re.search(r"connect-src ([^;]+);", conf).group(1).split()
        assert {"'self'", "https://api.example", "https://sso.example"} <= set(connect), connect


def test_shell_csp_allows_the_builtin_basemaps_unless_external_basemaps_are_off():
    """REV-573 : le fond IGN par défaut (data.geopf.fr) est actif en Helm ; sa CSP doit l'autoriser
    (img-src + connect-src), et plus rien quand l'instance coupe les fonds externes (AUD-122)."""

    def csp(*sets: str) -> str:
        docs = render(*sets)
        (cm,) = [d for d in docs if d["metadata"]["name"] == "rel-geostudio-shell-headers"]
        return cm["data"]["security-headers.conf"]

    on = csp()
    for directive in ("img-src", "connect-src"):
        sources = set(re.search(rf"{directive} ([^;]+);", on).group(1).split())
        assert {"https://data.geopf.fr"} <= sources
    off = csp("config.CORE_EXTERNAL_BASEMAPS_ENABLED=false")
    assert "geopf" not in off and "cartocdn" not in off


def _policies(*sets: str) -> dict[str, dict]:
    return {d["metadata"]["name"]: d for d in render(*sets) if d["kind"] == "NetworkPolicy"}


def test_network_policies_are_off_by_default_and_scoped_when_on():
    """REV-437 : désactivées par défaut (le chart ignore base/S3/OIDC) ; activées, l'ingress ne laisse
    entrer de l'extérieur que shell (8300) et core (8200), l'egress exige les cibles de l'opérateur."""
    assert _policies() == {}
    pol = _policies(
        "networkPolicy.enabled=true", "networkPolicy.ingressControllerSelector.matchLabels.x=y"
    )
    assert set(pol) == {"rel-geostudio-ingress"}
    spec = pol["rel-geostudio-ingress"]["spec"]
    assert spec["policyTypes"] == ["Ingress"]
    assert spec["podSelector"]["matchLabels"]["app.kubernetes.io/instance"] == "rel"
    external = [r for r in spec["ingress"] if "ports" in r]
    assert [p["port"] for r in external for p in r["ports"]] == [8300, 8200]
    assert external[0]["from"] == [{"namespaceSelector": {"matchLabels": {"x": "y"}}}]
    # Sans sélecteur : pas de `from` => toute origine sur ces deux ports seulement.
    open_rule = [
        r
        for r in _policies("networkPolicy.enabled=true")["rel-geostudio-ingress"]["spec"]["ingress"]
        if "ports" in r
    ]
    assert "from" not in open_rule[0]


def test_network_policy_egress_needs_operator_targets_and_keeps_dns():
    with pytest.raises(subprocess.CalledProcessError):
        _policies("networkPolicy.enabled=true", "networkPolicy.egress.enabled=true")
    pol = _policies(
        "networkPolicy.enabled=true",
        "networkPolicy.egress.enabled=true",
        "networkPolicy.egress.to[0].ports[0].port=5432",
    )
    eg = pol["rel-geostudio-egress"]["spec"]
    assert eg["policyTypes"] == ["Egress"]
    assert {"protocol": "UDP", "port": 53} in eg["egress"][0]["ports"]
    assert eg["egress"][-1] == {"ports": [{"port": 5432}]}


def _bytes(size: str) -> int:
    """'512MB', '2Gi', '2GB' -> octets (préfixes binaires dans les deux cas)."""
    m = re.fullmatch(r"(\d+)\s*([A-Za-z]*)", size.strip())
    assert m, size
    return int(m.group(1)) * {"": 1, "k": 2**10, "m": 2**20, "g": 2**30}[m.group(2)[:1].lower()]


@pytest.mark.parametrize("suffix", ["core", "worker"])
def test_duckdb_memory_limit_is_well_below_the_pod_limit(docs, suffix):
    """Revue finale SP-L3 (I2) : DuckDB à 2GB par connexion dans un pod borné à
    2Gi = OOMKilled avant tout débordement sur disque."""
    duck = _rendered_env(docs, suffix)[0]["CORE_DUCKDB_MEMORY_LIMIT"]
    limit = _container(docs, suffix)["resources"]["limits"]["memory"]
    assert _bytes(duck) * 2 <= _bytes(limit), (duck, limit)


def test_valhalla_renders_only_when_enabled_and_wires_core_url():
    """ARC-34 : sous-chart optionnel ; CORE_ROUTING_URL pointe le service du release."""
    base = render()
    assert not [d for d in base if "valhalla" in d["metadata"]["name"]]
    assert _rendered_env(base, "core")[0]["CORE_ROUTING_URL"] == ""
    full = render("valhalla.enabled=true")
    kinds = {d["kind"] for d in full if d["metadata"]["name"] == "rel-geostudio-valhalla"}
    assert kinds == {"Deployment", "Service"}
    for service in ("core", "worker"):
        plain, _ = _rendered_env(full, service)
        assert plain["CORE_ROUTING_URL"] == "http://rel-geostudio-valhalla:8002"


def test_worker_checkpoints_live_on_its_scratch_volume(docs):
    """F5 : les points de reprise vont sur le volume scratch monté du worker, jamais
    sur la racine du conteneur (readOnlyRootFilesystem) ni sous un tmp non monté."""
    plain, _ = _rendered_env(docs, "worker")
    path = plain["CORE_PIPELINE_CHECKPOINT_DIR"]
    mounts = [m["mountPath"] for m in _container(docs, "worker").get("volumeMounts", [])]
    assert any(path.startswith(m.rstrip("/") + "/") for m in mounts), (path, mounts)


def test_cdc_worker_replicas_are_safe_thanks_to_leader_election():
    """ARC-32 : le mono-writer n'est plus garanti par replicas=1 mais par l'élection
    (app.cdc.election) ; la mise à jour ne surcharge jamais (maxSurge 0)."""
    d = _deployment(render("cdcWorker.replicas=3"), "cdc-worker")
    assert d["spec"]["replicas"] == 3
    assert d["spec"]["strategy"]["rollingUpdate"]["maxSurge"] == 0


def test_core_defaults_to_a_single_replica():
    """CORE-08 (feuille de route v1.0, § 4) : mono-réplica supporté en 1.0 ; l'anti-rejeu de la
    preuve de travail, les baux SSE et les points de reprise de pipeline sont des états de
    processus. N réplicas restent possibles par surcharge explicite, hors support."""
    docs = render()
    assert _deployment(docs, "core")["spec"]["replicas"] == 1
    assert not [d for d in docs if d["kind"] == "PodDisruptionBudget"]
    ha = render("core.replicas=2")
    assert _deployment(ha, "core")["spec"]["replicas"] == 2
    (pdb,) = [d for d in ha if d["kind"] == "PodDisruptionBudget"]
    assert pdb["spec"]["minAvailable"] == 1
    plain, _ = _rendered_env(ha, "core")
    assert plain["CORE_RATELIMIT_BACKEND"] == "postgres"


def test_ingress_requires_hosts():
    ok = render("ingress.enabled=true", "ingress.host=a.example", "ingress.apiHost=api.example")
    (ing,) = [d for d in ok if d["kind"] == "Ingress"]
    assert [r["host"] for r in ing["spec"]["rules"]] == ["a.example", "api.example"]
    bad = subprocess.run(
        [
            HELM,
            "template",
            "rel",
            str(CHART),
            "--set",
            "secrets.existingSecret=s",
            "--set",
            "ingress.enabled=true",
        ],
        capture_output=True,
        text=True,
    )
    assert bad.returncode != 0


@pytest.mark.parametrize("suffix", ["worker", "export-worker"])
def test_workers_render_a_termination_grace_period_above_the_graceful_timeout(docs, suffix):
    """AUD-027 : arrêt gracieux (SIGTERM puis attente des jobs) avant SIGKILL."""
    spec = _deployment(docs, suffix)["spec"]["template"]["spec"]
    grace = spec["terminationGracePeriodSeconds"]
    assert grace >= 300
    cmd = " ".join(spec["containers"][0]["command"])
    graceful = int(re.search(r"--shutdown-graceful-timeout (\d+)", cmd).group(1))
    assert graceful < grace


@pytest.mark.parametrize("workload", ["worker", "etl-worker"])
def test_worker_sh_c_execs_procrastinate_so_sigterm_reaches_it(docs, workload):
    """AUD-027 : `sh -c "a && python -m scripts.run_worker …"` laisse sh en PID 1 (SIGTERM ignoré)."""
    cmd = _container(docs, workload)["command"]
    assert cmd[:2] == ["sh", "-c"]
    assert re.search(r"&& exec (env -u \S+ )*python -m scripts\.run_worker", cmd[2])


@pytest.mark.parametrize("workload", ["worker", "etl-worker"])
def test_worker_gets_the_optional_migration_url_for_the_procrastinate_schema(docs, workload):
    """SEC-02 : le schéma procrastinate appartient au migrateur ; le runtime n'a que le DML.
    Les deux workers lancent ensure_procrastinate_schema (fusion CORE+ETL+SEC)."""
    env = {e["name"]: e for e in _container(docs, workload)["env"]}
    ref = env["CORE_MIGRATION_DATABASE_URL"]["valueFrom"]["secretKeyRef"]
    assert ref["name"] and ref.get("optional") is True


def test_long_running_pods_drop_the_migrator_credentials_before_exec(docs):
    """Revue finale sec (I2) : un conteneur durable qui reçoit CORE_MIGRATION_DATABASE_URL
    (schéma procrastinate au démarrage) la retire avant l'exec du processus long. Le Job
    de migrations, éphémère, est la seule exception."""
    holders, offenders = [], []
    for d in docs:
        if d["kind"] not in {"Deployment", "StatefulSet", "DaemonSet"}:
            continue
        for c in d["spec"]["template"]["spec"]["containers"]:
            if "CORE_MIGRATION_DATABASE_URL" not in {e["name"] for e in c.get("env", [])}:
                continue
            holders.append(c["name"])
            text = " ".join(c.get("command", []))
            execs = re.findall(r"\bexec\s+(\S+(?:\s+\S+){0,2})", text)
            if not execs or any(e != "env -u CORE_MIGRATION_DATABASE_URL" for e in execs):
                offenders.append(c["name"])
    assert {"worker", "etl-worker"} <= set(holders), holders
    assert offenders == [], offenders


def test_core_runtime_pod_never_receives_the_migrator_credentials(docs):
    """Revue T6 : le pod core ne migre pas (Job) ; le migrateur (DDL) n'y a aucune raison d'être."""
    c = _container(docs, "core")
    assert "alembic" not in " ".join(c["command"])
    assert "CORE_MIGRATION_DATABASE_URL" not in {e["name"] for e in c["env"]}


def test_values_document_the_least_privilege_database_roles():
    text = (CHART / "values.yaml").read_text()
    for role in ("geostudio_app", "geostudio_migrator", "geostudio_cdc", "NOBYPASSRLS"):
        assert role in text, role


def test_values_say_the_migration_url_is_mandatory_with_the_app_role():
    text = (CHART / "values.yaml").read_text()
    assert "OBLIGATOIRE dès que DATABASE_URL = geostudio_app" in text


def test_worker_gets_the_optional_identity_sync_secret(docs):
    """SEC-05 : synchro Keycloak dans le worker ; secret absent = synchro coupée."""
    env = {e["name"]: e for e in _container(docs, "worker")["env"]}
    ref = env["CORE_IDENTITY_SYNC_CLIENT_SECRET"]["valueFrom"]["secretKeyRef"]
    assert ref["name"] and ref.get("optional") is True


def test_etl_worker_consumes_only_etl_and_worker_no_longer_does(docs):
    etl_cmd = _container(docs, "etl-worker")["command"][-1]
    assert etl_cmd.endswith("-q etl"), etl_cmd
    worker_cmd = _container(docs, "worker")["command"][-1]
    queues = worker_cmd.rsplit("-q ", 1)[1].split(",")
    assert "etl" not in queues and "maintenance" in queues


def test_etl_worker_memory_budget_is_coherent(docs):
    plain, _ = _rendered_env(docs, "etl-worker")
    assert plain["CORE_ETL_RUN_ISOLATION"] == "subprocess"
    run_mb = int(plain["CORE_ETL_RUN_MEMORY_MB"])  # 0 : le cgroup tient le budget
    limit = _container(docs, "etl-worker")["resources"]["limits"]["memory"]
    assert limit.endswith("Mi")
    assert run_mb + 512 <= int(limit[:-2])
    assert plain["CORE_DUCKDB_MEMORY_LIMIT"] == "1GB"
    assert 2 * 1024 + 512 <= int(limit[:-2])  # concurrence 1 x 2 x DuckDB + 512 Mo


def test_etl_enabled_by_default(docs):
    plain, _ = _rendered_env(docs, "core")
    assert plain["CORE_ETL_ENABLED"] == "true"


def test_shell_reaches_its_release_core_for_the_embed_frame_policy(docs):
    """P10/SEC-17 : valeur rendue (piège n°2), pas seulement la clé."""
    plain, _ = _rendered_env(docs, "shell")
    # FQDN : le `resolver` de nginx ignore les domaines de recherche de resolv.conf.
    assert plain["SHELL_CORE_INTERNAL_URL"] == (
        "http://rel-geostudio-core.default.svc.cluster.local:8200"
    )
    assert plain["NGINX_ENTRYPOINT_LOCAL_RESOLVERS"] == "1"


# X06 : profils de déploiement du chart (`deploy/helm/geostudio/profiles/`). `mini` et `standard`
# reprennent les plafonds de `deploy/sizing/presets.env` (SOURCE UNIQUE, celle d'install.sh) ;
# `ha` se superpose à un préréglage de taille (préversion HA, hors support 1.0, ADR 0019).
PROFILES = CHART / "profiles"
PRESETS = REPO / "deploy/sizing/presets.env"
# Préréglage -> (workload, comment lire la valeur rendue). Les variables absentes d'ici visent des
# services EXTERNES au chart (Postgres, Keycloak, MinIO) ou le budget de la VM compose.
PRESET_TO_CHART = {
    "CORE_MEM_LIMIT": ("core", "memory"),
    "WORKER_MEM_LIMIT": ("worker", "memory"),
    "CDC_WORKER_MEM_LIMIT": ("cdc-worker", "memory"),
    "ETL_WORKER_MEM_LIMIT": ("etl-worker", "memory"),
    "CORE_CPUS": ("core", "cpu"),
    "WORKER_CPUS": ("worker", "cpu"),
    "CDC_WORKER_CPUS": ("cdc-worker", "cpu"),
    "CORE_WORKER_CONCURRENCY": ("worker", "concurrency"),
    "CORE_ETL_WORKER_CONCURRENCY": ("etl-worker", "concurrency"),
    "CORE_ETL_DUCKDB_MEMORY_LIMIT": ("etl-worker", "env:CORE_DUCKDB_MEMORY_LIMIT"),
    "CORE_ETL_RUN_MEMORY_MB": ("etl-worker", "env:CORE_ETL_RUN_MEMORY_MB"),
}
PRESET_EXTERNAL = re.compile(r"(BUDGET_MIB|PG_\w+|KEYCLOAK_\w+|MINIO_\w+)")


def _presets() -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for line in PRESETS.read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            key, value = line.split("=", 1)
            preset, var = key.split(".", 1)
            out.setdefault(preset, {})[var] = value.strip()
    return out


def render_profile(*names: str) -> list[dict]:
    args = [HELM, "template", "rel", str(CHART), "--set", "secrets.existingSecret=gs-secrets"]
    for name in names:
        args += ["-f", str(PROFILES / f"{name}.yaml")]
    out = subprocess.run(args, check=True, capture_output=True, text=True).stdout
    return [d for d in yaml.safe_load_all(out) if d]


def _rendered_preset_value(docs: list[dict], workload: str, how: str) -> str:
    c = _container(docs, workload)
    if how in ("memory", "cpu"):
        return str(c["resources"]["limits"][how])
    if how == "concurrency":
        cmd = " ".join(c.get("args") or c["command"])
        return re.search(r" -c (\d+) ", cmd).group(1)
    return _rendered_env(docs, workload)[0][how.removeprefix("env:")]


def test_there_are_three_profiles_and_every_size_preset_has_one():
    assert {p.stem for p in PROFILES.glob("*.yaml")} == set(_presets()) | {"ha"}
    assert set(_presets()) == {"mini", "standard"}


@pytest.mark.parametrize("preset", ["mini", "standard"])
def test_size_profile_renders_the_compose_preset_caps(preset):
    values = _presets()[preset]
    unmapped = {v for v in values if v not in PRESET_TO_CHART and not PRESET_EXTERNAL.fullmatch(v)}
    assert not unmapped, f"variable de préréglage sans contrepartie dans le chart : {unmapped}"
    docs = render_profile(preset)
    for var, (workload, how) in PRESET_TO_CHART.items():
        got = _rendered_preset_value(docs, workload, how)
        want = values[var]
        if how == "memory" or var == "CORE_ETL_DUCKDB_MEMORY_LIMIT":
            assert _bytes(got) == _bytes(want), (preset, var, got, want)
        else:
            assert got == want, (preset, var, got, want)
    # mono-instance comme le compose (budget de la VM) ; DuckDB sous la moitié du pod
    assert _deployment(docs, "core")["spec"]["replicas"] == 1
    assert _deployment(docs, "cdc-worker")["spec"]["replicas"] == 1
    for suffix in ("core", "worker", "etl-worker"):
        duck = _rendered_env(docs, suffix)[0]["CORE_DUCKDB_MEMORY_LIMIT"]
        assert _bytes(duck) * 2 <= _bytes(_container(docs, suffix)["resources"]["limits"]["memory"])


@pytest.mark.parametrize("size", ["mini", "standard"])
def test_ha_profile_overlays_a_size_with_replicas_and_a_pdb(size):
    sized, ha = render_profile(size), render_profile(size, "ha")
    assert _deployment(ha, "core")["spec"]["replicas"] == 2
    assert _deployment(ha, "cdc-worker")["spec"]["replicas"] == 2
    (pdb,) = [
        d
        for d in ha
        if d["kind"] == "PodDisruptionBudget" and d["metadata"]["name"].endswith("-core")
    ]
    assert pdb["spec"]["minAvailable"] == 1
    assert _rendered_env(ha, "core")[0]["CORE_RATELIMIT_BACKEND"] == "postgres"
    assert _rendered_env(ha, "core")[0]["CORE_MCP_STATELESS"] == "true"
    # la taille reste celle du préréglage
    for suffix in ("core", "worker", "cdc-worker", "etl-worker"):
        assert _container(ha, suffix)["resources"] == _container(sized, suffix)["resources"]


def test_ci_postgres_accepts_the_cdc_output_plugin_like_the_compose():
    """O08 (rejeu kind) : sans `output_plugin_libraries`, le rôle geostudio_cdc (REPLICATION, non
    superutilisateur) ne peut pas créer le slot wal2json -> cdc-worker en CrashLoopBackOff. Les
    dépendances jetables du chart reprennent les réglages CDC du postgis compose."""
    compose_cmd = " ".join(COMPOSE["postgis"]["command"].split())
    deps = list(yaml.safe_load_all((REPO / "deploy/helm/ci/smoke-deps.yaml").read_text()))
    (pg,) = [
        d for d in deps if d and d["kind"] == "Deployment" and d["metadata"]["name"] == "postgis"
    ]
    args = " ".join(pg["spec"]["template"]["spec"]["containers"][0]["args"])
    for flag in ("wal_level", "output_plugin_libraries"):
        (want,) = re.findall(rf"-c {flag}=\S+", compose_cmd)
        assert want in args, (flag, args)


@pytest.mark.parametrize("suffix", ["core", "shell"])
def test_http_pods_drain_before_sigterm(docs, suffix):
    """O08 (rejeu kind) : sans délai preStop, le SIGTERM arrive avant que kube-proxy retire le pod
    des endpoints ; `rollout restart` de 2 core sous sonde 50 req/s = 3 erreurs (fenêtre 11 s).
    `sleep` en preStop (exec : toutes versions de Kubernetes), sous le délai de grâce."""
    c = _container(docs, suffix)
    cmd = c["lifecycle"]["preStop"]["exec"]["command"]
    assert cmd[0] == "sleep" and int(cmd[1]) >= 5, cmd
    grace = _deployment(docs, suffix)["spec"]["template"]["spec"].get(
        "terminationGracePeriodSeconds", 30
    )
    assert grace > int(cmd[1])


def test_shell_csp_style_src_allows_the_core_origin_for_the_tenant_look():
    """Marque blanche (T14) et look d'app `tenant` : le shell charge `<cœur>/v1/looks/tenant-<id>.css`
    en `<link>`. En Helm le cœur est sur `ingress.apiHost`, une autre origine : `style-src 'self'`
    seul bloquait la feuille en mode enforce. Seule l'origine du cœur est ajoutée (pas l'autorité
    OIDC) ; les polices des looks restent servies par le shell (`default-src 'self'`)."""
    docs = render(
        "ingress.enabled=true",
        "ingress.host=geo.example",
        "ingress.apiHost=api.example",
        "ingress.tlsSecretName=tls",
        "shell.env.VITE_CORE_URL=https://api.example",
        "config.CORE_OIDC_ISSUER=https://sso.example/realms/geostudio",
    )
    (cm,) = [d for d in docs if d["metadata"]["name"] == "rel-geostudio-shell-headers"]
    for name in ("security-headers.conf", "security-headers-embed.conf"):
        conf = cm["data"][name]
        style = re.search(r"style-src ([^;]+);", conf).group(1).split()
        assert set(style) == {"'self'", "'unsafe-inline'", "https://api.example"}, (name, style)
        assert "default-src 'self'" in conf and "font-src" not in conf, name
