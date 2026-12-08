# v0.4 couloir ETL : ETL isolé, réel en CI — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal :** exécuter chaque run de pipeline dans un sous-processus jetable, sur un worker `etl-worker` dédié,
borné en temps et en mémoire, puis allumer l'ETL par défaut (D8). Côté tests : faire tourner
chaque nuit au moins 30 % des parcours `e2e/journeys` sur une stack réelle en OIDC, passer
l'E2E de PR à `retries: 0` avec une quarantaine nominative datée, et ne laisser aucun `bug()`
sans décision.

**Architecture :** `run_pipeline_task` devient un superviseur. Il lance le corps actuel du
run dans un processus `multiprocessing` en mode `spawn` (`app/pipelines/isolation.py`), avec
`RLIMIT_DATA`, `oom_score_adj=1000` et `PR_SET_PDEATHSIG`. Il tue le processus si l'échéance
est dépassée, ou si une annulation n'aboutit pas dans le délai de grâce, puis clôt lui-même
un run resté actif. La file `etl` ne contient plus que les deux tâches de pipeline. Les 16
tâches périodiques qui l'utilisaient passent sur une file `maintenance`. La file `etl` est
consommée par le seul service `etl-worker`, compose et Helm. Les variables d'environnement de
`etl-worker` héritent de celles de `worker` par une ancre YAML. Côté shell : un fichier
`e2e/quarantine.json` est lu par les trois configurations Playwright (`grepInvert`) et vérifié
par un script (14 jours au plus). Un garde-fou compte les `waitForTimeout`. Le workflow
`nightly-journeys.yml` réutilise `scripts/audit/*` et `run-suite.sh`, qui gagne
`--specs-file`.

**Tech Stack :** Python 3.14, multiprocessing (spawn), `resource`/`ctypes` (stdlib),
procrastinate 3.9, DuckDB, pytest. Playwright, Node 22+ (`node --test`). GitHub Actions
(actionlint), docker compose, Helm.

**Rapports sources :** `docs/revue/analyse-v1.0/03-donnees-etl-analytics.md` (DATA-05, DATA-11),
`04-shell-frontend.md` (SHELL-11), `08-qualite-docs-communaute.md` (QDC-05, QDC-07). Feuille de route
`docs/vision/2026-12-06-feuille-de-route-v1.0.md` § 2 porte V10, § 3 v0.4 « Isolation ETL » et « Parcours
réels en CI », § 6 D8.

## Global Constraints

- Prose et messages utilisateur en **français** ; code et identifiants en anglais ; CHANGELOG en anglais (section `## [Unreleased]`).
- Migrations réservées **0240-0249** : **aucune n'est nécessaire** dans ce plan (aucun modèle modifié). Ne pas en créer.
- Base de test du couloir : `gs_v1_etl`. Commande cœur type :
  `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_etl uv run pytest tests/<fichier>.py -q --basetemp=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/pt-etl`
- Shell : `cd shell && npx vitest run src/<chemin>.test.ts` ; scripts Node : `cd shell && node --test scripts/<x>.test.mjs`
  (le `vite.config.ts` exclut `scripts/**` de vitest : les tests de scripts tournent sous `node --test`, cf. `check-licenses.test.mjs`).
- E2E ciblé : `cd shell && npx playwright test e2e/<spec>.spec.ts --project=chromium`. Parcours `e2e/journeys` :
  **jamais exécutés localement** dans ce plan (exigent la stack) — vérification par `npx playwright test -c playwright.journeys.config.ts --list <spec>` (collecte sans exécution) et `npx eslint e2e/journeys`.
- Aucune tâche ne lance `docker compose up`, un build d'image ni une suite complète. Un workflow se teste par `actionlint` + exécution locale des scripts en `--dry-run`/`bash -n`.
- Variable d'environnement nouvelle → `.env.example` + `environment:` du **bon** service + Helm si le service y existe + règle `core/tests/test_deployability.py`.
- Aucune route/aucun modèle modifié ⇒ pas de régénération OpenAPI ; aucune surface nouvelle (REST, MCP, route shell) ⇒ pas de ligne d'inventaire.
- Fichiers partagés entre couloirs touchés (petites insertions localisées) : `docker-compose.yml`, `docker-compose.prod.yml`,
  `.env.example`, `CHANGELOG.md`, `docs/revue/2026-09-04-backlog.md`, `scripts/install.sh` (fonction `prompt_etl_engine` seule),
  `deploy/helm/geostudio/values.yaml`, `.github/workflows/ci.yml` (job `shell` et `stack-smoke` seuls), `CLAUDE.md` (une phrase factuelle, tâche 9).
- Commits conventionnels en français, `git add` ciblé, message terminé par
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Carte des fichiers

| Fichier | Responsabilité | Tâches |
|---|---|---|
| `core/app/pipelines/isolation.py` (nouveau) | lancer une fonction dans un processus jetable borné (temps, mémoire, annulation) | 1 |
| `core/tests/pipeline_isolation_targets.py` (nouveau) | cibles importables par un enfant `spawn` (tests) | 1, 2, 3 |
| `core/app/pipelines/jobs.py` | superviseur `run_pipeline_task`, corps `_run_pipeline_body`, clôture d'un run orphelin | 2, 3 |
| `core/tests/conftest.py` | `CORE_ETL_RUN_ISOLATION=inline` par défaut dans la suite | 2 |
| `core/app/{webhooks,compliance,alerts,reports,quality,security}/jobs.py`, `core/app/jobs/recovery.py` | `queue="maintenance"` | 4 |
| `docker-compose.yml`, `docker-compose.prod.yml` | service `etl-worker`, files des workers, D8 | 4, 5, 8 |
| `deploy/helm/geostudio/{values.yaml,templates/etl-worker.yaml,templates/worker.yaml}` | parité Helm | 4, 6, 8 |
| `core/tests/test_deployability.py`, `core/tests/test_helm_chart.py` | règles de câblage | 4, 5, 6, 8 |
| `scripts/replay/measure_pipeline_scale.py` (nouveau), `scripts/replay/run.sh` | mesure d'échelle rejouable DATA-11 | 7 |
| `shell/e2e/quarantine.json`, `shell/e2e/quarantine.ts`, `shell/scripts/check-e2e-quarantine.mjs` (nouveaux) | quarantaine nominative datée | 9 |
| `shell/e2e/journeys/_fixtures/env.ts` | signaux d'attente partagés (`waitForAppReady`, `spaGo`) | 10 |
| `shell/scripts/check-e2e-waits.mjs` (nouveau) | budget de `waitForTimeout` | 10-14 |
| `shell/e2e/journeys/**` | lots de remplacement des attentes, tri des `bug()` | 11-16 |
| `shell/e2e/journeys/nightly.txt`, `shell/scripts/check-nightly-journeys.mjs`, `scripts/ci/nightly-journeys.sh`, `.github/workflows/nightly-journeys.yml` (nouveaux), `scripts/audit/run-suite.sh` | nocturne stack réelle | 17 |

## Dépendances vers d'autres couloirs

- **DATA** (même zone `core/app/pipelines/`) : ce plan ne modifie ni `runtime.py` ni les op ; seuls `jobs.py` et le nouveau `isolation.py`. Démarrer les tâches 1-3 après la fusion des tâches « déterminisme »/« unités » de DATA (plan maître § 2).
- **OPS** (compose, installeur, « mode mini ») : les tâches 4, 5 et 8 s'appliquent **après** la fusion des tâches compose/installeur d'OPS. Si OPS livre un « mode mini » à ~5 conteneurs, `etl-worker` doit y figurer (D8 : ETL actif par défaut), sinon le mode mini doit poser `CORE_ETL_ENABLED=false` — trancher en revue de fusion, pas en silence.
- **SEC** (rôles base séparés) : `DATABASE_URL` des workers change chez SEC ; l'ancre `&worker-env` de la tâche 5 propage le changement à `etl-worker` sans double édition.
- Partie « réel en CI » (tâches 9-17) : indépendante du cœur, peut démarrer en vague 2 (plan maître).

---

### Task 1 : sous-processus jetable borné (`isolation.py`)

**Constats :** DATA-05 / AUD-029 (mécanisme).

**Files :**
- Create : `core/app/pipelines/isolation.py`
- Create : `core/tests/pipeline_isolation_targets.py`
- Test : `core/tests/test_pipeline_isolation.py`

**Interfaces :**
- Produit :
  - `Outcome(reason: Literal["ok","error","timeout","memory","aborted"], exitcode: int | None, elapsed_s: float)` (dataclass gelée)
  - `run_in_subprocess(target: Callable[..., None], args: tuple, *, timeout_s: float, memory_mb: int = 0, should_abort: Callable[[], bool] | None = None, abort_grace_s: float = 30.0, poll_s: float = 1.0) -> Outcome`
  - `isolation_mode() -> str` (`CORE_ETL_RUN_ISOLATION`, défaut `"subprocess"`), `run_memory_mb() -> int` (`CORE_ETL_RUN_MEMORY_MB`, défaut 0 = sans plafond), `kill_grace_s() -> float` (`CORE_ETL_KILL_GRACE_S`, défaut 30)
  - `EXIT_OUT_OF_MEMORY = 86`

- [ ] **Step 0 : vérifier l'hypothèse mémoire (piège n°3)**

`RLIMIT_DATA` (Linux ≥ 4.7) compte les allocations privées inscriptibles, mais pas les réservations
`PROT_NONE` des arènes glibc. `RLIMIT_AS`, lui, les compte : il casserait DuckDB, qui réserve beaucoup
d'espace virtuel. À mesurer avant d'écrire le code :

```bash
cd core && uv run python - <<'PY'
import multiprocessing as mp, resource
def child(q):
    import duckdb
    c = duckdb.connect(); c.execute("INSTALL spatial; LOAD spatial; SET threads=4")
    c.execute("SELECT count(*) FROM range(5000000) t(i) GROUP BY i % 1000").fetchall()
    st = open("/proc/self/status").read()
    q.put({k: v for k, v in (l.split(":\t") for l in st.splitlines()) if k in ("VmPeak","VmData","VmRSS")})
if __name__ == "__main__":
    ctx = mp.get_context("spawn"); q = ctx.Queue(); p = ctx.Process(target=child, args=(q,)); p.start(); print(q.get()); p.join()
PY
```

Attendu : `VmData` bien en dessous de `VmPeak` (l'espace virtuel). Si `VmData` dépasse 2 Go pour cette
charge, consigner le chiffre dans le rapport de tâche et relever le défaut `CORE_ETL_RUN_MEMORY_MB` de la
tâche 5 en conséquence. Ne jamais passer à `RLIMIT_AS`.

- [ ] **Step 1 : écrire les cibles de test (module importable par un enfant `spawn`)**

`core/tests/pipeline_isolation_targets.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Cibles de `app.pipelines.isolation.run_in_subprocess` pour les tests : fonctions de
module, importables par un enfant `spawn` (une lambda ou une fonction locale ne se
sérialise pas). Aucune fixture pytest ici."""

import os
import signal
import time
from pathlib import Path


def noop() -> None:
    return None


def boom() -> None:
    raise RuntimeError("échec volontaire")


def write_pid_then_block(pid_file: str) -> None:
    """Nœud « bloqué » : ignore SIGTERM (seul SIGKILL l'arrête) puis dort."""
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    Path(pid_file).write_text(str(os.getpid()))
    time.sleep(3600)


def hog_memory() -> None:
    blocks = []
    while True:
        blocks.append(bytearray(32 * 1024 * 1024))


def sleep_then_mark(marker: str, seconds: float) -> None:
    time.sleep(seconds)
    Path(marker).write_text("done")


def sigkill_self() -> None:
    os.kill(os.getpid(), signal.SIGKILL)
```

- [ ] **Step 2 : écrire le test qui échoue**

`core/tests/test_pipeline_isolation.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""AUD-029/DATA-05 : un run de pipeline vit dans un sous-processus jetable — tué net à
l'échéance, borné en mémoire, sans entraîner ses voisins."""

import os
import threading
import time

import pytest

from app.pipelines import isolation
from tests import pipeline_isolation_targets as targets


def test_child_success_is_ok():
    out = isolation.run_in_subprocess(targets.noop, (), timeout_s=60)
    assert (out.reason, out.exitcode) == ("ok", 0)


def test_child_exception_is_error():
    out = isolation.run_in_subprocess(targets.boom, (), timeout_s=60)
    assert out.reason == "error"
    assert out.exitcode == 1


def test_blocked_child_is_killed_within_timeout_plus_30s(tmp_path):
    pid_file = tmp_path / "pid"
    started = time.monotonic()
    out = isolation.run_in_subprocess(
        targets.write_pid_then_block, (str(pid_file),), timeout_s=2, poll_s=0.2
    )
    assert out.reason == "timeout"
    assert time.monotonic() - started < 2 + 30
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid_file.read_text()), 0)


def test_memory_hog_fails_alone_while_a_sibling_run_succeeds(tmp_path):
    marker = tmp_path / "sibling"
    results: dict[str, isolation.Outcome] = {}

    def run(name, target, args):
        results[name] = isolation.run_in_subprocess(target, args, timeout_s=60, memory_mb=256)

    threads = [
        threading.Thread(target=run, args=("hog", targets.hog_memory, ())),
        threading.Thread(target=run, args=("sibling", targets.sleep_then_mark, (str(marker), 2.0))),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results["hog"].reason == "memory"
    assert results["hog"].exitcode == isolation.EXIT_OUT_OF_MEMORY
    assert results["sibling"].reason == "ok"
    assert marker.read_text() == "done"


def test_sigkilled_child_is_reported_as_memory():
    """SIGKILL hors échéance = OOM-killer du noyau (oom_score_adj=1000 désigne l'enfant)."""
    out = isolation.run_in_subprocess(targets.sigkill_self, (), timeout_s=60)
    assert out.reason == "memory"


def test_abort_kills_a_child_that_does_not_stop_within_grace(tmp_path):
    out = isolation.run_in_subprocess(
        targets.write_pid_then_block,
        (str(tmp_path / "pid"),),
        timeout_s=60,
        should_abort=lambda: True,
        abort_grace_s=1,
        poll_s=0.2,
    )
    assert out.reason == "aborted"
    assert out.elapsed_s < 15


def test_settings_defaults(monkeypatch):
    for var in ("CORE_ETL_RUN_ISOLATION", "CORE_ETL_RUN_MEMORY_MB", "CORE_ETL_KILL_GRACE_S"):
        monkeypatch.delenv(var, raising=False)
    assert isolation.isolation_mode() == "subprocess"
    assert isolation.run_memory_mb() == 0
    assert isolation.kill_grace_s() == 30.0
```

- [ ] **Step 3 : lancer, constater l'échec**

Run : `cd core && uv run pytest tests/test_pipeline_isolation.py -q --basetemp=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/pt-etl`
Attendu : FAIL, `ImportError: cannot import name 'isolation'`.

- [ ] **Step 4 : implémenter**

`core/app/pipelines/isolation.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""AUD-029/DATA-05 : un run de pipeline dans un sous-processus jetable.

`_RunGuard` (runtime.py) n'interrompt que DuckDB : un code Python bloqué (GEOS, GDAL,
boucle httpCall) ou un DataFrame pandas hors `memory_limit` tenait tout le worker. Ici
le parent ne fait que surveiller : échéance dépassée ou annulation non suivie dans le
délai de grâce → SIGKILL ; plafond `RLIMIT_DATA` (pas `RLIMIT_AS`, qui compterait les
réservations virtuelles de DuckDB) ; `oom_score_adj=1000` pour que l'OOM-killer du
noyau choisisse l'enfant et jamais le worker ; `PR_SET_PDEATHSIG` pour qu'un enfant ne
survive pas à son parent. Mode `spawn` : jamais de fork d'un process multi-thread
(pool psycopg, threads procrastinate)."""

import ctypes
import multiprocessing
import os
import resource
import signal
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

EXIT_OUT_OF_MEMORY = 86
_PR_SET_PDEATHSIG = 1

Reason = Literal["ok", "error", "timeout", "memory", "aborted"]


@dataclass(frozen=True)
class Outcome:
    reason: Reason
    exitcode: int | None
    elapsed_s: float


def isolation_mode() -> str:
    return (os.environ.get("CORE_ETL_RUN_ISOLATION") or "subprocess").strip().lower()


def run_memory_mb() -> int:
    return int(os.environ.get("CORE_ETL_RUN_MEMORY_MB") or 0)


def kill_grace_s() -> float:
    return float(os.environ.get("CORE_ETL_KILL_GRACE_S") or 30)


def _die_with_parent() -> None:
    # ponytail: Linux seul (prctl) ; ailleurs l'enfant orphelin finit par l'échéance.
    try:
        ctypes.CDLL("libc.so.6", use_errno=True).prctl(_PR_SET_PDEATHSIG, signal.SIGKILL)
    except OSError:
        pass


def _prefer_oom_kill() -> None:
    try:
        with open("/proc/self/oom_score_adj", "w") as f:
            f.write("1000")
    except OSError:
        pass


def _child_main(target: Callable[..., None], args: tuple, memory_mb: int) -> None:
    _die_with_parent()
    _prefer_oom_kill()
    if memory_mb > 0:
        limit = memory_mb * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_DATA, (limit, limit))
    try:
        target(*args)
    except MemoryError:
        os._exit(EXIT_OUT_OF_MEMORY)


def _safe(probe: Callable[[], bool]) -> bool:
    try:
        return bool(probe())
    except Exception:  # noqa: BLE001 — sonde en panne : l'échéance tient
        return False


def run_in_subprocess(
    target: Callable[..., None],
    args: tuple,
    *,
    timeout_s: float,
    memory_mb: int = 0,
    should_abort: Callable[[], bool] | None = None,
    abort_grace_s: float = 30.0,
    poll_s: float = 1.0,
) -> Outcome:
    proc = multiprocessing.get_context("spawn").Process(
        target=_child_main, args=(target, args, memory_mb)
    )
    started = time.monotonic()
    proc.start()
    abort_since: float | None = None
    killed: Reason | None = None
    while True:
        proc.join(poll_s)
        if proc.exitcode is not None:
            break
        now = time.monotonic()
        if now - started >= timeout_s:
            killed = "timeout"
            break
        if should_abort is not None and _safe(should_abort):
            abort_since = abort_since if abort_since is not None else now
            if now - abort_since >= abort_grace_s:
                killed = "aborted"
                break
    if killed is not None:
        proc.kill()
        proc.join()
        return Outcome(killed, proc.exitcode, time.monotonic() - started)
    code = proc.exitcode
    if code == 0:
        reason: Reason = "ok"
    elif code in (EXIT_OUT_OF_MEMORY, -signal.SIGKILL):
        reason = "memory"
    else:
        reason = "error"
    return Outcome(reason, code, time.monotonic() - started)
```

- [ ] **Step 5 : lancer, constater le succès**

Run : même commande qu'au Step 3. Attendu : `7 passed`.

- [ ] **Step 6 : falsification**

Dans `run_in_subprocess`, remplacer temporairement `proc.kill()` par `proc.terminate()`.
`test_blocked_child_is_killed_within_timeout_plus_30s` doit alors échouer : l'enfant ignore SIGTERM,
donc `proc.join()` bloque. Lancer avec `timeout 120` devant pytest. Retirer la modification et
relancer : le test repasse au vert.

- [ ] **Step 7 : qualité + commit**

```bash
cd core && uv run ruff check app/pipelines/isolation.py tests/test_pipeline_isolation.py tests/pipeline_isolation_targets.py \
  && uv run ruff format app/pipelines/isolation.py tests/test_pipeline_isolation.py tests/pipeline_isolation_targets.py
git add core/app/pipelines/isolation.py core/tests/test_pipeline_isolation.py core/tests/pipeline_isolation_targets.py
git commit -m "feat(core): sous-processus jetable borné pour les runs de pipeline (AUD-029)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2 : `run_pipeline_task` superviseur d'un run isolé

**Constats :** DATA-05 / AUD-029 (un sous-processus par run, timeout dur, OOM isolé).

**Décision de découpe :** un sous-processus **par run**, pas par nœud `execute`. Le run écrit ses
données dans la transaction SQLAlchemy de `run_pipeline` (`jobs.py:417-465`), tient sa connexion DuckDB,
ses vues temporaires et ses points de reprise. Isoler nœud par nœud imposerait de faire passer chaque vue
intermédiaire entre deux processus (`exchange.py` n'est consommé par aucun moteur) et de couper la
transaction. Au niveau du run, l'unité de travail, la transaction et l'unité tuée coïncident.

**Files :**
- Modify : `core/app/pipelines/jobs.py:336-512` (le corps actuel de `run_pipeline_task` devient `_run_pipeline_body` ; ajout du superviseur, de `_run_pipeline_child`, `_close_unfinished_run`, branche `except MemoryError`)
- Modify : `core/app/pipelines/jobs.py:1-7` (docstring : « worker dédié `etl-worker` »)
- Modify : `core/tests/conftest.py` (après la ligne `CORE_PUBLIC_SUBMIT_POW_DISABLED`)
- Modify : `core/tests/pipeline_isolation_targets.py` (cibles de bout en bout)
- Test : `core/tests/test_pipeline_jobs_isolation.py`

**Interfaces :**
- Consomme : `isolation.run_in_subprocess`, `isolation.Outcome`, `isolation.isolation_mode`, `isolation.run_memory_mb`, `isolation.kill_grace_s` (tâche 1) ; `app.pipelines.runtime._run_timeout_s() -> float` (existant) ; `app.jobs.open_sync_defer()` (existant).
- Produit : `_run_pipeline_body(run_id: str, tenant_id: str) -> None` (corps inchangé + `except MemoryError`) ; `_run_pipeline_child(run_id: str, tenant_id: str) -> None` (point d'entrée de l'enfant) ; `_close_unfinished_run(factory, tracker: RunTracker, *, run_id: str, tenant_id: str, outcome: isolation.Outcome) -> None`. Messages d'erreur (préfixes stables, utilisés par les tests et la tâche 3) :
  - `"durée maximale du run dépassée"` (timeout) ; `"mémoire du run épuisée"` (memory) ; `"processus du run terminé anormalement"` (error).

- [ ] **Step 1 : défaut « inline » pour la suite existante**

Les ~30 tests de `test_pipeline_jobs.py` et voisins monkeypatchent `runtime`/`jobs` dans le processus
du test. Un enfant `spawn` ne voit pas ces patches. Dans `core/tests/conftest.py`, après la ligne
`os.environ.setdefault("CORE_PUBLIC_SUBMIT_POW_DISABLED", "1")`, ajouter :

```python
# AUD-029 : la suite exerce le corps du run en processus (monkeypatch) ; l'isolation réelle
# est testée explicitement (tests/test_pipeline_isolation.py, test_pipeline_jobs_isolation.py).
os.environ.setdefault("CORE_ETL_RUN_ISOLATION", "inline")
```

- [ ] **Step 2 : cibles de bout en bout**

Ajouter à `core/tests/pipeline_isolation_targets.py` :

```python
def blocking_pipeline_child(run_id: str, tenant_id: str) -> None:
    """Enfant réel dont `run_pipeline` reste bloqué hors DuckDB (GEOS/GDAL simulé)."""
    from app.pipelines import jobs

    jobs.run_pipeline = lambda *a, **k: time.sleep(3600)
    jobs._run_pipeline_child(run_id, tenant_id)


def hungry_pipeline_child(run_id: str, tenant_id: str) -> None:
    """Enfant réel dont `run_pipeline` alloue sans fin (pandas hors memory_limit simulé)."""
    from app.pipelines import jobs

    def hog(*a, **k):
        blocks = []
        while True:
            blocks.append(bytearray(64 * 1024 * 1024))

    jobs.run_pipeline = hog
    jobs._run_pipeline_child(run_id, tenant_id)
```

- [ ] **Step 3 : écrire les tests qui échouent**

`core/tests/test_pipeline_jobs_isolation.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""AUD-029 : run_pipeline_task supervise un enfant jetable ; le superviseur clôt
un run que l'enfant n'a pas pu clore (tué, OOM, crash) — jamais de zombie."""

import time

import pytest
from procrastinate import testing
from shapely.geometry import Point
from sqlalchemy import select, text

from app.collections.ddl import apply_collection_ddl
from app.configs import repository as configs_repo
from app.configs.schemas import BuilderConfig
from app.db import Base, make_session_factory
from app.items import repository as items_repo  # noqa: F401 -- enregistre Item sur Base.metadata
from app.notifications.models import Notification
from app.pipelines import isolation
from app.pipelines import jobs as pipeline_jobs
from app.pipelines import repository as pipelines_repo
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user
from tests import pipeline_isolation_targets as targets
from tests.test_pipeline_jobs import _write_partition

pytestmark = pytest.mark.postgis

PAYLOAD = {
    "nodes": [
        {"id": "r1", "kind": "reader", "op": "reader.collection", "params": {"collectionId": "villes"}},
        {"id": "w1", "kind": "writer", "op": "writer.collection", "params": {"collectionId": "villes_propres"}},
    ],
    "edges": [{"id": "e1", "from": "r1", "to": "w1"}],
}


@pytest.fixture()
def real_env(pg_engine, monkeypatch, tmp_path):
    """Aucun monkeypatch du runtime : l'enfant `spawn` relit tout en base (config,
    collection, propriétaire) comme en production."""
    Base.metadata.create_all(pg_engine)
    Session = make_session_factory(pg_engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s, tenant_id=tenant.id, oidc_sub="a", username="alice", email=None,
            first_name="", last_name="",
        )
        s.execute(
            text(
                "INSERT INTO items (id, tenant_id, owner_id, resource_type, title, abstract, "
                "is_published, is_public, keywords, created_at, updated_at) "
                "VALUES ('item-1', :t, :o, 'pipeline', 'P', '', false, false, '[]', now(), now())"
            ),
            {"t": tenant.id, "o": user.id},
        )
        for table in ("villes", "villes_propres"):
            s.execute(
                text(
                    "INSERT INTO collections (id, tenant_id, owner_id, table_name, title, "
                    "description, pk_column, geometry_column, is_public, editable, created_at, "
                    "updated_at) VALUES (:id, :t, :o, :id, 'V', '', 'id', 'geometry', false, true, "
                    "now(), now())"
                ),
                {"id": table, "t": tenant.id, "o": user.id},
            )
            s.execute(
                text(
                    f"CREATE TABLE {table} (id SERIAL PRIMARY KEY, tenant_id VARCHAR, "
                    "region VARCHAR, pop INTEGER, geometry geometry(Point, 4326))"
                )
            )
            apply_collection_ddl(s, table)
        configs_repo.create_config(
            s,
            BuilderConfig.model_validate({"kind": "pipeline", "pipeline": PAYLOAD}),
            "item-1",
            tenant_id=tenant.id,
        )
        s.commit()
    _write_partition(
        tmp_path,
        tenant_id=tenant.id,
        rows=[{"id": 1, "region": "Nord", "pop": 10, "_op": "insert", "_lsn": 1, "_ts": 1.0,
               "geometry": Point(1.0, 45.0)}],
    )
    monkeypatch.setenv("DATABASE_URL", pg_engine.url.render_as_string(hide_password=False))
    monkeypatch.setenv("S3_ENDPOINT_URL", "http://localhost:9000")
    monkeypatch.setenv("S3_ACCESS_KEY", "x")
    monkeypatch.setenv("S3_SECRET_KEY", "y")
    monkeypatch.setenv("S3_CDC_BUCKET_BASE_URI", str(tmp_path))
    monkeypatch.setenv("CORE_PIPELINE_CHECKPOINT_DIR", str(tmp_path / "ckpt"))
    monkeypatch.setenv("CORE_ETL_RUN_ISOLATION", "subprocess")
    monkeypatch.setenv("CORE_ETL_RUN_MEMORY_MB", "0")
    with pipeline_jobs.app.replace_connector(testing.InMemoryConnector()) as app:
        yield app, Session, tenant
    with pg_engine.begin() as conn:
        conn.execute(
            text(
                "DROP TABLE IF EXISTS villes, villes_propres; "
                "TRUNCATE pipeline_runs, items, configs, config_revisions, collections, "
                "notifications, audit_log, users, tenants CASCADE"
            )
        )


def _new_run(Session, tenant):
    with Session() as s:
        run = pipelines_repo.create_run(s, tenant_id=tenant.id, pipeline_item_id="item-1")
        s.commit()
        return run.id


def _run(Session, tenant, run_id):
    with Session() as s:
        return pipelines_repo.get_run(s, tenant_id=tenant.id, run_id=run_id)


def test_isolated_run_succeeds_end_to_end(real_env):
    app, Session, tenant = real_env
    run_id = _new_run(Session, tenant)
    pipeline_jobs.run_pipeline_task.defer(run_id=run_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["etl"])
    assert _run(Session, tenant, run_id).status == "succeeded"
    with Session() as s:
        assert s.execute(text("SELECT count(*) FROM villes_propres")).scalar() == 1


def test_blocked_node_is_killed_within_timeout_plus_30s(real_env, monkeypatch):
    app, Session, tenant = real_env
    monkeypatch.setenv("CORE_PIPELINES_RUN_TIMEOUT_S", "2")
    monkeypatch.setenv("CORE_ETL_KILL_GRACE_S", "1")
    monkeypatch.setattr(pipeline_jobs, "_run_pipeline_child", targets.blocking_pipeline_child)
    run_id = _new_run(Session, tenant)
    pipeline_jobs.run_pipeline_task.defer(run_id=run_id, tenant_id=tenant.id)
    started = time.monotonic()
    app.run_worker(wait=False, queues=["etl"])
    assert time.monotonic() - started < 2 + 30
    run = _run(Session, tenant, run_id)
    assert run.status == "failed"
    assert run.error.startswith("durée maximale du run dépassée")
    with Session() as s:
        notif = s.execute(select(Notification)).scalars().one()
        assert notif.status == "failure"


def test_out_of_memory_fails_only_its_run(real_env, monkeypatch):
    app, Session, tenant = real_env
    monkeypatch.setenv("CORE_ETL_RUN_MEMORY_MB", "1024")
    original = pipeline_jobs._run_pipeline_child
    monkeypatch.setattr(pipeline_jobs, "_run_pipeline_child", targets.hungry_pipeline_child)
    run_id = _new_run(Session, tenant)
    pipeline_jobs.run_pipeline_task.defer(run_id=run_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["etl"])
    run = _run(Session, tenant, run_id)
    assert run.status == "failed"
    assert run.error.startswith("mémoire du run épuisée")
    # le worker (ce process) a survécu et exécute encore un run sain
    monkeypatch.setattr(pipeline_jobs, "_run_pipeline_child", original)
    healthy = _new_run(Session, tenant)
    pipeline_jobs.run_pipeline_task.defer(run_id=healthy, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["etl"])
    assert _run(Session, tenant, healthy).status == "succeeded"


@pytest.mark.parametrize(
    ("outcome", "status", "prefix"),
    [
        (isolation.Outcome("timeout", -9, 5.0), "failed", "durée maximale du run dépassée"),
        (isolation.Outcome("memory", -9, 5.0), "failed", "mémoire du run épuisée"),
        (isolation.Outcome("error", 1, 5.0), "failed", "processus du run terminé anormalement"),
        (isolation.Outcome("aborted", -9, 5.0), "cancelled", None),
    ],
)
def test_supervisor_closes_a_run_the_child_left_active(real_env, monkeypatch, outcome, status, prefix):
    app, Session, tenant = real_env
    monkeypatch.setattr(isolation, "run_in_subprocess", lambda *a, **k: outcome)
    run_id = _new_run(Session, tenant)
    with Session() as s:
        pipelines_repo.mark_running(s, run_id=run_id)
        s.commit()
    pipeline_jobs.run_pipeline_task.defer(run_id=run_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["etl"])
    run = _run(Session, tenant, run_id)
    assert run.status == status
    if prefix:
        assert run.error.startswith(prefix)


def test_supervisor_never_overwrites_a_final_status(real_env, monkeypatch):
    app, Session, tenant = real_env
    monkeypatch.setattr(isolation, "run_in_subprocess", lambda *a, **k: isolation.Outcome("error", 1, 1.0))
    run_id = _new_run(Session, tenant)
    with Session() as s:
        pipelines_repo.mark_running(s, run_id=run_id)
        pipelines_repo.mark_succeeded(s, run_id=run_id, node_stats={})
        s.commit()
    pipeline_jobs.run_pipeline_task.defer(run_id=run_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["etl"])
    assert _run(Session, tenant, run_id).status == "succeeded"
```


- [ ] **Step 4 : lancer, constater l'échec**

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_etl uv run pytest tests/test_pipeline_jobs_isolation.py -q --basetemp=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/pt-etl`
Attendu : FAIL (`AttributeError: module 'app.pipelines.jobs' has no attribute '_run_pipeline_child'`).
Si tout est `skipped`, `CORE_TEST_DATABASE_URL` ne pointe pas une base PostGIS (piège SP-43) : corriger
avant de continuer.

- [ ] **Step 5 : implémenter dans `jobs.py`**

1. Imports en tête : `from app.pipelines import isolation` et
   `from app.pipelines.runtime import NodeStat, PipelineRuntimeError, _run_timeout_s, access_facts, run_pipeline`
   (ajout de `_run_timeout_s` à l'import existant).
2. Renommer la fonction décorée actuelle `run_pipeline_task(run_id, tenant_id)` en
   `def _run_pipeline_body(run_id: str, tenant_id: str) -> None:` (sans décorateur), corps **inchangé**,
   puis insérer **avant** la clause `except Exception as exc:` finale :

```python
    except MemoryError:
        # AUD-029 : plafond CORE_ETL_RUN_MEMORY_MB atteint hors DuckDB (pandas, Shapely) ;
        # la pile déroulée a libéré les gros objets, l'écriture du statut passe.
        msg = f"mémoire du run épuisée (limite {isolation.run_memory_mb()} Mo)"
        tracker.mark_failed(msg)
        _flag_resumable(factory, run_id, root_id, tenant_id)
        if item_id is not None:
            _notify(factory, tenant_id=tenant_id, item_id=item_id, status="failure", error=msg)
```

3. Ajouter, à la place de l'ancienne définition décorée :

```python
@app.task(queue="etl")
def run_pipeline_task(run_id: str, tenant_id: str) -> None:
    """AUD-029 : superviseur. Le run s'exécute dans un sous-processus jetable
    (app.pipelines.isolation) : échéance dure (CORE_PIPELINES_RUN_TIMEOUT_S +
    CORE_ETL_KILL_GRACE_S), plafond mémoire (CORE_ETL_RUN_MEMORY_MB), annulation
    forcée si l'enfant ne s'arrête pas dans le délai de grâce. Un enfant tué ou mort
    sans statut final est clos ici — jamais de run zombie."""
    if isolation.isolation_mode() == "inline":
        _run_pipeline_body(run_id, tenant_id)
        return
    factory = _session_factory()
    tracker = PostgresRunTracker(factory, run_id=run_id, tenant_id=tenant_id)
    outcome = isolation.run_in_subprocess(
        _run_pipeline_child,
        (run_id, tenant_id),
        timeout_s=_run_timeout_s() + isolation.kill_grace_s(),
        memory_mb=isolation.run_memory_mb(),
        should_abort=tracker.is_cancel_requested,
        abort_grace_s=isolation.kill_grace_s(),
    )
    if outcome.reason != "ok":
        logger.warning("pipeline run %s : sous-processus %s (code %s)", run_id, outcome.reason, outcome.exitcode)
        _close_unfinished_run(factory, tracker, run_id=run_id, tenant_id=tenant_id, outcome=outcome)


def _run_pipeline_child(run_id: str, tenant_id: str) -> None:
    """Point d'entrée de l'enfant `spawn` : ouvre le connecteur procrastinate (les
    reprises `_schedule_retry` y défèrent) puis exécute le corps du run."""
    from app.jobs import open_sync_defer

    with open_sync_defer():
        _run_pipeline_body(run_id, tenant_id)


_STILL_ACTIVE = ("pending", "queued", "running", "cancel_requested")


def _kill_message(outcome: isolation.Outcome) -> str:
    if outcome.reason == "timeout":
        return f"durée maximale du run dépassée ({_run_timeout_s():.0f} s) : processus du run arrêté"
    if outcome.reason == "memory":
        limit = isolation.run_memory_mb()
        bound = f"limite {limit} Mo" if limit else "processus tué par le système"
        return f"mémoire du run épuisée ({bound}) : processus du run arrêté"
    return f"processus du run terminé anormalement (code {outcome.exitcode})"


def _close_unfinished_run(
    factory, tracker: RunTracker, *, run_id: str, tenant_id: str, outcome: isolation.Outcome
) -> None:
    with request_scoped_session(factory) as session:
        run = pipelines_repo.get_run(session, tenant_id=tenant_id, run_id=run_id)
        if run is None or run.status not in _STILL_ACTIVE:
            return  # l'enfant a écrit un statut final (ou planifié une reprise) avant de mourir
        item_id = run.pipeline_item_id
        root_id = run.resume_of or run.id
    if outcome.reason == "aborted":
        tracker.mark_cancelled()
        return
    error = _kill_message(outcome)
    tracker.mark_failed(error)
    _flag_resumable(factory, run_id, root_id, tenant_id)
    _notify(factory, tenant_id=tenant_id, item_id=item_id, status="failure", error=error)
```

4. Docstring du module (lignes 1-7) : remplacer « Tourne dans le worker partagé (docker-compose.yml,
   queue dédiée "etl" …) » par « Tourne dans le worker dédié `etl-worker` (file `etl`), un sous-processus
   jetable par run (AUD-029, app.pipelines.isolation) ».

- [ ] **Step 6 : lancer, constater le succès + non-régression du mode inline**

```bash
cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_etl uv run pytest \
  tests/test_pipeline_jobs_isolation.py tests/test_pipeline_jobs.py tests/test_pipeline_run_params_job.py \
  tests/test_pipeline_heartbeat.py tests/test_pipeline_defer_failure.py -q \
  --basetemp=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/pt-etl
```

Attendu : tout vert. Si `test_isolated_run_succeeds_end_to_end` échoue sur la résolution de la collection
`villes`, comparer `real_env` au montage de
`tests/test_pipeline_runtime.py::test_run_pipeline_writes_into_target_collection` (ligne 713), qui écrit
dans une collection réelle sans monkeypatch d'introspection, puis aligner la fixture. Ne jamais
monkeypatcher le runtime : l'enfant ne verrait pas le patch.

- [ ] **Step 7 : falsification**

Dans `_close_unfinished_run`, remplacer temporairement `if outcome.reason == "aborted":` par
`if outcome.reason in ("aborted", "timeout"):`. Le cas paramétré `timeout` doit échouer (statut
`cancelled` au lieu de `failed`). Retirer la modification, puis relancer.

- [ ] **Step 8 : qualité + commit**

```bash
cd core && uv run ruff check app/pipelines/jobs.py tests/conftest.py tests/test_pipeline_jobs_isolation.py tests/pipeline_isolation_targets.py \
  && uv run ruff format app/pipelines/jobs.py tests/conftest.py tests/test_pipeline_jobs_isolation.py tests/pipeline_isolation_targets.py
git add core/app/pipelines/jobs.py core/tests/conftest.py core/tests/test_pipeline_jobs_isolation.py core/tests/pipeline_isolation_targets.py
git commit -m "feat(core): run de pipeline supervisé dans un sous-processus jetable (AUD-029)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3 : annulation forcée, reprise et retry après un processus tué

**Constats :** DATA-05 / AUD-029 (compatibilité retry/reprise par nœud, demandée par la mission).

Comportement retenu, documenté dans le docstring de `_close_unfinished_run` :
- **timeout** : échec définitif, **sans retry automatique**. C'est la sémantique existante de
  `PipelineTerminatedError` (`jobs.py:470-474`).
- **memory/error** : échec **sans retry automatique**, parce qu'un OOM rejoué sur la même entrée se
  reproduit. Le drapeau `resumable` est posé si des points de reprise existent : « Reprendre » relance
  depuis les nœuds déjà terminés.
- **aborted** (annulation demandée, enfant bloqué) : `cancelled`.

**Files :**
- Modify : `core/app/pipelines/jobs.py` (docstring de `_close_unfinished_run` seulement, si le code de la tâche 2 couvre déjà les cas ; sinon le correctif minimal que révèlent les tests)
- Modify : `core/tests/pipeline_isolation_targets.py`
- Test : `core/tests/test_pipeline_jobs_isolation.py` (ajouts)

**Interfaces :**
- Consomme : `real_env`, `_new_run`, `_run` (tâche 2) ; `pipelines_repo.request_cancel(session, run) -> str` (existant, `repository.py:245`) ; `checkpoints._run_dir(tenant_id, root_run_id) -> str` (existant).
- Produit : cible `checkpoint_then_block(run_id: str, tenant_id: str) -> None`.

- [ ] **Step 1 : cible « point de reprise puis blocage »**

Ajouter à `core/tests/pipeline_isolation_targets.py` :

```python
def checkpoint_then_block(run_id: str, tenant_id: str) -> None:
    """Enfant réel : un nœud terminé a laissé son point de reprise (manifest), le
    suivant reste bloqué hors DuckDB."""
    from app.pipelines import checkpoints, jobs

    def run_then_block(*a, **k):
        run_dir = checkpoints._run_dir(tenant_id, run_id)
        os.makedirs(run_dir, exist_ok=True)
        Path(run_dir, "manifest.json").write_text("{}")
        time.sleep(3600)

    jobs.run_pipeline = run_then_block
    jobs._run_pipeline_child(run_id, tenant_id)
```

- [ ] **Step 2 : écrire les tests qui échouent ou qui prouvent**

Ajouter à `core/tests/test_pipeline_jobs_isolation.py` :

```python
import threading

from app.configs.schemas import PipelinePayload


def _set_retry(Session, tenant, max_retries: int):
    with Session() as s:
        cfg = configs_repo.get_config_by_item(s, "item-1")
        data = cfg.config.model_dump(by_alias=True)
        data["pipeline"]["retry"] = {"max": max_retries, "backoff": "fixed", "delaySeconds": 1}
        configs_repo.update_config(s, cfg.id, BuilderConfig.model_validate(data))
        s.commit()


def test_cancel_of_a_blocked_run_kills_it_after_grace(real_env, monkeypatch):
    app, Session, tenant = real_env
    monkeypatch.setenv("CORE_ETL_KILL_GRACE_S", "1")
    monkeypatch.setattr(pipeline_jobs, "_run_pipeline_child", targets.blocking_pipeline_child)
    run_id = _new_run(Session, tenant)

    def cancel_once_running():
        for _ in range(100):
            time.sleep(0.3)
            with Session() as s:
                run = pipelines_repo.get_run(s, tenant_id=tenant.id, run_id=run_id)
                if run.status == "running":
                    pipelines_repo.request_cancel(s, run)
                    s.commit()
                    return

    canceller = threading.Thread(target=cancel_once_running)
    canceller.start()
    pipeline_jobs.run_pipeline_task.defer(run_id=run_id, tenant_id=tenant.id)
    started = time.monotonic()
    app.run_worker(wait=False, queues=["etl"])
    canceller.join()
    assert _run(Session, tenant, run_id).status == "cancelled"
    assert time.monotonic() - started < 60


def test_killed_run_with_checkpoints_is_resumable_and_never_auto_retried(real_env, monkeypatch):
    app, Session, tenant = real_env
    _set_retry(Session, tenant, max_retries=2)
    monkeypatch.setenv("CORE_PIPELINES_RUN_TIMEOUT_S", "2")
    monkeypatch.setenv("CORE_ETL_KILL_GRACE_S", "1")
    monkeypatch.setattr(pipeline_jobs, "_run_pipeline_child", targets.checkpoint_then_block)
    run_id = _new_run(Session, tenant)
    pipeline_jobs.run_pipeline_task.defer(run_id=run_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["etl"])
    run = _run(Session, tenant, run_id)
    assert run.status == "failed"  # jamais "retrying" après un processus tué
    assert run.resumable is True
```

Vérifier la signature réelle de `configs_repo.update_config` (`repository.py:265`) avant de lancer.
Si elle exige un `expected_version` ou un `If-Match` (REV-383), le passer : c'est le piège n°3 sur les
signatures.

- [ ] **Step 3 : lancer**

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_etl uv run pytest tests/test_pipeline_jobs_isolation.py -q --basetemp=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/pt-etl`
Attendu : vert si la tâche 2 couvre déjà les cas (le code de `_close_unfinished_run` appelle
`_flag_resumable` et jamais `_schedule_retry`). Dans ce cas, appliquer d'abord la falsification du Step 4
pour prouver que les tests mordent. Si un test est rouge, corriger dans `_close_unfinished_run` sans
toucher au corps du run.

- [ ] **Step 4 : falsification**

Ajouter temporairement dans `_close_unfinished_run`, avant `tracker.mark_failed(error)` :
`if _schedule_retry(factory, run_id=run_id, tenant_id=tenant_id, policy=PipelineRetryPolicy(max=2), attempt=1, error=error): return`.
`test_killed_run_with_checkpoints_is_resumable_and_never_auto_retried` doit échouer (statut `retrying`).
Retirer la ligne.

- [ ] **Step 5 : docstring + commit**

Compléter le docstring de `_close_unfinished_run` avec les trois règles listées en tête de tâche, puis :

```bash
cd core && uv run ruff check app/pipelines/jobs.py tests/test_pipeline_jobs_isolation.py tests/pipeline_isolation_targets.py \
  && uv run ruff format app/pipelines/jobs.py tests/test_pipeline_jobs_isolation.py tests/pipeline_isolation_targets.py
git add core/app/pipelines/jobs.py core/tests/test_pipeline_jobs_isolation.py core/tests/pipeline_isolation_targets.py
git commit -m "test(core): annulation forcée et reprise d'un run de pipeline tué (AUD-029)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4 : file `maintenance` pour les tâches périodiques

**Constats :** DATA-05, préalable : il faut que la file `etl` ne porte plus que les runs de pipeline.

`queue="etl"` est aujourd'hui partagée par 18 tâches (`grep -rn 'queue="etl"' core/app`), dont 16 n'ont
rien à voir avec les pipelines : compliance ×8, alertes ×2, rapports, qualité ×2, CSP, reprise des jobs,
webhooks ×2. On les passe sur `maintenance`. Restent sur `etl` : `run_pipeline_task` et
`run_pipeline_sweep_task`.

État intermédiaire de cette tâche : `worker` consomme `maintenance` **et** `etl`. La tâche 5 retire `etl`.

**Files :**
- Modify : `core/app/webhooks/jobs.py:23,34` ; `core/app/compliance/jobs.py:2,45,71,87,98,109,122,140,156` ; `core/app/alerts/jobs.py:369,629` ; `core/app/reports/jobs.py:489` ; `core/app/quality/jobs.py:23,61` ; `core/app/security/jobs.py:6,31` ; `core/app/jobs/recovery.py:49`
- Modify : `core/tests/test_alert_jobs.py` (11 × `queues=["etl"]` → `queues=["maintenance"]`)
- Modify : `docker-compose.yml:605` (`-q` du worker : ajouter `maintenance`)
- Modify : `deploy/helm/geostudio/values.yaml:168` (`worker.queues` : ajouter `maintenance`)
- Test : `core/tests/test_deployability.py` (nouvelle règle)

**Interfaces :**
- Produit : file procrastinate `maintenance` ; invariant « `queue="etl"` ⇔ module `app.pipelines.jobs` ».

- [ ] **Step 1 : écrire la règle qui échoue**

Ajouter à `core/tests/test_deployability.py`, après `test_every_declared_queue_is_consumed_by_a_deployed_worker` :

```python
def test_etl_queue_carries_only_pipeline_runs():
    """AUD-029 : la file `etl` est consommée par le seul `etl-worker` (runs isolés,
    mémoire bornée) ; une tâche de maintenance qui s'y glisse partagerait son budget."""
    offenders = [
        f"{module.relative_to(CORE_APP)}:{name}"
        for module, name, kw in _task_decorators()
        if kw.get("queue") == "etl" and module != CORE_APP / "pipelines/jobs.py"
    ]
    assert not offenders, offenders
```

- [ ] **Step 2 : lancer, constater l'échec**

Run : `cd core && uv run pytest tests/test_deployability.py -q -k "etl_queue_carries_only or every_declared_queue" --basetemp=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/pt-etl`
Attendu : FAIL listant 16 tâches.

- [ ] **Step 3 : implémenter**

```bash
cd core && for f in app/webhooks/jobs.py app/compliance/jobs.py app/alerts/jobs.py app/reports/jobs.py \
  app/quality/jobs.py app/security/jobs.py app/jobs/recovery.py; do
  sed -i 's/@app.task(queue="etl"/@app.task(queue="maintenance"/' "$f"; done
sed -i 's/queues=\["etl"\]/queues=["maintenance"]/' tests/test_alert_jobs.py
grep -rn 'queue="etl"' app   # attendu : pipelines/jobs.py:… ×2 seulement
```

Corriger les deux docstrings qui citent la file : `compliance/jobs.py:2` (« Queue "etl" » → « Queue
"maintenance" ») et `security/jobs.py:6` (`("etl")` → `("maintenance")`). Dans `docker-compose.yml:605`,
la liste `-q` devient
`ingestion,search,cdc,etl,maintenance,tileset3d,terrain3d,raster,appexport,harvest,dataexport`, toujours
sur la **même ligne** (j05b-006). Dans le Helm,
`queues: [ingestion, search, cdc, etl, maintenance, tileset3d, terrain3d, raster, appexport, harvest, dataexport]`.

- [ ] **Step 4 : lancer, constater le succès**

```bash
cd core && uv run pytest tests/test_deployability.py -q --basetemp=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/pt-etl
cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_etl uv run pytest tests/test_alert_jobs.py tests/test_jobs_recovery.py -q --basetemp=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/pt-etl
```

Attendu : vert. `test_jobs_recovery.py:69` utilise `queue="etl"` pour un job `run_pipeline_task` : c'est
correct, ne pas le changer.

- [ ] **Step 5 : falsification**

Remettre temporairement `queue="etl"` sur `app/quality/jobs.py:23`. La nouvelle règle doit échouer en
nommant `quality/jobs.py`. Annuler la modification.

- [ ] **Step 6 : commit**

```bash
git add core/app/webhooks/jobs.py core/app/compliance/jobs.py core/app/alerts/jobs.py core/app/reports/jobs.py \
  core/app/quality/jobs.py core/app/security/jobs.py core/app/jobs/recovery.py core/tests/test_alert_jobs.py \
  core/tests/test_deployability.py docker-compose.yml deploy/helm/geostudio/values.yaml
git commit -m "refactor(core): tâches périodiques sur une file maintenance, etl réservée aux pipelines

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 5 : service `etl-worker` (compose, overlay prod, jumelles)

**Constats :** DATA-05 (file `etl` sur un worker dédié, OOM sans effet sur les autres files) ;
DATA-11 (`memory_limit` DuckDB de prod cohérent avec le worker etl).

**Budget par défaut** (porte V9 : « pipeline type à 10^6 entités, sans OOM, dans 2 Go ») :
- `CORE_ETL_RUN_MEMORY_MB=2048` : plafond `RLIMIT_DATA` d'un run.
- `CORE_ETL_DUCKDB_MEMORY_LIMIT=1GB` : DuckDB occupe au plus la moitié du run, le reste va à
  pandas, Shapely et Python ; au-delà, DuckDB déborde sur disque.
- `CORE_ETL_WORKER_CONCURRENCY=1` : un run lourd à la fois sur la VM de référence de 8 Go ; à relever
  avec `ETL_WORKER_MEM_LIMIT`.
- `ETL_WORKER_MEM_LIMIT=2560m` = 1 × 2048 + 512 Mo de superviseur.

La règle de cohérence est testée : `concurrence × run + 512 Mo ≤ mem_limit` et `DuckDB × 2 ≤ run`.

> **Amendement du 2026-12-06 (décision de Tanguy : VM 8 Go gardée, ETL resserré, bascule facile vers
> un format plus performant).** Les défauts ci-dessus deviennent ceux du préréglage `standard` (VM
> 16 Go) ; le **défaut du compose et du préréglage `mini` (VM 8 Go)** est :
> `ETL_WORKER_MEM_LIMIT=1536m`, `CORE_ETL_RUN_MEMORY_MB=1024`, `CORE_ETL_DUCKDB_MEMORY_LIMIT=512MB`,
> `CORE_ETL_WORKER_CONCURRENCY=1`. Le préréglage (`GEOSTUDIO_SIZE=mini|standard`) est posé par le
> couloir OPS (tâche 3, `scripts/install.sh` + `.env.example`) : l'ETL ajoute ses 4 variables aux deux
> préréglages au lieu de figer 2560m. La porte V9 (10^6 entités dans 2 Go) se mesure en `standard`.

**Files :**
- Modify : `docker-compose.yml:582-800` (ancre `&worker-env` sur l'`environment:` de `worker`, `-q` du worker sans `etl`, nouveau service `etl-worker` inséré juste après `worker`)
- Modify : `docker-compose.prod.yml` (bloc `etl-worker` après `worker`, ligne ~293)
- Modify : `.env.example` (après `WORKER_MEM_LIMIT=2g`, ligne ~240)
- Modify : `scripts/audit/stack-reset.sh:55,103,109`, `.github/workflows/ci.yml:447-455` (job `stack-smoke`), `scripts/replay/ha-failover.sh:69,101` (jumelles : tout endroit qui démarre « core worker » doit démarrer `etl-worker`)
- Test : `core/tests/test_deployability.py`

**Interfaces :**
- Consomme : `CORE_ETL_RUN_ISOLATION`/`CORE_ETL_RUN_MEMORY_MB`/`CORE_ETL_KILL_GRACE_S` (tâche 1), file `maintenance` (tâche 4).
- Produit : service compose `etl-worker` ; variables `ETL_WORKER_MEM_LIMIT`, `ETL_WORKER_CPUS`, `ETL_WORKER_PIDS_LIMIT`, `CORE_ETL_WORKER_CONCURRENCY`, `CORE_ETL_DUCKDB_MEMORY_LIMIT`, `CORE_ETL_RUN_MEMORY_MB`, `CORE_ETL_KILL_GRACE_S`.

- [ ] **Step 1 : écrire les règles qui échouent**

Dans `core/tests/test_deployability.py` :

1. Ajouter `"etl-worker": ("ETL_WORKER_MEM_LIMIT", "2560m")` à `MEM_LIMITS`, `"etl-worker": "1024"` à
   `PIDS_DEFAULTS` et `"etl-worker": "ETL_WORKER"` à `LIMITS`.
2. Paramétrer `test_workers_get_a_long_stop_grace_period_and_a_shorter_graceful_timeout` sur
   `["worker", "etl-worker", "export-worker"]`.
3. Dans `test_every_otel_process_exports_telemetry`, la dernière assertion devient
   `{"core", "worker", "etl-worker", "export-worker", "cdc-worker"} <= set(checked)`.
4. Ajouter :

```python
def _queues_of(service: dict) -> set[str]:
    command = service.get("command")
    command = " ".join(command) if isinstance(command, list) else str(command or "")
    return {q for m in _WORKER_Q_RE.finditer(command) for q in m.group(1).split(",")}


def test_etl_queue_is_consumed_only_by_the_etl_worker():
    """AUD-029 : un run de pipeline ne tourne jamais dans le worker généraliste
    (ingestion, export, raster) — un OOM n'y emporte plus que son run."""
    consumers = {name for name, svc in services(BASE).items() if "etl" in _queues_of(svc)}
    assert consumers == {"etl-worker"}
    assert _queues_of(services(BASE)["etl-worker"]) == {"etl"}


def test_etl_worker_inherits_the_whole_worker_environment():
    """Parité (RC-2) : le run de pipeline lit les mêmes secrets, egress, S3, géocodage,
    raster et points de reprise que le worker — par ancre YAML, jamais recopiés."""
    worker_env = services(BASE)["worker"]["environment"]
    etl_env = services(BASE)["etl-worker"]["environment"]
    assert set(worker_env) <= set(etl_env), sorted(set(worker_env) - set(etl_env))
    assert "&worker-env" in BASE.read_text() and "<<: *worker-env" in BASE.read_text()


def test_etl_worker_runs_isolated_within_a_coherent_memory_budget():
    """AUD-029/DATA-11 : sous-processus par run, DuckDB ≤ moitié du plafond d'un run,
    concurrence × plafond + superviseur ≤ borne du conteneur (valeurs RÉSOLUES, piège n°2)."""
    svc = services(BASE)["etl-worker"]
    env = svc["environment"]
    assert env["CORE_ETL_RUN_ISOLATION"] == "subprocess"
    run_mb = int(_resolve_effective_value(str(env["CORE_ETL_RUN_MEMORY_MB"]), "CORE_ETL_RUN_MEMORY_MB"))
    duck = _resolve_effective_value(str(env["CORE_DUCKDB_MEMORY_LIMIT"]), "CORE_ETL_DUCKDB_MEMORY_LIMIT")
    limit = _resolve_effective_value(str(svc["mem_limit"]), "ETL_WORKER_MEM_LIMIT")
    conc_raw = re.search(r"worker\s+-c\s+(\S+)", str(svc["command"])).group(1)  # type: ignore[union-attr]
    conc = int(_resolve_effective_value(conc_raw, "CORE_ETL_WORKER_CONCURRENCY"))
    assert run_mb > 0
    assert _bytes(duck) * 2 <= run_mb * 2**20, (duck, run_mb)
    assert conc * run_mb * 2**20 + 512 * 2**20 <= _bytes(limit), (conc, run_mb, limit)
    documented = documented_env_vars(include_commented=False)
    for var in ("CORE_ETL_RUN_MEMORY_MB", "CORE_ETL_DUCKDB_MEMORY_LIMIT", "CORE_ETL_WORKER_CONCURRENCY",
                "CORE_ETL_KILL_GRACE_S", "ETL_WORKER_MEM_LIMIT"):
        assert var in documented, var


def test_scripts_that_restart_workers_restart_the_etl_worker():
    """Piège n°14 (jumelles) : un script qui relance `core worker` sans `etl-worker`
    laisse les runs de pipeline en file pour toujours."""
    for path in (REPO / "scripts/audit/stack-reset.sh", REPO / ".github/workflows/ci.yml",
                 REPO / "scripts/replay/ha-failover.sh"):
        for line in path.read_text().splitlines():
            restarts_workers = ("docker compose" in line and re.search(r"\bcore worker\b", line)) or (
                line.strip().startswith("SERVICES=(") and " worker " in line
            )
            if restarts_workers:
                assert "etl-worker" in line, f"{path.name}: {line.strip()}"
```

- [ ] **Step 2 : lancer, constater l'échec**

Run : `cd core && uv run pytest tests/test_deployability.py -q --basetemp=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/pt-etl`
Attendu : FAIL (`KeyError: 'etl-worker'` et les nouvelles règles).

- [ ] **Step 3 : compose**

Dans `docker-compose.yml`, service `worker` : la ligne `    environment:` (ligne ~606) devient
`    environment: &worker-env`. Sa ligne `-q` devient
`-q ingestion,search,cdc,maintenance,tileset3d,terrain3d,raster,appexport,harvest,dataexport` (`etl`
retiré). Le commentaire au-dessus de `CORE_ETL_ENABLED` dans `worker` devient : « Miroir de `core` :
le worker défère des runs (déclencheurs fichier, file `maintenance`) ; l'exécution est dans
`etl-worker` ». Insérer ensuite, juste après la fin du service `worker` (après son bloc `healthcheck`) :

```yaml
  # AUD-029/DATA-05 : runs de pipeline isolés. Seule la file `etl` (run_pipeline_task,
  # balayage de planification) ; chaque run vit dans un sous-processus jetable
  # (app/pipelines/isolation.py) : échéance dure, plafond mémoire RLIMIT_DATA, OOM-killer
  # orienté vers l'enfant — un run qui explose n'emporte ni ingestion, ni export, ni raster.
  # Budget : CORE_ETL_WORKER_CONCURRENCY × CORE_ETL_RUN_MEMORY_MB + 512 Mo ≤ ETL_WORKER_MEM_LIMIT
  # (test_deployability.py).
  etl-worker:
    build: ./core
    mem_limit: ${ETL_WORKER_MEM_LIMIT:-2560m}
    cpus: ${ETL_WORKER_CPUS:-2}
    pids_limit: ${ETL_WORKER_PIDS_LIMIT:-1024}
    stop_grace_period: ${CORE_WORKER_STOP_GRACE:-300}s
    command: >
      sh -c "python -m scripts.ensure_procrastinate_schema &&
             exec python -m procrastinate --app app.jobs.app worker -c ${CORE_ETL_WORKER_CONCURRENCY:-1} --shutdown-graceful-timeout ${CORE_WORKER_GRACEFUL:-270} -q etl"
    environment:
      <<: *worker-env
      OTEL_SERVICE_NAME: geostudio-etl-worker
      # DATA-11 : DuckDB ≤ moitié du plafond d'un run (le reste : pandas, Shapely).
      CORE_DUCKDB_MEMORY_LIMIT: ${CORE_ETL_DUCKDB_MEMORY_LIMIT:-1GB}
      CORE_ETL_RUN_ISOLATION: subprocess
      CORE_ETL_RUN_MEMORY_MB: ${CORE_ETL_RUN_MEMORY_MB:-2048}
      CORE_ETL_KILL_GRACE_S: ${CORE_ETL_KILL_GRACE_S:-30}
      # Arènes glibc bornées : moins de mémoire réservée par thread DuckDB.
      MALLOC_ARENA_MAX: "2"
    volumes:
      - etl-scratch:/scratch
    networks: [gis-net]
    depends_on:
      pgbouncer:
        condition: service_started
      minio:
        condition: service_started
    restart: unless-stopped
    healthcheck:
      test: [
          "CMD-SHELL",
          "python -m procrastinate --app app.jobs.app healthchecks && python -m scripts.healthcheck_worker_stalled",
        ]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 60s
```

`ensure_procrastinate_schema` prend un verrou consultatif `xact` (`scripts/ensure_procrastinate_schema.py:66`) :
les deux workers peuvent le lancer en même temps.

Dans `docker-compose.prod.yml`, après le bloc `worker` :

```yaml
  etl-worker:
    image: ghcr.io/tlenenao/geostudio-core:${GEOSTUDIO_VERSION:?GEOSTUDIO_VERSION requis (tag de release, cf. .env.example)}
    build: !reset null
    environment:
      # Mêmes raisons que `worker` ci-dessus (REV-354, SP-48, AUD-040).
      CORE_BASE_URL: https://${GEOSTUDIO_PUBLIC_HOST}/api
      CORE_CSP_MODE: ${CORE_CSP_MODE:-enforce}
      GEOSTUDIO_VERSION: ${GEOSTUDIO_VERSION:?GEOSTUDIO_VERSION requis (tag de release, cf. .env.example)}
```

- [ ] **Step 4 : `.env.example`**

Après `WORKER_MEM_LIMIT=2g` :

```bash
# Worker des runs de pipeline (service `etl-worker`, file `etl` seule, AUD-029) : un sous-processus
# jetable par run. Règle : CORE_ETL_WORKER_CONCURRENCY × CORE_ETL_RUN_MEMORY_MB + 512 ≤ ETL_WORKER_MEM_LIMIT
# (Mo), et CORE_ETL_DUCKDB_MEMORY_LIMIT ≤ moitié de CORE_ETL_RUN_MEMORY_MB.
ETL_WORKER_MEM_LIMIT=2560m
CORE_ETL_WORKER_CONCURRENCY=1
CORE_ETL_RUN_MEMORY_MB=2048
CORE_ETL_DUCKDB_MEMORY_LIMIT=1GB
# Délai (s) laissé à un run annulé ou à échéance avant SIGKILL du sous-processus.
CORE_ETL_KILL_GRACE_S=30
#ETL_WORKER_CPUS=2
#ETL_WORKER_PIDS_LIMIT=1024
```

Ligne 270 (liste des préfixes `<SERVICE>_CPUS`) : ajouter `ETL_WORKER` à la liste « PG, MINIO, … ».

- [ ] **Step 5 : jumelles**

- `scripts/audit/stack-reset.sh:55` : `docker compose stop shell core worker etl-worker cdc-worker keycloak`. Ligne 103 : `… up -d keycloak core worker etl-worker cdc-worker shell`. Ligne 109 : `for svc in core worker etl-worker cdc-worker shell keycloak; do`.
- `.github/workflows/ci.yml` job `stack-smoke` : `docker compose build core worker etl-worker cdc-worker shell` et `docker compose up -d core worker etl-worker cdc-worker shell` ; journaux d'échec : ajouter `etl-worker`. Libellé de l'étape : `Build et démarrage (core, worker, etl-worker, cdc-worker, shell, MinIO, PostGIS)`.
- `scripts/replay/ha-failover.sh:69` : `SERVICES=(postgis pgbouncer minio core worker etl-worker cdc-worker shell traefik)` ; ligne 101 : ajouter `etl-worker` au `build`.
- `scripts/ci/stack-smoke.sh:7` (commentaire) : « le run de pipeline s'exécute dans `etl-worker` ».

- [ ] **Step 6 : lancer, constater le succès**

```bash
cd core && uv run pytest tests/test_deployability.py -q --basetemp=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/pt-etl
docker compose -f docker-compose.yml config --services | grep -x etl-worker   # résolution réelle de l'ancre (sans démarrer)
docker compose -f docker-compose.yml config | sed -n '/^  etl-worker:/,/^  [a-z]/p' | grep -E "CORE_DUCKDB_MEMORY_LIMIT|S3_ENDPOINT_URL|CORE_ETL_RUN"
```

Attendu : pytest vert. `docker compose config` résout la fusion : `CORE_DUCKDB_MEMORY_LIMIT: 1GB` (et non
512MB), `S3_ENDPOINT_URL` présent (hérité). Si `config` exige un `.env`, préfixer par
`PG_PASSWORD=x MINIO_USER=x MINIO_PASSWORD=x KC_PASSWORD=x CORE_SECRETS_MASTER_KEY=x`.

- [ ] **Step 7 : falsification**

Retirer temporairement `<<: *worker-env` de `etl-worker` :
`test_etl_worker_inherits_the_whole_worker_environment` doit échouer en listant `S3_ENDPOINT_URL`, etc.
Remettre la ligne. Remettre ensuite temporairement `etl` dans le `-q` du worker :
`test_etl_queue_is_consumed_only_by_the_etl_worker` doit échouer. Annuler.

- [ ] **Step 8 : commit**

```bash
git add docker-compose.yml docker-compose.prod.yml .env.example core/tests/test_deployability.py \
  scripts/audit/stack-reset.sh scripts/replay/ha-failover.sh scripts/ci/stack-smoke.sh .github/workflows/ci.yml
git commit -m "feat(deploy): service etl-worker dédié aux runs de pipeline isolés (AUD-029)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6 : `etl-worker` dans le chart Helm

**Constats :** DATA-05 (parité Helm, piège n°2 « livré ≠ câblé »).

**Files :**
- Create : `deploy/helm/geostudio/templates/etl-worker.yaml`
- Modify : `deploy/helm/geostudio/values.yaml:163-171` (`worker.queues` sans `etl` ; nouveau bloc `etlWorker`)
- Test : `core/tests/test_helm_chart.py` (`WORKLOADS`, nouvelle règle)

**Interfaces :**
- Consomme : service compose `etl-worker` (tâche 5) — `test_every_compose_env_var_has_its_rendered_counterpart` compare les deux.
- Produit : Deployment `rel-geostudio-etl-worker`.

- [ ] **Step 1 : écrire les tests qui échouent**

Dans `core/tests/test_helm_chart.py`, ajouter `"etl-worker": ("etl-worker", []),` à `WORKLOADS`, puis :

```python
def test_etl_worker_consumes_only_etl_and_worker_no_longer_does(docs):
    etl_cmd = _container(docs, "etl-worker")["command"][-1]
    assert etl_cmd.endswith("-q etl"), etl_cmd
    worker_cmd = _container(docs, "worker")["command"][-1]
    queues = worker_cmd.rsplit("-q ", 1)[1].split(",")
    assert "etl" not in queues and "maintenance" in queues


def test_etl_worker_memory_budget_is_coherent(docs):
    plain, _ = _rendered_env(docs, "etl-worker")
    assert plain["CORE_ETL_RUN_ISOLATION"] == "subprocess"
    run_mb = int(plain["CORE_ETL_RUN_MEMORY_MB"])
    limit = _container(docs, "etl-worker")["resources"]["limits"]["memory"]
    assert limit.endswith("Mi")
    assert run_mb + 512 <= int(limit[:-2])
    assert plain["CORE_DUCKDB_MEMORY_LIMIT"] == "1GB"
```

- [ ] **Step 2 : lancer, constater l'échec**

`helm` n'est pas installé sur ce poste (mémoire « rejeu stack réelle »). Utiliser l'image `alpine/helm`
en conteneur, montée sur le dépôt :

```bash
cat > /home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/helm <<'SH'
#!/bin/sh
exec docker run --rm -v /home/lenen/projets/geostudio:/home/lenen/projets/geostudio -w "$PWD" alpine/helm:3.16.3 "$@"
SH
chmod +x /home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/helm
cd core && HELM_BIN=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/helm GEOSTUDIO_REQUIRE_HELM=1 \
  uv run pytest tests/test_helm_chart.py -q --basetemp=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/pt-etl
```

Attendu : FAIL (Deployment `rel-geostudio-etl-worker` introuvable).

- [ ] **Step 3 : values + template**

`values.yaml`, bloc `worker` : `queues: [ingestion, search, cdc, maintenance, tileset3d, terrain3d, raster, appexport, harvest, dataexport]`. Ajouter après le bloc `worker` :

```yaml
etlWorker:                          # AUD-029 : runs de pipeline isolés (file etl seule), cf. compose etl-worker
  replicas: 1
  concurrency: 1                    # CORE_ETL_WORKER_CONCURRENCY
  runMemoryMb: 2048                 # CORE_ETL_RUN_MEMORY_MB (RLIMIT_DATA d'un run)
  duckdbMemoryLimit: "1GB"          # ≤ moitié de runMemoryMb (DATA-11)
  killGraceSeconds: 30              # CORE_ETL_KILL_GRACE_S
  terminationGracePeriodSeconds: 300
  gracefulTimeoutSeconds: 270
  scratchSizeLimit: 5Gi             # points de reprise F5
  resources: {requests: {cpu: 250m, memory: 512Mi}, limits: {memory: 2560Mi}}  # concurrency × runMemoryMb + 512
  podSecurityUid: 1001
```

`templates/etl-worker.yaml` : copie de `templates/worker.yaml`. Remplacer `worker` par `etl-worker` dans
le nom, le `component` et le nom de conteneur, et `.Values.worker` par `.Values.etlWorker`. La commande
devient
`python -m scripts.ensure_procrastinate_schema && exec python -m procrastinate --app app.jobs.app worker -c {{ .Values.etlWorker.concurrency }} --shutdown-graceful-timeout {{ .Values.etlWorker.gracefulTimeoutSeconds }} -q etl`.
Le bloc `env:` devient :

```yaml
          env:
            - {name: OTEL_SERVICE_NAME, value: geostudio-etl-worker}
            - {name: CORE_DUCKDB_MEMORY_LIMIT, value: {{ .Values.etlWorker.duckdbMemoryLimit | quote }}}
            - {name: CORE_ETL_RUN_ISOLATION, value: subprocess}
            - {name: CORE_ETL_RUN_MEMORY_MB, value: {{ .Values.etlWorker.runMemoryMb | quote }}}
            - {name: CORE_ETL_KILL_GRACE_S, value: {{ .Values.etlWorker.killGraceSeconds | quote }}}
            - {name: MALLOC_ARENA_MAX, value: "2"}
            {{- include "geostudio.secretEnv" (dict "root" . "optional" false "names" (list "DATABASE_URL" "CORE_SECRETS_MASTER_KEY" "S3_ACCESS_KEY" "S3_SECRET_KEY")) | nindent 12 }}
            {{- include "geostudio.secretEnv" (dict "root" . "optional" true "names" (list "CORE_EMBEDDING_API_KEY")) | nindent 12 }}
```

Les `env` littéraux priment sur l'`envFrom` du ConfigMap, qui porte `CORE_DUCKDB_MEMORY_LIMIT: 512MB`.
`_rendered_env` le modélise : `plain.update(cm)` puis les `value` par-dessus.

Si `test_every_compose_env_var_has_its_rendered_counterpart[etl-worker]` signale `ETL_WORKER_*`, ce
sont des noms de substitution compose, pas des variables du conteneur. Le test compare les clés de
l'`environment:` ; s'il remonte des clés de substitution, vérifier sa logique avant d'ajouter un écart à
`ALLOWED_DIFF`.

- [ ] **Step 4 : lancer, constater le succès**

Même commande qu'au Step 2. Attendu : vert, `etl-worker` compris dans les tests paramétrés
(`test_every_workload_is_non_root_hardened_and_probed`, `test_commands_match_the_compose`, etc.).

- [ ] **Step 5 : falsification**

Mettre temporairement `duckdbMemoryLimit: "512MB"` : `test_etl_worker_memory_budget_is_coherent` doit
échouer. Annuler.

- [ ] **Step 6 : commit**

```bash
git add deploy/helm/geostudio/templates/etl-worker.yaml deploy/helm/geostudio/values.yaml core/tests/test_helm_chart.py
git commit -m "feat(helm): déploiement etl-worker pour les runs de pipeline isolés (AUD-029)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7 : mesure d'échelle rejouable d'un pipeline type (DATA-11)

**Constats :** DATA-11 (« pipeline de bout en bout à 10^6 jamais mesuré » ; `memory_limit` mesuré à 2GB au lieu de la valeur de prod).

Le script mesure le pipeline type `reader.collection → transform.filter → transform.spatialJoin → writer.collection`
**sous les bornes de l'etl-worker** :
- `CORE_DUCKDB_MEMORY_LIMIT=1GB` ;
- un sous-processus `isolation.run_in_subprocess` avec `CORE_ETL_RUN_MEMORY_MB` ;
- pic RSS de l'enfant (`RUSAGE_CHILDREN`), durée, nombre de lignes écrites.

Le plan ne l'exécute **jamais** à 10^6 : le test le lance à 2 000 entités. La mesure à 10^6 est un stage
`measure-pipeline` de `scripts/replay/run.sh`, à jouer sur la stack de rejeu et à rapporter dans le
rapport de rejeu.

**Files :**
- Create : `scripts/replay/measure_pipeline_scale.py`
- Modify : `scripts/replay/run.sh:14,55-60` (stage `measure-pipeline`)
- Test : `core/tests/test_measure_pipeline_scale.py`

**Interfaces :**
- Consomme : `app.pipelines.isolation.run_in_subprocess` (tâche 1), `app.pipelines.runtime.run_pipeline` (existant), `app.collections.ddl.apply_collection_ddl` (existant).
- Produit : `main(argv: list[str] | None = None) -> dict` ; sortie JSON `{"rows": int, "polygons": int, "outcome": str, "duration_s": float, "child_peak_rss_mb": int, "written": int, "memory_limit": str, "run_memory_mb": int}` sur stdout (une ligne `RESULT {json}`).

- [ ] **Step 1 : écrire le test qui échoue**

`core/tests/test_measure_pipeline_scale.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-11 : la mesure d'échelle du pipeline type est rejouable (taille réduite ici ;
10^6 via scripts/replay/run.sh measure-pipeline)."""

import importlib
import pathlib
import sys

import pytest

pytestmark = pytest.mark.postgis

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / "scripts/replay/measure_pipeline_scale.py"


def _load():
    # Import par nom (pas spec_from_file_location) : l'enfant `spawn` doit pouvoir
    # réimporter `measure_pipeline_scale._child` — sys.path est transmis à l'enfant.
    sys.path.insert(0, str(SCRIPT.parent))
    return importlib.import_module("measure_pipeline_scale")


def test_measure_runs_the_typical_pipeline_under_etl_worker_bounds(pg_engine, tmp_path):
    result = _load().main([
        "--database-url", pg_engine.url.render_as_string(hide_password=False),
        "--rows", "2000", "--polygons", "16", "--workdir", str(tmp_path),
        "--run-memory-mb", "2048", "--duckdb-memory-limit", "1GB",
    ])
    assert result["outcome"] == "ok"
    assert result["rows"] == 2000
    assert result["written"] == 2000  # filtre pop >= 0 : tout passe ; jointure left, match first
    assert result["child_peak_rss_mb"] > 0
    assert result["memory_limit"] == "1GB"
```

- [ ] **Step 2 : lancer, constater l'échec**

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_etl uv run pytest tests/test_measure_pipeline_scale.py -q --basetemp=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/pt-etl`
Attendu : FAIL (`FileNotFoundError` sur le script).

- [ ] **Step 3 : implémenter le script**

`scripts/replay/measure_pipeline_scale.py` :

```python
# SPDX-License-Identifier: Apache-2.0
# ruff: noqa: E501
"""DATA-11 / porte V9 : durée et pic mémoire du pipeline type
reader.collection → transform.filter → transform.spatialJoin → writer.collection,
sous les bornes de l'etl-worker (DuckDB memory_limit, RLIMIT_DATA du run, sous-processus).

    cd core && uv run python ../scripts/replay/measure_pipeline_scale.py \
        --database-url postgresql+psycopg://gis:…@localhost:5433/gis --rows 1000000

Écrit des tables `scale_points`, `scale_cells`, `scale_out` (supprimées à la fin) et un lac
GeoParquet local dans --workdir (S3_CDC_BUCKET_BASE_URI). Porte V9 : < 15 min, sans OOM, dans 2 Go.
"""

import argparse
import json
import os
import resource
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../core"))

PAYLOAD = {
    "nodes": [
        {"id": "r1", "kind": "reader", "op": "reader.collection", "params": {"collectionId": "scale_points"}},
        {"id": "f1", "kind": "transform", "op": "transform.filter", "params": {"expr": "pop >= 0"}},
        {"id": "j1", "kind": "transform", "op": "transform.spatialJoin",
         "params": {"withCollectionId": "scale_cells", "predicate": "intersects", "how": "left", "match": "first"}},
        {"id": "w1", "kind": "writer", "op": "writer.collection", "params": {"collectionId": "scale_out"}},
    ],
    "edges": [{"id": "e1", "from": "r1", "to": "f1"}, {"id": "e2", "from": "f1", "to": "j1"},
              {"id": "e3", "from": "j1", "to": "w1"}],
}


def _seed(engine, workdir: str, rows: int, polygons: int) -> tuple[str, str]:
    import duckdb
    from sqlalchemy import text

    from app.collections.ddl import apply_collection_ddl
    from app.db import Base, make_session_factory
    from app.items import repository as _items  # noqa: F401
    from app.tenants.repository import get_or_create_default_tenant
    from app.users.repository import get_or_create_user

    Base.metadata.create_all(engine)
    Session = make_session_factory(engine)
    side = max(1, int(polygons**0.5))
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(s, tenant_id=tenant.id, oidc_sub="scale", username="scale",
                                  email=None, first_name="", last_name="")
        for table, geom, extra in (("scale_points", "Point", "pop INTEGER"),
                                   ("scale_cells", "Polygon", "cell VARCHAR"),
                                   ("scale_out", "Point", "pop INTEGER, join_cell VARCHAR")):
            s.execute(text(f"DROP TABLE IF EXISTS {table}"))
            s.execute(text("DELETE FROM collections WHERE id = :id"), {"id": table})
            s.execute(text(f"CREATE TABLE {table} (id SERIAL PRIMARY KEY, tenant_id VARCHAR, {extra}, geometry geometry({geom}, 4326))"))
            s.execute(text(
                "INSERT INTO collections (id, tenant_id, owner_id, table_name, title, description, pk_column, "
                "geometry_column, is_public, editable, created_at, updated_at) VALUES (:id, :t, :o, :id, :id, '', 'id', "
                "'geometry', false, true, now(), now())"), {"id": table, "t": tenant.id, "o": user.id})
            apply_collection_ddl(s, table)
        s.commit()
        tenant_id, user_id = tenant.id, user.id
    # Lac local (même disposition que le CDC) : points aléatoires déterministes dans [0,10]², cellules en grille.
    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial;")
    for coll, sql in (
        ("scale_points", f"SELECT i::INT AS id, (i % 1000)::INT AS pop, 'insert' AS _op, i::BIGINT AS _lsn, 1.0 AS _ts, "
                         f"ST_AsWKB(ST_Point(hash(i) % 10000 / 1000.0, hash(i * 7) % 10000 / 1000.0)) AS geometry FROM range({rows}) t(i)"),
        ("scale_cells", f"SELECT (x * {side} + y)::INT AS id, 'c' || x || '_' || y AS cell, 'insert' AS _op, 1::BIGINT AS _lsn, 1.0 AS _ts, "
                        f"ST_AsWKB(ST_MakeEnvelope(x * 10.0 / {side}, y * 10.0 / {side}, (x + 1) * 10.0 / {side}, (y + 1) * 10.0 / {side})) AS geometry "
                        f"FROM range({side}) a(x), range({side}) b(y)"),
    ):
        part = os.path.join(workdir, f"tenant_id={tenant_id}", f"collection_id={coll}", "dt=2026-12-06")
        os.makedirs(part, exist_ok=True)
        con.execute(f"COPY ({sql}) TO '{os.path.join(part, 'part-1.parquet')}' (FORMAT PARQUET)")
    return tenant_id, user_id


def _child(database_url: str, tenant_id: str, user_id: str, workdir: str) -> None:
    from sqlalchemy import create_engine

    from app.configs.schemas import PipelinePayload
    from app.db import make_session_factory
    from app.pipelines.runtime import run_pipeline
    from app.users.models import User

    Session = make_session_factory(create_engine(database_url))
    with Session() as s:
        user = s.get(User, user_id)
        run_pipeline(s, payload=PipelinePayload.model_validate(PAYLOAD), tenant_id=tenant_id, user=user,
                     endpoint_url="http://localhost:9000", access_key="x", secret_key="y", base_uri=workdir)
        s.commit()


def main(argv: list[str] | None = None) -> dict:
    p = argparse.ArgumentParser()
    p.add_argument("--database-url", default=os.environ.get("DATABASE_URL"))
    p.add_argument("--rows", type=int, default=1_000_000)
    p.add_argument("--polygons", type=int, default=400)
    p.add_argument("--run-memory-mb", type=int, default=2048)
    p.add_argument("--duckdb-memory-limit", default="1GB")
    p.add_argument("--timeout-s", type=float, default=900)
    p.add_argument("--workdir", default=None)
    a = p.parse_args(argv)
    workdir = a.workdir or tempfile.mkdtemp(prefix="gs-scale-")
    os.environ["CORE_DUCKDB_MEMORY_LIMIT"] = a.duckdb_memory_limit   # hérité par l'enfant spawn
    os.environ["S3_CDC_BUCKET_BASE_URI"] = workdir
    from sqlalchemy import create_engine, text

    from app.pipelines import isolation

    engine = create_engine(a.database_url)
    tenant_id, user_id = _seed(engine, workdir, a.rows, a.polygons)
    try:
        before = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        out = isolation.run_in_subprocess(_child, (a.database_url, tenant_id, user_id, workdir),
                                          timeout_s=a.timeout_s, memory_mb=a.run_memory_mb)
        peak = max(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss, before) // 1024
        with engine.begin() as c:
            written = c.execute(text("SELECT count(*) FROM scale_out")).scalar_one()
    finally:
        with engine.begin() as c:
            c.execute(text("DROP TABLE IF EXISTS scale_points, scale_cells, scale_out"))
            c.execute(text("DELETE FROM collections WHERE id IN ('scale_points','scale_cells','scale_out')"))
    result = {"rows": a.rows, "polygons": a.polygons, "outcome": out.reason, "duration_s": round(out.elapsed_s, 1),
              "child_peak_rss_mb": int(peak), "written": int(written), "memory_limit": a.duckdb_memory_limit,
              "run_memory_mb": a.run_memory_mb}
    print("RESULT " + json.dumps(result))
    return result


if __name__ == "__main__":
    main()
```

`_child` est une fonction de module. Lancé en script, son module est `__main__`, et l'enfant `spawn`
le réimporte sous `__mp_main__` : la garde `if __name__ == "__main__"` empêche de relancer `main()`. Côté
test, l'import se fait par nom (`importlib.import_module`).

Dans `scripts/replay/run.sh` : ajouter `measure-pipeline` à `STAGES` et

```bash
stage_measure_pipeline() {
  # Dans un conteneur etl-worker jetable : mêmes bornes (mem_limit, DuckDB, RLIMIT) que la prod.
  # postgis n'a pas de port hôte ; connexion directe (pas pgbouncer : statements préparés).
  need scripts/replay/measure_pipeline_scale.py && set -a && . ./.env && set +a \
    && docker compose run --rm --no-deps -v "$PWD/scripts/replay:/replay:ro" -e PYTHONPATH=/app \
         etl-worker python /replay/measure_pipeline_scale.py \
         --database-url "postgresql+psycopg://gis:${PG_PASSWORD}@postgis:5432/gis" "$@"
}
```

- [ ] **Step 4 : lancer, constater le succès**

Même commande qu'au Step 2. Attendu : `1 passed`. Le JSON `RESULT` apparaît dans la sortie capturée
(`-s` pour le voir).

- [ ] **Step 5 : falsification**

Lancer le test avec `--run-memory-mb 64` (modification temporaire du test) : `outcome` doit valoir
`memory` et l'assertion `== "ok"` doit échouer. Cela prouve que la borne s'applique bien à l'enfant.
Annuler.

- [ ] **Step 6 : qualité + commit**

```bash
cd core && uv run ruff check ../scripts/replay/measure_pipeline_scale.py tests/test_measure_pipeline_scale.py \
  && uv run ruff format ../scripts/replay/measure_pipeline_scale.py tests/test_measure_pipeline_scale.py
bash -n scripts/replay/run.sh && scripts/replay/run.sh --list | grep -x measure-pipeline
git add scripts/replay/measure_pipeline_scale.py scripts/replay/run.sh core/tests/test_measure_pipeline_scale.py
git commit -m "test(replay): mesure d'échelle rejouable du pipeline type sous les bornes etl-worker (DATA-11)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8 : D8 — ETL activé par défaut

**Constats :** décision D8 (feuille de route § 6). Prérequis : tâches 1 à 6 fusionnées, l'isolation est livrée.

**Files :**
- Modify : `docker-compose.yml:327,640` (`CORE_ETL_ENABLED: ${CORE_ETL_ENABLED:-true}` sur `core` et dans `&worker-env` ; `etl-worker` en hérite)
- Modify : `.env.example:233` (`CORE_ETL_ENABLED=true`, commentaire)
- Modify : `deploy/helm/geostudio/values.yaml:48` (`CORE_ETL_ENABLED: "true"`)
- Modify : `scripts/install.sh:260-273` (`prompt_etl_engine` : défaut activé)
- Modify : `deploy/proxmox/ansible/group_vars/all.yml:9` (`geostudio_core_etl_enabled: true`)
- Modify : `core/tests/test_install_script.py:286-300` (défaut non interactif = `true`)
- Modify : `CHANGELOG.md` (`## [Unreleased]`)
- Test : `core/tests/test_deployability.py`, `core/tests/test_helm_chart.py`

`is_etl_enabled()` (`app/auth/dependency.py:45`) garde son défaut applicatif `false` quand la variable est
absente. Les tests unitaires en dépendent, et un déploiement passe toujours par le compose, Helm ou
l'installeur, qui posent la valeur. La règle de déployabilité vérifie la valeur **résolue**.

- [ ] **Step 1 : écrire les règles qui échouent**

`core/tests/test_deployability.py` :

```python
@pytest.mark.parametrize("service", ["core", "worker", "etl-worker"])
def test_etl_is_enabled_by_default_once_isolated(service):
    """D8 (2026-12-06) : pipeline actif dans l'installation standard, une fois les runs
    isolés (AUD-029). Valeur RÉSOLUE sans .env + valeur copiée par bootstrap-env."""
    raw = services(BASE)[service]["environment"]["CORE_ETL_ENABLED"]
    assert _resolve_effective_value(str(raw), "CORE_ETL_ENABLED") == "true"
    env = dict(re.findall(r"^([A-Z0-9_]+)=(.*)$", ENV_EXAMPLE.read_text(), re.MULTILINE))
    assert env["CORE_ETL_ENABLED"] == "true"
```

`core/tests/test_helm_chart.py` :

```python
def test_etl_enabled_by_default(docs):
    plain, _ = _rendered_env(docs, "core")
    assert plain["CORE_ETL_ENABLED"] == "true"
```

`core/tests/test_install_script.py` : renommer `test_install_leaves_the_core_etl_engine_disabled_by_default_when_unset`
en `test_install_enables_the_core_etl_engine_by_default_when_unset`, remplacer son commentaire par
« D8 : en non-interactif sans INSTALL_CORE_ETL_ENABLED, le moteur est activé » et son assertion par
`assert "CORE_ETL_ENABLED=true" in env_lines`.

- [ ] **Step 2 : lancer, constater l'échec**

```bash
cd core && uv run pytest tests/test_deployability.py tests/test_install_script.py -q -k "etl" \
  --basetemp=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/pt-etl
```

Attendu : FAIL (`'false' == 'true'`).

- [ ] **Step 3 : implémenter**

- compose : les deux lignes `CORE_ETL_ENABLED: ${CORE_ETL_ENABLED:-false}` → `:-true`.
- `.env.example` : `CORE_ETL_ENABLED=true`, précédé de
  `# D8 : moteur de pipelines actif par défaut (runs isolés dans etl-worker, AUD-029). false = routes /v1/pipelines en 404/503 et file etl inactive.`
- Helm : `CORE_ETL_ENABLED: "true"`.
- `scripts/install.sh`, fonction `prompt_etl_engine` :

```bash
prompt_etl_engine() {
  echo ""
  # D8 : activé par défaut (runs isolés dans etl-worker) ; INSTALL_CORE_ETL_ENABLED=0 le coupe.
  local etl_enabled=true
  if [ -n "${INSTALL_CORE_ETL_ENABLED+x}" ]; then
    [ "$INSTALL_CORE_ETL_ENABLED" = "1" ] || etl_enabled=false
    echo "INSTALL_CORE_ETL_ENABLED=${INSTALL_CORE_ETL_ENABLED} — moteur de pipelines $([ "$etl_enabled" = true ] && echo activé || echo désactivé)."
  elif [ "${INSTALL_YES:-0}" != "1" ] && confirm "Désactiver le moteur de pipelines no-code (CORE_ETL_ENABLED) ?"; then
    etl_enabled=false
  fi
  set_env_var CORE_ETL_ENABLED "$etl_enabled"
}
```

- Proxmox : `geostudio_core_etl_enabled: true`.
- `CHANGELOG.md`, sous `## [Unreleased]`, créer :

```markdown
### Changed

- **The pipeline engine is now enabled by default** (decision D8): `CORE_ETL_ENABLED=true` in the
  compose file, `.env.example`, the Helm chart and the installer (`INSTALL_CORE_ETL_ENABLED=0` opts out).
  Pipeline runs no longer execute in the general `worker`: a new **`etl-worker`** service consumes the
  `etl` queue alone and runs **each pipeline run in a disposable subprocess** (AUD-029) with a hard
  deadline (`CORE_PIPELINES_RUN_TIMEOUT_S` + `CORE_ETL_KILL_GRACE_S`, then SIGKILL), a memory cap
  (`CORE_ETL_RUN_MEMORY_MB`, `RLIMIT_DATA`) and its own DuckDB budget (`CORE_ETL_DUCKDB_MEMORY_LIMIT`,
  default 1GB). An out-of-memory run fails alone; ingestion, exports and raster jobs are unaffected.
  A cancelled run that does not stop within the grace period is killed and marked `cancelled`.
  A killed run is never retried automatically; if checkpoints exist it is offered for manual resume.

### Upgrade notes

- **New service `etl-worker`** (compose, production overlay, Helm `etlWorker`): `docker compose up -d`
  starts it. Budget rule: `CORE_ETL_WORKER_CONCURRENCY × CORE_ETL_RUN_MEMORY_MB + 512 MB ≤ ETL_WORKER_MEM_LIMIT`
  (default 1 × 2048 + 512 = 2560m). Hosts tight on memory can set `CORE_ETL_ENABLED=false`.
- **Periodic maintenance tasks moved from the `etl` queue to a new `maintenance` queue** (consumed by
  `worker`). Jobs already queued as `etl` for those tasks before the upgrade are executed by `etl-worker`
  (same code), no action needed. Custom deployments that list worker queues explicitly must add
  `maintenance` to `worker` and run a dedicated `-q etl` worker.
```

- [ ] **Step 4 : lancer, constater le succès**

```bash
cd core && uv run pytest tests/test_deployability.py tests/test_install_script.py -q \
  --basetemp=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/pt-etl
cd core && HELM_BIN=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/helm GEOSTUDIO_REQUIRE_HELM=1 \
  uv run pytest tests/test_helm_chart.py -q --basetemp=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/pt-etl
```

Attendu : vert. Le parcours `j06/etl-disabled-*` se saute désormais sur une stack par défaut
(`test.skip(await etlEnabled())`). Sa preuve d'accessibilité passe en vitest à la tâche 16.

- [ ] **Step 5 : falsification**

Remettre temporairement `:-false` sur `core` seulement :
`test_etl_is_enabled_by_default_once_isolated[core]` doit échouer, et pas `[worker]`. Annuler.

- [ ] **Step 6 : commit**

```bash
git add docker-compose.yml .env.example deploy/helm/geostudio/values.yaml scripts/install.sh \
  deploy/proxmox/ansible/group_vars/all.yml core/tests/test_deployability.py core/tests/test_helm_chart.py \
  core/tests/test_install_script.py CHANGELOG.md
git commit -m "feat(deploy): moteur de pipelines actif par défaut, runs isolés (D8)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 9 : E2E de PR à `retries: 0`, quarantaine nominative datée, état réel d'`analytics-context`

**Constats :** QDC-07, SHELL-11 (`retries: 2` masque l'instabilité) ; « analytics-context rouge depuis le 2026-10-17 » (CLAUDE.md).

**État vérifié le 2026-12-06 (HEAD `5fdaa877`)** : 
`npx playwright test e2e/analytics-context.spec.ts --project=chromium --repeat-each=2` donne **54/54
verts** en 2,2 min, `retries` à 0 (hors CI). La phrase de CLAUDE.md « depuis, `analytics-context.spec.ts`
échoue sur la base du 2026-10-17 » est périmée (piège n°12). Le seul signal historique restant est une
sensibilité à la charge (REV, `:2616`, attente déjà remplacée par un signal le 2026-10-10). Cette tâche
la remesure sous charge et corrige le récit.

**Files :**
- Create : `shell/e2e/quarantine.json`, `shell/e2e/quarantine.ts`, `shell/scripts/check-e2e-quarantine.mjs`, `shell/scripts/check-e2e-quarantine.test.mjs`
- Modify : `shell/playwright.config.ts:8` ; `shell/playwright.oidc.config.ts:10` ; `shell/playwright.journeys.config.ts` (ajout `grepInvert`)
- Modify : `shell/package.json:19` (`lint` : ajouter `npm run lint:e2e-quarantine`)
- Modify : `.github/workflows/ci.yml` job `shell` (étape `node --test` des scripts E2E)
- Modify : `CLAUDE.md` § « Comment on travaille » (la seule phrase périmée sur `analytics-context`)

**Interfaces :**
- Produit :
  - `shell/e2e/quarantine.json` : `{ "entries": QuarantineEntry[] }`, où
    `QuarantineEntry = { file: string; title: string; owner: string; since: "YYYY-MM-DD"; ticket: string; reason: string }`
    et `file` est relatif à `shell/`.
  - `quarantineGrepInvert(): RegExp | undefined` (`shell/e2e/quarantine.ts`).
  - `quarantineViolations(entries, { today: string, fileText: (f: string) => string | null }): string[]`
    (`check-e2e-quarantine.mjs`), avec `MAX_QUARANTINE_DAYS = 14`.

- [ ] **Step 1 : écrire le test qui échoue**

`shell/scripts/check-e2e-quarantine.test.mjs` :

```js
// SPDX-License-Identifier: Apache-2.0
import { test } from "node:test";
import assert from "node:assert/strict";
import { quarantineViolations, MAX_QUARANTINE_DAYS } from "./check-e2e-quarantine.mjs";

const entry = (over = {}) => ({
  file: "e2e/a.spec.ts",
  title: "un test instable",
  owner: "tanguy",
  since: "2026-12-01",
  ticket: "REV-999",
  reason: "course sur la cloche",
  ...over,
});
const files = { "e2e/a.spec.ts": 'test("un test instable", async () => {});' };
const opts = (today) => ({ today, fileText: (f) => files[f] ?? null });

test("une quarantaine complète et récente passe", () => {
  assert.deepEqual(quarantineViolations([entry()], opts("2026-12-06")), []);
});

test("au-delà de 14 jours, la quarantaine échoue en nommant le propriétaire et le ticket", () => {
  assert.equal(MAX_QUARANTINE_DAYS, 14);
  const [v] = quarantineViolations([entry({ since: "2026-11-20" })], opts("2026-12-06"));
  assert.match(v, /16 j \(> 14\)/);
  assert.match(v, /REV-999/);
  assert.match(v, /tanguy/);
});

test("exactement 14 jours passe encore", () => {
  assert.deepEqual(quarantineViolations([entry({ since: "2026-11-22" })], opts("2026-12-06")), []);
});

test("un champ manquant (propriétaire, ticket) échoue", () => {
  const [v] = quarantineViolations([entry({ owner: "" })], opts("2026-12-06"));
  assert.match(v, /owner/);
});

test("un titre absent du fichier échoue (quarantaine orpheline)", () => {
  const [v] = quarantineViolations([entry({ title: "renommé" })], opts("2026-12-06"));
  assert.match(v, /titre introuvable/);
});
```

- [ ] **Step 2 : lancer, constater l'échec**

Run : `cd shell && node --test scripts/check-e2e-quarantine.test.mjs`
Attendu : FAIL (`Cannot find module './check-e2e-quarantine.mjs'`).

- [ ] **Step 3 : implémenter**

`shell/scripts/check-e2e-quarantine.mjs` :

```js
#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
//
// QDC-07/SHELL-11 : l'E2E tourne à `retries: 0` ; un test instable n'est jamais
// « réessayé jusqu'au vert » mais mis en quarantaine NOMINATIVE et DATÉE dans
// e2e/quarantine.json (exclu des runs par grepInvert, cf. e2e/quarantine.ts).
// Ce garde échoue si une entrée est incomplète, orpheline (titre introuvable) ou
// plus vieille que MAX_QUARANTINE_DAYS : la quarantaine est un sursis, pas un oubli.
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

export const MAX_QUARANTINE_DAYS = 14;
const REQUIRED = ["file", "title", "owner", "since", "ticket", "reason"];

export function quarantineViolations(entries, { today, fileText }) {
  const out = [];
  for (const e of entries) {
    const id = `${e.file ?? "?"} › ${e.title ?? "?"}`;
    const missing = REQUIRED.filter((k) => typeof e[k] !== "string" || !e[k].trim());
    if (missing.length) {
      out.push(`${id} : champ(s) manquant(s) ${missing.join(", ")}`);
      continue;
    }
    if (!/^\d{4}-\d{2}-\d{2}$/.test(e.since)) {
      out.push(`${id} : since invalide (${e.since})`);
      continue;
    }
    const age = Math.round((Date.parse(today) - Date.parse(e.since)) / 86_400_000);
    if (age > MAX_QUARANTINE_DAYS) {
      out.push(
        `${id} : en quarantaine depuis ${age} j (> ${MAX_QUARANTINE_DAYS}) — corriger ou supprimer le test (${e.ticket}, ${e.owner})`,
      );
    }
    const text = fileText(e.file);
    if (text === null) out.push(`${id} : fichier introuvable`);
    else if (!text.includes(e.title)) out.push(`${id} : titre introuvable dans le fichier`);
  }
  return out;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const { entries } = JSON.parse(readFileSync("e2e/quarantine.json", "utf8"));
  const today = new Date().toISOString().slice(0, 10);
  const violations = quarantineViolations(entries, {
    today,
    fileText: (f) => (existsSync(f) ? readFileSync(f, "utf8") : null),
  });
  if (violations.length) {
    console.error(violations.join("\n"));
    process.exit(1);
  }
  console.log(`quarantaine E2E : ${entries.length} entrée(s), toutes de moins de ${MAX_QUARANTINE_DAYS} j`);
}
```

`shell/e2e/quarantine.json` :

```json
{
  "entries": []
}
```

`shell/e2e/quarantine.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
// QDC-07 : titres en quarantaine (e2e/quarantine.json), exclus des trois configurations
// Playwright. Règle de durée : scripts/check-e2e-quarantine.mjs (14 jours).
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

export interface QuarantineEntry {
  file: string;
  title: string;
  owner: string;
  since: string;
  ticket: string;
  reason: string;
}

export function loadQuarantine(): QuarantineEntry[] {
  const path = fileURLToPath(new URL("./quarantine.json", import.meta.url));
  return (JSON.parse(readFileSync(path, "utf8")) as { entries: QuarantineEntry[] }).entries;
}

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

export function quarantineGrepInvert(entries = loadQuarantine()): RegExp | undefined {
  return entries.length ? new RegExp(entries.map((e) => escape(e.title)).join("|")) : undefined;
}
```

Configurations :
- `playwright.config.ts` : ajouter `import { quarantineGrepInvert } from "./e2e/quarantine";`, remplacer
  `retries: process.env.CI ? 2 : 0,` par `retries: 0, // QDC-07 : jamais de réessai ; instable = quarantaine datée`,
  ajouter `grepInvert: quarantineGrepInvert(),`.
- `playwright.oidc.config.ts` : même import (`./e2e/quarantine`), `retries: 0,`, `grepInvert: quarantineGrepInvert(),`.
- `playwright.journeys.config.ts` : même import et `grepInvert: quarantineGrepInvert(),` (`retries` y vaut déjà 0).
- `package.json` : `"lint:e2e-quarantine": "node scripts/check-e2e-quarantine.mjs",`, et ajouter
  `&& npm run lint:e2e-quarantine` à la fin du script `lint`.
- `ci.yml` job `shell`, juste après `- run: npm run format:check` :
  `- run: node --test scripts/check-e2e-quarantine.test.mjs`.

- [ ] **Step 4 : lancer, constater le succès**

```bash
cd shell && node --test scripts/check-e2e-quarantine.test.mjs && npm run lint:e2e-quarantine \
  && npx playwright test --list --project=chromium | tail -1 \
  && npx playwright test -c playwright.journeys.config.ts --list | tail -1
```

Attendu : 5 tests verts, « 0 entrée(s) », et le même nombre de tests listés qu'avant la modification.
Les configurations se chargent : l'ESM avec `import.meta.url` est déjà utilisé dans `e2e/*.spec.ts`.

- [ ] **Step 5 : falsification de l'exclusion**

Ajouter temporairement une entrée au titre exact
`"a time player steps a sliding window through a timeField-bound dataset"`, avec
`file: "e2e/analytics-context.spec.ts"` et `since` du jour. Relancer
`npx playwright test --list --project=chromium e2e/analytics-context.spec.ts | tail -1` : un test de
moins doit être listé (26 au lieu de 27). Retirer l'entrée.

- [ ] **Step 6 : `analytics-context` sous charge**

```bash
cd shell && npx playwright test e2e/analytics-context.spec.ts --project=chromium --repeat-each=3 --workers=4 --reporter=line
```

- Tout vert : dans CLAUDE.md § « Comment on travaille », remplacer le segment
  « depuis, `analytics-context.spec.ts` échoue sur la base du 2026-10-17 (voir l'archive), » par
  « `analytics-context.spec.ts`, signalé rouge le 2026-10-17, repasse 54/54 à `retries: 0` le 2026-12-06 (couloir ETL v0.4), ».
- Un test rouge : l'inscrire dans `e2e/quarantine.json` (propriétaire `tanguy`, ticket créé selon la procédure
  REV de la tâche 16, Step 1), puis corriger CLAUDE.md dans le même sens, avec le nom du test.

- [ ] **Step 7 : commit**

```bash
git add shell/e2e/quarantine.json shell/e2e/quarantine.ts shell/scripts/check-e2e-quarantine.mjs \
  shell/scripts/check-e2e-quarantine.test.mjs shell/playwright.config.ts shell/playwright.oidc.config.ts \
  shell/playwright.journeys.config.ts shell/package.json .github/workflows/ci.yml CLAUDE.md
git commit -m "test(shell): E2E à retries 0 et quarantaine nominative datée de 14 jours max (QDC-07)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10 : attentes sur signaux partagées et budget de `waitForTimeout`

**Constats :** SHELL-11 (115 `waitForTimeout`, objectif ≤ 20).

Mesuré le 2026-12-06 : 115 occurrences sous `shell/e2e`, dont 109 dans `e2e/journeys` (helpers inclus)
et 6 dans les specs de PR. Parmi elles, **51 suivent immédiatement un `loginOidc(`**, et **78 appels
`spaGo`/`go`** passent un délai fixe en 3e argument. Il existe cinq copies de `spaGo`/`spaGoto`
(`j02/helpers.ts`, `j04/helpers.ts`, `j06/helpers.ts`, `j06b/helpers.ts`, réexport `j09/helpers.ts`).

**Files :**
- Modify : `shell/e2e/journeys/_fixtures/env.ts` (`waitForAppReady`, `spaGo`, `loginOidc` attend l'app)
- Modify : `shell/e2e/journeys/{j02,j04,j06,j06b}/helpers.ts` (copies de `spaGo`/`spaGoto` → réexports), `shell/e2e/journeys/t01/helpers.ts` (`go`), helpers `openAs`/`openBuilder`/`openRuntime` (`j04`, `j06`, `j06b`, `j12`, `j13`, `t01`, `t01b`)
- Modify : toutes les specs `e2e/journeys/**` sauf `t03/` et `t03b/` (retrait mécanique des attentes post-connexion et du 3e argument de `spaGo`/`go`)
- Create : `shell/scripts/check-e2e-waits.mjs`, `shell/scripts/check-e2e-waits.test.mjs`
- Modify : `shell/package.json` (`lint:e2e-waits`), `.github/workflows/ci.yml` (ajout au `node --test` de la tâche 9)

**Interfaces :**
- Consomme : `loginOidc(page, persona)` (existant).
- Produit :
  - `waitForAppReady(page: Page): Promise<void>` : `<main>` est visible et aucun `role=status` « Chargement » n'y reste.
  - `spaGo(page: Page, path: string): Promise<void>` : `pushState` + `popstate`, puis attente de l'URL, puis `waitForAppReady`.
  - `findWaits(source: string, file: string): { file: string; line: number; reasoned: boolean }[]` et
    `waitViolations(waits, { max: number, requireReason: boolean }): string[]`.
  - Constantes `MAX_WAITS` et `REQUIRE_REASON`, exportées par `check-e2e-waits.mjs`.
  - Le pragma `// e2e-wait-ok: <raison>`, sur la même ligne ou sur la ligne précédente.

- [ ] **Step 1 : écrire le test qui échoue**

`shell/scripts/check-e2e-waits.test.mjs` :

```js
// SPDX-License-Identifier: Apache-2.0
import { test } from "node:test";
import assert from "node:assert/strict";
import { findWaits, waitViolations } from "./check-e2e-waits.mjs";

const src = [
  "await page.waitForTimeout(800);",
  "// e2e-wait-ok: fenêtre d'observation du sondage (45 s)",
  "await page.waitForTimeout(95_000);",
  "await page.waitForTimeout(300); // e2e-wait-ok: GC CDP",
].join("\n");

test("repère chaque attente fixe et son pragma", () => {
  assert.deepEqual(
    findWaits(src, "a.ts").map((w) => [w.line, w.reasoned]),
    [[1, false], [3, true], [4, true]],
  );
});

test("au-delà du budget, échec", () => {
  const [v] = waitViolations(findWaits(src, "a.ts"), { max: 2, requireReason: false });
  assert.match(v, /3 waitForTimeout \(budget 2\)/);
});

test("pragma exigé : l'attente sans raison est nommée", () => {
  const v = waitViolations(findWaits(src, "a.ts"), { max: 20, requireReason: true });
  assert.deepEqual(v, ["a.ts:1 : waitForTimeout sans `// e2e-wait-ok: <raison>`"]);
});
```

- [ ] **Step 2 : lancer, constater l'échec**

Run : `cd shell && node --test scripts/check-e2e-waits.test.mjs` — attendu : FAIL (module absent).

- [ ] **Step 3 : implémenter le garde**

`shell/scripts/check-e2e-waits.mjs` :

```js
#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
//
// SHELL-11 : une attente fixe (`waitForTimeout`) masque une course au lieu de la
// résoudre. Budget décroissant lot après lot (couloir ETL v0.4) jusqu'à <= 20 ; chaque
// attente restante doit être une fenêtre d'observation VOULUE, déclarée par
// `// e2e-wait-ok: <raison>` (même ligne ou ligne précédente). Parcours manuel
// readdirSync (même patron que check-raw-colors.mjs).
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

export const MAX_WAITS = 115;
export const REQUIRE_REASON = false;
const PRAGMA = "// e2e-wait-ok:";

export function findWaits(source, file) {
  const lines = source.split("\n");
  const out = [];
  lines.forEach((text, i) => {
    if (!text.includes("waitForTimeout(")) return;
    const reasoned = text.includes(PRAGMA) || (i > 0 && lines[i - 1].trim().startsWith(PRAGMA));
    out.push({ file, line: i + 1, reasoned });
  });
  return out;
}

export function waitViolations(waits, { max, requireReason }) {
  const out = [];
  if (waits.length > max) out.push(`${waits.length} waitForTimeout (budget ${max}) : remplacer par une attente sur signal`);
  if (requireReason) {
    for (const w of waits) {
      if (!w.reasoned) out.push(`${w.file}:${w.line} : waitForTimeout sans \`${PRAGMA} <raison>\``);
    }
  }
  return out;
}

function walk(dir, out = []) {
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) walk(full, out);
    else if (full.endsWith(".ts")) out.push(full);
  }
  return out;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const waits = walk("e2e").flatMap((f) => findWaits(readFileSync(f, "utf8"), f));
  if (process.argv.includes("--count")) {
    console.log(waits.length);
    process.exit(0);
  }
  const violations = waitViolations(waits, { max: MAX_WAITS, requireReason: REQUIRE_REASON });
  if (violations.length) {
    console.error(violations.join("\n"));
    process.exit(1);
  }
  console.log(`waitForTimeout E2E : ${waits.length} (budget ${MAX_WAITS})`);
}
```

`package.json` : `"lint:e2e-waits": "node scripts/check-e2e-waits.mjs",`, et ajouter
`&& npm run lint:e2e-waits` à la fin de `lint`. `ci.yml` : l'étape de la tâche 9 devient
`- run: node --test scripts/check-e2e-quarantine.test.mjs scripts/check-e2e-waits.test.mjs`.

- [ ] **Step 4 : signaux partagés**

Dans `shell/e2e/journeys/_fixtures/env.ts` : remplacer `import type { Page } from "@playwright/test";`
par `import { expect, type Page } from "@playwright/test";`, ajouter `await waitForAppReady(page);` à la
fin de `loginOidc`, après `await me;`, puis ajouter :

```ts
// SHELL-11 : l'app est prête quand son repère <main> est rendu et qu'aucun état de
// chargement (LoadingState : role=status « Chargement… ») n'y reste — jamais un délai fixe.
export async function waitForAppReady(page: Page): Promise<void> {
  await expect(page.locator("main").first()).toBeVisible();
  await expect(
    page.locator("main").getByRole("status").filter({ hasText: /Chargement/ }),
  ).toHaveCount(0);
}

// Navigation client (pas de rechargement) : l'authentification OIDC du shell vit en
// mémoire, un `page.goto` la perd (finding j02-004). Attend l'URL puis l'app prête.
export async function spaGo(page: Page, path: string): Promise<void> {
  await page.evaluate((p) => {
    window.history.pushState({}, "", p);
    window.dispatchEvent(new PopStateEvent("popstate"));
  }, path);
  const want = new URL(path, "http://x");
  await page.waitForURL((u) => u.pathname === want.pathname && u.search === want.search);
  await waitForAppReady(page);
}
```

`common.loading` vaut « Chargement… » (`shell/src/i18n/catalog.fr.ts:192`, vérifié) ; les configurations
Playwright fixent `locale: "fr-FR"`.

Copies locales :
- `j02/helpers.ts` et `j04/helpers.ts` : supprimer la fonction `spaGo` locale et ajouter `export { spaGo } from "../_fixtures/env";`.
- `j06/helpers.ts` et `j06b/helpers.ts` : remplacer `spaGoto` par `export { spaGo as spaGoto } from "../_fixtures/env";`.
- `t01/helpers.ts` : `go(page, path, settleMs = 1500)` devient `go(page, path)` → `await spaGo(page, path);`.
- `j04/helpers.ts` : `openBuilder`/`openRuntime` deviennent `await loginOidc(page, persona); await spaGo(page, …);`.

- [ ] **Step 5 : retrait mécanique (hors `t03/`, `t03b/`, traités au lot W3)**

Script jetable, à ne pas committer, écrit dans le scratchpad :

```bash
cat > /home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/purge-waits.mjs <<'JS'
import { readFileSync, writeFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
const walk = (d, o = []) => { for (const e of readdirSync(d)) { const f = join(d, e);
  statSync(f).isDirectory() ? walk(f, o) : f.endsWith(".ts") && o.push(f); } return o; };
const WAIT = /^\s*await (?:s\.)?(?:page|cold)\.waitForTimeout\([\d_]+\);\s*$/;
let removedWaits = 0, strippedArgs = 0;
for (const f of walk("e2e/journeys").filter((f) => !/journeys\/t03b?\//.test(f))) {
  const lines = readFileSync(f, "utf8").split("\n");
  const out = [];
  for (const line of lines) {
    if (WAIT.test(line) && out.length && /await (loginOidc|openAs)\(/.test(out[out.length - 1])) { removedWaits++; continue; }
    const s = line.replace(/\b(spaGo|spaGoto|go)\((page|s\.page), ([^;]+?), [\d_]+\)/, (_m, fn, p, path) => { strippedArgs++; return `${fn}(${p}, ${path})`; });
    out.push(s);
  }
  writeFileSync(f, out.join("\n"));
}
console.log({ removedWaits, strippedArgs });
JS
cd shell && node /home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/purge-waits.mjs
```

Attendu : environ 37 attentes retirées (les 51 post-connexion, moins celles de `t03/` et `t03b/`) et
environ 70 arguments retirés. Relire le `git diff` à la main : une ligne qui retire un argument hors
appel `spaGo`/`go` est une erreur du script, à remettre.

- [ ] **Step 6 : vérifier la compilation et la collecte**

```bash
cd shell && npx playwright test -c playwright.journeys.config.ts --list | tail -1
npx eslint e2e && npx prettier --check e2e
node scripts/check-e2e-waits.mjs --count
```

Aucun `tsconfig` ne couvre `e2e/` : Playwright transpile sans vérifier les types. La collecte `--list`
compile chaque fichier, donc une erreur de syntaxe la fait échouer. Elle doit lister le même nombre de
tests qu'avant. Vérifier `grep -rnE "spaGo(to)?\([^)]*, [0-9_]+\)" e2e/journeys` : aucune sortie attendue. Le compte
tombe autour de 76. Poser `MAX_WAITS` à la valeur exacte affichée.

- [ ] **Step 7 : falsification du garde**

Poser temporairement `MAX_WAITS` à la valeur affichée moins 1 : `npm run lint:e2e-waits` doit
échouer. Remettre la valeur.

- [ ] **Step 8 : commit**

```bash
git add shell/e2e/journeys shell/scripts/check-e2e-waits.mjs shell/scripts/check-e2e-waits.test.mjs shell/package.json .github/workflows/ci.yml
git commit -m "test(shell): attentes sur signal partagées, budget de waitForTimeout outillé (SHELL-11)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11 : lot W1 des attentes — builder et administration (`j04`, `j08`, `j10`)

**Constats :** SHELL-11.

**Règles de remplacement** (communes aux lots W1 à W3). Toujours enregistrer l'attente **avant**
l'action qui la déclenche.

| Situation avant le `waitForTimeout` | Remplacement |
|---|---|
| clic « Enregistrer » d'un éditeur de config | `const saved = page.waitForResponse((r) => /\/v1\/configs(\/by-item)?\/[^/]+$/.test(new URL(r.url()).pathname) && r.request().method() === "PUT" && r.ok());` avant le clic, puis `await saved;` |
| `fill` d'un filtre ou d'une variable qui relance une requête de données | `await expect(<locator du résultat>).toContainText(<valeur attendue>)` (ou `.toHaveCount(n)`), qui reprend l'assertion qui suit |
| ouverture d'une route (`openRuntime`, `spaGoto`, `page.goto`) | rien : `spaGo` attend déjà ; après `page.goto` seul, `await waitForAppReady(page)` |
| clic qui ouvre un panneau, un onglet ou un dialogue | `await expect(page.getByRole("dialog" \| "tabpanel" \| …, { name })).toBeVisible()` |
| retour d'état local (Annuler, effacement d'un champ) | `await expect(<champ>).toHaveValue(<valeur>)` |
| fenêtre d'observation voulue (absence d'événement sur une durée, mesure CLS, GC) | garder, avec `// e2e-wait-ok: <raison précise>` |

**Files (lignes mesurées le 2026-12-06, à recaler après la tâche 10) :**
- Modify : `shell/e2e/journeys/j04/builder-ui.spec.ts:28,111,116` ; `wiring-ui.spec.ts:54,126,161,191` ; `form-map.spec.ts:22,26,150` ; `data-runtime.spec.ts:51,67,88,113,133,159` ; `keyboard.spec.ts:56,59` ; `rights-history.spec.ts:127`
- Modify : `shell/e2e/journeys/j08/admin-ui.spec.ts:25` ; `shell/e2e/journeys/j10/builder-ui.spec.ts:78`
- Modify : `shell/scripts/check-e2e-waits.mjs` (`MAX_WAITS`)

**Interfaces :**
- Consomme : `waitForAppReady`, `spaGo` (tâche 10).

- [ ] **Step 1 : budget d'abord (le test qui échoue)**

Dans `check-e2e-waits.mjs`, retrancher de `MAX_WAITS` le nombre de lignes listées ci-dessus (22).
`npm run lint:e2e-waits` échoue : c'est le test rouge du lot.

- [ ] **Step 2 : remplacer**

Pour chaque ligne, lire les 5 lignes qui précèdent et les 5 qui suivent, puis appliquer la règle du
tableau. Exemples imposés :

`j04/builder-ui.spec.ts:27-28` (avant) :

```ts
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await page.waitForTimeout(1500);
```

(après) :

```ts
    const saved = page.waitForResponse(
      (r) => /\/v1\/configs(\/by-item)?\/[^/]+$/.test(new URL(r.url()).pathname) && r.request().method() === "PUT" && r.ok(),
    );
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await saved;
```

`j04/data-runtime.spec.ts:112-113` (avant) :

```ts
    await page.getByLabel("Filtrer", { exact: true }).fill("Alpha");
    await page.waitForTimeout(2000);
```

(après : la ligne d'attente disparaît ; l'assertion qui suit, déjà présente, porte une attente
réessayée de 10 s par `expect`) :

```ts
    await page.getByLabel("Filtrer", { exact: true }).fill("Alpha");
```

Si l'assertion qui suit est un `expect(await locator.count()).toBe(n)` sans attente, la réécrire en
`await expect(locator).toHaveCount(n)`.

`j04/data-runtime.spec.ts:50-51` / `66-67` / `158-159` et `form-map.spec.ts:149-150` (après
`openRuntime`), `j08/admin-ui.spec.ts:24-25` et `j10/builder-ui.spec.ts:77-78` (après `spaGoto`) :
supprimer la ligne d'attente.

- [ ] **Step 3 : vérifier**

```bash
cd shell && npm run lint:e2e-waits && npx eslint e2e/journeys/j04 e2e/journeys/j08 e2e/journeys/j10 \
  && npx prettier --check e2e/journeys && npx playwright test -c playwright.journeys.config.ts --list e2e/journeys/j04 e2e/journeys/j08 e2e/journeys/j10 | tail -1
```

Attendu : garde vert au nouveau budget, collecte inchangée. Ces parcours sont rejoués sur stack réelle
par la nocturne (tâche 17). `j04/*` y figure, et un rouge y est réel.

- [ ] **Step 4 : commit**

```bash
git add shell/e2e/journeys/j04 shell/e2e/journeys/j08/admin-ui.spec.ts shell/e2e/journeys/j10/builder-ui.spec.ts shell/scripts/check-e2e-waits.mjs
git commit -m "test(shell): attentes sur signal dans les parcours builder et administration (SHELL-11)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12 : lot W2 des attentes — consultation, données, analytique, mobile (`j01`, `j02`, `j03`, `j05`, `j05b`, `j09b`, `j12`, `t01`, `t01b`)

**Constats :** SHELL-11.

**Files (lignes du 2026-12-06, à recaler) :**
- Modify : `j01/anonymous.spec.ts:127,133` (après `page.goto` : `await waitForAppReady(page)`, sauf si l'écran attendu est une erreur sans `<main>` ; dans ce cas, attendre le texte de l'erreur) ;
  `j02/reader-notifications.spec.ts:10,37` (ouverture de la cloche : `await expect(page.getByRole("dialog", { name: /Notifications/ })).toBeVisible()`, à vérifier contre le rôle réel de `NotificationBell`) ;
  `j02/reader-ui.spec.ts:129,183,206` (`openCard` → attendre le titre de l'item ouvert ; `cold.goto` → `waitForAppReady(cold)`) ;
  `j03/map-ui.spec.ts:110` (aperçu CSV : `expect` sur l'en-tête de colonne attendu) ;
  `j05b/helpers.ts:75` (après `page.goto` : `await waitForAppReady(page)`) ; `j05b/wizard-exec.spec.ts:73` (après « Créer » : `waitForResponse` sur `POST /v1/items` ou la création réelle observée dans le spec) ;
  `j05/sqllab-ui.spec.ts:116` (complétion CodeMirror : `await expect(page.locator(".cm-tooltip-autocomplete")).toBeVisible()`) ;
  `j09b/gateway-grafana.spec.ts:127` (Grafana : `await expect(page.locator("[data-testid='data-testid dashboard controls'], .dashboard-container").first()).toBeVisible({ timeout: 30_000 })`, sélecteur à vérifier sur l'image otel-lgtm 0.42) ;
  `j12/map-touch.spec.ts:105,131,139` (après geste : `await expect.poll(() => page.evaluate(readZoom)).not.toBe(before)`, avec la fonction de lecture de zoom déjà présente dans le spec) ;
  `t01/structure.spec.ts:122`, `t01/dialogs.spec.ts:134`, `t01b/export-tileset.spec.ts:48` (règle « panneau » ou « état local » du tableau de la tâche 11).
- Garder avec pragma : `j12/helpers.ts:199` (`// e2e-wait-ok: cadence d'un geste tactile CDP (30 ms entre touchMove)`).
- Modify : `shell/scripts/check-e2e-waits.mjs` (`MAX_WAITS`)

**Interfaces :** consomme `waitForAppReady`, `spaGo` (tâche 10) ; tableau de règles (tâche 11).

- [ ] **Step 1 : budget (rouge)** — retrancher 18 de `MAX_WAITS`. `npm run lint:e2e-waits` doit échouer.
- [ ] **Step 2 : remplacer**, en suivant la liste ci-dessus. Chaque sélecteur marqué « à vérifier » se
  vérifie dans `shell/src` (`grep -rn` du rôle ou de la classe) avant d'être écrit. Écrire dans le
  rapport de tâche le sélecteur réel retenu pour chacun.
- [ ] **Step 3 : vérifier**

```bash
cd shell && npm run lint:e2e-waits && npx eslint e2e/journeys && npx prettier --check e2e/journeys \
  && npx playwright test -c playwright.journeys.config.ts --list | tail -1
```

- [ ] **Step 4 : commit**

```bash
git add shell/e2e/journeys shell/scripts/check-e2e-waits.mjs
git commit -m "test(shell): attentes sur signal dans les parcours consultation, données et mobile (SHELL-11)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13 : lot W3 des attentes — specs de PR, résilience, performance ; budget final ≤ 20

**Constats :** SHELL-11 (≤ 20 au total, raison obligatoire).

**Files :**
- Modify : `shell/e2e/collect-offline.spec.ts:320` (après bascule serveur : `await expect.poll(() => <compteur d'outbox lu par le spec>).toBe(0)`) ;
  `shell/e2e/triptych-narrow.spec.ts:100-110` (boucle de sondage manuelle → `await expect.poll(async () => <mesure>, { timeout: <deadline actuelle> }).toBe(true)`) ;
  `shell/e2e/touch-map.spec.ts:78` (carte au repos : `await page.waitForFunction(() => !document.querySelector(".maplibregl-canvas")?.closest(".maplibregl-map")?.classList.contains("maplibregl-touch-zoom-rotate"))`, à défaut `// e2e-wait-ok: carte au repos avant la mesure de référence` si aucun signal n'existe) ;
  `shell/e2e/app-builder-delete-widget.spec.ts:21` (le commentaire dit que le délai attend « widget ajouté » : `await expect(<widget ajouté>).toBeVisible()`) ;
  `shell/e2e/map-editor-leak.spec.ts:13,26` (garder les deux : `// e2e-wait-ok: GC CDP avant mesure du tas` et `// e2e-wait-ok: stabilisation avant mesure du tas`) ;
  `journeys/t02/connectivity.spec.ts:230,314` (règles du tableau) ; `:22` et `:300` gardés avec pragma (durée de coupure simulée ; fenêtre d'absence de double enregistrement) ;
  `journeys/t02/session-import.spec.ts:17,94,111,131` gardés avec pragma (expiration de session et file de jobs arrêtée : le temps qui passe est la propriété testée) ;
  `journeys/t03/bigdata.spec.ts:238` (rendu de tuiles : `await page.waitForFunction(() => (window as any).__gsMapIdle === true)` si le spec dispose d'un tel drapeau, sinon `expect.poll` sur le nombre de tuiles chargées lu dans les requêtes réseau déjà interceptées par le spec) ;
  `journeys/t03/bundle.spec.ts:69,89`, `t03/polling.spec.ts:42,60,73,137`, `t03/vitals.spec.ts:134,148,157,166`, `t03b/ui-perf.spec.ts:79,94,130,152` (post-connexion : supprimer ; `loginOidc` attend désormais l'app) ;
  `t03/polling.spec.ts:24,44,67,87`, `t03/vitals.spec.ts:41,76`, `t03b/ui-perf.spec.ts:39` gardés avec pragma (GC CDP, fenêtres d'observation du sondage de 100 s, 95 s et 2 s, fenêtre CLS après stabilisation).
- Modify : `shell/scripts/check-e2e-waits.mjs` (`MAX_WAITS = 20`, `REQUIRE_REASON = true`)

**Interfaces :** consomme le tableau de règles (tâche 11).

- [ ] **Step 1 : budget final (rouge)**

`MAX_WAITS = 20`, `REQUIRE_REASON = true`. `npm run lint:e2e-waits` doit échouer en listant chaque
attente sans pragma.

- [ ] **Step 2 : remplacer et annoter** selon la liste ci-dessus. Chaque pragma nomme la propriété
  mesurée, jamais un « pour laisser le temps ».
- [ ] **Step 3 : vérifier, specs de PR exécutées**

```bash
cd shell && npm run lint:e2e-waits && node scripts/check-e2e-waits.mjs --count   # ≤ 20
npx playwright test e2e/collect-offline.spec.ts e2e/triptych-narrow.spec.ts e2e/app-builder-delete-widget.spec.ts \
  e2e/map-editor-leak.spec.ts --project=chromium --repeat-each=3
npx playwright test e2e/touch-map.spec.ts --project=mobile-touch --project=tablet-touch --repeat-each=3
npx eslint e2e && npx prettier --check e2e && npx playwright test -c playwright.journeys.config.ts --list | tail -1
```

Attendu : ≤ 20 attentes, toutes avec une raison ; les specs de PR vertes trois fois de suite à
`retries: 0`. Un rouge intermittent se corrige ou part en quarantaine (tâche 9), jamais en réessai.

- [ ] **Step 4 : commit**

```bash
git add shell/e2e shell/scripts/check-e2e-waits.mjs
git commit -m "test(shell): au plus 20 attentes fixes, chacune justifiée (SHELL-11)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 14 : `bug()` dont le défaut est fermé → `test()` (V10)

**Constats :** V10 (feuille de route § 2). Les 20 `bug()` restants de `shell/e2e/journeys` ont été triés
contre le code au 2026-12-06 (HEAD `5fdaa877`). La « Relecture V10 » du backlog affirme qu'ils sont
déjà des `test()` : c'est faux (piège n°12). **14 sont fermés dans le code.** Cette tâche les bascule et
réécrit ceux dont le corps est périmé. Les 3 défauts ouverts de taille S sont corrigés en tâches 15-16,
les 3 de taille M+ partent en quarantaine (tâche 16).

| id | fichier | décision |
|---|---|---|
| j13-007, j13-005 | `j13/sharing-ui.spec.ts` | fermé → `test(` |
| j11-007 | `j11/copilot-ui.spec.ts` | fermé → `test(` |
| j08-009 | `j08/admin-ui.spec.ts` | fermé → `test(` |
| j08-012 | `j08/admin-ui.spec.ts` | fermé, corps périmé : la colonne « Utilisateur » affiche le nom de l'acteur, la cellule `item/<id>` n'existe plus → réécrit |
| j08b-004 | `j08b/admin-tools-api.spec.ts` | fermé → `test(` |
| j08b-002 | `j08b/quotas-api.spec.ts` | fermé → `test(` |
| j02-005 | `j02/reader-api.spec.ts` | fermé → `test(` |
| j07-016 | `j07/metadata-masking-api.spec.ts` | fermé → `test(` |
| j05-009 | `j05/export-api.spec.ts` | fermé → `test(` (saut `unzip` déjà présent) |
| j03-002 | `j03/map-ui.spec.ts` | fermé → `test(` ; le commentaire « Bloqué par j03-002… » est périmé et disparaît |
| j05b-006 | `j05b/exports.spec.ts` | fermé, corps périmé : le message est `USER_EXPORT_UNAVAILABLE` (`core/app/export/jobs.py:146`), le `.defer()` manuel par `docker exec` est inutile depuis P01 → réécrit |
| j09b-011 | `j09b/reports.spec.ts` | fermé en code (`S3_PUBLIC_ENDPOINT_URL`) ; dépend du déploiement → `test(` + saut sans `AUDIT_PUBLIC_S3` |
| t03b-002 | `t03b/pipeline-volume.spec.ts` | fermé par les tâches 4-5 si `etl-worker` tourne à concurrence ≥ 2 → `test(` + saut sinon, titre corrigé |

**Files :**
- Create : `shell/scripts/flip-bug-specs.mjs` (outil jetable, supprimé dans la même tâche)
- Modify : les 11 fichiers de spec du tableau ci-dessus

**Interfaces :**
- Consomme : `bug` (`shell/e2e/journeys/_fixtures/verify.ts:9`), `test.fixme` hors `AUDIT_VERIFY`.
- Produit : plus aucun `bug(` dans ces 11 fichiers pour les ids listés. Les tâches 15 et 16 traitent
  les 6 restants.

- [ ] **Step 1 : constat (rouge)**

```bash
cd shell && grep -rn "bug(" e2e/journeys --include=*.spec.ts | wc -l
```

Attendu : `20`.

- [ ] **Step 2 : outil de bascule**

`shell/scripts/flip-bug-specs.mjs` :

```js
// Outil jetable (tâche 14) : remplace `bug(` par `test(` pour les ids donnés, puis retire
// l'import de `bug` si le fichier n'en contient plus.
import { readFileSync, writeFileSync } from "node:fs";

const FLIPS = {
  "e2e/journeys/j13/sharing-ui.spec.ts": ["j13-007", "j13-005"],
  "e2e/journeys/j11/copilot-ui.spec.ts": ["j11-007"],
  "e2e/journeys/j08/admin-ui.spec.ts": ["j08-009", "j08-012"],
  "e2e/journeys/j08b/admin-tools-api.spec.ts": ["j08b-004"],
  "e2e/journeys/j08b/quotas-api.spec.ts": ["j08b-002"],
  "e2e/journeys/j02/reader-api.spec.ts": ["j02-005"],
  "e2e/journeys/j07/metadata-masking-api.spec.ts": ["j07-016"],
  "e2e/journeys/j05/export-api.spec.ts": ["j05-009"],
  "e2e/journeys/j03/map-ui.spec.ts": ["j03-002"],
  "e2e/journeys/j05b/exports.spec.ts": ["j05b-006"],
  "e2e/journeys/j09b/reports.spec.ts": ["j09b-011"],
  "e2e/journeys/t03b/pipeline-volume.spec.ts": ["t03b-002"],
};

for (const [file, ids] of Object.entries(FLIPS)) {
  let src = readFileSync(file, "utf8");
  for (const id of ids) {
    const re = new RegExp(`\\bbug\\((\\s*)"${id} :`);
    if (!re.test(src)) throw new Error(`${file} : bug("${id} : introuvable`);
    src = src.replace(re, `test($1"${id} :`);
  }
  if (!/\bbug\(/.test(src)) src = src.replace(/^import \{ bug \} from "\.\.\/_fixtures\/verify";\n/m, "");
  writeFileSync(file, src);
}
```

Run : `cd shell && node scripts/flip-bug-specs.mjs && rm scripts/flip-bug-specs.mjs`
Attendu : aucune sortie, aucune exception. (12 fichiers listés : `j08/admin-ui` porte deux ids.)

- [ ] **Step 3 : réécrire les corps périmés**

`e2e/journeys/j08/admin-ui.spec.ts`, test j08-012 : remplacer la ligne
`await expect(page.getByRole("cell", { name: \`item/${tag}-ui\` })).toBeVisible();` par :

```ts
      await expect(page.getByRole("cell", { name: "audit-creator" }).first()).toBeVisible();
```

`e2e/journeys/j05b/exports.spec.ts`, test j05b-006 : remplacer le commentaire d'en-tête (5 lignes
« Finding j05b-006 … KeyError au lieu du message. ») et le corps par :

```ts
  // j05b-006 (fermé) : un export-worker qui ne joint pas le cœur échoue vite avec
  // USER_EXPORT_UNAVAILABLE (core/app/export/jobs.py:146), jamais une trace Playwright.
  test(
    "j05b-006 : un export qui ne peut pas joindre le cœur échoue vite avec un message exploitable",
    async () => {
      test.setTimeout(150_000);
      const creator = await apiFor("creator");
      const r = await creator.send("POST", "/v1/export", { itemId: seed.eventsItem, format: "png" });
      expect(r.status).toBe(202);
      let job: any;
      for (let k = 0; k < 40; k++) {
        job = (await creator.get(`/v1/export/jobs/${r.body.jobId}`)).body;
        if (job.status === "done" || job.status === "error") break;
        await new Promise((res) => setTimeout(res, 3000));
      }
      // Stack dont le cœur est joignable depuis export-worker : rien à vérifier ici.
      test.skip(job.status === "done", "cœur joignable depuis export-worker (stack configurée)");
      expect(job.status).toBe("error");
      expect(job.error ?? "").toContain("L'export n'est pas disponible");
      expect(job.error ?? "").not.toMatch(/wait_for_selector|Call log/);
    },
  );
```

Si `execFileSync` et `psql` ne sont plus utilisés ailleurs dans le fichier, ESLint
(`@typescript-eslint/no-unused-vars`) les signale : retirer leur import.

`e2e/journeys/j09b/reports.spec.ts`, test j09b-011 : ajouter en première ligne du corps :

```ts
    // Joignable « hors Docker » = propriété du déploiement (S3_PUBLIC_ENDPOINT_URL public) ;
    // la stack locale signe sur localhost:9000, que l'assertion refuse à juste titre.
    test.skip(!process.env.AUDIT_PUBLIC_S3, "stack sans hôte S3 public (AUDIT_PUBLIC_S3)");
```

`e2e/journeys/t03b/pipeline-volume.spec.ts`, test t03b-002 : le titre devient
`"t03b-002 : un export de 50k lignes n'attend pas la fin d'un writer.collection de 50k lignes (etl-worker à concurrence ≥ 2)"`,
et la première ligne du corps :

```ts
      test.skip(
        Number(process.env.CORE_ETL_WORKER_CONCURRENCY ?? "1") < 2,
        "etl-worker à concurrence 1 : les runs sont sérialisés par construction (tâche 5)",
      );
```

`e2e/journeys/j03/map-ui.spec.ts`, test j03-002 : supprimer les deux lignes de commentaire
« Bloqué par j03-002 (présigné 500)… Attendu : navigation vers /maps/<id>. »

- [ ] **Step 4 : vérifier**

```bash
cd shell && grep -rn "bug(" e2e/journeys --include=*.spec.ts | wc -l     # 6
npx eslint e2e/journeys && npx prettier --check e2e/journeys
npx playwright test -c playwright.journeys.config.ts --list e2e/journeys/j13 e2e/journeys/j08 e2e/journeys/j05b \
  e2e/journeys/j09b e2e/journeys/t03b e2e/journeys/j03 | tail -1
```

Attendu : `6` (j09b-009, j10-006, j06-010, j13-009, t03-006, t03-009) ; lint et format verts ;
collecte sans erreur. Les parcours ne s'exécutent pas ici (stack requise). La première nuit de la
tâche 17 fait office de preuve d'exécution : un `test()` rouge y est un défaut réel.

- [ ] **Step 5 : commit**

```bash
git add shell/e2e/journeys
git commit -m "test(shell): 14 parcours bug() dont le défaut est fermé deviennent test() (V10)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 15 : j09b-009 — l'évaluation d'alerte `pending` périmée est close en erreur

**Constats :** V10 (bug `j09b/recovery.spec.ts:136`, ouvert, taille S).

**Vérifié dans le code :**
- `list_due_rules` (`core/app/alerts/repository.py:155-190`) voit une évaluation `pending` vieille de
  plus de `_PENDING_RECLAIM_MINUTES` (60). Il ajoute la règle à `due`, et
  `sweep_alert_rules_task` (`core/app/alerts/jobs.py:629`) crée une nouvelle évaluation. L'ancienne
  reste `pending` à jamais dans l'historique.
- Le volet pipeline du même test est déjà couvert : `pipelines_repo.reclaim_stuck_runs` est appelé
  au balayage (`jobs.py:543`). La tâche 2 clôt en plus tout run orphelin d'un enfant tué.

**Piège :** clore en `error` crée une ligne terminale. Or `_previous_terminal_evaluation`
(`jobs.py:61`) prend la première ligne terminale comme « état précédent ». Une règle `firing → (périmée)
→ firing` serait alors vue comme `error → firing` et re-notifierait. Le marqueur d'erreur doit donc
être ignoré par ce parcours.

**Files :**
- Modify : `core/app/alerts/repository.py` (constante + clôture dans `list_due_rules`)
- Modify : `core/app/alerts/jobs.py:61-82` (`_previous_terminal_evaluation` ignore le marqueur)
- Test : `core/tests/test_alert_repository.py`, `core/tests/test_alert_sweep.py`
- Modify : `shell/e2e/journeys/j09b/recovery.spec.ts:134-150` (`bug(` → `test(`, commentaire)

**Interfaces :**
- Produit : `STALE_EVALUATION_ERROR: str` (`app.alerts.repository`). `list_due_rules` peut désormais
  modifier des lignes : l'appelant commit, comme le fait déjà `sweep_alert_rules_task`.

- [ ] **Step 1 : tests qui échouent**

Dans `core/tests/test_alert_repository.py`, après `test_list_due_rules_reclaims_a_stuck_pending_evaluation` :

```python
def test_list_due_rules_closes_the_stale_pending_evaluation_it_reclaims():
    Session = _make_session()
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="alice",
            email=None,
            first_name="",
            last_name="",
        )
        rule_id = _seed_alert_rule(s, tenant_id=tenant.id, owner_id=user.id)
        stale = alerts_repo.create_evaluation(s, tenant_id=tenant.id, alert_rule_item_id=rule_id)
        stale.created_at = datetime.now(UTC) - timedelta(minutes=120)
        s.commit()

        assert (rule_id, tenant.id) in alerts_repo.list_due_rules(s)
        s.commit()
        s.expire_all()

        closed = s.get(type(stale), stale.id)
        assert closed.state == "error"
        assert closed.error == alerts_repo.STALE_EVALUATION_ERROR


def test_list_due_rules_leaves_a_recent_pending_evaluation_alone():
    Session = _make_session()
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="alice",
            email=None,
            first_name="",
            last_name="",
        )
        rule_id = _seed_alert_rule(s, tenant_id=tenant.id, owner_id=user.id)
        recent = alerts_repo.create_evaluation(s, tenant_id=tenant.id, alert_rule_item_id=rule_id)
        s.commit()

        assert (rule_id, tenant.id) not in alerts_repo.list_due_rules(s)
        s.expire_all()
        assert s.get(type(recent), recent.id).state == "pending"
```

Dans `core/tests/test_alert_sweep.py`, après `test_previous_terminal_state_skips_stuck_pending_rows_after_reclaim` :

```python
def test_previous_terminal_state_skips_an_evaluation_closed_as_stale():
    # j09b-009 : la ligne périmée close en `error` par list_due_rules n'est pas un état
    # réel de la règle ; firing -> (périmée) -> firing ne doit pas compter comme transition.
    from types import SimpleNamespace

    history = [
        SimpleNamespace(id="cur", state="pending", error=None),
        SimpleNamespace(id="old", state="error", error=alerts_repo.STALE_EVALUATION_ERROR),
        SimpleNamespace(id="real", state="firing", error=None),
    ]
    assert alert_jobs._previous_terminal_state(history, current_evaluation_id="cur") == "firing"


def test_previous_terminal_state_keeps_a_real_error():
    from types import SimpleNamespace

    history = [
        SimpleNamespace(id="cur", state="pending", error=None),
        SimpleNamespace(id="old", state="error", error="dataset introuvable"),
    ]
    assert alert_jobs._previous_terminal_state(history, current_evaluation_id="cur") == "error"
```

- [ ] **Step 2 : constater l'échec**

Run : `cd core && uv run pytest tests/test_alert_repository.py tests/test_alert_sweep.py -q -k "stale or real_error"`
Attendu : FAIL (`AttributeError: module 'app.alerts.repository' has no attribute 'STALE_EVALUATION_ERROR'`).
Ces tests tournent sur SQLite en mémoire : aucune base postgis n'est requise.

- [ ] **Step 3 : implémenter**

`core/app/alerts/repository.py`, à côté de `_PENDING_RECLAIM_MINUTES` :

```python
# j09b-009 : message posé sur une évaluation `pending` périmée que le balayage clôt avant d'en
# créer une nouvelle. Ignoré par _previous_terminal_evaluation (app.alerts.jobs) : ce n'est pas
# un état réel de la règle.
STALE_EVALUATION_ERROR = "évaluation interrompue (worker arrêté), reprise par le balayage"
```

Dans `list_due_rules`, la branche `pending` devient :

```python
        if latest.state == "pending":
            if (now - created_at) < timedelta(minutes=_PENDING_RECLAIM_MINUTES):
                continue
            latest.state = "error"
            latest.error = STALE_EVALUATION_ERROR
            due.append((item_id, tenant_id))
            continue
```

et la docstring gagne la phrase :
`Clôt en "error" (STALE_EVALUATION_ERROR) l'évaluation pending périmée qu'il reprend ; l'appelant commit.`

`core/app/alerts/jobs.py`, dans `_previous_terminal_evaluation`, après le test `_TERMINAL_STATES` :

```python
        if evaluation.error == alerts_repo.STALE_EVALUATION_ERROR:
            continue
```

(`alerts_repo` est déjà importé dans `jobs.py` : `from app.alerts import repository as alerts_repo`,
cf. son usage ligne 636 ; à vérifier, sinon ajouter l'import.)

- [ ] **Step 4 : vérifier**

```bash
cd core && uv run pytest tests/test_alert_repository.py tests/test_alert_sweep.py tests/test_alert_jobs.py -q
uv run ruff check app/alerts tests/test_alert_repository.py tests/test_alert_sweep.py && uv run ruff format --check app/alerts
```

Attendu : tout vert.

- [ ] **Step 5 : basculer le parcours**

`shell/e2e/journeys/j09b/recovery.spec.ts` : le commentaire « Finding j09b-009 : le balayage ne ferme
pas la ligne périmée… » devient
`// j09b-009 (fermé) : reclaim_stuck_runs et list_due_rules closent en erreur la ligne périmée qu'ils reprennent.`,
et `bug(` devient `test(`. Si plus aucun `bug(` ne reste dans le fichier, retirer l'import de `bug`.

```bash
cd shell && npx eslint e2e/journeys/j09b && npx playwright test -c playwright.journeys.config.ts --list e2e/journeys/j09b | tail -1
```

- [ ] **Step 6 : commit**

```bash
git add core/app/alerts/repository.py core/app/alerts/jobs.py core/tests/test_alert_repository.py \
  core/tests/test_alert_sweep.py shell/e2e/journeys/j09b/recovery.spec.ts
git commit -m "fix(core): l'évaluation d'alerte pending périmée est close en erreur à la reprise (j09b-009)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 16 : j10-006 et j06-010 corrigés ; j13-009, t03-006, t03-009 en ticket et quarantaine

**Constats :** V10, QDC-07.

**Vérifié dans le code :**
- **j10-006** : `NavigationPanel.tsx:68-77` retire et met à jour par `m.id`, avec `key={m.id}`. Le
  modèle `Message` du cœur n'a pas de champ `id`, donc il est perdu à l'enregistrement. Après
  rechargement, toutes les actions ont `id === undefined`, et en retirer une les retire toutes.
  Correctif côté shell : l'index dans la liste est l'identité. Ce panneau est le seul consommateur.
  `ActionsPanel` gère ses propres messages et n'est pas concerné.
- **j06-010** : `DomainBar.tsx:21-31`. L'entrée verrouillée est un `<span aria-disabled>` avec un
  `title` natif seulement : pas de `tabIndex`, et une description invisible des technologies
  d'assistance.
- **j13-009** : l'Administrateur ne peut ni dépublier (403) ni voir (404) les items d'autrui. C'est
  une **décision produit** (modération), taille M+ → ticket + quarantaine.
- **t03-006** : marge du bundle. Le seuil est 640 Ko, le mesuré 635,4 Ko ; la marge de 5 % exige
  ≤ 608 Ko. Chantier de découpage, taille M+ → ticket + quarantaine.
- **t03-009** : `MAX_TILE_FEATURES = 5000` (`core/app/features/tiles.py:49`). Le plafond par tuile
  écrase la densité à z5. Il faut un rendu agrégé (binning ou overview), taille M+ → ticket +
  quarantaine.

**Files :**
- Modify : `shell/src/builder/NavigationPanel.tsx:68-125`
- Test : `shell/src/builder/NavigationPanel.test.tsx`
- Modify : `shell/src/shell/chrome/DomainBar.tsx:21-31`
- Test : `shell/src/shell/chrome/DomainBar.test.tsx`
- Modify : `shell/e2e/journeys/j10/builder-ui.spec.ts:52-66`, `shell/e2e/journeys/j06/etl-disabled-ui.spec.ts:74-82`
- Modify : `shell/e2e/journeys/j13/sharing-api.spec.ts:258-271`, `shell/e2e/journeys/t03/bundle.spec.ts:44-52`,
  `shell/e2e/journeys/t03/bigdata.spec.ts:198-217`
- Modify : `shell/e2e/quarantine.json` (3 entrées)
- Modify : `docs/revue/2026-09-04-backlog.md` (3 entrées REV ajoutées en fin de fichier + compteur du sommaire)

**Interfaces :**
- Consomme : `QuarantineEntry` (tâche 9) ; `npm run lint:e2e-quarantine` (tâche 9).
- Produit : plus aucun `bug(` dans `shell/e2e/journeys` (`grep` → 0).

- [ ] **Step 1 : tests vitest qui échouent**

`shell/src/builder/NavigationPanel.test.tsx`, à la fin :

```tsx
test("j10-006 : retirer une action rechargée sans id ne retire que celle-ci", async () => {
  // Le cœur ne persiste pas Message.id : après rechargement, toutes les actions ont id undefined.
  const page = pageWithMap();
  page.onEnter = [
    { from: "p1", event: "enter", to: "m1", action: "flyTo", payload: { center: [1, 2] } },
    { from: "p1", event: "enter", to: "m1", action: "flyTo", payload: { center: [3, 4] } },
  ] as Page["onEnter"];
  const onPageChange = vi.fn();
  render(
    <NavigationPanel
      navigationMode="story"
      onNavigationModeChange={vi.fn()}
      page={page}
      onPageChange={onPageChange}
    />,
  );
  await userEvent.click(screen.getByRole("button", { name: "Retirer l'action 1" }));
  const updated = onPageChange.mock.calls[0][0] as Page;
  expect(updated.onEnter).toHaveLength(1);
  expect(updated.onEnter?.[0].payload).toEqual({ center: [3, 4] });
});

test("j10-006 : modifier la condition d'une action sans id ne touche qu'elle", async () => {
  const page = pageWithMap();
  page.onEnter = [
    { from: "p1", event: "enter", to: "m1", action: "flyTo" },
    { from: "p1", event: "enter", to: "m1", action: "flyTo" },
  ] as Page["onEnter"];
  const onPageChange = vi.fn();
  render(
    <NavigationPanel
      navigationMode="story"
      onNavigationModeChange={vi.fn()}
      page={page}
      onPageChange={onPageChange}
    />,
  );
  await userEvent.type(screen.getByLabelText("Condition de l'action 2"), "x");
  const updated = onPageChange.mock.calls[0][0] as Page;
  expect(updated.onEnter?.[0].when).toBeUndefined();
  expect(updated.onEnter?.[1].when).toBe("x");
});
```

`shell/src/shell/chrome/DomainBar.test.tsx`, à la fin :

```tsx
test("j06-010 : un domaine verrouillé est atteignable au clavier et décrit", () => {
  renderBar({ ...BASE_PROFILE, capabilities: { ...BASE_PROFILE.capabilities, etlEnabled: false } });
  const locked = screen.getByText("Automatisation");
  expect(locked).toHaveAttribute("tabindex", "0");
  expect(locked).toHaveAttribute("aria-disabled", "true");
  expect(locked).toHaveAccessibleDescription("Désactivé sur cette instance — voir un administrateur.");
});
```

Run : `cd shell && npx vitest run src/builder/NavigationPanel.test.tsx src/shell/chrome/DomainBar.test.tsx`
Attendu : 3 FAIL. Les deux premiers échouent sur `Unable to find … "Retirer l'action 1"` : les
libellés portent `undefined`. Le troisième échoue sur `tabindex` absent. (Si `etlEnabled: false`
retire Automatisation au lieu de la verrouiller, prendre la capacité qui la verrouille dans
`navigableDomains`, `shell/src/auth/capabilities.ts`.)

- [ ] **Step 2 : implémenter j10-006**

`shell/src/builder/NavigationPanel.tsx` :

```tsx
  // j10-006 : l'index est l'identité d'une action d'entrée. Message.id n'est pas persisté par
  // le cœur, toutes les actions rechargées ont id undefined.
  function remove(index: number) {
    onPageChange({ ...page, onEnter: onEnter.filter((_, i) => i !== index) });
  }
  function updateWhen(index: number, when: string) {
    onPageChange({
      ...page,
      onEnter: onEnter.map((m, i) => (i === index ? { ...m, when: when || undefined } : m)),
    });
  }
```

Dans le rendu, `onEnter.map((m) => {` devient `onEnter.map((m, index) => {`, puis :
- `key={m.id}` devient `key={index}` ;
- `aria-label={t("navigationPanel.removeActionAria", { id: m.id })}` devient `{ id: index + 1 }` ;
- `onClick={() => remove(m.id)}` devient `onClick={() => remove(index)}` ;
- `aria-label={t("navigationPanel.conditionAria", { id: m.id })}` devient `{ id: index + 1 }` ;
- `onChange={(e) => updateWhen(m.id, e.target.value)}` devient `updateWhen(index, e.target.value)`.

`add()` garde `id: crypto.randomUUID()` (inoffensif, et lu ailleurs par le runtime de storytelling).

- [ ] **Step 3 : implémenter j06-010**

`shell/src/shell/chrome/DomainBar.tsx`, branche `locked` :

```tsx
        if (state === "locked") {
          const hintId = `domain-locked-${domain.id}`;
          return (
            <span
              key={domain.id}
              tabIndex={0}
              aria-disabled="true"
              aria-describedby={hintId}
              title={t("locked.capabilityOff")}
              className="px-3 py-2 text-sm text-ink-3 opacity-45"
            >
              {t(domain.labelKey)}
              <span id={hintId} className="sr-only">
                {t("locked.capabilityOff")}
              </span>
            </span>
          );
        }
```

Run : `cd shell && npx vitest run src/builder/NavigationPanel.test.tsx src/shell/chrome/DomainBar.test.tsx`
Attendu : PASS. **Falsification** (piège n°10) : remettre `key={m.id}`/`m.id` dans `remove`, constater
que le premier test échoue, puis restaurer.

Attention : `getByText("Automatisation")` des autres tests vise désormais un `<span>` qui contient
aussi le texte d'indice. Si un test existant échoue sur `getByText` exact, passer à
`getByText("Automatisation", { exact: false })`, ou cibler `getByRole("link")` pour les domaines
non verrouillés.

- [ ] **Step 4 : basculer j10-006 et j06-010**

`j10/builder-ui.spec.ts` : le commentaire « FINDING j10-006 : … les retire toutes. » devient
`// j10-006 (fermé) : NavigationPanel identifie une action d'entrée par son index.`, et `bug(`
devient `test(`. `j06/etl-disabled-ui.spec.ts` : le commentaire devient
`// j06-010 (fermé) : entrée verrouillée focalisable, décrite par aria-describedby.`, et `bug(`
devient `test(`. Retirer l'import de `bug` des fichiers qui n'en ont plus.

- [ ] **Step 5 : tickets REV des trois défauts M+**

Numérotation : `grep -o "^### REV-[0-9]*" docs/revue/2026-09-04-backlog.md | sort -t- -k2 -n | tail -1`.
Au 2026-12-06, le dernier est `REV-403`. Prendre les trois numéros libres suivants **au moment du
commit** : un autre couloir peut en avoir pris entre-temps. Ci-dessous, `REV-A`, `REV-B` et `REV-C`
désignent ces trois numéros ; les remplacer par les numéros réels dans le backlog, dans
`quarantine.json` et dans les specs.

Ajouter à la fin de `docs/revue/2026-09-04-backlog.md` :

```markdown
### REV-A — j13-009 : l'Administrateur ne modère pas les items d'autrui — impact Sérieux — coût 1
- **Preuve / source :** `shell/e2e/journeys/j13/sharing-api.spec.ts` (constat j13-009 : 403 sur la dépublication, 404 sur un item privé d'autrui).
- **Correctif minimal recommandé :** décision produit d'abord. Soit un privilège de modération (`items.moderate`) qui ouvre dépublication et suppression, soit le refus documenté. Puis `decide()` et un test par rôle.
- **État :** ouvert (2026-12-06, plan `2026-12-06-v04-e-etl-isole-reel-ci.md` tâche 16) — en quarantaine E2E (`shell/e2e/quarantine.json`).

### REV-B — t03-006 : charge initiale du shell sans marge sous le seuil de bundle — impact Confort — coût 1
- **Preuve / source :** `shell/e2e/journeys/t03/bundle.spec.ts` ; mesuré 635,4 Ko pour un seuil `shell/.bundle-size-threshold` de 640 Ko (5 % de marge = 608 Ko).
- **Correctif minimal recommandé :** sortir de la charge initiale ≥ 28 Ko (catalogue i18n, kit, icônes), puis abaisser le seuil.
- **État :** ouvert (2026-12-06, plan `2026-12-06-v04-e-etl-isole-reel-ci.md` tâche 16) — en quarantaine E2E.

### REV-C — t03-009 : densité fausse à petite échelle (plafond de 5000 entités par tuile) — impact Sérieux — coût 2
- **Preuve / source :** `core/app/features/tiles.py:49` (`MAX_TILE_FEATURES = 5000`) ; `shell/e2e/journeys/t03/bigdata.spec.ts` (50k et 500k rendus quasi identiques à z5).
- **Correctif minimal recommandé :** à petite échelle, servir une tuile agrégée (binning ARC-22 déjà livré pour les couches qui l'activent) au lieu d'un échantillon plafonné.
- **État :** ouvert (2026-12-06, plan `2026-12-06-v04-e-etl-isole-reel-ci.md` tâche 16) — en quarantaine E2E.
```

Mettre à jour la ligne de compteurs du sommaire (en tête du fichier) avec
`scripts/revue/count-backlog-etat.sh docs/revue/2026-09-04-backlog.md`. Ajouter au-dessus une ligne
datée `(2026-12-06, couloir ETL v0.4 tâche 16 : REV-A/B/C ajoutées, ouvertes.)`, avec les numéros
réels.

- [ ] **Step 6 : basculer les trois specs et les mettre en quarantaine**

Dans `j13/sharing-api.spec.ts`, `t03/bundle.spec.ts` et `t03/bigdata.spec.ts`, remplacer `bug(` par
`test(` pour j13-009, t03-006 et t03-009. Remplacer aussi le commentaire « Finding … » par
`// REV-A (ouvert, en quarantaine) : …`, en gardant la phrase de constat et avec le numéro réel.
Retirer l'import de `bug` des fichiers qui n'en ont plus.

`shell/e2e/quarantine.json` :

```json
{
  "entries": [
    {
      "file": "e2e/journeys/j13/sharing-api.spec.ts",
      "title": "j13-009 : l'Administrateur peut dépublier un item publié par un autre utilisateur",
      "owner": "tanguy",
      "since": "2026-12-06",
      "ticket": "REV-A",
      "reason": "décision produit de modération attendue"
    },
    {
      "file": "e2e/journeys/t03/bundle.spec.ts",
      "title": "t03-006 : la charge initiale garde 5 % de marge sous le seuil",
      "owner": "tanguy",
      "since": "2026-12-06",
      "ticket": "REV-B",
      "reason": "635,4 Ko mesurés, 608 Ko exigés"
    },
    {
      "file": "e2e/journeys/t03/bigdata.spec.ts",
      "title": "t03-009 : la densité rendue à z5 distingue 50k de 500k entités",
      "owner": "tanguy",
      "since": "2026-12-06",
      "ticket": "REV-C",
      "reason": "plafond MAX_TILE_FEATURES sans tuile agrégée"
    }
  ]
}
```

`since` = la date réelle du commit, pas celle du plan. **Conséquence voulue :** au 15e jour,
`lint:e2e-quarantine` échoue. Les trois tickets doivent être tranchés (corrigés, ou test supprimé
avec la décision consignée) avant cette échéance. Signalé au contrôleur dans les Écarts.

- [ ] **Step 7 : vérifier**

```bash
cd shell && grep -rn "bug(" e2e/journeys --include=*.spec.ts | wc -l      # 0
npm run lint:e2e-quarantine && node --test scripts/check-e2e-quarantine.test.mjs
npx vitest run src/builder/NavigationPanel.test.tsx src/shell/chrome/DomainBar.test.tsx
npx eslint src/builder src/shell/chrome e2e/journeys && npx prettier --check src/builder src/shell/chrome e2e
npx playwright test -c playwright.journeys.config.ts --list e2e/journeys/j13 e2e/journeys/t03 | grep -c "j13-009\|t03-006\|t03-009"   # 0 (exclus par grepInvert)
```

Attendu : `0` `bug(` ; quarantaine valide ; vitest vert ; les 3 tests quarantainés sont absents de
la collecte.

- [ ] **Step 8 : commit**

```bash
git add shell/src/builder/NavigationPanel.tsx shell/src/builder/NavigationPanel.test.tsx \
  shell/src/shell/chrome/DomainBar.tsx shell/src/shell/chrome/DomainBar.test.tsx \
  shell/e2e/journeys shell/e2e/quarantine.json docs/revue/2026-09-04-backlog.md
git commit -m "fix(shell): actions d'entrée identifiées par index, domaine verrouillé focalisable ; 3 bug() en quarantaine (V10)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 17 : nocturne des parcours sur stack réelle OIDC (QDC-05)

**Constats :** QDC-05. Les parcours `e2e/journeys` ne tournent jamais en CI. Le dernier rejeu réel
date de la clôture V7 (2026-12-05).

**Choix des parcours (32 sur 100 fichiers hors `_witness`/`_fixtures`, soit 32 %) :** les parcours
qui couvrent la valeur du produit de bout en bout (lecture, import → carte, builder, analytique,
pipelines, fédération, sites, partage, mobile), sans arrêt de service ni mesure de temps.
Volontairement absents : `j09*` (arrêt/redémarrage de services), `t03*` (volumétrie, 30 min+),
`j08b`/`j09c` (outils destructifs).

**Files :**
- Create : `shell/e2e/journeys/nightly.txt`, `shell/scripts/check-nightly-journeys.mjs`,
  `shell/scripts/check-nightly-journeys.test.mjs`
- Create : `scripts/ci/nightly-journeys.sh`, `.github/workflows/nightly-journeys.yml`
- Modify : `scripts/audit/run-suite.sh` (option `--specs-file`, code de sortie non nul sur échec)
- Modify : `shell/package.json` (`lint` : ajouter `node scripts/check-nightly-journeys.mjs`)
- Modify : `.github/workflows/ci.yml` job `shell` : l'étape posée par les tâches 9-10 devient
  `- run: node --test scripts/check-e2e-quarantine.test.mjs scripts/check-e2e-waits.test.mjs scripts/check-nightly-journeys.test.mjs`

**Interfaces :**
- Consomme : `scripts/audit/{enable-flags.sh,seed-personas.sh,stack-reset.sh,run-suite.sh}`,
  `scripts/bootstrap-env.sh`, `CORE_ETL_WORKER_CONCURRENCY` (tâche 5), `quarantineGrepInvert`
  (tâche 9, appliqué par `playwright.journeys.config.ts`).
- Produit :
  - `nightlyViolations({ listed: string[], all: string[], exists: (f) => boolean }): string[]`
    (`check-nightly-journeys.mjs`), avec `MIN_RATIO = 0.3`.
  - `run-suite.sh --specs-file <fichier>` : ne lance que les specs listées, regroupées par dossier.
    Sort avec `1` si un dossier échoue.

- [ ] **Step 1 : test du garde-fou (rouge)**

`shell/scripts/check-nightly-journeys.test.mjs` :

```js
import { test } from "node:test";
import assert from "node:assert/strict";
import { nightlyViolations } from "./check-nightly-journeys.mjs";

const all = Array.from({ length: 10 }, (_, i) => `e2e/journeys/j0${i}/a.spec.ts`);

test("3 sur 10 suffit", () => {
  assert.deepEqual(nightlyViolations({ listed: all.slice(0, 3), all, exists: () => true }), []);
});

test("2 sur 10 est sous le plancher", () => {
  const [v] = nightlyViolations({ listed: all.slice(0, 2), all, exists: () => true });
  assert.match(v, /20 % < 30 %/);
});

test("une spec listée absente est signalée", () => {
  const listed = [...all.slice(0, 3), "e2e/journeys/zz/gone.spec.ts"];
  const v = nightlyViolations({ listed, all, exists: (f) => !f.includes("gone") });
  assert.ok(v.some((m) => m.includes("gone.spec.ts")));
});

test("un doublon ne compte qu'une fois", () => {
  const listed = [all[0], all[0], all[1]];
  const [v] = nightlyViolations({ listed, all, exists: () => true });
  assert.match(v, /20 % < 30 %/);
});
```

Run : `cd shell && node --test scripts/check-nightly-journeys.test.mjs`
Attendu : FAIL (`Cannot find module … check-nightly-journeys.mjs`).

- [ ] **Step 2 : garde-fou**

`shell/scripts/check-nightly-journeys.mjs` :

```js
// QDC-05 : la nocturne (e2e/journeys/nightly.txt) couvre au moins 30 % des fichiers de parcours,
// et chaque spec listée existe. Lancé par `npm run lint`.
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

export const MIN_RATIO = 0.3;

export function nightlyViolations({ listed, all, exists }) {
  const unique = [...new Set(listed)];
  const out = unique.filter((f) => !exists(f)).map((f) => `${f} : listée mais absente`);
  const ratio = unique.filter(exists).length / all.length;
  if (ratio < MIN_RATIO)
    out.push(`nocturne : ${Math.round(ratio * 100)} % < ${MIN_RATIO * 100} % des parcours`);
  return out;
}

function walk(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
    e.isDirectory()
      ? e.name.startsWith("_") ? [] : walk(join(dir, e.name))
      : e.name.endsWith(".spec.ts") ? [join(dir, e.name)] : [],
  );
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const root = join(fileURLToPath(new URL(".", import.meta.url)), "..");
  const all = walk(join(root, "e2e/journeys")).map((f) => relative(root, f));
  const listed = readFileSync(join(root, "e2e/journeys/nightly.txt"), "utf8")
    .split("\n")
    .map((l) => l.trim())
    .filter((l) => l && !l.startsWith("#"));
  const v = nightlyViolations({ listed, all, exists: (f) => existsSync(join(root, f)) });
  if (v.length) {
    console.error(v.join("\n"));
    process.exit(1);
  }
  console.log(`nocturne : ${new Set(listed).size}/${all.length} parcours`);
}
```

`shell/e2e/journeys/nightly.txt` :

```text
# Parcours exécutés chaque nuit sur stack réelle OIDC (QDC-05, .github/workflows/nightly-journeys.yml).
# Chemins relatifs à shell/. Plancher : 30 % des fichiers de parcours (scripts/check-nightly-journeys.mjs).
e2e/journeys/j01/anonymous.spec.ts
e2e/journeys/j01/embed-share-link.spec.ts
e2e/journeys/j02/reader-api.spec.ts
e2e/journeys/j02/reader-data.spec.ts
e2e/journeys/j02/reader-notifications.spec.ts
e2e/journeys/j02/reader-ui.spec.ts
e2e/journeys/j03/import-api.spec.ts
e2e/journeys/j03/map-api.spec.ts
e2e/journeys/j03/map-ui.spec.ts
e2e/journeys/j04/builder-ui.spec.ts
e2e/journeys/j04/data-runtime.spec.ts
e2e/journeys/j04/form-map.spec.ts
e2e/journeys/j04/wiring-ui.spec.ts
e2e/journeys/j04/rights-history.spec.ts
e2e/journeys/j05/aggregate-api.spec.ts
e2e/journeys/j05/sql-api.spec.ts
e2e/journeys/j05/sqllab-ui.spec.ts
e2e/journeys/j05b/context.spec.ts
e2e/journeys/j05b/wizard-exec.spec.ts
e2e/journeys/j06b/run-api.spec.ts
e2e/journeys/j06b/preview-authz-api.spec.ts
e2e/journeys/j06b/ui-builder.spec.ts
e2e/journeys/j07/stac-dcat-api.spec.ts
e2e/journeys/j10/site-api.spec.ts
e2e/journeys/j10/site-public-ui.spec.ts
e2e/journeys/j10/story-ui.spec.ts
e2e/journeys/j12/builder-touch.spec.ts
e2e/journeys/j12/layout.spec.ts
e2e/journeys/j13/sharing-api.spec.ts
e2e/journeys/j13/sharing-ui.spec.ts
e2e/journeys/t01/structure.spec.ts
e2e/journeys/t02/api-errors.spec.ts
```

`shell/package.json`, script `lint` : ajouter ` && node scripts/check-nightly-journeys.mjs` en fin de chaîne.

Run : `cd shell && node --test scripts/check-nightly-journeys.test.mjs && node scripts/check-nightly-journeys.mjs`
Attendu : 4 tests verts ; `nocturne : 32/100 parcours`. Si le dénominateur diffère (un autre couloir a
ajouté des parcours), compléter la liste pour rester ≥ 30 %.

- [ ] **Step 3 : `run-suite.sh --specs-file`**

Dans `scripts/audit/run-suite.sh` :
- en-tête d'usage : ajouter `[--specs-file shell/e2e/journeys/nightly.txt]` et la ligne
  `#   --specs-file : ne lance que les specs listées (chemins relatifs à shell/), regroupées par dossier.` ;
- initialisation : `LANE=all; VERIFY=""; WORKERS=3; ONLY=""; SPECS_FILE=""; FAILED=0` ;
- `case` : `--specs-file) SPECS_FILE="$(cd "$(dirname "$2")" && pwd)/$(basename "$2")"; shift 2;;`
  (chemin absolu : `run_dir` fait un `cd shell`) ;
- `run_dir` devient :

```bash
run_dir() { # run_dir dossier workers
  local d="$1" w="$2" targets rc
  [ -d "shell/e2e/journeys/$d" ] || { echo "$d : dossier absent, ignoré"; return; }
  if [ -n "$SPECS_FILE" ]; then
    targets="$(grep -E "^e2e/journeys/$d/[^/]+\.spec\.ts$" "$SPECS_FILE" | tr '\n' ' ')"
    [ -n "$targets" ] || return 0
  else
    targets="e2e/journeys/$d"
  fi
  # shellcheck disable=SC2086
  ( cd shell && AUDIT_AUTH=oidc AUDIT_VERIFY="$VERIFY" PLAYWRIGHT_JSON_OUTPUT_NAME="$OUT/$d.json" \
      npx playwright test -c playwright.journeys.config.ts $targets --workers="$w" --reporter=list,json \
      > "$OUT/$d.log" 2>&1 ); rc=$?
  echo "$d : code $rc"; [ "$rc" -eq 0 ] || FAILED=1
}
```

- dernière ligne : après `echo "résultats : $OUT"`, ajouter `exit "$FAILED"`.

Run : `bash -n scripts/audit/run-suite.sh && shellcheck scripts/audit/run-suite.sh || true`
Attendu : syntaxe valide. Les avertissements de shellcheck se corrigent s'ils portent sur les lignes
modifiées.

- [ ] **Step 4 : script d'amorçage de la nocturne**

`scripts/ci/nightly-journeys.sh` :

```bash
#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#
# QDC-05 : monte une stack réelle (OIDC Keycloak) sur un runner éphémère et rejoue les
# parcours listés dans shell/e2e/journeys/nightly.txt. Même séquence que
# scripts/replay/run.sh (stage up + journeys) et le runbook 2026-10-04, sans --profile
# (piège : --profile écrase COMPOSE_PROFILES).
#
#   scripts/ci/nightly-journeys.sh            # exécute
#   scripts/ci/nightly-journeys.sh --dry-run  # affiche les étapes sans rien lancer
set -euo pipefail
cd "$(dirname "$0")/../.."
DRY=""; [ "${1:-}" = "--dry-run" ] && DRY=1
run() { echo "+ $*"; [ -n "$DRY" ] || "$@"; }

export COMPOSE_PROJECT_NAME=geostudio   # les helpers psql visent geostudio-postgis-1

[ -f .env ] || run scripts/bootstrap-env.sh
run scripts/audit/enable-flags.sh
set_kv() { if grep -q "^$1=" .env 2>/dev/null; then run sed -i "s|^$1=.*|$1=$2|" .env; else run sh -c "echo '$1=$2' >> .env"; fi; }
set_kv COMPOSE_PROFILES export,appexport
set_kv CORE_AUTH_MODE oidc
set_kv VITE_AUTH_MODE oidc
set_kv CORE_ENV development
set_kv CORE_LLM_PROVIDER fake
set_kv S3_PUBLIC_ENDPOINT_URL http://localhost:9000
set_kv CORE_ETL_WORKER_CONCURRENCY 2
export CORE_ETL_WORKER_CONCURRENCY=2   # lu par t03b-002 côté Playwright

run docker compose build
run docker compose up -d --wait --wait-timeout 600
run scripts/audit/seed-personas.sh
run scripts/audit/stack-reset.sh snapshot
run scripts/audit/stack-reset.sh reset --auth oidc
# Première connexion de chaque persona (crée les lignes users), puis rôles et nouveau snapshot.
run sh -c "cd shell && AUDIT_AUTH=oidc npx playwright test -c playwright.journeys.config.ts e2e/journeys/_witness/personas.spec.ts --workers=1"
run scripts/audit/seed-personas.sh --set-roles
run scripts/audit/stack-reset.sh snapshot
run scripts/audit/run-suite.sh --lane all --specs-file shell/e2e/journeys/nightly.txt
```

`chmod +x scripts/ci/nightly-journeys.sh`.

Run : `bash -n scripts/ci/nightly-journeys.sh && cp .env .env.bak-nightly 2>/dev/null; scripts/ci/nightly-journeys.sh --dry-run | head -30`
Attendu : la liste des commandes `+ …`, sans exécution. Le `--dry-run` n'écrit rien dans `.env` :
`set_kv` passe par `run`. Restaurer `.env.bak-nightly` s'il diffère, puis le supprimer.

**À vérifier à l'implémentation (piège n°3) :**
- `docker compose up --wait` attend la santé de **tous** les services du profil. Si un service sans
  healthcheck bloque, revenir à une boucle `curl -sf localhost:8200/health` et `localhost:8300`,
  comme dans `ci.yml` (`shell-e2e-oidc`).
- `_witness/personas.spec.ts` effectue bien la première connexion des 4 personas : le lire avant de
  s'y fier.

- [ ] **Step 5 : workflow**

`.github/workflows/nightly-journeys.yml` :

```yaml
name: Nightly journeys

# QDC-05 : chaque nuit, parcours e2e/journeys (≥ 30 %, shell/e2e/journeys/nightly.txt) sur une stack
# réelle en OIDC Keycloak, runner éphémère. Rapport en artefact ; un échec ouvre ou complète
# l'issue « nightly-journeys ».
on:
  schedule:
    - cron: "23 2 * * *"
  workflow_dispatch:

concurrency:
  group: nightly-journeys
  cancel-in-progress: false

permissions: {}

jobs:
  journeys:
    runs-on: ubuntu-latest
    timeout-minutes: 120
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7
      - uses: ./.github/actions/docker-mirror
        with:
          dockerhub-username: ${{ secrets.DOCKERHUB_USERNAME }}
          dockerhub-token: ${{ secrets.DOCKERHUB_TOKEN }}
      - uses: actions/setup-node@949feb2413d6458794dcd2491c4babbbce0c15c1 # v7.1.0
        with:
          node-version: 26
      - run: npm ci
        working-directory: shell
      - run: npx playwright install --with-deps chromium
        working-directory: shell
      - name: Stack réelle OIDC + parcours de la nocturne
        run: scripts/ci/nightly-journeys.sh
      - uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        if: always()
        with:
          name: nightly-journeys-report
          path: .audit-results/
          if-no-files-found: warn
          retention-days: 14
      - name: Journaux des services en cas d'échec
        if: failure()
        run: docker compose ps -a && docker compose logs --tail=120 core worker etl-worker keycloak shell

  notify:
    needs: journeys
    if: failure() && github.event_name == 'schedule'
    runs-on: ubuntu-latest
    timeout-minutes: 5
    permissions:
      issues: write
    steps:
      - name: Ouvrir ou compléter l'issue nightly-journeys
        env:
          GH_TOKEN: ${{ github.token }}
          GH_REPO: ${{ github.repository }}
          RUN_URL: ${{ github.server_url }}/${{ github.repository }}/actions/runs/${{ github.run_id }}
        run: |
          n="$(gh issue list --label nightly-journeys --state open --json number --jq '.[0].number')"
          body="Nocturne des parcours en échec : $RUN_URL (rapport : artefact nightly-journeys-report)."
          if [ -n "$n" ]; then
            gh issue comment "$n" --body "$body"
          else
            gh label create nightly-journeys --color B60205 --force
            gh issue create --title "Nocturne des parcours en échec" --label nightly-journeys --body "$body"
          fi
```

Le job `notify` est séparé pour que `issues: write` ne soit accordé qu'à lui. Le job qui exécute le
code du dépôt reste en `contents: read` (piège GitHub Actions des permissions consigné en mémoire).

Run :

```bash
docker run --rm -v "$PWD:/repo" -w /repo rhysd/actionlint:latest .github/workflows/nightly-journeys.yml
```

Attendu : aucune sortie. Les SHA épinglés sont ceux de `restore-drill.yml`. Les recopier tels
quels ; ne jamais en inventer.

- [ ] **Step 6 : commit**

```bash
git add shell/e2e/journeys/nightly.txt shell/scripts/check-nightly-journeys.mjs \
  shell/scripts/check-nightly-journeys.test.mjs shell/package.json scripts/audit/run-suite.sh \
  scripts/ci/nightly-journeys.sh .github/workflows/nightly-journeys.yml .github/workflows/ci.yml
git commit -m "ci: nocturne de 32 parcours sur stack réelle OIDC, rapport et issue en cas d'échec (QDC-05)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

- [ ] **Step 7 : premier déclenchement manuel (hors tâche, après fusion sur `dev` puis `main`)**

`gh workflow run nightly-journeys.yml --ref main` une fois le workflow sur la branche par défaut.
`schedule` ne lit que `main`. Consigner le résultat de la première exécution dans l'archive
d'exécution. Un rouge y est un défaut réel, à traiter, jamais à réessayer.

---

### Task 18 : revue de clôture du couloir

**Constats :** brief du couloir (dernière tâche = revue) ; pièges n°1, 2, 4, 6, 12 et 14.

**Files :**
- Modify : `CHANGELOG.md` (`## [Unreleased]` : vérifier les entrées des tâches 5, 8, 9 et 17)
- Modify : `docs/revue/2026-09-04-backlog.md` (état final des REV ajoutées)
- Modify : `docs/revue/analyse-v1.0/03-donnees-etl-analytics.md`, `04-shell-frontend.md`,
  `08-qualite-docs-communaute.md` (état DATA-05, DATA-11, SHELL-11, QDC-05, QDC-07)
- Modify : `docs/revue/audit-2026-10-16/100-reliquats-partiels.md` (AUD-029 → fermé, référence au plan)
- Modify : `CLAUDE.md` § Livré (**une** ligne) ; `docs/superpowers/2026-08-27-historique-execution-continu.md` (entrée détaillée)

**Interfaces :**
- Consomme : tout ce que les tâches 1-17 produisent.

- [ ] **Step 1 : portes de qualité cœur**

```bash
cd core
uv run ruff check . && uv run ruff format --check .
uv run mypy --strict app/auth app/secrets app/analytics app/copilot app/admin_tools app/roles app/net_pin.py
uv run python scripts/check_mypy_ratchet.py 2>/dev/null || echo "cliquet mypy : suivre .mypy-baseline.json (L12)"
uv run lint-imports
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_etl uv run pytest \
  tests/test_pipeline_isolation.py tests/test_pipeline_jobs.py tests/test_deployability.py tests/test_helm_chart.py \
  tests/test_install_script.py tests/test_alert_repository.py tests/test_alert_sweep.py tests/test_alert_jobs.py \
  tests/test_measure_pipeline_scale.py -q --basetemp=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad/pt-etl
```

Attendu : tout vert. Le nom exact du script de cliquet mypy est à lire dans `ci.yml` (job `core`).
Le remplacer s'il diffère.

- [ ] **Step 2 : portes de qualité shell**

```bash
cd shell
npm run lint && npm run format:check
node --test scripts/check-e2e-quarantine.test.mjs scripts/check-e2e-waits.test.mjs scripts/check-nightly-journeys.test.mjs
npx vitest run src/builder/NavigationPanel.test.tsx src/shell/chrome/DomainBar.test.tsx
npx playwright test e2e/analytics-context.spec.ts e2e/pipeline-builder.spec.ts --project=chromium
npx playwright test -c playwright.journeys.config.ts --list | tail -1
grep -rn "bug(" e2e/journeys --include=*.spec.ts | wc -l          # 0
node scripts/check-e2e-waits.mjs --count                           # ≤ 20
```

- [ ] **Step 3 : câblage par valeur (piège n°2)**

```bash
docker compose config | yq '.services["etl-worker"].environment | with_entries(select(.key | test("ETL|DUCKDB|MALLOC|DATABASE_URL")))'
docker compose config | yq '.services.worker.command, .services["etl-worker"].command'
grep -n "CORE_ETL_ENABLED" docker-compose.yml .env.example deploy/helm/geostudio/values.yaml scripts/install.sh
```

Attendu : `etl-worker` reçoit `CORE_ETL_ENABLED=true`, `CORE_DUCKDB_MEMORY_LIMIT`,
`CORE_ETL_RUN_MEMORY_MB`, `MALLOC_ARENA_MAX` et `DATABASE_URL`. `worker` consomme `maintenance`
et pas `etl` ; `etl-worker` consomme `-q etl` seul. La valeur par défaut est `true` partout (D8).
Si `yq` est absent : `docker compose config | sed -n '/^  etl-worker:/,/^  [a-z]/p'`.

- [ ] **Step 4 : revue de branche (piège n°4)**

Dispatcher **un** relecteur neuf (subagent `general-purpose`) sur `git diff <base>..HEAD`, sans
lui donner les conclusions de ce plan. Lui faire chercher en priorité :
- les jumelles d'une garde (piège n°14) : `reclaim_stuck_runs` ↔ `_close_unfinished_run` ;
  `stack-reset.sh`/`ha-failover.sh`/`ci.yml stack-smoke` ↔ `etl-worker` ; overlay prod ↔ compose ;
  Helm ↔ compose ;
- l'aperçu de pipeline (`/pipelines/{id}/preview`), qui n'est **pas** isolé : vérifier qu'il reste
  borné par `memory_limit` DuckDB et par son timeout existant ;
- les autres consommateurs de `NavigationPanel` et des libellés `navigationPanel.*`, ainsi que le
  storytelling, qui lit `Message.id` au runtime ;
- `run-suite.sh` en mode historique sans `--specs-file`. Le nouveau `exit "$FAILED"` peut casser
  `scripts/replay/run.sh journeys`, qui ignorait le code de sortie : le confirmer et le consigner.

Corriger chaque Critical et chaque Important, puis relancer les étapes 1 à 3.

- [ ] **Step 5 : documents (pièges n°12 et clôture)**

- Backlog : les numéros réels des 3 REV de la tâche 16 ; la « Relecture V10 » corrigée en une
  phrase (« 20 `bug()` restaient au 2026-12-06 : 17 basculés, 3 en quarantaine ») ; compteurs
  recalculés par `scripts/revue/count-backlog-etat.sh`.
- Rapports `analyse-v1.0` : DATA-05, DATA-11, SHELL-11, QDC-05 et QDC-07 marqués traités, avec
  référence au plan. DATA-11 indique « script livré, mesure 10^6 réelle à jouer par
  `scripts/replay/run.sh measure-pipeline` ».
- `CLAUDE.md` § Livré : une ligne, par exemple
  `- **v0.4 couloir ETL** — run de pipeline isolé en sous-processus sur \`etl-worker\` (timeout, mémoire, OOM confiné), file \`maintenance\`, ETL actif par défaut (D8), nocturne de 32 parcours sur stack OIDC, E2E à \`retries: 0\` + quarantaine datée, 0 \`bug()\` ; aucune migration.`
  Le récit va dans l'archive d'exécution, jamais ici. Vérifier ensuite
  `python3 scripts/check_claude_md_size.py CLAUDE.md .claude-md-size-threshold`.
- Bilan de fonctionnalités : aucune surface REST/MCP/shell nouvelle, donc pas de ligne d'inventaire.
  Relancer quand même `cd core && PYTHONPATH=. uv run python scripts/feature_health_cli.py --repo .. --check`.

- [ ] **Step 6 : commit de clôture**

```bash
git add CHANGELOG.md CLAUDE.md docs/revue docs/superpowers/2026-08-27-historique-execution-continu.md
git commit -m "docs: clôture du couloir ETL v0.4 (DATA-05/11, QDC-05/07, SHELL-11, D8, V10)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Écarts

**Déjà corrigé avant ce plan (constaté, rien à faire) :**
- `analytics-context.spec.ts` est vert : 54/54 sur deux répétitions le 2026-12-06. La phrase de
  CLAUDE.md qui le dit rouge est périmée ; la tâche 9 la corrige après remesure sous charge.
- 14 des 20 `bug()` portent un défaut déjà fermé dans le code (tâche 14). Le volet pipeline de
  j09b-009 l'est aussi (`reclaim_stuck_runs`).

**Reporté, hors périmètre de ce couloir :**
- L'**aperçu** de pipeline (`/pipelines/{id}/preview`) tourne toujours dans le process `core`, borné
  seulement par DuckDB `memory_limit` et son timeout. L'isoler demande le même superviseur côté API :
  à cadrer à part.
- Le **widget Analyse** en `output=collection` (`app/pipelines/analysis.py`) exécute lui aussi
  `run_pipeline` dans le process `core` (requête HTTP), sans isolation, borné seulement par
  `memory_limit` et `_RunGuard` (`CORE_PIPELINES_RUN_TIMEOUT_S`). Même reliquat que l'aperçu
  (trouvé en revue finale, r1).
- L'isolation **par nœud** (AUD-029 évoquait « un sous-processus par nœud ») est écartée au profit
  d'un sous-processus **par run**. La transaction, les vues DuckDB et les checkpoints sont partagés
  entre nœuds ; la reprise par nœud (tâche 3) couvre le besoin fonctionnel.
- La série de **7 nuits vertes consécutives** (critère de sortie v0.4 de la feuille de route) n'est
  pas suivie automatiquement. L'issue `nightly-journeys` en donne l'historique d'échecs, pas la série.
- La mesure DATA-11 **réelle à 10^6** n'est pas jouée dans le plan : le script est livré et testé à
  2 000 entités, la mesure revient au rejeu sur stack réelle.

**Hypothèses à vérifier par l'implémenteur (piège n°3) :**
- `RLIMIT_DATA` borne bien les allocations de DuckDB (mmap anonyme compté depuis Linux 4.7). La
  tâche 1, Step 0 le mesure. Si ce n'est pas le cas, se replier sur `RLIMIT_AS` avec une marge, et
  consigner la décision.
- `spawn` depuis un thread de procrastinate 3.9 (tâches synchrones exécutées en threads) : la tâche
  2 le prouve de bout en bout. `PR_SET_PDEATHSIG` est lié au **thread** créateur ; le superviseur
  doit attendre l'enfant dans ce même thread (c'est le cas dans `run_in_subprocess`).
- Les sélecteurs marqués « à vérifier » des lots W1 à W3 (tâches 11-13), la signature réelle de
  `create_config`/`update_config` utilisée par la fixture `real_env` (tâche 2), le sélecteur Grafana
  de la tâche 13.
- `docker compose up --wait` sur tous les services, et la première connexion des personas par
  `_witness/personas.spec.ts` (tâche 17).
- Un « mode mini » d'OPS sans `etl-worker` contredirait D8 : à trancher en revue de fusion.

**Risque signalé au contrôleur :** les 3 entrées de quarantaine de la tâche 16 (j13-009 : décision
produit de modération ; t03-006 : marge de bundle ; t03-009 : densité des tuiles) feront échouer
`npm run lint` en PR **15 jours après leur date `since`**. C'est voulu (QDC-07), mais il faut
planifier leur traitement dans un couloir (SHELL pour t03-006, DATA ou carte pour t03-009, décision
de Tanguy pour j13-009) avant l'échéance. Sinon `dev` passe au rouge.

**Trouvailles annexes (non traitées ici) :**
- `core/tests/test_deployability.py` définit deux fois
  `test_long_running_services_have_resolved_cpu_and_pids_limits`. La seconde masque la première, qui
  ne s'exécute jamais. À renommer ou fusionner (couloir OPS).
- `shell/vite.config.ts` exclut `scripts/**` de vitest : `scripts/check-raw-colors.test.mjs` (écrit
  pour vitest) ne tourne nulle part. La tâche 9 ajoute une étape `node --test` en CI ; ce fichier-là
  doit être porté vers `node:test` ou supprimé (couloir SHELL).
- La « Relecture V10 » du backlog affirme que les `bug()` de V10 sont devenus des `test()` : c'est
  faux, 20 restaient (corrigé en tâche 18).
