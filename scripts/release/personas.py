#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Porte V11 : les 6 parcours personas rejoués à ≥ 7/10 en moyenne, aucune étape < 5
(protocole : docs/revue/personas-1.0/protocole.md). Seules les notes du propriétaire font preuve ;
une pré-passe d'agent (role « agent ») prépare la notation, elle ne la remplace jamais.

Usage : personas.py sheet                          -> fiche de notation Markdown (stdout)
        personas.py template --role proprietaire   -> squelette de résultats JSON (stdout)
        personas.py check <resultats.json>         -> verdict ; sortie 0 si la porte est verte"""

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCENARIOS = ROOT / "docs/revue/personas-1.0/scenarios.json"
PASS_MEAN = 7.0
MIN_STEP = 5
ROLES = ("agent", "proprietaire")
MISSING = "note manquante"


def load(path: Path | str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def template(scenarios: dict, role: str) -> dict:
    return {
        "role": role,
        "evaluateur": "",
        "date": "",
        "version": "",
        "personas": {
            p["id"]: {"steps": {s["id"]: {"note": None, "commentaire": ""} for s in p["steps"]}}
            for p in scenarios["personas"]
        },
    }


def _valid_note(note: object) -> bool:
    return isinstance(note, int) and not isinstance(note, bool) and 0 <= note <= 10


def validate(scenarios: dict, results: dict) -> list[str]:
    errors = []
    if results.get("role") != "proprietaire":
        errors.append("role ≠ proprietaire : la porte V11 n'accepte que les notes du propriétaire")
    if not str(results.get("evaluateur", "")).strip():
        errors.append("evaluateur vide")
    try:
        dt.date.fromisoformat(str(results.get("date", "")))
    except ValueError:
        errors.append("date absente ou non ISO (AAAA-MM-JJ)")
    if not str(results.get("version", "")).strip():
        errors.append("version rejouée absente (tag ou sha)")
    known = {p["id"]: p for p in scenarios["personas"]}
    got = results.get("personas", {})
    if not isinstance(got, dict):
        return [*errors, "personas : objet attendu"]
    errors += [f"persona inconnu : {pid}" for pid in got if pid not in known]
    for pid, persona in known.items():
        entry = got.get(pid, {})
        steps = entry.get("steps", {}) if isinstance(entry, dict) else None
        if not isinstance(steps, dict):
            errors.append(f"{pid} : objet steps attendu")
            continue
        step_ids = {s["id"] for s in persona["steps"]}
        errors += [f"{pid} : étape inconnue {sid}" for sid in steps if sid not in step_ids]
        for s in persona["steps"]:
            step = steps.get(s["id"], {})
            if not isinstance(step, dict):
                errors.append(f"{pid}/{s['id']} : objet attendu")
                continue
            note = step.get("note")
            if note is None:
                errors.append(f"{pid}/{s['id']} : {MISSING}")
            elif not _valid_note(note):
                errors.append(f"{pid}/{s['id']} : note {note!r} hors entiers 0-10")
            elif note < PASS_MEAN and not str(step.get("commentaire", "")).strip():
                errors.append(f"{pid}/{s['id']} : commentaire obligatoire pour une note < 7")
    return errors


def verdict(scenarios: dict, results: dict) -> dict[str, dict]:
    out = {}
    for p in scenarios["personas"]:
        notes = [results["personas"][p["id"]]["steps"][s["id"]]["note"] for s in p["steps"]]
        mean = sum(notes) / len(notes)
        out[p["id"]] = {
            "mean": round(mean, 1),  # affichage seulement : le seuil compare la moyenne brute
            "min": min(notes),
            "pass": mean >= PASS_MEAN and min(notes) >= MIN_STEP,
        }
    return out


def sheet(scenarios: dict) -> str:
    lines = [
        "# Fiche de notation des parcours personas (porte V11)",
        "",
        f"Réussite : moyenne des étapes ≥ {PASS_MEAN:g}/10 **et** aucune étape < {MIN_STEP}. "
        "Barème : `docs/revue/personas-1.0/protocole.md`.",
        "",
    ]
    for p in scenarios["personas"]:
        lines += [
            f"## {p['titre']} (`{p['id']}`, compte `{p['compte']}`, {p['appareil']})",
            "",
            "| Étape | Attendu | Preuve automatique | Note /10 | Commentaire |",
            "|---|---|---|---|---|",
        ]
        for s in p["steps"]:
            lines.append(
                f"| `{s['id']}` {s['titre']} | {s['attendu']} | {s.get('preuve', '')} |  |  |"
            )
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Porte V11 : parcours personas")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sheet")
    tpl = sub.add_parser("template")
    tpl.add_argument("--role", choices=ROLES, required=True)
    chk = sub.add_parser("check")
    chk.add_argument("results")
    args = parser.parse_args(argv)
    scenarios = load(SCENARIOS)
    if args.cmd == "sheet":
        sys.stdout.write(sheet(scenarios) + "\n")
        return 0
    if args.cmd == "template":
        sys.stdout.write(
            json.dumps(template(scenarios, args.role), ensure_ascii=False, indent=2) + "\n"
        )
        return 0
    try:
        results = load(args.results)
    except (OSError, ValueError) as exc:
        print(f"::error::résultats illisibles ({args.results}) : {exc}")
        return 1
    if not isinstance(results, dict):
        print("::error::résultats : objet JSON attendu")
        return 1
    errors = validate(scenarios, results)
    for error in errors:
        print(f"::error::{error}")
    if errors:
        return 1
    ok = True
    for pid, v in verdict(scenarios, results).items():
        ok &= v["pass"]
        status = "OK" if v["pass"] else "ÉCHEC"
        print(f"{pid} : moyenne {v['mean']}/10, minimum {v['min']} -> {status}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
