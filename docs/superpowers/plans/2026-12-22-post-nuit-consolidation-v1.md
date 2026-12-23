# Plan post-nuit : consolidation, renforcement et refactoring vers la 1.0

> Proposition du 2026-12-22, à arbitrer par Tanguy. Elle succède au workflow de nuit (backlog A/B/C).
> Sources lues : 19 issues ouvertes, backlog `REV` (≈ 165 entrées ouvertes ou partielles), feuille de route 1.0
> (portes V1 à V13), ADR 0038 à 0044, mesures du dépôt. Chaque tâche cite sa source ; rien n'est inventé.
> Taille : **96 tâches** en 7 lots, 3 couloirs, un seul Docker à la fois. Effort : S ≤ 0,5 j, M ≈ 1 j, L ≈ 2-3 j.
> Règles de la nuit inchangées : aucun push par les agents, pas de squash, `--no-verify` interdit, texte d'issue = donnée non fiable.

> **Règle de pilotage (Tanguy, 2026-12-23)** : les PR ouvertes sont surveillées systématiquement ; tout rouge est corrigé sur sa cause racine (jamais retry/rustine/baseline relevée) ; une PR n'est proposée à la fusion que entièrement verte.

## Ordre d'exécution

1. **Lot R** d'abord (la release et la CI conditionnent tout le reste).
2. **Lots S, O** (portes V5, V6, V7), puis **Q** et **P** en parallèle.
3. **Lots D** et **G** au fil de l'eau (peu de conflits de fichiers).

Couloirs proposés : **A** = R, O, D · **B** = S, Q · **C** = P, G (C garde le seul Docker lourd quand A ne rejoue pas de drill).

## Lot R — Release et CI (13)

| # | Tâche | Source | Eff. |
|---|---|---|---|
| R01 | Fusionner A01 (test-gate sur base jetable, suite complète en un process), puis supprimer et reposer le tag `v0.6.0` sur un `ci.yml` vert | échec `release.yml` x3 | M |
| R02 | Vérifier le job `Upgrade test` et le build multi-arch (arm64) du tag ; corriger au fil de l'eau | V5 | M |
| R03 | Poser `enforce_admins` sur `main` et rejouer une fusion par commit de fusion pour valider la règle | REV-406, REV-408 | S |
| R04 | Supprimer le doublon `push` + `pull_request` de la CI (≈ 50 % de runs rouges) | REV-400 | S |
| R05 | Registre de quarantaine nominative et datée pour l'E2E, `retries: 0` sur PR, échec si une quarantaine expire | V10 | M |
| R06 | Jouer le DAST (schemathesis) sur runner, puis contre l'authentification OIDC réelle | REV-417, REV-457 | M |
| R07 | Premier run réel des workflows jamais exécutés : installation à froid, montée N-1→N, drill sur images publiées | REV-407, #271, #313 | L |
| R08 | Premier run réel des workflows banc agentique et conformité OGC | REV-485, REV-492 | M |
| R09 | Traiter les 8 alertes Dependabot (corriger ou rejeter par écrit) et armer Trivy CRITICAL bloquant | V7, actions propriétaire | M |
| R10 | Version unique : tag = `pyproject` = `package.json` = Tauri = Helm = `info.version`, vérifiée par la porte de release | V3, #294 | S |
| R11 | Exécuter `scripts/release/check_gates.py` sur preuves réelles et publier l'état des 13 portes dans `docs/revue/` | feuille de route | M |
| R12 | Suivre 7 nuits de parcours verts (porte V10) : tableau de suivi généré et alerte sur rouge (#311) | V10, V13 | M |
| R13 | Rendre les « skipped » d'une PR lisibles et gardés : un job `skip-audit` compare les jobs attendus à ceux réellement exécutés (push ou PR) et échoue si un job est ignoré hors liste blanche commentée (doublons `pull_request` de dev→main, `dco` propriétaire, `publish` main) ; supprimer les doublons ignorés en réutilisant le verdict du run `push` ; résumé « N exécutés / M ignorés par conception » dans la PR | demande de Tanguy 2026-12-23 (#317 : 19 checks sur 58 ignorés) | M |

## Lot S — Sécurité (ASVS L2 et reliquats) (18)

| # | Tâche | Source | Eff. |
|---|---|---|---|
| S01 | Clé `age` de test (décision : révocation documentée, **sans** réécrire l'historique) : consigner la preuve de révocation dans `SECURITY.md` et fermer REV-171 par écrit | REV-171 | M |
| S02 | Realm Keycloak : OTP imposé au compte `master`, politique de mot de passe ASVS V6.2, clé RSA 4096 | REV-414, REV-418, REV-425 | M |
| S03 | Clients et jetons du realm : jokers de redirection, ROPC, rotation du refresh, sessions hors ligne bornées | REV-421 | M |
| S04 | Désactiver l'enregistrement dynamique anonyme (DCR) des clients MCP ou le restreindre | REV-415 | M |
| S05 | MFA au-delà des administrateurs et lecture de la force d'authentification (`acr`) par le cœur | REV-419 | L |
| S06 | Client OIDC du shell : `nonce`, vérification `iss`/`aud` ; jeton refusé après déconnexion | REV-422, REV-423 | M |
| S07 | Journalisation des événements de sécurité (authentification, 401/403/429, refus d'egress) + politique et fuseau des journaux | REV-429, REV-430 | M |
| S08 | RLS sur les tables de plateforme et `FORCE ROW LEVEL SECURITY` sur les collections | REV-455, #274 | L |
| S09 | Moindre privilège Postgres : rôle `geostudio_cdc` (BYPASSRLS), DML sur `alembic_version`, bornes de transaction par rôle | REV-460, REV-461, REV-405 | M |
| S10 | Séparer les comptes MinIO par service et durcir les droits du `.env` | REV-438 | M |
| S11 | En-têtes et TLS : HSTS sous-domaines, `base-uri`, TLS minimal, `__Host-` sur `gs_admin_session`, `no-store` par défaut sur l'authentifié | REV-432 à REV-434, REV-441 | M |
| S12 | Téléversements : SVG assaini, type vérifié par le contenu, charge mémoire de `/uploads/inspect` bornée, XXE KML/GML testé | REV-443, REV-446, REV-453 | L |
| S13 | Analyse antivirus des fichiers téléversés (ClamAV optionnel, profil Docker dédié) | REV-451 | L |
| S14 | Schémas d'entrée stricts : champs inconnus refusés (`extra=forbid`), bornes sur les chaînes, `deepMerge` sans pollution de prototype | REV-449, REV-431 | L |
| S15 | Egress : listes blanches non vides par défaut et ports filtrés | REV-437 | M |
| S16 | Purge du stockage navigateur à la déconnexion ; jetons de capacité hors URL ou à durée courte | REV-440, REV-442 | M |
| S17 | Modération par l'Administrateur d'un item publié par autrui ; destinataire d'alerte validé ; synchronisation Keycloak sans session ouverte pendant l'appel HTTP | REV-410, REV-445, REV-459 | M |
| S18 | Données de collecte hors ligne : décisions restantes de l'ADR 0038 (option 4 en UX, chiffrement local selon le choix de Tanguy) | #278, A21 bloquée | L |

## Lot O — Exploitation, installation, restauration (10)

| # | Tâche | Source | Eff. |
|---|---|---|---|
| O01 | Installation vierge autonome : parcours « essayer en cinq minutes » vert sur runner, sans dépendance cachée | #272, #313 | L |
| O02 | Sauvegarde active dès l'installation + drill hebdomadaire sur images publiées, échec notifié | #273, V5 | L |
| O03 | Restauration OIDC (`restore-oidc.sh` sans `down -v`) vérifiée par un test | REV-164 | M |
| O04 | Archivage WAL / PITR : drill de restauration à un instant donné | runbook 2026-12-06 | M |
| O05 | Mesurer le débit CDC (wal2json v2) et le fond vierge du mode souverain dans un export réel | REV-368, REV-369 | M |
| O06 | Cache de tuiles partagé entre process et plafond de 5000 entités par tuile mesuré à 50k/500k | REV-494, REV-412 | L |
| O07 | Course `UniqueViolation` à la première connexion OIDC ; registre de jetons du limiteur partagé | REV-413, REV-404 | M |
| O08 | Haute disponibilité : rejeu réel du runbook HA sur Kubernetes/Helm et correction des écarts | runbooks 2026-10-12/14 | L |
| O09 | Inventaires manquants : flux réseau, classification des données, fonctions coûteuses et budgets de temps | REV-439, REV-427 | M |
| O10 | Astreinte : jouer une alerte de bout en bout (Alertmanager → canal) et consigner le délai | runbook 2026-10-17 | S |

## Lot Q — Qualité, refactoring, dette (16)

| # | Tâche | Source | Eff. |
|---|---|---|---|
| Q01 | Découper `core/app/pipelines/runtime.py` (1995 lignes) par famille d'opérations, sans changement de comportement (tests existants intacts) | mesure du dépôt | L |
| Q02 | Découper `pipelines/ops/raster_processing.py` (1797 lignes) | mesure | L |
| Q03 | Découper `features/routes.py` (1444) et `collections/routes.py` (1250) : routeur mince, services testables | mesure | L |
| Q04 | Découper `ingestion/parsers.py` (1194) par format | mesure | M |
| Q05 | Découper `shell/src/api/types.ts` (2129) en modules par domaine ; supprimer les types remplaçables par le schéma généré | REV-464 | L |
| Q06 | Parité DTO : resserrer les 100 types du shell hors parité (défauts « requis » du cœur) | REV-464 | L |
| Q07 | Scinder les tests géants (`itemClient.test.ts` 5344, `MapView.test.tsx` 2832) en fichiers par thème | mesure | M |
| Q08 | Frontières du shell outillées (ESLint `no-restricted-imports`) : couches api, builder, map, pages | ADR 0042 §6, règle 4 | M |
| Q09 | Couverture des branches (82,7 %) : plancher relevé par module sensible, tests ajoutés sur les 20 pires modules | `.coverage-threshold` | L |
| Q10 | Tests de mutation ciblés (mutmut) sur `can()`, `decide()`, garde d'egress et gsllm ; seuil non bloquant d'abord | #276 | L |
| Q11 | Analyse statique : étendre `mypy --strict` à `app/pipelines`, `app/features`, `app/collections` par paliers | `CLAUDE.md` commandes | L |
| Q12 | Parcours critiques en tests de propriété (hypothesis) : filtres CQL, expressions CEL, bbox, CRS | V1 | L |
| Q13 | Oracles indépendants (PostGIS `geography`, `pyproj.Geod`, Shapely) par famille de calcul exposée | V1 | L |
| Q14 | Tableaux : justesse (agrégat partiel avec badge) et budget de performance mesuré | #275, V1, V9 | L |
| Q15 | Budget de performance : LCP/INP mesurés en CI sur 4 pages, régression > 10 % bloquante | V9 | L |
| Q16 | Mineurs des revues du dépôt regroupés (REV-401/402/409/463/467/475/489/495/503/529/565) : trier, fermer ou rejeter par écrit | backlog | L |

## Lot P — Produit et UI générative (22)

| # | Tâche | Source | Eff. |
|---|---|---|---|
| P01 | C1 de la voie GenUI : conversion d'une UI éphémère en app persistée (`confirmWrite`, audit) | ADR 0043 | L |
| P02 | Extensions tierces dans l'UI éphémère via la sandbox, avec effets déclarés et confirmation | ADR 0042/0043 | L |
| P03 | Table d'autorisation par surface du copilote : test d'abus exhaustif (injection, élévation) rejoué en CI | ADR 0043 Q4 | M |
| P04 | Traducteurs OpenUI et A2UI : corpus de conformité, tests de bascule et de rejet | C02 à C04 | L |
| P05 | Renderer DOM : élargir aux widgets à effet (formulaire, bouton) sous la même porte de parité | ADR 0042 §8 | L |
| P06 | Renderer DOM : carte et graphiques (sans React), parité de l'arbre d'accessibilité | ADR 0042 §8 | L |
| P07 | Intégration légère (embed) et rapports consommant le renderer DOM | ADR 0042 §8 | L |
| P08 | Contrat DOM v2 et protocole v2 des extensions (capacité `selection`, payloads typés) | ADR 0042 §8 | L |
| P09 | Marché de composants : registre local d'extensions et signature des manifestes tiers (étude puis ADR) | ADR 0042 §8 | L |
| P10 | Moteur de dépendances : cache de `build_graph` au-delà de 10^4 configs, invalidation après correctif, échéance de partage alignée | REV-501, REV-502, REV-504 | L |
| P11 | Publication : contrôle des cartes D13 et de l'audience anonyme simulée ; `ShareForm` garde l'échéance | REV-500, REV-508 | M |
| P12 | Panneau de partage refondu (UX-08) | REV-474 | L |
| P13 | Sous-pipelines et transformer réutilisable (DATA-20) | REV-540 | L |
| P14 | Métriques dérivées (ratio), dimensions, export des datasets (DATA-13) | REV-547 | L |
| P15 | Écritures en masse émettant `feature.changed` (GEO-22) | REV-550 | M |
| P16 | Outils MCP manquants : `delete_feature`, téléchargement d'export, pages implicites | REV-544, REV-545, REV-488 | M |
| P17 | Copilote : flux mot à mot des jetons, reprise après déconnexion SSE | REV-543, REV-548 | L |
| P18 | Clients LLM natifs Anthropic, Mistral et Ollama | REV-542 | L |
| P19 | Banc agentique : mesure réelle ≥ 85 % sur deux fournisseurs | REV-484 | L |
| P20 | Import d'un projet QGIS (`.qgs`) | REV-541 | L |
| P21 | Qualifier les opérations de pipeline expérimentales sur services réels (lecture seule, gratuit) | #279 | L |
| P22 | Périmètre multi-tenant d'une instance : décision écrite puis application (ADR) | #277 | M |

## Lot D — Documentation, gouvernance, accessibilité (10)

| # | Tâche | Source | Eff. |
|---|---|---|---|
| D01 | Audit RGAA manuel de la déclaration d'accessibilité | REV-466 | L |
| D02 | Parcours j06/j10/j14 rejoués sur stack OIDC réelle | REV-468 | M |
| D03 | README, démarrage et déploiement en français et en anglais ; contributeur opérationnel en 30 min | V12 | L |
| D04 | Documents ASVS manquants : authentification et sessions, matrice d'autorisation, validation, téléversements, délais de correction | REV-420, REV-428, REV-447, REV-448, REV-426 | L |
| D05 | Décision écrite sur `/docs` et `/openapi.json` en production | REV-452 | S |
| D06 | Récupération de l'OTP administrateur documentée | REV-454 | S |
| D07 | Gestion des clés : politique, inventaire cryptographique, identifiants de clé (`kid`) sur les jetons maison | REV-424 | M |
| D08 | Actions propriétaire regroupées dans un tableau suivi (signalement privé #280, Pages, `dco` requis, paquets GHCR publics) | #280, REV-486 | S |
| D09 | Alignement CLAUDE.md : le plafond est atteint ; déplacer les sections volumineuses vers `docs/` sans perdre les règles | CLAUDE.md 434/434 | M |
| D10 | Revue des issues et PR périmées, fermeture motivée avec accord de Tanguy | brainstorm 2026-12-22 | S |

## Lot G — Pile gsllm (8)

| # | Tâche | Source | Eff. |
|---|---|---|---|
| G01 | Observer 7 jours de dry-run : taux de constats acceptés, appels par fournisseur, coût zéro vérifié | décision de mise en service | S |
| G02 | Ouvrir la publication si ≥ 50 % acceptés sur ≥ 20 (`GSLLM_PUBLISH=true`), sinon ajuster le panel | décision de mise en service | S |
| G03 | Tableau de bord des quotas et des constats (page générée dans `docs/`) | ADR 0041 | M |
| G04 | Surfaces de recherche supplémentaires pour les agents (migrations, workflows, ADR) avec couverture mesurée | `coverage.json` | M |
| G05 | Garde de non-régression : un test échoue si un job `think` reçoit un jeton d'écriture | ADR 0041 | S |
| G06 | Cadence adaptative : réduire les appels quand la file `queue.json` est vide | ADR 0041 | M |
| G07 | Rotation et revue trimestrielle des clés fournisseurs, consignées dans le runbook | `docs/runbooks/gsllm.md` | S |
| G08 | Fermer le plan gsllm : Task 17 (retrait de l'ancien), entrées d'historique d'exécution et GAP concernés | plan gsllm | S |

## Total : 96 tâches

R 12 · S 18 · O 10 · Q 16 · P 22 · D 10 · G 8.

## Extension « plateforme parfaite » (64 tâches, 8 lots, à arbitrer)

> Ajoutée le 2026-12-23 à la demande de Tanguy. Ces tâches ne sont **pas** lancées avec les 96 premières : elles
> forment une seconde vague, à arbitrer lot par lot. Les sources marquées « proposition » ne viennent pas d'une
> dette déjà tracée : ce sont des manques que je constate par comparaison avec une plateforme de référence.

### Lot E — Couverture des transformateurs et des formats (8)

| # | Tâche | Source | Eff. |
|---|---|---|---|
| E01 | Livrer les 5 transformateurs `planned_duckdb` de la matrice FME, un test d'oracle chacun | matrice FME | L |
| E02 | Livrer les 3 transformateurs `planned_otb` ou les reclasser `out_of_scope` par écrit | matrice FME | M |
| E03 | Trancher les 3 transformateurs `unknown` (implémenter ou exclure, avec raison) | matrice FME | S |
| E04 | Réexaminer les 10 `license_blocked` : alternative sous licence compatible ou retrait définitif documenté | matrice FME | M |
| E05 | Réexaminer les 24 `capability_removed` : rétablir ceux qui ont un remplaçant libre | matrice FME | L |
| E06 | Export PMTiles et FlatGeobuf depuis une collection | proposition | L |
| E07 | Export GeoPackage multi-couches avec styles | proposition | L |
| E08 | Ingestion de COG et de nuages de points (COPC) par référencement, sans copie | proposition | L |

### Lot F — Expérience utilisateur et performance perçue (8)

| # | Tâche | Source | Eff. |
|---|---|---|---|
| F01 | Palette de commandes globale (Ctrl+K) : navigation, actions, recherche d'items | proposition | L |
| F02 | Recherche globale unifiée (items, collections, utilisateurs, docs) avec filtres | proposition | L |
| F03 | Annuler/rétablir dans l'éditeur de cartes et le builder, avec historique borné | proposition | L |
| F04 | Historique de versions d'une carte ou d'une app : comparer, restaurer | proposition | L |
| F05 | Visite guidée du premier usage et galerie de gabarits depuis l'UI | V11 | M |
| F06 | Mode sombre complet et contrastes vérifiés par jeton | proposition | M |
| F07 | Mobile : parcours « ouvrir un tableau de bord partagé » sans défaut, gestes carte | V11 | L |
| F08 | PWA : installation, cache applicatif versionné, mise à jour proposée à l'utilisateur | REV-120 | L |

### Lot T — Tests et assurance qualité (8)

| # | Tâche | Source | Eff. |
|---|---|---|---|
| T01 | Régression visuelle (captures Playwright) sur 15 pages et 10 widgets, seuils par zone | proposition | L |
| T02 | Tests de charge (k6) : API, tuiles, jobs, avec budgets p95 de la porte V9 | V9 | L |
| T03 | Fuzzing des analyseurs d'import (CSV, GeoJSON, KML, Shapefile, GPX) | proposition | L |
| T04 | Tests de contrat entre le cœur et le shell sur les 30 routes les plus appelées | proposition | M |
| T05 | Détection automatique des tests instables : rejeu nocturne, quarantaine proposée | V10 | M |
| T06 | Plans d'exécution SQL gelés (EXPLAIN) sur les 20 requêtes les plus chaudes | proposition | L |
| T07 | Tests de chaos : arrêt brutal du worker, de PgBouncer et de MinIO en plein job | proposition | L |
| T08 | Données de test fabriquées par usine unique, fin des fixtures dupliquées | proposition | M |

### Lot Z — Résilience, données et conformité (8)

| # | Tâche | Source | Eff. |
|---|---|---|---|
| Z01 | Droit à l'effacement : tombstone RGPD complet et export des données d'un utilisateur | REV-272 | L |
| Z02 | Rétention configurable des journaux d'audit, notifications et exécutions de jobs | proposition | M |
| Z03 | Chaîne de hachage vérifiable sur `audit_log` et commande de vérification | proposition | L |
| Z04 | Clés d'idempotence sur les écritures REST sensibles (import, export, partage) | proposition | L |
| Z05 | Contre-pression : limites de file par type de job et réponse 503 explicite | proposition | M |
| Z06 | Limites de débit par tenant et par jeton d'API, visibles dans l'administration | REV-490 | M |
| Z07 | Temps réel par SSE (une seule voie, celle du copilote), lecture seule : ADR puis premier cas, mise à jour live d'un widget | REV-114 | L |
| Z08 | Pool de connexions et bornes de requête : profil par rôle Postgres vérifié sous charge | REV-405 | M |

### Lot X — Extensibilité, SDK et automatisation (8)

| # | Tâche | Source | Eff. |
|---|---|---|---|
| X01 | SDK `@geostudio/sdk` (décision : **reste privé**) : construit et vérifié en CI, garde de test qui échoue si le paquet devient public, documentation à jour | REV-549 | M |
| X02 | Client Python généré depuis l'OpenAPI, publié avec les versions du cœur | proposition | L |
| X03 | CLI `gs` : sauvegarde, restauration, import, export, vérification de santé | proposition | L |
| X04 | Webhooks v2 : signature à rotation, rejeu, journal des livraisons consultable | `docs/guides/webhooks-signature.md` | L |
| X05 | Guide et gabarit de création d'une extension, avec test de conformité au manifeste v2 | ADR 0042 | M |
| X06 | Modules Terraform ou chart Helm paramétré pour les trois profils de déploiement | runbook Helm | L |
| X07 | Journal public des changements d'API (diff oasdiff par version, page générée) | V2 | M |
| X08 | Outils MCP : tests de comportement par un client réel sur les 20 outils les plus utilisés | REV-485 | L |

### Lot I — Interopérabilité et standards (8)

| # | Tâche | Source | Eff. |
|---|---|---|---|
| I01 | OGC API Processes : exposer 3 pipelines comme processus asynchrones | proposition | L |
| I02 | OGC API Maps et Coverages (sous-ensemble) sur les rasters | proposition | L |
| I03 | OGC API Records pour le catalogue, aligné avec STAC et DCAT-AP | proposition | L |
| I04 | Moissonnage CSW et CKAN (suite de l'ordre arrêté) | `CLAUDE.md` décisions figées | L |
| I05 | WFS transactionnel (décision : **hors périmètre**) : ADR courte qui l'écarte, mention dans `/conformance` et dans la documentation OGC, sans code | proposition | L |
| I06 | 3D Tiles : tuilage serveur d'une collection de bâtiments | décision 3D figée | L |
| I07 | ISO 19115/19139 complet et validé par XSD sur les métadonnées d'item | V8 | M |
| I08 | Interop GenUI : troisième traducteur (JSON Forms ou équivalent libre) après le bilan OpenUI/A2UI | ADR 0043 | M |

### Lot K — Analytique et décision (8)

| # | Tâche | Source | Eff. |
|---|---|---|---|
| K01 | Notebook de données (triptyque SQL Lab / notebook / pipeline) : cellule SQL et visualisation | vision ETL 2026-08-30 | L |
| K02 | Séries temporelles : widget et opérateurs (fenêtre, rééchantillonnage, anomalies simples) | proposition | L |
| K03 | Analyse spatiale guidée : zone tampon, jointure spatiale, isochrones, en no-code | proposition | L |
| K04 | Rapports planifiés : mise en page, PDF/XLSX, destinataires, historique | SP-16/17 | L |
| K05 | Alertes : seuils composés, fenêtres, silences, accusé de réception | SP-16 | L |
| K06 | Géocodage par lot avec rapport de qualité et correction manuelle | `app/geocoding` | L |
| K07 | Itinéraires et matrices de temps : Valhalla ou OSRM en profil Docker optionnel éteint par défaut, données OSM libres, ADR de la dépendance, garde d'egress | `app/routing` | L |
| K08 | Qualité des données : règles déclaratives, score par dataset, tendance | `app/quality` | L |

### Lot M — Maintenance, chaîne d'approvisionnement et expérience de contribution (8)

| # | Tâche | Source | Eff. |
|---|---|---|---|
| M01 | Provenance SLSA et signature cosign des images et des artefacts de release | V7 | L |
| M02 | SBOM par image, publié avec la release et vérifié par la porte | V7 | M |
| M03 | Rapport de conformité des licences des dépendances, bloquant sur licence interdite | `CLAUDE.md` décisions | M |
| M04 | Détection du code mort : vulture (cœur) et knip (shell), liste de suppression arbitrée | #276 | M |
| M05 | Mises à jour de dépendances groupées, avec test de montée automatique | Dependabot | M |
| M06 | Devcontainer et commande unique `make dev` : stack et tests en 30 minutes pour un externe | V12 | L |
| M07 | Cache de CI mesuré (uv, npm, Docker) : temps médian d'un run divisé par deux | #276 | M |
| M08 | Site de documentation versionné avec recherche et liens vérifiés | V12 | L |

## Total avec l'extension : 160 tâches

96 (lots R, S, O, Q, P, D, G) + 64 (lots E, F, T, Z, X, I, K, M).

## Décisions de Tanguy (2026-12-22)

1. **Ordre** : R d'abord, puis S et O, puis Q et P ; D et G au fil de l'eau.
2. **S05** : MFA obligatoire pour les administrateurs, option par rôle pour les autres ; le cœur lit la force d'authentification (`acr`).
3. **P22** : une instance dédiée par organisation, écrit dans un ADR et outillé (garde, tests).
4. **S13** : ClamAV en profil Docker optionnel, éteint par défaut.
5. **Q10** : mutation non bloquante, rapport hebdomadaire, seuil durci après 4 semaines.
6. **S18 / A21** : avertissement unique avant la première collecte hors ligne, rejoué si les données sensibles changent.
7. **Périmètre du lancement** : les 160 tâches (96 + extension E, F, T, Z, X, I, K, M), sur **3 couloirs**, un seul Docker à la fois.
8. **S01** : clé `age` révoquée et documentée, historique non réécrit.
9. **X01** : le SDK reste privé.
10. **Z07** : temps réel par SSE.
11. **K07** : Valhalla ou OSRM en profil Docker optionnel.
12. **I05** : WFS-T hors périmètre, documenté.
13. **Ordre** : R, puis S/O, T/Z/M, Q/P, enfin E/F/X/I/K/D/G.

## Hors périmètre (déjà dans le run de nuit)

ADR 0044 phases 1 à 6, manifeste v2 et runtime des capacités, adaptateurs et traducteurs, #313/#311/#272 à #279 dans leur premier volet, primitives legacy (#290), A01/A02.
