# SPDX-License-Identifier: Apache-2.0
"""UX-05 : jeux d'exemple fictifs chargés par l'importeur standard (run_import), une fois par
tenant. Le chemin est exactement celui d'un import utilisateur (table ingest_*, collection,
item carte auto-cadré) : aucune donnée spéciale, aucun code de chargement parallèle."""

import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.ingestion.importer import run_import
from app.roles.guards import require_privilege
from app.roles.privileges import Privilege
from app.starter.models import SampleDataset
from app.starter.schemas import LoadedSample, SampleInfo
from app.users.models import User

DATA_DIR = Path(__file__).parent / "data"


@dataclass(frozen=True)
class SampleDef:
    title: str
    description: str
    geometry_type: str
    feature_count: int


SAMPLES: dict[str, SampleDef] = {
    "communes": SampleDef(
        "Communes (exemple fictif)",
        "36 communes fictives : population, superficie, budget.",
        "Polygon",
        36,
    ),
    "incidents": SampleDef(
        "Signalements (exemple fictif)",
        "240 signalements datés : catégorie, statut, coût.",
        "Point",
        240,
    ),
    "chantiers": SampleDef(
        "Chantiers (exemple fictif)", "60 chantiers : statut, avancement, budget.", "Point", 60
    ),
}


def list_samples(session: Session, *, user: User) -> list[SampleInfo]:
    loaded = set(
        session.scalars(
            select(SampleDataset.sample_id).where(
                SampleDataset.tenant_id == user.tenant_id, SampleDataset.loaded_by == user.id
            )
        )
    )
    return [
        SampleInfo(
            id=sid,
            title=d.title,
            description=d.description,
            geometryType=d.geometry_type,
            featureCount=d.feature_count,
            loaded=sid in loaded,
        )
        for sid, d in SAMPLES.items()
    ]


def load_sample(session: Session, *, user: User, sample_id: str) -> LoadedSample:
    require_privilege(session, user, Privilege.DATA_MANAGE.value)
    definition = SAMPLES.get(sample_id)
    if definition is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, f"jeu d'exemple inconnu : {sample_id}")
    # Deux chargements simultanés du même jeu par le même utilisateur sont sérialisés : le second
    # voit la ligne du premier et renvoie le même résultat (idempotence).
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
        {"k": f"sample:{user.tenant_id}:{user.id}:{sample_id}"},
    )
    existing = session.scalar(
        select(SampleDataset).where(
            SampleDataset.tenant_id == user.tenant_id,
            SampleDataset.sample_id == sample_id,
            SampleDataset.loaded_by == user.id,
        )
    )
    if existing is not None:
        return LoadedSample(
            sampleId=sample_id, collectionId=existing.collection_id, mapItemId=existing.map_item_id
        )
    result = run_import(
        session,
        tenant_id=user.tenant_id,
        created_by=user.id,
        filename=f"{sample_id}.geojson",
        content=(DATA_DIR / f"{sample_id}.geojson").read_bytes(),
        collection_title=definition.title,
        lat_field=None,
        lon_field=None,
    )
    session.add(
        SampleDataset(
            id=str(uuid.uuid4()),
            tenant_id=user.tenant_id,
            sample_id=sample_id,
            collection_id=result.collection_id,
            map_item_id=result.item_id,
            loaded_by=user.id,
        )
    )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="sample.load",
        object_type="sample",
        object_id=sample_id,
        payload={"collectionId": result.collection_id, "mapItemId": result.item_id},
    )
    session.flush()
    return LoadedSample(
        sampleId=sample_id, collectionId=result.collection_id, mapItemId=result.item_id
    )
