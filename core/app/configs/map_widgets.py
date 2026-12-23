# SPDX-License-Identifier: Apache-2.0
"""D13 : le widget carte d'une app référence un item `map` (`props.mapItemId`) au lieu de
porter une copie de sa configuration (fond, terrain, vue, couches). Ce module est le point unique
où le cœur lit cette référence : portée des liens de partage, garde de suppression, export d'app.

Une référence n'est jamais une autorisation : chaque consommateur recoupe la carte avec
`can(read)` de l'acteur concerné (créateur du lien, demandeur de l'export) et le cloisonnement
tenant (`get_access_facts` filtre par tenant)."""

from collections.abc import Callable, Set

from sqlalchemy.orm import Session

from app.configs import repository as configs_repo
from app.configs.document_validation import widget_nodes
from app.configs.schemas import BuilderConfig, MapConfig
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.items import repository as items_repo
from app.sharing.authorization import can

INLINE_MAP_KEYS = (
    "basemapStyle",
    "terrain",
    "center",
    "zoom",
    "cameraPitch",
    "cameraBearing",
    "layers",
)


def _map_nodes(raw: dict) -> list[dict]:
    return [n for n in widget_nodes(raw) if n.get("widget") == "map"]


def map_item_ids(config: BuilderConfig | dict) -> list[str]:
    """Ids d'items carte référencés, ordre d'apparition, sans doublon (pages et widgets
    imbriqués compris)."""
    raw = config.model_dump(mode="json") if isinstance(config, BuilderConfig) else config
    found: list[str] = []
    for node in _map_nodes(raw):
        ref = (node.get("props") or {}).get("mapItemId")
        if isinstance(ref, str) and ref and ref not in found:
            found.append(ref)
    return found


def inline_map_widgets(
    config: BuilderConfig,
    load_map: Callable[[str], MapConfig | None],
    *,
    fallback_basemap_style: str | None = None,
) -> BuilderConfig:
    """Réécrit chaque widget à `mapItemId` en config inline (export d'app : le bundle ne doit
    dépendre d'aucun item). Carte introuvable ou illisible : la référence est retirée, le widget
    retombe sur la vue par défaut (même rendu qu'un widget sans réglage).

    `fallback_basemap_style` (REV-369) : figé sur tout widget carte resté sans fond — le bundle
    ne lit pas /instance et retomberait sinon sur le fond tiers, même en mode souverain."""
    raw = config.model_dump(mode="json", by_alias=True)
    for node in _map_nodes(raw):
        props = dict(node.get("props") or {})
        ref = props.pop("mapItemId", None)
        loaded = load_map(ref) if isinstance(ref, str) and ref else None
        if loaded is not None:
            props.update(
                {
                    "basemapStyle": loaded.basemap.style,
                    "terrain": loaded.terrain.model_dump(mode="json") if loaded.terrain else None,
                    "center": list(loaded.view.center),
                    "zoom": loaded.view.zoom,
                    "cameraPitch": loaded.view.pitch or 0,
                    "cameraBearing": loaded.view.bearing or 0,
                    "layers": [
                        layer.model_dump(mode="json", exclude_none=True) for layer in loaded.layers
                    ],
                }
            )
        if fallback_basemap_style:
            props.setdefault("basemapStyle", fallback_basemap_style)
        node["props"] = props
    return BuilderConfig.model_validate(raw)


def load_readable_map(
    session: Session, *, tenant_id: str, user_id: str, item_id: str
) -> MapConfig | None:
    """La config d'un item carte du tenant que `user_id` peut lire, sinon None."""
    facts = items_repo.get_access_facts(session, tenant_id=tenant_id, item_id=item_id)
    if facts is None or not can(session, user_id=user_id, action="read", item=facts):
        return None
    record = configs_repo.get_config_by_item(session, item_id)
    return record.config.map if record is not None and record.kind == "map" else None


def tenant_map_loader(
    session: Session, tenant_id: str, *, user_id: str
) -> Callable[[str], MapConfig | None]:
    def load(item_id: str) -> MapConfig | None:
        return load_readable_map(session, tenant_id=tenant_id, user_id=user_id, item_id=item_id)

    return load


def validate_map_references(
    session: Session,
    config: BuilderConfig,
    *,
    user_id: str,
    tenant_id: str,
    previous: Set[str] = frozenset(),
) -> None:
    """Écriture d'une config : chaque `mapItemId` désigne un item `map` du tenant ; une référence
    NOUVELLE (absente de `previous`, les ids de la version précédente) doit en plus être lisible
    par l'auteur (sinon n'importe quel auteur d'app bloquerait la suppression d'un item qu'il ne
    voit pas, cf. `find_referencing_config_kinds`). Une référence déjà présente n'exige pas
    `can(read)` : un co-éditeur qui ne lit pas une carte posée par un autre (partage expiré…)
    doit pouvoir ré-enregistrer l'app. 422 sinon."""
    for ref in map_item_ids(config):
        facts = items_repo.get_access_facts(session, tenant_id=tenant_id, item_id=ref)
        if (
            facts is None
            or facts.resource_type != "map"
            or (
                ref not in previous and not can(session, user_id=user_id, action="read", item=facts)
            )
        ):
            raise ApiError(
                422,
                ErrorCode.INVALID_WIDGET_CONFIG,
                f"map widget: mapItemId '{ref}' is not a readable map of this tenant",
            )
