# SPDX-License-Identifier: Apache-2.0
"""V11 : personas — scénarios bien formés, notes du propriétaire seules, seuil 7/10, étape >= 5."""

import json
import runpy
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
P = runpy.run_path(str(REPO / "scripts/release/personas.py"))
SCENARIOS = json.loads(
    (REPO / "docs/revue/personas-1.0/scenarios.json").read_text(encoding="utf-8")
)
IDS = {
    "admin-systeme",
    "analyste-sig",
    "data-engineer",
    "decideur",
    "dev-tiers",
    "auditeur-securite",
}


def filled(note=8, role="proprietaire"):
    results = P["template"](SCENARIOS, role)
    results.update(evaluateur="Tanguy", date="2027-03-01", version="v0.6.0+abc")
    for persona in results["personas"].values():
        for step in persona["steps"].values():
            step["note"] = note
    return results


def test_scenarios_cover_the_six_audited_personas():
    assert {p["id"] for p in SCENARIOS["personas"]} == IDS
    for p in SCENARIOS["personas"]:
        assert len(p["steps"]) >= 6, p["id"]
        ids = [s["id"] for s in p["steps"]]
        assert len(ids) == len(set(ids)), p["id"]
        for s in p["steps"]:
            assert s["titre"].strip() and s["attendu"].strip(), s["id"]
    assert any(
        p["appareil"].startswith("mobile") for p in SCENARIOS["personas"] if p["id"] == "decideur"
    )


def test_owner_scores_pass():
    results = filled(8)
    assert P["validate"](SCENARIOS, results) == []
    assert all(v["pass"] for v in P["verdict"](SCENARIOS, results).values())


def test_agent_scores_are_never_evidence():
    errors = P["validate"](SCENARIOS, filled(9, role="agent"))
    assert any("proprietaire" in e for e in errors)


def test_template_is_incomplete_until_scored():
    errors = P["validate"](SCENARIOS, P["template"](SCENARIOS, "proprietaire"))
    assert any(P["MISSING"] in e for e in errors)


def test_one_step_below_five_fails_the_persona_even_with_a_high_mean():
    results = filled(10)
    first = SCENARIOS["personas"][0]
    results["personas"][first["id"]]["steps"][first["steps"][0]["id"]]["note"] = 4
    v = P["verdict"](SCENARIOS, results)
    assert v[first["id"]]["mean"] >= 7 and not v[first["id"]]["pass"]


def test_mean_below_seven_fails():
    assert not any(v["pass"] for v in P["verdict"](SCENARIOS, filled(6)).values())


def test_bad_notes_are_rejected():
    results = filled(8)
    first = SCENARIOS["personas"][0]
    step = first["steps"][0]["id"]
    for bad in (11, -1, 7.5, True, "8"):
        results["personas"][first["id"]]["steps"][step]["note"] = bad
        assert P["validate"](SCENARIOS, results), bad


def test_sheet_lists_every_step(capsys):
    text = P["sheet"](SCENARIOS)
    for p in SCENARIOS["personas"]:
        for s in p["steps"]:
            assert s["id"] in text


def test_cli_check_exit_codes(tmp_path):
    good, bad = tmp_path / "ok.json", tmp_path / "ko.json"
    good.write_text(json.dumps(filled(8)), encoding="utf-8")
    bad.write_text(json.dumps(filled(6)), encoding="utf-8")
    assert P["main"](["check", str(good)]) == 0
    assert P["main"](["check", str(bad)]) == 1
