# SPDX-License-Identifier: Apache-2.0
"""Horloge unique du cœur (CORE-20). Module feuille : aucune dépendance interne."""

from datetime import UTC, datetime
from typing import overload


def utcnow() -> datetime:
    return datetime.now(UTC)


def naive_utcnow() -> datetime:
    """Pour les seules colonnes/comparaisons historiquement naïves (UTC implicite)."""
    return datetime.now(UTC).replace(tzinfo=None)


@overload
def iso_z(value: datetime) -> str: ...
@overload
def iso_z(value: None) -> None: ...
@overload
def iso_z(value: datetime | None) -> str | None: ...
def iso_z(value: datetime | None) -> str | None:
    """Seule sérialisation des horodatages émis (#471) : RFC 3339 suffixé Z.

    Une valeur naïve est en UTC (colonnes historiques) ; une valeur « aware » est convertie.
    """
    if value is None:
        return None
    if value.tzinfo is not None:
        value = value.astimezone(UTC).replace(tzinfo=None)
    return value.isoformat() + "Z"
