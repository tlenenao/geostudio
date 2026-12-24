# SPDX-License-Identifier: Apache-2.0
"""Routes du gate /admin/* — montées uniquement quand
CORE_ADMIN_TOOLS_ENABLED est actif (app.main, même patron que
app.tileset3d/app.export). Trois endpoints : lancement (Bearer, appelé par
le shell), bootstrap de session (jeton de lancement à durée de vie courte
(60s) -> cookie, atteint par navigation directe du navigateur depuis l'URL
renvoyée par le lancement, jeton en champ de formulaire POST — REV-442),
et vérification (appelée par le forwardAuth de
Traefik, jamais par le shell — cf. plan d'implémentation, Tâche 4)."""

from typing import Literal

from fastapi import APIRouter, Cookie, Depends, Form, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.admin_tools.tokens import (
    AdminToolsTokenError,
    decode_launch_token,
    decode_session_token,
    mint_launch_token,
    mint_session_token,
)
from app.auth.dependency import get_current_user
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.roles.guards import RequirePrivilege, has_privilege
from app.roles.privileges import Privilege
from app.settings import get_settings
from app.users.models import User

router = APIRouter()

ToolName = Literal["titiler", "grafana"]
# Cibles de redirection figées : jamais construites depuis la saisie.
# Martin retiré (GEO-23).
_ADMIN_PATHS: dict[str, str] = {t: f"/admin/{t}/" for t in ("titiler", "grafana")}
# REV-433 : préfixe __Host- (ASVS V3.3.1/V3.3.3) — le navigateur n'accepte ce cookie que Secure,
# sans Domain et en Path=/ : ni un sous-domaine ni une réponse en clair ne peuvent le poser.
_SESSION_COOKIE = "__Host-gs_admin_session"
_SESSION_MAX_AGE_SECONDS = 1800


class LaunchAdminToolResponse(BaseModel):
    """REV-442 (ASVS V14.2.1) : le jeton de lancement n'est jamais dans l'URL
    (journaux du proxy, historique, Referer) ; le shell le POSTe en champ
    de formulaire `token` vers `url`."""

    url: str
    token: str


@router.post(
    "/admin-tools/launch/{tool}",
    dependencies=[Depends(RequirePrivilege(Privilege.SETTINGS_INSTANCE_MANAGE.value))],
)
def launch_admin_tool(
    tool: ToolName,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> LaunchAdminToolResponse:
    base = get_settings().core_base_url
    token = mint_launch_token(sub=user.id, tool=tool)
    # /admin-tools/session/{tool} (juste en dessous) est un GET normal du
    # même routeur — nesté sous /v1 comme tout le reste (SP-57b) — jamais
    # rechargé via createBase()/coreUrl (le navigateur l'ouvre directement
    # via un formulaire POST, cf. AdminInfrastructurePage.tsx), donc le préfixe
    # doit être posé ici explicitement.
    return LaunchAdminToolResponse(url=f"{base}/v1/admin-tools/session/{tool}", token=token)


@router.post("/admin-tools/session/{tool}")
def bootstrap_admin_tool_session(tool: ToolName, token: str = Form()) -> Response:
    try:
        claims = decode_launch_token(token)
    except AdminToolsTokenError as exc:
        raise ApiError(401, ErrorCode.INVALID_LAUNCH_TOKEN, "invalid launch token") from exc
    if claims.tool != tool:
        raise ApiError(401, ErrorCode.INVALID_LAUNCH_TOKEN, "invalid launch token")
    session_token = mint_session_token(sub=claims.sub)
    # Le cœur ne sert pas /admin : en dev il tourne sur un autre port que
    # Traefik, d'où une redirection absolue vers la passerelle (P17.03).
    gateway = get_settings().core_admin_tools_gateway_url.rstrip("/")
    # 303 : la navigation POST se poursuit en GET vers l'outil.
    response = RedirectResponse(url=f"{gateway}{_ADMIN_PATHS[tool]}", status_code=303)
    response.set_cookie(
        key=_SESSION_COOKIE,
        value=session_token,
        max_age=_SESSION_MAX_AGE_SECONDS,
        httponly=True,
        secure=True,
        samesite="strict",
        path="/",
    )
    return response


@router.get("/admin-tools/verify")
def verify_admin_tool_session(
    gs_admin_session: str | None = Cookie(default=None, alias=_SESSION_COOKIE),
    session: Session = Depends(get_session, scope="function"),
) -> Response:
    if gs_admin_session is None:
        raise ApiError(403, ErrorCode.NO_ADMIN_SESSION, "no admin session")
    try:
        claims = decode_session_token(gs_admin_session)
    except AdminToolsTokenError as exc:
        raise ApiError(403, ErrorCode.INVALID_ADMIN_SESSION, "invalid admin session") from exc
    # SP-42/F-securite-surfaces-03 : le cookie de session (30 min) n'était
    # jamais revérifié en base — une révocation du privilège en cours de
    # session restait sans effet jusqu'à expiration. Appelée par le
    # forwardAuth Traefik à CHAQUE sous-requête vers /admin/titiler|
    # grafana, cette route relit donc désormais le rôle courant de
    # l'utilisateur à chaque appel, exactement comme le fait toute autre
    # route gardée par require_privilege/has_privilege dans ce dépôt.
    user = session.get(User, claims.sub)
    if (
        user is None
        or not user.is_active
        or not has_privilege(session, user, Privilege.SETTINGS_INSTANCE_MANAGE.value)
    ):
        raise ApiError(403, ErrorCode.ADMIN_SESSION_REVOKED, "admin session revoked")
    return Response(status_code=200)
