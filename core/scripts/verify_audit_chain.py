# SPDX-License-Identifier: Apache-2.0
"""Vérification hors ligne de la chaîne de hachage d'`audit_log` (AUD-092, Z03).

Lecture seule par défaut (utilisable sur une sauvegarde restaurée ou un réplica) ; `--seal`
scelle d'abord les lignes en attente. Sortie : JSON `{tenant: résultat}` ; code 1 si une chaîne
est rompue ou si une ancre ne correspond plus.

- `--archive-dir DIR` : archives de rétention recopiées depuis S3 (`DIR/<tenant>/*.jsonl`, même
  arborescence que le préfixe `audit/` du bucket). La chaîne doit alors partir de seq 1.
- `--anchors FILE` : sortie JSON d'un passage précédent, conservée HORS de la base (coffre,
  ticket, SIEM). Détecte une suppression de la queue ou une réécriture complète de la chaîne.

Usage : DATABASE_URL=postgresql+psycopg://… uv run python -m scripts.verify_audit_chain \\
        [--tenant T] [--archive-dir DIR] [--anchors FILE] [--seal]
"""

import argparse
import json
import os
import sys
from pathlib import Path

from sqlalchemy import select

from app.audit import chain
from app.audit.models import AuditLog
from app.db import make_engine, make_session_factory


def _archived(archive_dir: Path, tenant_id: str) -> list[AuditLog]:
    records = [
        json.loads(line)
        for f in sorted((archive_dir / tenant_id).glob("*.jsonl"))
        for line in f.read_text().splitlines()
        if line.strip()
    ]
    return chain.rows_from_archive(records)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--tenant")
    p.add_argument("--archive-dir", type=Path)
    p.add_argument("--anchors", type=Path)
    p.add_argument("--seal", action="store_true")
    args = p.parse_args(argv)
    anchors = json.loads(args.anchors.read_text()) if args.anchors else {}
    engine = make_engine(os.environ["DATABASE_URL"])
    results: dict[str, dict] = {}
    try:
        with make_session_factory(engine)() as session:
            if args.tenant:
                tenants = [args.tenant]
            else:
                found = session.scalars(select(AuditLog.tenant_id).distinct()).all()
                tenants = sorted(set(found) | set(anchors))
            for tenant_id in tenants:
                if args.seal:
                    chain.seal_all(session, tenant_id)
                    session.commit()
                a = anchors.get(tenant_id)
                anchor = (a["lastSeq"], a["headHash"]) if a and a.get("lastSeq") else None
                results[tenant_id] = chain.verify(
                    session,
                    tenant_id,
                    archived=_archived(args.archive_dir, tenant_id) if args.archive_dir else None,
                    anchor=anchor,
                )
            session.rollback()
    finally:
        engine.dispose()
    print(json.dumps(results, indent=2, sort_keys=True))
    failed = [t for t, r in results.items() if not r["ok"] or r["anchorOk"] is False]
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
