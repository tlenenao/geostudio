# SPDX-License-Identifier: Apache-2.0
"""OPS-14 : la liveness d'un worker ne dépend ni de la base ni des autres réplicas."""

import asyncio
import os
import pathlib
import re

import yaml

from scripts.healthcheck_worker_alive import is_alive
from scripts.run_worker import beat, parse_args, sweep_stale_dirs
from tests.test_deployability import load_yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
# Image -> Dockerfile qui la construit (liste blanche AUD-187 des scripts copiés).
DOCKERFILES = {
    "geostudio-core": REPO / "core/Dockerfile",
    "geostudio-export-worker": REPO / "deploy/export-worker/Dockerfile",
}


def test_is_alive_reads_only_the_local_heartbeat(tmp_path):
    hb = tmp_path / "alive"
    assert not is_alive(hb, now=1000.0)  # jamais battu
    hb.touch()
    os.utime(hb, (1000.0, 1000.0))
    assert is_alive(hb, now=1030.0)
    assert not is_alive(hb, now=1061.0)


def test_beat_touches_the_file_until_stopped(tmp_path):
    hb = tmp_path / "alive"

    async def scenario():
        stop = asyncio.Event()
        task = asyncio.create_task(beat(hb, interval=0.01, stop=stop))
        await asyncio.sleep(0.05)
        stop.set()
        await task

    asyncio.run(scenario())
    assert hb.exists()


def test_beat_survives_a_write_failure_and_logs_it_once(tmp_path, caplog):
    hb = tmp_path / "absent" / "alive"  # répertoire manquant : touch() lève

    async def scenario():
        stop = asyncio.Event()
        task = asyncio.create_task(beat(hb, interval=0.01, stop=stop))
        await asyncio.sleep(0.05)
        assert not task.done()  # le battement ne meurt pas
        hb.parent.mkdir()
        await asyncio.sleep(0.05)
        stop.set()
        await task

    asyncio.run(scenario())
    assert hb.exists()
    assert sum("non écrit" in r.getMessage() for r in caplog.records) == 1
    assert sum("de nouveau écrit" in r.getMessage() for r in caplog.records) == 1


def test_parse_args_mirrors_the_procrastinate_cli():
    args = parse_args(["-c", "4", "--shutdown-graceful-timeout", "270", "-q", "a,b"])
    assert (args.concurrency, args.shutdown_graceful_timeout, args.queues) == (4, 270.0, ["a", "b"])
    # Option absente = non transmise (comme le CLI) : worker_defaults de l'App s'applique.
    assert vars(parse_args(["-q", "export"])) == {"queues": ["export"]}


def _services():
    return yaml.safe_load((REPO / "docker-compose.yml").read_text())["services"]


def test_every_compose_worker_runs_through_run_worker():
    workers = {
        n: s
        for n, s in _services().items()
        if "procrastinate" in str(s.get("command", "")) or "run_worker" in str(s.get("command", ""))
    }
    assert {"worker", "etl-worker", "export-worker"} <= set(workers)
    for name, svc in workers.items():
        cmd = str(svc["command"])
        assert "scripts.run_worker" in cmd and "app.jobs.app worker" not in cmd, name
        assert "healthcheck_worker_alive" in str(svc["healthcheck"]["test"]), name


def test_helm_liveness_is_the_local_heartbeat_only():
    for tpl in ("worker.yaml", "etl-worker.yaml", "export-worker.yaml"):
        text = (REPO / "deploy/helm/geostudio/templates" / tpl).read_text()
        live = re.search(r"livenessProbe:\s*\n(?P<body>(?:\s{12,}.*\n)+)", text)
        assert live, tpl
        body = live["body"]
        assert "healthcheck_worker_alive" in body, tpl
        assert "healthcheck_worker_stalled" not in body and "healthchecks" not in body, tpl
        assert "scripts.run_worker" in text, tpl


def _copied_scripts(dockerfile: pathlib.Path) -> set[str]:
    text = dockerfile.read_text().replace("\\\n", " ")
    copy = next(ln for ln in text.splitlines() if ln.startswith("COPY scripts/"))
    return set(re.findall(r"scripts/(\w+)\.py", copy))


def _services_with_prod_override():
    """Compose de base + docker-compose.prod.yml (command/healthcheck remplacés par la fusion)."""
    merged = {n: dict(svc) for n, svc in _services().items()}
    prod = load_yaml(REPO / "docker-compose.prod.yml")["services"]  # balises !reset/!override
    for name, svc in prod.items():
        merged.setdefault(name, {}).update(svc or {})
    return merged


def test_every_script_a_service_runs_is_copied_into_its_image():
    """Liste blanche AUD-187 : un `python -m scripts.X` de commande ou de sonde dont le
    fichier n'est pas copié dans l'image = service qui ne démarre pas (ou sonde rouge).
    Compose de base et de prod, templates Helm et CMD des Dockerfile (suivi revue t4)."""
    offenders = []
    for name, svc in _services_with_prod_override().items():
        image = next((k for k in DOCKERFILES if f"/{k}:" in str(svc.get("image", ""))), None)
        if image is None:
            continue
        run = f"{svc.get('command', '')} {svc.get('healthcheck', '')}"
        used = set(re.findall(r"scripts\.(\w+)", run))
        missing = used - _copied_scripts(DOCKERFILES[image])
        offenders += [f"{name}: scripts/{m}.py" for m in sorted(missing)]
    helm_checked = 0
    for tpl in sorted((REPO / "deploy/helm/geostudio/templates").glob("*.yaml")):
        text = tpl.read_text()
        images = {f"geostudio-{n}" for n in re.findall(r'"name" "([\w-]+)"', text)}
        used = set(re.findall(r"scripts\.(\w+)", text))
        if not used:
            continue
        assert len(images) == 1 and images <= set(DOCKERFILES), f"{tpl.name}: {images}"
        helm_checked += 1
        missing = used - _copied_scripts(DOCKERFILES[images.pop()])
        offenders += [f"helm {tpl.name}: scripts/{m}.py" for m in sorted(missing)]
    assert helm_checked >= 4  # worker, etl-worker, export-worker, cdc-worker
    for image, dockerfile in DOCKERFILES.items():
        cmd = next((ln for ln in dockerfile.read_text().splitlines() if ln.startswith("CMD")), "")
        used = set(re.findall(r"scripts\.(\w+)", cmd))
        missing = used - _copied_scripts(dockerfile)
        offenders += [f"{image} CMD: scripts/{m}.py" for m in sorted(missing)]
    assert not offenders, offenders


def test_startup_sweeps_only_stale_ingest_dirs(tmp_path):
    """Suivi revue t3 : un worker tué laisse ses /tmp/ingest-* ; balayés au démarrage."""
    old, fresh, other = tmp_path / "ingest-old", tmp_path / "ingest-new", tmp_path / "other-old"
    for d in (old, fresh, other):
        d.mkdir()
        (d / "source").write_bytes(b"x")
    for d in (old, other):
        os.utime(d, (1000.0, 1000.0))
    os.utime(fresh, (1000.0 + 86_000, 1000.0 + 86_000))

    sweep_stale_dirs(tmp_path, "ingest-", max_age=86_400, now=1000.0 + 86_401)

    assert not old.exists() and fresh.exists() and other.exists()
