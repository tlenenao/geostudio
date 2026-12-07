# SPDX-License-Identifier: Apache-2.0
"""Direct kind="alert" validation for app.configs. Mirrors
app.configs.bookmark_validation exactly: datasetItemId always refers to an
item of resourceType "dataset", and app.configs already imports app.items
(routes.py's _require_access), so there is no forbidden cross-module
dependency to route around. The condition expression itself is already
validated at the Pydantic level (AlertCondition._require_valid_expr,
Task 2) — nothing to re-check here."""

from sqlalchemy.orm import Session

from app.configs.schemas import BuilderConfig
from app.configs.secret_usage import assert_secrets_usable
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.items import repository as items_repo
from app.sharing.authorization import can
from app.users.models import User


def validate_alert_payload(session: Session, config: BuilderConfig, *, user: User) -> None:
    if config.kind != "alert":
        return
    payload = config.alert
    assert payload is not None  # guaranteed by BuilderConfig._require_kind_payload

    if len(payload.refreshPolicy.cron.split()) != 5:
        # REV-275 : jumelle de P18.08 — le balayage tourne toutes les 5 min, un cron
        # à 6 champs n'a aucun sens. Écriture seulement (configs existantes relisibles).
        raise ApiError(
            422,
            ErrorCode.CRON_MUST_HAVE_EXACTLY_5_FIELDS,
            f"cron must have exactly 5 fields: {payload.refreshPolicy.cron!r}",
        )

    # REV-342 : la livraison agit sous l'identité du propriétaire de l'item (confused deputy).
    assert_secrets_usable(
        session,
        user,
        [c.smtpSecretName if c.kind == "email" else c.signingSecretName for c in payload.channels],
    )

    facts = items_repo.get_access_facts(
        session, tenant_id=user.tenant_id, item_id=payload.datasetItemId
    )
    if facts is None or not can(session, user_id=user.id, action="read", item=facts):
        # Same message for not-found and not-readable: don't leak dataset
        # existence, same convention as app.configs.bookmark_validation.
        raise ApiError(422, ErrorCode.DATASET_NOT_FOUND, "dataset not found")

    target = items_repo.get_item(session, tenant_id=user.tenant_id, item_id=payload.datasetItemId)
    assert target is not None  # get_access_facts just confirmed it exists
    if target.resourceType != "dataset":
        raise ApiError(422, ErrorCode.DATASET_NOT_FOUND, "dataset not found")
