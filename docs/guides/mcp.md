# Piloter GeoStudio avec un agent IA (MCP)

Le cœur est aussi un **serveur MCP** (Model Context Protocol) : un agent externe
(Claude, Cursor…) agit avec **les permissions de l'utilisateur** qui s'est
authentifié, sur la même logique que l'API REST — aucune règle dupliquée. Chaque
appel d'outil est **audité** (`mcp.tool_call`).

## Se connecter

- **Endpoint** : `https://<hôte>/mcp` (transport *streamable HTTP*), hors du
  préfixe `/v1`. Sur la stack locale : `http://localhost:8200/mcp`.
- **Authentification** : OAuth 2.1 avec PKCE. Le client découvre l'autorité via
  `/.well-known/oauth-protected-resource/mcp` (RFC 9728), s'authentifie auprès de
  Keycloak et présente un jeton dont l'audience est `CORE_MCP_AUDIENCE`
  (`geostudio-mcp`). Les jetons de l'API REST ne sont **pas** valides ici, et
  inversement.
- **Écriture** : un agent doit demander le scope `mcp:write` (écran de consentement
  Keycloak) ; sans lui, seuls les outils de lecture répondent (`[403] scope OAuth
  « mcp:write » requis`). Le copilote intégré le demande d'office.
- **URL publique** : `CORE_BASE_URL` / `PUBLIC_BASE_URL` doivent être l'URL
  joignable de l'extérieur, sinon la découverte OAuth échoue.

Exemple de configuration d'un client (Claude Code) :

```bash
claude mcp add --transport http geostudio https://gis.exemple.fr/mcp
```

Le client ouvre alors le navigateur pour la connexion. En local avec
`CORE_AUTH_MODE=mock`, l'authentification OIDC n'est pas disponible : l'endpoint
est conçu pour un vrai Keycloak.

## Ce qu'on peut faire

Le catalogue complet, **généré depuis le code**, est dans
[`mcp-outils.md`](mcp-outils.md). Familles principales : recherche et lecture du
catalogue, création d'apps/dashboards/datasets, formulaires, partage et groupes,
requêtes analytiques (`run_analytics_query`, `generate_sql_query` — un brouillon
n'est jamais exécuté sans revue), pipelines, alertes, rapports, géocodage,
lineage/impact, pièces jointes. Les outils de pipeline n'existent que si
`CORE_ETL_ENABLED=true`.

Exemples d'instructions : « Crée une app de suivi des incidents avec carte et
tableau sur la collection `incidents` », « Quels objets dépendent du dataset
`parcelles` ? », « Propose une requête qui compte les incidents par commune ».

## Garde-fous

- Mode démo `CORE_READ_ONLY_MODE=true` : tout outil d'écriture est refusé.
- Les écritures respectent `can()`, les quotas et le contrôle de concurrence
  (`expectedUpdatedAt` pour `update_item`).
- Les accès sortants du cœur (garde SSRF) s'appliquent comme en REST.
- `CORE_MCP_STATELESS=true` (défaut des déploiements multi-réplicas) : pas de
  session serveur, les clients n'ont pas à conserver `mcp-session-id`.

## Le copilote du builder

Dans le builder, le **copilote** orchestre un sous-ensemble allowlisté de ces
outils (lecture/recherche, création, génération de requêtes) en rappelant `/mcp`
avec le jeton de l'utilisateur. Il est activé par `CORE_LLM_PROVIDER` ; les écritures
qu'il propose sont **confirmées par un clic** avant d'être appliquées.

## Variantes de réponse tolérées

Le client LLM accepte les écarts courants des serveurs « compatibles OpenAI » : `arguments` d'appel
d'outil déjà en objet (forme de l'API native `/api/chat` d'Ollama ; son point `/v1` compatible
renvoie une chaîne), `id` d'appel absent (Mistral, identifiant de repli de 9 caractères
alphanumériques), `content` en liste de segments ou nul. Toute autre forme est refusée en 502
lisible. Formes figées par `core/tests/test_llm_provider_compat.py` (réponses enregistrées, sans réseau) ;
non rejouées sur un fournisseur réel.

## Fournisseur LLM auto-hébergé (vLLM)

Le copilote et les générateurs MCP parlent à toute API **compatible OpenAI**. Pour un modèle servi
par [vLLM](https://docs.vllm.ai) sur votre réseau :

1. lancer vLLM avec l'appel d'outils activé :
   `vllm serve <modèle> --enable-auto-tool-choice --tool-call-parser <parseur>` (parseur selon la
   famille du modèle, cf. documentation vLLM) ;
2. dans `.env` : `CORE_LLM_PROVIDER=openai`, `CORE_LLM_API_URL=http://<hôte>:8000/v1/chat/completions`,
   `CORE_LLM_MODEL=<modèle>`, `CORE_LLM_API_KEY=` (vide si vLLM est lancé sans `--api-key`),
   `CORE_LLM_ALLOW_PRIVATE_ENDPOINT=true` (l'hôte est privé : l'exception vaut pour l'hôte exact de
   `CORE_LLM_API_URL`, jamais pour une adresse link-local ni pour un autre hôte).

La qualité dépend du modèle : le banc agentique (`core/scripts/agentic_bench.py`) mesure le taux de
réussite d'un modèle avant de le recommander.
