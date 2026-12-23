# SPDX-License-Identifier: Apache-2.0
from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from opentelemetry import metrics
from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.auth.dependency import get_current_user, get_current_user_optional
from app.configs import repository as repo
from app.configs.alert_validation import validate_alert_payload as _validate_alert_payload
from app.configs.bookmark_validation import validate_bookmark_payload as _validate_bookmark_payload
from app.configs.dataset_validation import validate_dataset_payload as _validate_dataset_payload
from app.configs.document_validation import validate_document
from app.configs.guest_access import (
    GuestActor,
    anonymous_can_read,
    authorize_guest_item_read,
    get_share_link_actor,
    read_tenant_id,
)
from app.configs.map_widgets import map_item_ids, validate_map_references
from app.configs.pipeline_validation import validate_pipeline_payload as _validate_pipeline_payload
from app.configs.report_validation import validate_report_payload as _validate_report_payload
from app.configs.repository import ConfigRead, RevisionInfo
from app.configs.schemas import BuilderConfig
from app.configs.service import (
    _require_etl_enabled_for_pipeline,
    _require_export_enabled_for_report,
    _validate_extension_scope,
    create_config_service,
)
from app.configs.terrain3d_validation import (
    validate_terrain3d_payload as _validate_terrain3d_payload,
)
from app.configs.tileset3d_validation import (
    validate_tileset3d_payload as _validate_tileset3d_payload,
)
from app.configs.widget_registry import validate_widget_types, with_warnings
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.input_model import InputModel
from app.items import repository as items_repo
from app.items.models import Item
from app.items.service import IF_MATCH_REQUIRED_DETAIL
from app.outbox.emit import emit
from app.roles.guards import require_privilege
from app.roles.kind_registry import privilege_for_kind
from app.sharing.authorization import can
from app.sharing.emit_filter import creator_can_read
from app.users.models import User

router = APIRouter()

_meter = metrics.get_meter(__name__)
_apps_runtime_executions_counter = _meter.create_counter(
    "geostudio.apps.runtime_executions",
    unit="1",
    description="GET config calls with mode=runtime",
)


class CreateConfigRequest(InputModel):
    title: str
    config: BuilderConfig
    slug: str | None = None


class RollbackRequest(InputModel):
    version: int


def _parse_if_match(value: str | None) -> int | None:
    """`If-Match: "3"` (ou `W/"3"`, ou `3`) = version lue par le client.
    REV-383 : l'en-tête est OBLIGATOIRE (428 sinon) ; `*` = écrasement explicite."""
    if value is None:
        raise ApiError(428, ErrorCode.IF_MATCH_REQUIRED, IF_MATCH_REQUIRED_DETAIL)
    if value.strip() == "*":
        return None
    try:
        return int(value.strip().removeprefix("W/").strip('"'))
    except ValueError:
        raise ApiError(
            400, ErrorCode.INVALID_IF_MATCH_VERSION, "invalid If-Match version"
        ) from None


def _update_guarded(
    session: Session,
    config_id: str,
    config: BuilderConfig,
    *,
    tenant_id: str,
    if_match: str | None,
) -> ConfigRead | None:
    try:
        return repo.update_config(
            session,
            config_id,
            config,
            tenant_id=tenant_id,
            expected_version=_parse_if_match(if_match),
        )
    except repo.StaleConfigVersion as exc:
        raise ApiError(
            412,
            ErrorCode.STALE_VERSION_THE_CONFIG_IS_NOW_AT_VERSION,
            f"stale version: the config is now at version {exc.current}",
        ) from None


def _require_access(session: Session, *, user: User, item_id: str, action: str) -> None:
    facts = items_repo.get_access_facts(session, tenant_id=user.tenant_id, item_id=item_id)
    if facts is None or not can(session, user_id=user.id, action="read", item=facts):
        raise ApiError(404, ErrorCode.NOT_FOUND, "not found")
    if action != "read" and not can(session, user_id=user.id, action=action, item=facts):
        raise ApiError(403, ErrorCode.NOT_ALLOWED, "not allowed")


def _require_no_reverse_references(session: Session, *, tenant_id: str, item_id: str) -> None:
    # SP-42/F-coeur-contenu-04 : sans cette garde, DELETE /items/{id} (ou
    # /configs/by-item/{id}) supprimait un Dataset/Bookmark/Pipeline encore
    # référencé par une AlertRule/un ReportSchedule/un autre Dataset,
    # laissant une config orpheline silencieuse (204, aucun signal).
    referencing = repo.find_referencing_config_kinds(session, tenant_id=tenant_id, item_id=item_id)
    if referencing:
        raise ApiError(
            409, ErrorCode.REFERENCED_BY_OTHER_ITEMS, repo.referencing_message(referencing)
        )


def _delete_config_and_item(session: Session, config_id: str, item_id: str, tenant_id: str) -> None:
    from sqlalchemy import delete

    from app.configs.models import Config, ConfigRevision
    from app.sharing.models import ItemShare

    # GEO-22 : couvre les 3 routes de suppression (identifiant seul, ADR 0027) ; émis AVANT
    # la suppression pour que `can()` (P5) lise encore l'item.
    facts = items_repo.get_access_facts(session, tenant_id=tenant_id, item_id=item_id)
    emit(
        session,
        tenant_id=tenant_id,
        event_type="item.deleted",
        payload={"itemId": item_id},
        only_if=creator_can_read(session, facts),
    )
    session.execute(delete(ConfigRevision).where(ConfigRevision.config_id == config_id))
    session.execute(delete(Config).where(Config.id == config_id))
    session.execute(delete(ItemShare).where(ItemShare.item_id == item_id))
    session.execute(delete(Item).where(Item.id == item_id, Item.tenant_id == tenant_id))
    session.flush()


# _validate_extension_scope, _require_etl_enabled_for_pipeline et
# _require_export_enabled_for_report vivent désormais uniquement dans
# app.configs.service (importées ci-dessus) — revue finale SP-43 (Important
# I1) : ce module en recréait des copies byte-équivalentes, rouvrant la
# classe de défaut "même règle à N sites" que SP-43 devait fermer (create_
# config utilisait déjà les copies de service.py, update_config/rollback
# utilisaient celles-ci ; un changement appliqué à une seule copie aurait
# fait diverger silencieusement create vs update).


# SP-43 Étape 1 : le mapping kind->privilège vit désormais dans
# app.roles.kind_registry (privilege_for_kind), seule source de vérité,
# consommée aussi par app.mcp.tools, app.tileset3d.routes,
# app.terrain3d.routes et app.pipelines.routes — remplace le dict privé qui
# vivait ici et que ces 4 autres sites couplaient chacun différemment (import
# de nom privé, import du dict lui-même, recopie de valeur en dur), un défaut
# rouvert 3 fois avant SP-42 (cf. spec SP-43 §1.1). Rationale du mapping
# lui-même : voir la docstring de kind_registry.py.
def _require_privilege_for_kind(session: Session, user: User, config: BuilderConfig) -> None:
    require_privilege(session, user, privilege_for_kind(config.kind))


# SP-42, revue des lots de correctifs 2/3bis (point 3, Important) :
# _require_privilege_for_kind ci-dessus se cale sur le kind SOUMIS dans la
# requête, jamais sur celui déjà enregistré pour cet item — repo.update_config
# ne compare (et ne mute) jamais Config.kind (vérifié par lecture directe de
# app/configs/repository.py). Qui détient `write` sur un item "map" mais
# seulement analytics.view (pas maps.manage — cas réel : l'Analyste) pouvait
# donc écraser la config de cette map en soumettant kind="bookmark" : la
# garde consultait alors le privilège du kind soumis, pas celui de l'item.
# Sur toute mise à jour d'une config déjà existante (jamais à la création,
# où il n'existe encore aucun kind enregistré à comparer), le kind soumis
# doit être identique à celui déjà enregistré — sinon 400, avant même de
# consulter le catalogue de privilèges.
def _require_kind_matches_existing(existing_kind: str, submitted_kind: str) -> None:
    if submitted_kind != existing_kind:
        raise ApiError(
            400,
            ErrorCode.CONFIG_KIND_CANNOT_CHANGE_ON_UPDATE_ITEM_IS_GOT,
            f"config kind cannot change on update: item is '{existing_kind}', "
            f"got '{submitted_kind}'",
        )


@router.post("/configs", response_model=ConfigRead, status_code=status.HTTP_201_CREATED)
def create_config(
    request: CreateConfigRequest,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> ConfigRead:
    created = create_config_service(
        session, request.config, title=request.title, user=user, slug=request.slug
    )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="config.create",
        object_type="config",
        object_id=created.config.id,
        payload={"title": request.title, "kind": request.config.kind},
    )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="item.create",
        object_type="item",
        object_id=created.item.id,
        payload={"title": request.title},
    )
    return created.config


@router.get("/configs/{config_id}", response_model=ConfigRead)
def get_config(
    config_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> ConfigRead:
    result = repo.get_config(session, config_id)
    if result is None or result.itemId is None:
        raise ApiError(404, ErrorCode.CONFIG_NOT_FOUND, "config not found")
    _require_access(session, user=user, item_id=result.itemId, action="read")
    return with_warnings(session, result, tenant_id=user.tenant_id)


@router.put("/configs/{config_id}", response_model=ConfigRead)
def update_config(
    config_id: str,
    config: BuilderConfig,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    if_match: str | None = Header(default=None),
) -> ConfigRead:
    existing = repo.get_config(session, config_id)
    if existing is None or existing.itemId is None:
        raise ApiError(404, ErrorCode.CONFIG_NOT_FOUND, "config not found")
    _require_access(session, user=user, item_id=existing.itemId, action="write")
    _require_kind_matches_existing(existing.kind, config.kind)
    _require_privilege_for_kind(session, user, config)
    _require_etl_enabled_for_pipeline(config)
    _require_export_enabled_for_report(config)
    validate_document(config)
    validate_widget_types(session, config, tenant_id=user.tenant_id)
    validate_map_references(
        session,
        config,
        user_id=user.id,
        tenant_id=user.tenant_id,
        previous=set(map_item_ids(existing.config)),
    )
    _validate_extension_scope(session, config, tenant_id=user.tenant_id)
    _validate_dataset_payload(session, config, user=user)
    _validate_bookmark_payload(session, config, user=user)
    _validate_pipeline_payload(session, config, user=user)
    _validate_alert_payload(session, config, user=user)
    _validate_report_payload(session, config, user=user)
    _validate_tileset3d_payload(session, config, user=user)
    _validate_terrain3d_payload(session, config, user=user)

    result = _update_guarded(
        session, config_id, config, tenant_id=user.tenant_id, if_match=if_match
    )
    if result is None:
        raise ApiError(404, ErrorCode.CONFIG_NOT_FOUND, "config not found")
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="config.update",
        object_type="config",
        object_id=config_id,
        payload={},
    )
    return result


@router.get("/configs/{config_id}/revisions", response_model=list[RevisionInfo])
def list_revisions(
    config_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> list[RevisionInfo]:
    existing = repo.get_config(session, config_id)
    if existing is None or existing.itemId is None:
        raise ApiError(404, ErrorCode.CONFIG_NOT_FOUND, "config not found")
    _require_access(session, user=user, item_id=existing.itemId, action="read")
    return repo.list_revisions(session, config_id)


@router.get("/configs/{config_id}/revisions/{version}", response_model=ConfigRead)
def get_revision(
    config_id: str,
    version: int,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> ConfigRead:
    """F04 : contenu d'une version passée, pour la comparer à la courante. Lecture seule."""
    existing = repo.get_config(session, config_id)
    if existing is None or existing.itemId is None:
        raise ApiError(404, ErrorCode.CONFIG_NOT_FOUND, "config not found")
    _require_access(session, user=user, item_id=existing.itemId, action="read")
    config = repo.get_revision_config(session, config_id, version)
    if config is None:
        raise ApiError(404, ErrorCode.CONFIG_OR_VERSION_NOT_FOUND, "config or version not found")
    return existing.model_copy(update={"version": version, "config": config, "warnings": []})


@router.post("/configs/{config_id}/rollback", response_model=ConfigRead)
def rollback_config(
    config_id: str,
    request: RollbackRequest,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> ConfigRead:
    existing = repo.get_config(session, config_id)
    if existing is None or existing.itemId is None:
        raise ApiError(404, ErrorCode.CONFIG_NOT_FOUND, "config not found")
    _require_access(session, user=user, item_id=existing.itemId, action="write")

    # REV-271 : volontairement SANS garde If-Match. Restaurer une révision est
    # un geste explicite qui remplace l'état courant par une version choisie
    # dans l'historique ; il ne peut pas « écraser sans le savoir ». Les
    # éditeurs du shell relisent la config (donc la nouvelle version) dans
    # `onRestored` pour que leur prochain PUT porte la bonne version.
    # Le rollback écrit une nouvelle version comme le ferait un PUT, mais
    # sans repasser par aucun validateur de payload — un trou théorique tant
    # que rien n'appelait cette route, réel depuis que le panneau
    # « Historique » (SP-23) la câble sur les cinq éditeurs. Une vieille
    # version peut référencer une collection supprimée depuis, ou une
    # capacité éteinte depuis. On valide donc la config restaurée AVANT de
    # l'écrire, avec exactement la même séquence que update_config.
    candidate = repo.get_revision_config(session, config_id, request.version)
    if candidate is None:
        raise ApiError(404, ErrorCode.CONFIG_OR_VERSION_NOT_FOUND, "config or version not found")
    # SP-42, revue du lot de correctifs 1 (Important) : même trou que
    # create_config/update_config avant eafb02cc, resté ouvert ici — le
    # rollback rejoue "exactement la même séquence que update_config" (cf.
    # commentaire ci-dessus) mais sautait ce garde. Volontairement APRÈS
    # _require_access (mêmes ordres que create_config/update_config) et
    # HORS du try/except ci-dessous : un privilège manquant est un refus
    # d'autorisation (403), pas un problème de validité de la version
    # restaurée (422) — les deux ne doivent pas se confondre.
    #
    # SP-42, revue des lots de correctifs 2/3bis (point 3) : même défense en
    # profondeur qu'update_config/update_config_by_item ci-dessous — une
    # révision stockée dont le kind diverge de celui de l'item (Config.kind,
    # jamais muté par repo.update_config) ne peut apparaître qu'à travers une
    # exploitation historique du même défaut ou un accès direct au
    # repository ; /rollback ne doit pas la restaurer. Même raison de rang
    # (400, hors du try/except) que le garde de privilège juste après.
    _require_kind_matches_existing(existing.kind, candidate.kind)
    _require_privilege_for_kind(session, user, candidate)
    try:
        _require_etl_enabled_for_pipeline(candidate)
        _require_export_enabled_for_report(candidate)
        validate_document(candidate)
        validate_widget_types(session, candidate, tenant_id=user.tenant_id)
        validate_map_references(
            session,
            candidate,
            user_id=user.id,
            tenant_id=user.tenant_id,
            previous=set(map_item_ids(existing.config)),
        )
        _validate_extension_scope(session, candidate, tenant_id=user.tenant_id)
        _validate_dataset_payload(session, candidate, user=user)
        _validate_bookmark_payload(session, candidate, user=user)
        _validate_pipeline_payload(session, candidate, user=user)
        _validate_alert_payload(session, candidate, user=user)
        _validate_report_payload(session, candidate, user=user)
        _validate_tileset3d_payload(session, candidate, user=user)
        _validate_terrain3d_payload(session, candidate, user=user)
    except HTTPException as exc:
        raise ApiError(
            422,
            ErrorCode.LA_VERSION_N_EST_PLUS_VALIDE_ET_NE_PEUT_PAS_TRE_RESTAUR_E,
            f"la version {request.version} n'est plus valide et ne peut pas "
            f"être restaurée : {exc.detail}",
        ) from exc

    result = repo.rollback_config(session, config_id, request.version, tenant_id=user.tenant_id)
    if result is None:
        raise ApiError(404, ErrorCode.CONFIG_OR_VERSION_NOT_FOUND, "config or version not found")
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="config.rollback",
        object_type="config",
        object_id=config_id,
        payload={"restored_version": request.version},
    )
    return result


@router.delete("/configs/{config_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_config(
    config_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> Response:
    result = repo.get_config(session, config_id)
    if result is None or result.itemId is None:
        raise ApiError(404, ErrorCode.CONFIG_NOT_FOUND, "config not found")
    _require_access(session, user=user, item_id=result.itemId, action="delete")
    # SP-42, revue de la dernière passe de correctifs (point 6, Important) :
    # can()/_require_access(action="delete") autorise déjà un partage
    # "editor" — sans jamais consulter le privilège de domaine du kind
    # ENREGISTRÉ (même garde que _require_privilege_for_kind sur PUT). Un
    # Lecteur (0 privilège) à qui une map est partagée en editor détruisait
    # donc une map qu'il n'a pas le droit d'éditer.
    _require_privilege_for_kind(session, user, result.config)
    _require_no_reverse_references(session, tenant_id=user.tenant_id, item_id=result.itemId)

    _delete_config_and_item(session, config_id, result.itemId, user.tenant_id)
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="config.delete",
        object_type="config",
        object_id=config_id,
        payload={},
    )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="item.delete",
        object_type="item",
        object_id=result.itemId,
        payload={},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _anonymous_can_read_map(session: Session, item_id: str) -> bool:
    facts = items_repo.get_access_facts(
        session, tenant_id=read_tenant_id(session, None, None), item_id=item_id
    )
    if facts is None or not anonymous_can_read(facts) or facts.resource_type != "map":
        return False
    # REV-490 : un item déprécié n'est plus servi en anonyme, comme `/public/items`.
    item = items_repo.get_published_item(session, item_id=item_id, tenant_id=facts.tenant_id)
    return item is not None and item.contentStatus != "deprecated"


@router.get("/configs/by-item/{item_id}", response_model=ConfigRead)
def get_config_by_item(
    item_id: str,
    mode: str | None = None,
    session: Session = Depends(get_session, scope="function"),
    user: User | None = Depends(get_current_user_optional),
    guest: GuestActor | None = Depends(get_share_link_actor),
) -> ConfigRead:
    # GAP-19 (SDK d'embedding, Tâche 3) : premier chemin HTTP à accepter un
    # jeton invité (X-Share-Link-Token, app.configs.guest_access) en plus
    # d'un utilisateur authentifié — jamais les deux à la fois, jamais une
    # modification de can()/decide()/get_current_user. Un utilisateur
    # authentifié garde exactement le comportement d'avant ce chantier ;
    # sans utilisateur, seul un jeton invité valide pour CET item évite le
    # 404 (absence de jeton, jeton révoqué/expiré, ou item hors périmètre du
    # jeton se comportent tous de façon identique).
    #
    # Trouvaille de la revue finale de branche, corrigée ici : appartenir à
    # `guest.allowed_item_ids` (portée déclarée par la config elle-même, via
    # DataSource.datasetId) ne suffit pas — recoupé avec
    # can(user_id=guest.created_by, ...) pour cet item précis, sans quoi un
    # datasetId recopié dans une App donne accès au payload complet d'un
    # dataset (requêtes SQL/pipeline incluses) que le créateur du lien n'a
    # lui-même jamais eu le droit de lire.
    # C1 (revue finale v0.5-F) : un widget carte à `mapItemId` d'une app/d'un
    # site public lit sa carte ici, sans session ni jeton. Seule porte :
    # carte publiée (`is_published`) — jamais via l'app qui la référence (D13) —,
    # et seulement pour kind="map" (aucun autre payload exposé en anonyme).
    anonymous_map = user is None and guest is None and _anonymous_can_read_map(session, item_id)
    if user is not None:
        _require_access(session, user=user, item_id=item_id, action="read")
    elif anonymous_map:
        pass
    elif not authorize_guest_item_read(guest, item_id):
        raise ApiError(404, ErrorCode.CONFIG_NOT_FOUND, "config not found")
    elif guest is not None and item_id != guest.item_id:
        guest_item_facts = items_repo.get_access_facts(
            session, tenant_id=guest.tenant_id, item_id=item_id
        )
        if guest_item_facts is None or not can(
            session, user_id=guest.created_by, action="read", item=guest_item_facts
        ):
            raise ApiError(404, ErrorCode.CONFIG_NOT_FOUND, "config not found")
    result = repo.get_config_by_item(session, item_id)
    if result is None:
        raise ApiError(404, ErrorCode.CONFIG_NOT_FOUND, "config not found")
    if mode == "runtime":
        _apps_runtime_executions_counter.add(1)
    if user is None:
        if anonymous_map:
            return result
        if guest is None:  # inatteignable : authorize_guest_item_read l'a déjà exigé
            raise ApiError(401, ErrorCode.AUTHENTICATION_REQUIRED, "authentication required")
        return result  # invité : pas d'avertissements d'édition (REV-278)
    return with_warnings(session, result, tenant_id=user.tenant_id)


def save_config_by_item(
    session: Session,
    *,
    user: User,
    item_id: str,
    config: BuilderConfig,
    if_match: str | None,
    actor_kind: str = "user",
    extra_payload: dict[str, object] | None = None,
) -> ConfigRead:
    """Corps de PUT /configs/by-item/{id}, réutilisé par les correctifs de dépendances (DEPS)."""
    _require_access(session, user=user, item_id=item_id, action="write")
    existing = repo.get_config_by_item(session, item_id)
    if existing is None:
        raise ApiError(404, ErrorCode.CONFIG_NOT_FOUND, "config not found")
    _require_kind_matches_existing(existing.kind, config.kind)
    _require_privilege_for_kind(session, user, config)
    _require_etl_enabled_for_pipeline(config)
    _require_export_enabled_for_report(config)
    validate_document(config)
    validate_widget_types(session, config, tenant_id=user.tenant_id)
    validate_map_references(
        session,
        config,
        user_id=user.id,
        tenant_id=user.tenant_id,
        previous=set(map_item_ids(existing.config)),
    )
    _validate_extension_scope(session, config, tenant_id=user.tenant_id)
    _validate_dataset_payload(session, config, user=user)
    _validate_bookmark_payload(session, config, user=user)
    _validate_pipeline_payload(session, config, user=user)
    _validate_alert_payload(session, config, user=user)
    _validate_report_payload(session, config, user=user)
    _validate_tileset3d_payload(session, config, user=user)
    _validate_terrain3d_payload(session, config, user=user)
    result = _update_guarded(
        session, existing.id, config, tenant_id=user.tenant_id, if_match=if_match
    )
    if result is None:
        raise ApiError(404, ErrorCode.CONFIG_NOT_FOUND, "config not found")
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind=actor_kind,
        action="config.update",
        object_type="config",
        object_id=existing.id,
        payload={**(extra_payload or {})},
    )
    return result


@router.put("/configs/by-item/{item_id}", response_model=ConfigRead)
def update_config_by_item(
    item_id: str,
    config: BuilderConfig,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    if_match: str | None = Header(default=None),
) -> ConfigRead:
    return save_config_by_item(
        session, user=user, item_id=item_id, config=config, if_match=if_match
    )


@router.delete("/configs/by-item/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_config_by_item(
    item_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> Response:
    _require_access(session, user=user, item_id=item_id, action="delete")
    result = repo.get_config_by_item(session, item_id)
    if result is None:
        raise ApiError(404, ErrorCode.CONFIG_NOT_FOUND, "config not found")
    # SP-42, revue de la dernière passe de correctifs (point 6, Important) :
    # cf. commentaire jumeau sur delete_config ci-dessus.
    _require_privilege_for_kind(session, user, result.config)
    _require_no_reverse_references(session, tenant_id=user.tenant_id, item_id=item_id)
    _delete_config_and_item(session, result.id, item_id, user.tenant_id)
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="config.delete",
        object_type="config",
        object_id=result.id,
        payload={},
    )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="item.delete",
        object_type="item",
        object_id=item_id,
        payload={},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(
    item_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> Response:
    # Lives here, not in app/items/routes.py: deleting an item must also clear
    # its config_revisions before the DB cascades configs -> items (see plan
    # Architecture). app.items must never import app.configs, so this
    # cross-cutting orchestration belongs to the configs layer.
    _require_access(session, user=user, item_id=item_id, action="delete")
    result = repo.get_config_by_item(session, item_id)
    if result is None:
        raise ApiError(404, ErrorCode.ITEM_NOT_FOUND, "item not found")
    # SP-42, revue de la dernière passe de correctifs (point 6, Important) :
    # cf. commentaire jumeau sur delete_config ci-dessus.
    _require_privilege_for_kind(session, user, result.config)
    _require_no_reverse_references(session, tenant_id=user.tenant_id, item_id=item_id)
    _delete_config_and_item(session, result.id, item_id, user.tenant_id)
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="item.delete",
        object_type="item",
        object_id=item_id,
        payload={},
    )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="config.delete",
        object_type="config",
        object_id=result.id,
        payload={},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
