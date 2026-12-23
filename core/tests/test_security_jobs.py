# SPDX-License-Identifier: Apache-2.0
import yaml  # import de test uniquement — jamais en production, cf. spec §2.4

from app.db import init_db, make_engine, make_session_factory
from app.security import jobs as security_jobs
from app.security.service import CspAllowlist
from app.security.traefik_render import render_dynamic_conf

SHELL = "https://geo.example.fr"


def _csp_directives(header_value: str) -> dict[str, list[str]]:
    """Découpe un en-tête CSP en {directive: [sources]}.

    Assertion par SOURCE et non par sous-chaîne : `"https://tiles.example.com"
    in header` passait aussi bien si l'hôte n'apparaissait que dans la
    mauvaise directive (ou comme fragment d'un hôte plus long, par exemple
    `https://tiles.example.com.evil.test`) — le test ne prouvait donc pas ce
    qu'il annonçait. C'est aussi ce que CodeQL signalait ici sous
    py/incomplete-url-substring-sanitization."""
    directives: dict[str, list[str]] = {}
    for chunk in header_value.split(";"):
        parts = chunk.split()
        if parts:
            directives[parts[0]] = parts[1:]
    return directives


def _make_session(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    return make_session_factory(engine)


def test_render_dynamic_conf_produces_parseable_yaml_enforce_mode():
    allowlist = CspAllowlist(
        img_hosts={"https://tiles.example.com"},
        connect_hosts={"https://tiles.example.com"},
        script_hosts=set(),
    )
    rendered = render_dynamic_conf(allowlist, mode="enforce", shell_origin=SHELL)
    parsed = yaml.safe_load(rendered)
    header_name = "Content-Security-Policy"
    headers = parsed["http"]["middlewares"]["csp-dynamic"]["headers"]["customResponseHeaders"]
    assert header_name in headers
    directives = _csp_directives(headers[header_name])
    # Égalité exacte de la liste de sources, et non une appartenance : elle
    # attrape à la fois l'hôte manquant ET une directive élargie par
    # inadvertance, ce qu'un `in` laisse passer. Écarte au passage le motif
    # `"<url>" in <expr>` que CodeQL signale
    # (py/incomplete-url-substring-sanitization) — il ne distingue pas une
    # appartenance exacte d'une recherche de sous-chaîne.
    assert directives["img-src"] == ["'self'", "blob:", "data:", "https://tiles.example.com"]
    assert directives["connect-src"] == ["'self'", "https://tiles.example.com"]
    # script_hosts vide dans cette allowlist : script-src n'a que 'self'
    # (aucune extension déclarée) — le cas non vide est couvert par
    # test_script_src_includes_computed_extension_hosts ci-dessous.
    assert directives["script-src"] == ["'self'"]


def test_render_dynamic_conf_report_only_mode_uses_report_only_header_name():
    allowlist = CspAllowlist()
    rendered = render_dynamic_conf(allowlist, mode="report-only", shell_origin=SHELL)
    parsed = yaml.safe_load(rendered)
    headers = parsed["http"]["middlewares"]["csp-dynamic"]["headers"]["customResponseHeaders"]
    assert "Content-Security-Policy-Report-Only" in headers
    assert "Content-Security-Policy" not in headers


def test_render_dynamic_conf_rejects_unknown_mode():
    import pytest

    with pytest.raises(ValueError):
        render_dynamic_conf(CspAllowlist(), mode="bogus", shell_origin=SHELL)


def test_render_dynamic_conf_empty_allowlist_still_has_self():
    rendered = render_dynamic_conf(CspAllowlist(), mode="enforce", shell_origin=SHELL)
    parsed = yaml.safe_load(rendered)
    headers = parsed["http"]["middlewares"]["csp-dynamic"]["headers"]["customResponseHeaders"]
    assert "default-src 'self'" in headers["Content-Security-Policy"]


def test_refresh_csp_dynamic_conf_task_writes_the_rendered_file(core_db, tmp_path, monkeypatch):
    """Reprend le patron exact de test_report_sweep.py
    (monkeypatch.setattr(module, "_session_factory", lambda: Session)) —
    pas de marqueur postgis : la tâche ne fait qu'agréger des tables
    relationnelles simples (cf. test_security_service.py) et écrire un
    fichier, aucune fonctionnalité spécifique à PostGIS."""
    Session = _make_session(core_db)
    monkeypatch.setattr(security_jobs, "_session_factory", lambda: Session)
    target = tmp_path / "dynamic-conf.yml"
    monkeypatch.setenv("CORE_CSP_MODE", "enforce")
    monkeypatch.setattr(security_jobs, "CSP_DYNAMIC_CONF_PATH", str(target))

    security_jobs.refresh_csp_dynamic_conf_task(timestamp=0)

    assert target.exists()
    assert "csp-dynamic" in target.read_text()
    assert "Content-Security-Policy" in target.read_text()


def test_refresh_csp_dynamic_conf_task_is_a_noop_without_the_traefik_volume(
    core_db, tmp_path, monkeypatch
):
    """AUD-030 : en Helm il n'y a ni Traefik ni volume /csp-dynamic ; le
    makedirs à la racine d'un conteneur non-root échouait toutes les 5 min,
    soit un job en échec permanent (et l'alerte ops-jobs-failed)."""
    Session = _make_session(core_db)
    monkeypatch.setattr(security_jobs, "_session_factory", lambda: Session)
    target = tmp_path / "absent" / "dynamic-conf.yml"
    monkeypatch.setattr(security_jobs, "CSP_DYNAMIC_CONF_PATH", str(target))

    security_jobs.refresh_csp_dynamic_conf_task(timestamp=0)

    assert not target.parent.exists()


def test_script_src_includes_computed_extension_hosts():
    """SP-48/GAP-72 blocage 3 (REV-166) : Tanguy a tranché Option A —
    script-src s'élargit à l'origine déclarée de chaque extension
    (Extension.module_url, écriture gardée par
    Privilege.ADMIN_EXTENSIONS_MANAGE). Remplace
    test_script_src_never_widened_by_computed_extension_hosts, qui
    affirmait le comportement inverse tant que la décision n'était pas
    prise — falsifié avant ce correctif : ce test échouait bien contre le
    code d'avant (script-src figé à 'self' seul), confirmant qu'il teste
    réellement le branchement, pas un artefact."""
    allowlist = CspAllowlist(script_hosts={"https://cdn.example.com"})
    rendered = render_dynamic_conf(allowlist, mode="enforce", shell_origin=SHELL)
    parsed = yaml.safe_load(rendered)
    headers = parsed["http"]["middlewares"]["csp-dynamic"]["headers"]["customResponseHeaders"]
    directives = _csp_directives(headers["Content-Security-Policy"])
    assert directives["script-src"] == ["'self'", "https://cdn.example.com"]


def test_rendered_conf_is_valid_yaml_with_two_middlewares_and_directives():
    # AUD-089 : base-uri/form-action/frame-ancestors toujours. P10 : plus de variante
    # `csp-dynamic-embed` — la CSP de /embed/ vient du cœur via nginx (app/security/routes.py) ;
    # `csp-dynamic-sandbox` (D6) reste rendu pour le routeur /sandbox/.
    allow = CspAllowlist(img_hosts={"https://t.example"}, connect_hosts={"https://t.example"})
    doc = yaml.safe_load(render_dynamic_conf(allow, mode="enforce", shell_origin=SHELL))
    mws = doc["http"]["middlewares"]
    assert set(mws) == {"csp-dynamic", "csp-dynamic-sandbox"}
    main = mws["csp-dynamic"]["headers"]["customResponseHeaders"]["Content-Security-Policy"]
    # REV-432 : `base-uri 'none'` (aucun `<base>` dans le shell, ASVS V3.4.3).
    for directive in ("base-uri 'none'", "form-action 'self'", "frame-ancestors 'self'"):
        assert directive in main
    assert any(tok == "https://t.example" for tok in main.replace(";", " ").split())


def test_rendered_conf_pins_tls_12_minimum_and_aead_suites():
    """REV-434 : les options TLS ne se posent qu'en configuration dynamique ; `default`
    s'applique à tout routeur TLS (mode ACME), sans effet dans les modes sans TLS."""
    doc = yaml.safe_load(render_dynamic_conf(CspAllowlist(), mode="enforce", shell_origin=SHELL))
    default = doc["tls"]["options"]["default"]
    assert default["minVersion"] == "VersionTLS12"
    assert default["cipherSuites"]
    assert all("GCM" in c or "CHACHA20_POLY1305" in c for c in default["cipherSuites"])
    assert all(c.startswith("TLS_ECDHE_") for c in default["cipherSuites"])


def test_refresh_writes_atomically(core_db, tmp_path, monkeypatch):
    # AUD-089 : Traefik ne doit jamais lire un fichier à moitié écrit.
    Session = _make_session(core_db)
    monkeypatch.setattr(security_jobs, "_session_factory", lambda: Session)
    target = tmp_path / "dynamic-conf.yml"
    monkeypatch.setattr(security_jobs, "CSP_DYNAMIC_CONF_PATH", str(target))
    replaced = []
    real_replace = security_jobs.os.replace
    monkeypatch.setattr(
        security_jobs.os, "replace", lambda a, b: replaced.append((a, b)) or real_replace(a, b)
    )
    security_jobs.refresh_csp_dynamic_conf_task(timestamp=0)
    assert replaced == [(str(target) + ".tmp", str(target))]
    assert "csp-dynamic" in target.read_text()
    assert "csp-dynamic-sandbox" in target.read_text()


def _sandbox_csp(allowlist: CspAllowlist, mode: str = "enforce") -> str:
    conf = yaml.safe_load(render_dynamic_conf(allowlist, mode=mode, shell_origin=SHELL))
    assert set(conf["http"]["middlewares"]) == {
        "csp-dynamic",
        "csp-dynamic-sandbox",
    }
    headers = conf["http"]["middlewares"]["csp-dynamic-sandbox"]["headers"]
    return headers["customResponseHeaders"][
        "Content-Security-Policy" if mode == "enforce" else "Content-Security-Policy-Report-Only"
    ]


def test_sandbox_middleware_uses_explicit_origins_and_no_framing_header():
    """D6 : /sandbox/ est un document d'origine opaque (`'self'` n'y est pas fiable), cadré par
    le shell ET par /embed/ chez un tiers : origines explicites, pas de frame-ancestors, et
    `sandbox allow-scripts` force l'origine opaque même si le document est ouvert hors iframe."""
    csp = _sandbox_csp(
        CspAllowlist(
            img_hosts={"https://tiles.example.com"},
            connect_hosts={"https://tiles.example.com"},
            script_hosts={"https://trusted.example.org"},
            sandbox_script_hosts={"https://ext.example.org"},
            sandbox_connect_hosts={"https://api.example.org"},
            sandbox_img_hosts={"https://img.example.org"},
        )
    )
    d = _csp_directives(csp)
    assert d["default-src"] == ["'none'"]
    assert d["script-src"] == ["https://ext.example.org", SHELL]
    assert d["connect-src"] == ["https://api.example.org"]
    assert d["img-src"] == ["data:", "blob:", "https://img.example.org"]
    assert d["style-src"] == ["'unsafe-inline'"]
    assert d["sandbox"] == ["allow-scripts"]
    assert d["object-src"] == ["'none'"] and d["base-uri"] == ["'none'"]
    assert "'self'" not in csp
    assert "frame-ancestors" not in csp


def test_sandbox_csp_empty_allowlist_closes_connect_src():
    d = _csp_directives(_sandbox_csp(CspAllowlist(), mode="report-only"))
    assert d["connect-src"] == ["'none'"]
    assert d["script-src"] == [SHELL]
    assert d["img-src"] == ["data:", "blob:"]


def test_shell_csp_never_carries_sandboxed_extension_origins():
    """Revue T11 : une origine d'extension en sandbox n'a rien à faire dans le script-src du
    shell (elle y serait exécutable avec le jeton) ; seules les `trusted` y figurent. La CSP de
    /embed/ (jumelle de l'ancien `csp-dynamic-embed`) est vérifiée dans test_share_links_routes."""
    allowlist = CspAllowlist(
        script_hosts={"https://trusted.example.org"},
        sandbox_script_hosts={"https://ext.example.org"},
        sandbox_connect_hosts={"https://api.example.org"},
        sandbox_img_hosts={"https://img.example.org"},
    )
    conf = yaml.safe_load(render_dynamic_conf(allowlist, mode="enforce", shell_origin=SHELL))
    for name in ("csp-dynamic",):
        csp = conf["http"]["middlewares"][name]["headers"]["customResponseHeaders"][
            "Content-Security-Policy"
        ]
        d = _csp_directives(csp)
        assert d["script-src"] == ["'self'", "https://trusted.example.org"]
        assert "https://api.example.org" not in d["connect-src"]
        assert "https://img.example.org" not in d["img-src"]


def test_refresh_task_passes_the_public_shell_origin(core_db, tmp_path, monkeypatch):
    Session = _make_session(core_db)
    monkeypatch.setattr(security_jobs, "_session_factory", lambda: Session)
    target = tmp_path / "dynamic-conf.yml"
    monkeypatch.setattr(security_jobs, "CSP_DYNAMIC_CONF_PATH", str(target))
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://geo.example.fr/some/path")
    from app.settings import reset_settings

    reset_settings()
    security_jobs.refresh_csp_dynamic_conf_task(timestamp=0)
    conf = yaml.safe_load(target.read_text())
    headers = conf["http"]["middlewares"]["csp-dynamic-sandbox"]["headers"]
    csp = next(iter(headers["customResponseHeaders"].values()))
    assert _csp_directives(csp)["script-src"] == [SHELL]


def test_boot_refresh_never_fails_the_worker_start(monkeypatch, caplog):
    """Revue t15 (b) : le rendu au démarrage est un confort ; une erreur ne doit pas empêcher le
    worker de démarrer (le balayage périodique réessaie)."""
    from scripts import refresh_csp_dynamic_conf

    def boom(timestamp: int) -> None:
        raise RuntimeError("base indisponible")

    monkeypatch.setattr(refresh_csp_dynamic_conf, "refresh_csp_dynamic_conf_task", boom)
    assert refresh_csp_dynamic_conf.main() == 0
    assert "base indisponible" in caplog.text
