# Registre local d'extensions et signature des manifestes — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** livrer, éteints par défaut, le registre local de paquets d'extension (module JS hébergé par l'instance sur une origine dédiée) et la signature Ed25519 des manifestes (ADR 0047 acceptée).

**Architecture:** un module de signature pur (`app/extensions/signing.py`) et un service d'enregistrement partagé (`app/extensions/service.py`) dans la couche basse `app.extensions` ; un nouveau paquet de couche haute `app.extension_registry` (au même niveau que `app.mapicons`, car il dépend du client S3 d'`app.ingestion` et des quotas) porte le téléversement, la lecture anonyme des modules et l'état du registre. Le statut « signé » est recalculé à la lecture contre les clés déclarées par l'opérateur ; sous `require`, une seule expression SQL (`signing.active_clause()`) retire les extensions non signées des quatre lecteurs de l'état actif.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, `cryptography` (Ed25519, déjà en production), boto3 (S3/MinIO), React + TanStack Query + Vitest + MSW, Playwright.

**Spec :** `docs/superpowers/specs/2026-12-24-sp-registre-extensions-design.md`. **ADR :** `docs/adr/0047-registre-local-et-signature-des-extensions.md`.

## Global Constraints

- Tout est éteint par défaut : `CORE_EXTENSIONS_REGISTRY_ORIGIN` vide (routes du registre en 404), `CORE_EXTENSIONS_PUBLISHER_KEYS` vide, `CORE_EXTENSIONS_SIGNATURE_POLICY=warn`, `S3_EXTENSIONS_BUCKET=geostudio-extensions`.
- Contenu signé : `b"geostudio-extension-manifest-v1\n"` + `json.dumps(state, sort_keys=True, separators=(",", ":"), ensure_ascii=False)` UTF-8, `state` = `id, tag, label, props, events, actions, defaultSize, permissions, sdkVersion, integrity, connectHosts, imgHosts, capabilities` lus sur la ligne normalisée ; jamais `moduleUrl`, `isolation`, `enabled`, `composable`.
- Identifiant de clé : `f"{nom}/{sha256(clé publique brute).hexdigest()[:16]}"`.
- Plafonds : module ≤ `2 * 1024 * 1024` octets, manifeste ≤ `64 * 1024` caractères, signature ≤ 100 caractères (`^[A-Za-z0-9+/]+={0,2}$`).
- Clé S3 : `{tenant_id}/{sha384 hex}.js` ; URL : `{CORE_EXTENSIONS_REGISTRY_ORIGIN}/v1/extensions/modules/{sha384 hex}.js`.
- Six codes d'erreur nouveaux, exactement : `extension_registry_disabled`, `extension_module_too_large`, `extension_module_invalid`, `extension_signature_invalid`, `extension_signature_required`, `extension_registry_url_reserved`.
- Autorisation des routes d'admin : `Depends(RequirePrivilege(Privilege.ADMIN_EXTENSIONS_MANAGE.value))` (pas `can()` : une extension n'est pas un item). `GET /v1/extensions/modules/{name}` est anonyme.
- Toutes les routes nouvelles sont sous `/v1/extensions` et montées par `experimental()` (préversion, ADR 0030).
- Dépôt : commits conventionnels en français, sujet en minuscules, un sujet par commit, trailer de l'attribution fournie par le contrôleur ; docs et messages utilisateur en français, identifiants en anglais ; jamais `--no-verify`.
- `$SCRATCH` désigne le répertoire scratchpad de la session (jamais `/tmp`).
- Tests cœur : `CORE_TEST_DATABASE_URL` doit pointer une base postgis réelle **dédiée** (sinon les tests postgis skippent en silence). Suites lourdes (pytest complet, vitest complet, Playwright) via `scripts/dev/gs-heavy -- <cmd>` sur la machine partagée ; pytest avec `--basetemp=<scratchpad>/bt-<voie>`.
- Le conteneur postgis de test n'est pas suivi par Alembic : après la Task 1, exécuter le `ALTER TABLE` de la Task 1 Step 5 sur la base de test si la table `extensions` y existe déjà.
- Migration : prendre le numéro suivant le dernier fichier de `core/alembic/versions/` **au moment de l'exécution** (`0334` à la rédaction, après `0333_users_disabled_source_check.py`) ; renuméroter fichier, `revision`, `down_revision` et tests si une autre branche a pris `0334`.
- Toute route ou modèle modifié : régénérer l'OpenAPI et les types TS (piège n°1) ; tout code d'erreur ajouté : `core/tests/fixtures/error_codes.txt` **et** `CHANGELOG.md` ; toute route ajoutée : `docs/revue/inventaire-fonctionnalites.jsonl` (porte `core/tests/test_feature_inventory.py`) et fixtures de privilèges / opérations anonymes.
- Shell : `h-control` (jamais `h-9`), pas de couleur brute, pas de `style={{}}` littéral, `Button` du kit pour une action autonome.

### Commandes de référence

```bash
# tests ciblés du cœur (depuis core/)
cd core && uv run pytest tests/<fichier>.py -q -p no:cacheprovider \
  --basetemp=$SCRATCH/bt-registre

# OpenAPI + types TS (depuis la racine)
cd core && PYTHONPATH=. \
  CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" \
  uv run python scripts/export_openapi.py openapi.json
cd ../shell && npm run gen:api-types

# portes
cd core && uv run ruff check . && uv run ruff format --check . && uv run lint-imports
cd shell && npm run lint && npm run format:check && npx tsc --noEmit
```

---

## Carte des fichiers

| Fichier | Rôle | Tâche |
|---|---|---|
| `core/alembic/versions/0334_extension_registry_signature.py` | 3 colonnes nullables | 1 |
| `core/app/extensions/models.py` | colonnes `publisher_key_id`, `signature`, `module_object_key` | 1 |
| `core/tests/test_migration_0334_extension_registry.py` | migration base non vide, deux sens | 1 |
| `core/app/settings.py` | 4 réglages + validateurs | 2 |
| `core/app/extensions/signing.py` | canonisation, signer/vérifier, clés, politique, `active_clause` | 2 |
| `core/tests/test_extensions_signing.py` | unitaires réglages + signature | 2 |
| `core/app/extensions/service.py` | `register`, `extension_json`, gardes, signature, politique | 3 |
| `core/app/extensions/schemas.py` | champ `signature` | 3 |
| `core/app/extensions/routes.py` | POST/PATCH délèguent au service | 3, 4 |
| `core/app/extensions/repository.py` | kwargs nouveaux, `extension_by_module_key`, `publisher_names`, `active_clause` | 3, 5, 6 |
| `core/app/error_codes.py`, `core/tests/fixtures/error_codes.txt`, `CHANGELOG.md` | 6 codes | 3 |
| `core/tests/test_extensions_signature.py` | routes : signature par URL, PATCH, gating | 3, 4, 5 |
| `core/app/configs/widget_registry.py`, `core/app/security/service.py`, `core/app/mcp/tools/ui.py` | lecteurs de l'état actif, `publisher` des montages | 5 |
| `core/tests/test_mcp_tools_compose_ui.py` | montages avec `publisher` | 5 |
| `core/app/extension_registry/__init__.py`, `core/app/extension_registry/routes.py` | paquet, lecture de module, état | 6, 7 |
| `core/app/bootstrap/wiring.py`, `core/pyproject.toml` | montage, couches | 6 |
| `core/tests/test_extension_registry_routes.py` | routes du registre | 6, 7 |
| `core/tests/fixtures/route_privileges.txt`, `core/tests/fixtures/anonymous_operations.txt`, `docs/revue/inventaire-fonctionnalites.jsonl` | contrats | 6, 7 |
| `core/app/compliance/orphans.py`, `core/tests/test_compliance_orphans.py` | balayage du bucket | 8 |
| `docker-compose.yml`, `docker-compose.prod.yml`, `.env.example`, `deploy/backup/buckets.sh`, `scripts/audit/stack-reset.sh`, `deploy/helm/geostudio/values.yaml`, `deploy/helm/geostudio/templates/ingress.yaml`, `core/tests/test_helm_chart.py` | déploiement | 8 |
| `core/scripts/sign_extension_package.py`, `core/tests/test_sign_extension_package.py` | outil d'éditeur + test croisé | 9 |
| `shell/src/api/types/identity.ts`, `shell/src/api/types/itemClient.ts`, `shell/src/api/partialItemClient.ts`, `shell/src/api/itemClient.ts`, `shell/src/api/domains/extensionsAdminTools.ts`, `shell/src/api/domains/extensionsAdminTools.hooks.ts`, `shell/src/test/msw/handlers.ts`, `shell/src/api/itemClient.admin.test.ts` | couche API shell | 10 |
| `shell/src/pages/AdminExtensionsPage.tsx`, `shell/src/pages/AdminExtensionsPage.test.tsx`, `shell/src/builder/copilot/ephemeralUi.ts`, `shell/src/builder/copilot/CopilotChat.tsx`, `shell/src/builder/copilot/CopilotChatEphemeral.test.tsx`, i18n | UI | 11 |
| `shell/e2e/admin-extensions.spec.ts`, `docs/guides/2026-07-13-ecrire-un-widget-web-component.md` | E2E, guide | 12 |

---

### Task 1: migration et colonnes du modèle

**Files:**
- Create: `core/alembic/versions/0334_extension_registry_signature.py`
- Modify: `core/app/extensions/models.py:56-58` (après `capabilities`)
- Test: `core/tests/test_migration_0334_extension_registry.py`

**Interfaces:**
- Consumes: rien.
- Produces: `Extension.publisher_key_id: str | None`, `Extension.signature: str | None`, `Extension.module_object_key: str | None` ; révision Alembic `"0334"`.

- [ ] **Step 1: écrire le test de migration (base non vide, deux sens)**

```python
# SPDX-License-Identifier: Apache-2.0
"""Migration 0334 (registre local et signature des extensions, ADR 0047) rejouée sur une base NON
vide, dans les deux sens (piège n°8). Base jetable dédiée, jamais le schéma partagé."""

import json
import os
import re
import uuid

import pytest
import sqlalchemy as sa
from alembic.script import ScriptDirectory

from alembic import command
from tests.test_l8_migrations import _cfg, _insert

pytestmark = pytest.mark.postgis

_COLUMNS = {"publisher_key_id", "signature", "module_object_key"}


def _previous_head() -> str:
    down = ScriptDirectory.from_config(_cfg()).get_revision("0334").down_revision
    assert isinstance(down, str)
    return down


@pytest.fixture()
def migrate(test_db_url):
    admin = sa.create_engine(test_db_url, isolation_level="AUTOCOMMIT")
    name = f"m0334_test_{uuid.uuid4().hex[:8]}"
    with admin.connect() as conn:
        conn.execute(sa.text(f'CREATE DATABASE "{name}"'))
    url = re.sub(r"/[^/?]+(\?.*)?$", rf"/{name}\1", test_db_url)
    engine = sa.create_engine(url, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        for ext in ("postgis", "vector", "pg_trgm"):
            conn.execute(sa.text(f"CREATE EXTENSION IF NOT EXISTS {ext}"))
    previous = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    try:
        yield _cfg(), engine
    finally:
        engine.dispose()
        if previous is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous
        with admin.connect() as conn:
            conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{name}"'))
        admin.dispose()


def _columns(engine) -> set[str]:
    with engine.connect() as conn:
        return {
            r[0]
            for r in conn.execute(
                sa.text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'extensions'"
                )
            )
        }


def test_0334_upgrade_and_downgrade_on_a_populated_base(migrate):
    cfg, engine = migrate
    command.upgrade(cfg, _previous_head())
    with engine.begin() as conn:
        _insert(conn, "tenants", id="t1", slug="t1", name="t1")
        _insert(conn, "roles", id="r1", tenant_id="t1", name="r")
        _insert(conn, "users", id="u1", tenant_id="t1", oidc_sub="s", username="u", role_id="r1")
        _insert(
            conn,
            "extensions",
            id="acme.gauge",
            tenant_id="t1",
            owner_id="u1",
            tag="x-gauge",
            label="Jauge",
            module_url="https://example.com/g.js",
            props=json.dumps([]),
            default_size=json.dumps({"w": 2, "h": 2}),
            permissions=json.dumps({"collections": "all"}),
        )
    command.upgrade(cfg, "0334")
    assert _COLUMNS <= _columns(engine)
    with engine.begin() as conn:
        # Ligne existante : non signée, module par URL (aucune donnée migrée).
        row = conn.execute(
            sa.text("SELECT publisher_key_id, signature, module_object_key FROM extensions")
        ).one()
        assert tuple(row) == (None, None, None)
        conn.execute(
            sa.text(
                "UPDATE extensions SET publisher_key_id = 'acme/0123456789abcdef', "
                "signature = 'sig', module_object_key = 't1/abc.js'"
            )
        )
    command.downgrade(cfg, _previous_head())
    assert not (_COLUMNS & _columns(engine))
    with engine.connect() as conn:
        # La ligne survit, module_url et integrity intacts.
        assert conn.execute(sa.text("SELECT module_url FROM extensions")).scalar_one() == (
            "https://example.com/g.js"
        )
```

- [ ] **Step 2: vérifier qu'il échoue**

Run: `cd core && uv run pytest tests/test_migration_0334_extension_registry.py -q --basetemp=$SCRATCH/bt-registre`
Expected: FAIL — `alembic.util.exc.CommandError` / `get_revision("0334")` renvoie `None` (révision inconnue). S'il est **skippé**, `CORE_TEST_DATABASE_URL` n'est pas posé : corriger avant de continuer.

- [ ] **Step 3: écrire la migration et les colonnes**

`core/alembic/versions/0334_extension_registry_signature.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""extensions : registre local et signature des manifestes (ADR 0047)

Trois colonnes nullables : `publisher_key_id` (clé d'éditeur qui a vérifié la signature),
`signature` (Ed25519, base64) et `module_object_key` (objet S3 du registre ; NULL = module par
URL). Lignes existantes : NULL partout (non signées, modules par URL), aucune donnée à migrer.
Pas de tenant_id/audit nouveaux : colonnes ajoutées à une table qui les porte déjà.

Revision ID: 0334
Revises: 0333
Create Date: 2026-12-24
"""

import sqlalchemy as sa

from alembic import op

revision = "0334"
down_revision = "0333"
branch_labels = None
depends_on = None

_COLUMNS = ("publisher_key_id", "signature", "module_object_key")


def upgrade() -> None:
    for name in _COLUMNS:
        op.add_column("extensions", sa.Column(name, sa.String(), nullable=True))


def downgrade() -> None:
    # Un module hébergé garde module_url (origine du registre) et integrity : il reste chargeable
    # tant que l'objet existe ; la révision précédente ne balaie pas le bucket du registre.
    for name in reversed(_COLUMNS):
        op.drop_column("extensions", name)
```

Dans `core/app/extensions/models.py`, après la ligne `capabilities: Mapped[dict | None] = mapped_column(JSON, nullable=True)` :

```python
    # ADR 0047 : clé d'éditeur qui a vérifié `signature` (statut recalculé à la lecture,
    # app.extensions.signing) ; NULL = non signée.
    publisher_key_id: Mapped[str | None] = mapped_column(String, nullable=True)
    signature: Mapped[str | None] = mapped_column(String, nullable=True)
    # ADR 0047 : objet S3 `{tenant}/{sha384}.js` du registre local ; NULL = module par URL.
    module_object_key: Mapped[str | None] = mapped_column(String, nullable=True)
```

- [ ] **Step 4: vérifier qu'il passe**

Run: `cd core && uv run pytest tests/test_migration_0334_extension_registry.py tests/test_extensions_models.py -q --basetemp=$SCRATCH/bt-registre`
Expected: PASS (2 fichiers verts).

- [ ] **Step 5: aligner la base de test partagée (non suivie par Alembic)**

```bash
cd core && uv run python - <<'EOF'
import os
import sqlalchemy as sa
with sa.create_engine(os.environ["CORE_TEST_DATABASE_URL"]).begin() as c:
    for col in ("publisher_key_id", "signature", "module_object_key"):
        c.execute(sa.text(f"ALTER TABLE IF EXISTS extensions ADD COLUMN IF NOT EXISTS {col} VARCHAR"))
EOF
```
Expected: aucune sortie, code 0.

- [ ] **Step 6: commit**

```bash
git add core/alembic/versions/0334_extension_registry_signature.py core/app/extensions/models.py \
  core/tests/test_migration_0334_extension_registry.py
git commit -m "feat(core): colonnes de signature et d'hébergement des extensions (adr 0047)"
```

---

### Task 2: réglages opérateur et module de signature

**Files:**
- Modify: `core/app/settings.py` (imports l.10-20 ; champs après `core_extensions_trusted_origins` l.109 ; `s3_extensions_bucket` après `s3_exports_bucket` l.189 ; validateur `_https_origins` l.309-323)
- Create: `core/app/extensions/signing.py`
- Test: `core/tests/test_extensions_signing.py`

**Interfaces:**
- Consumes: colonnes de la Task 1.
- Produces (dans `app.extensions.signing`) :
  - `CONTEXT: bytes`, `SIGNED_FIELDS: tuple[str, ...]`, `Policy = Literal["off", "warn", "require"]`
  - `key_id(name: str, raw: bytes) -> str`
  - `publisher_keys() -> dict[str, tuple[str, Ed25519PublicKey]]` (clé du dict = identifiant de clé)
  - `signature_policy() -> Policy`
  - `manifest_state(ext: Any) -> dict[str, Any]`, `signed_payload(ext: Any) -> bytes`
  - `sign(ext: Any, private_key: Ed25519PrivateKey) -> str`
  - `verify(ext: Any, signature: str) -> str | None` (identifiant de clé ou `None`)
  - `still_valid(ext: Any) -> bool`, `is_signed(ext: Any) -> bool`, `publisher_name(ext: Any) -> str | None`
  - `active_clause() -> ColumnElement[bool]`
- Produces (réglages) : `core_extensions_registry_origin: str = ""`, `core_extensions_publisher_keys: str = ""`, `core_extensions_signature_policy: Literal["off", "warn", "require"] = "warn"`, `s3_extensions_bucket: str = "geostudio-extensions"`.

- [ ] **Step 1: écrire les tests**

```python
# SPDX-License-Identifier: Apache-2.0
"""ADR 0047 : réglages du registre et signature Ed25519 des manifestes (sans base)."""

import base64
import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pydantic import ValidationError

from app.extensions import signing
from app.extensions.models import Extension
from app.settings import Settings


def _keypair() -> tuple[Ed25519PrivateKey, bytes]:
    key = Ed25519PrivateKey.generate()
    return key, key.public_key().public_bytes_raw()


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def _ext(**over) -> Extension:
    fields = dict(
        id="acme.gauge",
        tag="gauge-widget",
        label="Jauge",
        module_url="https://example.com/g.js",
        props=[{"name": "initial", "type": "number", "label": "Init", "default": 0}],
        events=["changed"],
        actions=None,
        default_size={"w": 2, "h": 2},
        permissions={"collections": "all"},
        sdk_version=1,
        integrity="sha384-" + "A" * 64,
        connect_hosts=[],
        img_hosts=[],
        isolation="sandbox",
        capabilities=None,
    )
    fields.update(over)
    return Extension(**fields)


# --- réglages -------------------------------------------------------------------------------


def test_registry_origin_is_normalized_and_single():
    s = Settings(core_extensions_registry_origin="HTTPS://Ext.Example.org/")
    assert s.core_extensions_registry_origin == "https://ext.example.org"
    with pytest.raises(ValidationError, match="single"):
        Settings(core_extensions_registry_origin="https://a.example,https://b.example")
    with pytest.raises(ValidationError, match="invalid origin"):
        Settings(core_extensions_registry_origin="http://ext.example.org")


@pytest.mark.parametrize(
    "field,url", [("public_base_url", "https://geo.example/"), ("core_base_url", "https://geo.example/api")]
)
def test_registry_origin_must_differ_from_the_shell_and_core_origins(field, url):
    with pytest.raises(ValidationError, match="must differ"):
        Settings(core_extensions_registry_origin="https://geo.example", **{field: url})
    Settings(core_extensions_registry_origin="https://ext.geo.example", **{field: url})


def test_publisher_keys_are_validated_at_startup():
    _, raw = _keypair()
    ok = Settings(core_extensions_publisher_keys=f" acme={_b64(raw)} ")
    assert ok.core_extensions_publisher_keys == f"acme={_b64(raw)}"
    for bad, message in (
        (f"Acme={_b64(raw)}", "invalid entry"),
        ("acme", "invalid entry"),
        ("acme=not*base64", "not base64"),
        (f"acme={_b64(raw[:31])}", "32 bytes"),
        (f"acme={_b64(raw)},other={_b64(raw)}", "declared twice"),
    ):
        with pytest.raises(ValidationError, match=message):
            Settings(core_extensions_publisher_keys=bad)


def test_signature_policy_defaults_to_warn_and_is_closed():
    assert Settings().core_extensions_signature_policy == "warn"
    with pytest.raises(ValidationError):
        Settings(core_extensions_signature_policy="maybe")


# --- contenu signé ------------------------------------------------------------------------


def test_signed_payload_is_canonical_and_covers_exactly_the_signed_fields():
    payload = signing.signed_payload(_ext())
    assert payload.startswith(signing.CONTEXT)
    body = payload[len(signing.CONTEXT) :]
    assert set(json.loads(body)) == set(signing.SIGNED_FIELDS)
    assert body == json.dumps(
        json.loads(body), sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()


def test_instance_fields_are_not_signed_but_manifest_fields_are():
    base = signing.signed_payload(_ext())
    for over in ({"module_url": "https://other.example/x.js"}, {"isolation": "trusted"}):
        assert signing.signed_payload(_ext(**over)) == base
    for over in ({"label": "Autre"}, {"integrity": "sha384-" + "B" * 64}, {"connect_hosts": ["https://a.example"]}):
        assert signing.signed_payload(_ext(**over)) != base


# --- vérification, rotation, révocation ----------------------------------------------------


def test_verify_returns_the_key_id_of_the_declared_publisher(monkeypatch):
    key, raw = _keypair()
    monkeypatch.setenv("CORE_EXTENSIONS_PUBLISHER_KEYS", f"acme={_b64(raw)}")
    ext = _ext()
    kid = signing.verify(ext, signing.sign(ext, key))
    assert kid == signing.key_id("acme", raw)
    assert kid.startswith("acme/") and len(kid) == len("acme/") + 16


def test_verify_rejects_tampering_garbage_and_undeclared_keys(monkeypatch):
    key, raw = _keypair()
    stranger, _ = _keypair()
    monkeypatch.setenv("CORE_EXTENSIONS_PUBLISHER_KEYS", f"acme={_b64(raw)}")
    signature = signing.sign(_ext(), key)
    assert signing.verify(_ext(label="Altérée"), signature) is None
    assert signing.verify(_ext(), signing.sign(_ext(), stranger)) is None
    assert signing.verify(_ext(), "not base64!") is None
    assert signing.verify(_ext(), _b64(b"short")) is None


def test_rotation_two_keys_of_one_publisher(monkeypatch):
    old, old_raw = _keypair()
    new, new_raw = _keypair()
    monkeypatch.setenv(
        "CORE_EXTENSIONS_PUBLISHER_KEYS", f"acme={_b64(old_raw)},acme={_b64(new_raw)}"
    )
    ext = _ext()
    assert signing.verify(ext, signing.sign(ext, new)) == signing.key_id("acme", new_raw)
    ext.publisher_key_id = signing.key_id("acme", old_raw)
    monkeypatch.setenv("CORE_EXTENSIONS_PUBLISHER_KEYS", f"acme={_b64(new_raw)}")
    # Retirer l'ancienne clé ne « blanchit » pas une ligne signée par elle.
    assert signing.is_signed(ext) is False


def test_status_is_recomputed_at_read_time(monkeypatch):
    key, raw = _keypair()
    monkeypatch.setenv("CORE_EXTENSIONS_PUBLISHER_KEYS", f"acme={_b64(raw)}")
    ext = _ext()
    ext.signature = signing.sign(ext, key)
    ext.publisher_key_id = signing.key_id("acme", raw)
    assert (signing.is_signed(ext), signing.publisher_name(ext)) == (True, "acme")
    assert signing.still_valid(ext) is True
    ext.label = "Modifiée"
    assert signing.still_valid(ext) is False
    monkeypatch.setenv("CORE_EXTENSIONS_SIGNATURE_POLICY", "off")
    assert (signing.is_signed(ext), signing.publisher_name(ext)) == (False, None)
    monkeypatch.setenv("CORE_EXTENSIONS_SIGNATURE_POLICY", "warn")
    monkeypatch.setenv("CORE_EXTENSIONS_PUBLISHER_KEYS", "")
    assert (signing.is_signed(ext), signing.publisher_name(ext)) == (False, None)


def test_active_clause_filters_unsigned_only_under_require(monkeypatch):
    _, raw = _keypair()
    monkeypatch.setenv("CORE_EXTENSIONS_PUBLISHER_KEYS", f"acme={_b64(raw)}")
    assert "publisher_key_id" not in str(signing.active_clause())
    monkeypatch.setenv("CORE_EXTENSIONS_SIGNATURE_POLICY", "require")
    assert "publisher_key_id" in str(signing.active_clause())
```

- [ ] **Step 2: vérifier qu'ils échouent**

Run: `cd core && uv run pytest tests/test_extensions_signing.py -q --basetemp=$SCRATCH/bt-registre`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.extensions.signing'`.

- [ ] **Step 3: réglages**

Dans `core/app/settings.py` : remplacer les imports

```python
import re
from functools import cache
from typing import Any
```
par
```python
import base64
import binascii
import re
from functools import cache
from typing import Any, Literal
from urllib.parse import urlsplit
```
et ajouter `model_validator` à l'import `from pydantic import (...)` (ordre alphabétique : après `field_validator`).

Juste **avant** `class Settings(BaseSettings):`, ajouter les deux fonctions de module :

```python
_HTTPS_ORIGIN = r"https://[a-z0-9.-]+(:[0-9]{1,5})?"


def _normalize_https_origins(v: str) -> str:
    """Revue T11 : une entrée mal formée ne correspondrait jamais, en silence ; on la refuse.
    Normalisée (casse, `/` final) en liste `https://hôte[:port]` séparée par des virgules."""
    origins = [o.strip().rstrip("/").lower() for o in v.split(",") if o.strip()]
    for origin in origins:
        if not re.fullmatch(_HTTPS_ORIGIN, origin) or origin.endswith(":443"):
            raise ValueError(
                f"invalid origin {origin!r}: expected https://host[:port], without path "
                "nor explicit default port :443"
            )
    return ",".join(origins)


def _origin_of(url: str) -> str:
    parts = urlsplit(url.strip())
    netloc = parts.netloc.lower()
    if parts.scheme == "https" and netloc.endswith(":443"):
        netloc = netloc[: -len(":443")]
    return f"{parts.scheme}://{netloc}"
```

Après `core_extensions_trusted_origins: str = ""` :

```python
    # ADR 0047 : registre local (origine https DÉDIÉE qui sert les modules ; vide = éteint),
    # clés publiques Ed25519 des éditeurs (`nom=clé,…`) et politique de signature.
    core_extensions_registry_origin: str = ""
    core_extensions_publisher_keys: str = ""
    core_extensions_signature_policy: Literal["off", "warn", "require"] = "warn"
```

Après `s3_exports_bucket: str = "geostudio-exports"` :

```python
    s3_extensions_bucket: str = "geostudio-extensions"
```

Remplacer le corps du validateur `_https_origins` par une délégation, puis ajouter les validateurs nouveaux juste après lui :

```python
    @field_validator("core_extensions_trusted_origins")
    @classmethod
    def _https_origins(cls, v: str) -> str:
        return _normalize_https_origins(v)

    @field_validator("core_extensions_registry_origin")
    @classmethod
    def _registry_origin(cls, v: str) -> str:
        origin = _normalize_https_origins(v)
        if "," in origin:
            raise ValueError("CORE_EXTENSIONS_REGISTRY_ORIGIN: a single https origin is expected")
        return origin

    @field_validator("core_extensions_publisher_keys")
    @classmethod
    def _publisher_keys(cls, v: str) -> str:
        """ADR 0047 : `nom=clé` (Ed25519, 32 octets en base64), plusieurs clés par nom (rotation)."""
        entries = [e.strip() for e in v.split(",") if e.strip()]
        seen: set[bytes] = set()
        for entry in entries:
            name, sep, key = entry.partition("=")
            if not sep or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", name):
                raise ValueError(
                    f"CORE_EXTENSIONS_PUBLISHER_KEYS: invalid entry {name!r} "
                    "(expected name=base64 key, name in [a-z0-9._-])"
                )
            try:
                raw = base64.b64decode(key, validate=True)
            except (binascii.Error, ValueError) as exc:
                raise ValueError(
                    f"CORE_EXTENSIONS_PUBLISHER_KEYS: key of {name!r} is not base64"
                ) from exc
            if len(raw) != 32:
                raise ValueError(
                    f"CORE_EXTENSIONS_PUBLISHER_KEYS: key of {name!r} must be 32 bytes (Ed25519)"
                )
            if raw in seen:
                raise ValueError("CORE_EXTENSIONS_PUBLISHER_KEYS: the same key is declared twice")
            seen.add(raw)
        return ",".join(entries)

    @model_validator(mode="after")
    def _registry_origin_is_distinct(self) -> "Settings":
        """ADR 0047 : servi depuis l'origine du shell, un module tiers serait chargeable par
        `script-src 'self'` dans le realm du shell (jeton compris) ; refus au démarrage."""
        origin = self.core_extensions_registry_origin
        for name in ("public_base_url", "core_base_url"):
            url = getattr(self, name)
            if origin and url and _origin_of(url) == origin:
                raise ValueError(
                    f"CORE_EXTENSIONS_REGISTRY_ORIGIN must differ from the origin of {name.upper()}"
                )
        return self
```

- [ ] **Step 4: module de signature**

`core/app/extensions/signing.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""ADR 0047 (S1) : signature Ed25519 détachée des manifestes d'extension.

Contenu signé : CONTEXT + JSON canonique des champs SIGNED_FIELDS lus sur la ligne normalisée
(spec § 5.1). `moduleUrl`, `isolation`, `enabled` et `composable` en sont exclus : ils dépendent de
l'instance. Les clés sont un réglage opérateur (`CORE_EXTENSIONS_PUBLISHER_KEYS`, validé au
démarrage) ; le statut signé est recalculé à chaque lecture, sur le patron d'`effective_isolation`."""

import base64
import binascii
import hashlib
import json
from functools import cache
from typing import Any, Literal

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from sqlalchemy import ColumnElement

from app.extensions.models import Extension
from app.settings import get_settings

CONTEXT = b"geostudio-extension-manifest-v1\n"
SIGNED_FIELDS = (
    "id",
    "tag",
    "label",
    "props",
    "events",
    "actions",
    "defaultSize",
    "permissions",
    "sdkVersion",
    "integrity",
    "connectHosts",
    "imgHosts",
    "capabilities",
)
Policy = Literal["off", "warn", "require"]
PublisherKeys = dict[str, tuple[str, Ed25519PublicKey]]


def key_id(name: str, raw: bytes) -> str:
    return f"{name}/{hashlib.sha256(raw).hexdigest()[:16]}"


@cache
def _parse(raw: str) -> PublisherKeys:
    keys: PublisherKeys = {}
    for entry in filter(None, raw.split(",")):
        name, _, b64 = entry.partition("=")
        public = base64.b64decode(b64)
        keys[key_id(name, public)] = (name, Ed25519PublicKey.from_public_bytes(public))
    return keys


def publisher_keys() -> PublisherKeys:
    return _parse(get_settings().core_extensions_publisher_keys)


def signature_policy() -> Policy:
    return get_settings().core_extensions_signature_policy


def manifest_state(ext: Any) -> dict[str, Any]:
    return {
        "id": ext.id,
        "tag": ext.tag,
        "label": ext.label,
        "props": ext.props,
        "events": ext.events,
        "actions": ext.actions,
        "defaultSize": ext.default_size,
        "permissions": ext.permissions,
        "sdkVersion": ext.sdk_version,
        "integrity": ext.integrity,
        "connectHosts": ext.connect_hosts,
        "imgHosts": ext.img_hosts,
        "capabilities": ext.capabilities,
    }


def signed_payload(ext: Any) -> bytes:
    canonical = json.dumps(
        manifest_state(ext), sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return CONTEXT + canonical.encode("utf-8")


def sign(ext: Any, private_key: Ed25519PrivateKey) -> str:
    return base64.b64encode(private_key.sign(signed_payload(ext))).decode("ascii")


def _decode(signature: str) -> bytes | None:
    try:
        raw = base64.b64decode(signature, validate=True)
    except (binascii.Error, ValueError):
        return None
    return raw if len(raw) == 64 else None


def _verifies(public: Ed25519PublicKey, signature: bytes, payload: bytes) -> bool:
    try:
        public.verify(signature, payload)
    except InvalidSignature:
        return False
    return True


def verify(ext: Any, signature: str) -> str | None:
    """Identifiant de la première clé déclarée qui vérifie la signature, sinon None."""
    raw = _decode(signature)
    if raw is None:
        return None
    payload = signed_payload(ext)
    return next(
        (kid for kid, (_, public) in publisher_keys().items() if _verifies(public, raw, payload)),
        None,
    )


def still_valid(ext: Any) -> bool:
    """La signature stockée vérifie-t-elle encore l'état courant, avec sa clé encore déclarée ?"""
    entry = publisher_keys().get(ext.publisher_key_id or "")
    raw = _decode(ext.signature or "")
    return entry is not None and raw is not None and _verifies(entry[1], raw, signed_payload(ext))


def is_signed(ext: Any) -> bool:
    return signature_policy() != "off" and (ext.publisher_key_id or "") in publisher_keys()


def publisher_name(ext: Any) -> str | None:
    return publisher_keys()[ext.publisher_key_id][0] if is_signed(ext) else None


def active_clause() -> ColumnElement[bool]:
    """État actif lu par tous les lecteurs : sous `require`, une ligne non signée (ou dont la clé
    a été retirée) est traitée comme désactivée, sans réécriture en base (spec § 5.4)."""
    clause: ColumnElement[bool] = Extension.enabled.is_(True)
    if signature_policy() == "require":
        clause = clause & Extension.publisher_key_id.in_(sorted(publisher_keys()))
    return clause
```

- [ ] **Step 5: vérifier**

Run: `cd core && uv run pytest tests/test_extensions_signing.py tests/test_settings.py -q --basetemp=$SCRATCH/bt-registre && uv run ruff check app/settings.py app/extensions/signing.py && uv run mypy --strict app/settings.py && uv run lint-imports`
Expected: tests PASS ; ruff, mypy et lint-imports sans erreur. (`app/settings.py` est dans la liste mypy strict de la CI.)

- [ ] **Step 6: falsifier**

Retirer temporairement `"integrity",` de `SIGNED_FIELDS` : `test_signed_payload_is_canonical…` et `test_instance_fields_are_not_signed…` doivent échouer. Restaurer, relancer : vert.

- [ ] **Step 7: commit**

```bash
git add core/app/settings.py core/app/extensions/signing.py core/tests/test_extensions_signing.py
git commit -m "feat(core): réglages et signature ed25519 des manifestes d'extension (adr 0047)"
```

---

### Task 3: service d'enregistrement, signature par URL, codes d'erreur

**Files:**
- Create: `core/app/extensions/service.py`
- Modify: `core/app/extensions/schemas.py` (type `Signature` après `Integrity` ; champ `signature` dans `ExtensionCreate` et `ExtensionPatch`)
- Modify: `core/app/extensions/repository.py` (`create_extension` : 3 kwargs)
- Modify: `core/app/extensions/routes.py` (POST délègue ; `_require_trust` et `_extension_json` déplacés)
- Modify: `core/app/error_codes.py` (6 membres, à côté des `EXTENSION_*` l.178-182), `core/tests/fixtures/error_codes.txt`, `CHANGELOG.md` (`## [Unreleased]`)
- Test: `core/tests/test_extensions_signature.py`

**Interfaces:**
- Consumes: `app.extensions.signing.*` (Task 2), colonnes (Task 1).
- Produces (dans `app.extensions.service`) :
  - `require_trust(isolation: str | None, module_url: str) -> None`
  - `reject_registry_url(module_url: str) -> None`
  - `extension_kwargs(body: ExtensionCreate) -> dict[str, Any]` (clés = paramètres de `repo.create_extension` sauf `tenant_id`, `owner_id`)
  - `apply_signature(ext: Extension, signature: str | None) -> None`
  - `enforce_policy(ext: Extension) -> None`
  - `extension_json(ext: Extension) -> dict[str, Any]` (+ `publisher`, `signed`)
  - `register(session: Session, *, user: Any, body: ExtensionCreate, module_object_key: str | None = None) -> Extension`
- Produces : `ExtensionCreate.signature: str | None`, `ExtensionPatch.signature: str | None` ; `repo.create_extension(..., publisher_key_id=None, signature=None, module_object_key=None)`.

- [ ] **Step 1: écrire les tests de routes**

`core/tests/test_extensions_signature.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""ADR 0047 : signature des manifestes à l'enregistrement par URL, au PATCH et en lecture."""

import base64

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import db
from app.audit.models import AuditLog
from app.auth.dependency import get_current_user, get_current_user_optional
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.extensions import signing
from app.extensions.models import Extension
from app.extensions.schemas import ExtensionCreate
from app.extensions.service import extension_kwargs
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

GAUGE_BODY = {
    "id": "acme.gauge",
    "tag": "gauge-extension-widget",
    "label": "Jauge (extension)",
    "moduleUrl": "https://example.com/gauge.js",
    "props": [{"name": "initial", "type": "number", "label": "Valeur initiale", "default": 0}],
    "events": ["changed"],
    "actions": ["reset"],
    "defaultSize": {"w": 2, "h": 2},
    "permissions": {"collections": "all"},
    "integrity": "sha384-" + "A" * 64,
}
FAKE_SIGNATURE = "A" * 86 + "=="  # forme valide, 64 octets, ne vérifie rien


@pytest.fixture()
def env(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        admin = get_or_create_user(
            s, tenant_id=tenant.id, oidc_sub="a", username="admin", email=None,
            first_name="", last_name="", bootstrap_admin=True,
        )  # fmt: skip
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: admin
    app.dependency_overrides[get_current_user_optional] = lambda: admin
    return app, TestClient(app), Session


def _keys(monkeypatch, *names) -> dict[str, Ed25519PrivateKey]:
    privs, entries = {}, []
    for name in names:
        key = Ed25519PrivateKey.generate()
        privs[name] = key
        raw = key.public_key().public_bytes_raw()
        entries.append(f"{name}={base64.b64encode(raw).decode()}")
    monkeypatch.setenv("CORE_EXTENSIONS_PUBLISHER_KEYS", ",".join(entries))
    return privs


def _signature(body: dict, key: Ed25519PrivateKey) -> str:
    """Signature calculée comme l'outil d'éditeur : sur la forme normalisée d'ExtensionCreate."""
    model = ExtensionCreate.model_validate({k: v for k, v in body.items() if k != "signature"})
    return signing.sign(Extension(**extension_kwargs(model)), key)


def _row(Session, ext_id="acme.gauge") -> Extension:
    with Session() as s:
        return s.scalars(select(Extension).where(Extension.id == ext_id)).one()


def test_unsigned_registration_under_warn_is_accepted_and_reported_unsigned(env):
    _, client, _ = env
    response = client.post("/v1/extensions", json=GAUGE_BODY)
    assert response.status_code == 201
    assert (response.json()["publisher"], response.json()["signed"]) == (None, False)


def test_valid_signature_records_the_publisher_without_leaking_the_key(env, monkeypatch):
    _, client, Session = env
    keys = _keys(monkeypatch, "acme")
    body = {**GAUGE_BODY, "signature": _signature(GAUGE_BODY, keys["acme"])}
    response = client.post("/v1/extensions", json=body)
    assert response.status_code == 201, response.text
    assert (response.json()["publisher"], response.json()["signed"]) == ("acme", True)
    listed = client.get("/v1/extensions").json()["extensions"][0]
    assert listed["publisher"] == "acme"
    assert "publisherKeyId" not in listed and "signature" not in listed
    assert _row(Session).publisher_key_id.startswith("acme/")


def test_signature_of_another_manifest_is_refused(env, monkeypatch):
    _, client, Session = env
    keys = _keys(monkeypatch, "acme")
    other = _signature({**GAUGE_BODY, "label": "Autre"}, keys["acme"])
    response = client.post("/v1/extensions", json={**GAUGE_BODY, "signature": other})
    assert response.status_code == 422
    assert response.json()["code"] == "extension_signature_invalid"
    with Session() as s:
        assert s.scalars(select(Extension)).first() is None


def test_signature_from_an_undeclared_key_is_refused(env, monkeypatch):
    _, client, _ = env
    _keys(monkeypatch, "acme")
    stranger = Ed25519PrivateKey.generate()
    body = {**GAUGE_BODY, "signature": _signature(GAUGE_BODY, stranger)}
    assert client.post("/v1/extensions", json=body).json()["code"] == "extension_signature_invalid"


def test_require_refuses_unsigned_creation_and_accepts_signed(env, monkeypatch):
    _, client, _ = env
    keys = _keys(monkeypatch, "acme")
    monkeypatch.setenv("CORE_EXTENSIONS_SIGNATURE_POLICY", "require")
    refused = client.post("/v1/extensions", json=GAUGE_BODY)
    assert (refused.status_code, refused.json()["code"]) == (422, "extension_signature_required")
    body = {**GAUGE_BODY, "signature": _signature(GAUGE_BODY, keys["acme"])}
    assert client.post("/v1/extensions", json=body).status_code == 201


def test_off_ignores_a_provided_signature(env, monkeypatch):
    _, client, Session = env
    monkeypatch.setenv("CORE_EXTENSIONS_SIGNATURE_POLICY", "off")
    response = client.post("/v1/extensions", json={**GAUGE_BODY, "signature": FAKE_SIGNATURE})
    assert response.status_code == 201
    assert response.json()["signed"] is False
    assert _row(Session).signature is None


def test_registry_origin_urls_are_reserved_to_the_package_route(env, monkeypatch):
    _, client, _ = env
    monkeypatch.setenv("CORE_EXTENSIONS_REGISTRY_ORIGIN", "https://ext.example.test")
    body = {**GAUGE_BODY, "moduleUrl": "https://ext.example.test/v1/extensions/modules/x.js"}
    response = client.post("/v1/extensions", json=body)
    assert (response.status_code, response.json()["code"]) == (
        422,
        "extension_registry_url_reserved",
    )


def test_creation_audit_carries_the_key_id_and_the_source(env, monkeypatch):
    _, client, Session = env
    keys = _keys(monkeypatch, "acme")
    client.post("/v1/extensions", json={**GAUGE_BODY, "signature": _signature(GAUGE_BODY, keys["acme"])})
    with Session() as s:
        payload = s.scalars(
            select(AuditLog.payload).where(AuditLog.action == "extension.create")
        ).one()
    assert payload["source"] == "url"
    assert payload["publisherKeyId"].startswith("acme/")
```

- [ ] **Step 2: vérifier qu'ils échouent**

Run: `cd core && uv run pytest tests/test_extensions_signature.py -q --basetemp=$SCRATCH/bt-registre`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.extensions.service'`.

- [ ] **Step 3: codes d'erreur**

Dans `core/app/error_codes.py`, juste après `EXTENSION_TRUSTED_ORIGIN_NOT_ALLOWED = "extension_trusted_origin_not_allowed"` :

```python
    # ADR 0047 : registre local d'extensions et signature des manifestes.
    EXTENSION_MODULE_INVALID = "extension_module_invalid"
    EXTENSION_MODULE_TOO_LARGE = "extension_module_too_large"
    EXTENSION_REGISTRY_DISABLED = "extension_registry_disabled"
    EXTENSION_REGISTRY_URL_RESERVED = "extension_registry_url_reserved"
    EXTENSION_SIGNATURE_INVALID = "extension_signature_invalid"
    EXTENSION_SIGNATURE_REQUIRED = "extension_signature_required"
```

Dans `core/tests/fixtures/error_codes.txt` (liste triée, une valeur par ligne), insérer après `extension_integrity_required` :
```
extension_module_invalid
extension_module_too_large
```
et après `extension_permission_denied` :
```
extension_registry_disabled
extension_registry_url_reserved
extension_signature_invalid
extension_signature_required
```
Vérifier l'ordre : `sort -c core/tests/fixtures/error_codes.txt` (aucune sortie attendue).

Dans `CHANGELOG.md`, sous `## [Unreleased]` :

```markdown
### Added

- **Extension registry and manifest signatures (ADR 0047, preview, off by default)**:
  `POST /v1/extensions/packages` (multipart manifest + one JS module, SRI computed by the core),
  `GET /v1/extensions/modules/{name}` (anonymous, served only on `CORE_EXTENSIONS_REGISTRY_ORIGIN`),
  `GET /v1/extensions/registry`; optional `signature` on `POST`/`PATCH /v1/extensions`; `publisher`
  and `signed` on every extension. Settings: `CORE_EXTENSIONS_REGISTRY_ORIGIN`,
  `CORE_EXTENSIONS_PUBLISHER_KEYS`, `CORE_EXTENSIONS_SIGNATURE_POLICY` (`warn` by default),
  `S3_EXTENSIONS_BUCKET`.
- **Error code catalogue (`ErrorCode`)**: `extension_module_invalid`, `extension_module_too_large`,
  `extension_registry_disabled`, `extension_registry_url_reserved`, `extension_signature_invalid`,
  `extension_signature_required`.
```

- [ ] **Step 4: schémas et dépôt**

Dans `core/app/extensions/schemas.py`, après la définition d'`Integrity = Annotated[...]` :

```python
# ADR 0047 : signature Ed25519 détachée (64 octets) en base64 standard ; jamais signée elle-même.
Signature = Annotated[str, Field(max_length=100, pattern=r"^[A-Za-z0-9+/]+={0,2}$")]
```

Dans `ExtensionCreate`, après `capabilities: ExtensionCapabilities | None = None` :

```python
    # ADR 0047 : facultative ; vérifiée par le cœur contre CORE_EXTENSIONS_PUBLISHER_KEYS.
    signature: Signature | None = None
```

Dans `ExtensionPatch`, après `composable: bool | None = None` :

```python
    # ADR 0047 : nouvelle signature de l'état final ; absente = la signature stockée est revérifiée.
    signature: Signature | None = None
```

Dans `core/app/extensions/repository.py`, `create_extension` : ajouter à la signature, après `capabilities: dict | None = None,` :

```python
    publisher_key_id: str | None = None,
    signature: str | None = None,
    module_object_key: str | None = None,
```
et au constructeur `Extension(...)`, après `capabilities=capabilities,` :
```python
        publisher_key_id=publisher_key_id,
        signature=signature,
        module_object_key=module_object_key,
```

- [ ] **Step 5: service**

`core/app/extensions/service.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Enregistrement d'une extension, commun à `POST /v1/extensions` et au registre de paquets
(ADR 0047 : « le reste du chemin est réutilisé tel quel »), et règles de signature."""

from typing import Any

from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.extensions import repository as repo
from app.extensions import signing
from app.extensions.models import Extension
from app.extensions.schemas import (
    ExtensionCreate,
    effective_isolation,
    module_origin,
    trusted_extension_origins,
)
from app.settings import get_settings


def require_trust(isolation: str | None, module_url: str) -> None:
    if isolation == "trusted" and module_origin(module_url) not in trusted_extension_origins():
        raise ApiError(
            422,
            ErrorCode.EXTENSION_TRUSTED_ORIGIN_NOT_ALLOWED,
            "isolation 'trusted' requires the module origin in "
            "CORE_EXTENSIONS_TRUSTED_ORIGINS (D6)",
        )


def reject_registry_url(module_url: str) -> None:
    """Seule la route de paquet fixe une URL du registre (avec `module_object_key`) : sinon le
    ramasse-orphelins pourrait supprimer un objet qu'une ligne référence sans le déclarer."""
    origin = get_settings().core_extensions_registry_origin
    if origin and module_origin(module_url) == origin:
        raise ApiError(
            422,
            ErrorCode.EXTENSION_REGISTRY_URL_RESERVED,
            "module URLs under CORE_EXTENSIONS_REGISTRY_ORIGIN are set by "
            "POST /v1/extensions/packages only (ADR 0047)",
        )


def extension_kwargs(body: ExtensionCreate) -> dict[str, Any]:
    """Forme normalisée stockée (et signée) d'un manifeste ; partagée avec l'outil d'éditeur."""
    return {
        "id": body.id,
        "tag": body.tag,
        "label": body.label,
        "module_url": body.moduleUrl,
        "props": [p.model_dump() for p in body.props],
        "events": body.events,
        "actions": body.actions,
        "default_size": body.defaultSize.model_dump(),
        "permissions": body.permissions.model_dump(),
        "sdk_version": body.sdkVersion,
        "integrity": body.integrity,
        "connect_hosts": body.connectHosts,
        "img_hosts": body.imgHosts,
        "isolation": body.isolation,
        "capabilities": body.capabilities.model_dump() if body.capabilities else None,
    }


def apply_signature(ext: Extension, signature: str | None) -> None:
    """Spec § 5.2, sur l'état FINAL de la ligne. Sous `off`, une signature fournie est ignorée ;
    une signature stockée est toujours revérifiée (jamais périmée)."""
    if signature is not None and signing.signature_policy() != "off":
        kid = signing.verify(ext, signature)
        if kid is None:
            raise ApiError(
                422,
                ErrorCode.EXTENSION_SIGNATURE_INVALID,
                "no publisher key declared in CORE_EXTENSIONS_PUBLISHER_KEYS verifies this "
                "signature (ADR 0047)",
            )
        ext.publisher_key_id, ext.signature = kid, signature
    elif not (ext.signature and signing.still_valid(ext)):
        ext.publisher_key_id, ext.signature = None, None


def enforce_policy(ext: Extension) -> None:
    if (
        signing.signature_policy() == "require"
        and ext.enabled is not False
        and not signing.is_signed(ext)
    ):
        raise ApiError(
            422,
            ErrorCode.EXTENSION_SIGNATURE_REQUIRED,
            "signature policy 'require': an unsigned extension cannot be created or enabled "
            "(ADR 0047)",
        )


def extension_json(ext: Extension) -> dict[str, Any]:
    return {
        "id": ext.id,
        "tag": ext.tag,
        "label": ext.label,
        "moduleUrl": ext.module_url,
        "props": ext.props,
        "events": ext.events,
        "actions": ext.actions,
        "defaultSize": ext.default_size,
        "permissions": ext.permissions,
        "sdkVersion": ext.sdk_version,
        "integrity": ext.integrity,
        "connectHosts": ext.connect_hosts,
        "imgHosts": ext.img_hosts,
        "isolation": effective_isolation(ext),
        "enabled": ext.enabled,
        "composable": ext.composable,
        "capabilities": ext.capabilities,
        # ADR 0047 : nom de l'éditeur vérifié, jamais la clé ni son identifiant.
        "publisher": signing.publisher_name(ext),
        "signed": signing.is_signed(ext),
    }


def register(
    session: Session,
    *,
    user: Any,
    body: ExtensionCreate,
    module_object_key: str | None = None,
) -> Extension:
    if repo.get_extension(session, tenant_id=user.tenant_id, extension_id=body.id):
        raise ApiError(409, ErrorCode.EXTENSION_ALREADY_REGISTERED, "extension already registered")
    require_trust(body.isolation, body.moduleUrl)
    if module_object_key is None:
        reject_registry_url(body.moduleUrl)
    ext = repo.create_extension(
        session,
        tenant_id=user.tenant_id,
        owner_id=user.id,
        module_object_key=module_object_key,
        **extension_kwargs(body),
    )
    apply_signature(ext, body.signature)
    enforce_policy(ext)
    session.flush()
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="extension.create",
        object_type="extension",
        object_id=ext.id,
        payload={
            "moduleUrl": ext.module_url,
            "isolation": ext.isolation,
            "publisherKeyId": ext.publisher_key_id,
            "source": "package" if module_object_key else "url",
        },
    )
    return ext
```

- [ ] **Step 6: routes**

Dans `core/app/extensions/routes.py` :
1. Supprimer `_require_trust` et `_extension_json` ; remplacer l'import `from app.extensions.schemas import (...)` par :
```python
from app.extensions import service
from app.extensions.schemas import ExtensionPatch, ExtensionCreate, capability_errors, is_valid_integrity
```
(laisser `ruff check --fix` trier ; retirer les imports devenus inutilisés : `write_audit` reste utilisé par PATCH et DELETE).
2. Corps de `register_extension` :
```python
    return service.extension_json(service.register(session, user=user, body=body))
```
3. Dans `patch_extension`, remplacer `_require_trust(` par `service.require_trust(` et `return _extension_json(ext)` par `return service.extension_json(ext)` ; dans `list_extensions`, `_extension_json(e)` par `service.extension_json(e)`.
4. Dans `patch_extension`, juste après `fields = body.model_dump(exclude_unset=True)`, ajouter :
```python
    fields.pop("signature", None)  # ADR 0047 : pas une colonne, appliquée après la mise à jour
```

- [ ] **Step 7: vérifier**

Run: `cd core && uv run pytest tests/test_extensions_signature.py tests/test_extensions_routes.py tests/test_extensions_repository.py tests/test_error_codes.py tests/test_mcp_tools_compose_ui.py -q --basetemp=$SCRATCH/bt-registre`
Expected: tous PASS (les tests existants d'extensions ne changent pas de comportement).

- [ ] **Step 8: falsifier la réservation d'URL**

Commenter l'appel `reject_registry_url(body.moduleUrl)` dans `register` : `test_registry_origin_urls_are_reserved_to_the_package_route` doit échouer. Restaurer.

- [ ] **Step 9: OpenAPI + types**

Lancer les deux commandes « OpenAPI + types TS » des Commandes de référence.
Expected: `core/openapi.json` et `shell/src/api/generated/core-schema.d.ts` modifiés (champ `signature` dans `ExtensionCreate`/`ExtensionPatch`, six codes dans `x-extensible-enum`). `cd shell && npx tsc --noEmit` reste vert.

- [ ] **Step 10: commit**

```bash
git add core/app/extensions core/app/error_codes.py core/tests/fixtures/error_codes.txt CHANGELOG.md \
  core/tests/test_extensions_signature.py core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "feat(core): signature des manifestes à l'enregistrement d'une extension (adr 0047)"
```

---

### Task 4: PATCH — revérification, effacement, réactivation sous `require`

**Files:**
- Modify: `core/app/extensions/routes.py` (`patch_extension`)
- Test: `core/tests/test_extensions_signature.py` (ajouts)

**Interfaces:**
- Consumes: `service.reject_registry_url`, `service.apply_signature`, `service.enforce_policy`, `service.extension_json` (Task 3).
- Produces: comportement PATCH de la spec § 5.2, § 5.4, § 6.4.

- [ ] **Step 1: écrire les tests (ajouter en fin de fichier)**

```python
def _create_signed(client, monkeypatch) -> Ed25519PrivateKey:
    key = _keys(monkeypatch, "acme")["acme"]
    body = {**GAUGE_BODY, "signature": _signature(GAUGE_BODY, key)}
    assert client.post("/v1/extensions", json=body).status_code == 201
    return key


def _patch(client, body, ext_id="acme.gauge"):
    return client.patch(f"/v1/extensions/{ext_id}", json=body)


def test_resending_the_unchanged_manifest_keeps_the_signature(env, monkeypatch):
    _, client, _ = env
    _create_signed(client, monkeypatch)
    # Ce que renvoie l'éditeur JSON du shell : le manifeste complet, sans id ni signature.
    resent = {k: v for k, v in GAUGE_BODY.items() if k != "id"}
    response = _patch(client, resent)
    assert response.status_code == 200, response.text
    assert response.json()["signed"] is True


@pytest.mark.parametrize("change", [{"composable": True}, {"enabled": False}, {"isolation": "sandbox"}])
def test_instance_fields_do_not_touch_the_signature(env, monkeypatch, change):
    _, client, _ = env
    _create_signed(client, monkeypatch)
    assert _patch(client, change).json()["signed"] is True


def test_changing_a_signed_field_drops_the_signature(env, monkeypatch):
    _, client, Session = env
    _create_signed(client, monkeypatch)
    response = _patch(client, {"label": "Nouvelle"})
    assert (response.json()["signed"], response.json()["publisher"]) == (False, None)
    row = _row(Session)
    assert (row.signature, row.publisher_key_id) == (None, None)


def test_a_new_signature_of_the_final_state_is_accepted(env, monkeypatch):
    _, client, _ = env
    key = _create_signed(client, monkeypatch)
    signature = _signature({**GAUGE_BODY, "label": "Nouvelle"}, key)
    response = _patch(client, {"label": "Nouvelle", "signature": signature})
    assert response.json()["signed"] is True
    wrong = _signature({**GAUGE_BODY, "label": "Encore"}, key)
    refused = _patch(client, {"label": "Autre", "signature": wrong})
    assert (refused.status_code, refused.json()["code"]) == (422, "extension_signature_invalid")


def test_require_refuses_reactivating_an_unsigned_extension(env, monkeypatch):
    _, client, _ = env
    client.post("/v1/extensions", json=GAUGE_BODY)
    assert _patch(client, {"enabled": False}).status_code == 200
    monkeypatch.setenv("CORE_EXTENSIONS_SIGNATURE_POLICY", "require")
    refused = _patch(client, {"enabled": True})
    assert (refused.status_code, refused.json()["code"]) == (422, "extension_signature_required")
    assert _patch(client, {"enabled": False}).status_code == 200


def test_require_refuses_a_module_change_without_signature(env, monkeypatch):
    _, client, _ = env
    _create_signed(client, monkeypatch)
    monkeypatch.setenv("CORE_EXTENSIONS_SIGNATURE_POLICY", "require")
    refused = _patch(
        client,
        {"moduleUrl": "https://example.com/v2.js", "integrity": "sha384-" + "B" * 64},
    )
    assert refused.json()["code"] == "extension_signature_required"


def test_moving_a_hosted_module_clears_its_object_key(env, monkeypatch):
    _, client, Session = env
    monkeypatch.setenv("CORE_EXTENSIONS_REGISTRY_ORIGIN", "https://ext.example.test")
    client.post("/v1/extensions", json=GAUGE_BODY)
    hosted = "https://ext.example.test/v1/extensions/modules/" + "a" * 96 + ".js"
    with Session() as s:
        row = s.scalars(select(Extension)).one()
        row.module_url, row.module_object_key = hosted, "t/" + "a" * 96 + ".js"
        s.commit()
    # Renvoyé inchangé (éditeur JSON) : permis, l'hébergement est conservé.
    assert _patch(client, {"moduleUrl": hosted}).status_code == 200
    assert _row(Session).module_object_key is not None
    assert _patch(client, {"moduleUrl": "https://example.com/elsewhere.js"}).status_code == 200
    assert _row(Session).module_object_key is None


def test_patching_to_a_registry_url_is_reserved(env, monkeypatch):
    _, client, _ = env
    monkeypatch.setenv("CORE_EXTENSIONS_REGISTRY_ORIGIN", "https://ext.example.test")
    client.post("/v1/extensions", json=GAUGE_BODY)
    refused = _patch(client, {"moduleUrl": "https://ext.example.test/v1/extensions/modules/x.js"})
    assert refused.json()["code"] == "extension_registry_url_reserved"
```

- [ ] **Step 2: vérifier qu'ils échouent**

Run: `cd core && uv run pytest tests/test_extensions_signature.py -q --basetemp=$SCRATCH/bt-registre`
Expected: FAIL — notamment `test_changing_a_signed_field_drops_the_signature` (`signed` reste `True`), `test_require_refuses_reactivating…` (200 au lieu de 422), `test_moving_a_hosted_module…`, `test_patching_to_a_registry_url…`.

- [ ] **Step 3: implémenter dans `patch_extension`**

Juste après la ligne `if nulls := [...]: raise ApiError(...)` (contrôle des `null`), ajouter :

```python
    # ADR 0047 : une URL du registre n'est fixée que par la route de paquet ; la renvoyer
    # inchangée (éditeur JSON) reste permis.
    module_changed = "moduleUrl" in fields and body.moduleUrl != ext.module_url
    if module_changed:
        service.reject_registry_url(fields["moduleUrl"])
```

Juste après la boucle qui remplace les `None` par les défauts (`for column, default in (("sdk_version", 1), ...)`), ajouter :

```python
    if module_changed:
        fields["module_object_key"] = None  # module plus hébergé ; l'objet sera balayé
```

Remplacer `repo.update_extension(session, ext, **fields)` par :

```python
    repo.update_extension(session, ext, **fields)
    # ADR 0047 : signature revérifiée (ou nouvelle) sur l'état FINAL, puis politique.
    service.apply_signature(ext, body.signature)
    service.enforce_policy(ext)
```

et ajouter `"publisherKeyId": ext.publisher_key_id,` au `payload` de l'audit `extension.update`.

- [ ] **Step 4: vérifier**

Run: `cd core && uv run pytest tests/test_extensions_signature.py tests/test_extensions_routes.py tests/test_extensions_isolation.py -q --basetemp=$SCRATCH/bt-registre`
Expected: PASS.

- [ ] **Step 5: falsifier**

Remplacer `service.enforce_policy(ext)` dans `patch_extension` par `pass` : `test_require_refuses_reactivating…` et `test_require_refuses_a_module_change…` échouent. Restaurer.

- [ ] **Step 6: commit**

```bash
git add core/app/extensions/routes.py core/tests/test_extensions_signature.py
git commit -m "feat(core): revérification de la signature au patch d'une extension (adr 0047)"
```

---

### Task 5: lecteurs de l'état actif sous `require` et éditeur des montages `compose_ui`

**Files:**
- Modify: `core/app/extensions/repository.py` (`list_extensions`, `composable_extension_ids`, nouvelle `publisher_names`)
- Modify: `core/app/configs/widget_registry.py:51` (requête de `widget_catalog`)
- Modify: `core/app/security/service.py:77` (requête de `compute_csp_allowlist`)
- Modify: `core/app/mcp/tools/ui.py` (montages)
- Test: `core/tests/test_extensions_signature.py` (ajouts), `core/tests/test_mcp_tools_compose_ui.py`

**Interfaces:**
- Consumes: `signing.active_clause()`, `signing.publisher_name()`, `signing.key_id()` (Task 2).
- Produces: `repo.publisher_names(session: Session, *, tenant_id: str, ids: set[str]) -> dict[str, str | None]` ; chaque entrée `mounts` de `compose_ui` porte `"publisher": str | None`.

- [ ] **Step 1: écrire les tests de gating (ajouter à `test_extensions_signature.py`)**

```python
def _two_extensions(client, monkeypatch):
    """`acme.signed` (https://signed.example) et `acme.plain` (https://plain.example), actives
    et composables ; seule la première est signée."""
    key = _keys(monkeypatch, "acme")["acme"]
    signed = {**GAUGE_BODY, "id": "acme.signed", "moduleUrl": "https://signed.example/m.js"}
    plain = {**GAUGE_BODY, "id": "acme.plain", "moduleUrl": "https://plain.example/m.js"}
    assert client.post("/v1/extensions", json={**signed, "signature": _signature(signed, key)}).status_code == 201
    assert client.post("/v1/extensions", json=plain).status_code == 201
    for ext_id in ("acme.signed", "acme.plain"):
        assert _patch(client, {"composable": True}, ext_id).status_code == 200


def _readers(Session, tenant_id):
    from app.configs.widget_registry import widget_catalog
    from app.extensions.repository import composable_extension_ids
    from app.security.service import compute_csp_allowlist

    with Session() as s:
        return {
            "composable": composable_extension_ids(s, tenant_id=tenant_id),
            "catalog": {k for k in widget_catalog(s, tenant_id) if k.startswith("acme.")},
            "csp": {h for h in compute_csp_allowlist(s).sandbox_script_hosts if "example" in h},
        }


def test_require_treats_unsigned_extensions_as_disabled_in_every_reader(env, monkeypatch):
    _, client, Session = env
    _two_extensions(client, monkeypatch)
    with Session() as s:
        tenant_id = get_or_create_default_tenant(s).id
    both = {"acme.signed", "acme.plain"}
    assert {e["id"] for e in client.get("/v1/extensions").json()["extensions"]} == both
    assert _readers(Session, tenant_id) == {
        "composable": both,
        "catalog": both,
        "csp": {"https://signed.example", "https://plain.example"},
    }
    monkeypatch.setenv("CORE_EXTENSIONS_SIGNATURE_POLICY", "require")
    assert [e["id"] for e in client.get("/v1/extensions").json()["extensions"]] == ["acme.signed"]
    assert _readers(Session, tenant_id) == {
        "composable": {"acme.signed"},
        "catalog": {"acme.signed"},
        "csp": {"https://signed.example"},
    }
    # Révocation : la clé retirée, plus rien n'est actif ; la vue admin liste toujours tout.
    monkeypatch.setenv("CORE_EXTENSIONS_PUBLISHER_KEYS", "")
    assert client.get("/v1/extensions").json()["extensions"] == []
    assert _readers(Session, tenant_id)["composable"] == set()
    assert len(client.get("/v1/extensions?all=true").json()["extensions"]) == 2
```

- [ ] **Step 2: adapter et compléter les tests `compose_ui`**

Dans `core/tests/test_mcp_tools_compose_ui.py` :
1. Remplacer la signature du helper par `def _extension(app_client, *, composable: bool, enabled: bool = True, hosts=(), publisher_key_id=None):` et, après `ext.enabled = enabled`, ajouter `ext.publisher_key_id = publisher_key_id`.
2. Dans `test_extension_contacting_hosts_requires_a_confirmed_mount`, l'attendu devient :
```python
    assert result["mounts"] == [
        {
            "extensionId": "acme.gauge",
            "connectHosts": ["https://api.example.com"],
            "effects": [],
            "publisher": None,
        }
    ]
```
3. Ajouter :
```python
def test_mount_names_the_verified_publisher(app_client, monkeypatch):  # noqa: F811
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from app.extensions import signing

    raw = Ed25519PrivateKey.generate().public_key().public_bytes_raw()
    monkeypatch.setenv("CORE_EXTENSIONS_PUBLISHER_KEYS", f"acme={base64.b64encode(raw).decode()}")
    col = _collection(app_client, owner=app_client.mock_user, public=True, table="ext_ui_pub")
    _extension(
        app_client,
        composable=True,
        hosts=["https://api.example.com"],
        publisher_key_id=signing.key_id("acme", raw),
    )
    doc = _doc(col, widget="acme.gauge")
    doc["layout"]["items"][0]["props"] = {"max": 3}
    with app_client:
        result = call_tool(app_client, "compose_ui", {"document": doc})
    assert result["mounts"][0]["publisher"] == "acme"
```

- [ ] **Step 3: vérifier qu'ils échouent**

Run: `cd core && uv run pytest tests/test_extensions_signature.py::test_require_treats_unsigned_extensions_as_disabled_in_every_reader tests/test_mcp_tools_compose_ui.py -q --basetemp=$SCRATCH/bt-registre`
Expected: FAIL — sous `require`, `acme.plain` reste listé ; `mounts` sans clé `publisher`.

- [ ] **Step 4: implémenter**

`core/app/extensions/repository.py` : ajouter `from app.extensions import signing` aux imports, puis :
- dans `list_extensions`, remplacer `stmt = stmt.where(Extension.enabled.is_(True))` par `stmt = stmt.where(signing.active_clause())` ;
- dans `composable_extension_ids`, remplacer `Extension.enabled.is_(True),` par `signing.active_clause(),` ;
- ajouter en fin de fichier :
```python
def publisher_names(session: Session, *, tenant_id: str, ids: set[str]) -> dict[str, str | None]:
    """ADR 0047 : éditeur vérifié de chaque extension (panneau de montage `compose_ui`)."""
    if not ids:
        return {}
    rows = session.scalars(
        select(Extension).where(Extension.tenant_id == tenant_id, Extension.id.in_(ids))
    )
    return {ext.id: signing.publisher_name(ext) for ext in rows}
```

`core/app/configs/widget_registry.py` : ajouter `from app.extensions import signing` ; remplacer
`query = select(Extension).where(Extension.tenant_id == tenant_id, Extension.enabled.is_(True))` par
```python
    # ADR 0047 : sous `require`, une extension non signée est traitée comme désactivée.
    query = select(Extension).where(Extension.tenant_id == tenant_id, signing.active_clause())
```

`core/app/security/service.py` : ajouter `from app.extensions import signing` ; remplacer
`extensions = session.scalars(select(Extension).where(Extension.enabled.is_(True))).all()` par
```python
    # ADR 0047 : sous `require`, une extension non signée n'est pas servie, donc hors CSP.
    extensions = session.scalars(select(Extension).where(signing.active_clause())).all()
```

`core/app/mcp/tools/ui.py` : remplacer l'import `from app.extensions.repository import composable_extension_ids` par `from app.extensions.repository import composable_extension_ids, publisher_names` ; juste après `extensions = {t: e for t, e in catalog.items() if t in allowed}` ajouter :
```python
            publishers = publisher_names(session, tenant_id=user.tenant_id, ids=allowed)
```
et dans la construction des montages, le dictionnaire devient :
```python
                mounts.append(
                    {
                        "extensionId": ext_id,
                        "connectHosts": list(manifest.runtime.connectHosts),
                        "effects": effects,
                        "publisher": publishers.get(ext_id),
                    }
                )
```

- [ ] **Step 5: vérifier**

Run: `cd core && uv run pytest tests/test_extensions_signature.py tests/test_mcp_tools_compose_ui.py tests/test_copilot_ephemeral_ui.py tests/test_extensions_routes.py tests/test_extensions_repository.py -q --basetemp=$SCRATCH/bt-registre && uv run lint-imports`
Expected: PASS ; lint-imports sans contrat cassé (`app.configs`, `app.security`, `app.mcp` sont au-dessus d'`app.extensions`). Si `test_copilot_ephemeral_ui.py` compare des `mounts` exacts, y ajouter `"publisher": None` de la même façon.

- [ ] **Step 6: falsifier**

Dans `signing.active_clause`, remplacer `== "require"` par `== "never"` : le test de gating échoue sur les quatre lecteurs. Restaurer.

- [ ] **Step 7: commit**

```bash
git add core/app/extensions/repository.py core/app/configs/widget_registry.py \
  core/app/security/service.py core/app/mcp/tools/ui.py core/tests/test_extensions_signature.py \
  core/tests/test_mcp_tools_compose_ui.py
git commit -m "feat(core): extensions non signées inactives sous require, éditeur des montages (adr 0047)"
```

---

### Task 6: téléversement de paquet et état du registre

**Files:**
- Create: `core/app/extension_registry/__init__.py`, `core/app/extension_registry/routes.py`
- Modify: `core/app/extensions/repository.py` (nouvelle `extension_by_module_key`)
- Modify: `core/app/bootstrap/wiring.py:39` (import) et `:98` (montage)
- Modify: `core/pyproject.toml:299` (couche), liste `forbidden_modules` du contrat « leaf modules » (l.~586)
- Modify: `core/tests/fixtures/route_privileges.txt`, `docs/revue/inventaire-fonctionnalites.jsonl`
- Test: `core/tests/test_extension_registry_routes.py`

**Interfaces:**
- Consumes: `service.register`, `service.extension_json` (Task 3), `signing.publisher_keys`, `signing.signature_policy` (Task 2), `app.ingestion.routes.get_s3_client`, `app.ingestion.storage.ensure_uploads_bucket(client, bucket)`, `app.quotas.service.enforce_storage_quota(session, s3, *, tenant_id, bucket, key)`, `app.antivirus.scan_or_reject(chunks)`.
- Produces: `repo.extension_by_module_key(session: Session, *, tenant_id: str, module_object_key: str) -> Extension | None` ; dans `app.extension_registry.routes` : `router`, `MAX_MODULE_BYTES = 2 * 1024 * 1024`, `MAX_MANIFEST_CHARS = 64 * 1024`, `MODULES_PATH = "/v1/extensions/modules"`, `registry_origin() -> str`, `get_extensions_bucket() -> str`.

- [ ] **Step 1: écrire les tests**

`core/tests/test_extension_registry_routes.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""ADR 0047 : registre local d'extensions (paquet, lecture du module, état)."""

import base64
import hashlib
import json

import pytest
from botocore.exceptions import ClientError
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import db
from app.audit.models import AuditLog
from app.auth.dependency import get_current_user, get_current_user_optional
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.extensions import signing
from app.extensions.models import Extension
from app.extensions.schemas import ExtensionCreate
from app.extensions.service import extension_kwargs
from app.ingestion import routes as ingestion_routes
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

ORIGIN = "https://ext.example.test"
JS = b"customElements.define('gauge-extension-widget', class extends HTMLElement {});\n"
HEX = hashlib.sha384(JS).hexdigest()
SRI = "sha384-" + base64.b64encode(hashlib.sha384(JS).digest()).decode()
MANIFEST = {
    "id": "acme.gauge",
    "tag": "gauge-extension-widget",
    "label": "Jauge (extension)",
    "defaultSize": {"w": 2, "h": 2},
}


class _FakeS3Client:
    def __init__(self):
        self.objects: dict[str, bytes] = {}

    def create_bucket(self, Bucket):  # noqa: N803
        pass

    def put_bucket_cors(self, Bucket, CORSConfiguration):  # noqa: N803
        pass

    def put_object(self, Bucket, Key, Body, ContentType=None):  # noqa: N803
        self.objects[Key] = Body

    def delete_object(self, Bucket, Key):  # noqa: N803
        self.objects.pop(Key, None)

    def get_object(self, Bucket, Key):  # noqa: N803
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey", "Message": "nope"}}, "GetObject")
        data = self.objects[Key]

        class _Body:
            def read(self) -> bytes:
                return data

        return {"Body": _Body()}


@pytest.fixture()
def env(core_db, monkeypatch):
    monkeypatch.setenv("CORE_EXTENSIONS_REGISTRY_ORIGIN", ORIGIN)
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        admin = get_or_create_user(
            s, tenant_id=tenant.id, oidc_sub="a", username="admin", email=None,
            first_name="", last_name="", bootstrap_admin=True,
        )  # fmt: skip
        regular = get_or_create_user(
            s, tenant_id=tenant.id, oidc_sub="r", username="regular", email=None,
            first_name="", last_name="",
        )  # fmt: skip
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    fake_s3 = _FakeS3Client()
    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[ingestion_routes.get_s3_client] = lambda: fake_s3
    _as(app, admin)
    return app, TestClient(app), Session, tenant, admin, regular, fake_s3


def _as(app, user):
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_current_user_optional] = lambda: user


def _upload(client, manifest=None, module=JS, signature=None):
    data = {"manifest": json.dumps(MANIFEST if manifest is None else manifest)}
    if signature is not None:
        data["signature"] = signature
    return client.post(
        "/v1/extensions/packages",
        data=data,
        files={"module": ("widget.js", module, "text/javascript")},
    )


def test_registry_off_answers_404(env, monkeypatch):
    _, client, *_ = env
    monkeypatch.delenv("CORE_EXTENSIONS_REGISTRY_ORIGIN")
    response = _upload(client)
    assert (response.status_code, response.json()["code"]) == (404, "extension_registry_disabled")


def test_upload_requires_the_extensions_privilege(env):
    app, client, _, _, _, regular, fake_s3 = env
    _as(app, regular)
    assert _upload(client).status_code == 403
    assert fake_s3.objects == {}


def test_upload_stores_the_module_and_fixes_url_and_integrity(env):
    _, client, Session, tenant, _, _, fake_s3 = env
    response = _upload(client)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["moduleUrl"] == f"{ORIGIN}/v1/extensions/modules/{HEX}.js"
    assert body["integrity"] == SRI
    assert (body["signed"], body["isolation"]) == (False, "sandbox")
    assert fake_s3.objects == {f"{tenant.id}/{HEX}.js": JS}
    with Session() as s:
        assert s.scalars(select(Extension.module_object_key)).one() == f"{tenant.id}/{HEX}.js"
        payload = s.scalars(
            select(AuditLog.payload).where(AuditLog.action == "extension.create")
        ).one()
    assert payload["source"] == "package"


def test_module_over_the_cap_is_413_and_nothing_is_written(env, monkeypatch):
    _, client, Session, _, _, _, fake_s3 = env
    monkeypatch.setattr("app.extension_registry.routes.MAX_MODULE_BYTES", 32)
    response = _upload(client)
    assert (response.status_code, response.json()["code"]) == (413, "extension_module_too_large")
    assert fake_s3.objects == {}
    with Session() as s:
        assert s.scalars(select(Extension)).first() is None


@pytest.mark.parametrize("module", [b"", b"\xff\xfe\x00not utf-8"])
def test_empty_or_binary_module_is_refused(env, module):
    _, client, *_ = env
    response = _upload(client, module=module)
    assert (response.status_code, response.json()["code"]) == (422, "extension_module_invalid")


@pytest.mark.parametrize(
    "manifest",
    [
        {**MANIFEST, "moduleUrl": "https://evil.example/x.js"},
        {**MANIFEST, "integrity": SRI},
        {**MANIFEST, "tag": "no_dash"},
        ["not", "an", "object"],
    ],
)
def test_invalid_manifest_is_422(env, manifest):
    _, client, _, _, _, _, fake_s3 = env
    response = _upload(client, manifest=manifest)
    assert (response.status_code, response.json()["code"]) == (422, "validation_failed")
    assert fake_s3.objects == {}


def test_manifest_that_is_not_json_is_422(env):
    _, client, *_ = env
    response = client.post(
        "/v1/extensions/packages",
        data={"manifest": "{not json"},
        files={"module": ("widget.js", JS, "text/javascript")},
    )
    assert response.json()["code"] == "validation_failed"


def test_duplicate_id_is_409(env):
    _, client, *_ = env
    assert _upload(client).status_code == 201
    assert _upload(client).status_code == 409


def test_identical_module_is_shared_and_survives_a_deletion(env):
    _, client, _, tenant, _, _, fake_s3 = env
    assert _upload(client).status_code == 201
    assert _upload(client, manifest={**MANIFEST, "id": "acme.gauge2"}).status_code == 201
    assert list(fake_s3.objects) == [f"{tenant.id}/{HEX}.js"]
    assert client.delete("/v1/extensions/acme.gauge").status_code == 204
    assert f"{tenant.id}/{HEX}.js" in fake_s3.objects  # balayé plus tard s'il devient orphelin


def test_signed_package_reports_its_publisher(env, monkeypatch):
    _, client, *_ = env
    key = Ed25519PrivateKey.generate()
    raw = key.public_key().public_bytes_raw()
    monkeypatch.setenv("CORE_EXTENSIONS_PUBLISHER_KEYS", f"acme={base64.b64encode(raw).decode()}")
    model = ExtensionCreate.model_validate(
        {**MANIFEST, "moduleUrl": "https://anywhere.example/m.js", "integrity": SRI}
    )
    signature = signing.sign(Extension(**extension_kwargs(model)), key)
    response = _upload(client, signature=signature)
    assert (response.json()["signed"], response.json()["publisher"]) == (True, "acme")


def test_require_refuses_an_unsigned_package_before_storing(env, monkeypatch):
    _, client, _, _, _, _, fake_s3 = env
    monkeypatch.setenv("CORE_EXTENSIONS_SIGNATURE_POLICY", "require")
    assert _upload(client).json()["code"] == "extension_signature_required"
    assert fake_s3.objects == {}


def test_registry_info_for_admins(env, monkeypatch):
    app, client, _, _, _, regular, _ = env
    raw = Ed25519PrivateKey.generate().public_key().public_bytes_raw()
    monkeypatch.setenv("CORE_EXTENSIONS_PUBLISHER_KEYS", f"acme={base64.b64encode(raw).decode()}")
    info = client.get("/v1/extensions/registry").json()
    assert info == {
        "enabled": True,
        "origin": ORIGIN,
        "signaturePolicy": "warn",
        "maxModuleBytes": 2 * 1024 * 1024,
        "publishers": [{"name": "acme", "keyId": signing.key_id("acme", raw)}],
    }
    monkeypatch.delenv("CORE_EXTENSIONS_REGISTRY_ORIGIN")
    assert client.get("/v1/extensions/registry").json()["enabled"] is False
    _as(app, regular)
    assert client.get("/v1/extensions/registry").status_code == 403
```

- [ ] **Step 2: vérifier qu'ils échouent**

Run: `cd core && uv run pytest tests/test_extension_registry_routes.py -q --basetemp=$SCRATCH/bt-registre`
Expected: FAIL — 404/405 sur `/v1/extensions/packages` (route inexistante).

- [ ] **Step 3: dépôt**

Dans `core/app/extensions/repository.py`, ajouter :

```python
def extension_by_module_key(
    session: Session, *, tenant_id: str, module_object_key: str
) -> Extension | None:
    """ADR 0047 : une extension du tenant référence-t-elle cet objet du registre ?"""
    return session.scalars(
        select(Extension).where(
            Extension.tenant_id == tenant_id, Extension.module_object_key == module_object_key
        )
    ).first()
```

- [ ] **Step 4: paquet `app.extension_registry`**

`core/app/extension_registry/__init__.py` : une seule ligne `# SPDX-License-Identifier: Apache-2.0`.

`core/app/extension_registry/routes.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""ADR 0047 (R1) : registre local d'extensions, en préversion et éteint par défaut.

Le paquet est un manifeste JSON plus UN fichier JS (pas d'archive : ni bombe ni traversée de
chemin). Le cœur calcule le SRI, stocke l'objet `{tenant}/{sha384}.js` dans S3 et le sert, sous
la seule origine `CORE_EXTENSIONS_REGISTRY_ORIGIN` (jamais celle du shell). Comme app.mapicons
(D7), pas de présignation : le cœur doit lire tous les octets pour en calculer l'empreinte.
Couche haute (dépend du client S3 d'app.ingestion et des quotas) ; l'enregistrement lui-même est
`app.extensions.service.register`, partagé avec `POST /v1/extensions`."""

import base64
import hashlib
import json

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.antivirus import scan_or_reject
from app.auth.dependency import get_current_user
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.extensions import repository as repo
from app.extensions import service, signing
from app.extensions.schemas import ExtensionCreate
from app.ingestion.routes import get_s3_client
from app.ingestion.storage import ensure_uploads_bucket
from app.quotas.service import enforce_storage_quota
from app.roles.guards import RequirePrivilege
from app.roles.privileges import Privilege
from app.settings import get_settings

router = APIRouter()

MAX_MODULE_BYTES = 2 * 1024 * 1024
MAX_MANIFEST_CHARS = 64 * 1024
UPLOAD_CHUNK_BYTES = 64 * 1024
MODULES_PATH = "/v1/extensions/modules"
_CORE_SET_FIELDS = ("moduleUrl", "integrity", "signature")
_ADMIN = [Depends(RequirePrivilege(Privilege.ADMIN_EXTENSIONS_MANAGE.value))]


def registry_origin() -> str:
    return get_settings().core_extensions_registry_origin


def get_extensions_bucket() -> str:
    return get_settings().s3_extensions_bucket


def _require_registry() -> str:
    origin = registry_origin()
    if not origin:
        raise ApiError(
            404,
            ErrorCode.EXTENSION_REGISTRY_DISABLED,
            "extension registry is disabled (CORE_EXTENSIONS_REGISTRY_ORIGIN)",
        )
    return origin


def _read_bounded(file: UploadFile) -> bytes:
    """Par morceaux, abandon dès le dépassement (patron app.mapicons.routes._read_bounded)."""
    chunks: list[bytes] = []
    total = 0
    while chunk := file.file.read(UPLOAD_CHUNK_BYTES):
        total += len(chunk)
        if total > MAX_MODULE_BYTES:
            raise ApiError(
                413,
                ErrorCode.EXTENSION_MODULE_TOO_LARGE,
                f"module too large (limit {MAX_MODULE_BYTES} bytes)",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _manifest(raw: str) -> dict:
    if len(raw) > MAX_MANIFEST_CHARS:
        raise ApiError(422, ErrorCode.VALIDATION_FAILED, f"manifest over {MAX_MANIFEST_CHARS} characters")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ApiError(422, ErrorCode.VALIDATION_FAILED, "manifest is not valid JSON") from exc
    if not isinstance(data, dict):
        raise ApiError(422, ErrorCode.VALIDATION_FAILED, "manifest must be a JSON object")
    if forbidden := sorted(set(_CORE_SET_FIELDS) & data.keys()):
        raise ApiError(
            422,
            ErrorCode.VALIDATION_FAILED,
            f"manifest must not contain {', '.join(forbidden)}: set by the core (ADR 0047)",
        )
    return data


@router.post("/extensions/packages", status_code=201, dependencies=_ADMIN)
def upload_extension_package(
    manifest: str = Form(...),
    module: UploadFile = File(...),
    signature: str | None = Form(None),
    user=Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    s3_client=Depends(get_s3_client),
):
    origin = _require_registry()
    data = _manifest(manifest)
    raw = _read_bounded(module)
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        raw = b""
    if not raw:
        raise ApiError(
            422, ErrorCode.EXTENSION_MODULE_INVALID, "module must be non-empty UTF-8 JavaScript"
        )
    scan_or_reject((raw,))  # ADR 0045 : sans effet si ClamAV n'est pas configuré
    digest = hashlib.sha384(raw)
    name = f"{digest.hexdigest()}.js"
    try:
        body = ExtensionCreate.model_validate(
            {
                **data,
                "moduleUrl": f"{origin}{MODULES_PATH}/{name}",
                "integrity": "sha384-" + base64.b64encode(digest.digest()).decode("ascii"),
                "signature": signature,
            }
        )
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"]) or "manifest"
        raise ApiError(422, ErrorCode.VALIDATION_FAILED, f"{where}: {first['msg']}") from exc
    key = f"{user.tenant_id}/{name}"
    shared = repo.extension_by_module_key(session, tenant_id=user.tenant_id, module_object_key=key)
    ext = service.register(session, user=user, body=body, module_object_key=key)
    if shared is None:
        # Objet déjà référencé (contenu identique) : ni réécriture, ni quota — un refus de
        # quota supprimerait l'objet d'une autre extension.
        bucket = get_extensions_bucket()
        ensure_uploads_bucket(s3_client, bucket)
        s3_client.put_object(
            Bucket=bucket, Key=key, Body=raw, ContentType="text/javascript; charset=utf-8"
        )
        enforce_storage_quota(session, s3_client, tenant_id=user.tenant_id, bucket=bucket, key=key)
    return service.extension_json(ext)


@router.get("/extensions/registry", dependencies=_ADMIN)
def extension_registry_info() -> dict:
    origin = registry_origin()
    return {
        "enabled": bool(origin),
        "origin": origin or None,
        "signaturePolicy": signing.signature_policy(),
        "maxModuleBytes": MAX_MODULE_BYTES,
        "publishers": [
            {"name": name, "keyId": kid}
            for kid, (name, _) in sorted(signing.publisher_keys().items())
        ],
    }
```

- [ ] **Step 5: montage et couches**

`core/app/bootstrap/wiring.py` : ajouter l'import `from app.extension_registry import routes as extension_registry_routes` (bloc des imports `app.*`, `ruff check --fix` le place) et, juste après `v1_router.include_router(experimental(extensions_routes.router))` :

```python
    # ADR 0047 : registre local (préversion, toujours monté ; 404 tant que l'origine est vide).
    v1_router.include_router(experimental(extension_registry_routes.router))
```

`core/pyproject.toml` : dans la liste `layers`, juste après la ligne `    "app.mapicons",` (l.299), ajouter
```toml
    # ADR 0047 : registre local d'extensions ; au-dessus d'app.ingestion (client S3) et d'app.quotas.
    "app.extension_registry",
```
et dans `forbidden_modules` du contrat « leaf modules import no domain package », juste avant `    "app.extensions",` (l.~586), ajouter `    "app.extension_registry",`.

- [ ] **Step 6: contrats**

`core/tests/fixtures/route_privileges.txt` (trié) : insérer
```
GET /v1/extensions/registry admin.extensions.manage
```
à sa place alphabétique parmi les `GET`, et
```
POST /v1/extensions/packages admin.extensions.manage
```
juste après `POST /v1/extensions admin.extensions.manage`.

`docs/revue/inventaire-fonctionnalites.jsonl` : ajouter une ligne (JSON sur une seule ligne) :
```json
{"id": "extensibilite-registre-local-et-signature-des-extensions", "domaine": "Extensions et SDK", "fonctionnalite": "Registre local d'extensions (paquets téléversés) et signature des manifestes", "description": "ADR 0047, préversion éteinte par défaut. POST /v1/extensions/packages (manifeste JSON + un module JS, SRI calculé par le cœur, objet S3 {tenant}/{sha384}.js) ; GET /v1/extensions/registry (état, politique, clés d'éditeur) ; signature Ed25519 détachée vérifiée contre CORE_EXTENSIONS_PUBLISHER_KEYS, statut recalculé à la lecture, politique off/warn/require.", "preuve": ["core/app/extension_registry/routes.py", "core/app/extensions/signing.py", "core/app/extensions/service.py", "core/tests/test_extension_registry_routes.py", "core/tests/test_extensions_signature.py"], "surfaces": {"rest": ["GET /v1/extensions/registry", "POST /v1/extensions/packages"], "mcp": [], "shell": [], "autre": []}, "publiques": [], "priorite": "moyenne", "priorite_source": "manuel-sp-registre-extensions", "note_sp42": "Entrée créée par la Task 6 du plan 2026-12-24-sp-registre-extensions.", "note_sp42_date": "2026-12-24"}
```

- [ ] **Step 7: vérifier**

Run: `cd core && uv run pytest tests/test_extension_registry_routes.py tests/test_route_privileges_parity.py tests/test_openapi_contract.py tests/test_feature_inventory.py -q --basetemp=$SCRATCH/bt-registre && uv run lint-imports && uv run ruff check . && uv run ruff format --check .`
Expected: PASS (`test_health_floors_hold` peut être sauté localement s'il manque `coverage.xml` : c'est son comportement documenté). Si `test_experimental_is_exactly_flag_gated_plus_declared_previews` échoue, c'est que `experimental()` manque au montage.

- [ ] **Step 8: falsifier**

Déplacer `service.register(...)` **après** l'écriture S3 : `test_require_refuses_an_unsigned_package_before_storing` doit échouer (objet écrit). Restaurer.

- [ ] **Step 9: OpenAPI + types, commit**

Lancer les commandes « OpenAPI + types TS ». Expected : deux chemins nouveaux dans `core/openapi.json`.

```bash
git add core/app/extension_registry core/app/extensions/repository.py core/app/bootstrap/wiring.py \
  core/pyproject.toml core/tests/fixtures/route_privileges.txt docs/revue/inventaire-fonctionnalites.jsonl \
  core/tests/test_extension_registry_routes.py core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "feat(core): téléversement de paquets d'extension dans le registre local (adr 0047)"
```

---

### Task 7: lecture anonyme du module sous l'origine du registre

**Files:**
- Modify: `core/app/extension_registry/routes.py` (route GET)
- Modify: `core/tests/fixtures/anonymous_operations.txt`, `docs/revue/inventaire-fonctionnalites.jsonl` (entrée de la Task 6)
- Test: `core/tests/test_extension_registry_routes.py` (ajouts)

**Interfaces:**
- Consumes: `repo.extension_by_module_key`, `registry_origin()`, `get_extensions_bucket()`, `MODULES_PATH` (Task 6), `get_or_create_default_tenant(session)` (`app.tenants.repository`).
- Produces: `GET /v1/extensions/modules/{name}` (anonyme).

- [ ] **Step 1: écrire les tests (ajouter en fin de fichier)**

```python
HOST = {"host": "ext.example.test"}


def _anonymous(app):
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_current_user_optional, None)


def test_module_is_served_on_the_registry_host_with_script_headers(env):
    app, client, *_ = env
    assert _upload(client).status_code == 201
    _anonymous(app)
    response = client.get(f"/v1/extensions/modules/{HEX}.js", headers={**HOST, "Origin": "null"})
    assert response.status_code == 200
    assert response.content == JS
    assert response.headers["content-type"] == "text/javascript; charset=utf-8"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["access-control-allow-origin"] == "*"
    assert response.headers["cross-origin-resource-policy"] == "cross-origin"
    assert response.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert "set-cookie" not in response.headers


def test_module_is_never_served_on_another_host(env):
    app, client, *_ = env
    _upload(client)
    _anonymous(app)
    # Hôte du shell (le cœur y est joignable via /api) : jamais servi.
    for host in ("testserver", "geo.example.test", "ext.example.test.evil"):
        assert client.get(f"/v1/extensions/modules/{HEX}.js", headers={"host": host}).status_code == 404


@pytest.mark.parametrize("name", ["abc.js", HEX.upper() + ".js", HEX + ".mjs", "a" * 96 + ".js"])
def test_malformed_or_unknown_module_names_are_404(env, name):
    app, client, *_ = env
    _upload(client)
    _anonymous(app)
    assert client.get(f"/v1/extensions/modules/{name}", headers=HOST).status_code == 404


def test_missing_object_or_registry_off_is_404(env, monkeypatch):
    app, client, _, tenant, _, _, fake_s3 = env
    _upload(client)
    _anonymous(app)
    del fake_s3.objects[f"{tenant.id}/{HEX}.js"]
    assert client.get(f"/v1/extensions/modules/{HEX}.js", headers=HOST).status_code == 404
    monkeypatch.delenv("CORE_EXTENSIONS_REGISTRY_ORIGIN")
    assert client.get(f"/v1/extensions/modules/{HEX}.js", headers=HOST).status_code == 404
```

- [ ] **Step 2: vérifier qu'ils échouent**

Run: `cd core && uv run pytest tests/test_extension_registry_routes.py -q --basetemp=$SCRATCH/bt-registre`
Expected: FAIL — 404/405 pour le premier test (route absente).

- [ ] **Step 3: implémenter**

Dans `core/app/extension_registry/routes.py`, compléter les imports :

```python
import re
from urllib.parse import urlsplit

from botocore.exceptions import ClientError
from fastapi import Request, Response

from app.tenants.repository import get_or_create_default_tenant
```
(fusionner avec les imports existants : `from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile`), ajouter la constante `_MODULE_NAME = re.compile(r"[0-9a-f]{96}\.js")` sous `MODULES_PATH`, puis :

```python
_SCRIPT_HEADERS = {
    # La frame sandbox charge le module avec `Origin: null` et `crossorigin="anonymous"` (SRI).
    "Access-Control-Allow-Origin": "*",
    "Cross-Origin-Resource-Policy": "cross-origin",
    "X-Content-Type-Options": "nosniff",
    # Chemin adressé par le contenu : jamais réécrit.
    "Cache-Control": "public, max-age=31536000, immutable",
}


@router.get("/extensions/modules/{name}")
def get_extension_module(
    name: str,
    request: Request,
    session: Session = Depends(get_session, scope="function"),
    s3_client=Depends(get_s3_client),
) -> Response:
    """Anonyme. 404 hors de l'hôte du registre : le cœur est aussi joignable sous l'origine du
    shell (/api) ; y servir le module le rendrait chargeable par `script-src 'self'`."""
    origin = registry_origin()
    host = (request.headers.get("host") or "").lower()
    if not origin or host != urlsplit(origin).netloc or not _MODULE_NAME.fullmatch(name):
        raise ApiError(404, ErrorCode.NOT_FOUND, "not found")
    tenant_id = get_or_create_default_tenant(session).id  # ADR 0037 : une instance = un tenant
    key = f"{tenant_id}/{name}"
    if repo.extension_by_module_key(session, tenant_id=tenant_id, module_object_key=key) is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "not found")
    try:
        content = s3_client.get_object(Bucket=get_extensions_bucket(), Key=key)["Body"].read()
    except ClientError as exc:
        raise ApiError(404, ErrorCode.NOT_FOUND, "not found") from exc
    return Response(content, media_type="text/javascript", headers=_SCRIPT_HEADERS)
```

`core/tests/fixtures/anonymous_operations.txt` (trié) : insérer `GET /v1/extensions/modules/{name}` juste après `GET /v1/extensions`.

`docs/revue/inventaire-fonctionnalites.jsonl`, entrée `extensibilite-registre-local-et-signature-des-extensions` : `surfaces.rest` devient `["GET /v1/extensions/modules/{name}", "GET /v1/extensions/registry", "POST /v1/extensions/packages"]` et `publiques` devient `["GET /v1/extensions/modules/{name}"]`.

- [ ] **Step 4: vérifier**

Run: `cd core && uv run pytest tests/test_extension_registry_routes.py tests/test_openapi_contract.py tests/test_feature_inventory.py tests/test_security_headers.py -q --basetemp=$SCRATCH/bt-registre`
Expected: PASS.

- [ ] **Step 5: falsifier la garde `Host`**

Retirer `host != urlsplit(origin).netloc or ` de la condition : `test_module_is_never_served_on_another_host` doit échouer. Restaurer.

- [ ] **Step 6: OpenAPI + types, commit**

Lancer les commandes « OpenAPI + types TS ».

```bash
git add core/app/extension_registry/routes.py core/tests/test_extension_registry_routes.py \
  core/tests/fixtures/anonymous_operations.txt docs/revue/inventaire-fonctionnalites.jsonl \
  core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "feat(core): modules du registre servis sous leur seule origine dédiée (adr 0047)"
```

---

### Task 8: ramasse-orphelins, sauvegarde et câblage du déploiement

**Files:**
- Modify: `core/app/compliance/orphans.py` (docstring, imports, `_alive_extension_keys`, tuple de `sweep_orphan_job_objects`)
- Modify: `core/tests/test_compliance_orphans.py` (ajout)
- Modify: `deploy/backup/buckets.sh`, `scripts/audit/stack-reset.sh:17`
- Modify: `docker-compose.yml` (core l.282 et l.494 ; worker l.666 et l.675), `docker-compose.prod.yml` (core l.147 ; routeur Traefik près de l.162-173)
- Modify: `.env.example` (après `CORE_EXTENSIONS_TRUSTED_ORIGINS=` l.86 ; bloc des buckets l.191-202)
- Modify: `deploy/helm/geostudio/values.yaml` (l.67, l.175, `ingress:` l.268-274), `deploy/helm/geostudio/templates/ingress.yaml`
- Test: `core/tests/test_helm_chart.py` (ajout), `core/tests/test_deployability.py` (inchangé, doit passer)

**Interfaces:**
- Consumes: `Extension.module_object_key` (Task 1), `s3_extensions_bucket` (Task 2).
- Produces: bucket balayé, sauvegardé ; variables câblées ; `ingress.extensionsHost`.

- [ ] **Step 1: écrire les tests**

Dans `core/tests/test_compliance_orphans.py`, en fin de fichier :

```python
# --- ADR 0047 : bucket du registre local d'extensions ---
from app.extensions.models import Extension  # noqa: E402


def _extension(eid, key):
    return Extension(
        id=eid, tenant_id="t", owner_id="u", tag="x-gauge", label="J",
        module_url="https://ext.example/m.js", props=[], default_size={"w": 1, "h": 1},
        permissions={"collections": "all"}, module_object_key=key,
    )  # fmt: skip


def test_sweep_extension_bucket_keeps_referenced_modules(session, monkeypatch):
    monkeypatch.delenv("S3_EXTENSIONS_BUCKET", raising=False)
    session.add(_extension("acme.alive", "t/alive.js"))
    session.commit()
    s3 = FakeS3(
        {"geostudio-extensions": {"t/alive.js": OLD, "t/orphan.js": OLD, "t/new.js": FRESH}}
    )
    sweep_orphan_job_objects(session, s3, now=NOW)
    assert s3.deleted == [("geostudio-extensions", "t/orphan.js")]


def test_sweep_extension_bucket_skips_on_empty_reference_table(session):
    s3 = FakeS3({"geostudio-extensions": {"t/a.js": OLD}})
    assert sweep_orphan_job_objects(session, s3, now=NOW) == 0
```

Dans `core/tests/test_helm_chart.py`, en fin de fichier :

```python
def test_ingress_serves_the_extension_registry_host_only_when_set():
    """ADR 0047 : origine dédiée du registre, vers le cœur, chemin des modules seulement."""
    base = (
        "ingress.enabled=true",
        "ingress.host=geo.example",
        "ingress.apiHost=api.example",
        "ingress.tlsSecretName=tls",
    )

    def ingress(docs):
        return next(d for d in docs if d["kind"] == "Ingress")

    off = ingress(render(*base))
    assert [r["host"] for r in off["spec"]["rules"]] == ["geo.example", "api.example"]
    on = ingress(render(*base, "ingress.extensionsHost=ext.example"))
    rule = on["spec"]["rules"][2]
    assert rule["host"] == "ext.example"
    path = rule["http"]["paths"][0]
    assert path["path"] == "/v1/extensions/modules/"
    assert path["backend"]["service"]["name"].endswith("-core")
    assert "ext.example" in on["spec"]["tls"][0]["hosts"]
```

- [ ] **Step 2: vérifier qu'ils échouent**

Run: `cd core && uv run pytest tests/test_compliance_orphans.py tests/test_helm_chart.py -q --basetemp=$SCRATCH/bt-registre`
Expected: FAIL sur les deux nouveaux tests d'orphelins (rien supprimé) et sur le test Helm (2 règles seulement ; sauté si `helm` est absent — il tourne en CI avec `GEOSTUDIO_REQUIRE_HELM=1`).

- [ ] **Step 3: ramasse-orphelins**

`core/app/compliance/orphans.py` :
- docstring, après la ligne `- bucket mapicons : …` : ajouter `- bucket extensions : \`{tenant}/{sha384}.js\` ↔ \`Extension.module_object_key\` (ADR 0047) ;`
- import : `from app.extensions.models import Extension` (ordre alphabétique, après `app.export.models`) ;
- après `_alive_mapicon_keys` :
```python
def _alive_extension_keys(session: Session, keys: set[str]) -> set[str]:
    return set(
        session.scalars(
            select(Extension.module_object_key).where(Extension.module_object_key.in_(keys))
        )
    )
```
- dans `sweep_orphan_job_objects`, après `mapicons = get_settings().s3_mapicons_bucket` : `extensions = get_settings().s3_extensions_bucket` ; et après le tuple `(mapicons, "", _whole_key, _alive_mapicon_keys, MapIcon),` :
```python
        (extensions, "", _whole_key, _alive_extension_keys, Extension),
```

- [ ] **Step 4: sauvegarde et remise à zéro**

`deploy/backup/buckets.sh` : insérer la ligne `${S3_EXTENSIONS_BUCKET:-geostudio-extensions} \` juste avant `${S3_MAPICONS_BUCKET:-geostudio-mapicons} \`.

`scripts/audit/stack-reset.sh` l.17 : ajouter `geostudio-extensions` à la liste des buckets (après `geostudio-mapicons`).

- [ ] **Step 5: compose**

`docker-compose.yml`, service `core`, juste après `CORE_EXTENSIONS_TRUSTED_ORIGINS: ${CORE_EXTENSIONS_TRUSTED_ORIGINS:-}` (l.282) :
```yaml
      # ADR 0047 : registre local (origine https dédiée, vide = éteint) et signature des manifestes.
      CORE_EXTENSIONS_REGISTRY_ORIGIN: ${CORE_EXTENSIONS_REGISTRY_ORIGIN:-}
      CORE_EXTENSIONS_PUBLISHER_KEYS: ${CORE_EXTENSIONS_PUBLISHER_KEYS:-}
      CORE_EXTENSIONS_SIGNATURE_POLICY: ${CORE_EXTENSIONS_SIGNATURE_POLICY:-warn}
```
et après `S3_MAPICONS_BUCKET: geostudio-mapicons` (l.494) : `      S3_EXTENSIONS_BUCKET: geostudio-extensions`.

Service `worker`, juste après sa ligne `CORE_EXTENSIONS_TRUSTED_ORIGINS: ${CORE_EXTENSIONS_TRUSTED_ORIGINS:-}` (l.675) :
```yaml
      # ADR 0047 : la CSP calculée ici exclut, sous `require`, les extensions non signées.
      CORE_EXTENSIONS_PUBLISHER_KEYS: ${CORE_EXTENSIONS_PUBLISHER_KEYS:-}
      CORE_EXTENSIONS_SIGNATURE_POLICY: ${CORE_EXTENSIONS_SIGNATURE_POLICY:-warn}
```
et après sa ligne `S3_TILESET3D_BUCKET: geostudio-tileset3d` (l.666) : `      S3_EXTENSIONS_BUCKET: geostudio-extensions` (ramasse-orphelins, file `maintenance`).

`docker-compose.prod.yml`, service `core`, après `CORE_EXTENSIONS_TRUSTED_ORIGINS: ${CORE_EXTENSIONS_TRUSTED_ORIGINS:-}` (l.147) : les trois mêmes lignes que pour `core` ci-dessus. Dans les `labels` du service `core`, après le bloc `mcp-discovery` (l.169-173) :
```yaml
      # ADR 0047 : origine DÉDIÉE du registre local (jamais l'hôte du shell), chemin des modules
      # seulement, sans strip-api ; en-têtes de script posés par le cœur.
      - traefik.http.routers.extensions-registry.rule=Host(`${GEOSTUDIO_EXTENSIONS_HOST:-ext.invalid}`) && PathPrefix(`/v1/extensions/modules/`)
      - traefik.http.routers.extensions-registry.entrypoints=web
      - traefik.http.routers.extensions-registry.priority=10
      - traefik.http.routers.extensions-registry.service=core
      - traefik.http.routers.extensions-registry.middlewares=security-headers@docker,rate-limit@docker
```

- [ ] **Step 6: `.env.example`**

Après `CORE_EXTENSIONS_TRUSTED_ORIGINS=` (l.86) :
```bash

# ADR 0047 : registre local d'extensions (préversion, éteint par défaut). Origine https DÉDIÉE qui
# sert les modules téléversés : jamais celle du shell ni du cœur (refusée au démarrage). Compose
# prod : poser aussi GEOSTUDIO_EXTENSIONS_HOST (routeur Traefik) ; Helm : ingress.extensionsHost.
# La déclarer dans CORE_EXTENSIONS_TRUSTED_ORIGINS reviendrait à faire confiance à TOUS les paquets.
CORE_EXTENSIONS_REGISTRY_ORIGIN=
# GEOSTUDIO_EXTENSIONS_HOST=ext.example.org
# Clés publiques Ed25519 des éditeurs reconnus : nom=clé base64 (32 octets), séparées par des
# virgules ; plusieurs clés par nom pendant une rotation. Retirer une clé révoque ses signatures
# (redémarrer core et worker). Générer : core/scripts/sign_extension_package.py keygen.
CORE_EXTENSIONS_PUBLISHER_KEYS=
# off | warn (défaut : statut affiché, rien refusé) | require (extension non signée ni créée, ni
# activée, ni servie).
CORE_EXTENSIONS_SIGNATURE_POLICY=warn
```
Dans le bloc « Buckets fixés en dur dans docker-compose.yml », après la ligne `S3_MAPICONS_BUCKET` :
```bash
#   S3_EXTENSIONS_BUCKET=geostudio-extensions  (sauvegardé — registre local, ADR 0047)
```

- [ ] **Step 7: Helm**

`deploy/helm/geostudio/values.yaml` — après `CORE_EXTENSIONS_TRUSTED_ORIGINS: ""` (l.67) :
```yaml
  CORE_EXTENSIONS_REGISTRY_ORIGIN: ""   # ADR 0047 : origine https dédiée du registre (cf. ingress.extensionsHost) ; vide = éteint
  CORE_EXTENSIONS_PUBLISHER_KEYS: ""    # ADR 0047 : nom=clé Ed25519 base64, séparées par des virgules
  CORE_EXTENSIONS_SIGNATURE_POLICY: "warn"   # off | warn | require
```
après `S3_MAPICONS_BUCKET: "geostudio-mapicons"` (l.175) : `  S3_EXTENSIONS_BUCKET: "geostudio-extensions"` ; dans `ingress:`, après `apiHost: ""` :
```yaml
  extensionsHost: ""                # ADR 0047 : hôte dédié du registre d'extensions (vers le cœur) ; vide = pas de règle
```

`deploy/helm/geostudio/templates/ingress.yaml` — remplacer le bloc `tls:` par :
```yaml
  tls:
    - secretName: {{ .Values.ingress.tlsSecretName }}
      hosts:
        - {{ required "ingress.host" .Values.ingress.host | quote }}
        - {{ required "ingress.apiHost" .Values.ingress.apiHost | quote }}
        {{- with .Values.ingress.extensionsHost }}
        - {{ . | quote }}
        {{- end }}
```
et ajouter, après la règle `apiHost` (avant `{{- end }}` final) :
```yaml
    {{- with .Values.ingress.extensionsHost }}
    - host: {{ . | quote }}
      http:
        paths:
          - {path: /v1/extensions/modules/, pathType: Prefix, backend: {service: {name: {{ $fn }}-core, port: {number: 8200}}}}
    {{- end }}
```

- [ ] **Step 8: vérifier**

Run: `cd core && uv run pytest tests/test_compliance_orphans.py tests/test_helm_chart.py tests/test_deployability.py -q --basetemp=$SCRATCH/bt-registre && cd .. && docker compose -f docker-compose.yml config >/dev/null && echo compose-ok`
Expected: PASS et `compose-ok`. Si `test_every_compose_substitution_is_documented` ou `test_every_documented_env_var_is_wired_or_declared_inert` échoue sur `GEOSTUDIO_EXTENSIONS_HOST`, lire le message : la variable doit être documentée **non commentée** (`GEOSTUDIO_EXTENSIONS_HOST=`) si la garde l'exige — corriger `.env.example`, jamais la garde. Vérifier par valeur (piège n°2) :
`docker compose -f docker-compose.yml config | grep -n "CORE_EXTENSIONS_\|S3_EXTENSIONS_BUCKET"` doit montrer les variables sous `core` **et** `worker`.

- [ ] **Step 9: falsifier**

Retirer le tuple `extensions` de `sweep_orphan_job_objects` : `test_sweep_extension_bucket_keeps_referenced_modules` échoue. Retirer la ligne de `buckets.sh` : `test_backup_covers_every_bucket_the_core_uses` échoue. Restaurer les deux.

- [ ] **Step 10: commit**

```bash
git add core/app/compliance/orphans.py core/tests/test_compliance_orphans.py core/tests/test_helm_chart.py \
  deploy/backup/buckets.sh scripts/audit/stack-reset.sh docker-compose.yml docker-compose.prod.yml \
  .env.example deploy/helm/geostudio/values.yaml deploy/helm/geostudio/templates/ingress.yaml
git commit -m "feat(deploy): origine dédiée, bucket et réglages du registre d'extensions (adr 0047)"
```

---

### Task 9: outil d'éditeur et test croisé

**Files:**
- Create: `core/scripts/sign_extension_package.py`
- Test: `core/tests/test_sign_extension_package.py`

**Interfaces:**
- Consumes: `signing.sign` (Task 2), `service.extension_kwargs` (Task 3), `ExtensionCreate`, `Extension`.
- Produces: `keygen(name: str, out: Path) -> str` (ligne `nom=clé publique`), `sign_package(private_key_b64: str, manifest: dict, module: bytes) -> str`, `integrity_of(module: bytes) -> str`, `main(argv: list[str] | None = None) -> int`.

- [ ] **Step 1: écrire le test croisé**

```python
# SPDX-License-Identifier: Apache-2.0
"""ADR 0047 : l'outil d'éditeur signe ce que le cœur vérifie (test croisé, sans recopie)."""

import json

import pytest

from scripts.sign_extension_package import integrity_of, keygen, main, sign_package
from tests.test_extension_registry_routes import JS, MANIFEST, SRI, _upload, env  # noqa: F401


def test_integrity_matches_the_core():
    assert integrity_of(JS) == SRI


def test_keygen_writes_a_private_key_file_and_prints_the_operator_line(tmp_path):
    out = tmp_path / "acme.key"
    line = keygen("acme", out)
    assert line.startswith("acme=") and len(line) == len("acme=") + 44
    assert oct(out.stat().st_mode & 0o777) == "0o600"
    with pytest.raises(SystemExit):
        main(["keygen", "--name", "acme", "--out", str(out)])  # refuse d'écraser


def test_a_package_signed_by_the_tool_is_verified_by_the_core(env, monkeypatch, tmp_path):  # noqa: F811
    _, client, *_ = env
    key_file = tmp_path / "acme.key"
    monkeypatch.setenv("CORE_EXTENSIONS_PUBLISHER_KEYS", keygen("acme", key_file))
    signature = sign_package(key_file.read_text().strip(), MANIFEST, JS)
    response = _upload(client, signature=signature)
    assert response.status_code == 201, response.text
    assert (response.json()["signed"], response.json()["publisher"]) == (True, "acme")


def test_cli_sign_prints_the_signature(tmp_path, capsys):
    key_file = tmp_path / "acme.key"
    keygen("acme", key_file)
    (tmp_path / "manifest.json").write_text(json.dumps(MANIFEST))
    (tmp_path / "widget.js").write_bytes(JS)
    assert main(["sign", "--key", str(key_file), "--manifest", str(tmp_path / "manifest.json"),
                 "--module", str(tmp_path / "widget.js")]) == 0  # fmt: skip
    printed = capsys.readouterr().out.strip()
    assert printed == sign_package(key_file.read_text().strip(), MANIFEST, JS)
```

- [ ] **Step 2: vérifier qu'il échoue**

Run: `cd core && uv run pytest tests/test_sign_extension_package.py -q --basetemp=$SCRATCH/bt-registre`
Expected: FAIL — `ModuleNotFoundError: No module named 'scripts.sign_extension_package'`.

- [ ] **Step 3: écrire l'outil**

`core/scripts/sign_extension_package.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""ADR 0047 : outil d'éditeur — clé Ed25519 et signature d'un paquet d'extension.

Réutilise la normalisation et la canonisation du cœur (aucune recopie, donc aucune dérive) :

    cd core && PYTHONPATH=. uv run python scripts/sign_extension_package.py keygen \\
        --name acme --out acme.key
    cd core && PYTHONPATH=. uv run python scripts/sign_extension_package.py sign \\
        --key acme.key --manifest manifest.json --module widget.js

`keygen` écrit la clé privée (base64 de 32 octets, droits 0600, jamais écrasée) et affiche la
ligne `nom=clé publique` à transmettre à l'opérateur (CORE_EXTENSIONS_PUBLISHER_KEYS). `sign`
affiche la signature base64 à joindre au paquet (champ `signature`). `moduleUrl` n'étant pas
signé, la même signature vaut pour un module hébergé par le registre ou chez l'éditeur."""

import argparse
import base64
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.extensions import signing
from app.extensions.models import Extension
from app.extensions.schemas import ExtensionCreate
from app.extensions.service import extension_kwargs

_PLACEHOLDER_URL = "https://registry.invalid/module.js"  # moduleUrl n'est pas signé (spec § 5.1)


def integrity_of(module: bytes) -> str:
    return "sha384-" + base64.b64encode(hashlib.sha384(module).digest()).decode("ascii")


def keygen(name: str, out: Path) -> str:
    key = Ed25519PrivateKey.generate()
    out.write_text(base64.b64encode(key.private_bytes_raw()).decode("ascii") + "\n")
    out.chmod(0o600)
    public = base64.b64encode(key.public_key().public_bytes_raw()).decode("ascii")
    return f"{name}={public}"


def sign_package(private_key_b64: str, manifest: dict[str, Any], module: bytes) -> str:
    body = ExtensionCreate.model_validate(
        {
            **{k: v for k, v in manifest.items() if k != "signature"},
            "moduleUrl": manifest.get("moduleUrl", _PLACEHOLDER_URL),
            "integrity": integrity_of(module),
        }
    )
    key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(private_key_b64))
    return signing.sign(Extension(**extension_kwargs(body)), key)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Clé et signature d'un paquet d'extension.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    gen = sub.add_parser("keygen")
    gen.add_argument("--name", required=True)
    gen.add_argument("--out", type=Path, required=True)
    sig = sub.add_parser("sign")
    sig.add_argument("--key", type=Path, required=True)
    sig.add_argument("--manifest", type=Path, required=True)
    sig.add_argument("--module", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.cmd == "keygen":
        if args.out.exists():
            parser.error(f"{args.out} exists: refusing to overwrite a private key")
        print(keygen(args.name, args.out))
    else:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        print(sign_package(args.key.read_text().strip(), manifest, args.module.read_bytes()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: vérifier**

Run: `cd core && uv run pytest tests/test_sign_extension_package.py -q --basetemp=$SCRATCH/bt-registre && uv run ruff check scripts/sign_extension_package.py && PYTHONPATH=. uv run python scripts/sign_extension_package.py --help`
Expected: PASS ; ruff propre ; l'aide liste `keygen` et `sign`.

- [ ] **Step 5: falsifier**

Dans `sign_package`, remplacer `extension_kwargs(body)` par `{**extension_kwargs(body), "label": "x"}` : le test croisé échoue (`extension_signature_invalid`). Restaurer.

- [ ] **Step 6: commit**

```bash
git add core/scripts/sign_extension_package.py core/tests/test_sign_extension_package.py
git commit -m "feat(core): outil d'éditeur pour signer un paquet d'extension (adr 0047)"
```

---

### Task 10: couche API du shell

**Files:**
- Modify: `shell/src/api/types/identity.ts` (`ExtensionManifest`, `ExtensionCreateInput`, nouveaux types après `AdminExtension` l.289)
- Modify: `shell/src/api/types/itemClient.ts` (après `deleteExtension(id: string): Promise<void>;` l.~178, imports en tête)
- Modify: `shell/src/api/partialItemClient.ts` (après `deleteExtension: "method",`)
- Modify: `shell/src/api/itemClient.ts` (liste `lazyDomain` des extensions, après `"deleteExtension",`)
- Modify: `shell/src/api/domains/extensionsAdminTools.ts`, `shell/src/api/domains/extensionsAdminTools.hooks.ts`
- Modify: `shell/src/test/msw/handlers.ts` (handler par défaut)
- Test: `shell/src/api/itemClient.admin.test.ts` (ajouts)

**Interfaces:**
- Consumes: OpenAPI régénérée (Tasks 3, 6, 7).
- Produces : types `ExtensionRegistryInfo`, `ExtensionPackageInput` ; `ExtensionManifest.publisher?: string | null`, `ExtensionManifest.signed?: boolean`, `ExtensionCreateInput.signature?: string` ; `ItemClient.getExtensionRegistry?(): Promise<ExtensionRegistryInfo>`, `ItemClient.uploadExtensionPackage?(input: ExtensionPackageInput): Promise<void>` ; hooks `useExtensionRegistry()`, `useUploadExtensionPackage()`.

- [ ] **Step 1: écrire les tests**

En fin de `shell/src/api/itemClient.admin.test.ts` (ajouter aux imports existants ce qui manque : `http`, `HttpResponse` de `msw`, `server` de `../test/msw/server`, `createItemClient` de `./itemClient`, `expect`, `test` de `vitest`) :

```ts
test("ADR 0047 : getExtensionRegistry lit l'état du registre", async () => {
  const info = {
    enabled: true,
    origin: "https://ext.example.org",
    signaturePolicy: "warn",
    maxModuleBytes: 2097152,
    publishers: [{ name: "acme", keyId: "acme/0123456789abcdef" }],
  };
  server.use(http.get("https://core.test/v1/extensions/registry", () => HttpResponse.json(info)));
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  expect(await client.getExtensionRegistry?.()).toEqual(info);
});

test("ADR 0047 : uploadExtensionPackage envoie un multipart (manifeste, module, signature)", async () => {
  let contentType: string | null = null;
  let body = "";
  server.use(
    http.post("https://core.test/v1/extensions/packages", async ({ request }) => {
      contentType = request.headers.get("content-type");
      body = await request.text();
      return HttpResponse.json({ id: "acme.gauge" }, { status: 201 });
    }),
  );
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  await client.uploadExtensionPackage?.({
    manifest: '{"id":"acme.gauge"}',
    module: new File(["export {};"], "widget.js", { type: "text/javascript" }),
    signature: "c2ln",
  });
  expect(contentType).toMatch(/^multipart\/form-data; boundary=/);
  expect(body).toContain('name="manifest"');
  expect(body).toContain('{"id":"acme.gauge"}');
  expect(body).toContain('name="module"; filename="widget.js"');
  expect(body).toContain('name="signature"');
});

test("ADR 0047 : une erreur du registre garde son code RFC 7807", async () => {
  server.use(
    http.post("https://core.test/v1/extensions/packages", () =>
      HttpResponse.json(
        { title: "x", status: 422, detail: "x", code: "extension_signature_invalid" },
        { status: 422, headers: { "Content-Type": "application/problem+json" } },
      ),
    ),
  );
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  const error = await client
    .uploadExtensionPackage?.({ manifest: "{}", module: new File(["x"], "w.js") })
    .catch((e: unknown) => e);
  expect(error).toMatchObject({ code: "extension_signature_invalid" });
});
```

- [ ] **Step 2: vérifier qu'ils échouent**

Run: `cd shell && npx vitest run src/api/itemClient.admin.test.ts`
Expected: FAIL — `getExtensionRegistry` / `uploadExtensionPackage` indéfinis (résultat `undefined`) et erreur tsc sur les propriétés inconnues.

- [ ] **Step 3: types**

`shell/src/api/types/identity.ts` — dans `ExtensionManifest`, après `capabilities?: …` :
```ts
  /** ADR 0047 : éditeur vérifié (nom de la clé déclarée par l'opérateur) ou null. */
  publisher?: string | null;
  /** ADR 0047 : statut recalculé à la lecture contre les clés courantes de l'opérateur. */
  signed?: boolean;
```
dans `ExtensionCreateInput`, après `capabilities?: …` :
```ts
  /** ADR 0047 : signature Ed25519 de l'éditeur (base64), facultative. */
  signature?: string;
```
après `export type AdminExtension = …` :
```ts
/** `GET /extensions/registry` (ADR 0047) : état du registre local et de la signature. */
export type ExtensionRegistryInfo = {
  enabled: boolean;
  origin: string | null;
  signaturePolicy: "off" | "warn" | "require";
  maxModuleBytes: number;
  publishers: Array<{ name: string; keyId: string }>;
};

/** `POST /extensions/packages` (ADR 0047) : manifeste sans moduleUrl/integrity, un module JS. */
export type ExtensionPackageInput = { manifest: string; module: File; signature?: string };
```

`shell/src/api/types/itemClient.ts` — ajouter `ExtensionPackageInput` et `ExtensionRegistryInfo` à l'import de `./identity` (même bloc que `ExtensionCreateInput`), et après `deleteExtension(id: string): Promise<void>;` :
```ts
  /** ADR 0047 : état du registre local et de la politique de signature (admin). */
  getExtensionRegistry?(): Promise<ExtensionRegistryInfo>;
  /** ADR 0047 : téléverse un paquet (manifeste + module) dans le registre local. */
  uploadExtensionPackage?(input: ExtensionPackageInput): Promise<void>;
```

`shell/src/api/partialItemClient.ts` — après `deleteExtension: "method",` :
```ts
  getExtensionRegistry: "optional",
  uploadExtensionPackage: "optional",
```

`shell/src/api/itemClient.ts` — dans la liste du `lazyDomain` des extensions, après `"deleteExtension",` :
```ts
        "getExtensionRegistry",
        "uploadExtensionPackage",
```

- [ ] **Step 4: méthodes et hooks**

`shell/src/api/domains/extensionsAdminTools.ts` — ajouter `ExtensionPackageInput`, `ExtensionRegistryInfo` à l'import de `../types` ; ajouter `| "getExtensionRegistry"` et `| "uploadExtensionPackage"` au `Pick` ; après la méthode `deleteExtension` :
```ts
    async getExtensionRegistry(): Promise<ExtensionRegistryInfo> {
      return request<ExtensionRegistryInfo>("GET", "/extensions/registry");
    },

    async uploadExtensionPackage(input: ExtensionPackageInput): Promise<void> {
      // Multipart, patron uploadMapIcon : `request()` sérialise en JSON, donc fetch direct ; pas
      // de Content-Type manuel, la plateforme pose le boundary.
      const form = new FormData();
      form.append("manifest", input.manifest);
      form.append("module", input.module);
      if (input.signature) form.append("signature", input.signature);
      await ensureOk(await authFetch(`${coreUrl}/extensions/packages`, { method: "POST", body: form }));
    },
```

`shell/src/api/domains/extensionsAdminTools.hooks.ts` — ajouter `ExtensionPackageInput` à l'import de `../types`, puis :
```ts
/** ADR 0047 : état du registre (null si le client ne l'implémente pas : registre masqué). */
export function useExtensionRegistry() {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: ["extensions", "registry"],
    queryFn: () => client.getExtensionRegistry?.() ?? Promise.resolve(null),
  });
}

export function useUploadExtensionPackage() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: ExtensionPackageInput) => {
      if (!client.uploadExtensionPackage) throw new Error("uploadExtensionPackage unavailable");
      return client.uploadExtensionPackage(input);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["extensions"] });
    },
  });
}
```

`shell/src/test/msw/handlers.ts` — ajouter au tableau `handlers` (registre éteint par défaut, évite des requêtes non gérées dans les tests de page existants) :
```ts
  http.get(`${CORE}/extensions/registry`, () =>
    HttpResponse.json({
      enabled: false,
      origin: null,
      signaturePolicy: "warn",
      maxModuleBytes: 2097152,
      publishers: [],
    }),
  ),
```

- [ ] **Step 5: vérifier**

Run: `cd shell && npx vitest run src/api && npx tsc --noEmit && npm run lint`
Expected: PASS, aucune erreur tsc (dont `dtoParity.types.ts` : `signature` existe côté cœur depuis la Task 3), lint propre.

- [ ] **Step 6: commit**

```bash
git add shell/src/api shell/src/test/msw/handlers.ts
git commit -m "feat(shell): client du registre d'extensions et statut de signature (adr 0047)"
```

---

### Task 11: interface d'administration et panneau de montage

**Files:**
- Modify: `shell/src/pages/AdminExtensionsPage.tsx`
- Modify: `shell/src/builder/copilot/ephemeralUi.ts:89-94` (`EphemeralMount`), `shell/src/builder/copilot/CopilotChat.tsx:238` (fonction `gate`)
- Modify: `shell/src/i18n/domains/integrations.ts`, `shell/src/i18n/en/integrations.ts`, `shell/src/i18n/domains/automation.ts`, `shell/src/i18n/en/automation.ts`
- Test: `shell/src/pages/AdminExtensionsPage.test.tsx`, `shell/src/builder/copilot/CopilotChatEphemeral.test.tsx`

**Interfaces:**
- Consumes: `useExtensionRegistry`, `useUploadExtensionPackage` (Task 10), `ExtensionManifest.publisher/signed`.
- Produces: UI de la spec § 11.

- [ ] **Step 1: écrire les tests de page**

En fin de `shell/src/pages/AdminExtensionsPage.test.tsx` (le fichier importe déjà `http`, `HttpResponse`, `server`, `render`, `screen`, `waitFor`, `userEvent`, `Harness`) :

```tsx
function registry(over: Record<string, unknown> = {}) {
  return http.get("https://core.test/v1/extensions/registry", () =>
    HttpResponse.json({
      enabled: true,
      origin: "https://ext.example.org",
      signaturePolicy: "warn",
      maxModuleBytes: 2097152,
      publishers: [{ name: "acme", keyId: "acme/0123456789abcdef" }],
      ...over,
    }),
  );
}

const ROW = {
  tag: "gauge-extension-widget",
  moduleUrl: "https://example.com/gauge.js",
  props: [],
  events: [],
  actions: [],
  defaultSize: { w: 2, h: 2 },
  permissions: { collections: "all" },
  enabled: true,
  composable: false,
};

function extensions() {
  return http.get("https://core.test/v1/extensions", () =>
    HttpResponse.json({
      extensions: [
        { ...ROW, id: "acme.signed", label: "Signée", publisher: "acme", signed: true },
        { ...ROW, id: "acme.plain", label: "Simple", publisher: null, signed: false },
      ],
    }),
  );
}

test("ADR 0047 : badge éditeur vérifié / non signé sous la politique warn", async () => {
  server.use(registry(), extensions());
  render(<Harness />);
  expect(await screen.findByText("Éditeur vérifié : acme")).toBeInTheDocument();
  expect(screen.getByText("Non signé")).toBeInTheDocument();
  expect(screen.getByRole("columnheader", { name: "Éditeur" })).toBeInTheDocument();
});

test("ADR 0047 : politique off, colonne éditeur masquée", async () => {
  server.use(registry({ signaturePolicy: "off" }), extensions());
  render(<Harness />);
  await screen.findByText("Signée");
  expect(screen.queryByRole("columnheader", { name: "Éditeur" })).toBeNull();
  expect(screen.queryByText("Non signé")).toBeNull();
});

test("ADR 0047 : le formulaire de paquet n'apparaît que si le registre est allumé", async () => {
  server.use(registry({ enabled: false }), extensions());
  const { unmount } = render(<Harness />);
  await screen.findByText("Signée");
  expect(screen.queryByRole("heading", { name: "Téléverser un paquet" })).toBeNull();
  unmount();
  server.use(registry());
  render(<Harness />);
  expect(await screen.findByRole("heading", { name: "Téléverser un paquet" })).toBeInTheDocument();
});

test("ADR 0047 : téléversement multipart puis message de succès", async () => {
  let body = "";
  server.use(
    registry(),
    extensions(),
    http.post("https://core.test/v1/extensions/packages", async ({ request }) => {
      body = await request.text();
      return HttpResponse.json({ id: "acme.gauge" }, { status: 201 });
    }),
  );
  render(<Harness />);
  await userEvent.click(await screen.findByLabelText("Manifeste du paquet (JSON)"));
  await userEvent.paste('{"id":"acme.gauge"}');
  await userEvent.upload(
    screen.getByLabelText("Module JavaScript"),
    new File(["export {};"], "widget.js", { type: "text/javascript" }),
  );
  await userEvent.click(screen.getByRole("button", { name: "Téléverser le paquet" }));
  expect(await screen.findByText("Paquet enregistré.")).toBeInTheDocument();
  expect(body).toContain('{"id":"acme.gauge"}');
  expect(body).toContain('filename="widget.js"');
});

test("ADR 0047 : une signature refusée affiche le message dédié (par code)", async () => {
  server.use(
    registry(),
    extensions(),
    http.post("https://core.test/v1/extensions/packages", () =>
      HttpResponse.json(
        { title: "x", status: 422, detail: "x", code: "extension_signature_invalid" },
        { status: 422, headers: { "Content-Type": "application/problem+json" } },
      ),
    ),
  );
  render(<Harness />);
  await userEvent.click(await screen.findByLabelText("Manifeste du paquet (JSON)"));
  await userEvent.paste("{}");
  await userEvent.upload(screen.getByLabelText("Module JavaScript"), new File(["x"], "w.js"));
  await userEvent.click(screen.getByRole("button", { name: "Téléverser le paquet" }));
  expect(
    await screen.findByText(
      "Signature refusée : aucune clé d'éditeur déclarée par l'opérateur ne la vérifie.",
    ),
  ).toBeInTheDocument();
});
```

Dans `shell/src/builder/copilot/CopilotChatEphemeral.test.tsx`, dans le `describe` qui définit `mount` et `askGauge`, ajouter :

```tsx
  it("ADR 0047 : nomme l'éditeur vérifié, ou le dit non vérifié", async () => {
    const { region, view } = await askGauge([], [{ ...mount, publisher: "acme" }]);
    await within(region).findByRole("button", { name: MOUNT });
    expect(within(region).getByText("Éditeur vérifié : acme")).toBeInTheDocument();
    view.unmount();
    const second = await askGauge([], [mount]);
    await within(second.region).findByRole("button", { name: MOUNT });
    expect(within(second.region).getByText("Éditeur non vérifié")).toBeInTheDocument();
  });
```

- [ ] **Step 2: vérifier qu'ils échouent**

Run: `cd shell && npx vitest run src/pages/AdminExtensionsPage.test.tsx src/builder/copilot/CopilotChatEphemeral.test.tsx`
Expected: FAIL — textes « Éditeur vérifié : acme », « Téléverser un paquet », « Éditeur non vérifié » introuvables.

- [ ] **Step 3: i18n**

`shell/src/i18n/domains/integrations.ts`, après `"extensions.integrityMissing": "Sans intégrité",` :
```ts
  "extensions.columnPublisher": "Éditeur",
  "extensions.publisherVerified": "Éditeur vérifié : {name}",
  "extensions.publisherUnsigned": "Non signé",
  "extensions.packageTitle": "Téléverser un paquet",
  "extensions.packageHelp":
    "Manifeste sans « moduleUrl » ni « integrity » (le cœur les calcule) et un seul fichier JavaScript, servi par l'instance. La signature, facultative, vient de l'éditeur : elle prouve qui a publié le module, pas son innocuité (il reste isolé en sandbox).",
  "extensions.packageManifestLabel": "Manifeste du paquet (JSON)",
  "extensions.packageModuleLabel": "Module JavaScript",
  "extensions.packageSignatureLabel": "Signature de l'éditeur (facultative)",
  "extensions.packageButton": "Téléverser le paquet",
  "extensions.packageSaved": "Paquet enregistré.",
  "extensions.packageError": "Échec du téléversement du paquet.",
  "extensions.moduleTooLarge": "Module trop volumineux pour le registre.",
  "extensions.moduleInvalid": "Module refusé : fichier vide ou qui n'est pas du texte UTF-8.",
  "extensions.signatureInvalid":
    "Signature refusée : aucune clé d'éditeur déclarée par l'opérateur ne la vérifie.",
  "extensions.signatureRequired":
    "Politique « require » de l'opérateur : une extension non signée ne peut être ni créée ni activée.",
  "extensions.registryUrlReserved":
    "Cette URL appartient au registre local : passez par le téléversement de paquet.",
  "extensions.registryDisabled": "Le registre local est éteint (CORE_EXTENSIONS_REGISTRY_ORIGIN).",
```
`shell/src/i18n/en/integrations.ts`, après `"extensions.integrityMissing": "No integrity",` :
```ts
  "extensions.columnPublisher": "Publisher",
  "extensions.publisherVerified": "Verified publisher: {name}",
  "extensions.publisherUnsigned": "Unsigned",
  "extensions.packageTitle": "Upload a package",
  "extensions.packageHelp":
    "A manifest without “moduleUrl” or “integrity” (the core computes them) and a single JavaScript file, served by this instance. The optional signature comes from the publisher: it proves who published the module, not that it is harmless (it stays sandboxed).",
  "extensions.packageManifestLabel": "Package manifest (JSON)",
  "extensions.packageModuleLabel": "JavaScript module",
  "extensions.packageSignatureLabel": "Publisher signature (optional)",
  "extensions.packageButton": "Upload the package",
  "extensions.packageSaved": "Package registered.",
  "extensions.packageError": "Package upload failed.",
  "extensions.moduleTooLarge": "Module too large for the registry.",
  "extensions.moduleInvalid": "Module refused: empty file or not UTF-8 text.",
  "extensions.signatureInvalid": "Signature refused: no publisher key declared by the operator verifies it.",
  "extensions.signatureRequired":
    "Operator policy “require”: an unsigned extension can be neither created nor enabled.",
  "extensions.registryUrlReserved": "This URL belongs to the local registry: upload a package instead.",
  "extensions.registryDisabled": "The local registry is off (CORE_EXTENSIONS_REGISTRY_ORIGIN).",
```
`shell/src/i18n/domains/automation.ts`, après `"copilot.mountExtensionEffects": "Peut : {effects}",` :
```ts
  "copilot.mountExtensionPublisher": "Éditeur vérifié : {name}",
  "copilot.mountExtensionUnsigned": "Éditeur non vérifié",
```
`shell/src/i18n/en/automation.ts`, après `"copilot.mountExtensionEffects": "Can: {effects}",` :
```ts
  "copilot.mountExtensionPublisher": "Verified publisher: {name}",
  "copilot.mountExtensionUnsigned": "Unverified publisher",
```

- [ ] **Step 4: panneau de montage**

`shell/src/builder/copilot/ephemeralUi.ts` — dans `EphemeralMount`, après `mountToken: string;` :
```ts
  /** ADR 0047 : éditeur vérifié par le cœur ; absent ou null = non vérifié (non exigé par isMount). */
  publisher?: string | null;
```
`shell/src/builder/copilot/CopilotChat.tsx` — dans `gate`, juste après `<p id={promptId}>…</p>` :
```tsx
        <p className="text-ink-2">
          {mount.publisher
            ? t("copilot.mountExtensionPublisher", { name: mount.publisher })
            : t("copilot.mountExtensionUnsigned")}
        </p>
```

- [ ] **Step 5: page d'administration**

`shell/src/pages/AdminExtensionsPage.tsx` :
1. Imports : ajouter `useExtensionRegistry`, `useUploadExtensionPackage` à l'import de `../api/hooks`.
2. Remplacer `extensionErrorMessage` par :
```tsx
// Revue T13 : un message d'erreur se reconnaît à son `code`, jamais au `detail` (traduit).
const EXTENSION_ERROR_KEYS: Partial<Record<string, Parameters<typeof t>[0]>> = {
  extension_integrity_required: "extensions.integrityRequired",
  extension_trusted_origin_not_allowed: "extensions.trustedOriginNotAllowed",
  // ADR 0047
  extension_module_too_large: "extensions.moduleTooLarge",
  extension_module_invalid: "extensions.moduleInvalid",
  extension_signature_invalid: "extensions.signatureInvalid",
  extension_signature_required: "extensions.signatureRequired",
  extension_registry_url_reserved: "extensions.registryUrlReserved",
  extension_registry_disabled: "extensions.registryDisabled",
};

function extensionErrorMessage(err: unknown, fallback: string): string {
  const key = err instanceof ApiError && err.code ? EXTENSION_ERROR_KEYS[err.code] : undefined;
  return key ? t(key) : apiErrorMessage(err, fallback);
}
```
3. Ajouter, avant `export function AdminExtensionsPage()` :
```tsx
// ADR 0047 : paquet = manifeste (sans moduleUrl/integrity) + un module JS ; le cœur calcule le SRI.
function PackageUploadForm({ disabled, maxBytes }: { disabled: boolean; maxBytes: number }) {
  const upload = useUploadExtensionPackage();
  const [manifest, setManifest] = useState("");
  const [signature, setSignature] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const tooLarge = file !== null && file.size > maxBytes;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    setError(null);
    setSaved(false);
    try {
      await upload.mutateAsync({
        manifest,
        module: file,
        ...(signature.trim() ? { signature: signature.trim() } : {}),
      });
      setSaved(true);
      setManifest("");
      setSignature("");
      setFile(null);
    } catch (err) {
      setError(extensionErrorMessage(err, t("extensions.packageError")));
    }
  }

  return (
    <form className="flex flex-col gap-2" onSubmit={(e) => void submit(e)}>
      <h2 className="text-base font-semibold text-ink">{t("extensions.packageTitle")}</h2>
      <p className="text-sm text-ink-2">{t("extensions.packageHelp")}</p>
      <label className="flex flex-col gap-1 text-sm text-ink">
        {t("extensions.packageManifestLabel")}
        <Textarea
          className="min-h-32 font-mono text-xs"
          value={manifest}
          onChange={(e) => setManifest(e.target.value)}
          disabled={disabled}
          spellCheck={false}
        />
      </label>
      <label className="flex flex-col gap-1 text-sm text-ink">
        {t("extensions.packageModuleLabel")}
        <input
          type="file"
          accept=".js,.mjs,text/javascript"
          className="text-sm text-ink"
          disabled={disabled}
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        />
      </label>
      {tooLarge && (
        <p role="alert" className="text-sm text-danger">
          {t("extensions.moduleTooLarge")}
        </p>
      )}
      <label className="flex flex-col gap-1 text-sm text-ink">
        {t("extensions.packageSignatureLabel")}
        <Input value={signature} onChange={(e) => setSignature(e.target.value)} disabled={disabled} />
      </label>
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {saved && (
        <p role="status" className="text-sm text-ink-2">
          {t("extensions.packageSaved")}
        </p>
      )}
      <Button
        type="submit"
        size="sm"
        disabled={!manifest.trim() || !file || tooLarge || disabled || upload.isPending}
      >
        {t("extensions.packageButton")}
      </Button>
    </form>
  );
}
```
4. Dans `AdminExtensionsPage`, après `const readOnly = …` :
```tsx
  // ADR 0047 : badge d'éditeur affiché sauf politique `off` ; formulaire si le registre est allumé.
  const registry = useExtensionRegistry().data;
  const showPublisher =
    registry?.signaturePolicy === "warn" || registry?.signaturePolicy === "require";
```
5. En-tête du tableau, après la cellule `columnIntegrity` :
```tsx
                      {showPublisher && (
                        <th className="py-2 text-ink">{t("extensions.columnPublisher")}</th>
                      )}
```
6. Ligne, après la cellule du badge d'intégrité (`</td>` qui suit `integrityMissing`) :
```tsx
                        {showPublisher && (
                          <td className="py-2">
                            {ext.signed && ext.publisher ? (
                              <Badge variant="ok">
                                {t("extensions.publisherVerified", { name: ext.publisher })}
                              </Badge>
                            ) : (
                              <Badge variant="warn">{t("extensions.publisherUnsigned")}</Badge>
                            )}
                          </td>
                        )}
```
7. Juste avant `<RegisterForm disabled={readOnly} />` :
```tsx
              {registry?.enabled && (
                <PackageUploadForm disabled={readOnly} maxBytes={registry.maxModuleBytes} />
              )}
```

- [ ] **Step 6: vérifier**

Run: `cd shell && npx vitest run src/pages/AdminExtensionsPage.test.tsx src/builder/copilot src/i18n && npx tsc --noEmit && npm run lint && npm run format:check`
Expected: PASS ; si le test de parité i18n (`src/i18n/*.test.ts`) signale une clé manquante, l'ajouter des deux côtés. Lint : aucune violation `h-9`, couleur brute, `style` littéral, `label-no-aria-label`.

- [ ] **Step 7: falsifier**

Remplacer `showPublisher` par `true` : `politique off, colonne éditeur masquée` échoue. Restaurer.

- [ ] **Step 8: commit**

```bash
git add shell/src/pages/AdminExtensionsPage.tsx shell/src/pages/AdminExtensionsPage.test.tsx \
  shell/src/builder/copilot/ephemeralUi.ts shell/src/builder/copilot/CopilotChat.tsx \
  shell/src/builder/copilot/CopilotChatEphemeral.test.tsx shell/src/i18n
git commit -m "feat(shell): badge d'éditeur et téléversement de paquet d'extension (adr 0047)"
```

---

### Task 12: E2E, guide, suites complètes

**Files:**
- Modify: `shell/e2e/admin-extensions.spec.ts` (ajout d'un test)
- Modify: `docs/guides/2026-07-13-ecrire-un-widget-web-component.md` (section nouvelle en fin de fichier)

**Interfaces:**
- Consumes: tout ce qui précède.
- Produces: E2E vert, guide d'éditeur et d'opérateur.

- [ ] **Step 1: écrire le test E2E**

En fin de `shell/e2e/admin-extensions.spec.ts` :

```ts
test("ADR 0047 : un admin téléverse un paquet et voit l'éditeur vérifié", async ({ page }) => {
  await mockCore(page);
  await mockMe(page, ADMIN_ME);
  let uploaded = false;
  const row = {
    id: "acme.gauge",
    tag: "gauge-extension-widget",
    label: "Jauge (paquet)",
    moduleUrl: "https://ext.example.org/v1/extensions/modules/abc.js",
    props: [],
    events: [],
    actions: [],
    defaultSize: { w: 2, h: 2 },
    permissions: { collections: "all" },
    integrity: "sha384-x",
    enabled: true,
    composable: false,
    publisher: "acme",
    signed: true,
  };
  // Host-scoped (cf. premier test) ; "**" couvre /registry et /packages.
  await page.route("https://core.test/v1/extensions**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/v1/extensions/registry") {
      await route.fulfill({
        json: {
          enabled: true,
          origin: "https://ext.example.org",
          signaturePolicy: "warn",
          maxModuleBytes: 2097152,
          publishers: [{ name: "acme", keyId: "acme/0123456789abcdef" }],
        },
      });
      return;
    }
    if (path === "/v1/extensions/packages" && route.request().method() === "POST") {
      uploaded = true;
      await route.fulfill({ status: 201, json: row });
      return;
    }
    await route.fulfill({ json: { extensions: uploaded ? [row] : [] } });
  });

  await page.goto("/admin/extensions");
  await page
    .getByLabel("Manifeste du paquet (JSON)")
    .fill('{"id":"acme.gauge","tag":"gauge-extension-widget","label":"Jauge (paquet)","defaultSize":{"w":2,"h":2}}');
  await page.getByLabel("Module JavaScript").setInputFiles({
    name: "widget.js",
    mimeType: "text/javascript",
    buffer: Buffer.from("export {};"),
  });
  await page.getByRole("button", { name: "Téléverser le paquet" }).click();
  await expect(page.getByText("Paquet enregistré.")).toBeVisible();
  await expect(page.getByText("Éditeur vérifié : acme")).toBeVisible();
});
```

- [ ] **Step 2: lancer la spec**

Run: `cd shell && /home/lenen/projets/geostudio/scripts/dev/gs-heavy -- npx playwright test e2e/admin-extensions.spec.ts`
Expected: tous les tests de la spec PASS (les existants inclus).

- [ ] **Step 3: falsifier**

Dans `AdminExtensionsPage.tsx`, remplacer `registry?.enabled &&` par `false &&` : le test E2E échoue (champ introuvable). Restaurer.

- [ ] **Step 4: guide**

Ajouter en fin de `docs/guides/2026-07-13-ecrire-un-widget-web-component.md` :

```markdown
## Registre local et signature (ADR 0047, préversion)

Deux possibilités, éteintes par défaut, pour distribuer un widget sans l'héberger soi-même et pour
prouver qui l'a publié. La signature prouve l'éditeur, **pas l'innocuité** : le widget reste isolé
en sandbox.

### Côté éditeur

1. Générer une clé une fois : `cd core && PYTHONPATH=. uv run python scripts/sign_extension_package.py keygen --name acme --out acme.key`.
   Garder `acme.key` secret ; transmettre la ligne affichée (`acme=…`) à l'opérateur de l'instance.
2. À chaque version : `cd core && PYTHONPATH=. uv run python scripts/sign_extension_package.py sign --key acme.key --manifest manifest.json --module widget.js`.
   La signature couvre le manifeste et, par l'empreinte SRI, les octets du module ; elle ne couvre
   ni `moduleUrl`, ni `isolation`, ni l'activation, qui restent des décisions de l'instance.

### Côté opérateur

- `CORE_EXTENSIONS_REGISTRY_ORIGIN` : origine https **dédiée** (par exemple `https://ext.example.org`),
  jamais celle du shell. Compose : `GEOSTUDIO_EXTENSIONS_HOST` ; Helm : `ingress.extensionsHost`.
- `CORE_EXTENSIONS_PUBLISHER_KEYS` : `acme=…,autre=…` ; deux clés pour un même éditeur pendant une
  rotation ; retirer une clé révoque ses signatures au redémarrage de `core` et `worker`.
- `CORE_EXTENSIONS_SIGNATURE_POLICY` : `off`, `warn` (défaut) ou `require`. Sous `require`, une
  extension non signée n'est ni créée, ni activée, ni servie, ni autorisée en CSP.
- Ajouter l'origine du registre à `CORE_EXTENSIONS_TRUSTED_ORIGINS` revient à faire confiance à
  **tous** les paquets téléversés : à éviter.

### Côté administrateur

Admin > Extensions : « Téléverser un paquet » (manifeste sans `moduleUrl` ni `integrity`, un fichier
JS d'au plus 2 Mio, signature facultative). La colonne « Éditeur » affiche « Éditeur vérifié : <nom> »
ou « Non signé ».
```

Run: `cd core && uv run pytest tests/test_docs_links.py tests/test_docs_site.py -q --basetemp=$SCRATCH/bt-registre`
Expected: PASS.

- [ ] **Step 5: suites complètes (machine partagée : un lot lourd à la fois)**

```bash
cd core && /home/lenen/projets/geostudio/scripts/dev/gs-heavy -- uv run pytest -q \
  --basetemp=$SCRATCH/bt-registre
cd core && uv run ruff check . && uv run ruff format --check . && uv run lint-imports \
  && uv run mypy --strict app/settings.py app/errors.py app/error_codes.py
cd shell && /home/lenen/projets/geostudio/scripts/dev/gs-heavy -- npm run test
cd shell && npm run build && node scripts/check-bundle-size.mjs dist/.vite/manifest.json .bundle-size-threshold
cd shell && /home/lenen/projets/geostudio/scripts/dev/gs-heavy -- npm run e2e
cd core && PYTHONPATH=. uv run python scripts/feature_health_cli.py --repo .. --check
uvx pre-commit run --all-files
```
Expected: tout vert ; couverture au-dessus des seuils (`core/.coverage-threshold`, `shell/.coverage-threshold`), jamais relevés ni abaissés. Un échec pendant un pic de charge se rejoue en isolation avant d'être imputé. Régénérer l'OpenAPI une dernière fois : diff **vide** attendu.

- [ ] **Step 6: commit**

```bash
git add shell/e2e/admin-extensions.spec.ts docs/guides/2026-07-13-ecrire-un-widget-web-component.md
git commit -m "test(shell): e2e du téléversement de paquet d'extension et guide (adr 0047)"
```

- [ ] **Step 7: revue finale de branche et clôture**

Revue finale de branche (distincte des revues par tâche, piège n°4), avec la liste des jumelles de la spec § 5.4 et § 6.4 : enregistrement par URL ↔ par paquet ; PATCH qui change le module ; réactivation sous `require` ; quatre lecteurs de l'état actif ; `compose_ui` ; lecture anonyme `GET /v1/extensions` (statut signé exposé, jamais la clé). Puis, dans le même geste (CLAUDE.md « À la clôture d'un SP ») : ligne dans `docs/superpowers/livre.md`, entrée détaillée dans `docs/superpowers/2026-08-27-historique-execution-continu.md`, bilan régénéré (`feature_health_cli.py --repo .. --write`) et commité.
