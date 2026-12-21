# ADR 0033 : standards OGC en lecture actifs par défaut

- Statut : acceptée (décision de Tanguy, 2026-12-07)
- Date : 2026-12-07
- Constat : GEO-11 (analyse v1.0) ; question ouverte de la feuille de route v1.0 § 6

## Contexte

WFS 2.0, OGC API Tiles, WMS 1.3.0 et WMTS 1.0.0 (ADR 0018, 0020) étaient éteints par défaut : une
instance standard n'était pas interrogeable depuis QGIS ou ArcGIS Pro sans modifier `.env`.

## Décision

1. Les **quatre services (WFS, OGC API Tiles, WMS, WMTS) sont actifs par défaut en lecture** :
   `CORE_OWS_ENABLED=true` et `CORE_OWS_WMS_ENABLED=true` par défaut dans `Settings` (donc aussi
   pour une installation nue), compose, `.env.example` et le chart Helm (supporté).
2. La **publication reste une décision par collection** (`owsEnabled`, défaut `false`) : allumer le service
   n'expose aucune donnée.
3. Toute lecture, y compris anonyme, passe par la porte des Features : `can()`, collection publique
   (`isPublic`), RLS, masquage de champs sensibles (GAP-22), limites géographiques, plafonds, limiteur.
4. Le raster (`CORE_RASTER_ENABLED`) reste éteint : il dépend de TiTiler et d'un bucket dédié.
5. Les frontières de l'ADR 0032 (WFS lecture seule, pas de WFS-T) sont inchangées.

## Conséquences

- `/conformance` annonce les classes Tiles dès l'installation (registre de l'ADR 0032).
- Un exploitant qui veut l'ancien comportement pose `CORE_OWS_ENABLED=false` / `CORE_OWS_WMS_ENABLED=false`.
- Notes de version : changement de défaut d'exploitation (surfaces anonymes montées par défaut), sans rupture d'API.
