# ADR 0032 — Périmètre OGC 1.0 : on n'annonce que ce qui est vérifié

- Statut : acceptée (2026-12-06, couloir v0.6-I)
- Contexte : GEO-01/24 (`docs/revue/analyse-v1.0/07-geo-standards-ia-sdk.md`). 20+ classes annoncées,
  aucune ETS exécutée ; deux classes CQL2 fausses.

## Décision

1. **Règle d'annonce.** Une classe figure dans `/conformance`, `/stac/conformance` ou
   `/records/conformance` si et seulement si `core/app/features/conformance.py` lui associe une
   preuve exécutée en CI : ETS TeamEngine officielle quand elle existe, sinon stac-api-validator,
   sinon un module pytest qui nomme l'URI. Une ETS en échec retire la classe, jamais l'inverse.
2. **Retirées en 0.6 :** `cql2/advanced-comparison-operators` (ACCENTI absent),
   `cql2/temporal-functions` (5 fonctions sur 14).
3. **ETS exécutées (job `ogc-conformance`) :** `ogcapi-features-1.0` (Part 1 + Part 2), `ogcapi-tiles-1.0`,
   `wms13` (informative : le WMS n'a pas de `/conformance`). Images et digests : script CI.
4. **Frontières gelées (non comblées en 1.0) :** WFS 2.0 = lecture seule, une `typeName`, pas de
   WFS-T (l'écriture est OGC API Features Part 4, ADR 0018) ; WMS = rendu « aperçu » sans étiquettes
   ni antialiasing (GEO-12) ; pas de FeatureServer, pas de WCS, pas de CSW ; un seul TMS
   (WebMercatorQuad) ; cql2-json non supporté.
5. **STAC :** chaque item vecteur porte un asset `data` (entité GeoJSON via OGC API Features) ; les
   COG hébergés forment la collection `geostudio-rasters`, asset `cog` = redirection 307 vers une URL
   S3 présignée courte, émise après `can()` et les limites géographiques (amende ADR 0024 : le client
   reçoit une URL présignée pour le **téléchargement** d'un COG, jamais pour les tuiles).
6. **Certification OGC payante :** non poursuivie (feuille de route § 4).

## Conséquences

Un client qui s'appuyait sur les deux classes CQL2 retirées doit tester la fonctionnalité, pas
l'annonce (`CHANGELOG.md`, section non publiée).
