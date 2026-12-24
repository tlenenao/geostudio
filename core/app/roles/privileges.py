# SPDX-License-Identifier: Apache-2.0
from enum import StrEnum


class Privilege(StrEnum):
    CATALOG_MANAGE = "catalog.manage"
    MAPS_MANAGE = "maps.manage"
    DATA_VIEW = "data.view"
    DATA_MANAGE = "data.manage"
    APPS_MANAGE = "apps.manage"
    AUTOMATION_MANAGE = "automation.manage"
    AUTOMATION_SECRETS_MANAGE = "automation.secrets.manage"
    ANALYTICS_VIEW = "analytics.view"
    ANALYTICS_SQL_LAB_ACCESS = "analytics.sql_lab.access"
    TASKS_VIEW = "tasks.view"
    TASKS_VIEW_ALL = "tasks.view_all"
    ADMIN_USERS_MANAGE = "admin.users.manage"
    ADMIN_ROLES_MANAGE = "admin.roles.manage"
    ADMIN_HARVEST_MANAGE = "admin.harvest.manage"
    ADMIN_COLLECTIONS_MANAGE = "admin.collections.manage"
    ADMIN_EXTENSIONS_MANAGE = "admin.extensions.manage"
    ADMIN_SECRETS_MANAGE = "admin.secrets.manage"
    SETTINGS_INSTANCE_MANAGE = "settings.instance.manage"
    COMPLIANCE_MANAGE = "compliance.manage"
    DATA_VIEW_SENSITIVE = "data.view_sensitive"
    ITEMS_PUBLISH = "items.publish"
    ADMIN_QUOTAS_MANAGE = "admin.quotas.manage"
    ADMIN_ITEMS_MODERATE = "admin.items.moderate"
    TENANT_BRAND_MANAGE = "tenant.brand.manage"


# (domaine shell/src/auth/capabilities.ts::DomainId, clé i18n shell/src/i18n/catalog.fr.ts)
# — le cœur ne porte aucun libellé français (A12), seulement l'identifiant du
# domaine et une clé que le shell résout via t().
PRIVILEGE_METADATA: dict[Privilege, tuple[str, str]] = {
    Privilege.CATALOG_MANAGE: ("catalog", "roles.privilege.catalogManage"),
    Privilege.MAPS_MANAGE: ("maps", "roles.privilege.mapsManage"),
    Privilege.DATA_VIEW: ("data", "roles.privilege.dataView"),
    Privilege.DATA_MANAGE: ("data", "roles.privilege.dataManage"),
    Privilege.APPS_MANAGE: ("apps", "roles.privilege.appsManage"),
    Privilege.AUTOMATION_MANAGE: ("automation", "roles.privilege.automationManage"),
    Privilege.AUTOMATION_SECRETS_MANAGE: (
        "automation",
        "roles.privilege.automationSecretsManage",
    ),
    Privilege.ANALYTICS_VIEW: ("analytics", "roles.privilege.analyticsView"),
    Privilege.ANALYTICS_SQL_LAB_ACCESS: ("analytics", "roles.privilege.analyticsSqlLabAccess"),
    Privilege.TASKS_VIEW: ("tasks", "roles.privilege.tasksView"),
    Privilege.TASKS_VIEW_ALL: ("tasks", "roles.privilege.tasksViewAll"),
    Privilege.ADMIN_USERS_MANAGE: ("admin", "roles.privilege.adminUsersManage"),
    Privilege.ADMIN_ROLES_MANAGE: ("admin", "roles.privilege.adminRolesManage"),
    Privilege.ADMIN_HARVEST_MANAGE: ("admin", "roles.privilege.adminHarvestManage"),
    Privilege.ADMIN_COLLECTIONS_MANAGE: ("admin", "roles.privilege.adminCollectionsManage"),
    Privilege.ADMIN_EXTENSIONS_MANAGE: ("admin", "roles.privilege.adminExtensionsManage"),
    Privilege.ADMIN_SECRETS_MANAGE: ("admin", "roles.privilege.adminSecretsManage"),
    Privilege.SETTINGS_INSTANCE_MANAGE: ("settings", "roles.privilege.settingsInstanceManage"),
    # Domaine "settings" par analogie avec SETTINGS_INSTANCE_MANAGE (même
    # famille shell) — décision de la Tâche 8 (spec SP-58 §3.3/§6, laissée
    # ouverte par la spec) : un domaine "compliance" dédié aurait demandé
    # d'étendre DomainId (shell/src/auth/capabilities.ts) pour un seul
    # privilège consommé par une unique action admin, jugé disproportionné.
    Privilege.COMPLIANCE_MANAGE: ("settings", "roles.privilege.complianceManage"),
    Privilege.DATA_VIEW_SENSITIVE: ("data", "roles.privilege.dataViewSensitive"),
    Privilege.ITEMS_PUBLISH: ("catalog", "roles.privilege.itemsPublish"),
    Privilege.ADMIN_QUOTAS_MANAGE: ("admin", "roles.privilege.adminQuotasManage"),
    Privilege.ADMIN_ITEMS_MODERATE: ("admin", "roles.privilege.adminItemsModerate"),
    # T13 (marque blanche) : même famille shell que settings.instance.manage.
    Privilege.TENANT_BRAND_MANAGE: ("settings", "roles.privilege.tenantBrandManage"),
}

# c01-010 : privilèges catalogués mais volontairement SANS garde serveur — ils
# ne pilotent que la navigation du shell (capabilities.ts). L'accès aux données
# reste décidé par can() sur chaque objet (partage, publication) : exiger
# data.view côté cœur couperait aux Lecteurs les données qui leur sont
# partagées. Toute entrée ici doit être justifiée ; test_roles_privileges.py
# échoue pour un privilège sans garde ET absent de cette liste.
NAVIGATION_ONLY_PRIVILEGES: frozenset[Privilege] = frozenset({Privilege.DATA_VIEW})

ALL_PRIVILEGE_VALUES: list[str] = [p.value for p in Privilege]

ADMIN_EXCLUDED_PRIVILEGES = frozenset(
    {Privilege.COMPLIANCE_MANAGE.value, Privilege.ADMIN_QUOTAS_MANAGE.value}
)

BUILT_IN_ROLE_NAMES: dict[str, str] = {
    "admin": "Administrateur",
    "creator": "Créateur",
    "analyst": "Analyste",
    "reader": "Lecteur",
}

# Reprend la matrice §6.7 de
# docs/archive/v0/superpowers/specs/2026-08-29-refonte-ui-triptyque-design.md,
# traduite en privilèges concrets (design §3.3).
BUILT_IN_ROLE_PRIVILEGES: dict[str, list[str]] = {
    # SP-58 Tâche 8 (spec §3.3, décision explicite) : compliance.manage est
    # volontairement EXCLU, même de l'Administrateur — la purge de tenant
    # est irréversible, un rôle sur mesure doit l'attribuer consciemment.
    # Sans cette exclusion, `list(ALL_PRIVILEGE_VALUES)` l'aurait glissé
    # silencieusement dans "admin" dès son ajout à l'enum ci-dessus.
    # SP-L4 : admin.quotas.manage (plafonds du tenant) suit la même exclusion — un
    # administrateur de tenant ne relève pas lui-même ses quotas.
    "admin": [p for p in ALL_PRIVILEGE_VALUES if p not in ADMIN_EXCLUDED_PRIVILEGES],
    "creator": [
        Privilege.CATALOG_MANAGE.value,
        Privilege.ITEMS_PUBLISH.value,
        Privilege.MAPS_MANAGE.value,
        Privilege.DATA_VIEW.value,
        Privilege.DATA_MANAGE.value,
        Privilege.APPS_MANAGE.value,
        Privilege.AUTOMATION_MANAGE.value,
        Privilege.AUTOMATION_SECRETS_MANAGE.value,
        Privilege.ANALYTICS_VIEW.value,
        Privilege.TASKS_VIEW.value,
    ],
    "analyst": [
        Privilege.DATA_VIEW.value,
        Privilege.ANALYTICS_VIEW.value,
        Privilege.ANALYTICS_SQL_LAB_ACCESS.value,
        Privilege.TASKS_VIEW.value,
    ],
    # REV-270 / P12.10, décision produit (Tanguy, 2026-10-10) : le Lecteur PEUT
    # créer des bookmarks (kind "bookmark" = analytics.view,
    # roles/kind_registry.py) — inverse la décision j02-015. analytics.view n'ouvre
    # pour lui que le domaine Analytique du shell, qui pointe vers le catalogue
    # filtré sur les bookmarks (SQL Lab exige analytics.sql_lab.access, qu'il n'a
    # pas). Le reste du Lecteur reste en lecture seule. ensure_built_in_roles
    # resynchronise les rôles prédéfinis des tenants existants à chaque requête
    # authentifiée : aucune migration de données nécessaire.
    "reader": [Privilege.ANALYTICS_VIEW.value],
}
