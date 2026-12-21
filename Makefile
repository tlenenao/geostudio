# SPDX-License-Identifier: Apache-2.0
# Points d'entrée du contributeur (QDC-12). `make help` liste les cibles.
SHELL := /bin/bash
DB_URL ?= postgresql+psycopg://gis:gis@localhost:5433/gis_test
# CORE_REQUIRE_DB=1 : sans base réelle, les tests postgis échouent au lieu de sauter en silence.
# PG_DUMP : pg_dump du conteneur, même version que le serveur (test_baseline_schema.py, CORE-24).
PG_DUMP ?= docker exec -i gs-test-db pg_dump
TEST_ENV := CORE_TEST_DATABASE_URL=$(DB_URL) CORE_REQUIRE_DB=1 PG_DUMP="$(PG_DUMP)"
.PHONY: help setup test-db test test-core test-shell lint docs stack

help:
	@grep -E '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) | sed 's/:.*## /\t/'

setup: ## Dépendances cœur + shell, hooks pre-commit
	cd shell && npm ci
	cd core && uv sync
	uv tool install pre-commit
	pre-commit install --hook-type pre-commit --hook-type commit-msg

test-db: ## PostGIS de test sur le port 5433 (idempotent)
	@docker start gs-test-db >/dev/null 2>&1 || ( docker build -q -t geostudio-postgis:dev deploy/postgis >/dev/null && \
	  { docker run -d --name gs-test-db -e POSTGRES_USER=gis -e POSTGRES_PASSWORD=gis -e POSTGRES_DB=gis_test \
	  -p 5433:5432 geostudio-postgis:dev -c wal_level=logical >/dev/null || { docker container rm gs-test-db >/dev/null 2>&1; exit 1; }; } )
	@ok=0; for _ in $$(seq 1 30); do docker exec gs-test-db pg_isready -h 127.0.0.1 -p 5432 -U gis -d gis_test >/dev/null 2>&1 && ok=1 && break; sleep 2; done; \
	  [ $$ok = 1 ] || { echo "gs-test-db n'est pas prêt après 60 s (docker logs gs-test-db)" >&2; exit 1; }
	@echo "CORE_TEST_DATABASE_URL=$(DB_URL)"

test: ## Tests des fichiers modifiés par rapport à origin/dev
	$(TEST_ENV) scripts/dev/test-changed.sh

test-core: ## Tests d'un paquet du cœur : make test-core MOD=items
	@[ -n "$(MOD)" ] && ls core/tests/test_$(MOD)*.py >/dev/null 2>&1 || { echo "MOD=$(MOD) : aucun core/tests/test_$(MOD)*.py" >&2; exit 1; }
	cd core && $(TEST_ENV) uv run pytest $$(ls tests/test_$(MOD)*.py) -q --no-cov

test-shell: ## Vitest complet du shell
	cd shell && npm run test

lint: ## Portes statiques (ruff, lint-imports, cliquet mypy, eslint, prettier)
	cd core && uv run ruff check . && uv run ruff format --check . && uv run lint-imports
	cd core && uv run mypy app/ | uv run python scripts/mypy_ratchet.py .mypy-baseline.json
	cd shell && npm run lint && npm run format:check

docs: ## Site de doc en --strict
	scripts/docs/build.sh

stack: ## Stack de dev complète (nécessite .env, cf. .env.example)
	docker compose up -d
