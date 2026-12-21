# SPDX-License-Identifier: Apache-2.0
"""Horloge unique du cœur (CORE-20). Module feuille : aucune dépendance interne."""

from datetime import UTC, datetime


def utcnow() -> datetime:
    return datetime.now(UTC)


def naive_utcnow() -> datetime:
    """Pour les seules colonnes/comparaisons historiquement naïves (UTC implicite)."""
    return datetime.now(UTC).replace(tzinfo=None)
