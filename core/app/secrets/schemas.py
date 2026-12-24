# SPDX-License-Identifier: Apache-2.0
"""Payload chiffré des secrets connecteurs (design SP-15e §4). Union
discriminée par `kind`, additive par construction : ajouter un kind =
ajouter une variante Pydantic, aucune migration requise pour les lignes
existantes."""

from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

from pydantic import ConfigDict, Field, TypeAdapter, field_validator, model_validator
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from app.input_model import InputModel

NonEmptyStr = Annotated[str, Field(min_length=1)]


class _SecretPayload(InputModel):
    """REV-449 : relu depuis le chiffré (`model_dump` du même modèle, donc sans clé inconnue).
    Borne plus large que le défaut : jetons, DSN et clés peuvent dépasser 4 Kio."""

    model_config = ConfigDict(str_max_length=16_384)


def _check_base_url(value: str | None) -> str | None:
    """REV-294 : `baseUrl` = URL de base (origine + préfixe de chemin) à laquelle
    un secret REST est lié. `None` toléré pour décoder un secret antérieur ;
    l'exécution de `reader.connector.rest` l'exige (même modèle que `bucketUrl`)."""
    if value is None:
        return value
    parts = urlsplit(value)
    if (
        parts.scheme not in ("http", "https")
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
        or parts.query
        or parts.fragment
        or ".." in parts.path.split("/")
    ):
        raise ValueError(
            "baseUrl must look like 'https://<host>[/<prefix>]' "
            "(no credentials, query, fragment or '..' segment)"
        )
    return value


class _RestScopedPayload(_SecretPayload):
    """Base des 4 kinds utilisables par `reader.connector.rest` : le secret est
    LIÉ à `baseUrl` ; `params.baseUrl` du nœud doit en porter le préfixe, sinon
    un auteur de pipeline pourrait envoyer le secret à un hôte qu'il contrôle."""

    baseUrl: str | None = None

    @field_validator("baseUrl")
    @classmethod
    def _base_url(cls, v: str | None) -> str | None:
        return _check_base_url(v)


class ApiKeyPayload(_RestScopedPayload):
    """`location="query"` couvre les jetons en paramètre d'URL (ex.
    `?token=...` d'un ArcGIS Feature Service, clé GeoServer sur un WFS) ;
    `location="header"` couvre le cas générique (`X-API-Key`, etc.)."""

    kind: Literal["api_key"] = "api_key"
    location: Literal["header", "query"]
    key: NonEmptyStr
    value: NonEmptyStr


class BearerTokenPayload(_RestScopedPayload):
    kind: Literal["bearer_token"] = "bearer_token"
    token: NonEmptyStr


class BasicAuthPayload(_RestScopedPayload):
    """Couvre aussi un WFS/WMS/WMTS/CSW gaté par HTTP Basic Auth, et le flux
    ArcGIS Enterprise `generateToken` si un connecteur choisit de faire
    l'échange de jeton lui-même — le coffre ne porte que le matériel brut."""

    kind: Literal["basic_auth"] = "basic_auth"
    username: NonEmptyStr
    password: NonEmptyStr


class OAuth2ClientCredentialsPayload(_RestScopedPayload):
    """Flux OAuth2 client-credentials — couvre notamment l'« app login »
    ArcGIS Online et toute API tierce gatée par ce flux standard. Le coffre
    stocke les identifiants client, jamais le jeton d'accès obtenu."""

    kind: Literal["oauth2_client_credentials"] = "oauth2_client_credentials"
    tokenUrl: NonEmptyStr
    clientId: NonEmptyStr
    clientSecret: NonEmptyStr


class OAuth2ClientPayload(_RestScopedPayload):
    """Client OAuth2 générique (voie R FME) : `client_credentials` (application seule) ou
    `refresh_token` (compte utilisateur délégué : Dropbox, Box, OneDrive…). Le runtime
    échange ces identifiants contre un jeton d'accès à l'exécution (cache mémoire court,
    jamais persisté) ; si le fournisseur renvoie un nouveau `refreshToken`, il est réécrit
    dans le coffre. `tokenUrl` est fixé par le créateur du secret (jamais par le nœud) et
    passe par la garde d'egress ; le jeton obtenu n'est envoyé que sous `baseUrl`."""

    kind: Literal["oauth2_client"] = "oauth2_client"
    grantType: Literal["client_credentials", "refresh_token"] = "client_credentials"
    tokenUrl: NonEmptyStr
    clientId: NonEmptyStr
    clientSecret: NonEmptyStr
    refreshToken: str | None = None
    scope: str | None = None

    @field_validator("tokenUrl")
    @classmethod
    def _token_url(cls, v: str) -> str:
        try:
            return _check_base_url(v) or v
        except ValueError:
            raise ValueError(
                "tokenUrl must look like 'https://<host>/<path>' "
                "(no credentials, query, fragment or '..' segment)"
            ) from None

    @model_validator(mode="after")
    def _refresh_token_required(self) -> "OAuth2ClientPayload":
        if self.grantType == "refresh_token" and not self.refreshToken:
            raise ValueError("refreshToken is required when grantType is 'refresh_token'")
        return self


class MongoDbUriPayload(_SecretPayload):
    """URI de connexion MongoDB (`mongodb://` ou `mongodb+srv://`, identifiants inclus) pour
    `reader.mongodb`. Le runtime n'en retient que les hôtes, les identifiants, la base,
    `authSource` et `authMechanism` (SCRAM seulement) : toute autre option (proxy, TLS
    désactivé, fichiers de certificat…) est ignorée ; TLS est toujours exigé."""

    kind: Literal["mongodb_uri"] = "mongodb_uri"
    uri: NonEmptyStr

    @field_validator("uri")
    @classmethod
    def _scheme(cls, v: str) -> str:
        if not v.startswith(("mongodb://", "mongodb+srv://")):
            raise ValueError("uri must start with 'mongodb://' or 'mongodb+srv://'")
        return v


class PostgresDsnPayload(_SecretPayload):
    """DSN Postgres. AUD-081 : les lecteurs ouvrent une session en lecture seule,
    sauf sur Redshift (paramètre `options` refusé) ; utilisez un compte en lecture
    seule pour Redshift."""

    kind: Literal["postgres_dsn"] = "postgres_dsn"
    dsn: NonEmptyStr


class SmtpCredentialsPayload(_SecretPayload):
    """SMTP credentials for AlertRule email delivery (SP-16b §5). Unlike
    the webhook channel's URL, this comes from an admin-only secret
    (POST /secrets is admin-only, SP-15e) rather than arbitrary per-rule
    user input — no egress guard applies to it (Global Constraints,
    SP-16b plan), same trust model as postgres_dsn."""

    kind: Literal["smtp"] = "smtp"
    host: NonEmptyStr
    port: int
    username: NonEmptyStr
    password: NonEmptyStr
    useTls: bool = True
    fromAddress: NonEmptyStr


SMTP_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def smtp_local_exempt(host: str) -> bool:
    """Relais de dev local : exemption d'egress ET de TLS, honorée seulement en
    CORE_ENV=development. En production, `localhost` serait une SSRF aveugle vers les ports
    locaux du conteneur (revue T8)."""
    from app.settings import get_settings

    return host.lower() in SMTP_LOCAL_HOSTS and get_settings().core_env == "development"


def smtp_tls_violation(payload: SmtpCredentialsPayload) -> str | None:
    """REV-273e : sans TLS, identifiants et courrier transitent en clair —
    toléré uniquement vers la machine locale (relais de dev, CORE_ENV=development)."""
    if not payload.useTls and not smtp_local_exempt(payload.host):
        return (
            "useTls=false n'est autorisé que pour localhost en développement : "
            "activez TLS (STARTTLS ou SMTPS)"
        )
    return None


def _check_smtp_payload(payload: object) -> None:
    if isinstance(payload, SmtpCredentialsPayload):
        message = smtp_tls_violation(payload)
        if message:
            raise ValueError(message)


class SnowflakeDsnPayload(_SecretPayload):
    """DSN SQLAlchemy complet vers un entrepôt Snowflake (GAP-16), forme
    `snowflake://user:password@account/database/schema?warehouse=...&role=...`.
    Kind RETIRÉ (DATA-08) : le pilote n'est plus livré et la création est refusée
    (422 `retired_secret_kind`) ; la classe subsiste pour lire/lister les secrets existants.
    Comme postgres_dsn : le cœur ne parse ni ne valide ce DSN, il le passe
    tel quel à sa.create_engine().
    AUD-081 : aucune session en lecture seule n'est imposée côté pilote pour ce
    dialecte ; utilisez un compte en lecture seule."""

    kind: Literal["snowflake_dsn"] = "snowflake_dsn"
    dsn: NonEmptyStr


class BigQueryDsnPayload(_SecretPayload):
    """DSN SQLAlchemy complet vers Google BigQuery, forme
    `bigquery://project/dataset?credentials_base64=<JSON compte de service
    encodé en base64>` — vérifiée directement contre le code source réel de
    `sqlalchemy-bigquery` (googleapis/python-bigquery-sqlalchemy, modules
    `parse_url.py`/`base.py`/`_helpers.py`, pas seulement son README, piège
    CLAUDE.md n°3), pas contre sa documentation. Pas de `credentials_path` :
    un chemin de fichier sur disque ne survivrait pas au trajet secret
    chiffré -> chaîne opaque -> DSN (design GAP-16 §12/Vague 2 §6.1) —
    `credentials_base64` embarque le JSON du compte de service intégralement
    dans la chaîne de connexion, round-trippable comme n'importe quel autre
    DSN opaque de ce module. Comme postgres_dsn/snowflake_dsn : le cœur ne
    parse ni ne valide ce DSN, il le passe tel quel à sa.create_engine().

    Différence de comportement vérifiée empiriquement par rapport à
    postgres_dsn/snowflake_dsn : `sa.create_engine()` n'est PAS totalement
    paresseux pour ce dialecte — il construit localement un objet
    `google.auth.service_account.Credentials` (et un client BigQuery) dès
    l'appel, sans y faire pour autant le moindre appel réseau tant qu'un
    JSON de compte de service bien formé (champs `client_email`/
    `token_uri`/`private_key` présents, clé RSA syntaxiquement valide) lui
    est fourni ; un JSON malformé y échoue *localement* avant tout appel
    réseau.

    Mise en garde distincte de postgres_dsn/snowflake_dsn : le mot de passe
    d'un DSN Postgres/Snowflake est masqué par `str(url)` de SQLAlchemy
    (`URL.__str__` connaît le champ password) — `credentials_base64`, lui,
    est un paramètre de requête ordinaire aux yeux de SQLAlchemy et n'est
    JAMAIS masqué par cette méthode. Aucun code de ce dépôt n'appelle
    `str(engine.url)`/`str(engine)` sur un engine bigquery (vérifié par
    grep, 2026-09-21) ; à ne jamais introduire pour ce DSN précis sans
    masquage explicite au préalable.
    AUD-081 : aucune session en lecture seule n'est imposée côté pilote pour ce
    dialecte ; utilisez un compte en lecture seule."""

    kind: Literal["bigquery_dsn"] = "bigquery_dsn"
    dsn: NonEmptyStr


class MssqlDsnPayload(_SecretPayload):
    """DSN SQLAlchemy complet vers Microsoft SQL Server, forme
    `mssql+pymssql://user:pass@host:port/dbname` (vérifiée directement
    contre le module source réel `sqlalchemy/dialects/mssql/pymssql.py` du
    dépôt sqlalchemy/sqlalchemy, docstring `:connectstring:` +
    l'exemple `"mssql+pymssql://user:pass@host/db"` du docstring de
    `sqlalchemy/dialects/mssql/base.py`, pas seulement la doc publiée —
    piège CLAUDE.md n°3). Driver retenu : `pymssql` (pur Python, s'appuie
    sur FreeTDS embarqué dans ses wheels officielles) plutôt que `pyodbc`
    (nécessiterait `unixodbc` + un driver ODBC système sur l'image du
    worker) — aucune limitation bloquante trouvée qui imposerait pyodbc.
    Comme postgres_dsn/snowflake_dsn/bigquery_dsn : le cœur ne parse ni ne
    valide ce DSN, il le passe tel quel à sa.create_engine() ; comme
    postgres_dsn/snowflake_dsn (et contrairement à bigquery_dsn),
    sa.create_engine() reste paresseux pour ce dialecte — aucun appel
    réseau avant .connect(), et le mot de passe est masqué par
    `str(engine.url)`.

    Limitation documentée à connaître avant d'écrire `query` (analogue à la
    réserve SAMPLE/TOP/MINUS de SnowflakeDsnPayload, mais dans l'autre sens) :
    `query` est validée SELECT-only en la parsant avec le dialecte SQL de
    DuckDB (app.pipelines.connector_runtime), pas le T-SQL réel. `TOP n`
    n'est pas reconnu par le parseur DuckDB et est donc rejeté ici, alors
    qu'il serait valide sur un vrai SQL Server — à reformuler en
    `ORDER BY ... OFFSET n ROWS FETCH NEXT m ROWS ONLY`. Un identifiant entre
    crochets `[col]` (syntaxe T-SQL propriétaire) passe la validation DuckDB
    tant qu'il ne contient ni espace ni caractère spécial (`[id]` accepté,
    `[my column]` rejeté — vérifié empiriquement contre le vrai parseur, pas
    supposé) ; reformuler en guillemets doubles (`"my column"`) si besoin
    d'un identifiant à espace. À l'inverse, `LIMIT n` est accepté ici (syntaxe DuckDB valide)
    mais n'est PAS du T-SQL valide — SQL Server ne connaît pas la clause
    LIMIT — et une requête qui passe cette validation peut donc échouer
    côté serveur avec une erreur explicite au moment de l'exécution.
    AUD-081 : aucune session en lecture seule n'est imposée côté pilote pour ce
    dialecte ; utilisez un compte en lecture seule."""

    kind: Literal["mssql_dsn"] = "mssql_dsn"
    dsn: NonEmptyStr


class OracleDsnPayload(_SecretPayload):
    """DSN SQLAlchemy complet vers Oracle Database, forme
    `oracle+oracledb://user:pass@hostname:port[/dbname][?service_name=<service>]`
    (vérifiée directement contre le module source réel
    `sqlalchemy/dialects/oracle/oracledb.py` du dépôt sqlalchemy/sqlalchemy —
    docstring `:connectstring:` en tête de module —, pas seulement la doc
    publiée, piège CLAUDE.md n°3). Driver retenu : `python-oracledb` (le
    driver officiel qui remplace cx_Oracle), en mode **thin** — pur Python,
    aucune bibliothèque cliente Oracle native à installer sur l'image du
    worker. Vérifié empiriquement (pas seulement lu dans la doc) : le mode
    thin est celui utilisé par défaut par `sa.create_engine()` pour ce
    dialecte — `OracleDialect_oracledb.__init__` (code source réel) n'appelle
    `oracledb.init_oracle_client()` (qui bascule en mode thick) que si
    `thick_mode` est explicitement vrai ; par défaut (`thick_mode=None`),
    aucun appel de ce type n'a lieu, et `oracledb.is_thin_mode()` renvoie
    `True` sans configuration après un simple `sa.create_engine(...)` sans
    connexion. Ce module n'a donc besoin d'aucune initialisation
    supplémentaire dans `materialize_oracle_connector`.

    Comme postgres_dsn/snowflake_dsn/mssql_dsn (et contrairement à
    bigquery_dsn) : le cœur ne parse ni ne valide ce DSN, il le passe tel
    quel à sa.create_engine() ; sa.create_engine() reste paresseux pour ce
    dialecte — vérifié empiriquement (aucun appel réseau avant .connect(),
    retour en configuration locale seulement) — et le mot de passe est
    masqué par `str(engine.url)`.

    `query` est validée SELECT-only en la parsant avec le dialecte SQL de
    DuckDB (app.pipelines.connector_runtime), pas le vrai SQL Oracle (PL/SQL)
    — même heuristique de défense en profondeur que les autres DSN de ce
    module, mêmes limites potentielles non vérifiées ici (ex. `ROWNUM`/
    `FETCH FIRST n ROWS ONLY`, pseudo-colonnes Oracle) : une requête acceptée
    ici peut malgré tout échouer côté serveur avec une erreur explicite."""

    kind: Literal["oracle_dsn"] = "oracle_dsn"
    dsn: NonEmptyStr


class DatabricksDsnPayload(_SecretPayload):
    """DSN SQLAlchemy vers un entrepôt Databricks SQL (REV-110), forme
    `databricks://token:<jeton>@<hôte>?http_path=<chemin>&catalog=..&schema=..`
    — vérifiée contre `databricks/sqlalchemy/base.py::create_connect_args`
    (databricks-sqlalchemy 2.0.10 installé : hôte = `server_hostname`, mot de
    passe = jeton d'accès, `http_path` lu dans la requête). `http_path` est
    obligatoire (le pilote échouerait sinon à la connexion) : refusé ici. L'hôte
    est un vrai nom DNS : garde d'egress SSRF appliquée comme pour Postgres.
    Comme les autres DSN, `query` n'est validée SELECT-only qu'avec le dialecte
    DuckDB (heuristique, cf. ReaderConnectorDatabricksParams).
    AUD-081 : aucune session en lecture seule n'est imposée côté pilote pour ce
    dialecte ; utilisez un compte en lecture seule."""

    kind: Literal["databricks_dsn"] = "databricks_dsn"
    dsn: NonEmptyStr

    @field_validator("dsn")
    @classmethod
    def _require_http_path(cls, v: str) -> str:
        try:
            url = make_url(v)
        except ArgumentError as exc:
            raise ValueError(f"DSN Databricks invalide : {exc}") from exc
        if not url.get_backend_name() == "databricks" or not url.host:
            raise ValueError("DSN Databricks : schéma `databricks://` et hôte requis")
        if not url.query.get("http_path"):
            raise ValueError("DSN Databricks : le paramètre `http_path` est requis")
        return v


_BLOB_KIND_SCHEME = {
    "s3_credentials": "s3",
    "azure_blob_credentials": "az",
    "gcs_credentials": "gs",
}


def _check_bucket_url(value: str | None, scheme: str) -> str | None:
    """REV-197 : `bucketUrl` = bucket (+ préfixe optionnel) auquel le secret est
    lié. `None` toléré UNIQUEMENT pour décoder un secret antérieur à REV-197 ;
    l'écriture l'exige (SecretCreate/SecretUpdate)."""
    if value is None:
        return value
    parts = urlsplit(value)
    if (
        parts.scheme != scheme
        or not parts.netloc
        or parts.query
        or parts.fragment
        or ".." in parts.path.split("/")
        or any(c in value for c in "*?[")  # jokers glob : élargiraient le périmètre lié
    ):
        raise ValueError(
            f"bucketUrl must look like '{scheme}://<bucket>[/<prefix>]' "
            "(no query, fragment, wildcard or '..' segment)"
        )
    return value


class S3CredentialsPayload(_SecretPayload):
    """Identifiants d'accès à un bucket S3 (ou compatible S3 — MinIO, etc. via
    `endpointUrl`) pour `reader.connector.blob` (Task 15, Vague 2 §6.1).

    Champs alignés — pas devinés — sur le constructeur réel de
    `dlt.common.configuration.specs.aws_credentials.AwsCredentials`
    (`aws_access_key_id`/`aws_secret_access_key`/`endpoint_url`, vérifié par
    introspection du paquet `dlt` installé, piège CLAUDE.md n°3) : ce module
    construit un `AwsCredentials(...)` directement à partir de ces 3 champs
    et le passe tel quel à `dlt.sources.filesystem.filesystem(credentials=)` —
    c'est CETTE classe, jamais ce payload, qui sait produire les kwargs réels
    de s3fs (`.to_s3fs_credentials()` → `key`/`secret`/`endpoint_url`).

    `bucketUrl` lie le secret à un bucket/préfixe : `params.path` d'un
    `reader.connector.blob` doit en porter le préfixe (REV-197)."""

    kind: Literal["s3_credentials"] = "s3_credentials"
    awsAccessKeyId: NonEmptyStr
    awsSecretAccessKey: NonEmptyStr
    endpointUrl: str | None = None

    bucketUrl: str | None = None  # bucket/préfixe auquel le secret est lié (REV-197)

    @field_validator("bucketUrl")
    @classmethod
    def _bucket_url(cls, v: str | None) -> str | None:
        return _check_bucket_url(v, "s3")


class AzureBlobCredentialsPayload(_SecretPayload):
    """Identifiants d'accès à un compte Azure Blob Storage pour
    `reader.connector.blob` (Task 15, Vague 2 §6.1).

    Champs alignés sur le constructeur réel de
    `dlt.common.configuration.specs.azure_credentials.AzureCredentialsWithoutDefaults`
    (`azure_storage_account_name`/`azure_storage_account_key`, vérifié par
    introspection du paquet `dlt` installé) : ce module construit un
    `AzureCredentialsWithoutDefaults(...)` à partir de ces 2 champs — c'est
    cette classe qui produisait les kwargs adlfs.
    Kind RETIRÉ (DATA-08) : `reader.connector.blob` est restreint à s3:// ; la création est
    refusée (422 `retired_secret_kind`), la classe subsiste pour lire les secrets existants.

    `bucketUrl` lie le secret à un bucket/préfixe : `params.path` d'un
    `reader.connector.blob` doit en porter le préfixe (REV-197)."""

    kind: Literal["azure_blob_credentials"] = "azure_blob_credentials"
    accountName: Annotated[str, Field(pattern=r"^[a-z0-9]{3,24}$")]  # REV-341 : nom de compte Azure
    accountKey: NonEmptyStr

    bucketUrl: str | None = None  # bucket/préfixe auquel le secret est lié (REV-197)

    @field_validator("bucketUrl")
    @classmethod
    def _bucket_url(cls, v: str | None) -> str | None:
        return _check_bucket_url(v, "az")


_GCS_TOKEN_URIS = (
    "https://oauth2.googleapis.com/token",
    "https://accounts.google.com/o/oauth2/token",
)


class GcsCredentialsPayload(_SecretPayload):
    """Compte de service Google Cloud Storage (JSON collé tel quel, tous ses
    champs standard — `type`/`project_id`/`private_key`/`client_email`/...)
    pour `reader.connector.blob` (Task 15, Vague 2 §6.1).

    Ce module ne mappe pas champ à champ : il passe `json.dumps(serviceAccountInfo)`
    à `GcpServiceAccountCredentials.parse_native_representation()` — vérifié
    empiriquement que cette méthode ignore silencieusement les champs du JSON
    non repris par le dataclass (`client_id`, `auth_provider_x509_cert_url`,
    `universe_domain`, etc., piège CLAUDE.md n°3 : pas supposé, testé), donc
    un JSON de compte de service copié-collé tel quel depuis la console GCP
    fonctionne sans filtrage manuel.

    `bucketUrl` lie le secret à un bucket/préfixe : `params.path` d'un
    `reader.connector.blob` doit en porter le préfixe (REV-197)."""

    kind: Literal["gcs_credentials"] = "gcs_credentials"
    serviceAccountInfo: dict[str, Any]

    bucketUrl: str | None = None  # bucket/préfixe auquel le secret est lié (REV-197)

    @field_validator("serviceAccountInfo")
    @classmethod
    def _token_uri(cls, v: dict[str, Any]) -> dict[str, Any]:
        # REV-341 : token_uri est un URL d'egress piloté par l'auteur du secret.
        if v.get("token_uri") not in (None, *_GCS_TOKEN_URIS):
            raise ValueError("serviceAccountInfo.token_uri must be Google's OAuth2 token endpoint")
        return v

    @field_validator("bucketUrl")
    @classmethod
    def _bucket_url(cls, v: str | None) -> str | None:
        return _check_bucket_url(v, "gs")


SecretPayload = Annotated[
    ApiKeyPayload
    | BearerTokenPayload
    | BasicAuthPayload
    | OAuth2ClientCredentialsPayload
    | OAuth2ClientPayload
    | PostgresDsnPayload
    | SmtpCredentialsPayload
    | SnowflakeDsnPayload
    | BigQueryDsnPayload
    | MssqlDsnPayload
    | OracleDsnPayload
    | DatabricksDsnPayload
    | S3CredentialsPayload
    | AzureBlobCredentialsPayload
    | GcsCredentialsPayload
    | MongoDbUriPayload,
    Field(discriminator="kind"),
]

SECRET_PAYLOAD_ADAPTER: TypeAdapter[
    ApiKeyPayload
    | BearerTokenPayload
    | BasicAuthPayload
    | OAuth2ClientCredentialsPayload
    | OAuth2ClientPayload
    | PostgresDsnPayload
    | SmtpCredentialsPayload
    | SnowflakeDsnPayload
    | BigQueryDsnPayload
    | MssqlDsnPayload
    | OracleDsnPayload
    | DatabricksDsnPayload
    | S3CredentialsPayload
    | AzureBlobCredentialsPayload
    | GcsCredentialsPayload
    | MongoDbUriPayload
] = TypeAdapter(SecretPayload)

# DATA-08 (v0.6) : kinds dont plus aucune op ne se sert. Un secret existant reste lisible et
# supprimable (aucune donnée perdue) ; la création est refusée (422 `retired_secret_kind`).
RETIRED_SECRET_KINDS: frozenset[str] = frozenset(
    {
        "oauth2_client",
        "snowflake_dsn",
        "bigquery_dsn",
        "databricks_dsn",
        "azure_blob_credentials",
        "gcs_credentials",
    }
)


def _require_bucket_url(payload: Any) -> Any:
    if payload.kind in _BLOB_KIND_SCHEME and payload.bucketUrl is None:
        raise ValueError(
            "bucketUrl is required for blob secrets "
            f"(e.g. '{_BLOB_KIND_SCHEME[payload.kind]}://my-bucket/prefix')"
        )
    return payload


class SecretCreate(InputModel):
    name: str = Field(min_length=1, max_length=200)
    payload: SecretPayload

    @field_validator("payload")
    @classmethod
    def _bucket_scoped(cls, v: Any) -> Any:
        return _require_bucket_url(v)

    @model_validator(mode="after")
    def _smtp_tls(self) -> "SecretCreate":
        _check_smtp_payload(self.payload)
        return self


class SecretUpdate(InputModel):
    payload: SecretPayload

    @field_validator("payload")
    @classmethod
    def _bucket_scoped(cls, v: Any) -> Any:
        return _require_bucket_url(v)

    @model_validator(mode="after")
    def _smtp_tls(self) -> "SecretUpdate":
        _check_smtp_payload(self.payload)
        return self
