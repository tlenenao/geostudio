# SPDX-License-Identifier: Apache-2.0
# Source UNIQUE des buckets MinIO sauvegardés (OPS-03), sourcée par backup.sh, restore.sh
# et scripts/replay/drill.sh. Ajouter un bucket ici l'ajoute aux trois. POSIX : restore.sh
# est en sh, d'où une chaîne (les noms de buckets ne contiennent jamais d'espace).
# Exclusions volontaires (régénérables, journal RGPD) : cf. backup.sh et
# core/tests/test_deployability.py::BACKUP_EXCLUDED_BUCKETS.
# shellcheck disable=SC2034 # consommée par les scripts qui sourcent ce fichier
BACKUP_BUCKETS="${S3_THUMBNAILS_BUCKET:-geostudio-thumbnails} \
${S3_UPLOADS_BUCKET:-geostudio-uploads} \
${S3_CDC_BUCKET:-geostudio-cdc} \
${S3_TILESET3D_BUCKET:-geostudio-tileset3d} \
${S3_TERRAIN3D_BUCKET:-geostudio-terrain3d} \
${S3_RASTER_BUCKET:-geostudio-raster} \
${S3_MAPICONS_BUCKET:-geostudio-mapicons} \
${S3_ATTACHMENTS_BUCKET:-geostudio-attachments}"
