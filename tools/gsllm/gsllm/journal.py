# SPDX-License-Identifier: Apache-2.0
"""Readable account of one tick: what was read, by which model, what was decided, what failed and why.

Everything written by a model, a provider or an issue goes through ``defang`` (no link, no mention, no HTML), then
``redact`` and ``clean``. The same Markdown goes to the log and to the job summary.
"""
from __future__ import annotations

from collections import Counter

from . import exam
from .jobs import JobAborted, change_lots
from .publish import verdict_to_record
from .router import Route
from .runtime import clean
from .sanitize import defang, redact

WHY = {"no-route": "aucun modèle disponible (quota ou blocage)", "provider": "fournisseur en panne",
       "format": "réponse illisible du modèle"}
OUTCOMES = {"ok": "répondu", "rate_limit": "quota du fournisseur atteint", "auth": "clé refusée",
            "gone": "modèle retiré par le fournisseur", "timeout": "délai dépassé", "server": "erreur du fournisseur",
            "bad_response": "réponse invalide", "illisible": "réponse illisible"}
STATUSES = {"confirmed": "confirmé par un second modèle", "refuted": "réfuté par un second modèle",
            "unverified": "non vérifié", "single-family": "non contesté (une seule famille de modèles)"}
VERDICTS = {"upheld": "tient", "refuted": "à réfuter", "unclear": "ne tranche pas", exam.UNREADABLE: "réponse illisible"}
MAX_PATHS = 12


class Trace:
    """Wraps the runners: for each job, the calls it made and how it ended."""

    def __init__(self, panel, runners: dict):
        self.panel, self.rows = panel, {}  # job id -> row: a job retried after a wait keeps its last outcome
        self.runners = {k: self._traced(f) for k, f in runners.items()}

    def _traced(self, run):
        def traced(job, ctx):
            start, row = len(self.panel.calls), {"job": job, "calls": [], "verdicts": [], "why": "interrompu"}
            before = self.rows.pop(job.id, None)
            self.rows[job.id] = row
            try:
                row["verdicts"], row["why"] = run(job, ctx), None
                return row["verdicts"]
            except JobAborted as e:
                row["why"] = WHY.get(e.reason, e.reason)
                raise
            except Exception as e:
                row["why"] = f"erreur interne ({type(e).__name__})"
                raise
            finally:
                row["calls"] = (before["calls"] if before else []) + self.panel.calls[start:]
        return traced


def _paths(paths) -> str:
    paths = list(dict.fromkeys(paths))
    more = f" et {len(paths) - MAX_PATHS} autre(s)" if len(paths) > MAX_PATHS else ""
    return ", ".join(paths[:MAX_PATHS]) + more


def _subject(repo, job) -> str:
    p = job.params
    if job.type == "challenge_change":
        lots = change_lots(repo.diff_files(p["range"]))
        base, _, head = p["range"].partition("..")
        files = _paths(lots[p["lot"] - 1][0]) if p["lot"] <= len(lots) else "contenu introuvable"
        return f"changement {base[:12]} → {head.lstrip('.')[:12]}, lot {p['lot']} sur {len(lots)} : {files}"
    return f"audit demandé de {p['module']} ({p['theme']})" if job.type == "audit_module" else f"tri demandé de l'issue n°{p['number']}"


def exam_rows(coverage: dict, cases: list) -> list:
    head = f"exam|{exam.version(cases)}|"
    rows = []
    for k in sorted(k for k in coverage if k.startswith(head)):
        s = exam.score(cases, coverage[k])
        state = ("admis" if s["admitted"] else "refusé") if s["seen"] == len(cases) else "en cours"
        rows.append((k[len(head):], f"{s['seen']}/{len(cases)}", s["good"], s["true"], s["false"], state))
    return rows


def exam_table(coverage: dict, cases: list, cell) -> list:
    rows = exam_rows(coverage, cases)
    if not rows:
        return ["Aucun modèle n'a encore commencé."]
    return ["| Modèle | Cas passés | Bonnes réponses | Vrais défauts reconnus | Fausses alertes reconnues | Résultat |",
            "|---|---|---|---|---|---|", *("| " + " | ".join(cell(str(v)) for v in r) + " |" for r in rows)]


def refutations(coverage: dict) -> list:
    rows = sorted(((int(k.split("|")[1]), v) for k, v in coverage.items()
                   if k.startswith("refute|") and k.split("|")[1].isdigit() and isinstance(v, dict)), key=lambda r: r[0])
    return [f"- n°{n} : {VERDICTS.get(v.get('verdict'), '?')}, selon {v.get('route')} sur {str(v.get('main'))[:12]} — "
            f"{v.get('reason') or 'sans raison donnée'}" for n, v in rows]


def render(*, title: str, repo, target: str, trace: Trace, queue, router, coverage: dict, cases: list,
           contested=(), catalogs=(), extra_errors=(), secrets=(), background: bool = True) -> list:
    """Markdown lines, already neutralised."""
    panel, rows = trace.panel, list(trace.rows.values())
    done = [r for r in rows if r["why"] is None]
    out = [f"## {title}", "", f"- Code relu : {target}",
           f"- Version de l'outil : {repo.commit('HEAD') or 'inconnue'}"]
    main = repo.commit("origin/main") if background else ""
    out += [f"- main au moment du passage : {main}"] if main else []
    failed = sum(c[2] != "ok" for c in panel.calls)
    out += [f"- Résultat : {len(done)} lot(s) relu(s), {len(rows) - len(done)} non abouti(s), "
            f"{sum(len(r['verdicts']) for r in done)} constat(s), {len(panel.calls)} appel(s) dont {failed} en échec, "
            f"{len(queue)} en attente"]
    out += ["", "### Ce qui a été relu", ""]
    if not rows:
        out.append("Rien : aucun nouveau changement à relire." if not len(queue)
                   else f"Rien : {WHY['no-route']}, {len(queue)} tâche(s) en attente.")
    for r in rows:
        by = [f"{step} par {route}" for route, step, outcome in r["calls"] if outcome == "ok"]
        out.append(f"- {_subject(repo, r['job'])} — " + (
            f"NON FAIT : {r['why']}" if r["why"] else f"{len(r['verdicts'])} constat(s)") + (f" ({', '.join(by)})" if by else ""))
    found = [v for r in done for v in r["verdicts"]]
    if found:
        out += ["", "### Constats (hypothèses d'un modèle, à vérifier dans le code)", ""]
        for v in found:
            f = verdict_to_record(v)["finding"]
            where = ", ".join(f"{e['path']}:{e['line_start']}" for e in f["evidence"]) or "sans citation"
            out.append(f"- {STATUSES.get(v.status, v.status)} : {f['claim']} — {where} — {' ; '.join(v.notes)}")
    bad = Counter((route, step, outcome) for route, step, outcome in panel.calls if outcome != "ok")
    if bad or extra_errors:
        out += ["", "### Pannes", ""]
        out += [f"- {route}, {step} : {OUTCOMES.get(o, o)}" + (f" ({n} fois)" if n > 1 else "") for (route, step, o), n in bad.items()]
        out += [f"- {e}" for e in extra_errors] + [f"- détail : {e}" for e in panel.errors]
    if background:
        out += ["", "### Modèles", ""]
        for p in router.providers.values():
            out += [f"- {r.key} : {router.route_issue(r) or 'disponible'}" for r in (Route(p, m) for m in p.models) if p.enabled]
        out += ["", "### Examen des modèles", "",
                f"Admis à partir de {exam.PASS}/{len(cases)}, dont {exam.PASS_SIDE} de chaque côté.", ""]
        out += exam_table(coverage, cases, lambda s: s.replace("|", "/"))
        out += ["", "### Contre-expertise des issues d'audit", ""]
        if not exam.admitted(coverage, cases):
            out.append("En attente : aucun modèle admis à l'examen.")
        else:
            out += [f"Issues examinées à ce passage : {', '.join(f'n°{n}' for n in contested)}." if contested else "Aucune issue examinée à ce passage.",
                    "Avis d'un modèle, jamais publié sur l'issue :", ""] + (refutations(coverage) or ["- aucun avis"])
        if catalogs:
            out += ["", "### Catalogues des fournisseurs (rien n'est activé tout seul)", ""]
            for pid, new, gone, unserved in catalogs:
                for label, ids in (("apparus", new), ("disparus", gone), ("configurés mais plus servis", unserved)):
                    out += [f"- {pid}, {label} : {_paths(ids)}"] if ids else []
    return [clean(redact(defang(ln, allowed_hosts=()), secrets)) for ln in out]
