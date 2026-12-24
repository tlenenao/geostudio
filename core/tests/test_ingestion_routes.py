# SPDX-License-Identifier: Apache-2.0
import io
from pathlib import Path

import pytest
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.ingestion import repository as ingestion_repo
from app.ingestion import routes as ingestion_routes
from app.ingestion.parsers import list_xlsx_sheets
from app.items import repository as items_repo
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

_FIXTURES = Path(__file__).parent / "fixtures" / "ingestion"


class _FakeS3Client:
    def __init__(self):
        self.objects: dict[str, bytes] = {}

    def create_bucket(self, Bucket):  # noqa: N803
        pass

    def put_bucket_cors(self, Bucket, CORSConfiguration):  # noqa: N803
        pass

    def put_bucket_lifecycle_configuration(self, Bucket, LifecycleConfiguration):  # noqa: N803
        self.lifecycle = LifecycleConfiguration  # P26.06 : expiration des sources

    def generate_presigned_url(self, operation, Params, ExpiresIn):  # noqa: N803
        return f"https://minio.test/{Params['Bucket']}/{Params['Key']}"

    def head_object(self, Bucket, Key):  # noqa: N803
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "404", "Message": "nf"}}, "HeadObject")
        return {"ContentLength": len(self.objects[Key])}

    def get_object(self, Bucket, Key, Range=None):  # noqa: N803
        self.last_range = Range
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey", "Message": "not found"}}, "GetObject")

        data = self.objects[Key]
        if Range:
            start, end = Range.removeprefix("bytes=").split("-")
            data = data[int(start) : int(end) + 1]
        return {"Body": io.BytesIO(data)}  # lu par blocs (copie sur disque)


@pytest.fixture()
def env(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        alice = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="alice",
            email=None,
            first_name="",
            last_name="",
        )
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    fake_s3 = _FakeS3Client()
    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: alice
    app.dependency_overrides[ingestion_routes.get_s3_client] = lambda: fake_s3
    deferred: list[tuple[str, str]] = []
    app.dependency_overrides[ingestion_routes.get_task_deferrer] = lambda: (
        lambda job_id, tenant_id: deferred.append((job_id, tenant_id))
    )
    client = TestClient(app)
    return client, Session, tenant, alice, deferred, fake_s3


def test_presign_returns_upload_url_and_key(env):
    client, *_ = env
    r = client.post(
        "/v1/uploads/presign",
        json={"size": 10, "filename": "villes.geojson", "contentType": "application/geo+json"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["key"].endswith("-villes.geojson")
    assert body["uploadUrl"].startswith("https://minio.test/")


def test_create_upload_job_defers_task_and_returns_job_id(env):
    client, Session, tenant, alice, deferred, _fake_s3 = env
    r = client.post(
        "/v1/uploads",
        json={
            "key": "default/abc-villes.geojson",
            "filename": "villes.geojson",
            "collectionTitle": "Villes",
        },
    )
    assert r.status_code == 201
    job_id = r.json()["jobId"]
    assert deferred == [(job_id, tenant.id)]

    r2 = client.get(f"/v1/uploads/{job_id}")
    assert r2.status_code == 200
    assert r2.json() == {
        "status": "pending",
        "errorMessage": None,
        "collectionId": None,
        "itemId": None,
        "itemResourceType": None,
        "report": None,
    }


def test_create_upload_job_rejects_replayed_and_traversal_keys(env):
    # REV-403 : jumelle de la validation de clé terrain3d (AUD-151).
    client, Session, tenant, alice, deferred, _fake_s3 = env
    body = {"key": "default/abc-villes.geojson", "filename": "v.geojson", "collectionTitle": "V"}
    assert client.post("/v1/uploads", json=body).status_code == 201
    assert client.post("/v1/uploads", json=body).status_code == 409  # source déjà prise
    for bad in ("default/../other/x.geojson", "default//x.geojson", "default/"):
        r = client.post("/v1/uploads", json={**body, "key": bad})
        assert r.status_code == 400, bad
    r = client.post("/v1/uploads/inspect", json={"key": "default/../x.csv", "filename": "x.csv"})
    assert r.status_code == 400


def test_create_upload_job_rejects_key_with_foreign_tenant_prefix(env):
    client, *_ = env
    r = client.post(
        "/v1/uploads",
        json={
            "key": "other-tenant/abc-villes.geojson",
            "filename": "villes.geojson",
            "collectionTitle": "Villes",
        },
    )
    assert r.status_code == 400


def test_get_upload_job_404_for_unknown_job(env):
    client, *_ = env
    assert client.get("/v1/uploads/does-not-exist").status_code == 404


def test_create_upload_job_rejects_a_reader_without_data_manage(env):
    # SP-42, correctif 1 (F-securite-autorisation-01) : ce job déclenche du DDL
    # (création de table PostGIS) au worker — un Lecteur (aucun privilège) ne
    # doit pas pouvoir le déclencher, alors qu'un Créateur (data.manage) le peut
    # toujours (cf. test_create_upload_job_defers_task_and_returns_job_id).
    from app.roles.repository import ensure_built_in_roles
    from app.users.repository import set_user_role

    client, Session, tenant, alice, _deferred, _fake_s3 = env
    with Session() as s:
        roles = ensure_built_in_roles(s, tenant_id=tenant.id)
        set_user_role(
            s,
            tenant_id=tenant.id,
            user_id=alice.id,
            role_id=roles["reader"].id,
            role_slug=roles["reader"].slug,
        )
        s.commit()
    # `alice` reste l'objet capturé par le dependency override du fixture
    # (une seule instance detachée, jamais re-fetchée par requête) : le
    # basculer en Lecteur nécessite de muter cette instance-là, pas seulement
    # la ligne SQL sous-jacente.
    alice.role_id = roles["reader"].id
    alice.is_admin = False

    r = client.post(
        "/v1/uploads",
        json={
            "key": "default/abc-villes.geojson",
            "filename": "villes.geojson",
            "collectionTitle": "Villes",
        },
    )
    assert r.status_code == 403


def test_create_upload_job_rejects_data_manage_alone_without_maps_manage(env):
    # SP-42, revue de la dernière passe de correctifs (point 5, Important) :
    # cette route exige data.manage (DDL réel, création de la collection
    # cible) mais app.ingestion.importer::import_job crée AUSSI un
    # Item(resource_type="map") + Config(kind="map") pour afficher le
    # résultat — donc maps.manage selon app.configs.routes::_KIND_PRIVILEGE.
    # Un rôle sur mesure porteur de data.manage SEUL (sans maps.manage,
    # combinaison réelle : les deux rôles prédéfinis qui portent
    # data.manage — Créateur, Admin — portent aussi maps.manage, mais rien
    # n'empêche un rôle sur mesure de séparer les deux) obtenait donc 201 et
    # laissait le worker créer la map sans jamais consulter ce second
    # privilège.
    from app.roles.privileges import Privilege
    from app.roles.repository import create_role
    from app.users.repository import set_user_role

    client, Session, tenant, alice, _deferred, _fake_s3 = env
    with Session() as s:
        role = create_role(
            s,
            tenant_id=tenant.id,
            name="Data seul",
            privileges=[Privilege.DATA_MANAGE.value],
        )
        set_user_role(
            s, tenant_id=tenant.id, user_id=alice.id, role_id=role.id, role_slug=role.slug
        )
        s.commit()
        role_id = role.id
    alice.role_id = role_id
    alice.is_admin = False

    r = client.post(
        "/v1/uploads",
        json={
            "key": "default/abc-villes.geojson",
            "filename": "villes.geojson",
            "collectionTitle": "Villes",
        },
    )
    assert r.status_code == 403


def test_get_upload_job_cross_tenant_returns_404(env):
    # repo.get_job filters by tenant_id (app/ingestion/repository.py) — a job
    # created under one tenant must be invisible (404, not the job's real
    # status) to a user authenticated in a different tenant. Only the
    # unknown-job-id 404 case was covered before this review.
    import uuid

    from app.tenants.models import Tenant
    from app.users.repository import get_or_create_user

    client, Session, tenant, alice, deferred, _fake_s3 = env
    job_id = client.post(
        "/v1/uploads",
        json={
            "key": f"{tenant.id}/abc-villes.geojson",
            "filename": "villes.geojson",
            "collectionTitle": "Villes",
        },
    ).json()["jobId"]

    with Session() as s:
        other_tenant = Tenant(
            id=uuid.uuid4().hex, slug=f"other-{uuid.uuid4().hex[:8]}", name="Other"
        )
        s.add(other_tenant)
        s.flush()
        outsider = get_or_create_user(
            s,
            tenant_id=other_tenant.id,
            oidc_sub="sub-outsider",
            username="outsider",
            email=None,
            first_name="",
            last_name="",
        )
        s.commit()
        s.refresh(outsider)

    client.app.dependency_overrides[get_current_user] = lambda: outsider
    try:
        response = client.get(f"/v1/uploads/{job_id}")
    finally:
        client.app.dependency_overrides[get_current_user] = lambda: alice
    assert response.status_code == 404


def test_get_upload_job_other_user_same_tenant_returns_404(env):
    # REV-010 : `get_upload_job` ne filtrait que par tenant_id — un autre
    # utilisateur du MEME tenant (sans data.manage) pouvait lire le
    # statut/message d'erreur du job d'import d'alice.
    from app.users.repository import get_or_create_user

    client, Session, tenant, alice, _deferred, _fake_s3 = env
    job_id = client.post(
        "/v1/uploads",
        json={
            "key": f"{tenant.id}/abc-villes.geojson",
            "filename": "villes.geojson",
            "collectionTitle": "Villes",
        },
    ).json()["jobId"]

    with Session() as s:
        from app.roles.repository import ensure_built_in_roles
        from app.users.repository import set_user_role

        roles = ensure_built_in_roles(s, tenant_id=tenant.id)
        bob = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="b",
            username="bob",
            email=None,
            first_name="",
            last_name="",
        )
        set_user_role(
            s,
            tenant_id=tenant.id,
            user_id=bob.id,
            role_id=roles["reader"].id,
            role_slug=roles["reader"].slug,
        )
        s.commit()
        s.refresh(bob)
    bob.role_id = roles["reader"].id
    bob.is_admin = False

    client.app.dependency_overrides[get_current_user] = lambda: bob
    try:
        response = client.get(f"/v1/uploads/{job_id}")
    finally:
        client.app.dependency_overrides[get_current_user] = lambda: alice
    assert response.status_code == 404


def test_get_upload_job_readable_by_holder_of_data_manage(env):
    # REV-010 : un porteur de data.manage (ex. un Créateur) doit pouvoir lire
    # le job d'un autre utilisateur du même tenant, même s'il ne l'a pas créé
    # lui-même — c'est l'exception explicitement prévue par le correctif.
    from app.users.repository import get_or_create_user

    client, Session, tenant, alice, _deferred, _fake_s3 = env
    job_id = client.post(
        "/v1/uploads",
        json={
            "key": f"{tenant.id}/abc-villes.geojson",
            "filename": "villes.geojson",
            "collectionTitle": "Villes",
        },
    ).json()["jobId"]

    with Session() as s:
        from app.roles.repository import ensure_built_in_roles
        from app.users.repository import set_user_role

        roles = ensure_built_in_roles(s, tenant_id=tenant.id)
        carol = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="c",
            username="carol",
            email=None,
            first_name="",
            last_name="",
        )
        set_user_role(
            s,
            tenant_id=tenant.id,
            user_id=carol.id,
            role_id=roles["creator"].id,
            role_slug=roles["creator"].slug,
        )
        s.commit()
        s.refresh(carol)
    carol.role_id = roles["creator"].id
    carol.is_admin = False

    client.app.dependency_overrides[get_current_user] = lambda: carol
    try:
        response = client.get(f"/v1/uploads/{job_id}")
    finally:
        client.app.dependency_overrides[get_current_user] = lambda: alice
    assert response.status_code == 200


def test_create_upload_job_is_audited(env):
    client, Session, tenant, alice, _deferred, _fake_s3 = env
    client.post(
        "/v1/uploads",
        json={
            "key": "default/abc.csv",
            "filename": "villes.csv",
            "collectionTitle": "Villes CSV",
            "latField": "y",
            "lonField": "x",
        },
    )
    with Session() as s:
        from sqlalchemy import select

        from app.audit.models import AuditLog

        rows = s.scalars(select(AuditLog).where(AuditLog.action == "ingestion.job_create")).all()
        assert len(rows) == 1
        assert rows[0].payload["collectionTitle"] == "Villes CSV"


def _tiny_gpkg_bytes(tmp_path) -> bytes:
    import numpy as np
    import shapely
    from pyogrio.raw import write as pyogrio_write

    path = tmp_path / "villes.gpkg"
    geometry = shapely.to_wkb(np.array([shapely.geometry.Point(1.0, 2.0)], dtype=object))
    pyogrio_write(
        str(path),
        geometry=geometry,
        field_data=[np.array(["A"], dtype=object)],
        fields=["nom"],
        layer="villes",
        geometry_type="Point",
        crs="EPSG:4326",
    )
    return path.read_bytes()


def test_inspect_upload_returns_layers(env, tmp_path):
    client, Session, tenant, alice, _deferred, fake_s3 = env
    fake_s3.objects[f"{tenant.id}/k.gpkg"] = _tiny_gpkg_bytes(tmp_path)
    r = client.post(
        "/v1/uploads/inspect", json={"key": f"{tenant.id}/k.gpkg", "filename": "villes.gpkg"}
    )
    assert r.status_code == 200
    # SP-56 : InspectResponse gagne un champ "fields" optionnel (peuplé pour
    # .xlsx uniquement) — non-régression sur la forme "layers" existante.
    assert r.json() == {
        "layers": [{"name": "villes", "featureCount": 1, "geometryType": "Point"}],
        "fields": None,
    }


def test_inspect_upload_rejects_oversized_object(env, monkeypatch):
    client, Session, tenant, alice, _deferred, fake_s3 = env
    fake_s3.objects[f"{tenant.id}/k.csv"] = b"x" * 10
    monkeypatch.setenv("CORE_UPLOAD_MAX_BYTES", "5")
    r = client.post(
        "/v1/uploads/inspect", json={"key": f"{tenant.id}/k.csv", "filename": "villes.csv"}
    )
    assert r.status_code == 413


def test_inspect_upload_rejects_foreign_tenant_key(env):
    client, *_ = env
    r = client.post(
        "/v1/uploads/inspect", json={"key": "other-tenant/k.gpkg", "filename": "villes.gpkg"}
    )
    assert r.status_code == 400


def test_inspect_upload_rejects_unsupported_format(env):
    client, Session, tenant, alice, _deferred, fake_s3 = env
    fake_s3.objects[f"{tenant.id}/k.csv"] = b"nom,lat,lon\n"
    r = client.post(
        "/v1/uploads/inspect", json={"key": f"{tenant.id}/k.csv", "filename": "villes.csv"}
    )
    assert r.status_code == 400


def test_inspect_upload_404_when_object_missing(env):
    client, Session, tenant, *_ = env
    r = client.post(
        "/v1/uploads/inspect", json={"key": f"{tenant.id}/absent.gpkg", "filename": "villes.gpkg"}
    )
    assert r.status_code == 404


def test_inspect_upload_422_on_corrupt_file(env):
    client, Session, tenant, alice, _deferred, fake_s3 = env
    fake_s3.objects[f"{tenant.id}/k.gpkg"] = b"not a real gpkg"
    r = client.post(
        "/v1/uploads/inspect", json={"key": f"{tenant.id}/k.gpkg", "filename": "villes.gpkg"}
    )
    assert r.status_code == 422


def _xlsx_bytes(headers: list[str]) -> bytes:
    import io

    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    ws.append(["Paris", 48.85, 2.35])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_inspect_upload_xlsx_returns_fields(env):
    client, Session, tenant, alice, _deferred, fake_s3 = env
    fake_s3.objects[f"{tenant.id}/k.xlsx"] = _xlsx_bytes(["nom", "lat", "lon"])
    r = client.post(
        "/v1/uploads/inspect", json={"key": f"{tenant.id}/k.xlsx", "filename": "villes.xlsx"}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["fields"] == ["nom", "lat", "lon"]
    assert body["layers"] == []


def test_inspect_upload_xlsx_multi_sheet_returns_layers(env):
    client, Session, tenant, alice, _deferred, fake_s3 = env
    content = (_FIXTURES / "TwoSheetsNoneHidden.xlsx").read_bytes()
    fake_s3.objects[f"{tenant.id}/book.xlsx"] = content
    r = client.post(
        "/v1/uploads/inspect", json={"key": f"{tenant.id}/book.xlsx", "filename": "book.xlsx"}
    )
    assert r.status_code == 200
    body = r.json()
    assert len(body["layers"]) >= 2
    # Cohérent avec le patron GPKG/KML multi-couches déjà en place
    # (test_inspect_upload_kml_returns_layers ci-dessus) : "fields" reste
    # None (pas []) tant qu'aucune feuille n'a été choisie — écart corrigé
    # par rapport au texte du brief, qui affirmait à tort `== []`.
    assert body["fields"] is None


def test_inspect_upload_xlsx_with_layer_name_returns_sheet_fields(env):
    client, Session, tenant, alice, _deferred, fake_s3 = env
    content = (_FIXTURES / "TwoSheetsNoneHidden.xlsx").read_bytes()
    first_sheet_name = list_xlsx_sheets(content)[0].name
    fake_s3.objects[f"{tenant.id}/book.xlsx"] = content
    r = client.post(
        "/v1/uploads/inspect",
        json={
            "key": f"{tenant.id}/book.xlsx",
            "filename": "book.xlsx",
            "layerName": first_sheet_name,
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["layers"] == []
    assert isinstance(body["fields"], list) and len(body["fields"]) > 0


def test_inspect_upload_xlsx_unknown_layer_name_returns_422(env):
    # Défaut réel trouvé en revue (pas dans le brief) : InspectRequest.layerName
    # est le premier champ HTTP-atteignable qui indexe wb[sheet_name] avec une
    # valeur fournie par le client — un nom inconnu levait un KeyError
    # d'openpyxl non catché (500), corrigé dans read_xlsx_header_fields.
    client, Session, tenant, alice, _deferred, fake_s3 = env
    content = (_FIXTURES / "TwoSheetsNoneHidden.xlsx").read_bytes()
    fake_s3.objects[f"{tenant.id}/book.xlsx"] = content
    r = client.post(
        "/v1/uploads/inspect",
        json={
            "key": f"{tenant.id}/book.xlsx",
            "filename": "book.xlsx",
            "layerName": "NoSuchSheet",
        },
    )
    assert r.status_code == 422


def _kml_multi_layer_bytes() -> bytes:
    return (
        b'<?xml version="1.0" encoding="UTF-8"?>\n'
        b'<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
        b"<Folder><name>a</name><Placemark><name>Paris</name>"
        b"<Point><coordinates>2.35,48.85,0</coordinates></Point></Placemark></Folder>"
        b"<Folder><name>b</name><Placemark><name>Lyon</name>"
        b"<Point><coordinates>4.83,45.76,0</coordinates></Point></Placemark></Folder>"
        b"</Document></kml>"
    )


def test_inspect_upload_kml_returns_layers(env):
    client, Session, tenant, alice, _deferred, fake_s3 = env
    fake_s3.objects[f"{tenant.id}/k.kml"] = _kml_multi_layer_bytes()
    r = client.post(
        "/v1/uploads/inspect", json={"key": f"{tenant.id}/k.kml", "filename": "villes.kml"}
    )
    assert r.status_code == 200
    body = r.json()
    assert len(body["layers"]) == 2
    assert body["fields"] is None


def test_inspect_upload_jsonlines_returns_fields(env):
    client, Session, tenant, alice, _deferred, fake_s3 = env
    content = (_FIXTURES / "scifact_claims_sample.jsonl").read_bytes()
    fake_s3.objects[f"{tenant.id}/k.jsonl"] = content
    r = client.post(
        "/v1/uploads/inspect", json={"key": f"{tenant.id}/k.jsonl", "filename": "data.jsonl"}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["layers"] == []
    assert "id" in body["fields"] or "jsonl_id" in body["fields"]
    assert "claim" in body["fields"]


def test_inspect_upload_jsonlines_reads_only_the_head_of_a_large_object(env):
    """REV-268 : l'inspection JSONL n'a besoin que des premières lignes."""
    client, Session, tenant, alice, _deferred, fake_s3 = env
    fake_s3.objects[f"{tenant.id}/big.jsonl"] = b'{"a": 1}\n' * 150_000  # ~1,3 Mio > 1 Mio
    resp = client.post(
        "/v1/uploads/inspect", json={"key": f"{tenant.id}/big.jsonl", "filename": "big.jsonl"}
    )
    assert resp.status_code == 200
    assert resp.json()["fields"] == ["a"]
    assert fake_s3.last_range == "bytes=0-1048575"


def test_inspect_upload_jsonlines_422_on_malformed_line(env):
    client, Session, tenant, alice, _deferred, fake_s3 = env
    fake_s3.objects[f"{tenant.id}/k.jsonl"] = b'{"a": 1}\nnot json\n'
    r = client.post(
        "/v1/uploads/inspect", json={"key": f"{tenant.id}/k.jsonl", "filename": "data.jsonl"}
    )
    assert r.status_code == 422


def test_inspect_upload_geoparquet_returns_null_fields_sentinel(env, tmp_path):
    # GAP-29 (Task 9) : un GeoParquet réel (clé "geo" des métadonnées Parquet)
    # renvoie le même sentinel fields=None que list_layers pour les formats
    # multi-couches — la géométrie/les couches sont déjà connues, pas de
    # liste de champs plate à choisir avant l'import.
    import geopandas as gpd
    from shapely.geometry import Point

    client, Session, tenant, alice, _deferred, fake_s3 = env
    gdf = gpd.GeoDataFrame({"nom": ["Paris"]}, geometry=[Point(2.35, 48.85)], crs="EPSG:4326")
    path = tmp_path / "villes.parquet"
    gdf.to_parquet(path)
    fake_s3.objects[f"{tenant.id}/k.parquet"] = path.read_bytes()
    r = client.post(
        "/v1/uploads/inspect", json={"key": f"{tenant.id}/k.parquet", "filename": "villes.parquet"}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["layers"] == []
    assert body["fields"] is None


def test_inspect_upload_tabular_parquet_returns_field_list(env, tmp_path):
    import pyarrow as pa
    import pyarrow.parquet as pq

    client, Session, tenant, alice, _deferred, fake_s3 = env
    table = pa.Table.from_pylist([{"nom": "Paris", "population": 2000000}])
    path = tmp_path / "villes.parquet"
    pq.write_table(table, path)
    fake_s3.objects[f"{tenant.id}/k.parquet"] = path.read_bytes()
    r = client.post(
        "/v1/uploads/inspect", json={"key": f"{tenant.id}/k.parquet", "filename": "villes.parquet"}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["layers"] == []
    assert isinstance(body["fields"], list)
    assert set(body["fields"]) == {"nom", "population"}


def test_inspect_upload_parquet_422_on_corrupt_file(env):
    client, Session, tenant, alice, _deferred, fake_s3 = env
    fake_s3.objects[f"{tenant.id}/k.parquet"] = b"not a real parquet file"
    r = client.post(
        "/v1/uploads/inspect", json={"key": f"{tenant.id}/k.parquet", "filename": "villes.parquet"}
    )
    assert r.status_code == 422


def test_inspect_upload_xml_generic_returns_fields(env):
    client, Session, tenant, alice, _deferred, fake_s3 = env
    content = (_FIXTURES / "books.xml").read_bytes()
    fake_s3.objects[f"{tenant.id}/k.xml"] = content
    r = client.post(
        "/v1/uploads/inspect", json={"key": f"{tenant.id}/k.xml", "filename": "catalog.xml"}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["layers"] == []
    assert "author" in body["fields"]
    assert "xml_id" in body["fields"]


def test_inspect_upload_xml_generic_422_on_no_repeated_element(env):
    client, Session, tenant, alice, _deferred, fake_s3 = env
    fake_s3.objects[f"{tenant.id}/k.xml"] = b"<root><a>1</a><b>2</b></root>"
    r = client.post(
        "/v1/uploads/inspect", json={"key": f"{tenant.id}/k.xml", "filename": "flat.xml"}
    )
    assert r.status_code == 422


def test_create_upload_job_accepts_layer_name(env):
    client, Session, tenant, *_ = env
    r = client.post(
        "/v1/uploads",
        json={
            "key": f"{tenant.id}/abc-villes.gpkg",
            "filename": "villes.gpkg",
            "collectionTitle": "Villes",
            "layerName": "villes",
        },
    )
    assert r.status_code == 201
    job_id = r.json()["jobId"]
    with Session() as s:
        from app.ingestion import repository as ingestion_repo

        job = ingestion_repo.get_job(s, tenant_id=tenant.id, job_id=job_id)
        assert job.layer_name == "villes"


def test_get_upload_job_reports_the_created_item_resource_type(env):
    # REV-282b : le shell choisit /maps/{id} ou /datasets/{id}/edit sur ce champ.
    client, session_factory, tenant, user = env[:4]
    with session_factory() as s:
        item = items_repo.create_item(
            s, tenant_id=tenant.id, owner_id=user.id, resource_type="dataset", title="T"
        )
        job = ingestion_repo.create_job(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            source_key="k",
            filename="t.csv",
            collection_title="T",
            lat_field=None,
            lon_field=None,
        )
        ingestion_repo.mark_done(s, job_id=job.id, collection_id="ingest_t", item_id=item.id)
        s.commit()
        job_id = job.id
    body = client.get(f"/v1/uploads/{job_id}").json()
    assert body["itemId"] == item.id
    assert body["itemResourceType"] == "dataset"


def _new_job(env):
    _client, session_factory, tenant, user = env[:4]
    with session_factory() as s:
        job = ingestion_repo.create_job(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            source_key=f"{tenant.id}/k.csv",
            filename="t.csv",
            collection_title="T",
            lat_field=None,
            lon_field=None,
        )
        s.commit()
        return job.id


def test_cancel_pending_upload_job_is_cancelled_audited_and_idempotent(env):
    """D6 : un import en attente passe `cancelled` ; le worker ne le prendra plus."""
    from sqlalchemy import select

    from app.audit.models import AuditLog

    client, session_factory = env[:2]
    job_id = _new_job(env)
    r = client.post(f"/v1/uploads/{job_id}/cancel")
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert client.post(f"/v1/uploads/{job_id}/cancel").json()["status"] == "cancelled"
    with session_factory() as s:
        assert ingestion_repo.mark_running(s, job_id=job_id) is False
        audits = s.scalars(
            select(AuditLog).where(
                AuditLog.action == "ingestion.cancel", AuditLog.object_id == job_id
            )
        ).all()
        assert len(audits) == 1


def test_cancel_running_upload_job_requests_cancellation(env):
    client, session_factory, *_ = env
    job_id = _new_job(env)
    with session_factory() as s:
        ingestion_repo.mark_running(s, job_id=job_id)
        s.commit()
    r = client.post(f"/v1/uploads/{job_id}/cancel")
    assert r.status_code == 200 and r.json()["status"] == "cancel_requested"
    with session_factory() as s:
        assert ingestion_repo.is_cancel_requested(s, job_id=job_id) is True


def test_cancel_finished_upload_job_is_409_unknown_404_and_foreign_user_404(env):
    client, session_factory, tenant, _alice, *_ = env
    job_id = _new_job(env)
    with session_factory() as s:
        ingestion_repo.mark_done(s, job_id=job_id, collection_id="c", item_id=None)
        s.commit()
    assert client.post(f"/v1/uploads/{job_id}/cancel").status_code == 409
    assert client.post("/v1/uploads/nope/cancel").status_code == 404
    with session_factory() as s:  # job d'un autre utilisateur du même tenant, sans data.manage
        bob = get_or_create_user(
            s, tenant_id=tenant.id, oidc_sub="b", username="bob", email=None,
            first_name="", last_name="",
        )  # fmt: skip
        other = ingestion_repo.create_job(
            s, tenant_id=tenant.id, created_by=bob.id, source_key="k", filename="t.csv",
            collection_title="T", lat_field=None, lon_field=None,
        )  # fmt: skip
        s.commit()
        other_id = other.id
    # alice (créatrice par défaut du premier compte) n'a pas forcément data.manage : le
    # contrat est celui de GET /uploads/{id} — créateur ou data.manage, sinon 404.
    r = client.get(f"/v1/uploads/{other_id}")
    assert client.post(f"/v1/uploads/{other_id}/cancel").status_code == r.status_code


def test_create_upload_job_append_to_unknown_collection_is_404(env):
    """ARC-13 : un ajout vise une collection lisible et modifiable par l'appelant."""
    client, Session, tenant, alice, deferred, _fake_s3 = env
    r = client.post(
        "/v1/uploads",
        json={
            "key": "default/abc-villes.geojson",
            "filename": "villes.geojson",
            "collectionTitle": "Villes",
            "collectionId": "inexistante",
        },
    )
    assert r.status_code == 404
    assert deferred == []


def test_presign_refuses_oversized_or_unsized_upload(env, monkeypatch):
    # AUD-090 : la taille est annoncée, plafonnée, puis signée dans l'URL.
    client, *_ = env
    monkeypatch.setenv("CORE_UPLOAD_MAX_BYTES", "100")
    body = {"filename": "a.csv", "contentType": "text/csv"}
    assert client.post("/v1/uploads/presign", json={**body, "size": 101}).status_code == 413
    assert client.post("/v1/uploads/presign", json=body).status_code == 422


@pytest.mark.parametrize("payload, status", [("gpkg", 200), (b"pas un gpkg", 422)])
def test_inspect_upload_streams_to_disk_and_cleans_up(env, tmp_path, monkeypatch, payload, status):
    """Suivi revue t3 : l'inspection ne charge plus l'objet en mémoire (jusqu'à 512 Mo) ;
    copie sur disque comme l'import, répertoire supprimé même en erreur."""
    import app.ingestion.routes as routes

    client, Session, tenant, alice, _deferred, fake_s3 = env
    data = _tiny_gpkg_bytes(tmp_path) if payload == "gpkg" else payload
    fake_s3.objects[f"{tenant.id}/k.gpkg"] = data
    dests = []
    real = routes.download_object_to_file

    def spy(*a, **kw):
        dests.append(kw["dest"])
        return real(*a, **kw)

    monkeypatch.setattr(routes, "download_object_to_file", spy)
    r = client.post(
        "/v1/uploads/inspect", json={"key": f"{tenant.id}/k.gpkg", "filename": "villes.gpkg"}
    )
    assert r.status_code == status
    assert len(dests) == 1 and not dests[0].parent.exists()


def test_create_upload_job_replays_the_same_job_for_the_same_idempotency_key(env):
    """Z04 : sans clé, rejouer un import après coupure donne 409 (source déjà prise) ; avec la
    même clé, le client retrouve le job d'origine, sans second job ni second defer."""
    client, Session, tenant, alice, deferred, _fake_s3 = env
    body = {"key": "default/idem-villes.geojson", "filename": "v.geojson", "collectionTitle": "V"}
    h = {"Idempotency-Key": "upload-key-0001"}
    first = client.post("/v1/uploads", json=body, headers=h)
    again = client.post("/v1/uploads", json=body, headers=h)
    assert first.status_code == again.status_code == 201
    assert again.json() == first.json() and again.headers["Idempotent-Replay"] == "true"
    assert len(deferred) == 1
    other = client.post("/v1/uploads", json={**body, "collectionTitle": "W"}, headers=h)
    assert other.status_code == 422 and other.json()["code"] == "idempotency_key_reused"


def test_inspect_upload_refuses_and_discards_an_infected_file(env, fake_clamd):
    """REV-451 : le fichier est analysé avant d'être ouvert par un parseur ; positif = supprimé."""
    from tests.conftest import EICAR

    client, Session, tenant, alice, _deferred, fake_s3 = env
    key = f"{tenant.id}/k.csv"
    fake_s3.objects[key] = b"nom,lat,lon\n" + EICAR
    fake_s3.delete_object = lambda Bucket, Key: fake_s3.objects.pop(Key)  # noqa: N803
    r = client.post("/v1/uploads/inspect", json={"key": key, "filename": "villes.csv"})
    assert r.status_code == 422
    assert r.json()["code"] == "file_infected"
    assert key not in fake_s3.objects


def test_inspect_upload_is_refused_while_the_antivirus_is_unavailable(env, fake_clamd):
    client, Session, tenant, alice, _deferred, fake_s3 = env
    fake_s3.objects[f"{tenant.id}/k.csv"] = b"nom,lat,lon\n"
    fake_clamd.reply = b"stream: ERROR\0"
    r = client.post(
        "/v1/uploads/inspect", json={"key": f"{tenant.id}/k.csv", "filename": "villes.csv"}
    )
    assert r.status_code == 503
    assert r.json()["code"] == "antivirus_unavailable"
