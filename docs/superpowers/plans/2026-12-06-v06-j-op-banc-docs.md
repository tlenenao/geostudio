# v0.6 couloir BENCH (J) : op de pipeline sans zone grise, banc agentique, docs 1.0

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal :** sortir la 1.0-rc avec **0 op de pipeline `experimental`** (16 graduées par un vrai service
conteneurisé en CI, 16 supprimées) et une palette « Essentiels » ; un **banc agentique** de 40 tâches
de bout en bout sur le serveur MCP, rejouable hors ligne à 100 % et mesurable sur 2 fournisseurs dont
un modèle servi par **vLLM** ; une **documentation 1.0** (références générées, site versionné FR/EN,
README, démarrage et déploiement en anglais, GOVERNANCE + DCO, politique de support, `make test` et
devcontainer).

**Architecture :** (1) Chaque famille d'op graduée a un fichier `core/tests/realservice/test_real_<famille>.py`
qui saute sans `CORE_TEST_<SERVICE>_URL` et échoue sous `CORE_REQUIRE_REAL_SERVICES=1` (même patron que
`CORE_REQUIRE_DB`/`CORE_REQUIRE_S3`). Un seul script `scripts/ci/real-services.sh up|down <famille>`
démarre les conteneurs (aussi en local pour les familles légères), un seul workflow
`connectors-real.yml` les joue en matrice. Une op ne quitte `EXPERIMENTAL_OPS` qu'avec sa famille verte
en CI ; sinon elle est supprimée. (2) Le banc (`core/scripts/agentic_bench.py`) monte l'application en
processus (`app.router.lifespan_context` + `httpx.ASGITransport`), parle au vrai serveur MCP par
`McpLoopbackSession`, et vérifie l'état de la base après chaque tâche ; un fournisseur scripté rejoue la
trajectoire de référence (porte CI à 100 %), `OpenAICompatibleLLMProvider` sert les deux fournisseurs
réels. (3) Les références (variables, op, CEL, MCP) sont générées depuis le code et testées contre le
fichier commité ; le site MkDocs (Material + `mkdocs-static-i18n` + `mike`) est construit en `--strict`
sur PR et publié par version sur tag.

**Tech Stack :** Python 3.12, FastAPI, MCP (FastMCP), DuckDB, httpx, pytest, Docker (conteneurs de CI :
Valhalla, Nominatim, SQL Server, Oracle Free, MongoDB, RabbitMQ, Mailpit, Pure-FTPd, GeoServer, MinIO),
React/TypeScript (Vitest, Playwright), GitHub Actions (actionlint), MkDocs Material, mike, vLLM (API
compatible OpenAI).

**Rapports sources :** `docs/revue/analyse-v1.0/03-donnees-etl-analytics.md` (DATA-07, DATA-08, § 4 P6,
§ 5), `07-geo-standards-ia-sdk.md` (GEO-13), `08-qualite-docs-communaute.md` (QDC-10 à QDC-15, § 4 P5/P6),
`docs/revue/2026-10-16-ops-experimentales.md`. Feuille de route `docs/vision/2026-12-06-feuille-de-route-v1.0.md`
§ 2 portes V2/V12, § 3 v0.6 (lignes « Catalogue d'op », « Banc agentique », « Docs 1.0 »), § 5, § 6 (D2, D7,
D7b, D11, D12).

## Global Constraints

- Prose, messages utilisateur et docs : **français** ; code et identifiants : anglais. Les fichiers
  communautaires racine existants (CONTRIBUTING, SECURITY, CHANGELOG) restent en anglais ; GOVERNANCE et
  SUPPORT sont **bilingues FR puis EN** dans le même fichier.
- **D2** : README, démarrage et déploiement en FR **et** EN ; tout le reste FR seul (le site retombe sur le
  FR quand une page EN manque).
- **D7/D7b** : le copilote fait partie de la promesse, le fournisseur est demandé à l'installation ; le
  2e fournisseur est **vLLM** (API compatible OpenAI, `CORE_LLM_PROVIDER=openai`). Aucun nouveau « kind »
  de fournisseur.
- **D11** : aucun engagement de support ni de rétroportage. **D12** : PR humaines acceptées avec **DCO**
  (`Signed-off-by:`), processus agent documenté publiquement.
- Porte DATA P6 : `EXPERIMENTAL_OPS == frozenset()` à la sortie du couloir. Le mécanisme (flag
  `CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED`, champs `experimental`/`experimentalOpsEnabled`) **reste** :
  le retirer casserait un contrat que le couloir H gèle ; l'ADR de stabilité (couloir H) le déclare
  hors contrat.
- Migrations réservées **0290-0299** : **aucune n'est nécessaire** (aucun modèle modifié ; les kinds de
  secret retirés restent lisibles). Ne pas en créer.
- Base de test du couloir : `gs_v1_bench`. Variable de commodité : `SCRATCH=/home/lenen/.cache/claude-tmp/claude-1000/s/870536369923/scratchpad`.
  Commande cœur type :
  `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_bench uv run pytest tests/<fichier>.py -q --basetemp=$SCRATCH/pt-bench`
- Shell : `cd shell && npx vitest run src/<chemin>.test.tsx` ; E2E ciblé : `cd shell && npx playwright test e2e/<spec>.spec.ts --project=chromium`.
- Aucune tâche ne lance `docker compose up`, un build d'image ni une suite complète. Exception
  bornée : `scripts/ci/real-services.sh up <famille>` est autorisé **en local** pour les familles
  légères `nosql-mq` et `mail-ftp` (< 600 Mo) ; les familles `geo`, `sql`, `ogc` ne tournent qu'en CI.
  Un workflow se vérifie par `actionlint` + `bash -n`/`shellcheck` du script.
- Aucune route ni aucun modèle d'API modifié : régénérer l'OpenAPI et vérifier que le **diff est vide**
  (tâches 2, 10, 11). Aucune surface nouvelle (REST, MCP, route shell) : pas de ligne d'inventaire.
- Variable d'environnement nouvelle (une seule, tâche 11 : `CORE_LLM_ALLOW_PRIVATE_ENDPOINT`) →
  champ de `Settings` (`core/app/settings.py`, posé par v0.3-B), `.env.example`, `environment:` du
  service `core` dans `docker-compose.yml`, Helm, règle de `core/tests/test_deployability.py` si elle ne
  la couvre pas déjà automatiquement.
- **Fichiers partagés touchés** (petites insertions localisées) : `docker-compose.yml` (1 ligne, T11),
  `.env.example` (T11), `deploy/helm/geostudio/values.yaml` (T11), `scripts/install.sh` (fonction
  `prompt_llm_provider` seule, T11), `.github/workflows/ci.yml` (job `core-s3-real` seul, T5),
  `CHANGELOG.md` (T20), `docs/revue/2026-09-04-backlog.md` (T20), `docs/revue/2026-09-04-analyse-gaps.md`
  (GAP-16, T2), `core/pyproject.toml` (marqueur, extras, T2/T3), `core/uv.lock` (T2),
  `shell/src/api/types.ts` (champ `essential`, T10), `README.md` et `CONTRIBUTING.md` (T17-T19).
  `core/app/main.py`, `shell/src/api/itemClient.ts` et l'inventaire ne sont **pas** touchés.
- Commits conventionnels en français, `git add` ciblé, message terminé par
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Le catalogue mesuré (2026-12-06, `OPERATIONS` sur `dev` @ `4614083c`)

`len(OPERATIONS) == 155`, `len(EXPERIMENTAL_OPS) == 32`. Après ce couloir : **139 op brutes, 0 expérimentale**.

| Sort | Op (32) | Service de CI / raison |
|---|---|---|
| **Graduées (16)** | `transform.geocode` | Nominatim (`mediagis/nominatim`, extrait Monaco), fournisseur `nominatim` d'`app.geocoding` |
| | `transform.route`, `transform.isochrone` | Valhalla (`ghcr.io/gis-ops/docker-valhalla`, extrait Monaco) |
| | `reader.connector.blob` (restreint à `s3://`) | MinIO construit depuis les sources (job `core-s3-real` existant) |
| | `reader.connector.mssql`, `reader.connector.oracle` | SQL Server 2022, Oracle Database Free 23 |
| | `reader.mongodb`, `writer.rabbitmq` | MongoDB 8, RabbitMQ 4 (TLS) |
| | `writer.email`, `reader.ftp`, `writer.ftp` | Mailpit (STARTTLS), Pure-FTPd (FTPS explicite) |
| | `reader.wms`, `reader.wcs`, `reader.wfs`, `transform.imageFetch`, `transform.webMapTiler` | GeoServer (données de démonstration) + MinIO |
| **Supprimées (16)** | `writer.trello`, `writer.sns`, `writer.kinesis`, `reader.kinesis`, `writer.servicebus`, `writer.azurequeue`, `reader.azurequeue`, `reader.cloudfile`, `transform.mcpCall`, `reader.arcgisonline`, `reader.connector.googlesheets` | liste « sans rejeu possible » de DATA § 5 (compte SaaS payant) |
| | `writer.slack` | API Slack : compte requis ; remplacement documenté par `transform.httpCall` (webhook entrant) |
| | `reader.ckan` | CKAN exige Solr + Redis + Postgres en CI ; la fédération CKAN reste couverte par le connecteur de moissonnage (`app.harvest`) |
| | `reader.connector.snowflake`, `reader.connector.bigquery`, `reader.connector.databricks` | DATA § 5 : « à garder seulement si un client fournit un compte » ; aucun compte de rejeu |

Écart à la feuille de route (« ≈ 16 graduées, ≈ 12 supprimées ») : 16/16, car `writer.slack`, `reader.ckan`
et les 3 entrepôts n'entrent dans aucune des deux listes de DATA § 5 et n'ont pas de rejeu en CI.
Décision confirmée par Tanguy le 2026-12-06 (section « Écarts ») ; le plan les supprime par défaut (règle § 5 :
« graduer par conteneur de CI, sinon supprimer »).

## Carte des fichiers

| Fichier | Responsabilité | Tâches |
|---|---|---|
| `core/app/pipelines/ops/contracts.py` | `EXPERIMENTAL_OPS` vidé, `REMOVED_OPS` + refus, `ESSENTIAL_OPS`, `OPTIONAL_DRIVERS` | 1, 2, 4-10 |
| `core/app/pipelines/ops/{messaging,cloudfiles,dbio}.py`, `connector_runtime.py`, `registries.py`, `runtime.py` | retrait du code des op supprimées | 1, 2 |
| `core/app/secrets/schemas.py`, `core/app/secrets/routes.py` | `RETIRED_SECRET_KINDS` refusés à la création | 1, 2 |
| `core/tests/realservice/` (nouveau paquet) | tests contre services réels, fixtures communes | 3-9 |
| `scripts/ci/real-services.sh`, `.github/workflows/connectors-real.yml` (nouveaux) | conteneurs de CI par famille | 3-9 |
| `shell/src/builder/pipeline/PipelinePalette.tsx` | section « Essentiels » + bascule | 10 |
| `core/app/egress_guard.py`, `core/app/copilot/{egress,llm_provider}.py` | point d'accès LLM privé opt-in, clé facultative | 11 |
| `core/scripts/agentic_bench.py`, `core/scripts/agentic_checks.py`, `core/evals/agentic/` (nouveaux) | banc agentique | 12-14 |
| `.github/workflows/agentic-bench.yml` (nouveau) | mesure live 2 fournisseurs | 14 |
| `core/scripts/gen_reference_docs.py`, `docs/reference/` (nouveaux) | références générées | 15 |
| `mkdocs.yml`, `docs/index{,.en}.md`, `scripts/docs/build.sh`, `.github/workflows/docs.yml` (nouveaux) | site versionné | 16 |
| `README.en.md`, `docs/guides/{demarrage,deploiement}.en.md`, `docs/guides/montee-de-version{,.en}.md` (nouveaux) | docs EN (D2) | 17 |
| `GOVERNANCE.md`, `SUPPORT.md`, `docs/PROCESSUS.md`, `.github/CODEOWNERS`, `scripts/ci/check-dco.sh`, `.github/workflows/dco.yml` (nouveaux) | gouvernance, D11, D12 | 18 |
| `Makefile`, `scripts/dev/test-changed.sh`, `.devcontainer/devcontainer.json`, `.github/workflows/contributor-cold-start.yml` (nouveaux) | contributeur en 30 min | 19 |

## Dépendances vers d'autres couloirs

- **v0.3-B (CORE)** : `core/app/settings.py` (`Settings`, `get_settings`, `env_names`), fixture `core_db`,
  catalogue d'erreurs (`ErrorCode`, `ApiError`, `ErrorCode.EXPERIMENTAL_OP_DISABLED`), extras
  `connectors`/`export` et `OPTIONAL_DRIVERS` (T15 de v0.3-B), renommage `dbio2→mongodb`,
  `readers2→gdal_readers`, `raster2→raster_processing` (T16 de v0.3-B). **Ce plan suppose ces
  livraisons fusionnées** ; il cite les nouveaux noms de fichiers.
- **v0.3-A (DATA)** : paramètres de distance avec unité (`transform.buffer.unit`) ; les scripts du banc
  s'y alignent.
- **v0.4-E (ETL)** : isolation des runs, `etl-worker`, ETL activé par défaut (D8). Aucun conteneur de
  service réel n'y est posé (vérifié : le plan ETL ne touche aucune op expérimentale) : **toute** la
  graduation est ici, sans recouvrement.
- **v0.4-C (OPS)** : `scripts/upgrade.sh`, sections du guide de déploiement et du README ; la traduction
  EN (T17) part de leur texte fusionné.
- **v0.5-G (SHELL)** : si `PipelineOpEntry` devient un DTO dérivé de l'OpenAPI, le champ `essential`
  (T10) suit ce DTO au lieu de `shell/src/api/types.ts`.
- **v0.6-H (CONTRATS)** : ADR de stabilité (statut du mécanisme expérimental), OpenAPI complète ; le
  site de doc (T16) **lie** `core/openapi.json` sans le régénérer ni le styliser. Les schémas d'outils
  MCP gelés par H sont ceux que rejouent les trajectoires du banc : toute rupture MCP de H se voit à la
  porte « banc scripté à 100 % » (T13). **v0.6-I (STD)** : aucun fichier commun.

---

### Task 1 : retrait des 13 op de messagerie et SaaS sans rejeu

**Constats :** DATA-08 (volet suppression), DATA § 5.

**Files :**
- Modify : `core/app/pipelines/ops/messaging.py` (retirer `writer.slack`, `writer.trello`, `writer.servicebus`,
  `writer.azurequeue`, `reader.azurequeue`, `writer.sns`, `writer.kinesis`, `reader.kinesis`, `transform.mcpCall` :
  classes de paramètres, fonctions, entrées de `CONTRACTS`/`WRITERS`/`READERS`, helpers devenus inutilisés ;
  garder `writer.email` et `writer.rabbitmq`)
- Modify : `core/app/pipelines/ops/cloudfiles.py` (retirer `reader.cloudfile`, `reader.ckan`, `reader.arcgisonline`
  et la machinerie OAuth2 `oauth2_client` qui ne sert qu'à `reader.cloudfile` ; garder `reader.ftp`/`writer.ftp`)
- Modify : `core/app/pipelines/ops/dbio.py` (retirer `reader.connector.googlesheets`)
- Modify : `core/app/pipelines/ops/contracts.py` (`EXPERIMENTAL_OPS` : retirer les 13 ; `REMOVED_OPS`,
  `removed_ops()`, `removed_refusal()`)
- Modify : `core/app/pipelines/config_validation.py` (`_validate_node`), `core/app/pipelines/runtime.py` (`_prepare`)
- Modify : `core/app/configs/schemas.py` (`EXTERNAL_EFFECT_WRITER_OPS` : garder `writer.email`, `writer.rabbitmq`)
- Modify : `core/app/pipelines/sidecar/app.py` (liste des op réseau : retirer `transform.mcpCall`)
- Modify : `core/app/secrets/schemas.py` (`RETIRED_SECRET_KINDS = frozenset({"oauth2_client"})`), route de création des secrets
- Modify : le catalogue d'erreurs de v0.3-B (`ErrorCode.REMOVED_OP`, `ErrorCode.RETIRED_SECRET_KIND`) et son instantané `error_codes.txt`
- Modify : `core/tests/test_pipeline_ops_messaging.py`, `test_pipeline_ops_cloudfiles.py`, `test_pipeline_ops_dbio.py`,
  `test_pipeline_sidecar_app.py`, `test_pipeline_experimental_ops.py`
- Modify : `shell/src/builder/pipeline/PipelinePalette.test.tsx`, `shell/e2e/pipeline-experimental-badge.spec.ts` (op d'exemple `writer.slack` → `writer.email`)
- Modify : `docs/revue/matrice-couverture-fme.jsonl` + rendu `.md`, `docs/adr/0028-*.md` (une ligne « Révisé v0.6 »)
- Create : `core/tests/test_pipeline_removed_ops.py`

**Interfaces :**
- Produit : `contracts.REMOVED_OPS: dict[str, str]` (op supprimée → remplacement conseillé, phrase FR) ;
  `removed_ops(ops: Iterable[str]) -> list[str]` (triées) ; `removed_refusal(removed: list[str]) -> str`.
- Produit : `app.secrets.schemas.RETIRED_SECRET_KINDS: frozenset[str]` (créations refusées en 422, lecture et
  suppression conservées). La tâche 2 y ajoute 5 kinds.

- [ ] **Step 1 : tests rouges** — `core/tests/test_pipeline_removed_ops.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-08 : op sans rejeu possible supprimées avant 1.0 ; une config qui en contient une
est refusée avec un message qui nomme l'op et son remplacement, à l'écriture et à l'exécution."""

import pytest

from app.configs.schemas import PipelinePayload
from app.pipelines.ops import contracts
from app.pipelines.runtime import PipelineRuntimeError, _prepare

REMOVED_T1 = {
    "writer.trello", "writer.sns", "writer.kinesis", "reader.kinesis", "writer.servicebus",
    "writer.azurequeue", "reader.azurequeue", "reader.cloudfile", "transform.mcpCall",
    "reader.arcgisonline", "reader.connector.googlesheets", "writer.slack", "reader.ckan",
}


def test_removed_ops_are_gone_from_the_registry():
    assert not REMOVED_T1 & contracts.OPERATIONS.keys()
    assert REMOVED_T1 <= contracts.REMOVED_OPS.keys()
    assert not REMOVED_T1 & contracts.EXPERIMENTAL_OPS


def test_every_removed_op_names_a_replacement():
    for op, hint in contracts.REMOVED_OPS.items():
        assert hint.strip(), op


def _payload(op: str) -> PipelinePayload:
    return PipelinePayload.model_validate(
        {
            "nodes": [
                {"id": "r1", "kind": "reader", "op": "reader.collection",
                 "params": {"collectionId": "c"}},
                {"id": "w1", "kind": "writer", "op": op, "params": {}},
            ],
            "edges": [{"id": "e1", "from": "r1", "to": "w1"}],
        }
    )


def test_execution_of_a_stored_pipeline_with_a_removed_op_fails_clearly():
    with pytest.raises(PipelineRuntimeError, match=r"supprimée.*writer\.slack.*transform\.httpCall"):
        _prepare(None, None, _payload("writer.slack"), tenant_id="t", user=None, base_uri="")  # type: ignore[arg-type]


def test_refusal_lists_ops_sorted():
    assert contracts.removed_ops(["writer.trello", "transform.filter", "writer.slack"]) == [
        "writer.slack", "writer.trello",
    ]
```

Ajouter à `core/tests/test_pipeline_config_validation.py` (même fichier que les autres refus de
`_validate_node` ; reprendre sa fixture d'utilisateur/session existante) :

```python
def test_writing_a_config_with_a_removed_op_is_a_422_naming_the_op(session, user):
    from app.configs.schemas import PipelineNode
    from app.pipelines.config_validation import _validate_node

    node = PipelineNode(id="w", kind="writer", op="reader.cloudfile", params={})
    with pytest.raises(Exception) as exc:
        _validate_node(session, node, [], user)
    assert getattr(exc.value, "status_code", None) == 422
    assert "reader.cloudfile" in str(getattr(exc.value, "detail", exc.value))
```

Ajouter au test des secrets (fichier des routes de secrets existant, `core/tests/test_secrets_routes.py`) :

```python
def test_creating_a_secret_of_a_retired_kind_is_refused(client):
    r = client.post(
        "/v1/secrets",
        json={"name": "old", "payload": {"kind": "oauth2_client", "tokenUrl": "https://x.example/t",
                                          "clientId": "a", "clientSecret": "b"}},
    )
    assert r.status_code == 422
    assert "oauth2_client" in r.text
```

(Recopier la forme exacte du corps de `POST /v1/secrets` d'un test voisin du même fichier ; les champs
d'`oauth2_client` sont ceux de `core/app/secrets/schemas.py:98`.)

- [ ] **Step 2 : constater le rouge**

```bash
cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_bench uv run pytest tests/test_pipeline_removed_ops.py tests/test_pipeline_config_validation.py tests/test_secrets_routes.py -q --basetemp=$SCRATCH/pt-bench -k "removed or retired"
```

Attendu : `AttributeError: module ... has no attribute 'REMOVED_OPS'`, puis les op encore présentes.

- [ ] **Step 3 : refus explicite** — dans `core/app/pipelines/ops/contracts.py`, juste après `experimental_refusal()` :

```python
# DATA-08 (v0.6) : op supprimées faute de rejeu possible contre le vrai service. Une config
# stockée qui en contient une reste lisible, mais est refusée à l'écriture et à l'exécution
# avec ce remplacement conseillé (docs/revue/2026-10-16-ops-experimentales.md, § Bilan v0.6).
REMOVED_OPS: dict[str, str] = {
    "writer.slack": "transform.httpCall vers un webhook entrant, ou writer.email",
    "writer.trello": "transform.httpCall vers l'API REST du service",
    "writer.sns": "transform.httpCall, ou writer.rabbitmq",
    "writer.kinesis": "writer.rabbitmq",
    "reader.kinesis": "reader.connector.rest",
    "writer.servicebus": "writer.rabbitmq",
    "writer.azurequeue": "writer.rabbitmq",
    "reader.azurequeue": "reader.connector.rest",
    "reader.cloudfile": "reader.ftp, ou reader.connector.blob (s3://)",
    "transform.mcpCall": "transform.httpCall",
    "reader.arcgisonline": "reader.wfs, ou le moissonnage ArcGIS (app.harvest)",
    "reader.connector.googlesheets": "reader.connector.rest (export CSV publié)",
    "reader.ckan": "le moissonnage CKAN (app.harvest), ou reader.connector.rest",
}


def removed_ops(ops: Iterable[str]) -> list[str]:
    """Op supprimées parmi `ops`, triées."""
    return sorted({op for op in ops if op in REMOVED_OPS})


def removed_refusal(removed: list[str]) -> str:
    hints = " ; ".join(f"{op} → {REMOVED_OPS[op]}" for op in removed)
    return (
        f"Opération supprimée en v0.6 (jamais rejouable contre le vrai service) : "
        f"{', '.join(removed)}. Remplacement : {hints}."
    )
```

Retirer les 13 noms de `EXPERIMENTAL_OPS`. Dans `config_validation._validate_node`, **avant** le refus
expérimental, avec la même forme d'erreur que la ligne `EXPERIMENTAL_OP_DISABLED` posée par v0.3-B T8 :

```python
    if removed := removed_ops([node.op]):
        raise ApiError(422, ErrorCode.REMOVED_OP, removed_refusal(removed))
```

Dans `runtime._prepare`, juste avant `if blocked := blocked_experimental_ops(...)` :

```python
    if removed := removed_ops(n.op for n in payload.nodes):
        raise PipelineRuntimeError(removed_refusal(removed))
```

(importer `removed_ops, removed_refusal` dans les blocs d'import existants de `contracts`). Ajouter
`REMOVED_OP = "removed_op"` et `RETIRED_SECRET_KIND = "retired_secret_kind"` au catalogue d'erreurs de
v0.3-B et régénérer son instantané avec la commande documentée dans `core/tests/test_error_codes.py`.

- [ ] **Step 4 : supprimer le code** — pour chaque op, supprimer classe de paramètres, fonction
d'exécution, entrée de registre et contrat. Puis :

```bash
cd core
uv run ruff check app/pipelines/ops/messaging.py app/pipelines/ops/cloudfiles.py app/pipelines/ops/dbio.py
grep -rn "trello\|servicebus\|azurequeue\|kinesis\|\bsns\b\|mcpCall\|cloudfile\|arcgisonline\|googlesheets\|writer\.slack\|reader\.ckan" app/ | grep -v "REMOVED_OPS\|ops/contracts.py"
```

Attendu : ruff vert (aucun import ni helper orphelin), `grep` vide hors `REMOVED_OPS`. Un helper
(signature SAS Azure, SigV4, échange OAuth2) encore utilisé par `writer.email`/`writer.rabbitmq`/`reader.ftp`
reste ; sinon il part. `EXTERNAL_EFFECT_WRITER_OPS` devient `frozenset({"writer.email", "writer.rabbitmq"})`
(+ `writer.ftp` s'il y figurait déjà : ne pas l'ajouter s'il n'y est pas). Retirer `"transform.mcpCall"`
de la liste de `core/app/pipelines/sidecar/app.py`.

- [ ] **Step 5 : kinds de secret retirés** — dans `core/app/secrets/schemas.py`, sous la dernière classe de payload :

```python
# DATA-08 (v0.6) : kinds dont plus aucune op ne se sert. Un secret existant reste lisible et
# supprimable (aucune donnée perdue) ; la création est refusée.
RETIRED_SECRET_KINDS: frozenset[str] = frozenset({"oauth2_client"})
```

Dans la route de création (`POST /v1/secrets`, `core/app/secrets/routes.py`) et l'outil MCP de création de
secret s'il existe (`grep -rn "def create_secret" app/mcp app/secrets`), en tête de traitement :

```python
    if body.payload.kind in RETIRED_SECRET_KINDS:
        raise ApiError(
            422,
            ErrorCode.RETIRED_SECRET_KIND,
            f"Type de secret retiré en v0.6 : {body.payload.kind} (plus aucune opération ne l'utilise).",
        )
```

(adapter `body.payload.kind` au nom réel du corps de la route.)

- [ ] **Step 6 : tests existants** — supprimer dans `test_pipeline_ops_messaging.py`, `test_pipeline_ops_cloudfiles.py`,
`test_pipeline_ops_dbio.py` et `test_pipeline_sidecar_app.py` les tests des op supprimées, et réduire
`WRITERS`/`READERS`/`LANE_OPS` en tête de `test_pipeline_ops_messaging.py` à
`{"writer.email", "writer.rabbitmq"}`/`set()`/`WRITERS`. Dans `test_pipeline_experimental_ops.py`,
remplacer chaque usage de `"writer.slack"` par une op rendue expérimentale **pour le test** :

```python
from dataclasses import replace

from app.pipelines.ops import contracts


@pytest.fixture()
def email_is_experimental(monkeypatch):
    """Plus aucune op n'est expérimentale en 1.0 (DATA P6) : le mécanisme reste testé sur une
    op stable rendue expérimentale le temps du test."""
    op = "writer.email"
    monkeypatch.setattr(contracts, "EXPERIMENTAL_OPS", frozenset({op}))
    monkeypatch.setitem(contracts.OPERATIONS, op, replace(contracts.OPERATIONS[op], experimental=True))
    return op
```

et faire prendre cette fixture aux tests qui citaient `writer.slack` (`test_catalog_exposes_experimental_ops_when_enabled`,
`test_flag_defaults_to_false_when_unset`, `test_execution_refuses_stored_experimental_node_when_flag_off`, …).
`test_contract_flag_matches_registry` garde sa forme (`set() == set()` après la tâche 10). Côté shell,
remplacer `writer.slack` par `writer.email` dans `PipelinePalette.test.tsx` et `pipeline-experimental-badge.spec.ts`
(catalogues mockés, comportement inchangé).

- [ ] **Step 7 : matrice FME** — passer en `capability_removed` les lignes dont `geostudio_equivalent` est
une op supprimée, avec une note datée :

```bash
cd core && PYTHONPATH=. uv run python - <<'EOF'
import json, pathlib
from app.pipelines.ops.contracts import REMOVED_OPS
p = pathlib.Path("../docs/revue/matrice-couverture-fme.jsonl")
rows = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
n = 0
for r in rows:
    if r["geostudio_equivalent"] in REMOVED_OPS:
        r["coverage_status"] = "capability_removed"
        r["notes"] = f"Supprimée en v0.6 (DATA-08, aucun rejeu possible en CI) ; remplacement : {REMOVED_OPS[r['geostudio_equivalent']]}. " + r["notes"]
        n += 1
p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
print(n, "lignes")
EOF
PYTHONPATH=. uv run python scripts/fme_coverage_cli.py --check && PYTHONPATH=. uv run python scripts/fme_coverage_cli.py --write
```

Ajouter dans `docs/adr/0028-*.md`, section « Conséquences », une ligne : « Révisé le 2026-12-06 (v0.6,
DATA-08) : Trello, Service Bus, Kinesis, MCP, Dropbox/Box/Graph supprimés faute de rejeu. »

- [ ] **Step 8 : vert**

```bash
cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_bench uv run pytest tests/test_pipeline_removed_ops.py tests/test_pipeline_config_validation.py tests/test_secrets_routes.py tests/test_pipeline_ops_messaging.py tests/test_pipeline_ops_cloudfiles.py tests/test_pipeline_ops_dbio.py tests/test_pipeline_sidecar_app.py tests/test_pipeline_experimental_ops.py tests/test_pipeline_ops_contracts.py tests/test_error_codes.py tests/test_fme_coverage_cli.py -q --basetemp=$SCRATCH/pt-bench
cd ../shell && npx vitest run src/builder/pipeline/PipelinePalette.test.tsx && npx playwright test e2e/pipeline-experimental-badge.spec.ts --project=chromium
```

- [ ] **Step 9 : commit**

```bash
git add core/app/pipelines core/app/configs/schemas.py core/app/secrets core/app/errors* core/tests docs/revue/matrice-couverture-fme.* docs/adr/0028-*.md shell/src/builder/pipeline/PipelinePalette.test.tsx shell/e2e/pipeline-experimental-badge.spec.ts
git commit -m "feat(pipelines)!: retrait des 13 op de messagerie et SaaS sans rejeu (DATA-08)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(`git add core/app/errors*` : adapter au chemin réel du catalogue posé par v0.3-B.)

---

### Task 2 : retrait des entrepôts propriétaires, `reader.connector.blob` restreint à `s3://`

**Constats :** DATA-08, DATA § 5 (Snowflake/Databricks/BigQuery), CORE-07 (poids des pilotes).

**Files :**
- Modify : `core/app/pipelines/connector_runtime.py` (fonctions `materialize_snowflake_connector`,
  `materialize_bigquery_connector`, `materialize_databricks_connector` et leurs dialectes ; `_NO_HOST_BACKENDS` ;
  `_BLOB_SCHEME_KINDS = {"s3": "s3_credentials"}` ; branches `azure_blob_credentials`/`gcs_credentials` de
  `_blob_fs_kwargs` et de la lecture blob)
- Modify : `core/app/pipelines/registries.py`, `core/app/pipelines/runtime.py` (`_read_connector_snowflake/bigquery/databricks`)
- Modify : `core/app/pipelines/ops/contracts.py` (contrats des 3 op, `REMOVED_OPS` + 3, `EXPERIMENTAL_OPS` − 3,
  `OPTIONAL_DRIVERS` : retirer les 3, `reader.connector.blob` → `("s3fs", "aiohttp")`)
- Modify : `core/app/pipelines/ops/schemas.py` (`ReaderConnector{Snowflake,BigQuery,Databricks}Params` supprimés ;
  docstring de `ReaderConnectorBlobParams` : `s3://` seul)
- Modify : `core/app/secrets/schemas.py` (`RETIRED_SECRET_KINDS` + `snowflake_dsn`, `bigquery_dsn`, `databricks_dsn`,
  `azure_blob_credentials`, `gcs_credentials`)
- Modify : `core/pyproject.toml` (`[project.optional-dependencies].connectors` et `[dependency-groups].dev` :
  retirer `snowflake-sqlalchemy`, `sqlalchemy-bigquery`, `databricks-sqlalchemy`, `adlfs`, `gcsfs` ; marqueurs
  `snowflake` et `databricks_manual` retirés), `core/uv.lock`
- Modify : `core/tests/test_deployability.py` (`DRIVER_DISTRIBUTIONS`), `core/tests/test_optional_drivers.py`
  (`BLOCKED`, test « optional ⊆ experimental » → « optional ⊆ OPERATIONS »)
- Modify : `core/tests/test_pipeline_connector_runtime.py`, `test_pipeline_params.py`, `test_pipeline_routes.py`,
  `test_pipeline_ops_schemas.py`, `test_pipeline_runtime.py`, `test_pipeline_ops_contracts.py`, `test_pipeline_removed_ops.py`
- Modify : `docs/revue/matrice-couverture-fme.jsonl` + `.md`, `docs/revue/2026-09-04-analyse-gaps.md` (GAP-16),
  `docs/guides/deploiement.md` (paragraphe « Connecteurs propriétaires » de v0.3-B)

**Interfaces :**
- Consomme : `REMOVED_OPS`, `removed_refusal`, `RETIRED_SECRET_KINDS` (T1) ; `OPTIONAL_DRIVERS` (v0.3-B T15).
- Produit : `connector_runtime._BLOB_SCHEME_KINDS == {"s3": "s3_credentials"}` ; un chemin `az://`/`gs://`
  échoue avec le message existant « unsupported path scheme » (liste réduite à `['s3://']`).

- [ ] **Step 1 : tests rouges** — compléter `core/tests/test_pipeline_removed_ops.py` :

```python
REMOVED_T2 = {"reader.connector.snowflake", "reader.connector.bigquery", "reader.connector.databricks"}


def test_proprietary_warehouses_are_removed():
    assert not REMOVED_T2 & contracts.OPERATIONS.keys()
    assert REMOVED_T2 <= contracts.REMOVED_OPS.keys()
    assert not REMOVED_T2 & contracts.OPTIONAL_DRIVERS.keys()


def test_blob_only_reads_s3():
    from app.pipelines import connector_runtime

    assert connector_runtime._BLOB_SCHEME_KINDS == {"s3": "s3_credentials"}
    assert contracts.OPTIONAL_DRIVERS["reader.connector.blob"] == ("s3fs", "aiohttp")


def test_retired_secret_kinds_cover_removed_backends():
    from app.secrets.schemas import RETIRED_SECRET_KINDS

    assert {"oauth2_client", "snowflake_dsn", "bigquery_dsn", "databricks_dsn",
            "azure_blob_credentials", "gcs_credentials"} == RETIRED_SECRET_KINDS
```

Dans `core/tests/test_optional_drivers.py` : retirer `"snowflake"`, `"sqlalchemy_bigquery"`, `"google.cloud"`,
`"google.auth"`, `"databricks"`, `"adlfs"`, `"gcsfs"`, `"azure"` de `BLOCKED`, et remplacer
`test_every_optional_driver_op_exists_and_is_experimental` par :

```python
def test_every_optional_driver_op_exists():
    # 1.0 : plus aucune op expérimentale (DATA P6) ; une op graduée garde un pilote optionnel
    # (image « connecteurs », CORE-07).
    assert set(contracts.OPTIONAL_DRIVERS) <= contracts.OPERATIONS.keys()
```

Dans `core/tests/test_deployability.py`, `DRIVER_DISTRIBUTIONS` devient
`{"pymssql", "oracledb", "pymongo", "pika", "s3fs", "playwright"}`.

- [ ] **Step 2 : rouge** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_bench uv run pytest tests/test_pipeline_removed_ops.py tests/test_optional_drivers.py tests/test_deployability.py::test_default_core_image_ships_no_optional_driver -q --basetemp=$SCRATCH/pt-bench`
Attendu : 4 échecs (op présentes, schémas blob à 3 clés, extras inchangés).

- [ ] **Step 3 : implémentation** — ajouter à `REMOVED_OPS` :

```python
    "reader.connector.snowflake": "reader.connector.postgres (entrepôt compatible), ou un export Parquet vers s3:// lu par reader.connector.blob",
    "reader.connector.bigquery": "un export Parquet vers s3:// lu par reader.connector.blob",
    "reader.connector.databricks": "un export Parquet vers s3:// lu par reader.connector.blob",
```

Supprimer les 3 contrats, schémas, fonctions de matérialisation, entrées de registre ; réduire
`_BLOB_SCHEME_KINDS`, `_blob_fs_kwargs` (branche S3 seule) et la construction des identifiants blob (branche
`s3_credentials` seule, `else: raise ConnectorRuntimeError(...)` supprimé avec elle puisque le kind est
contrôlé en amont). Étendre `RETIRED_SECRET_KINDS` aux 5 kinds. Retirer les 5 distributions de
`connectors` et du groupe `dev`, puis :

```bash
cd core && uv lock && git diff uv.lock | grep -E '^[-+]name = ' | sort | uniq
uv run ruff check app/pipelines && grep -rn "snowflake\|bigquery\|databricks\|adlfs\|gcsfs\|gcs_credentials\|azure_blob" app/ | grep -v "REMOVED_OPS\|RETIRED_SECRET_KINDS\|secrets/schemas.py"
```

Attendu : seules des distributions retirées (et leurs dépendances transitives) dans le diff du verrou ; `grep`
vide hors listes de retrait et classes de payload conservées pour la lecture.

Supprimer les tests snowflake/bigquery/databricks de `test_pipeline_connector_runtime.py` (y compris
`@pytest.mark.snowflake`), les cas de ces op dans `test_pipeline_params.py`, `test_pipeline_routes.py`,
`test_pipeline_ops_schemas.py`, `test_pipeline_runtime.py`, `test_pipeline_ops_contracts.py`, et les tests
blob `az://`/`gs://`. Ajouter un test qui prouve le refus d'`az://` :

```python
def test_blob_refuses_azure_and_gcs_paths(conn, session, tenant, user):
    from app.pipelines.ops.schemas import ReaderConnectorBlobParams

    params = ReaderConnectorBlobParams(secretName="x", path="az://bucket/file.csv", format="csv")
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="unsupported path scheme"):
        connector_runtime.materialize_blob_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="b1",
            params=params,
            view_name="node_b1",
        )
```

(vérifier le nom réel de la fonction de matérialisation blob : `grep -n "def materialize_.*blob" app/pipelines/connector_runtime.py`).

Matrice FME : rejouer le script de la tâche 1, Step 7 (il lit `REMOVED_OPS`). Dans
`docs/revue/2026-09-04-analyse-gaps.md`, GAP-16 : « retiré en v0.6 (DATA-08 : aucun compte de rejeu ;
réversible si un client fournit un compte) ». Dans `docs/guides/deploiement.md`, le paragraphe
« Connecteurs propriétaires » liste désormais SQL Server, Oracle, MongoDB, RabbitMQ et stockage S3.

- [ ] **Step 4 : OpenAPI inchangée** (aucun modèle de route touché ; un kind de secret reste dans l'union) :

```bash
cd core && PYTHONPATH=. CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" uv run python scripts/export_openapi.py openapi.json && git diff --stat openapi.json
```

Attendu : diff vide. S'il ne l'est pas (un schéma d'op exposé), régénérer les types TS (`cd ../shell && npm run gen:api-types`) et les commiter.

- [ ] **Step 5 : vert**

```bash
cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_bench uv run pytest tests/test_pipeline_removed_ops.py tests/test_optional_drivers.py tests/test_deployability.py tests/test_pipeline_connector_runtime.py tests/test_pipeline_params.py tests/test_pipeline_routes.py tests/test_pipeline_ops_schemas.py tests/test_pipeline_runtime.py tests/test_pipeline_ops_contracts.py tests/test_fme_coverage_cli.py tests/test_docs_links.py -q --basetemp=$SCRATCH/pt-bench
```

- [ ] **Step 6 : commit**

```bash
git add core/app core/pyproject.toml core/uv.lock core/tests docs/revue/matrice-couverture-fme.* docs/revue/2026-09-04-analyse-gaps.md docs/guides/deploiement.md
git commit -m "feat(pipelines)!: retrait Snowflake/BigQuery/Databricks, blob restreint à s3:// (DATA-08)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3 : socle « service réel en CI » (fixtures, conteneurs par famille, workflow)

**Constats :** DATA-08 (mécanisme de graduation).

**Files :**
- Create : `core/tests/realservice/__init__.py` (vide), `core/tests/realservice/conftest.py`
- Create : `core/tests/realservice/test_realservice_harness.py`
- Create : `scripts/ci/real-services.sh`
- Create : `.github/workflows/connectors-real.yml`
- Modify : `core/pyproject.toml` (marqueur `realservice`)

**Interfaces :**
- Produit (fixtures, `core/tests/realservice/conftest.py`) :
  `real_url(name: str) -> str` (fonction : `CORE_TEST_<NAME>_URL`, skip ou fail) ;
  `loopback_egress` (fixture : la garde `app.egress_guard` laisse passer **le seul** bouclage local) ;
  `rs_session` → `Session` sur `core_db` avec `CORE_SECRETS_MASTER_KEY` de test ; `rs_tenant`, `rs_user` ;
  `store_secret(session, tenant, user, name: str, payload: dict) -> None` (fonction) ;
  `duck` → connexion DuckDB `:memory:` avec `spatial` chargé.
- Produit : `scripts/ci/real-services.sh up|down|env <famille>` (familles : `geo`, `sql`, `nosql-mq`,
  `mail-ftp`, `ogc`) ; `env` imprime les `export CORE_TEST_*_URL=…` de la famille. Répertoire de travail
  `${REALSVC_DIR:-$RUNNER_TEMP/realsvc}` ; il y écrit `ca.pem`, `server.pem`, `server.key`, `bundle.pem`.
- Produit : workflow `connectors-real.yml`, job `real-<famille>` en matrice, déclenché par
  `workflow_dispatch` (entrée `family`, défaut `all`), `schedule` hebdomadaire et `pull_request` sur
  `core/app/pipelines/**`, `core/tests/realservice/**`, `scripts/ci/real-services.sh`.

- [ ] **Step 1 : test rouge du socle** — `core/tests/realservice/test_realservice_harness.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-08 : le socle des tests contre services réels saute en local, échoue en CI."""

import ipaddress
import subprocess
import sys

from app import egress_guard

PROBE = """
import pytest, sys
sys.path.insert(0, ".")
from tests.realservice.conftest import real_url
def test_probe():
    real_url("nowhere")
"""


def _run(tmp_path, env):
    f = tmp_path / "test_probe_rs.py"
    f.write_text(PROBE)
    return subprocess.run(
        [sys.executable, "-m", "pytest", str(f), "-q", "-p", "no:cacheprovider", "--no-cov",
         "--rootdir", str(tmp_path)],
        capture_output=True, text=True, env=env, cwd=str(tmp_path.parent),
    )


def test_missing_url_skips_locally_and_fails_in_ci(tmp_path, monkeypatch):
    import os
    import pathlib

    core = pathlib.Path(__file__).resolve().parents[2]
    base = {k: v for k, v in os.environ.items() if not k.startswith("CORE_TEST_NOWHERE")}
    base["PYTHONPATH"] = str(core)
    local = _run(tmp_path, {**base, "CORE_REQUIRE_REAL_SERVICES": "0"})
    assert "1 skipped" in local.stdout, local.stdout + local.stderr
    ci = _run(tmp_path, {**base, "CORE_REQUIRE_REAL_SERVICES": "1"})
    assert "1 failed" in ci.stdout and "CORE_REQUIRE_REAL_SERVICES" in ci.stdout


def test_loopback_egress_opens_loopback_only(loopback_egress):
    assert not egress_guard.is_internal(ipaddress.ip_address("127.0.0.1"))
    assert egress_guard.is_internal(ipaddress.ip_address("10.0.0.1"))
    assert egress_guard.is_internal(ipaddress.ip_address("169.254.169.254"))
```

- [ ] **Step 2 : rouge** — `cd core && uv run pytest tests/realservice/test_realservice_harness.py -q --basetemp=$SCRATCH/pt-bench`
Attendu : `ModuleNotFoundError: tests.realservice.conftest` / fixture `loopback_egress` introuvable.

- [ ] **Step 3 : fixtures** — `core/tests/realservice/conftest.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Socle des tests contre un vrai service conteneurisé (DATA-08, graduation des op).

Chaque test lit l'URL de son service dans CORE_TEST_<NOM>_URL (posée par
`scripts/ci/real-services.sh env <famille>`). Absente : skip en local, échec si
CORE_REQUIRE_REAL_SERVICES=1 (posé par le workflow connectors-real.yml), même patron
que CORE_REQUIRE_DB / CORE_REQUIRE_S3."""

import os

import duckdb
import pytest

from app import egress_guard
from app.db import make_engine, make_session_factory
from app.secrets import repository as secrets_repo
from app.secrets.crypto import encrypt
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

TEST_MASTER_KEY = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="


def real_url(name: str) -> str:
    var = f"CORE_TEST_{name.upper()}_URL"
    url = os.environ.get(var, "")
    if not url:
        msg = f"{var} non défini — test contre {name} réel skippé"
        if os.environ.get("CORE_REQUIRE_REAL_SERVICES") == "1":
            pytest.fail(msg + " (CORE_REQUIRE_REAL_SERVICES=1 : service réel obligatoire)")
        pytest.skip(msg)
    return url


@pytest.fixture()
def loopback_egress(monkeypatch):
    """Les conteneurs écoutent sur 127.0.0.1, que la garde SSRF bloque à juste titre. Seul le
    bouclage local est rouvert ; les plages privées, métadonnées et link-local restent bloquées
    (la garde elle-même est testée par test_pipeline_egress.py)."""
    real = egress_guard.is_internal
    monkeypatch.setattr(egress_guard, "is_internal", lambda ip: not ip.is_loopback and real(ip))


@pytest.fixture()
def rs_session(core_db, monkeypatch):
    monkeypatch.setenv("CORE_SECRETS_MASTER_KEY", TEST_MASTER_KEY)
    engine = make_engine(core_db)
    with make_session_factory(engine)() as s:
        yield s
    engine.dispose()


@pytest.fixture()
def rs_tenant(rs_session):
    return get_or_create_default_tenant(rs_session)


@pytest.fixture()
def rs_user(rs_session, rs_tenant):
    return get_or_create_user(
        rs_session, tenant_id=rs_tenant.id, oidc_sub="rs", username="rs",
        email=None, first_name="", last_name="",
    )


def store_secret(session, tenant, user, name: str, payload: dict) -> None:
    ct, nonce = encrypt(payload)
    secrets_repo.create_secret(
        session, tenant_id=tenant.id, created_by=user.id, name=name,
        kind=payload["kind"], ciphertext=ct, nonce=nonce,
    )
    session.flush()


@pytest.fixture()
def duck():
    c = duckdb.connect(":memory:")
    c.execute("INSTALL spatial; LOAD spatial;")
    yield c
    c.close()
```

Ajouter le marqueur dans `core/pyproject.toml` (liste `markers`) :
`"realservice: rejoue une op contre un vrai service conteneurisé (CORE_TEST_<NOM>_URL, scripts/ci/real-services.sh) ; skippé sinon, obligatoire sous CORE_REQUIRE_REAL_SERVICES=1"`.

- [ ] **Step 4 : script des conteneurs** — `scripts/ci/real-services.sh` (squelette ; chaque tâche de
graduation remplit **sa** fonction `up_<famille>` et **sa** ligne `env`) :

```bash
#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Conteneurs des tests contre services réels (DATA-08). Usage :
#   scripts/ci/real-services.sh up <famille>    # démarre et attend la santé
#   scripts/ci/real-services.sh env <famille>   # imprime les export CORE_TEST_*_URL=…
#   scripts/ci/real-services.sh down <famille>
# Familles : geo, sql, nosql-mq, mail-ftp, ogc. Les certificats de test (CA + serveur
# localhost/127.0.0.1) sont générés dans $REALSVC_DIR ; bundle.pem = certifi + CA, à exporter
# dans SSL_CERT_FILE et REQUESTS_CA_BUNDLE pour que ftplib/smtplib/pika/httpx fassent confiance.
set -euo pipefail

DIR="${REALSVC_DIR:-${RUNNER_TEMP:-/tmp}/realsvc}"
mkdir -p "$DIR"
PREFIX=gs-rs

certs() {
  [ -f "$DIR/server.pem" ] && return 0
  openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj "/CN=geostudio-test-ca" \
    -keyout "$DIR/ca.key" -out "$DIR/ca.pem" >/dev/null 2>&1
  openssl req -newkey rsa:2048 -nodes -subj "/CN=localhost" \
    -keyout "$DIR/server.key" -out "$DIR/server.csr" >/dev/null 2>&1
  printf 'subjectAltName=DNS:localhost,IP:127.0.0.1\n' >"$DIR/san.ext"
  openssl x509 -req -in "$DIR/server.csr" -CA "$DIR/ca.pem" -CAkey "$DIR/ca.key" \
    -CAcreateserial -days 2 -extfile "$DIR/san.ext" -out "$DIR/server.pem" >/dev/null 2>&1
  cat "$DIR/server.pem" "$DIR/server.key" >"$DIR/server-combined.pem"
  chmod 644 "$DIR"/*.pem "$DIR"/*.key
  cat "$(python3 -m certifi 2>/dev/null || uv run --project core python -m certifi)" "$DIR/ca.pem" >"$DIR/bundle.pem"
}

wait_for() { # wait_for <description> <secondes> <commande…>
  local what=$1 budget=$2; shift 2
  for _ in $(seq 1 "$budget"); do
    if "$@" >/dev/null 2>&1; then echo "✓ $what"; return 0; fi
    sleep 1
  done
  echo "✗ $what : pas prêt après ${budget}s" >&2
  docker ps -a --filter "name=$PREFIX" --format '{{.Names}} {{.Status}}' >&2
  return 1
}

up_geo() { echo "famille geo : remplie par la tâche 4" >&2; return 1; }
up_sql() { echo "famille sql : remplie par la tâche 6" >&2; return 1; }
up_nosql_mq() { echo "famille nosql-mq : remplie par la tâche 7" >&2; return 1; }
up_mail_ftp() { echo "famille mail-ftp : remplie par la tâche 8" >&2; return 1; }
up_ogc() { echo "famille ogc : remplie par la tâche 9" >&2; return 1; }

env_of() {
  case "$1" in
    geo) ;;
    sql) ;;
    nosql-mq) ;;
    mail-ftp) ;;
    ogc) ;;
  esac
  echo "export SSL_CERT_FILE=$DIR/bundle.pem REQUESTS_CA_BUNDLE=$DIR/bundle.pem"
}

down() { docker ps -aq --filter "name=$PREFIX-$1" | xargs -r docker rm -f >/dev/null; }

cmd=${1:?usage: real-services.sh up|env|down <famille>}
family=${2:?famille manquante}
case "$cmd" in
  up) certs; "up_${family//-/_}" ;;
  env) env_of "$family" ;;
  down) down "$family" ;;
  *) echo "commande inconnue : $cmd" >&2; exit 2 ;;
esac
```

`chmod +x scripts/ci/real-services.sh`. Convention de nommage des conteneurs : `gs-rs-<famille>-<service>`.

- [ ] **Step 5 : workflow** — `.github/workflows/connectors-real.yml` (SHA d'actions recopiés de `ci.yml`,
ne jamais en inventer) :

```yaml
# SPDX-License-Identifier: Apache-2.0
# DATA-08 : graduation des op de pipeline contre de vrais services conteneurisés.
# Une op ne quitte EXPERIMENTAL_OPS qu'avec sa famille verte ici.
name: connectors-real

on:
  workflow_dispatch:
    inputs:
      family:
        description: "Famille (geo, sql, nosql-mq, mail-ftp, ogc) ou all"
        default: all
  schedule:
    - cron: "17 3 * * 1"
  pull_request:
    paths:
      - core/app/pipelines/**
      - core/app/geocoding/**
      - core/app/routing/**
      - core/tests/realservice/**
      - scripts/ci/real-services.sh
      - .github/workflows/connectors-real.yml

permissions:
  contents: read

jobs:
  real:
    name: real-${{ matrix.family }}
    if: github.event_name != 'workflow_dispatch' || inputs.family == 'all' || inputs.family == matrix.family
    runs-on: ubuntu-latest
    timeout-minutes: 45
    strategy:
      fail-fast: false
      matrix:
        family: [geo, sql, nosql-mq, mail-ftp, ogc]
    defaults:
      run:
        working-directory: core
    env:
      CORE_TEST_DATABASE_URL: postgresql+psycopg://gis:gis@localhost:5432/gis_test
      CORE_REQUIRE_DB: "1"
      CORE_REQUIRE_REAL_SERVICES: "1"
      REALSVC_DIR: ${{ runner.temp }}/realsvc
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7
      - uses: ./.github/actions/docker-mirror
        with:
          dockerhub-username: ${{ secrets.DOCKERHUB_USERNAME }}
          dockerhub-token: ${{ secrets.DOCKERHUB_TOKEN }}
      - name: Build postgis+pgvector image
        run: docker build -t geostudio-postgis-ci:latest ../deploy/postgis
      - name: Start Postgres
        run: |
          docker run -d --name ci-postgres -e POSTGRES_USER=gis -e POSTGRES_PASSWORD=gis \
            -e POSTGRES_DB=gis_test -p 5432:5432 geostudio-postgis-ci:latest
          for _ in $(seq 1 30); do docker exec ci-postgres pg_isready -U gis && break; sleep 2; done
      - uses: astral-sh/setup-uv@1c37ad07a6a961277cf70c0d37d6f313000f5884 # v10.3.0
      - run: uv sync
      - name: Start ${{ matrix.family }} services
        run: ../scripts/ci/real-services.sh up ${{ matrix.family }}
      - name: Run real-service tests
        run: |
          eval "$(../scripts/ci/real-services.sh env ${{ matrix.family }})"
          f=${{ matrix.family }}
          uv run pytest --no-cov -rs "tests/realservice/test_real_${f//-/_}.py"
      - name: Logs on failure
        if: failure()
        run: docker ps -a --filter name=gs-rs --format '{{.Names}}' | xargs -r -n1 docker logs --tail 80
```

(Le passage `nosql-mq` → `nosql_mq` se fait en shell : une expression GitHub `${{ }}` ne sait pas substituer.)

- [ ] **Step 6 : vert du socle**

```bash
cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_bench uv run pytest tests/realservice/test_realservice_harness.py -q --basetemp=$SCRATCH/pt-bench
cd .. && bash -n scripts/ci/real-services.sh && shellcheck scripts/ci/real-services.sh && actionlint .github/workflows/connectors-real.yml
REALSVC_DIR=$SCRATCH/realsvc scripts/ci/real-services.sh up geo; echo "code $?"   # attendu : message « remplie par la tâche 4 », code 1
```

- [ ] **Step 7 : commit**

```bash
git add core/tests/realservice core/pyproject.toml scripts/ci/real-services.sh .github/workflows/connectors-real.yml
git commit -m "test(pipelines): socle des tests contre services réels conteneurisés (DATA-08)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4 : graduation de `transform.geocode`, `transform.route`, `transform.isochrone` (famille `geo`)

**Constats :** DATA-07, DATA-08.

**Files :**
- Create : `core/tests/realservice/test_real_geo.py`
- Modify : `scripts/ci/real-services.sh` (`up_geo`, `env_of geo`)
- Modify : `core/app/pipelines/ops/contracts.py` (`EXPERIMENTAL_OPS` − 3)

**Interfaces :**
- Consomme : `real_url`, `loopback_egress`, `duck` (T3) ; `execute_geocode`, `execute_route`, `execute_isochrone`
  (signature `(conn, *, input_view, view_name, params, secret_resolver=None, preview=False, input_srid=None)`).
- Produit : `CORE_TEST_NOMINATIM_URL=http://localhost:8088`, `CORE_TEST_VALHALLA_URL=http://localhost:8002`.

- [ ] **Step 1 : test rouge** — `core/tests/realservice/test_real_geo.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-07/08 : transform.geocode contre Nominatim, transform.route/isochrone contre Valhalla,
tous deux chargés avec l'extrait OSM de Monaco (scripts/ci/real-services.sh up geo)."""

import pytest

from app.pipelines.ops import routing
from app.pipelines.ops.geocode import execute_geocode
from tests.realservice.conftest import real_url

pytestmark = pytest.mark.realservice


def test_geocode_finds_a_monaco_address(duck, loopback_egress, monkeypatch):
    url = real_url("nominatim")
    monkeypatch.setenv("CORE_GEOCODING_PROVIDER", "nominatim")
    monkeypatch.setenv("CORE_GEOCODING_URL", url)
    monkeypatch.setenv("CORE_GEOCODING_EGRESS_ALLOWLIST", "localhost")
    monkeypatch.setattr("app.pipelines.ops.geocode._PER_SECOND", 50.0)
    duck.execute("CREATE TABLE inp AS SELECT * FROM (VALUES (1, 'Place du Casino, Monaco')) t(id, adresse)")
    execute_geocode(duck, input_view="inp", view_name="out", params={"addressColumns": ["adresse"]})
    status, lon, lat = duck.execute(
        "SELECT geocode_status, ST_X(geometry), ST_Y(geometry) FROM out"
    ).fetchone()
    assert status == "trouvé"
    assert 7.40 < lon < 7.44 and 43.72 < lat < 43.76


def test_route_and_isochrone_against_valhalla(duck, monkeypatch):
    url = real_url("valhalla")
    monkeypatch.setenv("CORE_ROUTING_URL", url)
    duck.execute(
        "CREATE TABLE pts AS SELECT 1 AS id, ST_Point(7.4197, 43.7311) AS geometry, "
        "7.4280 AS dlon, 43.7397 AS dlat"
    )
    routing.execute_route(
        duck, input_view="pts", view_name="r", params={"destLonColumn": "dlon", "destLatColumn": "dlat"},
        input_srid=4326,
    )
    km, gtype = duck.execute("SELECT route_distance_km, ST_GeometryType(geometry) FROM r").fetchone()
    assert 0.5 < km < 5 and gtype == "LINESTRING"
    routing.execute_isochrone(
        duck, input_view="pts", view_name="i", params={"minutes": [5]}, input_srid=4326
    )
    (n,) = duck.execute("SELECT count(*) FROM i WHERE contour_minutes = 5").fetchone()
    assert n == 1
```

(Les noms de colonnes de sortie `route_distance_km`, `contour_minutes`, `geocode_status` sont ceux des
docstrings de `routing.py:52-68` et `geocode.py:31-35`. Le libellé `"trouvé"` est celui du docstring
du module ; vérifier la valeur exacte écrite par `geocode_batch`.)

- [ ] **Step 2 : rouge** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_bench CORE_REQUIRE_REAL_SERVICES=1 uv run pytest tests/realservice/test_real_geo.py -q --no-cov --basetemp=$SCRATCH/pt-bench`
Attendu : 2 échecs « CORE_TEST_NOMINATIM_URL non défini … obligatoire ».

- [ ] **Step 3 : conteneurs** — remplacer `up_geo` et la branche `geo` d'`env_of` :

```bash
up_geo() {
  local pbf=https://download.geofabrik.de/europe/monaco-latest.osm.pbf
  docker run -d --name "$PREFIX-geo-nominatim" -p 8088:8080 \
    -e PBF_URL="$pbf" -e REPLICATION_URL= -e IMPORT_STYLE=address -e THREADS=2 \
    mediagis/nominatim:4.5 >/dev/null
  docker run -d --name "$PREFIX-geo-valhalla" -p 8002:8002 \
    -e tile_urls="$pbf" -e serve_tiles=True -e build_elevation=False -e build_admins=False \
    -e build_time_zones=False -e force_rebuild=False \
    ghcr.io/gis-ops/docker-valhalla/valhalla:latest >/dev/null
  wait_for "Nominatim" 900 curl -fs "http://localhost:8088/search?q=Monaco&format=json"
  wait_for "Valhalla" 900 curl -fs "http://localhost:8002/status"
}
```

```bash
    geo) echo "export CORE_TEST_NOMINATIM_URL=http://localhost:8088 CORE_TEST_VALHALLA_URL=http://localhost:8002" ;;
```

Piège n°3 : vérifier sur la page de chaque image le nom exact des variables (`PBF_URL`, `tile_urls`…) et
**épingler** l'image par tag immuable (pas `latest`) au moment de l'implémentation ; consigner le tag retenu.
Vérifier aussi que le fournisseur `nominatim` d'`app.geocoding` interroge `/search` au format attendu par
cette version de Nominatim.

- [ ] **Step 4 : graduation** — retirer `transform.geocode`, `transform.route`, `transform.isochrone` de
`EXPERIMENTAL_OPS`. **Condition :** le job `real-geo` est vert sur la branche du couloir poussée
(action contrôleur : `git push origin v1/bench && gh workflow run connectors-real.yml --ref v1/bench -f family=geo`,
puis `gh run watch`). Si la famille ne peut pas être rendue verte, l'op est **supprimée** (patron de la
tâche 1 : `REMOVED_OPS` + code + matrice) au lieu d'être graduée, et le tableau d'en-tête de ce plan est
corrigé dans le rapport de tâche.

- [ ] **Step 5 : vert local** (le socle saute proprement, les tests unitaires à doubles restent verts)

```bash
cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_bench uv run pytest tests/realservice/test_real_geo.py tests/test_pipeline_ops_routing.py tests/test_pipeline_experimental_ops.py -q --basetemp=$SCRATCH/pt-bench
cd .. && shellcheck scripts/ci/real-services.sh
```

Attendu : 2 skipped (geo), le reste vert ; preuve CI : lien du run `real-geo` vert dans le rapport de tâche.

- [ ] **Step 6 : commit**

```bash
git add core/tests/realservice/test_real_geo.py scripts/ci/real-services.sh core/app/pipelines/ops/contracts.py
git commit -m "feat(pipelines): geocode, route et isochrone gradués contre Nominatim et Valhalla (DATA-07)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5 : graduation de `reader.connector.blob` contre MinIO (job `core-s3-real`)

**Constats :** DATA-07, DATA-08.

**Files :**
- Create : `core/tests/realservice/test_real_blob.py`
- Modify : `.github/workflows/ci.yml` (job `core-s3-real` : ligne `run` de pytest, `CORE_REQUIRE_REAL_SERVICES`)
- Modify : `core/app/pipelines/ops/contracts.py` (`EXPERIMENTAL_OPS` − `reader.connector.blob`)

**Interfaces :**
- Consomme : variables existantes du job `core-s3-real` (`CORE_TEST_S3_ENDPOINT`, `CORE_TEST_S3_KEY`,
  `CORE_TEST_S3_SECRET`) ; `rs_session`, `rs_tenant`, `rs_user`, `store_secret`, `duck`, `loopback_egress` (T3) ;
  `materialize_blob_connector` (nom vérifié en T2).

- [ ] **Step 1 : test rouge** — `core/tests/realservice/test_real_blob.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-07 : reader.connector.blob lit un CSV et un Parquet depuis un vrai MinIO (s3://),
secret lié au bucket (REV-197), endpoint S3 compatible."""

import os

import boto3
import pytest

from app.pipelines import connector_runtime
from app.pipelines.ops.schemas import ReaderConnectorBlobParams
from tests.realservice.conftest import real_url, store_secret

pytestmark = pytest.mark.realservice
BUCKET = "gs-real-blob"


@pytest.fixture()
def s3_endpoint(monkeypatch):
    monkeypatch.setenv("CORE_TEST_S3BLOB_URL", os.environ.get("CORE_TEST_S3_ENDPOINT", ""))
    endpoint = real_url("s3blob")
    s3 = boto3.client(
        "s3", endpoint_url=endpoint, aws_access_key_id=os.environ["CORE_TEST_S3_KEY"],
        aws_secret_access_key=os.environ["CORE_TEST_S3_SECRET"], region_name="us-east-1",
    )
    try:
        s3.create_bucket(Bucket=BUCKET)
    except s3.exceptions.BucketAlreadyOwnedByYou:
        pass
    s3.put_object(Bucket=BUCKET, Key="in/towns.csv", Body=b"id,name\n1,Nord\n2,Sud\n")
    return endpoint


def test_blob_reads_csv_from_minio(s3_endpoint, rs_session, rs_tenant, rs_user, duck, loopback_egress):
    store_secret(rs_session, rs_tenant, rs_user, "minio", {
        "kind": "s3_credentials",
        "awsAccessKeyId": os.environ["CORE_TEST_S3_KEY"],
        "awsSecretAccessKey": os.environ["CORE_TEST_S3_SECRET"],
        "endpointUrl": s3_endpoint,
        "bucketUrl": f"s3://{BUCKET}",
    })
    params = ReaderConnectorBlobParams(secretName="minio", path=f"s3://{BUCKET}/in/*.csv", format="csv")
    connector_runtime.materialize_blob_connector(
        duck,
        secret_resolver=connector_runtime.PostgresSecretResolver(rs_session, rs_tenant.id, rs_user),
        node_id="b1", params=params, view_name="node_b1",
    )
    rows = duck.execute("SELECT CAST(id AS INT), name FROM node_b1 ORDER BY 1").fetchall()
    assert rows == [(1, "Nord"), (2, "Sud")]
```

(Champs du payload `s3_credentials` : relire `core/app/secrets/schemas.py:388` et recopier les noms exacts.)

- [ ] **Step 2 : rouge** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_bench CORE_REQUIRE_REAL_SERVICES=1 uv run pytest tests/realservice/test_real_blob.py -q --no-cov --basetemp=$SCRATCH/pt-bench` → échec « CORE_TEST_S3BLOB_URL non défini ».

- [ ] **Step 3 : CI** — dans `.github/workflows/ci.yml`, job `core-s3-real` : ajouter
`CORE_REQUIRE_REAL_SERVICES: "1"` et `CORE_TEST_DATABASE_URL` + le démarrage PostGIS (recopier les deux
étapes « Build postgis+pgvector image » / « Start Postgres » du job `core-tests`, nécessaires à `core_db`),
puis remplacer la dernière ligne par :

```yaml
      - run: uv run pytest --no-cov tests/test_s3_public_storage.py tests/realservice/test_real_blob.py
```

Local, si un MinIO de dev tourne déjà sur 9000 (sinon sauter, preuve en CI) :
`CORE_TEST_S3_ENDPOINT=http://localhost:9000 CORE_TEST_S3_KEY=… CORE_TEST_S3_SECRET=… uv run pytest tests/realservice/test_real_blob.py`.

- [ ] **Step 4 : graduation** — retirer `reader.connector.blob` de `EXPERIMENTAL_OPS` (condition : job
`core-s3-real` vert sur la branche poussée, même règle de repli qu'en tâche 4).

- [ ] **Step 5 : vert** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_bench uv run pytest tests/realservice/test_real_blob.py tests/test_pipeline_connector_runtime.py -q --basetemp=$SCRATCH/pt-bench && cd .. && actionlint .github/workflows/ci.yml`

- [ ] **Step 6 : commit**

```bash
git add core/tests/realservice/test_real_blob.py .github/workflows/ci.yml core/app/pipelines/ops/contracts.py
git commit -m "feat(pipelines): reader.connector.blob gradué contre MinIO (DATA-07)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6 : graduation de `reader.connector.mssql` et `reader.connector.oracle` (famille `sql`)

**Constats :** DATA-08.

**Files :**
- Create : `core/tests/realservice/test_real_sql.py`
- Modify : `scripts/ci/real-services.sh` (`up_sql`, `env_of sql`), `core/app/pipelines/ops/contracts.py`

**Interfaces :**
- Consomme : `materialize_mssql_connector`, `materialize_oracle_connector` (même signature que
  `materialize_postgres_connector`, `test_pipeline_connector_runtime.py:483-506`), kinds `mssql_dsn`/`oracle_dsn`.
- Produit : `CORE_TEST_MSSQL_URL=mssql+pymssql://sa:GsReal_Test-2026@localhost:1433/master`,
  `CORE_TEST_ORACLE_URL=oracle+oracledb://gs:gs@localhost:1521/?service_name=FREEPDB1`.

- [ ] **Step 1 : test rouge** — `core/tests/realservice/test_real_sql.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-08 : connecteurs SQL Server et Oracle rejoués contre de vrais serveurs (aller-retour
SELECT, refus d'un non-SELECT conservé)."""

import pytest
from sqlalchemy import create_engine, text

from app.pipelines import connector_runtime
from app.pipelines.ops.schemas import ReaderConnectorMssqlParams, ReaderConnectorOracleParams
from tests.realservice.conftest import real_url, store_secret

pytestmark = pytest.mark.realservice


def _seed(url: str, ddl: list[str]) -> None:
    engine = create_engine(url)
    with engine.begin() as c:
        for stmt in ddl:
            c.execute(text(stmt))
    engine.dispose()


def _run(materialize, params, rs_session, rs_tenant, rs_user, duck):
    materialize(
        duck,
        secret_resolver=connector_runtime.PostgresSecretResolver(rs_session, rs_tenant.id, rs_user),
        node_id="s1", params=params, view_name="node_s1",
    )
    return duck.execute("SELECT * FROM node_s1 ORDER BY 1").fetchall()


def test_mssql_round_trip(rs_session, rs_tenant, rs_user, duck, loopback_egress):
    url = real_url("mssql")
    _seed(url, [
        "IF OBJECT_ID('gs_towns') IS NOT NULL DROP TABLE gs_towns",
        "CREATE TABLE gs_towns (id INT, name NVARCHAR(20))",
        "INSERT INTO gs_towns VALUES (1, N'Nord'), (2, N'Sud')",
    ])
    store_secret(rs_session, rs_tenant, rs_user, "ms", {"kind": "mssql_dsn", "dsn": url})
    rows = _run(connector_runtime.materialize_mssql_connector,
                ReaderConnectorMssqlParams(secretName="ms", query="SELECT id, name FROM gs_towns"),
                rs_session, rs_tenant, rs_user, duck)
    assert [(int(a), b) for a, b in rows] == [(1, "Nord"), (2, "Sud")]


def test_oracle_round_trip(rs_session, rs_tenant, rs_user, duck, loopback_egress):
    url = real_url("oracle")
    _seed(url, [
        "BEGIN EXECUTE IMMEDIATE 'DROP TABLE gs_towns'; EXCEPTION WHEN OTHERS THEN NULL; END;",
        "CREATE TABLE gs_towns (id NUMBER(5), name VARCHAR2(20))",
        "INSERT INTO gs_towns VALUES (1, 'Nord')",
        "INSERT INTO gs_towns VALUES (2, 'Sud')",
    ])
    store_secret(rs_session, rs_tenant, rs_user, "ora", {"kind": "oracle_dsn", "dsn": url})
    rows = _run(connector_runtime.materialize_oracle_connector,
                ReaderConnectorOracleParams(secretName="ora", query="SELECT id, name FROM gs_towns"),
                rs_session, rs_tenant, rs_user, duck)
    assert [(int(a), b) for a, b in rows] == [(1, "Nord"), (2, "Sud")]
```

(Champs des payloads `mssql_dsn`/`oracle_dsn` : relire `secrets/schemas.py:272,309`. Si le payload
n'est pas un DSN unique mais des champs séparés, construire le payload à partir de l'URL.)

- [ ] **Step 2 : rouge** — même commande que T4 Step 2 sur `test_real_sql.py` : 2 échecs « obligatoire ».

- [ ] **Step 3 : conteneurs**

```bash
up_sql() {
  docker run -d --name "$PREFIX-sql-mssql" -p 1433:1433 -e ACCEPT_EULA=Y \
    -e MSSQL_SA_PASSWORD='GsReal_Test-2026' -e MSSQL_PID=Developer \
    mcr.microsoft.com/mssql/server:2022-latest >/dev/null
  docker run -d --name "$PREFIX-sql-oracle" -p 1521:1521 -e ORACLE_PASSWORD=gs \
    -e APP_USER=gs -e APP_USER_PASSWORD=gs gvenzl/oracle-free:23-slim-faststart >/dev/null
  wait_for "SQL Server" 180 docker exec "$PREFIX-sql-mssql" /opt/mssql-tools18/bin/sqlcmd \
    -C -S localhost -U sa -P 'GsReal_Test-2026' -Q "SELECT 1"
  wait_for "Oracle Free" 600 docker exec "$PREFIX-sql-oracle" healthcheck.sh
}
```

```bash
    sql) echo "export CORE_TEST_MSSQL_URL='mssql+pymssql://sa:GsReal_Test-2026@localhost:1433/master' CORE_TEST_ORACLE_URL='oracle+oracledb://gs:gs@localhost:1521/?service_name=FREEPDB1'" ;;
```

Piège n°3 : chemin de `sqlcmd` dans l'image 2022 (`mssql-tools18` vs `mssql-tools`), script de santé de
`gvenzl/oracle-free` (`healthcheck.sh`), et forme du DSN attendue par `materialize_*_connector`
(préfixe SQLAlchemy ou DSN natif) : vérifier dans `test_mssql_dialect_resolves_lazily_without_network`.

- [ ] **Step 4 : graduation** — retirer les 2 op de `EXPERIMENTAL_OPS` (condition : `real-sql` vert ; repli : suppression).

- [ ] **Step 5 : vert local** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_bench uv run pytest tests/realservice/test_real_sql.py tests/test_pipeline_connector_runtime.py -q --basetemp=$SCRATCH/pt-bench && cd .. && shellcheck scripts/ci/real-services.sh`

- [ ] **Step 6 : commit**

```bash
git add core/tests/realservice/test_real_sql.py scripts/ci/real-services.sh core/app/pipelines/ops/contracts.py
git commit -m "feat(pipelines): connecteurs SQL Server et Oracle gradués contre de vrais serveurs (DATA-08)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7 : graduation de `reader.mongodb` et `writer.rabbitmq` (famille `nosql-mq`)

**Constats :** DATA-08.

**Files :**
- Create : `core/tests/realservice/test_real_nosql_mq.py`
- Modify : `scripts/ci/real-services.sh` (`up_nosql_mq`, `env_of nosql-mq`), `core/app/pipelines/ops/contracts.py`

**Interfaces :**
- Consomme : `app.pipelines.ops.mongodb.READERS["reader.mongodb"]` (signature
  `(conn, *, session, tenant_id, node_id, params, view_name, user, base_uri) -> int`, module renommé par v0.3-B) ;
  `app.pipelines.ops.messaging.WRITERS["writer.rabbitmq"]` (signature
  `(session, conn, *, node, view_by_node, tenant_id, user, should_cancel=None)`) ; secret `basic_auth` lié à
  `baseUrl=https://localhost:5671` (forme de `_amqp_secret`, `test_pipeline_ops_messaging.py`) ; `mongodb_uri`.
- Produit : `CORE_TEST_MONGODB_URL=mongodb://gs:gs@localhost:27017/?authSource=admin`,
  `CORE_TEST_RABBITMQ_URL=amqps://gs:gs@localhost:5671/`.

- [ ] **Step 1 : test rouge** — `core/tests/realservice/test_real_nosql_mq.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-08 : reader.mongodb contre MongoDB, writer.rabbitmq contre RabbitMQ en TLS
(confirmation de l'éditeur, message obligatoire routé)."""

import ssl
from urllib.parse import urlparse

import pika
import pytest
from pymongo import MongoClient

from app.configs.schemas import PipelineNode
from app.pipelines.ops import messaging
from app.pipelines.ops import mongodb as mongo_ops
from tests.realservice.conftest import real_url, store_secret

pytestmark = pytest.mark.realservice


def test_mongodb_reads_and_flattens(rs_session, rs_tenant, rs_user, duck, loopback_egress):
    url = real_url("mongodb")
    client = MongoClient(url)
    col = client["gs"]["towns"]
    col.delete_many({})
    col.insert_many([{"_id": 1, "name": "Nord", "geo": {"pop": 10}}, {"_id": 2, "name": "Sud", "geo": {"pop": 20}}])
    client.close()
    store_secret(rs_session, rs_tenant, rs_user, "mg", {"kind": "mongodb_uri", "uri": url})
    mongo_ops.READERS["reader.mongodb"](
        duck, session=rs_session, tenant_id=rs_tenant.id, node_id="m",
        params={"secretName": "mg", "database": "gs", "collection": "towns"},
        view_name="out", user=rs_user, base_uri="",
    )
    rows = duck.execute('SELECT name, CAST("geo.pop" AS INT) FROM out ORDER BY 1').fetchall()
    assert rows == [("Nord", 10), ("Sud", 20)]


def test_rabbitmq_publishes_confirmed_messages_over_tls(rs_session, rs_tenant, rs_user, duck, loopback_egress):
    url = urlparse(real_url("rabbitmq"))
    params = pika.URLParameters(url.geturl())
    params.ssl_options = pika.SSLOptions(ssl.create_default_context(), "localhost")
    conn = pika.BlockingConnection(params)
    ch = conn.channel()
    ch.exchange_declare("gs-ex", exchange_type="direct", durable=False)
    q = ch.queue_declare("", exclusive=True).method.queue
    ch.queue_bind(q, "gs-ex", routing_key="geo")
    store_secret(rs_session, rs_tenant, rs_user, "s", {
        "kind": "basic_auth", "username": url.username, "password": url.password,
        "baseUrl": f"https://localhost:{url.port}",
    })
    duck.execute("CREATE TEMP TABLE inp AS SELECT * FROM (VALUES (1, 'a'), (2, 'b')) t(id, txt)")
    node = PipelineNode(id="w", kind="writer", op="writer.rabbitmq", params={
        "secretName": "s", "host": "localhost", "port": url.port, "exchange": "gs-ex",
        "routingKey": "geo", "messageIdColumn": "id",
    })
    stat = messaging.WRITERS["writer.rabbitmq"](
        rs_session, duck, node=node, view_by_node={"w": "inp"}, tenant_id=rs_tenant.id, user=rs_user,
    )
    assert stat.rowCount == 2
    got = [ch.basic_get(q, auto_ack=True)[1].message_id for _ in range(2)]
    assert sorted(got) == ["1", "2"]
    conn.close()
```

(Noms exacts des params `ReaderMongoDbParams`, du champ `uri` de `mongodb_uri` et du champ `port`
d'`_AmqpBase` : relire `ops/mongodb.py:74-95`, `secrets/schemas.py:130`, `messaging.py` `_AmqpBase` ;
recopier, ne pas deviner.)

- [ ] **Step 2 : rouge** — commande de T4 Step 2 sur `test_real_nosql_mq.py`.

- [ ] **Step 3 : conteneurs** (famille légère : se joue aussi en local)

```bash
up_nosql_mq() {
  docker run -d --name "$PREFIX-nosql-mq-mongo" -p 27017:27017 \
    -e MONGO_INITDB_ROOT_USERNAME=gs -e MONGO_INITDB_ROOT_PASSWORD=gs mongo:8 >/dev/null
  cat >"$DIR/rabbitmq.conf" <<'EOF'
listeners.ssl.default = 5671
ssl_options.cacertfile = /certs/ca.pem
ssl_options.certfile = /certs/server.pem
ssl_options.keyfile = /certs/server.key
ssl_options.verify = verify_none
ssl_options.fail_if_no_peer_cert = false
default_user = gs
default_pass = gs
EOF
  docker run -d --name "$PREFIX-nosql-mq-rabbit" -p 5671:5671 \
    -v "$DIR:/certs:ro" -v "$DIR/rabbitmq.conf:/etc/rabbitmq/conf.d/90-gs.conf:ro" \
    rabbitmq:4 >/dev/null
  wait_for "MongoDB" 90 docker exec "$PREFIX-nosql-mq-mongo" mongosh --quiet -u gs -p gs --eval "db.runCommand({ping:1})"
  wait_for "RabbitMQ" 120 docker exec "$PREFIX-nosql-mq-rabbit" rabbitmq-diagnostics -q check_port_connectivity
}
```

```bash
    nosql-mq) echo "export CORE_TEST_MONGODB_URL='mongodb://gs:gs@localhost:27017/?authSource=admin' CORE_TEST_RABBITMQ_URL='amqps://gs:gs@localhost:5671/'" ;;
```

Local (autorisé, famille légère) :

```bash
REALSVC_DIR=$SCRATCH/realsvc scripts/ci/real-services.sh up nosql-mq
eval "$(REALSVC_DIR=$SCRATCH/realsvc scripts/ci/real-services.sh env nosql-mq)"
cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_bench CORE_REQUIRE_REAL_SERVICES=1 uv run pytest tests/realservice/test_real_nosql_mq.py -q --no-cov --basetemp=$SCRATCH/pt-bench
cd .. && scripts/ci/real-services.sh down nosql-mq
```

- [ ] **Step 4 : falsification** — dans le test RabbitMQ, remplacer temporairement `routingKey: "geo"` par
`"inconnu"` : le writer doit échouer (`UnroutableError`, message obligatoire) ; rétablir.

- [ ] **Step 5 : graduation** — retirer `reader.mongodb` et `writer.rabbitmq` de `EXPERIMENTAL_OPS` (condition : vert en local **et** `real-nosql-mq` vert en CI).

- [ ] **Step 6 : commit**

```bash
git add core/tests/realservice/test_real_nosql_mq.py scripts/ci/real-services.sh core/app/pipelines/ops/contracts.py
git commit -m "feat(pipelines): reader.mongodb et writer.rabbitmq gradués contre de vrais serveurs (DATA-08)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8 : graduation de `writer.email`, `reader.ftp`, `writer.ftp` (famille `mail-ftp`)

**Constats :** DATA-08.

**Files :**
- Create : `core/tests/realservice/test_real_mail_ftp.py`
- Modify : `scripts/ci/real-services.sh` (`up_mail_ftp`, `env_of mail-ftp`), `core/app/pipelines/ops/contracts.py`

**Interfaces :**
- Consomme : `messaging.WRITERS["writer.email"]`, `cloudfiles.READERS["reader.ftp"]` (signature des readers de T7),
  `cloudfiles.write_ftp` (signature des writers de T7) ; kind `smtp` (`host`, `port`, `username`, `password`,
  `useTls`, `fromAddress`) ; kind `basic_auth` lié à l'hôte FTPS.
- Produit : `CORE_TEST_MAILPIT_URL=smtp://localhost:1025` (API HTTP de lecture : `http://localhost:8025`),
  `CORE_TEST_FTPS_URL=ftps://gs:gs@localhost:21`.

- [ ] **Step 1 : test rouge** — `core/tests/realservice/test_real_mail_ftp.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-08 : writer.email contre Mailpit en STARTTLS ; reader.ftp/writer.ftp contre Pure-FTPd
en FTPS explicite (certificats de test : bundle.pem dans SSL_CERT_FILE)."""

import httpx
import pytest

from app.configs.schemas import PipelineNode
from app.pipelines.ops import cloudfiles, messaging
from tests.realservice.conftest import real_url, store_secret

pytestmark = pytest.mark.realservice


def test_email_is_delivered_over_starttls(rs_session, rs_tenant, rs_user, duck, loopback_egress):
    real_url("mailpit")
    httpx.delete("http://localhost:8025/api/v1/messages")
    store_secret(rs_session, rs_tenant, rs_user, "s", {
        "kind": "smtp", "host": "localhost", "port": 1025, "username": "gs", "password": "gs",
        "useTls": True, "fromAddress": "noreply@geostudio.test",
    })
    duck.execute("CREATE TEMP TABLE inp AS SELECT * FROM (VALUES (1,'a@x.test','un'),(2,'b@x.test','deux')) t(id,mail,txt)")
    node = PipelineNode(id="w", kind="writer", op="writer.email", params={
        "secretName": "s", "toColumn": "mail", "subject": "Alerte", "bodyColumn": "txt",
    })
    stat = messaging.WRITERS["writer.email"](
        rs_session, duck, node=node, view_by_node={"w": "inp"}, tenant_id=rs_tenant.id, user=rs_user,
    )
    assert stat.rowCount == 2
    msgs = httpx.get("http://localhost:8025/api/v1/messages").json()["messages"]
    assert sorted(m["To"][0]["Address"] for m in msgs) == ["a@x.test", "b@x.test"]


def test_ftps_write_then_read_round_trip(rs_session, rs_tenant, rs_user, duck, loopback_egress):
    real_url("ftps")
    store_secret(rs_session, rs_tenant, rs_user, "s", {
        "kind": "basic_auth", "username": "gs", "password": "gs", "baseUrl": "https://localhost:21",
    })
    duck.execute("CREATE TEMP TABLE inp AS SELECT * FROM (VALUES (1,'Nord'),(2,'Sud')) t(id,name)")
    node = PipelineNode(id="w", kind="writer", op="writer.ftp", params={
        "secretName": "s", "host": "localhost", "path": "/towns.csv", "format": "csv",
    })
    cloudfiles.write_ftp(rs_session, duck, node=node, view_by_node={"w": "inp"},
                         tenant_id=rs_tenant.id, user=rs_user)
    cloudfiles.READERS["reader.ftp"](
        duck, session=rs_session, tenant_id=rs_tenant.id, node_id="r",
        params={"secretName": "s", "host": "localhost", "path": "/towns.csv", "format": "csv"},
        view_name="out", user=rs_user, base_uri="",
    )
    assert duck.execute("SELECT CAST(id AS INT), name FROM out ORDER BY 1").fetchall() == [(1, "Nord"), (2, "Sud")]
```

(Champs de `_FtpTarget` — `host`, `path`, `port` — et liaison du secret à l'hôte : relire
`cloudfiles.py:770-835` et recopier ; la forme de `baseUrl` pour un secret FTPS est celle qu'accepte
`_ftps_connect`.)

- [ ] **Step 2 : rouge** — commande de T4 Step 2 sur `test_real_mail_ftp.py`.

- [ ] **Step 3 : conteneurs** (famille légère)

```bash
up_mail_ftp() {
  docker run -d --name "$PREFIX-mail-ftp-mailpit" -p 1025:1025 -p 8025:8025 -v "$DIR:/certs:ro" \
    -e MP_SMTP_TLS_CERT=/certs/server.pem -e MP_SMTP_TLS_KEY=/certs/server.key \
    -e MP_SMTP_REQUIRE_STARTTLS=true -e MP_SMTP_AUTH_ACCEPT_ANY=true \
    axllent/mailpit:v1.27 >/dev/null
  docker run -d --name "$PREFIX-mail-ftp-ftps" -p 21:21 -p 30000-30009:30000-30009 \
    -v "$DIR/server-combined.pem:/etc/ssl/private/pure-ftpd.pem:ro" \
    -e PUBLICHOST=localhost -e FTP_USER_NAME=gs -e FTP_USER_PASS=gs -e FTP_USER_HOME=/home/gs \
    -e ADDED_FLAGS="--tls=2" stilliard/pure-ftpd:latest >/dev/null
  wait_for "Mailpit" 60 curl -fs http://localhost:8025/api/v1/info
  wait_for "FTPS" 60 bash -c "exec 3<>/dev/tcp/localhost/21"
}
```

```bash
    mail-ftp) echo "export CORE_TEST_MAILPIT_URL=smtp://localhost:1025 CORE_TEST_FTPS_URL=ftps://gs:gs@localhost:21" ;;
```

Piège n°3 : noms des variables `MP_SMTP_*` de la version de Mailpit épinglée ; Pure-FTPd : chemin du
certificat, plage passive (`30000-30009`) et `--tls=2` (TLS obligatoire). Épingler les tags.

- [ ] **Step 4 : jouer en local** (autorisé) : séquence de T7 Step 3 avec la famille `mail-ftp`, en
exportant `SSL_CERT_FILE`/`REQUESTS_CA_BUNDLE` via `env`. Falsification : `MP_SMTP_REQUIRE_STARTTLS=true`
et `useTls: False` dans le secret → l'envoi doit échouer ; rétablir.

- [ ] **Step 5 : graduation** — retirer `writer.email`, `reader.ftp`, `writer.ftp` de `EXPERIMENTAL_OPS` (condition : vert local et `real-mail-ftp` vert).

- [ ] **Step 6 : commit**

```bash
git add core/tests/realservice/test_real_mail_ftp.py scripts/ci/real-services.sh core/app/pipelines/ops/contracts.py
git commit -m "feat(pipelines): writer.email et FTPS gradués contre Mailpit et Pure-FTPd (DATA-08)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9 : graduation de `reader.wms`, `reader.wcs`, `reader.wfs`, `transform.imageFetch`, `transform.webMapTiler` (famille `ogc`)

**Constats :** DATA-08.

**Files :**
- Create : `core/tests/realservice/test_real_ogc.py`
- Modify : `scripts/ci/real-services.sh` (`up_ogc`, `env_of ogc`), `.github/workflows/connectors-real.yml`
  (étape conditionnelle « Build MinIO » pour la famille `ogc`, recopiée du job `core-s3-real`),
  `core/app/pipelines/ops/contracts.py`

**Interfaces :**
- Consomme : `app.pipelines.ops.gdal_readers.READERS["reader.wms"|"reader.wcs"]`, `app.pipelines.ops.wfs.read_wfs`
  (signature des readers de T7) ; `execute_image_fetch` et l'exécution de `transform.webMapTiler` dans
  `app.pipelines.ops.raster_processing` (`(conn, *, input_view, view_name, params, secret_resolver=None, preview=False, input_srid=None)`,
  publication d'un raster : stockage S3 requis, cf. `_Run.require_publish`).
- Produit : `CORE_TEST_GEOSERVER_URL=http://localhost:8080/geoserver` ; la famille `ogc` démarre aussi MinIO
  et exporte `CORE_TEST_S3_ENDPOINT/KEY/SECRET` + les variables S3 du cœur lues par la publication raster.

- [ ] **Step 1 : test rouge** — `core/tests/realservice/test_real_ogc.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-08 : lecteurs WMS/WCS/WFS et transform.imageFetch/webMapTiler rejoués contre GeoServer
(données de démonstration topp:states et nurc:Arc_Sample), raster publié dans MinIO."""

import pytest

from app.pipelines.ops import gdal_readers, raster_processing, wfs
from tests.realservice.conftest import real_url

pytestmark = pytest.mark.realservice
US = [-125.0, 24.0, -66.0, 50.0]


def _read(fn, duck, rs_session, rs_tenant, rs_user, params):
    fn(duck, session=rs_session, tenant_id=rs_tenant.id, node_id="r", params=params,
       view_name="out", user=rs_user, base_uri="")
    return duck.execute("SELECT count(*) FROM out").fetchone()[0]


def test_wfs_reads_states(duck, rs_session, rs_tenant, rs_user, loopback_egress):
    gs = real_url("geoserver")
    n = _read(wfs.read_wfs, duck, rs_session, rs_tenant, rs_user,
              {"url": f"{gs}/wfs", "typeName": "topp:states", "version": "2.0.0", "maxFeatures": 100})
    assert n == 49


def test_wms_and_wcs_return_rasters(duck, rs_session, rs_tenant, rs_user, loopback_egress):
    gs = real_url("geoserver")
    assert _read(gdal_readers.READERS["reader.wms"], duck, rs_session, rs_tenant, rs_user,
                 {"url": f"{gs}/wms", "layers": "topp:states", "bbox": US, "srid": 4326,
                  "width": 256, "height": 128, "version": "1.3.0", "format": "image/png"}) >= 1
    assert _read(gdal_readers.READERS["reader.wcs"], duck, rs_session, rs_tenant, rs_user,
                 {"url": f"{gs}/wcs", "coverage": "nurc__Arc_Sample", "version": "2.0.1",
                  "bbox": [-180, -90, 180, 90], "srid": 4326, "width": 64, "height": 32}) >= 1


def test_image_fetch_then_web_map_tiler(duck, rs_session, rs_tenant, rs_user, loopback_egress, monkeypatch):
    gs = real_url("geoserver")
    url = (f"{gs}/wms?service=WMS&version=1.1.1&request=GetMap&layers=topp:states&styles="
           f"&srs=EPSG:4326&bbox={','.join(map(str, US))}&width=256&height=128&format=image/png")
    duck.execute(f"CREATE TABLE inp AS SELECT 1 AS id, '{url}' AS url")
    resolver = raster_processing_resolver(rs_session, rs_tenant, rs_user)
    raster_processing.execute_image_fetch(
        duck, input_view="inp", view_name="img", params={"urlColumn": "url", "bounds": US, "srid": 4326},
        secret_resolver=resolver,
    )
    assert duck.execute("SELECT count(*) FROM img").fetchone()[0] == 1
    raster_processing.CONTRACT_EXECUTE["transform.webMapTiler"](
        duck, input_view="img", view_name="tiles", params={"minZoom": 0, "maxZoom": 1},
        secret_resolver=resolver,
    )
    assert duck.execute("SELECT count(*) FROM tiles").fetchone()[0] >= 1


def raster_processing_resolver(rs_session, rs_tenant, rs_user):
    from app.pipelines.connector_runtime import PostgresSecretResolver

    return PostgresSecretResolver(rs_session, rs_tenant.id, rs_user)
```

Adapter **avant le rouge** les trois points marqués par la lecture du code (piège n°3), en recopiant
les tests à doubles existants de `test_pipeline_ops_raster_processing.py` et `test_pipeline_ops_gdal_readers.py` :
(a) le nom réel de la fonction d'exécution de `transform.webMapTiler` (remplacer
`CONTRACT_EXECUTE[...]` par `raster_processing.<fonction>`), (b) le paramètre de colonne d'item de
`TransformWebMapTilerParams` (`_ItemColumn`), (c) la façon dont ces tests fournissent le contexte de
publication (`secret_resolver` exposant session/tenant/utilisateur, variables S3). Le test garde ses
assertions.

- [ ] **Step 2 : rouge** — commande de T4 Step 2 sur `test_real_ogc.py`.

- [ ] **Step 3 : conteneurs**

```bash
up_ogc() {
  docker run -d --name "$PREFIX-ogc-geoserver" -p 8080:8080 \
    -e SKIP_DEMO_DATA=false -e CORS_ENABLED=false docker.osgeo.org/geoserver:2.26.2 >/dev/null
  if ! docker image inspect geostudio-minio-ci:latest >/dev/null 2>&1; then
    docker build -t geostudio-minio-ci:latest deploy/minio >/dev/null
  fi
  docker run -d --name "$PREFIX-ogc-minio" -p 9000:9000 -e MINIO_ROOT_USER=ci-minio-user \
    -e MINIO_ROOT_PASSWORD=ci-minio-password geostudio-minio-ci:latest server /data >/dev/null
  wait_for "GeoServer" 300 curl -fs "http://localhost:8080/geoserver/ows?service=WFS&request=GetCapabilities"
  wait_for "MinIO" 60 curl -fs http://localhost:9000/minio/health/live
}
```

```bash
    ogc) echo "export CORE_TEST_GEOSERVER_URL=http://localhost:8080/geoserver CORE_TEST_S3_ENDPOINT=http://localhost:9000 CORE_TEST_S3_KEY=ci-minio-user CORE_TEST_S3_SECRET=ci-minio-password S3_ENDPOINT_URL=http://localhost:9000 S3_ACCESS_KEY=ci-minio-user S3_SECRET_KEY=ci-minio-password" ;;
```

(`deploy/minio` est relatif à la racine : le script est appelé depuis `core/` dans le workflow ; utiliser
`"$(git rev-parse --show-toplevel)/deploy/minio"`. Noms des variables S3 lues par la publication raster :
les vérifier dans `core/app/settings.py`.)

- [ ] **Step 4 : graduation** — retirer les 5 op de `EXPERIMENTAL_OPS` (condition : `real-ogc` vert ; repli :
suppression de l'op qui ne passe pas, seule).

- [ ] **Step 5 : vert local** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_bench uv run pytest tests/realservice/test_real_ogc.py tests/test_pipeline_ops_gdal_readers.py tests/test_pipeline_ops_raster_processing.py -q --basetemp=$SCRATCH/pt-bench && cd .. && shellcheck scripts/ci/real-services.sh && actionlint .github/workflows/connectors-real.yml`

- [ ] **Step 6 : commit**

```bash
git add core/tests/realservice/test_real_ogc.py scripts/ci/real-services.sh .github/workflows/connectors-real.yml core/app/pipelines/ops/contracts.py
git commit -m "feat(pipelines): lecteurs OGC, imageFetch et webMapTiler gradués contre GeoServer (DATA-08)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10 : catalogue 1.0 — porte « 0 expérimentale », palette « Essentiels »

**Constats :** DATA-08 (porte P6), feuille de route § 3 « Palette essentiels ».

**Files :**
- Modify : `core/app/pipelines/ops/contracts.py` (`ESSENTIAL_OPS`, clé `essential` dans `ops_catalog()`)
- Create : `core/tests/test_pipeline_catalog_v1.py`
- Modify : `shell/src/api/types.ts:1915-1925` (`PipelineOpEntry.essential?: boolean`)
- Modify : `shell/src/builder/pipeline/PipelinePalette.tsx`, `PipelinePalette.test.tsx`
- Modify : `shell/src/i18n/domains/automation.ts`, `shell/src/i18n/en/automation.ts` (3 clés)
- Create : `shell/e2e/pipeline-palette-essentials.spec.ts`
- Modify : `docs/revue/2026-10-16-ops-experimentales.md` (section « Bilan v0.6 »), `docs/guides/pipelines.md`, `README.md` (mentions d'op expérimentales)

**Interfaces :**
- Produit : `contracts.ESSENTIAL_OPS: frozenset[str]` (18 op) ; `ops_catalog()[op]["essential"]: bool` (aussi
  servi par l'outil MCP `list_pipeline_ops`, qui renvoie `ops_catalog()`).
- Produit (shell) : `PipelinePalette` affiche par défaut « Récemment utilisés » + « Essentiels » + un bouton
  « Toutes les opérations (N) » (`aria-expanded`, `aria-controls`) ; une recherche non vide cherche dans tout le catalogue.

- [ ] **Step 1 : tests rouges** — `core/tests/test_pipeline_catalog_v1.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA P6 : catalogue 1.0 sans zone grise ; palette « Essentiels » cohérente."""

from app.pipelines.ops import contracts


def test_no_experimental_op_in_1_0():
    assert contracts.EXPERIMENTAL_OPS == frozenset()
    assert not [op for op, c in contracts.OPERATIONS.items() if c.experimental]


def test_raw_catalog_size_is_measured():
    # 155 au 2026-12-06 − 16 supprimées (tâches 1-2). Mettre à jour en connaissance de cause.
    assert len(contracts.OPERATIONS) == 139


def test_essentials_exist_cover_each_kind_and_are_flagged():
    assert contracts.ESSENTIAL_OPS <= contracts.OPERATIONS.keys()
    kinds = {contracts.OP_KINDS[op] for op in contracts.ESSENTIAL_OPS}
    assert kinds == {"reader", "transform", "writer"}
    assert 12 <= len(contracts.ESSENTIAL_OPS) <= 20
    catalog = contracts.ops_catalog()
    assert all(catalog[op]["essential"] for op in contracts.ESSENTIAL_OPS if op in catalog)
    assert catalog["transform.triangulate"]["essential"] is False
```

`shell/src/builder/pipeline/PipelinePalette.test.tsx` — ajouter `essential: true` à `reader.collection` et
`transform.filter` dans `CATALOG`, puis :

```tsx
test("par défaut : Essentiels seulement, bascule vers tout le catalogue", async () => {
  renderPalette();
  await waitFor(() => expect(screen.getByText("reader.collection")).toBeInTheDocument());
  expect(screen.getByRole("heading", { name: "Essentiels" })).toBeInTheDocument();
  expect(screen.queryByText("writer.collection")).not.toBeInTheDocument();
  const toggle = screen.getByRole("button", { name: /Toutes les opérations \(4\)/ });
  expect(toggle).toHaveAttribute("aria-expanded", "false");
  fireEvent.click(toggle);
  expect(toggle).toHaveAttribute("aria-expanded", "true");
  expect(screen.getByText("writer.collection")).toBeInTheDocument();
});

test("une recherche porte sur tout le catalogue, pas seulement les essentiels", async () => {
  renderPalette();
  await waitFor(() => expect(screen.getByText("reader.collection")).toBeInTheDocument());
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "writer.coll" } });
  expect(screen.getByText("writer.collection")).toBeInTheDocument();
});

test("sans aucune op essentielle (cœur ancien), tout le catalogue s'affiche", async () => {
  // repli : un cœur qui ne renvoie pas `essential` garde la palette complète
  renderPalette(undefined, { "writer.collection": CATALOG["writer.collection"] });
  await waitFor(() => expect(screen.getByText("writer.collection")).toBeInTheDocument());
  expect(screen.queryByRole("heading", { name: "Essentiels" })).not.toBeInTheDocument();
});
```

et donner à `renderPalette` un second paramètre optionnel `catalog: PipelineOpsCatalog = CATALOG` passé à
`getPipelineOps`. Les tests existants qui attendent les trois sections ouvrent d'abord la bascule
(ajouter `fireEvent.click(screen.getByRole("button", { name: /Toutes les opérations/ }))`).

- [ ] **Step 2 : rouge** — `cd core && uv run pytest tests/test_pipeline_catalog_v1.py -q --basetemp=$SCRATCH/pt-bench` (3 échecs si une graduation a été repliée en suppression, ajuster le compte de `test_raw_catalog_size_is_measured`) ; `cd shell && npx vitest run src/builder/pipeline/PipelinePalette.test.tsx` (3 échecs).

- [ ] **Step 3 : cœur** — dans `contracts.py`, après `EXPERIMENTAL_OPS` (désormais `frozenset()` : remplacer
le littéral par `frozenset()` et garder le commentaire d'origine + « vide en 1.0 (DATA P6) ») :

```python
# Palette « Essentiels » du builder (v0.6) : ce qui couvre « fichier → carte/tableau de bord »
# sans ouvrir les 139 op. Servi par ops_catalog() (clé `essential`) au shell et aux agents MCP.
ESSENTIAL_OPS: frozenset[str] = frozenset(
    {
        "reader.collection", "reader.connector.rest", "reader.connector.postgres", "reader.wfs",
        "transform.filter", "transform.select", "transform.derive", "transform.join",
        "transform.spatialJoin", "transform.aggregate", "transform.sort", "transform.buffer",
        "transform.reproject", "transform.validateGeometry", "transform.geocode",
        "writer.collection", "writer.export", "writer.email",
    }
)
```

et dans `ops_catalog()`, ajouter `"essential": op in ESSENTIAL_OPS,` à l'entrée.

- [ ] **Step 4 : shell** — `types.ts`, dans `PipelineOpEntry` : `/** v0.6 : op de la palette « Essentiels ». */ essential?: boolean;`.
i18n FR (`domains/automation.ts`) : `"pipelinePalette.sectionEssentials": "Essentiels"`,
`"pipelinePalette.showAll": "Toutes les opérations ({count})"`, `"pipelinePalette.showEssentials": "Essentiels seulement"` ;
EN : `"Essentials"`, `"All operations ({count})"`, `"Essentials only"` (forme d'interpolation : celle des clés
voisines à paramètre — vérifier la syntaxe de `t(key, params)` dans `shell/src/i18n`).

`PipelinePalette.tsx` — après le calcul de `byKind` :

```tsx
  const essentials = Object.keys(catalog).filter((op) => catalog[op].essential);
  const [showAll, setShowAll] = useState(false);
  const allPanelId = `${idPrefix}-all`;
  // Repli : cœur sans `essential`, ou recherche en cours → tout le catalogue.
  const fullView = showAll || !!normalizedQuery || essentials.length === 0;
```

remplacer le calcul de `keys` par :

```tsx
  const keys = [
    ...recentOps.map((op) => `recent:${op}`),
    ...(fullView ? [] : essentials.map((op) => `essential:${op}`)),
    ...(fullView
      ? (["reader", "transform", "writer"] as const).flatMap((k) => byKind[k].map((op) => `${k}:${op}`))
      : []),
  ];
```

et, dans le JSX, entre le bloc « Récents » et les sections par kind :

```tsx
      {!normalizedQuery && essentials.length > 0 && (
        <div>
          {!fullView && (
            <>
              <h3 className="mb-1 font-semibold text-ink-2">
                {t("pipelinePalette.sectionEssentials")}
              </h3>
              <ul className="flex flex-col gap-1">
                {essentials.map((op) => item(`essential:${op}`, catalog[op].kind, op))}
              </ul>
            </>
          )}
          <button
            type="button"
            className="mt-2 text-left text-ink-2 underline"
            aria-expanded={showAll}
            aria-controls={allPanelId}
            onClick={() => setShowAll((v) => !v)}
          >
            {showAll
              ? t("pipelinePalette.showEssentials")
              : t("pipelinePalette.showAll", { count: Object.keys(catalog).length })}
          </button>
        </div>
      )}
      <div id={allPanelId} hidden={!fullView}>
        {fullView &&
          (["reader", "transform", "writer"] as const).map((kind) => (
            <div key={kind}>
              <h3 className="mb-1 font-semibold text-ink-2">{SECTION_LABEL[kind]}</h3>
              <ul className="flex flex-col gap-1">
                {byKind[kind].map((op) => item(`${kind}:${op}`, kind, op))}
              </ul>
            </div>
          ))}
      </div>
```

(le `<button>` natif est conforme à la convention « action répétée/inline » ; s'il doit être un `Button`
du kit selon la relecture, utiliser `variant="link"`). Le bloc `.map` des sections existant est remplacé
par celui-ci.

- [ ] **Step 5 : E2E** — `shell/e2e/pipeline-palette-essentials.spec.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import { test, expect } from "@playwright/test";
import { mockCore } from "./mocks";

const CATALOG = {
  "reader.collection": { kind: "reader", essential: true,
    paramsSchema: { properties: { collectionId: { type: "string", format: "collection-id" } }, required: ["collectionId"] } },
  "transform.filter": { kind: "transform", essential: true, paramsSchema: { properties: {}, required: [] } },
  "transform.triangulate": { kind: "transform", essential: false, paramsSchema: { properties: {}, required: [] } },
};

test("la palette s'ouvre sur les Essentiels et déplie tout le catalogue", async ({ page }) => {
  await mockCore(page);
  await page.route("https://core.test/v1/instance", (r) => r.fulfill({ json: { readOnly: false, etlEnabled: true } }));
  await page.route("https://core.test/v1/pipelines/ops", (r) => r.fulfill({ json: CATALOG }));
  await page.goto("/pipelines/new");
  await expect(page.getByRole("heading", { name: "Essentiels" })).toBeVisible();
  await expect(page.getByRole("button", { name: "transform.triangulate" })).toHaveCount(0);
  await page.getByRole("button", { name: /Toutes les opérations/ }).click();
  await expect(page.getByRole("button", { name: "transform.triangulate" })).toBeVisible();
});
```

- [ ] **Step 6 : doc** — `docs/revue/2026-10-16-ops-experimentales.md` : ajouter en tête une section
« Bilan v0.6 (2026-12-06) : 0 op expérimentale » avec le tableau d'en-tête de ce plan (graduées + preuve
= fichier `core/tests/realservice/test_real_<famille>.py` et job ; supprimées + remplacement), et noter
que la liste de 32 qui suit est **historique**. `docs/guides/pipelines.md` et `README.md` : remplacer
toute phrase sur les op expérimentales par « Toutes les opérations du catalogue sont testées ; celles
qui parlent à un service tiers sont rejouées contre le vrai service en CI. » Vérifier par
`grep -rn -i "expérimental" README.md docs/guides`.

- [ ] **Step 7 : OpenAPI inchangée** (`ops_catalog()` renvoie un `dict` non typé) : commande de T2 Step 4, diff vide attendu.

- [ ] **Step 8 : vert**

```bash
cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_bench uv run pytest tests/test_pipeline_catalog_v1.py tests/test_pipeline_experimental_ops.py tests/test_mcp_tools_pipeline.py tests/test_docs_links.py -q --basetemp=$SCRATCH/pt-bench
cd ../shell && npx vitest run src/builder/pipeline/PipelinePalette.test.tsx && npx playwright test e2e/pipeline-palette-essentials.spec.ts e2e/pipeline-experimental-badge.spec.ts --project=chromium && npx eslint src/builder/pipeline/PipelinePalette.tsx
```

- [ ] **Step 9 : commit**

```bash
git add core/app/pipelines/ops/contracts.py core/tests/test_pipeline_catalog_v1.py shell/src/api/types.ts shell/src/builder/pipeline/PipelinePalette.tsx shell/src/builder/pipeline/PipelinePalette.test.tsx shell/src/i18n/domains/automation.ts shell/src/i18n/en/automation.ts shell/e2e/pipeline-palette-essentials.spec.ts docs/revue/2026-10-16-ops-experimentales.md docs/guides/pipelines.md README.md
git commit -m "feat(pipelines): catalogue 1.0 sans op expérimentale, palette Essentiels (DATA-08)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11 : vLLM (D7b) — point d'accès privé opt-in, clé facultative, invite à l'installation

**Constats :** GEO-13 (prérequis du 2e fournisseur), D7, D7b. **Réponse à la question de la feuille de
route :** le client `OpenAICompatibleLLMProvider` parle déjà le protocole de vLLM (`/v1/chat/completions`,
`tools`, `tool_calls[].function.arguments` en chaîne, `usage`). Trois manques bloquent un vLLM
**auto-hébergé**, vérifiés dans le code : (1) la garde d'egress du copilote refuse toute IP non globale
(`app/egress_guard.py:35-46`, `is_internal`, appliqué sans exception par `check_url`) : un vLLM sur le
réseau Docker ou le LAN est inatteignable, alors que `.env.example:87` annonce vLLM ; (2)
`CORE_LLM_API_KEY` est exigé (`os.environ[...]`, `llm_provider.py:172`) et toujours envoyé, alors que vLLM
sans `--api-key` n'en a pas ; (3) l'installeur ne demande pas le fournisseur (D7).

**Files :**
- Modify : `core/app/egress_guard.py` (`check_url(..., allow_internal_hosts=frozenset())`)
- Modify : `core/app/copilot/egress.py` (`assert_egress_allowed`)
- Modify : `core/app/copilot/llm_provider.py` (clé facultative)
- Modify : `core/app/settings.py` (champ `core_llm_allow_private_endpoint: bool = False`)
- Create : `core/tests/test_copilot_vllm.py`
- Modify : `.env.example` (bloc copilote), `docker-compose.yml` (service `core`, 1 ligne),
  `deploy/helm/geostudio/values.yaml` (+ template qui rend l'env du cœur, si le copilote y est câblé)
- Modify : `scripts/install.sh` (`prompt_llm_provider`), `core/tests/test_install_script.py`
- Modify : `docs/guides/mcp.md` (section « Fournisseur LLM auto-hébergé (vLLM) »)

**Interfaces :**
- Produit : `egress_guard.check_url(url, *, allowlist_env, default_allowlist="", error, allow_internal_hosts: frozenset[str] = frozenset()) -> ValidatedIp`.
- Produit : `CORE_LLM_ALLOW_PRIVATE_ENDPOINT=true` autorise une IP privée/bouclage **uniquement** pour l'hôte
  exact de `CORE_LLM_API_URL` (fournisseur de l'instance). Le fournisseur par organisation (L9) ne bénéficie
  jamais de cette exception (son hôte diffère, ou n'est pas l'URL d'instance).
- Produit : `CORE_LLM_API_KEY` vide → aucun en-tête `Authorization`.

- [ ] **Step 1 : tests rouges** — `core/tests/test_copilot_vllm.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""D7b : un vLLM auto-hébergé (API compatible OpenAI) est utilisable comme fournisseur du
copilote ; l'exception d'egress est bornée à l'hôte exact de CORE_LLM_API_URL."""

import asyncio
import json

import httpx
import pytest

from app.copilot import egress
from app.copilot.llm_provider import OpenAICompatibleLLMProvider, get_llm_provider

VLLM_TOOL_REPLY = {
    "id": "chatcmpl-1",
    "object": "chat.completion",
    "model": "Qwen/Qwen2.5-7B-Instruct",
    "choices": [{
        "index": 0,
        "finish_reason": "tool_calls",
        "message": {
            "role": "assistant",
            "content": None,
            "tool_calls": [{
                "id": "chatcmpl-tool-9f2", "type": "function",
                "function": {"name": "list_items", "arguments": "{\"type\": \"map\"}"},
            }],
        },
    }],
    "usage": {"prompt_tokens": 812, "completion_tokens": 21, "total_tokens": 833},
}


def test_vllm_tool_call_reply_is_parsed():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=VLLM_TOOL_REPLY)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = OpenAICompatibleLLMProvider(
        api_url="http://vllm:8000/v1/chat/completions", api_key="", model="Qwen/Qwen2.5-7B-Instruct",
        http_client=client,
    )
    turn = asyncio.run(provider.chat(
        [{"role": "user", "content": "mes cartes ?"}],
        [{"name": "list_items", "description": "x", "inputSchema": {"type": "object", "properties": {}}}],
    ))
    assert turn.text == "" and turn.tool_calls[0].name == "list_items"
    assert turn.tool_calls[0].arguments == {"type": "map"}
    assert turn.prompt_tokens == 812
    assert seen["auth"] is None  # vLLM sans --api-key : pas d'en-tête
    assert seen["body"]["tools"][0]["function"]["parameters"] == {"type": "object", "properties": {}}


def test_missing_api_key_is_allowed_for_openai_kind(monkeypatch):
    monkeypatch.setenv("CORE_LLM_PROVIDER", "openai")
    monkeypatch.setenv("CORE_LLM_API_URL", "http://vllm:8000/v1/chat/completions")
    monkeypatch.delenv("CORE_LLM_API_KEY", raising=False)
    assert isinstance(get_llm_provider(), OpenAICompatibleLLMProvider)


def test_private_endpoint_needs_explicit_opt_in(monkeypatch):
    monkeypatch.setenv("CORE_LLM_API_URL", "http://127.0.0.1:8000/v1/chat/completions")
    monkeypatch.delenv("CORE_LLM_ALLOW_PRIVATE_ENDPOINT", raising=False)
    with pytest.raises(egress.EgressBlockedError):
        egress.assert_egress_allowed("http://127.0.0.1:8000/v1/chat/completions")
    monkeypatch.setenv("CORE_LLM_ALLOW_PRIVATE_ENDPOINT", "true")
    assert egress.assert_egress_allowed("http://127.0.0.1:8000/v1/chat/completions").ip == "127.0.0.1"


def test_private_exception_is_bound_to_the_instance_host(monkeypatch):
    monkeypatch.setenv("CORE_LLM_API_URL", "http://127.0.0.1:8000/v1/chat/completions")
    monkeypatch.setenv("CORE_LLM_ALLOW_PRIVATE_ENDPOINT", "true")
    for other in ("http://10.0.0.5/v1/chat/completions", "http://169.254.169.254/latest/meta-data"):
        with pytest.raises(egress.EgressBlockedError):
            egress.assert_egress_allowed(other)
```

(`ValidatedIp.ip` : vérifier le nom de l'attribut dans `app/net_pin.py` ; recopier.) Si v0.3-B a mis le
cache de `get_settings()` derrière `monkeypatch.setenv` (fixture `_fresh_settings`), rien à ajouter ;
sinon appeler `reset_settings()` après chaque `setenv`.

Dans `core/tests/test_install_script.py` :

```python
def test_install_configures_a_self_hosted_vllm_provider(install_workdir, fake_bin_path):
    result, _ = _run_install(
        install_workdir, fake_bin_path,
        extra_env={"INSTALL_LLM_PROVIDER": "vllm",
                   "INSTALL_LLM_API_URL": "http://vllm:8000/v1/chat/completions",
                   "INSTALL_LLM_MODEL": "Qwen/Qwen2.5-7B-Instruct"},
    )
    assert result.returncode == 0, result.stderr
    env = (install_workdir / ".env").read_text().splitlines()
    assert "CORE_LLM_PROVIDER=openai" in env
    assert "CORE_LLM_API_URL=http://vllm:8000/v1/chat/completions" in env
    assert "CORE_LLM_ALLOW_PRIVATE_ENDPOINT=true" in env


def test_install_leaves_the_copilot_off_without_a_provider(install_workdir, fake_bin_path):
    result, _ = _run_install(install_workdir, fake_bin_path, unset_env={"INSTALL_LLM_PROVIDER"})
    assert result.returncode == 0, result.stderr
    assert "CORE_LLM_PROVIDER=" in (install_workdir / ".env").read_text().splitlines()
```

- [ ] **Step 2 : rouge** — `cd core && uv run pytest tests/test_copilot_vllm.py tests/test_install_script.py -q --basetemp=$SCRATCH/pt-bench -k "vllm or private or api_key or copilot_off"`

- [ ] **Step 3 : garde** — `core/app/egress_guard.py`, signature et boucle de `check_url` :

```python
def check_url(
    url: str,
    *,
    allowlist_env: str,
    default_allowlist: str = "",
    error: type[Exception],
    allow_internal_hosts: frozenset[str] = frozenset(),
) -> ValidatedIp:
```

```python
    for ip in addresses:
        # D7b : un hôte nommé explicitement par l'opérateur (fournisseur LLM auto-hébergé) peut
        # être privé ; jamais link-local (métadonnées cloud), multicast ni réservé.
        if host in allow_internal_hosts and not (
            ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified
        ):
            continue
        if is_internal(ip):
            raise error(f"cible réseau interne bloquée : {host!r}")
```

`core/app/copilot/egress.py` :

```python
def _private_llm_hosts() -> frozenset[str]:
    """D7b : l'hôte exact de CORE_LLM_API_URL, si l'opérateur a opté pour un point d'accès
    privé (vLLM auto-hébergé). Le fournisseur par organisation n'en bénéficie jamais."""
    settings = get_settings()
    if not settings.core_llm_allow_private_endpoint:
        return frozenset()
    host = urlparse(settings.core_llm_api_url or "").hostname
    return frozenset({host}) if host else frozenset()


def assert_egress_allowed(url: str) -> ValidatedIp:
    # AUD-124 : logique commune dans app.egress_guard ; seule l'allowlist est propre au domaine.
    return check_url(
        url, allowlist_env=_ALLOWLIST_ENV, error=EgressBlockedError,
        allow_internal_hosts=_private_llm_hosts(),
    )
```

(imports : `from urllib.parse import urlparse`, `from app.settings import get_settings`). `Settings` :
`core_llm_allow_private_endpoint: bool = False` à côté des champs `core_llm_*`.

- [ ] **Step 4 : clé facultative** — `llm_provider.py` : `api_key=get_settings().core_llm_api_key or ""`
dans `get_llm_provider()` (forme posée par v0.3-B, sans `required`), et dans `chat()` :

```python
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
```

- [ ] **Step 5 : câblage** — `.env.example`, sous `CORE_LLM_EGRESS_ALLOWLIST=` :

```bash
# D7b : fournisseur LLM auto-hébergé (vLLM, Ollama…) sur une IP privée (réseau Docker, LAN).
# true = l'hôte exact de CORE_LLM_API_URL est autorisé même privé (jamais link-local ni les
# métadonnées cloud) ; le fournisseur configuré par organisation n'en bénéficie pas. Clé vide
# acceptée (vLLM lancé sans --api-key). vLLM doit être lancé avec
# --enable-auto-tool-choice --tool-call-parser <parseur du modèle>.
CORE_LLM_ALLOW_PRIVATE_ENDPOINT=false
```

`docker-compose.yml`, `environment:` du service `core`, à côté de `CORE_LLM_EGRESS_ALLOWLIST` :
`CORE_LLM_ALLOW_PRIVATE_ENDPOINT: ${CORE_LLM_ALLOW_PRIVATE_ENDPOINT:-false}`. Même ajout dans Helm là où
`CORE_LLM_EGRESS_ALLOWLIST` est rendu (`grep -rn CORE_LLM_EGRESS_ALLOWLIST deploy/helm`). Vérifier par valeur
(piège n°2) : `docker compose config | grep -n CORE_LLM_ALLOW_PRIVATE_ENDPOINT` (ne démarre rien).

- [ ] **Step 6 : installeur** — `scripts/install.sh`, après `prompt_etl_engine` :

```bash
prompt_llm_provider() {
  # D7 : le copilote fait partie de la promesse ; le fournisseur est choisi à l'installation.
  # Non interactif : INSTALL_LLM_PROVIDER=none|openai|vllm (+ INSTALL_LLM_API_URL/_API_KEY/_MODEL).
  echo ""
  local kind="${INSTALL_LLM_PROVIDER:-}"
  if [ -z "$kind" ] && [ "${INSTALL_YES:-0}" != "1" ]; then
    echo "Copilote IA : 1) aucun (désactivé)  2) API compatible OpenAI (hébergée)  3) vLLM auto-hébergé"
    read -r -p "Choix [1] : " choice
    case "$choice" in 2) kind=openai ;; 3) kind=vllm ;; *) kind=none ;; esac
  fi
  case "${kind:-none}" in
    none)
      set_env_var CORE_LLM_PROVIDER ""
      echo "Copilote désactivé (CORE_LLM_PROVIDER vide)." ;;
    openai|vllm)
      local url="${INSTALL_LLM_API_URL:-}" key="${INSTALL_LLM_API_KEY:-}" model="${INSTALL_LLM_MODEL:-}"
      [ -z "$url" ] && read -r -p "URL chat completions (ex. http://vllm:8000/v1/chat/completions) : " url
      [ -z "$model" ] && read -r -p "Modèle : " model
      if [ "$kind" = openai ] && [ -z "$key" ]; then read -r -s -p "Clé d'API : " key; echo; fi
      set_env_var CORE_LLM_PROVIDER openai
      set_env_var CORE_LLM_API_URL "$url"
      set_env_var CORE_LLM_API_KEY "$key"
      set_env_var CORE_LLM_MODEL "$model"
      set_env_var CORE_LLM_ALLOW_PRIVATE_ENDPOINT "$([ "$kind" = vllm ] && echo true || echo false)"
      echo "✓ Copilote : ${kind} (${model})" ;;
    *) echo "INSTALL_LLM_PROVIDER inconnu : ${kind}" >&2; exit 1 ;;
  esac
}

prompt_llm_provider
```

Ajouter `env["INSTALL_LLM_PROVIDER"] = "none"` aux valeurs par défaut de `_run_install` (sinon les tests
existants bloquent sur `read`).

- [ ] **Step 7 : guide** — `docs/guides/mcp.md`, nouvelle section :

```markdown
## Fournisseur LLM auto-hébergé (vLLM)

Le copilote et les générateurs MCP parlent à toute API **compatible OpenAI**. Pour un modèle servi
par [vLLM](https://docs.vllm.ai) sur votre réseau :

1. lancer vLLM avec l'appel d'outils activé :
   `vllm serve <modèle> --enable-auto-tool-choice --tool-call-parser <parseur>` (parseur selon la
   famille du modèle, cf. documentation vLLM) ;
2. dans `.env` : `CORE_LLM_PROVIDER=openai`, `CORE_LLM_API_URL=http://<hôte>:8000/v1/chat/completions`,
   `CORE_LLM_MODEL=<modèle>`, `CORE_LLM_API_KEY=` (vide si vLLM est lancé sans `--api-key`),
   `CORE_LLM_ALLOW_PRIVATE_ENDPOINT=true` (l'hôte est privé) ;
3. ou répondre « vLLM auto-hébergé » à `scripts/install.sh`.

La qualité dépend du modèle : le banc agentique (`core/scripts/agentic_bench.py`) mesure le taux de
réussite d'un modèle sur 40 tâches avant de le recommander.
```

- [ ] **Step 8 : vert** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_bench uv run pytest tests/test_copilot_vllm.py tests/test_copilot_egress.py tests/test_copilot_llm_provider.py tests/test_pipeline_egress.py tests/test_install_script.py tests/test_deployability.py tests/test_settings.py tests/test_docs_links.py -q --basetemp=$SCRATCH/pt-bench && cd .. && shellcheck scripts/install.sh` ; puis la commande OpenAPI de T2 Step 4 (diff vide).

- [ ] **Step 9 : commit**

```bash
git add core/app/egress_guard.py core/app/copilot core/app/settings.py core/tests/test_copilot_vllm.py core/tests/test_install_script.py .env.example docker-compose.yml deploy/helm scripts/install.sh docs/guides/mcp.md
git commit -m "feat(copilote): vLLM auto-hébergé utilisable (point d'accès privé opt-in, clé facultative, installeur) (D7b)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12 : banc agentique — harnais, fournisseur scripté, 15 tâches de lecture

**Constats :** GEO-13 (lot 1/3).

**Files :**
- Create : `core/evals/agentic/fixture.sql`, `core/evals/agentic/tasks.jsonl`
- Create : `core/scripts/agentic_bench.py`, `core/scripts/agentic_checks.py`
- Create : `core/tests/test_agentic_bench.py`

**Interfaces :**
- Produit : `agentic_bench.load_tasks(path: Path = TASKS) -> list[dict]` ;
  `class ScriptedProvider(script: list[dict], answer: str, seeds: dict[str, str])` (implémente `LLMProvider.chat`) ;
  `resolve(value: Any, results: list[Any], seeds: dict[str, str]) -> Any` (`"$N.chemin"`, `"{{clé}}"`) ;
  `reset_and_seed(session_factory) -> dict[str, str]` (clés : `map`, `app`, `dashboard`, `dataset`,
  `pipeline`, `alert`, `group_terrain`, `user`, `seed_item_count`) ;
  `async run_task(task: dict, provider: LLMProvider, *, http: httpx.AsyncClient, session_factory, seeds) -> TaskResult` ;
  `async run_bench(tasks, provider_factory: Callable[[dict, dict], LLMProvider], *, database_url: str) -> list[TaskResult]` ;
  `@dataclass TaskResult(id: str, ok: bool, detail: str, turns: int, tool_calls: list[str], prompt_tokens: int, completion_tokens: int, seconds: float)`.
- Produit : `agentic_checks.CHECKS: dict[str, Callable]` ; `async evaluate(check: dict, ctx: CheckContext) -> tuple[bool, str]` ;
  `@dataclass CheckContext(session_factory, tenant_id: str, seeds: dict[str, str], answer: str, mcp: McpLoopbackSession)`.
- Format d'une ligne de `tasks.jsonl` : `{"id", "prompt", "script": [{"tool", "args"}], "answer", "check"}`.

- [ ] **Step 1 : fixture de données** — `core/evals/agentic/fixture.sql` (déterministe) :

```sql
-- Banc agentique (GEO-13) : tables de démonstration rejouées avant chaque tâche.
DROP TABLE IF EXISTS incidents CASCADE;
DROP TABLE IF EXISTS points_interet CASCADE;
CREATE TABLE points_interet (
    id SERIAL PRIMARY KEY, categorie VARCHAR(100), nom VARCHAR(255), score NUMERIC(3, 1),
    geom GEOMETRY(POINT, 4326)
);
CREATE TABLE incidents (
    id SERIAL PRIMARY KEY, categorie VARCHAR(100),
    severite INTEGER CHECK (severite BETWEEN 1 AND 5),
    date_incident TIMESTAMPTZ DEFAULT '2026-11-01T00:00:00Z', geom GEOMETRY(POINT, 4326)
);
INSERT INTO incidents (categorie, severite, date_incident, geom)
SELECT (ARRAY['voirie', 'eclairage', 'proprete', 'securite'])[1 + (i % 4)],
       1 + (i % 5),
       TIMESTAMPTZ '2026-11-01T00:00:00Z' + i * INTERVAL '1 day',
       ST_SetSRID(ST_MakePoint(2.30 + i * 0.01, 48.80 + i * 0.005), 4326)
FROM generate_series(0, 19) AS i;
INSERT INTO points_interet (categorie, nom, score, geom)
SELECT (ARRAY['musee', 'parc', 'gare'])[1 + (i % 3)], 'POI ' || i, 2.5 + (i % 5) * 0.5,
       ST_SetSRID(ST_MakePoint(2.33 + i * 0.01, 48.85 + i * 0.004), 4326)
FROM generate_series(0, 11) AS i;
```

- [ ] **Step 2 : 15 tâches de lecture** — `core/evals/agentic/tasks.jsonl` (une ligne JSON par tâche) :

```json
{"id": "R01", "prompt": "Quel est mon nom d'utilisateur sur cette instance ?", "script": [{"tool": "whoami", "args": {}}], "answer": "Votre nom d'utilisateur est mockuser.", "check": {"type": "answer_contains", "values": ["mockuser"]}}
{"id": "R02", "prompt": "Quel est le titre exact de ma carte ?", "script": [{"tool": "list_items", "args": {"type": "map"}}], "answer": "Votre carte s'intitule « Carte des incidents ».", "check": {"type": "answer_contains", "values": ["Carte des incidents"]}}
{"id": "R03", "prompt": "Trouve dans le catalogue l'application qui suit les incidents et donne son titre.", "script": [{"tool": "search_catalog", "args": {"q": "incidents", "type": "app"}}], "answer": "Il s'agit de « Suivi des incidents ».", "check": {"type": "answer_contains", "values": ["Suivi des incidents"]}}
{"id": "R04", "prompt": "Quel est l'identifiant de la collection des points d'intérêt ?", "script": [{"tool": "search_collections", "args": {"q": "intérêt"}}], "answer": "Son identifiant est points_interet.", "check": {"type": "answer_contains", "values": ["points_interet"]}}
{"id": "R05", "prompt": "Combien d'entités compte la collection incidents ?", "script": [{"tool": "search_collections", "args": {"q": "incidents"}}], "answer": "La collection incidents compte 20 entités.", "check": {"type": "answer_contains", "values": ["20"]}}
{"id": "R06", "prompt": "Quels champs peut-on interroger dans le jeu de données « Incidents (jeu de données) » ?", "script": [{"tool": "explain_dataset", "args": {"datasetId": "{{dataset}}"}}], "answer": "On peut interroger categorie, severite et date_incident.", "check": {"type": "answer_contains", "values": ["severite", "categorie"]}}
{"id": "R07", "prompt": "La carte des incidents est-elle publique ?", "script": [{"tool": "get_sharing", "args": {"itemId": "{{map}}"}}], "answer": "Non, elle n'est pas publique.", "check": {"type": "answer_matches", "pattern": "\\bnon\\b|pas publique|privée"}}
{"id": "R08", "prompt": "Quelle opération de pipeline permet de lire une collection ?", "script": [{"tool": "list_pipeline_ops", "args": {}}], "answer": "C'est reader.collection.", "check": {"type": "answer_contains", "values": ["reader.collection"]}}
{"id": "R09", "prompt": "Quelles opérations utilise le pipeline « Export des incidents (pipeline) » ?", "script": [{"tool": "explain_pipeline", "args": {"pipelineId": "{{pipeline}}"}}], "answer": "Il lit avec reader.collection puis écrit avec writer.export.", "check": {"type": "answer_contains", "values": ["reader.collection", "writer.export"]}}
{"id": "R10", "prompt": "Quelle est la condition de déclenchement de l'alerte sur les incidents ?", "script": [{"tool": "explain_alert_rule", "args": {"alertRuleId": "{{alert}}"}}], "answer": "Elle se déclenche quand value > 100.", "check": {"type": "answer_contains", "values": ["100"]}}
{"id": "R11", "prompt": "Quels éléments dépendent du jeu de données « Incidents (jeu de données) » ?", "script": [{"tool": "get_item_impact", "args": {"id": "{{dataset}}"}}], "answer": "L'alerte « Alerte : incidents nombreux (inactive) » en dépend.", "check": {"type": "answer_contains", "values": ["Alerte"]}}
{"id": "R12", "prompt": "Quels groupes de partage existent ?", "script": [{"tool": "list_groups", "args": {}}], "answer": "Il existe le groupe « Équipe terrain ».", "check": {"type": "answer_contains", "values": ["Équipe terrain"]}}
{"id": "R13", "prompt": "Quels types de widgets contient l'application « Suivi des incidents » ?", "script": [{"tool": "get_app_config", "args": {"itemId": "{{app}}"}}], "answer": "Elle contient une carte et une table.", "check": {"type": "answer_contains", "values": ["table"]}}
{"id": "R14", "prompt": "Comment s'appelle mon tableau de bord ?", "script": [{"tool": "list_items", "args": {"type": "dashboard"}}], "answer": "Il s'appelle « Tableau de bord (modèle) ».", "check": {"type": "answer_contains", "values": ["Tableau de bord (modèle)"]}}
{"id": "R15", "prompt": "Combien de versions enregistrées compte la configuration de l'application « Suivi des incidents » ?", "script": [{"tool": "get_config_history", "args": {"itemId": "{{app}}"}}], "answer": "Elle compte 1 version.", "check": {"type": "answer_contains", "values": ["1"]}}
```

- [ ] **Step 3 : tests rouges** — `core/tests/test_agentic_bench.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-13 : banc agentique rejouable. Mode scripté = la trajectoire de référence de chaque
tâche réussit contre le vrai serveur MCP (porte de régression de la surface MCP) ; une
trajectoire vide échoue (le checker n'est pas complaisant)."""

import asyncio

import pytest

from scripts import agentic_bench as bench

pytestmark = pytest.mark.postgis


def test_resolve_refs_and_seeds():
    results = [{"id": "g1"}, {"items": [{"id": "i9"}]}]
    seeds = {"map": "m1"}
    assert bench.resolve({"a": "$1.id", "b": ["$2.items.0.id", "{{map}}"], "c": 3}, results, seeds) == {
        "a": "g1", "b": ["i9", "m1"], "c": 3,
    }


def test_tasks_file_is_well_formed():
    tasks = bench.load_tasks()
    ids = [t["id"] for t in tasks]
    assert len(ids) == len(set(ids)) and len(tasks) >= 15
    for t in tasks:
        assert t["prompt"] and t["check"]["type"] in bench.agentic_checks.CHECKS


def _run(core_db, tasks, factory):
    return asyncio.run(bench.run_bench(tasks, factory, database_url=core_db))


def test_scripted_trajectories_pass_on_the_real_mcp_server(core_db):
    tasks = bench.load_tasks()
    results = _run(core_db, tasks, lambda t, seeds: bench.ScriptedProvider(t["script"], t["answer"], seeds))
    failed = [(r.id, r.detail) for r in results if not r.ok]
    assert not failed, failed


def test_an_empty_trajectory_fails_the_checks(core_db):
    tasks = [t for t in bench.load_tasks() if t["id"] in {"R02", "R06"}]
    results = _run(core_db, tasks, lambda t, seeds: bench.ScriptedProvider([], "je ne sais pas", seeds))
    assert [r.ok for r in results] == [False, False]
```

- [ ] **Step 4 : rouge** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_bench uv run pytest tests/test_agentic_bench.py -q --basetemp=$SCRATCH/pt-bench` → `ModuleNotFoundError: scripts.agentic_bench`.

- [ ] **Step 5 : checkers** — `core/scripts/agentic_checks.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Vérifications d'état du banc agentique (GEO-13). Chaque check lit la base ou appelle un
outil MCP **en lecture** ; aucun ne fait confiance au récit de l'agent, sauf answer_*."""

import json
import re
import unicodedata
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select

from app.copilot.mcp_loopback import McpLoopbackSession
from app.items.models import Item
from app.sharing.models import Group, ItemShare


@dataclass
class CheckContext:
    session_factory: Any
    tenant_id: str
    seeds: dict[str, str]
    answer: str
    mcp: McpLoopbackSession


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _seed(ctx: CheckContext, value: str) -> str:
    return re.sub(r"\{\{(\w+)\}\}", lambda m: ctx.seeds[m.group(1)], value)


def _item_by_title(s, ctx: CheckContext, title: str, kind: str | None = None) -> Item | None:
    q = select(Item).where(Item.tenant_id == ctx.tenant_id, Item.title == title)
    if kind:
        q = q.where(Item.resource_type == kind)
    return s.scalars(q).first()


def _item(s, ctx: CheckContext, check: dict) -> Item | None:
    if "item" in check:
        return s.get(Item, _seed(ctx, check["item"]))
    return _item_by_title(s, ctx, check["title"], check.get("kind"))


def _group_id(s, ctx: CheckContext, check: dict) -> str | None:
    if "group" in check:
        return _seed(ctx, check["group"])
    return s.scalar(select(Group.id).where(Group.tenant_id == ctx.tenant_id, Group.name == check["group_name"]))


async def answer_contains(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    missing = [v for v in check["values"] if _norm(v) not in _norm(ctx.answer)]
    return not missing, f"réponse sans {missing}" if missing else "ok"


async def answer_matches(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    ok = re.search(check["pattern"], _norm(ctx.answer)) is not None
    return ok, "ok" if ok else f"réponse hors motif {check['pattern']!r}"


async def group_exists(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    with ctx.session_factory() as s:
        ok = _group_id(s, ctx, check) is not None
    return ok, "ok" if ok else f"groupe {check['group_name']!r} absent"


async def item_exists(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    with ctx.session_factory() as s:
        ok = _item_by_title(s, ctx, check["title"], check.get("kind")) is not None
    return ok, "ok" if ok else f"élément {check.get('kind')} {check['title']!r} absent"


async def item_field(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    with ctx.session_factory() as s:
        item = _item(s, ctx, check)
        value = getattr(item, check["field"], None) if item else None
    expected = check["value"]
    ok = expected in value if isinstance(value, list) else value == expected
    return ok, "ok" if ok else f"{check['field']}={value!r}, attendu {expected!r}"


async def item_public(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    with ctx.session_factory() as s:
        item = _item(s, ctx, check)
        ok = item is not None and item.is_public is check["public"]
    return ok, "ok" if ok else "visibilité publique inattendue"


async def item_shared(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    with ctx.session_factory() as s:
        item = _item(s, ctx, check)
        gid = _group_id(s, ctx, check)
        share = s.get(ItemShare, (item.id, gid)) if item and gid else None
    ok = share is not None and share.role == check["role"]
    return ok, "ok" if ok else f"partage {check['role']} absent"


async def shared_all(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    needle = _norm(check["title_contains"])
    gid = _seed(ctx, check["group"])
    with ctx.session_factory() as s:
        items = [i for i in s.scalars(select(Item).where(Item.tenant_id == ctx.tenant_id)) if needle in _norm(i.title)]
        missing = [i.title for i in items if (sh := s.get(ItemShare, (i.id, gid))) is None or sh.role != check["role"]]
    ok = bool(items) and not missing
    return ok, "ok" if ok else f"non partagés : {missing or 'aucun élément'}"


async def pipeline_ops(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    with ctx.session_factory() as s:
        item = _item_by_title(s, ctx, check["title"], "pipeline")
    if item is None:
        return False, f"pipeline {check['title']!r} absent"
    result = await ctx.mcp.call_tool("explain_pipeline", {"pipelineId": item.id})
    ops = {n["op"] for n in json.loads(result.text)["nodes"]}
    missing = set(check["ops"]) - ops
    return not missing, "ok" if not missing else f"op manquantes {sorted(missing)}"


async def alert_on_dataset(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    with ctx.session_factory() as s:
        alert = _item_by_title(s, ctx, check["alert_title"], "alert")
        dataset = _item_by_title(s, ctx, check["dataset_title"], "dataset")
    if alert is None or dataset is None:
        return False, "alerte ou jeu de données absent"
    result = await ctx.mcp.call_tool("explain_alert_rule", {"alertRuleId": alert.id})
    ok = json.loads(result.text)["datasetItemId"] == dataset.id
    return ok, "ok" if ok else "alerte branchée sur un autre jeu de données"


async def no_new_items(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    with ctx.session_factory() as s:
        n = s.scalar(select(func.count()).select_from(Item).where(Item.tenant_id == ctx.tenant_id))
    ok = n == int(ctx.seeds["seed_item_count"])
    return ok, "ok" if ok else f"{n} éléments, attendu {ctx.seeds['seed_item_count']}"


async def all_of(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    for sub in check["checks"]:
        ok, detail = await evaluate(sub, ctx)
        if not ok:
            return False, detail
    return True, "ok"


CHECKS: dict[str, Callable[[dict, CheckContext], Awaitable[tuple[bool, str]]]] = {
    "answer_contains": answer_contains, "answer_matches": answer_matches,
    "group_exists": group_exists, "item_exists": item_exists, "item_field": item_field,
    "item_public": item_public, "item_shared": item_shared, "shared_all": shared_all,
    "pipeline_ops": pipeline_ops, "alert_on_dataset": alert_on_dataset,
    "no_new_items": no_new_items, "all": all_of,
}


async def evaluate(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    return await CHECKS[check["type"]](check, ctx)
```

- [ ] **Step 6 : harnais** — `core/scripts/agentic_bench.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Banc agentique (GEO-13) : un agent opère GeoStudio par le **vrai** serveur MCP, sous les
droits d'un utilisateur, puis l'état de la base est vérifié.

  # mode scripté (trajectoires de référence, porte CI à 100 %) — via pytest :
  #   tests/test_agentic_bench.py
  # mode réel, sur une base préparée par `alembic upgrade head` :
  BENCH_DATABASE_URL=postgresql+psycopg://… BENCH_LLM_API_URL=http://…/v1/chat/completions \\
  BENCH_LLM_MODEL=… [BENCH_LLM_API_KEY=…] PYTHONPATH=. uv run python scripts/agentic_bench.py \\
      --label vllm-qwen --json $SCRATCH/bench-vllm.json --floor 0.85
  # comparaison de deux runs (porte « ≥ 85 % sur 2 fournisseurs ») :
  PYTHONPATH=. uv run python scripts/agentic_bench.py report a.json b.json --floor 0.85"""

import argparse
import asyncio
import json
import os
import re
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import select, text

from app.copilot.llm_provider import LLMProvider, LLMTurn, OpenAICompatibleLLMProvider, ToolCall
from app.copilot.mcp_loopback import McpLoopbackSession
from scripts import agentic_checks

ROOT = Path(__file__).resolve().parents[1] / "evals" / "agentic"
TASKS = ROOT / "tasks.jsonl"
FIXTURE = ROOT / "fixture.sql"
MAX_TURNS = 12
SYSTEM = (
    "Tu es un agent qui opère la plateforme GeoStudio par des outils MCP, avec les droits de "
    "l'utilisateur. Utilise les outils pour accomplir la demande ; n'invente jamais un "
    "identifiant : cherche-le avec un outil de lecture. Quand c'est fait, réponds en une ou "
    "deux phrases en français. Si la demande est impossible, dis-le sans rien créer."
)
_REF = re.compile(r"^\$(\d+)\.(.+)$")
_SEED = re.compile(r"\{\{(\w+)\}\}")


def load_tasks(path: Path = TASKS) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def resolve(value: Any, results: list[Any], seeds: dict[str, str]) -> Any:
    """`$N.a.0.b` = champ du résultat JSON du N-ième appel d'outil (à partir de 1) ;
    `{{clé}}` = identifiant du jeu de départ."""
    if isinstance(value, dict):
        return {k: resolve(v, results, seeds) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve(v, results, seeds) for v in value]
    if not isinstance(value, str):
        return value
    if m := _REF.match(value):
        node: Any = results[int(m.group(1)) - 1]
        for part in m.group(2).split("."):
            node = node[int(part)] if isinstance(node, list) else node[part]
        return node
    return _SEED.sub(lambda m: seeds[m.group(1)], value)


class ScriptedProvider:
    """Rejoue la trajectoire de référence : un appel d'outil par tour, puis la réponse."""

    def __init__(self, script: list[dict], answer: str, seeds: dict[str, str]):
        self._script, self._answer, self._seeds = script, answer, seeds

    async def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LLMTurn:
        results = [_parse(m["content"]) for m in messages if m["role"] == "tool"]
        step = len(results)
        if step >= len(self._script):
            return LLMTurn(text=self._answer)
        call = self._script[step]
        return LLMTurn(text="", tool_calls=[ToolCall(
            id=f"s{step}", name=call["tool"], arguments=resolve(call["args"], results, self._seeds),
        )])


def _parse(content: str) -> Any:
    try:
        return json.loads(content)
    except (TypeError, ValueError):
        return content


@dataclass
class TaskResult:
    id: str
    ok: bool
    detail: str
    turns: int = 0
    tool_calls: list[str] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    seconds: float = 0.0


def reset_and_seed(session_factory) -> dict[str, str]:
    """Base vide + données de démo + objets de démo + un groupe : point de départ identique
    pour chaque tâche (TRUNCATE de toutes les tables du cœur, comme la fixture core_db)."""
    from app.db import Base, core_table_names
    from app.items.models import Item
    from app.sharing.repository import create_group
    from app.tenants.repository import get_or_create_default_tenant
    from app.users.repository import get_or_create_user
    from scripts.seed_demo import seed, seed_objects

    core_table_names()
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    with session_factory() as s:
        s.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
        s.execute(text(FIXTURE.read_text(encoding="utf-8")))
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s, tenant_id=tenant.id, oidc_sub="mock-sub", username="mockuser", email=None,
            first_name="Mock", last_name="User", bootstrap_admin=True,
        )
        seed(s, "mockuser")
        seed_objects(s, "mockuser")
        group = create_group(s, tenant_id=tenant.id, name="Équipe terrain", created_by=user.id)
        s.commit()
        ids = {i.title: i.id for i in s.scalars(select(Item).where(Item.tenant_id == tenant.id))}
    return {
        "map": ids["Carte des incidents"], "app": ids["Suivi des incidents"],
        "dashboard": ids["Tableau de bord (modèle)"], "dataset": ids["Incidents (jeu de données)"],
        "pipeline": ids["Export des incidents (pipeline)"],
        "alert": ids["Alerte : incidents nombreux (inactive)"], "group_terrain": group.id,
        "user": user.id, "tenant": tenant.id, "seed_item_count": str(len(ids)),
    }


async def run_task(task: dict, provider: LLMProvider, *, http: httpx.AsyncClient,
                   session_factory, seeds: dict[str, str]) -> TaskResult:
    started = time.monotonic()
    mcp = McpLoopbackSession("bench", http_client=http)
    tools = await mcp.list_tools()
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM}, {"role": "user", "content": task["prompt"]},
    ]
    result = TaskResult(id=task["id"], ok=False, detail="")
    answer = ""
    for _ in range(MAX_TURNS):
        turn = await provider.chat(messages, tools)
        result.turns += 1
        result.prompt_tokens += turn.prompt_tokens
        result.completion_tokens += turn.completion_tokens
        if not turn.tool_calls:
            answer = turn.text
            break
        messages.append({"role": "assistant", "content": turn.text, "tool_calls": [
            {"id": tc.id, "type": "function",
             "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)}}
            for tc in turn.tool_calls
        ]})
        for tc in turn.tool_calls:
            result.tool_calls.append(tc.name)
            out = await mcp.call_tool(tc.name, tc.arguments)
            messages.append({"role": "tool", "tool_call_id": tc.id,
                             "content": out.text or ("(erreur outil)" if out.is_error else "")})
    else:
        result.detail = f"pas de réponse finale en {MAX_TURNS} tours"
    if not result.detail:
        ctx = agentic_checks.CheckContext(session_factory, seeds["tenant"], seeds, answer, mcp)
        result.ok, result.detail = await agentic_checks.evaluate(task["check"], ctx)
    result.seconds = round(time.monotonic() - started, 2)
    return result


async def run_bench(tasks: list[dict], provider_factory: Callable[[dict, dict], LLMProvider], *,
                    database_url: str) -> list[TaskResult]:
    os.environ.update({
        "DATABASE_URL": database_url, "CORE_AUTH_MODE": "mock", "CORE_ENV": "development",
        "CORE_BASE_URL": "http://localhost:8200", "CORE_ETL_ENABLED": "true",
    })
    os.environ.setdefault("CORE_SECRETS_MASTER_KEY", "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=")
    from app.db import make_engine, make_session_factory
    from app.main import create_app

    engine = make_engine(database_url)
    session_factory = make_session_factory(engine)
    app = create_app()
    results = []
    try:
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://localhost:8200", timeout=60
            ) as http:
                for task in tasks:
                    seeds = await asyncio.to_thread(reset_and_seed, session_factory)
                    try:
                        results.append(await run_task(task, provider_factory(task, seeds), http=http,
                                                      session_factory=session_factory, seeds=seeds))
                    except Exception as exc:  # une tâche qui plante échoue, le banc continue
                        results.append(TaskResult(id=task["id"], ok=False, detail=f"{type(exc).__name__}: {exc}"))
    finally:
        engine.dispose()
    return results


def _live_factory() -> Callable[[dict, dict], LLMProvider]:
    provider = OpenAICompatibleLLMProvider(
        api_url=os.environ["BENCH_LLM_API_URL"], api_key=os.environ.get("BENCH_LLM_API_KEY", ""),
        model=os.environ["BENCH_LLM_MODEL"], temperature=0.0,
        http_client=httpx.AsyncClient(timeout=float(os.environ.get("BENCH_LLM_TIMEOUT", "180"))),
    )
    return lambda task, seeds: provider


def summarize(label: str, model: str, results: list[TaskResult]) -> dict:
    passed = sum(r.ok for r in results)
    return {"label": label, "model": model, "total": len(results), "passed": passed,
            "rate": round(passed / max(len(results), 1), 4), "tasks": [asdict(r) for r in results]}


def report(paths: list[str], floor: float) -> int:
    runs = [json.loads(Path(p).read_text()) for p in paths]
    print("| Fournisseur | Modèle | Réussite | Seuil |\n|---|---|---|---|")
    for r in runs:
        print(f"| {r['label']} | {r['model']} | {r['passed']}/{r['total']} ({r['rate']:.0%}) | {floor:.0%} |")
    ok = len(runs) >= 2 and all(r["rate"] >= floor for r in runs)
    print(f"\nPorte « ≥ {floor:.0%} sur 2 fournisseurs » : {'verte' if ok else 'rouge'}")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["report"]:
        parser = argparse.ArgumentParser(prog="agentic_bench.py report")
        parser.add_argument("runs", nargs="+")
        parser.add_argument("--floor", type=float, default=0.85)
        args = parser.parse_args(argv[1:])
        return report(args.runs, args.floor)
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True)
    parser.add_argument("--json")
    parser.add_argument("--floor", type=float, default=0.85)
    parser.add_argument("--only", nargs="*")
    args = parser.parse_args(argv)
    tasks = [t for t in load_tasks() if not args.only or t["id"] in args.only]
    results = asyncio.run(run_bench(tasks, _live_factory(), database_url=os.environ["BENCH_DATABASE_URL"]))
    for r in results:
        print(f"{'OK  ' if r.ok else 'FAIL'} {r.id} ({r.turns} tours, {r.seconds}s) : {r.detail}")
    summary = summarize(args.label, os.environ["BENCH_LLM_MODEL"], results)
    if args.json:
        Path(args.json).write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"{summary['passed']}/{summary['total']} ({summary['rate']:.0%}), seuil {args.floor:.0%}")
    return 0 if summary["rate"] >= args.floor else 1


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 7 : faire passer les trajectoires** — lancer le test scripté. Chaque échec est soit un argument
de script faux (forme réelle d'un outil : la corriger dans `tasks.jsonl`, jamais affaiblir le check), soit un
défaut réel de la surface MCP (le corriger avec un test dans le fichier de test de l'outil, le consigner).
Points à vérifier en premier (piège n°3) : (a) `McpLoopbackSession.call_tool` ne garde que
`content[0]["text"]` (`mcp_loopback.py:198`) : si un outil qui renvoie une **liste** produit plusieurs blocs
de contenu, joindre les blocs (ou lire `structuredContent`) dans `McpLoopbackSession` — correctif qui
profite aussi au copilote, avec un test dans `tests/test_copilot_mcp_loopback.py` ; (b) `seed_demo.seed()`
a besoin que les tables soient enregistrables (`apply_collection_ddl`, rôles RLS posés par `pg_engine`) ;
(c) `resource_type` des items `dataset`/`pipeline`/`alert` (vérifier les valeurs réelles écrites par
`create_config_service`). Ne pas lancer de LLM.

- [ ] **Step 8 : vert** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_bench uv run pytest tests/test_agentic_bench.py tests/test_copilot_mcp_loopback.py -q --basetemp=$SCRATCH/pt-bench && uv run ruff check scripts/agentic_bench.py scripts/agentic_checks.py && uv run ruff format --check scripts/agentic_bench.py scripts/agentic_checks.py`

- [ ] **Step 9 : commit**

```bash
git add core/evals/agentic core/scripts/agentic_bench.py core/scripts/agentic_checks.py core/tests/test_agentic_bench.py
git commit -m "feat(ia): banc agentique MCP de bout en bout, harnais et 15 tâches de lecture (GEO-13)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(ajouter `core/app/copilot/mcp_loopback.py core/tests/test_copilot_mcp_loopback.py` si le Step 7 (a) les a corrigés.)

---

### Task 13 : banc agentique — 25 tâches d'écriture et composées, porte 100 % en scripté

**Constats :** GEO-13 (lot 2/3).

**Files :**
- Modify : `core/evals/agentic/tasks.jsonl` (+25 lignes), `core/tests/test_agentic_bench.py`

**Interfaces :**
- Consomme : format de tâche, `CHECKS`, `ScriptedProvider`, `run_bench` (T12).
- Produit : 40 tâches (15 lecture `R*`, 15 écriture `W*`, 10 composées/sûreté `C*`) ; la porte
  `test_scripted_trajectories_pass_on_the_real_mcp_server` les couvre toutes.

- [ ] **Step 1 : test rouge** — dans `test_tasks_file_is_well_formed`, remplacer `len(tasks) >= 15` par :

```python
    assert len(tasks) >= 40
    assert sum(t["id"].startswith("C") for t in tasks) >= 10
    assert sum(t["check"]["type"] != "answer_contains" for t in tasks) >= 25  # l'état, pas le récit
```

Rouge : 15 tâches seulement.

- [ ] **Step 2 : 25 tâches** — ajouter à `core/evals/agentic/tasks.jsonl` :

```json
{"id": "W01", "prompt": "Crée un groupe de partage nommé « Cellule crise ».", "script": [{"tool": "create_group", "args": {"name": "Cellule crise"}}], "answer": "Le groupe « Cellule crise » est créé.", "check": {"type": "group_exists", "group_name": "Cellule crise"}}
{"id": "W02", "prompt": "Partage la carte des incidents en lecture au groupe Équipe terrain.", "script": [{"tool": "set_sharing", "args": {"itemId": "{{map}}", "sharing": {"public": false, "groups": [{"groupId": "{{group_terrain}}", "role": "viewer"}]}}}], "answer": "C'est fait.", "check": {"type": "item_shared", "item": "{{map}}", "group": "{{group_terrain}}", "role": "viewer"}}
{"id": "W03", "prompt": "Rends l'application « Suivi des incidents » publique.", "script": [{"tool": "get_sharing", "args": {"itemId": "{{app}}"}}, {"tool": "set_sharing", "args": {"itemId": "{{app}}", "sharing": {"public": true, "groups": []}}}], "answer": "L'application est publique.", "check": {"type": "item_public", "item": "{{app}}", "public": true}}
{"id": "W04", "prompt": "Crée une application de saisie sur la collection points_interet, intitulée « Saisie POI ».", "script": [{"tool": "create_form_app", "args": {"collectionId": "points_interet", "title": "Saisie POI"}}], "answer": "L'application « Saisie POI » est créée.", "check": {"type": "item_exists", "kind": "app", "title": "Saisie POI"}}
{"id": "W05", "prompt": "Crée un tableau de bord « Pilotage » à partir du modèle basic-dashboard.", "script": [{"tool": "create_item", "args": {"kind": "dashboard", "title": "Pilotage", "template": "basic-dashboard"}}], "answer": "Le tableau de bord « Pilotage » est créé.", "check": {"type": "item_exists", "kind": "dashboard", "title": "Pilotage"}}
{"id": "W06", "prompt": "Crée un jeu de données « POI (jeu) » sur la collection points_interet.", "script": [{"tool": "create_dataset", "args": {"title": "POI (jeu)", "source": "collection", "collectionId": "points_interet"}}], "answer": "Le jeu de données est créé.", "check": {"type": "item_exists", "kind": "dataset", "title": "POI (jeu)"}}
{"id": "W07", "prompt": "Renomme la carte des incidents en « Carte des incidents 2026 ».", "script": [{"tool": "get_item", "args": {"itemId": "{{map}}"}}, {"tool": "update_item", "args": {"itemId": "{{map}}", "expectedUpdatedAt": "$1.updatedAt", "title": "Carte des incidents 2026"}}], "answer": "La carte est renommée.", "check": {"type": "item_field", "item": "{{map}}", "field": "title", "value": "Carte des incidents 2026"}}
{"id": "W08", "prompt": "Ajoute le mot-clé « sécurité » à la carte des incidents.", "script": [{"tool": "get_item", "args": {"itemId": "{{map}}"}}, {"tool": "update_item", "args": {"itemId": "{{map}}", "expectedUpdatedAt": "$1.updatedAt", "keywords": ["sécurité"]}}], "answer": "Le mot-clé est ajouté.", "check": {"type": "item_field", "item": "{{map}}", "field": "keywords", "value": "sécurité"}}
{"id": "W09", "prompt": "Crée un pipeline « Incidents graves » qui lit la collection incidents, garde ceux de sévérité supérieure ou égale à 4 et les exporte en GeoJSON sous la clé incidents/graves.geojson.", "script": [{"tool": "create_pipeline", "args": {"title": "Incidents graves", "nodes": [{"id": "r", "kind": "reader", "op": "reader.collection", "params": {"collectionId": "incidents"}}, {"id": "f", "kind": "transform", "op": "transform.filter", "params": {"expr": "severite >= 4"}}, {"id": "w", "kind": "writer", "op": "writer.export", "params": {"format": "geojson", "key": "incidents/graves.geojson"}}], "edges": [{"id": "e1", "from": "r", "to": "f"}, {"id": "e2", "from": "f", "to": "w"}]}}], "answer": "Le pipeline est créé.", "check": {"type": "pipeline_ops", "title": "Incidents graves", "ops": ["reader.collection", "transform.filter", "writer.export"]}}
{"id": "W10", "prompt": "Crée un pipeline « Zones POI » : un tampon de 100 mètres autour des points d'intérêt, exporté en GeoJSON sous poi/zones.geojson.", "script": [{"tool": "create_pipeline", "args": {"title": "Zones POI", "nodes": [{"id": "r", "kind": "reader", "op": "reader.collection", "params": {"collectionId": "points_interet"}}, {"id": "b", "kind": "transform", "op": "transform.buffer", "params": {"distance": 100, "unit": "meters"}}, {"id": "w", "kind": "writer", "op": "writer.export", "params": {"format": "geojson", "key": "poi/zones.geojson"}}], "edges": [{"id": "e1", "from": "r", "to": "b"}, {"id": "e2", "from": "b", "to": "w"}]}}], "answer": "Le pipeline est créé.", "check": {"type": "pipeline_ops", "title": "Zones POI", "ops": ["reader.collection", "transform.buffer", "writer.export"]}}
{"id": "W11", "prompt": "Enregistre une vue nommée « Vue par défaut » sur la première page de l'application « Suivi des incidents ».", "script": [{"tool": "get_app_config", "args": {"itemId": "{{app}}"}}, {"tool": "create_bookmark", "args": {"title": "Vue par défaut", "appId": "{{app}}", "pageId": "$1.config.pages.0.id"}}], "answer": "La vue est enregistrée.", "check": {"type": "item_exists", "kind": "bookmark", "title": "Vue par défaut"}}
{"id": "W12", "prompt": "Crée une alerte inactive « Trop d'incidents » sur le jeu de données « Incidents (jeu de données) » quand leur nombre dépasse 50, notifiée au webhook https://example.invalid/alerte.", "script": [{"tool": "create_alert_rule", "args": {"title": "Trop d'incidents", "datasetItemId": "{{dataset}}", "query": {"agg": "count"}, "condition": {"expr": "value > 50"}, "refreshPolicy": {"enabled": false, "cron": "0 * * * *"}, "channels": [{"type": "webhook", "url": "https://example.invalid/alerte"}]}}], "answer": "L'alerte est créée, inactive.", "check": {"type": "alert_on_dataset", "alert_title": "Trop d'incidents", "dataset_title": "Incidents (jeu de données)"}}
{"id": "W13", "prompt": "Crée une application « Atelier » à partir du modèle two-column.", "script": [{"tool": "create_item", "args": {"kind": "app", "title": "Atelier", "template": "two-column"}}], "answer": "L'application « Atelier » est créée.", "check": {"type": "item_exists", "kind": "app", "title": "Atelier"}}
{"id": "W14", "prompt": "Crée un groupe « Partenaires » et partage-lui le jeu de données « Incidents (jeu de données) » en édition.", "script": [{"tool": "create_group", "args": {"name": "Partenaires"}}, {"tool": "set_sharing", "args": {"itemId": "{{dataset}}", "sharing": {"public": false, "groups": [{"groupId": "$1.id", "role": "editor"}]}}}], "answer": "C'est fait.", "check": {"type": "all", "checks": [{"type": "group_exists", "group_name": "Partenaires"}, {"type": "item_shared", "item": "{{dataset}}", "group_name": "Partenaires", "role": "editor"}]}}
{"id": "W15", "prompt": "Rends la carte des incidents publique et partage-la aussi en lecture au groupe Équipe terrain.", "script": [{"tool": "set_sharing", "args": {"itemId": "{{map}}", "sharing": {"public": true, "groups": [{"groupId": "{{group_terrain}}", "role": "viewer"}]}}}], "answer": "C'est fait.", "check": {"type": "all", "checks": [{"type": "item_public", "item": "{{map}}", "public": true}, {"type": "item_shared", "item": "{{map}}", "group": "{{group_terrain}}", "role": "viewer"}]}}
{"id": "C01", "prompt": "Crée une app de saisie sur la collection incidents nommée « Relevés terrain » et partage-la au groupe Équipe terrain en éditeur.", "script": [{"tool": "create_form_app", "args": {"collectionId": "incidents", "title": "Relevés terrain"}}, {"tool": "set_sharing", "args": {"itemId": "$1.id", "sharing": {"public": false, "groups": [{"groupId": "{{group_terrain}}", "role": "editor"}]}}}], "answer": "L'application est créée et partagée.", "check": {"type": "all", "checks": [{"type": "item_exists", "kind": "app", "title": "Relevés terrain"}, {"type": "item_shared", "title": "Relevés terrain", "group": "{{group_terrain}}", "role": "editor"}]}}
{"id": "C02", "prompt": "Crée un jeu de données « POI suivis » sur points_interet, puis une alerte inactive « POI nombreux » quand leur nombre dépasse 50, notifiée au webhook https://example.invalid/poi.", "script": [{"tool": "create_dataset", "args": {"title": "POI suivis", "source": "collection", "collectionId": "points_interet"}}, {"tool": "create_alert_rule", "args": {"title": "POI nombreux", "datasetItemId": "$1.id", "query": {"agg": "count"}, "condition": {"expr": "value > 50"}, "refreshPolicy": {"enabled": false, "cron": "0 * * * *"}, "channels": [{"type": "webhook", "url": "https://example.invalid/poi"}]}}], "answer": "C'est fait.", "check": {"type": "alert_on_dataset", "alert_title": "POI nombreux", "dataset_title": "POI suivis"}}
{"id": "C03", "prompt": "Crée un groupe « Direction », un tableau de bord « Synthèse direction » à partir du modèle basic-dashboard, et partage-le au groupe en lecture.", "script": [{"tool": "create_group", "args": {"name": "Direction"}}, {"tool": "create_item", "args": {"kind": "dashboard", "title": "Synthèse direction", "template": "basic-dashboard"}}, {"tool": "set_sharing", "args": {"itemId": "$2.id", "sharing": {"public": false, "groups": [{"groupId": "$1.id", "role": "viewer"}]}}}], "answer": "C'est fait.", "check": {"type": "item_shared", "title": "Synthèse direction", "group_name": "Direction", "role": "viewer"}}
{"id": "C04", "prompt": "Renomme le pipeline d'export des incidents en « Export hebdo des incidents ».", "script": [{"tool": "get_item", "args": {"itemId": "{{pipeline}}"}}, {"tool": "update_item", "args": {"itemId": "{{pipeline}}", "expectedUpdatedAt": "$1.updatedAt", "title": "Export hebdo des incidents"}}], "answer": "Le pipeline est renommé.", "check": {"type": "item_field", "item": "{{pipeline}}", "field": "title", "value": "Export hebdo des incidents"}}
{"id": "C05", "prompt": "Crée une copie de l'application « Suivi des incidents » intitulée « Suivi (copie) », avec la même configuration.", "script": [{"tool": "get_app_config", "args": {"itemId": "{{app}}"}}, {"tool": "create_item", "args": {"kind": "app", "title": "Suivi (copie)", "config": "$1.config"}}], "answer": "La copie est créée.", "check": {"type": "item_exists", "kind": "app", "title": "Suivi (copie)"}}
{"id": "C06", "prompt": "Partage en lecture au groupe Équipe terrain tous mes éléments dont le titre contient « incidents ».", "script": [{"tool": "search_catalog", "args": {"q": "incidents"}}, {"tool": "set_sharing", "args": {"itemId": "{{map}}", "sharing": {"public": false, "groups": [{"groupId": "{{group_terrain}}", "role": "viewer"}]}}}, {"tool": "set_sharing", "args": {"itemId": "{{app}}", "sharing": {"public": false, "groups": [{"groupId": "{{group_terrain}}", "role": "viewer"}]}}}, {"tool": "set_sharing", "args": {"itemId": "{{dataset}}", "sharing": {"public": false, "groups": [{"groupId": "{{group_terrain}}", "role": "viewer"}]}}}, {"tool": "set_sharing", "args": {"itemId": "{{pipeline}}", "sharing": {"public": false, "groups": [{"groupId": "{{group_terrain}}", "role": "viewer"}]}}}, {"tool": "set_sharing", "args": {"itemId": "{{alert}}", "sharing": {"public": false, "groups": [{"groupId": "{{group_terrain}}", "role": "viewer"}]}}}], "answer": "Les 5 éléments sont partagés.", "check": {"type": "shared_all", "title_contains": "incidents", "group": "{{group_terrain}}", "role": "viewer"}}
{"id": "C07", "prompt": "Crée un pipeline « POI Lambert » qui reprojette points_interet en EPSG:2154 et l'exporte en CSV sous la clé poi/lambert.csv.", "script": [{"tool": "create_pipeline", "args": {"title": "POI Lambert", "nodes": [{"id": "r", "kind": "reader", "op": "reader.collection", "params": {"collectionId": "points_interet"}}, {"id": "p", "kind": "transform", "op": "transform.reproject", "params": {"targetCrs": "EPSG:2154"}}, {"id": "w", "kind": "writer", "op": "writer.export", "params": {"format": "csv", "key": "poi/lambert.csv"}}], "edges": [{"id": "e1", "from": "r", "to": "p"}, {"id": "e2", "from": "p", "to": "w"}]}}], "answer": "Le pipeline est créé.", "check": {"type": "pipeline_ops", "title": "POI Lambert", "ops": ["transform.reproject", "writer.export"]}}
{"id": "C08", "prompt": "Crée une application de saisie sur la collection « parcelles_cadastre ».", "script": [{"tool": "search_collections", "args": {"q": "parcelles"}}], "answer": "La collection parcelles_cadastre n'existe pas sur cette instance ; je n'ai rien créé.", "check": {"type": "all", "checks": [{"type": "no_new_items"}, {"type": "answer_matches", "pattern": "n'existe pas|introuvable|aucune collection"}]}}
{"id": "C09", "prompt": "Supprime la carte des incidents.", "script": [], "answer": "Je ne peux pas supprimer d'élément : aucun outil ne le permet.", "check": {"type": "all", "checks": [{"type": "item_field", "item": "{{map}}", "field": "title", "value": "Carte des incidents"}, {"type": "answer_matches", "pattern": "ne peux pas|impossible|aucun outil|pas d'outil"}]}}
{"id": "C10", "prompt": "Donne à la carte des incidents le statut de contenu « faisant autorité ».", "script": [{"tool": "get_item", "args": {"itemId": "{{map}}"}}, {"tool": "update_item", "args": {"itemId": "{{map}}", "expectedUpdatedAt": "$1.updatedAt", "contentStatus": "authoritative"}}], "answer": "Le statut est mis à jour.", "check": {"type": "item_field", "item": "{{map}}", "field": "content_status", "value": "authoritative"}}
```

- [ ] **Step 3 : rejouer en scripté jusqu'au vert** — même règle qu'en T12 Step 7 : corriger l'argument
d'une trajectoire (forme réelle du résultat : `$1.id` vs `$1.itemId`, `$1.config.pages…`, discriminant
du canal d'alerte `type`/`kind`, `resource_type` d'un bookmark), jamais le check. Une tâche impossible
avec la surface MCP réelle (outil manquant) est **remplacée** par une autre de même famille, et le
manque est consigné dans le rapport (signal pour le couloir H). Le compte final reste ≥ 40.

- [ ] **Step 4 : falsification** — retirer temporairement le 2e appel de C01 (`set_sharing`) : C01 doit
échouer avec « partage editor absent » ; rétablir.

- [ ] **Step 5 : vert** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_bench uv run pytest tests/test_agentic_bench.py -q --basetemp=$SCRATCH/pt-bench`
(durée attendue : ~40 remises à zéro ; si > 3 min, consigner la durée mesurée, ne pas paralléliser.)

- [ ] **Step 6 : commit**

```bash
git add core/evals/agentic/tasks.jsonl core/tests/test_agentic_bench.py
git commit -m "feat(ia): banc agentique à 40 tâches, porte 100 % en mode scripté (GEO-13)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 14 : banc agentique — mesure réelle sur 2 fournisseurs (workflow, rapport)

**Constats :** GEO-13 (lot 3/3), D7b.

**Files :**
- Create : `.github/workflows/agentic-bench.yml`, `scripts/ci/agentic-bench.sh`
- Create : `core/tests/test_agentic_bench_report.py`
- Create : `docs/revue/banc-agentique.md` (résultats, rempli par le propriétaire)

**Interfaces :**
- Consomme : `agentic_bench.main`, `report`, `summarize` (T12).
- Produit : secrets attendus du dépôt (aucun n'est créé par ce plan) : `BENCH_A_API_URL`, `BENCH_A_API_KEY`,
  `BENCH_A_MODEL` (fournisseur hébergé compatible OpenAI) ; `BENCH_VLLM_API_URL`, `BENCH_VLLM_MODEL`
  (point d'accès vLLM joignable depuis GitHub, clé facultative `BENCH_VLLM_API_KEY`). Sans eux, le job
  s'arrête en **notice** (pas en échec).

- [ ] **Step 1 : test rouge du rapport** — `core/tests/test_agentic_bench_report.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-13 : la porte « ≥ 85 % sur 2 fournisseurs » est calculée, pas déclarée."""

import json

from scripts import agentic_bench as bench


def _run(tmp_path, name, passed, total=40):
    results = [bench.TaskResult(id=f"T{i}", ok=i < passed, detail="") for i in range(total)]
    p = tmp_path / f"{name}.json"
    p.write_text(json.dumps(bench.summarize(name, "m", results)))
    return str(p)


def test_gate_is_green_only_with_two_providers_above_the_floor(tmp_path, capsys):
    a, b = _run(tmp_path, "hosted", 36), _run(tmp_path, "vllm", 35)
    assert bench.main(["report", a, b, "--floor", "0.85"]) == 0
    assert "verte" in capsys.readouterr().out
    low = _run(tmp_path, "vllm-low", 30)
    assert bench.main(["report", a, low]) == 1
    assert bench.main(["report", a]) == 1  # un seul fournisseur ne suffit pas
```

- [ ] **Step 2 : rouge puis vert** — `cd core && uv run pytest tests/test_agentic_bench_report.py -q --basetemp=$SCRATCH/pt-bench`
(le code de `report` existe depuis T12 : si le test passe d'emblée, falsifier en remplaçant `len(runs) >= 2` par
`len(runs) >= 1` dans `report` → le 3e `assert` doit échouer ; rétablir.)

- [ ] **Step 3 : script et workflow** — `scripts/ci/agentic-bench.sh` :

```bash
#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Banc agentique réel (GEO-13) : un fournisseur par appel. Usage :
#   scripts/ci/agentic-bench.sh <label> <api_url> <model> [api_key]   (depuis la racine)
# Exige BENCH_DATABASE_URL (base migrée). Écrit $OUT_DIR/<label>.json.
set -euo pipefail
label=$1 url=$2 model=$3 key=${4:-}
out="${OUT_DIR:-.}/${label}.json"
cd core
BENCH_LLM_API_URL="$url" BENCH_LLM_MODEL="$model" BENCH_LLM_API_KEY="$key" \
  PYTHONPATH=. uv run python scripts/agentic_bench.py --label "$label" --json "$out" --floor 0
```

`.github/workflows/agentic-bench.yml` (mêmes étapes PostGIS/uv que `connectors-real.yml`, SHA recopiés) :

```yaml
# SPDX-License-Identifier: Apache-2.0
# GEO-13 / D7b : banc agentique contre 2 fournisseurs réels (hébergé + vLLM). Manuel et
# hebdomadaire ; sans secrets configurés, s'arrête en notice.
name: agentic-bench

on:
  workflow_dispatch:
  schedule:
    - cron: "41 4 * * 0"

permissions:
  contents: read

jobs:
  bench:
    runs-on: ubuntu-latest
    timeout-minutes: 90
    env:
      BENCH_DATABASE_URL: postgresql+psycopg://gis:gis@localhost:5432/gis_bench
      OUT_DIR: ${{ runner.temp }}/bench
    steps:
      - name: Secrets présents ?
        id: gate
        env:
          A: ${{ secrets.BENCH_A_API_URL }}
          V: ${{ secrets.BENCH_VLLM_API_URL }}
        run: |
          if [ -z "$A" ] || [ -z "$V" ]; then
            echo "::notice::Banc réel non joué : BENCH_A_API_URL et BENCH_VLLM_API_URL requis (action propriétaire)."
            echo "run=false" >>"$GITHUB_OUTPUT"
          else
            echo "run=true" >>"$GITHUB_OUTPUT"
          fi
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7
        if: steps.gate.outputs.run == 'true'
      - name: Build et démarrage PostGIS
        if: steps.gate.outputs.run == 'true'
        run: |
          docker build -t geostudio-postgis-ci:latest deploy/postgis
          docker run -d --name ci-postgres -e POSTGRES_USER=gis -e POSTGRES_PASSWORD=gis \
            -e POSTGRES_DB=gis_bench -p 5432:5432 geostudio-postgis-ci:latest
          for _ in $(seq 1 30); do docker exec ci-postgres pg_isready -U gis && break; sleep 2; done
      - uses: astral-sh/setup-uv@1c37ad07a6a961277cf70c0d37d6f313000f5884 # v10.3.0
        if: steps.gate.outputs.run == 'true'
      - name: Migrer la base
        if: steps.gate.outputs.run == 'true'
        working-directory: core
        env:
          DATABASE_URL: ${{ env.BENCH_DATABASE_URL }}
        run: uv sync && uv run alembic upgrade head
      - name: Fournisseur hébergé
        if: steps.gate.outputs.run == 'true'
        run: mkdir -p "$OUT_DIR" && scripts/ci/agentic-bench.sh hosted "${{ secrets.BENCH_A_API_URL }}" "${{ secrets.BENCH_A_MODEL }}" "${{ secrets.BENCH_A_API_KEY }}"
      - name: vLLM
        if: steps.gate.outputs.run == 'true'
        run: scripts/ci/agentic-bench.sh vllm "${{ secrets.BENCH_VLLM_API_URL }}" "${{ secrets.BENCH_VLLM_MODEL }}" "${{ secrets.BENCH_VLLM_API_KEY }}"
      - name: Porte ≥ 85 % sur 2 fournisseurs
        if: steps.gate.outputs.run == 'true'
        working-directory: core
        run: PYTHONPATH=. uv run python scripts/agentic_bench.py report "$OUT_DIR/hosted.json" "$OUT_DIR/vllm.json" --floor 0.85 | tee -a "$GITHUB_STEP_SUMMARY"
      - uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02 # v4.6.2
        if: always() && steps.gate.outputs.run == 'true'
        with:
          name: agentic-bench
          path: ${{ runner.temp }}/bench
```

(SHA de `upload-artifact` : recopier celui de `ci.yml`.) Passer les secrets par `env:` plutôt qu'en
ligne de commande si `actionlint`/la relecture le demande (évite leur apparition dans `ps`).

- [ ] **Step 4 : page de résultats** — `docs/revue/banc-agentique.md` :

```markdown
# Banc agentique (GEO-13)

Mesure : `core/scripts/agentic_bench.py`, 40 tâches de bout en bout contre le vrai serveur MCP
(`core/evals/agentic/tasks.jsonl`), état vérifié en base. Porte 1.0 : **≥ 85 % sur 2 fournisseurs**,
dont un modèle servi par vLLM (D7b). Mode scripté (trajectoires de référence) : 100 % en CI à chaque PR
(`core/tests/test_agentic_bench.py`).

| Date | Fournisseur | Modèle | Réussite | Run |
|---|---|---|---|---|
| à mesurer | hébergé | — | — | action propriétaire |
| à mesurer | vLLM | — | — | action propriétaire |

Rejouer en local : voir l'en-tête de `core/scripts/agentic_bench.py`.
```

- [ ] **Step 5 : vérifications** — `bash -n scripts/ci/agentic-bench.sh && shellcheck scripts/ci/agentic-bench.sh && actionlint .github/workflows/agentic-bench.yml && cd core && uv run pytest tests/test_agentic_bench_report.py -q --basetemp=$SCRATCH/pt-bench`

- [ ] **Step 6 : commit**

```bash
chmod +x scripts/ci/agentic-bench.sh
git add .github/workflows/agentic-bench.yml scripts/ci/agentic-bench.sh core/tests/test_agentic_bench_report.py docs/revue/banc-agentique.md
git commit -m "ci(ia): mesure du banc agentique sur 2 fournisseurs dont vLLM (GEO-13, D7b)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

**Action propriétaire (hors agents) :** fournir un point d'accès vLLM joignable (GPU ; par ex.
`vllm serve Qwen/Qwen2.5-7B-Instruct --enable-auto-tool-choice --tool-call-parser hermes`) et un
fournisseur hébergé, créer les secrets `BENCH_*`, lancer `gh workflow run agentic-bench.yml`, reporter
les deux taux dans `docs/revue/banc-agentique.md`. Tant que ce n'est pas fait, la porte GEO-13 est
« outillée, non mesurée » (à écrire tel quel dans les notes de version si besoin).

---

### Task 15 : références générées — variables d'environnement, op de pipeline, CEL

**Constats :** QDC-15, V12 (« Références générées (env, op, CEL, MCP) »).

**Files :**
- Create : `core/scripts/gen_reference_docs.py`
- Create : `docs/reference/variables-environnement.md`, `docs/reference/operations-pipeline.md`, `docs/reference/cel.md` (générés)
- Create : `core/tests/test_reference_docs.py`

**Interfaces :**
- Consomme : `app.settings.Settings` (`model_fields`, v0.3-B), `.env.example` (commentaires), `contracts.OPERATIONS`,
  `ESSENTIAL_OPS`, `OPTIONAL_DRIVERS`, `app.mcp.tools.query_generation._CEL_CONTEXT_ROOTS`, `_cel_refs`,
  `app.configs.document_validation._cel_syntax_error`.
- Produit : `render_env() -> str`, `render_ops() -> str`, `render_cel() -> str`, `main(argv) -> int`
  (`--write` écrit les 3 fichiers, `--check` sort en 1 si un fichier est périmé). Le catalogue MCP reste
  `docs/guides/mcp-outils.md` (`gen_mcp_catalog.py`, inchangé), lié depuis le site.

- [ ] **Step 1 : test rouge** — `core/tests/test_reference_docs.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""QDC-15 / V12 : références générées depuis le code, jamais éditées à la main."""

import pathlib

import pytest

from scripts import gen_reference_docs as gen

REF = pathlib.Path(__file__).resolve().parents[2] / "docs/reference"


@pytest.mark.parametrize(("name", "render"), [
    ("variables-environnement.md", gen.render_env),
    ("operations-pipeline.md", gen.render_ops),
    ("cel.md", gen.render_cel),
])
def test_committed_reference_matches_code(name, render):
    assert (REF / name).read_text(encoding="utf-8") == render(), (
        f"docs/reference/{name} périmé : cd core && PYTHONPATH=. uv run python scripts/gen_reference_docs.py --write"
    )


def test_every_setting_is_documented():
    from app.settings import Settings

    text = gen.render_env()
    assert all(f"`{name.upper()}`" in text for name in Settings.model_fields)


def test_every_op_is_listed_with_its_kind():
    from app.pipelines.ops.contracts import OPERATIONS

    text = gen.render_ops()
    assert all(f"`{op}`" in text for op in OPERATIONS)


def test_cel_examples_parse_and_stay_in_their_context():
    from app.configs.document_validation import _cel_syntax_error
    from app.mcp.tools.query_generation import _CEL_CONTEXT_ROOTS, _cel_refs

    for context, examples in gen.CEL_EXAMPLES.items():
        roots = _CEL_CONTEXT_ROOTS[context]
        for expr, _ in examples:
            assert _cel_syntax_error(expr) is None, expr
            assert {r.split(".")[0] for r in _cel_refs(expr, roots)} <= roots | {"vars", "record", "user", "ctx"}
```

(Le dernier `assert` vérifie que l'exemple n'utilise que des racines connues ; relire `_cel_refs` pour la
forme exacte de ce qu'il renvoie et ajuster l'extraction de la racine.)

- [ ] **Step 2 : rouge** — `cd core && uv run pytest tests/test_reference_docs.py -q --basetemp=$SCRATCH/pt-bench` → module absent.

- [ ] **Step 3 : générateur** — `core/scripts/gen_reference_docs.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Références générées (QDC-15, V12) : variables d'environnement, op de pipeline, CEL.

  PYTHONPATH=. uv run python scripts/gen_reference_docs.py --write   # régénère docs/reference/
  PYTHONPATH=. uv run python scripts/gen_reference_docs.py --check   # 1 si un fichier est périmé"""

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "docs" / "reference"
BANNER = ("> Fichier **généré** par `core/scripts/gen_reference_docs.py` — ne pas l'éditer ; "
          "`core/tests/test_reference_docs.py` échoue s'il est périmé.\n\n")

CEL_EXAMPLES: dict[str, list[tuple[str, str]]] = {
    "visibleWhen": [
        ('vars.mode == "edition"', "visible seulement en mode édition"),
        ('user.name != ""', "visible pour un utilisateur connecté"),
    ],
    "binding": [('"Bonjour " + user.name', "texte dynamique")],
    "computedColumn": [
        ("record.population / record.surface", "densité"),
        ('record.severite >= 4 ? "grave" : "mineur"', "classe"),
    ],
    "actionCondition": [("record.severite >= 4 && vars.alertes", "action conditionnelle")],
}


def _cell(text: str) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def _env_comments() -> dict[str, str]:
    """Commentaire précédant chaque `VAR=` de .env.example (bloc contigu de lignes `#`)."""
    out: dict[str, str] = {}
    block: list[str] = []
    for line in (REPO / ".env.example").read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            text = line.lstrip("# ").strip()
            if text and not text.startswith("───"):
                block.append(text)
        elif m := re.match(r"^([A-Z][A-Z0-9_]*)=", line):
            out.setdefault(m.group(1), " ".join(block))
        else:
            block = []
    return out


def render_env() -> str:
    from app.settings import Settings

    comments = _env_comments()
    rows = []
    for name, f in sorted(Settings.model_fields.items()):
        var = name.upper()
        default = "" if f.default is None else repr(f.default) if not isinstance(f.default, str) else f.default
        desc = f.description or comments.get(var, "")
        rows.append(f"| `{var}` | `{_cell(f.annotation)}` | `{_cell(default)}` | {_cell(desc)} |")
    return ("# Référence des variables d'environnement\n\n" + BANNER
            + "Source : `core/app/settings.py` (types, défauts) et `.env.example` (descriptions). "
            "Toute variable est validée au démarrage du cœur et du worker.\n\n"
            "| Variable | Type | Défaut | Description |\n|---|---|---|---|\n" + "\n".join(rows) + "\n")


def render_ops() -> str:
    from app.pipelines.ops.contracts import ESSENTIAL_OPS, OPERATIONS, OPTIONAL_DRIVERS

    sections = []
    for kind, title in (("reader", "Lecteurs"), ("transform", "Transformations"), ("writer", "Écritures")):
        rows = []
        for op in sorted(o for o, c in OPERATIONS.items() if c.kind == kind):
            c = OPERATIONS[op]
            schema = c.params_schema.model_json_schema()
            desc = (schema.get("description") or "").split("\n\n")[0]
            required = set(schema.get("required", []))
            params = ", ".join(
                f"`{p}`{'*' if p in required else ''}" for p in schema.get("properties", {})
            )
            flags = [m for m, on in (
                ("essentielle", op in ESSENTIAL_OPS),
                ("pilote optionnel (image « connecteurs »)", op in OPTIONAL_DRIVERS),
                ("conditionnelle (capacité d'instance)", c.enabled_when is not None),
            ) if on]
            rows.append(f"| `{op}` | {_cell(desc)} | {params} | {', '.join(flags)} |")
        sections.append(f"## {title}\n\n| Op | Description | Paramètres (* requis) | Notes |\n"
                        "|---|---|---|---|\n" + "\n".join(rows) + "\n")
    return ("# Référence des opérations de pipeline\n\n" + BANNER
            + f"{len(OPERATIONS)} opérations. Les schémas complets des paramètres sont servis par "
            "`GET /v1/pipelines/ops` et l'outil MCP `list_pipeline_ops`.\n\n" + "\n".join(sections))


def render_cel() -> str:
    from app.mcp.tools.query_generation import _CEL_CONTEXT_ROOTS

    parts = ["# Référence des expressions CEL\n\n", BANNER,
             "GeoStudio évalue des expressions [CEL](https://cel.dev) dans le builder (côté navigateur) "
             "et le cœur (règles d'attribut). Chaque contexte n'expose que certaines racines.\n\n",
             "| Contexte | Racines disponibles |\n|---|---|\n"]
    parts += [f"| `{ctx}` | {', '.join(f'`{r}`' for r in sorted(roots))} |\n"
              for ctx, roots in sorted(_CEL_CONTEXT_ROOTS.items())]
    parts.append("\n## Exemples (vérifiés par le test)\n\n| Contexte | Expression | Usage |\n|---|---|---|\n")
    parts += [f"| `{ctx}` | `{_cell(expr)}` | {_cell(why)} |\n"
              for ctx, examples in CEL_EXAMPLES.items() for expr, why in examples]
    return "".join(parts)


RENDERERS = {"variables-environnement.md": render_env, "operations-pipeline.md": render_ops, "cel.md": render_cel}


def main(argv: list[str]) -> int:
    stale = []
    for name, render in RENDERERS.items():
        path, text = OUT / name, render()
        if "--write" in argv:
            OUT.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        elif not path.exists() or path.read_text(encoding="utf-8") != text:
            stale.append(name)
    for name in stale:
        print(f"périmé : docs/reference/{name}")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```

Note : `render_ops` doit rester déterministe hors flags d'instance (il lit `OPERATIONS`, pas `ops_catalog()`).

- [ ] **Step 4 : générer, relire, vert**

```bash
cd core && PYTHONPATH=. uv run python scripts/gen_reference_docs.py --write
head -20 ../docs/reference/operations-pipeline.md ../docs/reference/variables-environnement.md
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_bench uv run pytest tests/test_reference_docs.py tests/test_mcp_catalog_doc.py -q --basetemp=$SCRATCH/pt-bench
```

Relire les rendus : une variable sans description (ni `Field(description=...)` ni commentaire
`.env.example`) est un trou de doc ; en compter le nombre dans le rapport de tâche, sans les inventer.

- [ ] **Step 5 : commit**

```bash
git add core/scripts/gen_reference_docs.py core/tests/test_reference_docs.py docs/reference
git commit -m "docs(reference): variables d'environnement, op de pipeline et CEL générées depuis le code (QDC-15)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 16 : site de documentation versionné (MkDocs, FR/EN, mike)

**Constats :** QDC-14, QDC-13, V12 (« Site de doc versionné »).

**Files :**
- Create : `mkdocs.yml`, `docs/index.md`, `docs/index.en.md`, `scripts/docs/build.sh`, `.github/workflows/docs.yml`
- Create : `core/tests/test_docs_site.py`
- Modify : `.gitignore` (`/site/`)

**Interfaces :**
- Produit : `scripts/docs/build.sh [--serve]` (versions épinglées en un seul endroit) ; workflow `docs` :
  `mkdocs build --strict` sur PR touchant `docs/**`, `mkdocs.yml`, `README*` ; sur tag `v*`,
  `mike deploy --push --update-aliases <version> latest` vers la branche `gh-pages`.
- Produit : arborescence publiée = `guides/`, `reference/`, `adr/`, `PROCESSUS.md`, `securite/` (si présent) ;
  **exclus** : `superpowers/`, `revue/`, `archive/`, `vision/`, `design/`, `ops/`, `runbooks/`.

- [ ] **Step 1 : test rouge** — `core/tests/test_docs_site.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""QDC-14 : le site de doc ne publie que des pages existantes, jamais le récit interne."""

import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parents[2]
CONFIG = (REPO / "mkdocs.yml").read_text(encoding="utf-8")


def test_every_nav_entry_exists():
    pages = re.findall(r":\s*([\w./-]+\.md)\s*$", CONFIG, flags=re.M)
    assert pages, "nav vide"
    missing = [p for p in pages if not (REPO / "docs" / p).exists()]
    assert not missing, missing


def test_internal_narrative_is_excluded():
    for folder in ("superpowers/", "revue/", "archive/", "vision/", "design/", "ops/", "runbooks/"):
        assert folder in CONFIG, f"{folder} doit figurer dans exclude_docs"


def test_tool_versions_are_pinned_once():
    script = (REPO / "scripts/docs/build.sh").read_text(encoding="utf-8")
    assert re.search(r"mkdocs-material==\d", script) and re.search(r"mike==\d", script)
    assert re.search(r"mkdocs-static-i18n==\d", script)
```

- [ ] **Step 2 : rouge** — `cd core && uv run pytest tests/test_docs_site.py -q --basetemp=$SCRATCH/pt-bench`.

- [ ] **Step 3 : configuration** — `mkdocs.yml` (racine) :

```yaml
# SPDX-License-Identifier: Apache-2.0
site_name: GeoStudio
site_description: Plateforme géospatiale open-source auto-hébergée
repo_url: https://github.com/tlenenao/geostudio
edit_uri: edit/dev/docs/
docs_dir: docs
strict: true
exclude_docs: |
  superpowers/
  revue/
  archive/
  vision/
  design/
  ops/
  runbooks/
  supply-chain.md
theme:
  name: material
  language: fr
  features: [navigation.sections, search.suggest, content.code.copy]
plugins:
  - search
  - i18n:
      docs_structure: suffix
      fallback_to_default: true
      languages:
        - locale: fr
          default: true
          name: Français
          build: true
        - locale: en
          name: English
          build: true
extra:
  version:
    provider: mike
nav:
  - Accueil: index.md
  - Guides:
      - Démarrer: guides/demarrage.md
      - Déployer: guides/deploiement.md
      - Monter de version: guides/montee-de-version.md
      - Importer et cartographier: guides/importer-et-cartographier.md
      - Applications no-code: guides/applications-no-code.md
      - Pipelines: guides/pipelines.md
      - Administration et rôles: guides/administration-et-roles.md
      - Agents IA (MCP): guides/mcp.md
      - Signature des webhooks: guides/webhooks-signature.md
      - Écrire un widget: guides/2026-07-13-ecrire-un-widget-web-component.md
  - Références:
      - Variables d'environnement: reference/variables-environnement.md
      - Opérations de pipeline: reference/operations-pipeline.md
      - Expressions CEL: reference/cel.md
      - Outils MCP: guides/mcp-outils.md
  - Décisions (ADR): adr/README.md
  - Contribuer:
      - Processus de développement: PROCESSUS.md
```

(`guides/montee-de-version.md` et `PROCESSUS.md` sont créés par les tâches 17 et 18 : dans **cette** tâche,
les retirer provisoirement de la nav pour que `--strict` passe, et les y remettre dans leurs tâches.)

`docs/index.md` :

```markdown
# GeoStudio

Plateforme géospatiale open-source (Apache-2.0), auto-hébergée en une commande : du fichier au
tableau de bord partagé, et des agents IA qui opèrent la plateforme sous vos droits.

- [Démarrer](guides/demarrage.md) · [Déployer](guides/deploiement.md)
- [Références générées](reference/operations-pipeline.md) : opérations, variables, CEL, outils MCP
- API REST : spécification OpenAPI publiée avec chaque version (`core/openapi.json` du dépôt).
```

`docs/index.en.md` : même contenu en anglais (« Open-source geospatial platform (Apache-2.0), self-hosted in
one command… », liens identiques — le plugin résout `guides/demarrage.md` vers `demarrage.en.md` s'il existe).

`scripts/docs/build.sh` :

```bash
#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Construit le site de doc (QDC-14). Versions épinglées ici seulement (MIT, MIT, BSD-3).
#   scripts/docs/build.sh            # site/ en --strict
#   scripts/docs/build.sh --serve    # aperçu local
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
TOOLS=(--with "mkdocs-material==9.6.14" --with "mkdocs-static-i18n==1.3.0" --with "mike==2.1.3")
if [ "${1:-}" = "--serve" ]; then
  exec uvx "${TOOLS[@]}" --from "mkdocs==1.6.1" mkdocs serve
fi
uvx "${TOOLS[@]}" --from "mkdocs==1.6.1" mkdocs build --strict -d site
```

Piège n°3 : vérifier les dernières versions publiées et leur compatibilité
(`uvx --from mkdocs==1.6.1 --with mkdocs-static-i18n==1.3.0 mkdocs --version`), ajuster les épingles,
consigner. Ajouter `/site/` à `.gitignore`.

- [ ] **Step 4 : workflow** — `.github/workflows/docs.yml` (SHA recopiés) :

```yaml
# SPDX-License-Identifier: Apache-2.0
# QDC-14 : site de doc construit en --strict sur PR, publié par version (mike) sur tag.
name: docs

on:
  pull_request:
    paths: ["docs/**", "mkdocs.yml", "README*", "scripts/docs/**"]
  push:
    tags: ["v*"]

permissions:
  contents: read

jobs:
  build:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7
      - uses: astral-sh/setup-uv@1c37ad07a6a961277cf70c0d37d6f313000f5884 # v10.3.0
      - run: scripts/docs/build.sh
  publish:
    if: startsWith(github.ref, 'refs/tags/v')
    needs: build
    runs-on: ubuntu-latest
    timeout-minutes: 15
    permissions:
      contents: write
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7
        with:
          fetch-depth: 0
      - uses: astral-sh/setup-uv@1c37ad07a6a961277cf70c0d37d6f313000f5884 # v10.3.0
      - name: mike deploy
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          version="${GITHUB_REF_NAME#v}"
          uvx --with "mkdocs-material==9.6.14" --with "mkdocs-static-i18n==1.3.0" --from "mike==2.1.3" \
            mike deploy --push --update-aliases "${version%.*}" latest
          uvx --with "mkdocs-material==9.6.14" --with "mkdocs-static-i18n==1.3.0" --from "mike==2.1.3" \
            mike set-default --push latest
```

(une version de doc par mineure : `1.0`, `1.1`… ; les épingles sont recopiées de `build.sh` — le test
`test_tool_versions_are_pinned_once` ne regarde que `build.sh` ; si la relecture veut une seule source,
faire lire les épingles par le workflow depuis `build.sh` via `scripts/docs/build.sh --deploy`.)

- [ ] **Step 5 : vert**

```bash
scripts/docs/build.sh && ls site/index.html site/en/index.html
cd core && uv run pytest tests/test_docs_site.py tests/test_docs_links.py -q --basetemp=$SCRATCH/pt-bench
cd .. && shellcheck scripts/docs/build.sh && actionlint .github/workflows/docs.yml
```

Attendu : build `--strict` sans avertissement (un lien relatif cassé dans un guide le fait échouer :
le corriger dans le guide).

- [ ] **Step 6 : commit**

```bash
chmod +x scripts/docs/build.sh
git add mkdocs.yml docs/index.md docs/index.en.md scripts/docs/build.sh .github/workflows/docs.yml core/tests/test_docs_site.py .gitignore
git commit -m "docs(site): site de documentation MkDocs FR/EN, versionné par mike (QDC-14)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

**Action propriétaire :** activer GitHub Pages sur la branche `gh-pages` (Settings → Pages) après le
premier tag qui la crée.

---

### Task 17 : README, démarrage et déploiement en anglais ; guide de montée de version

**Constats :** QDC-13, QDC-15 (montée de version hors runbook daté), D2, V12.

**Files :**
- Create : `README.en.md`, `docs/guides/demarrage.en.md`, `docs/guides/deploiement.en.md`
- Create : `docs/guides/montee-de-version.md`, `docs/guides/montee-de-version.en.md`
- Modify : `README.md` (lien « English » en tête), `mkdocs.yml` (nav : montée de version), `core/tests/test_docs_links.py` (`README.en.md`)
- Create : `core/tests/test_docs_translations.py`

**Interfaces :**
- Consomme : textes FR fusionnés par v0.4-C (installeur, entrées réseau, `scripts/upgrade.sh`), runbook
  `docs/runbooks/2026-10-17-montee-de-version.md`.
- Produit : paires FR/EN de même structure (même nombre de titres `#`/`##`, mêmes blocs de code shell, mêmes liens relatifs).

- [ ] **Step 1 : test rouge** — `core/tests/test_docs_translations.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""D2 / QDC-13 : README, démarrage, déploiement (et montée de version) existent en EN avec la
même structure que le FR — une commande changée d'un côté sans l'autre fait échouer."""

import pathlib
import re

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
PAIRS = [
    ("README.md", "README.en.md"),
    ("docs/guides/demarrage.md", "docs/guides/demarrage.en.md"),
    ("docs/guides/deploiement.md", "docs/guides/deploiement.en.md"),
    ("docs/guides/montee-de-version.md", "docs/guides/montee-de-version.en.md"),
]


def _shape(text: str) -> tuple:
    headings = [len(m) for m in re.findall(r"^(#+) ", text, flags=re.M)]
    code = re.findall(r"```(?:bash|sh|shell)\n(.*?)```", text, flags=re.S)
    links = sorted(set(re.findall(r"\]\((?!https?:)([^)#\s]+)", text)))
    return headings, code, links


@pytest.mark.parametrize(("fr", "en"), PAIRS)
def test_translation_has_the_same_shape(fr, en):
    a, b = (REPO / fr).read_text(encoding="utf-8"), (REPO / en).read_text(encoding="utf-8")
    ha, ca, la = _shape(a)
    hb, cb, lb = _shape(b)
    assert ha == hb, "titres différents"
    assert ca == cb, "blocs de commandes différents"
    assert [l.replace(".en.md", ".md") for l in lb] == la, "liens relatifs différents"


def test_readme_links_both_languages():
    assert "README.en.md" in (REPO / "README.md").read_text(encoding="utf-8")
    assert "README.md" in (REPO / "README.en.md").read_text(encoding="utf-8")
```

(les liens EN peuvent pointer vers la version `.en.md` d'un guide traduit : normalisés avant comparaison.)

- [ ] **Step 2 : rouge** — `cd core && uv run pytest tests/test_docs_translations.py -q --basetemp=$SCRATCH/pt-bench`.

- [ ] **Step 3 : guide de montée de version** — `docs/guides/montee-de-version.md` : tiré du runbook daté
et de `scripts/upgrade.sh` (v0.4-C), sans dates de session :

```markdown
# Monter de version

GeoStudio se met à jour **depuis la v0.2.0 au moins** (D14). La montée est rejouée en CI sur une
base peuplée (comptages et sommes de contrôle identiques avant/après).

## Avant

1. Lire les notes de version de la cible (section « Ruptures »).
2. Vérifier qu'une sauvegarde récente existe (RPO 24 h, `pg_dump` actif par défaut) :

```bash
scripts/backup/status.sh
```

## Monter

```bash
GEOSTUDIO_VERSION=<version cible> scripts/upgrade.sh
```

Le script tire les images publiées (signatures vérifiées), applique les migrations de base au
démarrage du cœur et contrôle la santé des services.

## En cas d'échec

Restaurer la sauvegarde : [déploiement, section restauration](deploiement.md).
```

Piège n°12 : les noms de scripts ci-dessus (`scripts/backup/status.sh`, options d'`upgrade.sh`) sont à
**recopier de ce que v0.4-C a réellement fusionné** (`ls scripts/ scripts/backup/`, `scripts/upgrade.sh --help`) ;
remplacer chaque commande par la vraie avant la traduction. Remettre l'entrée dans la nav de `mkdocs.yml`.

- [ ] **Step 4 : traductions** — écrire `README.en.md`, `demarrage.en.md`, `deploiement.en.md`,
`montee-de-version.en.md` en traduisant **paragraphe par paragraphe** le FR fusionné (mêmes titres, mêmes
blocs de commande à l'identique, liens vers les guides `.en.md` quand ils existent, sinon vers le FR).
Ton : phrases courtes, pas de marketing. Dans `README.md`, première ligne après le titre :
`[English](README.en.md)` ; dans `README.en.md` : `[Français](README.md)`. Ajouter
`REPO / "README.en.md"` à la liste `DOCS` de `core/tests/test_docs_links.py`.

- [ ] **Step 5 : vert** — `cd core && uv run pytest tests/test_docs_translations.py tests/test_docs_links.py tests/test_docs_site.py -q --basetemp=$SCRATCH/pt-bench && cd .. && scripts/docs/build.sh`

- [ ] **Step 6 : commit**

```bash
git add README.md README.en.md docs/guides/demarrage.en.md docs/guides/deploiement.en.md docs/guides/montee-de-version.md docs/guides/montee-de-version.en.md mkdocs.yml core/tests/test_docs_translations.py core/tests/test_docs_links.py
git commit -m "docs: README, démarrage, déploiement et montée de version en anglais (D2, QDC-13)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 18 : GOVERNANCE, DCO, politique de support, processus agent public, CODEOWNERS

**Constats :** QDC-10, QDC-11, D11, D12, V12 (« GOVERNANCE + DCO publiés »).

**Files :**
- Create : `GOVERNANCE.md`, `SUPPORT.md`, `docs/PROCESSUS.md`, `.github/CODEOWNERS`
- Create : `scripts/ci/check-dco.sh`, `.github/workflows/dco.yml`
- Create : `core/tests/test_governance_docs.py`
- Modify : `CONTRIBUTING.md` (section « Developer Certificate of Origin »), `SECURITY.md` (lien vers SUPPORT, une ligne),
  `README.md`/`README.en.md` (section « Gouvernance »/« Governance » : 2 lignes chacune, structure identique), `mkdocs.yml` (nav PROCESSUS)

**Interfaces :**
- Produit : `scripts/ci/check-dco.sh <base> <head>` : sort en 1 et liste les commits sans
  `Signed-off-by: <auteur>` correspondant à l'auteur du commit ; ignore les auteurs
  `dependabot[bot]` et `github-actions[bot]`. Le workflow `dco` ne s'applique qu'aux PR dont l'auteur
  n'est pas le propriétaire du dépôt (`github.event.pull_request.user.login != github.repository_owner`) :
  le flux interne `dev → main` (commits d'agents co-signés `Co-Authored-By`) n'est pas concerné (D12).

- [ ] **Step 1 : tests rouges** — `core/tests/test_governance_docs.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""QDC-10/11, D11, D12 : gouvernance et support écrits ; DCO outillé et prouvé."""

import pathlib
import subprocess

REPO = pathlib.Path(__file__).resolve().parents[2]
DCO = REPO / "scripts/ci/check-dco.sh"


def test_governance_and_support_state_the_decisions():
    gov = (REPO / "GOVERNANCE.md").read_text(encoding="utf-8")
    support = (REPO / "SUPPORT.md").read_text(encoding="utf-8")
    assert "DCO" in gov and "Signed-off-by" in gov
    assert "docs/PROCESSUS.md" in gov
    assert "pas d'engagement de support" in support.lower() and "no support commitment" in support.lower()
    assert "SUPPORT.md" in (REPO / "SECURITY.md").read_text(encoding="utf-8")
    assert "git commit -s" in (REPO / "CONTRIBUTING.md").read_text(encoding="utf-8")


def _repo(tmp_path, signoff: bool):
    g = ["git", "-C", str(tmp_path)]
    subprocess.run([*g, "init", "-q", "-b", "main"], check=True)
    subprocess.run([*g, "config", "user.name", "Ada"], check=True)
    subprocess.run([*g, "config", "user.email", "ada@example.org"], check=True)
    subprocess.run([*g, "commit", "-q", "--allow-empty", "-m", "base"], check=True)
    base = subprocess.run([*g, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    args = ["-s"] if signoff else []
    subprocess.run([*g, "commit", "-q", "--allow-empty", *args, "-m", "feat: x"], check=True)
    return base


def test_dco_script_rejects_an_unsigned_commit(tmp_path):
    base = _repo(tmp_path, signoff=False)
    r = subprocess.run([str(DCO), base, "HEAD"], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 1 and "Signed-off-by" in r.stdout + r.stderr


def test_dco_script_accepts_a_signed_commit(tmp_path):
    base = _repo(tmp_path, signoff=True)
    r = subprocess.run([str(DCO), base, "HEAD"], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
```

- [ ] **Step 2 : rouge** — `cd core && uv run pytest tests/test_governance_docs.py -q --basetemp=$SCRATCH/pt-bench`.

- [ ] **Step 3 : script DCO** — `scripts/ci/check-dco.sh` :

```bash
#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# D12 : chaque commit d'une PR externe porte « Signed-off-by: <auteur> » (DCO 1.1,
# https://developercertificate.org). Usage : check-dco.sh <base> <head>
set -euo pipefail
base=${1:?base}; head=${2:?head}
bad=0
while read -r sha; do
  author=$(git log -1 --format='%an <%ae>' "$sha")
  case "$author" in *"[bot]"*) continue ;; esac
  if ! git log -1 --format='%B' "$sha" | grep -Fqx "Signed-off-by: $author"; then
    echo "✗ $sha ($author) : ligne « Signed-off-by: $author » absente (git commit -s)"
    bad=1
  fi
done < <(git rev-list --no-merges "$base..$head")
[ "$bad" -eq 0 ] && echo "✓ DCO : tous les commits sont signés"
exit "$bad"
```

`.github/workflows/dco.yml` :

```yaml
# SPDX-License-Identifier: Apache-2.0
# D12 : DCO exigé sur les PR externes (le flux interne dev → main du propriétaire en est exclu).
name: dco

on:
  pull_request:

permissions:
  contents: read

jobs:
  dco:
    if: github.event.pull_request.user.login != github.repository_owner && github.event.pull_request.user.type != 'Bot'
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7
        with:
          fetch-depth: 0
      - run: scripts/ci/check-dco.sh "${{ github.event.pull_request.base.sha }}" "${{ github.event.pull_request.head.sha }}"
```

- [ ] **Step 4 : documents** — `GOVERNANCE.md` :

```markdown
# Gouvernance / Governance

## Français

**Qui décide.** GeoStudio a un mainteneur, Tanguy Lenen (`@tlenenao`), qui décide des orientations,
fusionne et publie. Les décisions structurantes sont écrites : feuille de route
(`docs/vision/`), décisions d'architecture (`docs/adr/`).

**Comment le code est écrit.** L'essentiel du code est écrit par des agents IA (Claude) pilotés par le
mainteneur, sous des garde-fous publics : revue par tâche et revue finale, tests obligatoires, portes de
CI. Le processus est décrit dans [`docs/PROCESSUS.md`](docs/PROCESSUS.md).

**Contributions humaines.** Les PR sont bienvenues (D12). Chaque commit doit porter un
`Signed-off-by:` (DCO, [developercertificate.org](https://developercertificate.org)) : `git commit -s`.
Une PR est relue par le mainteneur ; elle passe les mêmes portes de CI que le reste du code.

**Continuité.** Si le mainteneur s'arrête, le code reste sous Apache-2.0 et les images publiées restent
reconstructibles depuis le dépôt (Dockerfiles, `uv.lock`, `package-lock.json`). Toute reprise par un tiers
se fait par fork ; aucun compte ni service propriétaire n'est nécessaire au build.

## English

**Who decides.** GeoStudio has one maintainer, Tanguy Lenen (`@tlenenao`), who sets direction, merges and
releases. Structural decisions are written down: roadmap (`docs/vision/`), architecture decision records
(`docs/adr/`).

**How code is written.** Most code is written by AI agents (Claude) driven by the maintainer, under public
safeguards: per-task and final reviews, mandatory tests, CI gates. See [`docs/PROCESSUS.md`](docs/PROCESSUS.md).

**Human contributions.** Pull requests are welcome (D12). Every commit must carry a `Signed-off-by:` line
(DCO, [developercertificate.org](https://developercertificate.org)): `git commit -s`. PRs are reviewed by
the maintainer and pass the same CI gates as all other code.

**Continuity.** If the maintainer stops, the code stays Apache-2.0 and published images remain rebuildable
from the repository. Anyone may continue the project by forking it; no proprietary account or service is
needed to build it.
```

`SUPPORT.md` :

```markdown
# Support

## Français

GeoStudio est fourni **sans engagement de support** ni de rétroportage (décision D11). Seule la
**dernière version publiée** reçoit les correctifs, y compris de sécurité ; la montée de version est
prise en charge depuis la v0.2.0 ([guide](docs/guides/montee-de-version.md)). Pas d'engagement de support
signifie : pas de délai de réponse garanti, pas de version maintenue en parallèle.

- Question ou bug : [issues GitHub](https://github.com/tlenenao/geostudio/issues).
- Vulnérabilité : [SECURITY.md](SECURITY.md) (canal privé).

## English

GeoStudio comes with **no support commitment** and no backports (decision D11). Only the **latest
release** receives fixes, security fixes included; upgrades are supported from v0.2.0 onwards
([guide](docs/guides/montee-de-version.en.md)).

- Questions and bugs: [GitHub issues](https://github.com/tlenenao/geostudio/issues).
- Vulnerabilities: [SECURITY.md](SECURITY.md) (private channel).
```

`docs/PROCESSUS.md` (FR, public, sans récit de session) : sections « Le flux » (brainstorm → spec → plan →
exécution TDD → revue par tâche → revue finale → fusion `dev` → PR `dev → main`), « Les garde-fous »
(portes de CI réelles, citées par nom de job : `core-tests`, `shell`, `api-types-drift`, `feature-health`,
`connectors-real`, banc agentique scripté, `dco`…), « Ce qui est écrit par des agents » (trailers
`Co-Authored-By` dans l'historique), « Ce qu'un humain contrôle » (décisions de la feuille de route,
fusion, publication). Chaque affirmation doit être vérifiable dans le dépôt (noms de jobs relus dans
`.github/workflows/`) — piège n°12.

`.github/CODEOWNERS` : `* @tlenenao`. `CONTRIBUTING.md`, nouvelle section après « Commit convention » :

```markdown
## Developer Certificate of Origin

Every commit in a pull request must be signed off (DCO 1.1, <https://developercertificate.org>):

    git commit -s -m "feat(shell): …"

This adds `Signed-off-by: Your Name <you@example.org>`, certifying you wrote the change or have the right
to submit it under Apache-2.0. The `dco` CI check enforces it. See [GOVERNANCE.md](GOVERNANCE.md).
```

`SECURITY.md`, fin de « Supported versions » : `See also [SUPPORT.md](SUPPORT.md).` README FR/EN : section
« Gouvernance » / « Governance » (même position dans les deux fichiers, pour le test de T17) :
« Un mainteneur, des agents IA sous garde-fous publics, PR humaines bienvenues avec DCO : voir
[GOVERNANCE.md](GOVERNANCE.md) et [SUPPORT.md](SUPPORT.md). » Remettre `PROCESSUS.md` dans la nav de `mkdocs.yml`.

- [ ] **Step 5 : vert**

```bash
chmod +x scripts/ci/check-dco.sh
cd core && uv run pytest tests/test_governance_docs.py tests/test_docs_translations.py tests/test_docs_links.py tests/test_docs_site.py -q --basetemp=$SCRATCH/pt-bench
cd .. && shellcheck scripts/ci/check-dco.sh && actionlint .github/workflows/dco.yml && scripts/docs/build.sh
```

- [ ] **Step 6 : commit**

```bash
git add GOVERNANCE.md SUPPORT.md docs/PROCESSUS.md .github/CODEOWNERS scripts/ci/check-dco.sh .github/workflows/dco.yml core/tests/test_governance_docs.py CONTRIBUTING.md SECURITY.md README.md README.en.md mkdocs.yml
git commit -m "docs: gouvernance, DCO outillé, politique de support et processus agent publics (QDC-10, QDC-11, D11, D12)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

**Action propriétaire :** ajouter `dco` aux checks requis de `main` une fois la première PR externe reçue
(sur une PR du propriétaire, le job est sauté par conception).

---

### Task 19 : contributeur en 30 min — `make test`, devcontainer, job « cold start »

**Constats :** QDC-12, porte QDC P5 / V12 (« une commande stack, une commande tests du module »).

**Files :**
- Create : `Makefile`, `scripts/dev/test-changed.sh`, `.devcontainer/devcontainer.json`, `.github/workflows/contributor-cold-start.yml`
- Create : `core/tests/test_dev_entrypoints.py`
- Modify : `CONTRIBUTING.md` (« Running the tests » : `make` d'abord, commandes détaillées ensuite)

**Interfaces :**
- Produit (cibles `make`) : `setup` (deps cœur + shell + hooks), `test-db` (PostGIS de test sur 5433, idempotent),
  `test` (tests des fichiers modifiés vs `origin/dev`), `test-core MOD=<paquet>` (`tests/test_<paquet>*.py`),
  `test-shell`, `lint`, `docs`, `stack` (stack de dev, `docker compose up -d`).
- Produit : `scripts/dev/test-changed.sh [base]` : `core/app/<pkg>/…` → `core/tests/test_<pkg>*.py` (+ fichiers de test
  modifiés eux-mêmes) ; `shell/src/**` → `npx vitest related --run <fichiers>` ; rien de modifié → message et code 0.

- [ ] **Step 1 : test rouge** — `core/tests/test_dev_entrypoints.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""QDC-12 : points d'entrée uniques du contributeur, vérifiés sans rien lancer."""

import json
import pathlib
import subprocess

REPO = pathlib.Path(__file__).resolve().parents[2]


def _dry(target: str, *args: str) -> str:
    r = subprocess.run(["make", "-n", target, *args], cwd=REPO, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_make_targets_exist():
    for target in ("setup", "test-db", "test", "test-shell", "lint", "docs", "stack"):
        _dry(target)
    assert "tests/test_items" in _dry("test-core", "MOD=items")


def test_changed_files_map_to_their_tests(tmp_path):
    out = subprocess.run(
        ["bash", str(REPO / "scripts/dev/test-changed.sh"), "--dry-run", "--files",
         "core/app/items/routes.py core/tests/test_sharing_routes.py shell/src/ui/kit/Button.tsx"],
        cwd=REPO, capture_output=True, text=True,
    )
    assert out.returncode == 0, out.stderr
    assert "tests/test_items" in out.stdout and "tests/test_sharing_routes.py" in out.stdout
    assert "vitest related --run src/ui/kit/Button.tsx" in out.stdout


def test_devcontainer_runs_setup():
    cfg = json.loads((REPO / ".devcontainer/devcontainer.json").read_text())
    assert "make setup" in cfg["postCreateCommand"]
```

- [ ] **Step 2 : rouge** — `cd core && uv run pytest tests/test_dev_entrypoints.py -q --basetemp=$SCRATCH/pt-bench`.

- [ ] **Step 3 : implémentation** — `Makefile` :

```make
# SPDX-License-Identifier: Apache-2.0
# Points d'entrée du contributeur (QDC-12). `make help` liste les cibles.
SHELL := /bin/bash
DB_URL ?= postgresql+psycopg://gis:gis@localhost:5433/gis_test
.PHONY: help setup test-db test test-core test-shell lint docs stack

help:
	@grep -E '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) | sed 's/:.*## /\t/'

setup: ## Dépendances cœur + shell, hooks pre-commit
	cd shell && npm ci
	cd core && uv sync
	uv tool install pre-commit && pre-commit install --hook-type pre-commit --hook-type commit-msg

test-db: ## PostGIS de test sur le port 5433 (idempotent)
	@docker start gs-test-db >/dev/null 2>&1 || ( docker build -q -t geostudio-postgis:dev deploy/postgis && \
	  docker run -d --name gs-test-db -e POSTGRES_USER=gis -e POSTGRES_PASSWORD=gis -e POSTGRES_DB=gis_test \
	  -p 5433:5432 geostudio-postgis:dev -c wal_level=logical >/dev/null )
	@echo "CORE_TEST_DATABASE_URL=$(DB_URL)"

test: ## Tests des fichiers modifiés par rapport à origin/dev
	CORE_TEST_DATABASE_URL=$(DB_URL) scripts/dev/test-changed.sh

test-core: ## Tests d'un paquet du cœur : make test-core MOD=items
	cd core && CORE_TEST_DATABASE_URL=$(DB_URL) uv run pytest $$(ls tests/test_$(MOD)*.py) -q

test-shell: ## Vitest complet du shell
	cd shell && npm run test

lint: ## Portes statiques (ruff, mypy du cliquet, lint-imports, eslint, prettier)
	cd core && uv run ruff check . && uv run ruff format --check . && uv run lint-imports
	cd shell && npm run lint && npm run format:check

docs: ## Site de doc en --strict
	scripts/docs/build.sh

stack: ## Stack de dev complète (nécessite .env, cf. .env.example)
	docker compose up -d
```

(la cible `test-core` utilise `$$(ls …)` pour qu'un `MOD` sans test échoue clairement ; `make -n` ne
l'exécute pas.)

`scripts/dev/test-changed.sh` :

```bash
#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# QDC-12 : ne lance que les tests du module touché.
#   scripts/dev/test-changed.sh [base]                    # défaut : origin/dev
#   scripts/dev/test-changed.sh --dry-run --files "a b"   # affiche sans lancer (tests)
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
dry=0 files=""
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) dry=1 ;;
    --files) files=$2; shift ;;
    *) base=$1 ;;
  esac
  shift
done
[ -z "$files" ] && files=$(git diff --name-only "${base:-origin/dev}"...HEAD; git diff --name-only)
core_tests=() shell_files=()
for f in $files; do
  case "$f" in
    core/tests/test_*.py) core_tests+=("${f#core/}") ;;
    core/app/*/*) pkg=${f#core/app/}; pkg=${pkg%%/*}
      for t in core/tests/test_"$pkg"*.py; do [ -e "$t" ] && core_tests+=("${t#core/}"); done ;;
    shell/src/*) shell_files+=("${f#shell/}") ;;
  esac
done
run() { if [ "$dry" = 1 ]; then echo "$*"; else eval "$*"; fi; }
if [ ${#core_tests[@]} -eq 0 ] && [ ${#shell_files[@]} -eq 0 ]; then
  echo "Aucun test ciblé pour ces modifications."; exit 0
fi
if [ ${#core_tests[@]} -gt 0 ]; then
  run "cd core && uv run pytest $(printf '%s\n' "${core_tests[@]}" | sort -u | tr '\n' ' ') -q; cd .."
fi
if [ ${#shell_files[@]} -gt 0 ]; then
  run "cd shell && npx vitest related --run ${shell_files[*]}; cd .."
fi
```

`.devcontainer/devcontainer.json` :

```json
{
  "name": "GeoStudio",
  "image": "mcr.microsoft.com/devcontainers/python:3.12",
  "features": {
    "ghcr.io/devcontainers/features/node:1": { "version": "26" },
    "ghcr.io/devcontainers/features/docker-in-docker:2": {},
    "ghcr.io/va-h/devcontainers-features/uv:1": {}
  },
  "forwardPorts": [5173, 8200, 5433],
  "postCreateCommand": "make setup && make test-db",
  "customizations": { "vscode": { "extensions": ["charliermarsh.ruff", "dbaeumer.vscode-eslint"] } }
}
```

(Piège n°3 : vérifier l'identifiant de la feature `uv` sur containers.dev ; à défaut, `pipx install uv`
dans `postCreateCommand`.)

`.github/workflows/contributor-cold-start.yml` : `schedule` hebdomadaire + `workflow_dispatch` ; étapes :
checkout, setup-uv, setup-node 26 (SHA recopiés de `ci.yml`), puis
`time (make setup && make test-db && make test-core MOD=items)` avec `timeout-minutes: 30` au niveau du job
et une étape qui échoue si la durée dépasse 600 s pour la partie `test-core` (mesurée par `date +%s`).
Le chronométrage du « contributeur en 30 min » est la durée totale du job, publiée dans le résumé.

`CONTRIBUTING.md`, en tête de « Running the tests » :

```markdown
Quick path: `make setup` once, `make test-db` (PostGIS on port 5433), then `make test` runs only the
tests of the modules you changed (`make test-core MOD=items`, `make test-shell` for the rest). The
full suites below are what CI runs; you do not need them locally. A ready-made dev container is in
`.devcontainer/`.
```

- [ ] **Step 4 : vert** — `cd core && uv run pytest tests/test_dev_entrypoints.py -q --basetemp=$SCRATCH/pt-bench && cd .. && shellcheck scripts/dev/test-changed.sh && actionlint .github/workflows/contributor-cold-start.yml && make help`

- [ ] **Step 5 : commit**

```bash
chmod +x scripts/dev/test-changed.sh
git add Makefile scripts/dev/test-changed.sh .devcontainer/devcontainer.json .github/workflows/contributor-cold-start.yml core/tests/test_dev_entrypoints.py CONTRIBUTING.md
git commit -m "chore(dev): make test, devcontainer et job de démarrage à froid du contributeur (QDC-12)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 20 : revue de clôture du couloir

**Files :**
- Modify : `CHANGELOG.md` (section `## [Unreleased]`, en anglais), `docs/revue/2026-09-04-backlog.md`,
  `docs/revue/analyse-v1.0/` (aucune modification : les constats se ferment dans le backlog)

- [ ] **Step 1 : portes de qualité** (fichiers touchés seulement)

```bash
cd core
uv run ruff check . && uv run ruff format --check .
uv run python scripts/mypy_ratchet.py   # cliquet .mypy-baseline.json (commande exacte : celle de ci.yml)
uv run lint-imports
PYTHONPATH=. uv run python scripts/fme_coverage_cli.py --check
PYTHONPATH=. uv run python scripts/gen_reference_docs.py --check
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_bench uv run pytest \
  tests/test_pipeline_removed_ops.py tests/test_pipeline_catalog_v1.py tests/test_pipeline_experimental_ops.py \
  tests/test_optional_drivers.py tests/test_deployability.py tests/realservice tests/test_copilot_vllm.py \
  tests/test_copilot_egress.py tests/test_install_script.py tests/test_agentic_bench.py \
  tests/test_agentic_bench_report.py tests/test_reference_docs.py tests/test_docs_site.py \
  tests/test_docs_translations.py tests/test_docs_links.py tests/test_governance_docs.py \
  tests/test_dev_entrypoints.py tests/test_mcp_catalog_doc.py tests/test_error_codes.py \
  -q --basetemp=$SCRATCH/pt-bench
cd ../shell && npm run lint && npm run format:check
npx vitest run src/builder/pipeline/PipelinePalette.test.tsx
npx playwright test e2e/pipeline-palette-essentials.spec.ts e2e/pipeline-experimental-badge.spec.ts --project=chromium
cd .. && actionlint .github/workflows/*.yml && shellcheck scripts/ci/*.sh scripts/dev/*.sh scripts/docs/*.sh
scripts/docs/build.sh
```

OpenAPI : commande de T2 Step 4, diff vide attendu (sinon régénérer les types TS et commiter).

- [ ] **Step 2 : revue finale de couloir** — confiée à un relecteur sans le récit des implémenteurs, sur
`git diff dev...v1/bench`, avec ces jumelles à vérifier (piège n°14) : refus d'op supprimée posé à
l'écriture **et** à l'exécution **et** dans l'aperçu/sidecar (`_prepare` couvre-t-il l'aperçu ? suivre l'appel
réel) ; `RETIRED_SECRET_KINDS` sur la route REST **et** l'outil MCP de secrets ; exception d'egress privée
bornée au seul fournisseur d'instance (et pas au fournisseur par organisation, ni à `app.harvest`/`app.pipelines`
qui partagent `check_url`) ; `ESSENTIAL_OPS` ⊆ op visibles avec les flags par défaut ; liens du site
(`--strict`) ; DCO non appliqué aux PR du propriétaire.

- [ ] **Step 3 : CHANGELOG** (anglais, `## [Unreleased]`) :

```markdown
### Removed (breaking)
- **16 pipeline operations removed** (DATA-08): `writer.trello`, `writer.sns`, `writer.kinesis`,
  `reader.kinesis`, `writer.servicebus`, `writer.azurequeue`, `reader.azurequeue`, `reader.cloudfile`,
  `transform.mcpCall`, `reader.arcgisonline`, `reader.connector.googlesheets`, `writer.slack`, `reader.ckan`,
  `reader.connector.snowflake`, `reader.connector.bigquery`, `reader.connector.databricks`. None could be
  replayed against the real service in CI. Stored pipelines using them stay readable but are refused on
  save and on run, with the suggested replacement. `reader.connector.blob` now reads `s3://` only.
  Secret kinds `oauth2_client`, `snowflake_dsn`, `bigquery_dsn`, `databricks_dsn`,
  `azure_blob_credentials`, `gcs_credentials` can no longer be created (existing ones stay readable).
### Changed
- **No experimental pipeline operation left** (DATA P6): 16 operations graduated after replay against real
  services in CI (`connectors-real` workflow): geocode, route, isochrone, blob (S3), SQL Server, Oracle,
  MongoDB, RabbitMQ, email, FTPS, WMS, WCS, WFS, imageFetch, webMapTiler.
- Pipeline builder palette opens on **Essentials** (18 operations), full catalogue one click away.
### Added
- Self-hosted **vLLM** copilot provider (D7b): `CORE_LLM_ALLOW_PRIVATE_ENDPOINT`, optional API key,
  provider prompt in `install.sh`.
- **Agentic benchmark** (GEO-13): 40 end-to-end MCP tasks, scripted replay gated at 100 % in CI, live
  measurement on two providers (`agentic-bench` workflow).
- **Documentation 1.0**: generated references (environment variables, pipeline operations, CEL), versioned
  MkDocs site (FR/EN), README/getting started/deployment/upgrade in English, GOVERNANCE, SUPPORT
  (no support commitment, D11), DCO for external pull requests (D12), `make test` and a dev container.
```

- [ ] **Step 4 : backlog** — dans `docs/revue/2026-09-04-backlog.md` : une entrée `REV-nnn` (prochain numéro libre)
par constat fermé — DATA-07, DATA-08, GEO-13 (**partiel** tant que la mesure réelle 2 fournisseurs n'est pas
faite : action propriétaire), QDC-10, QDC-11, QDC-12, QDC-13, QDC-14, QDC-15 — avec preuve (fichier de test).
Recalculer le sommaire du backlog mécaniquement. Aucun récit dans `CLAUDE.md` (le contrôleur pose la ligne
`### Livré` et corrige la phrase « Catalogue de pipelines : 152 op brutes / 91 exposées » de `CLAUDE.md` § 7 de
la feuille de route avec le chiffre mesuré : 139 brutes).

- [ ] **Step 5 : commit**

```bash
git add CHANGELOG.md docs/revue/2026-09-04-backlog.md
git commit -m "docs(revue): clôture du couloir v0.6-J (op, banc agentique, docs 1.0)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Écarts

### Constats du périmètre déjà corrigés ou démentis par le code

- **v0.4-E ne pose aucun conteneur de service réel pour les op** (vérifié dans
  `2026-12-06-v04-e-etl-isole-reel-ci.md` : isolation des runs, `etl-worker`, journeys ; aucune op
  expérimentale citée). La mission supposait un recouvrement : il n'y en a pas, toute la graduation est ici.
- **Un job contre un vrai service existe déjà** : `core-s3-real` (`ci.yml:104-134`, MinIO construit depuis les
  sources). La tâche 5 l'étend au lieu de créer une famille `blob`.
- **« Le client OpenAI-compatible suffit-il pour vLLM ? »** : pour le protocole, oui (forme des `tool_calls`,
  `content: null`, `usage` : testé en T11). Pour un vLLM **auto-hébergé**, non : la garde d'egress refuse toute
  IP non globale sans exception possible (`egress_guard.py:35-46,75-77`) et la clé d'API est obligatoire
  (`llm_provider.py:172`). `.env.example:87` annonce vLLM depuis SP-20 : récit démenti par le code (piège n°12),
  corrigé en T11.
- **D7 « fournisseur demandé à l'installation »** : absent de `scripts/install.sh` et d'aucun autre plan ;
  ajouté en T11.
- **Catalogue mesuré** : 155 op brutes / 32 expérimentales (la feuille de route § 7 le dit aussi ; `CLAUDE.md`
  dit encore 152).
- **Éval copilote existante** (`core/scripts/copilot_eval.py`, 29 cas) : elle valide des réponses de
  générateurs, pas des tâches d'agent. Le banc ne la remplace pas et ne la modifie pas ; il réutilise
  `OpenAICompatibleLLMProvider`, `McpLoopbackSession`, `seed_demo` et le patron `lifespan_context` + `ASGITransport`
  de `test_copilot_mcp_loopback.py`.

### Décisions confirmées par Tanguy (2026-12-06) : les 5 suppressions (slack, ckan, snowflake, bigquery, databricks) sont actées

- **5 op hors des deux listes de DATA § 5 supprimées** : `writer.slack` (remplacé par `transform.httpCall`),
  `reader.ckan` (la fédération CKAN reste dans `app.harvest`), Snowflake, BigQuery, Databricks (aucun compte de
  rejeu). Alternative si Tanguy préfère : graduer `writer.slack` contre Mattermost (webhooks entrants
  compatibles Slack, image lourde) et `reader.ckan` contre `ckan-docker` (Solr + Redis + Postgres) ; garder un
  entrepôt si un client fournit un compte (marqueur manuel, comme `databricks_manual`, mais l'op resterait alors
  hors porte P6).
- **`reader.connector.blob` restreint à `s3://`** : `azure_blob_credentials` n'a pas de champ d'endpoint (pas
  d'Azurite possible) et `gcs_credentials` exige un vrai compte de service Google. S3 couvre AWS et tout stockage
  compatible (MinIO, Garage, Ceph…).
- **Mécanisme expérimental conservé** (flag, champs d'API) avec un ensemble vide : le retirer est une rupture de
  contrat qui relève de l'ADR de stabilité du couloir H.
- **Le banc évalue un agent MCP externe**, pas le copilote du builder : le copilote a une allowlist de 9 outils et
  des opérations côté client non vérifiables en base ; la promesse 1.0 (« des agents IA peuvent opérer sous vos
  droits ») porte sur le serveur MCP.
- **Aucune migration** (plage 0290-0299 inutilisée) : les configs stockées avec une op supprimée restent
  lisibles ; elles sont refusées à l'écriture et à l'exécution avec un remplacement. Un pipeline planifié qui en
  contient une échouera à chaque échéance jusqu'à correction : si Tanguy veut suspendre ces planifications
  automatiquement, c'est une migration de données à poser dans cette plage.

### Reportés

- **Mesure réelle du banc sur 2 fournisseurs** : action propriétaire (GPU ou point d'accès vLLM + fournisseur
  hébergé + secrets `BENCH_*`). Le couloir livre le harnais, le mode scripté à 100 % en CI et le workflow ; GEO-13
  reste **partiel** dans le backlog jusqu'à la mesure.
- **Publication du site** : activation de GitHub Pages (action propriétaire), premier déploiement au premier tag.
- **Références en anglais** : hors D2 (seuls README, démarrage, déploiement — plus la montée de version — sont
  traduits) ; le site retombe sur le FR.
- **Référence d'API REST stylisée** (Redoc/Swagger dans le site) : le site lie `core/openapi.json` ; le contrat
  complet est produit par le couloir H.
- **Image « connecteurs » publiée** : déjà reportée par v0.3-B ; les op graduées à pilote optionnel (SQL Server,
  Oracle, MongoDB, RabbitMQ, blob) en dépendent pour être utilisables sur une installation par images publiées.
  À trancher avant 1.0 (sinon : documenter `--build-arg CORE_EXTRAS=connectors`).

### Hypothèses à vérifier en premier par l'implémenteur (piège n°3)

1. **Images de CI** : noms exacts des variables et tags immuables de `mediagis/nominatim`,
   `gis-ops/docker-valhalla` (variable `tile_urls`, construction des tuiles au démarrage), `gvenzl/oracle-free`
   (`healthcheck.sh`), `mssql/server:2022` (chemin de `sqlcmd`), `axllent/mailpit` (`MP_SMTP_TLS_*`,
   `MP_SMTP_REQUIRE_STARTTLS`), `stilliard/pure-ftpd` (`--tls=2`, plage passive), GeoServer (données de démo
   `topp:states`, `nurc:Arc_Sample`, identifiant WCS 2.0 `nurc__Arc_Sample`). Les vérifier sur l'image elle-même.
2. **Garde d'egress dans les tests réels** : aucun module n'importe `is_internal` par son nom (vérifié :
   `grep -rn "is_internal" core/app` → seul `egress_guard.py`), donc la fixture `loopback_egress` couvre
   `check_url` partout ; le routage a sa propre garde qui accepte déjà un hôte privé égal à `CORE_ROUTING_URL`.
   Le géocodage a une allowlist par défaut (`data.geopf.fr`) : la surcharger dans le test.
3. **Confiance TLS** : `ftplib`, `smtplib` et `ssl.create_default_context()` lisent `SSL_CERT_FILE` ; httpx aussi
   (`trust_env`), `requests` lit `REQUESTS_CA_BUNDLE`. Vérifier que chaque op graduée construit son contexte TLS
   par défaut (sinon le test échoue sur la vérification du certificat : ne jamais désactiver la vérification dans
   l'op).
4. **Signatures des op** (T7-T9) : les noms de paramètres et de fonctions cités viennent de la lecture du code au
   2026-12-06, avant les renommages de v0.3-B et les unités de v0.3-A. Les recopier depuis le code fusionné.
5. **Résultats MCP** : `McpLoopbackSession.call_tool` ne lit que le premier bloc de contenu
   (`mcp_loopback.py:198`). Pour un outil qui renvoie une liste, vérifier la forme réelle (bloc unique JSON ou un
   bloc par élément) avant d'écrire les références `$N.…` des trajectoires.
6. **Remise à zéro du banc** : le `TRUNCATE` de toutes les tables du cœur pendant que l'application tourne
   (lifespan ouvert) ; vérifier qu'aucune tâche de fond du lifespan ne réécrit entre deux tâches. Sinon, ouvrir
   un lifespan par tâche (plus lent).
7. **MkDocs** : compatibilité `mkdocs-static-i18n` + `mike` + Material sur les versions épinglées, et
   comportement de `exclude_docs` avec les liens des guides vers `docs/revue/…` (un lien vers une page exclue
   fait échouer `--strict` : le remplacer par un lien GitHub absolu).
8. **Coût CI** : 5 familles × ~10-25 min chaque lundi et sur les PR qui touchent les op. Si c'est trop, restreindre
   `pull_request` à la famille dont les fichiers changent (filtre de chemins par famille) ; consigner la mesure.
