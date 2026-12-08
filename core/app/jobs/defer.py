# SPDX-License-Identifier: Apache-2.0
"""`.defer()` procrastinate tolérant aux pannes brèves du pool (AUD-025)."""

import logging
import time
from collections.abc import Callable

from procrastinate.exceptions import AppNotOpen

from app.error_codes import ErrorCode
from app.errors import ApiError

logger = logging.getLogger(__name__)


def defer_resilient(call: Callable[[], object], *, attempts: int = 3, delay: float = 0.2) -> None:
    for i in range(attempts):
        try:
            call()
            return
        except AppNotOpen:
            logger.warning("defer impossible : app procrastinate non ouverte", exc_info=True)
            break  # non transitoire : réessayer ne ferait qu'attendre
        except Exception:
            logger.warning("defer échoué (tentative %d/%d)", i + 1, attempts, exc_info=True)
            if i + 1 < attempts:
                time.sleep(delay * 2**i)
    raise ApiError(
        503, ErrorCode.FILE_DE_JOBS_INDISPONIBLE_R_ESSAYEZ, "File de jobs indisponible, réessayez."
    )
