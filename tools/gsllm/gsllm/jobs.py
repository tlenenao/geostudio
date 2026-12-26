# SPDX-License-Identifier: Apache-2.0
"""Work queue, audit rotation, job runners and human feedback.

Contracts:
- Queue.push is the validation boundary: ``task``/``theme`` reach prompts unwrapped (Panel), so only
  validated params may build them. Unknown type, missing/extra param, off-catalog module/theme,
  non-positive or non-ASCII ``number``, a ``range`` that fails the regex or does not resolve through
  ``Rules.resolve_range`` (None = refused): ValueError, nothing enters the queue. State loaded from disk
  is re-validated; invalid entries go to ``dropped``.
- Untrusted text (issue, commit messages, diff, file contents, CLAUDE.md) goes into ``context`` raw:
  Panel wraps it once with ``wrap_untrusted``. Sizes are capped here, then Panel cuts the context
  (visibly) to what the best route takes: free-tier tpm limits (8-12k tokens) are the real bound.
  challenge_change orders grid, commit messages, diff: a cut shortens the diff, never the grid.
- Runners never touch the network or ``gh``: everything comes through ``JobContext`` callables.
- Job.priority is clamped to [0, 100]. ``skips`` counts the ticks in which ``is_runnable`` rejected
  the job; after MAX_SKIPS it is dropped ("never routable"). The rotation refill runs once per tick,
  when the queue is empty OR none of its jobs is runnable (adaptive cadence, ADR 0041: at most
  ``idle_jobs`` rotation jobs, and never a pair audited less than ``min_age`` seconds ago; queued jobs
  are never capped by it). ``stopped="no-route"`` also covers jobs
  left in the queue only because they were already tried (aborted) in this tick.
- A runner raises JobAborted when the panel aborted (or input is missing). Tick re-queues a retryable
  abort with ``attempts + 1`` (not retried in the same tick), drops it after MAX_ATTEMPTS, never
  updates coverage for it, and stops on a "no-route" abort. Any other exception drops the job with
  ``erreur interne : <ExcType>`` (never the message) and marks it covered, so a poison job is not
  replayed. ``checkpoint`` (optional) runs after each job. Coverage keys: ``module|theme`` (audit) and
  ``triage|<number>`` (triage, recorded when it completes or is dropped for good).
- triage_issue: only ``stale-issue`` verdicts keep the Panel status; any other outcome is an
  ``unverified`` (never published) verdict with an explanatory note. ``duplicate`` is not produced
  (no issue index in the context yet).
"""
from __future__ import annotations

import hashlib
import math
import re
import subprocess
import time
import tomllib
from dataclasses import asdict, dataclass, field, replace
from itertools import zip_longest
from pathlib import Path
from typing import Callable

from .findings import Finding, _safe_path
from .panel import EST_OUTPUT, Verdict
from .router import Need

THEMES_PATH = Path(__file__).resolve().parent.parent / "themes.toml"
ROTATION_PRIORITY = 10
MAX_ATTEMPTS = 3
MAX_SKIPS = 6
MIN_PRIORITY, MAX_PRIORITY = 0, 100
REVIEW_PRIORITY, BACKGROUND_FLOOR = 90, 0.5  # audits and triage leave half of each day's quota to reviews
MAX_NUMBER = 10**9
MIN_USEFUL_CONTEXT = 6000  # chars: a route that cannot take this much is not worth a call
MAX_DROPPED = 50
GIT_TIMEOUT = 15
WAIT_STEP, MAX_IDLE = 15, 75  # seconds: per-minute quotas reopen within one minute, daily ones do not
# LOT_CAP fits, with the prompt, the smallest enabled route (8000 tpm): any free model can take any lot.
LOT_CAP, LINE_CAP, LOG_CAP, GRID_CAP = 14000, 1000, 2000, 7000
_HUNK = re.compile(r"@@ -\S+ \+(\d+)(?:,\d+)? @@")
AUDIT_CAP, FILE_CAP, MAX_SCANNED = 30000, 6000, 200
ISSUE_CAP, ISSUE_FILES, MIN_ISSUE_CHARS = 6000, 3, 40
PROMPT_OVERHEAD = 1500  # chars of system rules, prompt and schema around the context
PITFALLS_HEADING = "## Pièges récurrents de ce dépôt"
NO_GRID = "grille des pièges absente : section introuvable dans CLAUDE.md"
TRIAGE_ONLY_STALE = "triage : seul un constat stale-issue est publiable"

_REF = r"[0-9A-Za-z._/~^-]{1,100}"
RANGE = re.compile(rf"{_REF}(?:\.\.\.?{_REF})?")
_SPLIT = re.compile(r"\.\.\.?")
_ID = re.compile(r"[0-9A-Za-z._:/~^-]{1,200}")
_NUMBER = re.compile(r"[0-9]{1,9}")
_PATH = re.compile(r"(?<![\w./-])[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_.-]+)+")


class JobAborted(RuntimeError):
    def __init__(self, reason: str, retry: bool = True):
        super().__init__(reason)
        self.reason, self.retry = reason, retry


@dataclass(frozen=True)
class Job:
    id: str
    type: str
    params: dict
    priority: int
    created: float
    attempts: int = 0
    skips: int = 0


@dataclass(frozen=True)
class Rules:
    themes: tuple
    modules: tuple
    resolve_range: Callable[[str], bool] | None = None


def load_rules(path: Path = THEMES_PATH, resolve_range=None) -> Rules:
    doc = tomllib.loads(path.read_text(encoding="utf-8"))
    return Rules(tuple(doc["themes"]), tuple(doc["modules"]), resolve_range)


# -- git (real helpers; the range is re-validated, argv only, no shell) ------
def _range_parts(rng) -> list | None:
    if not isinstance(rng, str) or not RANGE.fullmatch(rng):
        return None
    parts = _SPLIT.split(rng, maxsplit=1)
    bad = any(not p or p.startswith(("-", ".")) or p.endswith(".") or ".." in p for p in parts)
    return None if bad else parts


def git_range_resolves(repo: str, rng: str, run=subprocess.run) -> bool:
    parts = _range_parts(rng)
    if parts is None:
        return False
    for p in parts:
        try:
            r = run(["git", "-C", repo, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{p}^{{commit}}"],
                    shell=False, capture_output=True, timeout=GIT_TIMEOUT, check=False)
        except (OSError, subprocess.SubprocessError):
            return False
        if r.returncode != 0:
            return False
    return True


# -- validation ----------------------------------------------------------------
def _number(v, rules: Rules) -> int:
    if type(v) is str and _NUMBER.fullmatch(v):
        v = int(v)
    if type(v) is not int or not 0 < v < MAX_NUMBER:
        raise ValueError(f"number: entier positif attendu, reçu {v!r}")
    return v


def _range(v, rules: Rules) -> str:
    if _range_parts(v) is None:
        raise ValueError(f"range invalide : {v!r}")
    if rules.resolve_range is None or not rules.resolve_range(v):
        raise ValueError(f"range non résolue : {v!r}")
    return v


def _member(name: str):
    def check(v, rules: Rules) -> str:
        if not isinstance(v, str) or v not in getattr(rules, name):
            raise ValueError(f"{name[:-1]} hors catalogue : {v!r}")
        return v
    return check


FIELDS = {"number": _number, "lot": _number, "range": _range, "module": _member("modules"), "theme": _member("themes")}


def validate(job: Job, rules: Rules) -> Job:
    if not isinstance(job.id, str) or not _ID.fullmatch(job.id):
        raise ValueError(f"id de job invalide : {job.id!r}")
    jt = JOB_TYPES.get(job.type)
    if jt is None:
        raise ValueError(f"type de job inconnu : {job.type!r}")
    if any(type(v) is not int for v in (job.priority, job.attempts, job.skips)) or min(job.attempts, job.skips) < 0:
        raise ValueError("priority/attempts/skips : entiers attendus")
    if type(job.created) not in (int, float) or not math.isfinite(job.created):
        raise ValueError("created : nombre fini attendu")
    given = {**jt.defaults, **job.params} if isinstance(job.params, dict) else {}
    if set(given) != set(jt.params):
        raise ValueError(f"paramètres attendus pour {job.type} : {sorted(jt.params)}")
    params = {k: FIELDS[kind](given[k], rules) for k, kind in jt.params.items()}
    priority = min(max(job.priority, MIN_PRIORITY), MAX_PRIORITY)
    return replace(job, params=params, created=float(job.created), priority=priority)


# -- queue -----------------------------------------------------------------------
class Queue:
    def __init__(self, state: dict, rules: Rules | None = None):
        self.rules = rules if rules is not None else load_rules()
        self._jobs: list[Job] = []
        self.dropped: list = []
        if not isinstance(state, dict):
            self.drop({}, f"état de file invalide ({type(state).__name__}) : ignoré")
            state = {}
        dropped, jobs = state.get("dropped"), state.get("jobs", [])
        self.dropped[:0] = [d for d in dropped if isinstance(d, dict)][-MAX_DROPPED:] if isinstance(dropped, list) else []
        if not isinstance(jobs, list):
            self.drop({}, f"liste de jobs invalide ({type(jobs).__name__}) : ignorée")
            jobs = []
        for raw in jobs:
            try:
                self.push(Job(**raw))
            except (TypeError, ValueError) as e:
                self.drop(raw if isinstance(raw, dict) else {}, f"invalide au chargement : {e}")

    def __len__(self) -> int:
        return len(self._jobs)

    def push(self, job: Job) -> None:
        job = validate(job, self.rules)
        if any(j.id == job.id for j in self._jobs):
            return
        self._jobs.append(job)
        self._jobs.sort(key=lambda j: (-j.priority, j.created))

    def pop_best(self, is_runnable: Callable[[Job], bool]) -> Job | None:
        for i, j in enumerate(self._jobs):
            if is_runnable(j):
                return self._jobs.pop(i)
        return None

    def drop(self, job, reason: str) -> None:
        get = job.get if isinstance(job, dict) else lambda k: getattr(job, k, None)
        self.dropped.append({"id": str(get("id"))[:200], "type": str(get("type"))[:50], "reason": reason[:300]})
        del self.dropped[:-MAX_DROPPED]

    def skip(self, ids) -> None:
        """One more tick in which these queued jobs were not runnable; drop them at MAX_SKIPS."""
        kept = []
        for j in self._jobs:
            if j.id in ids and j.type != "challenge_change":  # a review waits for quota as long as it takes
                j = replace(j, skips=j.skips + 1)
                if j.skips >= MAX_SKIPS:
                    self.drop(j, f"never routable : refusé par is_runnable pendant {j.skips} ticks")
                    continue
            kept.append(j)
        self._jobs = kept

    def to_state(self) -> dict:
        return {"jobs": [asdict(j) for j in self._jobs], "dropped": list(self.dropped)}


def rotation(coverage: dict, themes, modules, now: float, n: int, min_age: float = 0.0) -> list:
    def last(m, t):
        v = coverage.get(f"{m}|{t}")
        return v if type(v) in (int, float) and math.isfinite(v) else -math.inf  # never audited first
    pairs = sorted(((m, t) for m in modules for t in themes if now - last(m, t) >= min_age), key=lambda p: last(*p))
    return [Job(f"audit:{m}:{t}", "audit_module", {"module": m, "theme": t}, ROTATION_PRIORITY, float(now))
            for m, t in pairs[:max(n, 0)]]


# -- runners -----------------------------------------------------------------------
@dataclass(frozen=True)
class JobContext:
    """Injected I/O of the runners (fakes in tests, local checkout + inputs.json in Task 13).

    ``read_file`` MUST be limited by the real implementation to git-tracked files of the checkout
    (None otherwise): file contents are sent to third-party LLMs, so no .env, keys or build output.
    ``module_files`` likewise lists tracked files only.
    """
    panel: object  # Panel-like: run(task, context, theme), aborted, abort_reason
    read_file: Callable[[str], str | None]
    diff_files: Callable[[str], list]  # range -> [(path, diff)], docs and generated files left out
    read_at: Callable[[str], Callable[[str], str | None]]  # range -> read_file of its head commit
    git_log: Callable[[str], str]
    get_issue: Callable[[int], dict | None]
    module_files: Callable[[str], list]


def _cap(text, n: int) -> str:
    text = text if isinstance(text, str) else ""
    return text if len(text) <= n else text[:n] + "\n[tronqué]"


def _numbered(text: str, cap: int) -> str:
    out, size = [], 0
    for n, line in enumerate(text.splitlines(), 1):
        row = f"{n}: {line}"
        size += len(row) + 1
        if size > cap:
            out.append("[tronqué]")
            break
        out.append(row)
    return "\n".join(out)


def _section(title: str, body: str) -> str:
    return f"### {title}\n{body}"


def _run_panel(ctx: JobContext, task: str, context: str, theme: str, **kw) -> list:
    out = ctx.panel.run(task, context, theme, **kw)
    if ctx.panel.aborted:
        raise JobAborted(ctx.panel.abort_reason or "aborted")
    return out


def pitfalls_grid(claude_md) -> str | None:
    if not isinstance(claude_md, str) or PITFALLS_HEADING not in claude_md:
        return None
    body = claude_md.split(PITFALLS_HEADING, 1)[1].split("\n## ", 1)[0].strip()
    return body or None


def number_diff(text: str) -> str:
    """Hunks with the line numbers of the new file: what the model must quote is what verify() looks up."""
    out: list = []
    n = None  # None: file header, before the first hunk
    for line in text.splitlines():
        m = _HUNK.match(line)
        if m:
            n = int(m[1])
            out.append("@@")
        elif n is None:
            if line.startswith(("new file", "deleted file", "Binary files")):
                out.append(line)
        elif line.startswith("-"):
            out.append(f"-: {line[1:]}")
        elif not line.startswith("\\"):
            out.append(f"{n}{'+' if line.startswith('+') else ''}: {line[1:]}")
            n += 1
    return "\n".join(out)


def _is_test(path: str) -> bool:
    return "/tests/" in path or "/e2e/" in path or ".test." in path or "/test/" in path


def change_lots(files) -> list:
    """[(paths, text)], each text <= LOT_CAP: the whole diff, code before tests, one top-level module in turn.

    Deterministic: a job only carries the number of its lot."""
    lots = []
    for tests in (False, True):
        packed: list = []
        for path, diff in files:
            if _is_test(path) is not tests:
                continue
            head = f"--- {path}"
            room = LOT_CAP - len(head) - 1
            pieces: list = []
            piece: list = []
            for line in number_diff(diff).splitlines():
                line = line[:LINE_CAP]
                if piece and sum(map(len, piece)) + len(piece) + len(line) > room:
                    pieces.append(piece)
                    piece = []
                piece.append(line)
            for body in (*pieces, piece):
                text = "\n".join([head, *body])
                if packed and len(packed[-1][1]) + 1 + len(text) <= LOT_CAP:
                    packed[-1] = (packed[-1][0] + [path], packed[-1][1] + "\n" + text)
                else:
                    packed.append(([path], text))
        by_module: dict = {}
        for lot in packed:
            by_module.setdefault(lot[0][0].split("/")[0], []).append(lot)
        lots += [lot for turn in zip_longest(*by_module.values()) for lot in turn if lot is not None]
    return lots


def challenge_change(job: Job, ctx: JobContext) -> list:
    rng = job.params["range"]
    lots = change_lots(ctx.diff_files(rng))
    if job.params["lot"] > len(lots):
        raise JobAborted("lot sans contenu", retry=False)
    diff = _section(f"Diff, lot {job.params['lot']}/{len(lots)}", lots[job.params["lot"] - 1][1])
    grid = pitfalls_grid(ctx.read_file("CLAUDE.md"))
    # The diff comes first: when the route is small, the grid and the log are cut, never the diff.
    parts = [diff, _section("Messages de commit", _cap(ctx.git_log(rng), LOG_CAP))]
    parts += [_section("Grille : pièges récurrents du dépôt", _cap(grid, GRID_CAP))] if grid else []
    task = (f"Contester le changement {rng} : relever les défauts introduits par ce diff (régressions, cas oubliés, "
            "garde-fou posé sur une surface et oublié sur sa jumelle). Diff annoté : « 12+: » ligne 12 ajoutée, "
            "« 12: » ligne 12 inchangée, « -: » ligne supprimée (jamais citable) ; citer le code sans cette annotation, "
            "avec ce numéro. Le reste du changement est relu à part : ne pas signaler ce qui manque à ce lot")
    task += (" ; passer en revue chaque point de la section « Grille » du contexte comme liste de contrôle" if grid
             else " (grille des pièges absente)")
    out = _run_panel(ctx, task, "\n\n".join(parts), "correctness", read_file=ctx.read_at(rng), required=len(diff))
    return out if grid else [replace(v, notes=v.notes + (NO_GRID,)) for v in out]


def audit_module(job: Job, ctx: JobContext) -> list:
    module, theme = job.params["module"], job.params["theme"]
    files = [p for p in ctx.module_files(module) if _safe_path(p) and p.startswith(module + "/")]
    # ponytail: the window start drifts with job.created; a per-module cursor in state if coverage must be exhaustive
    start = int(job.created) % len(files) if files else 0
    parts, used = [], 0
    for p in (files[start:] + files[:start])[:MAX_SCANNED]:
        text = ctx.read_file(p)
        if text is None:
            continue
        block = _section(p, _numbered(text, FILE_CAP))
        if used + len(block) > AUDIT_CAP:
            break
        parts.append(block)
        used += len(block) + 2
    if not parts:
        raise JobAborted(f"aucun fichier lisible dans {module}", retry=False)
    task = (f"Auditer le module {module} sous l'angle {theme} : relever les défauts réels dans les fichiers fournis "
            "(chaque ligne est préfixée de son numéro « n: », préfixe à ne pas recopier dans les citations)")
    return _run_panel(ctx, task, "\n\n".join(parts), theme)


def _outcome(number: int, outcome: str, why: str) -> Verdict:
    f = Finding("triage", "low", f"issue n°{number} : {outcome}", (), "", 0.0)
    return Verdict(f, hashlib.sha256(f.claim.encode()).hexdigest()[:16], "unverified", (), (why,))


def triage_issue(job: Job, ctx: JobContext) -> list:
    number = job.params["number"]
    issue = ctx.get_issue(number)
    if not isinstance(issue, dict):
        raise JobAborted(f"issue n°{number} introuvable", retry=False)
    title, body = (v if isinstance(v := issue.get(k), str) else "" for k in ("title", "body"))
    comments = [c for c in issue.get("comments") or [] if isinstance(c, str)]
    if len("".join((title + body).split())) < MIN_ISSUE_CHARS:
        return [_outcome(number, "needs-info", "issue trop courte pour être confrontée au code")]
    raw = "\n\n".join([f"Titre : {title}", body, *comments])
    parts = [_section(f"Issue n°{number}", _cap(raw, ISSUE_CAP))]
    seen = set()
    for m in _PATH.finditer(raw):
        p = m.group(0).rstrip(".")
        if p in seen or not _safe_path(p) or len(seen) >= ISSUE_FILES:
            continue
        text = ctx.read_file(p)
        if text is not None:
            seen.add(p)
            parts.append(_section(p, _numbered(text, FILE_CAP)))
    task = (f"Trier l'issue n°{number} contre le code actuel de la branche dev : si et seulement si le code fourni "
            "prouve que l'affirmation de l'issue est fausse ou déjà corrigée, rendre un constat kind=stale-issue "
            "dont les citations le prouvent ; sinon aucun constat")
    out = [v if v.finding.kind == "stale-issue" else replace(v, status="unverified", notes=v.notes + (TRIAGE_ONLY_STALE,))
           for v in _run_panel(ctx, task, "\n\n".join(parts), "correctness")]
    if not any(v.finding.kind == "stale-issue" and v.status in ("confirmed", "single-family") for v in out):
        out.append(_outcome(number, "valid", "aucune preuve dans le code que l'issue soit périmée"))
    return out


@dataclass(frozen=True)
class JobType:
    run: Callable[[Job, JobContext], list]
    params: dict  # param name -> FIELDS key
    defaults: dict = field(default_factory=dict)  # optional params


# Adding a job type = one runner + one entry here.
JOB_TYPES = {
    "challenge_change": JobType(challenge_change, {"range": "range", "lot": "lot"}, {"lot": 1}),
    "audit_module": JobType(audit_module, {"module": "module", "theme": "theme"}),
    "triage_issue": JobType(triage_issue, {"number": "number"}),
}


def routable(router) -> Callable[[Job], bool]:
    """is_runnable for Tick: some route can take the prompt plus a minimal useful context right now.

    Panel fits the actual context to the best route, so the full job size is not required here.
    json_mode is a preference (see panel._need), never required.
    """
    need = Need(est_input=(PROMPT_OVERHEAD + MIN_USEFUL_CONTEXT) // 3 + 500, est_output=EST_OUTPUT, json_mode=False)

    def check(job: Job) -> bool:
        # The last job checked is the one that runs: its floor also rules the routes the panel picks.
        router.floor = 0.0 if job.priority >= REVIEW_PRIORITY else BACKGROUND_FLOOR
        return bool(router.candidates(need))
    return check


# -- tick -------------------------------------------------------------------------
@dataclass
class TickReport:
    jobs_run: int
    verdicts: list = field(default_factory=list)
    done: list = field(default_factory=list)  # finished jobs
    stopped: str = "queue-empty"


class Tick:
    def __init__(self, *, queue: Queue, coverage: dict, modules, themes, is_runnable, max_seconds: float,
                 max_jobs: int, clock=time.time, runners: dict | None = None, ctx: JobContext | None = None,
                 checkpoint: Callable[[], None] | None = None, idle_jobs: int | None = None, min_age: float = 0.0,
                 wait: Callable[[float], None] | None = None):
        self.wait = wait  # None: stop at the first "no-route"
        self.queue, self.coverage, self.modules, self.themes = queue, coverage, modules, themes
        self.idle_jobs, self.min_age = idle_jobs, min_age  # adaptive cadence of the rotation refill
        self.is_runnable, self.max_seconds, self.max_jobs, self.clock = is_runnable, max_seconds, max_jobs, clock
        self.runners = runners if runners is not None else {k: t.run for k, t in JOB_TYPES.items()}
        self.ctx, self.checkpoint = ctx, checkpoint
        self.report = TickReport(0)  # live during run(): the caller keeps finished verdicts on a crash/Ctrl-C

    def _covered(self, job: Job) -> None:
        if job.type == "audit_module":
            self.coverage[f"{job.params['module']}|{job.params['theme']}"] = self.clock()
        elif job.type == "triage_issue":
            self.coverage[f"triage|{job.params['number']}"] = self.clock()

    def run(self) -> TickReport:
        self.report = report = TickReport(0)
        start, tried, rejected, refilled = self.clock(), set(), set(), False
        idle = 0

        def waited() -> bool:
            nonlocal idle
            if self.wait is None or idle >= MAX_IDLE:
                return False
            self.wait(WAIT_STEP)
            idle += WAIT_STEP
            return True

        def ok(j: Job) -> bool:
            if j.id in tried:
                return False
            if j.type in self.runners and self.is_runnable(j):
                return True
            rejected.add(j.id)
            return False
        while True:
            if report.jobs_run >= self.max_jobs:
                report.stopped = "max-jobs"
                break
            if self.clock() - start >= self.max_seconds:
                report.stopped = "time"
                break
            job = self.queue.pop_best(ok)
            if job is None and not refilled:  # empty queue, or nothing in it is runnable
                refilled = True
                n = self.max_jobs - report.jobs_run
                if self.idle_jobs is not None:
                    n = min(n, self.idle_jobs)
                for j in rotation(self.coverage, self.themes, self.modules, self.clock(), n, self.min_age):
                    if j.id not in tried:  # a job dropped this tick is not re-created by the refill
                        self.queue.push(j)
                job = self.queue.pop_best(ok)
            untried = any(j["id"] not in tried for j in self.queue.to_state()["jobs"])
            if job is None and untried and waited():
                continue
            if job is None:
                report.stopped = "no-route" if len(self.queue) else "queue-empty"
                break
            tried.add(job.id)
            try:
                out = self.runners[job.type](job, self.ctx)
            except JobAborted as e:
                if e.reason == "no-route" and waited():
                    tried.discard(job.id)
                    self.queue.push(job)
                    continue
                if e.retry and job.attempts + 1 < MAX_ATTEMPTS:
                    self.queue.push(replace(job, attempts=job.attempts + 1))
                else:
                    self.queue.drop(job, f"abandonné après {job.attempts + 1} tentative(s) : {e.reason}")
                    if not e.retry:
                        self._covered(job)  # nothing to audit there: let the rotation move on
                if e.reason == "no-route":
                    report.stopped = "no-route"
                    break
                continue
            except Exception as e:  # noqa: BLE001 - a poison job never stops the tick; its message may hold secrets
                self.queue.drop(job, f"erreur interne : {type(e).__name__}")
                self._covered(job)  # the rotation / auto-triage move on instead of replaying it every tick
                continue
            finally:
                if self.checkpoint is not None:
                    self.checkpoint()
            idle = 0
            report.jobs_run += 1
            report.done.append(job)
            report.verdicts.extend(out)
            self._covered(job)
        self.queue.skip(rejected - tried)
        return report


def record_feedback(perf: dict, route_keys, accepted: bool) -> None:
    """Human verdict on a published finding: credits/debits every route of Verdict.models.

    Only confirmed/single-family findings are published, so the challenger (when any) upheld the
    finding and shares the proposer's outcome. ``route_keys``: one key or Verdict.models.
    """
    if type(accepted) is not bool:
        raise ValueError("accepted: bool attendu")
    keys = (route_keys,) if isinstance(route_keys, str) else tuple(dict.fromkeys(route_keys))
    for k in keys:
        s = perf.setdefault(k, {"ok": 0, "fail": 0, "accepted": 0, "rejected": 0})
        s["accepted" if accepted else "rejected"] += 1
