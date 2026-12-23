# 0025 — Routage et isochrones : Valhalla en service externe sous egress

Statut: acceptée
Source : ARC-34 (comparatif FME/ArcGIS Enterprise 2026-10-11 §6.1.2, §3.5) ; précédent `transform.qgis` (GPL) ; garde d'egress SSRF.

## Contexte

L'analyse de réseau (itinéraires, isochrones, zones de service) est absente. pgRouting est GPL-2 (précédent QGIS : exclu). Les données de réseau (OSM) ne sont pas fournies par le produit.

## Décision

- **Valhalla (MIT)** en service externe, profil compose optionnel `routing` (+ sous-chart Helm optionnel) ; l'opérateur fournit les tuiles de routage.
- Module `app/routing/` : `route`, `isochrone`, `service-area`, `matrix` ; appels sous la garde d'egress, timeout et plafonds (points, durée), privilège `analytics.view`, audit de chaque appel.
- Service absent = 503 RFC 7807 lisible, jamais de crash ; rate limit dédié.
- Ops de pipeline et widget « Directions » consomment l'API du cœur, jamais Valhalla directement.

## Conséquences

- Aucune dépendance GPL embarquée ; la qualité du routage dépend des données OSM de l'opérateur.

## Amendement du 2026-12-23 (K07) : dépendance, données et attribution

- **Dépendance** : image `ghcr.io/gis-ops/docker-valhalla/valhalla` (Valhalla MIT), épinglée par
  digest dans `docker-compose.yml` et le chart Helm (REV-392) ; profil `routing` **éteint par défaut**,
  aucun port publié, `CORE_ROUTING_URL` vide par défaut (routes `/v1/routing/*` en 503,
  capacité `routingEnabled` fausse). Gardé par `test_deployability.py`.
- **OSRM (BSD-2) écarté** : pas d'isochrones ni de zones de desserte natives (seulement itinéraire,
  table et map-matching) et un profil de coût figé à la construction du graphe ; Valhalla couvre
  les quatre opérations avec un seul jeu de tuiles et un coût choisi à la requête.
- **Données OSM libres** : l'opérateur fournit un extrait OpenStreetMap (`.pbf`, par exemple
  Geofabrik ou BBBike), déposé dans le volume `valhalla-data` ou téléchargé par le conteneur
  Valhalla via `VALHALLA_TILE_URLS`. Ce téléchargement est fait par Valhalla, au premier démarrage,
  depuis une URL choisie par l'opérateur : il est hors du chemin du cœur. Le cœur ne joint que
  l'hôte de `CORE_ROUTING_URL` (garde d'egress dédiée : pas de redirection, IP épinglée,
  link-local et multicast refusés).
- **Attribution ODbL** : les données OSM sont sous ODbL, qui exige la mention de la source sur
  tout résultat affiché. Chaque réponse du client de routage (REST, outils MCP) porte
  `attribution` (« © les contributeurs d'OpenStreetMap (ODbL) »), et le widget « Itinéraire »
  l'affiche sous le résultat. Un opérateur qui utilise d'autres données que OSM doit adapter
  cette mention (constante `ATTRIBUTION` de `app/routing/client.py`).

