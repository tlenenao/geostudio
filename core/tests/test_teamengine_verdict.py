# SPDX-License-Identifier: Apache-2.0
"""GEO-01 : verdict d'un run TeamEngine (XML TestNG) — échec réel, préconditions, exceptions."""

import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FIX = Path(__file__).parent / "fixtures" / "teamengine"
_spec = importlib.util.spec_from_file_location("tev", REPO / "scripts/ci/teamengine_verdict.py")
tev = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tev)


def test_all_pass_is_green():
    ok, lines = tev.verdict((FIX / "testng-ok.xml").read_text(), "ogcapi-features-1.0", set())
    assert ok and any("2 passés" in x for x in lines)


def test_a_failure_is_red_and_named():
    ok, lines = tev.verdict((FIX / "testng-fail.xml").read_text(), "ogcapi-features-1.0", set())
    assert not ok and any(
        "LandingPage.validateLandingPageLinks" in x and "no service-desc" in x for x in lines
    )


def test_an_excepted_failure_is_tolerated_and_reported():
    exc = {"ogcapi-features-1.0 LandingPage.validateLandingPageLinks"}
    ok, lines = tev.verdict((FIX / "testng-fail.xml").read_text(), "ogcapi-features-1.0", exc)
    assert ok and any("exception" in x for x in lines)


def test_zero_passed_is_red_even_without_failure():
    xml = '<testng-results skipped="5" passed="0"><suite name="s"/></testng-results>'
    ok, _ = tev.verdict(xml, "s", set())
    assert not ok  # préconditions en échec : tout est SKIP, rien n'a été vérifié


def test_failed_config_method_is_red():
    xml = (
        '<testng-results><suite name="s"><test name="t"><class name="a.B">'
        '<test-method status="FAIL" is-config="true" name="verifyTestSubject"/>'
        '<test-method status="PASS" name="x"/></class></test></suite></testng-results>'
    )
    ok, _ = tev.verdict(xml, "s", set())
    assert not ok


def _methods(*statuses: tuple[str, str]) -> str:
    body = "".join(
        f'<test-method status="{s}" name="m{i}"{c}/>' for i, (s, c) in enumerate(statuses)
    )
    return (
        '<testng-results><suite name="s"><test name="t"><class name="a.B">'
        f"{body}</class></test></suite></testng-results>"
    )


def test_massive_skip_is_red():
    # Cas réel T7 : la précondition « modèle d'API » échoue, presque tout est SKIP ; une fois
    # le FAIL excepté, 3 PASS ne doivent pas suffire.
    xml = _methods(*[("PASS", "")] * 3, *[("SKIP", "")] * 40)
    ok, lines = tev.verdict(xml, "s", set())
    assert not ok and any("40 sautés" in x for x in lines)


def test_few_skips_are_tolerated():
    ok, _ = tev.verdict(_methods(*[("PASS", "")] * 13, ("SKIP", "")), "s", set())
    assert ok


def test_skipped_config_method_is_red():
    xml = _methods(("SKIP", ' is-config="true"'), *[("PASS", "")] * 5)
    ok, lines = tev.verdict(xml, "s", set())
    assert not ok and any("configuration sautée" in x for x in lines)


def test_non_testng_result_says_so():
    ok, lines = tev.verdict("<execution><log/></execution>", "wms13", set())
    assert not ok and "format non TestNG" in lines[0]
