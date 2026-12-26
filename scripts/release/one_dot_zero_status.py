#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Tableau de bord 1.0 : portes G1-G10 du plan 2026-12-24 (§ 1), preuves lues, jamais déclarées.

✓ preuve lue et conforme ; ✗ preuve lue et non conforme ; ? preuve illisible (gh en échec,
artefact absent) : jamais ✓ par défaut. Sortie 0 si et seulement si les 10 portes sont ✓.
Lecture seule : gh run list/view, gh api, fichiers du dépôt, count-backlog-etat.sh.

Usage : one_dot_zero_status.py [--only G1,G7] [--json]
Bibliothèque standard seule ; réutilise gh_cli/GhError/workflow_runs de check_gates.py.
"""

import argparse
import datetime as dt
import json
import runpy
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
G = runpy.run_path(str(Path(__file__).with_name("check_gates.py")))
GhError = G["GhError"]
OK, KO, UNKNOWN = "✓", "✗", "?"
GATE_IDS = tuple(f"G{i}" for i in range(1, 11))
FIVE_NEVER_RUN = ("agentic-bench", "chaos", "contributor-cold-start", "e2e-flaky", "tiles-bench")
MIN_BUNDLE_MARGIN_KB = 32
MAX_PROOF_AGE_DAYS = 8  # les workflows de preuve sont hebdomadaires, plus un jour de retard du cron
PERF_METRICS = {"inp:dashboard", "lcp:/", "lcp:/apps/:id", "lcp:/maps/:id", "lcp:/public"}
Cmd = Callable[[list[str]], str]


class Unreadable(Exception):
    """Preuve illisible : la porte devient « ? »."""


def sh(cmd: list[str]) -> str:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    except OSError as exc:
        raise Unreadable(f"{cmd[0]} impossible : {exc}") from exc
    if proc.returncode:
        raise Unreadable(f"{' '.join(cmd)} a échoué : {proc.stderr.strip()}")
    return proc.stdout


class Ctx:
    def __init__(self, root: Path, gh, now: dt.datetime, cmd: Cmd = sh):
        self.root, self.gh, self.now, self.cmd = root, gh, now, cmd

    def runs(self, workflow: str, **kw) -> list[dict]:
        return G["workflow_runs"](self.gh, f"{workflow}.yml", **kw)

    def latest(self, workflow: str, **kw) -> dict | None:
        runs = self.runs(workflow, **kw)
        return runs[0] if runs else None

    def jobs(self, run: dict) -> dict[str, str]:
        view = self.gh(["run", "view", str(run["databaseId"]), "--json", "jobs"]) or {}
        return {j["name"]: j["conclusion"] for j in view.get("jobs", [])}


def _verdict(problems: list[str], evidence: list[str]):
    return (KO if problems else OK), evidence + problems


def _workflow_ok(ctx: Ctx, workflow: str, branch: str = "main"):
    """Dernier run terminé de `branch`, s'il est vert et récent : un vert d'ailleurs ne prouve rien."""
    run = ctx.latest(workflow, branch=branch)
    if run is None:
        return None, f"{workflow}.yml : aucun run terminé sur {branch}"
    line = (
        f"{workflow}.yml run {run['databaseId']} ({branch}, {run['createdAt'][:10]}) : "
        f"{run['conclusion']}"
    )
    if (ctx.now - G["_at"](run)).days >= MAX_PROOF_AGE_DAYS:
        return None, f"{line}, périmé (plus de {MAX_PROOF_AGE_DAYS} jours)"
    return (run if run["conclusion"] == "success" else None), line


def g1(ctx: Ctx):
    rel = ctx.gh(["release", "list", "--limit", "1", "--json", "tagName"]) or []
    if not rel:
        return KO, ["aucune release publiée"]
    tag = rel[0]["tagName"]
    runs = [r for r in ctx.runs("release", branch=tag)]
    if not runs:
        return KO, [f"release.yml : aucun run terminé pour {tag}"]
    jobs = ctx.jobs(runs[0])
    ev = [f"dernier tag {tag} ; release.yml run {runs[0]['databaseId']} : {runs[0]['conclusion']}"]
    bad = []
    if runs[0]["conclusion"] != "success":
        bad.append("release.yml non vert")
    for job in ("verify-published", "github-release"):
        ev.append(f"job {job} : {jobs.get(job, 'absent')}")
        if jobs.get(job) != "success":
            bad.append(f"job {job} non vert")
    return _verdict(bad, ev)


def g2(ctx: Ctx):
    bad, ev = [], []
    for wf in ("cold-install", "upgrade-test"):
        run, line = _workflow_ok(ctx, wf)
        ev.append(line)
        if run is None:
            bad.append(f"{wf} : dernier run non vert")
    return _verdict(bad, ev)


def g3(ctx: Ctx):
    run, line = _workflow_ok(ctx, "restore-drill")
    if run is None:
        return KO, [line]
    pitr = ctx.jobs(run).get("pitr")
    return _verdict(
        [] if pitr == "success" else ["job pitr non vert"], [line, f"job pitr : {pitr}"]
    )


def g4(ctx: Ctx):
    bad, ev = [], []
    guide = (ctx.root / "docs/superpowers/guide-de-travail.md").read_text(encoding="utf-8")
    flaky = [ln.strip() for ln in guide.splitlines() if "INTERMITTENT encore" in ln]
    ev.append(f"guide-de-travail.md : {len(flaky)} test(s) instable(s) documenté(s)")
    bad += ["test instable documenté dans guide-de-travail.md"] * bool(flaky)
    for branch in ("dev", "main"):
        runs = [
            r
            for r in ctx.runs("ci", branch=branch, event="push", limit=100)
            if (ctx.now - G["_at"](r)).days < 7
        ]
        if not runs:
            raise Unreadable(f"ci.yml sur {branch} : aucun run terminé sur 7 jours")
        red = [r for r in runs if r["conclusion"] != "success"]
        ev.append(f"ci.yml {branch} : {len(runs) - len(red)}/{len(runs)} verts sur 7 jours")
        bad += [f"{branch} rouge : run {r['databaseId']} {r['conclusion']}" for r in red[:3]]
        if len(red) > 3:
            bad.append(f"{branch} : … et {len(red) - 3} autre(s) run(s) non vert(s)")
    return _verdict(bad, ev)


def g5(ctx: Ctx):
    bad, ev = [], []
    for wf in FIVE_NEVER_RUN:
        run, line = _workflow_ok(ctx, wf)
        ev.append(line)
        if run is None:
            bad.append(f"{wf} : pas de run vert")
    nights = G["success_streak"](ctx.runs("nightly-journeys", event="schedule"), max_gap_days=1.5)
    if nights and G["_days"](ctx.now - G["_at"](nights[0])) > 1.5:
        ev.append(f"dernière nocturne le {nights[0]['createdAt']}, trop ancienne")
        nights = []
    ev.append(f"nocturne des parcours : {len(nights)}/5 nuits vertes d'affilée")
    if len(nights) < 5:
        bad.append("nocturne : moins de 5 nuits vertes")
    return _verdict(bad, ev)


def _initial_kb(manifest_path: Path) -> float:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entry = next(k for k, v in manifest.items() if v.get("isEntry"))
    seen, files = set(), set()

    def walk(key: str):
        if key in seen or key not in manifest:
            return
        seen.add(key)
        files.add(manifest[key]["file"])
        files.update(manifest[key].get("css", []))
        for imp in manifest[key].get("imports", []):
            walk(imp)

    walk(entry)
    dist = manifest_path.parent.parent
    return sum((dist / f).stat().st_size for f in files) / 1024


def _baseline_problem(path: Path) -> str | None:
    try:
        metrics = json.loads(path.read_text(encoding="utf-8")).get("metrics")
    except (ValueError, AttributeError):
        return "JSON illisible"
    if not isinstance(metrics, dict) or set(metrics) != PERF_METRICS:
        return "métriques attendues : " + ", ".join(sorted(PERF_METRICS))
    if not all(type(v) in (int, float) and v > 0 for v in metrics.values()):
        return "valeurs non mesurées"
    return None


def g6(ctx: Ctx):
    bad, ev = [], []
    base = ctx.root / "shell/e2e/journeys/t03/perf-baseline.json"
    ev.append(f"perf-baseline.json : {'présent' if base.exists() else 'absent'}")
    if not base.exists():
        bad.append("shell/e2e/journeys/t03/perf-baseline.json absent")
    elif problem := _baseline_problem(base):
        bad.append(f"perf-baseline.json : {problem}")
    manifest = ctx.root / "shell/dist/.vite/manifest.json"
    if not manifest.exists():
        ev.append("marge de bundle illisible : shell/dist absent (npm run build)")
        if bad:  # une porte déjà ✗ n'est pas rendue « ? » par une preuve manquante en plus
            return KO, ev + bad
        raise Unreadable("; ".join(ev))
    threshold = float((ctx.root / "shell/.bundle-size-threshold").read_text().strip())
    margin = threshold - _initial_kb(manifest)
    ev.append(
        f"marge de bundle : {margin:.1f} Ko (seuil {threshold:g}, "
        f"requis ≥ {MIN_BUNDLE_MARGIN_KB} Ko)"
    )
    if margin < MIN_BUNDLE_MARGIN_KB:
        bad.append("marge de bundle insuffisante")
    return _verdict(bad, ev)


def g7(ctx: Ctx):
    bad, ev = [], []
    alerts = ctx.gh(["api", "repos/{owner}/{repo}/code-scanning/alerts?state=open&per_page=100"])
    # Une alerte sans outil lisible compte comme CodeQL : le doute ne verdit pas la porte.
    others = [
        a for a in alerts or [] if a.get("tool", {}).get("name", "CodeQL").lower() != "codeql"
    ]
    codeql = len(alerts or []) - len(others)
    ev.append(
        f"alertes CodeQL ouvertes : {codeql} (autres outils, pour information : {len(others)})"
    )
    if codeql:
        bad.append("alertes CodeQL ouvertes")
    pvr = ctx.gh(["api", "repos/{owner}/{repo}/private-vulnerability-reporting"]) or {}
    ev.append(f"private-vulnerability-reporting : {pvr.get('enabled')}")
    if pvr.get("enabled") is not True:
        bad.append("divulgation privée inactive")
    live = ctx.gh(["api", "repos/{owner}/{repo}/branches/main/protection"]) or {}
    want = json.loads((ctx.root / ".github/branch-protection/main.json").read_text())
    have = set((live.get("required_status_checks") or {}).get("contexts", []))
    missing = sorted(set(want["required_status_checks"]["contexts"]) - have)
    admins = (live.get("enforce_admins") or {}).get("enabled")
    ev.append(
        f"protection de main : {len(missing)} contexte(s) manquant(s) ; enforce_admins={admins}"
    )
    if missing or admins is not want["enforce_admins"]:
        bad.append(f"protection de main divergente (manquants : {', '.join(missing) or 'aucun'})")
    ev.append("jeton Docker Hub lecture seule : non vérifiable par API (preuve humaine)")
    return _verdict(bad, ev)


def g8(ctx: Ctx):
    script, backlog = "scripts/revue/count-backlog-etat.sh", "docs/revue/2026-09-04-backlog.md"
    counts = dict(
        ln.split("\t") for ln in ctx.cmd(["sh", script, backlog]).splitlines() if "\t" in ln
    )
    opened = int(counts.get("ouvert", 0))
    ev = [
        f"backlog : {opened} ouvert(s), {counts.get('partiel', 0)} partiel(s), "
        f"total {counts.get('total')}"
    ]
    bad = [f"{opened} entrée(s) ouvertes"] if opened else []
    ids = ""
    for ln in ctx.cmd(["sh", script, backlog, "lists"]).splitlines():
        if ln.startswith("partiel:"):
            ids = ln.removeprefix("partiel:")
    text = (ctx.root / backlog).read_text(encoding="utf-8")
    sections = {s.split()[0]: s for s in text.split("### REV-")[1:]}
    bare = [
        i.strip()
        for i in ids.split(",")
        if "reliquat" not in sections.get(i.strip().removeprefix("REV-"), "").lower()
    ]
    if bare:
        bad.append(f"{len(bare)} partiel(s) sans reliquat : {', '.join(bare[:5])}…")
    return _verdict(bad, ev)


def g9(ctx: Ctx):
    d = ctx.root / "docs/conformite"
    decl, audit = sorted(d.glob("*accessibilit*.md")), sorted(d.glob("*audit*.md"))
    ev = [f"déclaration d'accessibilité : {decl[0].name if decl else 'absente'}"]
    ev.append(f"statut d'audit RGAA : {audit[0].name if audit else 'absent'}")
    return _verdict(
        [m for m, f in (("déclaration absente", decl), ("audit absent", audit)) if not f], ev
    )


G10_FILES = (
    "core/tests/test_feature_inventory.py",
    "scripts/check_claude_md_size.py",
    "core/tests/test_claude_md_size.py",
    "core/tests/test_docs_links.py",
    "core/tests/test_docs_archive.py",
    "docs/revue/inventaire-fonctionnalites.jsonl",
)


def g10(ctx: Ctx):
    missing = [p for p in G10_FILES if not (ctx.root / p).exists()]
    ev = [
        f"{len(G10_FILES) - len(missing)}/{len(G10_FILES)} gardes docs présentes "
        "(présence, pas exécution)"
    ]
    return _verdict([f"garde absente : {p}" for p in missing], ev)


GATES = {f"G{i}": fn for i, fn in enumerate((g1, g2, g3, g4, g5, g6, g7, g8, g9, g10), 1)}


def evaluate(ctx: Ctx, only: list[str]) -> list[dict]:
    out = []
    for gid in only:
        try:
            status, evidence = GATES[gid](ctx)
        except (GhError, Unreadable, OSError, KeyError, ValueError, StopIteration) as exc:
            status, evidence = UNKNOWN, [f"preuve illisible : {exc!r}"]
        out.append({"id": gid, "status": status, "evidence": evidence})
    return out


def render(results: list[dict]) -> str:
    lines = []
    for r in results:
        lines.append(f"{r['status']} {r['id']}")
        lines += [f"    {e}" for e in r["evidence"]]
    ok = sum(r["status"] == OK for r in results)
    return "\n".join(lines) + f"\n\n{ok}/{len(results)} portes ✓\n"


def main(argv=None, *, gh=None, now=None, root: Path = ROOT, cmd: Cmd = sh) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", default="")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    only = [g.strip() for g in args.only.split(",") if g.strip()] or list(GATE_IDS)
    unknown = [g for g in only if g not in GATES]
    if unknown:
        parser.error(f"portes inconnues : {', '.join(unknown)}")
    ctx = Ctx(root, gh or G["gh_cli"], now or dt.datetime.now(dt.UTC), cmd)
    results = evaluate(ctx, only)
    sys.stdout.write(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n" if args.json else render(results)
    )
    return 0 if all(r["status"] == OK for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
