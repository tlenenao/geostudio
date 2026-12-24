# SPDX-License-Identifier: Apache-2.0
"""REV-281 (b) / ADR 0014 : signature cosign keyless par digest, attestation SBOM,
compose de production épinglé par digest. Tests statiques des workflows + du script
de pin ; la vérification réelle exige un run GitHub (jamais exécuté ici)."""

import os
import pathlib
import re
import shlex
import shutil
import stat
import subprocess
import sys

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from scripts.check_published_images import check_signatures, release_images  # noqa: E402
from scripts.pin_compose_digests import build_override, load_services  # noqa: E402
from scripts.release_notes import section  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[2]
WF = REPO / ".github/workflows"


def _load(name):
    return yaml.safe_load((WF / name).read_text())


def _steps():
    return _load("_build-and-push.yml")["jobs"]["build-and-push"]["steps"]


def test_reusable_workflow_declares_oidc_and_attestation_permissions():
    perms = _load("_build-and-push.yml")["jobs"]["build-and-push"]["permissions"]
    assert perms["id-token"] == "write"
    assert perms["attestations"] == "write"
    assert perms["packages"] == "write"


def test_callers_grant_at_least_what_the_reusable_job_declares():
    # Un appelant ne peut pas accorder moins que le job appelé (validation statique GitHub).
    for name in ("release.yml", "publish-edge.yml"):
        perms = _load(name)["jobs"]["build-and-push"]["permissions"]
        assert perms["id-token"] == "write", name
        assert perms["attestations"] == "write", name
        assert perms["packages"] == "write", name


def test_images_are_signed_by_digest_never_by_tag():
    steps = _steps()
    build = next(s for s in steps if str(s.get("uses", "")).startswith("docker/build-push-action"))
    assert build["id"] == "build"
    sign = next(s for s in steps if "sign-image.sh" in str(s.get("run", "")))
    run = sign["run"]
    assert "cosign sign --yes" in (REPO / "scripts/ci/sign-image.sh").read_text()
    assert "@${DIGEST}" in run
    assert sign["env"]["DIGEST"] == "${{ steps.build.outputs.digest }}"
    assert not re.search(r"cosign sign[^\n]*:\$\{?(IMAGE_TAG|\{ ?inputs)", run)


def test_cosign_installer_and_attest_are_pinned_by_sha():
    uses = [str(s["uses"]) for s in _steps() if "uses" in s]
    for action in ("sigstore/cosign-installer", "actions/attest"):
        ref = next(u for u in uses if u.startswith(action + "@"))
        assert re.fullmatch(rf"{action}@[0-9a-f]{{40}}", ref), ref
    # attest-sbom est déprécié (son action.yml renvoie vers actions/attest).
    assert not any(u.startswith("actions/attest-sbom") for u in uses)


def test_sbom_is_attested_to_the_image_digest():
    attest = next(
        s
        for s in _steps()
        if str(s.get("uses", "")).startswith("actions/attest@") and "sbom-path" in s["with"]
    )
    assert attest["with"]["subject-digest"] == "${{ steps.build.outputs.digest }}"
    assert attest["with"]["push-to-registry"] is True
    assert "sbom-path" in attest["with"]


def test_digest_is_exported_for_the_pin_step():
    steps = _steps()
    assert any(
        str(s.get("uses", "")).startswith("actions/upload-artifact@")
        and str(s["with"]["name"]).startswith("digest-")
        for s in steps
    )
    assert "pin-digests" in _load("release.yml")["jobs"]


def test_verify_published_checks_signatures_in_both_publish_workflows():
    for name in ("release.yml", "publish-edge.yml"):
        steps = _load(name)["jobs"]["verify-published"]["steps"]
        assert any("--verify-signatures" in str(s.get("run", "")) for s in steps), name
        assert any(str(s.get("uses", "")).startswith("sigstore/cosign-installer@") for s in steps)
        # cosign n'authentifie pas seul : sans login, un package GHCR privé paraît « non signé ».
        assert any(str(s.get("uses", "")).startswith("docker/login-action@") for s in steps), name


def test_pin_digests_waits_for_signature_verification():
    needs = _load("release.yml")["jobs"]["pin-digests"]["needs"]
    assert "verify-published" in needs


def test_check_signatures_fails_on_an_unsigned_image():
    digests = {"geostudio-core": "sha256:aaa", "geostudio-shell": "sha256:bbb"}
    verified = []

    def verifier(image, digest):
        verified.append((image, digest))
        return image != "geostudio-shell"  # shell non signée

    bad = check_signatures(
        ["geostudio-core", "geostudio-shell"],
        "v1",
        resolver=lambda image, tag: digests[image],
        verifier=verifier,
    )
    assert bad == ["geostudio-shell"]
    # vérifié par digest, jamais par tag
    assert verified == [("geostudio-core", "sha256:aaa"), ("geostudio-shell", "sha256:bbb")]


def test_check_signatures_treats_an_unresolvable_digest_as_unsigned():
    bad = check_signatures(
        ["geostudio-core"], "v1", resolver=lambda i, t: None, verifier=lambda i, d: True
    )
    assert bad == ["geostudio-core"]


def test_pin_override_pins_every_geostudio_image_of_base_and_prod():
    merged = load_services([REPO / "docker-compose.yml", REPO / "docker-compose.prod.yml"])
    own = {
        svc: s["image"]
        for svc, s in merged["services"].items()
        if (s.get("image") or "").startswith("ghcr.io/tlenenao/")
    }
    names = {image.split("/")[-1].split(":")[0] for image in own.values()}
    assert names <= set(release_images())  # chaque image du compose est publiée (donc a un digest)
    assert "geostudio-backup" in names and "geostudio-core" in names
    digests = {n: "sha256:" + n.encode().hex().ljust(64, "0")[:64] for n in names}
    override = yaml.safe_load(build_override(merged, digests))
    pinned = {svc: s["image"] for svc, s in override["services"].items()}
    assert set(pinned) == set(own)
    assert all("@sha256:" in image and ":latest" not in image for image in pinned.values())


def test_pin_override_refuses_a_missing_digest():
    prod = {"services": {"core": {"image": "ghcr.io/tlenenao/geostudio-core:${V:-latest}"}}}
    try:
        build_override(prod, {})
    except KeyError:
        return
    raise AssertionError("un digest manquant doit échouer, pas retomber sur le tag")


def test_sign_step_goes_through_the_idempotent_script():
    # AUD-177 : `cosign sign` nu échoue en 409 sur un digest déjà signé (build identique).
    step = next(s for s in _steps() if s.get("name", "").startswith("Sign image"))
    assert "scripts/ci/sign-image.sh" in step["run"]
    assert "cosign sign" not in step["run"]


def test_gitleaks_scans_the_full_history():
    """SEC-11 : le scan d'arbre (`dir`) ne voit jamais un secret retiré de HEAD."""
    jobs = _load("gitleaks.yml")["jobs"]
    history = jobs["history"]
    checkout = next(
        s for s in history["steps"] if str(s.get("uses", "")).startswith("actions/checkout")
    )
    assert checkout["with"]["fetch-depth"] == 0
    run = next(s["run"] for s in history["steps"] if "gitleaks" in str(s.get("run", "")))
    assert " git . " in run and "--exit-code 1" in run and "--redact" in run
    assert "dir . " in next(s["run"] for s in jobs["scan"]["steps"] if "run" in s)


def test_gitleaks_allowlist_of_the_revoked_age_key_is_scoped_to_its_commits():
    """L'exception de la clé révoquée (SEC-01) ne couvre que la règle age et les deux
    commits historiques : une nouvelle fuite de clé age reste bloquante."""
    import tomllib

    cfg = tomllib.loads((REPO / ".gitleaks.toml").read_text())
    blocks = [b for b in cfg["allowlists"] if b.get("targetRules") == ["age-secret-key"]]
    assert len(blocks) == 1
    assert sorted(blocks[0]["commits"]) == [
        "0b4733a11b8a616ed964d6ed042f0a8d7827b364",
        "b4402f6c4c335481de13dcc622727bc0420d26db",
    ]
    assert "paths" not in blocks[0] and "regexes" not in blocks[0]


def test_release_gate_checks_every_version_source():
    steps = _load("release.yml")["jobs"]["verify-tag"]["steps"]
    assert any(
        'python3 scripts/check_versions.py "$GITHUB_REF_NAME"' in str(s.get("run", ""))
        for s in steps
    )
    ci_runs = [
        str(s.get("run", "")) for j in _load("ci.yml")["jobs"].values() for s in j.get("steps", [])
    ]
    assert any(r.strip() == "python3 scripts/check_versions.py" for r in ci_runs)


def test_trivy_gate_blocks_on_fixable_critical():
    """SEC-11 : le rapport SARIF reste informatif ; une étape distincte bloque."""
    gate = next(s for s in _steps() if s.get("name") == "Trivy (bloquant, CRITICAL corrigeable)")
    assert str(gate["uses"]).startswith("aquasecurity/trivy-action@")
    assert gate["if"] == "inputs.run_scans"
    assert gate["with"]["severity"] == "CRITICAL"
    assert gate["with"]["ignore-unfixed"] is True
    assert gate["with"]["exit-code"] == "1"
    assert gate["with"]["trivyignores"] == ".trivyignore"
    assert "continue-on-error" not in gate
    assert (REPO / ".trivyignore").exists()


def _verify_images(tmp_path, *, with_digests, pinned_version="v9.9.9"):
    shutil.copy(REPO / "scripts/verify-images.sh", tmp_path / "verify-images.sh")
    for name in ("docker-compose.yml", "docker-compose.prod.yml"):
        shutil.copy(REPO / name, tmp_path / name)
    if with_digests:
        (tmp_path / "docker-compose.digests.yml").write_text(
            f"# geostudio-version: {pinned_version}\n"
            "services:\n  core:\n    image: ghcr.io/tlenenao/geostudio-core@sha256:"
            + "a" * 64
            + "\n"
        )
    log = tmp_path / "cosign.log"
    cosign = tmp_path / "bin" / "cosign"
    cosign.parent.mkdir()
    cosign.write_text(f'#!/bin/sh\necho "$@" >> {log}\n')
    cosign.chmod(cosign.stat().st_mode | stat.S_IEXEC)
    env = {**os.environ, "PATH": f"{cosign.parent}:{os.environ['PATH']}"}
    result = subprocess.run(
        ["bash", "verify-images.sh", "v9.9.9"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    return result, log.read_text() if log.exists() else ""


def test_verify_images_checks_the_pinned_digests_when_present(tmp_path):
    result, log = _verify_images(tmp_path, with_digests=True)
    assert result.returncode == 0, result.stderr
    assert log.strip().endswith("ghcr.io/tlenenao/geostudio-core@sha256:" + "a" * 64)
    assert ":v9.9.9" not in log


def test_verify_images_falls_back_to_tags_of_base_and_prod(tmp_path):
    result, log = _verify_images(tmp_path, with_digests=False)
    assert result.returncode == 0, result.stderr
    assert "geostudio-backup:v9.9.9" in log and "geostudio-core:v9.9.9" in log


def test_pinned_compose_declares_no_service_absent_from_base_and_prod(tmp_path):
    """Revue T11 (I1) : docker-compose.digests.yml est toujours dans COMPOSE_FILE ; un service qu'il
    déclare existe donc même sans sa surcouche (pg-wal-ship fantôme sans PITR, image backup avec
    son ENTRYPOINT de sauvegarde). Il ne lit que base, prod et entrée réseau ; la 1re ligne porte la
    version (I2)."""
    step = next(
        s
        for s in _load("release.yml")["jobs"]["pin-digests"]["steps"]
        if "pin_compose" in s.get("run", "")
    )
    args = shlex.split(step["run"].split("pin_compose_digests.py", 1)[1])
    assert (
        args[:2] == ["$IMAGE_TAG", "../digests"]
        and step["env"]["IMAGE_TAG"] == "${{ github.ref_name }}"
    )
    assert args[3:] == [
        "../docker-compose.yml",
        "../docker-compose.prod.yml",
        "../deploy/ingress/*.yml",
    ]
    composes = [
        REPO / "docker-compose.yml",
        REPO / "docker-compose.prod.yml",
        *REPO.glob("deploy/ingress/*.yml"),
    ]
    names = {i.split("/")[-1].split(":")[0] for i in _own_images(load_services(composes))}
    digests = tmp_path / "digests"
    digests.mkdir()
    for n in names:
        (digests / f"{n}.digest").write_text("sha256:" + "c" * 64)
    out = tmp_path / "docker-compose.digests.yml"
    subprocess.run(
        [
            sys.executable,
            str(REPO / "core/scripts/pin_compose_digests.py"),
            "v1.2.3",
            str(digests),
            str(out),
            *map(str, composes),
        ],
        check=True,
    )
    assert out.read_text().splitlines()[0] == "# geostudio-version: v1.2.3"
    base_and_prod = set(load_services(composes[:2])["services"])
    assert set(yaml.safe_load(out.read_text())["services"]) <= base_and_prod
    assert "backup" in yaml.safe_load(out.read_text())["services"]  # source de pin_pitr_overlay


def _own_images(merged):
    return [
        s["image"]
        for s in merged["services"].values()
        if (s.get("image") or "").startswith("ghcr.io/tlenenao/")
    ]


def test_verify_images_refuses_a_pinned_compose_of_another_version(tmp_path):
    """Revue T11 (I2) : montée de version en changeant GEOSTUDIO_VERSION seul — l'ancien fichier
    épinglé surchargerait le nouveau tag, en silence."""
    result, log = _verify_images(tmp_path, with_digests=True, pinned_version="v9.9.8")
    assert result.returncode == 2 and "celui de v9.9.8, pas de v9.9.9" in result.stderr
    assert log == ""


def test_verify_images_identity_is_anchored_on_our_publishing_workflows():
    """Revue T11 (Minor) : n'importe quel workflow du dépôt sur n'importe quelle branche passait."""
    line = next(
        x
        for x in (REPO / "scripts/verify-images.sh").read_text().splitlines()
        if x.startswith("identity=")
    )
    identity = re.compile(line.split("=", 1)[1].strip("'"))
    wf = "https://github.com/tlenenao/geostudio/.github/workflows/"
    for ok in (
        "release.yml@refs/tags/v0.3.0",
        "_build-and-push.yml@refs/tags/v1.0.0",
        "publish-edge.yml@refs/heads/main",
        "_build-and-push.yml@refs/heads/main",
    ):
        assert identity.search(wf + ok), ok
    for ko in (
        "ci.yml@refs/tags/v0.3.0",
        "release.yml@refs/heads/feature",
        "release.yml@refs/tags/x1",
    ):
        assert not identity.search(wf + ko), ko
    assert not identity.search(
        "https://githubXcom/tlenenao/geostudio/.github/workflows/release.yml@refs/tags/v1"
    )


CHANGELOG_SAMPLE = """# Changelog

## [Unreleased]

- en cours

## [0.4.0] - 2027-01-10

### Ajouté
- installation à froid

## [0.3.0] - 2026-12-20

- socle juste
"""


def test_release_notes_extract_only_the_tagged_section():
    notes = section(CHANGELOG_SAMPLE, "v0.4.0")
    assert notes.startswith("### Ajouté") and "installation à froid" in notes
    assert "socle juste" not in notes and "en cours" not in notes


def test_release_notes_of_a_prerelease_use_its_base_version():
    assert "installation à froid" in section(CHANGELOG_SAMPLE, "v0.4.0-rc1")


def test_release_notes_refuse_an_empty_section():
    try:
        section("## [1.0.0] - 2027-01-01\n\n## [0.9.0]\n- x\n", "v1.0.0")
    except SystemExit as exc:
        assert "vide" in str(exc)
        return
    raise AssertionError("une section vide doit échouer")


def test_release_notes_refuse_a_missing_section():
    try:
        section(CHANGELOG_SAMPLE, "v9.9.9")
    except SystemExit as exc:
        assert "9.9.9" in str(exc)
        return
    raise AssertionError("une section absente doit échouer")


def _runs(job):
    return [s.get("run", "") for s in job["steps"]]


def test_release_refuses_a_tag_without_a_changelog_section_before_any_publication():
    """Revue T12 : un tag sans section [X.Y.Z] doit échouer dans verify-tag, que tout build
    attend, pas dans github-release (après publication des images)."""
    jobs = _load("release.yml")["jobs"]
    assert any("release_notes.py CHANGELOG.md" in r for r in _runs(jobs["verify-tag"]))
    assert jobs["test-gate"]["needs"] == "verify-tag"
    assert "verify-tag" in jobs["test-gate-arm64"]["needs"]


def test_release_publishes_a_github_release_with_digests_sbom_and_chart():
    jobs = _load("release.yml")["jobs"]
    rel = jobs["github-release"]
    assert {"pin-digests", "helm-chart"} <= set(rel["needs"])
    # actions: write = dispatch de cold-install.yml (I1 revue T17).
    # id-token + attestations : provenance et bundles cosign des assets (M01).
    assert rel["permissions"] == {
        "contents": "write",
        "actions": "write",
        "id-token": "write",
        "attestations": "write",
    }
    downloads = [
        s["with"]
        for s in rel["steps"]
        if str(s.get("uses", "")).startswith("actions/download-artifact")
    ]
    assert {d.get("pattern") or d.get("name") for d in downloads} == {
        "docker-compose.digests.yml",
        "*-sbom.cdx.json",
        "helm-chart",
    }
    assert all(d["path"] == "assets" for d in downloads)
    steps = rel["steps"]
    names = [s.get("name", "") for s in steps]
    check = next(i for i, s in enumerate(steps) if "-sbom.cdx.json" in s.get("run", ""))
    create = next(i for i, s in enumerate(steps) if "gh release create" in s.get("run", ""))
    notes = next(i for i, s in enumerate(steps) if "release_notes.py" in s.get("run", ""))
    last_download = max(
        i for i, s in enumerate(steps) if str(s.get("uses", "")).startswith("actions/download")
    )
    assert last_download < check < create and notes < create, names  # SBOM manquant = échec
    run = steps[create]["run"]
    assert "--verify-tag" in run and "--prerelease" in run and "assets/*" in run
    assert "--notes-file notes.md" in run


def test_helm_chart_is_pushed_to_ghcr_as_oci_with_the_tag_version():
    job = _load("release.yml")["jobs"]["helm-chart"]
    assert job["permissions"]["packages"] == "write"
    run = " ".join(s.get("run", "") for s in job["steps"])
    assert 'helm package deploy/helm/geostudio --version "${GITHUB_REF_NAME#v}"' in run
    assert "helm push" in run and "oci://ghcr.io/tlenenao/charts" in run
    assert "--password-stdin" in run
    assert run.index("helm registry login") < run.index("helm push")  # login → push


def test_release_runs_the_upgrade_test_from_v0_2_and_from_the_previous_release():
    jobs = _load("release.yml")["jobs"]
    prev = " ".join(s.get("run", "") for s in jobs["prev-tags"]["steps"])
    assert "v0.2.0" in prev and "scripts/ci/install-tag.sh" in prev
    up = jobs["upgrade-test"]
    assert up["uses"] == "./.github/workflows/upgrade-test.yml"
    assert up["strategy"]["matrix"]["from"] == "${{ fromJSON(needs.prev-tags.outputs.froms) }}"
    assert up["with"]["image_tag"] == "${{ github.ref_name }}"
    rel = jobs["github-release"]
    assert "upgrade-test" in rel["needs"]
    cond = rel["if"]  # consultatif par défaut ; bloquant si UPGRADE_GATE_BLOCKING == 'true'
    assert "!cancelled()" in cond and "UPGRADE_GATE_BLOCKING != 'true'" in cond
    assert "needs.pin-digests.result == 'success'" in cond
    assert "needs.helm-chart.result == 'success'" in cond
    assert "needs.upgrade-test.result == 'failure'" in cond
    assert "continue-on-error" not in up
    # Un appelant ne peut pas accorder moins que le job appelé.
    called = _load("upgrade-test.yml")["jobs"]["upgrade"]["permissions"]
    for perm, level in called.items():
        assert up["permissions"][perm] == level, perm


def test_upgrade_test_workflow_is_reusable_and_runs_after_each_edge_publication():
    wf = _load("upgrade-test.yml")
    on = wf.get("on") or wf.get(True)
    assert set(on["workflow_call"]["inputs"]) == {"from", "to", "image_tag"}
    assert on["workflow_run"]["workflows"] == ["Publish edge images"]
    assert _load("publish-edge.yml")["name"] == "Publish edge images"
    script = (REPO / "scripts/ci/upgrade-test.sh").read_text()
    for needle in (
        "upgrade_snapshot.py snapshot",
        "upgrade_snapshot.py verify",
        "scripts/upgrade.sh",
        "GEOSTUDIO_ALLOW_UNPINNED",
        "down -v",
        "stack-smoke.sh",
    ):
        assert needle in script, needle
    assert os.access(REPO / "scripts/ci/upgrade-test.sh", os.X_OK)


def test_upgrade_test_leaves_the_pre_v0_4_profiles_to_upgrade_sh():
    """Revue finale OPS I1 : la porte V5 part d'un .env v0.2 sans COMPOSE_PROFILES ; l'écrire ici
    masquerait la déduction des profils par upgrade.sh (chemin réel des instances existantes)."""
    script = (REPO / "scripts/ci/upgrade-test.sh").read_text()
    assert "COMPOSE_PROFILES" not in script


def test_upgrade_test_overlay_only_uses_keys_stable_since_v0_2():
    ov = yaml.safe_load((REPO / "deploy/upgrade/docker-compose.upgrade-test.yml").read_text())
    assert ov["services"]["core"]["environment"]["CORE_AUTH_MODE"] == "mock"
    assert ov["services"]["core"]["environment"]["CORE_ENV"] == "development"


def test_release_requires_one_sbom_per_published_image():
    run = " ".join(
        s.get("run", "") for s in _load("release.yml")["jobs"]["github-release"]["steps"]
    )
    n = len(release_images())
    assert f"-ge {n}" in run and "sbom.cdx.json" in run


def test_major_tags_replay_gates_freeze_and_release_notes():
    job = _load("release.yml")["jobs"]["verify-tag"]
    assert job["permissions"].get("security-events") == "read"
    step = next(s for s in job["steps"] if "check_gates.py" in s.get("run", ""))
    cond = step["if"]
    assert (
        "!startsWith(github.ref_name, 'v0.')" in cond
        and "endsWith(github.ref_name, '.0.0')" in cond
    )
    run = step["run"]
    assert "check_freeze.py --require-elapsed" in run
    # plage du gel rejugée sur le commit tagué, avant toute publication (I1, revue finale REL)
    assert 'check_freeze.py "$GITHUB_SHA"' in run
    lines = [line.strip() for line in run.splitlines()]
    gates = next(i for i, line in enumerate(lines) if "check_gates.py" in line)
    # rapport publié même quand une porte est rouge, puis échec du job
    assert lines[gates].endswith("|| status=$?")
    assert lines[gates + 1] == 'cat gates.md >> "$GITHUB_STEP_SUMMARY"'
    assert lines[gates + 2] == 'exit "$status"'
    assert 'check_release_notes.py "$GITHUB_REF_NAME"' in run
    assert 'check_gates.py --tag "$GITHUB_REF_NAME" --sha "$GITHUB_SHA"' in run
    assert "GATES_TOKEN" in step["env"]["GH_TOKEN"] and "github.token" in step["env"]["GH_TOKEN"]


# M01 (V7) : provenance SLSA des images, signature des artefacts de release.
SLSA = "https://slsa.dev/provenance/v1"


def _index(steps, pred):
    return next(i for i, s in enumerate(steps) if pred(s))


def test_every_image_gets_a_slsa_provenance_attestation_by_digest():
    """actions/attest sans sbom-path ni predicate = provenance SLSA (README de l'action, SHA
    épinglé). Sur chaque publication, edge compris : pas de `if: run_scans`."""
    steps = _steps()
    prov = [
        s
        for s in steps
        if str(s.get("uses", "")).startswith("actions/attest@")
        and not {"sbom-path", "predicate", "predicate-path"} & set(s["with"])
    ]
    assert len(prov) == 1, "attestation de provenance absente"
    step = prov[0]
    assert "if" not in step
    assert step["with"]["subject-digest"] == "${{ steps.build.outputs.digest }}"
    assert step["with"]["subject-name"] == "ghcr.io/tlenenao/${{ matrix.image }}"
    assert step["with"]["push-to-registry"] is True
    build = _index(steps, lambda s: s.get("id") == "build")
    assert build < steps.index(step)


def test_release_assets_get_provenance_and_cosign_bundles_before_publication():
    rel = _load("release.yml")["jobs"]["github-release"]
    assert rel["permissions"]["id-token"] == "write"
    assert rel["permissions"]["attestations"] == "write"
    steps = rel["steps"]
    check = _index(steps, lambda s: "-sbom.cdx.json" in s.get("run", ""))
    attest = _index(steps, lambda s: str(s.get("uses", "")).startswith("actions/attest@"))
    assert steps[attest]["with"] == {"subject-path": "assets/*"}
    installer = _index(
        steps, lambda s: str(s.get("uses", "")).startswith("sigstore/cosign-installer@")
    )
    sign = _index(steps, lambda s: "cosign sign-blob" in s.get("run", ""))
    run = steps[sign]["run"]
    assert '--bundle "$f.sigstore.json"' in run and "--yes" in run
    create = _index(steps, lambda s: "gh release create" in s.get("run", ""))
    # bundles produits avant l'envoi (assets/* les embarque), jamais signés eux-mêmes
    assert check < attest < create and installer < sign < create
    assert "*.sigstore.json" in run


def test_helm_chart_is_signed_by_digest_in_the_registry():
    job = _load("release.yml")["jobs"]["helm-chart"]
    assert job["permissions"]["id-token"] == "write"
    run = " ".join(s.get("run", "") for s in job["steps"])
    assert 'sign-image.sh "ghcr.io/tlenenao/charts/geostudio@${digest}"' in run
    assert any(
        str(s.get("uses", "")).startswith("sigstore/cosign-installer@") for s in job["steps"]
    )
    # cosign lit la config Docker, pas celle de helm
    assert any(str(s.get("uses", "")).startswith("docker/login-action@") for s in job["steps"])


def test_verify_published_checks_provenance_in_both_publish_workflows():
    for name in ("release.yml", "publish-edge.yml"):
        job = _load(name)["jobs"]["verify-published"]
        assert job["permissions"].get("attestations") == "read", name
        assert any("--verify-provenance" in str(s.get("run", "")) for s in job["steps"]), name


def test_provenance_verifier_asks_gh_for_a_slsa_attestation_of_the_digest(monkeypatch):
    from scripts import check_published_images as cpi

    calls = []

    class R:
        returncode = 0

    monkeypatch.setattr(cpi.subprocess, "run", lambda cmd, **kw: calls.append(cmd) or R())
    assert cpi.provenance_verify("geostudio-core", "sha256:abc")
    cmd = calls[0]
    assert cmd[:3] == ["gh", "attestation", "verify"]
    assert "oci://ghcr.io/tlenenao/geostudio-core@sha256:abc" in cmd
    assert cmd[cmd.index("--predicate-type") + 1] == SLSA
    assert cmd[cmd.index("--repo") + 1] == "tlenenao/geostudio"
    R.returncode = 1
    assert not cpi.provenance_verify("geostudio-core", "sha256:abc")


# M02 (V7) : SBOM CycloneDX par image, vérifié au digest par la porte de release.
CYCLONEDX = "https://cyclonedx.org/bom"  # actions/attest@59d8942 src/sbom.ts


def test_release_gate_verifies_the_sbom_attestation_of_each_image():
    job = _load("release.yml")["jobs"]["verify-published"]
    assert any("--verify-sbom" in str(s.get("run", "")) for s in job["steps"])
    # pin-digests puis github-release attendent la porte : pas de Release sans SBOM attesté.
    assert "verify-published" in _load("release.yml")["jobs"]["pin-digests"]["needs"]
    # edge ne produit pas de SBOM (run_scans: false) : ne pas l'y exiger.
    edge = _load("publish-edge.yml")["jobs"]["verify-published"]
    assert not any("--verify-sbom" in str(s.get("run", "")) for s in edge["steps"])


def test_sbom_attestation_and_release_asset_share_the_cyclonedx_file():
    steps = _steps()
    attest = next(s for s in steps if "sbom-path" in s.get("with", {}))
    sbom = next(s for s in steps if str(s.get("uses", "")).startswith("anchore/sbom-action@"))
    assert sbom["with"]["format"] == "cyclonedx-json"
    assert attest["with"]["sbom-path"] == sbom["with"]["output-file"]
    assert sbom["with"]["artifact-name"] == "${{ matrix.image }}-sbom.cdx.json"


def test_sbom_verifier_asks_gh_for_a_cyclonedx_attestation_of_the_digest(monkeypatch):
    from scripts import check_published_images as cpi

    calls = []

    class R:
        returncode = 0

    monkeypatch.setattr(cpi.subprocess, "run", lambda cmd, **kw: calls.append(cmd) or R())
    assert cpi.sbom_verify("geostudio-core", "sha256:abc")
    cmd = calls[0]
    assert cmd[:3] == ["gh", "attestation", "verify"]
    assert "oci://ghcr.io/tlenenao/geostudio-core@sha256:abc" in cmd
    assert cmd[cmd.index("--predicate-type") + 1] == CYCLONEDX
    assert cmd[cmd.index("--repo") + 1] == "tlenenao/geostudio"
    R.returncode = 1
    assert not cpi.sbom_verify("geostudio-core", "sha256:abc")


def test_sbom_gate_fails_when_one_image_lacks_its_sbom(monkeypatch, capsys):
    from scripts import check_published_images as cpi

    monkeypatch.setattr(cpi, "release_images", lambda: ["geostudio-core", "geostudio-shell"])
    monkeypatch.setattr(cpi, "image_exists", lambda image, tag: True)
    monkeypatch.setattr(cpi, "resolve_digest", lambda image, tag: "sha256:abc")
    monkeypatch.setattr(cpi, "check_platforms", lambda expected, tag: [])  # R02 : réseau ghcr.io
    monkeypatch.setattr(cpi, "sbom_verify", lambda image, digest: image == "geostudio-core")
    monkeypatch.setattr(sys, "argv", ["x", "v1.0.0", "--verify-sbom"])
    assert cpi.main() == 1
    assert "geostudio-shell" in capsys.readouterr().err
    monkeypatch.setattr(cpi, "sbom_verify", lambda image, digest: True)
    assert cpi.main() == 0


def test_upgrade_test_concurrency_group_separates_the_matrix_legs():
    """REV-409 : sous `workflow_call`, les jambes `from` de la matrice de release partagent
    `github.run_id` ; sans `inputs.from` dans le groupe, elles se sérialisent."""
    group = _load("upgrade-test.yml")["concurrency"]["group"]
    assert "inputs.from" in group


def _prev_tags(tmp_path, tags, published, ref):
    """R02 : exécute l'étape `prev-tags` de release.yml dans un dépôt jetable, registre simulé."""
    repo = tmp_path / "repo"
    (repo / "scripts/ci").mkdir(parents=True)
    shutil.copy(REPO / "scripts/ci/install-tag.sh", repo / "scripts/ci/install-tag.sh")
    git = ["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
    for t in tags:
        subprocess.run([*git, "tag", t], check=True)
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    ok = " ".join(f"ghcr.io/tlenenao/geostudio-core:{t}" for t in published)
    fake = f'#!/bin/sh\nfor i in {ok}; do [ "$3" = "$i" ] && exit 0; done\nexit 1\n'
    (bin_ / "docker").write_text(fake)
    (bin_ / "docker").chmod(0o755)
    out = tmp_path / "out"
    env = {
        "PATH": f"{bin_}:/usr/bin:/bin",
        "HOME": str(tmp_path),
        "GITHUB_REF_NAME": ref,
        "GITHUB_OUTPUT": str(out),
    }
    run = _load("release.yml")["jobs"]["prev-tags"]["steps"][-1]["run"]
    subprocess.run(["bash", "-e", "-c", run], cwd=repo, env=env, check=True, capture_output=True)
    return out.read_text().strip()


def test_prev_tags_skips_a_previous_release_without_published_images(tmp_path):
    # R02 (V5) : v0.6.0 tagué sans images (porte de release rouge) ne doit pas devenir le N-1
    # de v0.7.0 : la montée échouerait au premier `docker run` (exit 125, cf. #273).
    tags = ["v0.2.0", "v0.5.0", "v0.6.0", "v0.7.0"]
    out = _prev_tags(tmp_path, tags, ["v0.2.0", "v0.5.0"], "v0.7.0")
    assert out == 'froms=["v0.2.0", "v0.5.0"]'


def test_prev_tags_never_picks_the_tag_being_released_even_if_its_images_exist(tmp_path):
    # Un retag après publication partielle : les images de v0.6.0 existent déjà.
    out = _prev_tags(tmp_path, ["v0.2.0", "v0.6.0"], ["v0.2.0", "v0.6.0"], "v0.6.0")
    assert out == 'froms=["v0.2.0"]'
