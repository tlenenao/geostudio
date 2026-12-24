# Téléversements : types, tailles, fichiers refusés

> REV-448, ASVS V5.1.1. État du code au 2026-12-23. Les plafonds notés `app.module.NOM` = N ou
> `CORE_…` = N sont relus dans le code par `core/tests/test_asvs_documents.py`.

Les gros fichiers ne transitent pas par le cœur : le navigateur les dépose directement dans le
stockage objet (MinIO) par une URL présignée de 15 minutes, signée pour **une taille exacte**
annoncée à l'avance ; le cœur relit ensuite la taille réelle et le contenu avant de les accepter.
Les petits fichiers (vignettes, icônes, XLSForm, soumission publique) passent en `multipart` et
sont lus avec une borne (plafond + 1 octet au plus).

| Fonction | Formats acceptés | Contrôle du type | Taille maximale |
|---|---|---|---|
| Import de données | GeoJSON, CSV, XLSX, GeoPackage, FlatGeobuf, Shapefile zippé, FileGDB zippée, KML/KMZ, GML, DXF, DGN, JSON Lines, XML, GeoParquet | extension sur liste fermée (`core/app/ingestion/importer.py`) puis signature : en-tête GPKG et FlatGeobuf exigés, membres `.vrt` refusés dans un zip | `CORE_UPLOAD_MAX_BYTES` = 536870912 (512 Mio) ; décompressé : `app.ingestion.parsers.archive._MAX_ZIP_UNCOMPRESSED` = 2147483648 (2 Gio), au plus `app.ingestion.parsers.archive._MAX_ZIP_MEMBERS` = 10000 fichiers, taux de compression au plus `app.ingestion.parsers.archive._MAX_ZIP_RATIO` = 200 |
| Pièces jointes d'une entité | images JPEG/PNG/GIF/WebP, audio, vidéo, PDF ; le champ fixe la famille (`image`, `audio`, `video`, `file`) | **par le contenu** (nombres magiques, `core/app/upload_sniff.py`) ; exécutables refusés par signature et par extension | `app.attachments.routes.MAX_ATTACHMENT_BYTES` = 26214400 (25 Mio) |
| Soumission publique (formulaire anonyme) | mêmes familles que les pièces jointes | par le contenu, comme les pièces jointes | `app.public_submit.service.MAX_FILE_BYTES` = 10485760 (10 Mio) par fichier, `app.public_submit.service.MAX_TOTAL_BYTES` = 26214400 (25 Mio) au total, corps JSON `app.public_submit.service.MAX_PAYLOAD_BYTES` = 65536 |
| Vignettes d'item | toute image | type **déclaré** `image/*` seulement ; SVG non assaini (REV-443) | `app.items.routes._MAX_THUMBNAIL_BYTES` = 2097152 (2 Mio) |
| Icônes de carte | PNG, SVG | type déclaré sur liste blanche ; SVG analysé par defusedxml, filtré par liste blanche d'éléments et d'attributs puis resérialisé (`core/app/mapicons/svg.py`) | `app.mapicons.schemas.MAX_ICON_BYTES` = 200000, lu par morceaux |
| Tilesets 3D | zip contenant un `tileset.json` | structure du zip validée en job, chemins relatifs seulement | `CORE_TILESET3D_MAX_TOTAL_BYTES` = 21474836480 (20 Gio), entrée au plus `CORE_TILESET3D_MAX_ENTRY_BYTES` = 2147483648, au plus `CORE_TILESET3D_MAX_ENTRIES` = 20000 entrées, `tileset.json` au plus `app.tileset3d.storage.MAX_TILESET_JSON_BYTES` = 67108864 |
| Raster | GeoTIFF (converti en COG) | ouvert par GDAL en job ; clé d'objet imposée par le cœur | `CORE_RASTER_MAX_UPLOAD_BYTES` = 2147483648 (2 Gio), conversion bornée à `CORE_RASTER_CONVERSION_TIMEOUT_SECONDS` = 900 s |
| Terrain (MNT) | GeoTIFF d'altitude | ouvert par GDAL en job ; clé d'objet imposée par le cœur | `CORE_TERRAIN3D_MAX_UPLOAD_BYTES` = 2147483648 (2 Gio), conversion bornée à `CORE_TERRAIN3D_CONVERSION_TIMEOUT_SECONDS` = 900 s |
| XLSForm | classeur `.xlsx` | conteneur zip vérifié contre les bombes (même garde que l'import) | `app.xlsform.parser.MAX_BYTES` = 2097152 (2 Mio) |

Le quota de stockage du tenant (`CORE_QUOTA_MAX_STORAGE_BYTES_PER_TENANT`, si les quotas sont
actifs) s'applique en plus à chaque dépôt.

## Fichier refusé ou malveillant

| Cas | Réponse | Sort du fichier |
|---|---|---|
| taille annoncée au-delà du plafond | `413` avant toute URL présignée | jamais déposé |
| taille réelle différente de l'annonce | dépôt refusé par le stockage (taille incluse dans la signature) ; taille réelle relue par le cœur avant acceptation | jamais accepté |
| pièce jointe trop grosse ou de type interdit (exécutable, famille non conforme) | `400` ou `415` | supprimé du stockage immédiatement |
| dépassement du quota de stockage | `413 quota_exceeded` | supprimé du stockage immédiatement |
| import illisible, format non supporté, bombe zip, VRT, signature absente | job d'import en échec avec le motif | source supprimée par l'expiration du bucket d'import (7 jours) |
| SVG d'icône avec entité XML ou DTD, illisible, ou vide après assainissement | `400` | jamais stocké |
| SVG d'icône avec script, gestionnaire d'événement ou référence externe | accepté | éléments et attributs hors liste blanche retirés avant stockage |
| tileset 3D invalide (chemin hors racine, entrée trop grosse, `tileset.json` absent) | job en échec | zip non publié |

Aucune analyse antivirus n'est faite par défaut (ClamAV en profil optionnel : REV-451). Posée, elle
couvre import, pièces jointes, soumission publique, vignettes, icônes, XLSForm, rasters et terrains ;
les tilesets 3D (REV-598) et les sources distantes (COG par référence, moissonnage, référentiels,
lecteurs de pipeline : REV-600, exclusion décidée le 2026-12-24, ADR 0045) ne sont pas analysés. Les fichiers
servis en retour portent un nom assaini et un `Content-Disposition` d'attachement
(`core/app/attachments/routes.py`). Règle pour l'exploitant : un fichier déposé par un tiers n'est
pas digne de confiance tant qu'il n'a pas été ouvert dans un outil à jour ; GeoStudio n'exécute
jamais un fichier téléversé, il le lit en bibliothèque (GDAL, openpyxl, pyarrow).
