# SPDX-License-Identifier: Apache-2.0
"""Autorisation invité (GAP-19) : un jeton de lien de partage (SP-54,
app.sharing.share_links) autorise, en plus de la lecture de l'item racine,
la lecture des collections que sa config référence comme sources de
données. Chemin PARALLÈLE à app.sharing.authorization.can() — jamais une
modification de can()/decide()/get_current_user. Vit dans app.configs (pas
app.sharing) car la résolution de portée a besoin de lire BuilderConfig/
DataSource (app.configs.schemas) et get_config_by_item
(app.configs.repository) — app.sharing est EN DESSOUS d'app.configs dans le
contrat de couches (core/pyproject.toml) et ne peut donc pas les importer.
Même patron qu'app.configs.bbox (SP-55/GAP-06), même raison structurelle.

Invariant de sécurité central (vérifié par
tests/test_configs_guest_access.py::
test_resolve_guest_scope_rejects_a_dataset_id_from_another_tenant) : un
DataSource.datasetId n'est suivi QUE si get_access_facts(tenant_id=
claims.tenant_id, ...) le trouve dans le MÊME tenant que l'item racine — un
identifiant recopié depuis un autre tenant (import, copier-coller) ne donne
jamais accès à son item ni à sa collection.

Second invariant de sécurité, ajouté après une revue finale de branche qui a
démontré par preuve directe (PoC en session) un contournement réel de can() :
la portée résolue ci-dessous (`allowed_item_ids`/`allowed_collection_ids`)
n'est PAS elle-même une autorisation — un auteur de config peut y faire
figurer n'importe quel `layer`/`datasetId` du tenant sans que rien ne
vérifie qu'il a lui-même le droit de lire cette ressource. `GuestActor`
porte donc aussi `created_by` (le créateur du ShareLink, jamais l'auteur de
la config, qui peut différer) : les points d'appel (get_readable_collection,
get_config_by_item) DOIVENT recouper la portée avec can(session,
user_id=guest.created_by, ...) avant de retourner quoi que ce soit — la
délégation n'excède jamais ce que son délégant peut lui-même lire."""

from dataclasses import dataclass

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.configs import repository as configs_repo
from app.configs.document_validation import widget_nodes
from app.configs.map_widgets import load_readable_map, map_item_ids
from app.db import get_session
from app.items import repository as items_repo
from app.sharing import repository as sharing_repo
from app.sharing.authorization import can
from app.sharing.share_links import (
    ShareLinkTokenClaims,
    ShareLinkTokenError,
    decode_share_link_token,
)
from app.users.models import User


@dataclass(frozen=True)
class GuestActor:
    tenant_id: str
    item_id: str
    share_link_id: str
    created_by: str
    allowed_item_ids: frozenset[str]
    allowed_collection_ids: frozenset[str]


def authorize_guest_item_read(guest: GuestActor | None, item_id: str) -> bool:
    return guest is not None and item_id in guest.allowed_item_ids


def authorize_guest_collection_read(guest: GuestActor | None, collection_id: str) -> bool:
    return guest is not None and collection_id in guest.allowed_collection_ids


def resolve_guest_scope(
    session: Session, claims: ShareLinkTokenClaims, *, created_by: str
) -> GuestActor | None:
    facts = items_repo.get_access_facts(session, tenant_id=claims.tenant_id, item_id=claims.item_id)
    if facts is None:
        return None
    creator = session.get(User, created_by)  # SEC-05 : le lien meurt avec le compte qui l'a créé
    if creator is None or not creator.is_active:
        return None
    # c01-005 : la délégation ne survit pas à la perte de droits du créateur
    # du lien sur l'item racine (retrait du partage, rétrogradation).
    if not can(session, user_id=created_by, action="share", item=facts):
        return None
    root = configs_repo.get_config_by_item(session, claims.item_id)
    if root is None or root.kind not in ("app", "dashboard"):
        return None

    allowed_item_ids = {claims.item_id}
    allowed_collection_ids: set[str] = set()
    for ds in root.config.dataSources:
        # Une analyse exige un compte : son second jeu (`otherCollectionId`) reste fermé au lien.
        if ds.type in ("static", "analysis"):
            continue
        if ds.datasetId:
            # Cloisonnement tenant explicite : get_access_facts filtre déjà
            # par tenant_id (claims.tenant_id, jamais celui du dataset
            # référencé) — un datasetId pointant vers un item d'un autre
            # tenant ne matche aucune ligne et est silencieusement ignoré.
            ds_facts = items_repo.get_access_facts(
                session, tenant_id=claims.tenant_id, item_id=ds.datasetId
            )
            if ds_facts is None:
                continue
            allowed_item_ids.add(ds.datasetId)
            ds_config = configs_repo.get_config_by_item(session, ds.datasetId)
            if (
                ds_config is not None
                and ds_config.kind == "dataset"
                and ds_config.config.dataset is not None
                and ds_config.config.dataset.source == "collection"
                and ds_config.config.dataset.collectionId
            ):
                allowed_collection_ids.add(ds_config.config.dataset.collectionId)
        elif ds.layer:
            allowed_collection_ids.add(ds.layer)
    # AUD-066 : couches additionnelles des widgets carte (imbriqués et pages
    # compris) ; la lecture reste recoupée par can(created_by) côté collections.
    for node in widget_nodes(root.config.model_dump(mode="json")):
        for layer in (node.get("props") or {}).get("layers") or []:
            if isinstance(layer, dict) and isinstance(layer.get("collectionId"), str):
                allowed_collection_ids.add(layer["collectionId"])
    # D13 : cartes référencées par les widgets (props.mapItemId) et collections de leurs
    # couches. Une carte d'un autre tenant ou que le créateur du lien ne peut pas lire n'entre
    # pas dans la portée (ni ses couches) ; les collections restent recoupées par
    # can(created_by) et masquées (GAP-22) au point de lecture, comme ci-dessus.
    for map_id in map_item_ids(root.config):
        map_config = load_readable_map(
            session, tenant_id=claims.tenant_id, user_id=created_by, item_id=map_id
        )
        if map_config is None:
            continue
        allowed_item_ids.add(map_id)
        for map_layer in map_config.layers:
            if map_layer.collectionId:
                allowed_collection_ids.add(map_layer.collectionId)

    return GuestActor(
        tenant_id=claims.tenant_id,
        item_id=claims.item_id,
        share_link_id=claims.share_link_id,
        created_by=created_by,
        allowed_item_ids=frozenset(allowed_item_ids),
        allowed_collection_ids=frozenset(allowed_collection_ids),
    )


def get_share_link_actor(
    x_share_link_token: str | None = Header(default=None, alias="X-Share-Link-Token"),
    session: Session = Depends(get_session, scope="function"),
) -> GuestActor | None:
    """Dépendance FastAPI additive — ne lève jamais, quel que soit le jeton
    (absent, invalide, révoqué) : elle ne fait que produire (ou non) un
    GuestActor, elle ne décide d'aucun refus (les routes appelantes
    combinent ceci avec get_current_user optionnel + authorize_guest_*)."""
    if not x_share_link_token:
        return None
    try:
        claims = decode_share_link_token(x_share_link_token)
    except ShareLinkTokenError:
        return None
    link = sharing_repo.get_active_share_link(
        session, tenant_id=claims.tenant_id, link_id=claims.share_link_id
    )
    if link is None:
        return None
    return resolve_guest_scope(session, claims, created_by=link.created_by)


def read_tenant_id(session: Session, user, guest: GuestActor | None) -> str:
    """Tenant de lecture : utilisateur, sinon invité, sinon tenant par défaut
    (anonyme sur contenu public — même résolution que get_collection_for_read)."""
    if user is not None:
        return user.tenant_id
    if guest is not None:
        return guest.tenant_id
    from app.tenants.repository import get_or_create_default_tenant

    return get_or_create_default_tenant(session).id


def anonymous_can_read(facts) -> bool:
    """Anonyme = item publié seulement : `is_public` ouvre au tenant authentifié, jamais à
    l'anonyme (`can(user_id="")` l'accepterait). Règle unique des lectures sans jeton."""
    return facts is not None and facts.is_published


def can_read_item(session: Session, user, guest: GuestActor | None, item_id: str) -> bool:
    """REV-359 : `can(read)` pour l'utilisateur, le délégant d'un jeton invité
    (portée recoupée, comme GET /configs/by-item) ou l'anonyme (item publié seulement).
    Faux = l'appelant répond 404."""
    tenant_id = read_tenant_id(session, user, guest)
    facts = items_repo.get_access_facts(session, tenant_id=tenant_id, item_id=item_id)
    if facts is None:
        return False
    if user is not None:
        return can(session, user_id=user.id, action="read", item=facts)
    if guest is not None:
        if not authorize_guest_item_read(guest, item_id):
            return False
        return item_id == guest.item_id or can(
            session, user_id=guest.created_by, action="read", item=facts
        )
    return anonymous_can_read(facts)
