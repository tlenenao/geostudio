# ADR 0037 — Périmètre multi-tenant : une instance = un tenant (proposition)

- Statut : **acceptée** (2026-12-22, Tanguy) : option A retenue. Les « conséquences si A est retenue » ci-dessous sont à exécuter.
- Source : issue #277 ; décision produit D1 de `docs/vision/2026-12-06-feuille-de-route-v1.0.md` (§ 4, tableau des décisions) ; ADR 0009.
- Cette proposition ne ferme pas l'issue : référence `Refs #277`.

## Contexte

Le schéma est « tenant-ready » (ADR 0009) mais l'exécution est mono-tenant. Constats vérifiés dans le code :

- `core/app/tenants/repository.py:8` : `DEFAULT_TENANT_SLUG = "default"` ; `get_or_create_default_tenant`
  (l. 11) crée au besoin la ligne `tenants` dont l'`id` est le slug.
- `core/app/auth/dependency.py:262` : `_resolve_current_user` appelle `get_or_create_default_tenant`
  pour **toute** requête authentifiée (mock, clé d'API, jeton d'export, OIDC). Aucun claim OIDC, en-tête
  ou sous-domaine ne choisit un tenant ; seul le jeton d'export est comparé au tenant courant (l. 294).
- Les routes publiques fixent le tenant en dur : `core/app/public/routes.py:20,118,143,219,236`
  (`tenant_id=DEFAULT_TENANT_SLUG`) ; même motif dans `ows/`, `stac/`, `dcat/`, `records/`, `extensions/`,
  `configs/guest_access.py` (`grep DEFAULT_TENANT_SLUG core/app`).
- Aucune route de création/liste/administration de tenants. Seule `POST /tenants/{tenant_id}/purge`
  (`core/app/compliance/routes.py:188`) existe et refuse tout tenant autre que celui de l'appelant (l. 199).
- `tenant_id` est présent sur 56 révisions Alembic ; la RLS PostGIS des **données métier** compare
  `app.tenant_id` (`core/app/collections/ddl.py:362`, `core/app/features/rls.py`). Les tables de
  plateforme n'ont pas de RLS : le cloisonnement y repose sur des filtres `WHERE tenant_id` applicatifs
  (backlog REV, `core/scripts/db_roles.py`).
- Seuls des tests mono-tenant existent (`core/tests/test_tenants.py`, `test_tenants_repository.py`,
  `test_l4_tenant_limits.py`) ; aucun test d'isolation entre deux tenants sur routes, jobs ou routes publiques.
- Promesses divergentes : `README.md:42` annonce une « RLS multi-tenant automatique » ; le bilan de
  fonctionnalités dit « tenant unique par défaut (multi-tenant non exposé à l'utilisateur) » ;
  `docs/guides/notes-de-version-1.0.md:15` dit déjà « une instance dédiée par organisation (D1) ».
  La décision D1 existe donc, mais le README ne la reflète pas.

## Options

**A. Une instance = un tenant (D1), documenté.** Le tenant `default` devient une propriété assumée ;
`tenant_id` reste un invariant de schéma (RLS, audit) mais pas une frontière d'isolation vendue.
Coût : quelques lignes de documentation. Limite : pas de mutualisation ; une organisation = une pile compose/Helm.

**B. Multi-tenant réel dans l'instance.** Exige : provisionnement (route/CLI d'administration de
plateforme, rôle « super-admin » aujourd'hui inexistant, cf. commentaire `compliance/routes.py:192`) ;
résolution fiable du tenant depuis l'identité (claim Keycloak ou domaine) ; propagation aux routes
publiques/OWS/STAC/DCAT (une dizaine de modules à reprendre), aux jobs procrastinate, au CDC/lakehouse,
aux caches (clé de cache déjà par tenant) et à la CSP globale (ADR 0013, union des origines de tous les
tenants) ; RLS sur les tables de plateforme ; batterie de tests d'isolation croisée. Chantier de plusieurs
SP, avec un risque de sécurité élevé (fuite inter-tenant) et un coût d'exploitation (quotas, sauvegardes
par tenant, restauration partielle).

## Recommandation

**Option A.** Elle ne fait qu'entériner D1, aligne la documentation sur le code réel, et évite de
promettre une isolation que rien ne teste. B n'a aucun besoin utilisateur identifié et reste réouvrable
(post-1.0) : le maintien de `tenant_id` partout (ADR 0009) en préserve la possibilité.

## Conséquences si A est retenue

- `README.md:42` : remplacer « RLS multi-tenant automatique » par « RLS PostGIS bornée au tenant de
  l'instance (une instance = une organisation) » ; ajouter dans le README et `docs/guides/` une phrase
  « une organisation = une instance ; l'isolation entre organisations est celle de deux déploiements ».
- Marquer l'entrée du bilan de fonctionnalités comme « tenant unique, assumé (ADR 0037) ».
- Les routes publiques peuvent garder `DEFAULT_TENANT_SLUG` ; ne pas introduire de résolution de tenant
  partielle (pire état : promesse floue).
- ADR 0009 reste valable (invariant de schéma) ; l'ADR 0013 (CSP en union) n'est plus une limite.

## Critère de clôture de #277

Tanguy choisit A ou B dans cet ADR (statut « acceptée » ou « remplacée »). Si A : README et bilan
corrigés (un commit), issue fermée à ce moment. Si B : l'issue est remplacée par un chantier planifié
avec tests d'isolation sur routes, jobs et données publiques (critère d'acceptation de l'issue).
