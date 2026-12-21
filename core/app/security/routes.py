# SPDX-License-Identifier: Apache-2.0
"""P10 / SEC-17 : CSP de la page d'intégration `/embed/:token`, calculée pour CE lien.

Lue par le nginx du shell en sous-requête `auth_request` (contrat interne nginx↔cœur, hors
schéma OpenAPI). Traefik ne pose plus de CSP sur `/embed/` : son `customResponseHeaders`
remplace l'en-tête de même nom renvoyé par l'amont (vérifié sur traefik:v3.7.13), il écraserait
le `frame-ancestors` propre au lien. Vit dans `app.security` (au-dessus d'`app.items` et
d'`app.sharing` dans le contrat de couches)."""

import time

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.db import get_session
from app.items import repository as items_repo
from app.items.service import link_creator_can_still_share
from app.security.service import compute_csp_allowlist
from app.security.traefik_render import build_csp_value
from app.settings import get_settings
from app.sharing import repository as sharing_repo
from app.sharing.share_links import ShareLinkTokenError, decode_share_link_token

router = APIRouter(tags=["share-links"])

# ponytail: cache par process (60 s), partagé si la charge le justifie.
_EMBED_CSP_CACHE: tuple[float, str] | None = None


def _embed_base_csp(session: Session) -> str:
    global _EMBED_CSP_CACHE
    now = time.monotonic()
    if _EMBED_CSP_CACHE is None or _EMBED_CSP_CACHE[0] < now:
        value = build_csp_value(compute_csp_allowlist(session), frame_ancestors=False)
        _EMBED_CSP_CACHE = (now + 60, value)
    return _EMBED_CSP_CACHE[1]


@router.get("/share-links/{token}/frame-policy", status_code=204, include_in_schema=False)
def share_link_frame_policy(
    token: str, session: Session = Depends(get_session, scope="function")
) -> Response:
    """Publique (comme la résolution du lien) ; ne révèle rien que la page ne publie déjà au
    navigateur. Toujours 204 : `auth_request` traite tout autre statut comme une erreur (500).

    - `X-Embed-Csp` : CSP de base de la page (même valeur que l'ancien middleware Traefik
      `csp-dynamic-embed`), posée par nginx en `enforce` ou `report-only` selon `X-Embed-Csp-Mode`.
    - `X-Embed-Frame-Ancestors` : politique de cadrage du lien, posée par nginx comme CSP
      séparée et TOUJOURS appliquée — même en `report-only`, sinon la restriction choisie par
      l'auteur serait sans effet. Absent quand le lien est intégrable partout ; jeton inconnu,
      expiré ou révoqué → `frame-ancestors 'none'` (la page affiche de toute façon l'erreur)."""
    try:
        claims = decode_share_link_token(token)
        link = sharing_repo.get_active_share_link(
            session, tenant_id=claims.tenant_id, link_id=claims.share_link_id
        )
    except ShareLinkTokenError:
        link = None
    # Suivi revue t15 : même recoupement que resolve_share_link_route (c01-005), sinon la
    # politique publiée divergerait de celle de la résolution.
    if link is not None:
        facts = items_repo.get_access_facts(
            session, tenant_id=claims.tenant_id, item_id=claims.item_id
        )
        if (
            link.item_id != claims.item_id
            or facts is None
            or not link_creator_can_still_share(session, created_by=link.created_by, facts=facts)
        ):
            link = None
    ancestors = "'none'" if link is None else " ".join(link.allowed_origins or [])
    headers = {
        "X-Embed-Csp": _embed_base_csp(session),
        "X-Embed-Csp-Mode": get_settings().core_csp_mode,
    }
    if ancestors:
        headers["X-Embed-Frame-Ancestors"] = f"frame-ancestors {ancestors}"
    return Response(status_code=204, headers=headers)
