# SPDX-License-Identifier: Apache-2.0
# Points d'entrée du contributeur (QDC-12). `make help` liste les cibles.
SHELL := /bin/bash
DB_URL ?= postgresql+psycopg://gis:gis@localhost:5433/gis_test
# CORE_REQUIRE_DB=1 : sans base réelle, les tests postgis échouent au lieu de sauter en silence.
CORE_ENV := CORE_TEST_DATABASE_URL=$(DB_URL) CORE_REQUIRE_DB=1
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
	  docker run -d --name gs-test-db -e POSTGRES_USER=gis -e POSTGRES_PASSWORD=gis -e POSTGRES_DB=gis_test \
	  -p 5433:5432 geostudio-postgis:dev -c wal_level=logical >/dev/null )
	@for _ in $$(seq 1 30); do docker exec gs-test-db pg_isready -U gis -d gis_test >/dev/null 2>&1 && break; sleep 2; done
	@echo "CORE_TEST_DATABASE_URL=$(DB_URL)"

test: ## Tests des fichiers modifiés par rapport à origin/dev
	$(CORE_ENV) scripts/dev/test-changed.sh

test-core: ## Tests d'un paquet du cœur : make test-core MOD=items
	cd core && $(CORE_ENV) uv run pytest $$(ls tests/test_$(MOD)*.py) -q --no-cov

test-shell: ## Vitest complet du shell
	cd shell && npm run test

lint: ## Portes statiques (ruff, lint-imports, eslint, prettier)
	cd core && uv run ruff check . && uv run ruff format --check . && uv run lint-imports
	cd shell && npm run lint && npm run format:check

docs: ## Site de doc en --strict
	scripts/docs/build.sh

stack: ## Stack de dev complète (nécessite .env, cf. .env.example)
	docker compose up -d
