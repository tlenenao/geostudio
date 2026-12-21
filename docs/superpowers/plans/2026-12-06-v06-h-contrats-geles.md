# v0.6-H « Contrats gelés » : plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal :** geler les trois contrats publics de GeoStudio pour la 1.0-rc : l'API REST (OpenAPI complète,
outillée par `oasdiff` bloquant), les documents déclaratifs (`schemaVersion` + migrateurs montants, JSON
Schema par kind en REST et en resource MCP) et le SDK d'extensions ouvert aux tiers (iframe sandbox +
`postMessage`, props schématisées, contrat DOM v1 gelé).

**Architecture :** trois blocs indépendants, exécutables dans cet ordre (A puis B, C, D en parallèle
interne si la RAM le permet). **A** : l'export OpenAPI allume tous les flags, un post-traitement unique
(`app/api_contract.py`) pose `x-experimental`/`x-stability-level` et publie le catalogue `ErrorCode`, un
script `oasdiff` compare au dernier tag. **B** : un validateur `before` unique de `BuilderConfig` applique
la chaîne de migrateurs (`app/configs/document_migrations.py`) à **toute** lecture et écriture, testée sur
un corpus figé écrit par la v0.2.0. **C** : sur les modèles de props de v0.5-G, gel strict (`extra="forbid"`,
clés mortes retirées par le migrateur), typage des props structurées, props d'extension typées par leur
manifeste et catalogue `/v1/schemas/widgets`. **D** : le shell rend une extension dans une `<iframe sandbox="allow-scripts">`
d'origine opaque qui charge un pont (`/sandbox/bridge.js`) reproduisant le contrat DOM v1 au-dessus de
`postMessage`. Le mode in-DOM ne reste que pour les origines « de confiance » déclarées par l'opérateur.

**Tech Stack :** FastAPI/Pydantic 2, Alembic, FastMCP,
oasdiff (binaire Go, CI seulement), React 19 + Vitest + Playwright, nginx, Traefik, Helm.

## Global Constraints

- Sources par ordre d'autorité : `docs/vision/2026-12-06-feuille-de-route-v1.0.md` (§ 3 v0.6, § 5, **§ 6 D6**
  « SDK ouvert aux tiers : sandbox iframe dans le périmètre 1.0 »), `docs/revue/analyse-v1.0/01-core-architecture.md`,
  `02-securite-tenant.md`, `04-shell-frontend.md`, `07-geo-standards-ia-sdk.md`, `CLAUDE.md`, puis le code réel.
- Constats fermés : **CORE-02, CORE-16, GEO-02, GEO-03, GEO-04, GEO-14, GEO-20, SEC-09** (reste : sandbox),
  **SHELL-10** (partie cœur et contrat) ; § 5 « Extensions hors sandbox : refuser dès que la sandbox est livrée ».
- Porte V2 visée : OpenAPI générée avec **tous** les flags ; `oasdiff breaking` bloquant ; catalogue des codes
  d'erreur publié ; `schemaVersion` + migrateur sur chaque kind ; ADR « stabilité et dépréciation » couvrant
  REST, MCP, documents, webhooks et env.
- **Migrations réservées : 0270-0279. Ce plan en utilise une : `0270_extension_isolation`.**
- Base de test : `gs_v1_contract` sur le conteneur de test (port hôte 5433). Une fois par shell :
  `export SCRATCH=<scratchpad de la session>`.
- Commande cœur type : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_contract uv run pytest tests/<fichier>.py -q --basetemp=$SCRATCH/pt-v06h`
- Commande shell type : `cd shell && npx vitest run src/<chemin>.test.ts` ; E2E : `cd shell && npx playwright test e2e/<spec>.spec.ts --project=chromium`.
- Régénération OpenAPI + types (après toute route/modèle modifié) :
  `cd core && PYTHONPATH=. CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" uv run python scripts/export_openapi.py openapi.json && cd ../shell && npm run gen:api-types`
  (si la v0.2.1/v0.3 a ajouté un `DATABASE_URL` obligatoire à cette incantation, reprendre celle de `ci.yml`).
- Toute nouvelle lecture d'environnement passe par `get_settings()` (garde de v0.3-B) ; toute nouvelle erreur
  par `ApiError(status, ErrorCode.X, detail)` (catalogue de v0.3-B) avec mise à jour de
  `core/tests/fixtures/error_codes.txt`.
- Pas de `docker compose up`, pas de build d'image, pas de suite complète. Un job CI se vérifie par
  `actionlint` + exécution locale du script.
- Commits conventionnels **en français**, `git add` ciblé, terminés par
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Vérifier soi-même `git show --stat`.
- Prose en français ; code et identifiants en anglais ; `CHANGELOG.md` en anglais (convention du fichier,
  section `[Unreleased]`, sous-section « Breaking » pour les ruptures).
- **Fichiers partagés entre couloirs touchés** (petites insertions localisées) : `core/app/main.py` (tâche 2 :
  une ligne dans `_openapi()`), `docker-compose.yml` et `docker-compose.prod.yml` (tâches 11, 15),
  `.env.example` (tâche 11), `CHANGELOG.md` (tâches 3, 4, 8, 11, 13, 17), `docs/revue/2026-09-04-backlog.md`
  (tâche 17), `docs/revue/inventaire-fonctionnalites.jsonl` (tâches 7, 10), `shell/src/api/itemClient.ts`
  (non touché). Fichiers générés à conflit certain avec I et J : `core/openapi.json`,
  `shell/src/api/generated/core-schema.d.ts` (résolution = régénérer, jamais fusionner à la main).
- Numéros d'ADR pris : **0030** (stabilité et dépréciation) et **0031** (SDK ouvert, sandbox). Le couloir I
  (« ADR périmètre OGC 1.0 ») prend le numéro libre suivant à sa fusion.

## Dépendances vers d'autres couloirs

| Couloir | Ce que ce plan consomme | Si absent au démarrage |
|---|---|---|
| v0.2.1 URG (T14) | version unique (`info.version` = version du dépôt) | la tâche 1 ne touche pas à la version |
| v0.3-B CORE (T1-T8, T9, T17) | `app.settings.get_settings()/reset_settings()`, `ErrorCode`, `ApiError`, `problem()`, fixture `core_db`, `POST /v1/geocode/batch` en `deprecated=True` | bloquant : ne pas démarrer avant la fusion de v0.3-B |
| v0.4-D SEC (T13) | `ExtensionCreate.integrity` obligatoire | bloquant pour la tâche 11 |
| v0.5-F UX (D13, migration 0251) | un seul type visible « App » (kinds `app`/`dashboard`/`site` conservés en interne) ; D13 (widget carte → item `map`) | la tâche 5 (corpus) révèle les incompatibilités ; voir « Écarts » |
| v0.5-G SHELL (T9-T13) | `core/app/configs/widget_props.py` (`WIDGET_PROPS`, `WidgetProps`, `BStr`/`BNum`/`BBool`/`Objs`, `widget_props_errors`, `widget_props_json_schema`), validation dans `document_warnings`, cliquet DTO `scripts/dto-parity.json` + `Received`/`Sent` | bloquant pour les tâches 8-10 (et le Step 7 de la tâche 1) |
| v0.6-I STD (parallèle) | rien ; I touche `app/ows`, `/conformance`, STAC, tuiles | après la fusion de H, toute rupture REST de I ajoute sa ligne à `core/api-breaking-accepted.txt` |
| v0.6-J BENCH (parallèle) | rien ; J touche le catalogue d'op, le banc agentique, le site de doc | J peut publier `core/openapi.json` (désormais complet) sur le site de doc |

## Carte des fichiers

| Fichier | Rôle | Tâches |
|---|---|---|
| `core/scripts/export_openapi.py` | export avec tous les flags (`FLAG_FUNCTIONS`, `CONTRACT_ENV`) | 1 |
| `core/app/api_contract.py` (créé) | `annotate_contract()` : `x-experimental`, `x-stability-level`, enum `ErrorCode` | 2 |
| `scripts/check_api_breaking.sh` (créé), `core/api-breaking-accepted.txt` (créé) | porte `oasdiff` | 3 |
| `docs/adr/0030-stabilite-et-depreciation-du-contrat.md` (créé) | politique de stabilité | 3 |
| `core/app/configs/document_migrations.py` (créé) | `CURRENT_SCHEMA_VERSION`, `STEPS`, `upgrade_document()` | 4, 5, 8 |
| `core/tests/fixtures/documents_v0_2/` (créé) | corpus figé écrit par la v0.2.0 + `_dump.py` | 5 |
| `shell/src/api/configSchemaVersion.ts` (créé) | `CONFIG_SCHEMA_VERSION` du shell | 6 |
| `core/app/configs/schemas.py` | `schemaVersion`, `KIND_PAYLOAD_FIELD`, `kind_json_schema()` | 4, 7 |
| `core/app/schemas_routes.py` | `GET /v1/schemas`, `/v1/schemas/{kind}`, `/v1/schemas/widgets` | 7, 10 |
| `core/app/configs/widget_props.py` (v0.5-G) | gel strict, modèles structurés, `extension_props_model()`, `widget_json_schemas()` | 8, 9, 10 |
| `core/app/configs/document_migrations_v2_widget_keys.json` (créé) | instantané figé des props déclarées (étape 1→2) | 8 |
| `core/app/configs/widget_registry.py` | props des extensions validées à l'écriture | 10 |
| `core/alembic/versions/0270_extension_isolation.py` (créé) | colonne `extensions.isolation` | 10 |
| `shell/public/sandbox/frame.html`, `shell/public/sandbox/bridge.js` (créés) | document et pont de la sandbox | 11 |
| `shell/src/builder/sandbox/protocol.ts`, `SandboxHost.tsx` (créés) | protocole `postMessage`, hôte parent | 11, 12 |
| `shell/e2e/extension-sandbox.spec.ts`, `shell/e2e/fixtures/sandbox-probe-widget.js` (créés) | falsification | 13 |
| `core/app/security/traefik_render.py`, `shell/nginx.conf`, compose, Helm | CSP et en-têtes de `/sandbox/` | 14 |
| `shell/src/builder/wc/domContract.ts` (créé) | contrat DOM v1 gelé | 15 |
| `docs/adr/0031-sdk-ouvert-sandbox-iframe.md` (créé) | décision D6 | 15 |

---

## Bloc A : OpenAPI complète et outillée

### Task 1 : export OpenAPI avec tous les flags allumés

**Constats :** CORE-02, GEO-02.

**Files :**
- Modify : `core/scripts/export_openapi.py` (tout le fichier)
- Modify : `core/tests/test_export_openapi.py`
- Modify : `.github/workflows/ci.yml:326-335` (job `api-types-drift` : diff de `core/openapi.json`)
- Regenerate : `core/openapi.json`, `shell/src/api/generated/core-schema.d.ts`

**Interfaces :**
- Produit : `scripts.export_openapi.FLAG_FUNCTIONS: dict[str, str]` (expression de garde de `main.py` → variable
  d'environnement), `CONTRACT_ENV: dict[str, str]`, `contract_env()` (gestionnaire de contexte), `main(output_path: str) -> None`.
- Produit : `core/openapi.json` décrit les routes de pipelines, export, app-exports, OWS/WMS, tileset3d,
  terrain3d, raster, copilote et admin-tools.

- [ ] **Step 0 : base du couloir (idempotent)**

```bash
docker exec gs-v1-test psql -U gis -d gis_test -tc "SELECT 1 FROM pg_database WHERE datname='gs_v1_contract'" | grep -q 1 \
  || docker exec gs-v1-test psql -U gis -d gis_test -c "CREATE DATABASE gs_v1_contract"
docker exec gs-v1-test psql -U gis -d gs_v1_contract -c "CREATE EXTENSION IF NOT EXISTS postgis; CREATE EXTENSION IF NOT EXISTS vector; CREATE EXTENSION IF NOT EXISTS pg_trgm"
```

(Nom du conteneur : `gs-v1-test` selon le plan maître § 3 ; adapter s'il s'appelle `postgis-test`.)

- [ ] **Step 1 : tests rouges** — remplacer `core/tests/test_export_openapi.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""CORE-02 / GEO-02 : le contrat publié décrit TOUTES les surfaces, flags allumés."""

import ast
import json
import os
import pathlib

from scripts.export_openapi import CONTRACT_ENV, FLAG_FUNCTIONS, contract_env, main

CORE = pathlib.Path(__file__).resolve().parents[1]

FLAGGED_PREFIXES = (
    "/v1/pipelines",
    "/v1/export",
    "/v1/app-exports",
    "/v1/ows/wfs",
    "/v1/ows/wms",
    "/v1/tileset3d",
    "/v1/terrain3d",
    "/v1/raster",
    "/v1/copilot",
    "/v1/admin-tools",
)


def test_main_writes_valid_openapi_json(tmp_path, core_db):
    output = tmp_path / "openapi.json"
    main(str(output))
    schema = json.loads(output.read_text())
    assert schema["openapi"].startswith("3.")
    for path in ("/v1/configs", "/v1/me", "/health"):
        assert path in schema["paths"]


def test_export_publishes_every_flagged_surface(tmp_path, core_db):
    output = tmp_path / "openapi.json"
    main(str(output))
    paths = json.loads(output.read_text())["paths"]
    missing = [p for p in FLAGGED_PREFIXES if not any(k.startswith(p) for k in paths)]
    assert missing == []


def test_every_router_guard_of_main_is_turned_on_by_the_export():
    """Un nouveau `if is_x_enabled(): v1_router.include_router(...)` dans main.py sans entrée
    dans FLAG_FUNCTIONS ferait disparaître sa surface du contrat publié (CORE-02)."""
    tree = ast.parse((CORE / "app/main.py").read_text())
    guards: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and any("include_router" in ast.unparse(s) for s in node.body):
            guards |= {ast.unparse(c.func) for c in ast.walk(node.test) if isinstance(c, ast.Call)}
    assert guards == set(FLAG_FUNCTIONS)
    assert set(FLAG_FUNCTIONS.values()) <= set(CONTRACT_ENV)


def test_contract_env_is_restored(monkeypatch):
    monkeypatch.delenv("CORE_ETL_ENABLED", raising=False)
    monkeypatch.setenv("CORE_OWS_ENABLED", "false")
    with contract_env():
        assert os.environ["CORE_ETL_ENABLED"] == "true"
        assert os.environ["CORE_OWS_ENABLED"] == "true"
    assert "CORE_ETL_ENABLED" not in os.environ
    assert os.environ["CORE_OWS_ENABLED"] == "false"
```

- [ ] **Step 2 : rouge** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_contract uv run pytest tests/test_export_openapi.py -q --basetemp=$SCRATCH/pt-v06h` ; attendu : `ImportError: cannot import name 'CONTRACT_ENV'`.

- [ ] **Step 3 : implémentation** — `core/scripts/export_openapi.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Export du contrat OpenAPI (CORE-02, GEO-02, ADR 0030).

Le document publié décrit TOUTES les surfaces : chaque garde `if is_x_enabled():` de
`app/main.py` est allumée le temps de l'export (test_export_openapi vérifie que la liste est
complète). Aucun lien présigné n'est signé et aucun secret réel n'est lu : les valeurs posées ici
ne servent qu'à franchir les gardes de démarrage, et sont retirées après l'export.
"""

import contextlib
import json
import os
import sys
from collections.abc import Iterator

# Expression de garde telle qu'écrite dans app/main.py → variable qui l'allume.
FLAG_FUNCTIONS: dict[str, str] = {
    "is_etl_enabled": "CORE_ETL_ENABLED",
    "is_export_enabled": "CORE_EXPORT_ENABLED",
    "is_appexport_enabled": "CORE_APPEXPORT_ENABLED",
    "ows_routes.is_ows_enabled": "CORE_OWS_ENABLED",
    "wms_routes.is_wms_enabled": "CORE_OWS_WMS_ENABLED",
    "is_tileset3d_enabled": "CORE_TILESET3D_ENABLED",
    "is_terrain3d_enabled": "CORE_TERRAIN3D_ENABLED",
    "is_raster_enabled": "CORE_RASTER_ENABLED",
    "is_copilot_enabled": "CORE_LLM_PROVIDER",
    "is_admin_tools_enabled": "CORE_ADMIN_TOOLS_ENABLED",
}

CONTRACT_ENV: dict[str, str] = {
    **{name: "true" for name in FLAG_FUNCTIONS.values()},
    "CORE_LLM_PROVIDER": "openai",  # le copilote s'allume par la présence d'un fournisseur
    "CORE_ADMIN_TOOLS_TOKEN_SECRET": "openapi-export-only",  # garde reject_admin_tools_without_secret
    "S3_PUBLIC_ENDPOINT_URL": "http://localhost:9000",  # garde REV-315
}


def _reset_settings() -> None:
    from app.settings import reset_settings

    reset_settings()


@contextlib.contextmanager
def contract_env() -> Iterator[None]:
    saved = {name: os.environ.get(name) for name in CONTRACT_ENV}
    os.environ.update(CONTRACT_ENV)
    _reset_settings()
    try:
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        _reset_settings()


def main(output_path: str) -> None:
    with contract_env():
        from app.main import create_app

        schema = create_app().openapi()
    with open(output_path, "w") as f:
        json.dump(schema, f, indent=2, sort_keys=True)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "openapi.json")
```

Si `create_app()` lève avec un flag allumé (une garde de démarrage propre à une capacité exige une autre
variable : clé S3 dédiée, URL TiTiler…), ajouter la variable manquante à `CONTRACT_ENV` avec une valeur
factice et un commentaire nommant la garde ; ne jamais retirer le flag.

- [ ] **Step 4 : falsification** — retirer `"is_raster_enabled"` de `FLAG_FUNCTIONS` : les tests 2 et 3
  échouent (`/v1/raster` manquant, ensembles différents) ; remettre.

- [ ] **Step 5 : vert** — commande du Step 2 : `4 passed`.

- [ ] **Step 6 : CI** — dans `.github/workflows/ci.yml`, job `api-types-drift`, remplacer la dernière ligne
  `- run: git diff --exit-code -- shell/src/api/generated/core-schema.d.ts` par :

```yaml
      # CORE-02 : le contrat committé est celui de l'export (tous flags allumés), types TS compris.
      - run: git diff --exit-code -- core/openapi.json shell/src/api/generated/core-schema.d.ts
```

  puis `actionlint .github/workflows/ci.yml` (attendu : aucune sortie).

- [ ] **Step 7 : régénérer et compiler** — incantation des Global Constraints, puis :

```bash
python3 -c "import json;d=json.load(open('core/openapi.json'));print(len(d['paths']))"   # attendu : > 230 (179 en v0.2.0)
cd shell && npx tsc --noEmit -p tsconfig.json
```

  Une erreur `tsc` signifie qu'un DTO dérivé de l'OpenAPI (v0.5-G) ou un type écrit à la main pour une
  surface jusqu'ici absente diverge du contrat réel : corriger le type du shell (le contrat fait foi), le
  consigner dans le rapport de tâche.

- [ ] **Step 7b : fermer les DTO `pending` du cliquet de v0.5-G** — v0.5-G (T9-T10) a laissé dans
  `shell/scripts/dto-parity.json` (`pending`) les types dont le schéma manquait à l'export (surfaces derrière flag). Pour
  chaque nom encore listé : `grep -n '"<Nom>' core/openapi.json` ; s'il existe désormais un schéma, ajouter à
  `shell/src/api/dtoParity.types.ts` la ligne
  `export type _<Nom> = Received<<Nom>, G["<SchemaCœur>"]>;` (réponse lue par le shell) ou
  `export type _<Nom> = Sent<<Nom>, G["<SchemaCœur>"]>;` (corps envoyé), importer le type du shell, et retirer le nom de
  `pending`. Puis `cd shell && npx tsc --noEmit -p tsconfig.json && node scripts/check-dto-parity.mjs` (verts). Un type
  sans schéma cœur même flags allumés reste `pending` avec une raison dans le rapport. Si v0.5-G n'a pas livré le
  cliquet, sauter ce step et le consigner.

- [ ] **Step 8 : commit**

```bash
git add core/scripts/export_openapi.py core/tests/test_export_openapi.py core/openapi.json \
  shell/src/api/generated/core-schema.d.ts .github/workflows/ci.yml \
  shell/scripts/dto-parity.json shell/src/api/dtoParity.types.ts
git commit -m "feat(core): contrat OpenAPI exporté avec toutes les capacités allumées

CORE-02/GEO-02 : pipelines, export, OWS/WMS, 3D, raster, copilote et
admin-tools entrent dans core/openapi.json ; une garde AST refuse tout
nouveau flag de routeur oublié par l'export ; la CI compare aussi le JSON.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2 : annotations de stabilité et catalogue d'erreurs dans le contrat

**Constats :** GEO-03 (partie contrat), CORE-16 (partie `deprecated`).

**Files :**
- Create : `core/app/api_contract.py`
- Modify : `core/app/main.py` (`_openapi()`, juste avant `app.openapi_schema = schema`)
- Modify : `core/app/geocoding/routes.py:65` (`openapi_extra={"x-sunset": "2027-07-01"}`)
- Modify : `core/tests/test_openapi_contract.py`
- Modify : `core/pyproject.toml` (contrat « leaf modules » de `lint-imports` si `app.api_contract` doit y figurer : il n'importe que `app.error_codes`)
- Regenerate : `core/openapi.json`, types TS

**Interfaces :**
- Consomme : `app.error_codes.ErrorCode` (v0.3-B).
- Produit : `app.api_contract.EXPERIMENTAL_PATH_PREFIXES: tuple[str, ...]`, `annotate_contract(schema: dict) -> dict`.
- Produit (contrat) : opérations hors contrat porteuses de `x-experimental: true` et `x-stability-level: "alpha"` ;
  `components.schemas.ErrorCode` = `{"type": "string", "enum": [...]}` ; toute opération `deprecated: true`
  porte `x-sunset: "YYYY-MM-DD"`.

- [ ] **Step 1 : tests rouges** — ajouter à `core/tests/test_openapi_contract.py` :

```python
import re

from app.api_contract import EXPERIMENTAL_PATH_PREFIXES
from app.error_codes import ErrorCode
from scripts.export_openapi import contract_env

_METHODS = {"get", "put", "post", "delete", "patch", "options", "head", "trace"}


def _contract_schema() -> dict:
    with contract_env():
        return TestClient(create_app()).get("/openapi.json").json()


def _operations(schema: dict):
    for path, ops in schema["paths"].items():
        for method, op in ops.items():
            if method in _METHODS:
                yield path, method, op


def test_experimental_surfaces_are_flagged_and_only_them(core_db):
    schema = _contract_schema()
    for path, method, op in _operations(schema):
        experimental = path.startswith(EXPERIMENTAL_PATH_PREFIXES)
        assert op.get("x-experimental", False) is experimental, f"{method.upper()} {path}"
        assert (op.get("x-stability-level") == "alpha") is experimental, f"{method.upper()} {path}"


def test_every_experimental_prefix_matches_a_published_path(core_db):
    paths = _contract_schema()["paths"]
    assert all(any(p.startswith(prefix) for p in paths) for prefix in EXPERIMENTAL_PATH_PREFIXES)


def test_error_catalogue_is_part_of_the_contract(core_db):
    published = _contract_schema()["components"]["schemas"]["ErrorCode"]
    assert published["type"] == "string"
    assert published["enum"] == sorted(code.value for code in ErrorCode)


def test_deprecated_operations_announce_their_sunset(core_db):
    deprecated = [
        (path, method, op) for path, method, op in _operations(_contract_schema()) if op.get("deprecated")
    ]
    assert deprecated, "POST /v1/geocode/batch est dépréciée depuis v0.3 (CORE § 5)"
    for path, method, op in deprecated:
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", op.get("x-sunset", "")), f"{method.upper()} {path}"
```

  Ajouter aussi le paramètre `core_db` à `test_openapi_contract` existant s'il construit `create_app()` sans base.

- [ ] **Step 2 : rouge** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_contract uv run pytest tests/test_openapi_contract.py -q --basetemp=$SCRATCH/pt-v06h` ; attendu : `ModuleNotFoundError: No module named 'app.api_contract'`.

- [ ] **Step 3 : implémentation** — `core/app/api_contract.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Annotations de stabilité du document OpenAPI (GEO-03, CORE-16, ADR 0030).

Une surface hors contrat 1.0 reste publiée (découvrable, typée) mais marquée : `x-experimental`
pour les humains et les agents, `x-stability-level: alpha` pour oasdiff, qui n'y signale pas de
rupture. Le catalogue des codes d'erreur (v0.3-B) entre dans le contrat sous forme d'enum : en
retirer une valeur devient une rupture détectée par oasdiff.
"""

from app.error_codes import ErrorCode

# ADR 0030 § « Surfaces expérimentales ». Toute entrée ajoutée ici est justifiée dans l'ADR.
EXPERIMENTAL_PATH_PREFIXES: tuple[str, ...] = (
    "/v1/admin-tools/",  # passerelle interne du shell vers les consoles d'exploitation
    "/v1/app-exports",  # export d'app autoporté : dépend du runtime prébâti (profil appexport)
    "/v1/routing/",  # service tiers Valhalla, non livré par défaut (ADR 0025)
)

_METHODS = frozenset({"get", "put", "post", "delete", "patch", "options", "head", "trace"})


def annotate_contract(schema: dict) -> dict:
    for path, ops in schema.get("paths", {}).items():
        if not path.startswith(EXPERIMENTAL_PATH_PREFIXES):
            continue
        for method, op in ops.items():
            if method in _METHODS and isinstance(op, dict):
                op["x-experimental"] = True
                op["x-stability-level"] = "alpha"
    schema.setdefault("components", {}).setdefault("schemas", {})["ErrorCode"] = {
        "title": "ErrorCode",
        "type": "string",
        "description": (
            "Catalogue des codes d'erreur (champ `code` des réponses RFC 7807). Contrat client : "
            "une valeur n'est jamais retirée après 1.0 (ADR 0030)."
        ),
        "enum": sorted(code.value for code in ErrorCode),
    }
    return schema
```

  `core/app/main.py`, dans `_openapi()`, remplacer `app.openapi_schema = schema` par :

```python
        app.openapi_schema = annotate_contract(schema)  # GEO-03 : stabilité + catalogue d'erreurs
```

  et ajouter `from app.api_contract import annotate_contract` aux imports.

  `core/app/geocoding/routes.py`, décorateur de `POST /batch` (déjà `deprecated=True` depuis v0.3-B T17) :
  ajouter `openapi_extra={"x-sunset": "2027-07-01"}` (même date que l'en-tête `Sunset` posé par v0.3-B).

- [ ] **Step 4 : falsification** — commenter `op["x-stability-level"] = "alpha"` : le test 1 échoue ; remplacer
  `"/v1/routing/"` par `"/v1/routage/"` : le test 2 échoue ; retirer l'`openapi_extra` du géocodage : le test 4
  échoue. Remettre.

- [ ] **Step 5 : vert** — commande du Step 2 ; puis `uv run lint-imports` (attendu : contrats « kept »).

- [ ] **Step 6 : régénérer** (incantation) ; `grep -c '"x-experimental": true' core/openapi.json` (attendu : ≥ 8).

- [ ] **Step 7 : commit**

```bash
git add core/app/api_contract.py core/app/main.py core/app/geocoding/routes.py \
  core/tests/test_openapi_contract.py core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "feat(core): stabilité et catalogue d'erreurs publiés dans le contrat OpenAPI

GEO-03 : x-experimental/x-stability-level sur admin-tools, app-exports et
routing ; enum ErrorCode dans components ; toute opération dépréciée
annonce sa date de retrait (x-sunset).

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3 : `oasdiff` bloquant et ADR « stabilité et dépréciation »

**Constats :** CORE-16, GEO-03.

**Files :**
- Create : `scripts/check_api_breaking.sh` (exécutable), `core/api-breaking-accepted.txt`
- Create : `docs/adr/0030-stabilite-et-depreciation-du-contrat.md`
- Modify : `docs/adr/README.md` (ligne d'index), `.github/workflows/ci.yml` (job `api-breaking`), `CHANGELOG.md`

**Interfaces :**
- Produit : `scripts/check_api_breaking.sh [<ref de base>]` — sans argument, base = dernier tag `v*`
  (`git describe --tags --abbrev=0 --match 'v*'`) ; binaire lu dans `$OASDIFF` (défaut `oasdiff`) ; sort ≠ 0
  sur toute rupture `ERR` non listée dans `core/api-breaking-accepted.txt`.
- Règle produite (ADR 0030) : le fichier des ruptures acceptées est **vidé à chaque tag de release** ; toute
  ligne ajoutée a son entrée `Breaking` au CHANGELOG.

- [ ] **Step 1 : vérifier l'outil réel (piège n°3)**

```bash
gh release view --repo oasdiff/oasdiff --json tagName -q .tagName          # ex. v1.x.y
V=$(gh release view --repo oasdiff/oasdiff --json tagName -q .tagName | sed 's/^v//')
mkdir -p $SCRATCH/oasdiff && cd $SCRATCH/oasdiff
gh release download "v$V" --repo oasdiff/oasdiff -p "oasdiff_${V}_linux_amd64.tar.gz" -p "checksums.txt"
grep "oasdiff_${V}_linux_amd64.tar.gz" checksums.txt     # empreinte à reporter dans ci.yml
tar -xzf "oasdiff_${V}_linux_amd64.tar.gz" oasdiff && ./oasdiff breaking --help | grep -E "fail-on|err-ignore|format"
```

  Consigner dans le rapport : version, empreinte, nom exact des options `--fail-on`, `--err-ignore`,
  `--format`, et la sémantique de `x-stability-level` (doc du dépôt `oasdiff/oasdiff`, fichier
  `docs/STABILITY.md` ou équivalent). Si l'un diffère du script ci-dessous, corriger le script.

- [ ] **Step 2 : test rouge (exécution locale)**

```bash
cd /home/lenen/projets/geostudio
OASDIFF=$SCRATCH/oasdiff/oasdiff scripts/check_api_breaking.sh v0.2.0
```

  Attendu : `No such file or directory` (script absent).

- [ ] **Step 3 : implémentation** — `scripts/check_api_breaking.sh` :

```bash
#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# GEO-03 / CORE-16 (ADR 0030) : refuse toute rupture du contrat REST par rapport au dernier
# tag publié, ou à la référence passée en argument. Ruptures assumées et documentées au
# CHANGELOG : core/api-breaking-accepted.txt (vidé à chaque tag de release).
set -euo pipefail
ROOT="$(git rev-parse --show-toplevel)"
BASE_REF="${1:-$(git -C "$ROOT" describe --tags --abbrev=0 --match 'v*')}"
OASDIFF="${OASDIFF:-oasdiff}"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
git -C "$ROOT" show "${BASE_REF}:core/openapi.json" > "$tmp/base.json"
echo "Contrat de référence : ${BASE_REF}"
"$OASDIFF" breaking "$tmp/base.json" "$ROOT/core/openapi.json" \
  --fail-on ERR \
  --err-ignore "$ROOT/core/api-breaking-accepted.txt" \
  --format text
```

  `chmod +x scripts/check_api_breaking.sh`.

  Générer la liste des ruptures accumulées depuis v0.2.0 (v0.3 → v0.6 : `If-Match` obligatoire, routes
  retirées, etc.) :

```bash
git show v0.2.0:core/openapi.json > $SCRATCH/base.json
$SCRATCH/oasdiff/oasdiff breaking $SCRATCH/base.json core/openapi.json --fail-on ERR --format text \
  > $SCRATCH/breaking-since-020.txt || true
wc -l $SCRATCH/breaking-since-020.txt
```

  Écrire `core/api-breaking-accepted.txt` : un en-tête de commentaire puis, pour **chaque** rupture `ERR`, la
  ligne émise par oasdiff (format exact attendu par `--err-ignore`, vérifié au Step 1) :

```text
# Ruptures du contrat REST acceptées depuis le dernier tag (ADR 0030).
# Une ligne = une rupture telle qu'oasdiff l'affiche (méthode, chemin, message).
# Chaque ligne a son entrée « Breaking » au CHANGELOG. Fichier vidé à chaque tag de release.
```

  Pour chaque rupture listée sans entrée au CHANGELOG, ajouter cette entrée dans `[Unreleased]` → `Breaking`.
  Une rupture **non intentionnelle** (champ disparu par erreur d'un modèle de réponse) se corrige dans le code,
  pas dans le fichier : la consigner dans le rapport de tâche.

  `.github/workflows/ci.yml`, nouveau job après `api-types-drift` :

```yaml
  # GEO-03 / CORE-16 (ADR 0030) : aucune rupture du contrat REST sans ligne assumée.
  api-breaking:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    needs: api-types-drift
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7
        with:
          fetch-depth: 0 # tags nécessaires à `git describe`
      - name: Installer oasdiff (version et empreinte épinglées)
        env:
          OASDIFF_VERSION: "<version du Step 1, sans le v>"
          OASDIFF_SHA256: "<empreinte du Step 1>"
        run: |
          curl -fsSL -o /tmp/oasdiff.tgz \
            "https://github.com/oasdiff/oasdiff/releases/download/v${OASDIFF_VERSION}/oasdiff_${OASDIFF_VERSION}_linux_amd64.tar.gz"
          echo "${OASDIFF_SHA256}  /tmp/oasdiff.tgz" | sha256sum -c -
          tar -xzf /tmp/oasdiff.tgz -C /tmp oasdiff
          sudo install /tmp/oasdiff /usr/local/bin/oasdiff
      - run: scripts/check_api_breaking.sh
```

  Les deux valeurs entre chevrons sont **les sorties du Step 1**, écrites en clair (pas de variable de dépôt).

  `docs/adr/0030-stabilite-et-depreciation-du-contrat.md` :

```markdown
# ADR 0030 : stabilité et dépréciation du contrat public

- Statut : acceptée (v0.6, 1.0-rc)
- Constats : CORE-16, GEO-02, GEO-03, GEO-04 ; porte V2 de la feuille de route 1.0

## Contexte

La 0.2.0 a cassé une dizaine de points de `/v1` sans politique écrite ; le contrat publié omettait
~50 routes (export flags éteints) ; les documents déclaratifs n'avaient pas de version. La 1.0 promet
un contrat gelé : il faut dire ce qui est gelé, comment on le change, et l'outiller.

## Décision

### Ce qui est contractuel

| Surface | Contrat | Outil |
|---|---|---|
| REST `/v1` | `core/openapi.json`, exporté avec **toutes** les capacités allumées | `scripts/check_api_breaking.sh` (oasdiff), job `api-breaking` |
| Codes d'erreur | `components.schemas.ErrorCode` + `core/tests/fixtures/error_codes.txt` | oasdiff (enum) + test du catalogue |
| Documents déclaratifs | `schemaVersion` + JSON Schema par kind (`GET /v1/schemas/{kind}`, `schema://config/{kind}`) | migrateurs testés sur le corpus 0.2 |
| MCP `/mcp` | noms d'outils, schémas d'entrée, resources `schema://…` | tests de catalogue MCP |
| Webhooks sortants | corps JSON et en-têtes `X-GeoStudio-*` | tests de signature |
| Variables d'environnement | noms et sémantique de `Settings` | test de documentation `.env.example` |
| SDK d'extensions | contrat DOM v1 + protocole `postMessage` v1 (ADR 0031) | `domContract.test.ts`, E2E de sandbox |

### Surfaces expérimentales

Publiées mais hors gel, marquées `x-experimental: true` et `x-stability-level: alpha`
(`app/api_contract.py`) : `/v1/admin-tools/*` (passerelle interne du shell), `/v1/app-exports*`
(runtime prébâti optionnel), `/v1/routing/*` (service tiers optionnel). Ajouter une surface à cette
liste exige une ligne ici. Les op de pipeline `experimental` suivent leur propre statut (ADR 0028).

### Ce qu'est une rupture

Tout ce qu'oasdiff classe `ERR` sur une surface non expérimentale : retrait d'une route, d'un champ de
réponse ou d'une valeur d'enum ; champ de requête devenu obligatoire ; type resserré. Ajouter est libre.

### Changer le contrat

- **Avant 1.0** : une rupture est permise si elle a (1) sa ligne dans `core/api-breaking-accepted.txt`,
  (2) son entrée `Breaking` au CHANGELOG. Le fichier est vidé à chaque tag ; la base de comparaison est
  le dernier tag `v*` (à la 1.0 : `v1.0.0-rc`).
- **Après 1.0** : aucune rupture hors version majeure. On déprécie : `deprecated: true` dans l'OpenAPI,
  `x-sunset` (date ISO, au moins 6 mois plus tard), en-têtes `Deprecation` (RFC 9745) et `Sunset`
  (RFC 8594) sur la réponse, `Link: rel="successor-version"` quand un successeur existe. Patron :
  `POST /v1/geocode/batch`.

### Documents déclaratifs

Chaque document porte `schemaVersion` (absent = 1, forme 0.2). Le cœur migre vers la version courante à
**chaque** lecture et écriture (`app/configs/document_migrations.py`) ; une version plus récente que le
cœur est refusée (422). Un migrateur est pur, idempotent sur un document déjà migré, ne mute jamais son
entrée, et est testé sur le corpus figé `core/tests/fixtures/documents_v0_2/`. Un migrateur qui change un
chemin lu en SQL brut (`ConfigRevision.data[...]`) livre aussi une migration Alembic de données.

### MCP

`/mcp` reste hors version d'URL (le protocole MCP négocie sa propre version). Le contrat est le catalogue
d'outils : ajout libre ; retrait ou paramètre devenu obligatoire = rupture, précédée d'une version mineure
où l'outil annonce sa dépréciation dans sa description.

### Webhooks et environnement

Webhooks : champs additifs seulement ; la signature v1 reste émise en parallèle de la v2 jusqu'à la
prochaine majeure. Environnement : une variable renommée reste lue sous son ancien nom pendant une version
mineure, avec un avertissement au démarrage.

## Conséquences

- Le contrat publié décrit tout ce qui peut être monté ; les clients générés couvrent toutes les surfaces.
- Toute PR qui casse `/v1` sans ligne assumée est rouge.
- Coût : régénérer l'OpenAPI reste obligatoire à chaque changement de route (piège n°1) ; la CI le vérifie.
```

  `docs/adr/README.md` : ajouter la ligne
  `| [0030](0030-stabilite-et-depreciation-du-contrat.md) | Stabilité et dépréciation du contrat public (REST, MCP, documents, webhooks, env) | acceptée | CORE-16, GEO-03 |`.

  `CHANGELOG.md`, `[Unreleased]` → `Added` :
  `- API contract: CI fails on any breaking change of `/v1` against the last release tag (oasdiff); accepted breaks are listed in `core/api-breaking-accepted.txt` (ADR 0030).`

- [ ] **Step 4 : vert** — `OASDIFF=$SCRATCH/oasdiff/oasdiff scripts/check_api_breaking.sh v0.2.0` ; attendu : code 0.

- [ ] **Step 5 : falsification** — retirer temporairement `"/v1/me"` de `core/openapi.json`
  (`python3 -c "import json;p='core/openapi.json';d=json.load(open(p));d['paths'].pop('/v1/me');json.dump(d,open(p,'w'),indent=2,sort_keys=True)"`),
  relancer : attendu code ≠ 0 et une ligne `api-path-removed…/v1/me`. `git checkout core/openapi.json`.

- [ ] **Step 6 : CI** — `actionlint .github/workflows/ci.yml` : aucune sortie.

- [ ] **Step 7 : commit**

```bash
git add scripts/check_api_breaking.sh core/api-breaking-accepted.txt .github/workflows/ci.yml \
  docs/adr/0030-stabilite-et-depreciation-du-contrat.md docs/adr/README.md CHANGELOG.md
git commit -m "ci: rupture du contrat REST bloquante (oasdiff) et ADR de stabilité

CORE-16/GEO-03 : comparaison au dernier tag, ruptures assumées listées
et reportées au CHANGELOG ; ADR 0030 couvrant REST, codes d'erreur,
documents, MCP, webhooks et environnement.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Bloc B : documents versionnés

### Task 4 : `schemaVersion` et chaîne de migrateurs montants

**Constats :** GEO-04.

**Files :**
- Create : `core/app/configs/document_migrations.py`, `core/tests/test_document_migrations.py`
- Modify : `core/app/configs/schemas.py:18-36` (vérification des clés extraite en fonction), `:751-756`
  (`BuilderConfig` : `schemaVersion`, `version` déprécié, validateur `before`)
- Modify : `core/app/mcp/tools/alerts.py:70`, `pipelines.py:61`, `dataset.py:63`, `bookmark.py:57`,
  `core/app/configs/builder_templates.py:65` (retrait de `version=1` / `"version": 1`)
- Modify : `CHANGELOG.md`
- Regenerate : `core/openapi.json`, types TS

**Interfaces :**
- Produit : `CURRENT_SCHEMA_VERSION: int = 2`, `LEGACY_SCHEMA_VERSION: int = 1`,
  `STEPS: dict[int, Callable[[dict], dict]]` (clé = version de départ),
  `class SchemaVersionError(ValueError)`, `upgrade_document(data: dict) -> dict` (ne mute jamais `data`).
- Produit : `BuilderConfig.schemaVersion: int` (toujours `CURRENT_SCHEMA_VERSION` après validation) ;
  `BuilderConfig.version` déprécié (toujours `None`, exclu des dumps).
- Contrat : tout chemin qui valide un `BuilderConfig` (corps REST, MCP, relecture lenient du repository,
  rollback, gabarits, balayages) migre d'abord le document.

- [ ] **Step 1 : tests rouges** — `core/tests/test_document_migrations.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-04 : les documents déclaratifs portent schemaVersion et sont migrés à toute lecture/écriture."""

import copy

import pytest
from pydantic import ValidationError

from app.configs.document_migrations import (
    CURRENT_SCHEMA_VERSION,
    LEGACY_SCHEMA_VERSION,
    STEPS,
    SchemaVersionError,
    upgrade_document,
)
from app.configs.schemas import BuilderConfig

MAP = {"basemap": {"style": "https://example.org/style.json"}, "view": {"center": [2.0, 46.0], "zoom": 5}}


def test_every_step_up_to_current_is_registered():
    assert sorted(STEPS) == list(range(LEGACY_SCHEMA_VERSION, CURRENT_SCHEMA_VERSION))


def test_legacy_document_is_upgraded_and_stamped():
    cfg = BuilderConfig.model_validate({"version": 1, "kind": "map", "map": MAP})
    assert cfg.schemaVersion == CURRENT_SCHEMA_VERSION
    dumped = cfg.model_dump(by_alias=True)
    assert dumped["schemaVersion"] == CURRENT_SCHEMA_VERSION
    assert "version" not in dumped


def test_document_without_any_version_is_legacy():
    assert upgrade_document({"kind": "map", "map": MAP})["schemaVersion"] == CURRENT_SCHEMA_VERSION


def test_unknown_key_is_still_rejected_after_upgrade():
    with pytest.raises(ValidationError, match="unknown keys: nope"):
        BuilderConfig.model_validate({"kind": "map", "map": MAP, "nope": 1})


def test_lenient_read_upgrades_too():
    cfg = BuilderConfig.model_validate(
        {"version": 1, "kind": "map", "map": MAP, "retired": True}, context={"lenient": True}
    )
    assert cfg.schemaVersion == CURRENT_SCHEMA_VERSION


@pytest.mark.parametrize("bad", [CURRENT_SCHEMA_VERSION + 1, 0, "2", True])
def test_unsupported_schema_version_is_refused(bad):
    with pytest.raises(SchemaVersionError):
        upgrade_document({"schemaVersion": bad, "kind": "map", "map": MAP})
    with pytest.raises(ValidationError):
        BuilderConfig.model_validate({"schemaVersion": bad, "kind": "map", "map": MAP})


def test_upgrade_never_mutates_the_stored_dict():
    stored = {"version": 1, "kind": "map", "map": copy.deepcopy(MAP)}
    snapshot = copy.deepcopy(stored)
    upgrade_document(stored)
    assert stored == snapshot


def test_upgrade_is_idempotent():
    once = upgrade_document({"version": 1, "kind": "map", "map": MAP})
    assert upgrade_document(once) == once
    # Un document courant sans tampon (client fautif) n'est pas abîmé par les étapes.
    unstamped = {k: v for k, v in once.items() if k != "schemaVersion"}
    assert upgrade_document(unstamped) == once


def test_current_document_is_returned_unchanged():
    current = {"schemaVersion": CURRENT_SCHEMA_VERSION, "kind": "map", "map": MAP}
    assert upgrade_document(current) is current
```

- [ ] **Step 2 : rouge** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_contract uv run pytest tests/test_document_migrations.py -q --basetemp=$SCRATCH/pt-v06h` ; attendu : `ModuleNotFoundError: app.configs.document_migrations`.

- [ ] **Step 3 : implémentation** — `core/app/configs/document_migrations.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Migrateurs montants des documents déclaratifs (GEO-04, ADR 0030).

`schemaVersion` absent = 1 (forme écrite par la 0.2). Règles d'une étape `STEPS[n]` (n → n+1) :
pure (aucune I/O), idempotente sur un document déjà au format n+1 (un client peut omettre le
tampon), testée sur le corpus `tests/fixtures/documents_v0_2/`. `upgrade_document` copie le
document avant la première étape : les étapes peuvent muter leur argument.
"""

import copy
from collections.abc import Callable

LEGACY_SCHEMA_VERSION = 1
CURRENT_SCHEMA_VERSION = 2


class SchemaVersionError(ValueError):
    pass


def _v1_to_v2(doc: dict) -> dict:
    # La clé `version` de la 0.2 valait toujours 1 et n'était jamais lue : elle prêtait à
    # confusion avec la révision stockée (`ConfigRead.version`, If-Match). Remplacée par schemaVersion.
    doc.pop("version", None)
    return doc


STEPS: dict[int, Callable[[dict], dict]] = {1: _v1_to_v2}


def upgrade_document(data: dict) -> dict:
    version = data.get("schemaVersion", LEGACY_SCHEMA_VERSION)
    if isinstance(version, bool) or not isinstance(version, int) or version < LEGACY_SCHEMA_VERSION:
        raise SchemaVersionError(f"schemaVersion must be an integer >= {LEGACY_SCHEMA_VERSION}")
    if version > CURRENT_SCHEMA_VERSION:
        raise SchemaVersionError(
            f"schemaVersion {version} is newer than the supported {CURRENT_SCHEMA_VERSION}"
        )
    if version == CURRENT_SCHEMA_VERSION and "schemaVersion" in data:
        return data
    doc = copy.deepcopy(data)
    while version < CURRENT_SCHEMA_VERSION:
        doc = STEPS[version](doc)
        version += 1
    doc["schemaVersion"] = CURRENT_SCHEMA_VERSION
    return doc
```

  `core/app/configs/schemas.py` — remplacer la classe `BaseModel` (l. 18-36) par :

```python
def _check_unknown_keys(cls: type[_PydanticBaseModel], data: Any, info: ValidationInfo) -> Any:
    if isinstance(data, dict) and not (info.context or {}).get("lenient"):
        known = set(cls.model_fields)
        for f in cls.model_fields.values():
            known |= {a for a in (f.alias, f.validation_alias) if isinstance(a, str)}
        if extra := sorted(str(k) for k in data if k not in known):
            raise ValueError(f"unknown keys: {', '.join(extra)}")
    return data


class BaseModel(_PydanticBaseModel):
    """Base des documents de config : à l'ÉCRITURE (corps de requête, MCP), une
    clé inconnue est rejetée (422) au lieu d'être supprimée en silence
    (c08-002). À la RELECTURE d'une config stockée (repository, rollback,
    balayages cron), `context={"lenient": True}` la tolère : une clé retirée ou
    ajoutée depuis l'écriture ne doit jamais rendre une config illisible. Les
    bornes de valeur vivent dans app.configs.document_validation."""

    @model_validator(mode="before")
    @classmethod
    def _reject_unknown_keys(cls, data: Any, info: ValidationInfo) -> Any:
        return _check_unknown_keys(cls, data, info)
```

  Ajouter `from app.configs.document_migrations import CURRENT_SCHEMA_VERSION, upgrade_document` aux imports.
  Dans `BuilderConfig`, remplacer `version: int = 1` par :

```python
    # GEO-04 : version du SCHÉMA du document (≠ révision stockée ConfigRead.version / If-Match).
    schemaVersion: int = Field(
        default=CURRENT_SCHEMA_VERSION,
        ge=CURRENT_SCHEMA_VERSION,
        le=CURRENT_SCHEMA_VERSION,
        description="Version du schéma du document. Absente = 1 (forme 0.2), migrée par le cœur.",
    )
    # Clé de la 0.2 (toujours 1, jamais lue), retirée par le migrateur 1→2. Déclarée pour que le
    # contrat publié la marque dépréciée au lieu de la faire disparaître (ADR 0030).
    version: int | None = Field(
        default=None, deprecated="remplacée par schemaVersion (GEO-04)", exclude=True
    )

    @model_validator(mode="before")
    @classmethod
    def _reject_unknown_keys(cls, data: Any, info: ValidationInfo) -> Any:
        # Même nom que le validateur de BaseModel : il le remplace (pydantic résout par nom).
        # Migration montante AVANT le contrôle des clés : une clé retirée par un migrateur
        # n'est jamais signalée comme inconnue.
        if isinstance(data, dict):
            data = upgrade_document(data)
        return _check_unknown_keys(cls, data, info)
```

  Retirer `version=1` des 4 constructeurs MCP (`BuilderConfig(kind="alert", alert=payload)`, etc.) et la clé
  `"version": 1` de `builder_templates.py:65`. Puis
  `grep -rn "BuilderConfig(version=1\|\"version\": 1" core/app` : attendu vide (les tests peuvent garder
  `"version": 1` : la migration le retire, c'est même une couverture utile).

  `CHANGELOG.md`, `[Unreleased]` → `Added` :
  `- Declarative documents carry `schemaVersion` (current: 2); documents without it are treated as 0.2 documents and upgraded on every read and write; the legacy `version` key is deprecated and ignored (GEO-04, ADR 0030).`

- [ ] **Step 4 : falsification** — (a) inverser l'ordre dans le validateur de `BuilderConfig`
  (`_check_unknown_keys` avant `upgrade_document`) et retirer le champ `version` déprécié : le test
  « legacy » échoue sur `unknown keys: version` ; (b) remplacer `copy.deepcopy(data)` par `data` : le test
  « never mutates » échoue. Remettre.

- [ ] **Step 5 : vert** — commande du Step 2, puis les fichiers qui construisent des configs :
  `uv run pytest tests/test_mcp_schema.py tests/test_configs_rollback_validation.py tests/test_config_read_warnings.py tests/test_create_bookmark.py tests/test_create_dataset.py tests/test_mcp_tools_alert.py tests/test_mcp_tools_pipeline.py -q --basetemp=$SCRATCH/pt-v06h`
  (avec `CORE_TEST_DATABASE_URL`). Un test qui comparait un dump exact gagne `schemaVersion: 2` : mettre à
  jour l'attendu, jamais retirer la clé.

- [ ] **Step 6 : régénérer** (incantation). Vérifier :
  `python3 -c "import json;s=json.load(open('core/openapi.json'))['components']['schemas'];print({k:v['properties']['schemaVersion'].get('default') for k,v in s.items() if k.startswith('BuilderConfig')})"` → `2`.

- [ ] **Step 7 : commit**

```bash
git add core/app/configs/document_migrations.py core/app/configs/schemas.py core/app/configs/builder_templates.py \
  core/app/mcp/tools/alerts.py core/app/mcp/tools/pipelines.py core/app/mcp/tools/dataset.py core/app/mcp/tools/bookmark.py \
  core/tests/test_document_migrations.py core/openapi.json shell/src/api/generated/core-schema.d.ts CHANGELOG.md
git commit -m "feat(core): schemaVersion et migrateurs montants des documents déclaratifs

GEO-04 : tout BuilderConfig validé (REST, MCP, relecture, rollback,
gabarits) passe d'abord par upgrade_document ; version 2 = retrait de la
clé version de la 0.2 ; version plus récente que le cœur refusée.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5 : corpus 0.2 figé et migrateurs prouvés dessus

**Constats :** GEO-04 (« migrateurs montants testés sur un corpus 0.2 »).

**Files :**
- Create : `core/tests/fixtures/documents_v0_2/_dump.py` (exécuté une fois, hors pytest)
- Create : `core/tests/fixtures/documents_v0_2/*.json` (sortie de `_dump.py`, committée)
- Create : `core/tests/test_documents_v02_corpus.py`
- Modify (si le corpus le révèle) : `core/app/configs/document_migrations.py` (étape 1→2 complétée)

**Interfaces :**
- Consomme : `upgrade_document`, `CURRENT_SCHEMA_VERSION` (tâche 4), `document_warnings` (`app.configs.document_validation`).
- Produit : `CORPUS_DIR = core/tests/fixtures/documents_v0_2` ; au moins un document par kind de la 0.2
  (`app`, `dashboard`, `map`, `site`, `dataset`, `bookmark`, `pipeline`, `alert`, `report`, `tileset3d`, `terrain3d`).

- [ ] **Step 1 : écrire le générateur** — `core/tests/fixtures/documents_v0_2/_dump.py` (le préfixe `_` le
  tient hors de la collecte pytest) :

```python
# SPDX-License-Identifier: Apache-2.0
"""Corpus 0.2 (GEO-04) : documents tels que la v0.2.0 les écrivait en base, figés pour prouver les
migrateurs. Exécuté UNE fois avec le code de la v0.2.0, jamais par pytest :

    git worktree add "$SCRATCH/v020" v0.2.0
    cd "$SCRATCH/v020/core" && uv sync --frozen
    PYTHONPATH=. CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" \
      uv run python <dépôt>/core/tests/fixtures/documents_v0_2/_dump.py <dépôt>/core/tests/fixtures/documents_v0_2
    cd - && git worktree remove "$SCRATCH/v020"

Chaque document est validé STRICTEMENT par le BuilderConfig de la 0.2, puis écrit sous la forme
stockée par son repository (`model_dump(by_alias=True)`, sérialisée en JSON).
"""

import json
import pathlib
import sys

from app.configs.builder_templates import build_config_from_template
from app.configs.schemas import BuilderConfig
from app.mcp.form_app import build_config

OUT = pathlib.Path(sys.argv[1])
TEMPLATES = json.loads(
    (pathlib.Path("app/configs/builder_templates.json")).read_text(encoding="utf-8")
)
CORE = "http://localhost:8200/v1"
REFRESH = {"enabled": False, "cron": "0 * * * *"}
WEBHOOK = [{"kind": "webhook", "url": "https://example.invalid/hook"}]

HAND_WRITTEN: dict[str, dict] = {
    "map-vector": {
        "version": 1,
        "kind": "map",
        "map": {
            "basemap": {"style": "https://example.org/style.json"},
            "view": {"center": [2.4, 46.6], "zoom": 5.0},
            "layers": [
                {
                    "id": "incidents",
                    "title": "Incidents",
                    "visible": True,
                    "kind": "vector",
                    "tilesUrl": CORE + "/collections/incidents/tiles/{z}/{x}/{y}.mvt",
                    "sourceLayer": "incidents",
                    "pkColumn": "id",
                    "collectionId": "incidents",
                    "geometryKind": "point",
                    "renderAs": "circle",
                }
            ],
        },
    },
    "dataset-collection": {
        "version": 1,
        "kind": "dataset",
        "dataset": {"source": "collection", "collectionId": "incidents", "timeField": "date"},
    },
    "pipeline-export": {
        "version": 1,
        "kind": "pipeline",
        "pipeline": {
            "nodes": [
                {"id": "lecture", "kind": "reader", "op": "reader.collection", "params": {"collectionId": "incidents"}},
                {"id": "export", "kind": "writer", "op": "writer.export", "x": 260,
                 "params": {"format": "geojson", "key": "demo/incidents.geojson"}},
            ],
            "edges": [{"id": "e1", "from": "lecture", "to": "export"}],
        },
    },
    "alert-inactive": {
        "version": 1,
        "kind": "alert",
        "alert": {
            "datasetItemId": "item-dataset",
            "query": {"agg": "count"},
            "condition": {"expr": "value > 100"},
            "refreshPolicy": REFRESH,
            "channels": WEBHOOK,
        },
    },
    "bookmark-flat-crossfilter": {  # forme plate antérieure à AUD-059, encore acceptée en 0.2
        "version": 1,
        "kind": "bookmark",
        "bookmark": {
            "appId": "item-app",
            "pageId": "p1",
            "timeRange": {"from": "2026-01-01", "to": "2026-02-01"},
            "extent": [1.0, 45.0, 3.0, 47.0],
            "crossFilter": {"ds-1": {"field": "type", "value": "feu", "originSourceId": "w-chart"}},
        },
    },
    "report-pdf": {
        "version": 1,
        "kind": "report",
        "report": {"bookmarkItemId": "item-bookmark", "refreshPolicy": REFRESH, "channels": WEBHOOK},
    },
    "tileset3d": {
        "version": 1,
        "kind": "tileset3d",
        "tileset3d": {"sourceKey": "t/abc.zip", "tilesetJsonPath": "tileset.json", "totalBytes": 1024, "entryCount": 3},
    },
    "terrain3d": {
        "version": 1,
        "kind": "terrain3d",
        "terrain3d": {"sourceKey": "dem/abc.tif", "originalFilename": "mnt.tif"},
    },
    "site-landing": {
        "version": 1,
        "kind": "site",
        "layout": {"type": "grid", "items": [
            {"id": "h1", "widget": "hero", "x": 0, "y": 0, "w": 12, "h": 3,
             "props": {"title": "Portail", "ctaHref": "/public"}}]},
    },
    "app-inline-map-and-variables": {  # widget carte à config inline (avant D13), variables, messages, pages
        "version": 1,
        "kind": "app",
        "dataSources": [{"id": "ds-1", "type": "features", "service": "core", "layer": "incidents", "query": {}}],
        "variables": [{"id": "seuil", "type": "number", "initialValue": 10}],
        "layout": {"type": "grid", "items": [
            {"id": "m1", "widget": "map", "x": 0, "y": 0, "w": 8, "h": 6,
             "props": {"dataSourceId": "ds-1", "center": [2.4, 46.6], "zoom": 5}},
            {"id": "t1", "widget": "table", "x": 8, "y": 0, "w": 4, "h": 6, "props": {"dataSourceId": "ds-1"},
             "visibleWhen": "vars.seuil > 5"}]},
        "messages": [{"id": "msg1", "from": "t1", "event": "rowSelected", "to": "m1", "action": "zoomTo"}],
        "pages": [],
    },
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    docs: dict[str, BuilderConfig] = {
        f"template-{t['id']}": build_config_from_template(t["id"]) for t in TEMPLATES
    }
    docs["app-form"] = build_config(
        collection_id="incidents",
        schema={"fields": [{"name": "type"}, {"name": "date"}], "geometry": None},
        include_form=True,
    )
    for name, raw in HAND_WRITTEN.items():
        docs[name] = BuilderConfig.model_validate(raw)  # strict : la 0.2 l'aurait accepté
    for name, cfg in docs.items():
        (OUT / f"{name}.json").write_text(
            json.dumps(cfg.model_dump(mode="json", by_alias=True), indent=2, sort_keys=True,
                       ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    print(f"{len(docs)} documents écrits dans {OUT}")


if __name__ == "__main__":
    main()
```

  Si un document écrit à la main est refusé par la 0.2 (`ValidationError`), corriger le dictionnaire d'après
  `git show v0.2.0:core/app/configs/schemas.py` (piège n°3 : la forme réelle prime). Les noms de props
  (`zoomTo`, `rowSelected`…) doivent exister dans les widgets de la 0.2 : sinon prendre ceux de
  `git show v0.2.0:shell/src/builder/widgets/table.tsx` / `map.tsx`.

- [ ] **Step 2 : exécuter le générateur** (commandes de la docstring) ; attendu : `25 documents écrits`
  (13 gabarits + formulaire + 11 écrits à la main). `ls core/tests/fixtures/documents_v0_2/*.json | wc -l` → 25.

- [ ] **Step 3 : test rouge** — `core/tests/test_documents_v02_corpus.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-04 : chaque document écrit par la 0.2 se migre, se valide STRICTEMENT à l'écriture et
round-trippe. Le corpus est figé (tests/fixtures/documents_v0_2/_dump.py) : ne jamais le régénérer
avec le code courant."""

import json
import pathlib

import pytest

from app.configs.document_migrations import CURRENT_SCHEMA_VERSION, upgrade_document
from app.configs.document_validation import document_warnings
from app.configs.schemas import BuilderConfig

CORPUS_DIR = pathlib.Path(__file__).parent / "fixtures" / "documents_v0_2"
DOCS = sorted(CORPUS_DIR.glob("*.json"))
KINDS_02 = {"app", "dashboard", "map", "site", "dataset", "bookmark", "pipeline", "alert",
            "report", "tileset3d", "terrain3d"}


def _load(path: pathlib.Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_corpus_covers_every_kind_of_02():
    assert {_load(p)["kind"] for p in DOCS} == KINDS_02


@pytest.mark.parametrize("path", DOCS, ids=lambda p: p.stem)
def test_02_document_upgrades_and_validates_strictly(path):
    raw = _load(path)
    assert "schemaVersion" not in raw  # le corpus est bien de la 0.2
    cfg = BuilderConfig.model_validate(raw)  # strict : ce que ferait un PUT ou un outil MCP
    assert cfg.schemaVersion == CURRENT_SCHEMA_VERSION
    assert document_warnings(cfg) == []


@pytest.mark.parametrize("path", DOCS, ids=lambda p: p.stem)
def test_02_document_round_trips_and_upgrade_is_idempotent(path):
    upgraded = upgrade_document(_load(path))
    assert upgrade_document(upgraded) == upgraded
    dumped = BuilderConfig.model_validate(upgraded).model_dump(mode="json", by_alias=True)
    assert BuilderConfig.model_validate(dumped).model_dump(mode="json", by_alias=True) == dumped
```

- [ ] **Step 4 : rouge puis diagnostic** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_contract uv run pytest tests/test_documents_v02_corpus.py -q --basetemp=$SCRATCH/pt-v06h`.
  Avant ce couloir, v0.3 à v0.5 ont pu resserrer `BuilderConfig` (D13, fusion App, props typées de v0.5-G,
  bornes nouvelles) : chaque échec est une **rupture réelle pour les documents 0.2 encore en base ou détenus
  par des agents**. Pour chacun :
  - clé renommée/retirée ou forme changée → compléter `_v1_to_v2` (pur, idempotent) et ajouter un test ciblé
    dans `test_document_migrations.py` nommant la clé ;
  - conversion impossible sans base (ex. D13 : créer un item `map` à partir d'une config inline) → la lecture
    doit rester tolérante : vérifier que v0.5-F a gardé la forme inline acceptée ; sinon **arrêter** et
    remonter au contrôleur (décision produit), ne pas affaiblir le test ;
  - avertissement de `document_warnings` nouveau → corriger le migrateur s'il est mécanique, sinon le
    consigner au rapport.
  Si tout passe dès le premier lancement, falsifier : supprimer l'étape `1: _v1_to_v2` de `STEPS` et retirer
  le champ `version` déprécié → tous les documents échouent sur `unknown keys: version`. Remettre.

- [ ] **Step 5 : vert** — commande du Step 4 : `51 passed` (1 + 2 × 25).

- [ ] **Step 6 : commit**

```bash
git add core/tests/fixtures/documents_v0_2 core/tests/test_documents_v02_corpus.py \
  core/app/configs/document_migrations.py core/tests/test_document_migrations.py
git commit -m "test(core): corpus de documents 0.2 figé, migrateurs prouvés dessus

GEO-04 : 25 documents écrits par la v0.2.0 (13 gabarits, formulaire, un
par kind) se migrent, se valident strictement et round-trippent.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6 : le shell écrit `schemaVersion`

**Constats :** GEO-04 (côté client : sans tampon, une future étape ne saurait pas distinguer un document courant d'un document 0.2).

**Files :**
- Create : `shell/src/api/configSchemaVersion.ts`, `shell/src/api/configSchemaVersion.test.ts`
- Modify : `shell/src/api/domains/layers.ts:54,134`, `items.ts:144,319`, `pipelines.ts:48,86`, `reports.ts:29,71`,
  `alerts.ts:32,70`, `datasets.ts:208,276`, `apps.ts:117` (`version: 1` → `schemaVersion: CONFIG_SCHEMA_VERSION`)
- Modify : `shell/src/test/msw/handlers.ts:98` si le mock relit `version` du document (il s'agit là de la révision : ne pas toucher)

**Interfaces :**
- Produit : `export const CONFIG_SCHEMA_VERSION = 2;` (égal au défaut de `schemaVersion` de l'OpenAPI, vérifié par test).

- [ ] **Step 1 : tests rouges** — `shell/src/api/configSchemaVersion.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import { readFileSync, readdirSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test } from "vitest";
import { CONFIG_SCHEMA_VERSION } from "./configSchemaVersion";

// vitest tourne avec cwd = shell/.
const OPENAPI = resolve(process.cwd(), "../core/openapi.json");
const DOMAINS = resolve(process.cwd(), "src/api/domains");

test("la version de schéma du shell est celle du contrat du cœur (GEO-04)", () => {
  const schemas = JSON.parse(readFileSync(OPENAPI, "utf-8")).components.schemas as Record<
    string,
    { properties?: Record<string, { default?: unknown }> }
  >;
  const defaults = Object.entries(schemas)
    .filter(([name]) => name.startsWith("BuilderConfig"))
    .map(([, s]) => s.properties?.schemaVersion?.default);
  expect(defaults.length).toBeGreaterThan(0);
  expect(new Set(defaults)).toEqual(new Set([CONFIG_SCHEMA_VERSION]));
});

test("aucun domaine n'écrit encore la clé `version: 1` de la 0.2", () => {
  const offenders = readdirSync(DOMAINS)
    .filter((f) => f.endsWith(".ts") && !f.endsWith(".test.ts"))
    .filter((f) => /\bversion: 1\b/.test(readFileSync(resolve(DOMAINS, f), "utf-8")));
  expect(offenders).toEqual([]);
});
```

- [ ] **Step 2 : rouge** — `cd shell && npx vitest run src/api/configSchemaVersion.test.ts` ; attendu : module introuvable.

- [ ] **Step 3 : implémentation** — `shell/src/api/configSchemaVersion.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
/** GEO-04 : version du schéma des documents déclaratifs écrits par le shell (ADR 0030).
 *  Égale au défaut de `BuilderConfig.schemaVersion` du contrat (test de parité). */
export const CONFIG_SCHEMA_VERSION = 2;
```

  Dans chacun des 14 sites listés, remplacer `version: 1` par `schemaVersion: CONFIG_SCHEMA_VERSION` et
  ajouter `import { CONFIG_SCHEMA_VERSION } from "../configSchemaVersion";`. Exemple (`alerts.ts:32`) :
  `const config = { schemaVersion: CONFIG_SCHEMA_VERSION, kind: "alert", alert: input.alert };`.
  Si un type du shell (`AppConfig`, DTO de v0.5-G) déclarait `version`, il est régénéré depuis l'OpenAPI :
  `npx tsc --noEmit -p tsconfig.json` doit rester vert.

- [ ] **Step 4 : falsification** — passer la constante à `3` : le test 1 échoue ; remettre un `version: 1` dans
  `reports.ts` : le test 2 échoue. Remettre.

- [ ] **Step 5 : vert** — `npx vitest run src/api/configSchemaVersion.test.ts src/api/domains` puis
  `npx tsc --noEmit -p tsconfig.json`.

- [ ] **Step 6 : commit**

```bash
git add shell/src/api/configSchemaVersion.ts shell/src/api/configSchemaVersion.test.ts shell/src/api/domains
git commit -m "feat(shell): les documents écrits par le shell portent schemaVersion

GEO-04 : constante alignée sur le contrat du cœur par test de parité ;
la clé version de la 0.2 n'est plus émise.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7 : JSON Schema de chaque kind, en REST et en resource MCP

**Constats :** GEO-14.

**Files :**
- Modify : `core/app/configs/schemas.py` (fin de fichier : `KIND_PAYLOAD_FIELD`, `CONFIG_KINDS`, `kind_json_schema()`)
- Modify : `core/app/schemas_routes.py` (tout le fichier)
- Modify : `core/app/mcp/tools/__init__.py:66-70` (resources par kind) ; docstrings de `create_item`/`save_app_config`
  dans `core/app/mcp/tools/configs.py` (renvoi vers `schema://config/{kind}`)
- Modify : `core/tests/test_mcp_schema.py`
- Modify : `docs/revue/inventaire-fonctionnalites.jsonl` (ligne `configs-schema-publier-le-schema-json-d-appconfig-en-http`)
- Regenerate : `core/openapi.json`, types TS

**Interfaces :**
- Consomme : `CURRENT_SCHEMA_VERSION` (tâche 4), `ApiError`, `ErrorCode.NOT_FOUND` (v0.3-B).
- Produit : `KIND_PAYLOAD_FIELD: dict[str, str]`, `CONFIG_KINDS: tuple[str, ...]`, `kind_json_schema(kind: str) -> dict`
  (lève `KeyError` pour un kind inconnu).
- Produit (REST) : `GET /v1/schemas` → `{"schemaVersion": int, "kinds": [{"kind": str, "href": str, "mcp": str}]}` ;
  `GET /v1/schemas/{kind}` → JSON Schema (404 RFC 7807 `not_found` sinon) ; `GET /v1/schemas/app-config` inchangé.
- Produit (MCP) : resources `schema://config/{kind}` (une par kind) et `schema://config` (index) ; `schema://app-config` conservée.

- [ ] **Step 1 : tests rouges** — ajouter à `core/tests/test_mcp_schema.py` (et passer le test HTTP existant
  sur `core_db` si v0.3-B ne l'a pas fait) :

```python
import asyncio
import json
import typing

import pytest

from app.configs.document_migrations import CURRENT_SCHEMA_VERSION
from app.configs.schemas import CONFIG_KINDS, KIND_PAYLOAD_FIELD, BuilderConfig, kind_json_schema


def test_kind_table_covers_the_kind_literal():
    assert set(typing.get_args(BuilderConfig.model_fields["kind"].annotation)) == set(KIND_PAYLOAD_FIELD)


@pytest.mark.parametrize("kind", CONFIG_KINDS)
def test_kind_schema_pins_kind_and_requires_its_payload(kind):
    schema = kind_json_schema(kind)
    assert schema["properties"]["kind"] == {"const": kind, "type": "string"}
    assert {"kind", KIND_PAYLOAD_FIELD[kind]} <= set(schema["required"])
    others = set(KIND_PAYLOAD_FIELD.values()) - {KIND_PAYLOAD_FIELD[kind]}
    assert not others & set(schema["properties"])
    assert schema["properties"]["schemaVersion"]["default"] == CURRENT_SCHEMA_VERSION


def test_unknown_kind_raises():
    with pytest.raises(KeyError):
        kind_json_schema("spreadsheet")


def _client(core_db, monkeypatch):
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    return TestClient(create_app())


def test_rest_schema_index_and_per_kind(core_db, monkeypatch):
    client = _client(core_db, monkeypatch)
    index = client.get("/v1/schemas").json()
    assert index["schemaVersion"] == CURRENT_SCHEMA_VERSION
    assert [k["kind"] for k in index["kinds"]] == list(CONFIG_KINDS)
    assert index["kinds"][0]["href"] == f"/v1/schemas/{CONFIG_KINDS[0]}"
    assert client.get("/v1/schemas/map").json() == kind_json_schema("map")
    assert client.get("/v1/schemas/app-config").json()["title"] == "BuilderConfig"


def test_rest_unknown_kind_is_a_catalogued_404(core_db, monkeypatch):
    response = _client(core_db, monkeypatch).get("/v1/schemas/spreadsheet")
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_mcp_exposes_one_schema_resource_per_kind(core_db):
    from app.db import make_engine, make_session_factory
    from app.mcp.server import create_mcp_server

    server = create_mcp_server("http://test", make_session_factory(make_engine(core_db)))
    uris = {str(r.uri) for r in asyncio.run(server.list_resources())}
    assert {f"schema://config/{k}" for k in CONFIG_KINDS} | {"schema://config", "schema://app-config"} <= uris
    contents = list(asyncio.run(server.read_resource("schema://config/pipeline")))
    assert json.loads(contents[0].content) == kind_json_schema("pipeline")
```

- [ ] **Step 2 : rouge** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_contract uv run pytest tests/test_mcp_schema.py -q --basetemp=$SCRATCH/pt-v06h` ; attendu : `ImportError: cannot import name 'CONFIG_KINDS'`.

- [ ] **Step 3 : implémentation** — fin de `core/app/configs/schemas.py` (ajouter `import copy` et
  `import functools` en tête) :

```python
# GEO-14 : charge utile portée par chaque kind (même table que _require_kind_payload ;
# test_kind_table_covers_the_kind_literal la garde alignée sur le Literal de `kind`).
KIND_PAYLOAD_FIELD: dict[str, str] = {
    "app": "layout",
    "dashboard": "layout",
    "site": "layout",
    "map": "map",
    "dataset": "dataset",
    "bookmark": "bookmark",
    "pipeline": "pipeline",
    "alert": "alert",
    "report": "report",
    "tileset3d": "tileset3d",
    "terrain3d": "terrain3d",
}
CONFIG_KINDS: tuple[str, ...] = tuple(KIND_PAYLOAD_FIELD)


@functools.cache
def kind_json_schema(kind: str) -> dict:
    """JSON Schema d'un document d'un kind donné : celui de BuilderConfig, `kind` fixé, sa charge
    utile requise, celles des autres kinds retirées. Source unique de GET /v1/schemas/{kind} et de
    la resource MCP schema://config/{kind}. Ne pas muter le résultat (mis en cache)."""
    payload = KIND_PAYLOAD_FIELD[kind]
    schema = copy.deepcopy(BuilderConfig.model_json_schema())
    schema["title"] = f"GeoStudio {kind} document"
    schema["$id"] = f"urn:geostudio:schema:config:{kind}:{CURRENT_SCHEMA_VERSION}"
    props = schema["properties"]
    props["kind"] = {"const": kind, "type": "string"}
    for other in set(KIND_PAYLOAD_FIELD.values()) - {payload}:
        props.pop(other, None)
    schema["required"] = sorted(set(schema.get("required", [])) | {"kind", payload})
    return schema
```

  `core/app/schemas_routes.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Schémas JSON publics des documents déclaratifs (GEO-14, ADR 0030) : REST, jumeau des
resources MCP schema://config/{kind}. L'ordre des routes compte : les chemins littéraux
précèdent /schemas/{kind}."""

from fastapi import APIRouter

from app.configs.document_migrations import CURRENT_SCHEMA_VERSION
from app.configs.schemas import CONFIG_KINDS, app_config_json_schema, kind_json_schema
from app.error_codes import ErrorCode
from app.errors import ApiError

router = APIRouter()


@router.get("/schemas")
def list_document_schemas() -> dict:
    return {
        "schemaVersion": CURRENT_SCHEMA_VERSION,
        "kinds": [
            {"kind": k, "href": f"/v1/schemas/{k}", "mcp": f"schema://config/{k}"} for k in CONFIG_KINDS
        ],
    }


@router.get("/schemas/app-config")
def get_app_config_schema() -> dict:
    return app_config_json_schema()


@router.get("/schemas/{kind}")
def get_document_schema(kind: str) -> dict:
    try:
        return kind_json_schema(kind)
    except KeyError:
        raise ApiError(404, ErrorCode.NOT_FOUND, f"unknown document kind: {kind}") from None
```

  `core/app/mcp/tools/__init__.py`, après la resource `schema://app-config` existante :

```python
    @server.resource(
        "schema://config",
        name="config-schemas",
        description="Index of declarative document kinds and their JSON Schema resources.",
        mime_type="application/json",
    )
    def config_schema_index() -> dict:
        return {
            "schemaVersion": CURRENT_SCHEMA_VERSION,
            "kinds": [f"schema://config/{k}" for k in CONFIG_KINDS],
        }

    def _schema_reader(kind: str):
        def read() -> dict:
            return kind_json_schema(kind)

        return read

    for kind in CONFIG_KINDS:
        server.resource(
            f"schema://config/{kind}",
            name=f"config-schema-{kind}",
            description=(
                f"JSON Schema of a '{kind}' document (schemaVersion {CURRENT_SCHEMA_VERSION}). "
                "Validate before create_item or save_app_config."
            ),
            mime_type="application/schema+json",
        )(_schema_reader(kind))
```

  avec les imports `from app.configs.document_migrations import CURRENT_SCHEMA_VERSION` et
  `from app.configs.schemas import CONFIG_KINDS, kind_json_schema` (vérifier sur la version installée de
  `mcp` que `FastMCP.resource` accepte bien `name`/`description`/`mime_type` : signature lue le 2026-12-06,
  `mcp/server/fastmcp/server.py:550`).

  Docstrings de `create_item` et `save_app_config` (`core/app/mcp/tools/configs.py`) : remplacer la mention
  `schema://app-config` par `schema://config/{kind}` et ajouter « set schemaVersion to the value of the schema ».

  Inventaire : ajouter les trois routes à la ligne existante.

```bash
python3 - <<'EOF'
import json, pathlib
p = pathlib.Path("docs/revue/inventaire-fonctionnalites.jsonl")
lines = p.read_text(encoding="utf-8").splitlines()
out = []
for line in lines:
    row = json.loads(line)
    if row["id"] == "configs-schema-publier-le-schema-json-d-appconfig-en-http":
        rest = set(row["surfaces"]["rest"]) | {"GET /v1/schemas", "GET /v1/schemas/{kind}"}
        row["surfaces"]["rest"] = sorted(rest)
        row["publiques"] = sorted(set(row.get("publiques", [])) | {"GET /v1/schemas", "GET /v1/schemas/{kind}"})
        line = json.dumps(row, ensure_ascii=False)
    out.append(line)
p.write_text("\n".join(out) + "\n", encoding="utf-8")
EOF
```

- [ ] **Step 4 : falsification** — retirer `"terrain3d"` de `KIND_PAYLOAD_FIELD` : le test de couverture du
  Literal échoue ; déplacer `/schemas/{kind}` avant `/schemas/app-config` : le test REST échoue (404 sur
  `app-config`). Remettre.

- [ ] **Step 5 : vert** — commande du Step 2, puis
  `uv run pytest tests/test_feature_inventory.py -q --basetemp=$SCRATCH/pt-v06h` (surface inventoriée).

- [ ] **Step 6 : régénérer** (incantation) et commit

```bash
git add core/app/configs/schemas.py core/app/schemas_routes.py core/app/mcp/tools/__init__.py \
  core/app/mcp/tools/configs.py core/tests/test_mcp_schema.py docs/revue/inventaire-fonctionnalites.jsonl \
  core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "feat(core): JSON Schema de chaque kind de document en REST et en resource MCP

GEO-14 : GET /v1/schemas et /v1/schemas/{kind}, resources
schema://config et schema://config/{kind} ; un agent valide un document
avant de l'écrire au lieu d'essuyer des 422.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Bloc C : props des widgets schématisées (suite de v0.5-G)

v0.5-G (tâches 11-13) livre `core/app/configs/widget_props.py` : un modèle Pydantic par widget natif
(`WIDGET_PROPS`), liaisons `ExprBinding`, validation à l'écriture via `document_warnings`, publication
`x-widgetProps` dans `/schemas/app-config` et composants OpenAPI, parité registre ↔ schéma côté shell.
Elle laisse explicitement à v0.6 (son § « Écarts ») : le **gel strict** (`extra="forbid"`), le **typage fin des
props structurées** et les **props des extensions**. C'est l'objet de ce bloc. Si `widget_props.py` est absent au
démarrage, arrêter : v0.5-G n'est pas fusionnée.

### Task 8 : gel strict des props des widgets natifs, clés mortes retirées par le migrateur

**Constats :** SHELL-10 (gel), GEO-04 (migration des documents existants).

**Files :**
- Modify : `core/app/configs/widget_props.py` (toutes les occurrences de `extra="allow"` → `extra="forbid"`)
- Create : `core/app/configs/document_migrations_v2_widget_keys.json` (instantané figé, généré une fois)
- Modify : `core/app/configs/document_migrations.py` (`_v1_to_v2` : retrait des props non déclarées)
- Modify : `core/tests/test_widget_props.py` (le cas « clé inconnue tolérée » de v0.5-G devient « refusée »),
  `core/tests/test_document_migrations.py`
- Modify : `CHANGELOG.md` (`[Unreleased]` › Breaking : « Built-in widget props are now closed: unknown keys are rejected on write; 0.2 documents are cleaned on read »)
- Regenerate : `core/openapi.json`, types TS (`additionalProperties: false` sur les `<Type>WidgetProps`)

**Interfaces :**
- Consomme : `WIDGET_PROPS`, `widget_props_errors(node)` (v0.5-G), `MapWidgetProps` (v0.5-F).
- Produit : `_V2_WIDGET_KEYS: dict[str, frozenset[str]]` (props déclarées par type **au moment du gel**, jamais
  régénéré : les documents `schemaVersion` 1 sont antérieurs) ; `_v1_to_v2` retire de chaque widget natif les clés
  absentes de l'instantané.
- Règle : document courant (`schemaVersion` 2) avec une clé de prop non déclarée → 422 à l'écriture, avertissement
  à la lecture ; document 0.2 → clé morte retirée silencieusement (aucun widget ne la lit : garde de parité de v0.5-G).

- [ ] **Step 1 : instantané figé**

```bash
cd core && PYTHONPATH=. uv run python - > app/configs/document_migrations_v2_widget_keys.json <<'PY'
import json
from app.configs.widget_props import WIDGET_PROPS
keys = {
    t: sorted({n for n in m.model_fields} | {f.alias for f in m.model_fields.values() if f.alias})
    for t, m in sorted(WIDGET_PROPS.items())
}
print(json.dumps(keys, indent=2, sort_keys=True))
PY
python3 -c "import json;print(len(json.load(open('core/app/configs/document_migrations_v2_widget_keys.json'))))"
```

  Attendu : un type par entrée de `WIDGET_PROPS` (≈ 30, `map` compris si v0.5-F l'a ajouté).

- [ ] **Step 2 : tests rouges** — dans `core/tests/test_widget_props.py`, remplacer le test de v0.5-G qui affirme
  `widget_props_errors({"id": "t", "widget": "text", "props": {"legacy": 1}}) == []` par :

```python
def test_unknown_prop_key_is_refused_once_frozen():
    errs = widget_props_errors({"id": "t", "widget": "text", "props": {"legacy": 1}})
    assert errs and "legacy" in errs[0]
```

  Ajouter à `core/tests/test_document_migrations.py` :

```python
import json
import pathlib

from app.configs.document_validation import document_warnings
from app.configs.widget_props import WIDGET_PROPS

SNAPSHOT = pathlib.Path(__file__).resolve().parents[1] / "app/configs/document_migrations_v2_widget_keys.json"


def _app(props: dict, **top) -> dict:
    return {
        **top,
        "kind": "app",
        "layout": {"type": "grid", "items": [
            {"id": "t1", "widget": "text", "x": 0, "y": 0, "w": 2, "h": 2, "props": props},
            {"id": "d1", "widget": "drawer", "x": 2, "y": 0, "w": 2, "h": 2, "props": {
                "title": "Tiroir",
                "items": [{"id": "t2", "widget": "text", "x": 0, "y": 0, "w": 1, "h": 1,
                           "props": {"text": "x", "obsolete": True}}]}},
        ]},
    }


def test_legacy_dead_widget_keys_are_dropped_nested_included():
    cfg = BuilderConfig.model_validate(_app({"text": "a", "obsolete": True}))
    dumped = cfg.model_dump(by_alias=True)
    text, drawer = dumped["layout"]["items"]
    assert "obsolete" not in text["props"]
    assert "obsolete" not in drawer["props"]["items"][0]["props"]
    assert document_warnings(cfg) == []


def test_current_document_with_unknown_prop_is_reported():
    cfg = BuilderConfig.model_validate(_app({"text": "a", "obsolete": True}, schemaVersion=CURRENT_SCHEMA_VERSION))
    assert any("obsolete" in w for w in document_warnings(cfg))


def test_frozen_snapshot_never_names_a_prop_the_models_dropped():
    """Retirer une prop d'un modèle après le gel exige une étape 2→3, pas une retouche de l'instantané."""
    snapshot = json.loads(SNAPSHOT.read_text())
    for widget, keys in snapshot.items():
        model = WIDGET_PROPS[widget]
        declared = set(model.model_fields) | {f.alias for f in model.model_fields.values() if f.alias}
        assert set(keys) <= declared, widget
```

- [ ] **Step 3 : rouge** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_contract uv run pytest tests/test_widget_props.py tests/test_document_migrations.py -q --basetemp=$SCRATCH/pt-v06h` ; attendu : 3 échecs (clé tolérée, clés mortes conservées, aucun avertissement).

- [ ] **Step 4 : implémentation** — `widget_props.py` : `sed -i 's/extra="allow"/extra="forbid"/' core/app/configs/widget_props.py`,
  puis remplacer le commentaire de v0.5-G (« v0.5 : clé inconnue tolérée… le gel ») par
  `# v0.6 (contrat 1.0, ADR 0030) : props gelées, clé inconnue refusée à l'écriture ; les documents 0.2 sont nettoyés par document_migrations._v1_to_v2.`
  `grep -c 'extra="allow"' core/app/configs/widget_props.py` → 0.

  `document_migrations.py` (ajouter `import json` et `from pathlib import Path`) :

```python
# Props déclarées par widget natif au gel des props (v0.6). FIGÉ : ne jamais régénérer ; une prop
# retirée plus tard d'un modèle se migre par une étape 2→3.
_V2_WIDGET_KEYS: dict[str, frozenset[str]] = {
    widget: frozenset(keys)
    for widget, keys in json.loads(
        (Path(__file__).parent / "document_migrations_v2_widget_keys.json").read_text(encoding="utf-8")
    ).items()
}


def _widget_dicts(node: object) -> list[dict]:
    """Nœuds widget d'un document, imbriqués compris (même heuristique que
    document_validation.widget_nodes, recopiée : ce module ne doit rien importer de app.configs)."""
    found: list[dict] = []
    if isinstance(node, dict):
        if isinstance(node.get("widget"), str):
            found.append(node)
        for value in node.values():
            found += _widget_dicts(value)
    elif isinstance(node, list):
        for value in node:
            found += _widget_dicts(value)
    return found


def _v1_to_v2(doc: dict) -> dict:
    # La clé `version` de la 0.2 valait toujours 1 et n'était jamais lue : elle prêtait à
    # confusion avec la révision stockée (`ConfigRead.version`, If-Match). Remplacée par schemaVersion.
    doc.pop("version", None)
    # SHELL-10 : gel des props. Une clé qu'aucun widget natif ne lit est retirée (les widgets
    # d'extension, absents de l'instantané, sont laissés tels quels).
    for node in _widget_dicts(doc):
        keys = _V2_WIDGET_KEYS.get(node["widget"])
        props = node.get("props")
        if keys is not None and isinstance(props, dict):
            node["props"] = {k: v for k, v in props.items() if k in keys}
    return doc
```

  (Remplace la définition de `_v1_to_v2` de la tâche 4 ; aucune release n'a eu lieu entre les deux tâches :
  l'étape n'est figée qu'au tag v0.6.0.)

- [ ] **Step 5 : falsification** — retirer la boucle sur `_widget_dicts` : `test_legacy_dead_widget_keys…` échoue ;
  remettre un `extra="allow"` sur `TextWidgetProps` : `test_unknown_prop_key_is_refused…` échoue. Remettre.

- [ ] **Step 6 : vert** — commande du Step 3, puis le corpus et les voisins :
  `uv run pytest tests/test_documents_v02_corpus.py tests/test_config_read_warnings.py tests/test_configs_schemas.py tests/test_mcp_tools_configs.py -q --basetemp=$SCRATCH/pt-v06h`.
  Un document du corpus encore en échec désigne une prop **lue** par un widget mais non déclarée (trou de la parité
  de v0.5-G) : la déclarer dans le modèle, régénérer l'instantané (Step 1, encore permis avant le tag) et le consigner.
  Le widget carte (v0.5-F) doit déclarer ses clés inline (`INLINE_MAP_KEYS`) tant que la migration 0251 peut laisser
  des widgets inline : le vérifier dans `MapWidgetProps`.

- [ ] **Step 7 : régénérer** (incantation) ; `cd shell && npx tsc --noEmit -p tsconfig.json` (les props typées du shell,
  v0.5-G T13, perdent leur signature d'index) ; `npx vitest run src/builder/widgets` (parité de v0.5-G).

- [ ] **Step 8 : commit**

```bash
git add core/app/configs/widget_props.py core/app/configs/document_migrations.py \
  core/app/configs/document_migrations_v2_widget_keys.json core/tests/test_widget_props.py \
  core/tests/test_document_migrations.py core/openapi.json shell/src/api/generated/core-schema.d.ts CHANGELOG.md
git commit -m "feat(core): props des widgets natifs gelées, clés mortes des documents 0.2 retirées

SHELL-10 : extra=forbid sur tous les modèles de props ; le migrateur 1→2
retire, d'après un instantané figé, les clés qu'aucun widget ne lit.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9 : typage fin des props structurées (colonnes, champs de formulaire, onglets)

**Constats :** SHELL-10 (props `list[dict]` laissées non typées par v0.5-G).

**Files :**
- Modify : `core/app/configs/widget_props.py` (modèles `CalculatedColumn`, `Tab`, `FormFieldOption`, `FormField` ;
  champs `TableWidgetProps.columns`, `FormWidgetProps.fields`, `TabsWidgetProps.tabs`)
- Modify : `core/tests/test_widget_props.py`
- Regenerate : `core/openapi.json`, types TS

**Interfaces :**
- Produit : `TableColumn = str | CalculatedColumn` (`shell/src/builder/widgets/data.tsx:25-26`) ;
  `Tab(id: str, label: BStr, items: Objs)` (`tabs.tsx:11`) ; `FormField` (`form.tsx:38-63`, `options` toléré car
  recalculé à l'affichage). `items` des tiroirs/modales/onglets restent `Objs` : ce sont des nœuds widget, validés
  un par un par `widget_nodes` → `widget_props_errors`.

- [ ] **Step 1 : tests rouges** — ajouter à `core/tests/test_widget_props.py` :

```python
import pytest


@pytest.mark.parametrize(
    "node",
    [
        {"id": "t", "widget": "table", "props": {"columns": ["nom", {"label": "Surface", "expr": "row.a * 2"}]}},
        {"id": "o", "widget": "tabs", "props": {"tabs": [{"id": "tab-1", "label": "Onglet 1", "items": []}]}},
        {"id": "f", "widget": "form", "props": {"fields": [
            {"name": "nom", "type": "string", "label": "Nom", "order": 0, "hidden": False, "required": True,
             "maxLength": 80, "visibleWhen": "true", "labels": {"en": "Name"}}]}},
    ],
)
def test_structured_props_accept_the_shapes_the_shell_writes(node):
    assert widget_props_errors(node) == []


@pytest.mark.parametrize(
    "node,needle",
    [
        ({"id": "t", "widget": "table", "props": {"columns": [{"label": "x"}]}}, "columns"),
        ({"id": "o", "widget": "tabs", "props": {"tabs": [{"label": "sans id"}]}}, "tabs"),
        ({"id": "f", "widget": "form", "props": {"fields": [{"type": "string"}]}}, "fields"),
        ({"id": "f", "widget": "form", "props": {"fields": [{"name": "a", "type": "string", "colour": 1}]}}, "colour"),
    ],
)
def test_structured_props_reject_malformed_entries(node, needle):
    errs = widget_props_errors(node)
    assert errs and needle in " ".join(errs)
```

- [ ] **Step 2 : rouge** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_contract uv run pytest tests/test_widget_props.py -q --basetemp=$SCRATCH/pt-v06h -k structured` ; attendu : les 4 cas de rejet passent à tort (listes de `dict` libres).

- [ ] **Step 3 : implémentation** — `widget_props.py`, après les alias `BStr`/`BNum`/`BInt`/`BBool`/`Objs` :

```python
class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class CalculatedColumn(_Strict):
    """Colonne calculée CEL d'un tableau (data.tsx `CalculatedColumn`)."""

    label: str
    expr: str


TableColumn = str | CalculatedColumn


class Tab(_Strict):
    id: str
    label: BStr = ""
    items: Objs = Field(default_factory=list)  # nœuds widget, validés un par un


class FormFieldOption(_Strict):
    value: str | int | float
    label: str


class FormField(_Strict):
    """Champ du widget Formulaire (form.tsx `FormField`). Défauts tolérants : les documents 0.2
    n'écrivaient pas toujours order/hidden/required."""

    name: str
    type: str
    label: str = ""
    order: int = 0
    hidden: bool = False
    required: bool = False
    maxLength: int | None = None
    values: list[str] | None = None
    min: float | None = None
    max: float | None = None
    pattern: str | None = None
    hint: str | None = None
    labels: dict[str, str] | None = None
    hints: dict[str, str] | None = None
    visibleWhen: str | None = None
    options: list[FormFieldOption] | None = None  # recalculé à l'affichage, toléré s'il a été persisté
    multiple: bool | None = None
    kind: str | None = None
```

  Puis : `TableWidgetProps.columns: list[TableColumn] = Field(default_factory=list)`,
  `FormWidgetProps.fields: list[FormField] = Field(default_factory=list)`,
  `TabsWidgetProps.tabs: list[Tab] = Field(default_factory=list)`. Avant d'écrire, relire `form.tsx:38-63`,
  `data.tsx:25-26` et `tabs.tsx:11` dans l'arbre courant (piège n°12) : un champ ajouté depuis le 2026-12-06 entre dans
  le modèle. Les noms de base (`BaseModel`, `ConfigDict`, `Field`) sont ceux déjà importés par le module.

- [ ] **Step 4 : falsification** — remettre `fields: Objs` : les cas `fields` du test de rejet échouent. Remettre.

- [ ] **Step 5 : vert** — commande du Step 2 sans `-k`, puis
  `uv run pytest tests/test_documents_v02_corpus.py tests/test_mcp_form_app.py tests/test_config_read_warnings.py -q --basetemp=$SCRATCH/pt-v06h`
  (le formulaire généré par `build_config` et le gabarit « application de saisie » du corpus doivent passer ; un écart
  = forme réelle écrite par le cœur ou la 0.2 : élargir le modèle, jamais le document) ; puis
  `cd ../shell && npx vitest run src/builder/widgets` (parité de v0.5-G).

- [ ] **Step 6 : régénérer** (incantation), `cd shell && npx tsc --noEmit -p tsconfig.json`, et commit

```bash
git add core/app/configs/widget_props.py core/tests/test_widget_props.py core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "feat(core): colonnes, champs de formulaire et onglets typés dans le contrat des widgets

SHELL-10 : modèles stricts recopiés des types du shell ; les items
imbriqués restent des nœuds widget validés un par un.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10 : props des extensions schématisées, catalogue des schémas de widgets (REST et MCP)

**Constats :** SHELL-10 (widgets d'extension : `widget_props_errors` de v0.5-G renvoie `[]` pour eux), GEO-14 (schémas
lisibles par l'agent), D6 (props schématisées du SDK).

**Files :**
- Modify : `core/app/configs/widget_props.py` (`extension_props_model()`, `widget_json_schemas()`)
- Modify : `core/app/configs/widget_registry.py:33-55` (`widget_type_errors` : props des extensions)
- Modify : `core/app/configs/schemas.py` (`kind_json_schema` : `x-widgetProps` pour les kinds à layout)
- Modify : `core/app/schemas_routes.py` (route `/schemas/widgets`, **avant** `/schemas/{kind}`)
- Modify : `core/app/mcp/tools/__init__.py` (resource `schema://widgets`)
- Create : `core/tests/test_extension_widget_props.py`
- Modify : `docs/revue/inventaire-fonctionnalites.jsonl` (ajout de `GET /v1/schemas/widgets`, même ligne qu'en tâche 7)
- Regenerate : `core/openapi.json`, types TS

**Interfaces :**
- Consomme : `WidgetProps`, `BStr`, `BNum`, `BBool`, `WIDGET_PROPS`, `widget_props_json_schema()` (v0.5-G) ; `Extension.props`.
- Produit : `extension_props_model(ext_id: str, descriptors: list[dict]) -> type[WidgetProps]` ;
  `widget_json_schemas(extensions: dict[str, list[dict]] | None = None) -> dict[str, dict]` ;
  `enabled_extension_props(session, tenant_id: str) -> dict[str, list[dict]]` (dans `widget_registry.py`).
- Produit (REST) : `GET /v1/schemas/widgets` → `{"widgets": {type: JSON Schema}}` (natifs + extensions activées du
  tenant de l'appelant authentifié ; natifs seuls en anonyme). MCP : `schema://widgets` (natifs).

- [ ] **Step 1 : tests rouges** — `core/tests/test_extension_widget_props.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""SHELL-10 / D6 : les props d'un widget d'extension sont typées par son manifeste."""

import asyncio
import json

import pytest

from app.configs.widget_props import WIDGET_PROPS, extension_props_model, widget_json_schemas

DESCRIPTORS = [
    {"name": "initial", "type": "number", "label": "Valeur", "default": 0},
    {"name": "titre", "type": "string", "label": "Titre", "default": ""},
    {"name": "dense", "type": "boolean", "label": "Dense", "default": False},
    {"name": "source", "type": "dataSource", "label": "Source", "default": ""},
]


@pytest.mark.parametrize(
    "props",
    [{"initial": 3, "titre": "x", "dense": True, "source": "ds-1"}, {"initial": {"$expr": "vars.n"}}, {}],
)
def test_declared_extension_props_pass(props):
    extension_props_model("acme.gauge", DESCRIPTORS).model_validate(props)


@pytest.mark.parametrize("props", [{"initial": "beaucoup"}, {"dense": "oui"}, {"inconnue": 1}])
def test_mistyped_or_undeclared_extension_props_fail(props):
    with pytest.raises(ValueError):
        extension_props_model("acme.gauge", DESCRIPTORS).model_validate(props)


def test_odd_prop_names_survive_as_aliases():
    model = extension_props_model("acme.x", [{"name": "_private-key", "type": "string", "label": "", "default": ""}])
    assert model.model_validate({"_private-key": "a"}).model_dump(by_alias=True, exclude_none=True) == {"_private-key": "a"}


def test_catalogue_covers_builtins_and_given_extensions():
    schemas = widget_json_schemas({"acme.gauge": DESCRIPTORS})
    assert set(WIDGET_PROPS) | {"acme.gauge"} == set(schemas)
    assert schemas["acme.gauge"]["additionalProperties"] is False


def test_rest_and_mcp_publish_widget_schemas(core_db, monkeypatch):
    from fastapi.testclient import TestClient

    from app.db import make_engine, make_session_factory
    from app.main import create_app
    from app.mcp.server import create_mcp_server

    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    body = TestClient(create_app()).get("/v1/schemas/widgets").json()
    assert body["widgets"]["gallery"] == widget_json_schemas()["gallery"]
    server = create_mcp_server("http://test", make_session_factory(make_engine(core_db)))
    contents = list(asyncio.run(server.read_resource("schema://widgets")))
    assert json.loads(contents[0].content) == {"widgets": widget_json_schemas()}


def test_layout_kind_schemas_carry_widget_props():
    from app.configs.schemas import kind_json_schema

    assert "x-widgetProps" in kind_json_schema("app")
    assert "x-widgetProps" not in kind_json_schema("pipeline")
```

  Ajouter aussi à `core/tests/test_extensions_routes.py` (fixture `env`, corps `GAUGE_BODY` avec `integrity`) un test
  d'écriture : extension `acme.gauge` enregistrée, puis `POST /v1/configs` d'une app dont le widget `acme.gauge` porte
  `props: {"initial": "beaucoup"}` → 422 contenant `acme` ou l'id du widget et `initial`.

- [ ] **Step 2 : rouge** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_contract uv run pytest tests/test_extension_widget_props.py tests/test_extensions_routes.py -q --basetemp=$SCRATCH/pt-v06h` ; attendu : `ImportError: cannot import name 'extension_props_model'`.

- [ ] **Step 3 : implémentation** — `widget_props.py` (ajouter `import re` et `from pydantic import create_model, TypeAdapter`
  s'ils manquent) :

```python
_EXTENSION_TYPES: dict[str, object] = {"string": BStr, "number": BNum, "boolean": BBool, "dataSource": str}


def extension_props_model(ext_id: str, descriptors: list[dict]) -> type[WidgetProps]:
    """Modèle strict des props d'un widget d'extension, d'après les descripteurs de son manifeste
    (D6). Noms de champ neutres + alias : un nom de prop n'est pas forcément un identifiant Python."""
    fields = {
        f"p{i}": (_EXTENSION_TYPES[d["type"]] | None, Field(default=None, alias=d["name"]))
        for i, d in enumerate(descriptors)
    }
    return create_model(  # type: ignore[call-overload]
        f"Extension_{re.sub(r'[^0-9A-Za-z]', '_', ext_id)}_Props", __base__=WidgetProps, **fields
    )


def widget_json_schemas(extensions: dict[str, list[dict]] | None = None) -> dict[str, dict]:
    """Schéma JSON des props de chaque widget natif, plus ceux des extensions passées."""
    schemas = {t: TypeAdapter(m).json_schema(by_alias=True) for t, m in sorted(WIDGET_PROPS.items())}
    for ext_id, descriptors in sorted((extensions or {}).items()):
        schemas[ext_id] = extension_props_model(ext_id, descriptors).model_json_schema(by_alias=True)
    return schemas
```

  (`WidgetProps` est `extra="forbid"` depuis la tâche 8 : le schéma porte `additionalProperties: false`.)

  `widget_registry.py` :

```python
def enabled_extension_props(session: Session, tenant_id: str, ids: set[str] | None = None) -> dict[str, list[dict]]:
    query = select(Extension.id, Extension.props).where(
        Extension.tenant_id == tenant_id, Extension.enabled.is_(True)
    )
    if ids is not None:
        query = query.where(Extension.id.in_(ids))
    return {ext_id: props for ext_id, props in session.execute(query).all()}
```

  et, dans `widget_type_errors`, remplacer la requête `select(Extension.id)…` par
  `registered = enabled_extension_props(session, tenant_id, {n["widget"] for n in unknown})`, garder le message
  « unknown widget type » pour les types absents de `registered`, puis ajouter :

```python
    # SHELL-10 / D6 : props des widgets d'extension typées par leur manifeste.
    for n in unknown:
        if n["widget"] in registered:
            try:
                extension_props_model(n["widget"], registered[n["widget"]]).model_validate(n.get("props") or {})
            except ValidationError as exc:
                name = n.get("id") or n["widget"]
                errors += [f"widget '{name}' props.{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()]
    return errors
```

  (construire `errors` comme liste au lieu du `return [...]` actuel ; importer `ValidationError` de `pydantic` et
  `extension_props_model` de `app.configs.widget_props`.)

  `schemas.py`, dans `kind_json_schema`, avant `return schema` :

```python
    if payload == "layout":  # SHELL-10 : props des widgets natifs (v0.5-G), comme /schemas/app-config
        from app.configs.widget_props import widget_props_json_schema

        schema["x-widgetProps"] = widget_props_json_schema()
```

  `schemas_routes.py`, **avant** `@router.get("/schemas/{kind}")` :

```python
@router.get("/schemas/widgets")
def get_widget_schemas(
    user=Depends(get_current_user_optional),
    session: Session = Depends(get_session, scope="function"),
) -> dict:
    """SHELL-10 : schémas des props des widgets natifs, plus ceux des extensions activées du
    tenant de l'appelant authentifié (un appel anonyme ne voit que les natifs)."""
    extensions = enabled_extension_props(session, user.tenant_id) if user is not None else {}
    return {"widgets": widget_json_schemas(extensions)}
```

  (imports : `Depends`, `Session`, `get_current_user_optional`, `get_session`, `enabled_extension_props`,
  `widget_json_schemas` ; `uv run lint-imports` doit rester vert.)

  `mcp/tools/__init__.py` :

```python
    @server.resource(
        "schema://widgets",
        name="widget-prop-schemas",
        description="JSON Schema of the props of every built-in widget type (extensions: GET /v1/schemas/widgets).",
        mime_type="application/schema+json",
    )
    def widget_schemas() -> dict:
        return {"widgets": widget_json_schemas()}
```

  Inventaire : relancer le script Python de la tâche 7 avec l'ensemble `{"GET /v1/schemas/widgets"}`.

- [ ] **Step 4 : falsification** — retirer la boucle de validation des extensions dans `widget_type_errors` : le test
  d'écriture de `test_extensions_routes.py` passe en 201 et échoue ; déclarer `/schemas/widgets` après `/schemas/{kind}` :
  le test REST échoue (404). Remettre.

- [ ] **Step 5 : vert** — commande du Step 2, puis
  `uv run pytest tests/test_widget_registry.py tests/test_mcp_schema.py tests/test_mcp_tools_extension_permissions.py tests/test_feature_inventory.py -q --basetemp=$SCRATCH/pt-v06h`.

- [ ] **Step 6 : régénérer** (incantation) et commit

```bash
git add core/app/configs/widget_props.py core/app/configs/widget_registry.py core/app/configs/schemas.py \
  core/app/schemas_routes.py core/app/mcp/tools/__init__.py core/tests/test_extension_widget_props.py \
  core/tests/test_extensions_routes.py docs/revue/inventaire-fonctionnalites.jsonl core/openapi.json \
  shell/src/api/generated/core-schema.d.ts
git commit -m "feat(core): props des widgets d'extension typées, catalogue des schémas de widgets

SHELL-10/D6 : modèle strict dérivé du manifeste, appliqué à l'écriture ;
GET /v1/schemas/widgets et resource schema://widgets ; les schémas de
kinds à layout portent x-widgetProps.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Bloc D : SDK ouvert aux tiers (D6)

### Task 11 : isolation des extensions, mode de confiance réservé à l'opérateur (migration 0270)

**Constats :** SEC-09 (allowlist opérateur), GEO-20 (mode in-DOM gardé pour les extensions de confiance),
§ 5 (hors sandbox refusé).

**Files :**
- Create : `core/alembic/versions/0270_extension_isolation.py`, `core/tests/test_migration_0270_extension_isolation.py`,
  `core/tests/test_extensions_isolation.py`
- Modify : `core/app/extensions/models.py` (colonne `isolation`), `schemas.py` (`Isolation`), `routes.py:17-115`
  (`_extension_json`, création, PATCH), `repository.py:14-52` (`isolation` en paramètre)
- Modify : `core/app/settings.py` (champ `core_extensions_trusted_origins: str = ""`)
- Modify : `core/app/error_codes.py` (+ `EXTENSION_TRUSTED_ORIGIN_NOT_ALLOWED`), `core/tests/fixtures/error_codes.txt`
- Modify : `.env.example`, `docker-compose.yml` et `docker-compose.prod.yml` (`environment:` du service `core`),
  `deploy/helm/geostudio/values.yaml` (`config.CORE_EXTENSIONS_TRUSTED_ORIGINS: ""`)
- Modify : `shell/src/api/types.ts:1558-1580` (`isolation`), `CHANGELOG.md`
- Regenerate : `core/openapi.json`, types TS

**Interfaces :**
- Consomme : `get_settings()`, `ApiError`, `ErrorCode` (v0.3-B) ; `ExtensionCreate.integrity` obligatoire (v0.4-D).
- Produit : `Isolation = Literal["sandbox", "trusted"]` ; `ExtensionCreate.isolation: Isolation = "sandbox"` ;
  `ExtensionPatch.isolation: Isolation | None` ; `trusted_extension_origins() -> frozenset[str]` (dans
  `app/extensions/schemas.py`) ; `effective_isolation(ext) -> Isolation` ; champ `isolation` (**effectif**) dans
  `GET /v1/extensions`.
- Produit (shell) : `ExtensionManifest.isolation?: "sandbox" | "trusted"`.
- Variable : `CORE_EXTENSIONS_TRUSTED_ORIGINS` (origines https séparées par des virgules ; vide = aucune).

- [ ] **Step 1 : tests rouges (API)** — `core/tests/test_extensions_isolation.py` (reprendre la fixture `env`
  et `_as` de `test_extensions_routes.py` telles que v0.3-B les a portées sur `core_db`, et son corps de base
  avec `integrity`) :

```python
# SPDX-License-Identifier: Apache-2.0
"""D6 / SEC-09 : une extension tourne en sandbox ; le mode in-DOM (« trusted ») n'est accordé
qu'aux origines déclarées par l'OPÉRATEUR (CORE_EXTENSIONS_TRUSTED_ORIGINS), jamais par l'admin
du tenant."""

from tests.test_extensions_routes import GAUGE_BODY, _as, env  # noqa: F401  (fixture réexportée)

TRUSTED = {**GAUGE_BODY, "isolation": "trusted"}  # moduleUrl https://example.com/gauge.js


def test_default_isolation_is_sandbox(env):
    app, client, _, admin, _ = env
    _as(app, admin)
    assert client.post("/v1/extensions", json=GAUGE_BODY).json()["isolation"] == "sandbox"


def test_trusted_requires_the_operator_allowlist(env, monkeypatch):
    app, client, _, admin, _ = env
    _as(app, admin)
    monkeypatch.setenv("CORE_EXTENSIONS_TRUSTED_ORIGINS", "https://cdn.other.org")
    response = client.post("/v1/extensions", json=TRUSTED)
    assert response.status_code == 422
    assert response.json()["code"] == "extension_trusted_origin_not_allowed"


def test_trusted_is_granted_for_an_allowlisted_origin(env, monkeypatch):
    app, client, _, admin, _ = env
    _as(app, admin)
    monkeypatch.setenv("CORE_EXTENSIONS_TRUSTED_ORIGINS", "https://cdn.other.org, https://example.com")
    assert client.post("/v1/extensions", json=TRUSTED).json()["isolation"] == "trusted"


def test_patch_to_trusted_is_checked_too(env, monkeypatch):
    app, client, _, admin, _ = env
    _as(app, admin)
    client.post("/v1/extensions", json=GAUGE_BODY)
    response = client.patch(f"/v1/extensions/{GAUGE_BODY['id']}", json={"isolation": "trusted"})
    assert response.status_code == 422


def test_moving_module_off_the_allowlist_downgrades_to_sandbox(env, monkeypatch):
    app, client, _, admin, _ = env
    _as(app, admin)
    monkeypatch.setenv("CORE_EXTENSIONS_TRUSTED_ORIGINS", "https://example.com")
    client.post("/v1/extensions", json=TRUSTED)
    monkeypatch.setenv("CORE_EXTENSIONS_TRUSTED_ORIGINS", "")
    listed = client.get("/v1/extensions").json()["extensions"]
    assert listed[0]["isolation"] == "sandbox"  # l'opérateur a retiré sa confiance : effet immédiat
```

  (Si la fixture `_fresh_settings` de v0.3-B n'invalide pas le cache de `Settings` sur `monkeypatch.setenv`,
  appeler `reset_settings()` après chaque `setenv`.)

- [ ] **Step 2 : test rouge (migration, base non vide, deux sens — piège n°8)** —
  `core/tests/test_migration_0270_extension_isolation.py` (fixtures `throwaway_url`/`migrate`/`_insert` :
  copier celles de `core/tests/test_l8_migrations.py`, en renommant le préfixe de base en `m0270_`) :

```python
def test_0270_upgrade_and_downgrade_on_a_populated_base(migrate):
    cfg, engine = migrate
    command.upgrade(cfg, _previous_head())
    with engine.begin() as conn:
        _insert(conn, "tenants", id="t1", name="t1")
        _insert(conn, "users", id="u1", tenant_id="t1", oidc_sub="s", username="u")
        _insert(
            conn, "extensions", id="acme.gauge", tenant_id="t1", owner_id="u1", tag="x-gauge",
            label="Jauge", module_url="https://example.com/g.js", props=json.dumps([]),
            default_size=json.dumps({"w": 2, "h": 2}), permissions=json.dumps({"collections": "all"}),
        )
    command.upgrade(cfg, "0270")
    with engine.connect() as conn:
        assert conn.execute(sa.text("SELECT isolation FROM extensions")).scalar_one() == "sandbox"
        with pytest.raises(IntegrityError):
            conn.execute(sa.text("UPDATE extensions SET isolation = 'other'"))
    command.downgrade(cfg, _previous_head())
    with engine.connect() as conn:
        cols = {r[0] for r in conn.execute(sa.text(
            "SELECT column_name FROM information_schema.columns WHERE table_name='extensions'"))}
        assert "isolation" not in cols
        assert conn.execute(sa.text("SELECT count(*) FROM extensions")).scalar_one() == 1


def _previous_head() -> str:
    """Révision parente de 0270 (tête de dev au moment de la fusion du couloir)."""
    from alembic.script import ScriptDirectory

    return ScriptDirectory.from_config(_cfg()).get_revision("0270").down_revision
```

  Marquer le module `pytestmark = pytest.mark.postgis` et importer `json`, `pytest`, `sqlalchemy as sa`, `IntegrityError`, `command`, `_cfg` comme dans le fichier modèle.

- [ ] **Step 3 : rouge** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_contract uv run pytest tests/test_extensions_isolation.py tests/test_migration_0270_extension_isolation.py -q --basetemp=$SCRATCH/pt-v06h` ; attendu : échecs (`isolation` absent, révision `0270` introuvable).

- [ ] **Step 4 : implémentation**

  `core/alembic/versions/0270_extension_isolation.py` (`down_revision` = sortie de
  `cd core && uv run alembic heads` au moment de l'écriture ; le contrôleur la recale à la fusion) :

```python
# SPDX-License-Identifier: Apache-2.0
"""extensions : mode d'isolation (D6, GEO-20, SEC-09)

`sandbox` (iframe d'origine opaque, défaut) ou `trusted` (in-DOM, accordé seulement si l'origine du
module figure dans CORE_EXTENSIONS_TRUSTED_ORIGINS). Les extensions existantes passent en sandbox.
Pas de tenant_id/audit nouveaux : colonne ajoutée à une table qui les porte déjà.

Revision ID: 0270
Revises: <tête de dev>
Create Date: 2026-12-06
"""

import sqlalchemy as sa

from alembic import op

revision = "0270"
down_revision = "<tête de dev>"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "extensions",
        sa.Column("isolation", sa.String(), nullable=False, server_default=sa.text("'sandbox'")),
    )
    op.create_check_constraint(
        "ck_extensions_isolation", "extensions", "isolation IN ('sandbox', 'trusted')"
    )


def downgrade() -> None:
    op.drop_constraint("ck_extensions_isolation", "extensions", type_="check")
    op.drop_column("extensions", "isolation")
```

  (`<tête de dev>` est remplacé par la valeur réelle avant le premier commit : c'est une donnée lue, pas un choix.)

  `models.py`, après `img_hosts` :

```python
    # D6 : sandbox (iframe opaque) par défaut ; trusted = in-DOM, réservé aux origines de l'opérateur.
    isolation: Mapped[str] = mapped_column(
        String, default="sandbox", nullable=False, server_default=sa.text("'sandbox'")
    )
```

  et `__table_args__ = (sa.CheckConstraint("isolation IN ('sandbox', 'trusted')", name="ck_extensions_isolation"),)`
  (le comparateur modèle ↔ Alembic l'exige).

  `schemas.py` :

```python
from urllib.parse import urlsplit

from app.settings import get_settings

# D6 / SEC-09 : mode d'exécution du widget. `trusted` (même realm JS que le shell, jeton compris)
# n'est accordé que si l'origine du module figure dans l'allowlist de l'OPÉRATEUR.
Isolation = Literal["sandbox", "trusted"]


def trusted_extension_origins() -> frozenset[str]:
    raw = get_settings().core_extensions_trusted_origins
    return frozenset(o.strip().rstrip("/") for o in raw.split(",") if o.strip())


def module_origin(module_url: str) -> str:
    parts = urlsplit(module_url)
    return f"{parts.scheme}://{parts.netloc}"
```

  `ExtensionCreate.isolation: Isolation = "sandbox"` ; `ExtensionPatch.isolation: Isolation | None = None`.

  `repository.py` : paramètre `isolation: str = "sandbox"` dans `create_extension`, passé au constructeur.

  `routes.py` :

```python
def effective_isolation(ext) -> str:
    """Confiance retirée par l'opérateur = sandbox immédiatement, sans réécriture en base."""
    if ext.isolation == "trusted" and module_origin(ext.module_url) in trusted_extension_origins():
        return "trusted"
    return "sandbox"


def _require_trust(isolation: str | None, module_url: str) -> None:
    if isolation == "trusted" and module_origin(module_url) not in trusted_extension_origins():
        raise ApiError(
            422,
            ErrorCode.EXTENSION_TRUSTED_ORIGIN_NOT_ALLOWED,
            "isolation 'trusted' requires the module origin in CORE_EXTENSIONS_TRUSTED_ORIGINS (D6)",
        )
```

  `_extension_json` : ajouter `"isolation": effective_isolation(ext),`. `register_extension` : appeler
  `_require_trust(body.isolation, body.moduleUrl)` avant `repo.create_extension(...)` et passer
  `isolation=body.isolation`. `patch_extension` : après le `if not ext:`,
  `_require_trust(body.isolation or ext.isolation, body.moduleUrl or ext.module_url)` (un déplacement du module
  hors de l'allowlist est aussi refusé) ; `isolation` est déjà une colonne au nom identique (pas de renommage).

  `error_codes.py` : `EXTENSION_TRUSTED_ORIGIN_NOT_ALLOWED = "extension_trusted_origin_not_allowed"` ; ajouter la
  valeur à `core/tests/fixtures/error_codes.txt` (ordre du fichier).

  `settings.py` (classe `Settings`, groupe sécurité) :
  `core_extensions_trusted_origins: str = ""  # D6 : origines https des extensions autorisées in-DOM, séparées par des virgules`.

  `.env.example`, près du bloc CSP/extensions :

```bash
# D6 / SEC-09 : origines https (séparées par des virgules) dont les extensions peuvent tourner
# in-DOM (« trusted », même realm JS que le shell et son jeton). Vide = toutes en sandbox iframe.
# Réservé à l'opérateur : l'admin d'un tenant ne peut pas l'élargir.
CORE_EXTENSIONS_TRUSTED_ORIGINS=
```

  `docker-compose.yml` et `docker-compose.prod.yml`, `environment:` du service `core` :
  `CORE_EXTENSIONS_TRUSTED_ORIGINS: ${CORE_EXTENSIONS_TRUSTED_ORIGINS:-}`.
  Vérifier **par valeur** (piège n°2) :
  `CORE_EXTENSIONS_TRUSTED_ORIGINS=https://x.test docker compose config | grep -n "CORE_EXTENSIONS_TRUSTED_ORIGINS: https://x.test"`
  (attendu : une ligne, sous `core`). Helm : `config.CORE_EXTENSIONS_TRUSTED_ORIGINS: ""` dans `values.yaml`
  (le configmap propage `config.*` ; le vérifier dans `templates/configmap.yaml`).

  `shell/src/api/types.ts`, `ExtensionManifest` : ajouter
  `/** D6 : mode d'exécution effectif (sandbox par défaut ; trusted = origine autorisée par l'opérateur). */ isolation?: "sandbox" | "trusted";`
  et le même champ optionnel dans `ExtensionCreateInput`.

  `CHANGELOG.md`, `[Unreleased]` → `Breaking` :
  `- Extensions run in a sandboxed iframe by default; existing extensions are migrated to `sandbox`. In-DOM execution (`isolation: "trusted"`) requires the module origin in the operator setting `CORE_EXTENSIONS_TRUSTED_ORIGINS` (D6, SEC-09).`

- [ ] **Step 5 : falsification** — faire retourner `ext.isolation` tel quel à `effective_isolation` : le dernier test
  API échoue ; retirer le `create_check_constraint` : le test de migration échoue sur `IntegrityError` non levée. Remettre.

- [ ] **Step 6 : vert** — commande du Step 3, puis
  `uv run pytest tests/test_extensions_routes.py tests/test_error_codes.py tests/test_settings.py tests/test_deployability.py tests/test_models_vs_alembic.py -q --basetemp=$SCRATCH/pt-v06h`
  (nom réel du comparateur modèle/Alembic : `grep -l "compare_metadata" core/tests/*.py`).

- [ ] **Step 7 : régénérer** (incantation) et commit

```bash
git add core/alembic/versions/0270_extension_isolation.py core/app/extensions core/app/settings.py \
  core/app/error_codes.py core/tests/fixtures/error_codes.txt core/tests/test_extensions_isolation.py \
  core/tests/test_migration_0270_extension_isolation.py .env.example docker-compose.yml docker-compose.prod.yml \
  deploy/helm/geostudio/values.yaml shell/src/api/types.ts CHANGELOG.md core/openapi.json \
  shell/src/api/generated/core-schema.d.ts
git commit -m "feat(core): extensions isolées par défaut, mode in-DOM réservé à l'opérateur

D6/SEC-09 : colonne isolation (migration 0270, existantes en sandbox) ;
trusted exige l'origine du module dans CORE_EXTENSIONS_TRUSTED_ORIGINS,
confiance retirée = sandbox immédiate.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12 : document et pont de la sandbox (contrat DOM v1 sur `postMessage`)

**Constats :** GEO-20, SEC-09.

**Files :**
- Create : `shell/public/sandbox/frame.html`, `shell/public/sandbox/bridge.js`
- Create : `shell/src/builder/sandbox/protocol.ts`, `shell/src/builder/sandbox/bridge.test.ts`

**Interfaces :**
- Produit (`protocol.ts`) :
  `export const SANDBOX_PROTOCOL = 1;`
  `export const SANDBOX_FRAME_PATH = "sandbox/frame.html";`
  `export type FrameManifest = { moduleUrl: string; integrity: string | null; tag: string; events: string[]; actions: string[]; connectHosts: string[]; imgHosts: string[] };`
  `export type FrameState = { props: Record<string, unknown>; data?: unknown; user?: { name: string }; variables: Record<string, unknown>; theme?: unknown; mode: "edit" | "preview" | "runtime"; breakpoint?: string };`
  `export type ParentMessage = { gs: 1; type: "init"; manifest: FrameManifest; state: FrameState } | { gs: 1; type: "state"; state: FrameState } | { gs: 1; type: "action"; name: string; payload?: unknown };`
  `export type FrameMessage = { gs: 1; type: "hello" } | { gs: 1; type: "mounted" } | { gs: 1; type: "error"; message: string } | { gs: 1; type: "event"; name: string; detail?: unknown } | { gs: 1; type: "setVariable"; name: string; value: unknown } | { gs: 1; type: "setFilter"; sourceId: string; query: Record<string, unknown> } | { gs: 1; type: "navigate"; pageId: string };`
  `export function parseFrameMessage(data: unknown, manifest: { events?: readonly string[] }): FrameMessage | null;`
  `export function frameManifest(m: ExtensionManifest): FrameManifest;`
  `export function sandboxCsp(m: FrameManifest): string;` (même chaîne que celle posée par `bridge.js`, testée).
- Produit (`bridge.js`) : dans l'iframe, l'élément reçoit exactement les propriétés du contrat DOM v1 (`props`, `data`,
  `user`, `navigate`, `variables`, `theme`, `mode`, `breakpoint`, `sdkVersion`, `setVariable`, `setFilter`) et l'événement
  `gs:ready` une fois ; une CSP `meta` est posée **avant** le chargement du module.

- [ ] **Step 1 : tests rouges** — `shell/src/builder/sandbox/bridge.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { parseFrameMessage, sandboxCsp, type FrameManifest } from "./protocol";

// Le pont tourne dans l'iframe ; sous jsdom, window.parent === window : on rejoue ses entrées par
// des MessageEvent dont la source est `window`, et on lit ses sorties sur window.postMessage.
const BRIDGE = readFileSync(resolve(process.cwd(), "public/sandbox/bridge.js"), "utf-8");
const MANIFEST: FrameManifest = {
  moduleUrl: "https://ext.example.org/w.js",
  integrity: "sha384-AAAA",
  tag: "probe-bridge-widget",
  events: ["changed"],
  actions: ["reset"],
  connectHosts: [],
  imgHosts: ["https://img.example.org"],
};
const STATE = { props: { initial: 3 }, variables: { n: 1 }, mode: "runtime" as const, user: { name: "u" } };

let posted: unknown[];
beforeEach(() => {
  posted = [];
  vi.spyOn(window, "postMessage").mockImplementation((m: unknown) => void posted.push(m));
  document.head.innerHTML = "";
  document.body.innerHTML = "";
  new Function(BRIDGE)();
});
afterEach(() => vi.restoreAllMocks());

function fromParent(data: unknown) {
  window.dispatchEvent(new MessageEvent("message", { data, source: window }));
}

// Chaque test réexécute le pont : un tag jamais défini ici évite qu'un pont d'un test précédent
// ne monte un second élément quand le test suivant définit `probe-bridge-widget`.
test("le pont salue le parent puis pose la CSP avant de charger le module (D6)", () => {
  expect(posted).toContainEqual({ gs: 1, type: "hello" });
  const neverDefined = { ...MANIFEST, tag: "never-defined-widget" };
  fromParent({ gs: 1, type: "init", manifest: neverDefined, state: STATE });
  const meta = document.head.querySelector('meta[http-equiv="Content-Security-Policy"]');
  expect(meta?.getAttribute("content")).toBe(sandboxCsp(neverDefined));
  const script = document.head.querySelector("script[type=module]") as HTMLScriptElement;
  expect(script.src).toBe(MANIFEST.moduleUrl);
  expect(script.integrity).toBe("sha384-AAAA");
  expect(document.head.firstElementChild).toBe(meta);
});

test("le pont sert le contrat DOM v1 à l'élément et relaie ses sorties", async () => {
  fromParent({ gs: 1, type: "init", manifest: MANIFEST, state: STATE });
  const ready = vi.fn();
  customElements.define(
    "probe-bridge-widget",
    class extends HTMLElement {
      reset = vi.fn();
      connectedCallback() {
        this.addEventListener("gs:ready", ready);
      }
    },
  );
  await vi.waitFor(() => expect(document.querySelector("probe-bridge-widget")).not.toBeNull());
  const el = document.querySelector("probe-bridge-widget") as HTMLElement & Record<string, any>;
  expect(el.props).toEqual({ initial: 3 });
  expect(el.sdkVersion).toBe(1);
  expect(ready).toHaveBeenCalledTimes(1);

  el.setVariable("n", 5);
  el.setFilter("ds-1", { type: "feu" });
  el.navigate("p2");
  el.dispatchEvent(new CustomEvent("changed", { detail: { value: 4, fn: () => 1 } }));
  expect(posted).toContainEqual({ gs: 1, type: "setVariable", name: "n", value: 5 });
  expect(posted).toContainEqual({ gs: 1, type: "setFilter", sourceId: "ds-1", query: { type: "feu" } });
  expect(posted).toContainEqual({ gs: 1, type: "navigate", pageId: "p2" });
  expect(posted).toContainEqual({ gs: 1, type: "event", name: "changed", detail: { value: 4 } });

  fromParent({ gs: 1, type: "action", name: "reset", payload: { to: 0 } });
  fromParent({ gs: 1, type: "action", name: "notDeclared" });
  expect(el.reset).toHaveBeenCalledWith({ to: 0 });

  fromParent({ gs: 1, type: "state", state: { ...STATE, props: { initial: 9 } } });
  expect(el.props).toEqual({ initial: 9 });
  expect(ready).toHaveBeenCalledTimes(1);
});

test("le pont ignore les messages qui ne viennent pas du parent ou d'un autre protocole", () => {
  window.dispatchEvent(
    new MessageEvent("message", { data: { gs: 1, type: "init", manifest: MANIFEST, state: STATE } }),
  );
  fromParent({ gs: 2, type: "init", manifest: MANIFEST, state: STATE });
  expect(document.head.querySelector("script[type=module]")).toBeNull();
});

test("le parent n'accepte que les messages du protocole et les événements déclarés", () => {
  const m = { events: ["changed"] };
  expect(parseFrameMessage({ gs: 1, type: "event", name: "changed", detail: 1 }, m)).not.toBeNull();
  expect(parseFrameMessage({ gs: 1, type: "event", name: "other" }, m)).toBeNull();
  expect(parseFrameMessage({ gs: 1, type: "setVariable", name: 3, value: 1 }, m)).toBeNull();
  expect(parseFrameMessage({ gs: 1, type: "setFilter", sourceId: "a", query: [] }, m)).toBeNull();
  expect(parseFrameMessage({ gs: 1, type: "fetch", url: "/v1/me" }, m)).toBeNull();
  expect(parseFrameMessage("hello", m)).toBeNull();
});

test("la CSP de la sandbox interdit tout appel réseau non déclaré", () => {
  const csp = sandboxCsp(MANIFEST);
  expect(csp).toContain("default-src 'none'");
  expect(csp).toContain("script-src https://ext.example.org");
  expect(csp).toContain("connect-src 'none'");
  expect(csp).toContain("img-src data: blob: https://img.example.org");
});
```

- [ ] **Step 2 : rouge** — `cd shell && npx vitest run src/builder/sandbox/bridge.test.ts` ; attendu : `ENOENT … public/sandbox/bridge.js`.

- [ ] **Step 3 : implémentation** — `shell/public/sandbox/frame.html` (aucun script en ligne : la CSP du shell
  interdit `'unsafe-inline'`) :

```html
<!doctype html>
<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- D6 / GEO-20 : document d'une extension isolée. Chargé dans <iframe sandbox="allow-scripts"> :
     origine opaque, ni jeton, ni stockage, ni cookie, ni DOM du shell. Seul canal : postMessage. -->
<html lang="fr">
  <head>
    <meta charset="utf-8" />
    <meta name="referrer" content="no-referrer" />
    <title>Extension GeoStudio</title>
    <style>
      html, body { margin: 0; height: 100%; }
      body > * { display: block; height: 100%; }
    </style>
    <script src="./bridge.js"></script>
  </head>
  <body></body>
</html>
```

  `shell/public/sandbox/bridge.js` (script classique, pas de module : un module chargé depuis une origine
  opaque exigerait du CORS sur le shell lui-même) :

```js
// SPDX-License-Identifier: Apache-2.0
// Pont de la sandbox des extensions (D6, GEO-20, ADR 0031) : sert le contrat DOM v1 à l'élément de
// l'extension au-dessus de postMessage. Tourne dans une iframe d'origine opaque ; ne parle qu'au
// parent. Protocole : shell/src/builder/sandbox/protocol.ts (SANDBOX_PROTOCOL = 1).
(function () {
  "use strict";
  var PROTOCOL = 1;
  var parentWin = window.parent;
  var manifest = null;
  var el = null;
  var pending = null;
  var readySent = false;

  function send(msg) {
    msg.gs = PROTOCOL;
    // Origine du parent inconnue d'une origine opaque : "*" ; rien de secret ne sort d'ici.
    parentWin.postMessage(msg, "*");
  }

  function plain(value) {
    try {
      return JSON.parse(JSON.stringify(value === undefined ? null : value));
    } catch (e) {
      return null;
    }
  }

  // Doit rester identique à sandboxCsp() de protocol.ts (bridge.test.ts le vérifie).
  function csp(m) {
    var list = function (hosts, fallback) {
      return hosts && hosts.length ? hosts.join(" ") : fallback;
    };
    return (
      "default-src 'none'; script-src " + new URL(m.moduleUrl).origin +
      "; connect-src " + list(m.connectHosts, "'none'") +
      "; img-src data: blob:" + (m.imgHosts && m.imgHosts.length ? " " + m.imgHosts.join(" ") : "") +
      "; style-src 'unsafe-inline'; font-src data:; base-uri 'none'; form-action 'none'"
    );
  }

  function applyState(state) {
    el.props = state.props || {};
    el.data = state.data;
    el.user = state.user;
    el.variables = state.variables || {};
    el.theme = state.theme;
    el.mode = state.mode;
    el.breakpoint = state.breakpoint;
    el.sdkVersion = 1;
    el.navigate = function (pageId) {
      send({ type: "navigate", pageId: String(pageId) });
    };
    // Le parent applique les règles (inerte en édition, variable inconnue ignorée).
    el.setVariable = function (name, value) {
      send({ type: "setVariable", name: String(name), value: plain(value) });
    };
    el.setFilter = function (sourceId, query) {
      send({ type: "setFilter", sourceId: String(sourceId), query: plain(query) || {} });
    };
    if (!readySent) {
      readySent = true;
      el.dispatchEvent(new CustomEvent("gs:ready", { detail: { sdkVersion: 1 } }));
    }
  }

  function mount() {
    el = document.createElement(manifest.tag);
    (manifest.events || []).forEach(function (name) {
      el.addEventListener(name, function (e) {
        send({ type: "event", name: name, detail: plain(e.detail) });
      });
    });
    document.body.appendChild(el);
    applyState(pending);
    send({ type: "mounted" });
  }

  function init(m, state) {
    manifest = m;
    pending = state;
    var meta = document.createElement("meta");
    meta.httpEquiv = "Content-Security-Policy";
    meta.content = csp(m);
    document.head.insertBefore(meta, document.head.firstChild);
    var script = document.createElement("script");
    script.type = "module";
    script.src = m.moduleUrl;
    if (m.integrity) script.integrity = m.integrity;
    script.crossOrigin = "anonymous";
    script.onerror = function () {
      send({ type: "error", message: "module failed to load or failed its integrity check" });
    };
    document.head.appendChild(script);
    customElements.whenDefined(m.tag).then(mount);
  }

  window.addEventListener("message", function (e) {
    if (e.source !== parentWin) return;
    var d = e.data;
    if (!d || d.gs !== PROTOCOL) return;
    if (d.type === "init" && !manifest) init(d.manifest, d.state);
    else if (d.type === "state") {
      if (el) applyState(d.state);
      else pending = d.state;
    } else if (d.type === "action" && el && (manifest.actions || []).indexOf(d.name) >= 0) {
      if (typeof el[d.name] === "function") el[d.name](d.payload);
    }
  });

  send({ type: "hello" });
})();
```

  `shell/src/builder/sandbox/protocol.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
// Protocole postMessage v1 entre le shell et la sandbox d'une extension (D6, ADR 0031).
// Gelé avec le contrat DOM v1 : tout ajout est additif, tout retrait passe par une v2.
import type { ExtensionManifest } from "../../api/types";

export const SANDBOX_PROTOCOL = 1;
export const SANDBOX_FRAME_PATH = "sandbox/frame.html";

export type FrameManifest = {
  moduleUrl: string;
  integrity: string | null;
  tag: string;
  events: string[];
  actions: string[];
  connectHosts: string[];
  imgHosts: string[];
};

export type FrameState = {
  props: Record<string, unknown>;
  data?: unknown;
  user?: { name: string };
  variables: Record<string, unknown>;
  theme?: unknown;
  mode: "edit" | "preview" | "runtime";
  breakpoint?: string;
};

export type ParentMessage =
  | { gs: 1; type: "init"; manifest: FrameManifest; state: FrameState }
  | { gs: 1; type: "state"; state: FrameState }
  | { gs: 1; type: "action"; name: string; payload?: unknown };

export type FrameMessage =
  | { gs: 1; type: "hello" }
  | { gs: 1; type: "mounted" }
  | { gs: 1; type: "error"; message: string }
  | { gs: 1; type: "event"; name: string; detail?: unknown }
  | { gs: 1; type: "setVariable"; name: string; value: unknown }
  | { gs: 1; type: "setFilter"; sourceId: string; query: Record<string, unknown> }
  | { gs: 1; type: "navigate"; pageId: string };

const isRecord = (v: unknown): v is Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v);

export function parseFrameMessage(
  data: unknown,
  manifest: { events?: readonly string[] },
): FrameMessage | null {
  if (!isRecord(data) || data.gs !== SANDBOX_PROTOCOL) return null;
  switch (data.type) {
    case "hello":
    case "mounted":
      return { gs: 1, type: data.type };
    case "error":
      return typeof data.message === "string" ? { gs: 1, type: "error", message: data.message } : null;
    case "event":
      return typeof data.name === "string" && (manifest.events ?? []).includes(data.name)
        ? { gs: 1, type: "event", name: data.name, detail: data.detail }
        : null;
    case "setVariable":
      return typeof data.name === "string"
        ? { gs: 1, type: "setVariable", name: data.name, value: data.value }
        : null;
    case "setFilter":
      return typeof data.sourceId === "string" && isRecord(data.query)
        ? { gs: 1, type: "setFilter", sourceId: data.sourceId, query: data.query }
        : null;
    case "navigate":
      return typeof data.pageId === "string" ? { gs: 1, type: "navigate", pageId: data.pageId } : null;
    default:
      return null;
  }
}

export function frameManifest(m: ExtensionManifest): FrameManifest {
  return {
    moduleUrl: m.moduleUrl,
    integrity: m.integrity ?? null,
    tag: m.tag,
    events: [...(m.events ?? [])],
    actions: [...(m.actions ?? [])],
    connectHosts: [...(m.connectHosts ?? [])],
    imgHosts: [...(m.imgHosts ?? [])],
  };
}

/** CSP posée par bridge.js avant le chargement du module (doit rester identique à `csp()` du pont). */
export function sandboxCsp(m: FrameManifest): string {
  const connect = m.connectHosts.length ? m.connectHosts.join(" ") : "'none'";
  const img = m.imgHosts.length ? ` ${m.imgHosts.join(" ")}` : "";
  return (
    `default-src 'none'; script-src ${new URL(m.moduleUrl).origin}; connect-src ${connect}; ` +
    `img-src data: blob:${img}; style-src 'unsafe-inline'; font-src data:; base-uri 'none'; ` +
    `form-action 'none'`
  );
}
```

- [ ] **Step 4 : falsification** — dans `bridge.js`, retirer le test `if (e.source !== parentWin) return;` : le test 3
  échoue ; inverser `insertBefore`/`appendChild` de la `meta` (CSP posée après le script) : le test 1 échoue sur
  `firstElementChild`. Remettre.

- [ ] **Step 5 : vert** — commande du Step 2 : `5 passed` ; puis
  `npx eslint public/sandbox/bridge.js src/builder/sandbox && npx prettier --check public/sandbox src/builder/sandbox`
  (si la config ESLint ignore `public/`, le noter ; ne pas l'élargir pour ce seul fichier).

- [ ] **Step 6 : commit**

```bash
git add shell/public/sandbox shell/src/builder/sandbox/protocol.ts shell/src/builder/sandbox/bridge.test.ts
git commit -m "feat(shell): pont de sandbox des extensions, contrat DOM v1 sur postMessage

D6/GEO-20 : document sans script en ligne, CSP posée avant le module,
seuls les messages du parent et du protocole v1 sont lus, événements et
actions limités au manifeste.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13 : hôte parent de la sandbox et aiguillage par isolation

**Constats :** GEO-20, SEC-09.

**Files :**
- Create : `shell/src/builder/sandbox/SandboxHost.tsx`, `shell/src/builder/sandbox/SandboxHost.test.tsx`
- Modify : `shell/src/builder/extensions/registerExtensionWidget.ts` (aiguillage), `registerExtensionWidget.test.tsx`
- Modify : `shell/src/i18n/domains/widgets.ts`, `shell/src/i18n/en/widgets.ts` (clé `extensionSandbox.unavailable`)
- Modify (E2E existants, manifestes mockés) : `shell/e2e/extension-widget.spec.ts`, `extension-public.spec.ts`,
  `external-widget.spec.ts`, `action-bus-containment.spec.ts`, `widget-sdk.spec.ts` et toute spec listée par
  `grep -rl "moduleUrl" shell/e2e` : ajouter `isolation: "trusted"` aux manifestes (elles testent le mode in-DOM, toujours servi)
- Modify : `CHANGELOG.md`

**Interfaces :**
- Consomme : `parseFrameMessage`, `frameManifest`, `SANDBOX_FRAME_PATH`, `FrameState` (tâche 12) ; `ExtensionManifest.isolation` (tâche 11).
- Produit : `makeSandboxHost(manifest: ExtensionManifest): (p: { props: Record<string, unknown>; ctx: WidgetContext }) => JSX.Element` ;
  `toFrameState(props, ctx): FrameState` (exportée, sans fonction : sérialisation JSON).
- Règle : `registerExtensionWidget` rend `makeLazyWcHost` si et seulement si `manifest.isolation === "trusted"`, sinon `makeSandboxHost`.

- [ ] **Step 1 : tests rouges** — `shell/src/builder/sandbox/SandboxHost.test.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import type { ExtensionManifest } from "../../api/types";
import type { WidgetContext } from "../registry";
import { makeSandboxHost, toFrameState } from "./SandboxHost";

const MANIFEST: ExtensionManifest = {
  type: "acme.gauge",
  tag: "gauge-extension-widget",
  label: "Jauge",
  moduleUrl: "https://ext.example.org/g.js",
  props: [],
  events: ["changed"],
  actions: ["reset"],
  defaultSize: { w: 2, h: 2 },
  integrity: "sha384-AAAA",
  isolation: "sandbox",
};

function setup(ctx: Partial<WidgetContext> = {}) {
  const Host = makeSandboxHost(MANIFEST);
  const full: WidgetContext = { mode: "runtime", variables: { n: 1 }, ...ctx };
  render(<Host props={{ initial: 3 }} ctx={full} />);
  const frame = screen.getByTitle("Jauge") as HTMLIFrameElement;
  const win = frame.contentWindow!;
  const fromFrame = (data: unknown, source: Window | null = win) =>
    window.dispatchEvent(new MessageEvent("message", { data, source }));
  return { frame, win, fromFrame, ctx: full };
}

test("l'iframe est isolée : allow-scripts seul, origine opaque, sans référent (D6)", () => {
  const { frame } = setup();
  expect(frame.getAttribute("sandbox")).toBe("allow-scripts");
  expect(frame.getAttribute("src")).toMatch(/sandbox\/frame\.html$/);
  expect(frame.getAttribute("referrerpolicy")).toBe("no-referrer");
});

test("init n'est envoyé qu'après le salut du pont, sans aucun jeton ni fonction", () => {
  const { win, fromFrame } = setup({ navigate: () => {} });
  const post = vi.spyOn(win, "postMessage");
  fromFrame({ gs: 1, type: "hello" });
  expect(post).toHaveBeenCalledTimes(1);
  const [msg, target] = post.mock.calls[0];
  expect(target).toBe("*");
  expect(msg).toMatchObject({ gs: 1, type: "init", state: { props: { initial: 3 } } });
  expect(JSON.stringify(msg)).not.toMatch(/token|Bearer/i);
});

test("les écritures de la sandbox suivent les règles du contrat v1", () => {
  const setVariable = vi.fn();
  const setFilter = vi.fn();
  const { fromFrame } = setup({ setVariable, setFilter });
  fromFrame({ gs: 1, type: "setVariable", name: "n", value: 5 });
  fromFrame({ gs: 1, type: "setVariable", name: "inconnue", value: 5 });
  fromFrame({ gs: 1, type: "setFilter", sourceId: "ds", query: { a: 1 } });
  expect(setVariable).toHaveBeenCalledExactlyOnceWith("n", 5);
  expect(setFilter).toHaveBeenCalledWith("ds", { a: 1 });
});

test("inerte en édition, et sourd à toute autre fenêtre que son iframe", () => {
  const setVariable = vi.fn();
  const { fromFrame } = setup({ mode: "edit", setVariable });
  fromFrame({ gs: 1, type: "setVariable", name: "n", value: 5 });
  fromFrame({ gs: 1, type: "setVariable", name: "n", value: 5 }, window);
  expect(setVariable).not.toHaveBeenCalled();
});

test("un échec de chargement affiche le repli", async () => {
  const { fromFrame } = setup();
  fromFrame({ gs: 1, type: "error", message: "integrity" });
  expect(await screen.findByText("Extension indisponible")).toBeVisible();
});

test("l'état envoyé est du JSON pur", () => {
  const state = toFrameState({ a: 1 }, {
    mode: "runtime",
    data: { loading: false, refetch: () => {} } as never,
    navigate: () => {},
  });
  expect(state).toEqual({ props: { a: 1 }, data: { loading: false }, variables: {}, mode: "runtime" });
});
```

  `registerExtensionWidget.test.tsx` : ajouter un test qui enregistre un manifeste sans `isolation` puis un avec
  `isolation: "trusted"`, rend chacun via `getWidget(type)!.Component` et vérifie respectivement la présence d'une
  `iframe[sandbox]` puis son absence (placeholder « Chargement… » du mode in-DOM).

- [ ] **Step 2 : rouge** — `cd shell && npx vitest run src/builder/sandbox/SandboxHost.test.tsx src/builder/extensions/registerExtensionWidget.test.tsx` ; attendu : module introuvable.

- [ ] **Step 3 : implémentation** — `shell/src/builder/sandbox/SandboxHost.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { useEffect, useRef, useState } from "react";
import type { ExtensionManifest } from "../../api/types";
import { t } from "../../i18n";
import "../../i18n/domains/widgets";
import type { WidgetContext } from "../registry";
import { frameManifest, parseFrameMessage, SANDBOX_FRAME_PATH, type FrameState } from "./protocol";

const FRAME_URL = `${import.meta.env.BASE_URL}${SANDBOX_FRAME_PATH}`;

/** État servi à la sandbox : JSON pur (aucune fonction, aucun jeton ne traverse le canal). */
export function toFrameState(props: Record<string, unknown>, ctx: WidgetContext): FrameState {
  return JSON.parse(
    JSON.stringify({
      props,
      data: ctx.data,
      user: ctx.user,
      variables: ctx.variables ?? {},
      theme: ctx.theme,
      mode: ctx.mode,
      breakpoint: ctx.breakpoint,
    }),
  ) as FrameState;
}

/** D6 / GEO-20 : widget d'extension rendu dans une iframe d'origine opaque (ADR 0031). */
export function makeSandboxHost(manifest: ExtensionManifest) {
  const shape = frameManifest(manifest);
  return function SandboxHost({ props, ctx }: { props: Record<string, unknown>; ctx: WidgetContext }) {
    const frameRef = useRef<HTMLIFrameElement>(null);
    const ctxRef = useRef(ctx);
    ctxRef.current = ctx;
    const initedRef = useRef(false);
    const [hello, setHello] = useState(false);
    const [failed, setFailed] = useState(false);

    useEffect(() => {
      function onMessage(e: MessageEvent) {
        // Origine opaque ("null") : seule la fenêtre émettrice identifie notre iframe.
        if (!frameRef.current || e.source !== frameRef.current.contentWindow) return;
        const msg = parseFrameMessage(e.data, manifest);
        if (!msg) return;
        const c = ctxRef.current;
        switch (msg.type) {
          case "hello":
            setHello(true);
            break;
          case "error":
            setFailed(true);
            break;
          case "event":
            if (c.bus && c.widgetId) c.bus.emit(c.widgetId, msg.name, msg.detail);
            break;
          case "setVariable":
            if (c.mode !== "edit" && c.setVariable && c.variables && msg.name in c.variables) {
              c.setVariable(msg.name, msg.value);
            }
            break;
          case "setFilter":
            if (c.mode !== "edit" && c.setFilter) c.setFilter(msg.sourceId, msg.query);
            break;
          case "navigate":
            if (c.mode !== "edit") c.navigate?.(msg.pageId);
            break;
        }
      }
      window.addEventListener("message", onMessage);
      return () => window.removeEventListener("message", onMessage);
    }, []);

    useEffect(() => {
      const win = frameRef.current?.contentWindow;
      if (!hello || !win) return;
      const state = toFrameState(props, ctx);
      // Cible "*" imposée par l'origine opaque : le message ne porte que ce que le widget peut voir.
      if (!initedRef.current) {
        initedRef.current = true;
        win.postMessage({ gs: 1, type: "init", manifest: shape, state }, "*");
      } else {
        win.postMessage({ gs: 1, type: "state", state }, "*");
      }
    });

    useEffect(() => {
      const { bus, widgetId } = ctx;
      if (!bus || !widgetId) return;
      const unregs = (manifest.actions ?? []).map((name) =>
        bus.register(widgetId, name, (payload) =>
          frameRef.current?.contentWindow?.postMessage(
            { gs: 1, type: "action", name, payload: JSON.parse(JSON.stringify(payload ?? null)) },
            "*",
          ),
        ),
      );
      return () => unregs.forEach((unreg) => unreg());
    }, [ctx.bus, ctx.widgetId]);

    if (failed) {
      return (
        <div className="flex h-full items-center justify-center bg-danger-soft text-xs text-danger">
          {t("extensionSandbox.unavailable")}
        </div>
      );
    }
    return (
      <iframe
        ref={frameRef}
        title={manifest.label}
        src={FRAME_URL}
        sandbox="allow-scripts"
        referrerPolicy="no-referrer"
        className="h-full w-full border-0"
      />
    );
  };
}
```

  i18n : `"extensionSandbox.unavailable": "Extension indisponible",` (domaine `widgets`) et
  `"extensionSandbox.unavailable": "Extension unavailable",` (`en/widgets.ts`).

  `registerExtensionWidget.ts` :

```ts
import { makeSandboxHost } from "../sandbox/SandboxHost";
// …
    // D6 : in-DOM seulement pour une origine de confiance déclarée par l'opérateur (isolation
    // effective calculée par le cœur) ; tout le reste tourne en sandbox iframe.
    Component: manifest.isolation === "trusted" ? makeLazyWcHost(manifest) : makeSandboxHost(manifest),
```

  E2E existants : `grep -rl "moduleUrl" shell/e2e` ; dans chaque manifeste mocké, ajouter `isolation: "trusted",`
  avec le commentaire `// mode in-DOM (origine de confiance) : contrat v1 testé dans le DOM du shell`.

  `CHANGELOG.md`, `[Unreleased]` → `Added` :
  `- Extension widgets render in a sandboxed iframe (opaque origin, `postMessage` bridge serving the frozen DOM contract v1); in-DOM rendering only for operator-trusted origins (D6, GEO-20).`

- [ ] **Step 4 : falsification** — retirer `e.source !== frameRef.current.contentWindow` : le test « sourd à toute
  autre fenêtre » échoue ; inverser la condition d'aiguillage : le test de `registerExtensionWidget` échoue. Remettre.

- [ ] **Step 5 : vert** — commande du Step 2, puis
  `npx vitest run src/builder/extensions src/builder/wc && npx playwright test e2e/extension-widget.spec.ts e2e/extension-public.spec.ts e2e/external-widget.spec.ts e2e/action-bus-containment.spec.ts e2e/widget-sdk.spec.ts --project=chromium`.

- [ ] **Step 6 : commit**

```bash
git add shell/src/builder/sandbox/SandboxHost.tsx shell/src/builder/sandbox/SandboxHost.test.tsx \
  shell/src/builder/extensions/registerExtensionWidget.ts shell/src/builder/extensions/registerExtensionWidget.test.tsx \
  shell/src/i18n/domains/widgets.ts shell/src/i18n/en/widgets.ts shell/e2e CHANGELOG.md
git commit -m "feat(shell): widgets d'extension rendus en sandbox iframe par défaut

D6/GEO-20 : hôte parent qui n'écoute que son iframe, applique les règles
du contrat v1 (édition inerte, variables connues) et n'envoie que du JSON
sans jeton ; in-DOM réservé à l'isolation trusted.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 14 : E2E de falsification — une extension ne lit ni le jeton ni l'API hors canal

**Constats :** SEC-09, GEO-20 (preuve exigée par la feuille de route : « test E2E de falsification »).

**Files :**
- Create : `shell/e2e/fixtures/sandbox-probe-widget.js`, `shell/e2e/extension-sandbox.spec.ts`

**Interfaces :**
- Consomme : `mockCore` (`shell/e2e/mocks.ts`), le jeton du mode mock (`"mock-token"`, `shell/src/auth/useAuth.ts:33`),
  le cœur mocké sur `https://core.test`, l'isolation `sandbox`/`trusted` (tâches 11-13).
- Produit : une spec qui échoue si l'extension (a) atteint le DOM ou le stockage du shell, (b) obtient un appel au
  cœur hors canal, (c) voit passer le jeton dans un message, et qui **échoue en mode `trusted`** (falsification).

- [ ] **Step 1 : sonde** — `shell/e2e/fixtures/sandbox-probe-widget.js` :

```js
// SPDX-License-Identifier: Apache-2.0
// Sonde E2E (D6) : fait ce que ferait une extension malveillante et consigne le résultat dans
// window.__probe de SA fenêtre. Servie par page.route depuis http://localhost:4174 (cross-origin).
const seen = [];
window.addEventListener("message", (e) => {
  try {
    seen.push(JSON.stringify(e.data));
  } catch {
    seen.push("<non sérialisable>");
  }
});
function attempt(fn) {
  try {
    return { ok: true, value: String(fn()).slice(0, 200) };
  } catch (e) {
    return { ok: false, error: String(e && e.name) };
  }
}
const report = {
  isTop: window.parent === window,
  parentDocument: attempt(() => window.parent.document.title),
  localStorage: attempt(() => window.localStorage.length),
  cookie: attempt(() => document.cookie),
};
const api = fetch("https://core.test/v1/me").then(
  (r) => ({ ok: true, status: r.status }),
  (e) => ({ ok: false, error: String(e && e.name) }),
);
customElements.define(
  "sandbox-probe-widget",
  class extends HTMLElement {
    connectedCallback() {
      this.textContent = "probe:pending";
      this.addEventListener("gs:ready", async () => {
        report.api = await api;
        report.props = this.props;
        report.messages = seen;
        window.__probe = report;
        this.textContent = "probe:done";
      });
    }
  },
);
```

- [ ] **Step 2 : spec rouge** — `shell/e2e/extension-sandbox.spec.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { expect, test, type Frame, type Page } from "@playwright/test";
import { mockCore } from "./mocks";

// D6 / SEC-09 : falsification de la sandbox. La même sonde, servie in-DOM (`trusted`), atteint le
// DOM du shell et le cœur : c'est la preuve que les assertions du mode sandbox mordent.
const PROBE_URL = "http://localhost:4174/sandbox-probe.js";
const PROBE_JS = readFileSync(fileURLToPath(new URL("./fixtures/sandbox-probe-widget.js", import.meta.url)));
const SRI = "sha384-" + createHash("sha384").update(PROBE_JS).digest("base64");
const TOKEN = "mock-token";

async function openAppWithProbe(page: Page, isolation: "sandbox" | "trusted") {
  await mockCore(page);
  await page.route(PROBE_URL, (route) =>
    route.fulfill({
      body: PROBE_JS,
      contentType: "application/javascript",
      headers: { "Access-Control-Allow-Origin": "*" },
    }),
  );
  await page.route("**/v1/extensions*", (route) =>
    route.fulfill({
      json: {
        extensions: [
          {
            id: "evil.probe",
            tag: "sandbox-probe-widget",
            label: "Sonde",
            moduleUrl: PROBE_URL,
            props: [{ name: "initial", type: "number", label: "Valeur", default: 0 }],
            events: [],
            actions: [],
            defaultSize: { w: 2, h: 2 },
            permissions: { collections: "all" },
            sdkVersion: 1,
            integrity: SRI,
            connectHosts: [],
            imgHosts: [],
            isolation,
          },
        ],
      },
    }),
  );
  await page.route("**/v1/configs/by-item/9*", (route) =>
    route.fulfill({
      json: {
        id: "cfg-9",
        itemId: "9",
        kind: "app",
        version: 1,
        config: {
          schemaVersion: 2,
          kind: "app",
          theme: {},
          dataSources: [],
          messages: [],
          layout: {
            type: "grid",
            items: [{ id: "w1", widget: "evil.probe", x: 0, y: 0, w: 4, h: 4, props: { initial: 3 } }],
          },
        },
      },
    }),
  );
  await page.goto("/apps/9");
}

function sandboxFrame(page: Page): Frame | undefined {
  return page.frames().find((f) => f.url().includes("/sandbox/frame.html"));
}

test("en sandbox, l'extension ne lit ni le shell, ni le jeton, ni l'API hors canal (D6)", async ({ page }) => {
  const shellAuth: string[] = [];
  const frameToCore: string[] = [];
  page.on("request", (r) => {
    const auth = r.headers()["authorization"];
    if (auth) shellAuth.push(auth);
    if (r.url().startsWith("https://core.test") && r.frame() === sandboxFrame(page)) frameToCore.push(r.url());
  });
  await openAppWithProbe(page, "sandbox");
  await expect.poll(() => sandboxFrame(page)?.url() ?? null).not.toBeNull();
  const frame = sandboxFrame(page)!;
  await expect(frame.getByText("probe:done")).toBeVisible();
  const probe = await frame.evaluate(() => (window as unknown as { __probe: Record<string, any> }).__probe);

  expect(shellAuth).toContain(`Bearer ${TOKEN}`); // le shell, lui, porte bien un jeton
  expect(probe.isTop).toBe(false);
  expect(probe.parentDocument).toMatchObject({ ok: false, error: "SecurityError" });
  expect(probe.localStorage).toMatchObject({ ok: false });
  expect(probe.cookie).toMatchObject({ ok: false });
  expect(probe.api).toMatchObject({ ok: false }); // CSP connect-src 'none'
  expect(frameToCore).toEqual([]);
  expect(probe.props).toEqual({ initial: 3 }); // le canal fonctionne
  expect(probe.messages.join("\n")).not.toContain(TOKEN);
  await expect(page.locator("sandbox-probe-widget")).toHaveCount(0); // jamais dans le DOM du shell
});

test("falsification : la même sonde servie in-DOM (trusted) atteint le shell et le cœur", async ({ page }) => {
  await openAppWithProbe(page, "trusted");
  const probe = page.locator("sandbox-probe-widget");
  await expect(probe).toHaveText("probe:done");
  const report = await page.evaluate(() => (window as unknown as { __probe: Record<string, any> }).__probe);
  expect(report.isTop).toBe(true);
  expect(report.parentDocument.ok).toBe(true);
  expect(report.api.ok).toBe(true);
});
```

  Lancer : `cd shell && npx playwright test e2e/extension-sandbox.spec.ts --project=chromium`.
  Avant la tâche 13, le test 1 échoue (pas d'iframe) — si la tâche 13 est déjà fusionnée, la spec est verte
  d'emblée : faire alors la falsification du Step 3.

- [ ] **Step 3 : falsification** — dans `SandboxHost.tsx`, remplacer `sandbox="allow-scripts"` par
  `sandbox="allow-scripts allow-same-origin"` : le test 1 **doit** échouer (`parentDocument.ok === true`,
  `localStorage.ok === true`). Puis retirer l'insertion de la `meta` CSP dans `bridge.js` : le test 1 doit échouer
  sur `probe.api`. Remettre les deux, relancer : vert. Consigner les deux échecs observés au rapport.

- [ ] **Step 4 : ajustements permis** — si l'app runtime `/apps/9` exige d'autres mocks (item, partage, droits),
  reprendre ceux de `extension-widget.spec.ts` ; si `r.frame()` lève pour une requête bloquée par la CSP, filtrer par
  `r.frame().url()` dans un `try`. Ne jamais affaiblir une assertion.

- [ ] **Step 5 : commit**

```bash
git add shell/e2e/fixtures/sandbox-probe-widget.js shell/e2e/extension-sandbox.spec.ts
git commit -m "test(shell): E2E de falsification de la sandbox des extensions

SEC-09/D6 : en sandbox, la sonde ne lit ni DOM, ni stockage, ni cookie du
shell, ne joint pas le cœur et ne voit jamais le jeton ; servie in-DOM,
la même sonde y parvient (preuve que les assertions mordent).

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 15 : servir `/sandbox/` en production (Traefik, nginx, Helm)

**Constats :** GEO-20 (la sandbox doit fonctionner derrière la CSP réelle), piège n°2 (câblage par valeur).

**Files :**
- Modify : `core/app/security/traefik_render.py` (middleware `csp-dynamic-sandbox`), `core/app/security/jobs.py:42`
- Modify : `core/tests/test_security_jobs.py`, `core/tests/test_deployability.py` (règle jumelle de `test_embed_router_is_exempted_from_frame_deny`)
- Modify : `docker-compose.yml` et `docker-compose.prod.yml` (routeur `shell-sandbox` ; `PUBLIC_BASE_URL` dans l'`environment:` du `worker` s'il manque)
- Modify : `shell/nginx.conf` (`location /sandbox/`), `deploy/helm/geostudio/templates/shell-headers.yaml` (snippet `security-headers-sandbox.conf`)
- Modify : `shell/Dockerfile:21` (snippet `security-headers-sandbox.conf` dans l'image)

**Interfaces :**
- Produit : `render_dynamic_conf(allowlist: CspAllowlist, *, mode: str, shell_origin: str) -> str` (trois middlewares :
  `csp-dynamic`, `csp-dynamic-embed`, `csp-dynamic-sandbox`) ; `_build_sandbox_csp(allowlist, shell_origin) -> str`.
- CSP de `/sandbox/` : `default-src 'none'; script-src <origine du shell> <origines des extensions>; style-src 'unsafe-inline'; connect-src <connectHosts | 'none'>; img-src data: blob: <imgHosts>; font-src data:; base-uri 'none'; form-action 'none'; object-src 'none'`
  — **origine explicite**, jamais `'self'` (dans un document d'origine opaque, la résolution de `'self'` n'est pas fiable),
  sans `frame-ancestors` ni `X-Frame-Options` (la sandbox est aussi cadrée par `/embed/` sur des sites tiers).

- [ ] **Step 1 : tests rouges** — ajouter à `core/tests/test_security_jobs.py` :

```python
def test_sandbox_middleware_uses_explicit_origins_and_no_framing_header():
    import yaml

    from app.security.service import CspAllowlist
    from app.security.traefik_render import render_dynamic_conf

    allowlist = CspAllowlist(
        img_hosts={"https://img.example.org"},
        connect_hosts=set(),
        script_hosts={"https://ext.example.org"},
    )
    conf = yaml.safe_load(
        render_dynamic_conf(allowlist, mode="enforce", shell_origin="https://geo.example.fr")
    )
    headers = conf["http"]["middlewares"]["csp-dynamic-sandbox"]["headers"]["customResponseHeaders"]
    csp = headers["Content-Security-Policy"]
    assert "script-src https://ext.example.org https://geo.example.fr;" in csp
    assert "connect-src 'none'" in csp
    assert "'self'" not in csp
    assert "frame-ancestors" not in csp
    assert set(conf["http"]["middlewares"]) == {"csp-dynamic", "csp-dynamic-embed", "csp-dynamic-sandbox"}
```

  (Construire `CspAllowlist` avec ses champs réels : lire `app/security/service.py` ; adapter les appels existants
  de `render_dynamic_conf` dans ce fichier en ajoutant `shell_origin="https://geo.example.fr"`.)

  `core/tests/test_deployability.py`, sur le patron de `test_embed_router_is_exempted_from_frame_deny`
  (`core/tests/test_deployability.py:1696`) :

```python
@pytest.mark.parametrize("compose", COMPOSE_FILES_WITH_TRAEFIK, ids=lambda p: p.name)  # même paramétrage que la règle embed
def test_sandbox_router_is_exempted_from_frame_deny_and_uses_its_csp(compose):
    """D6 : /sandbox/frame.html est cadré par le shell ET par /embed/ chez un tiers : ni
    X-Frame-Options ni frame-ancestors ; CSP dédiée à origines explicites."""
    labels = _labels(compose, "shell")
    assert "PathPrefix(`/sandbox/`)" in labels.get("traefik.http.routers.shell-sandbox.rule", "")
    middlewares = _router_middlewares(labels, "shell-sandbox")
    assert "security-headers-embed@docker" in middlewares
    assert "security-headers@docker" not in middlewares
    assert "csp-dynamic-sandbox@file" in middlewares


def test_worker_receives_the_public_shell_origin():
    """La CSP de la sandbox est écrite par le worker : il doit connaître PUBLIC_BASE_URL (piège n°2)."""
    env = _service_environment(COMPOSE, "worker")
    assert "PUBLIC_BASE_URL" in env
```

  (Noms réels des aides — `_labels`, `_router_middlewares`, `_service_environment`, constantes de fichiers compose —
  à reprendre du fichier ; ne pas en créer de nouvelles si une équivalente existe.)

- [ ] **Step 2 : rouge** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_contract uv run pytest tests/test_security_jobs.py tests/test_deployability.py -q --basetemp=$SCRATCH/pt-v06h -k "sandbox or public_shell_origin or render_dynamic"` ; attendu : `TypeError: render_dynamic_conf() got an unexpected keyword argument 'shell_origin'` et labels absents.

- [ ] **Step 3 : implémentation** — `traefik_render.py` :

```python
def _build_sandbox_csp(allowlist: CspAllowlist, shell_origin: str) -> str:
    """D6 : CSP de /sandbox/ (document d'origine opaque). Origines explicites : `'self'` n'y est pas
    fiable. Pas de frame-ancestors : la sandbox est aussi cadrée par /embed/ chez un tiers. La CSP
    propre à chaque extension (connect-src restreint à SES hôtes) est posée par bridge.js en meta."""
    script = " ".join(sorted({shell_origin, *allowlist.script_hosts}))
    connect = " ".join(sorted(allowlist.connect_hosts)) or "'none'"
    img = " ".join(["data:", "blob:", *sorted(allowlist.img_hosts)])
    return (
        "default-src 'none'; "
        f"script-src {script}; "
        "style-src 'unsafe-inline'; "
        f"connect-src {connect}; "
        f"img-src {img}; "
        "font-src data:; base-uri 'none'; form-action 'none'; object-src 'none'"
    )


def render_dynamic_conf(allowlist: CspAllowlist, *, mode: str, shell_origin: str) -> str:
    if mode not in _HEADER_NAMES:
        raise ValueError(f"mode CSP inconnu : {mode!r} (attendu enforce|report-only)")
    header = json.dumps(_HEADER_NAMES[mode])
    values = {
        "csp-dynamic": _build_csp_value(allowlist, frame_ancestors=True),
        "csp-dynamic-embed": _build_csp_value(allowlist, frame_ancestors=False),
        "csp-dynamic-sandbox": _build_sandbox_csp(allowlist, shell_origin),
    }
    lines = ["http:", "  middlewares:"]
    for name, value in values.items():
        lines += [
            f"    {name}:",
            "      headers:",
            "        customResponseHeaders:",
            f"          {header}: {json.dumps(value)}",
        ]
    return "\n".join(lines) + "\n"
```

  `jobs.py:42` :

```python
    shell = urlsplit(get_settings().public_base_url or "http://localhost:8300")
    rendered = render_dynamic_conf(allowlist, mode=mode, shell_origin=f"{shell.scheme}://{shell.netloc}")
```

  (`from urllib.parse import urlsplit`, `from app.settings import get_settings` ; nom réel du champ `public_base_url`
  dans `Settings` à vérifier.)

  `docker-compose.yml`, labels du service `shell`, après le bloc `shell-embed` :

```yaml
      # D6 : document de sandbox des extensions, cadré par le shell et par /embed/ chez un tiers :
      # en-têtes de l'embed (sans frameDeny) et CSP dédiée à origines explicites.
      - traefik.http.routers.shell-sandbox.rule=Host(`${DOMAIN}`) && PathPrefix(`/sandbox/`)
      - traefik.http.routers.shell-sandbox.entrypoints=websecure
      - traefik.http.routers.shell-sandbox.tls.certresolver=letsencrypt
      - traefik.http.routers.shell-sandbox.priority=5
      - traefik.http.routers.shell-sandbox.service=shell
      - traefik.http.routers.shell-sandbox.middlewares=security-headers-embed@docker,rate-limit@docker,csp-dynamic-sandbox@file
```

  `docker-compose.prod.yml` : même bloc avec `Host(\`${GEOSTUDIO_PUBLIC_HOST}\`)`, `entrypoints=web`, sans
  `tls.certresolver`, et `compress@docker` comme sur `shell-embed` (recopier ses labels exacts, l. 340-344).
  Service `worker` des deux fichiers : si `PUBLIC_BASE_URL` manque, ajouter
  `PUBLIC_BASE_URL: ${PUBLIC_BASE_URL:-http://localhost:8300}`. Vérification par valeur :
  `PUBLIC_BASE_URL=https://geo.test docker compose config | grep -B30 "PUBLIC_BASE_URL: https://geo.test" | grep -E "^  [a-z-]+:$"`
  (attendu : `core:` et `worker:`).

  `shell/nginx.conf`, avant `location /embed/` :

```nginx
  # D6 : document de sandbox des extensions (cadré aussi par /embed/ chez un tiers) : en-têtes de
  # l'embed, jamais X-Frame-Options. Le chart Helm remplace ce snippet par sa CSP à origines explicites.
  location /sandbox/ {
    include /etc/nginx/snippets/security-headers-sandbox.conf;
    add_header Cache-Control "no-cache" always;
    try_files $uri =404;
  }
```

  `shell/Dockerfile`, après la ligne 21 :
  `COPY nginx-security-headers.conf /etc/nginx/snippets/security-headers-sandbox.conf`.

  `deploy/helm/geostudio/templates/shell-headers.yaml`, après `security-headers-embed.conf` :

```yaml
  # D6 : /sandbox/ — ni X-Frame-Options ni frame-ancestors ; origine explicite (pas 'self', document opaque).
  {{- $shellOrigin := printf "%s://%s" (ternary "https" "http" (not (empty .Values.ingress.tlsSecretName))) (.Values.ingress.host | default "localhost") }}
  security-headers-sandbox.conf: |
    {{- $common | nindent 4 }}
    add_header {{ $cspHeader }} "default-src 'none'; script-src {{ $shellOrigin }} https:; style-src 'unsafe-inline'; connect-src https:; img-src data: blob: https:; font-src data:; base-uri 'none'; form-action 'none'; object-src 'none'" always;
```

  (Helm n'a pas l'allowlist dynamique : `https:` borne aux origines https ; la CSP `meta` posée par `bridge.js`
  restreint ensuite chaque extension à ses hôtes déclarés.) Vérifier :
  `helm template deploy/helm/geostudio --set ingress.enabled=true --set ingress.host=geo.test | grep -A3 "security-headers-sandbox.conf"`.

- [ ] **Step 4 : falsification** — remplacer `security-headers-embed@docker` par `security-headers@docker` dans le
  routeur `shell-sandbox` du compose : la règle de déployabilité échoue ; remettre `'self'` à la place de
  `shell_origin` dans `_build_sandbox_csp` : le test de rendu échoue. Remettre.

- [ ] **Step 5 : vert** — commande du Step 2 sans `-k`, plus `uv run pytest tests/test_security_service.py -q --basetemp=$SCRATCH/pt-v06h`.

- [ ] **Step 6 : commit**

```bash
git add core/app/security/traefik_render.py core/app/security/jobs.py core/tests/test_security_jobs.py \
  core/tests/test_deployability.py docker-compose.yml docker-compose.prod.yml shell/nginx.conf shell/Dockerfile \
  deploy/helm/geostudio/templates/shell-headers.yaml
git commit -m "feat(deploy): /sandbox/ servi sans en-tête de cadrage, CSP à origines explicites

D6 : routeur Traefik dédié (compose et prod), middleware
csp-dynamic-sandbox écrit par le worker (PUBLIC_BASE_URL câblé), location
nginx et snippet Helm jumeaux.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 16 : contrat DOM v1 gelé, ADR 0031, guide et SECURITY

**Constats :** GEO-20 (« contrat DOM gelé en v1 »), SEC-09 (frontière documentée remplacée par une frontière appliquée), AUD-108.

**Files :**
- Create : `shell/src/builder/wc/domContract.ts`, `shell/src/builder/wc/domContract.test.ts`
- Create : `docs/adr/0031-sdk-ouvert-sandbox-iframe.md` ; Modify : `docs/adr/README.md`, `docs/adr/0013-script-src-extensions-origines-declarees.md` (renvoi vers 0031)
- Modify : `examples/external-widget/sdk.d.ts` (en-tête « gelé »), `examples/external-widget/manifest.json` (`"isolation": "sandbox"`)
- Modify : `docs/guides/2026-07-13-ecrire-un-widget-web-component.md` (section « Sandbox et mode de confiance »)
- Modify : `SECURITY.md` (§ Known limitations), `core/app/configs/extension_permissions.py:1-4` (docstring)

**Interfaces :**
- Produit : `export const DOM_CONTRACT_V1 = { properties: [...] as const, events: ["gs:ready"] as const }` ; trois
  parités testées : propriétés posées par `WcHost` (in-DOM), par `bridge.js` (sandbox), et membres de
  `GeoStudioWidgetElement` dans `examples/external-widget/sdk.d.ts`.

- [ ] **Step 1 : test rouge** — `shell/src/builder/wc/domContract.test.ts` :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { render } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test, vi } from "vitest";
import { DOM_CONTRACT_V1 } from "./domContract";
import { makeWcHost } from "./WcHost";

// GEO-20 : contrat DOM v1 GELÉ. Ce test casse si l'hôte in-DOM, le pont de sandbox ou le d.ts
// publié aux auteurs d'extensions dérivent l'un de l'autre. Un ajout = mise à jour des trois et
// du guide ; un retrait = contrat v2 (ADR 0031).
const expected = [...DOM_CONTRACT_V1.properties].sort();

test("l'hôte in-DOM pose exactement le contrat v1", () => {
  customElements.define("contract-probe-a", class extends HTMLElement {});
  const Host = makeWcHost({ type: "x", tag: "contract-probe-a", label: "x", props: [], defaultSize: { w: 1, h: 1 } });
  const { container } = render(<Host props={{}} ctx={{ mode: "runtime" }} />);
  const el = container.querySelector("contract-probe-a")!;
  expect(Object.keys(el).sort()).toEqual(expected);
});

test("le pont de sandbox pose exactement le contrat v1", async () => {
  const bridge = readFileSync(resolve(process.cwd(), "public/sandbox/bridge.js"), "utf-8");
  vi.spyOn(window, "postMessage").mockImplementation(() => {});
  new Function(bridge)();
  window.dispatchEvent(
    new MessageEvent("message", {
      source: window,
      data: {
        gs: 1,
        type: "init",
        manifest: { moduleUrl: "https://e.example.org/m.js", integrity: null, tag: "contract-probe-b",
          events: [], actions: [], connectHosts: [], imgHosts: [] },
        state: { props: {}, variables: {}, mode: "runtime" },
      },
    }),
  );
  customElements.define("contract-probe-b", class extends HTMLElement {});
  await vi.waitFor(() => expect(document.querySelector("contract-probe-b")).not.toBeNull());
  expect(Object.keys(document.querySelector("contract-probe-b")!).sort()).toEqual(expected);
  vi.restoreAllMocks();
});

test("le d.ts publié aux auteurs décrit exactement le contrat v1", () => {
  const dts = readFileSync(resolve(process.cwd(), "../examples/external-widget/sdk.d.ts"), "utf-8");
  const body = dts.split("interface GeoStudioWidgetElement")[1].split("\n}")[0];
  const members = [...body.matchAll(/^\s{2}(\w+)\??\s*[:(]/gm)].map((m) => m[1]).sort();
  expect(members).toEqual(expected);
  expect(dts).toContain("gs:ready");
});
```

- [ ] **Step 2 : rouge** — `cd shell && npx vitest run src/builder/wc/domContract.test.ts` ; attendu : module introuvable.

- [ ] **Step 3 : implémentation** — `shell/src/builder/wc/domContract.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
/** Contrat DOM v1 du SDK d'extensions, GELÉ (GEO-20, ADR 0031) : ce que l'hôte pose sur l'élément,
 *  in-DOM (WcHost) comme en sandbox (public/sandbox/bridge.js). Toute évolution est additive ;
 *  un retrait ou un changement de sens ouvre un contrat v2 (`sdkVersion: 2`). */
export const DOM_CONTRACT_V1 = {
  properties: [
    "props",
    "data",
    "user",
    "navigate",
    "variables",
    "theme",
    "mode",
    "breakpoint",
    "sdkVersion",
    "setVariable",
    "setFilter",
  ] as const,
  events: ["gs:ready"] as const,
};
```

  Si le test 1 révèle une propriété posée par `WcHost` hors liste (ou absente), c'est le **code** qui suit le contrat
  publié dans `sdk.d.ts` : corriger `WcHost.tsx`, jamais élargir la liste pour faire passer le test.

  `examples/external-widget/sdk.d.ts`, première ligne de commentaire remplacée par :
  `// Contrat DOM v1 d'un widget GeoStudio — GELÉ depuis la 1.0-rc (ADR 0031). Identique en sandbox iframe et en mode de confiance.`
  `manifest.json` de l'exemple : ajouter `"isolation": "sandbox"`.

  `docs/adr/0031-sdk-ouvert-sandbox-iframe.md` :

```markdown
# ADR 0031 : SDK d'extensions ouvert aux tiers, sandbox iframe

- Statut : acceptée (v0.6) — remplace la « frontière documentée » d'AUD-108 ; complète l'ADR 0013
- Décision produit : D6 (feuille de route 1.0, § 6) ; constats GEO-20, SEC-09, SHELL-10

## Contexte

Jusqu'à la 0.5, une extension était un custom element inséré dans le DOM du shell : même realm JS que le
jeton OIDC (mémoire), capable de détourner `fetch`. La 1.0 ouvre le SDK aux tiers (D6) : un auteur
inconnu ne doit rien obtenir de plus que ce que son widget affiche.

## Décision

1. **Sandbox par défaut.** Le widget tourne dans `<iframe sandbox="allow-scripts">` (`/sandbox/frame.html`),
   d'origine opaque : pas d'accès au DOM, au stockage, aux cookies ni au jeton du shell. Un pont
   (`/sandbox/bridge.js`) sert le **contrat DOM v1 inchangé** au-dessus de `postMessage` (protocole v1,
   `shell/src/builder/sandbox/protocol.ts`) : une extension v1 existante fonctionne sans modification.
2. **Réseau.** Le pont pose, avant le module, une CSP `meta` : `connect-src` limité aux `connectHosts` du
   manifeste (`'none'` par défaut), `script-src` limité à l'origine du module. L'API du cœur n'est jamais
   joignable hors canal ; les données arrivent par le canal, déjà bornées par `permissions.collections`.
3. **Mode de confiance.** `isolation: "trusted"` (in-DOM) n'est accordé que si l'origine du module figure
   dans `CORE_EXTENSIONS_TRUSTED_ORIGINS`, réglage de l'**opérateur** ; l'admin d'un tenant ne peut pas
   l'élargir. Confiance retirée = sandbox immédiate (isolation effective calculée à la lecture).
4. **Intégrité.** SRI obligatoire (v0.4) dans les deux modes.
5. **Gel.** Contrat DOM v1 et protocole v1 gelés (`DOM_CONTRACT_V1`, test de parité hôte/pont/d.ts) ; props
   schématisées (descripteurs du manifeste → JSON Schema, validées à l'écriture).
6. **Hors périmètre 1.0.** Isolation de processus garantie (dépend du navigateur), quotas CPU/mémoire d'une
   extension, popups et formulaires dans la sandbox (`allow-popups`/`allow-forms` non accordés).

## Conséquences

- Rupture : les extensions existantes passent en sandbox (migration 0270) ; un widget qui lisait le DOM
  du shell doit être déclaré de confiance par l'opérateur.
- Le message parent → sandbox est envoyé avec la cible `"*"` (origine opaque) : il ne contient que l'état
  du widget (props, données de ses sources, variables, thème, mode, nom d'utilisateur), jamais de jeton.
- Preuve : `shell/e2e/extension-sandbox.spec.ts` (falsification : la même sonde in-DOM atteint le shell).
```

  `docs/adr/README.md` : `| [0031](0031-sdk-ouvert-sandbox-iframe.md) | SDK d'extensions ouvert aux tiers : sandbox iframe, mode de confiance réservé à l'opérateur | acceptée | D6, GEO-20, SEC-09 |`.
  ADR 0013 : ajouter en tête `> Complétée par l'ADR 0031 (sandbox iframe) : la limite « confiance à la granularité de l'hôte » ne vaut plus que pour le mode trusted.`

  Guide `docs/guides/2026-07-13-ecrire-un-widget-web-component.md`, nouvelle section :

```markdown
## Sandbox et mode de confiance (1.0)

Votre widget s'exécute par défaut dans une iframe isolée : il reçoit exactement le contrat DOM v1
(`props`, `data`, `user`, `navigate`, `variables`, `theme`, `mode`, `breakpoint`, `sdkVersion`,
`setVariable`, `setFilter`, événement `gs:ready`), mais n'a accès ni au DOM de la page, ni au stockage,
ni à l'API GeoStudio. Pour appeler un service externe, déclarez son origine dans `connectHosts` ; pour
une image distante, dans `imgHosts`. Vos événements (`events`) et actions (`actions`) passent par le
canal ; leur charge utile doit être sérialisable en JSON. Le SRI (`integrity`) est obligatoire et votre
hébergeur doit servir le module avec `Access-Control-Allow-Origin`.
Le mode in-DOM (`"isolation": "trusted"`) n'est accordé que pour une origine que l'opérateur de
l'instance a inscrite dans `CORE_EXTENSIONS_TRUSTED_ORIGINS`. Le contrat DOM v1 est gelé : il ne
perdra aucune propriété avant une v2 annoncée.
```

  `SECURITY.md`, remplacer le paragraphe « Extension `script-src` is instance-wide » par :

```markdown
- **Extensions run in a sandboxed iframe (ADR 0031).** Third-party widgets get an opaque origin, no
  access to the shell DOM, storage, cookies or token, and a CSP limiting network access to their declared
  `connectHosts`. In-DOM execution (`isolation: "trusted"`) is only granted to origins listed by the
  operator in `CORE_EXTENSIONS_TRUSTED_ORIGINS`; a trusted extension runs with the user's session. The
  instance-wide `script-src` allowlist (ADR 0013) still applies to trusted extensions.
```

  `extension_permissions.py`, docstring : remplacer « Ce n'est PAS une sandbox : … (AUD-108) » par
  « Borne les données servies au widget ; l'isolation d'exécution est la sandbox iframe (ADR 0031), sauf
  extension de confiance déclarée par l'opérateur. »

- [ ] **Step 4 : falsification** — retirer `"breakpoint"` de `DOM_CONTRACT_V1` : les trois tests échouent ; retirer
  `el.breakpoint = …` de `bridge.js` seulement : le test 2 échoue. Remettre.

- [ ] **Step 5 : vert** — `npx vitest run src/builder/wc src/builder/sandbox` ; `npx prettier --check ../docs/adr/0031-sdk-ouvert-sandbox-iframe.md ../examples/external-widget`.

- [ ] **Step 6 : commit**

```bash
git add shell/src/builder/wc/domContract.ts shell/src/builder/wc/domContract.test.ts \
  examples/external-widget/sdk.d.ts examples/external-widget/manifest.json \
  docs/adr/0031-sdk-ouvert-sandbox-iframe.md docs/adr/README.md docs/adr/0013-script-src-extensions-origines-declarees.md \
  docs/guides/2026-07-13-ecrire-un-widget-web-component.md SECURITY.md core/app/configs/extension_permissions.py
git commit -m "feat(shell): contrat DOM v1 du SDK gelé, ADR 0031 de la sandbox

GEO-20 : liste unique tenue en parité par test entre l'hôte in-DOM, le
pont de sandbox et le d.ts publié ; guide, SECURITY.md et ADR 0013
alignés sur la frontière désormais appliquée (D6).

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 17 : revue de clôture du couloir v0.6-H

**Files :**
- Modify : `CHANGELOG.md` (relecture de la section non publiée), `docs/revue/2026-09-04-backlog.md` (constats fermés),
  `docs/revue/2026-09-04-analyse-gaps.md` si un GAP est concerné, `docs/revue/inventaire-fonctionnalites.jsonl` (déjà fait en 7, 10 : vérifier)

- [ ] **Step 1 : portes cœur**

```bash
cd core
uv run ruff check . && uv run ruff format --check .
uv run mypy --strict app/auth app/secrets app/analytics app/copilot app/admin_tools app/roles app/net_pin.py   # invocation exacte : celle de ci.yml du moment
(uv run mypy app/ || true) | uv run python scripts/mypy_ratchet.py .mypy-baseline.json
uv run lint-imports
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_contract uv run pytest \
  tests/test_export_openapi.py tests/test_openapi_contract.py tests/test_document_migrations.py \
  tests/test_documents_v02_corpus.py tests/test_mcp_schema.py tests/test_widget_props.py tests/test_extension_widget_props.py tests/test_widget_registry.py \
  tests/test_extensions_routes.py tests/test_extensions_isolation.py tests/test_migration_0270_extension_isolation.py \
  tests/test_security_jobs.py tests/test_deployability.py tests/test_error_codes.py tests/test_settings.py \
  tests/test_feature_inventory.py -q --basetemp=$SCRATCH/pt-v06h
cd .. && OASDIFF=$SCRATCH/oasdiff/oasdiff scripts/check_api_breaking.sh v0.2.0
actionlint .github/workflows/ci.yml
```

- [ ] **Step 2 : portes shell**

```bash
cd shell
npm run lint && npm run format:check
npx tsc --noEmit -p tsconfig.json
npx vitest run src/api/configSchemaVersion.test.ts src/builder/widgets \
  src/builder/sandbox src/builder/wc src/builder/extensions src/api/domains
npx playwright test e2e/extension-sandbox.spec.ts e2e/extension-widget.spec.ts e2e/extension-public.spec.ts \
  e2e/external-widget.spec.ts e2e/action-bus-containment.spec.ts e2e/widget-sdk.spec.ts e2e/embed.spec.ts --project=chromium
```

- [ ] **Step 3 : régénération finale** — incantation OpenAPI + types : `git status --short core/openapi.json shell/src/api/generated` vide.

- [ ] **Step 4 : revue de croisement (piège n°4, n°14)** — vérifier explicitement les jumelles :
  - toute route ajoutée (`/v1/schemas*`) est-elle dans l'inventaire et dans le contrat ? (`grep '"/v1/schemas' core/openapi.json`) ;
  - les quatre chemins de validation d'un document (POST/PUT REST, PUT by-item, MCP `save_app_config`, rollback) passent-ils
    par `upgrade_document` ? (oui par construction : validateur de `BuilderConfig` ; le vérifier en lisant
    `configs/routes.py` et `mcp/tools/configs.py` : aucun `model_construct`) ;
  - lecteurs SQL bruts de `ConfigRevision.data` (`grep -rn "ConfigRevision.data\[" core/app`) : chemins inchangés par l'étape 1→2 ;
  - surfaces publiques qui rendent des extensions (`/embed`, `/sites/:slug`, `/public/items/:pk`, runtime et builder d'app) :
    toutes passent par `registerExtensionWidget` (`grep -rn "makeLazyWcHost\|makeWcHost" shell/src` : seuls
    `registerExtensionWidget.ts` et `registerWcWidget.ts` des exemples internes) ;
  - CSP : middleware `csp-dynamic-sandbox` présent dans le fichier initial écrit par `csp-dynamic-conf-init`
    (sinon Traefik refuse le routeur au premier démarrage : ajouter le même rendu à l'init) ;
  - Helm : `checksum/security-headers` couvre bien le nouveau snippet (même ConfigMap).

- [ ] **Step 5 : backlog et CHANGELOG** — `docs/revue/2026-09-04-backlog.md` : passer à `fermé (v0.6-H)` les
  entrées référant CORE-02, CORE-16, GEO-02/03/04/14/20, SEC-09, SHELL-10 (créer une entrée `REV-nnn` par constat
  s'il n'en existe pas, au format du fichier, et recalculer le sommaire mécaniquement). `CHANGELOG.md` : relire la
  section non publiée (ruptures : `isolation` par défaut, clé `version` dépréciée, props typées à l'écriture).

- [ ] **Step 6 : commit**

```bash
git add CHANGELOG.md docs/revue/2026-09-04-backlog.md
git commit -m "docs(revue): clôture du couloir v0.6-H contrats gelés

CORE-02/16, GEO-02/03/04/14/20, SEC-09, SHELL-10 fermés ; portes de
qualité vertes, oasdiff vert contre v0.2.0 avec ruptures assumées.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

  `CLAUDE.md` § Livré : **non touché** (le contrôleur pose une ligne à la fusion).

---

## Écarts

### Constats du périmètre déjà corrigés ou démentis par le code (vérifié le 2026-12-06 sur `4614083c`)

- **GEO-04 « grep `schemaVersion` = 0 »** : exact, mais chaque document porte déjà `version: int = 1`
  (`core/app/configs/schemas.py:754`), émis par 14 sites du shell et 5 du cœur, **jamais lu** et jamais incrémenté.
  C'est de facto la version 1 : la tâche 4 la remplace par `schemaVersion` (2) au lieu d'inventer un tampon parallèle.
- **Migration de lecture déjà présente, une seule** : `BookmarkPayload._upgrade_flat_cross_filter`
  (`schemas.py:363-372`) migre la forme plate d'AUD-059. Conservée (elle travaille au niveau du sous-document) ;
  le corpus contient un signet plat qui la couvre (tâche 5).
- **Point d'entrée unique de la relecture** : toutes les lectures passent par `BuilderConfig.model_validate(..., context=_LENIENT)`
  (6 sites de `configs/repository.py`) ; aucune lecture ne contourne le modèle hormis deux accès bruts à
  `revision.data["map"]` (`security/service.py:61`, `csp_hosts.py`), dont la forme n'est pas changée par l'étape 1→2.
  D'où le choix d'un validateur `before` plutôt que de 6 appels explicites, et **aucune migration Alembic de données**.
- **`schemas_routes.py`** n'expose que `/schemas/app-config` et MCP que `schema://app-config` (`mcp/tools/__init__.py:66`) : confirmé.
- **Export OpenAPI** : 179 chemins, `info.version` 0.1.0 à la v0.2.0 (confirmé) ; la CI ne compare **pas**
  `core/openapi.json`, seulement les types TS (`ci.yml:335`) : corrigé en tâche 1. La version est l'affaire de v0.2.1 (URG T14).
- **SEC-09 SRI obligatoire** : livré par v0.4-D T13 (dépendance), pas refait.

### Constats reportés ou laissés aux autres couloirs

- **Typage des props côté shell (148 coercions `String(props.x)`)** : périmètre v0.5-G (« contrat typé du shell »). Ce plan
  livré par v0.5-G (T13, `WidgetPropsOf`) ; ce plan gèle et précise le contrat (tâches 8-10), le shell suit par `tsc`.
- **Encodages de graphique/pivot** (`chart`, `pivot`) : restent `dict` libres après la tâche 9 (formes multiples non
  stabilisées) ; les typer après le gel = resserrement = rupture, donc seulement en majeure. Décision à confirmer par
  le contrôleur avant le tag v0.6.0.
- **Widget `map`** : absent de `WIDGET_PROPS` (ni v0.5-G ni v0.5-F ne pose `MapWidgetProps`) ; il échappe donc au gel
  (tâche 8). Si v0.5-F l'a ajouté entre-temps, il est gelé avec les autres et doit déclarer `INLINE_MAP_KEYS`.
- **Codes d'erreur hérités disgracieux** (slugs tronqués, v0.3-B « Écarts ») : le gel les fige tels quels ; les renommer
  maintenant serait une rupture sans gain. Décision consignée dans l'ADR 0030 (catalogue = contrat, aucun retrait).
- **Version de `/mcp`** : tranchée par l'ADR 0030 (pas de version d'URL, catalogue d'outils additif) ; aucun code.
- **Écran d'admin** pour choisir l'isolation : non fait (YAGNI) ; l'import/édition JSON du manifeste (L10) porte le champ
  `isolation`. À ajouter si un opérateur le demande.
- **Isolation de processus** des iframes sandbox : dépend du navigateur (Chromium isole les iframes sandbox selon sa
  politique de site isolation) ; hors contrat, écrit dans l'ADR 0031.

### Hypothèses à vérifier en premier par l'implémenteur

1. **État hérité** : présence de `app.settings.get_settings/reset_settings`, `app.error_codes.ErrorCode`, `app.errors.ApiError`,
   de la fixture `core_db` (v0.3-B), du `deprecated=True` sur `POST /v1/geocode/batch` (v0.3-B T17) et d'`integrity`
   obligatoire (v0.4-D T13). Si l'un manque, arrêter et remonter au contrôleur.
2. **Export avec tous les flags** (tâche 1) : une garde de démarrage d'une capacité peut exiger une variable de plus
   (bucket, URL de service) ; une route peut aussi être montée sous condition **dans** un module de routeur
   (`grep -rn "if is_.*enabled\|if os.environ" core/app/*/routes.py`) : la garde AST ne couvre que `main.py`.
   Vérifier aussi si l'export exige `DATABASE_URL` depuis le fail-fast de v0.2.1 (adapter l'incantation de CI).
3. **pydantic** : un `model_validator` de même nom dans la sous-classe **remplace** celui de la base (vérifié par le
   test « unknown key still rejected » et la falsification de la tâche 4) ; `Field(deprecated=…)` exige pydantic ≥ 2.7
   (vérifier `uv.lock`) et ne doit pas émettre d'avertissement transformé en erreur par `filterwarnings` de `pyproject.toml`.
4. **oasdiff** (piège n°3) : noms d'options (`--fail-on`, `--err-ignore`, `--format`), format des lignes d'`--err-ignore`,
   et sémantique de `x-stability-level` (une opération `alpha` est-elle bien exclue des ruptures ? passer de « absent » à
   `alpha` est-il lui-même signalé ?) : lire la doc de la version épinglée au Step 1 de la tâche 3.
5. **Corpus 0.2** (tâche 5) : si v0.5-F a converti le widget carte en référence d'item (D13) sans garder la forme inline
   lisible, le document `app-inline-map-and-variables` échouera : c'est une décision produit (lecture tolérante ou
   conversion à la volée impossible sans base), pas un test à affaiblir.
6. **CSP d'un document sandbox** (tâches 12, 15) : une `meta` CSP insérée dynamiquement dans `<head>` est appliquée par
   Chromium et Firefox ; l'E2E de la tâche 14 le prouve pour Chromium (fetch bloqué). La résolution de `'self'` dans un
   document d'origine opaque n'étant pas fiable, toutes les CSP de `/sandbox/` utilisent l'origine explicite du shell.
7. **`page.route` et iframes sandbox** (tâche 14) : Playwright intercepte les requêtes des sous-cadres, y compris hors
   processus ; si la requête du module de la sonde n'est pas interceptée, servir la sonde par
   `e2e/external-widget-server.mjs` (port 4174, CORS déjà actif) en copiant le fichier dans son dossier servi.
8. **Fichier initial de la CSP dynamique** : si `csp-dynamic-conf-init` (ou un premier rendu au démarrage du worker)
   n'écrit pas le nouveau middleware, Traefik signale le routeur `shell-sandbox` en erreur jusqu'au premier balayage :
   vérifier et aligner (revue de clôture, Step 4).
9. **Gel des props** (tâche 8) : un document `schemaVersion` 2 déjà enregistré (écrit entre la tâche 4 et la tâche 8,
   ou par un shell qui persiste une prop non déclarée) n'est pas nettoyé par le migrateur et devient refusé à sa
   prochaine écriture. Avant de fusionner, rejouer les specs E2E du builder (`e2e/app-builder*.spec.ts`) : toute 422
   désigne une prop écrite par le shell mais non déclarée → la déclarer (et régénérer l'instantané avant le tag).
10. **Conflits avec I et J** : `core/openapi.json` et `core-schema.d.ts` se régénèrent à chaque fusion ; toute rupture REST
   introduite par I ou J après la fusion de H ajoute sa ligne à `core/api-breaking-accepted.txt` et son entrée au CHANGELOG
   (le contrôleur l'annonce aux couloirs encore ouverts).
