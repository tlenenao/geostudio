# geostudio-client

Client Python de l'API du cœur GeoStudio (X02). **Généré** depuis `core/openapi.json` par
`core/scripts/gen_python_client.py` : une méthode par opération (nom = `operationId`), paramètres
de chemin positionnels, requête et en-têtes en mots-clés (`pageSize` → `page_size`), corps JSON
dans `body=`, formulaire multipart dans `files=`. Bibliothèque standard seule, aucune dépendance.

La version du paquet est celle du cœur (`scripts/check_versions.py`) ; la roue et l'archive
source sont jointes à chaque Release GitHub (`release.yml`). Le paquet n'est pas publié sur PyPI.

```python
from geostudio_client import ApiError, Client

gs = Client("https://geostudio.example", token="gsk_…")  # clé d'API de service (ADR 0016)
page = gs.list_items_v1_items_get(q="routes", page_size=20)
try:
    gs.get_item_v1_items__item_id__get("inconnu")
except ApiError as err:
    print(err.status, err.problem)  # corps RFC 7807
```

Les redirections ne sont pas suivies (le jeton ne part jamais vers un autre hôte) : un 3xx lève
`ApiError`. Réponse JSON → objet décodé ; autre type (tuile, fichier) → `bytes`.

## CLI `gs` (X03)

Installée avec le paquet (`gs --help`). URL du cœur : `--url` ou `GS_URL` ; jeton : `GS_TOKEN`
seulement (jamais en argument, lisible dans la liste des processus).

```bash
gs health                                    # 0 si l'API et la base répondent
gs import routes.csv --title Routes          # téléversement présigné puis attente du job
gs export <collection> --format gpkg -o routes.gpkg   # synchrone ou job asynchrone
gs backup                                    # service backup du compose de production
gs restore ./20261223-030000 --yes           # archive déchiffrée, runbook 2026-07-24 §3-4
```

`backup`/`restore` lancent `docker compose -f docker-compose.yml -f docker-compose.prod.yml run --rm …`
depuis la racine du déploiement (`COMPOSE_FILE` prime s'il est défini).

Régénérer après tout changement de route ou de modèle (avec l'OpenAPI et les types TS) :
`python3 core/scripts/gen_python_client.py --write`.
