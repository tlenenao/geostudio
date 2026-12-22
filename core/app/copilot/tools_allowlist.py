# SPDX-License-Identifier: Apache-2.0
"""Ensemble fermé des outils MCP que le copilote peut invoquer en loopback
(SP-20). Exclut délibérément save_app_config/set_sharing : le copilote
édite la config déjà ouverte dans le builder uniquement via des opérations
côté client (clientOps, jamais écrites en base pendant la conversation) ;
il peut CRÉER un nouvel item (create_item/create_form_app) via les mêmes
outils qu'un agent MCP externe, jamais muter un item existant directement.
generate_sql_query/generate_visual_query (GAP-17) et generate_cel_expression
(REV-183) sont des outils de GÉNÉRATION : ils lisent un schéma de collection
et appellent le LLM, ne créent et n'écrivent jamais rien — un brouillon
qu'ils produisent n'est appliqué que via un outil CLIENT
(applySqlDraft/applyVisualQueryDraft, applyCelDraft pour un brouillon CEL).
compose_ui (ADR 0043) valide un document d'UI éphémère, en lecture ; il n'est
proposé que sur les surfaces que `surfaces.SURFACES` active."""

ALLOWED_MCP_TOOL_NAMES = frozenset(
    {
        "search_catalog",
        "list_items",
        "explain_dataset",
        "run_analytics_query",
        "create_item",
        "create_form_app",
        "generate_sql_query",
        "generate_visual_query",
        "generate_cel_expression",
        "compose_ui",
    }
)

# Sous-ensemble d'écriture de l'allowlist : jamais exécuté sans clic humain
# (j11-012). Déclaré ici car app.copilot n'importe pas app.mcp (contrat de
# couches) ; test_mcp_copilot_p23 vérifie qu'il reste inclus dans
# WRITE_TOOL_NAMES (registre @write_tool).
COPILOT_WRITE_TOOL_NAMES = frozenset({"create_item", "create_form_app"})
