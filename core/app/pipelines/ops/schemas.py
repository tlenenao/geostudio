# SPDX-License-Identifier: Apache-2.0
"""Manifestes de params typés (Pydantic) par op de pipeline : 8 op de
données pures livrées en Phase 1 (SP-15a), + 5 op de transformation
spatiale étage 1, 1 writer (`writer.dataset`) et 3 connecteurs livrés
ensuite. Chaque classe ci-dessous est publiée en JSON Schema par
`app.pipelines.ops.contracts.ops_catalog()` (GET /pipelines/ops) — le
registre par op (kind/moteur/licence/compilateur/catalogue) vit dans ce
module contracts.py, pas ici : ce fichier ne fait plus que fournir les
classes de forme des params, importées par contracts.py pour construire
`OPERATIONS` (chantier OperationContract, docs/superpowers/specs/
2026-09-16-operation-contract-design.md).

filter.expr/derive.expr/aggregate.metrics[*]/h3Aggregate.metrics[*] sont des
chaînes SQL DuckDB bornées, PAS du CEL (correction du design SP-15a §5.1 —
aucun moteur CEL ne tourne côté serveur) : elles ne sont validées
syntaxiquement qu'à l'exécution (app.pipelines.expr_validation), jamais ici
— ce module ne valide que la FORME des params, pas la sémantique des
expressions."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, Field, field_validator, model_validator

from app.pipelines.ops.operation_contract import OutputColumn
from app.pipelines.units import DistanceUnit


class IncrementalSpec(BaseModel):
    """Lecture incrémentale d'un reader connecteur (ARC-K2/F4) : seules les
    lignes dont `cursorField` dépasse STRICTEMENT le curseur du dernier run
    réussi sont conservées. Premier run : tout. Le curseur n'avance qu'après un
    run réussi et se réinitialise par DELETE /pipelines/{id}/reader-state."""

    cursorField: str = Field(..., min_length=1)


class _IncrementalReader(BaseModel):
    incremental: IncrementalSpec | None = None
    # AUD-082 : colonne source portant la géométrie (texte WKT, WKB hexadécimal ou GeoJSON),
    # décodée en `geometry` après lecture ; sans elle la sortie n'a pas de géométrie.
    geometryColumn: str | None = None
    geometryFormat: Literal["wkt", "wkb_hex", "geojson"] = "wkt"
    geometrySrid: int = Field(4326, ge=1)


class ReaderCollectionParams(BaseModel):
    collectionId: str = Field(..., json_schema_extra={"format": "collection-id"})
    # DATA-03 : « lac à jour » — attendre (borné) que le lac contienne tout ce qui a été
    # écrit en base avant le lancement du run ; échec explicite si le délai expire.
    waitForLake: bool = Field(
        False, description="Attendre que le lac ait rattrapé la base avant de lire."
    )
    maxWaitSeconds: int = Field(
        120, ge=1, le=900, description="Attente maximale (secondes) si waitForLake."
    )


class TransformFilterParams(BaseModel):
    expr: str


class TransformSelectParams(BaseModel):
    columns: dict[str, str | None] = Field(default_factory=dict)


class TransformDeriveParams(BaseModel):
    column: str
    expr: str


class TransformAggregateParams(BaseModel):
    groupBy: list[str] = Field(default_factory=list)
    metrics: dict[str, str] = Field(default_factory=dict)


class TransformJoinParams(BaseModel):
    """Jointure attributaire sur `on` (même nom des deux côtés). La sortie garde toutes les
    colonnes de l'entrée principale (dont sa géométrie) puis les colonnes de la seconde
    entrée hors clé et hors géométrie ; une colonne déjà présente à gauche est préfixée par
    `rightPrefix`."""

    withCollectionId: str | None = Field(None, json_schema_extra={"format": "collection-id"})
    on: str
    how: Literal["inner", "left"] = "inner"
    rightPrefix: str = Field("right_", pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,30}$")


class WriterCollectionParams(BaseModel):
    collectionId: str = Field(..., json_schema_extra={"format": "collection-id"})
    mode: Literal["append", "insert", "replace", "upsert", "update", "delete"] = Field(
        default="append",
        description=(
            '"replace" supprime TOUTES les données existantes de la '
            "collection cible avant d'écrire — irréversible, à réserver à "
            'une collection dédiée à ce pipeline. "insert" = "append". "upsert"/"update"/'
            '"delete" rapprochent les lignes de la cible par `keyColumns` ; "delete" ne '
            "supprime que les clés fournies (jamais de vidage implicite)."
        ),
    )
    keyColumns: list[str] = Field(
        default_factory=list,
        max_length=8,
        description="Colonnes-clés métier de la cible (obligatoires pour upsert/update/delete).",
    )
    statusColumn: str | None = Field(
        default=None,
        description=(
            "Colonne produite par transform.detectChanges (inserted/updated/deleted/unchanged) : "
            "upsert écrit inserted/updated et ignore unchanged ; update n'applique que updated ; "
            "delete ne retient que deleted."
        ),
    )
    onInvalid: Literal["fail", "reject"] = Field(
        default="fail",
        description=(
            '"reject" écarte les lignes invalides vers la collection de quarantaine '
            "`<cible>__rejected` au lieu de faire échouer le run."
        ),
    )
    rejectWhenFalse: list[str] = Field(
        default_factory=list,
        description=(
            "Colonnes booléennes (ex. résultats de transform.validateAttributes) : une ligne "
            "à `false` est rejetée (règle = nom de la colonne). Jamais écrites dans la cible."
        ),
    )
    maxRejectRate: float | None = Field(
        None,
        ge=0,
        le=1,
        description=(
            "Seuil de qualité : si la part de lignes rejetées dépasse cette valeur (0 à 1), "
            "le run échoue et rien n'est écrit."
        ),
    )

    @model_validator(mode="after")
    def _keys_for_matching_modes(self) -> "WriterCollectionParams":
        if self.mode in ("upsert", "update", "delete") and not self.keyColumns:
            raise ValueError(f"writer.collection mode '{self.mode}' requires keyColumns")
        return self


class WriterExportParams(BaseModel):
    format: Literal["geojson", "csv"]
    key: str

    @field_validator("key")
    @classmethod
    def _key_is_relative(cls, v: str) -> str:
        # Pas de chemin absolu, de remontée ni de segment vide (j06b-004).
        parts = v.split("/")
        if not v or "\\" in v or any(seg in ("", ".", "..") for seg in parts):
            raise ValueError("key must be a relative path without '..' or empty segments")
        return v


class TransformBufferParams(BaseModel):
    distance: float
    unit: Literal["meters", "native"] = "meters"


# Revue L5 : « epsg:2154 » (accepté avant le resserrement à EPSG) est normalisé, pas refusé.
EpsgCode = Annotated[
    str,
    BeforeValidator(lambda v: v.upper() if isinstance(v, str) else v),
    Field(pattern=r"^EPSG:\d+$"),
]


class TransformReprojectParams(BaseModel):
    targetCrs: EpsgCode


class TransformIntersectionParams(BaseModel):
    withCollectionId: str | None = Field(None, json_schema_extra={"format": "collection-id"})
    how: Literal["inner", "left"] = "inner"
    outputGeometry: Literal["left", "intersection"] = "left"
    # AUD-129 : sort d'une géométrie invalide (nœud papillon) — `repair` (ST_MakeValid, défaut),
    # `skip` (ligne écartée) ou `error` (le run échoue, message explicite).
    invalidGeometry: Literal["repair", "skip", "error"] = "repair"


class TransformCountWithinParams(BaseModel):
    withCollectionId: str | None = Field(None, json_schema_extra={"format": "collection-id"})
    countColumn: OutputColumn = "count"
    predicate: Literal["intersects", "contains"] = "intersects"


class TransformMergeParams(BaseModel):
    """Empile deux flux ligne à ligne (UNION ALL BY NAME) : les colonnes
    communes fusionnent par nom, celles propres à un seul flux sont
    complétées à vide pour l'autre. La seconde entrée vient soit de
    `withCollectionId`, soit d'une connexion secondaire sur le canevas —
    jamais les deux à la fois, jamais ni l'une ni l'autre.

    Design SP-15g §3.2. Comme les 3 op binaires ci-dessus, cette contrainte
    sur la seconde entrée (soit `withCollectionId`, une collection brute,
    soit une arête `role="secondary"`, sortie déjà calculée d'une autre
    branche du pipeline) est vérifiée par app.pipelines.config_validation."""

    withCollectionId: str | None = Field(None, json_schema_extra={"format": "collection-id"})


class TransformH3AggregateParams(BaseModel):
    resolution: int = Field(..., ge=0, le=15)
    metrics: dict[str, str]


class WriterDatasetParams(BaseModel):
    collectionId: str = Field(..., json_schema_extra={"format": "collection-id"})
    datasetId: str | None = None  # pk d'un item BuilderConfig(kind="dataset") existant
    title: str | None = None  # requis si datasetId est None
    mode: Literal["append", "replace"] = Field(
        default="append",
        description=(
            '"replace" supprime TOUTES les données existantes de la '
            "collection cible avant d'écrire — irréversible, à réserver à "
            "une collection dédiée à ce pipeline."
        ),
    )

    @model_validator(mode="after")
    def _require_title_for_new_dataset(self) -> "WriterDatasetParams":
        if self.datasetId is None and not (self.title and self.title.strip()):
            raise ValueError("title is required when datasetId is not provided")
        return self


class ReaderConnectorRestParams(_IncrementalReader):
    """Lecture d'une ressource REST paginée, avec authentification optionnelle
    (clé API, jeton, identifiants, ou OAuth2 client_credentials) et
    pagination configurable. `recordsPath` pointe vers le tableau
    d'enregistrements dans le corps de réponse (ex. "data.items") ; laissé
    vide, le corps de réponse EST directement le tableau.

    Design SP-15f §2. `secretName` référence un secret api_key/bearer_token/
    basic_auth/oauth2_client_credentials (SP-15e) ; None = endpoint public
    non authentifié."""

    baseUrl: str = Field(..., pattern=r"^https?://")
    path: str = ""
    method: Literal["GET", "POST"] = "GET"
    query: dict[str, str] = Field(default_factory=dict)
    headers: dict[str, str] = Field(default_factory=dict)
    recordsPath: str | None = None
    paginator: Literal["none", "page_number", "cursor", "offset"] = "none"
    paginatorConfig: dict[str, Any] = Field(default_factory=dict)
    secretName: str | None = Field(default=None, json_schema_extra={"format": "secret-name"})


class ReaderConnectorPostgresParams(_IncrementalReader):
    """Lecture d'une requête SQL libre (SELECT uniquement) sur un Postgres
    distant, via un secret de connexion dédié. Fonctionne aussi contre un
    cluster Amazon Redshift, mêmes identifiants — attention : le SQL
    Redshift diverge du SQL PostgreSQL sur plusieurs points (types/fonctions
    non supportés), une requête acceptée ici peut malgré tout échouer côté
    Redshift avec une erreur explicite.

    Design SP-15f §2. `secretName` référence toujours un secret postgres_dsn
    (SP-15e) — pas de notion de DSN non authentifié, contrairement à REST.
    `query` n'est validée SELECT-only qu'à l'exécution
    (app.pipelines.connector_runtime), jamais ici (forme seulement) ni à la
    sauvegarde (design §6) — heuristique dialecte DuckDB, cf. limite
    Redshift ci-dessus.

    Compatibilité Redshift (GAP-16, design 2026-09-06 §5.4) : Redshift
    expose le protocole de câblage PostgreSQL (AWS, « Amazon Redshift is
    based on PostgreSQL ») — pointez le DSN d'un secret postgres_dsn vers
    l'endpoint du cluster (port 5439 par défaut) plutôt que vers un Postgres
    ordinaire."""

    secretName: str = Field(..., json_schema_extra={"format": "secret-name"})
    query: str


class ReaderConnectorSnowflakeParams(_IncrementalReader):
    """Lecture d'une requête SQL libre (SELECT uniquement) sur un entrepôt
    Snowflake distant, via un secret de connexion dédié. Attention : la
    plupart des requêtes SnowSQL courantes passent (QUALIFY, accesseur
    semi-structuré `:`, LATERAL FLATTEN, ILIKE, UNION), mais SAMPLE (n)/
    TOP n/MINUS sont rejetées — à reformuler en LIMIT/EXCEPT.

    GAP-16, pendant de ReaderConnectorPostgresParams. `secretName` référence
    toujours un secret snowflake_dsn — pas de notion de DSN non authentifié,
    même contrat que reader.connector.postgres. `query` n'est validée
    SELECT-only qu'à l'exécution (app.pipelines.connector_runtime), jamais
    ici (forme seulement) ni à la sauvegarde (design §6) — même heuristique
    que pour Postgres, avec la même limite documentée en §5.3 (le texte est
    parsé avec le dialecte SQL DuckDB, pas le dialecte SnowSQL réel, d'où la
    liste de constructions rejetées ci-dessus)."""

    secretName: str = Field(..., json_schema_extra={"format": "secret-name"})
    query: str


class ReaderConnectorBigQueryParams(_IncrementalReader):
    """Lecture d'une requête SQL libre (SELECT uniquement) sur Google
    BigQuery, via un secret de connexion dédié (bigquery_dsn).

    Vague 2 §6.1, pendant de ReaderConnectorPostgresParams/
    ReaderConnectorSnowflakeParams. `secretName` référence toujours un
    secret bigquery_dsn — même contrat (pas de notion de DSN non
    authentifié). `query` n'est validée SELECT-only qu'à l'exécution
    (app.pipelines.connector_runtime), jamais ici (forme seulement) ni à la
    sauvegarde (design §6) — même heuristique dialecte DuckDB que
    Postgres/Snowflake : GoogleSQL diverge du SQL standard sur plusieurs
    points (backticks pour les identifiants, fonctions/opérateurs BigQuery
    propriétaires) qu'un texte accepté ici peut malgré tout faire échouer
    côté BigQuery avec une erreur explicite."""

    secretName: str = Field(..., json_schema_extra={"format": "secret-name"})
    query: str


class ReaderConnectorMssqlParams(_IncrementalReader):
    """Lecture d'une requête SQL libre (SELECT uniquement) sur un Microsoft
    SQL Server distant, via un secret de connexion dédié (mssql_dsn).

    Vague 2 §6.1, pendant de ReaderConnectorPostgresParams/
    ReaderConnectorSnowflakeParams/ReaderConnectorBigQueryParams.
    `secretName` référence toujours un secret mssql_dsn — même contrat (pas
    de notion de DSN non authentifié). `query` n'est validée SELECT-only
    qu'à l'exécution (app.pipelines.connector_runtime), jamais ici (forme
    seulement) ni à la sauvegarde (design §6) — même heuristique dialecte
    DuckDB que Postgres/Snowflake/BigQuery, avec une limite documentée dans
    l'autre sens que Snowflake : `TOP n` n'est pas reconnu par le parseur
    DuckDB et est donc rejeté ici bien que valide sur un vrai SQL Server ;
    un identifiant entre crochets `[col]` (T-SQL) passe si sans espace
    (`[id]` accepté, `[my column]` rejeté) ; à l'inverse `LIMIT n` est
    accepté ici mais n'est pas du T-SQL valide et peut échouer côté serveur
    (cf. MssqlDsnPayload)."""

    secretName: str = Field(..., json_schema_extra={"format": "secret-name"})
    query: str


class ReaderConnectorOracleParams(_IncrementalReader):
    """Lecture d'une requête SQL libre (SELECT uniquement) sur une base
    Oracle Database distante, via un secret de connexion dédié (oracle_dsn).

    Vague 2 §6.1, pendant de ReaderConnectorPostgresParams/
    ReaderConnectorSnowflakeParams/ReaderConnectorBigQueryParams/
    ReaderConnectorMssqlParams. `secretName` référence toujours un secret
    oracle_dsn — même contrat (pas de notion de DSN non authentifié).
    `query` n'est validée SELECT-only qu'à l'exécution
    (app.pipelines.connector_runtime), jamais ici (forme seulement) ni à la
    sauvegarde (design §6) — même heuristique dialecte DuckDB que
    Postgres/Snowflake/BigQuery/MSSQL : le SQL Oracle (PL/SQL) diverge du SQL
    standard sur plusieurs points (`ROWNUM`, séquences `NEXTVAL`, jointure
    `(+)`) qu'un texte accepté ici peut malgré tout faire échouer côté Oracle
    avec une erreur explicite."""

    secretName: str = Field(..., json_schema_extra={"format": "secret-name"})
    query: str


class ReaderConnectorDatabricksParams(_IncrementalReader):
    """Lecture d'une requête SQL libre (SELECT uniquement) sur un entrepôt
    Databricks SQL, via un secret de connexion dédié (databricks_dsn) — REV-110,
    pendant de ReaderConnectorSnowflakeParams/ReaderConnectorOracleParams.
    `query` n'est validée SELECT-only qu'à l'exécution, avec le dialecte DuckDB :
    le Spark SQL de Databricks diverge (backticks, `LATERAL VIEW`…) et une
    requête acceptée ici peut échouer côté serveur avec une erreur explicite."""

    secretName: str = Field(..., json_schema_extra={"format": "secret-name"})
    query: str


class ReaderConnectorBlobParams(_IncrementalReader):
    """Lecture d'un fichier tabulaire unique (CSV/JSONL/Parquet) depuis un
    objet de stockage cloud (S3, Azure Blob, GCS), résolu par un secret de
    connexion lié à un bucket (champ `bucketUrl` du secret, REV-197) — jamais
    un upload ni une URL arbitraire : `path` doit être sous ce `bucketUrl`,
    sinon `ConnectorRuntimeError` à l'exécution (Task 15, Vague 2 §6.1). Diffère des autres
    `reader.connector.*` : pas de requête SQL, la source dlt `filesystem`
    (fsspec) fournie par le paquet `dlt` de base.

    Le fournisseur est résolu depuis le préfixe de `path` (`s3://`, `az://`,
    `gs://`) : `secretName` doit référencer un secret du kind correspondant
    (`s3_credentials`/`azure_blob_credentials`/`gcs_credentials`), sinon
    `materialize_blob_connector` rejette avant toute extraction.
    Un secret créé avant REV-197 (sans `bucketUrl`) reste lisible mais
    l'exécution échoue avec un message demandant de le renseigner.

    `path` doit désigner un objet UNIQUE et complet (ex.
    `s3://bucket/prefix/data.csv`), jamais un répertoire ni un motif — vérifié
    empiriquement (piège CLAUDE.md n°3) que la source `filesystem` de dlt
    n'accepte PAS un `bucket_url` pointant directement sur un fichier
    (aucune ligne extraite, silencieusement) : ce module découpe `path` en un
    `bucket_url` racine (schéma + bucket) et un `file_glob` (le reste du
    chemin, utilisé comme motif littéral) — vérifié que dlt sait alors
    sélectionner exactement ce seul fichier, y compris sous plusieurs niveaux
    de préfixe. Si le nom de fichier contient lui-même un métacaractère glob
    (`*`/`?`/`[]`, rare mais légal dans une clé S3), d'autres objets voisins
    pourraient être sélectionnés — cas non intercepté explicitement ici.

    `format="json"` n'existe volontairement pas : la source `filesystem` de
    dlt n'expose que `read_csv`/`read_jsonl`/`read_parquet` (pas de
    `read_json` générique pour un tableau JSON — vérifié par introspection
    du module réel `dlt.sources.filesystem`, piège CLAUDE.md n°3) ; `"jsonl"`
    désigne donc explicitement du JSON Lines (un objet JSON par ligne), pas
    un tableau JSON arbitraire."""

    secretName: str = Field(..., json_schema_extra={"format": "secret-name"})
    path: str
    format: Literal["csv", "jsonl", "parquet"]


class TransformScaleGeometryParams(BaseModel):
    """Mise à l'échelle de la géométrie autour de l'origine (0, 0) — PAS
    autour du centre de la géométrie (vérifié empiriquement contre DuckDB
    spatial réel)."""

    xs: float
    ys: float


class TransformSwapCoordinatesParams(BaseModel):
    """Permute X et Y de la géométrie (ex. données saisies en latitude/longitude
    au lieu de longitude/latitude)."""


class TransformTranslateGeometryParams(BaseModel):
    """Translation de la géométrie.

    Géométrie 3D (avec Z) refusée : ST_Translate de l'extension spatiale
    DuckDB corrompt les coordonnées d'une géométrie avec Z (vérifié
    empiriquement, design vague 1 transformers DuckDB §0)."""

    dx: float
    dy: float


class TransformRotateGeometryParams(BaseModel):
    """Rotation de la géométrie autour de son propre centroïde.

    PAS autour de l'origine (0, 0) : ST_Rotate de DuckDB tourne nativement
    autour de l'origine, ce nœud recentre avant/après. Géométrie 3D refusée,
    même limite que transform.translateGeometry (ce nœud compose
    ST_Translate en interne, design vague 1 transformers DuckDB §0)."""

    radians: float


class TransformCreateGeometryParams(BaseModel):
    """Remplace la géométrie de chaque ligne par une géométrie WKT littérale
    (ex. "POINT(2.35 48.85)"). Utile pour créer une géométrie constante ou
    tester un pipeline sans source spatiale réelle."""

    wkt: str


class TransformRoundCoordinatesParams(BaseModel):
    """Réduit la précision des coordonnées de la géométrie à une taille de
    grille donnée (ex. gridSize=1 = grille de 1 m au sol ; `unit: "native"`
    pour l'ancien sens, gridSize=0.0001 ≈ 11 m en EPSG:4326).

    PAS un nombre de décimales : une taille de grille (en mètres au sol par
    défaut, unit='native' = unité du CRS). La grille est conservatrice : aux
    hautes latitudes elle est plus fine que demandée en est-ouest (≈ 2× à 60°N)."""

    gridSize: float = Field(..., gt=0)
    unit: DistanceUnit = Field(
        "meters",
        description="meters = mètres au sol (défaut) ; native = unité du CRS d'entrée.",
    )


class TransformConcatCoordinatesParams(BaseModel):
    """Construit la géométrie (un point) à partir de deux colonnes attribut
    X/Y existantes — remplace la géométrie courante."""

    xColumn: str
    yColumn: str


class TransformExtractCoordinatesParams(BaseModel):
    """X et Y de la géométrie → deux colonnes attribut séparées."""

    xColumn: str = "x"
    yColumn: str = "y"


class TransformExtractElevationParams(BaseModel):
    """Composante Z de la géométrie → colonne attribut (NULL si la géométrie
    n'a pas de Z)."""

    column: str = "elevation"


class TransformExtractDimensionParams(BaseModel):
    """Dimension de COORDONNÉES de la géométrie (2 ou 3 selon la présence
    d'un Z) → colonne attribut.

    Distinct de la dimension topologique (point/ligne/polygone) : ST_Dimension
    de DuckDB retourne cette dernière (0/1/2), pas ce que ce nœud expose
    (vérifié empiriquement, design vague 1 transformers DuckDB §0)."""

    column: str = "dimension"


class TransformCountVerticesParams(BaseModel):
    """Nombre de sommets de la géométrie → colonne attribut."""

    column: str = "vertexCount"


class TransformExtractSridParams(BaseModel):
    """SRID (code EPSG) du système de coordonnées courant du pipeline →
    colonne attribut constante.

    Le SRID est un état porté par le runtime du pipeline, pas un attribut de
    la géométrie elle-même : DuckDB spatial ne stocke aucun SRID sur le type
    GEOMETRY (vérifié empiriquement, design vague 1 transformers DuckDB
    §0)."""

    column: str = "srid"


class TransformSetSridParams(BaseModel):
    """Réassigne le SRID du pipeline SANS reprojeter les coordonnées — à
    utiliser quand les coordonnées sont correctes mais le SRID détecté à la
    lecture est faux.

    Pour reprojeter réellement les coordonnées, utiliser transform.reproject.
    Le retrait de SRID (CoordinateSystemRemover de la matrice FME) est couvert
    par transform.removeSrid (SRID 0 = inconnu) ; setSrid réassigne aussi un
    SRID réel à une entrée sans SRID."""

    targetSrid: int = Field(..., gt=0)


class TransformReprojectAttributeParams(BaseModel):
    """Reprojette une paire de coordonnées portée par DEUX COLONNES ATTRIBUT
    (pas la géométrie de la feature) — distinct de transform.reproject qui
    reprojette la géométrie. Écrase xColumn/yColumn en place."""

    xColumn: str
    yColumn: str
    sourceCrs: str = Field(..., pattern=r"^[A-Za-z]+:\d+$")
    targetCrs: EpsgCode


class TransformFormatCoordinatesParams(BaseModel):
    """Formate une colonne attribut numérique (coordonnée en degrés
    décimaux) : soit arrondie à une précision donnée (reste numérique), soit
    convertie en texte degrés/minutes/secondes (DMS, sans indicateur
    d'hémisphère — à concaténer séparément si besoin)."""

    sourceColumn: str
    targetColumn: str
    format: Literal["decimalDegrees", "dms"] = "decimalDegrees"
    precision: int = Field(4, ge=0, le=10)


class TransformBulkRemoveAttributesParams(BaseModel):
    """Supprime toutes les colonnes dont le nom correspond à un motif regex."""

    pattern: str


class TransformBulkRenameAttributesParams(BaseModel):
    """Renomme en masse les colonnes correspondant à un motif regex, par gabarit de
    remplacement avec rétro-référence (ex. pattern="foo_(.*)", replacement="\\1_bar")."""

    pattern: str
    replacement: str


class TransformScanSchemaParams(BaseModel):
    """Retourne une ligne par colonne de l'entrée (column_name, column_type) — méta-introspection
    du schéma, sans transformation ligne à ligne."""


class ReaderFileParams(BaseModel):
    """reader.file (design desktop-etl §3) : chemin local absolu, lu via
    ST_Read() (DuckDB spatial/GDAL) — jamais une collection. srid optionnel :
    si absent, détecté depuis le CRS du fichier (st_crs()), repli sur 4326
    si le fichier n'en porte aucun (même repli que table_info.srid or 4326
    pour reader.collection)."""

    path: str
    srid: int | None = None


class WriterFileParams(BaseModel):
    """writer.file (design desktop-etl §3) : chemin local absolu, écrit via
    COPY ... FORMAT GDAL DRIVER <driver> — n'importe quel driver vectoriel
    GDAL (GPKG par défaut, vérifié empiriquement ; GeoJSON aussi vérifié).
    Les drivers non vectoriels (ex. CSV) échouent à l'écriture d'une colonne
    géométrie — pas garanti par ce schéma, mais par COPY lui-même à
    l'exécution."""

    path: str
    driver: str = "GPKG"


class TransformExplodeListParams(BaseModel):
    """Explose une colonne LIST en plusieurs lignes (une par élément), autres colonnes
    dupliquées."""

    column: str


class TransformExplodeGeometryParams(BaseModel):
    """Explose une géométrie multi-partie (MULTIPOINT/MULTILINESTRING/MULTIPOLYGON/
    GEOMETRYCOLLECTION) en une ligne par sous-géométrie simple. Sans effet sur une géométrie
    déjà simple (le nombre de lignes ne change pas)."""


class TransformExposeAttributesParams(BaseModel):
    """Expose les champs d'une colonne STRUCT (ou LIST-de-STRUCT) source comme colonnes
    top-level, sans connaître leurs noms à l'avance."""

    column: str


class SortKey(BaseModel):
    """Une clé de tri : colonne et direction."""

    column: str
    direction: Literal["asc", "desc"] = "asc"


class TransformSortParams(BaseModel):
    """Trie les lignes par une liste de colonnes et/ou par proximité spatiale (courbe de
    Hilbert sur la géométrie). L'ordre est transmis en aval par les filtres, calculs
    d'attributs et transformations géométriques 1→1, jusqu'aux writers et à l'échantillonnage
    (premières lignes, une sur N) ; les ex-aequo sont départagés de façon stable (DATA-02).
    L'ordre de Hilbert reste celui de la géométrie au moment du tri, même après une
    transformation qui la réécrit (reprojection, tampon…)."""

    by: list[SortKey] = Field(default_factory=list)
    bySpatialHilbert: bool = False

    @model_validator(mode="after")
    def _at_least_one_sort_key(self) -> "TransformSortParams":
        if not self.by and not self.bySpatialHilbert:
            raise ValueError(
                "transform.sort requires at least one sort key (by or bySpatialHilbert)"
            )
        return self


class TransformValidateAttributesParams(BaseModel):
    """Valide des attributs explicites et écrit un booléen par vérification demandée.
    `nonNull` : toutes les colonnes non NULL. `notBlank` : non NULL et non vides après
    suppression des espaces. `unique` : la combinaison est unique ; NULL si une partie de la
    clé est NULL (indéterminé, jamais « unique »)."""

    nonNullColumns: list[str] = Field(default_factory=list)
    nonNullResultColumn: OutputColumn | None = None
    notBlankColumns: list[str] = Field(default_factory=list)
    notBlankResultColumn: OutputColumn | None = None
    uniqueColumns: list[str] = Field(default_factory=list)
    uniqueResultColumn: OutputColumn | None = None

    @model_validator(mode="after")
    def _at_least_one_check(self) -> "TransformValidateAttributesParams":
        pairs = [
            (self.nonNullColumns, self.nonNullResultColumn),
            (self.notBlankColumns, self.notBlankResultColumn),
            (self.uniqueColumns, self.uniqueResultColumn),
        ]
        if not any(cols and res is not None for cols, res in pairs):
            raise ValueError(
                "transform.validateAttributes requires at least one check (colonnes + colonne "
                "de résultat)"
            )
        return self


class TransformDetectChangesParams(BaseModel):
    """Compare l'entrée principale (« avant ») à la seconde (« après ») sur `keyColumns`.
    Statuts : inserted/deleted/updated/unchanged, et `invalid` pour une ligne dont une partie
    de la clé est NULL (jamais rapprochable ; writer.collection la rejette en quarantaine).
    Une clé dupliquée d'un côté fait échouer le nœud."""

    withCollectionId: str | None = Field(None, json_schema_extra={"format": "collection-id"})
    keyColumns: list[str] = Field(..., min_length=1)
    statusColumn: OutputColumn


class TransformMergeChildrenParams(BaseModel):
    """Rattache à chaque ligne principale (parent) la liste des lignes correspondantes de
    l'entrée secondaire (enfants), regroupées en une colonne LIST de STRUCT — schéma des
    enfants résolu à l'exécution. `parentOn`/`childOn` peuvent désigner des colonnes de noms
    différents (ex. `id` côté parent, `parentId` côté enfant) : contrairement à
    `transform.join` (clé `on`, qui impose un nom identique des deux côtés), cette
    jointure s'écrit `t.col = o.col` et n'a pas cette contrainte. Un parent sans enfant
    correspondant reçoit une liste vide (`[]`), jamais `[{...: NULL}]`."""

    withCollectionId: str | None = Field(None, json_schema_extra={"format": "collection-id"})
    parentOn: str
    childOn: str
    childrenColumn: str


class TransformMapSchemaParams(BaseModel):
    """Reprojette le schéma de l'entrée sur une liste de colonnes cible statique, dans
    l'ordre : correspondance par nom de colonne identique, colonne cible absente de la
    source → NULL, colonne source hors de la liste cible → éliminée."""

    targetColumns: list[str]


class TransformCentroidParams(BaseModel):
    """Remplace la géométrie par son centre de gravité (barycentre)."""


class TransformConvexHullParams(BaseModel):
    """Remplace la géométrie par son enveloppe convexe."""


class TransformSimplifyParams(BaseModel):
    """Réduit le nombre de sommets de la géométrie selon une tolérance spatiale.
    preserveTopology=True (défaut) évite l'auto-intersection de polygones simplifiés.
    En mètres, le repère aeqd local a une erreur d'échelle ~0,4 % pour les très grandes
    géométries (> 1000 km)."""

    tolerance: float = Field(ge=0, allow_inf_nan=False)
    unit: DistanceUnit = Field(
        "meters",
        description="meters = mètres au sol (défaut) ; native = unité du CRS d'entrée.",
    )
    preserveTopology: bool = True


class TransformBoundingGeometryParams(BaseModel):
    """Remplace la géométrie par sa boîte englobante : rectangle aligné aux axes
    ("envelope") ou rectangle orienté minimal ("orientedRectangle")."""

    mode: Literal["envelope", "orientedRectangle"] = "envelope"


class TransformSnapToLayerParams(BaseModel):
    """Ajuste (« snap ») la géométrie sur l'union des géométries de l'entrée secondaire
    dans une tolérance donnée (mètres au sol par défaut). L'entrée secondaire est réduite à
    une seule géométrie (`ST_Union_Agg`) : le nombre de lignes de sortie égale celui de
    l'entrée. Une entrée secondaire vide laisse les géométries inchangées."""

    withCollectionId: str | None = Field(None, json_schema_extra={"format": "collection-id"})
    tolerance: float = Field(gt=0, allow_inf_nan=False)
    unit: DistanceUnit = Field(
        "meters",
        description="meters = mètres au sol (défaut) ; native = unité du CRS d'entrée.",
    )


class TransformResolveOverlapsParams(BaseModel):
    """Décompose un ensemble de géométries qui se chevauchent en features géométriques
    disjointes (parties non chevauchantes + parties communes). Géométrie uniquement —
    n'associe pas les attributs des features d'origine à chaque morceau de sortie."""


class TransformTriangulateParams(BaseModel):
    """Triangulation de Delaunay de la géométrie (points) en entrée — une ligne de sortie par
    triangle. Calculée en process via Shapely (BSD-3-Clause), pas en SQL.

    `groupBy` (liste de colonnes) triangule chaque groupe séparément, sans pontage entre
    groupes ; vide = un seul nuage global."""

    groupBy: list[str] = Field(default_factory=list)


class TransformDensifyParams(BaseModel):
    """Ajoute des sommets le long de chaque segment de la géométrie pour qu'aucun ne dépasse
    la longueur donnée (mètres au sol par défaut). Calculé en process via Shapely. Une géométrie
    déjà assez fine est rendue à l'identique ; sur une géométrie densifiée, les sommets
    d'origine peuvent bouger d'environ 1e-14° (aller-retour de projection)."""

    maxSegmentLength: float
    unit: DistanceUnit = Field(
        "meters",
        description="meters = mètres au sol (défaut) ; native = unité du CRS d'entrée.",
    )


class TransformMinimumBoundingCircleParams(BaseModel):
    """Remplace la géométrie par le plus petit cercle qui la contient entièrement. Calculé
    en process via Shapely (agrège toutes les lignes de l'entrée en un seul cercle).

    `groupBy` (liste de colonnes) produit un cercle par groupe, les colonnes de groupe étant
    conservées ; vide = un seul cercle global."""

    groupBy: list[str] = Field(default_factory=list)


class MultipartField(BaseModel):
    """Champ d'un corps `multipart/form-data`. `valueExpr` est une expression SQL DuckDB bornée ;
    avec `isFile=True`, sa valeur (BLOB ou texte) est envoyée comme fichier."""

    name: str
    valueExpr: str
    isFile: bool = False
    filename: str | None = None
    contentType: str | None = None


class TransformHttpCallParams(BaseModel):
    """Appelle un service HTTP une fois par ligne d'entrée et ajoute la réponse en colonnes
    (corps, code HTTP, statut, erreur). L'URL, les en-têtes et le corps sont des expressions SQL
    évaluées sur chaque ligne ; l'authentification vient d'un secret (clé API, jeton, identifiants,
    OAuth2) dont l'URL de base doit couvrir chaque URL appelée. Réessaie sur délai dépassé/5xx/429
    (en respectant `Retry-After`), borne la concurrence et le débit ; un échec est consigné sur sa
    ligne sans interrompre l'exécution. Avec une pagination, toutes les pages sont agrégées en un
    tableau JSON dans la colonne de réponse. En aperçu, seuls des GET sont exécutés."""

    urlExpr: str
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"] = "GET"
    headersExpr: str | None = None
    bodyType: Literal["none", "json", "form", "raw", "multipart"] = "none"
    bodyExpr: str | None = None
    multipartFields: list[MultipartField] = Field(default_factory=list)
    secretName: str | None = Field(default=None, json_schema_extra={"format": "secret-name"})
    paginator: Literal["none", "page_number", "offset", "cursor"] = "none"
    paginatorConfig: dict[str, Any] = Field(default_factory=dict)
    recordsPath: str | None = None
    maxConcurrency: int = Field(default=1, ge=1, le=16)
    requestsPerSecond: float | None = Field(default=None, gt=0)
    maxRetries: int = Field(default=3, ge=0, le=10)
    initialBackoffSeconds: float = Field(default=1.0, ge=0, le=60)
    timeoutSeconds: float = Field(default=30.0, gt=0, le=120)
    responseColumn: str = "responseBody"
    statusCodeColumn: str = "httpStatusCode"
    statusColumn: str = "httpStatus"
    errorColumn: str = "httpError"

    @model_validator(mode="after")
    def _check(self) -> "TransformHttpCallParams":
        if self.bodyType in {"json", "form", "raw"} and not self.bodyExpr:
            raise ValueError(f"bodyExpr est requis pour bodyType={self.bodyType!r}")
        if self.bodyType == "multipart" and not self.multipartFields:
            raise ValueError("multipartFields est requis pour bodyType='multipart'")
        outs = [self.responseColumn, self.statusCodeColumn, self.statusColumn, self.errorColumn]
        if len(set(outs)) != 4:
            raise ValueError("les 4 colonnes de sortie doivent être distinctes")
        if self.paginator != "none":
            if self.method not in {"GET", "POST"}:
                raise ValueError("une pagination exige la méthode GET ou POST")
            if self.bodyType == "multipart":
                raise ValueError("une pagination est incompatible avec bodyType='multipart'")
        return self
