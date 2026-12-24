# Matrice d'autorisation

> REV-428, ASVS V8.1.1, V8.1.2. État du code au 2026-12-23. La table de `decide()` ci-dessous est
> rejouée contre la fonction par `core/tests/test_asvs_documents.py` ; la table des privilèges par
> route est générée (`docs/reference/privileges-par-route.md`).

Toute autorisation passe par deux portes successives, côté cœur uniquement (le shell masque ce
qu'il ne peut pas faire, il ne tranche jamais) :

1. **Privilège de rôle** : le rôle du compte, dans son tenant, porte-t-il le privilège exigé par
   l'opération ? (`require_privilege`, `core/app/roles/guards.py`). Une clé d'API dotée d'une
   portée ne garde que l'intersection de cette portée et du rôle de son créateur.
2. **Droit sur l'objet** : `can(utilisateur, action, objet)` (`core/app/sharing/authorization.py`)
   décide à partir du propriétaire, des rôles de partage et de la publication.

Un refus de privilège rend `403 privilege_required` ; un objet illisible rend `404` (son existence
n'est pas révélée), un objet lisible mais non modifiable rend `403`.

## Privilèges par route

La table complète, générée depuis `x-required-privilege` de `core/openapi.json`, est
`docs/reference/privileges-par-route.md` (régénération : `cd core && PYTHONPATH=. uv run python
scripts/gen_reference_docs.py --write`). `core/tests/test_route_privileges_parity.py` vérifie que
chaque contrôle déclaré rend 403 sans le privilège. Trois cas :

- un privilège nommé (ou une combinaison `ou`/`et`) : contrôlé avant le handler ;
- « dans le handler » : contrôle conditionnel fait par le handler ou le service partagé avec le
  MCP (même code pour REST et MCP) ;
- « — » : pas de privilège de rôle à l'entrée ; `can()` décide. Les écritures sur un item ajoutent
  le privilège de son type (`require_kind_privilege`, `core/app/items/service.py`) : par exemple
  publier, renommer ou partager une carte exige aussi `maps.manage` ; publier exige en plus
  `items.publish`.

Les outils MCP (`docs/guides/mcp-outils.md`) appellent les mêmes services, donc les mêmes gardes.
Les surfaces montées hors de `/v1` (OGC, STAC, MCP) ne figurent pas dans l'OpenAPI ; leurs
contrôles sont décrits dans le modèle de menace (`docs/securite/modele-de-menace.md`).

## Règle `decide()`

Rôles de partage, du plus faible au plus fort : `viewer` (lecteur), `editor` (éditeur), `manager`
(gestionnaire, englobe éditeur). « Public » vaut aussi pour un objet publié. La colonne « Admin »
désigne un acteur doté de `admin.collections.manage`, qui ne court-circuite que les collections.

| Objet | Admin | Propriétaire | Public | Rôle | read | write | delete | share |
|---|---|---|---|---|---|---|---|---|
| item | non | oui | non | — | oui | oui | oui | oui |
| item | non | non | non | — | non | non | non | non |
| item | non | non | oui | — | oui | non | non | non |
| item | non | non | non | viewer | oui | non | non | non |
| item | non | non | non | editor | oui | oui | oui | non |
| item | non | non | non | manager | oui | oui | oui | oui |
| item | oui | non | non | — | non | non | non | non |
| collection | oui | non | non | — | oui | oui | oui | oui |
| collection | non | oui | non | — | oui | oui | oui | oui |
| collection | non | non | oui | — | oui | non | non | non |
| collection | non | non | non | viewer | oui | non | non | non |
| collection | non | non | non | editor | oui | oui | oui | non |
| collection | non | non | non | manager | oui | oui | oui | oui |

Surcharges délibérées appliquées par `core/app/collections/repository.py` au verdict d'une
collection :

- **delete** ignore `decide()` : seul `admin.collections.manage` supprime une collection ;
- **write** vaut `editable et decide()` : une collection déclarée non éditable refuse l'écriture
  même à son propriétaire.

Un lien de partage ne vaut que tant que son créateur peut encore partager l'objet racine
(`link_creator_can_still_share`, `core/app/items/service.py`).

## Champs sensibles (lecture et écriture)

Une collection peut déclarer des colonnes `sensitive_fields` et des pièces jointes `sensitive`.
Verdict unique (`core/app/collections/sensitive.py`) :

| Lecteur | Lecture des champs sensibles |
|---|---|
| propriétaire de la collection | en clair |
| privilège `data.view_sensitive` ou `admin.collections.manage` | en clair |
| tout autre lecteur, invité ou anonyme | masqués (absents de la réponse) |

Le même verdict s'applique à tous les chemins de lecture : REST, tuiles, STAC, exports, lac
DuckDB, MCP, alertes, pipelines, pièces jointes.

Écriture (`core/app/features/routes.py`, `replace_feature_core`) :

- un lecteur masqué qui remplace une entité (PUT) ne voit pas les colonnes sensibles : elles sont
  retirées du schéma de validation et **conservées** en base, jamais remises à NULL ;
- un lecteur autorisé qui omet une colonne sensible dans son corps la conserve aussi ;
- l'ETag d'`If-Match` est calculé sur la vue masquée du lecteur, comme `GET /items/{fid}`.

Le droit d'écrire l'entité reste celui de `can(write)` sur la collection ; le masquage ne donne ni
ne retire de droit d'écriture.
