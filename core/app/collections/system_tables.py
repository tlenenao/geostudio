# SPDX-License-Identifier: Apache-2.0
"""Tables jamais enregistrables comme collection (cœur, PostGIS, Keycloak, file de jobs)."""

from app.db import core_table_names

# Tables système PostGIS : de simples tables Postgres ordinaires (PK simple,
# pas de tenant_id) qui passeraient toutes les autres gardes. Les enregistrer
# comme collection ALTERerait une table système partagée par toute l'instance
# PostGIS (tenant_id, RLS, grants) — à exclure explicitement, la denylist
# core_table_names() ne les connaît pas (ce ne sont pas des modèles du cœur).
POSTGIS_SYSTEM_TABLES = frozenset(
    {
        "spatial_ref_sys",
        "geometry_columns",
        "geography_columns",
    }
)


# Tables de la file de jobs et de Keycloak (même schéma/base que le cœur) :
# jamais registrables (t02-005).
_KEYCLOAK_TABLES = frozenset(
    [
        "admin_event_entity",
        "associated_policy",
        "authentication_execution",
        "authentication_flow",
        "authenticator_config",
        "broker_link",
        "client",
        "client_attributes",
        "client_auth_flow_bindings",
        "client_initial_access",
        "client_node_registrations",
        "client_scope",
        "client_scope_attributes",
        "client_scope_client",
        "client_scope_role_mapping",
        "client_session",
        "client_session_auth_status",
        "client_session_note",
        "client_session_prot_mapper",
        "client_session_role",
        "client_user_session_note",
        "component",
        "component_config",
        "composite_role",
        "credential",
        "databasechangelog",
        "databasechangeloglock",
        "default_client_scope",
        "event_entity",
        "fed_user_attribute",
        "fed_user_consent",
        "fed_user_consent_cl_scope",
        "fed_user_credential",
        "fed_user_group_membership",
        "fed_user_required_action",
        "fed_user_role_mapping",
        "federated_identity",
        "federated_user",
        "group_attribute",
        "group_role_mapping",
        "identity_provider",
        "identity_provider_config",
        "identity_provider_mapper",
        "idp_mapper_config",
        "jgroups_ping",
        "keycloak_group",
        "keycloak_role",
        "migration_model",
        "offline_client_session",
        "offline_user_session",
        "org",
        "org_domain",
        "policy_config",
        "protocol_mapper",
        "protocol_mapper_config",
        "realm",
        "realm_attribute",
        "realm_default_groups",
        "realm_enabled_event_types",
        "realm_events_listeners",
        "realm_localizations",
        "realm_required_credential",
        "realm_smtp_config",
        "realm_supported_locales",
        "redirect_uris",
        "required_action_config",
        "required_action_provider",
        "resource_attribute",
        "resource_policy",
        "resource_scope",
        "resource_server",
        "resource_server_perm_ticket",
        "resource_server_policy",
        "resource_server_resource",
        "resource_server_scope",
        "resource_uris",
        "revoked_token",
        "role_attribute",
        "scope_mapping",
        "scope_policy",
        "user_attribute",
        "user_consent",
        "user_consent_client_scope",
        "user_entity",
        "user_federation_config",
        "user_federation_mapper",
        "user_federation_mapper_config",
        "user_federation_provider",
        "user_group_membership",
        "user_required_action",
        "user_role_mapping",
        "user_session",
        "user_session_note",
        "username_login_failure",
        "web_origins",
    ]
)


def _is_system_table(name: str) -> bool:
    n = name.lower()
    return n in _KEYCLOAK_TABLES or n.startswith("procrastinate_")


def _core_tables() -> frozenset[str]:
    # Calculé à la requête, jamais à l'import : au moment où main.py importe ce
    # module, app.items/app.configs ne sont pas encore importés et
    # Base.metadata serait incomplet (denylist trouée).
    return core_table_names() | {"alembic_version"} | POSTGIS_SYSTEM_TABLES
