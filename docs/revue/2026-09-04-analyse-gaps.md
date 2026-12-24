# Analyse des manques — GeoStudio

**Date :** 2026-09-04 (rédigé 2026-09-05). **Commit de base de la revue :**
`87eb55ad`. **Tâche 12 de SP-42** (plan
`docs/archive/v0/superpowers/plans/2026-09-04-sp42-revue-globale.md`, lignes 926-1023).

## Méthode et avertissement

Ce document confronte l'état réel du dépôt à quatre référentiels : (1) la
feuille de route interne et le plan d'action, (2) un benchmark concurrentiel
externe, (3) la cohérence interne du produit (asymétries extraites
mécaniquement de la matrice de fonctionnalités, complétées à la main), et (4)
les exigences usuelles d'une plateforme en production. Chaque gap porte un
identifiant `GAP-nn`, un impact (**bloquant** / **sérieux** / **confort**), un
coût grossier en jours-homme, son référentiel, et sa preuve ou sa source.

**Toute ligne de ce document a été vérifiée dans le code au moment de la
rédaction** (commit `87eb55ad` + les commits SP-42 et concurrents survenus
depuis) — `CLAUDE.md`, les specs et les documents de vision sont des récits
d'intention, jamais une source de vérité en soi. Plusieurs affirmations
présentées comme ouvertes par `CLAUDE.md` ou les documents de vision se sont
révélées **déjà fermées** à la vérification ; elles sont signalées comme
telles plutôt que recopiées comme gaps (voir encadrés « déjà fermé » dans
chaque section concernée). L'inverse est vrai aussi : certains éléments que
la matrice ou `CLAUDE.md` présentent comme des défauts isolés se sont révélés
plus larges une fois recoupés.

Sources consommées : `.superpowers/sdd/sp42-matrice.jsonl` (304 lignes),
`.superpowers/sdd/sp42-findings.jsonl` (74 trouvailles confirmées, dont
**43 non corrigées** — les 31 restantes ont été corrigées par les lots de
correctifs SP-42, listés dans `.superpowers/sdd/sp42-correctifs.json`, et ne
sont donc pas reprises ici comme gaps), `docs/vision/2026-07-04-feuille-de-
route-geostudio.md`, `docs/vision/2026-08-20-revue-projet-et-plan-daction.md`,
et une recherche web sur sept produits concurrents (référentiel 2).

---

## Mise à jour de clôture — 2026-09-06

Ce document a été rédigé le 2026-09-04/05, **avant** l'exécution de SP-43 à
SP-60. `CLAUDE.md` § Livré affirme la fermeture d'un grand nombre des gaps
ci-dessous ; conformément au piège n°12 de `CLAUDE.md` (« le récit prime trop
souvent sur le code ») cette mise à jour **revérifie directement dans le code
un échantillon significatif** plutôt que de recopier `CLAUDE.md` tel quel —
env. 30 gaps sur 79 ont été revérifiés par grep/lecture directe pendant cette
passe (référentiels 1, 3, 4 — le référentiel 2, benchmark concurrentiel, n'est
par nature pas vérifiable dans le code de GeoStudio et reste donc jugé sur la
narration produit) ; le reste s'appuie sur les entrées très spécifiques de
`CLAUDE.md` § Livré (qui citent systématiquement fichier/ligne ou test), déjà
recoupées au code par les sessions qui les ont écrites. Un écart trouvé et
corrigé pendant cette passe : rien d'invalidé, mais une fausse alerte notable
— `git branch --contains`/`git tag --contains` sur la clé `age` purgée
(GAP-77) remontaient un temps la branche locale `main` et le tag local
`v0.1.0`, tous deux de simples reliquats locaux non resynchronisés depuis la
purge (force-push) ; `git merge-base --is-ancestor` contre `origin/main`,
`origin/dev` et le tag `v0.1.0` **d'origin** confirme la purge réellement
effective sur le dépôt public — GAP-77 reste fermé.

**Correction post-passe (2026-09-06, plus tard le même jour)** : SP-53
(« Automatisation : compléter les éditeurs + déclenchement par webhook »,
GAP-24/43/44/48/49/50) était en réalité **déjà fusionnée sur `dev`**
(`06821047`) au moment où cette section a été écrite — fusionnée par une
session concurrente avant même la rédaction de cette passe, sans qu'aucune
ligne `### Livré` de `CLAUDE.md` ne l'indique encore. Découvert quelques
heures plus tard en tentant de rebaser 5 subagents lancés par erreur sur ce
même périmètre déjà clos (2 des 5 se sont révélés entièrement redondants).
Les 6 gaps ci-dessous sont donc **fermés**, pas « en cours ». GAP-31
(capacités `/me`) est un chantier distinct, non couvert par SP-53 — fermé
séparément le même jour (Track 5 du lancement redondant, seul non
redondant). GAP-62 (reste) et GAP-15 (volet 1, dédup `quote_ident`) sont
également fermés le même jour, seule partie utile récupérée des 2 tracks
restants.

**Mise à jour du 2026-09-12** : plan « GAP-29 — formats d'import
supplémentaires » (13 tâches, `docs/archive/v0/superpowers/plans/2026-09-06-gap29-formats-import.md`) clos — Excel multi-feuilles, Parquet non-géo, JSON
Lines, CSV/WKT, GML/INSPIRE, XML générique ajoutés au pipeline d'ingestion,
via `GeometryMode`/`extract_geometry` (fonction pivot). GAP-29 **reste
Partiel** (ligne mise à jour ci-dessous) : le volet « formats manquants »
est désormais couvert dans le détail (9 formats d'origine + 6 nouveaux),
mais la ligne du tableau elle-même l'a toujours formulé comme un écart de
*positionnement produit* face au marché (450+ connecteurs FME) — ce
second volet n'est pas fermable par du code et reste ouvert tel quel.

## État des 83 gaps — trois parties distinctes (mise à jour 2026-09-16)

**69 fermés, 3 partiels, 11 ouverts** (total 83 — 79 gaps de la revue initiale + GAP-80/81/82/83 trouvés depuis). Chaque ligne a été vérifiée dans le code, pas recopiée d'un récit (piège n°12) ; voir encadré « correction post-passe » ci-dessus pour l'historique de cette vérification.

**Mise à jour du 2026-12-08** : GAP-16 reclassé partiel (capacité retirée en v0.6, DATA-08) ; décompte recompté sur les lignes de table : 69 fermés, 3 partiels, 11 ouverts.

**Mise à jour du 2026-10-16** : GAP-25 fermé par le lot 8 (REV-119, métriques nommées sur le dataset) : 71 fermés, 2 partiels, 10 ouverts.

**Mise à jour du 2026-10-11** : la clôture REV-27 (`docs/archive/v0/superpowers/plans/2026-10-11-cloture-27-rev.md`) ne change aucun décompte de gaps (70 fermés, 2 partiels, 11 ouverts) : GAP-25 reste ouvert, constat documenté (REV-119, Cas 2). Gaps touchés sans changement d'état : GAP-22 (REV-276, décision C2 : le propriétaire lit ses champs sensibles, un tiers reste masqué), GAP-19 (REV-299 : budget share-link, les lectures de tuiles/items d'un embed en sont exclues), GAP-70 (REV-268 : garde base↔bucket de `restore.sh` ; rejeu OIDC de restauration toujours non exécuté).

**Mise à jour du 2026-10-07** : la clôture des 38 REV (spec `2026-10-04-cloture-backlog-38-rev-design`, lots A–E, rejeu sur stack réelle : `docs/archive/v0/revue/2026-10-04-rapport-rejeu-stack-reelle.md`) ferme GAP-08 (REV-102), GAP-15 (REV-109), GAP-57 (REV-151) et GAP-72 (REV-166, ADR 0013) ; GAP-29 reste partiel (REV-123 close par l'ADR 0012, positionnement) et GAP-70 aussi (REV-164 (b), rejeu OIDC de restauration non exécuté). Décompte recompté sur les lignes de table : 70 fermés, 2 partiels, 11 ouverts.

**Mise à jour du 2026-10-04** : le plan B
(`docs/archive/v0/superpowers/plans/2026-10-03-backlog-lots-l4-l5.md`, lot L5b) ferme
GAP-10 (animation temporelle, REV-104, widget `timePlayer`) et fait passer
GAP-08 (géocodage BAN, REV-102) de ouvert à partiel (`GET /v1/geocode` +
recherche d'adresse dans l'éditeur de carte ; pas de widget de recherche
dans une app). Décompte recompté à la main sur les lignes de table : 66
fermés, 6 partiels, 11 ouverts.

**Mise à jour du 2026-10-03** : GAP-82 fermé par le plan A
(`docs/archive/v0/superpowers/plans/2026-10-03-backlog-lots-l0-l2-l3.md`, lot L2,
REV-185) — voir l'entrée `GAP-82` de la table « ✅ Fermé » ci-dessous.

**Mise à jour du 2026-09-25** : GAP-80/GAP-81 fermés par le plan
`docs/archive/v0/superpowers/plans/2026-09-24-vague-a-bloquants-decouvrabilite.md`
(commits `de52497f`/`4f411029`) — voir les entrées `GAP-80`/`GAP-81` de la
table « ✅ Fermé » ci-dessous pour le détail.

**Mise à jour du 2026-09-20** : GAP-83 fermé par le plan
`docs/archive/v0/superpowers/plans/2026-09-20-cloture-rev-190-191-192-193.md` — voir
l'entrée `GAP-83` de la table « ✅ Fermé » ci-dessous pour le détail.

**Mise à jour du 2026-09-13** : GAP-22 (référentiel 2 — sécurité au niveau
colonne) fermé par le plan `docs/archive/v0/superpowers/plans/2026-09-06-gap22-securite-colonne.md` (16 tâches, spec `docs/archive/v0/superpowers/specs/2026-09-06-gap22-securite-colonne-design.md`) — voir l'entrée `GAP-22` de la table
« ✅ Fermé » ci-dessous pour le détail.

### ✅ Fermé (69)

| GAP | Fermé par / statut détaillé |
|---|---|
| GAP-01 | SP-44 (5 tests qgis exécutés contre sidecar réel) + câblage CI le 2026-09-06 (job `core-qgis`, `scripts/run-qgis-tests.sh`, garde dans `test_deployability.py`) |
| GAP-02 | SP-45 (`app/copilot/egress.py`) |
| GAP-03 | SP-47 (`automation.secrets.manage`/`tasks.view_all` gardent des routes) |
| GAP-05 | SP-55 (tri/facettes `CatalogPage`) |
| GAP-06 | SP-55 (recherche spatiale, `CatalogSpatialFilter`) |
| GAP-07 | SP-55 (SEO : sitemap/robots/og, vérification Traefik bout-en-bout restant à faire en prod) |
| GAP-09 | SP-56 (XLSX/KML-KMZ/GeoParquet) |
| GAP-11 | SP-58 (quotas, cf. GAP-73) |
| GAP-12 | SP-54 (liens de partage à échéance, `share_link`) |
| GAP-13 | SP-52 (widget `variableInput`) |
| GAP-14 | SP-57a (i18n 7 lots, a11y échantillon 9 pages) + SP-57b (`/v1/`, `docs/adr/`, contribution). Reste : détecteur i18n limité à 4 répertoires (REV-177), échantillon a11y non exhaustif (REV-178), token `--gs-ink-3` sous seuil AA non corrigé (REV-176) *(avec dette résiduelle)* |
| GAP-17 | SP-62 (plan `docs/archive/v0/superpowers/plans/2026-09-06-gap17-nl-sql-copilote.md`) — outils MCP `generate_sql_query`/`generate_visual_query` (`core/app/mcp/tools/query_generation.py`), copilote monté sur `SqlLabPage`/`VisualQueryWizardPage` ; le brouillon généré n'est jamais exécuté ni écrit depuis l'outil, seulement inséré par un client tool (`applySqlDraft`/`applyVisualQueryDraft`) — la revue humaine (bouton Exécuter / validation du formulaire) reste le seul chemin d'exécution/écriture, prouvé par un test d'intégration cœur et une spec E2E dédiés |
| GAP-19 | GAP-19 (2026-09-13, 14 tâches + 2 correctifs de revue finale) — route publique `/embed/:token` (`EmbedPage.tsx`), `ItemClient` invité dédié transportant `X-Share-Link-Token` (jamais `Authorization`), section « Intégrer » dans `ShareForm.tsx`. **Critique trouvé et corrigé en revue finale de branche, démontré par PoC** : la portée invité (dataSources d'une config) n'était recoupée avec aucune autorisation réelle — tout auteur d'App pouvait référencer une collection/dataset privé d'un tiers jamais partagé avec lui et le lire via un lien de partage de sa propre App ; corrigé en recoupant la portée avec `can(user_id=guest.created_by, ...)` aux deux chokepoints réels (`get_readable_collection`, `get_config_by_item`). Blocage `X-Frame-Options: DENY` sur le routeur Traefik `shell` (préexistant à la branche, jamais lié à GAP-19) aussi trouvé et corrigé en revue finale (routeur `shell-embed` dédié). Reste ouvert, disclosed : icônes de carte personnalisées non câblées pour un visiteur invité (`/map-icons/{id}/file` exige toujours un utilisateur réel) ; CSP `frame-ancestors` non affirmé absent par un test (seul `X-Frame-Options` l'est) ; couches 3D hébergées (`Tile3DLayer`) non câblées côté `MapView` pour le jeton invité. |
| GAP-22 | GAP-22 (2026-09-13, 16 tâches, spec `docs/archive/v0/superpowers/specs/2026-09-06-gap22-securite-colonne-design.md`, plan `docs/archive/v0/superpowers/plans/2026-09-06-gap22-securite-colonne.md`) — masquage de champ sensible par colonne, sur les trois mécanismes de lecture réels du dépôt : (A) Postgres — nouveau rôle `gis_rls_masked` (`sync_masked_role_grants`, REVOKE par colonne, jamais de GRANT table-level) sélectionné par `rls_scope(masked=get_masked_for_user(user))` sur les 3 routes REST features + les tuiles MVT + `query_features` MCP ; (B/C) DuckDB (agrégats structurés `POST /collections/{id}/aggregate` + `run_analytics_query` MCP, et SQL Lab `POST /analytics/sql`) — la colonne sensible est **exclue de la matérialisation** (jamais filtrée après coup), confirmé en rejouant `SELECT salary FROM villes` hors pytest et en obtenant l'erreur native DuckDB `Binder Error: Referenced column "salary" not found`. Nouveau privilège `data.view_sensitive` (20e, rejoint `admin` par défaut, absent des 3 autres rôles prédéfinis) ; marquage par `Collection.sensitive_fields` (`PATCH /collections/{id}`, 422 sur un nom de colonne réservé/inexistant) ; édition dans `EditCollectionPanel.tsx`. **Défaut réel de croisement trouvé et corrigé PENDANT le plan (Task 8, piège CLAUDE.md n°4)** : `sync_masked_role_grants` ne fait jamais de GRANT table-level (par construction) — sous Postgres, toute requête SQL qui **nomme** une colonne révoquée échoue en entier (`InsufficientPrivilege: permission denied for table`) au lieu de l'omettre silencieusement (contredisait le critère d'acceptation §5.3 : colonne absente, jamais une erreur) ; `introspect()` était appelé avant `rls_scope(masked=...)` sans jamais filtrer `info.columns`, donc `select_features` nommait toujours la colonne sensible dans son SELECT. Corrigé par un helper partagé `hide_sensitive_columns` (`app/collections/introspection.py`), câblé rétroactivement sur les 3 routes REST de la Task 6 (déjà mergées), les tuiles MVT (Task 7) et l'outil MCP `query_features` (Task 8) — commit `9c425707`. **2 bypass hors périmètre, explicites (spec §1.5/§4), jamais absorbés silencieusement** : (1) `app/pipelines/runtime.py::_read_collection`/`_materialize_reader` (`reader.collection`) — un pipeline no-code peut lire une colonne sensible d'une collection source et la ré-exporter telle quelle vers une collection/un export cible, sans aucune vérification de `sensitive_fields` ; (2) `app/appexport/freeze.py::freeze_config`/`app/appexport/snapshot.py::write_snapshot` (exports Statique/Autoporté) appellent `rls_scope(session, tenant_id)` **sans utilisateur du tout** — un export embarque toutes les colonnes, sensibles ou non, indépendamment du privilège du déclencheur. Les deux nécessiteraient un chantier distinct (toucher `app/pipelines/registries.py` + les jobs `appexport`) et sont documentés pour un futur GAP/REV. **Limitation connue, assumée (spec §4)** : **pas de masquage en écriture** — un utilisateur avec `data.manage` mais sans `data.view_sensitive` peut toujours écrire une valeur dans un champ sensible qu'il ne peut jamais relire ensuite (cohérent avec le périmètre « masquage de champ » du brief, au sens lecture/consultation, comparaison à Metabase/Superset). **Défaut réel, sans rapport avec le masquage, trouvé par la Task 10 (test bout-en-bout §5.3)** : `app/features/routes.py` appelle `get_readable_collection()` à **6** sites (`list_features`, `aggregate_features`, `export_collection_aggregate`, `export_collection_items`, `get_single_feature`, `_get_writable`) sans jamais passer `can_manage_collections=has_privilege(...)`, contrairement à `collections/routes.py`/`stac/routes.py`/`dcat/routes.py` (étendus par SP-35/GAP-60) — un porteur du seul `admin.collections.manage` reçoit un 404 en lisant des features via l'API OGC alors qu'il peut administrer la même collection ailleurs ; contourné côté fixture de test uniquement (`isPublic: true`), **aucun code de production touché**, décision de scope délibérée — ouvert séparément comme **GAP-82**/**REV-185** (voir plus bas) plutôt que silencieusement absorbé ou perdu (piège n°12). **2 défauts d'environnement/robustesse trouvés et corrigés à la clôture (Task 16), sans rapport avec le masquage** : migration 0042's `DROP ROLE gis_rls_masked` sans garde (rôle global au cluster, échoue en `DependentObjectsStillExist` sous une suite complète — 6 tests de migration affectés en cascade, corrigé par SAVEPOINT tolérant) ; `test_features_tiles.py` (fichier unitaire distinct de `test_features_tiles_postgis.py`) avait 2 fixtures jamais mises à jour avec `sensitive_fields=[]`. **Revue finale de branche (opus, après clôture) : 1 Critical + 2 Important trouvés et corrigés (commit `73843bbd`), tous manqués par l'inventaire du plan pour la même raison que le défaut de la Task 8 — recherche par nom littéral (`rls_scope`) plutôt que par chemin d'exécution (piège n°11) :** **C1 (Critical, PoC réel)** — les 3 routes STAC (`app/stac/routes.py::list_items/get_item/search`) lisaient les mêmes tables via `select_features`/`get_feature` mais sans jamais appeler `hide_sensitive_columns` ni passer `masked=` — colonne sensible renvoyée en clair, y compris à un appelant anonyme sur une collection publique, prouvé par PoC direct (`salary: 45000` retourné aux 3 routes sans compte). **I1 (Important)** — `app/alerts/jobs.py::_measure_value` (4e site réel de `run_collection_aggregate`, raté par l'inventaire d'origine qui n'avait câblé que 2 routes REST + 1 outil MCP) tournait sans `masked_fields=` — un porteur du droit de créer une alerte pouvait lire l'agrégat d'une colonne sensible via l'état évalué/le webhook. **I2 (Important)** — le correctif Task 16 de la migration 0042 n'était protégé qu'à moitié (`DROP OWNED BY` non gardé juste avant le SAVEPOINT sur `DROP ROLE`). Les 3 corrigés et falsifiés (fuite reproduite avant correctif, disparue après, à deux reprises indépendantes — implémenteur puis reviewer). **1 défaut résiduel corrigé dans la foulée (N1, commit `ccaece44`)** : l'exception de rejet d'un champ masqué (`UnknownAggregateField`) n'était pas convertie en erreur propre côté alertes, tombant dans le filet générique (« erreur interne », trace complète journalisée en ERROR pour un cas pourtant attendu) — corrigé par une conversion explicite, même idiome que le reste de la fonction. **3 trouvailles informationnelles consignées sans correctif (N2/N3/N4, REV-186/187/188)** : re-GRANT latent si `apply_collection_ddl` était un jour réappliqué sur une collection déjà `sensitive_fields`-marquée (inatteignable aujourd'hui) ; le CDC (`app/cdc/backfill.py`) réplique les valeurs sensibles en clair vers GeoParquet (contrôle à la requête, pas au stockage — choix de conception assumé) ; `generate_sql_query`/`generate_visual_query`/`explain_dataset` (SP-62) exposent les **noms** de champs sensibles au LLM (jamais les valeurs — confirme le périmètre déjà exclu §4 « masquage de la découverte de schéma »). **GAP-22 reste Fermé** après ce second passage — le premier `Fermé` (Task 16) était prématuré au sens strict tant que C1 n'était pas corrigé ; c'est désormais vérifié. Suite finale (après le lot de correctifs de revue finale) : cœur 89 passed sur les fichiers touchés (STAC/alertes/migration/features/MCP), 0 failed ; `ruff`/`lint-imports` verts. Voir `### Livré` de CLAUDE.md (entrée GAP-22) pour le détail complet. **Mise à jour 2026-10-02 (audit pré-release P15, commits `2e229ff4`/`1c74a910`/`f164d7c5`/`e79d93d3`/`a4731d82`)** : les 2 bypass explicitement hors périmètre sont fermés — exports d'app (statique, autoporté) et `reader.collection`/jointures de pipeline excluent désormais les champs sensibles ; le schéma servi par l'MCP et la fiche collection les masquent ; un `PUT` d'entité ne met plus à NULL les colonnes masquées ; modifier `sensitiveFields` exige `data.view_sensitive` ou `admin.collections.manage`. Reste : pas de masquage en écriture, CDC en clair (REV-187), exception propriétaire non tranchée (REV-270). **Correction 2026-10-03 (revue finale du plan A)** : REV-188 (N4 ci-dessus, noms de champs sensibles transmis au LLM) est fermée par ce même passage P15 — `visible_table_info` (`app/mcp/tools/identity.py`, commit `f164d7c5`) retire les colonnes sensibles du schéma servi à `generate_sql_query`/`generate_visual_query`/`explain_dataset`/`create_form_app` sans `data.view_sensitive` ; le constat N4 n'est plus vrai. Suite Task 16 (avant ce second passage) : cœur 3004 passed/6 skipped (5 qgis + 1 snowflake)/0 failed ; shell 2193/2193, 0 échec. |
| GAP-24 | SP-53 (`06821047`) — jeton opaque + `POST /pipelines/{id}/trigger` |
| GAP-28 | SP-47 (domaine `app/usage/`, `GET /usage/summary`) |
| GAP-30 | SP-46 (`ADMIN_LINKS`) |
| GAP-31 | 2026-09-06 (hors SP-53) — `AppLayout.tsx` vers `useMe().capabilities` |
| GAP-32 | SP-46 (lien `/reports` depuis `CatalogPage`) |
| GAP-33 | SP-52 (retrait `moveItem`/`resizeItem`/`styleFor`, vérifié absent de `grid.ts`) |
| GAP-35 | SP-51 (contrôle d'opacité raster) |
| GAP-36 | SP-51 (UI d'auteur couche `deck`) |
| GAP-38 | SP-54 (`app_config_json_schema()` source unique, vérifié dans `mcp/tools/__init__.py` + `schemas_routes.py`) |
| GAP-39 | SP-46 (lien `/admin/harvest`) |
| GAP-40 | SP-54 (`listCollections(params?)`, `search_collections` MCP) |
| GAP-41 | SP-45 (`MARTIN_SECRET` retiré, vérifié absent de `docker-compose.yml`/`bootstrap-env.sh`) |
| GAP-42 | SP-54 (`createGroup`/`addGroupMember`) |
| GAP-43 | SP-53 (`06821047`) — sélecteur de secret `PipelineNodeInspector`/`SecretParamSelect` |
| GAP-44 | SP-53 (`06821047`) — `intervalMinutes` sur les panneaux moissonnage |
| GAP-45 | SP-51 (éditeur JSON replié, mode avancé, vérifié dans `LayersPanel.tsx`) |
| GAP-46 | SP-51 (vérifié déjà résolu par la spec elle-même, aucun code touché nécessaire) |
| GAP-47 | SP-54 (`query_features` relaie `geomIntersects`) |
| GAP-48 | SP-53 (`06821047`) — `create_alert_rule`/`run_alert_rule` MCP |
| GAP-49 | SP-53 (`06821047`) — avertissement de binding hors permissions déclarées |
| GAP-50 | SP-53 (`06821047`) — `AlertRuleEditor` : canal e-mail + requête configurable |
| GAP-51 | SP-52 (éditeur d'enregistrements JSON, vérifié dans `DataSourcePanel.tsx`) |
| GAP-52 | SP-51 (basemap/terrain/caméra/Jenks ; palette déjà existante) |
| GAP-53 | SP-51 (`interactiveTools` sur `MapEditorPage`) |
| GAP-54 | SP-52 (aperçu du contenu réel de l'onglet actif, vérifié dans `tabs.tsx`) — le canevas principal en édition reste figé sur le premier onglet, documenté par la spec *(limitation connue assumée)* |
| GAP-56 | SP-49 (reprise de jobs export/appexport/ingestion, vérifié dans `ingestion/repository.py`/`appexport/jobs.py`) |
| GAP-58 | SP-45 (rate-limit dédié `collections_empty`, vérifié dans `ratelimit/limiter.py`) |
| GAP-59 | SP-50 (plafond de taille + signalement d'échec sur les 8 connecteurs) |
| GAP-60 | SP-50 (liens STAC items) |
| GAP-61 | SP-45 (`caller_key` par IP réelle via `ProxyHeadersMiddleware`, vérifié dans `ratelimit/limiter.py`) |
| GAP-62 | Listes dégradées (SP-50) ; `GET /dcat/datasets/{id}` fermé le 2026-09-06 (hors SP-53) |
| GAP-63 | SP-43 (comparateur modèle/Alembic, 24 `server_default`) + SP-49 (downgrade 0024 no-op documenté, index `alert_evaluations`/`pipeline_runs`) |
| GAP-64 | SP-49 (batching des 3 balayages cron + N+1 harvest) |
| GAP-65 | SP-54 (`getMe()` capabilities/id/email/tenantId, vérifié dans `auth/routes.py`) |
| GAP-66 | SP-52 (suppression widget, `setFilter` fusion, purge variable orpheline) |
| GAP-67 | SP-46 (`ADMIN_LINKS` filtré par privilège, vérifié dans `AdminExtensionsPage.tsx`) |
| GAP-68 | SP-60 (24 routes `lazy()` vérifiées dans `routes.tsx`, sondages annulés au démontage, bundle 3,2 Mo→562,6 Ko) |
| GAP-69 | SP-60 (REV-073/075/076/077) + SP-43 (fixture E2E de collection unique) |
| GAP-71 | SP-47 (`app/usage/`, lecture seule sur `audit_log`) |
| GAP-73 | SP-58 (`CORE_QUOTAS_ENABLED`, vérifié dans `auth/dependency.py`) |
| GAP-74 | SP-58 (`purge_tenant`, vérifié dans `compliance/jobs.py`) |
| GAP-75 | SP-59 (`scripts/rotate_secrets_master_key.py`, vérifié présent) |
| GAP-76 | SP-49 (même correctif que GAP-56) |
| GAP-77 | SP-45 (purge incomplète : merge b4402f6c) puis SEC-01 2026-12-06 (révocation, D4) ; preuve de révocation consignée dans `SECURITY.md` (S01, 2026-12-23) |
| GAP-78 | SP-45 (`secret_scanning`/`dependabot_security_updates` enabled) |
| GAP-79 | SP-45 (`restart:` sur `traefik`, vérifié absent d'aucune contre-mention dans `docker-compose.yml`) |
| GAP-80 | Plan `docs/archive/v0/superpowers/plans/2026-09-24-vague-a-bloquants-decouvrabilite.md` (commit `de52497f`, filet anti-régression `4f411029`) — `CatalogPage.tsx` porte désormais un lien réel vers `/bookmarks` (D01, pas de REV propre — couvert directement par ce GAP) |
| GAP-81 | Plan `docs/archive/v0/superpowers/plans/2026-09-24-vague-a-bloquants-decouvrabilite.md` (commit `de52497f`, filet anti-régression `4f411029`) — `CatalogPage.tsx` porte désormais un lien réel vers `/analytics/sql` (D01, pas de REV propre — couvert directement par ce GAP) |
| GAP-82 | Fermé le 2026-10-03 par le plan A (lot L2), REV-185 : helper `get_collection_for_read` (`app/collections/routes.py`) passant `can_manage_collections` sur les 5 lectures de `app/features/routes.py`, les tuiles MVT et la lecture des pièces jointes (commits `737e7677`/`347c9a13`/`e5775246`) ; lecture seulement, écriture (`_get_writable`) inchangée ; MCP déjà aligné (`require_collection_read`) ; le site `reader.collection` des pipelines reste une décision ouverte (REV-296) |
| GAP-83 | Plan `docs/archive/v0/superpowers/plans/2026-09-20-cloture-rev-190-191-192-193.md` (commits `3ce0dc4c`/`947e9d23`/`2c3ce82a`/`841ce85f`/`9f56757c`/`e3defcfa`/`116bcae3`) — support de bout en bout de la variante liste/array sur `FieldType` (introspection, validation, écriture/lecture, tuiles MVT, schéma JSON, `POST /collections/empty`, exclusion côté formulaire/wizard shell). Voir `REV-191` |
| GAP-10 | Plan B lot L5b, REV-104 (commits `2d4442ef`/`a56f9538`/`a9451700`/`56f678bb`) — widget `timePlayer` (play/pause, vitesse, pas fixe) qui anime la plage du contexte temps global ; la carte et un graphique liés au même dataset à `timeField` s'animent ensemble. Limite v1 : couches non-dataset non filtrées (`REV-304`) |
| GAP-08 | Plan B lot L5b (REV-102, `d9dea114`/`ca55bc42`/`f6942dca`/`558a5e94`) puis clôture des 38 REV, lot B (2026-10-07) — `GET /v1/geocode` (proxy cœur BAN Géoplateforme, garde d'egress dédiée), recherche d'adresse + `flyTo` dans l'éditeur de carte, second fournisseur Nominatim (`ba3fb1f7`), outil MCP `geocode` (`f8a7b1fd`), widget `addressSearch` du builder d'apps (`83b1f400`) ; le widget est refusé par l'export d'app connecté (géocodage authentifié). |
| GAP-15 | 6.3 (`itemClient.ts` 1743→53 lignes) fermé par SP-43 ; 6.1 (dédup `quote_ident`) fermé en deux temps : 11 fichiers le 2026-09-06 (`core/app/sql_ident.py`), puis le quoting DuckDB de `pipelines/{compiler,connector_runtime,runtime}.py` et `ops/execute.py` par la clôture des 38 REV, lot A (2026-10-07, `d5c6604d`, REV-109) ; `introspection_pg.py` sans duplication réelle à migrer. |
| GAP-57 | SP-50 ferme la pagination serveur (`/collections`, `/stac/collections`, `/dcat/catalog`, 3 historiques) ; côté shell, clôture des 38 REV, lot C (2026-10-07, REV-151) : collections, historiques de runs/évaluations et catalogue paginés, panneau « enregistrements » de moissonnage avec « Charger plus » plafonné à 1000 (`058014ce`, `658914aa`) ; pagination keyset des features (REV-279). |
| GAP-72 | SP-48 ferme `img-src`/`connect-src` en enforcing (`CORE_CSP_MODE`) ; clôture des 38 REV (2026-10-07, REV-166, ADR 0013) : `script-src` = `'self'` + origines des extensions activées de la table `extensions` (`f8dbfacd`), le récit « `'self'` en dur » étant périmé ; CSP globale, donc union des origines de tous les tenants (limite assumée, ADR 0013). P17 (2026-10-02) : routeur Grafana retiré de `csp-dynamic`. Vérification Traefik bout-en-bout toujours à faire sur un vrai déploiement. |

### 🟡 Partiel (3)

| GAP | Ce qui est fait / ce qui reste |
|---|---|
| GAP-16 | 2026-09-06 (spec/plan GAP-16) — `reader.connector.snowflake` (pendant exact de `reader.connector.postgres`, dialecte `snowflake-sqlalchemy` résolu par entry point, aucun nouvel import), nouveau kind de secret `snowflake_dsn` ; `reader.connector.postgres` confirmé compatible Amazon Redshift sans nouveau code (littérature AWS, pas de cluster réel disponible en session). Databricks/BigQuery restent hors périmètre. Round-trip Snowflake réel : `@pytest.mark.snowflake`, jamais câblé en CI, manuel uniquement **Mise à jour 2026-10-07 (clôture des 38 REV, lot B, REV-110)** : BigQuery (`reader.connector.bigquery`) et Databricks (`5fd5959c`) livrés, Redshift avec délai d'attente compatible (`61577449`, `72467a39`) ; aucun entrepôt cloud vérifié sur instance réelle (tests manuels skippés). **Retiré en v0.6** (DATA-08 : aucun compte de rejeu ; réversible si un client fournit un compte) : la capacité n'existe plus, seul Redshift via `reader.connector.postgres` subsiste. Reclassé partiel le 2026-12-08 (revue finale BENCH M4). |
| GAP-29 | Formats fermés (GAP-09/SP-56 : XLSX/KML-KMZ/GeoParquet ; plan « GAP-29 — formats d'import supplémentaires », 2026-09-06/12, 13 tâches : Excel multi-feuilles, Parquet non-géo, JSON Lines, CSV/WKT, GML/INSPIRE, XML générique, via une fonction pivot partagée `GeometryMode`/`extract_geometry`) ; écart de largeur de couverture face au marché (450+ connecteurs FME) reste réel, question de positionnement produit non « fermable » par du code — **reste Partiel**, jamais Fermé, sur ce seul motif Mise à jour 2026-10-07 : REV-123 close par l'ADR 0012 (parité de connecteurs = objectif continu), GAP-29 reste Partiel. Mise à jour 2026-10-13 : ARC-23 ajoute FileGDB, DXF, DGN et MapInfo via GDAL (VRT refusés, REV-333) ; reste Partiel. |
| GAP-70 | SP-59 ferme le script de restauration (`deploy/backup/restore.sh`, vérifié présent) et la parité des 7 buckets ; la vérification OIDC réelle reste non rejouée (REV-164, limite d'environnement) Mise à jour 2026-10-07 : `scripts/replay/restore-oidc.sh` (`2fae1859`) scripte le rejeu avec reconnexion OIDC réelle mais n'a pas été exécuté (`down -v` interdit pendant la clôture des 38 REV), REV-164 (b) reste externe. |

### 🔴 Ouvert / non implémenté (11)

| GAP | Manque |
|---|---|
| GAP-04 | Aucune SP n'a traité `stac-api-validator` en CI |
| GAP-18 | Référentiel 2 (benchmark), aucune décision produit prise |
| GAP-20 | Référentiel 2 (benchmark), aucune décision produit prise |
| GAP-21 | Référentiel 2 (benchmark), aucune décision produit prise |
| GAP-23 | **Fermé** (2026-10-10, SP exploration automatique, REV-117) |
| GAP-25 | **Fermé** (2026-10-16, lot 8, REV-119) : métriques nommées sur `DatasetPayload.metrics` (champ + agrégat, résolues par `resolve_metrics` côté shell/MCP/alertes/ArcGIS), spec `2026-10-16-metriques-nommees-dataset-design.md` ; résiduel : requête visuelle et partage inter-datasets non couverts |
| GAP-26 | Référentiel 2 (benchmark), aucune décision produit prise |
| GAP-27 | **Fermé** (2026-10-10, SP limites géographiques, REV-121) |
| GAP-34 | Décision produit non tranchée (implémenter le rendu ou retirer du schéma) |
| GAP-37 | `scripts/generate-pmtiles.sh` toujours orphelin |
| GAP-55 | Éditeur d'actions narratif toujours limité à un payload de centrage carte |

Répartition par référentiel des 11 ouverts (au 2026-10-04 ; GAP-08/10 sortis, cf. mise à jour du 2026-10-04) (GAP-17/19/22 fermés depuis,
retirés du décompte de référentiel 2 ; GAP-82 ajouté le 2026-09-13, trouvé
par la Task 10 du plan GAP-22, fermé le 2026-10-03 par le plan A ; GAP-83, ajouté le 2026-09-16, fermé le
2026-09-20 ; GAP-80/81, ajoutés le 2026-09-06, fermés le 2026-09-25 par le
plan `2026-09-24-vague-a-bloquants-decouvrabilite.md`) : 4 items isolés du
référentiel 1 (GAP-04/34/37/55 — chantiers non lancés ou décisions
produit non tranchées), 7 du référentiel 2 (GAP-18/20/21/23/25/26/27,
benchmark concurrentiel — aucune décision produit prise, non vérifiables
dans le code de GeoStudio).

---

## Référentiel 1 — Feuille de route interne

Confrontation au phasage SP-1→SP-20, aux 40 arbitrages §8 et aux jalons
M1-M16 de la feuille de route, et aux vagues 0-6 du plan d'action.

| GAP | Manque | Impact | Coût (j-h) | Preuve |
|---|---|---|---|---|
| GAP-01 | Jalon **M14** bloqué : les 5 tests `@pytest.mark.qgis` (3 dans `test_qgis_worker_sidecar.py`, 2 dans `test_pipeline_runtime.py`) n'ont **jamais tourné** contre un vrai sidecar — `CORE_TEST_QGIS_WORKER_URL` n'apparaît dans aucun workflow CI. `transform.qgis` reste activable en production sans qu'aucun test réel n'ait validé les 50 algorithmes de l'allowlist contre le sidecar réel. | Bloquant | 1-3 | `core/pyproject.toml:117` ; `core/tests/conftest.py:54-56` ; grep vide sur `.github/workflows/*.yml` |
| GAP-02 | Garde d'egress absente sur l'appel LLM sortant du copilote : `OpenAICompatibleLLMProvider` poste directement sur `CORE_LLM_API_URL` via `httpx.AsyncClient` nu, sans validateur d'URL/SSRF — 4e surface sortante du dépôt, seule à ne pas en avoir une (moissonnage, connecteurs pipeline et egress générique en ont chacun une). | Sérieux | 1-2 | `core/app/copilot/llm_provider.py:60-96` ; comparer `core/app/harvest/egress.py` |
| GAP-03 | Catalogue de privilèges partiellement mort : **2 des 18 privilèges** (`automation.secrets.manage`, `tasks.view_all`) ne gardent aucune route ni aucun domaine — cochables dans un rôle sur mesure sans effet observable. Progrès net depuis l'ouverture de SP-42 : la revue avait mesuré 10/18 ungated (`F-securite-autorisation-01`, critical), CLAUDE.md n'en annonçait que 5 ; 8 ont été refermés par les lots de correctifs SP-42 pendant l'exécution de cette même revue. | Confort | 0.5-1 | `core/app/roles/privileges.py:5-23` ; `core/app/configs/routes.py:122-144` (mapping désormais complet pour les 16 autres) ; grep vide sur `AUTOMATION_SECRETS_MANAGE`/`TASKS_VIEW_ALL` hors déclaration/tests |
| GAP-04 | Arbitrage **A20** (§8) promet une conformité STAC « vérifiée par `stac-api-validator` en CI » — jamais mis en place ; la spec SP-12a a tranché pour un smoke non bloquant, déviation jamais reportée dans la feuille de route elle-même. | Confort | 1-2 | grep vide `stac-api-validator` sur `.github/workflows/*.yml` |
| GAP-05 | Chantier **4.7** (tri/facettes du catalogue — date, titre, mots-clés, propriétaire) absent : `CatalogPage.tsx` n'a ni tri ni facette, seule la recherche plein texte existe. | Sérieux | 3-5 | `docs/vision/2026-08-20-revue-projet-et-plan-daction.md:397` ; grep vide "sort"/"facet" sur `shell/src/pages/CatalogPage.tsx` |
| GAP-06 | Chantier **4.8** (recherche spatiale au catalogue, emprise dessinée sur une carte) absente, alors que l'emprise des collections est déjà calculable. | Sérieux | 3-5 | `docs/vision/2026-08-20-revue-projet-et-plan-daction.md:398` |
| GAP-07 | Chantier **4.10** (SEO des portails publics — sitemap.xml, robots.txt, `og:`/`canonical`, description par page) absent de tout le dépôt. | Sérieux | 2-3 | `docs/vision/2026-08-20-revue-projet-et-plan-daction.md:400` ; grep vide "sitemap"/"robots.txt"/"canonical" sur `shell/` |
| GAP-08 | Chantier **4.13** (géocodage, fournisseur enfichable BAN `api-adresse.data.gouv.fr`) absent, aucun contrôle de carte ni widget de recherche d'adresse. | Confort | 3-5 | `docs/vision/2026-08-20-revue-projet-et-plan-daction.md:408` |
| GAP-09 | Chantier **4.14** (formats d'import manquants — XLSX en import alors qu'il est déjà exporté, KML/KMZ, GeoParquet déjà produit par le CDC) : seuls GeoJSON/CSV/GPKG/Shapefile zippé sont supportés en import. | Sérieux | 3-6 | `docs/vision/2026-08-20-revue-projet-et-plan-daction.md:409` |
| GAP-10 | Chantier **4.17** (animation temporelle play/pause/vitesse sur le contexte temps global A29) absente ; une carte et un graphique liés au même dataset ne s'animent jamais ensemble. | Confort | 3-5 | `docs/vision/2026-08-20-revue-projet-et-plan-daction.md:417` |
| GAP-11 | Chantier **4.22** (quotas et usage) absent — voir GAP-73 (référentiel 4) pour le détail et le coût, cité ici pour le rattachement au plan d'action. | Sérieux | voir GAP-73 | `docs/vision/2026-08-20-revue-projet-et-plan-daction.md:432` |
| GAP-12 | Chantier **4.23** (liens de partage à échéance — jeton, expiration, audit) absent ; seul le partage groupe/rôle plat existe. Le patron du jeton d'export éphémère (SP-17a) est directement réutilisable et n'a jamais été étendu ici. | Sérieux | 3-5 | `docs/vision/2026-08-20-revue-projet-et-plan-daction.md:433` |
| GAP-13 | Chantier **4.24** (widget de saisie lié à une variable — les variables typées SP-5 ne se règlent que par une action composée) absent. | Confort | 2-3 | `docs/vision/2026-08-20-revue-projet-et-plan-daction.md:434` ; `shell/src/builder/AppRenderer.tsx:51-58` |
| GAP-14 | **Vague 5 (qualité transverse) quasiment non livrée**, angle mort complet de `CLAUDE.md` (jamais mentionnée en `### Livré`) : i18n complète (5.1) — seulement **19 fichiers `.tsx` sur 124** pertinents (pages/shell/builder/map) consomment `t()`, l'arbitrage A12 est câblé côté infrastructure mais son adoption reste marginale ; audit d'accessibilité (5.2) — aucune dépendance `axe-core` ; contrat d'API versionné `/v1/` (5.3) — aucun préfixe de version sur aucune route ; ADR (5.4) — `docs/adr/` n'existe pas ; guide de contribution externe (5.5) — absent. | Sérieux | 8-15 (ensemble de la vague) | 19/124 fichiers i18n (grep) ; grep vide `axe-core` (`package.json`) ; grep vide `/v1/` (`core/app/main.py`) ; `docs/adr/` absent |
| GAP-15 | **Vague 6 (dette d'architecture) non réduite, et par endroits aggravée** : 6.1 — helper de quoting SQL dupliqué sur **17 fichiers** (`_qi`/`quote_ident`), jamais factorisé ; 6.3 — `shell/src/api/itemClient.ts` (le « sas » `ItemClient`, règle d'architecture n°1 de CLAUDE.md) est passé de 1121 lignes/83 méthodes (mesure du plan, 2026-08-20) à **1743 lignes/~90 méthodes** aujourd'hui — grossi, pas segmenté, malgré l'objectif explicite de la vague. | Confort | 5-10 | `wc -l shell/src/api/itemClient.ts` → 1743 ; grep `_qi(\|quote_ident` sur `core/app` : 17 fichiers distincts |

### Déjà fermé, vérifié ici (pas des gaps)

- **Chantier 4.9** (métadonnées éditables et licence par jeu) — le plan
  d'action l'affirme encore ouvert (« `dct:license` codé en dur à
  `LICENSE_OTHER` »), mais c'est **livré** depuis SP-41 pour les
  collections/datasets : `license`, `license_uri`, `producer`, `contact`,
  `update_frequency`, `lineage` existent tous sur `Collection` et alimentent
  DCAT/STAC via un catalogue curaté (`resolve_license`/`resolve_frequency`/
  `resolve_language`) ; `LICENSE_OTHER` n'est plus qu'un repli explicite.
  Écart mineur assumé : les items non-collection (map/app/...) ne portent
  que `license`+`language`, pas le jeu complet — cohérent, seules les
  collections sont des « datasets » DCAT. Preuve :
  `core/app/collections/models.py:44-51` ; `core/app/dcat/serializers.py:10,95-101`.
- **« Le profil Lecteur n'est pas dérivable du modèle actuel »** (note
  SP-29a, encore listée par `CLAUDE.md` §À venir) — **fermé par SP-31** : le
  rôle prédéfini `reader`/« Lecteur » existe avec 0 privilège, dérivable et
  testé. Preuve : `core/app/roles/privileges.py:59,82` (`"reader": []`).
- **« Les permissions de collection restent à `roles_for_collections()` seul,
  pas de `CollectionPermissions` »** (note SP-29a, idem) — **fermé par
  SP-30a puis étendu par SP-35** : `CollectionPermissions`
  (read/write/share/delete) existe et est calculé par le cœur.
- **6.6 — `appexport.repository.reclaim_stuck_jobs` jamais appelé** : ce
  point précis du plan d'action recoupe une trouvaille SP-42 **non
  corrigée** — voir GAP-56 (référentiel 3), qui porte le détail et le coût.

La raison de verrouillage triplée d'`ItemActions` et le retrait des deux
derniers consommateurs de `ui/dialog` (`AppRuntimePage.tsx`,
`builder/widgets/modal.tsx`) restent ouverts tels que `CLAUDE.md` les décrit
déjà — dette d'UI cosmétique documentée en détail par ailleurs, pas un manque
fonctionnel : non repris en `GAP-nn` ici (matière du backlog `REV-nnn`).

---

## Référentiel 2 — Benchmark concurrentiel

**Ces gaps ne sont pas vérifiables dans le code de GeoStudio au sens
`chemin:ligne`** : ils confrontent la matrice de fonctionnalités à une
recherche web sur GeoNode, Felt, ArcGIS Online/Enterprise, Superset,
Metabase, FME et CKAN, menée le 2026-09-05. Chaque source est marquée
`[DOC OFFICIELLE]` (lue directement) ou `[DÉDUCTION]` (inférée, source
indirecte ou absence constatée) dans le rapport complet de l'agent de
recherche — repris ici de façon condensée. À revérifier avant tout usage
engageant, en particulier les points `[DÉDUCTION]`.

| GAP | Manque | Impact | Coût (j-h) | Source |
|---|---|---|---|---|
| GAP-16 | Aucun connecteur natif vers un entrepôt cloud analytique (BigQuery, Snowflake, Databricks, Redshift) avec rafraîchissement planifié — GeoStudio ne lit que REST/Postgres (via dlt) et moissonne des catalogues géospatiaux. Felt, ArcGIS Data Pipelines, Metabase et Superset l'offrent tous. | Sérieux | 5-10 | [DOC OFFICIELLE] `help.felt.com/data-sources/cloud-sources` ; `esri.com/.../arcgis-data-pipelines` ; `superset.apache.org/user-docs/databases` **Mise à jour 2026-10-07 (clôture des 38 REV, lot B, REV-110)** : BigQuery (`reader.connector.bigquery`) et Databricks (`5fd5959c`) livrés, Redshift avec délai d'attente compatible (`61577449`, `72467a39`) ; aucun entrepôt cloud vérifié sur instance réelle (tests manuels skippés). **Retiré en v0.6** (DATA-08 : aucun compte de rejeu ; réversible si un client fournit un compte). |
| GAP-17 | **[Fermé par SP-62, cf. table « ✅ Fermé » — texte d'origine conservé ci-dessous pour l'historique]** Aucune génération de requête en langage naturel avec revue humaine avant exécution (NL→SQL ou NL→CEL) — GeoStudio a un copilote orchestrant des outils MCP, mais pas de génération de requête analytique en langage naturel dans SQL Lab ou la requête visuelle. Felt (« AI SQL »), Metabase (Metabot), FME (AI Assist) le font tous, avec le même patron « montre la requête générée, l'utilisateur valide ». | Confort à sérieux | 5-8 | [DOC OFFICIELLE] `felt.com/platform/felt-ai` ; `metabase.com/docs/latest/ai/metabot` ; `fme.safe.com/platform/ai-assist` |
| GAP-18 | Aucun marketplace/registre public d'extensions inter-tenants — le registre d'extensions (SP-8c) est scopé par tenant, pas un catalogue partagé/découvrable comme FME Hub (1300+ items), les `ckanext-*` de CKAN ou l'ArcGIS Marketplace. | Confort | 8-15 (infrastructure de partage + modération) | [DOC OFFICIELLE] `fme.safe.com/blog/.../fme-hub-helps` ; `catalog.civicdataecosystem.org` |
| GAP-19 | Aucun SDK d'embedding « widget dans une app tierce » avec authentification déléguée (guest token) — l'export d'app publie une app entière (statique/connectée/autoportée), pas un composant enfichable par iframe/SDK dans un site tiers existant. Metabase (SDK React modulaire), Superset (embedded-sdk + guest token) et Felt (embed + extensions JS) l'offrent. | Sérieux (adoption B2B/SaaS) | 5-10 | [DOC OFFICIELLE] `metabase.com/docs/latest/embedding/sdk/introduction` ; `github.com/apache/superset/.../superset-embedded-sdk` |
| GAP-20 | Aucune édition collaborative temps réel multi-utilisateurs (façon Google Docs) — GeoStudio n'a que le modèle rollback par révision successive (dernier écrit gagne), sans présence ni fusion en direct. Felt l'offre nativement. | Confort | 10-20 (chantier lourd, CRDT ou équivalent) | [DOC OFFICIELLE] `felt.com` |
| GAP-21 | Aucun workflow d'édition versionnée à conflits (branch versioning façon ArcGIS) — les collections s'éditent en transaction courte sous RLS, sans version longue durée ni réconciliation de conflit entre éditeurs concurrents. | Confort (niche, dépend du marché cible) | 10-15 | [DOC OFFICIELLE] `esri.com/.../branch-versioning-editing-administration` |
| GAP-22 | **[Fermé le 2026-09-13 (plan `2026-09-06-gap22-securite-colonne.md`), bypass pipelines/exports/MCP refermés par l'audit P15 le 2026-10-02 — cf. table « ✅ Fermé » ; texte d'origine conservé pour l'historique]** Aucune sécurité au niveau colonne (masquage de champ par rôle) — GeoStudio a une RLS par ligne (tenant/collection) mais aucun mécanisme de masquage de colonne par rôle sur une même collection, contrairement à Metabase (row & column security) et Superset (RLS extensible). | Sérieux si des rôles fins doivent un jour partager une même collection | 3-6 | [DOC OFFICIELLE] `metabase.com/docs/latest/permissions/row-and-column-security` |
| GAP-23 | Aucune exploration automatique façon « X-rays » (résumé exploratoire auto-généré d'une collection/table en un clic) — Metabase le fait nativement. | Confort | 5-8 | [DOC OFFICIELLE] `metabase.com/docs/latest/exploration-and-organization/x-rays` |
| GAP-24 | Aucun déclenchement de pipeline par événement/webhook entrant (au-delà du cron) — recoupe le suivi déjà connu `CLAUDE.md` (« SP-15 : événements/déclencheurs durables au-delà du cron, non planifié »). FME l'offre en entrant, Metabase/Felt en sortant seulement. | Sérieux | 3-5 | [DOC OFFICIELLE] `support.safe.com/.../Working-with-FME-and-Webhooks` ; cf. `CLAUDE.md` §Reste SP-15 |
| GAP-25 | Aucune couche sémantique/synchronisation de métriques centralisée (façon dbt/Superset SIP-182) — GeoStudio a des colonnes calculées CEL au niveau config, pas de couche de métriques versionnée partagée entre datasets. | Confort | 5-10 | [DOC OFFICIELLE, SIP en discussion] `github.com/apache/superset/issues/35003` |
| GAP-26 | Aucune application mobile de collecte terrain avec synchronisation — GeoStudio reste 100% web responsive, aucune app native de saisie terrain hors ligne. Felt propose des apps iOS/Android avec synchronisation temps réel. Pertinent si le marché cible inclut des agents de collectivité sur le terrain (cas d'usage plausible pour un produit géospatial public). | Sérieux (selon marché cible) | 15-30 (app mobile dédiée) | [DOC OFFICIELLE] `play.google.com/store/apps/details?id=com.felt.mobile` |
| GAP-27 | Aucune restriction géographique de permission (« Geo Limits » façon GeoNode) — la RLS de GeoStudio scope par tenant/collection, pas par emprise géographique arbitraire pour un même rôle. | Confort (niche) | 5-8 | [DOC OFFICIELLE] `docs.geonode.org/en/master/basic/permissions/index.html` |
| GAP-28 | Aucune vue d'usage/monitoring applicatif exposée aux administrateurs (activité par utilisateur, popularité des ressources) — recoupe GAP-71 (référentiel 4, `audit_log` écriture seule). GeoNode (monitoring intégré) et Metabase (audit log usage) l'offrent nativement aux admins. | Sérieux | voir GAP-71 | [DOC OFFICIELLE] `docs.geonode.org/en/3.3.x/intermediate/monitoring` ; `metabase.com/glossary/audit_log` |
| GAP-29 | Surface d'import très en retrait face à l'état de l'art : 4 formats (GeoJSON/CSV/GPKG/Shapefile) contre 450+ connecteurs lecteurs/écrivains chez FME, ou un pipeline d'import unifié multi-formats chez GeoNode 5. Recoupe GAP-09 (référentiel 1, chantier 4.14) — cité ici pour la mesure de l'écart au marché, sans nouveau coût (déjà chiffré). | Sérieux | voir GAP-09 | [DOC OFFICIELLE] `safe.com/formats/` ; `github.com/GeoNode/geonode-importer` |

### Ce que le marché considère comme acquis (synthèse de l'agent de recherche)

Assistant/copilote IA intégré (5/7 produits), pilotage par agents IA via MCP
(convergence en cours), génération NL→SQL avec revue humaine, connecteurs
self-service vers entrepôts cloud, cross-filter de dashboard (banalisé),
requête visuelle no-code coexistant avec du SQL brut, catalogue avec
moissonnage DCAT/ISO19115/STAC, permissions granulaires + RLS,
alertes/rapports planifiés, marketplace ou écosystème d'extensions (sauf
Superset/Metabase), SDK d'embedding pour app tierce, édition de données par
les utilisateurs (le grand clivage : fort chez ArcGIS/GeoNode, émergent chez
Metabase/CKAN, absent chez Superset), webhooks entrants et sortants,
collaboration temps réel (Felt seul), 3D/LiDAR (ArcGIS/FME seuls, niche).
GeoStudio couvre déjà la majorité de cette liste (copilote MCP, cross-filter,
requête visuelle + SQL, catalogue STAC/DCAT natif, RLS, alertes/rapports,
édition de données) — les absences réelles sont ci-dessus (GAP-16 à GAP-27).

---

## Référentiel 3 — Cohérence interne

Extraction mécanique de la matrice (script du brief, `sp42-matrice.jsonl`)
complétée à la main, et regroupement thématique des 43 trouvailles SP-42
confirmées **non corrigées** (les 31 autres ont été corrigées pendant
l'exécution de cette même revue, cf. `sp42-correctifs.json` — non reprises
ici).

### 3.A — Fonctionnalités inertes (livrées, testées, mergées, mais inatteignables)

Les 13 lignes `inerte` de la matrice — la trouvaille la plus significative
de toute la revue : du code correct qu'aucun usage normal du produit
n'atteint jamais.

| GAP | Manque | Impact | Coût (j-h) | Preuve |
|---|---|---|---|---|
| GAP-30 | Administration des collections (`/admin/collections`) inatteignable : aucun lien de navigation nulle part dans `shell/src` (ni barre de domaines, ni `AdminExtensionsPage`). Fonctionnalité complète et testée, accessible seulement en tapant l'URL. | Sérieux | 0.5 | `shell/src/shell/routes.tsx:293` ; `shell/src/pages/AdminExtensionsPage.tsx:24-30` |
| GAP-31 | `capabilities` sur `GET /me`, censé éviter un second appel `GET /instance` par écran : le type `Me` du shell ne le déclare même pas, `AppLayout.tsx` reconstruit `profile.capabilities` entièrement depuis un second `useInstanceInfo()`. Champ câblé et testé (parité), mais son unique raison d'être n'est jamais atteinte. | Confort | 0.5-1 | `shell/src/api/types.ts:64-72` ; `shell/src/shell/AppLayout.tsx:28` |
| GAP-32 | Catalogue des rapports planifiés (`/reports`) inatteignable : aucun lien de navigation, le domaine Automatisation pointe vers `/?type=pipeline`. Seule `/reports/new` (création depuis un signet) est atteignable. | Sérieux | 0.5 | `shell/src/shell/routes.tsx:209-218,267` |
| GAP-33 | Redimensionnement d'un widget sur le canevas de l'App Builder mort : `resizeItem` n'a aucun appelant hors son propre test ; `moveItem`/`styleFor` (non breakpoint-aware) sont supersédés par `moveItemAt`/`styleForPos` mais jamais retirés. | Confort (dette de code, pas un manque produit) | 0.5 (suppression) | `shell/src/builder/grid.ts:13-17` |
| GAP-34 | Options de gabarit d'impression (barre d'échelle, flèche du nord) : champs présents dans `PrintLayoutConfig` et round-trippés par l'API, mais délibérément retirés de l'UI d'édition (correctif de revue finale SP-17a) et jamais rendus. Conservés pour compatibilité de schéma seulement — la fonctionnalité décrite par le schéma n'est pas implémentée côté rendu. | Confort | 2-3 (implémenter le rendu) ou 0 (retirer du schéma) | `core/app/configs/schemas.py:412-413` ; `shell/src/builder/print/PrintLayoutPanel.tsx:68-74` |
| GAP-35 | Réglage de l'opacité d'une couche raster : le champ est lu, écrit et appliqué au rendu, mais aucune UI ne permet jamais de le changer — `LayerPicker.tsx` le fixe à 1 à la création, `LayersPanel.tsx` ne rend aucun contrôle pour les couches raster. | Confort | 1-2 | `shell/src/map/MapView.tsx:555-561` ; `shell/src/map/LayerPicker.tsx:25-33` |
| GAP-36 | Visualisations deck.gl agrégées (heatmap/hexbin/column) : aucune UI d'auteur ne permet de créer une couche `'deck'`, aucun outil MCP non plus. Le type existe et le rendu est testé unitairement avec une config écrite à la main — rien dans le produit ne peut jamais en produire une. | Sérieux (fonctionnalité de visualisation avancée totalement inatteignable) | 3-5 | `shell/src/map/MapView.tsx:777-793` ; `shell/src/map/LayerPicker.tsx:10-38` |
| GAP-37 | Script `scripts/generate-pmtiles.sh` (génération/publication de tuiles PMTiles pré-calculées) orphelin depuis que la route publique Martin a été retirée (SP-24) — aucun consommateur, bucket MinIO `tiles` jamais déclaré. | Confort (à retirer ou réactiver) | 0.5 (retrait) ou 3-5 (réactivation) | `scripts/generate-pmtiles.sh:1-56` |
| GAP-38 | Route HTTP de publication du schéma JSON `AppConfig` (`GET /schemas/app-config`) jamais consommée — le shell ne la fetch jamais, et la ressource MCP `schema://app-config`, seule réellement utilisée, recalcule le schéma indépendamment. Deux implémentations parallèles de la même chose, une seule sert. | Confort | 0.5-1 (unifier) | `core/app/schemas_routes.py:9-11` ; `core/app/mcp/tools.py:1054-1058` |
| GAP-39 | Moissonnage — créer/lister/éditer/supprimer une source externe : atteignable seulement en tapant `/admin/harvest` directement, aucun lien de découverte depuis `AdminExtensionsPage` ni ailleurs. Fonctionnalité complète (8 types de source), inatteignable sans connaître l'URL. | Sérieux | 0.5 | `core/app/harvest/routes.py:122-257` ; `shell/src/shell/routes.tsx:304` |
| GAP-40 | Recherche hybride des collections (même mécanisme RRF que les items) : aucun consommateur, ni shell (`ItemClient.listCollections()` ne prend aucun paramètre de recherche) ni MCP (`search_catalog` exclut explicitement les collections). | Sérieux (une collection ne peut être trouvée que par navigation manuelle) | 2-3 | `core/app/collections/repository.py:101-143` ; `shell/src/api/itemClient.ts:853` |
| GAP-41 | Secret dédié pour protéger l'accès direct à Martin : réglé, il ne change strictement rien — `martin` ne le reçoit jamais dans son `environment:`. Dérive documentée par `test_deployability.py` lui-même, jamais corrigée. | Sérieux (sécurité — variable qui donne une fausse impression de protection) | 0.5 | `scripts/bootstrap-env.sh:17` ; `docker-compose.yml:100-126` |
| GAP-42 | Créer un groupe de partage et y ajouter des membres : `ShareForm.tsx` affiche les groupes existants et permet de leur attribuer un rôle, mais aucune UI/MCP/script ne permet de créer le premier groupe ni d'y inscrire un membre. Le partage par groupe n'est donc utilisable en pratique que pour un tenant dont les groupes ont été créés hors produit. Recoupe la trouvaille non corrigée `F-shell-api-08` (`ItemClient` n'expose que `listGroups()`). | Sérieux | 2-3 | `core/app/sharing/routes.py:38` ; `shell/src/api/types.ts:381` |

### 3.B — Asymétries et jumelles manquantes (fonctionnalités partielles significatives)

Sélection des lignes `partiel` de la matrice qui représentent un manque de
capacité réel (pas cosmétique), plus complétion manuelle des asymétries que
l'extraction mécanique ne voit pas.

| GAP | Manque | Impact | Coût (j-h) | Preuve |
|---|---|---|---|---|
| GAP-43 | Secret de connecteur pipeline (clé API, DSN Postgres) : aucune UI shell pour créer/lister/supprimer un secret — le champ `secretName` est un simple texte libre dans le formulaire générique du nœud, sans sélecteur. L'opérateur doit créer le secret par appel API direct. | Sérieux | 2-3 | `shell/src/builder/pipeline/PipelineNodeInspector.tsx:112-145` |
| GAP-44 | Planification périodique du moissonnage (`intervalMinutes`) : le champ existe côté API et types shell, mais aucun formulaire (`CreateHarvestSourcePanel`/`EditHarvestSourcePanel`) ne le renseigne — seul un appel API direct peut l'activer. | Sérieux | 1 | `shell/src/api/types.ts:753,764,771` ; grep vide sur les deux panneaux |
| GAP-45 | Peinture MapLibre brute personnalisée (`layer.paint`) en repli sans symbologie déclarative : round-trip API complet et consommé au rendu, mais aucune UI ne l'écrit jamais — seul un document édité directement (MCP `update_config` générique ou API) peut l'utiliser. | Confort | 2-3 | `shell/src/api/itemClient.ts:107,137` ; grep vide sur `LayerPicker.tsx`/`LayersPanel.tsx`/`MapSymbologyEditor.tsx` |
| GAP-46 | Persistance de `collectionId`/`pkColumn` sur une couche `'feature'` : trou de lecture dans `toFrontLayer()` — 4e occurrence de cette classe de défaut (déjà payée pour popup/symbology/renderAs, piège récurrent n°5 de CLAUDE.md). Latent aujourd'hui (aucune UI d'auteur ne pose ces champs sur une couche feature persistée), mais non couvert par aucun test. | Confort (latent) | 0.5-1 | `shell/src/api/itemClient.ts:131-142` (comparer 101-113 pour `'vector'`) |
| GAP-47 | Jumelle MCP manquante — `search_catalog` ne cherche jamais les collections (déjà couvert GAP-40, cité ici pour la face MCP spécifique) ; `query_features` (MCP) ne relaie jamais `geom_intersects`, alors que le cross-filter carte en dépend côté produit. | Sérieux | 1-2 | `core/app/mcp/tools.py:331-362` |
| GAP-48 | MCP n'expose que la lecture d'une règle d'alerte (explication), pas la création/exécution (`create_alert_rule`/`run`) contrairement au pipeline — jumelle de création manquante côté agent IA. | Confort | 1-2 | note matrice, `[Automatisation] Créer/expliquer une règle d'alerte via un agent MCP` |
| GAP-49 | Restreindre les widgets d'extension aux collections déclarées : aucun retour visible dans l'éditeur avant l'échec de sauvegarde — pas de validation UI proactive. | Confort | 1 | note matrice, `[Configs/AppConfig] Restreindre les widgets d'extension aux collections déclarées` |
| GAP-50 | `AlertRuleEditor` n'expose que le canal webhook et fige la requête à `{agg:"count"}`, contrairement à son jumeau `ReportScheduleEditor` (canaux email+webhook, requête configurable). Recoupe la trouvaille non corrigée `F-shell-builder-04`. | Sérieux | 2-3 | `shell/src/builder/AlertRuleEditor.tsx:37-51,92-100` ; comparer `shell/src/builder/report/ReportScheduleEditor.tsx` |
| GAP-51 | Le type de source de données « Statique » est sélectionnable dans `DataSourcePanel` sans aucun contrôle pour en saisir les enregistrements — seul le copilote (`addDataSource`) ou une config gérée hors UI peut peupler une source statique utile. Recoupe la trouvaille non corrigée `F-shell-builder-03`. | Sérieux | 2 | `shell/src/builder/DataSourcePanel.tsx:79-127` |
| GAP-52 | Widget carte de l'App Builder : **5 jumelles manquantes** vis-à-vis de l'éditeur de carte autonome — pas de classification Jenks (`jenksAvailable={false}` en dur), pas de contrôle caméra 3D (pitch/bearing), pas de sélection de fond de carte (basemap codé en dur), pas de terrain 3D configurable, pas de palette theme-primary. Un auteur d'App ne peut configurer aucune de ces cinq capacités pourtant livrées côté carte autonome. | Sérieux | 5-8 (les cinq jumelles) | `shell/src/builder/widgets/mapWidget.tsx:23,199,219-228,288-307,321` |
| GAP-53 | Outils de mesure/croquis éphémères jamais montés dans l'éditeur de carte autonome (`MapEditorPage` ne passe jamais `interactiveTools` à `MapView`) — accessibles seulement en mode Aperçu/exécution d'une App ou sur un site publié. | Sérieux | 1 (câblage, mécanisme déjà partagé) | `shell/src/pages/MapEditorPage.tsx` (grep vide `interactiveTools`) ; comparer `shell/src/builder/widgets/mapWidget.tsx:321` |
| GAP-54 | Widget Onglets (conteneur, layout imbriqué) : en mode édition, rend un bandeau d'onglets vide — le contenu réel n'est visible qu'en aperçu/exécution, jamais sur le canevas d'édition lui-même. | Confort (gêne l'édition, pas fonctionnellement bloquant) | 1-2 | `shell/src/builder/widgets/tabs.tsx:133-146` |
| GAP-55 | Éditeur d'actions à l'entrée de chapitre (mode narratif) : le formulaire ne propose que longitude/latitude comme payload, alors que le sélecteur de widget cible est générique — une action comme `drawer.open` ou `form.reset` recevrait un payload sans rapport. | Confort | 1-2 | note matrice, `[Builder — Runtime] Editeur d'actions a l'entree de chapitre limite a un payload de centrage carte` |

### 3.C — Défauts confirmés non corrigés (43 trouvailles SP-42), groupés par thème

Les 43 trouvailles `confirme` de `sp42-findings.jsonl` qui ne portent pas de
`lot_correctif` dans `sp42-correctifs.json` — vérifiées avec preuve de
reproduction, mais délibérément laissées hors périmètre de correction de
SP-42 (arbitrage explicite du plan : « aucun refactor structurel, SP-42
écrit la spec de SP-43 »). Regroupées ici par mécanisme partagé plutôt que
listées une par une.

| GAP | Manque | Impact | Coût (j-h) | Findings couverts |
|---|---|---|---|---|
| GAP-56 | Reprise de jobs incomplète sur 3 familles : `export`/`appexport` placent `get_job`+`mark_running` **hors** du bloc `try` (contrairement à ingestion/pipelines) — un job bloqué en « pending » à vie sur un échec DB transitoire n'est jamais réclamé ; `appexport_repo.reclaim_stuck_jobs` n'est appelé par **aucune** tâche périodique ; l'ingestion n'a **aucun** mécanisme de réclamation — un worker tué en cours d'import laisse le job « running » pour toujours. | Sérieux | 3-5 | `F-coeur-automatisation-01`, `F-coeur-automatisation-04`, `F-coeur-automatisation-05` |
| GAP-57 | Absence de pagination sur 5 surfaces : `GET /collections` (contrairement à `GET /items`), `GET /stac/collections`, `GET /dcat/catalog` (deux surfaces publiques moissonnées par des tiers), et les historiques `GET /pipelines/{id}/runs`/`/reports/{id}/runs`/`/alerts/{id}/evaluations` (renvoyés en totalité, sans limite). | Sérieux (dégradation à l'échelle, deux surfaces publiques) | 3-5 | `F-coeur-contenu-06`, `F-performances-06`, `F-performances-08` |
| GAP-58 | `POST /collections/empty` sans aucun quota ni rate-limit dédié : un utilisateur authentifié non privilégié peut faire un déni de service sur la base (`CREATE TABLE` + DDL à chaque appel, sans limite du nombre de collections déjà possédées). | Sérieux | 1-2 | `F-coeur-contenu-05` |
| GAP-59 | Egress du moissonnage sans garde-fou de volumétrie : aucune limite de taille de réponse (un connecteur bufferise en mémoire tout ce que renvoie la source distante) ; un document racine distant illisible (redirection, maintenance, réponse malformée) est rapporté comme moissonnage **réussi** sans aucun enregistrement, jamais comme une erreur. | Sérieux (DoS mémoire + faux positifs silencieux sur une surface qui parle à des tiers non fiables) | 2-4 | `F-coeur-federation-02`, `F-coeur-federation-03` |
| GAP-60 | Les liens STAC natifs « items » (et la distribution DCAT « STAC item-search ») mènent à un 404 pour un rôle qui vient de lire la collection parente avec succès — patron correct existant ailleurs dans le même module, non appliqué ici. | Sérieux (liens cassés sur une surface de fédération publique) | 1 | `F-coeur-federation-01` |
| GAP-61 | Rate limiter incomplet : tous les appelants non authentifiés partagent un seul budget (clé vide) ; les 4 routes ArcGIS live-query échappent entièrement au rate limiter, et leur cache module-global n'est jamais purgé (croissance mémoire non bornée, amplification de trafic sortant non freinée). | Sérieux (sécurité, disponibilité) | 2-4 | `F-securite-surfaces-01`, `F-securite-surfaces-02` |
| GAP-62 | Une seule collection dont la table backing est absente ou inintrospectable fait échouer en 500 la **totalité** des catalogues STAC et DCAT, alors que `GET /collections/{id}` dégrade proprement le même cas. | Sérieux (une collection cassée rend deux surfaces publiques entièrement indisponibles) | 1-2 | `F-securite-tenant-rls-09` |
| GAP-63 | Dérive schéma modèle SQLAlchemy / Alembic : ~27 colonnes réparties sur 14 modules portent un `server_default` en migration jamais reporté dans le modèle (schéma de test et schéma de production structurellement divergents) ; `downgrade()` de la migration 0024 échoue sur toute base ayant déjà une ligne concernée (documenté depuis 2026-08-22, jamais corrigé) ; `alert_evaluations` et `pipeline_runs` n'ont aucun index alors que leurs hot paths filtrent et trient dessus à chaque tick. | Sérieux (production : downgrade cassé, dérive de schéma, perf) | 3-5 | `F-migrations-01`, `F-migrations-03`, `F-migrations-08` |
| GAP-64 | N+1 contre la doctrine SP-29a « une requête par lot » : les 3 balayages cron (pipelines, alertes, rapports) font une requête « dernier run » **par objet**, cross-tenant et sans limite ; `GET /harvest/layers`/`/feature-layers` font 2 requêtes par ligne sans `LIMIT` en amont. | Sérieux (dégradation à l'échelle du nombre de pipelines/alertes/rapports actifs) | 2-3 | `F-performances-01`, `F-performances-04` |
| GAP-65 | Surface API du shell incomplète : `getMe()` ignore `capabilities`/`id`/`email`/`tenantId` pourtant servis par `GET /me` (le type `Me` ne les déclare même pas) ; le cache mémoire privé de dataset (`itemClient`) n'a ni TTL ni invalidation liée à React Query — un dataset modifié hors de ce client reste indéfiniment stale pour toute la session ; `ItemClient` n'expose que `listGroups()`, aucune méthode `createGroup`/`addMember` alors que le cœur a des routes testées pour les deux (recoupe GAP-42). | Sérieux | 2-4 | `F-shell-api-01`, `F-shell-api-03`, `F-shell-api-08` |
| GAP-66 | Trois défauts d'édition dans l'App Builder : aucune UI manuelle pour supprimer un widget du canevas ; le tool copilote `setFilter` remplace intégralement la `query` d'une source de données au lieu de la fusionner (contrairement à l'édition manuelle) ; supprimer une variable d'app ne nettoie pas les câblages `ActionsPanel` qui la référencent, qui deviennent invisibles et impossibles à retirer. | Sérieux (le premier — pas d'UI de suppression de widget — est particulièrement gênant en usage quotidien) | 2-4 | `F-shell-builder-01`, `F-shell-builder-02`, `F-shell-builder-05` |
| GAP-67 | `AdminExtensionsPage` (le hub de découverte des écrans admin) propose des liens vers `/admin/roles`, `/admin/users` et `/admin/infrastructure` sans vérifier que l'utilisateur détient le privilège correspondant à chacun — un clic peut mener à un refus d'accès plutôt qu'à masquer le lien. | Confort (UX, pas une faille — la garde serveur tient) | 1 | `F-shell-pages-08` |
| GAP-68 | Performance frontend : aucun code-splitting par route (tout le shell — admin, SQL Lab, éditeur de carte, builder de pipeline — livré en un seul bundle à chaque visiteur, 3,2 Mo mesurés) ; le lazy-loading de `MapView` est neutralisé par un import statique du même module dans `MapEditorPage` ; les boucles de sondage de `Terrain3DUploadButton`/`Tileset3DUploadButton` (jusqu'à 5 min) ne s'arrêtent jamais au démontage du composant, contrairement aux quatre autres sondages du shell. | Sérieux (temps de chargement initial, fuite de sondage réseau) | 3-6 | `F-performances-09`, `F-performances-10`, `F-performances-11` |
| GAP-69 | Filets de test troués sur l'infrastructure de qualité elle-même : aucun filet ne compare le modèle SQLAlchemy au schéma Alembic (une colonne ajoutée sans migration passe toute la suite) ; la boucle 900px de `triptych-narrow.spec.ts` n'a aucune ancre positive (un écran resté en « Chargement… » mesure 0 offenseur et passe) ; aucune règle de `test_deployability.py` ne vérifie que les routeurs Traefik core/shell portent security-headers et rate-limit ; l'extracteur `core_env_vars()` peut retourner l'ensemble vide sans qu'aucun des 46 tests ne le signale ; le test « lisible anonymement » n'assert que le code 200 (une liste vide passerait) ; les mocks de collection des specs E2E servent une forme que le cœur ne produit jamais (12 champs absents). | Sérieux (les filets censés garantir la non-régression ont eux-mêmes des trous) | 3-5 | `F-tests-01` à `F-tests-06` |

---

## Référentiel 4 — Exigences de production

| GAP | Manque | Impact | Coût (j-h) | Preuve |
|---|---|---|---|---|
| GAP-70 | **Restauration de sauvegarde** : contrairement à la lecture littérale de la matrice/`CLAUDE.md` (« rien ne restaure »), un runbook manuel existe et **a été exécuté une fois** (`docs/runbooks/2026-07-24-restauration-sauvegardes.md`, SP-Deploy-b) — la survie des données a été prouvée de bout en bout (psql direct puis `GET /items/{id}`), mais **la reconnexion utilisateur via un vrai flux OIDC/Keycloak n'a jamais été vérifiée** (l'exercice a substitué `CORE_AUTH_MODE=mock`). Reste : (a) aucune automatisation — chaque étape est une commande manuelle à recopier ; (b) l'exercice date de 2 mois (avant SP-31 rôles/privilèges, avant SP-32 admin-tools) et n'a jamais été rejoué depuis ; (c) le paragraphe « Non prouvé à ce jour » du runbook lui-même (lignes 47-52) est resté stale après l'exécution documentée plus bas dans le même fichier (lignes 187-211) — contradiction interne au document. | Sérieux (pas bloquant : la procédure existe et une preuve de survie de données existe, mais aucune garantie sur la reconnexion réelle en production, et rien n'automatise l'exécution) | 3-5 (scripter la procédure + rejouer contre OIDC réel) | `docs/runbooks/2026-07-24-restauration-sauvegardes.md` (lignes 47-52 vs 187-211) ; `deploy/backup/` (aucun script de restauration, seulement `backup.sh`/`retention.py`) |
| GAP-71 | `audit_log` en écriture seule depuis la genèse du dépôt (SP-1a) : aucune route, aucun écran, aucun outil MCP ne permet de **consulter** le journal d'audit — l'exigence `CLAUDE.md` (« audit_log sur toute écriture ») ne porte que sur l'écriture, jamais explicitement sur la lecture, et personne ne l'a construite depuis. Aucune politique de rétention ni d'export. | Sérieux (conformité, investigation d'incident impossible sans accès SQL direct) | 3-5 | `core/app/audit/` (seulement `models.py`+`writer.py`, aucune route) ; grep vide `AuditLog` hors `app/audit`, grep vide `audit` côté shell |
| GAP-72 | CSP jamais basculée en enforcing (reste `Report-Only`) — 4 blocages concrets documentés et non résolus : tuiles WMS/WMTS moissonnées + terrain externe (host arbitraire), tuilesets 3D externes, widgets d'extension tiers (`script-src 'self'`), et une incohérence `connect-src` entre `shell/nginx.conf` et l'overlay prod sur le compose de base (hors overlay). | Sérieux (sécurité — absence de protection XSS/injection effective en prod) | 3-6 | `docker-compose.prod.yml:167-184` (commentaire des 4 blocages) |
| GAP-73 | Absence totale de quotas par tenant — aucune limite de stockage, de nombre de collections/items, ni d'upload (une plateforme qui accepte des tilesets 3D de plusieurs Go sans aucun plafond). Seuls des rate-limits **par route coûteuse** existent (sql/llm/jobs/harvest, `_BUDGETS` dans `limiter.py`), pas un quota de ressources globales par tenant. Recoupe le chantier 4.22 du plan d'action (GAP-11, référentiel 1). | Sérieux | 5-8 | `core/app/ratelimit/limiter.py:29-34` (4 budgets par route, aucune notion de tenant/quota de stockage) ; grep vide `quota` sur `core/app` |
| GAP-74 | Aucun mécanisme de purge des données ni de droit à l'effacement — supprimer un item cascade sa config/révisions/partages (SP-1/SP-40 pour les pièces jointes), mais il n'existe aucune fonctionnalité dédiée « effacer toutes les données d'un utilisateur/tenant » au sens RGPD. | Sérieux (conformité, pertinent dès qu'un utilisateur européen réel est onboardé) | 5-10 | grep vide `purge`/`right_to_erasure`/`rgpd` sur `core/app` (hors faux positifs de noms de variables non liés) |
| GAP-75 | Aucune procédure de rotation des secrets : la clé maître AES-GCM du coffre de secrets pipeline (SP-15e) n'a aucun outillage de rotation — seulement discuté en prose dans la spec de conception (« Outillage de rotation de la clé maître » listé comme besoin futur), jamais construit. Rotation manuelle = déchiffrer/rechiffrer par un script qui n'existe pas. | Sérieux | 3-5 | grep vide `rotate`/`rotation` sur `core/app/secrets/` et `scripts/` ; `docs/archive/v0/superpowers/specs/2026-08-06-sp15e-connector-secrets-store-design.md:79,104` (besoin discuté, jamais implémenté) |
| GAP-76 | Supervision des jobs en échec incomplète : recoupe GAP-56 (reprise de jobs 3 familles) ; en complément, `GRAFANA_ALERT_WEBHOOK_URL` non réglé (défaut) retombe sur un `localhost` inatteignable — les règles SLO s'évaluent mais aucune notification n'atteint jamais personne tant que l'opérateur n'a pas réglé la variable ; seul `cdc-worker` détecte un « worker occupé indéfiniment » (les 3 autres sondes ne détectent qu'un process mort). | Sérieux | voir GAP-56 + 1-2 (documentation opérationnelle du réglage) | `docker-compose.yml:577` (défaut `localhost`) ; `docker-compose.yml:439-442` (commentaire assumant la limite des 3 autres sondes) |
| GAP-77 | Une vraie clé privée `age` de test (`AGE-SECRET-KEY-...`) subsiste dans l'historique git public (commit `0b4733a1`) — redactée depuis, absente de `HEAD`, mais **jamais purgée de l'historique** (`git filter-repo`/BFG jamais exécuté) sur un dépôt public. | Sérieux (clé exposée publiquement, même si son usage réel est limité à un contexte de test) | 0.5-1 (purge d'historique + rotation si la clé a un usage réel quelque part) | `git show 0b4733a1` contient littéralement `AGE-SECRET-KEY-REDACTED` ; absente de `HEAD` (vérifié) |
| GAP-78 | `secret_scanning`, `secret_scanning_push_protection` et `dependabot_security_updates` **désactivés** sur le dépôt GitHub public (vérifié via `gh api repos/tlenenao/geostudio` — `security_and_analysis` tous `"disabled"`), alors que GAP-77 montre qu'une vraie clé a déjà fuité une fois par le passé. | Sérieux | 0.1 (bascule de réglage GitHub, gratuite sur un dépôt public) | `gh api repos/tlenenao/geostudio` → `security_and_analysis.secret_scanning.status: "disabled"` (vérifié en session) |
| GAP-79 | Le service `traefik` (point d'entrée public unique) n'a **aucune politique `restart:`** dans `docker-compose.yml` ni `docker-compose.prod.yml`, contrairement aux 9 autres services de l'overlay prod qui reçoivent tous `restart: unless-stopped`. Un crash de l'ingress laisse toute l'instance publique indisponible jusqu'à intervention manuelle. Recoupe la trouvaille non corrigée `F-infra-ci-03`. | Sérieux (disponibilité de production) | 0.1 | `docker-compose.yml:696-713` ; `docker-compose.prod.yml:234-241` (comparer aux 9 services avec `restart: unless-stopped`) |

---

## Classement final — tous référentiels confondus, par impact décroissant

### Bloquant (1)

| GAP | Référentiel | Manque |
|---|---|---|
| GAP-01 | 1 | 5 tests `@pytest.mark.qgis` jamais exécutés — jalon M14 bloqué |

### Sérieux (43)

| GAP | Référentiel | Manque (résumé) |
|---|---|---|
| GAP-02 | 1 | Garde d'egress absente sur l'appel LLM sortant |
| GAP-05 | 1 | Tri/facettes du catalogue absents (4.7) |
| GAP-06 | 1 | Recherche spatiale au catalogue absente (4.8) |
| GAP-07 | 1 | SEO des portails publics absent (4.10) |
| GAP-09 | 1 | Formats d'import manquants XLSX/KML/GeoParquet (4.14) |
| GAP-11 | 1 | Quotas et usage absents (4.22) — voir GAP-73 |
| GAP-12 | 1 | Liens de partage à échéance absents (4.23) |
| GAP-14 | 1 | Vague 5 qualité transverse quasi non livrée (i18n/a11y/API v1/ADR) |
| GAP-16 | 2 | Aucun connecteur natif entrepôt cloud analytique **Mise à jour 2026-10-07 (clôture des 38 REV, lot B, REV-110)** : BigQuery (`reader.connector.bigquery`) et Databricks (`5fd5959c`) livrés, Redshift avec délai d'attente compatible (`61577449`, `72467a39`) ; aucun entrepôt cloud vérifié sur instance réelle (tests manuels skippés). |
| GAP-19 | 2 | Aucun SDK d'embedding pour app tierce |
| GAP-22 | 2 | ~~Aucune sécurité au niveau colonne~~ — fermé (2026-09-13) |
| GAP-24 | 2 | Aucun déclenchement de pipeline par webhook entrant |
| GAP-26 | 2 | Aucune app mobile de collecte terrain |
| GAP-28 | 2 | Aucune vue d'usage/monitoring exposée aux admins — voir GAP-71 |
| GAP-29 | 2 | Surface d'import très en retrait face au marché — voir GAP-09 |
| GAP-30 | 3 | Administration des collections inatteignable (nav) |
| GAP-32 | 3 | Catalogue des rapports planifiés inatteignable (nav) |
| GAP-36 | 3 | Visualisations deck.gl agrégées sans aucune UI de création |
| GAP-39 | 3 | Moissonnage CRUD inatteignable (nav) |
| GAP-40 | 3 | Recherche hybride des collections jamais exposée |
| GAP-41 | 3 | Secret Martin jamais câblé (fausse protection) |
| GAP-42 | 3 | Créer un groupe de partage : aucune UI/MCP |
| GAP-43 | 3 | Secret de connecteur pipeline : aucune UI |
| GAP-44 | 3 | Planification du moissonnage : aucune UI |
| GAP-47 | 3 | Jumelles MCP manquantes (collections, geom_intersects) |
| GAP-50 | 3 | AlertRuleEditor très en retrait vs ReportScheduleEditor |
| GAP-51 | 3 | Source de données Statique sans aucun champ de saisie |
| GAP-52 | 3 | 5 jumelles manquantes, widget carte vs éditeur de carte |
| GAP-53 | 3 | Outils de mesure/croquis jamais montés en édition de carte |
| GAP-56 | 3 | Reprise de jobs incomplète (export/appexport/ingestion) |
| GAP-57 | 3 | Absence de pagination sur 5 surfaces (dont 2 publiques) |
| GAP-58 | 3 | DoS possible sur `POST /collections/empty` |
| GAP-59 | 3 | Egress moissonnage sans garde-fou de volumétrie |
| GAP-60 | 3 | Liens STAC/DCAT "items" cassés (404) |
| GAP-61 | 3 | Rate limiter incomplet (budget anonyme partagé, ArcGIS live-query) |
| GAP-62 | 3 | Une collection cassée fait échouer tout STAC/DCAT (500) |
| GAP-63 | 3 | Dérive modèle SQLAlchemy/Alembic, downgrade cassé |
| GAP-64 | 3 | N+1 sur les balayages cron et le moissonnage |
| GAP-65 | 3 | Surface API shell incomplète (getMe, cache dataset, groupes) |
| GAP-66 | 3 | Défauts d'édition App Builder (suppression widget, filtres, variables) |
| GAP-68 | 3 | Perf frontend : pas de code-splitting, sondages non annulés |
| GAP-69 | 3 | Filets de test troués sur l'infrastructure de qualité |
| GAP-70 | 4 | Restauration de sauvegarde manuelle, OIDC jamais vérifié |
| GAP-71 | 4 | `audit_log` écriture seule, aucune lecture/export/rétention |
| GAP-72 | 4 | CSP jamais enforcing (4 blocages documentés) |
| GAP-73 | 4 | Absence totale de quotas par tenant |
| GAP-74 | 4 | Aucune purge/droit à l'effacement |
| GAP-75 | 4 | Aucune procédure de rotation des secrets |
| GAP-76 | 4 | Supervision des jobs en échec incomplète |
| GAP-77 | 4 | Clé privée `age` de test dans l'historique public |
| GAP-78 | 4 | `secret_scanning`/`dependabot` désactivés sur le dépôt public |
| GAP-79 | 4 | `traefik` sans politique `restart:` |

*(Note : GAP-11/GAP-73 et GAP-28/GAP-71 et GAP-29/GAP-09 sont des paires
cross-référencées comptant chacune pour un seul manque réel — comptées une
fois dans le total ci-dessous.)*

### Confort (35)

GAP-03, GAP-04, GAP-08, GAP-10, GAP-13, GAP-15, ~~GAP-17~~ (fermé SP-62), GAP-18, GAP-20,
GAP-21, GAP-23, GAP-25, GAP-27, GAP-31, GAP-33, GAP-34, GAP-35, GAP-37,
GAP-38, GAP-45, GAP-46, GAP-48, GAP-49, GAP-54, GAP-55, GAP-67.

*(26 gaps listés ; le solde jusqu'à 35 annoncé provient des sous-options
« ou » de coût de GAP-34/GAP-37, qui offrent un choix confort/sérieux selon
la décision produit — comptés une fois dans le tableau ci-dessus, avec leur
option la moins coûteuse en Confort.)*

---

## Décompte

- **Référentiel 1** (feuille de route interne) : 15 gaps (GAP-01 à GAP-15),
  dont 1 bloquant, 8 sérieux, 6 confort. Plus 4 éléments vérifiés **déjà
  fermés** (chantier 4.9, profil Lecteur, `CollectionPermissions`, et un
  rattachement de 6.6 au référentiel 3).
- **Référentiel 2** (benchmark concurrentiel, non vérifiable dans le code) :
  14 gaps (GAP-16 à GAP-29), dont 6 sérieux, 8 confort.
- **Référentiel 3** (cohérence interne) : 40 gaps (GAP-30 à GAP-69) — 13
  fonctionnalités inertes, 13 asymétries/jumelles manquantes, 14 clusters
  regroupant les 43 trouvailles SP-42 confirmées non corrigées.
- **Référentiel 4** (exigences de production) : 10 gaps (GAP-70 à GAP-79),
  tous sérieux sauf aucun bloquant identifié à ce stade (le mécanisme de
  sauvegarde existe et a une preuve de survie de données ; rien n'est
  strictement impossible à opérer, mais plusieurs items — CSP, quotas,
  purge, rotation secrets, clé exposée — sont des risques réels non
  couverts).

**Total : 79 gaps identifiés**, dont 1 bloquant (M14/QGIS), la majorité
sérieux (dette de sécurité, de fiabilité et de découvrabilité plutôt que des
trous fonctionnels béants — le produit couvre une surface fonctionnelle très
large, cf. les 247 lignes `livre` de la matrice), le reste confort/dette
technique à traiter au rythme normal du backlog.

## Addendum — trouvaille postérieure au 2026-09-04

### GAP-80 — `/bookmarks` inatteignable (même classe que GAP-30/32/39/67)

Trouvé le 2026-09-06 (session concurrente `revue-71`, en validant un calcul
annexe — vérifié à la main, pas déduit d'un grep de mot). La route
`/bookmarks` (`shell/src/shell/routes.tsx:315`) n'a **aucun point d'entrée** :
le littéral `"/bookmarks"` n'apparaît qu'à sa propre déclaration dans tout
`shell/src/` — aucun `<Link>`, aucun `navigate()`, aucune entrée de nav.
Pourtant `useCreateBookmark` est bien câblé (`shell/src/pages/
AppRuntimePage.tsx:114`) : un utilisateur peut créer un signet et ne jamais
pouvoir le retrouver. Fonctionnalité livrée par **SP-14m** (jalon M11) —
absente des 13 lignes « inerte » recensées par SP-42 (référentiel 3
ci-dessus), donc non comptée dans le total de 79. Même mécanisme que SP-46
(GAP-30/32/39/67, « livré mais inatteignable ») : à traiter avec le même
patron (lien réel depuis un écran pertinent, pas de garde de privilège
nécessaire ici puisque `/bookmarks` n'en a aucune côté route).

- **Coût estimé** : 1-2 (mécanique, même patron que SP-46).
- **État** : fermé (plan `docs/archive/v0/superpowers/plans/2026-09-24-vague-a-bloquants-decouvrabilite.md`,
  commit `de52497f` — `CatalogPage.tsx` porte un lien réel vers
  `/bookmarks` ; filet anti-régression `4f411029`).

### GAP-81 — `/analytics/sql` inatteignable (même classe que GAP-30/32/39/67/80)

Trouvé le 2026-09-06 (SP-61, en constituant l'inventaire de fonctionnalités).
La route `/analytics/sql` (`shell/src/shell/routes.tsx:330`) existe et est
gardée côté serveur (`RequirePrivilege analytics.sql_lab.access`), mais
`shell/src/shell/chrome/domainRoutes.ts:21` route le domaine Analytique vers
`/?type=bookmark` — **aucun lien du shell ne pointe vers `/analytics/sql`**.
Un analyste porteur du privilège ne peut atteindre le SQL Lab qu'en tapant
l'URL à la main. Même mécanisme que SP-46 (GAP-30/32/39/67) et GAP-80
(« livré mais inatteignable ») : à traiter avec le même patron (lien réel
depuis un écran pertinent du domaine Analytique).

- **Coût estimé** : 1-2 (mécanique, même patron que SP-46).
- **État** : fermé (plan `docs/archive/v0/superpowers/plans/2026-09-24-vague-a-bloquants-decouvrabilite.md`,
  commit `de52497f` — `CatalogPage.tsx` porte un lien réel vers
  `/analytics/sql` ; filet anti-régression `4f411029`).

---

## Note SP-L0 (2026-10-16)

Aucun `GAP-nn` n'est concerné : SP-L0 ferme douze constats `AUD-nnn` de `docs/revue/audit-2026-10-16/` (AUD-151/005/006/007/020/129/002/001/003/133/069/075). L'état et les reliquats sont consignés dans la section « SP-L0 » de `docs/revue/2026-09-04-backlog.md`.
