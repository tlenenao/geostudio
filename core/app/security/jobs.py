# SPDX-License-Identifier: Apache-2.0
"""Tâche procrastinate périodique : recalcule l'allowlist CSP dynamique
(SP-48/GAP-72) et écrit le fragment de configuration Traefik (provider
fichier) qui la porte. Reproduit le patron exact des tâches @app.periodic
existantes (app/reports/jobs.py::sweep_report_schedules_task) — même
queue ("maintenance"), même cadence ("*/5 * * * *"), même app.jobs.common.
session_factory().

CSP_DYNAMIC_CONF_PATH est une CONSTANTE, pas un réglage d'environnement
(spec SP-48 §2.4, décision explicite : « pas de nouvelle variable
d'environnement, juste une constante de chemin partagée entre la tâche
périodique et la commande Traefik ») — le chemin doit être identique des
deux côtés du volume nommé csp-dynamic-conf, jamais reréglable
indépendamment l'un de l'autre."""

import logging
import os

from app.db import request_scoped_session
from app.jobs import app
from app.jobs.common import session_factory as _session_factory
from app.security.service import compute_csp_allowlist
from app.security.traefik_render import render_dynamic_conf
from app.settings import get_settings

logger = logging.getLogger(__name__)

CSP_DYNAMIC_CONF_PATH = "/csp-dynamic/dynamic-conf.yml"


@app.periodic(cron="*/5 * * * *")
@app.task(queue="maintenance", queueing_lock="refresh_csp_dynamic_conf_task")
def refresh_csp_dynamic_conf_task(timestamp: int) -> None:
    # Pas de volume partagé avec Traefik (Helm : la CSP est statique, portée
    # par le snippet nginx du shell) — rien à écrire, et surtout pas un job en
    # échec toutes les 5 min (AUD-030). En compose, le volume crée le dossier.
    if not os.path.isdir(os.path.dirname(CSP_DYNAMIC_CONF_PATH)):
        return
    mode = get_settings().core_csp_mode
    factory = _session_factory()
    with request_scoped_session(factory) as session:
        allowlist = compute_csp_allowlist(session)
    rendered = render_dynamic_conf(allowlist, mode=mode)
    # AUD-089 : écriture atomique — Traefik surveille le fichier et ne doit
    # jamais lire un fragment à moitié écrit.
    tmp = CSP_DYNAMIC_CONF_PATH + ".tmp"
    with open(tmp, "w") as f:
        f.write(rendered)
    os.replace(tmp, CSP_DYNAMIC_CONF_PATH)
    logger.info(
        "allowlist CSP recalculée (mode=%s) : %d hôte(s) img/connect, %d hôte(s) script "
        "(img/connect/script enforcés si mode=enforce)",
        mode,
        len(allowlist.img_hosts),
        len(allowlist.script_hosts),
    )
