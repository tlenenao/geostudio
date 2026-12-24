# Triage des mineurs de revue regroupés (tâche Q16, 2026-12-23)

Tâche Q16 du plan `docs/superpowers/plans/2026-12-22-post-nuit-consolidation-v1.md` : les onze
entrées « mineurs » du backlog (REV-401, 402, 409, 463, 467, 475, 489, 495, 503, 529, 565)
sont triées une à une. Chaque sous-point reçoit un verdict écrit :

- **fermé** : déjà satisfait dans le code, preuve `chemin` relue le 2026-12-23 (piège n° 12) ;
- **corrigé Q16** : corrigé par le commit de cette tâche, avec test falsifié ;
- **rejeté** : on ne le fera pas, raison donnée (aucun de ces points n'a d'effet de sécurité
  exploitable, cf. les entrées d'origine) ;
- **rattaché** : couvert par une tâche nommée du plan post-nuit ou une autre entrée REV ;
- **retenu** : reste à faire, regroupé dans **REV-597** (seule entrée encore ouverte issue de ce triage).

Un sous-point rattaché n'est pas fait : seule REV-401 (aucun rattaché) passe à `fermé`. Les dix
autres passent à `partiellement fermé (triage Q16)`, et leur État dans le backlog liste chaque
rattaché restant avec sa tâche cible (garde : `core/tests/test_backlog_triage_q16.py`) ; elles se
ferment quand ces tâches ont traité leur sous-point. « Non revérifié » signale un rejet décidé sur la nature du point, sans relecture
du code.

## REV-401 — mineurs de l'addendum

| Sous-point | Verdict |
|---|---|
| 7 points déjà faits (audit/limiteur, bbox, `mark_all_read`, `jobs.stalled`, icône, `no_log`, trou 0069) | fermé (2026-10-31, voie V5) |
| `GET /v1/instance` public (13 drapeaux) | **rejeté** : lu par le shell avant connexion (bannière démo, routes conditionnelles) ; ne contient que des booléens de capacité, aucune donnée de tenant (`core/app/instance/routes.py:44`). Décision produit : rester public. |
| `tables:` commenté de `martin-config.yaml` | fermé : le fichier n'existe plus dans le dépôt (`git ls-files` ne renvoie rien pour `martin`). |

## REV-402 — mineurs non revérifiés de l'addendum

| Sous-point | Verdict |
|---|---|
| Budget XLSForm | fermé (2026-10-31) |
| Signature des webhooks sans horodatage | fermé : v2 horodatée envoyée en parallèle de v1 (`core/app/webhook_signing.py`, REV-383). Rotation et rejeu → X04. |
| Chaînes françaises d'`AppErrorBoundary` | fermé : passe par `t()` (`shell/src/AppErrorBoundary.tsx`). |
| Chaînes françaises de `LazyWcHost` | **corrigé Q16** : `common.loading` / `common.extensionUnavailable` ; le détecteur heuristique ne voyait pas « Extension indisponible » (pas d'accent). |
| `.expect()` du sidecar desktop | **rejeté** : `desktop-etl/src-tauri/src/main.rs:50-76`, échec de démarrage du binaire = arrêt de l'application, sans état à préserver ; un message plus aimable n'apporte rien avant une distribution desktop publique. |
| `writer.file` CSV (GDAL) | **rejeté** (non revérifié) : opération derrière l'ETL, formats couverts par la matrice FME (lot E). |
| Focus de `examples/external-widget/widget.js` | **retenu** (REV-597) : `_render()` vide `innerHTML`, le bouton « +1 » perd le focus clavier après chaque clic. Exemple de documentation, à corriger avec X05 (gabarit d'extension). |
| Budget du lineage (graphe du tenant entier) | rattaché : P10 (cache de `build_graph` au-delà de 10^4 configs). |

## REV-409 — mineurs du couloir v0.4-C (OPS)

| Sous-point | Verdict |
|---|---|
| Concurrence `upgrade-test.yml` sous `workflow_call` (jambes de matrice sérialisées) | **corrigé Q16** : `inputs.from` dans le groupe ; test `test_upgrade_test_concurrency_group_separates_the_matrix_legs`. |
| Commentaire `presets.env` « Somme = 13312 » vs `BUDGET_MIB=14336` | fermé : l'en-tête de `deploy/sizing/presets.env` explique que `BUDGET_MIB` est la RAM de la VM moins l'OS, pas la somme. |
| CLAUDE.md : `titiler` en profil `raster`, `minio-data-init` par défaut | fermé : déjà écrit ainsi dans `CLAUDE.md` § Commandes. |
| `install.sh` : secrets d'exemple refusés après les questions ; `.env` ancien sans `CORE_SECRETS_MASTER_KEY` ; listes de refus à aligner avec `reject_example_values` | rattaché : O01 (installation vierge autonome sur runner). |
| Garde de version absente du `docker compose up` direct ; chemin Ansible qui relance `install.sh` au lieu d'`upgrade.sh` | rattaché : O01/O02 ; le chemin supporté de montée est `upgrade.sh` (runbook). |
| `pin_pitr_overlay` sans section `backup:` ; requêtes PITR du postgres-exporter jamais chargées par un conteneur | rattaché : O04 (drill PITR). |
| Reprise `RESUME=1` : `fetch_digests` en échec supprime `docker-compose.digests.yml` | **retenu** (REV-597) : seul point du lot qui peut laisser un opérateur sans retour arrière ; restaurer les `.prev`. |
| Regex large de `sign-image.sh` / `check_published_images.py` | rattaché : M01 (provenance et signature). |
| `--extend.query-path` déprécié du postgres-exporter | fermé : plus aucune occurrence dans `docker-compose*.yml` ni `deploy/`. |
| `rescue` Ansible et hôte `unreachable` ; `ops-service-up` sans jumelle Helm, worker/cdc-worker non sondés | rattaché : O08 (rejeu HA Helm) et X06. |
| `upgrade_snapshot` : pas de test d'échange md5, exhaustivité sur les modèles, `"version": "edge"` non documenté | rattaché : R02 (job Upgrade test). |
| `cold-install.sh` `retries: 2` ; deux jobs d'installation à froid commentant la même issue | rattaché : R05 (`retries: 0`) et R07 (premier run réel). |
| Plafonds mémoire keycloak/postgres raisonnés, non mesurés | rattaché : T02 (charge k6, porte V9). |

## REV-463 — mineurs du couloir SEC

| Sous-point | Verdict |
|---|---|
| CHECK `disabled_source` non bornée à `admin\|idp\|idp_deleted` (`0230_user_disabled_state.py`) | **retenu** (REV-597) : seules ces trois valeurs sont écrites (`compliance/accounts.py`, `identity_sync.py`) ; contrainte à ajouter par migration. |
| `CREATE ON DATABASE` accordé au runtime et au migrateur | rattaché : S09 (moindre privilège Postgres). |
| Downgrade jusqu'à 0008/0042 en superutilisateur seulement (`DROP ROLE`) | **rejeté** : un downgrade qui supprime des rôles (`DROP ROLE` dans 0008 et 0042) exige par construction un rôle qui peut en supprimer ; le runtime et le migrateur ne doivent pas l'avoir. |
| Test kind du chart en superutilisateur `gis` (`helm-chart.yml`) | rattaché : O08. |
| Outillage T2/T3/T5/T6/T8 (`list-foreign --sql`, classification par modèles, `check_keycloak` sur base absente, assertions RLS `count(*)>=0`, propriétaire d'`audit_log`, fenêtre autocommit, messages de `restore.sh`, `stack-reset.sh`, runbook `--env`, Postgres géré sans `BYPASSRLS`, `ALLOWED_DIFF`) | rattaché : S08 (RLS plateforme, assertions figées) et S09 (rôles) pour les points RLS/rôles ; **rejeté** pour le reste (messages et scripts de dev, non revérifié). |
| Critère `kc_users>0` faible (T7) ; `kc_login` lent, 500 si la synchro précède le premier admin | rattaché : O07 (course de première connexion OIDC). |
| Jobs déjà en file d'un compte désactivé menés à terme (T9) | **rejeté** : sans effet de sécurité (le job agit sous les droits figés à l'enfilement, résultat non lisible par le compte désactivé). |
| Libellé 403, tests 409 `erased`/`enable` (T12) | **rejeté** (non revérifié) : libellés, couverts par S07 si besoin. |

## REV-467 — revue finale du couloir v0.5-G (shell)

| Sous-point | Verdict |
|---|---|
| (a) cliquet de coercions limité à `builder/widgets/` | **fermé 2026-12-25** (lot 3) : cliquet étendu à tout `shell/src` ; reste Q11 côté cœur, sans objet pour ce point. |
| (b) regex de `check-dto-parity.mjs` trop large | **fermé 2026-12-25** (lot 3) : limitée aux assertions nommées. |
| (c) repli `unsupported()` local à `DesktopItemClient` | fermé pour la factorisation (`partialItemClient`, SHELL-08) ; **corrigé Q16** pour le message : `desktop.unsupported` traduit (il restait en français codé en dur). |
| (d) lien RGAA absent de `/sites`, `/embed`, `/collect` | **corrigé Q16** pour `/sites/:slug` et `/collect/:token` (`AccessibilityLink`) ; **rejeté** pour `/embed` : page rendue dans l'iframe d'un site tiers, dont la déclaration d'accessibilité couvre la page hôte ; un lien y naviguerait dans l'iframe. **Décision à valider par Tanguy.** |

## REV-475 — mineurs du couloir UX

| Sous-point | Verdict |
|---|---|
| `<Navigate>` sans `?query` | fermé en partie : `RedirectPreservingState` (`shell/src/shell/routes.tsx`) ; les redirections fixes (`/bookmarks`, `/reports`, `/tasks`) n'ont pas de requête utile à porter : **rejeté** pour elles. |
| `_type_filter` sans borne de longueur | rattaché : S14 (bornes sur les chaînes d'entrée). `type=,` sans résultat : **rejeté** (filtre vide = aucun type, comportement défendable). |
| ETL éteint sans indication dans la barre | **rejeté** : traité sur `/data` (mention de l'entrée d'origine). |
| Pas de test de rendu `/activity` ; `/records/.../items` à type unique ; coût O(configs) par suppression de carte ; downgrade 0251 en O(cartes × révisions), cascade `share_link` sans audit, bbox NULL | **rejeté** (non revérifié) : coût ou couverture de confort ; l'audit des cascades → Z03 si la chaîne de hachage l'exige. |
| Parité `INLINE_MAP_KEYS` shell↔cœur↔migration, ordre des couches inline, 403 et masquage `PropsPanel` | rattaché : T04 (tests de contrat cœur↔shell). |
| Bascule de mode du pipeline perd `state.title` ; mode visuel proposé sans `data.manage` | **retenu** (REV-597) : perte de saisie utilisateur (titre) et action proposée puis refusée. |
| `extra_payload` ordre de fusion ; en-tête de `3064243e` sans portée ; 4 mineurs de `install.sh` et 5 de T20 | **rejeté** : historique figé (commit) et mineurs non détaillés dans la source ; `install.sh` → O01. |
| Validation des props du dashboard dérivé (`indicator.field:""`, `chart.valueField:""`) | rattaché : S14 (schémas stricts). |

## REV-489 — mineurs du couloir BENCH

| Sous-point | Verdict |
|---|---|
| Certificats `-days 2` non régénérés si `$DIR` réutilisé | fermé : `openssl x509 -checkend 3600` avant réutilisation (`scripts/ci/real-services.sh`). |
| `CODEOWNERS` `* @tlenenao` (M8) | rattaché : D08 / REV-486 (actions propriétaire). |
| Workflow `real-services` sans nettoyage `if: always()`, harnais non joué ; `up_sql` non joué ; Oracle read-only non prouvé ; `ACCEPT_EULA` SQL Server | rattaché : R08 et P21 (premiers runs réels, services réels). Le nettoyage est sans objet sur un runner GitHub éphémère. |
| Rapport du banc (labels, vLLM), test du mode réel marqué postgis | rattaché : P19 (banc agentique ≥ 85 %). |
| Repli delete+rename non atomique de `write_ftp` | **rejeté** : FTP n'offre pas de renommage atomique écrasant ; le repli (serveurs qui refusent d'écraser) est commenté sur place dans `core/app/pipelines/ops/cloudfiles.py` ; le fichier `.part` protège déjà d'une troncature. |
| Descriptions d'op manquantes (13/139), 47 variables « non documentées », fraîcheur des références hors CI | rattaché : M08 (site de documentation, liens vérifiés). |
| `scripts/docs/build.sh` épingle 4 paquets `uvx` sans transitives | **rejeté** : outil de documentation, pas de livrable ; les versions de tête sont épinglées. |
| Avertissement à la lecture d'une config avec op retirée, tests MCP/cron/webhook (T1) ; validateur `s3://` (T2) ; `/search` non documenté (T4) ; `test_real_ogc` dépend de `test_real_blob` (T9) ; motif de secret par nom, JSON espacé (T15) | **rejeté** (non revérifié) : confort de test et de doc ; `/search` → X07. |

## REV-495 — mineurs du couloir STD

| Sous-point | Verdict |
|---|---|
| cql2-json, STAC 1.1, TMS supplémentaires, PMTiles, ETS WFS 2.0 | **rejeté** : frontières gelées par l'ADR 0032 ; PMTiles en export → E06. |
| Features dates nues | rattaché : REV-491. |
| Asset de téléchargement au niveau collection vecteur | **rejeté** : l'export est asynchrone, un asset STAC statique mentirait sur la disponibilité. |
| Rasters absents des recherches `intersects` | rattaché : I02 (Maps/Coverages sur rasters). |
| README des XSD vendus sans URL par fichier ; tests `datetime` raster `../2020` ; `main()` de `standards_validate` non testé ; `get_settings()` appelé par collection | **rejeté** (non revérifié) : confort ; `get_settings()` est sous `@cache` (`core/app/settings.py`). |

## REV-503 — mineurs du couloir DEPS

| Sous-point | Verdict |
|---|---|
| m6 `endswith` d'audience (`core/app/lineage/dependencies.py:544`) | **rejeté** : les suffixes possibles (`:tenant`, `:anonymous`, `:group:<uuid>`) ne sont jamais suffixes l'un de l'autre ; aucune collision constructible. |
| m7 regex d'URL hébergée non ancrée (`core/app/lineage/service.py:86`) | **rejeté** : choix documenté sur place ; une URL externe de même forme ne crée une arête que si l'id désigne un objet du tenant, et n'est jamais déclarée cassée. |
| m8 `layer` = id d'item (`iter_refs`) | **rejeté** : `layer` n'est lu que pour une source `service == "core"` hors `static`/`datasetId`. |
| m9 graphe : arêtes non remesurées au resize, `encodeURIComponent`, ids sans `useId` | **retenu** (REV-597) : défaut visible (arêtes décalées après redimensionnement). |
| Audit axe limité aux sections à `h2` ; nœuds collection non cliquables | **rejeté** : le shell n'a pas de page de détail de collection ; audit élargi → D01. |
| Parcours j13/j14 non rejoués sur stack OIDC réelle | rattaché : D02. |
| Nom de test périmé | fermé (revue finale m2). |

## REV-529 — mineurs du couloir H (contrats gelés)

| Sous-point | Verdict |
|---|---|
| `UPDATE` sans `WHERE` dans le test 409/422 de `test_routes` | **rejeté** : `core/tests/test_routes.py:771`, base de test jetable par test, l'`UPDATE` vise exprès toutes les révisions. |
| `additionalProperties: false` absent des schémas de kind ; `Tab.label` non `BStr`, `FormField.type` en `str` libre | rattaché : S14 (`extra=forbid`, bornes). |
| `WidgetPropsOf`/`Record` ne bloquent pas `tsc` ; `dataSource` sans `$expr`, `$ref` de `x-widgetProps` non résolus | rattaché : Q06. |
| `crossFilter` plat non représentable dans le corpus ; normalisation `module_origin` asymétrique (refus à tort seulement) ; court-circuit `setFilter` par instance | **rejeté** (non revérifié) : refus à tort uniquement, aucun contournement. |

## REV-565 — mineurs du couloir K

| Sous-point | Verdict |
|---|---|
| `featuresUrl` lit le cache de dataset sans le résoudre (cache froid → URL sans filtre ni collection) | **retenu** (REV-597) : `shell/src/api/domains/datasets.ts:319`, appelé de façon synchrone par `DataContext.tsx` et `ExplorerDrawer.tsx` ; demande une API asynchrone. Pas une frontière d'accès (P12). |
| Export MCP toujours asynchrone, plafond d'export sans limites géographiques | rattaché : P16 (téléchargement d'export MCP). |
| Tableau d'URL par fournisseur LLM ; flux du copilote non simulé dans j11 | rattaché : P18 et P17. |
| 109 op exposées par défaut non assertées | rattaché : P21. |
| E2E `app-builder.spec.ts` au palier `lg` ; pistes de bundle (Popover) ; budget `share-link-frame` fixe | rattaché : Q15 (budget de performance) et T01. |
| Mention du fournisseur du copilote sous `QueryClientProvider` ; kit de conformité hors navigation MkDocs ; alignement des clés réservées de filtre par regex sur le TS | rattaché : M08 (navigation de la documentation) et T04 ; le reste **rejeté** (confort). |

## Bilan

- Corrigés par Q16 : 5 (i18n `LazyWcHost`, i18n `DesktopItemClient`, lien RGAA sur `/sites` et
  `/collect`, groupe de concurrence `upgrade-test.yml`).
- Retenus dans **REV-597** : 6 (`widget.js` focus, `RESUME=1` digests, CHECK `disabled_source`,
  bascule de mode du pipeline, arêtes du graphe de dépendances, `featuresUrl` à froid).
- Tout le reste est fermé ou rejeté ci-dessus, ou rattaché à une tâche nommée du plan post-nuit :
  ces rattachés gardent leur REV d'origine partiellement fermée (État du backlog).
- Décision à valider : pas de lien RGAA dans `/embed`.
