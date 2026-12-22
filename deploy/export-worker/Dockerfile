# deploy/export-worker/Dockerfile
# Miroir de core/Dockerfile (même dépendances, mêmes extensions DuckDB
# préinstallées) + Chromium Playwright. Volontairement un Dockerfile séparé
# plutôt qu'ajouter Playwright à core/Dockerfile : le binaire Chromium avec
# ses dépendances système pèse plusieurs centaines de Mo, que ni `core` ni
# le `worker` partagé (ingestion/search/cdc/etl) n'ont besoin de porter
# (SP-17a, design §Infrastructure — même rationale que deploy/qgis-worker,
# à ceci près que la raison ici est le poids de l'image, pas une licence).
# #301 : uv copié depuis son image officielle épinglée par digest (index multi-arch), plus de
# `pip install uv` sans hash.
FROM ghcr.io/astral-sh/uv:0.11.21@sha256:ff07b86af50d4d9391d9daf4ff89ce427bc544f9aae87057e69a1cc0aa369946 AS uv

FROM python:3.12-slim@sha256:a0f57064cbdcd6285fa45f51237ab0b35ea8ebaed06a1f5973e89e19dfb86704

WORKDIR /app

COPY --from=uv /uv /usr/local/bin/uv

RUN groupadd --system app && useradd --system --gid app --home-dir /opt/geostudio-home --create-home app
ENV HOME=/opt/geostudio-home

# AUD-111 : versions figées par uv.lock (même fichier que core/Dockerfile, donc couvertes
# par le `pip-audit` de la CI) — plus de résolution flottante à chaque rebuild.
COPY pyproject.toml uv.lock ./
RUN uv export --frozen --no-dev --no-emit-project --extra export -o /tmp/requirements.txt \
  && uv pip install --system --no-cache --require-hashes -r /tmp/requirements.txt
# #302 : cf. core/Dockerfile (manifeste core/duckdb-extensions.lock.json, runtime LOAD seul).
COPY duckdb-extensions.lock.json scripts/verify_duckdb_extensions.py /tmp/duckdb-ext/
RUN python -c "import duckdb; c = duckdb.connect(); c.execute('INSTALL httpfs'); c.execute('INSTALL spatial'); c.execute('INSTALL h3 FROM community')" \
  && python /tmp/duckdb-ext/verify_duckdb_extensions.py --lock /tmp/duckdb-ext/duckdb-extensions.lock.json \
  && rm -rf /tmp/duckdb-ext
RUN python -m playwright install --with-deps chromium

COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./alembic.ini
# AUD-187 : liste blanche (cf. core/Dockerfile) ; pas de spike_*/measure_*/audit_*.
COPY scripts/__init__.py scripts/healthcheck_worker_stalled.py scripts/ensure_procrastinate_schema.py \
     scripts/run_worker.py scripts/healthcheck_worker_alive.py ./scripts/

# Playwright/Chromium écrit son cache sous $HOME/.cache par défaut au
# premier lancement si absent — installé ci-dessus alors que HOME est déjà
# fixé, donc déjà sous /opt/geostudio-home. chown après tous les COPY/RUN
# précédents pour couvrir le cache Chromium en plus des extensions DuckDB.
RUN chown -R app:app /opt/geostudio-home /app
USER app

CMD ["python", "-m", "scripts.run_worker", "-q", "export"]
