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


def _first(results):
    first = SCENARIOS["personas"][0]
    return results["personas"][first["id"]], first["steps"][0]["id"]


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


def test_threshold_uses_unrounded_mean():
    scen = {"personas": [{"id": "p", "steps": [{"id": f"s{i}"} for i in range(25)]}]}

    def run(total):
        notes = [7] * 25
        notes[0] += total - 175  # somme voulue, étapes entières
        steps = {f"s{i}": {"note": n} for i, n in enumerate(notes)}
        return P["verdict"](scen, {"personas": {"p": {"steps": steps}}})["p"]

    assert not run(174)["pass"]  # 6,96 ne passe pas
    assert run(175)["pass"]  # 7,0 exactement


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


def test_unknown_persona_and_step_are_rejected():
    results = filled(8)
    results["personas"]["fantome"] = {"steps": {}}
    persona, _ = _first(results)
    persona["steps"]["zzz"] = {"note": 8, "commentaire": ""}
    errors = P["validate"](SCENARIOS, results)
    assert any("persona inconnu : fantome" in e for e in errors)
    assert any("étape inconnue zzz" in e for e in errors)


def test_invalid_date_and_version_are_rejected():
    results = filled(8)
    results.update(date="01/03/2027", version=" ")
    errors = P["validate"](SCENARIOS, results)
    assert any("date" in e for e in errors) and any("version" in e for e in errors)


def test_note_below_seven_requires_a_comment():
    results = filled(8)
    persona, sid = _first(results)
    persona["steps"][sid]["note"] = 6
    assert any("commentaire" in e for e in P["validate"](SCENARIOS, results))
    persona["steps"][sid]["commentaire"] = "lent"
    assert P["validate"](SCENARIOS, results) == []


def test_malformed_results_report_errors_instead_of_raising():
    first = SCENARIOS["personas"][0]
    for personas in (
        [],
        {first["id"]: []},
        {first["id"]: {"steps": []}},
        {first["id"]: {"steps": {first["steps"][0]["id"]: 8}}},
    ):
        results = filled(8)
        results["personas"] = personas
        assert P["validate"](SCENARIOS, results)


def test_cli_check_missing_or_invalid_json_exits_1(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    arr = tmp_path / "arr.json"
    arr.write_text("[]", encoding="utf-8")
    for path in (tmp_path / "absent.json", bad, arr):
        assert P["main"](["check", str(path)]) == 1
    assert "::error::" in capsys.readouterr().out
