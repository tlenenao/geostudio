#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""GEO-01 : verdict d'un run TeamEngine à partir de ses résultats TestNG (GET …/run, Accept
application/xml). Rouge si : une méthode FAIL (configuration comprise) non exceptée, une méthode
de configuration non PASS (précondition sautée), aucune méthode PASS, ou plus de SKIP que de PASS
(une précondition en échec saute presque toute la suite sans FAIL : « 3 PASS + 40 SKIP » ne vérifie
rien). Les attributs racine `passed`/`failed` ne sont pas lus : seules les méthodes comptent.
Un résultat non TestNG (ETS CTL, ex. wms13) est signalé comme tel, sans compte. Stdlib seule.

Exceptions (`--exceptions`) : lignes `<ets-code> <Classe>.<méthode>  # justification + issue amont`.
Réservées aux défauts de l'ETS elle-même (ADR 0032) ; jamais pour masquer un défaut du cœur."""

import argparse
import sys
import xml.etree.ElementTree as ET


def _exceptions(path: str | None) -> set[str]:
    if not path:
        return set()
    out = set()
    for line in open(path, encoding="utf-8"):
        line = line.split("#", 1)[0].strip()
        if line:
            out.add(" ".join(line.split()[:2]))
    return out


def verdict(xml_text: str, suite: str, exceptions: set[str]) -> tuple[bool, list[str]]:
    root = ET.fromstring(xml_text)
    if root.tag != "testng-results":
        return False, [f"{suite} : format non TestNG ({root.tag}), informatif, aucun compte"]
    passed, skipped, failures, excepted = 0, 0, [], []
    for cls in root.iter("class"):
        short = cls.get("name", "").rsplit(".", 1)[-1]
        for m in cls.iter("test-method"):
            status, config = m.get("status"), m.get("is-config") == "true"
            ident = f"{short}.{m.get('name')}"
            if status == "PASS" and not config:
                passed += 1
            elif status == "SKIP" and config:
                failures.append(f"{ident} : configuration sautée")
            elif status == "SKIP":
                skipped += 1
            elif status == "FAIL":
                msg = (m.findtext("exception/message") or "").strip().splitlines()[:1]
                line = f"{ident} : {msg[0] if msg else 'échec'}"
                (excepted if f"{suite} {ident}" in exceptions else failures).append(line)
    lines = [
        f"{suite} : {passed} passés, {skipped} sautés, {len(failures)} échecs, "
        f"{len(excepted)} exceptions"
    ]
    lines += [f"  FAIL {x}" for x in failures] + [f"  exception {x}" for x in excepted]
    if skipped > passed:
        lines.append(f"  ROUGE : plus de tests sautés ({skipped}) que passés ({passed})")
    return (not failures and passed > 0 and skipped <= passed), lines


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("results")
    p.add_argument("--suite", required=True)
    p.add_argument("--exceptions")
    a = p.parse_args()
    xml = open(a.results, encoding="utf-8").read()
    ok, lines = verdict(xml, a.suite, _exceptions(a.exceptions))
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
