# SPDX-License-Identifier: Apache-2.0
"""Scope d'exécution RLS (spec SP-3 §2/§5, décision tenant 2026-07-10).

Toute requête sur une table métier s'exécute sous le rôle NON-propriétaire
gis_rls, borné au tenant courant par le GUC transactionnel app.tenant_id
(set_config(..., true) — paramétré, jamais interpolé). Le RESET ROLE en
sortie est OBLIGATOIRE : audit_log et les tables du cœur ne sont pas
grantées à gis_rls, et la suite de la requête (write_audit) s'exécute dans
la même transaction. Seul l'échec du RESET ROLE sur transaction déjà avortée
(SQLSTATE 25P02) est avalé, pour laisser remonter l'erreur SQL d'origine.
Validé à travers PgBouncer pool=transaction par
scripts/spike_pgbouncer_rls.py.

GAP-22 (masquage colonne) ajoute un second rôle, gis_rls_masked : mêmes
politiques RLS (donc même isolation tenant) que gis_rls, mais sans les
GRANT par colonne sur les champs sensibles d'une collection
(app.collections.ddl::sync_masked_role_grants). `rls_scope(masked=True)`
bascule sur ce rôle pour tout appelant sans le privilège
data.view_sensitive — le choix du rôle (`role`) ne vient jamais d'une
entrée utilisateur, seulement de cette constante Python, donc son
interpolation directe dans SET LOCAL ROLE (qui n'accepte pas de paramètre
lié) ne présente aucun risque d'injection."""

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.settings import get_settings
from app.sharing.geo_limits import GeoLimits, set_geo_limits_guc

# Fabrique de scope RLS injectée dans les routes (`get_rls_scope`, surchargée en test).
RlsScope = Callable[..., AbstractContextManager[None]]


@contextmanager
def rls_scope(
    session: Session,
    tenant_id: str,
    *,
    masked: bool = False,
    geo_limits: GeoLimits | None = None,
) -> Iterator[None]:
    """`geo_limits` (GAP-27, REV-121) : limites géographiques de l'appelant par
    table (app.sharing.geo_limits.resolve_geo_limits), consommées par la policy
    RESTRICTIVE `geo_limit`. None/{} = aucune limite. Les routes ne l'écrivent
    jamais : `get_rls_scope` (app.features.routes) le lie à la requête ; un test
    AST (test_geo_limits_coverage.py) interdit tout autre appel de app/ sans lui."""
    role = "gis_rls_masked" if masked else "gis_rls"
    session.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": tenant_id})
    set_geo_limits_guc(session, geo_limits)
    session.execute(text(f"SET LOCAL ROLE {role}"))
    # AUD-099 : plafond par requête SQL sous RLS (lectures de GET /items, tuiles, agrégats...).
    # CORE_DB_STATEMENT_TIMEOUT_MS=0 le désactive ; remis à la valeur du serveur en sortie de scope.
    timeout_ms = get_settings().core_db_statement_timeout_ms
    previous_timeout = None
    if timeout_ms > 0:
        # CORE-14 : la borne du moteur (SET LOCAL de début de transaction) est restaurée en
        # sortie, pas la valeur du serveur.
        previous_timeout = session.execute(
            text("SELECT current_setting('statement_timeout')")
        ).scalar_one()
        session.execute(text(f"SET LOCAL statement_timeout = {timeout_ms}"))
    try:
        yield
    finally:
        # Hors scope : le code système lit la table en entier (rôle propriétaire) ; le
        # miroir Python ne doit pas survivre au scope (cf. set_geo_limits_guc).
        session.info.pop("geo_limits", None)
        try:
            session.execute(text("RESET ROLE"))
            # REV-455 : la RLS des collections est forcée ; hors scope, le code système ne doit
            # pas hériter des limites géographiques de l'appelant (même transaction).
            session.execute(text("SELECT set_config('app.geo_limits', '', true)"))
            if timeout_ms > 0:
                session.execute(
                    text("SELECT set_config('statement_timeout', :v, true)"),
                    {"v": previous_timeout},
                )
        except DBAPIError as exc:
            # Seul cas légitime : transaction déjà avortée par une erreur SQL
            # dans le scope (25P02 in_failed_sql_transaction) — le RESET
            # échouerait et masquerait l'erreur d'origine ; le rollback
            # imminent rend le rôle de toute façon. Tout AUTRE échec du RESET
            # laisserait la session sous gis_rls : on le laisse remonter.
            if getattr(exc.orig, "sqlstate", None) != "25P02":
                raise
