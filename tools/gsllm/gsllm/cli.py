# SPDX-License-Identifier: Apache-2.0
"""``python3 -m gsllm``: the pilot's CLI (Claude locally, the workflows in CI).

Exit codes: 0 ok (a tick that stopped on no-route/time is ok), 2 usage or validation error,
1 internal or external failure (gh, git, provider). Output never contains an environment value:
env vars are named, never printed. Network: only ``providers check --live`` (one minimal call per
routable route), ``providers sync`` (one GET /models, refused for a disabled provider or an unmet
``requires_env_true`` gate so a key is never sent there; data_use consent is not required since no
repository data is sent) and ``tick`` (the panel) reach a provider;
``collect``/``publish`` only run ``gh`` through the injected runner and never load a provider.

Crash safety: ``tick`` and ``providers check --live`` save the state in a ``finally`` (ledger and queue
are also checkpointed after each job), so spent quota is never forgotten, even on a crash or Ctrl-C.
Internal error messages are redacted with sanitize.redact, which ignores values shorter than 6
characters (masking "1" would corrupt the text): such values are not secrets by any provider's format.
``findings accept|reject`` write the local ``--state`` directory: run them on a fresh checkout of the
``automation/state`` branch and push it before the next tick's ``collect`` restores the state,
otherwise the next ``persist`` overwrites the decision (one writer at a time).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from . import client, exam, journal, review, watch
from .jobs import BACKGROUND_FLOOR, JOB_TYPES, REVIEW_PRIORITY, Job, JobContext, Queue, Tick, change_lots, git_range_resolves, load_rules, record_feedback, routable
from .ledger import Ledger, QuotaExceeded
from .manifest import ManifestError, load_providers
from .panel import Panel
from .publish import (_REPO, MODES, SHA, apply_plan, count_published_today, existing_fingerprints_from,
                      plan_publication, verdict_to_record)
from .router import Need, Route, Router
from .runtime import (PUBLISHABLE, Repo, catalog_items, clean, compact_findings, load_inputs,
                      looks_free, merge_findings, normalize_item, write_json)
from .sanitize import defang, redact
from .state import StateError, load_state, save_state

PROVIDERS_DIR = Path(__file__).resolve().parent.parent / "providers"
PERF_FIELDS = ("ok", "fail", "accepted", "rejected")
GH_TIMEOUT = 120
GH_FIELDS = "number,title,body,labels,author,createdAt,comments,state"
_FP = re.compile(r"[0-9a-f]{16}\Z")
_LOGIN = re.compile(r"(app/)?[A-Za-z0-9][A-Za-z0-9-]{0,38}(\[bot\])?\Z")  # app/<name>: gh's GitHub App author
_SENSITIVE = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|ACCOUNT", re.I)
LIVE_PROMPT = [{"role": "user", "content": 'Réponds exactement {"ok": true}'}]


class UsageError(Exception):
    pass


@dataclass(frozen=True)
class Ctx:
    args: argparse.Namespace
    env: dict
    run: Callable
    out: object
    err: object
    clock: Callable[[], float]
    sleep: Callable[[float], None] = time.sleep

    def say(self, *lines) -> None:
        for line in lines:
            print(line, file=self.out)

    def warn(self, line) -> None:
        print(line, file=self.err)


# -- shared loading --------------------------------------------------------------
def _providers(c: Ctx) -> dict:
    return load_providers(Path(c.args.providers))


def _state(c: Ctx) -> dict:
    return load_state(Path(c.args.state))


def _save(c: Ctx, directory, partial: dict) -> None:
    Path(directory).mkdir(parents=True, exist_ok=True)
    save_state(Path(directory), partial)


def _perf(raw) -> dict:
    """perf.json is semi-trusted: keep well-formed counters only."""
    raw = raw if isinstance(raw, dict) else {}
    return {k: {f: (v.get(f) if type(v.get(f)) is int and v.get(f) >= 0 else 0) for f in PERF_FIELDS}
            for k, v in raw.items() if isinstance(k, str) and isinstance(v, dict)}


def _rules(c: Ctx):
    return load_rules(resolve_range=lambda r: git_range_resolves(c.args.checkout, r, run=c.run))


def _gh(c: Ctx, argv: list, stdin: str | None = None):
    kw = {"input": stdin.encode()} if stdin is not None else {}
    return c.run(["gh", *argv], shell=False, capture_output=True, timeout=GH_TIMEOUT, check=False, **kw)


def _text(r) -> str:
    return r.stdout.decode("utf-8", "replace") if isinstance(r.stdout, bytes) else (r.stdout or "")


def _read_json(path: Path, max_bytes: int = 20 * 1024 * 1024):
    try:
        if Path(path).stat().st_size > max_bytes:
            raise UsageError(f"{path} : trop volumineux")
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise UsageError(f"{path} : illisible ({type(e).__name__})") from e


# -- status ------------------------------------------------------------------------
def cmd_status(c: Ctx) -> int:
    st, providers, now = _state(c), _providers(c), c.clock()
    ledger, perf = Ledger(st.get("ledger.json"), clock=c.clock), _perf(st.get("perf.json"))
    router = Router(providers, ledger, c.env, perf, clock=c.clock)
    routes = []
    for p in providers.values():
        for m in p.models:
            r = Route(p, m)
            s = perf.get(r.key, dict.fromkeys(PERF_FIELDS, 0))
            judged = s["accepted"] + s["rejected"]
            routes.append({
                "route": r.key, "family": m.family, "state": clean(router.route_issue(r) or "prêt"),
                "limits": {d: {"used": ledger.used(r.key, d, p.reset_hour_utc), "limit": v} for d, v in m.limits.items()},
                "reserve": p.reserve, "hours_to_reset": round((ledger.window("rpd", p.reset_hour_utc, now)[1] - now) / 3600, 1),
                "pressure": round(router.pressure(r), 4), "ok": s["ok"], "fail": s["fail"],
                "precision": round(s["accepted"] / judged, 3) if judged else None})
    jobs = (st.get("queue.json") or {}).get("jobs")
    store = st.get("findings.json") or {}
    pending = sum(1 for e in store.values() if isinstance(e, dict) and e.get("status") in PUBLISHABLE and e.get("human") is None)
    doc = {"routes": routes, "queue": len(jobs) if isinstance(jobs, list) else 0, "findings": len(store),
           "findings_pending": pending}
    if c.args.json:
        c.say(json.dumps(doc, ensure_ascii=False, indent=2))
        return 0
    for r in routes:
        dims = " ".join(f"{d}={v['used']}/{v['limit']}" for d, v in r["limits"].items())
        prec = "-" if r["precision"] is None else f"{r['precision']:.0%}"
        c.say(f"{r['route']} [{r['family']}] : {r['state']} | {dims} | réserve {r['reserve']:.0%} | "
              f"remise dans {r['hours_to_reset']} h | pression {r['pressure']} | ok/échec {r['ok']}/{r['fail']} | précision {prec}")
    c.say(f"file : {doc['queue']} job(s) ; constats : {doc['findings']} dont {pending} publiable(s) non jugé(s)")
    return 0


# -- report (G01: dry-run observation, G02's publication criterion) -------------------
OBSERVATION_DAYS, MIN_JUDGED, MIN_ACCEPT_RATE = 7, 20, 0.5
_DECISIONS = {"publish": "ouvrir la publication : gh variable set GSLLM_PUBLISH --body true",
              "adjust_panel": "précision < 50 % : ajuster le panel avant toute publication",
              "insufficient_sample": f"moins de {MIN_JUDGED} constats jugés : continuer à juger",
              "observation_in_progress": f"moins de {OBSERVATION_DAYS} jours observés : continuer le dry-run"}


def _report_doc(st: dict, providers: dict, now: float) -> dict:
    calls: dict[str, dict[str, int]] = {}
    for key, s in _perf(st.get("perf.json")).items():
        row = calls.setdefault(key.split("/", 1)[0], {"ok": 0, "fail": 0})
        row["ok"], row["fail"] = row["ok"] + s["ok"], row["fail"] + s["fail"]
    usage = (st.get("ledger.json") or {}).get("usage")
    called = {k.split("/", 1)[0] for k in (usage if isinstance(usage, dict) else {})}
    called |= {pid for pid, r in calls.items() if r["ok"] + r["fail"]}
    # Zero cost, structurally: every provider ever called is enabled and behind an economic gate.
    # ponytail: the providers' billing consoles stay the proof; this only catches a paid route by construction.
    violations = sorted(pid for pid in called if pid not in providers or not providers[pid].enabled
                        or not providers[pid].requires_env_true)
    everything = [e for e in (st.get("findings.json") or {}).values() if isinstance(e, dict)]
    judged = [e for e in everything if not _is_triage(e) and e.get("human") in ("accepted", "rejected")]
    accepted = sum(1 for e in judged if e["human"] == "accepted")
    seen = [e["first_seen"] for e in everything if type(e.get("first_seen")) in (int, float)]
    days = round((now - min(seen)) / 86400, 1) if seen else 0.0
    rate = round(accepted / len(judged), 3) if judged else None
    decision = ("observation_in_progress" if days < OBSERVATION_DAYS else "insufficient_sample"
                if len(judged) < MIN_JUDGED else "publish" if accepted / len(judged) >= MIN_ACCEPT_RATE
                else "adjust_panel")
    return {"observed_days": days, "calls": calls, "judged": len(judged), "accepted": accepted, "accept_rate": rate,
            "decision": decision, "cost_violations": violations}


def cmd_report(c: Ctx) -> int:
    doc = _report_doc(_state(c), _providers(c), c.clock())
    rate, violations = doc["accept_rate"], doc["cost_violations"]
    if c.args.json:
        c.say(json.dumps(doc, ensure_ascii=False, indent=2))
    else:
        c.say(f"observation : {doc['observed_days']} jour(s) (premier constat)")
        c.say(*(clean(f"{pid} : {r['ok']} ok / {r['fail']} échec") for pid, r in sorted(doc["calls"].items())))
        c.say(f"constats acceptés : {doc['accepted']}/{doc['judged']}" + ("" if rate is None else f" ({rate:.0%})"))
        c.say(f"décision : {_DECISIONS[doc['decision']]}")
        coverage, cases = _state(c).get("coverage.json", {}), exam.load_cases()
        c.say("examen des modèles :", *(clean(f"  {k} : {state}, {seen} cas passés, {good} bonnes réponses "
                                              f"({true} vrais défauts, {false} fausses alertes)")
                                        for k, seen, good, true, false, state in journal.exam_rows(coverage, cases)))
        c.say("contre-expertise :", *(clean(ln) for ln in journal.refutations(coverage)))
        c.say("coût zéro : " + ("toutes les routes appelées sont derrière une porte économique" if not violations
                                else "VIOLATION, fournisseur(s) sans porte économique : " + clean(", ".join(violations))))
    return 1 if violations else 0


# -- dashboard (G03: Markdown page generated into docs/, from the state only) ---------
def _cell(text) -> str:
    """Untrusted text in a Markdown table cell: defanged, one line, pipes escaped."""
    return " ".join(defang(str(text), max_chars=100, allowed_hosts=()).split()).replace("|", "\\|")


def _day(ts) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d") if type(ts) in (int, float) else "-"


def cmd_dashboard(c: Ctx) -> int:
    st, providers, now = _state(c), _providers(c), c.clock()
    ledger, perf = Ledger(st.get("ledger.json"), clock=c.clock), _perf(st.get("perf.json"))
    # Empty env: the page must not depend on where it is generated (keys, consent, gates live in CI).
    router = Router(providers, ledger, {}, perf, clock=c.clock)
    lines = [f"# Tableau de bord gsllm — {datetime.fromtimestamp(now, timezone.utc):%Y-%m-%d %H:%M} UTC", "",
             ("> Page générée par `python3 -m gsllm --state <état> dashboard --out <page>` (ADR 0041, runbook "
              "`docs/runbooks/gsllm.md`) depuis la branche `automation/state` : ne pas éditer à la main. "
              "L'état d'une route ne lit que le registre ; clés, consentement et portes se lisent avec `status` en CI."),
             "", "## Quotas", "",
             "| Route | Famille | Utilisé / limite | Remise dans | Appels | Précision | État |",
             "|---|---|---|---|---|---|---|"]
    for p in providers.values():
        for m in p.models:
            r = Route(p, m)
            s = perf.get(r.key, dict.fromkeys(PERF_FIELDS, 0))
            judged = s["accepted"] + s["rejected"]
            dims = ", ".join(f"{d} {ledger.used(r.key, d, p.reset_hour_utc)}/{v}" for d, v in m.limits.items())
            hours = round((ledger.window("rpd", p.reset_hour_utc, now)[1] - now) / 3600, 1)
            state = "désactivé" if not p.enabled else router.quota_issue(r) or "disponible"
            prec = "-" if not judged else f"{s['accepted'] / judged:.0%}".replace("%", " %")
            lines.append(f"| {_cell(r.key)} | {_cell(m.family)} | {dims} | {hours} h | {s['ok']} ok / {s['fail']} échec "
                         f"| {prec} | {_cell(state)} |")
    rep = _report_doc(st, providers, now)
    rate = "-" if rep["accept_rate"] is None else f"{rep['accept_rate']:.0%}".replace("%", " %")
    jobs = (st.get("queue.json") or {}).get("jobs")
    lines += ["", "## Bilan du dry-run", "",
              f"- observation : {rep['observed_days']} jour(s) depuis le premier constat",
              *(f"- {_cell(pid)} : {r['ok']} ok / {r['fail']} échec" for pid, r in sorted(rep["calls"].items())),
              f"- constats acceptés : {rep['accepted']}/{rep['judged']} ({rate})",
              f"- décision : {_DECISIONS[rep['decision']]}",
              "- coût zéro : " + ("toutes les routes appelées sont derrière une porte économique"
                                  if not rep["cost_violations"] else
                                  "VIOLATION, " + _cell(", ".join(rep["cost_violations"]))),
              f"- file : {len(jobs) if isinstance(jobs, list) else 0} job(s)"]
    lines += ["", "## Examen des modèles", "",
              f"Un modèle est admis à partir de {exam.PASS} bonnes réponses, dont {exam.PASS_SIDE} de chaque côté.", "",
              *journal.exam_table(st.get("coverage.json") or {}, exam.load_cases(), _cell)]
    store = {fp: e for fp, e in (st.get("findings.json") or {}).items() if isinstance(e, dict) and _FP.match(fp)}
    kept = [(fp, e) for fp, e in store.items() if not _is_triage(e)]
    counts: dict[str, int] = {}
    for _, e in kept:
        counts[_cell(e.get("status"))] = counts.get(_cell(e.get("status")), 0) + 1
    # ADR 0041: docs/ is a publication channel, so only the verified survivor or a human verdict is listed.
    listed = sorted(((fp, e) for fp, e in kept if e.get("status") in PUBLISHABLE or e.get("human") is not None),
                    key=lambda x: (x[1].get("first_seen") if type(x[1].get("first_seen")) in (int, float) else 0, x[0]))
    lines += ["", "## Constats", "",
              "Par statut : " + (", ".join(f"{k} : {v}" for k, v in sorted(counts.items())) or "aucun")
              + f" ; triage : {len(store) - len(kept)} (jamais publiable, non listé) ; "
              + f"non vérifiés : {len(kept) - len(listed)} (comptés, non listés).",
              "Chaque affirmation est une sortie de modèle non fiable (texte neutralisé) : une hypothèse à reproduire.",
              "", "| Empreinte | Statut | Jugement | Vu le | Affirmation |", "|---|---|---|---|---|"]
    lines += [f"| {fp} | {_cell(e.get('status'))} | {_cell(e.get('human') or '-')} | {_day(e.get('first_seen'))} "
              f"| {_cell(_claim(e))} |" for fp, e in listed]
    out = Path(c.args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(clean(ln) + "\n" for ln in lines), encoding="utf-8")
    c.say(f"dashboard : {len(listed)} constat(s) -> {out}")
    return 0


# -- providers ---------------------------------------------------------------------
def cmd_providers_check(c: Ctx) -> int:
    providers = _providers(c)
    st = _state(c) if c.args.live else {}
    ledger = Ledger(st.get("ledger.json"), clock=c.clock)
    router = Router(providers, ledger, c.env, _perf(st.get("perf.json")), clock=c.clock)
    for p in providers.values():
        issues = router.provider_issues(p)
        c.say(f"{p.id} : {len(p.models)} modèle(s), data_use={p.data_use}, "
              + ("utilisable" if not issues else "non utilisable : " + " ; ".join(issues)))
    if not c.args.live:
        c.say(f"{len(providers)} manifeste(s) valide(s) ; aucun appel réseau (--live pour sonder)")
        return 0
    panel = Panel(router, ledger, c.env, read_file=lambda path: None)
    calls = 0
    try:
        for p in providers.values():
            for m in p.models:
                r = Route(p, m)
                issue = router.route_issue(r)
                if issue:
                    c.say(f"  {r.key} : ignoré ({clean(issue)})")
                    continue
                calls += 1
                try:
                    panel._ask(r, LIVE_PROMPT, Need(est_input=20, est_output=16))
                except QuotaExceeded:
                    c.say(f"  {r.key} : quota local atteint, aucun appel")
                    continue
                except client.ProviderError as e:
                    c.say(f"  {r.key} : échec ({e.kind})")
                    continue
                obs = ledger.to_state()["obs"].get(r.key, {})
                seen = ", ".join(f"{d} reste {o['remaining']}" for d, o in obs.items()) or "aucun en-tête de quota"
                c.say(f"  {r.key} : ok ({seen})")
    finally:  # the spend of the routes already probed is never lost
        _save(c, c.args.state, {"ledger.json": ledger.to_state(), "perf.json": router.perf})
    c.say(f"{calls} appel(s) ; quotas observés enregistrés dans {c.args.state}/ledger.json")
    return 0


def cmd_providers_sync(c: Ctx) -> int:
    providers = _providers(c)
    p = providers.get(c.args.id)
    if p is None:
        raise UsageError(f"fournisseur inconnu : {c.args.id!r} (connus : {', '.join(sorted(providers))})")
    issues = Router(providers, Ledger(), c.env).provider_issues(p, consent=False)
    if issues:
        raise UsageError(f"{p.id} : catalogue non interrogé, la clé n'est pas envoyée ({' ; '.join(issues)})")
    try:
        items = catalog_items(client.list_models(p, c.env))
    except client.ProviderError as e:
        c.warn(f"{p.id} : catalogue indisponible ({e.kind})")
        return 1
    if items is None:
        c.say(f"{p.id} : format de catalogue non reconnu (attendu {{\"data\": [{{\"id\": ...}}]}}) ; aucune proposition")
        return 1
    ids, mine = {i["id"] for i in items}, {m.id for m in p.models}
    free = sorted({i["id"] for i in items if looks_free(i)} - mine)
    gone = sorted(mine - ids)
    c.say(f"Proposition pour {p.id} (aucun fichier modifié, à reporter à la main dans {p.id}.toml) :",
          "Modèles du catalogue qui semblent gratuits, absents du manifeste :",
          *([f"  + {clean(i)[:200]}" for i in free] or ["  (aucun)"]),
          "Modèles du manifeste absents du catalogue :",
          *([f"  - {i}" for i in gone] or ["  (aucun)"]))
    return 0


# -- queue ---------------------------------------------------------------------------
def _enqueue(c: Ctx, jtype: str, many: list, priority: int) -> int:
    queue = Queue(_state(c).get("queue.json", {}), _rules(c))
    for params in many:
        digest = hashlib.sha256(json.dumps([jtype, params], sort_keys=True).encode()).hexdigest()[:12]
        try:
            queue.push(Job(f"cli:{digest}", jtype, params, priority, float(c.clock())))
        except ValueError as e:  # Queue.push is the validation boundary (unknown type included)
            raise UsageError(f"{e} (types connus : {', '.join(sorted(JOB_TYPES))})") from e
        c.say(f"en file : {jtype} {json.dumps(params, ensure_ascii=False)} priorité {priority} ({len(queue)} job(s))")
    _save(c, c.args.state, {"queue.json": queue.to_state()})
    return 0


def cmd_enqueue(c: Ctx) -> int:
    params = {}
    for kv in c.args.param:
        if "=" not in kv:
            raise UsageError(f"--param attend k=v, reçu {kv!r}")
        k, v = kv.split("=", 1)
        params[k] = v
    return _enqueue(c, c.args.type, [params], c.args.priority)


def cmd_challenge(c: Ctx) -> int:
    rng = c.args.range
    if not git_range_resolves(c.args.checkout, rng, run=c.run):
        raise UsageError(f"range non résolue : {rng!r}")
    repo = Repo(c.args.checkout)
    repo.already = _state(c).get("coverage.json", {})
    lots = change_lots(repo.diff_files(rng))
    if not lots:
        c.say("rien à relire : documentation, fichiers générés ou versions déjà relues")
    return _enqueue(c, "challenge_change", [{"range": rng, "lot": n} for n in range(1, len(lots) + 1)], REVIEW_PRIORITY)


def cmd_pause(c: Ctx) -> int:
    c.say("gh variable set GSLLM_ENABLED --body false", "(commande à lancer soi-même : la CLI n'appelle pas gh)")
    return 0


def cmd_resume(c: Ctx) -> int:
    c.say("gh variable set GSLLM_ENABLED --body true", "(commande à lancer soi-même : la CLI n'appelle pas gh)")
    return 0


# -- tick ------------------------------------------------------------------------------
def _review_report(c: Ctx, repo: Repo, rng: str, report, store: dict) -> None:
    """What the review of a change really covered (stdout, annotation, job summary): silence is not a clean bill."""
    done = {j.params["lot"] for j in report.done if j.type == "challenge_change"}
    lots = change_lots(repo.diff_files(rng))
    changes = repo.changes(rng)
    before = [p for p, _, new in changes if review.read_key(p, new) in repo.already]
    unread = sorted({p for n, (paths, _) in enumerate(lots, 1) if n not in done for p in paths})
    line = (f"{len(changes) - len(unread)} fichier(s) relu(s) sur {len(changes)}, dont {len(before)} déjà relu(s) sur dev "
            f"et {len(done)} lot(s) sur {len(lots)} à l'instant (hors documentation et fichiers générés)")
    head = ("revue complète" if not unread else "revue partielle" if done or before
            else "REVUE NON FAITE : aucun modèle disponible")
    c.say(f"{head} — {line}")
    if unread and c.env.get("GITHUB_ACTIONS") == "true":
        c.say(f"::warning title=gsllm::{head} — {line}")
    summary = c.env.get("GITHUB_STEP_SUMMARY")
    if not summary:
        return
    records = [(v.status, verdict_to_record(v)["finding"], v.notes) for v in report.verdicts]
    now, paths = {v.fingerprint for v in report.verdicts}, {p for p, _, _ in changes}
    known = [(e["status"], e["finding"], e.get("notes", ())) for fp, e in store.items()
             if fp not in now and isinstance(e, dict) and e.get("status") in PUBLISHABLE and e.get("human") != "rejected"
             and isinstance(e.get("finding"), dict)
             and any(x.get("path") in paths for x in e["finding"].get("evidence", []))]
    rows = [f"**{head}** — {line}"]
    for title, group in (("Constats de cette revue", records), ("Constats déjà relevés sur dev", known)):
        rows += ["", f"**{title}**", ""] if group else []
        for status, f, notes in group:
            where = ", ".join(f"{x['path']}:{x['line_start']}" for x in f["evidence"])
            rows.append(f"- {status} ({f.get('severity', '?')}) {f['claim']} — {where} — {' ; '.join(notes)}")
    if not records and not known and not unread:
        rows += ["", "Aucun constat."]
    rows += ["", f"Non relus : {', '.join(unread[:100])}"] if unread else []
    with open(summary, "a", encoding="utf-8") as out:
        out.write("## gsllm, revue du changement\n\n" + "".join(
            (ln if ln.startswith("**") else clean(defang(ln, allowed_hosts=()))) + "\n" for ln in rows) + "\n")


def cmd_tick(c: Ctx) -> int:
    providers, st = _providers(c), _state(c)
    try:
        issues = load_inputs(Path(c.args.inputs) if c.args.inputs else None)
    except (OSError, ValueError) as e:
        raise UsageError(f"inputs illisibles ({type(e).__name__})") from e
    try:
        repo = Repo(c.args.checkout, run=c.run)
    except ValueError as e:
        raise UsageError(str(e)) from e
    rules = load_rules(resolve_range=lambda r: git_range_resolves(str(repo.root), r, run=c.run))
    ledger = Ledger(st.get("ledger.json"), clock=c.clock)
    router = Router(providers, ledger, c.env, _perf(st.get("perf.json")), clock=c.clock)
    queue = Queue(st.get("queue.json", {}), rules)
    coverage = st.get("coverage.json", {})
    store = st.get("findings.json", {})
    out = Path(c.args.out or c.args.state)
    verdicts_out = Path(c.args.verdicts_out) if c.args.verdicts_out else out / "verdicts" / "verdicts.json"
    panel = Panel(router, ledger, c.env, repo.read_file)
    ctx = JobContext(panel, repo.read_file, repo.diff_files, repo.read_at, repo.git_log, issues.get, repo.module_files)
    trace = journal.Trace(panel, {k: t.run for k, t in JOB_TYPES.items()})
    cases, contested, catalogs, broken = exam.load_cases(), [], [], []
    start = c.clock()

    def checkpoint() -> None:
        _save(c, out, {"ledger.json": ledger.to_state(), "queue.json": queue.to_state()})
    tick, added_lots = None, 0
    try:
        if c.args.no_rotation:
            repo.already = coverage
        else:
            added_lots = review.enqueue(repo, queue, coverage, float(c.clock()))
        tick = Tick(queue=queue, is_runnable=routable(router), max_seconds=c.args.max_seconds,
                    max_jobs=c.args.max_jobs, clock=c.clock, ctx=ctx, checkpoint=checkpoint,
                    runners=trace.runners, wait=c.sleep)
        tick.run()
        if not c.args.no_rotation:  # after the reviews, with what the day can spare
            router.floor = BACKGROUND_FLOOR

            def out_of_time() -> bool:
                return c.clock() - start >= c.args.max_seconds
            try:
                catalogs = watch.look(router, coverage, float(c.clock()))
                idle = 0
                while idle < 2 and not out_of_time():  # one empty round may only be a per-minute limit: wait it out once
                    before = len(panel.calls)
                    if n := exam.refute(panel, repo, coverage, issues, cases, c.clock, review.BASE):
                        contested.append(n)
                    exam.sit(panel, coverage, cases, c.clock, out_of_time)
                    idle = 0 if len(panel.calls) > before else idle + 1
                    if idle == 1 and exam.pending(router, coverage, cases):
                        c.sleep(61)
                    elif idle:
                        break
            except Exception as e:  # noqa: BLE001 - reported below; it must never hide the reviews already done
                broken.append(f"examen ou veille interrompu : erreur interne ({type(e).__name__})")
    finally:  # crash or Ctrl-C: spent quota, queue, perf, coverage, finished verdicts and findings are kept
        verdicts = tick.report.verdicts if tick is not None else []
        try:
            # a fingerprint a human already judged is never re-emitted (a rejected finding stays unpublished)
            judged = {fp for fp, e in store.items() if isinstance(e, dict) and e.get("human") is not None}
            if tick is not None and not c.args.no_rotation:
                review.record(repo, coverage, tick.report.done, float(c.clock()))
            merge_findings(store, verdicts, c.clock())
            publishable = [verdict_to_record(v) for v in verdicts if v.status in PUBLISHABLE and v.fingerprint not in judged]
            write_json(verdicts_out, publishable)
        finally:
            _save(c, out, {"ledger.json": ledger.to_state(), "queue.json": queue.to_state(), "perf.json": router.perf,
                           "coverage.json": coverage, "findings.json": compact_findings(store)})
    report = tick.report
    secrets = [v for k, v in c.env.items() if _SENSITIVE.search(k)]
    c.say(f"tick : {report.jobs_run} job(s), arrêt={report.stopped}, {len(report.verdicts)} verdict(s) dont "
          f"{len(publishable)} publiable(s), {panel.calls_made} appel(s), file={len(queue)}")
    rng = c.env.get("GSLLM_RANGE") or ""
    head = repo.commit("HEAD")
    if c.args.no_rotation:
        target = f"changement {rng}, jusqu'au commit {repo.commit(rng.split('..')[-1]) or 'inconnu'}" if rng else f"commit {head}"
    else:
        target = f"branche {repo.branch() or 'inconnue'}, commit {head}"
    when = datetime.fromtimestamp(c.clock(), timezone.utc)
    lines = journal.render(title=f"gsllm, passage du {when:%Y-%m-%d %H:%M} UTC", repo=repo, target=target, trace=trace,
                           queue=queue, router=router, coverage=coverage, cases=cases, contested=contested,
                           catalogs=catalogs, extra_errors=broken, secrets=secrets, background=not c.args.no_rotation)
    c.say(*lines)
    if summary := c.env.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n\n")
    if not c.args.no_rotation:
        left = sum(j["type"] == "challenge_change" for j in queue.to_state()["jobs"])
        read = sum(j.type == "challenge_change" for j in report.done)
        if added_lots or read or left:
            c.say(f"relecture au fil de l'eau : {added_lots} lot(s) ajouté(s), {read} relu(s), {left} en attente")
    elif git_range_resolves(str(repo.root), rng, run=c.run):
        _review_report(c, repo, rng, report, store)
    return 0


# -- findings ------------------------------------------------------------------------
def _store_entry(c: Ctx):
    if not _FP.match(c.args.fp):
        raise UsageError("empreinte attendue : 16 caractères hexadécimaux minuscules")
    st = _state(c)
    store = st.get("findings.json", {})
    if not isinstance(store.get(c.args.fp), dict):
        raise UsageError(f"constat inconnu : {c.args.fp}")
    return st, store, store[c.args.fp]


def _claim(e: dict) -> str:
    f = e.get("finding")
    claim = f.get("claim") if isinstance(f, dict) else None
    return " ".join(defang(claim if isinstance(claim, str) else "", max_chars=100, allowed_hosts=()).split())


def _is_triage(e: dict) -> bool:
    """A triage outcome (issue valid / needs-info): bookkeeping, never publishable."""
    f = e.get("finding")
    return isinstance(f, dict) and f.get("kind") == "triage"


def cmd_findings_list(c: Ctx) -> int:
    store = _state(c).get("findings.json", {})
    rows = [{"fingerprint": fp, "status": e.get("status"), "human": e.get("human"), "first_seen": e.get("first_seen"),
             "models": e.get("models"), "claim": _claim(e)}
            for fp, e in store.items() if isinstance(e, dict) and (c.args.all or not _is_triage(e))
            and (c.args.status is None or e.get("status") == c.args.status)]
    rows.sort(key=lambda r: (r["first_seen"] if type(r["first_seen"]) in (int, float) else 0, r["fingerprint"]))
    if c.args.json:
        c.say(clean(json.dumps(rows, ensure_ascii=False)))
        return 0
    for r in rows:
        c.say(clean(f"{r['fingerprint']} {r['status']} {r['human'] or '-'} {r['claim']}"))
    c.say(f"{len(rows)} constat(s)")
    return 0


def cmd_findings_show(c: Ctx) -> int:
    _, _, entry = _store_entry(c)
    text = json.dumps({"fingerprint": c.args.fp, **entry}, ensure_ascii=False, indent=2, sort_keys=True)
    c.say(*(clean(line) for line in text.splitlines()))
    return 0


def _judge(c: Ctx, accepted: bool) -> int:
    st, store, entry = _store_entry(c)
    if entry.get("human") is not None:
        raise UsageError(f"constat déjà jugé ({clean(entry.get('human'))}) : aucun double comptage")
    if accepted and entry.get("status") not in PUBLISHABLE:
        raise UsageError(f"constat non publiable ({clean(entry.get('status'))}) : rien à créditer aux modèles")
    perf = _perf(st.get("perf.json"))
    models = [m for m in entry.get("models") or [] if isinstance(m, str)]
    record_feedback(perf, models, accepted)
    entry["human"], entry["reason"] = ("accepted" if accepted else "rejected"), (c.args.reason or "")[:500]
    _save(c, c.args.state, {"perf.json": perf, "findings.json": compact_findings(store)})
    c.say(f"{c.args.fp} : {entry['human']} ; perf mise à jour pour {', '.join(models) or 'aucun modèle'}")
    return 0


def cmd_findings_accept(c: Ctx) -> int:
    return _judge(c, True)


def cmd_findings_reject(c: Ctx) -> int:
    return _judge(c, False)


# -- collect / publish (GitHub side, no LLM, no provider) ---------------------------
def cmd_collect(c: Ctx) -> int:
    if c.args.repo is not None and (not _REPO.match(c.args.repo) or ".." in c.args.repo):
        raise UsageError("--repo attend owner/name")
    doc = {}
    for kind, key in (("issue", "issues"), ("pr", "pulls")):
        argv = [kind, "list", "--state", "all", "--limit", str(c.args.limit), "--json", GH_FIELDS]
        r = _gh(c, argv + (["--repo", c.args.repo] if c.args.repo else []))
        if r.returncode != 0:
            c.warn(f"gh {kind} list a échoué (code {r.returncode})")
            return 1
        try:
            items = json.loads(_text(r))
        except ValueError:
            c.warn(f"gh {kind} list : sortie non JSON")
            return 1
        doc[key] = [i for i in map(normalize_item, items if isinstance(items, list) else []) if i]
    path = Path(c.args.out) / "inputs.json"
    write_json(path, doc)
    c.say(f"collect : {len(doc['issues'])} issue(s), {len(doc['pulls'])} PR -> {path}")
    return 0


def cmd_publish(c: Ctx) -> int:
    a = c.args
    if not _REPO.match(a.repo) or ".." in a.repo:
        raise UsageError("--repo attend owner/name")
    if not _LOGIN.match(a.bot_login):
        raise UsageError("--bot-login invalide")
    if a.sha is not None and not SHA.match(a.sha):
        raise UsageError("--sha attend 40 caractères hexadécimaux minuscules")
    verdicts = _read_json(Path(a.verdicts))
    if not isinstance(verdicts, list):
        raise UsageError("verdicts : liste JSON attendue")
    r = _gh(c, ["issue", "list", "--repo", a.repo, "--state", "all", "--label", "llm-finding",
                "--limit", str(a.limit), "--json", "body,labels,author,createdAt"])
    if r.returncode != 0:
        c.warn(f"gh issue list a échoué (code {r.returncode}) : publication annulée")
        return 1
    now = datetime.fromtimestamp(c.clock(), timezone.utc)
    try:
        existing = existing_fingerprints_from(_text(r), bot_logins=[a.bot_login], limit=a.limit)
        today = count_published_today(_text(r), now, bot_logins=[a.bot_login], limit=a.limit)
    except ValueError as e:
        c.warn(f"publication annulée : {e}")
        return 1
    plan = plan_publication(verdicts, existing, published_today=today, sha=a.sha)

    def gh(argv, stdin):
        res = _gh(c, argv, stdin)
        if res.returncode != 0:
            raise RuntimeError(f"gh code {res.returncode}")
        return _text(res)
    results = apply_plan(plan, a.mode, gh, repo=a.repo)
    lines = [f"publish ({a.mode}) : {len(plan.create)} à créer, {len(plan.skipped)} ignoré(s), {today} publié(s) aujourd'hui"]
    lines += [f"{d.title} -> {res if a.mode == 'on' else 'dry-run, non créé'}" for d, res in zip(plan.create, results)]
    lines += [f"ignoré : {fp} — {why}" for fp, why in plan.skipped]
    c.say(*(clean(line) for line in lines))
    summary = c.env.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("## gsllm publish\n\n" + "".join(f"- {clean(defang(ln, allowed_hosts=()))}\n" for ln in lines))
    return 0


# -- parser ------------------------------------------------------------------------------
def _common(defaults: bool) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(add_help=False)
    d = (lambda v: v) if defaults else (lambda v: argparse.SUPPRESS)
    p.add_argument("--providers", default=d(str(PROVIDERS_DIR)), help="répertoire des manifestes")
    p.add_argument("--state", default=d("state"), help="répertoire d'état (absent = premier passage)")
    p.add_argument("--checkout", default=d("."), help="checkout git lu par tick/enqueue (fichiers suivis seulement)")
    return p


def _positive(v: str, floor: int = 1) -> int:
    n = int(v)
    if n < floor:
        raise argparse.ArgumentTypeError(f"entier >= {floor} attendu")
    return n


def _parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="gsllm", parents=[_common(True)])
    sub = root.add_subparsers(dest="command", required=True)
    common = [_common(False)]

    def add(parent, name, func, **kw):
        p = parent.add_parser(name, parents=common, **kw)
        p.set_defaults(func=func)
        return p

    add(sub, "status", cmd_status).add_argument("--json", action="store_true")
    add(sub, "report", cmd_report).add_argument("--json", action="store_true")
    add(sub, "dashboard", cmd_dashboard).add_argument("--out", required=True, help="page Markdown générée")
    prov = sub.add_parser("providers").add_subparsers(dest="sub", required=True)
    add(prov, "check", cmd_providers_check).add_argument("--live", action="store_true")
    add(prov, "sync", cmd_providers_sync).add_argument("id")
    p = add(sub, "enqueue", cmd_enqueue)
    p.add_argument("type")
    p.add_argument("--param", action="append", default=[])
    p.add_argument("--priority", type=int, default=50)
    add(sub, "challenge", cmd_challenge).add_argument("--range", required=True)
    p = add(sub, "tick", cmd_tick)
    p.add_argument("--inputs")
    p.add_argument("--out", help="répertoire de sortie de l'état (défaut : --state)")
    p.add_argument("--verdicts-out", help="fichier des verdicts publiables (défaut : <out>/verdicts/verdicts.json, "
                   "sous-répertoire jamais vu par validate-tree : persist ne copie que les STATE_FILES)")
    p.add_argument("--bot-login", default="app/github-actions", help="sans effet, gardé pour le workflow")
    p.add_argument("--max-seconds", type=_positive, default=1500)
    p.add_argument("--max-jobs", type=_positive, default=12)
    p.add_argument("--no-rotation", action="store_true",
                   help="seuls les jobs en file tournent : ni fil de dev, ni examen, ni veille (revue de PR)")
    fnd = sub.add_parser("findings").add_subparsers(dest="sub", required=True)
    p = add(fnd, "list", cmd_findings_list)
    p.add_argument("--status")
    p.add_argument("--json", action="store_true")
    p.add_argument("--all", action="store_true", help="inclure les issues triées (kind=triage, jamais publiables)")
    add(fnd, "show", cmd_findings_show).add_argument("fp")
    p = add(fnd, "accept", cmd_findings_accept)
    p.add_argument("fp")
    p.add_argument("--reason")
    p = add(fnd, "reject", cmd_findings_reject)
    p.add_argument("fp")
    p.add_argument("--reason", required=True)
    add(sub, "pause", cmd_pause)
    add(sub, "resume", cmd_resume)
    p = add(sub, "collect", cmd_collect)
    p.add_argument("--out", required=True)
    p.add_argument("--limit", type=_positive, default=50)
    p.add_argument("--repo")
    p = add(sub, "publish", cmd_publish)
    p.add_argument("--verdicts", required=True)
    p.add_argument("--mode", choices=MODES, default="dry-run")
    p.add_argument("--repo", required=True)
    p.add_argument("--bot-login", required=True)
    p.add_argument("--limit", type=_positive, default=200)
    p.add_argument("--sha", help="commit auquel les citations ont été vérifiées (40 hex), affiché dans l'issue")
    return root


def main(argv=None, *, env=None, runner=None, stdout=None, stderr=None, clock=None, sleep=None) -> int:
    env = dict(os.environ) if env is None else env
    stdout, stderr = stdout or sys.stdout, stderr or sys.stderr
    with redirect_stdout(stdout), redirect_stderr(stderr):
        try:
            args = _parser().parse_args(argv)
        except SystemExit as e:  # --help (0) or argparse usage error (2)
            return e.code if isinstance(e.code, int) else 2
    c = Ctx(args, env, runner or subprocess.run, stdout, stderr, clock or time.time, sleep or time.sleep)
    try:
        return args.func(c)
    except UsageError as e:
        c.warn(f"erreur : {e}")
        return 2
    except (ManifestError, StateError) as e:
        c.warn(f"erreur : {type(e).__name__}: {clean(e)}")
        return 2
    except Exception as e:  # noqa: BLE001 - one line, secrets redacted, no traceback
        secrets = [v for k, v in env.items() if _SENSITIVE.search(k)]
        c.warn(f"erreur interne : {type(e).__name__}: {clean(redact(str(e), secrets))[:300]}")
        return 1
