# SPDX-License-Identifier: Apache-2.0
"""Garde de licences des dépendances Python installées (AUD-111).

GPL/AGPL et licences non open source (SSPL, BUSL, Elastic, Commons Clause) :
refusées — le produit est Apache-2.0 (CLAUDE.md, décisions figées). Une double licence
(`MIT OR GPL`) passe si une branche est permise. LGPL : refusée sauf entrée datée de
`license-exceptions.json` (`{"<paquet>": "raison"}`)
— lien dynamique d'une bibliothèque, pas d'incorporation.
Imprime d'abord un rapport (décompte par licence, paquets sans licence déclarée).
Usage : `uv run python scripts/check_licenses.py [license-exceptions.json]`."""

import json
import re
import sys
from collections import Counter
from importlib import metadata
from pathlib import Path

_BAD = re.compile(
    r"\b(A|L)?GPL\b|GNU (Affero |Lesser )?General Public"
    r"|\bSSPL\b|Server Side Public|\bBUSL\b|Business Source|\bElastic-|Commons.Clause",
    re.I,
)
_LESSER = re.compile(r"\bLGPL\b|Lesser", re.I)
# "GPL" dans "... with GCC exception" etc. reste signalé : une exception se déclare.


def license_text(dist: metadata.Distribution) -> str:
    md = dist.metadata
    parts = [md.get("License-Expression") or ""]
    parts += [c for c in (md.get_all("Classifier") or []) if c.startswith("License ::")]
    if not parts[0]:  # champ `License` libre : souvent un texte entier, on borne
        parts.append((md.get("License") or "")[:200])
    return " | ".join(p for p in parts if p)


def violations(dists: list[tuple[str, str]], exceptions: dict[str, str]) -> list[str]:
    out = []
    for name, lic in dists:
        branches = re.split(r"\s+OR\s+", lic)
        if name.lower() in exceptions or not all(_BAD.search(b) for b in branches):
            continue
        kind = "LGPL sans exception" if _LESSER.search(lic) else "interdite"
        out.append(f"{name}: {kind} ({lic.splitlines()[0][:80]})")
    return sorted(out)


def _label(lic: str) -> str:
    first = lic.split(" | ")[0].split("::")[-1].strip()
    return first.splitlines()[0][:60] if first else "inconnue"


def report(dists: list[tuple[str, str]]) -> str:
    counts = Counter(_label(lic) for _, lic in dists)
    lines = [f"{n}  {lab}" for lab, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]
    unknown = sorted(name for name, lic in dists if not lic)
    if unknown:
        lines.append("sans licence déclarée : " + ", ".join(unknown))
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    path = Path(argv[0] if argv else "license-exceptions.json")
    exceptions = {k.lower(): v for k, v in json.loads(path.read_text()).items()}
    dists = [(d.metadata["Name"] or "?", license_text(d)) for d in metadata.distributions()]
    print(report(dists))
    bad = violations(dists, exceptions)
    print("\n".join(bad) or f"licences : {len(dists)} paquets, aucune violation")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
