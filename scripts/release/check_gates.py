#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Portes go/no-go de la 1.0 (feuille de route 2026-12-06 § 2, V1-V13), sur preuves réelles.

Sources : historique des workflows GitHub (gh run list / gh run view, lecture seule), alertes
de sécurité (gh api, lecture seule), fichiers du dépôt, preuves humaines déposées sous
docs/revue/portes-1.0/.
Statuts : vert ; attente (preuve à durée pas encore atteinte, ex. 4 semaines de drill) ;
proprietaire (action humaine manquante) ; rouge.
Sortie 0 si et seulement si toutes les portes demandées sont vertes.

Usage : check_gates.py --tag v1.0.0 [--sha SHA] [--only V5,V10] [--out R.md] [--json R.json]
Bibliothèque standard seule (exécuté par le python3 du runner, comme scripts/check_versions.py).
"""

import argparse
import datetime as dt
import json
import re
import runpy
import subprocess
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
VERT, ATTENTE, PROPRIETAIRE, ROUGE = "vert", "attente", "proprietaire", "rouge"
_SEVERITY = {VERT: 0, ATTENTE: 1, PROPRIETAIRE: 2, ROUGE: 3}
GATE_IDS = tuple(f"V{i}" for i in range(1, 14))
RUN_FIELDS = "conclusion,createdAt,databaseId,event,headBranch,headSha,status"
Gh = Callable[[list[str]], Any]


@dataclass
class Gate:
    id: str
    status: str
    evidence: list[str] = field(default_factory=list)


@dataclass
class CiRun:
    id: int
    conclusion: str
    jobs: dict[str, str]


@dataclass
class Context:
    root: Path
    tag: str
    sha: str
    now: dt.datetime
    gh: Gh
    ci: CiRun | None = None


class GhError(Exception):
    """Échec d'un appel gh : la porte concernée devient rouge, les autres sont évaluées."""


def gh_cli(args: list[str]) -> Any:
    try:
        proc = subprocess.run(["gh", *args], capture_output=True, text=True)
    except OSError as exc:  # gh absent du PATH : la porte concernée devient rouge, pas un crash
        raise GhError(f"gh {' '.join(args[:3])} impossible : {exc}") from exc
    if proc.returncode:
        raise GhError(f"gh {' '.join(args[:3])} a échoué : {proc.stderr.strip()}")
    return json.loads(proc.stdout) if proc.stdout.strip() else None


def combine(gate_id: str, parts: list[Gate]) -> Gate:
    status = max((p.status for p in parts), key=_SEVERITY.__getitem__, default=VERT)
    return Gate(gate_id, status, [e for p in parts for e in p.evidence])


def _at(run: dict) -> dt.datetime:
    return dt.datetime.fromisoformat(run["createdAt"].replace("Z", "+00:00"))


def _days(delta: dt.timedelta) -> float:
    return delta.total_seconds() / 86400


def workflow_runs(
    gh: Gh, workflow: str, *, branch: str | None = "main", event: str | None = None, limit: int = 60
) -> list[dict]:
    args = ["run", "list", "--workflow", workflow, "--limit", str(limit), "--json", RUN_FIELDS]
    if branch:
        args += ["--branch", branch]
    if event:
        args += ["--event", event]
    done = [r for r in gh(args) or [] if r.get("status") == "completed"]
    return sorted(done, key=_at, reverse=True)


def success_streak(runs: list[dict], *, max_gap_days: float) -> list[dict]:
    """Succès consécutifs depuis le plus récent ; échec ou trou > max_gap_days la rompt."""
    streak: list[dict] = []
    for run in runs:
        if run["conclusion"] != "success":
            break
        if streak and _days(_at(streak[-1]) - _at(run)) > max_gap_days:
            break
        streak.append(run)
    return streak


def streak_gate(
    gate_id: str,
    label: str,
    runs: list[dict],
    *,
    min_runs: int,
    min_span_days: float,
    max_gap_days: float,
    now: dt.datetime,
) -> Gate:
    if not runs:
        return Gate(gate_id, ROUGE, [f"{label} : aucune exécution terminée"])
    newest = runs[0]
    if _days(now - _at(newest)) > max_gap_days:
        return Gate(
            gate_id,
            ROUGE,
            [f"{label} : dernière exécution le {newest['createdAt']}, trop ancienne"],
        )
    streak = success_streak(runs, max_gap_days=max_gap_days)
    if not streak:
        return Gate(
            gate_id,
            ROUGE,
            [f"{label} : dernière exécution {newest['conclusion']} (run {newest['databaseId']})"],
        )
    span = _days(_at(streak[0]) - _at(streak[-1]))
    ids = ", ".join(str(r["databaseId"]) for r in streak[:10])
    evidence = [
        f"{label} : {len(streak)} succès consécutifs du {streak[-1]['createdAt'][:10]} "
        f"au {streak[0]['createdAt'][:10]} (runs {ids})"
    ]
    if len(streak) >= min_runs and span >= min_span_days:
        return Gate(gate_id, VERT, evidence)
    return Gate(
        gate_id,
        ATTENTE,
        evidence + [f"requis : {min_runs} succès sur au moins {min_span_days:g} jours"],
    )


def latest_gate(
    gate_id: str, label: str, runs: list[dict], *, max_age_days: float | None, now: dt.datetime
) -> Gate:
    if not runs:
        return Gate(gate_id, ROUGE, [f"{label} : aucune exécution terminée"])
    run = runs[0]
    evidence = [
        f"{label} : {run['conclusion']} le {run['createdAt'][:10]} (run {run['databaseId']})"
    ]
    if run["conclusion"] != "success":
        return Gate(gate_id, ROUGE, evidence)
    if max_age_days is not None and _days(now - _at(run)) > max_age_days:
        return Gate(gate_id, ROUGE, evidence + [f"plus ancienne que {max_age_days:g} jours"])
    return Gate(gate_id, VERT, evidence)


def ci_run(gh: Gh, sha: str) -> CiRun | None:
    runs = (
        gh(
            [
                "run",
                "list",
                "--workflow",
                "ci.yml",
                "--commit",
                sha,
                "--event",
                "push",
                "--limit",
                "5",
                "--json",
                "databaseId,conclusion,status,createdAt",
            ]
        )
        or []
    )
    done = sorted((r for r in runs if r.get("status") == "completed"), key=_at, reverse=True)
    if not done:
        return None
    run = done[0]
    view = gh(["run", "view", str(run["databaseId"]), "--json", "jobs"]) or {"jobs": []}
    return CiRun(
        run["databaseId"], run["conclusion"], {j["name"]: j["conclusion"] for j in view["jobs"]}
    )


def ci_gate(gate_id: str, ci: CiRun | None, job_prefixes: list[str]) -> Gate:
    if ci is None:
        return Gate(gate_id, ROUGE, ["ci.yml : aucune exécution « push » terminée sur ce commit"])
    evidence = [f"ci.yml run {ci.id} : {ci.conclusion}"]
    if ci.conclusion != "success":
        return Gate(gate_id, ROUGE, evidence)
    for prefix in job_prefixes:
        found = {n: c for n, c in ci.jobs.items() if n == prefix or n.startswith(prefix + " ")}
        if not found:
            return Gate(gate_id, ROUGE, evidence + [f"job {prefix} absent du run"])
        bad = sorted(n for n, c in found.items() if c != "success")
        if bad:
            return Gate(gate_id, ROUGE, evidence + [f"job(s) non vert(s) : {', '.join(bad)}"])
        evidence.append(f"job {prefix} : success ({len(found)})")
    return Gate(gate_id, VERT, evidence)


def files_gate(gate_id: str, root: Path, paths: list[str]) -> Gate:
    missing = [p for p in paths if not (root / p).exists()]
    if missing:
        return Gate(gate_id, ROUGE, [f"preuve absente : {p}" for p in missing])
    return Gate(gate_id, VERT, [f"{len(paths)} fichier(s) de preuve présent(s)"])


V1_FILES = [
    "core/tests/test_oracle_aggregates.py",
    "core/tests/test_oracle_time_buckets.py",
    "core/tests/test_oracle_geodesy.py",
    "core/tests/test_oracle_reprojection.py",
    "core/tests/test_oracle_tiles_postgis.py",
    "core/tests/test_oracle_filters.py",
    "core/tests/test_pipeline_determinism.py",
    "core/tests/test_pipeline_units.py",
    "core/scripts/feature_health/oracle.py",
]
V2_ADR = "docs/adr/0030-stabilite-et-depreciation-du-contrat.md"
FREEZE_FILE = ".github/release-freeze.json"  # {"rc": "v0.6.0", ...} : la rc gelée (check_freeze.py)
ACCEPTED_BREAKING = "core/api-breaking-accepted.txt"
V6_FILES = [
    "core/scripts/db_roles.py",
    "core/tests/test_db_roles_runtime.py",
    "core/tests/test_account_disable.py",
]
V12_FILES = [
    "README.en.md",
    "docs/guides/demarrage.en.md",
    "docs/guides/deploiement.en.md",
    "GOVERNANCE.md",
    "SUPPORT.md",
    "Makefile",
    ".devcontainer/devcontainer.json",
    "mkdocs.yml",
    "docs/reference/variables-environnement.md",
    "docs/reference/operations-pipeline.md",
    "docs/reference/cel.md",
    "docs/guides/mcp-outils.md",
]


def accepted_breaking(root: Path) -> list[str]:
    path = root / ACCEPTED_BREAKING
    if not path.exists():
        return []
    return [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def gate_v1(ctx: Context) -> Gate:
    return combine(
        "V1", [files_gate("V1", ctx.root, V1_FILES), ci_gate("V1", ctx.ci, ["core-tests"])]
    )


def rc_tag_gate(ctx: Context) -> Gate:
    """Dernier tag atteignable depuis ctx.sha, ctx.tag exclu (release.yml tourne sur le commit qui
    porte déjà ctx.tag) : la rc déclarée par le gel (champ « rc » de FREEZE_FILE, ex. v0.6.0) ou
    un correctif de celle-ci (v0.6.1…) — « 0 rupture contre la rc » (plan 1.0, tâche 2)."""
    freeze = ctx.root / FREEZE_FILE
    try:
        rc = str(json.loads(freeze.read_text(encoding="utf-8"))["rc"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return Gate("V2", ROUGE, [f"{FREEZE_FILE} absent ou illisible (rc inconnue) : {exc!r}"])
    describe = ["describe", "--tags", "--abbrev=0", "--exclude", ctx.tag, ctx.sha]
    try:
        last = subprocess.run(
            ["git", "-C", str(ctx.root), *describe], capture_output=True, text=True, timeout=60
        ).stdout.strip()
    except subprocess.TimeoutExpired:
        return Gate("V2", ROUGE, ["git describe : délai dépassé"])
    line = rc.rsplit(".", 1)[0] + "."
    ok = last == rc or (last.startswith(line) and last.removeprefix(line).isdigit())
    return Gate(
        "V2",
        VERT if ok else ROUGE,
        [f"dernier tag atteignable hors {ctx.tag} : {last or 'aucun'} (attendu {rc} ou correctif)"],
    )


def gate_v2(ctx: Context) -> Gate:
    parts = [
        files_gate("V2", ctx.root, [V2_ADR, ACCEPTED_BREAKING, "core/openapi.json"]),
        ci_gate("V2", ctx.ci, ["api-breaking"]),
    ]
    openapi = ctx.root / "core/openapi.json"
    if openapi.exists():
        want = ctx.tag.removeprefix("v")
        try:
            version = json.loads(openapi.read_text(encoding="utf-8"))["info"]["version"]
        except (ValueError, KeyError, TypeError) as exc:
            parts.append(Gate("V2", ROUGE, [f"core/openapi.json illisible : {exc!r}"]))
        else:
            parts.append(
                Gate(
                    "V2",
                    VERT if version == want else ROUGE,
                    [f"openapi info.version = {version} (attendu {want})"],
                )
            )
    parts.append(rc_tag_gate(ctx))
    accepted = accepted_breaking(ctx.root)
    parts.append(
        Gate(
            "V2",
            ROUGE if accepted else VERT,
            [f"{len(accepted)} rupture(s) acceptée(s) depuis le dernier tag ({ACCEPTED_BREAKING})"],
        )
    )
    return combine("V2", parts)


def gate_v3(ctx: Context) -> Gate:
    proc = subprocess.run(
        [sys.executable, str(ctx.root / "scripts/check_versions.py"), ctx.tag],
        capture_output=True,
        text=True,
    )
    lines = (proc.stdout + proc.stderr).strip().splitlines()
    return Gate(
        "V3", VERT if proc.returncode == 0 else ROUGE, lines[-5:] or ["check_versions.py muet"]
    )


def gate_v6(ctx: Context) -> Gate:
    return combine(
        "V6", [files_gate("V6", ctx.root, V6_FILES), ci_gate("V6", ctx.ci, ["core-tests"])]
    )


def gate_v8(ctx: Context) -> Gate:
    return ci_gate("V8", ctx.ci, ["ogc-conformance"])


def _contains(root: Path, path: str, pattern: str) -> Gate:
    file = root / path
    found = file.exists() and re.search(pattern, file.read_text(encoding="utf-8"), re.I) is not None
    return Gate(
        "V12",
        VERT if found else ROUGE,
        [f"{path} : « {pattern} » {'présent' if found else 'absent'}"],
    )


def gate_v12(ctx: Context) -> Gate:
    def latest(workflow: str) -> Gate:
        runs = workflow_runs(ctx.gh, workflow, branch=None)
        return latest_gate("V12", workflow, runs, max_age_days=None, now=ctx.now)

    return combine(
        "V12",
        [
            files_gate("V12", ctx.root, V12_FILES),
            _contains(ctx.root, "SECURITY.md", r"no support commitment"),
            _contains(ctx.root, "SUPPORT.md", r"pas d.engagement de support"),
            latest("docs.yml"),
            latest("contributor-cold-start.yml"),
        ],
    )


PIPELINE_SCALE = "docs/revue/portes-1.0/pipeline-scale.json"
NIGHTLY_LIST = "shell/e2e/journeys/nightly.txt"
# Q15 : référence LCP/INP de la nocturne (scripts/perf-report.mjs --baseline, régression > 10 %).
PERF_BASELINE = "shell/e2e/journeys/t03/perf-baseline.json"
V9_NIGHTLY_SPECS = ("e2e/journeys/t03/lcp-routes.spec.ts", "e2e/journeys/t03/inp-dashboard.spec.ts")
_BUG_CALL = re.compile(r"^\s*bug\(", re.M)
PLAYWRIGHT_CONFIGS = ("playwright.config.ts", "playwright.journeys.config.ts")
_RETRIES_0 = re.compile(r"^\s*retries:\s*0\s*,?", re.M)


def gate_v4(ctx: Context) -> Gate:
    runs = workflow_runs(ctx.gh, "cold-install.yml", branch=None)
    return latest_gate("V4", "cold-install.yml", runs, max_age_days=8, now=ctx.now)


def gate_v5(ctx: Context) -> Gate:
    drill = workflow_runs(ctx.gh, "restore-drill.yml", branch="main", event="schedule")
    upgrade = workflow_runs(ctx.gh, "upgrade-test.yml", branch=None)
    return combine(
        "V5",
        [
            streak_gate(
                "V5",
                "restore-drill.yml",
                drill,
                min_runs=4,
                min_span_days=21,
                max_gap_days=8,
                now=ctx.now,
            ),
            latest_gate("V5", "upgrade-test.yml", upgrade, max_age_days=None, now=ctx.now),
        ],
    )


def pipeline_scale_gate(root: Path, now: dt.datetime) -> Gate:
    path = root / PIPELINE_SCALE
    if not path.exists():
        return Gate(
            "V9", PROPRIETAIRE, [f"mesure du pipeline type à 10^6 non déposée ({PIPELINE_SCALE})"]
        )
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        r = doc["result"]
        problems = []
        if r["rows"] < 1_000_000:
            problems.append(f"rows = {r['rows']} < 10^6")
        if r["outcome"] != "ok":
            problems.append(f"outcome = {r['outcome']}")
        if r["duration_s"] >= 900:
            problems.append(f"durée {r['duration_s']:.0f} s >= 900 s")
        if r["run_memory_mb"] > 2048:
            problems.append(f"run_memory_mb = {r['run_memory_mb']} > 2048")
        age = (now.date() - dt.date.fromisoformat(doc["measured_at"])).days
        if age > 45:
            problems.append(f"mesure vieille de {age} jours (> 45)")
        evidence = [
            f"pipeline type : {r['rows']} entités en {r['duration_s']:.0f} s, pic enfant "
            f"{r['child_peak_rss_mb']} Mo, mesuré le {doc['measured_at']} sur {doc['sha'][:10]}"
        ]
    except (ValueError, KeyError, TypeError) as exc:
        return Gate("V9", ROUGE, [f"{PIPELINE_SCALE} illisible : {exc!r}"])
    return Gate("V9", ROUGE if problems else VERT, evidence + problems)


def nightly_specs_gate(root: Path) -> Gate:
    path = root / NIGHTLY_LIST
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    listed = {line.strip() for line in lines}
    missing = [spec for spec in V9_NIGHTLY_SPECS if spec not in listed]
    if missing:
        return Gate("V9", ROUGE, [f"nocturne sans {spec}" for spec in missing])
    if not (root / PERF_BASELINE).exists():
        msg = f"référence LCP/INP non déposée ({PERF_BASELINE}) : régression > 10 % non armée"
        return Gate("V9", PROPRIETAIRE, [msg])
    return Gate("V9", VERT, ["LCP et INP mesurés chaque nuit, régression > 10 % bloquante"])


def gate_v9(ctx: Context) -> Gate:
    def latest(workflow: str, max_age: float) -> Gate:
        runs = workflow_runs(ctx.gh, workflow, branch="main")
        return latest_gate("V9", workflow, runs, max_age_days=max_age, now=ctx.now)

    return combine(
        "V9",
        [
            latest("tiles-bench.yml", 8),
            nightly_specs_gate(ctx.root),
            latest("nightly-journeys.yml", 1.5),
            pipeline_scale_gate(ctx.root, ctx.now),
        ],
    )


def e2e_hygiene_gate(root: Path) -> Gate:
    bugs = sorted(
        str(p.relative_to(root))
        for p in (root / "shell/e2e").rglob("*.ts")
        if _BUG_CALL.search(p.read_text(encoding="utf-8"))
    )
    evidence = [f"bug() restants : {len(bugs)}"] + [f"bug() dans {b}" for b in bugs]
    retries0 = True
    # La nocturne (scripts/ci/nightly-journeys.sh) tourne avec playwright.journeys.config.ts ;
    # la suite E2E de ci.yml avec playwright.config.ts : les deux sans réessai.
    for name in PLAYWRIGHT_CONFIGS:
        config = root / "shell" / name
        ok = config.exists() and _RETRIES_0.search(config.read_text(encoding="utf-8")) is not None
        retries0 = retries0 and ok
        evidence.append(f"{name} retries: 0 {'oui' if ok else 'non'}")
    return Gate("V10", VERT if not bugs and retries0 else ROUGE, evidence)


def gate_v10(ctx: Context) -> Gate:
    nights = workflow_runs(ctx.gh, "nightly-journeys.yml", branch="main", event="schedule")
    return combine(
        "V10",
        [
            streak_gate(
                "V10",
                "nightly-journeys.yml",
                nights,
                min_runs=7,
                min_span_days=6,
                max_gap_days=1.5,
                now=ctx.now,
            ),
            e2e_hygiene_gate(ctx.root),
        ],
    )


V7_FILES = [
    "docs/securite/auto-evaluation-1.0.md",
    "docs/securite/modele-de-menace.md",
    "docs/securite/asvs-l2.md",
    "scripts/ci/dast.sh",
]
ALERT_KINDS = ("code-scanning", "dependabot", "secret-scanning")


def alerts_gate(gh: Gh) -> Gate:
    """Alertes ouvertes = 0 ; une alerte rejetée par écrit (dismissed) n'est plus « open »."""
    parts = []
    for kind in ALERT_KINDS:
        try:
            alerts = gh(["api", f"repos/{{owner}}/{{repo}}/{kind}/alerts?state=open&per_page=100"])
        except GhError as exc:  # 403/404 : jeton sans la permission, fonction désactivée
            msg = f"alertes {kind} illisibles ({exc}) : jeton sans la permission ?"
            parts.append(Gate("V7", ROUGE, [msg]))
            continue
        n = len(alerts or [])
        evidence = f"alertes {kind} ouvertes : {n}{'+' if n >= 100 else ''}"
        parts.append(Gate("V7", VERT if n == 0 else ROUGE, [evidence]))
    return combine("V7", parts)


def gate_v7(ctx: Context) -> Gate:
    return combine(
        "V7",
        [
            alerts_gate(ctx.gh),
            latest_gate(
                "V7",
                "gitleaks.yml",
                workflow_runs(ctx.gh, "gitleaks.yml", branch="main"),
                max_age_days=None,
                now=ctx.now,
            ),
            files_gate("V7", ctx.root, V7_FILES),
            ci_gate("V7", ctx.ci, ["stack-smoke"]),
        ],
    )


V11_FILES = [
    "shell/e2e/wow-parcours.spec.ts",
    "shell/e2e/journeys/j14/wow.spec.ts",
    "shell/src/auth/navigationSpaces.test.ts",
    "shell/src/pages/accessibility/declaration.ts",
]
PERSONAS_RESULTS = "docs/revue/personas-1.0/resultats.json"
_PERSONAS = runpy.run_path(str(Path(__file__).with_name("personas.py")))


def personas_gate(root: Path) -> Gate:
    path = root / PERSONAS_RESULTS
    if not path.exists():
        return Gate(
            "V11",
            PROPRIETAIRE,
            [f"notation des personas par le propriétaire absente ({PERSONAS_RESULTS})"],
        )
    try:
        scenarios = _PERSONAS["load"](root / "docs/revue/personas-1.0/scenarios.json")
        results = _PERSONAS["load"](path)
        errors = _PERSONAS["validate"](scenarios, results)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        return Gate("V11", ROUGE, [f"fichiers personas illisibles ou mal formés : {exc!r}"])
    if errors:
        only_missing = all(_PERSONAS["MISSING"] in e for e in errors)
        return Gate("V11", PROPRIETAIRE if only_missing else ROUGE, errors[:10])
    verdict = _PERSONAS["verdict"](scenarios, results)
    evidence = [f"{pid} : {v['mean']}/10, minimum {v['min']}" for pid, v in verdict.items()]
    evidence.append(
        f"noté par {results['evaluateur']} le {results['date']} sur {results['version']}"
    )
    return Gate("V11", VERT if all(v["pass"] for v in verdict.values()) else ROUGE, evidence)


def gate_v11(ctx: Context) -> Gate:
    return combine(
        "V11",
        [
            files_gate("V11", ctx.root, V11_FILES),
            ci_gate("V11", ctx.ci, ["shell"]),
            personas_gate(ctx.root),
        ],
    )


PERSONAS_JSON = "shell/e2e/journeys/personas.json"
# Mêmes personas que shell/scripts/check-persona-gates.mjs (promesse 1.0, UX-19).
PERSONA_IDS = (
    "decideur",
    "analyste-sig",
    "data-engineer",
    "admin-systeme",
    "dev-tiers",
    "auditeur-securite",
)


def persona_journeys_gate(root: Path) -> Gate:
    """Rejeu de check-persona-gates.mjs : chaque persona a une promesse et un parcours nocturne."""
    nightly = root / NIGHTLY_LIST
    try:
        personas = json.loads((root / PERSONAS_JSON).read_text(encoding="utf-8"))
        listed = {
            line.strip()
            for line in nightly.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        }
        problems, evidence = [], []
        for pid in PERSONA_IDS:
            entry = personas.get(pid)
            if not isinstance(entry, dict):
                problems.append(f"persona {pid} absent de personas.json")
                continue
            journeys = entry.get("journeys") or []
            if not str(entry.get("promise") or "").strip():
                problems.append(f"persona {pid} : promesse vide")
            problems += [
                f"persona {pid} : {j} introuvable"
                for j in journeys
                if not (root / "shell" / j).exists()
            ]
            nights = [j for j in journeys if j in listed]
            if nights:
                evidence.append(f"{pid} : {len(nights)} parcours nocturne(s)")
            else:
                problems.append(f"persona {pid} : aucun parcours dans nightly.txt")
    except (OSError, ValueError, AttributeError, TypeError) as exc:
        return Gate("V13", ROUGE, [f"personas.json ou nightly.txt illisible : {exc!r}"])
    return Gate("V13", ROUGE if problems else VERT, problems or evidence)


def gate_v13(ctx: Context) -> Gate:
    nights = workflow_runs(ctx.gh, "nightly-journeys.yml", branch="main", event="schedule")
    return combine(
        "V13",
        [
            persona_journeys_gate(ctx.root),
            streak_gate(
                "V13",
                "nightly-journeys.yml",
                nights,
                min_runs=7,
                min_span_days=6,
                max_gap_days=1.5,
                now=ctx.now,
            ),
            personas_gate(ctx.root),
        ],
    )


# Les 13 portes de la feuille de route 1.0 § 2.
GATES: dict[str, Callable[[Context], Gate]] = {
    "V1": gate_v1,
    "V2": gate_v2,
    "V3": gate_v3,
    "V4": gate_v4,
    "V5": gate_v5,
    "V6": gate_v6,
    "V7": gate_v7,
    "V8": gate_v8,
    "V9": gate_v9,
    "V10": gate_v10,
    "V11": gate_v11,
    "V12": gate_v12,
    "V13": gate_v13,
}


def run_gates(
    ctx: Context, gates: dict[str, Callable[[Context], Gate]], only: set[str] | None = None
) -> list[Gate]:
    results = []
    for gate_id in GATE_IDS:
        if only and gate_id not in only:
            continue
        check = gates.get(gate_id)
        if not check:
            results.append(Gate(gate_id, ROUGE, ["porte non outillée"]))
            continue
        try:
            results.append(check(ctx))
        except GhError as exc:
            results.append(Gate(gate_id, ROUGE, [str(exc)]))
    return results


def render(gates: list[Gate], ctx: Context) -> str:
    lines = [
        f"# Portes go/no-go {ctx.tag} @ `{ctx.sha[:10]}` ({ctx.now:%Y-%m-%d %H:%M} UTC)",
        "",
        "Généré par `scripts/release/check_gates.py` (feuille de route 2026-12-06 § 2).",
        "",
        "| Porte | Statut | Preuves |",
        "|---|---|---|",
    ]
    for gate in gates:
        evidence = "<br>".join(e.replace("|", "\\|") for e in gate.evidence)
        lines.append(f"| {gate.id} | {gate.status} | {evidence} |")
    not_green = [g.id for g in gates if g.status != VERT]
    lines += [
        "",
        f"**Verdict : {'GO' if not not_green else 'NO-GO'}**"
        + (
            f" ({len(not_green)} porte(s) non verte(s) : {', '.join(not_green)})"
            if not_green
            else ""
        ),
        "",
    ]
    return "\n".join(lines)


def main(
    argv: list[str] | None = None,
    *,
    gh: Gh = gh_cli,
    now: dt.datetime | None = None,
    gates: dict[str, Callable[[Context], Gate]] | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tag", required=True)
    parser.add_argument("--sha")
    parser.add_argument("--root", default=str(ROOT))
    parser.add_argument("--only", default="")
    parser.add_argument("--out")
    parser.add_argument("--json", dest="json_out")
    args = parser.parse_args(argv)
    root = Path(args.root)
    sha = (
        args.sha
        or subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    )
    ctx = Context(root=root, tag=args.tag, sha=sha, now=now or dt.datetime.now(dt.UTC), gh=gh)
    try:
        ctx.ci = ci_run(gh, sha)
    except GhError as exc:
        print(f"ci.yml illisible, portes dépendantes rouges : {exc}", file=sys.stderr)
    only = {g.strip() for g in args.only.split(",") if g.strip()} or None
    unknown = sorted((only or set()) - set(GATE_IDS))
    if unknown:
        parser.error(f"porte(s) inconnue(s) : {', '.join(unknown)} (attendu : V1 à V13)")
    results = run_gates(ctx, GATES if gates is None else gates, only)
    report = render(results, ctx)
    sys.stdout.write(report)
    if args.out:
        Path(args.out).write_text(report, encoding="utf-8")
    if args.json_out:
        payload = {
            "tag": ctx.tag,
            "sha": ctx.sha,
            "generated_at": ctx.now.isoformat(),
            "gates": [asdict(g) for g in results],
        }
        Path(args.json_out).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    return 0 if results and all(g.status == VERT for g in results) else 1


if __name__ == "__main__":
    sys.exit(main())
