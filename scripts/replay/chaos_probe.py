#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""T07 : un scénario de chaos — arrêt brutal (`docker kill`) d'un service EN PLEIN import.

Sujet : un import GeoJSON (file `ingestion`, conteneur `worker`) qui lit MinIO puis écrit
dans PostGIS via PgBouncer, donc touché par les trois pannes. Déroulé :
  1. import de --features points ; attente du statut `running` ;
  2. `docker kill <cible>` ; worker : relancé aussitôt ; pgbouncer/minio : relancés après
     --outage s (les workers, eux, ne sont JAMAIS relancés à la main : ils doivent revenir seuls) ;
  3. le job interrompu doit devenir terminal ; s'il reste `running` (worker mort : aucun code ne
     peut plus le clore), l'horloge est ACCÉLÉRÉE (updated_at reculé au-delà du seuil de reprise)
     et le VRAI balayage de reprise est exécuté dans le conteneur `worker` ;
  4. aucun job procrastinate `doing` sans worker vivant (reprise AUD-028, cron minute) ;
  5. un import neuf aboutit (`done`) : le service est rétabli.

  chaos_probe.py --core http://localhost:8200 --compose "docker compose -p chaos ..." \
      --target worker [--features 150000] [--outage 10] [--settle 120]

Sortie JSON sur stdout ; code 1 si `judge()` relève un manquement."""

import argparse
import json
import pathlib
import random
import shlex
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

TERMINAL = ("done", "error", "cancelled")
TARGETS = ("worker", "pgbouncer", "minio")
WORKERS = ("worker",)  # services qui doivent survivre seuls à la panne d'une dépendance
# > seuil de reprise des imports (ingestion.repository._RUNNING_RECLAIM_MINUTES = 60)
_BACKDATE = "61 minutes"
_SWEEP = "from app.ingestion.tasks import sweep_ingestion_jobs_task as t; t(0)"
# job `doing` dont le worker est absent ou muet : ce que recover_stalled_jobs doit résorber
_ORPHANS_SQL = (
    "SELECT count(*) FROM procrastinate_jobs j LEFT JOIN procrastinate_workers w"
    " ON w.id = j.worker_id WHERE j.status = 'doing'"
    " AND (w.id IS NULL OR w.last_heartbeat < now() - interval '120 seconds')"
)


def judge(r: dict) -> list[str]:
    """Manquements d'un scénario (liste vide = vert)."""
    fails = []
    if not r["kill_landed_mid_job"]:
        fails.append("panne hors du job (déjà fini ou pas démarré) : non concluant")
    st = r["interrupted_final_status"]
    if st not in TERMINAL:
        fails.append(f"job interrompu non terminal (statut {st}), même après le balayage")
    elif st == "done" and r["interrupted_features"] != r["expected_features"]:
        fails.append(
            f"import partiel marqué réussi : {r['interrupted_features']}"
            f"/{r['expected_features']} entités"
        )
    if r["orphan_doing_jobs"]:
        fails.append(f"{r['orphan_doing_jobs']} job(s) procrastinate orphelin(s) en 'doing'")
    if not r["workers_running"]:
        fails.append("un worker n'est pas revenu seul après la panne")
    if r["fresh_import_status"] != "done":
        fails.append(f"import neuf après la panne : statut {r['fresh_import_status']}")
    return fails


def write_points(path: pathlib.Path, n: int) -> pathlib.Path:
    rnd = random.Random(7)
    with path.open("w") as f:
        f.write('{"type":"FeatureCollection","features":[')
        for i in range(n):
            x, y = rnd.uniform(-5, 9), rnd.uniform(42, 51)
            f.write(
                ("," if i else "") + f'{{"type":"Feature","properties":{{"n":{i},"nom":"p{i}"}},'
                f'"geometry":{{"type":"Point","coordinates":[{x:.6f},{y:.6f}]}}}}'
            )
        f.write("]}")
    return path


class Stack:
    def __init__(self, core: str, compose: str) -> None:
        self.core, self.dc = core.rstrip("/") + "/v1", shlex.split(compose)

    def api(self, method: str, path: str, body: dict | None = None, timeout: float = 10):
        req = urllib.request.Request(
            self.core + path,
            method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": "Bearer chaos", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"null")

    def try_api(self, method: str, path: str):
        try:
            return self.api(method, path)
        except (urllib.error.URLError, OSError, ValueError):
            return None  # cœur injoignable ou 5xx pendant la panne : on repasse

    def sh(self, *args: str, check: bool = True) -> str:
        return subprocess.run(
            [*self.dc, *args], check=check, capture_output=True, text=True
        ).stdout.strip()

    def sql(self, q: str) -> str:
        return self.sh("exec", "-T", "postgis", "psql", "-U", "gis", "-d", "gis", "-Atc", q)

    def cid(self, service: str) -> str:
        return self.sh("ps", "-aq", service)

    def state(self, service: str) -> str:
        c = self.cid(service)
        if not c:
            return "absent"
        fmt = "{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}"
        return subprocess.run(
            ["docker", "inspect", "-f", fmt, c], capture_output=True, text=True
        ).stdout.strip()

    def wait_up(self, service: str, timeout: float) -> bool:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self.state(service) in ("healthy", "running"):
                return True
            time.sleep(2)
        return False

    def start_import(self, path: pathlib.Path, title: str) -> str:
        pre = self.api(
            "POST",
            "/uploads/presign",
            {
                "filename": path.name,
                "contentType": "application/geo+json",
                "size": path.stat().st_size,
            },
        )
        put = urllib.request.Request(
            pre["uploadUrl"],
            method="PUT",
            data=path.read_bytes(),
            headers={"Content-Type": "application/geo+json"},
        )
        urllib.request.urlopen(put, timeout=120).close()
        job = self.api(
            "POST",
            "/uploads",
            {"key": pre["key"], "filename": path.name, "collectionTitle": title},
        )
        return job["jobId"]

    def status(self, job: str) -> dict | None:
        return self.try_api("GET", f"/uploads/{job}")

    def wait_status(self, job: str, wanted: tuple[str, ...], timeout: float) -> str | None:
        end, last = time.monotonic() + timeout, None
        while time.monotonic() < end:
            s = self.status(job)
            if s:
                last = s["status"]
                if last in wanted:
                    return last
            time.sleep(0.3)
        return last


def run(a: argparse.Namespace) -> dict:
    st = Stack(a.core, a.compose)
    work = pathlib.Path(tempfile.mkdtemp(prefix="chaos-"))
    big = write_points(work / "chaos-big.geojson", a.features)
    small = write_points(work / "chaos-small.geojson", 3)
    tag = f"chaos-{a.target}-{int(time.time())}"
    r: dict = {"target": a.target, "expected_features": a.features, "interrupted_features": None}

    job = st.start_import(big, tag)
    r["interrupted_job"] = job
    seen = st.wait_status(job, ("running", *TERMINAL), 300)
    target_cid = st.cid(a.target)
    subprocess.run(["docker", "kill", target_cid], capture_output=True, check=False)
    t_kill = time.monotonic()
    # concluant si le job tournait encore juste après le kill (fin juste avant le kill =
    # non concluant). psql vise postgis en direct : lisible même pgbouncer tué.
    r["kill_landed_mid_job"] = (
        seen == "running"
        and st.sql(f"SELECT status FROM ingestion_jobs WHERE id = '{job}'") == "running"
    )
    if a.target != "worker":
        time.sleep(a.outage)
    subprocess.run(["docker", "start", target_cid], capture_output=True, check=False)
    st.wait_up(a.target, 180)
    r["target_back_s"] = round(time.monotonic() - t_kill, 1)

    final = st.wait_status(job, TERMINAL, a.settle)
    r["terminal_without_sweep"] = final in TERMINAL
    if final not in TERMINAL:
        # horloge accélérée : seul le balayage de reprise peut clore un job dont le code est mort
        st.sql(
            f"UPDATE ingestion_jobs SET updated_at = now() - interval '{_BACKDATE}'"
            f" WHERE id = '{job}' AND status = 'running'"
        )
        st.wait_up("worker", 240)
        st.sh("exec", "-T", "worker", "python", "-c", _SWEEP, check=False)
        final = st.wait_status(job, TERMINAL, 30)
    r["interrupted_final_status"] = final
    if final == "done":
        # comptage exact en base : le numberMatched de l'API est une borne basse au-delà
        # de 100 000 (EXACT_COUNT_CAP), il signalerait un faux import partiel.
        cid = (st.status(job) or {}).get("collectionId") or ""
        table = st.sql(f"SELECT table_name FROM collections WHERE id = '{cid}'")
        n = st.sql(f'SELECT count(*) FROM public."{table}"') if table else ""
        r["interrupted_features"] = int(n) if n.isdigit() else None

    orphans = -1
    end = time.monotonic() + a.recovery
    while time.monotonic() < end:
        orphans = int(st.sql(_ORPHANS_SQL) or 0)
        if orphans == 0:
            break
        time.sleep(5)
    r["orphan_doing_jobs"] = orphans
    r["workers_running"] = all(st.wait_up(w, 120) for w in WORKERS)
    r["worker_restarts"] = {
        w: subprocess.run(
            ["docker", "inspect", "-f", "{{.RestartCount}}", st.cid(w)],
            capture_output=True,
            text=True,
        ).stdout.strip()
        for w in WORKERS
    }

    t0 = time.monotonic()
    try:
        fresh = st.start_import(small, f"{tag}-apres")
        r["fresh_import_status"] = st.wait_status(fresh, TERMINAL, a.recovery)
    except (urllib.error.URLError, OSError, KeyError) as exc:
        r["fresh_import_status"] = None
        r["fresh_import_error"] = str(exc)
    r["fresh_import_s"] = round(time.monotonic() - t0, 1)
    r["failures"] = judge(r)
    return r


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--core", required=True)
    ap.add_argument("--compose", required=True)
    ap.add_argument("--target", choices=TARGETS, required=True)
    ap.add_argument("--features", type=int, default=150_000)
    ap.add_argument("--outage", type=float, default=10.0)
    ap.add_argument("--settle", type=float, default=120.0)
    ap.add_argument("--recovery", type=float, default=240.0)
    r = run(ap.parse_args())
    print(json.dumps(r, ensure_ascii=False))
    return 1 if r["failures"] else 0


if __name__ == "__main__":
    sys.exit(main())
