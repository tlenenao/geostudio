# Actions manuelles restantes pour le propriétaire (2026-12-22)

Ce qui ne peut pas être fait depuis le code ou sans droit d'administration sur GitHub / Docker Hub. Aucune
de ces actions n'est exécutée par ce document. Références : issues citées, `SECURITY.md` (§ « Repository
security settings », où les points #296/#298 sont déjà consignés : ils ne sont pas dupliqués ici dans le
détail). Cocher et dater chaque ligne à l'exécution.

## A. Réglages GitHub / Docker Hub

- [ ] **Activer le signalement privé des vulnérabilités (PVR)** : Settings → Code security → *Private
  vulnerability reporting*. Constaté **non activé** le 2026-12-06 (`SECURITY.md:123`). Puis mettre à jour
  `SECURITY.md` et `/.well-known/security.txt` (même canal, attentes de réponse, contact de relève) et
  retirer la référence périmée au jalon `v0.2.1`. Issue #280 (`Refs`, pas de fermeture automatique).
- [ ] **Workflow permissions en lecture seule** : Settings → Actions → General → *Read repository contents
  and packages permissions*. Issue #296 ; détail dans `SECURITY.md`.
- [ ] **Jeton Docker Hub en lecture seule** (`DOCKERHUB_TOKEN`, portée *Read-only*). Issue #298 ; détail
  dans `SECURITY.md`.

## B. Workflows jamais joués sur un runner : jouer et consigner l'URL du run

À lancer sur `main` (Actions → workflow → *Run workflow*), puis coller ici l'URL et le résultat.

| Workflow | Issue | Lancement | URL du run | Résultat |
|---|---|---|---|---|
| `cold-install.yml` | #271 / #272 | manuel (`workflow_dispatch`), cron mardi 04:41 UTC | | |
| `upgrade-test.yml` (`from: v0.2.0`) | #271 / #272 | manuel | | |
| `mutation.yml` | #273 | manuel, cron nocturne 02:17 UTC | | |
| `connectors-real.yml` (famille `all`) | #279 | manuel, cron lundi 03:17 UTC | | |

Notes : le run `mutation.yml` fournit les premiers scores pour relever les planchers de
`core/scripts/mutation_thresholds.json` (cf. `docs/revue/2026-12-22-audit-leviers-ci.md`) ; le run
`connectors-real.yml` fournit la preuve récente exigée par l'ADR 0039 proposé.

- [ ] **Confirmer en CI le test bigdata t03 et les mesures Web Vitals** (#275) : vérifier qu'un run réel
  exécute `e2e/journeys/t03/bigdata.spec.ts` et publie les mesures de performance ; consigner l'URL.

## C. Points de blocage de fusion

### (a) Quarantaine E2E expirée : `npm run lint:e2e-quarantine` échoue

`shell/e2e/quarantine.json` contient deux entrées datées du **2026-12-07**, donc à 15 jours au 2026-12-22,
alors que `MAX_QUARANTINE_DAYS = 14` (`shell/scripts/check-e2e-quarantine.mjs:11`). La commande échoue
(vérifié le 2026-12-22 : « en quarantaine depuis 15 j (> 14) »). Elle fait partie de `npm run lint`, donc du
job CI `shell`, exigé par la protection de `main` : **la fusion est bloquée tant que ce n'est pas tranché**.

| Test | Fichier | Ticket | Raison consignée |
|---|---|---|---|
| `j13-009` : l'Administrateur peut dépublier un item publié par un autre utilisateur | `e2e/journeys/j13/sharing-api.spec.ts` | REV-410 | décision produit de modération attendue |
| `t03-009` : la densité rendue à z5 distingue 50k de 500k entités | `e2e/journeys/t03/bigdata.spec.ts` | REV-412 | correctif livré (rayon log + somme `point_count`), rejeu stack réelle à faire |

Options, **au choix de Tanguy** (le script impose « corriger ou supprimer le test », la prolongation
passe par une nouvelle date `since` assumée explicitement) :

1. **t03-009 (REV-412)** : rejouer sur stack réelle, retirer l'entrée si vert (le correctif est livré).
2. **j13-009 (REV-410)** : trancher la règle de modération (un Administrateur peut-il dépublier l'item d'un
   autre ?), puis corriger le test ou le supprimer.
3. **Prolonger** : remettre `since` à la date du jour avec une raison à jour, en sachant que c'est un
   sursis de 14 jours, pas une résolution.

### (b) Aucun autre point de blocage de fusion identifié

Constaté par lecture seulement ; l'état réel des contrôles requis sur `main` (par exemple le
contrôle `stac-conformance` requis mais disparu, d'après une note de session antérieure) n'a pas été revérifié ici.
