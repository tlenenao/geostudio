# SPDX-License-Identifier: Apache-2.0
import io

import pytest
from fastapi.testclient import TestClient

from app import db
from app.attachments import routes as attachments_routes
from app.auth.dependency import get_current_user
from app.collections.models import Collection
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

JPEG_HEAD = b"\xff\xd8\xff\xe0" + bytes(28)


class _FakeS3Client:
    def __init__(self):
        self.put_urls: dict[str, str] = {}
        self.heads: dict[str, dict] = {}
        self.bodies: dict[str, bytes] = {}
        self.deleted: list[str] = []
        self.cors_set = False

    def generate_presigned_url(self, op, *, Params, ExpiresIn):
        key = Params["Key"]
        url = f"https://minio.example/{Params['Bucket']}/{key}"
        self.put_urls[key] = url
        return url

    def create_bucket(self, *, Bucket):
        pass

    def put_bucket_cors(self, *, Bucket, CORSConfiguration):
        self.cors_set = True

    def head_object(self, *, Bucket, Key):
        if Key not in self.heads:
            from botocore.exceptions import ClientError

            raise ClientError({"Error": {"Code": "404", "Message": "x"}}, "HeadObject")
        return self.heads[Key]

    def get_object(self, *, Bucket, Key, Range=None):
        if Key not in self.heads:
            from botocore.exceptions import ClientError

            raise ClientError({"Error": {"Code": "404", "Message": "x"}}, "GetObject")
        data = self.bodies.get(Key, JPEG_HEAD)
        return {"Body": io.BytesIO(data[:32])}

    def delete_object(self, *, Bucket, Key):
        self.deleted.append(Key)


def _make_client(core_db, s3=None):
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as setup_session:
        tenant = get_or_create_default_tenant(setup_session)
        user = get_or_create_user(
            setup_session,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="alice",
            email=None,
            first_name="",
            last_name="",
        )
        col = Collection(
            id="col1",
            tenant_id=tenant.id,
            owner_id=user.id,
            table_name="col1",
            title="Col 1",
            description="",
            pk_column="id",
            editable=True,
            attachment_fields=[{"key": "photos", "label": "Photos"}],
        )
        setup_session.add(col)
        setup_session.commit()

    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[attachments_routes.get_entity_checker] = lambda: lambda *_a: True
    if s3 is not None:
        app.dependency_overrides[attachments_routes.get_s3_client] = lambda: s3
    return TestClient(app), Session, tenant, user


@pytest.fixture()
def client(core_db):
    s3 = _FakeS3Client()
    api, Session, tenant, user = _make_client(core_db, s3)
    return api, Session, tenant, user, s3


def test_presign_returns_an_upload_url_and_tenant_prefixed_key(client):
    api, _Session, tenant, _user, s3 = client
    res = api.post(
        "/v1/collections/col1/items/f1/attachments/presign",
        json={"size": 10, "fieldKey": "photos", "filename": "a.jpg", "contentType": "image/jpeg"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["key"].startswith(f"{tenant.id}/col1/f1/")
    assert body["key"] in s3.put_urls
    assert s3.cors_set is True


def test_presign_rejects_undeclared_field_key(client):
    api, *_ = client
    res = api.post(
        "/v1/collections/col1/items/f1/attachments/presign",
        json={
            "size": 10,
            "fieldKey": "not-declared",
            "filename": "a.jpg",
            "contentType": "image/jpeg",
        },
    )
    assert res.status_code == 400


def test_presign_requires_write_access(client):
    api, Session, tenant, _user, _s3 = client
    with Session() as session:
        col = session.get(Collection, "col1")
        col.is_public = True
        session.commit()
    with Session() as session:
        stranger = get_or_create_user(
            session,
            tenant_id=tenant.id,
            oidc_sub="b",
            username="bob",
            email=None,
            first_name="",
            last_name="",
        )
        session.commit()
    api.app.dependency_overrides[get_current_user] = lambda: stranger

    res = api.post(
        "/v1/collections/col1/items/f1/attachments/presign",
        json={"size": 10, "fieldKey": "photos", "filename": "a.jpg", "contentType": "image/jpeg"},
    )
    assert res.status_code == 403


def test_confirm_persists_the_row_after_a_successful_upload(client):
    api, _Session, tenant, user, s3 = client
    key = f"{tenant.id}/col1/f1/abc-a.jpg"
    s3.heads[key] = {"ContentLength": 512}

    res = api.post(
        "/v1/collections/col1/items/f1/attachments",
        json={"key": key, "fieldKey": "photos", "filename": "a.jpg", "contentType": "image/jpeg"},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["filename"] == "a.jpg"
    assert body["byteSize"] == 512
    assert body["fieldKey"] == "photos"


def test_confirm_rejects_a_key_outside_the_caller_s_tenant_prefix(client):
    api, *_ = client
    res = api.post(
        "/v1/collections/col1/items/f1/attachments",
        json={
            "key": "other-tenant/col1/f1/abc-a.jpg",
            "fieldKey": "photos",
            "filename": "a.jpg",
            "contentType": "image/jpeg",
        },
    )
    assert res.status_code == 400


def test_confirm_rejects_a_key_with_the_right_tenant_but_wrong_collection_or_fid(client):
    # REV-013 : confirm_attachment ne validait que le préfixe TENANT de la
    # clé S3, pas le préfixe collection/fid qu'elle vient elle-même de
    # générer (presign_attachment) — une clé sous le bon tenant mais pointant
    # vers une AUTRE collection/entité (devinée ou réutilisée depuis un
    # autre upload) était acceptée telle quelle.
    api, _Session, tenant, _user, s3 = client
    key = f"{tenant.id}/other-collection/other-fid/abc-a.jpg"
    s3.heads[key] = {"ContentLength": 512}

    res = api.post(
        "/v1/collections/col1/items/f1/attachments",
        json={"key": key, "fieldKey": "photos", "filename": "a.jpg", "contentType": "image/jpeg"},
    )
    assert res.status_code == 400


def test_confirm_rejects_and_deletes_an_oversized_object(client):
    api, _Session, tenant, _user, s3 = client
    key = f"{tenant.id}/col1/f1/abc-big.bin"
    s3.heads[key] = {"ContentLength": attachments_routes.MAX_ATTACHMENT_BYTES + 1}

    res = api.post(
        "/v1/collections/col1/items/f1/attachments",
        json={
            "key": key,
            "fieldKey": "photos",
            "filename": "big.bin",
            "contentType": "application/octet-stream",
        },
    )
    assert res.status_code == 400
    assert key in s3.deleted


def test_confirm_returns_404_when_the_object_was_never_uploaded(client):
    api, _Session, tenant, _user, _s3 = client
    key = f"{tenant.id}/col1/f1/never-uploaded.jpg"
    res = api.post(
        "/v1/collections/col1/items/f1/attachments",
        json={"key": key, "fieldKey": "photos", "filename": "a.jpg", "contentType": "image/jpeg"},
    )
    assert res.status_code == 404


def test_presign_rejects_a_dangerous_extension(client):
    api, *_ = client
    res = api.post(
        "/v1/collections/col1/items/f1/attachments/presign",
        json={
            "size": 10,
            "fieldKey": "photos",
            "filename": "malware.exe",
            "contentType": "application/octet-stream",
        },
    )
    assert res.status_code == 400


def test_confirm_rejects_a_dangerous_extension(client):
    api, _Session, tenant, _user, _s3 = client
    key = f"{tenant.id}/col1/f1/abc-malware.exe"
    res = api.post(
        "/v1/collections/col1/items/f1/attachments",
        json={
            "key": key,
            "fieldKey": "photos",
            "filename": "malware.exe",
            "contentType": "application/octet-stream",
        },
    )
    assert res.status_code == 400


def test_confirm_preserves_a_non_ascii_filename_unmutilated(client):
    """Renommé depuis test_confirm_sanitizes_a_non_ascii_filename (Task 21) :
    le correctif de revue finale (Important #2) arrête d'assainir le nom
    STOCKÉ — un nom non-ASCII (CJK ici, un accent français ailleurs, cf.
    test_attachments_read_routes.py) doit survivre intact, pas mutilé
    définitivement. Seul l'en-tête Content-Disposition à la lecture encode
    correctement la valeur (RFC 6266, _content_disposition_header)."""
    api, _Session, tenant, _user, s3 = client
    key = f"{tenant.id}/col1/f1/abc-photo.jpg"
    s3.heads[key] = {"ContentLength": 10}
    res = api.post(
        "/v1/collections/col1/items/f1/attachments",
        json={"key": key, "fieldKey": "photos", "filename": "文件.png", "contentType": "image/png"},
    )
    assert res.status_code == 201
    assert res.json()["filename"] == "文件.png"


def test_presign_rejects_an_invalid_content_type(client):
    api, *_ = client
    res = api.post(
        "/v1/collections/col1/items/f1/attachments/presign",
        json={"size": 10, "fieldKey": "photos", "filename": "a.png", "contentType": "image/文件"},
    )
    assert res.status_code == 400


def test_confirm_rejects_an_invalid_content_type(client):
    api, _Session, tenant, _user, _s3 = client
    key = f"{tenant.id}/col1/f1/abc-a.png"
    res = api.post(
        "/v1/collections/col1/items/f1/attachments",
        json={
            "key": key,
            "fieldKey": "photos",
            "filename": "a.png",
            "contentType": "n'importe quoi",
        },
    )
    assert res.status_code == 400


def test_presign_rejects_a_content_type_with_a_trailing_newline(client):
    """Contournement fermé par la revue finale (2e passe) : `$` en Python
    matche aussi juste avant un unique retour à la ligne terminal — `.match()`
    laissait donc passer "image/png\\n", stocké tel quel, faisant planter
    read_attachment_file (h11 lève LocalProtocolError, httptools lève
    RuntimeError) — même défaut qu'Important #1 visait à fermer, sur une
    forme d'entrée différente. Fermé en passant à `.fullmatch()`."""
    api, *_ = client
    res = api.post(
        "/v1/collections/col1/items/f1/attachments/presign",
        json={"size": 10, "fieldKey": "photos", "filename": "a.png", "contentType": "image/png\n"},
    )
    assert res.status_code == 400


def test_presign_rejects_a_dangerous_extension_with_a_trailing_dot(client):
    """Contournement fermé par la revue finale (fix bonus) : "malware.exe."
    a pour extension os.path.splitext ".", jamais dans la liste noire sans
    le rstrip(" .") — puis Windows tronque le point final à l'enregistrement,
    redonnant "malware.exe" sur le poste de la victime."""
    api, *_ = client
    res = api.post(
        "/v1/collections/col1/items/f1/attachments/presign",
        json={
            "size": 10,
            "fieldKey": "photos",
            "filename": "malware.exe.",
            "contentType": "application/octet-stream",
        },
    )
    assert res.status_code == 400


def test_presign_sanitizes_the_s3_key_for_a_non_ascii_filename(client):
    """La clé S3 (jamais affichée, jamais le nom du fichier téléchargé) reste
    assainie même après le correctif Important #2 ci-dessus — c'est un
    problème différent (une clé S3 sûre), pas régressé par ce correctif."""
    api, *_ = client
    res = api.post(
        "/v1/collections/col1/items/f1/attachments/presign",
        json={"size": 10, "fieldKey": "photos", "filename": "文件.png", "contentType": "image/png"},
    )
    assert res.status_code == 200
    assert "文件" not in res.json()["key"]


def test_presign_refuses_oversized_or_unsized_attachment(client):
    # AUD-090 : plafond MAX_ATTACHMENT_BYTES vérifié avant de signer la taille.
    api, *_ = client
    url = "/v1/collections/col1/items/f1/attachments/presign"
    body = {"fieldKey": "photos", "filename": "a.jpg", "contentType": "image/jpeg"}
    too_big = 25 * 1024 * 1024 + 1
    assert api.post(url, json={**body, "size": too_big}).status_code == 413
    assert api.post(url, json=body).status_code == 422


@pytest.mark.parametrize(
    "declared",
    ["image/svg+xml", "text/html", "application/xhtml+xml", "text/xml", "text/javascript"],
)
def test_confirm_never_stores_an_active_declared_type_for_unsniffed_content(client, declared):
    """REV-443 : un champ `file` non reconnu par ses octets ne garde pas un type déclaré
    que le navigateur exécuterait (SVG, HTML, XML, JS) : il devient octet-stream."""
    api, _Session, tenant, _user, s3 = client
    key = f"{tenant.id}/col1/f1/abc-x.svg"
    s3.heads[key] = {"ContentLength": 64, "ContentType": declared}
    s3.bodies[key] = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    res = api.post(
        "/v1/collections/col1/items/f1/attachments",
        json={"key": key, "fieldKey": "photos", "filename": "x.svg", "contentType": declared},
    )
    assert res.status_code == 201
    assert res.json()["contentType"] == "application/octet-stream"


def test_confirm_keeps_an_inert_declared_type_for_unsniffed_content(client):
    api, _Session, tenant, _user, s3 = client
    key = f"{tenant.id}/col1/f1/abc-a.csv"
    s3.heads[key] = {"ContentLength": 8, "ContentType": "text/csv"}
    s3.bodies[key] = b"a,b\n1,2\n"
    res = api.post(
        "/v1/collections/col1/items/f1/attachments",
        json={"key": key, "fieldKey": "photos", "filename": "a.csv", "contentType": "text/csv"},
    )
    assert res.status_code == 201
    assert res.json()["contentType"] == "text/csv"


def test_confirm_rejects_and_discards_an_infected_object(client, fake_clamd):
    """REV-451 : l'objet présigné est analysé en entier à la confirmation ; positif = supprimé."""
    from tests.conftest import EICAR

    api, _Session, tenant, _user, s3 = client
    key = f"{tenant.id}/col1/f1/abc-a.jpg"
    body = JPEG_HEAD + EICAR
    s3.heads[key] = {"ContentLength": len(body)}
    s3.bodies[key] = body
    s3.get_object = (
        lambda *, Bucket, Key, Range=None: {  # corps entier, pas la tête de 32 o
            "Body": io.BytesIO(body if Range is None else body[:32])
        }
    )

    res = api.post(
        "/v1/collections/col1/items/f1/attachments",
        json={"key": key, "fieldKey": "photos", "filename": "a.jpg", "contentType": "image/jpeg"},
    )
    assert res.status_code == 422
    assert res.json()["code"] == "file_infected"
    assert key in s3.deleted
    assert fake_clamd.streams == [body]
