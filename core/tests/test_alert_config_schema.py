# SPDX-License-Identifier: Apache-2.0
import pytest
from pydantic import ValidationError

from app.configs.schemas import BuilderConfig


def _base_alert(**overrides):
    body = {
        "kind": "alert",
        "alert": {
            "datasetItemId": "ds-1",
            "query": {"agg": "count"},
            "condition": {"expr": "value > 100"},
            "refreshPolicy": {"enabled": True, "cron": "*/5 * * * *"},
            "channels": [{"kind": "webhook", "url": "https://example.test/hook"}],
        },
    }
    body["alert"].update(overrides)
    return body


def test_alert_config_requires_alert_payload():
    with pytest.raises(ValidationError):
        BuilderConfig.model_validate({"kind": "alert"})


def test_alert_config_accepts_a_valid_payload():
    config = BuilderConfig.model_validate(_base_alert())
    assert config.alert.datasetItemId == "ds-1"
    assert config.alert.condition.expr == "value > 100"


def test_alert_condition_rejects_an_invalid_expression():
    with pytest.raises(ValidationError):
        BuilderConfig.model_validate(_base_alert(condition={"expr": "value >"}))


def test_alert_condition_rejects_a_table_reference():
    with pytest.raises(ValidationError):
        BuilderConfig.model_validate(
            _base_alert(condition={"expr": "(SELECT count(*) FROM some_table)"})
        )


def test_alert_requires_at_least_one_channel():
    with pytest.raises(ValidationError):
        BuilderConfig.model_validate(_base_alert(channels=[]))


def test_alert_query_rejects_groupby():
    with pytest.raises(ValidationError):
        BuilderConfig.model_validate(_base_alert(query={"groupBy": "region", "agg": "count"}))


def test_alert_query_rejects_more_than_one_measure():
    with pytest.raises(ValidationError):
        BuilderConfig.model_validate(
            _base_alert(
                query={
                    "measures": [
                        {"field": "a", "agg": "count", "label": "x"},
                        {"field": "b", "agg": "sum", "label": "y"},
                    ],
                }
            )
        )


def test_alert_refresh_policy_rejects_invalid_cron():
    with pytest.raises(ValidationError):
        BuilderConfig.model_validate(
            _base_alert(refreshPolicy={"enabled": True, "cron": "not-a-cron"})
        )


def test_alert_email_channel_requires_smtp_secret_name():
    config = BuilderConfig.model_validate(
        _base_alert(
            channels=[{"kind": "email", "to": "ops@example.test", "smtpSecretName": "smtp-main"}]
        )
    )
    assert config.alert.channels[0].smtpSecretName == "smtp-main"


@pytest.mark.parametrize(
    "to",
    [
        "",
        "ops",
        "ops@example",
        "a@x.fr, b@y.fr",
        "a@x.fr;b@y.fr",
        "Ops <ops@x.fr>",
        "a@x.fr\nBcc: z@y.fr",
        "a@x.fr\n",
    ],
)
def test_alert_email_recipient_is_a_single_address_rev445(to):
    channel = {"kind": "email", "to": to, "smtpSecretName": "smtp-main"}
    with pytest.raises(ValidationError):
        BuilderConfig.model_validate(_base_alert(channels=[channel]))
    # Relecture d'une config stockée avant la garde : jamais rendue illisible.
    config = BuilderConfig.model_validate(
        _base_alert(channels=[channel]), context={"lenient": True}
    )
    assert config.alert.channels[0].to == to


def test_alert_email_recipient_is_bounded_rev445():
    channel = {"kind": "email", "to": "a" * 250 + "@x.fr", "smtpSecretName": "smtp-main"}
    with pytest.raises(ValidationError):
        BuilderConfig.model_validate(_base_alert(channels=[channel]))


def test_alert_message_template_rejects_an_unknown_placeholder():
    # Regression (final-review Finding 2): without this validator, a rule
    # referencing an unknown placeholder (or a malformed brace) saved fine
    # but then failed every single notification attempt at evaluation time —
    # rejecting it here (422 at authoring time) catches the mistake before
    # the rule is ever saved.
    with pytest.raises(ValidationError):
        BuilderConfig.model_validate(_base_alert(messageTemplate="Alert {unknownField}"))


def test_alert_message_template_rejects_a_malformed_brace():
    with pytest.raises(ValidationError):
        BuilderConfig.model_validate(_base_alert(messageTemplate="Alert {ruleName"))


def test_alert_message_template_accepts_the_known_placeholders():
    config = BuilderConfig.model_validate(
        _base_alert(messageTemplate="{ruleName}: {value} is {state} for {datasetName}")
    )
    assert "ruleName" in config.alert.messageTemplate


def test_alert_channel_missing_kind_is_rejected_not_silently_coerced():
    # Regression: channels is a tagged union on `kind`. Without a discriminator,
    # Pydantic's smart-union matching does not require the `kind` tag to be
    # present — since both AlertChannelWebhook.kind and AlertChannelEmail.kind
    # have defaults, a payload with fields from both shapes but no `kind` at
    # all could silently resolve to one variant, dropping the other variant's
    # fields (e.g. `url`) with no error.
    with pytest.raises(ValidationError):
        BuilderConfig.model_validate(
            _base_alert(
                channels=[
                    {
                        "url": "https://example.test/hook",
                        "to": "ops@example.test",
                        "smtpSecretName": "smtp-main",
                    }
                ]
            )
        )


# REV-444 : gabarit utilisateur jamais passé à str.format. Spécification de
# format, conversion, accès d'attribut ou d'index refusés à la validation ET au
# rendu, avant toute allocation (`{value:>300000000}` allouait ~300 Mo).
@pytest.mark.parametrize(
    "template",
    [
        "{value:300000000}",
        "{value:>300000000}",
        "{ruleName!r}",
        "{ruleName.__class__}",
        "{ruleName[0]}",
        "{}",
        "{value:{state}}",
    ],
)
def test_alert_message_template_rejects_format_specs_without_allocating(template):
    import tracemalloc

    tracemalloc.start()
    try:
        with pytest.raises(ValidationError):
            BuilderConfig.model_validate(_base_alert(messageTemplate=template))
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 5_000_000


def test_render_message_template_substitutes_simple_fields_only():
    from app.configs.schemas import render_message_template

    values = {"ruleName": "r", "value": 1.5, "state": "firing", "datasetName": "d"}
    assert (
        render_message_template("{{x}} {ruleName}={value} ({state}) {datasetName}", values)
        == "{x} r=1.5 (firing) d"
    )
    for bad in ("{value:300000000}", "{value!s}", "{ruleName.upper}", "{ruleName[0]}", "{x}"):
        with pytest.raises(ValueError):
            render_message_template(bad, values)
