# 0024 — Raster : COG seul en entrée, TiTiler derrière un proxy authentifié par `can()`

Statut: acceptée
Source : ARC-33 (comparatif FME/ArcGIS Enterprise 2026-10-11 §6.1.2, §3.1/§3.5) ; Q2 (produit horizontal) ; ADR 0001 (`can()`), SP-32 (passerelle admin), SP-40 (S3 présigné), SP-58 (quotas).

## Contexte

GeoStudio n'a aucun support raster : TiTiler existe en compose mais n'est pas exposé. Esri propose Image Server et l'analyse raster. Le produit horizontal (Q2) justifie un minimum utile : servir des rasters et en tirer des statistiques de zone.

## Décision

- **Entrée : COG uniquement** (GeoTIFF Cloud Optimized). Un TIFF non COG est converti par un job de validation/conversion ; les autres formats raster restent hors périmètre.
- Stockage S3 (bucket dédié, quotas SP-58) ; emprise, SRID, bandes et statistiques persistés sur l'item.
- **TiTiler n'est jamais exposé** : réseau interne seulement. Le cœur sert `GET /v1/raster/{item}/tiles/...` en proxy, sous `can()` + limites géographiques ; aucune URL S3 présignée n'est transmise au client pour les tuiles.
- Statistiques par zone (`zonal-stats`) calculées par le cœur (rasterio, BSD) avec plafond de polygones ; outil dans le widget Analyse (ARC-25) et MCP.
- Licences : rasterio/GDAL (BSD/MIT) ; aucune dépendance GPL/AGPL.

## Conséquences

- Une seule porte d'accès aux pixels. Le raster n'est pas couvert par le RLS PostGIS : l'autorisation est celle de l'item (`can()`).
- Pas de mosaïque, pas de raster analytics complet (hors périmètre).

## Amendement E08 (2026-12-23) — COG référencé sans copie (à valider par Tanguy)

- **Entrée élargie** : un COG distant peut être enregistré par référence (`POST /v1/raster/references`, `catalog.manage`). Rien n'est copié ni compté au quota de stockage ; métadonnées lues par requêtes Range (`/vsicurl/`). Aucune conversion sans copie : un TIFF qui n'est pas un COG valide est refusé.
- **Fermé par défaut** : `CORE_RASTER_REFERENCE_ALLOWLIST` vide = référencement refusé. URL `https://` seule, sans identifiants, chemin `.tif`/`.tiff`, cible jamais interne (`app.egress_guard`), **revalidée à chaque lecture** (tuiles, point, zonal, pipelines) : un hôte retiré de l'allowlist ou résolu vers le réseau interne est refusé (502), TiTiler n'est pas appelé.
- **Une seule porte d'accès aux pixels, inchangée** : tuiles et identify restent servis par le cœur sous `can()` et limites géographiques ; seul `/cog` redirige (307) vers l'URL source après autorisation.
- **Limite assumée** : GDAL (cœur) et TiTiler résolvent le nom et suivent les redirections eux-mêmes (GDAL n'expose pas de réglage pour les refuser) ; l'épinglage d'IP de `app.net_pin` ne s'applique pas. Un hôte de l'allowlist est donc un hôte de confiance, comme l'endpoint interne nommé de D7b.
- **Nuages de points (COPC) : non livrés.** Un lecteur COPC navigateur (`copc`, ou `@loaders.gl/las` sans streaming) serait une dépendance de production nouvelle, et un type d'item « nuage de points » touche catalogue, partage, STAC et suppression : à décider par une ADR dédiée.
