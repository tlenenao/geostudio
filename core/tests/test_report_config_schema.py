# SPDX-License-Identifier: Apache-2.0
import pytest
from pydantic import ValidationError

from app.configs.schemas import BuilderConfig, ReportSchedulePayload


def _payload(**overrides) -> dict:
    base = {
        "bookmarkItemId": "bookmark-1",
        "refreshPolicy": {"enabled": True, "cron": "0 8 * * MON"},
        "channels": [{"kind": "webhook", "url": "https://example.test/hook"}],
    }
    base.update(overrides)
    return base


def test_report_schedule_payload_round_trips():
    payload = ReportSchedulePayload.model_validate(_payload())
    assert payload.bookmarkItemId == "bookmark-1"
    assert payload.refreshPolicy.cron == "0 8 * * MON"
    assert payload.channels[0].kind == "webhook"


def test_report_schedule_payload_requires_at_least_one_channel():
    with pytest.raises(ValidationError, match="at least one channel"):
        ReportSchedulePayload.model_validate(_payload(channels=[]))


def test_report_schedule_payload_rejects_invalid_cron():
    with pytest.raises(ValidationError):
        ReportSchedulePayload.model_validate(
            _payload(refreshPolicy={"enabled": True, "cron": "not-a-cron"})
        )


def test_builder_config_accepts_kind_report():
    config = BuilderConfig.model_validate({"kind": "report", "report": _payload()})
    assert config.kind == "report"
    assert config.report is not None
    assert config.report.bookmarkItemId == "bookmark-1"


def test_builder_config_kind_report_requires_report_payload():
    with pytest.raises(ValidationError, match="report config requires"):
        BuilderConfig.model_validate({"kind": "report"})


# K04 : format XLSX (export sec d'une collection), mise en page, destinataires multiples.


def test_xlsx_report_requires_a_collection_and_no_bookmark_is_needed():
    payload = ReportSchedulePayload.model_validate(
        _payload(format="xlsx", bookmarkItemId=None, collectionId="parcels")
    )
    assert payload.format == "xlsx"
    assert payload.collectionId == "parcels"
    with pytest.raises(ValidationError, match="xlsx report requires collectionId"):
        ReportSchedulePayload.model_validate(_payload(format="xlsx", bookmarkItemId=None))


def test_rendered_report_requires_a_bookmark():
    with pytest.raises(ValidationError, match="pdf report requires bookmarkItemId"):
        ReportSchedulePayload.model_validate(_payload(bookmarkItemId=None))


def test_layout_overrides_the_sheet_of_a_rendered_report_only():
    payload = ReportSchedulePayload.model_validate(
        _payload(layout={"pageSize": "a3", "orientation": "landscape"})
    )
    assert payload.layout is not None and payload.layout.pageSize == "a3"
    with pytest.raises(ValidationError, match="layout applies to pdf/png reports only"):
        ReportSchedulePayload.model_validate(
            _payload(format="xlsx", collectionId="parcels", layout={"pageSize": "a3"})
        )


def test_several_recipients_are_accepted_but_bounded():
    many = [
        {"kind": "email", "to": f"u{i}@example.test", "smtpSecretName": "smtp"} for i in range(3)
    ]
    assert len(ReportSchedulePayload.model_validate(_payload(channels=many)).channels) == 3
    too_many = [{"kind": "webhook", "url": f"https://example.test/{i}"} for i in range(21)]
    with pytest.raises(ValidationError):
        ReportSchedulePayload.model_validate(_payload(channels=too_many))
