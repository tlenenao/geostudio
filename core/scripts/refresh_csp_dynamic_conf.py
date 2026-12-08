# SPDX-License-Identifier: Apache-2.0
"""Rend la CSP dynamique de Traefik au démarrage du worker (revue t15 b) : le créneau périodique
courant peut déjà avoir été pris par le worker précédent, et `csp-dynamic-sandbox` (nouveau
middleware) manquerait alors jusqu'au suivant (≤ 5 min). Jamais bloquant : le balayage réessaie."""

import logging
import sys

from app.security.jobs import refresh_csp_dynamic_conf_task

logger = logging.getLogger(__name__)


def main() -> int:
    try:
        refresh_csp_dynamic_conf_task(timestamp=0)
    except Exception:
        logger.exception("rendu initial de la CSP dynamique en échec (balayage périodique)")
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    sys.exit(main())
