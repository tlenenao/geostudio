# SPDX-License-Identifier: Apache-2.0
import os

# R09 : orjson (GHSA-x24x-6cph-g679 critique, -8w9h-qcf8-jg86, -xx49-6mph-j9xm) n'a pas de
# correctif amont et dlt l'importe en dur, mais dlt choisit son codec JSON à l'import selon
# DLT_USE_JSON : forcé ici (tout import de dlt passe par app.pipelines), jamais par défaut,
# pour que les données des connecteurs ne passent jamais par orjson.
os.environ["DLT_USE_JSON"] = "simplejson"
