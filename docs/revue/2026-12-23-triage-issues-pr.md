# Triage des issues et PR ouvertes (D10, 2026-12-23)

Revue des 19 issues et 25 PR ouvertes le 2026-12-23 (`gh issue list`, `gh pr list`, lecture
seule), chacune confrontée au code de `origin/dev` et `origin/main`. **Aucune fermeture n'est
faite par un agent** : chaque ligne `fermer` attend l'accord de Tanguy (OA-11 dans
[`actions-proprietaire.md`](../runbooks/actions-proprietaire.md)). Garde :
`core/tests/test_governance_docs.py`.

Décisions : `fermer` (motif prouvé sur `main`), `fermer après #317` (correctif sur `dev`
seulement, la PR de promotion `dev → main` doit d'abord être fusionnée), `garder` (travail
restant, tâche du plan post-nuit citée). Le motif cite un commit, un ADR ou un fait mesuré.

## PR

Constat commun aux 16 PR Dependabot du lot « 13 commits » : leur branche porte, en plus de la
montée de version, 13 commits de l'historique de `dev` d'avant réécriture (2026-10-31 ; même
contenu présent sur `dev` sous d'autres empreintes, par exemple « passe jsdom en 30 » =
`6898b6dc3`). Elles sont en conflit (`DIRTY`) et ne peuvent pas être fusionnées telles quelles.
Les fermer laisse Dependabot rouvrir une PR propre au prochain passage si la montée reste utile.

| Réf | Objet | Décision | Motif |
|---|---|---|---|
| #317 | promotion `dev → main` | garder | PR de promotion en cours |
| #316 | groupe shell-dev-dependencies | garder | récente, 1 commit, à fusionner quand la CI est verte |
| #307 | busybox (digest) `/deploy/pitr` | garder | rafraîchissement du digest au même tag, 1 commit |
| #306 | traefik v3.8.2 | garder | 1 commit, `dev` encore en v3.7.13 |
| #305 | pgbouncer v1.26.2-p0 | garder | 1 commit, `dev` encore en v1.26.1-p0 |
| #304 | busybox (digest) | garder | rafraîchissement du digest au même tag, 1 commit |
| #303 | otel-lgtm 0.44.0 | garder | 1 commit, `dev` encore en 0.42.0 |
| #269 | serde 1.0.230 (desktop-etl) | garder | 1 commit, lock encore en 1.0.229 |
| #256 | uuid 1.29.3 (desktop-etl) | garder | 1 commit, lock encore en 1.28.0 |
| #282 | vite 8.4.4 | fermer | cible `main` alors que `.github/dependabot.yml` cible `dev` ; en conflit ; la montée reviendra par le groupe shell de `dev` |
| #258 | groupe shell-production-dependencies | fermer | lot « 13 commits », en conflit |
| #242 | codeql-action/analyze 4.39.1 | fermer | lot « 13 commits », en conflit |
| #241 | docker/login-action 4.7.0 | fermer | lot « 13 commits », en conflit |
| #240 | codeql-action/upload-sarif 4.39.1 | fermer | lot « 13 commits », en conflit |
| #239 | codeql-action/init 4.39.1 | fermer | lot « 13 commits », en conflit |
| #237 | node 25-slim (appexport-standalone) | fermer | lot « 13 commits » ; dépassée : `dev` est déjà en `node:26-slim` |
| #236 | node 25-slim (shell) | fermer | lot « 13 commits » ; dépassée : `dev` est déjà en `node:26-slim` |
| #235 | tauri-plugin-shell 2.6.0 | fermer | lot « 13 commits », en conflit |
| #234 | python 3.15-slim (export-worker) | fermer | lot « 13 commits » ; montée de Python à arbitrer à part |
| #233 | docker-socket-proxy v0.5.0 | fermer | lot « 13 commits », en conflit |
| #232 | tailscale v1.104.4 | fermer | lot « 13 commits », en conflit |
| #230 | python 3.15-slim (appexport-standalone) | fermer | lot « 13 commits » ; montée de Python à arbitrer à part |
| #227 | node 25-slim (appexport-runtime-builder) | fermer | lot « 13 commits » ; dépassée : `dev` est déjà en `node:26-slim` |
| #226 | setup-uv 10.3.3 | fermer | lot « 13 commits », en conflit |
| #224 | keycloak 26.8.1-2 | fermer | lot « 13 commits » ; dépassée : `dev` est déjà en `keycloak:26.8.2` |
| #223 | python 3.15-slim (core) | fermer | lot « 13 commits » ; montée de Python à arbitrer à part |

## Issues

| Réf | Objet | Décision | Motif |
|---|---|---|---|
| #298 | jeton Docker Hub resté sur le runner | fermer | `476d4ee7e` (sur `main`) : `DOCKER_CONFIG` isolé et `docker-mirror/logout` dans les 6 jobs ; la portée du jeton reste suivie par OA-07 |
| #283 | plateforme universelle de composants | fermer | ADR 0040 acceptée (`213a167d3`, sur `main`), option C ; l'exécution suit le lot X du plan |
| #281 | GenUI (OpenUI / A2UI) | fermer | ADR 0040 acceptée (`213a167d3`, sur `main`) ; l'exécution suit le lot X du plan |
| #312 | sécurité OpenAPI optionnelle partout | fermer après #317 | `cda5e59c1` : 263 opérations sur 294 déclarent leur schéma ; les 43 optionnelles sont des lectures publiques (aucune écriture admin/secrets) |
| #310 | erreurs RFC 7807 absentes de l'OpenAPI | fermer après #317 | `415b41f85` : réponses `application/problem+json` (401/403/422/`default`), plus de `HTTPValidationError` |
| #294 | versions désalignées | fermer après #317 | version 0.6.0 partout (`29362f6eb`) ; prérequis Node et garde d'alignement : `b6924433f` (sur `dev`) ; la porte de release suit R10 |
| #290 | primitives legacy `ui/` | fermer après #317 | `ui/` legacy supprimé (`820146d92`, sur `main`) ; dernier alignement `7f4b01f0c` sur `dev` |
| #313 | « Essayer en cinq minutes » en échec | garder | ouverte par le workflow ; R07, O01 |
| #311 | nocturne des parcours en échec | garder | ouverte par le workflow ; R12 |
| #280 | signalement privé des vulnérabilités | garder | OA-01 (réglage propriétaire) |
| #279 | opérations de pipeline expérimentales | garder | P21 |
| #278 | données de collecte hors ligne | garder | ADR 0038 acceptée, décisions restantes en S18 |
| #277 | périmètre multi-tenant | garder | ADR 0037 acceptée, application en P22 |
| #276 | leviers de qualité CI | garder | Q10, M04, M07 |
| #275 | justesse des tableaux, budget de performance | garder | Q14 (volet a livré, volet b retiré par `7b017ab82`) |
| #274 | privilèges PostgreSQL, RLS, Keycloak | garder | S08 |
| #273 | sauvegarde et drill hebdomadaire | garder | O02 |
| #272 | installation vierge autonome | garder | O01 |
| #271 | workflows jamais exécutés sur runner | garder | R07 |

## Commandes (à lancer par Tanguy, après accord ligne à ligne)

```bash
R=tlenenao/geostudio
# PR du lot « 13 commits » et #282
for p in 282 258 242 241 240 239 237 236 235 234 233 232 230 227 226 224 223; do
  gh pr close "$p" -R "$R" --comment "Fermée au triage D10 (docs/revue/2026-12-23-triage-issues-pr.md) : branche en conflit portant l'historique de dev d'avant réécriture. Dependabot rouvrira une PR propre si la montée reste utile."
done
# issues dont le correctif est sur main
for i in 298 283 281; do
  gh issue close "$i" -R "$R" --reason completed --comment "Fermée au triage D10 : motif dans docs/revue/2026-12-23-triage-issues-pr.md."
done
# après fusion de #317 dans main
for i in 312 310 294 290; do
  gh issue close "$i" -R "$R" --reason completed --comment "Fermée au triage D10 après fusion de #317 : motif dans docs/revue/2026-12-23-triage-issues-pr.md."
done
```
