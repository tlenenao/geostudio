# Journalisation : inventaire et politique

> Créé le 2026-12-23 (S07, REV-429, REV-430 ; ASVS 5.0.0 V16.1.1, V16.2.x, V16.3.x).
> Le code fait foi : chaque ligne cite le fichier qui la réalise.

## Couches et destinations

| Couche | Ce qui y est écrit | Format | Stockage | Accès | Rétention |
|---|---|---|---|---|---|
| Journaux applicatifs du cœur et des workers | logs Python (niveau INFO et plus), dont les événements de sécurité ci-dessous | une ligne JSON par entrée (`core/app/observability.py`, `JSONFormatter`) | stdout du conteneur (pilote de journalisation Docker de l'hôte) | administrateur de l'hôte (`docker compose logs`) | celle du pilote Docker de l'hôte : GeoStudio ne la règle pas, l'exploitant la borne (`max-size`/`max-file` ou collecteur) |
| Export OTLP (profil `observability`) | mêmes entrées, plus traces et métriques | OTLP, attributs structurés (`security` compris) | Loki/Tempo/Mimir d'`otel-lgtm`, volume dédié | administrateur Grafana (connexion obligatoire) | défaut de l'image `otel-lgtm` |
| `audit_log` (base du cœur) | écritures métier et refus MCP : qui (utilisateur, tenant), quoi (action, objet), quand, depuis où (`request_id` et IP de la requête, NULL hors requête ; hors du hachage de la chaîne, IP effacée avec le compte, absente de la ligne `user.erase` quand on efface le sien) | ligne SQL | PostgreSQL | lecture par `GET /v1/compliance/audit` (privilège `compliance.manage`, `core/app/compliance/routes.py`) | illimitée par défaut ; `CORE_AUDIT_RETENTION_DAYS` archive puis supprime (`core/app/audit/retention.py`) |
| Archive d'audit | lignes d'`audit_log` sorties par la rétention | JSON | seau S3 de conformité (`core/app/audit/store.py`) | administrateur MinIO | politique du seau, réglée par l'exploitant |
| Événements Keycloak | connexions (succès, échec, déconnexion, échange de code…) et opérations d'administration du realm `geostudio` | événements Keycloak | base de Keycloak ; échecs aussi sur stdout (`jboss-logging`) | console d'administration Keycloak | 90 jours (`eventsExpiration`, realm livré et `sync_realm_hardening`) |

## Événements de sécurité du cœur

Logger `geostudio.security`, niveau WARNING, champ JSON `security` (`security_event` dans
`core/app/observability.py`). Chaque entrée porte aussi `timestamp`, `request_id`, `trace_id`.

| `event` | Déclencheur | Champs |
|---|---|---|
| `auth.unauthenticated` | toute réponse HTTP 401 du cœur | `status`, `method`, `path`, `ip` |
| `authz.forbidden` | toute réponse HTTP 403 (privilège manquant, clé en lecture seule, second facteur…) | idem, plus `user_id`, `tenant_id` si l'appelant est authentifié |
| `rate_limited` | toute réponse HTTP 429 (limiteur, file d'agrégats saturée) | idem |
| `egress.denied` | refus d'une garde d'egress SSRF (`core/app/egress_guard.py`, routage, DSN de pipeline) | `host`, `allowlist`, `reason`, plus l'acteur si la requête en a un |

- `ip` est l'adresse réelle du client derrière un proxy de confiance (`CORE_TRUSTED_PROXIES`).
- `path` : chemin dont chaque paramètre de route est remplacé par son nom (`/v1/public/submit/{token}/kit`), jamais le chemin brut ni la chaîne de requête : des jetons de partage ou de soumission vivent dans le chemin. Refus émis avant le routage (limiteur de débit) : `path` vaut `null`.
- Les refus d'outils MCP restent dans `audit_log` (`core/app/mcp/tools/harness.py`).

## Horodatage

Horodatage ISO 8601 en UTC, millisecondes, suffixe `Z` (`2026-12-23T08:15:02.481Z`),
indépendant du fuseau du conteneur. `audit_log` est en UTC. L'horloge des conteneurs est celle de
l'hôte : l'exploitant synchronise l'hôte par NTP.

## Données interdites dans les journaux

Jamais : jeton (Bearer, clé d'API, jeton d'export ou de partage), mot de passe, secret, en-tête
`Authorization`, cookie, corps de requête, chaîne de requête, URL complète d'egress (peut porter
des identifiants : seul l'hôte est journalisé), e-mail ou nom d'utilisateur (identifiants internes
seulement). Les clés d'API ne sont conservées qu'en empreinte (`core/app/apikeys/service.py`).

## Limites connues

- Les échecs TLS sortants ne sont pas des événements de sécurité dédiés (erreur du job seulement) :
  REV-430 (V16.3.4).
