# Chemin vers la 1.0 — plan durable

> **Pour les sessions Claude** : exécuter phase par phase, une voie = un worktree `../geostudio-n-<voie>`,
> ledger `.superpowers/sdd/n-<voie>-progress.md`, jamais `progress.md` générique (CLAUDE.md, piège n°9).
> Ce plan est un **récit d'intention** (piège n°12) : l'état réel se relit dans le code, les runs CI et
> `scripts/release/one_dot_zero_status.py` (phase 0, tâche T0.3), jamais ici.

**Date** : 2026-12-24. **Auteur** : Claude, sur demande de Tanguy. **Base** : `dev` après la PR #339,
backlog `docs/revue/2026-09-04-backlog.md` (500 fermées / 40 partielles / 37 ouvertes au 2026-12-24).

## 1. Ce que « 1.0 » veut dire ici

« Parfait » n'est pas vérifiable (`docs/revue/2026-10-23-plan-lancement-grand-public.md`). La 1.0 est donc
**un ensemble de portes mesurables**, toutes vertes le même jour, sur le même commit :

| Porte | Critère vérifiable | Preuve |
|---|---|---|
| **G1 Publiable** | Les 9 images publiées pour le tag, Trivy sans CRITICAL corrigeable, signatures et SBOM | run `release.yml` vert, `verify-published` vert |
| **G2 Installable** | Installation vierge et montée depuis la version précédente réussies par la CI | `cold-install`, `upgrade-test` verts sur le tag |
| **G3 Récupérable** | Sauvegarde chiffrée, restauration et PITR rejoués | `restore-drill` vert (job `pitr` inclus) |
| **G4 Stable** | Aucun test dépendant de l'ordre ou de la machine ; `main` et `dev` verts 7 jours de suite | historique des runs, liste des flakes vide |
| **G5 Qualifiée** | Les 5 workflows jamais exécutés ont un run vert ; nocturne des parcours verte 5 nuits | `gh run list` par workflow |
| **G6 Performante** | LCP/INP mesurés en CI contre une référence ; bundle ≥ 32 Ko sous le seuil ; budgets de chunks tenus | `perf-baseline.json` versionné, `check-bundle-size` |
| **G7 Sûre** | 0 alerte CodeQL ouverte non justifiée ; divulgation privée active ; protection de `main` complète ; jeton Docker Hub lecture seule | API GitHub, `SECURITY.md` |
| **G8 Complète** | Backlog : 0 entrée `ouvert`, chaque `partiel` a un reliquat daté et assumé ; 0 décision produit en attente | `count-backlog-etat.sh` |
| **G9 Accessible** | Déclaration d'accessibilité publiée et conforme à l'audit RGAA | `docs/conformite/`, page `/accessibilite` |
| **G10 Cohérente** | Docs, ADR, CLAUDE.md, `livre.md`, inventaire de fonctionnalités alignés sur le code | portes `test_feature_inventory`, `check_claude_md_size`, `test_docs_*` |

Une porte n'est **jamais** déclarée atteinte sur la foi d'un rapport : elle l'est quand sa preuve est
lue (commande ou URL de run) et consignée dans `docs/superpowers/livre.md`.

## 2. Principes d'exécution durables

1. **Cause racine, PR verte** (CLAUDE.md) : ni retry, ni seuil relevé, ni test non bloquant. Un rouge
   imprévu est une tâche, pas un bruit.
2. **Une voie = une zone de fichiers disjointe**, branche `n/<voie>`, aucun push par les agents ;
   le contrôleur intègre dans `integ/<lot>` (jamais directement dans `dev` pendant qu'une PR est en CI),
   regénère OpenAPI/types, met à jour CHANGELOG et backlog, puis ouvre **une** PR `dev` → `main`.
3. **Vérifier avant d'écrire** : chaque brief cite la source réelle (registre, image, code) ; le texte d'un
   plan est faux plus souvent qu'on ne le croit (piège n°3). Les rapports d'agents ne sont pas des preuves :
   on relit `git show --stat` et on rejoue la commande clé.
4. **Machine partagée** : tests ciblés par les agents, suites complètes par la CI ; un `pytest` complet
   pèse ~3 Go (arrêté à 4 en parallèle) ; commandes lourdes via `scripts/dev/gs-heavy`.
5. **Comptage mécanique** : états du backlog par `scripts/revue/count-backlog-etat.sh`, jamais à la main.
6. **Rien d'irréversible sans accord** : tags, suppression de branche distante, fermeture d'issue, réglages
   du dépôt, secrets : Tanguy valide (liste en §9).

## 3. Phase 0 — Clore la 0.6.1 (J0 à J1)

| Tâche | Détail | Fait quand |
|---|---|---|
| T0.1 | PR #339 verte puis fusionnée par Tanguy (commit de fusion) | `gh pr view 339` = MERGED |
| T0.2 | Tag **v0.6.1** sur le commit de fusion ; suivi de `release.yml` jusqu'à `github-release` | G1 prouvée pour 0.6.1 |
| T0.3 | **Tableau de bord 1.0** : `scripts/release/one_dot_zero_status.py` lit les preuves de G1–G10 (API GitHub, runs, fichiers) et imprime ✓/✗ ; câblé en nocturne dans le tableau existant (`nightly_board`) | la commande tourne en CI et en local |
| T0.4 | Intégrer `integ/lot2` (73 commits : 6 voies backlog, decisions, lookapp, deps) : références visuelles régénérées, PR #340 | PR #340 fusionnée |
| T0.5 | Fermer les issues prouvées (#313, #320, #322, #325, #334, #337, #277, #276, #278, #274, #298 après vérification du jeton, #283/#281 selon décision) et les PR Dependabot portées par #340 (#330, #305, #307, #304, #329, #333, #282) | liste des issues ouvertes = suivi réel |

## 4. Phase 1 — Qualification en conditions réelles (J1 à J4)

Objectif : **G2, G3, G4, G5**. Principe : on lance sur `dev` (`gh workflow run … --ref dev`) après #340, on lit
les journaux, on corrige à la source, on relance.

| Tâche | Détail |
|---|---|
| T1.1 | `nightly-journeys` en dispatch sur `dev` ; corriger tout ce qui apparaît derrière le témoin personas (les 36 specs n'ont jamais été vues vertes en CI) ; viser 5 nuits vertes |
| T1.2 | `cold-install` (tag `v0.6.1` une fois ses images publiées) puis `upgrade-test` v0.2.0 → v0.6.1 |
| T1.3 | `restore-drill` avec job `pitr` ; corriger `drill.sh` si besoin |
| T1.4 | Premier run de `agentic-bench`, `chaos`, `contributor-cold-start`, `e2e-flaky`, `tiles-bench` ; chaque rouge devient une tâche, chaque vert est consigné |
| T1.5 | **Chasse aux flakes** : `e2e-flaky` + tests dépendant de l'ordre. Lancer la suite core en ordre aléatoire (`pytest -p randomly` ou équivalent déjà présent) sur 3 graines ; corriger l'isolation à la source (exemple du jour : `pg_core` ne nettoyait pas au démarrage). Cible : liste des flakes connus (`guide-de-travail.md`) vide |
| T1.6 | `connectors-real` : PBF versionné (fait) ; examiner les autres dépendances réseau tierces de `scripts/ci/real-services.sh` (`up_ogc`) |
| T1.7 | Qualification des opérations de pipeline contre services réels publics : liste à Tanguy (WFS/WMS publics, géocodeur, SMTP/FTP) |

## 5. Phase 2 — Performance mesurée (J3 à J6, en parallèle de la phase 1)

Objectif : **G6**.

| Tâche | Détail |
|---|---|
| T2.1 | Générer `shell/e2e/journeys/t03/perf-baseline.json` à partir d'une **vraie mesure sur runner GitHub** (3 runs, médiane) — jamais sur la machine de dev ; la nocturne compare ensuite à ±10 % |
| T2.2 | Ajouter Lighthouse CI (LCP, INP, CLS, TBT) sur 4 pages clés avec budgets versionnés (`shell/.lighthouserc.json`) ; action épinglée par SHA vérifié sur la source |
| T2.3 | Budgets API : latences p95 sur 6 routes chaudes (catalogue, features, tuiles, agrégats, export, GetFeatureInfo) mesurées par `tiles-bench`/un nouveau bench `api-bench`, seuils versionnés |
| T2.4 | Tuiles et cartes : budget mémoire/FPS carte sur un jeu de 1 M d'entités (`tiles-bench`) ; documenter la limite supportée |
| T2.5 | Bundle : marge ≥ 32 Ko maintenue ; gel de `react` 19.2.7, `maplibre-gl` 6.4.1 jusqu'à une montée instruite (budget `vendor-map`) |
| T2.6 | Timeouts : export d'agrégat en blob (REV-427, reliquat) |

## 6. Phase 3 — Backlog : de 77 entrées à zéro ambiguïté (J2 à J14)

Objectif : **G8**. Les 114 entrées ouvertes ou partielles ont été classées (fichiers
`backlog-verif-lot1..6.md` du 2026-12-24) ; 31 sont fermées par le lot de correctifs, 6 validées. Reste, par classe :

| Classe | Traitement | Voies |
|---|---|---|
| **Corrigeables restantes** (REV-456, 470 déjà fait, 496 fait, 507 fait ; restent REV-418 mots contextuels, REV-491 résiduel, REV-503 m7/m9, REV-589 fourre-tout, REV-430 audit_log IP/request_id, REV-464 parité des schémas, REV-418, REV-423 back-channel logout) | 4 voies par zone : `core-auth` (423, 430, 418), `core-contracts` (464, 503 m7, 589), `shell-quality` (503 m9, 467 a/b/c, 581 142 queryKey locaux, 582 découpage) , `scripts-ci` (400, 462 si décision) | 4 |
| **Rejeux sur stack réelle** (REV-458, 407, 275, 283, 321, 412, 427, 463, 489, 565…) | une session « rejeu » unique par lot, stack réelle (`docker compose`, `e2e-oidc`), consignée par entrée | 1 |
| **Décisions produit** | questionnaire unique (§8), puis exécution mécanique | 0 |
| **Actions propriétaire** (REV-408, 484, 486, 593, 595, OA-01/02/03/09) | check-list §9, commandes prêtes | 0 |
| **Spécification** : moteur de dépendances (REV-473) | brainstorm → spec → plan SDD ; c'est un chantier, pas un lot | 1 |

Règle de fin : à la clôture de chaque lot, `count-backlog-etat.sh` est relancé, le sommaire du backlog mis à jour,
et toute entrée `partiel` reçoit un **reliquat daté, un propriétaire et une cible** (sinon elle reste `ouvert`).

## 7. Phase 4 — Élégance, cohérence, dette (J5 à J20, en continu)

Objectif : **G10** et la qualité perçue.

| Tâche | Détail |
|---|---|
| T4.1 | Découper les ~15 fichiers de plus de 600 lignes (`largeFileBaseline.json`), un par PR, sans changer le comportement |
| T4.2 | Parité des contrats : un seul générateur de types pour `recordsToCsv`/en-têtes d'export (nom de clé serveur) ; REV-464 |
| T4.3 | UI : relecture du diagnostic UI/UX (section 25 du backlog), tri en corrigeable / décision ; un lot par page majeure ; références visuelles toujours régénérées dans l'image de la CI |
| T4.4 | Look par app : repli du look `tenant` hors session (export statique, anonyme), couleurs MapLibre de la toile |
| T4.5 | Marque blanche : garde « accent distinct du danger » côté cœur (`app/looks/brand.py`) et dans les thèmes d'app |
| T4.6 | Dépendances : playwright 1.66 (instruire la régression de preuve de travail de `collect-offline`), puis axe ; Python 3.13+ et Node 27 seulement par décision explicite |
| T4.7 | Documentation : relire chaque guide contre le code (piège n°12) ; `livre.md`, historique, GAP ; matrice de fonctionnalités régénérée (`feature_health_cli --write`) |
| T4.8 | Dette de tests : `parity.test.tsx` et `collect-offline` instables en suite groupée → cause racine (pas de retry) |

## 8. Phase 5 — Décisions à trancher (questionnaire unique, J1)

Q1 tag 1.0 direct après 0.6.1 ou une `1.0.0-rc.1` ; Q2 ADR 0047 (accepter / différer / rejeter) ;
Q3 traducteurs OpenUI/A2UI (étendre / geler / retirer A2UI) ; Q4 fusion #281 dans #283 ;
Q5 notice de destination du copilote sans l'hôte ; Q6 mode « IdP externe » sans synchro d'identité (REV-462) ;
Q7 gel 1.0 ou préversion du `POST /referentiels/communes` (REV-575) ; Q8 Mistral (test réel, §9) ;
Q9 quotas désactivés par défaut (REV-447) ; Q10 OTP par défaut pour les non-admins (REV-419).
Chaque réponse est consignée (ADR ou entrée de backlog) le jour même.

## 9. Actions propriétaire (Tanguy) — commandes prêtes

| Action | Commande ou lieu |
|---|---|
| Fusionner les PR `dev` → `main` (commit de fusion) | GitHub |
| Divulgation privée de vulnérabilités | `gh api -X PUT repos/tlenenao/geostudio/private-vulnerability-reporting` puis rapport d'essai |
| Protection de `main` | `gh api -X PUT repos/tlenenao/geostudio/branches/main/protection --input .github/branch-protection/main.json` (active aussi `enforce_admins`) ou ajout du seul contexte `dev-push-verdict` |
| Jeton Docker Hub en lecture seule | Docker Hub → Personal access tokens, jeton de `DOCKERHUB_TOKEN` |
| Mistral | `cd tools/gsllm && MISTRAL_API_KEY=… python3 -m gsllm providers check --live` ; poser `MISTRAL_FREE_PLAN_CONFIRMED` et `GSLLM_DATA_USE_ACCEPTED` seulement si le test répond |
| Audit RGAA par un tiers | planifier (G9) |
| Relecture juridique des notices AGPL (`deploy/minio/LICENSE-MINIO.md`, `deploy/backup/LICENSE-BACKUP.md`) | juriste |
| Qualification contre services de production/publics | liste T1.7 |

## 10. Phase 6 — Release candidate et 1.0 (J14 à J21)

1. **Gel** : `release-freeze` actif ; seules les corrections de portes rouges entrent.
2. `1.0.0-rc.1` : tag, images, `cold-install`, `upgrade-test` depuis v0.2.0 et v0.6.1, `restore-drill`, nocturne.
3. 5 nuits vertes consécutives ; `one_dot_zero_status.py` = G1 à G10 ✓.
4. Notes de version (`### Breaking` revu : `brand_not_found`, `ErrorCode` extensible, offset STAC, axes WFS) ; `api-breaking-accepted.txt` vidé après le tag.
5. Tag **v1.0.0** ; à partir de là les portes de version majeure de `release.yml` s'appliquent.
6. Rétrospective : mise à jour de CLAUDE.md (pièges nouveaux), mémoire du projet, `livre.md`.

## 11. Cadence durable (après la 1.0 aussi)

| Rythme | Geste |
|---|---|
| **À chaque PR** | PR verte avant fusion ; CHANGELOG et backlog mis à jour dans la même PR ; OpenAPI et types régénérés (piège n°1) |
| **Chaque jour** | `one_dot_zero_status.py` ; `gh run list` hors Dependabot ; rouge = tâche immédiate |
| **Chaque semaine** | Triage Dependabot (règles `ignore` en place) ; `restore-drill` du lundi ; recompte du backlog ; relecture des alertes CodeQL ; sondage `gsllm` (≥ 7 jours, ≥ 20 constats, ≥ 50 % acceptés avant passage en publication) |
| **Chaque version** | Gel, release candidate, notes de version, vérification des images publiées, `api-breaking-accepted.txt` vidé |
| **Chaque trimestre** | Revue d'architecture (ADR en `proposed`), audit de dépendances majeures, test de la procédure d'installation par un tiers (`contributor-cold-start`) |

## 12. Estimation et risques

| Phase | Durée estimée | Dépend de |
|---|---|---|
| 0 | 1 jour | ta fusion de #339 |
| 1 | 3 à 4 jours (la nocturne peut révéler plusieurs couches de rouges successives) | images publiées |
| 2 | 3 à 4 jours | runners GitHub disponibles |
| 3 | 8 à 12 jours | décisions §8 |
| 4 | continu, 10 à 15 jours cumulés | — |
| 6 | 5 à 7 jours dont 5 nuits vertes | G1 à G9 |

**Soit 3 à 4 semaines calendaires** si les décisions et actions propriétaire sont prises dans la première semaine.
Ce sont des estimations d'ordre de grandeur, pas des engagements.

Risques principaux : (1) la nocturne cache des rouges derrière le témoin ; (2) l'audit RGAA externe (délai hors
de notre contrôle) ; (3) CVE publiées entre deux builds (porte Trivy rouge à la dernière minute : prévoir une
semaine de marge) ; (4) tests instables révélés par le découpage des shards ; (5) charge de la machine partagée
(agents limités à 5 voies lourdes).
