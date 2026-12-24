# SPDX-License-Identifier: Apache-2.0
"""Module de voie D — fichiers (FTPCaller) : `reader.ftp` / `writer.ftp`, FTPS explicite (TLS +
vérification du certificat) seulement.
Plan : docs/archive/v0/superpowers/plans/2026-10-15-fme-fermeture-108-planned.md.

Retirés en v0.6 (DATA-08, aucun rejeu possible contre le vrai service) : `reader.cloudfile`,
`reader.arcgisonline` et la machinerie OAuth2 (`oauth2_client`) qui ne servait qu'à la première.

Écarts FME consignés dans la matrice : lecture d'UN fichier par nœud (pas de listing/suppression/
renommage), SFTP absent (paramiko = LGPL, interdit), écriture uniquement vers FTPS.

Ne jamais importer contracts/runtime/registries au niveau module (cycle d'import)."""

import ftplib
import io
import json
import ssl
import time
from collections.abc import Callable
from typing import Any, Literal
from urllib.parse import urlsplit

import pandas as pd
import shapely.geometry
import shapely.wkb
from duckdb import DuckDBPyConnection
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.cell_safety import sanitize_cell
from app.pipelines import egress
from app.pipelines.errors import PipelineCancelledError, PipelineRuntimeError
from app.pipelines.ops.operation_contract import OperationContract
from app.sql_ident import quote_ident_duckdb as _qi
from app.users.models import User

CONTRACTS: list[OperationContract] = []
READERS: dict[str, Callable[..., Any]] = {}
WRITERS: dict[str, Callable[..., Any]] = {}

MAX_BYTES = 100 * 1024 * 1024
DEADLINE_S = 120.0

FileFormat = Literal["csv", "jsonl", "parquet", "geojson"]
# Taille décompressée admise = facteur x MAX_BYTES (compression colonnaire légitime ~5-10x).
MAX_UNCOMPRESSED_FACTOR = 4
_SECRET_KINDS = ("bearer_token", "api_key", "basic_auth")


def _max_rows() -> int:
    from app.pipelines.connector_runtime import _max_rows as m

    return m()


# --------------------------------------------------------------------------- secret


def _resolve_secret(op: str, session: Session, tenant_id: str, user: User, name: str | None):
    if not name:
        return None
    from app.pipelines.connector_runtime import PostgresSecretResolver

    try:
        payload = PostgresSecretResolver(session, tenant_id, user).get(name)
    except KeyError:
        raise PipelineRuntimeError(f"{op}: secret '{name}' not found") from None
    if payload.kind not in _SECRET_KINDS:
        raise PipelineRuntimeError(
            f"{op}: secret has kind '{payload.kind}', expected one of {list(_SECRET_KINDS)}"
        )
    return payload


# --------------------------------------------------------------------------- matérialisation


def _materialize(conn: DuckDBPyConnection, frame: pd.DataFrame, view_name: str, op: str) -> None:
    conn.register("_cf_tmp", frame)
    try:
        select = ", ".join(
            f"ST_GeomFromWKB(CAST({_qi(c)} AS BLOB)) AS geometry" if c == "geometry" else _qi(c)
            for c in frame.columns
        )
        conn.execute(f"CREATE TEMP TABLE {_qi(view_name)} AS SELECT {select} FROM _cf_tmp")
    except Exception as exc:  # types pandas mixtes, etc.
        raise PipelineRuntimeError(f"{op}: cannot load the data ({type(exc).__name__})") from exc
    finally:
        conn.unregister("_cf_tmp")


def _features_frame(features: list[Any], op: str) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for f in features:
        props = {
            k: json.dumps(v) if isinstance(v, (dict, list)) else v
            for k, v in (f.get("properties") or {}).items()
        }
        if any(k.lower() == "geometry" for k in props):
            raise PipelineRuntimeError(f"{op}: a property is named 'geometry' (column collision)")
        geom = f.get("geometry")
        try:
            wkb = shapely.wkb.dumps(shapely.geometry.shape(geom)) if geom else None
        except Exception:
            wkb = None  # géométrie invalide : ligne gardée, géométrie nulle
        rows.append({**props, "geometry": wkb})
    return pd.DataFrame(rows, columns=None if rows else ["geometry"])


def _parse(body: bytes, fmt: str, op: str) -> pd.DataFrame:
    cap = _max_rows()
    try:
        if fmt == "csv":
            frame = pd.read_csv(io.BytesIO(body), nrows=cap + 1)
        elif fmt == "jsonl":
            frame = pd.read_json(io.BytesIO(body), lines=True, nrows=cap + 1)
        elif fmt == "parquet":
            import pyarrow as pa
            import pyarrow.parquet as pq

            pf = pq.ParquetFile(io.BytesIO(body))
            meta = pf.metadata
            if meta.num_rows > cap:
                raise PipelineRuntimeError(f"{op}: plafond de {cap} lignes dépassé")
            # Bombe de décompression : un fichier de quelques Ko peut en valoir des centaines
            # de Mo. Borne sur la taille décompressée DÉCLARÉE (métadonnées), puis sur la taille
            # réelle de chaque row group lu (rattrape des métadonnées mensongères).
            declared = sum(meta.row_group(i).total_byte_size for i in range(meta.num_row_groups))
            if declared > MAX_UNCOMPRESSED_FACTOR * MAX_BYTES:
                raise PipelineRuntimeError(f"{op}: parquet decompresses beyond the size limit")
            tables, total = [], 0
            for i in range(meta.num_row_groups):
                t = pf.read_row_group(i)
                total += t.nbytes
                if total > MAX_UNCOMPRESSED_FACTOR * MAX_BYTES:
                    raise PipelineRuntimeError(f"{op}: parquet decompresses beyond the size limit")
                tables.append(t)
            frame = (
                pa.concat_tables(tables) if tables else pf.schema_arrow.empty_table()
            ).to_pandas()
        else:
            doc = json.loads(body)
            feats = doc["features"]
            if len(feats) > cap:
                raise PipelineRuntimeError(f"{op}: plafond de {cap} lignes dépassé")
            return _features_frame(feats, op)
    except PipelineRuntimeError:
        raise
    except Exception as exc:
        raise PipelineRuntimeError(
            f"{op}: the file is not valid {fmt} ({type(exc).__name__})"
        ) from exc
    if len(frame) > cap:
        raise PipelineRuntimeError(f"{op}: plafond de {cap} lignes dépassé")
    if any(str(c).lower() == "geometry" for c in frame.columns):
        raise PipelineRuntimeError(f"{op}: a column is named 'geometry' (column collision)")
    return frame


# --------------------------------------------------------------------------- FTPS (FTPCaller)

_FTP_TIMEOUT_S = 30


class _FtpTarget(BaseModel):
    host: str = Field(..., pattern=r"^[A-Za-z0-9.-]{1,253}$")
    port: int = Field(21, ge=1, le=65535)
    path: str = Field(..., min_length=1, max_length=500)
    secretName: str = Field(..., json_schema_extra={"format": "secret-name"})

    @model_validator(mode="after")
    def _path(self):
        if (
            self.path.startswith("-")
            or any(ord(c) < 32 for c in self.path)
            or ".." in self.path.split("/")
        ):
            # CR/LF = injection de commande FTP ; `-` initial = option de certains serveurs
            raise ValueError("path: invalid (control character, leading '-' or '..' segment)")
        return self


class ReaderFtpParams(_FtpTarget):
    """Lit un fichier tabulaire (CSV, JSON Lines, Parquet ou GeoJSON) sur un serveur FTPS (FTP
    sur TLS explicite, certificat vérifié ; le FTP en clair et SFTP ne sont pas pris en charge).
    `secretName` = secret basic_auth dont le `baseUrl` (https://<hôte>) désigne l'hôte du
    serveur : le secret n'est jamais envoyé à un autre hôte."""

    format: FileFormat = "csv"


class WriterFtpParams(_FtpTarget):
    """Dépose les lignes reçues dans un fichier d'un serveur FTPS (CSV, JSON Lines ou Parquet ;
    FTP sur TLS explicite, certificat vérifié). Le fichier cible est remplacé à chaque exécution
    (rejeu idempotent). Les colonnes géométrie ne sont pas prises en charge. `secretName` =
    secret basic_auth dont le `baseUrl` (https://<hôte>) désigne l'hôte du serveur."""

    format: Literal["csv", "jsonl", "parquet"] = "csv"


def _ftps_connect(op: str, p: _FtpTarget, payload) -> ftplib.FTP_TLS:
    """Connexion FTPS épinglée sur l'IP validée par la garde d'egress ; le nom d'hôte d'origine
    reste utilisé pour SNI et vérification du certificat. Mode passif : ftplib ignore l'adresse
    annoncée par le serveur (trust_server_pasv_ipv4_address=False) et réutilise celle du canal
    de contrôle, donc le canal de données reste épinglé lui aussi."""
    if payload.kind != "basic_auth":
        raise PipelineRuntimeError(f"{op}: secret has kind '{payload.kind}', expected basic_auth")
    bound = urlsplit(payload.baseUrl or "")
    # Hôte ET port : un port explicite du baseUrl doit être celui du nœud (sinon 21 par défaut).
    if (bound.hostname or "").lower() != p.host.lower() or (
        bound.port is not None and bound.port != p.port
    ):
        raise PipelineRuntimeError(f"{op}: secret baseUrl host/port must be '{p.host}:{p.port}'")
    try:
        ip = egress.assert_egress_allowed(f"http://{p.host}")
    except egress.EgressBlockedError as exc:
        raise PipelineRuntimeError(f"{op}: egress blocked: {exc}") from exc
    ctx = ssl.create_default_context()
    ftp = ftplib.FTP_TLS(context=ctx, timeout=_FTP_TIMEOUT_S)
    try:
        ftp.connect(str(ip) if ip else p.host, p.port)
        ftp.host = p.host  # SNI + hostname check
        ftp.login(payload.username, payload.password)  # AUTH TLS avant les identifiants
        ftp.prot_p()
    except (OSError, ftplib.Error, ssl.SSLError) as exc:
        ftp.close()
        raise PipelineRuntimeError(f"{op}: FTPS connection failed ({type(exc).__name__})") from exc
    return ftp


def read_ftp(
    conn: DuckDBPyConnection,
    *,
    session: Session,
    tenant_id: str,
    node_id: str,
    params: dict[str, Any],
    view_name: str,
    user: User,
    base_uri: str,
) -> int:
    op = "reader.ftp"
    p = ReaderFtpParams.model_validate(params)
    payload = _resolve_secret(op, session, tenant_id, user, p.secretName)
    ftp = _ftps_connect(op, p, payload)
    buf = bytearray()
    deadline = time.monotonic() + DEADLINE_S

    # ponytail: échéance vérifiée entre blocs ; un serveur au goutte-à-goutte dépasse jusqu'au
    # délai de lecture du socket (_FTP_TIMEOUT_S) par bloc.
    def sink(chunk: bytes) -> None:
        buf.extend(chunk)
        if len(buf) > MAX_BYTES:
            raise PipelineRuntimeError(f"{op}: file larger than {MAX_BYTES} bytes")
        if time.monotonic() > deadline:
            raise PipelineRuntimeError(f"{op}: download exceeded the time limit")

    try:
        ftp.retrbinary(f"RETR {p.path}", sink)
    except (OSError, ftplib.Error) as exc:
        raise PipelineRuntimeError(f"{op}: transfer failed ({type(exc).__name__})") from exc
    finally:
        ftp.close()
    _materialize(conn, _parse(bytes(buf), p.format, op), view_name, op)
    return 4326


def _serialize(frame: pd.DataFrame, fmt: str) -> bytes:
    out = io.BytesIO()
    if fmt == "csv":
        # AUD-152 : même neutralisation que les autres sorties CSV (cell_safety).
        safe = frame.rename(columns=sanitize_cell).map(sanitize_cell)
        out.write(safe.to_csv(index=False).encode())
    elif fmt == "jsonl":
        out.write(frame.to_json(orient="records", lines=True, date_format="iso").encode())
    else:
        frame.to_parquet(out, index=False)
    return out.getvalue()


def write_ftp(
    session: Session,
    conn: DuckDBPyConnection,
    *,
    node,
    view_by_node: dict[str, Any],
    tenant_id: str,
    user: User,
    should_cancel: Callable[[], bool] | None = None,
    **_extra: Any,
):
    from app.pipelines.runtime import NodeStat

    op = node.op
    p = WriterFtpParams.model_validate(node.params)
    payload = _resolve_secret(op, session, tenant_id, user, p.secretName)
    view = view_by_node[node.id]
    desc = conn.execute(f"SELECT * FROM {_qi(view)} LIMIT 0").description
    if any(d[1].id == "geometry" for d in desc):
        raise PipelineRuntimeError(f"{op}: geometry columns are not supported")
    limit = _max_rows()
    # DATA-02 : `view` est déjà triée par le runtime (ordre hérité d'un transform.sort, sinon
    # clé stable : contrat needs_order) — sinon octets du fichier, ordre des messages ou
    # dernière mise à jour gagnante dépendraient de l'ordre physique. LIMIT conserve l'ordre.
    frame = conn.execute(f"SELECT * FROM {_qi(view)} LIMIT {limit + 1}").df()
    if len(frame) > limit:
        raise PipelineRuntimeError(f"{op}: plafond de {limit} lignes dépassé")
    data = _serialize(frame, p.format)
    if len(data) > MAX_BYTES:
        raise PipelineRuntimeError(f"{op}: output larger than {MAX_BYTES} bytes")
    if should_cancel is not None and should_cancel():
        raise PipelineCancelledError(f"{op}: cancelled")
    # Audit AVANT l'effet distant (irréversible), dans une session courte SÉPARÉE : commiter
    # `session` casserait la transaction du run.
    with Session(session.get_bind()) as audit_session:
        write_audit(
            audit_session,
            tenant_id=tenant_id,
            actor_id=user.id,
            actor_kind="user",
            action="pipeline.external_write",
            object_type="connector_secret",
            object_id=p.secretName,
            payload={"op": op, "host": p.host, "path": p.path, "rows": len(frame)},
        )
        audit_session.commit()
    ftp = _ftps_connect(op, p, payload)
    try:
        # Fichier temporaire puis RNFR/RNTO : un transfert interrompu ne tronque pas l'ancien.
        tmp = f"{p.path}.part"
        try:
            ftp.storbinary(f"STOR {tmp}", io.BytesIO(data))
            try:
                ftp.rename(tmp, p.path)
            except ftplib.error_perm:  # destination existante refusée par certains serveurs
                ftp.delete(p.path)
                ftp.rename(tmp, p.path)
        except (OSError, ftplib.Error):
            try:
                ftp.delete(tmp)
            except (OSError, ftplib.Error):
                pass
            raise
    except (OSError, ftplib.Error) as exc:
        raise PipelineRuntimeError(f"{op}: transfer failed ({type(exc).__name__})") from exc
    finally:
        ftp.close()
    return NodeStat(node.id, op, len(frame), {"bytes": len(data)})


READERS["reader.ftp"] = read_ftp
WRITERS["writer.ftp"] = write_ftp
for _op, _kind, _model in (
    ("reader.ftp", "reader", ReaderFtpParams),
    ("writer.ftp", "writer", WriterFtpParams),
):
    CONTRACTS.append(
        OperationContract(
            op=_op,
            kind=_kind,  # type: ignore[arg-type]
            params_schema=_model,
            engine="python",
            engine_license="MIT (DuckDB) ; ftplib/ssl (PSF, stdlib)",
        )
    )
