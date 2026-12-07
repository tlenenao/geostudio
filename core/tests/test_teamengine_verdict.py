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
