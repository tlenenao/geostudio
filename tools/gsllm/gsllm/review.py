# SPDX-License-Identifier: Apache-2.0
"""Continuous review of the work branch: each commit range is read once, whenever quota is available.

The tick enqueues ``last head..HEAD`` as lots, one range at a time: commits landing meanwhile form the
next range. Progress lives in coverage.json (the tick is its only writer):
- ``head|<sha>``: head of the last enqueued range;
- ``lot|<sha>|<n>``: lot n of that range was read;
- ``read|<path>|<blob>``: this version of the file was read, and so was everything between main and it.
A pull request then reviews only the versions without a ``read|`` key.
"""
from __future__ import annotations

from .jobs import REVIEW_PRIORITY, Job, change_lots

BASE = "origin/main"
KEEP = 45 * 86400


def read_key(path: str, blob: str) -> str:
    return f"read|{path}|{blob}"


def enqueue(repo, queue, coverage: dict, now: float) -> int:
    """New commits since the last range, as jobs. Nothing while a review is still queued (bounded queue)."""
    if any(j["type"] == "challenge_change" for j in queue.to_state()["jobs"]):
        return 0
    head, start = repo.commit("HEAD"), repo.merge_base(BASE, "HEAD")
    if not head or not start:  # no main branch here: nothing to compare with
        return 0
    last = next((k[5:] for k in coverage if k.startswith("head|")), "")
    base = repo.commit(last) if last else ""
    rng = f"{base or start}..{head}"
    if last == head:
        return 0
    n = len(change_lots(repo.diff_files(rng)))
    for i in range(1, n + 1):
        queue.push(Job(f"review:{head[:12]}:{i}", "challenge_change", {"range": rng, "lot": i}, REVIEW_PRIORITY, now))
    for k in [k for k, v in coverage.items() if k.startswith(("head|", "lot|"))
              or (k.startswith("read|") and not (isinstance(v, (int, float)) and now - v < KEEP))]:
        del coverage[k]
    coverage[f"head|{head}"] = now
    return n


def record(repo, coverage: dict, done, now: float) -> None:
    """Mark the files whose lots have all been read. A file whose earlier change was not read stays unread."""
    ranges: dict = {}
    for job in done:
        if job.type == "challenge_change":
            ranges.setdefault(job.params["range"], set()).add(job.params["lot"])
    for rng, numbers in ranges.items():
        head = rng.split("..")[-1]
        coverage.update({f"lot|{head}|{n}": now for n in numbers})
        missing = {p for n, (paths, _) in enumerate(change_lots(repo.diff_files(rng)), 1)
                   if f"lot|{head}|{n}" not in coverage for p in paths}
        main = {p: old for p, old, _ in repo.changes(f"{BASE}...{head}")}
        for path, old, new in repo.changes(rng):
            if path not in missing and (main.get(path, old) == old or read_key(path, old) in coverage):
                coverage[read_key(path, new)] = now
