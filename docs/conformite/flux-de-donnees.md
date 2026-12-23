# Carte des flux de données sortants

> **Modèle fourni par GeoStudio — À compléter par l'exploitant ; ne constitue pas un avis juridique.**

Toute sortie de données de l'instance vers un tiers, la variable qui la commande et la
manière de la couper. Les variables sont décrites dans `.env.example`. Chaque garde
d'egress bloque en permanence les plages réseau internes/privées (`core/app/egress_guard.py`) ;
une allowlist vide n'ajoute aucune restriction d'hôte public.

| Destination | Variable | Données envoyées | Par défaut | Comment couper |
|---|---|---|---|---|
| Fournisseur LLM du copilote (instance) | `CORE_LLM_API_URL`, garde `CORE_LLM_EGRESS_ALLOWLIST` | Messages de l'utilisateur, extraits des données lues par les outils du copilote | Aucun (copilote éteint) | `CORE_LLM_PROVIDER` vide ; restreindre par `CORE_LLM_EGRESS_ALLOWLIST` |
| Fournisseur LLM d'un tenant (`/admin/copilot`) | même garde `CORE_LLM_EGRESS_ALLOWLIST` | Idem | Aucun | Hôte hors allowlist refusé à l'enregistrement (422) |
| Embeddings (recherche sémantique) | `CORE_EMBEDDING_API_URL`, garde `CORE_EMBEDDING_EGRESS_ALLOWLIST` | Titres et descriptions des items | `fake` (aucun envoi) | `CORE_EMBEDDING_PROVIDER=fake` |
| Géocodage BAN (`data.geopf.fr`) ou Nominatim | `CORE_GEOCODING_URL`, garde `CORE_GEOCODING_EGRESS_ALLOWLIST` | Adresses saisies, coordonnées (inverse) | `https://data.geopf.fr/geocodage/search` | Pointer un géocodeur auto-hébergé, ou vider l'allowlist d'hôtes publics |
| Routage Valhalla | `CORE_ROUTING_URL` | Points de départ / arrivée | Vide (503) | Laisser vide, ou service interne (profil `routing`) |
| Mises à jour des signatures ClamAV (`database.clamav.net`, depuis le service `clamav`) | profil `antivirus` | Aucune donnée utilisateur (les fichiers sont analysés en local par clamd) | Profil éteint | Ne pas activer le profil, ou miroir de signatures interne |
| Fonds de carte : `data.geopf.fr`, `basemaps.cartocdn.com`, `demotiles.maplibre.org` (depuis le navigateur) | `CORE_EXTERNAL_BASEMAPS_ENABLED` | Adresse IP et emprise consultée par l'utilisateur | `true` | `CORE_EXTERNAL_BASEMAPS_ENABLED=false` (fond vierge, CSP fermée) |
| Chromium d'export (rendu PDF/PNG) | `CORE_EXPORT_EGRESS_ALLOWLIST` | Requêtes de tuiles et ressources de la page rendue | Tous hôtes publics | Restreindre l'allowlist |
| Observabilité OTel | `OTEL_EXPORTER_OTLP_ENDPOINT` | Traces, métriques, journaux techniques | Vide (aucun export) | Laisser vide ou collecteur interne |
| Moissonnage (STAC, ArcGIS, OGC, CSW, CKAN) | `CORE_HARVEST_EGRESS_ALLOWLIST` | Requêtes de lecture vers les catalogues moissonnés | Sources choisies par l'administrateur | Restreindre l'allowlist, ne pas créer de source |
| Webhooks d'alerte et sortants | `CORE_ALERTS_EGRESS_ALLOWLIST` | Contenu de l'alerte / de l'événement, signé HMAC | Aucun webhook | Restreindre l'allowlist |
| COG référencés sans copie (`POST /v1/raster/references`), lus par GDAL et TiTiler | `CORE_RASTER_REFERENCE_ALLOWLIST` | Requêtes Range vers le COG distant (emprise et zoom consultés) | Vide : référencement refusé | Laisser vide |
| Connecteurs de pipeline (REST, bases, stockage, messagerie) | `CORE_PIPELINES_EGRESS_ALLOWLIST` | Données lues ou écrites par le pipeline | Aucun pipeline | Restreindre l'allowlist |
| E-mails (canal d'alerte, rapports) | secret SMTP du canal d'alerte | Destinataire et contenu du message | Aucun canal | Ne pas configurer de canal e-mail |

Liste des services effectivement activés sur cette instance : À compléter par l'exploitant.

## Mode souverain

Configuration où aucune donnée ne quitte l'UE ni le réseau de l'exploitant :

- `CORE_EXTERNAL_BASEMAPS_ENABLED=false` : aucun fond de carte tiers ; fonds par tenant hébergés en interne.
- `CORE_LLM_EGRESS_ALLOWLIST` : n'y lister que des hôtes hébergés dans l'UE ou sur votre réseau ; tout fournisseur d'organisation hors liste est refusé à l'enregistrement (SEC-22). Un LLM auto-hébergé (vLLM, Ollama) sur le réseau interne convient.
- Géocodage auto-hébergé (Addok, Nominatim) dans `CORE_GEOCODING_URL`, allowlist restreinte à son hôte.
- `CORE_EMBEDDING_PROVIDER=fake` ou endpoint interne ; `OTEL_EXPORTER_OTLP_ENDPOINT` interne ou vide.
- Le copilote affiche à chaque utilisateur l'hôte qui reçoit ses messages (`GET /v1/me` → `copilotProviderHost`).

Choix retenus par l'exploitant : À compléter par l'exploitant.
