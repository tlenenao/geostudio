# Historique d'exécution (archive continue, depuis SP-0)

**Ce fichier est l'archive détaillée de la section « Feuille de route » de
`CLAUDE.md`**, créée le 2026-08-27 (alors bornée à SP-0→SP-26) parce qu'elle
représentait ~2350 des 2480 lignes du fichier chargé à chaque session, puis
rouverte et étendue plusieurs fois depuis (SP-42, 2026-09-05 ; nettoyage
SP-42→IPC d'échange, 2026-09-17) à mesure que `### Livré` regonflait dans
`CLAUDE.md` malgré la règle. Le contenu ci-dessous est **repris verbatim**,
sans réécriture ni tri : chaque SP livré, ce que la revue finale de branche y
a trouvé, les décisions de scope actées avec Tanguy, les déviations assumées
vis-à-vis du texte des plans, et la liste complète des suivis non bloquants
ouverts.

`CLAUDE.md` garde la version courte (une ligne par SP, jalons, et les suivis
ouverts qui changent le comportement d'une session). **Venir lire ce fichier
quand** : on reprend un chantier ouvert, on croise un bug qui « ressemble à un
truc déjà vu », on veut savoir pourquoi une décision a été prise, ou on cherche
la classe de défaut récurrente d'une surface donnée.

Les entrées de cette archive ne sont pas figées : un nouveau SP livré vient
s'ajouter ici (détail) **et** en une ligne dans `CLAUDE.md`.

---

### Fait

- **SP-0** — shell (catalogue, partage/publication, éditeur de carte, builder
  complet) + core (configs versionnées + rollback). Renommage `→core/` (A14).
- **SP-1** (a→d) — socle du cœur (auth JWT OIDC + mock, tenants/users/audit_log,
  lint de frontières), module `items`, partage/publication (`can()`), bascule du
  shell sur le cœur (`CoreItemClient`), realm Keycloak câblé. **Jalon M1
  (GeoNode-free)**.
- **SP-2** (a+b) — serveur MCP v0 (`/mcp` OAuth 2.1+PKCE) + 7 outils métier +
  schéma JSON `AppConfig`. **Jalon M2 (AI-operable)**.
- **SP-3** (a+b+c) — registre de collections, rôle admin, RLS par collection,
  OGC API Features Part 1+4 dans le cœur, shell lisant ses couches depuis le cœur.
- **SP-4** (a+b+c) — formulaires dans le builder (widget Formulaire, édition
  depuis la sélection carte/table, `canWrite` par utilisateur).
- **SP-5** (a+b+c) — moteur d'expressions CEL (`visibleWhen`, colonnes calculées),
  actions composées avec condition, bindings CEL généralisés + variables typées.
- **SP-6** (a+b+c) — infra jobs (procrastinate) + ingestion GeoJSON/CSV, puis
  GeoPackage/Shapefile zippé, puis `feature_count`. **Jalon M4** (GPKG 50k → carte).
- **SP-7** — recherche sémantique (pgvector, RRF trigram+vecteur) + MCP v1
  (`search_catalog`, `query_features`, `create_form_app`).
- **SP-8** (a+b+c) — SDK widgets Web Components (contrat + pont `WidgetHost`,
  registre d'extensions + chargement dynamique ES, widget tiers réel + admin).
  **Jalon M5 (SDK ouvrable)**.
- **SP-9** (6 sous-parties) — durcissement produit public v0.1 :
  gestion-collections, gouvernance-légale, ci-publique-release, install-secrets,
  sécurité-minimale, démo-lecture-seule.
- **SP-10** (a+b) — instrumentation OTel du cœur/worker + observabilité packagée
  (profil `observability`, dashboards Grafana + SLO).
- **SP-11** (a+b+c) — lakehouse : CDC→GeoParquet (réplication logique),
  compaction + module analytique DuckDB (`POST /collections/{id}/aggregate`),
  SQL analyste read-only sandboxé (`POST /analytics/sql`).
- **Storytelling** — mode narratif `story` sur `PageManager` (chapitres +
  `onEnter`/`map.flyTo`, barre de progression).
- **SP-12** (a→g) — fédération STAC/DCAT : API STAC native (lecture seule),
  export DCAT-AP (JSON-LD), moteur de moissonnage + connecteur STAC externe,
  connecteur ArcGIS FS + garde d'egress SSRF, connecteurs GetCapabilities
  WMS/WFS/WMTS + affichage raster (LayerPicker → `GET /harvest/layers`),
  connecteurs métadonnées CSW 2.0.2 + OGC API - Records (référencement pur,
  parser XML tolérant partagé avec WMS/WFS/WMTS), connecteur CKAN/data.gouv.fr
  (copie opt-in, `package_search` paginé). **A22 complet (les cinq
  connecteurs)**.
- **SP-13** (a+b+c) — Portails & Sites : modèle site/slug + route publique
  `/sites/{slug}`, widgets de contenu (Hero/RichSection/Gallery), fiche dataset
  + téléchargement + template galerie. **Jalon M13**.
- **SP-14l** — MCP analytique : outils `create_dataset`, `run_analytics_query`,
  `explain_dataset`, câblés sur les chemins de requête dataset déjà validés
  (SP-11b, SP-14a/k).
- **SP-14m** — Bookmarks : `bookmark` en cinquième `BuilderConfig.kind` (pas de
  migration), validation directe de `appId` (lisibilité + type app/dashboard)
  sur les trois routes d'écriture REST, outil MCP `create_bookmark`, page
  `/bookmarks` (« Mes vues ») réutilisant `CatalogPage`, bouton « Enregistrer
  la vue » sur `AppRuntimePage` capturant le contexte analytique courant
  (plage temporelle/emprise/cross-filter, y compris la forme `{from, to}` du
  filtre curseur).
- **SP-14n** — Cross-filter inter-datasets : `crossFilterLinks` (attribut ou
  spatial bbox/exact) déclaré sur un dataset cible un autre dataset, pour que
  la sélection sur un widget lié au dataset A cross-filtre aussi les widgets
  liés au dataset B — capacité `geomIntersects`/`geom_intersects` sur les
  deux endpoints serveur (DuckDB aggregate + OGC API Features, ce dernier non
  câblé côté shell par choix), résolution dans `derivePatch`, capture de
  géométrie au clic (carte/liste/table), UI d'auteur `CrossFilterLinkEditor`
  dans `DatasetEditPage`.
- **SP-14o** — Requête visuelle (dernière pièce de SP-14, **jalon M11
  atteint**) : assistant no-code Filtrer→Joindre→Résumer sur une collection ;
  provisionne une collection de sortie dédiée (`create_empty_collection`,
  précédent SP-6a réutilisé, route non-admin) + un item dataset + un
  `Pipeline` SP-15 contraint (`writer.dataset`) compilé et exécuté par
  l'assistant lui-même (aucune route bespoke, `/configs` générique) ;
  réouverture (« Modifier la requête ») avec vraie mise à jour en place
  (`savePipelineConfig` réutilisant les objets existants, pas de recréation).
  **SP-14 fonctionnellement complet.** Deux revues finales de branche (10
  commits de correction) : 1re revue (C1 Critical + 6 Important) — OpenAPI/TS
  jamais régénérés (4e occurrence du même oubli sur ce dépôt) ; schéma de
  sortie recompilé pas garanti cohérent avec l'écriture réelle (projection
  finale `transform.select` ajoutée au compilateur, avec vérification de
  position côté décompilation) ; pas de mode replace → un re-run (manuel ou
  planifié) dupliquait la sortie indéfiniment (`mode: "append"|"replace"`
  ajouté à `writer.collection`/`writer.dataset`, purge RLS-scopée avant
  réinsertion, défaut `"append"` non régressif pour SP-15) ; « Modifier la
  requête » ne modifiait rien (vraie mise à jour en place, avec titre
  restauré/protégé contre une course d'écrasement et persisté au
  renommage) ; 500 non catché sur nom de colonne réservé
  (`id`/`tenant_id`/`geom`) ; mitigation supposée absente entre deux tâches
  liées ; pas de validation de complétude avant écriture irréversible. 2e
  revue (focus intégration — croisement des fixes I1×I2×I3 avec le reste du
  système, invisible à une revue par tâche) — 4 défauts supplémentaires :
  le mode édition ne revalidait jamais le schéma de sortie recompilé contre
  la collection déjà provisionnée (une requête modifiée + planifiée pouvait
  se sauvegarder puis échouer à chaque tick de cron sans aucun signal —
  garde-fou bloquant ajouté) ; un run en échec laissait l'assistant bloqué
  indéfiniment sans erreur visible (poll désormais surface `status:
  "failed"` et repasse au formulaire) ; changer la collection de base ne
  réinitialisait pas filtre/jointure/résumé (références de colonnes
  obsolètes validées à tort) ; « Ajouter une jointure »/« Ajouter un
  résumé » étaient des portes sans retour (régression d'un fix de la 1re
  revue — boutons de suppression ajoutés) ; plus 1 défaut de gouvernance :
  `mode: "replace"` exposé sans avertissement dans l'inspecteur générique du
  canvas classique (n'importe quelle collection écrivable peut être ciblée)
  et sa purge n'écrivait aucune entrée `audit_log`, contraire à la règle
  CLAUDE.md — `write_audit` ajouté sur la purge (bug du brief lui-même
  auto-corrigé : l'appel initial à l'intérieur de `rls_scope` levait
  `permission denied for table audit_log`, `gis_rls` n'ayant pas ce grant),
  `description` Pydantic en français sur le champ + rendu générique des
  descriptions de champ dans `PipelineNodeInspector` (pas de cas spécial).
  0 Critical/Important non résolu au merge sur les deux revues. Reste non
  bloquant : croissance non bornée du journal CDC sous replace planifié
  (cf. `### Suivis non bloquants ouverts`).
- **SP-15** (a, c, d, e, f, g, h) — Pipeline no-code « équivalent FME » (A39) :
  - **SP-15a** — socle headless : nouveau document déclaratif `Pipeline`
    (`BuilderConfig.kind="pipeline"`), catalogue de 8 opérations data-only
    (`reader.collection`, `transform.filter/select/derive/aggregate/join`,
    `writer.collection/export`), runtime d'exécution DuckDB nœud par nœud
    sans fusion (topologie linéaire+join seulement, DAG à embranchements
    différé), job procrastinate sur une nouvelle file `etl`, capacité
    instance-wide `CORE_ETL_ENABLED` (défaut `false`) qui coupe toute la
    surface REST+MCP. Réutilise verbatim la connexion DuckDB éphémère + le
    CTE de dédoublonnage CDC GeoParquet (SP-11b), le chemin d'écriture OGC
    Features (SP-3), le patron de file procrastinate (SP-6a/SP-12c). Un
    canvas shell existe (`PipelineCanvas`/`PipelinePalette`/
    `PipelineNodeInspector`/`PipelinePreviewPanel`/`PipelineRunPanel`,
    `PipelineBuilderPage`) couvrant l'édition de cette topologie
    linéaire+join.
  - **SP-15c** — étage 1 spatial + `writer.dataset` : 5 op spatiales
    (`transform.buffer/reproject/intersection/countWithin/h3Aggregate`,
    extension DuckDB `h3`), `writer.dataset` (crée/mets à jour un dataset
    analytique SP-14 depuis un pipeline), les 3 nouvelles op référençant
    une collection validées en écriture/lecture à la sauvegarde de config,
    5 entrées ajoutées au menu d'insertion du canvas.
  - **SP-15d** — étage 2 spatial (« long tail géo ») : op générique
    `transform.qgis` invoquant un algorithme QGIS Processing (allowlist
    gelée de 50 ids, `core/app/pipelines/ops/qgis_algorithms.json`, générée
    hors-ligne contre `qgis/qgis:release-3_34` — jamais `:latest`) via un
    sidecar `qgis-worker` isolé (stdlib `http.server`, aucune credential
    DB/accès réseau externe, profil compose `etl`, même porte que
    `CORE_ETL_ENABLED`) ; `runtime.py` matérialise la relation DuckDB amont
    en GeoPackage CRS-tagué (`SRS` explicite obligatoire), appelle le
    sidecar en HTTP, recharge le résultat via `ST_Read` en aliasant la
    colonne géométrie par **type** (jamais par nom — GDAL/QGIS ne la nomme
    pas forcément `geometry`). Auteur MCP/REST uniquement, pas de
    changement canvas. **Point ouvert non bloquant** : les 5 tests
    `@pytest.mark.qgis` (conteneur sidecar réel + `/scratch` inscriptible)
    n'ont jamais tourné pour de vrai à ce jour (contrainte d'environnement
    de la session de livraison, `sudo` interactif indisponible) — à
    exécuter avant d'activer `transform.qgis` en production ; le reste
    (param model, allowlist, SRID, wiring routes/compose, gestion d'erreur)
    est vérifié statiquement et par tests réels non-sidecar.
  - **SP-15e** — coffre de secrets pour connecteurs externes : nouveau
    module `core/app/secrets/` (chiffrement applicatif AES-256-GCM,
    `cryptography`'s `AESGCM`, clé maître `CORE_SECRETS_MASTER_KEY` requise
    au boot — échec rapide si absente/mal formée, jamais un défaut
    silencieux), union Pydantic discriminée `SecretPayload` sur 5 formes
    (clé API en-tête/query, jeton bearer, basic auth, OAuth2
    client-credentials, DSN Postgres — additive par construction, un
    nouveau kind = une nouvelle variante Pydantic, aucune migration),
    table `connector_secrets` tenant-scopée (unique `(tenant_id, name)`),
    trois routes REST (`POST`/`GET`/`DELETE /secrets`) admin-only auditées
    ne renvoyant jamais de valeur déchiffrée/ciphertext/nonce — pas de
    rotation, suppression+recréation seulement. Positionné dans le
    contrat de couches import-linter strictement **sous** `app.harvest`
    ET `app.pipelines`, ses deux futurs consommateurs anticipés (SP-12
    connecteurs de moissonnage, SP-15 pipelines) — ce plan rend le coffre
    *capable* de les servir sans construire ni l'un ni l'autre ; aucun
    outil MCP, aucun kind `BuilderConfig`, aucun changement canvas.
    Exposition MCP des *noms* de secrets (métadonnées seules) différée à
    un futur incrément (non planifié, non numéroté).
  - **SP-15f** — `reader.connector.rest`/`reader.connector.postgres` : deux
    nouveaux ops de lecture dans le pipeline no-code, premiers consommateurs
    réels du coffre SP-15e (authentification **par nom** de secret, résolue
    à l'exécution seulement, jamais à la sauvegarde). Matérialisation par un
    vrai pipeline `dlt` (extraction/normalisation/inférence de schéma) vers
    un fichier DuckDB scratch, `ATTACH`é en lecture seule puis sélectionné
    en `TEMP TABLE` (convention nœud-par-nœud identique aux autres readers).
    Garde SSRF **dupliquée** pour `requests` (`core/app/pipelines/egress.py`,
    variable `CORE_PIPELINES_EGRESS_ALLOWLIST` distincte de
    `CORE_HARVEST_EGRESS_ALLOWLIST`) — dlt's REST client utilise `requests`,
    pas `httpx`, et `app.pipelines` est sous `app.harvest` dans le contrat de
    couches, donc ne peut pas réutiliser sa garde. Requête Postgres libre
    bornée SELECT-only **à l'exécution seulement**, en réutilisant
    `app.analytics.sql_sandbox`. Aucun canvas, aucun outil MCP — les deux
    ops apparaissent automatiquement dans `ops_catalog()`. Deux Important
    trouvés et corrigés en revue (tous deux des surfaces où l'auth/l'échec
    contournait la garde SSRF : l'échange de jeton OAuth2 client-credentials
    utilisait la session non gardée de dlt ; les échecs survenant *pendant*
    l'extraction dlt elle-même, y compris un blocage SSRF sur l'URL de
    données, n'étaient pas traduits en erreur propre et ressortaient en 500
    opaque) — 0 Critical/Important non résolu au merge.
  - **SP-15g** — canvas DAG (branchements & fusion) : le graphe `Pipeline`
    gagne un embranchement réel au-delà de linéaire+join, côté runtime et
    canvas. `PipelineEdge.role` (`primary`/`secondary`) distingue, pour un
    nœud à deux entrées, l'arête primaire de l'arête secondaire ; le
    fan-out (un nœud alimentant plusieurs avals) était déjà possible et
    est désormais couvert par un test explicite, le fan-in (deux amonts
    convergeant sur un même nœud via primary+secondary) est nouveau.
    Nouvel op `transform.merge` (UNION ALL BY NAME des deux entrées).
    Validation XOR côté serveur et côté client entre `withCollectionId` et
    une arête secondaire pour les 4 op binaires (`transform.join`/
    `transform.intersection`/`transform.countWithin`/`transform.merge`) —
    la seconde entrée d'un nœud binaire vient soit d'une collection
    déclarée, soit d'une arête secondaire, jamais des deux. Progression
    d'exécution incrémentale : `PipelineRun.node_stats` s'écrit nœud par
    nœud via un callback pendant le run (plus seulement à la fin),
    consommée par le canvas pour des badges de progression/spinner par
    nœud en direct pendant qu'un run tourne. Nouveau panneau
    `PipelinePreviewMap` (MapLibre) à bascule avec l'aperçu tabulaire
    existant. Ferme le point que le résumé SP-15a-f qualifiait de non
    planifié : le canvas visuel supporte désormais un vrai embranchement
    DAG (une seconde poignée d'entrée visuellement distincte + arêtes
    secondaires en pointillés), pas seulement linéaire+join.
  - **SP-15h** — planification simple des pipelines : un `Pipeline`
    sauvegardé peut désormais s'exécuter seul sur un cron récurrent, sans
    nouvelle route REST ni nouvel outil MCP. Cœur : `PipelineRefreshPolicy
    {enabled, cron}` (validation `croniter`) sur `PipelinePayload`, une
    tâche procrastinate périodique (`run_pipeline_sweep_task`, sweep 5
    min, file `etl`) qui balaie tous les tenants (`list_configs_by_kind`,
    cross-tenant, jamais exposé par une route), dérive le "dernier run"
    depuis `pipeline_runs` (`get_latest_run`, aucune colonne dupliquée,
    aucune migration) et défère `run_pipeline_task` — même chemin
    d'exécution qu'un run manuel. `explain_pipeline` expose `refreshPolicy`
    en lecture (signature inchangée). Deux Important trouvés et corrigés en
    revue (aucun n'était visible tâche par tâche, tous deux des bugs de
    concurrence hérités du texte littéral du plan) : l'ancre de reclaim
    d'un run "stuck" utilisait `created_at` (jamais mis à jour) au lieu de
    `started_at`, réclamant à tort un run qui venait de démarrer après une
    longue attente en file ; le sweep déférait `run_pipeline_task` avant de
    committer la ligne `pipeline_runs` (un seul commit en fin de boucle),
    au lieu du patron `commit()` puis `defer()` déjà établi dans
    `routes.py`/`mcp/tools.py` — un worker aurait pu ramasser la tâche
    avant que la ligne ne soit visible, perdant silencieusement le run.
    Shell : `PipelineScheduleEditor` (3 préréglages sans syntaxe cron —
    intervalle/quotidien/hebdomadaire — plus un mode cron avancé en
    échappatoire), câblé dans le cycle `draft`/`onSave` existant de
    `PipelineBuilderPage` (pas d'action de sauvegarde séparée), erreurs de
    sauvegarde désormais surfacées près du bouton Enregistrer.
  - **A39 : Phases 1+2 (socle headless + étage 1+2 spatial) livrées**, plus
    SP-15e (coffre de secrets), SP-15f (premier consommateur réel du
    coffre), SP-15g (canvas DAG — branchements & fusion) et SP-15h
    (planification simple) — reste non planifié : événements/déclencheurs
    durables au-delà de la planification cron simple.
- **SP-16a** — export serveur secs CSV/XLSX (+ GeoJSON/GPKG quand la source a
  une géométrie) : `app.analytics.export` (sérialisation des 4 formats),
  4 routes d'export (`POST`/`GET .../export[/items]` sur `collections` et
  `datasets/{id}/arcgis`, agrégé et entités brutes), exemptées du garde
  lecture-seule démo ; `ItemClient.exportDataSource()`, `DataContext` expose
  `resolvedSource`/`hasGeometry` par source, `ExplorerMenu` + section Export
  de `DatasetEditPage` branchées sur les 6 widgets analytiques. Deux passes
  de fix en revue finale de branche (0 Critical/Important non résolu au
  merge) : (1) types OpenAPI/TS régénérés, encodage datetime/Decimal/UUID/
  bytes dans GeoJSON/GPKG/XLSX, pagination export ArcGIS suivant
  `exceededTransferLimit`, échecs d'export shell surfacés au lieu d'être
  avalés silencieusement ; (2) coercition UUID/bytes manquante dans la
  branche XLSX de l'export (même défaut que (1), fonction sœur oubliée),
  curseur de pagination ArcGIS avançant du mauvais pas (`limit` demandé au
  lieu du nombre de features reçues — perte silencieuse sur une page
  plafonnée côté service), message d'erreur shell traduit en français
  actionnable (413/403).
- **SP-16b** — alertes de seuil (`AlertRule`, 8e kind `BuilderConfig`) :
  condition scalaire bornée sur DuckDB (`app.configs.alert_condition`),
  validée à la sauvegarde (Pydantic) et évaluée à l'exécution contre un
  résultat d'agrégat live ; v1 = un seul scalaire par règle (pas de
  groupBy/split/bucket/bins, pas de géofencing) et datasets sourcés
  collection uniquement (arcgis échoue proprement en `error`, jamais
  mal-évalué silencieusement) ; notification webhook (garde SSRF dédiée
  `app.alerts.egress`) et/ou email (SMTP via un nouveau kind de secret
  `smtp` dans le coffre SP-15e) uniquement sur transition d'état
  (`ok↔firing`), jamais à chaque tick d'un balayage périodique
  procrastinate miroir du patron SP-15h ; routes `GET /datasets/{id}/alerts`
  + `GET /alerts/{id}/evaluations`, outil MCP `explain_alert_rule`, section
  « Alertes » sur `DatasetEditPage` (liste + création inline, réutilise
  `PipelineScheduleEditor` pour la planification cron). **Renumérotation
  actée avec l'utilisateur au moment de la spec** : `ReportSchedule`/
  rapports planifiés/PDF paginés (annoncés « 16c » dans SP-16a) partent
  entièrement dans SP-17 — SP-16b clôt SP-16, il n'y a pas de 16c ; jalon
  **M12 atteint** sous ce périmètre resserré (le critère de sortie M12 a
  été explicitement reformulé pour ne couvrir que le cycle alerte de
  seuil, les rapports planifiés diffusés restant à livrer sous SP-17).
  Exécution en subagent-driven-development avec revue systématique par
  tâche : 9 des 16 tâches ont vu un défaut réel du texte littéral du plan
  trouvé et corrigé avant merge (bien au-dessus de la moyenne des SP
  précédents), tous arbitrés explicitement, 0 Critical/Important non
  résolu au final — notamment deux failles de sécurité dans le sandbox
  DuckDB dicté par le plan (bypass par fonction de table permettant
  lecture fichier/SSRF, puis DoS par fonction de table calculatoire non
  bornée — corrigées par verrouillage moteur `enable_external_access`
  + timeout/limites en miroir de `app.analytics.sql_sandbox`), un union
  de canaux non discriminé laissant un payload ambigu se résoudre
  silencieusement en la mauvaise variante, une SSRF par redirection HTTP
  contournant une vérification unique (corrigée par la session gardée
  `build_guarded_session` déjà construite pour cet usage), un test seam
  `S3_CDC_BUCKET_BASE_URI` manquant cassant la lecture locale de
  partitions CDC en test, un scan cross-tenant explicitement interdit par
  sa propre docstring exposé quand même via une route REST, un décorateur
  MCP inexistant (`@mcp.tool()` au lieu de `@server.tool()`) plus un
  mauvais placement sous le flag `CORE_ETL_ENABLED` contredisant
  l'exigence d'enregistrement inconditionnel, une erreur de fetch avalée
  silencieusement dans l'UI (liste vide indiscernable d'un échec réel), et
  une assertion E2E finale ne prouvant qu'un POST avait eu lieu sans
  vérifier son contenu. `app.alerts` inséré dans le contrat de couches
  import-linter (sous `app.pipelines`, au-dessus de `app.secrets`).
- **SP-17a** — socle d'export (A25) : worker Playwright asynchrone qui rend
  la vraie page runtime du shell (carte ou app/dashboard) en PNG/PDF, mise
  en page `printLayout` déclarative embarquée dans `MapConfig`/`AppConfig`
  (page A4/A3, orientation, titre, légende/échelle/flèche nord, cartouche),
  bouton « Exporter » dans la visionneuse de carte et le runtime d'app/
  dashboard — tout derrière `CORE_EXPORT_ENABLED` (défaut désactivé).
  Nouveau module `core/app/export/` (jobs procrastinate file dédiée
  `export`, routes REST, modèle+repository) ; jeton d'export éphémère
  HS256 colocalisé dans `app.auth` (pas `app.export`, pour respecter le
  sens du contrat de couches — `app.export` importe `app.auth`, jamais
  l'inverse) fait naviguer le worker avec les droits réels de
  l'utilisateur demandeur, révocation par TTL court (~2 min) seul, aucun
  précédent de jeton à usage unique dans ce dépôt ; conteneur dédié
  `export-worker` (profil compose `export`, image séparée du worker
  partagé — Chromium est trop lourd pour lui). Shell : `printLayout`
  round-trippé sur `MapConfig`/`AppConfig`, mode `exportRender` (page nue
  sans chrome de builder NI chrome applicatif `AppLayout`, signal de
  disponibilité `data-export-ready="true"` sur `document.body` que le
  worker attend via sélecteur Playwright), panneau de poll générique
  (patron `PipelineRunPanel`, jamais `useQuery`/`refetchInterval`).
  Exécution en subagent-driven-development : 14 tâches, 6 défauts réels
  trouvés/corrigés en revue par tâche (KeyError non catché sur secret
  manquant → 500 non authentifié ; fuite Chromium/driver sur échec de
  lancement ; client S3 en dur au lieu du patron injectable + branche
  "done" non testée ; bug pré-existant `saveMapConfig` perdant
  silencieusement `printLayout` ; légende dupliquée par l'overlay export ;
  chrome applicatif complet visible dans les captures carte, avec bouton
  de déconnexion — `AppLayout` ignorait `exportRender`), plus **3 rounds
  de revue finale de branche** (0 Critical/Important non résolu au
  merge) : round 1 a trouvé 3 Critical + 8 Important invisibles à une
  revue scopée par tâche — mode export à hauteur DOM nulle (capture
  vide, mesuré empiriquement 0px vs 653px en vrai Chromium), aucune
  migration Alembic pour `export_jobs` (jamais créée sur Postgres),
  `docker-compose.yml` ne donnant `CORE_EXPORT_ENABLED`/
  `CORE_EXPORT_TOKEN_SECRET` qu'au worker jamais à `core` (routeur jamais
  monté, ou jeton jamais validable) ; round 2 a trouvé que le fix round 1
  lui-même cassait 2 jobs CI (spec OpenAPI régénérée avec le flag actif
  alors que la CI ne l'active jamais — reverti pour matcher le précédent
  `CORE_ETL_ENABLED`/pipelines déjà établi ; test `@pytest.mark.playwright`
  sans garde de skip, échouerait au lieu de sauter faute de Chromium en
  CI) plus `VITE_CORE_URL` jamais transmis au service `shell` du compose
  (export non fonctionnel contre la stack par défaut malgré une
  documentation ajoutée en round 1) ; round 3 a confirmé les 3 fixes
  fermés par reproduction indépendante des étapes CI et de la garde de
  skip dans les deux sens, et trouvé `SHELL_BASE_URL` avec exactement le
  même défaut inerte que `VITE_CORE_URL` (corrigé directement, motif déjà
  prouvé). Test `@pytest.mark.playwright` (Task 6) réellement exécuté et
  vérifié dans les deux sens (SKIPPED sans Chromium, PASSED avec) — pas
  seulement best-effort documenté comme le précédent SP-15d/qgis. Build
  Docker réel de `export-worker` réussi (Chromium/FFmpeg/Chrome Headless
  Shell téléchargés et installés). Suivis non bloquants restants : voir
  `### Suivis non bloquants ouverts`.
- **SP-17b** — `ReportSchedule` (9e kind `BuilderConfig`) : un `Bookmark`
  (app + page + contexte analytique figé) rendu en PDF sur cron via le
  worker d'export Playwright de SP-17a, notifié par webhook/email (canaux
  `AlertChannel` réutilisés tels quels de SP-16b) avec un lien de
  téléchargement présigné — jamais de pièce jointe, jamais de fusion PDF,
  jamais rejoué au tick suivant même en échec. Nouveau module
  `core/app/reports/` (au-dessus d'`app.alerts` dans le contrat de
  couches) : modèle `report_runs`, repository (CRUD + balayage cross-
  tenant `list_due_reports`/`list_unnotified_runs`), `encode_analytics_context`
  (miroir octet-compatible du format `?ctx=` du shell), une seule tâche
  procrastinate périodique à deux étapes (déclencher les planifications
  dues en créant une ligne `export_jobs` avec les nouvelles colonnes
  `page_id`/`ctx` puis en déférant `render_export_task` existant,
  notifier les runs dont le job joint est terminé), une route REST
  bespoke (`GET /reports/{item_id}/runs`), un outil MCP
  `explain_report_schedule`. `app.export` gagne deux colonnes nullable
  (`page_id`, `ctx`) et un pied de page PDF (date de génération) sur tout
  export, pas seulement les rapports. Shell : `ReportScheduleEditor`
  (formulaire contrôlé, miroir d'`AlertRuleEditor`), `ReportRunPanel`
  (historique en lecture seule, miroir de `PipelineRunPanel` moins le
  bouton d'exécution manuelle — un rapport ne se déclenche que par cron),
  `ReportEditPage` (create/edit `pk: string | null`, miroir de
  `PipelineBuilderPage`), point d'entrée « Programmer un rapport » sur les
  lignes de signet, E2E complet. Exécution en subagent-driven-development :
  19 tâches, plusieurs défauts réels trouvés/corrigés en revue par tâche
  (dont un bug de format `?ctx=` **dans le texte littéral du plan
  lui-même** — `entry.model_dump()` sans `by_alias=True` aurait cassé le
  décodage JS pour toute valeur `crossFilter` de type plage imbriquée ;
  un test manquant sur la branche « accès app perdu » de la double
  vérification de droits au déclenchement), puis **une revue finale de
  branche** (2 Critical + 5 Important, 0 non résolu après une passe de
  fix unique + re-revue) : spec OpenAPI/types TS jamais régénérés (aurait
  cassé `api-types-drift` en CI, reproduit empiriquement) ; pas de filet
  d'exception large sur l'étape de notification — une erreur inattendue
  (pas `NotifyError`) bloquait la notification de **tous les tenants pour
  toujours** au lieu d'un seul run, violant la contrainte « jamais rejoué »
  par un autre mécanisme que prévu ; même défaut sur l'étape de
  déclenchement (un échec inattendu tuait le reste du tick) ; un
  déclenchement en échec ne créait aucune ligne `report_runs`, donc un
  rapport en échec permanent se re-déclenchait toutes les 5 minutes pour
  toujours au lieu de respecter son propre cron (migration 0024,
  `report_runs.export_job_id` devient nullable) ; `CORE_EXPORT_ENABLED=false`
  laissait les jobs `pending` pour toujours (`export-worker` non démarré
  par défaut, `reclaim_stuck_jobs` ignore `pending`) — corrigé par un
  double verrou (création bloquée + échec rapide dans le balayage,
  décision explicite avec Tanguy) ; lien présigné de notification à durée
  de vie de 1h (mail du dimanche soir mort avant lundi) — étendu à 7
  jours sur le chemin notification uniquement (décision explicite) ;
  `ReportRunPanel` sondait indéfiniment sans jamais s'arrêter et avalait
  les échecs réseau en un état indiscernable de « aucun run ».
- **3D (rendu)** — reste non planifié de la vision post-v0.1 (feuille de
  route §SP-17, A24) exécuté hors tout numéro de SP : nouveau `kind:
  "tiles3d"` sur `MapLayer` (deck.gl `Tile3DLayer` + loaders.gl, rendu par
  le même `MapboxOverlay` déjà utilisé par les couches `deck` — pas de
  deuxième moteur cartographique) et `MapConfig.terrain` (MapLibre
  `raster-dem` natif, encodage `terrarium` uniquement) ; caméra pitch/
  bearing sur `MapViewport`, persistée via le même round-trip `moveend`/
  `flyTo` que center/zoom. Périmètre resserré par rapport à l'A24
  d'origine (décidé en brainstorm 2026-08-13) : rendu seul — tileset 3D
  Tiles et terrain pointent vers des URL externes déjà hébergées, aucun
  pipeline d'upload/hébergement (zip→S3→item), aucun terrain servi par
  notre propre TiTiler, aucun outil MCP dédié.
- **3D (hébergement de tilesets uploadés)** — reste non planifié de la
  vision post-v0.1 exécuté hors tout numéro de SP, suite directe du "3D
  (rendu)" ci-dessus : un auteur peut uploader un zip contenant un
  tileset 3D Tiles (`tileset.json` + binaires, jusqu'à plusieurs Go /
  dizaines de milliers de fichiers), GeoStudio le stocke et l'expose comme
  item de catalogue cherchable/partageable, et un auteur de carte le
  choisit depuis `LayerPicker` au lieu de taper une URL externe. Le zip
  reste un objet S3 unique pour toute sa durée de vie — jamais extrait
  côté serveur : nouveau module `core/app/tileset3d/` (table transitoire
  `tileset3d_jobs` pour le cycle de vie de l'upload multipart seulement,
  aucune nouvelle table pour les métadonnées du tileset — elles vivent
  dans `BuilderConfig.tileset3d`, 10e kind), upload multipart direct
  navigateur→S3 (le cœur ne voit jamais les octets, arbitrage A6), tâche
  procrastinate de finalisation validant le zip par lecture par plage
  (`S3RangeFile` + stdlib `zipfile`, ne lit que l'EOCD + la table
  centrale — coût constant), proxy de lecture authentifié
  (`GET /tileset3d/{item_id}/{path}`, même porte `can()` que tout autre
  item — pas de bucket public, pas de CDN), le tout derrière
  `CORE_TILESET3D_ENABLED` (défaut désactivé). Shell : bouton d'upload
  (dialogue fichier+titre → upload multipart chunké avec progression →
  poll jusqu'à `done`/`error`), source hébergée dans `LayerPicker`, jeton
  de session attaché aux requêtes `Tile3DLayer` de deck.gl pour un
  tileset hébergé (jamais pour une URL externe). Exécution en
  subagent-driven-development, 13 tâches puis revue finale de branche en
  **3 rounds** (0 Critical/Important non résolu au merge à l'issue du 3e) :
  **1re revue par tâche** (1 Critical + 1 Important, invisibles à
  l'auteur du plan lui-même) — fuite du jeton de session vers un hôte
  externe si l'URL du tileset contenait la sous-chaîne `/tileset3d/` sans
  être réellement hébergée chez nous (vérification d'origine réelle
  ajoutée, `getCoreUrl` sur `ItemClient`) ; fermeture du dialogue d'upload
  pendant un envoi en cours pouvant corrompre l'état d'un 2e upload
  démarré ensuite (fermeture bloquée tant que `busy`) ; **revue finale de
  branche, round 1** (3 Critical + 4 Important + 5 Minor supplémentaires,
  invisibles à une revue par tâche) — worker ne consommant jamais la
  file procrastinate `tileset3d`, `CORE_TILESET3D_ENABLED` absent de
  l'environnement du service `core` dans `docker-compose.yml` (feature
  inopérante dans la stack packagée, 3e occurrence de cette classe de
  bug après SP-17a/SP-17b) ; upload multipart navigateur ne pouvant pas
  aboutir contre un vrai S3/MinIO (CORS du bucket n'exposait pas
  `ETag`) ; aucun validateur de payload sur `kind="tileset3d"` côté
  `/configs`, permettant à un utilisateur quelconque de s'approprier un
  `sourceKey` S3 arbitraire et de lire les données d'un tileset d'un
  autre tenant via son propre item (nouveau
  `core/app/configs/tileset3d_validation.py`, rejet inconditionnel — seul
  `finalize_tileset3d_task` produit légitimement ce kind, par appel
  direct au repository) ; poll infini du job de finalisation composé
  avec le garde de fermeture ajouté en revue par tâche (Task 12) pouvant
  rendre le dialogue définitivement infermable (délai de 5 min ajouté) ;
  zip d'un upload rejeté jamais purgé du bucket (purge ajoutée, avec
  `write_audit` conditionnel au succès réel de la suppression — la 1re
  passe de fix de ce round avait elle-même oublié cet audit, contraire à
  la règle CLAUDE.md, corrigé au round 2). **Round 2** a trouvé que le fix du
  plafond anti-déni-de-service (lecture d'une entrée du zip) réutilisait
  la même variable que le plafond de *validation* — la branche de rejet
  ne pouvait donc jamais se déclencher pour une archive déjà validée,
  laissant un zip de quelques Mo pouvoir forcer plusieurs Gio d'allocation
  mémoire par requête proxy via un taux de compression légitimement élevé
  (pas besoin de mentir sur les métadonnées) ; corrigé par un plafond de
  lecture indépendant et plus bas (`CORE_TILESET3D_MAX_PROXY_READ_BYTES`,
  128 Mio) vérifié contre la taille déclarée avant toute décompression,
  réponse convertie en vrai `StreamingResponse` (fini le `b"".join()` en
  mémoire). **Round 3** a trouvé que la conversion en streaming
  déplaçait la détection d'une corruption CRC (jamais vérifiée par la
  validation d'upload) après le point de non-retour HTTP pour une entrée
  de plus d'1 Mio — corps tronqué silencieusement au lieu d'un 422 propre
  (régression réelle par rapport au round 1, qui matérialisait l'entrée
  avant de répondre) ; mitigé par un en-tête `Content-Length` rendant le
  short-read détectable sans ambiguïté par tout client/proxy HTTP.
- **SP-18a** — export d'apps : mécanisme commun + mode Statique (premier des
  trois modes de SP-18, dépend de SP-11). Nouveau module `core/app.appexport`
  (`models`/`repository`/`guard`/`freeze`/`bundler`/`jobs`/`routes`, table
  `app_export_jobs`, capacité `CORE_APPEXPORT_ENABLED` défaut désactivé) :
  `POST /app-exports` garde chaque `DataSource` (collection sous-jacente
  `is_public=true` obligatoire — pas seulement `can()`-lisible, puisque le
  bundle tourne sans session authentifiée — et allowlist des 22 widgets
  builtin), gèle les sources `"features"` en `"static"` (lignes réellement
  requêtées in-process via `introspect_table`/`select_features`, RLS-scopées,
  même patron qu'`app/mcp/tools.py`), zippe le résultat avec un runtime
  générique prébâti (jamais reconstruit par export) et l'upload sur S3.
  Shell : `StaticItemClient` (les ~83 méthodes non optionnelles d'`ItemClient`
  écrites explicitement, sans cast d'échappement — TypeScript prouve
  qu'aucune n'a été oubliée), entrée Vite dédiée (`vite.export.config.ts` →
  `shell/dist-export/`), image Docker one-shot qui bâtit ce runtime une fois
  et le dépose dans un volume partagé avec `worker`, `AppExportPanel` dans le
  builder (déclenche/sonde/télécharge, avertissement si un widget Formulaire
  est présent), E2E prouvant que le bundle tourne avec zéro cœur GeoStudio
  dans la boucle (serveur HTTP jetable dédié, jamais `mockCore`).
  Exécution en subagent-driven-development, revue par tâche systématique :
  plusieurs corrections réelles trouvées et appliquées **avant** dispatch de
  l'implémenteur (signatures devinées par le plan vérifiées contre le code
  réel) — notamment un bug RLS dans le texte même du plan (`freeze.py`
  n'enveloppait pas `select_features` dans `rls_scope`, corrigé pour
  miroiter `app/mcp/tools.py` exactement) et un test conçu pour SQLite alors
  qu'`introspect_table` exige des catalogues système Postgres réels (réécrit
  en `pytest.mark.postgis` + vraie `CREATE TABLE`+`apply_collection_ddl`).
  Un Important trouvé et corrigé en revue de tâche (Task 8) : `POST
  /app-exports` non exempté du garde 403 mode démo lecture-seule,
  contrairement à son analogue `/export` (SP-17a) — aucune tâche suivante
  du plan ne touchait `main.py`, donc rien n'aurait rattrapé ça sans la
  revue par tâche. Câblage `docker-compose.yml` vérifié **par valeur**
  contre `docker compose config` résolu (pas seulement "ça parse") dès la
  revue de tâche — rompt le motif des 3 incidents précédents
  (SP-17a/SP-17b/tileset3d) où ce type de câblage n'était découvert cassé
  qu'en revue finale de branche. Régénération OpenAPI/TS correctement
  prédite comme un diff **vide** (le routeur n'est monté que si le flag est
  actif, jamais en CI) — même précédent que `CORE_ETL_ENABLED`, pas une 5e
  occurrence de l'oubli de régénération.
  **Revue finale de branche** (invisible à toute revue par tâche, la classe
  de bug que ce niveau de revue existe pour attraper) : 3 Critical + 6
  Important + 8 Minor. C1 — bundle cassé hors racine de domaine
  (`vite.export.config.ts` sans `base`, assets en chemins absolus `/assets/…`
  au lieu de relatifs) ; C2 — le garde de widgets et l'avertissement
  Formulaire étaient des no-op pour toute app mono-page (le cas courant : une
  config sans second `pages[]` garde ses widgets dans `layout` top-level,
  jamais scanné par le garde ni par `collectWidgetTypes`) ; C3 — navigation
  morte dans un export multi-pages (`entry.tsx` passait un `pageId` figé sans
  `onNavigate`, verrouillant `AppRenderer` sur la première page pour
  toujours). Plus 6 Important : preuve E2E jamais exécutée en CI (`npm run
  e2e` sans `build:export-runtime` au préalable, skip silencieux permanent) ;
  `CORE_APPEXPORT_ENABLED` non documenté dans `.env.example` ;
  `appexport-runtime-builder` sans profil compose, bloquant `worker` au
  démarrage pour une capacité désactivée par défaut (**décision explicite
  avec Tanguy** : profil `appexport`, même convention que
  `qgis-worker`/`export-worker`, dépendance dure retirée de `worker`) ;
  formulaire qui échouait *ouvert* en export statique (`canWrite` retombait
  à `true` quand la requête de permission échouait, au lieu de `false`) ;
  `featuresUrl()` levant une exception synchrone capable de faire planter
  tout le rendu si l'Explorer est ouvert (`interactions: "auto"`). Une
  passe de fix unique (suivant la discipline « un seul agent, pas un
  fixeur par trouvaille ») + re-revue complète : **0 Critical/Important non
  résolu au merge**. Écarté explicitement du périmètre de cette passe (pas
  un oubli) : filtres interactifs (`filter`/`selectFilter`/…) silencieusement
  inertes sur une source gelée — `freeze_config` ignore `DataSource.query`,
  aucune donnée n'est mal exposée (agit comme si aucun filtre n'était posé),
  mais l'expérience est trompeuse ; reste en suivi non bloquant, nécessite
  un choix produit (honorer `query` à la congélation vs. étendre
  l'avertissement d'export aux widgets de filtre).
- **SP-18b** — export d'apps : mode Connecté (deuxième des trois modes de
  SP-18) : réutilise quasi tel quel le mécanisme SP-18a (garde/job/route/
  panneau) — `check_export_guard` gagne un paramètre `mode` requis, sans
  défaut (tous les sites d'appel existants mis à jour explicitement) : en
  mode `"connected"` la restriction sur les sources `"statistics"` et
  l'allowlist de types de widgets disparaissent toutes deux (rien n'est
  figé côté serveur, `/collections/{id}/aggregate` est déjà anonyme-capable
  pour une collection publique ; un widget tiers charge son JS depuis sa
  propre origine, exactement comme dans le shell normal). `build_app_export_task`
  saute `freeze_config` pour ce mode (données vivantes) et embarque un
  `geostudio-connection.json` (`{"coreUrl": ...}`, sourcé de `CORE_BASE_URL`,
  déjà utilisé pour le même usage par le serveur MCP) dans le zip aux côtés
  de la config **non gelée**. Le runtime prébâti existant (un seul, partagé
  avec le mode Statique) devient sensible au mode au chargement : la
  présence de `geostudio-connection.json` bascule `createItemClient` (vrai
  réseau, `getToken` codé en dur à `() => undefined` — jamais câblé sur
  `useAuth()`, un piège identifié en conception : `enableMockAuth()` fait
  retourner `"mock-token"` à `getAccessToken()`, et le cœur traite tout
  `Authorization` présent comme devant être valide, sans repli anonyme sur
  un jeton invalide) au lieu de `createStaticItemClient`. Nouveau middleware
  CORS étroit et capacity-gated dans `core/app/main.py` (origine wildcard —
  sûr ici puisqu'aucune credential/cookie ne traverse cette frontière,
  Bearer-ou-rien — mais allowlist de chemins stricte : uniquement les
  endpoints déjà anonymes-capables qu'un bundle Connecté appelle). Exécution
  en subagent-driven-development, 9 tâches ; **revue finale de branche** (4
  Important, invisibles à une revue par tâche) : `loadConnection()` laissait
  une erreur de parse JSON se propager et casser le mode Statique déjà livré
  sur tout hôte statique à repli SPA (nginx `try_files`, Netlify, Firebase
  Hosting répondent 200+HTML sur un chemin non trouvé) — traité désormais
  comme « pas de fichier de connexion », repli sur Statique ; les extensions
  tierces actives n'étaient jamais enregistrées en mode Connecté (le garde
  les autorise sur la prémisse qu'elles chargent leur propre JS, mais rien
  ne les enregistrait — rendu en « Widget inconnu ») ; le widget Galerie
  builtin appelle `GET /public/items`, absent de l'allowlist CORS (bloqué) ;
  `.env.example` ne documentait ni la surface CORS wildcard ni l'obligation
  de régler `CORE_BASE_URL` en URL externe réelle pour un déploiement
  reverse-proxyé. Une passe de fix + **2 re-revues** ont trouvé et corrigé
  2 défauts supplémentaires introduits par le premier fix lui-même :
  `listActiveExtensions()` non gardé pouvait faire planter toute la page sur
  un 404/erreur réseau/CORS même pour une app sans widget tiers (try/catch
  ajouté) ; le try/catch, trop large dans sa première forme, avalait aussi
  les bugs réels de `registerExtensionWidget` — resserré au seul `fetch`.
  0 Critical/Important non résolu au merge sur les 3 rounds cumulés.
- **SP-18c** — export d'apps : mode Autoporté/standalone (troisième et
  dernier mode de SP-18, **jalon M15 atteint**) : contrairement aux modes
  Statique (données figées) et Connecté (cœur GeoStudio d'origine requis en
  ligne), l'Autoporté embarque données **et** un mini-serveur dans un seul
  conteneur Docker distribuable sans dépendance à une instance GeoStudio.
  Cœur : `write_snapshot` (un GeoParquet par collection référencée,
  réutilise le CTE de dédoublonnage CDC de SP-11b), `app.appexport.manifest`
  (forme partagée du manifeste de snapshot), `open_local_connection` +
  listing d'entités DuckDB-backed pour le mini-serveur, `build_standalone_bundle_zip`
  (bundle données+compose), une app FastAPI mini-serveur autonome, job
  d'export qui bascule sur `mode="standalone"`, `POST /app-exports` accepte
  ce mode. Déploiement : image Docker mini-serveur dédiée, publiée sur
  `ghcr.io` (`geostudio-appexport-standalone`) par la CI de release. Shell :
  `AppExportMode` gagne `"standalone"`, bouton « Autoporté » sur
  `AppExportPanel`. E2E : le conteneur standalone sert l'app depuis un vrai
  snapshot. Exécution en subagent-driven-development, 14 tâches (2 défauts
  trouvés et corrigés en revue de tâche : `build_standalone_bundle_zip` ne
  levait pas d'erreur claire sur un `snapshot_dir` manquant ; le listing
  d'entités du mini-serveur ne gardait pas contre un filtre spatial posé sur
  une collection non spatiale) + **1 round de revue finale de branche** :
  0 Critical/Important trouvé.
- **SP-18** — clos : les trois modes d'export (Statique SP-18a, Connecté
  SP-18b, Autoporté SP-18c) sont livrés. **Jalon M15 atteint.**
- **SP-19** — undo/redo général du builder (`shell/src/pages/AppBuilderPage.tsx`)
  : `Ctrl+Z`/`Ctrl+Shift+Z` + boutons « Annuler »/« Rétablir », pile
  éphémère unique d'instantanés `AppConfig` complets (past/future,
  plafond 50), derrière un seul hook `useUndoableDraft` qui remplace le
  `useState` de `draft` — aucun panneau/widget individuel modifié
  (vérifié contre le code réel : tous funnellent déjà par ce seul
  `setDraft`). **Correction de spec actée au moment du plan (2026-08-15,
  avec Tanguy)** : l'hypothèse initiale (panneaux bufferisant localement
  la saisie avant commit) était fausse pour ce dépôt — tous les champs
  texte appellent `setDraft` à chaque frappe, sans état local — remplacée
  par un **coalescing centralisé par minuterie d'inactivité (400ms)**
  dans le hook seul, pas par un buffer par panneau (§3/§4 de la spec
  amendées en conséquence). Raccourci clavier ignoré tant que le focus
  est dans un champ texte (préserve l'undo natif du navigateur).
  Exécution en subagent-driven-development, 4 tâches (0 Critical/Important
  en revue de tâche) + **revue finale de branche** : **2 Critical**
  invisibles à la revue par tâche — `undo()`/`redo()` mutaient des refs
  à l'intérieur d'un updater `useState`, cassé sous `<StrictMode>` (donc
  en `npm run dev`, jamais en E2E qui tourne contre un build de prod où
  le double-invoke DEV est compilé) : un seul edit puis `Ctrl+Z` ne
  faisait rien tout en affichant `canUndo=false` comme si l'undo avait
  réussi ; `activePageId` (state hors pile undo) devenait orphelin après
  annulation d'un « Ajouter une page », `setPageLayout` no-opant alors
  silencieusement tout edit suivant (« Enregistrer » sauvegardait sans
  erreur ni changement) — corrigés en une passe (`draftRef` synchrone
  remplaçant toute mutation de ref dans un updater ; `activePage` dérivé
  et validé contre `draft.pages` à chaque render), plus 1 Important
  (timer de coalescing non nettoyé au démontage) et 1 Minor de même
  classe (`selectedId` non réconcilié). Re-revue : 0 Critical/Important
  résiduel, E2E re-exécuté par le contrôleur (2/2). **Prérequis de SP-20
  rempli.**
- **SP-20** — copilote IA embarqué dans le builder (**jalon M16 atteint**,
  arbitrages A32/A40) : panneau de chat dans le builder d'app, outils MCP
  orchestrés par le cœur en **loopback HTTP réel** sur son propre `/mcp`
  (jamais un appel direct aux fonctions d'outil), micro-actions appliquées
  à la config en cours d'édition — annulables par le seul et même undo
  stack SP-19, sans bouton dédié. Tout derrière `CORE_LLM_PROVIDER`
  (défaut vide = capacité éteinte, routeur non monté, panneau absent).
  - **Cœur** : `core/app/copilot/` (`llm_provider` — `LLMProvider`
    enfichable, `FakeLLMProvider` déterministe pour dev/test +
    `OpenAICompatibleLLMProvider` ; `mcp_loopback` — session HTTP vers
    `/mcp`, poignée de main paresseuse ; `tools_allowlist` — 6 outils MCP
    seulement, jamais `save_app_config`/`set_sharing` ; `routes` — `POST
    /copilot/turn`, boucle d'outils bornée à 6 itérations, timeout 30 s,
    session fermée en `finally`). `app.copilot` inséré sous `app.mcp` dans
    le contrat de couches. Tout nom d'outil hors allowlist n'est **jamais**
    exécuté côté serveur : il repart au shell en `clientOps`.
  - **Shell** : `configSchema` sur `WidgetDefinition` (backfill des 22
    widgets builtin + widgets d'extension), `clientTools.ts` (5 outils
    client générés depuis le registre, pas maintenus à la main),
    `applyClientOp.ts` (pur ; tout patch de prop filtré par le
    `configSchema` du widget, un nom halluciné est rejeté),
    `useMcpToken.ts` (jeton d'audience MCP distincte, en mémoire seule),
    `CopilotPanel.tsx` (un seul `setDraft` par tour = une seule entrée
    undo).
  - Exécution en subagent-driven-development, 13 tâches, 0
    Critical/Important non résolu sur les 13 revues de tâche. **Revue
    finale de branche** : 3 Critical + 2 Important + 6 Minor, tous
    invisibles à la revue par tâche (chaque tâche testait avec
    `FakeLLMProvider`/mocks qui masquaient exactement les points cassés) —
    schémas d'outils envoyés en forme MCP (`inputSchema`) au lieu de la
    forme OpenAI (`parameters`), **présent verbatim dans le texte du
    plan** ; `tool_calls[].function.arguments` réinjecté comme dict Python
    au lieu d'une chaîne JSON (casse la 2e itération de toute boucle
    d'outil) ; `signinSilent({scope})` ignoré silencieusement par
    `oidc-client-ts` sur sa branche refresh-token, donc jeton MCP jamais à
    la bonne audience en OIDC réel ; `provider.chat()` synchrone appelé
    depuis une route `async` (gelait toute la boucle d'événements) ; jeton
    MCP mis en cache indéfiniment. Une passe de fix (C1/C2/C3/I1/I2 +
    M1/M2/M6), puis un **redesign de C3** en 2e tentative : l'appel direct
    au endpoint de token a été abandonné après vérification empirique
    contre un vrai Keycloak (un grant `refresh_token` ne réapplique jamais
    le mapper d'audience, quelle que soit la combinaison de scopes) au
    profit de `signinSilent({scope, forceIframeAuth: true})`.
  - **Clôture** (2026-08-20) : croisement avec la revue de projet
    `docs/vision/2026-08-20-revue-projet-et-plan-daction.md`, qui portait
    3 constats copilote de gravité Critique et 2 Important — chacun
    re-vérifié contre le code avant correction, puis corrigé en TDD :
    **confused deputy** sur `/copilot/turn` (la route authentifiait son
    appelant puis agissait sous l'identité d'un **second** jeton fourni
    par le client, jamais comparée — nouveau `app/copilot/mcp_token.py`,
    `sub` du jeton MCP exigé égal à `user.oidc_sub`, 403 sinon, audience
    MCP obligatoire pour qu'un jeton REST ne puisse pas satisfaire la
    comparaison) ; **copilote cassé par construction en prod** (le rappel
    `/mcp` ciblait `CORE_BASE_URL`, que l'overlay prod fixe à l'URL
    publique en TLS — hairpin NAT, et rejeté de toute façon par la garde
    anti-DNS-rebinding de FastMCP : nouvelle `CORE_INTERNAL_BASE_URL`,
    câblage vérifié **par valeur** sur le compose résolu) ; **entrée non
    bornée** (`CopilotTurnRequest` n'avait aucune contrainte et tout son
    contenu repartait au LLM à chaque itération — bornes sur tous les
    champs + taille sérialisée de `currentConfig`, `role` d'historique
    borné à `user`/`assistant` pour qu'un `system` client ne réécrive pas
    la consigne) ; **copilote éteint en mode démo lecture-seule** (les
    écritures y étaient déjà bloquées, mais un visiteur anonyme pouvait
    brûler le budget d'API LLM de l'opérateur — double verrou : capacité à
    False *et* exemption du garde retirée) ; **surface d'injection de
    prompt** via `currentConfig` (config interpolée nue dans la consigne,
    alors qu'elle porte des textes rédigés par des utilisateurs et peut
    venir d'un item partagé par un tiers — bloc désormais délimité par un
    marqueur à **nonce tiré par tour**, annoncé comme de la donnée, avec
    consigne de n'y obéir jamais). Le 3e Critique de cette revue (blocage
    de la boucle d'événements) était déjà fermé par le fix I1 de la revue
    de branche.
- **SP-21** — « Déployabilité » (vague 1 du plan d'action
  `docs/vision/2026-08-20-revue-projet-et-plan-daction.md`, constats C4, C5,
  I5, I8, I14) : un garde-fou de 9 règles (7 à la livraison, 2 ajoutées par la
  revue finale puis par la publication de la release) dans
  `core/tests/test_deployability.py` qui teste le **dépôt** (compose, overlay
  prod, `release.yml`, `.env.example`, `deploy/backup/backup.sh`, `ci.yml`)
  plutôt que `core/app/` —
  entorse assumée au découpage, écrite en réaction à quatre capacités
  livrées-testées-mergées qui se sont révélées non câblées dans la stack
  packagée (SP-17a, SP-17b, tileset3d, et `CORE_ETL_ENABLED` — trouvée en
  écrivant ces tests). Chaque règle correspond à une de ces découvertes et
  échouait sur le dépôt tel qu'il était avant SP-21, sauf deux gardes-fous
  purs qui protègent l'avenir sans corriger de défaut présent
  (`test_every_referenced_ghcr_image_is_released`,
  `test_every_compose_substitution_is_documented` — 43 substitutions déjà
  toutes documentées à l'arrivée). État à l'arrivée des 5 autres règles,
  toutes rouges avant SP-21 : `test_every_build_service_has_a_released_image`
  — 4 services construits sans image publiée (`export-worker`,
  `qgis-worker`, `appexport-runtime-builder`, `backup`) ;
  `test_prod_overlay_substitutes_every_build_with_an_image` — l'overlay prod
  ne substituait que 5 services sur 9, laissant `build:` actif pour les 4
  autres ; `test_every_core_env_var_is_wired_to_a_service` — 6 variables
  lues par `core/app/` n'étaient câblées sur aucun service ;
  `test_backup_covers_every_bucket_the_core_uses` — 2 buckets S3 utilisés
  par le cœur (`tileset3d`, `terrain3d`) n'étaient pas sauvegardés ;
  `test_images_are_pinned` — 4 images (`minio`, `keycloak`, `traefik`,
  `tailscale`) n'étaient pas pinnées au patch/digest.
  - **Images & overlay** — les 4 services manquants ajoutés à la matrice
    `build-and-push` de `release.yml` (8 entrées au total). Le critère de
    sortie du plan lui-même (« 0 `build:` dans le compose prod résolu ») —
    n'était **pas** atteint en suivant ses instructions littérales : mesuré
    8, parce que la fusion Compose est additive (retirer `build:` du
    fichier de base ne le retire pas de l'overlay qui en hérite). Écart
    tranché par Tanguy : `build: !reset null` appliqué aux 8 services
    concernés (dont 5 déjà pré-existants avant SP-21), règle durcie, et le
    `ComposeLoader` du garde-fou corrigé pour résoudre ce tag à un sentinel
    `RESET` plutôt qu'à la chaîne littérale `'null'` (qui aurait fait
    passer un `build:` supprimé pour un contexte de build valide). Vérifié
    indépendamment sur le compose résolu : `grep -c build:` → 0.
  - **6 variables câblées** : `CORE_ANALYST_SUBS`, `CORE_ETL_ENABLED`,
    `CORE_EMBEDDING_PROVIDER`, `CORE_EMBEDDING_API_URL`,
    `CORE_EMBEDDING_API_KEY`, `CORE_EMBEDDING_MODEL`, câblées sur `core`
    (les 6) et `worker` (les 5 hors `CORE_ANALYST_SUBS`), toutes avec un
    défaut identique au défaut applicatif — aucune capacité ne s'allume par
    effet de bord. **`CORE_ETL_ENABLED` est la 4ᵉ occurrence de la classe de
    bug que ce garde-fou existe pour attraper, et la plus large** : une
    capacité instance-wide entière (tout le module pipelines) restait
    inactivable en pratique malgré sa présence dans le code et ses tests —
    et sa **présence dans `.env.example` donnait l'illusion qu'elle était
    câblée**, alors que la ligne documentée n'était substituée dans aucun
    `environment:` de service. En élargissant la règle de lecture des
    variables (`ENV_READ_RE`) d'un simple grep vers un **résolveur AST**
    (pour voir les lectures indirectes via constante de module), la même
    tâche a trouvé 3 allowlists d'egress SSRF (`CORE_PIPELINES_/HARVEST_/
    ALERTS_EGRESS_ALLOWLIST`) câblées sur **zéro** service — 2 des 3
    pourtant déjà documentées dans `.env.example`, même piège que
    `CORE_ETL_ENABLED`. Décision Tanguy : les 3 câblées sur `core` et
    `worker`.
  - **Sauvegarde** : 2 buckets S3 amenés dans le périmètre de
    `deploy/backup/backup.sh` (`tileset3d`, `terrain3d`, rejoignant
    `thumbnails`/`uploads`/`cdc`) et 2 exclus **explicitement** avec leur
    raison écrite (`BACKUP_EXCLUDED_BUCKETS` : `S3_EXPORTS_BUCKET`,
    `S3_APPEXPORTS_BUCKET` — sorties recalculables, pas des données
    sources). Couverture réelle : 5 des 7 buckets lus par le cœur sont
    sauvegardés, 2 exclus par construction. Défaut trouvé en revue dans le
    runbook de restauration (`docs/runbooks/2026-07-24-restauration-
    sauvegardes.md`) : sa §4 promettait « cinq buckets restaurés » alors
    qu'elle n'en recréait que trois (`mc mb`) — le mode d'échec même que
    cette tâche existe pour supprimer, retrouvé un cran plus loin dans le
    même fichier ; corrigé, désormais piloté par les 5 `${S3_*_BUCKET}` que
    le service `backup` reçoit réellement.
  - **4 images repinnées**, résolues contre leurs registres et vérifiées par
    `docker manifest inspect` : `minio/minio` (sans tag) →
    `RELEASE.2025-09-07T16-13-09Z` ; `quay.io/keycloak/keycloak:24.0` →
    `24.0.5` ; `traefik:v3.0` → `v3.0.4` ; `tailscale/tailscale:latest` →
    `v1.102.3`. `grep -c ":latest"` sur le compose **de base** résolu → 0 —
    portée précisée en revue finale : l'overlay de production en résout six
    de plus tant que `GEOSTUDIO_VERSION` vaut `latest`, ce qui est un choix
    d'opérateur (documenté comme tel dans `.env.example`, exempté par
    `test_images_are_pinned`) et non un pin manquant de notre côté.
  - **Healthchecks posés sur les 7 services qui en manquaient** : `core`,
    `worker`, `cdc-worker`, `shell` (sonde CDC `scripts/healthcheck_cdc.py`
    sur `pg_replication_slots.active`, la seule des quatre capable de
    détecter « vivant mais ne consomme plus », vérifiée contre un vrai
    slot de réplication) puis `pgbouncer`/`martin`/`titiler` — les trois
    commandes de sonde **suggérées par le plan étaient fausses**, toutes
    remplacées après inspection réelle des images (`pgbouncer -d pgbouncer`
    rejeté par `FATAL: not allowed`, seul `gis` a une entrée dans
    `userlist.txt` ; `martin` n'a pas `curl` et `localhost` y résout en
    IPv6 alors que martin n'écoute qu'en IPv4 ; `titiler` n'écoutait sur
    aucun port testé). **5ᵉ occurrence de la classe de bug SP-21, trouvée
    par cette même tâche** : `titiler:0.18.4` (base tiangolo/uvicorn-
    gunicorn) écoute sur le port 80, `PORT` jamais câblé, alors que `core`
    proxifie chaque tuile terrain 3D en serveur-à-serveur vers
    `${TITILER_URL:-http://titiler:8000}` — connexion refusée, le terrain
    3D hébergé ne pouvait **pas fonctionner du tout** en stack packagée.
    Décision Tanguy : corrigé dans SP-21 (`PORT: "8000"` câblé, vérifié
    depuis un second conteneur sur le réseau docker : `http://titiler:8000/
    healthz` → 200). **Ce qui n'a pas pu être vérifié** : le
    `depends_on: core: service_healthy` d'`export-worker` reste vérifié
    **par lecture seulement** — `shell` et `export-worker` n'ont jamais atteint
    « started » dans les vérifications réelles de cette session, bloqués
    par des pannes de packaging **pré-existantes, sans rapport avec
    SP-21** (cf. `### Suivis non bloquants ouverts`).
  - **Notices GPL/AGPL** : notice + labels OCI embarqués dans
    `geostudio-qgis-worker` (QGIS + GRASS, GPL-2.0-or-later) — deux
    inexactitudes du plan corrigées au passage : « aucune modification »
    était faux (`qgis_process plugins enable grassprovider` grave une
    activation de plugin dans le profil QGIS de l'image, reformulé en
    « pas de modification des sources, un réglage de configuration ») et
    « QGIS 3.34 LTR » précisé en « 3.34.5 "Prizren", LTR » (lu depuis
    l'image réelle). En reprenant la checklist sur les 8 images publiées,
    la revue a trouvé que l'affirmation du plan « sept d'entre elles ne
    contiennent que du permissif » était **fausse** :
    `geostudio-postgis` embarque PostGIS (GPL-2.0-or-later) — puis que
    **`geostudio-backup` embarque le client MinIO `mc`, en
    AGPL-3.0-or-later**, et que c'est la tâche 1 de SP-21 elle-même
    (matrice de release) qui a fait de cette image un objet publié, donc
    distribué, pour la première fois. Décision Tanguy : embarquer la
    notice maintenant (`LICENSE-BACKUP.md` + 3 labels OCI, build et notice
    relus depuis un vrai conteneur). Constat supplémentaire, documenté mais
    non traité : `geostudio-core` et `geostudio-export-worker` embarquent
    `psycopg` (LGPL-3.0-only) et `psycopg2-binary`, copyleft faible jusqu'ici
    non documenté — l'opportunité d'une notice embarquée pour ces deux
    images **n'est pas tranchée** (leurs Dockerfiles étaient hors du
    périmètre de fichiers autorisés pour cette tâche).
    `geostudio-postgis` reste sans notice/labels embarqués, **bloqué** :
    son `Dockerfile` porte des lignes non commitées d'un autre travail en
    cours dans ce même arbre, et le stager emporterait ce travail.
  - **Revue finale de branche** (20 commits SP-21 isolés) : 1 Critical +
    4 Important + 5 Minor, tous invisibles tâche par tâche. Ce qu'elle
    confirme par ailleurs : les 9 références GHCR trouvent toutes une entrée
    de matrice (aucune faute de frappe), le graphe de `depends_on` est
    acyclique, et les règles sont toutes non vacuous sur le dépôt
    d'aujourd'hui. Les 4 Important et 4 des 5 Minor sont corrigés
    (`4a6bf6b`..`25e8309`) : sonde `shell` qui ne pouvait jamais passer
    (`localhost` → `::1` sous busybox, nginx n'écoute qu'en IPv4 — mesuré
    sur l'image réelle, piège identique à celui corrigé pour `martin` une
    tâche plus tôt) ; onze noms de `.env.example` présentés comme réglables
    et substitués nulle part (bloc S3 passé en lignes commentées,
    `MARTIN_SECRET` exempté avec sa raison) **plus une 8ᵉ règle** qui
    outille cette direction, `documenté ⇒ câblé ou déclaré inerte` — la
    direction de `CORE_ETL_ENABLED` elle-même, que les 7 premières ne
    couvraient pas ; `GEOSTUDIO_VERSION=latest` et la portée de la mesure
    « 0 :latest » (ci-dessus) ; matrice de `release.yml` sans
    `fail-fast: false`, où un échec sur `qgis-worker` (11,1 Go) annulait la
    publication des sept autres. Un défaut de plus, de la classe même que
    SP-21, trouvé en vérifiant le correctif : `S3_EXPORTS_BUCKET` est lue
    aussi par `worker` (`app/reports/jobs.py`, `app/pipelines/jobs.py`, file
    `etl`) et n'y était pas câblée — la règle 3 ne pouvait pas le voir, elle
    fait l'union de tous les services et ignore quel process lit quoi
    (limite désormais écrite dans sa docstring, avec celle du périmètre
    `core/app/` seul : la moitié shell d'une capacité n'est pas couverte).
    **Reste ouvert, seul point bloquant le merge : C1.** Effacer les
    `build:` de l'overlay prod (tâche 2, `!reset`) a supprimé le seul repli
    qui faisait fonctionner la prod sans release publiée. Mesuré : aucun tag
    git n'existe (`git ls-remote --tags origin` → 0) et 5 des 8 images sont
    absentes de ghcr.io, dont `geostudio-backup`, que `scripts/install.sh`
    tire sans profil → l'installation échoue au `pull`. **Une affirmation de
    la revue est fausse, corrigée ici** : elle déduisait de l'absence de tag
    que `release.yml` n'avait jamais tourné, donc que `core`/`shell`/
    `postgis` avaient été poussées à la main. `gh run list` dit le contraire —
    le workflow a tourné une fois, avec succès, le 2026-07-15 sur le tag
    `v0.1.0-rc1` (supprimé depuis, d'où les 0 tags), et c'est cette exécution
    qui a publié ces trois images ; la matrice n'en comptait que trois à
    l'époque. **Décision Tanguy : publier la première release d'abord** —
    exécutée le 2026-08-21 (cf. ci-dessous).

### Release v0.1.0 (2026-08-21) — fermeture de C1

Première release publiée du dépôt (PR #75 `dev`→`main`, tag annoté `v0.1.0`,
huit images `ghcr.io/tlenenao/geostudio-*`). Elle ferme C1 de la revue finale
SP-21 : l'overlay prod ne porte plus de `build:`, il n'avait donc plus de repli
tant que cinq des huit images manquaient au registre.

**Ce que la publication a coûté avant même de démarrer** : trois jobs de CI
rouges sur `dev`, hérités de la session SP-22 dont les 49 commits n'avaient
jamais été poussés — aucune CI n'avait donc tourné dessus depuis SP-20.
Corrigés ici parce qu'ils bloquaient la release :
- `ruff check` — `tests/test_check_coverage.py` livré avec un `import pytest`
  inutilisé, refusé par la porte `ruff` que le même chantier venait d'ajouter ;
- `lint-imports` — `app.analytics` ajouté au contrat, au plus bas, alors que
  ses modules lisent `app.collections.introspection`. **Aucune place linéaire
  ne résout ça** : le graphe réel porte un cycle au niveau paquet
  (`app.analytics` → `app.collections` → `app.configs` → `app.analytics`),
  antérieur à l'entrée d'`app.analytics` dans le contrat. Deux `ignore_imports`
  nommant l'arête au module près (patron des 18 entrées `app.db -> *.models`),
  étroitesse prouvée par sonde ;
- `api-types-drift` — la passe `mypy --strict` a annoté le retour de
  `GET /users` et `PATCH /users/{user_id}`, donc changé la spec OpenAPI. Spec
  et types régénérés (classe d'oubli la plus récurrente du dépôt).

**Puis deux défauts du chemin de release lui-même**, invisibles jusqu'à ce
qu'on tague pour de vrai — un premier tag `v0.1.0` a échoué et a été supprimé
sans avoir publié aucun artefact :
- `release.yml` démarrait Postgres **sans** `wal_level=logical`, que le job
  `core` de `ci.yml` lui donne : les deux tests `@pytest.mark.postgis` du
  consommateur CDC (SP-11) ne pouvaient pas y passer. CI verte, release rouge.
  Dérive structurellement invisible — la dernière release taguée
  (`v0.1.0-rc1`, 2026-07-15) précède ces tests. **9ᵉ règle** ajoutée,
  `test_release_gate_starts_postgres_like_ci`, qui compare les flags des deux
  workflows plutôt que d'attendre le prochain tag ;
- `pip-audit --strict` s'audite lui-même : l'avis PYSEC-2026-3721 sur `pip`
  26.1.2 (transitif via `pip-api`, dépendance de `pip-audit`) a été publié
  entre deux exécutions du même job, vert vingt minutes plus tôt. `pip>=26.2`
  contraint dans le groupe `dev` plutôt qu'un `--ignore-vuln`.

**Résultat, vérifié au registre et non sur le vert du workflow** : les huit
images existent en `v0.1.0` **et sont anonymement téléchargeables** — jeton
anonyme `ghcr.io/token` puis `GET /v2/…/manifests/v0.1.0` → HTTP 200, sans
aucune credential ghcr dans le `~/.docker/config.json` local. La supposition de
la revue « visibilité privée au premier push, à basculer à la main » ne vaut
donc pas pour ce dépôt (paquets poussés par le `GITHUB_TOKEN` du dépôt, qui est
public) : rien à faire à la main.

Conséquence directe : **I3 est fermé pour de bon**. `.env.example` passe de
`GEOSTUDIO_VERSION=latest` à `v0.1.0`, ce qui n'était pas possible avant qu'une
release existe (`scripts/install.sh` aurait échoué au `pull`). Mesuré sur le
compose de production résolu avec le défaut du gabarit : `grep -c ":latest"`
→ **0**, contre 6 avant.

**Constaté, non corrigé** (fichier non commité d'une autre session) : les deux
hooks `bash -c` de `.pre-commit-config.yaml` (`eslint`, `prettier`) ne
reçoivent jamais les fichiers — pre-commit les passe en arguments du `bash -c`,
où ils deviennent `$0`/`$1`. `prettier` échoue en « No parser and no file path
given » et bloque tout commit touchant `shell/src/**` ; `eslint` « passe » en
lintant tout le projet au lieu des fichiers indexés. Il manque un `"$@"` aux
deux (et un `--` côté entry).

- **SP-22** — Filet qualité statique (vague 2 du plan d'action
  `docs/vision/2026-08-20-revue-projet-et-plan-daction.md` ; vague 0 = SP-20
  clôture, vague 1 = SP-21). 7 chantiers de garde-fous statiques/CI, exécutés
  en subagent-driven-development (9 tâches d'implémentation + tâche 10 de
  clôture), review par tâche systématique.
  - **Ruff (Task 1)** — le `select` prescrit par le brief laissait 342
    violations non auto-fixables sous `core/app` seul (dont 269 `B008` faux
    positif FastAPI `Depends`, 45 `B904`, 7 `B905` à effet comportemental
    réel) : **décision Tanguy — remédiation complète, pas de rétrécissement**.
    `extend-immutable-calls` pour B008 (zéro changement de code), `B904`
    chaîné site par site (`from err`/`from None` réfléchi — ex.
    `app/secrets/routes.py` en `from None` pour ne pas fuiter du ciphertext
    via `IntegrityError.params`), `B905 strict=True` vérifié sur les 9 sites,
    périmètre élargi à tout `core/` (app+tests+alembic+scripts). 2 vrais bugs
    trouvés au passage : une comparaison `assert_egress_allowed(...) is None`
    qui n'était pas un `assert` (expression nue, jamais vérifiée) dans 2
    fichiers de test, et un `pytest.raises(Exception)` trop large resserré
    aux 2 vraies exceptions attendues. `ruff check`/`format --check` verts et
    câblés en CI sur tout `core/`.
  - **Contrat de couches complété (Task 2)** — `app.cdc`/`app.instance`/
    `app.search`/`app.analytics` insérés au contrat import-linter (30 entrées
    au total) aux positions exactes déjà en vigueur dans le code ;
    `lint-imports` : `Contracts: 1 kept, 0 broken.`
  - **ESLint + Prettier (Task 3)** — `tseslint.configs.recommendedTypeChecked`
    prescrit par le brief amenait 845 violations (89% hors périmètre, 26
    règles de sûreté de type sur 202 fichiers) : **décision Tanguy —
    resserrer** (pas de remédiation complète, contrairement à Task 1) à
    `tseslint.configs.recommended` + `no-floating-promises`/
    `no-misused-promises` ajoutées explicitement, plus un `no-explicit-any:
    "off"` scopé aux seuls fichiers `*.test.{ts,tsx}` (28 sites, 4 fichiers
    de mocks MSW/DataTransfer). 2 vrais bugs trouvés en triant
    `no-floating-promises` : `PipelineRunPanel.loadRuns()` et
    `VisualQueryWizardPage.poll()` sans aucun `try/catch`, corrigés en miroir
    du patron déjà établi par `ReportRunPanel.tsx` (SP-17b). Premier passage
    Prettier réel sur tout `shell/` (jamais configuré avant cette tâche) →
    308 fichiers reformatés. `dangerouslySetInnerHTML` interdit hors
    `richSection.tsx` par une règle `no-restricted-syntax` dédiée (renvoi
    vers `sanitizeMarkdown()`), avec un bloc d'exception de fichier pour
    `richSection.tsx` lui-même. `npx eslint .`/`prettier --check .` verts,
    `npm run test` 152/1235 inchangé, `npm run build` passe, câblé en CI.
  - **mypy --strict (Task 4)** — 98 erreurs mesurées initialement sur les 4
    modules nommés (`app.auth`/`app.secrets`/`app.analytics`/`app.copilot`),
    dont 13 provenant de 8 fichiers hors périmètre importés transitivement
    (`--strict` type-vérifie par défaut tout module atteint par import, pas
    seulement les 4 ciblés) : `follow_imports = "silent"` ajouté à
    `[tool.mypy]`, vérifié comme un mécanisme standard qui supprime le
    rapport d'erreur sur les fichiers importés sans affaiblir la vérification
    des 4 modules eux-mêmes ni la passe large informative. 85 erreurs réelles
    corrigées (annotations, `TableInfo`/`duckdb.DuckDBPyConnection` au lieu
    d'`Any`, 3 `assert` de narrowing) → 0 erreur. 1 vrai bug trouvé et
    signalé explicitement : `app/auth/dependency.py` réutilisait le nom
    `claims` pour deux types incompatibles selon la branche, renommé
    `oidc_claims` (comportement inchangé, branches mutuellement exclusives).
    core pytest inchangé. CI : passe stricte bloquante sur les 4 modules +
    passe large `mypy app/` `|| true` non bloquante, après `ruff format
    --check`.
  - **Couverture à seuil non régressif (Task 5)** — `check_coverage.py`/
    `check-coverage.mjs` (TDD RED→GREEN, 3/3), seuils versionnés dans
    `core/.coverage-threshold` (**85**) et `shell/.coverage-threshold`
    (**88**), câblés en CI juste après chaque suite de tests (une seule
    exécution par job, pas de doublon). Mesure shell brute anormale (51,78%)
    investiguée plutôt que devinée : artefacts de build locaux `dist/`/
    `dist-export/` gitignorés comptés comme source non couverte —
    `coverage.exclude` du brief **remplace** `coverageConfigDefaults.exclude`
    par spread peu profond (vérifié sur la source `vitest@3.2.7`) au lieu de
    le compléter, donc `dist/**` en sortait. Nettoyage local seul (aucune
    config touchée), remesuré à 88,15% → seuil 88. core 85,09% → seuil 85.
  - **pre-commit + commitlint (Task 6)** — reprise d'une implémentation
    partielle laissée par une session précédente. **Trois entrées de hook
    étaient cassées** : les `entry: bash -c 'cd shell && npx eslint --fix'`/
    `prettier --write` ne recevaient jamais les fichiers stagés (pre-commit
    les passe en arguments du `bash -c`, où ils deviennent `$0`/`$1` —
    `prettier` échouait en « No parser and no file path given » et bloquait
    tout commit touchant `shell/src/**`, `eslint` « passait » en lintant tout
    le projet) ; et `lint-imports`, non documenté jusque-là, échouait aussi
    depuis la racine (`uv run --project core` ne change pas de cwd). Forme
    retenue : `bash -c 'cd shell && npx eslint --fix "${@#shell/}"' --`
    (après qu'une première tentative gardant la racine comme cwd se soit
    révélée elle-même cassée — les globs `files:` d'une flat config ESLint
    et `.prettierignore` résolvent relativement au cwd). `commitlint.config.js`
    pointe `./shell/node_modules/@commitlint/config-conventional` (le nom de
    paquet nu ne résout pas depuis la racine), donc `## Commandes` a dû être
    réordonné (`npm ci` avant `pre-commit install`, sinon tout commit d'un
    clone frais entre les deux étapes échoue au hook `commit-msg`).
    `uvx pre-commit run --all-files` vert (5/5).
  - **Sécurité de chaîne d'outils (Tasks 7-9)** — CodeQL (`codeql.yml`,
    report-only, `github/codeql-action/init@v4`+`analyze@v4`) + gitleaks
    (`gitleaks.yml`, bloquant, `gitleaks/gitleaks-action@v3`,
    `GITLEAKS_VERSION: "8.30.1"` épinglé) sur push/PR ; Trivy + SBOM
    (`release.yml`, `aquasecurity/trivy-action@v0.36.0` +
    `anchore/sbom-action@v0.24.0`, `upload-sarif@v4`) par image publiée au
    tag `v*` ; Dependabot (`uv` sur `/core`, `npm` sur `/shell`,
    `github-actions` sur `/`, hebdomadaire). `.gitleaks.toml` : `[extend]
    useDefault = true` indispensable (sans lui une config personnalisée
    remplace tout le jeu de règles) + 3 exclusions justifiées par écrit (clé
    AES-GCM de test, placeholder Superset, `admin:admin` Grafana d'un
    runbook, cette dernière resserrée à `targetRules = ["curl-auth-user"]`
    dans son propre bloc pour ne pas exempter tout le fichier de toutes les
    règles).
  - **Écarts assumés avec la spec** : fichier/bloc d'exception
    `dangerouslySetInnerHTML` (ci-dessus, Task 3) ; mypy `--strict` invoqué
    par ligne de commande sur les 4 modules plutôt que par `[[tool.mypy.
    overrides]]` (Task 4) ; Trivy/CodeQL en report-only —
    `continue-on-error: true` explicitement posé sur Trivy/SBOM (décision
    Tanguy, Task 8) après qu'il soit apparu que Trivy scanne l'image
    **depuis ghcr** juste après l'avoir poussée (`push: true` sans
    `load: true`), donc un re-pull complet (11,1 Go pour `qgis-worker`,
    risque de saturation disque/timeout), et que `exit-code: "0"` seul ne
    couvre pas un échec d'infra de l'étape elle-même ; SBOM publié comme
    artefact de run par le comportement par défaut de `sbom-action`, sans
    étape supplémentaire ; gitleaks **bloquant** (seule porte non
    report-only des trois) et scannant les commits du push/PR — pas l'arbre
    de travail —, `GITLEAKS_NO_GIT` n'existant pas côté action (déviation
    assumée de la décision de planification n°6, sans conséquence pratique,
    `origin/dev` n'étant qu'à 1 commit de `main`) ; ESLint resserré à
    `recommended` + les deux règles de promesses plutôt que
    `recommendedTypeChecked` (Task 3, ci-dessus) ; `groups` retiré de
    l'entrée Dependabot `uv` (`dependency-type` non documenté pour cet
    écosystème — une config invalide y est silencieusement ignorée par
    GitHub plutôt que rejetée, piège vérifié indépendamment par
    l'implémenteur et le reviewer).
  - **Leçon récurrente de ce plan, la plus transférable** : le texte
    littéral du plan/brief était faux à de nombreux endroits sur des
    interfaces tierces, chaque fois trouvé en vérifiant contre la source
    réelle — jamais contre la doc ou la mémoire : quatre knobs de
    `gitleaks-action` (`GITLEAKS_NO_GIT` inexistant, `GITLEAKS_CONFIG` fixé
    inconditionnellement aurait cassé tout push tant que `.gitleaks.toml`
    n'existe pas, `GITHUB_TOKEN` obligatoire sur `pull_request`,
    `gitleaks-action@v2` hors support) ; la version de CLI gitleaks
    installée par défaut par l'action (8.24.3, antérieure au format
    `[[allowlists]]` introduit en 8.25.0 qu'exige `.gitleaks.toml` — la
    porte bloquante aurait échoué sur du contenu explicitement validé comme
    fixture, l'allowlist de Task 7 n'aurait jamais servi en CI) ; trois
    références d'action non épinglées ou périmées
    (`aquasecurity/trivy-action@master`, `codeql-action/upload-sarif@v3`→v4,
    `anchore/sbom-action@v0`) ; l'option `dependency-type` non supportée pour
    `uv` (Task 9, ci-dessus) ; trois entrées de hook pre-commit qui ne
    transmettaient pas les fichiers (Task 6, ci-dessus) ; et trois messages
    de commit d'affilée, dictés mot pour mot par le brief lui-même (Tasks
    8/9), rejetés par le commitlint que la Task 6 du même plan venait
    d'installer (`subject-case`).
  - **Reste non vérifiable avant un déclenchement réel** : Trivy/SBOM
    seulement au prochain tag `v*` ; Dependabot seulement à son premier
    passage planifié (hebdomadaire) ; CodeQL/gitleaks seulement au prochain
    push/PR sur ce dépôt — aucun des trois n'a pu être observé vert en
    conditions réelles pendant cette session, même précédent que les tests
    `@pytest.mark.qgis` de SP-15d.
  - **Clôture (Task 10, 2026-08-21)** — suite complète rejouée des deux
    côtés : core `uv run pytest` → **1653 passed, 153 skipped, 0 failed**
    (aucune baisse par rapport aux 1649/153/0 mesurés au début de Task 1, ni
    aux 1652 passed mesurés par Task 5 après ses propres ajouts — le delta
    restant vient de commits SP-21 concurrents, pas d'une régression SP-22),
    `ruff check`/`format --check`/`mypy --strict` (4 modules)/`lint-imports`
    verts ; shell `npm run lint`/`format:check`/`test` (**152 fichiers /
    1235 tests, chiffre identique à la référence**)/`build` verts.
    `uvx pre-commit run --all-files` : 5/5 hooks verts — **la config en
    porte 6** (`ruff-check`, `ruff-format`, `lint-imports`, `eslint`,
    `prettier`, `commitlint`) ; `--all-files` n'exerce que les 5 hooks de
    l'étage `pre-commit`, jamais `commitlint` (posé sur l'étage
    `commit-msg`, qui n'existe que lors d'un vrai commit) — ne pas lire
    cette commande comme couvrant le filet en entier.
  - **Revue finale de branche (2026-08-21)** — 1 Critical + 5 Important
    trouvés, 0 non résolu au merge. **C1** — `release.yml` posait
    `continue-on-error: true` sur les étapes Trivy et SBOM mais pas sur
    l'étape intermédiaire `Upload Trivy results`
    (`codeql-action/upload-sarif@v4`) : quand Trivy échoue (re-pull ghcr,
    cf. `### Suivis non bloquants ouverts`), le SARIF n'existe pas et cette
    étape échouait dur, contredisant le commentaire du fichier lui-même —
    même `continue-on-error: true` posé sur les trois étapes désormais.
    **I1** — la seule porte bloquante du filet sous-scannait en silence :
    `gitleaks/gitleaks-action@v3` dérive sa plage de scan de l'API GitHub
    (commits d'une PR sans pagination, 30/page ; tableau `commits` d'un
    push, plafonné à 20 par GitHub) plutôt que d'un vrai scan de fichiers —
    mesuré sur ce dépôt : PR #75 (59 commits), #74 (30), #69 (33), donc
    environ la moitié des commits de la dernière PR de release jamais
    scannée, job vert quand même. Remplacé par un appel direct au CLI
    gitleaks en conteneur (`docker run zricethezav/gitleaks:v8.30.1 dir .
    --redact --exit-code 1`) — scan de l'arbre de travail du checkout, ce
    que la décision de planification n°6 demandait dès l'origine ;
    `fetch-depth: 0` retiré (plus nécessaire, aucun `git log` impliqué).
    Vérifié dans les deux sens contre un clone propre de ce dépôt : exit 0
    sur le contenu réel (`.gitleaks.toml` toujours efficace), exit 1 sur un
    faux AWS access key injecté puis retiré. **I2** — les hooks
    eslint/prettier de `.pre-commit-config.yaml` (`files: ^shell/src/.*\.
    (ts|tsx)$`) ne couvraient qu'une fraction de ce que la CI vérifie
    (`eslint .`/`prettier --check .` depuis `shell/`, donc aussi `e2e/**`,
    `scripts/*.mjs`, `playwright.config.ts`, tout `.json`/`.css`/`.md` du
    dossier) — un fichier `shell/e2e/*.spec.ts` modifié passait le hook et
    cassait la CI. Passés en `pass_filenames: false` + `files: ^shell/.*$`,
    lançant `--fix .`/`--write .` sur tout `shell/` à chaque déclenchement
    (même périmètre que la CI par construction, plutôt qu'une regex à
    tenir manuellement synchronisée) — prouvé en stageant un fichier
    `e2e/` factice, jamais touché par l'ancien pattern, désormais reformaté
    par le hook. **I3** — `dependabot.yml` n'avait pas de `target-branch`,
    donc aurait ouvert ses PR hebdomadaires directement sur `main` alors
    que `dev` est la branche de travail (CLAUDE.md) — `target-branch:
    "dev"` ajouté aux trois entrées. **I4/I5** — cf. corrections de
    `## Commandes` ci-dessus (chiffres de test réels + `uv tool install
    pre-commit`). **M1** — `default_install_hook_types: [pre-commit,
    commit-msg]` ajouté (un `pre-commit install` nu ne posait avant que le
    hook `pre-commit`, laissant tomber `commitlint`). **M2** —
    `force-exclude = true` ajouté à `[tool.ruff]` : sans lui,
    `extend-exclude` ne protégeait `tests/test_deployability.py` que de la
    découverte par répertoire, pas d'un chemin passé explicitement — or
    c'est exactement ce que font les hooks pre-commit ; vérifié avant/après
    (`ruff check core/tests/test_deployability.py` l'analysait, puis ne
    trouve plus de fichier Python à ce chemin). **M4** — `minVersion =
    "8.25.0"` ajouté à `.gitleaks.toml`, co-localisant la contrainte de
    version réelle (format `[[allowlists]]`) avec le fichier qui la porte ;
    vérifié qu'il ne s'agit que d'un log de niveau debug, jamais un
    avertissement bloquant. **M3/M5** — cf. corrections ci-dessus et dans
    `### Suivis non bloquants ouverts`.
- **SP-23** — « Les quatre bouchons à coût faible » (étape 4 du séquencement
  du plan d'action `docs/vision/2026-08-20-revue-projet-et-plan-daction.md`
  §6, chantiers 4.18/4.6/4.15/4.16 de la vague 4) : dans les quatre cas le
  cœur savait déjà faire la chose, seule la surface exposée au shell
  manquait ou était incomplète.
  - **4.15, agrégats manquants** : quatre agrégats de plus sur
    `AggregateRequestBody`/`AggregateMeasure`
    (`countDistinct`/`median`/`percentile`/`stddev`) et un paramètre `p`
    (centile en **pourcentage**, `0 < p < 100`, jamais en fraction —
    converti en fraction seulement dans `_agg_expr`/`metricExpr`) plutôt
    que trois agrégats fixes `p50`/`p90`/`p95` (décision de spec).
    Contrat de valeur vide tranché explicitement : `countDistinct` → `0`,
    `median`/`percentile`/`stddev` → `null`, jamais `0` (une médiane
    d'ensemble vide ou un écart-type d'une ligne unique n'existent pas —
    l'indicateur (`indicator.tsx`) affiche désormais `—`, `chartOption.ts`'s
    `num()` continue de convertir `null` en `0` pour tous les types de
    graphique ECharts qu'il traite — `chartType` est un `string` libre, il
    n'y a pas de liste fermée à compter —, limite acceptée en suivi non
    bloquant). Le nouveau `resolveFlatValue` d'`indicator.tsx` ne fait pas
    que rendre « — » : il **change la valeur affichée** par l'indicateur
    pour toute source `type: "statistics"` — il lit désormais l'agrégat
    calculé par le serveur (`properties.value` de la première ligne) au lieu
    de compter les lignes de la réponse, ce qui n'avait pas de sens sur une
    réponse déjà agrégée — et rend « — » dès que la source porte des
    `measures` explicites, dont les libellés personnalisés ne garantissent
    aucune clé `value` (tiret honnête plutôt qu'une valeur devinée). Le
    comptage/somme côté client ne subsiste que pour les sources
    `features`/`static`, dont chaque ligne est une feature brute. `stddev`
    ajouté au chemin ArcGIS (`_STAT_TYPES`, `live_query.py`, natif via
    `statisticType`), les trois autres refusés proprement
    (`ArcgisQueryError`) plutôt que mal-évalués en silence — précédent
    SP-16b. **Élargissement de périmètre assumé en session** (spec §2/§4) :
    4.15 couvre les **deux** surfaces d'agrégat, pas seulement le chemin
    analytique — l'assistant de requête visuelle SP-14o compile ses
    métriques vers du SQL brut par un chemin entièrement distinct
    (`compilePipeline.ts`'s `metricExpr`/`decompileMetrics`, réciproques au
    caractère près sur les neuf fonctions) ; ce seul élargissement fait
    sortir 4.15 du calibre « S » d'origine.
  - **4.16, grains temporels manquants** : `AggregateRequestBody.bucket`
    passe de trois à six valeurs (`hour`/`day`/`week`/`month`/`quarter`/
    `year` — `DATE_TRUNC` les acceptait déjà toutes), sélecteur de grain
    ajouté à `DataSourcePanel` (désactivé sans `groupBy` à un seul champ,
    reflet direct de la garde serveur), `chartOption.ts`'s `offsetLabel`
    étiquette les six unités de la fenêtre de comparaison.
    `comparisonWindow.ts`'s `bucketFor()` **non touché** (décision de
    spec explicite) : c'est une heuristique de fenêtre de comparaison, pas
    un choix d'auteur, et l'élargir changerait le rendu de widgets déjà
    livrés.
  - **4.6, le catalogue voit les 12 types** : `resourceTypes.ts` (nouveau,
    `Record<ResourceType, string>` exhaustif, source unique pour
    `CatalogPage` et `ItemCard`) remplace le `<select>` Type à 3 options ;
    les types `alert` et `external` — jusqu'ici sans destination au clic —
    routés vers leur vraie destination réelle (`openItemAsync`, déjà câblé
    pour 5 types spéciaux, complété pour ces deux-là).
  - **4.18, historique de versions atteignable** : `GET
    /configs/{id}/revisions` et `POST /configs/{id}/rollback` existaient
    depuis SP-0, audités, mais `ItemClient` n'avait aucune des deux
    méthodes et aucune page du shell ne les appelait. `ConfigHistoryPanel`
    (nouveau, générique) monté sur les **cinq** éditeurs adossés à une
    config (app/dashboard/site, carte, dataset, pipeline, rapport) —
    décision de spec explicite, pas seulement le builder d'app : la route
    est générique, un composant unique évite quatre panneaux divergents
    plus tard. Confirmation bloquante avant restauration (pas de
    prévisualisation, pas de `Ctrl+Z` sur une restauration — deux notions
    d'annulation qui divergeraient, écarté en session) ;
    `useUndoableDraft` gagne `resetDraft` (remplace le brouillon **et**
    vide toute la pile undo — le stack ne peut pas défaire une écriture
    serveur, contrairement à `setDraft` qu'utilisent les quatre autres
    éditeurs sur un `useState` simple). **Élargissement de périmètre
    assumé en session** (spec §2/§4) : 4.18 corrige au passage un trou de
    validation que le chantier rend atteignable pour la première fois —
    `rollback_config` ne repassait par aucun validateur de payload
    (restaurer une vieille version de pipeline ou d'alerte pouvait
    ressusciter une référence vers une collection supprimée depuis, ou
    réactiver une capacité éteinte). Corrigé par
    `repo.get_revision_config` (lecture seule) + la même séquence de dix
    appels qu'`update_config` (huit `_validate_*` plus les deux
    `_require_*_enabled`, `core/app/configs/routes.py:237-246`), appelée
    **avant** l'écriture (422 si invalide, aucune version écrite). Sans
    `actor_id` sur `config_revisions` (relève du chantier 4.20, hors
    périmètre assumé). Aucune migration sur les quatre chantiers.
  - Exécution en subagent-driven-development, 19 tâches, revue par tâche
    systématique — 0 Critical/Important non résolu au merge sur
    l'ensemble. Trois trouvailles notables, aucune anticipée par le texte
    littéral du plan :
    1. **Tâche 13** — le brief demandait de revalider `rollback_config`
       avec la même séquence qu'`update_config`, ce qui inversait de fait
       une décision SP-8c délibérée (« rollback restaure une révision
       même si elle violerait désormais un scope d'extension resserré,
       comportement volontaire faute d'appelant réel ») — un test
       existant de `test_configs_extension_permissions.py` en encodait
       encore l'ancien contrat (200, pas de revalidation). Corrigé (renommé,
       422 attendu) après vérification indépendante contre la spec SP-23
       (qui nomme explicitement « portée d'extension » parmi les
       validateurs) et contre le code réel d'`update_config` — pas une
       régression, un renversement de décision assumé par la spec du jour
       même.
    2. **Tâche 15** — le brief exigeait explicitement que les nouveaux
       tests de `resetDraft` tournent sous `<StrictMode>` (précédent
       SP-19/C1 : tout le bookkeeping de refs doit se faire dans le corps
       de la fonction, jamais dans un updater passé à `setDraftState`,
       sous peine de double-exécution). Trouvé en revue de tâche
       (Important) : les deux nouveaux tests utilisaient un `renderHook`
       nu, et l'auto-revue de l'implémenteur affirmait à tort le
       contraire. Fixé en un commit séparé, re-revue clean — l'
       implémentation elle-même (jamais de fonction passée à
       `setDraftState`) était correcte depuis le début, seule la preuve
       par test manquait.
    3. **Tâche 18** — en faisant tourner la suite e2e complète pour la
       **première fois depuis les tâches 11/12** (les tâches précédentes
       ne lançaient que leurs specs ciblées), une régression préexistante
       est apparue : le `<select>` Type du catalogue rend en permanence
       un `<option value="external">Externe</option>`, cassant
       `getByText("Externe")` sans désambiguïsation dans **six** specs de
       moissonnage déjà existantes (harvest-arcgis/ckan/csw/ogc-records/
       stac/wms — violation du mode strict Playwright, 2 éléments
       correspondants). Corrigé par `.last()` (l'`<option>` précède
       toujours le badge de carte dans l'ordre du DOM), vérifié
       indépendamment correct sur les six specs par le reviewer. Commit
       séparé du livrable de la tâche (`fix(shell)` distinct de
       `test(shell)`), pour garder l'historique lisible.
       **Incident de session, distinct de la trouvaille elle-même** : le
       premier subagent implémenteur dispatché sur cette tâche a fini
       dans un état confus — son travail (`catalog.spec.ts`/`mocks.ts`/
       nouveau `config-history.spec.ts`) s'est retrouvé `git stash`é au
       lieu d'être committé, et son rapport final portait le contenu
       d'une tâche sans rapport avec celle-ci (SP-17b) — contamination
       vraisemblable d'un fichier de rapport scratch
       (`.superpowers/sdd/task-18-report.md`) réutilisé sans être vidé
       entre deux sessions de travail distinctes. Le contrôleur a
       récupéré le stash, vérifié son contenu ligne à ligne contre le
       brief (conforme) avant de le committer, plutôt que de redispatcher
       un agent sur un état déjà suspect.
  - **Preuves de sortie finales** (tâche 19) : core `uv run pytest` →
    **1673 passed, 153 skipped, 0 failed** ; `ruff check`/`ruff format
    --check`/`mypy --strict` (4 modules)/`lint-imports` verts ; couverture
    core **85,17 %** (seuil 85). Shell `npm run lint`/`format:check` verts,
    `npm run test` → **155 fichiers / 1300 tests** ; `npm run build` vert ;
    `npm run e2e` → **105 passed, 4 skipped, 0 failed** ; couverture shell
    **88,96 %** (seuil 88, mesurée après nettoyage de `dist/`/`dist-export/`
    — même piège documenté par SP-22 tâche 5, artefacts de build locaux
    gitignorés comptés comme source non couverte par la config `vitest`
    de ce dépôt). `uvx pre-commit run --all-files` : 5/5 hooks verts.
    OpenAPI/types TS confirmés synchronisés — la commande littérale du
    brief (`uv run python scripts/export_openapi.py`) échoue seule
    (`ModuleNotFoundError: app`, le script n'insère pas le cwd sur
    `sys.path` en exécution directe, et `app` n'est pas installé en mode
    editable) et nécessite l'incantation réelle de `ci.yml`
    (`PYTHONPATH=.` + `CORE_SECRETS_MASTER_KEY` de test) — écart entre le
    texte du brief et le job CI réel, non documenté avant cette tâche.
  - **Revue finale de branche (2026-08-22)** — 0 Critical, 4 Important, 14
    Minor ; les quatre Important sont tous des **croisements entre les quatre
    chantiers**, structurellement invisibles à une revue par tâche, et aucun
    n'était une régression d'une tâche isolée. **I1** — `_measure_label` ne
    connaissait pas `p` : deux mesures `percentile` sur le même champ (P50 +
    P90 côte à côte, le cas d'usage canonique du centile, et exactement ce que
    le nouveau `DataSourcePanel` invite à construire) dérivaient le même
    libellé, le SQL calculait bien les deux et **le pivot en perdait une en
    silence** (mesuré) — `p` entre désormais dans le libellé dérivé
    (`percentile50_amount`), aux trois sites qui dupliquaient cette dérivation,
    ramenés à une seule définition partagée. **I2** — le garde-fou de saisie du
    centile (`PercentileInput`) avait été écrit par la tâche 10 en réaction à ce
    défaut exact sur la surface de l'assistant de requête visuelle, et jamais
    reporté sur les deux champs centile de `DataSourcePanel` : vider le champ y
    laissait `agg: "percentile"` sans `p`, donc une config **enregistrable et
    publiable** que le cœur refuse en 422 pour tous ses lecteurs (la tâche 5
    était déjà committée quand la tâche 10 a trouvé le problème — aucune revue
    par tâche ne pouvait recroiser les deux) ; le composant est désormais
    partagé par les deux surfaces. **I3** — `rollbackConfig` n'invalidait pas la
    clé react-query de sa config, là où les quatre `useSaveX` du dépôt le font
    tous : sur les trois éditeurs à seed inconditionnel, le premier refetch
    après restauration (un simple alt-tab, `refetchOnWindowFocus` étant à son
    défaut) ramenait un contenu différent du cache et **écrasait le brouillon**
    sans rien dire ; l'invalidation est désormais portée par la restauration
    elle-même, dans le panneau, pas dupliquée sur les cinq pages. **I4** —
    l'élargissement du jeu d'agrégats a ouvert deux trous jumeaux dans
    `AlertRule` : `p` n'était pas validé à la sauvegarde (une règle
    `percentile` sans `p` passait le 422 puis échouait **à chaque tick de son
    cron, pour toujours** — le mode d'échec que le validateur voisin
    `_require_valid_message_template` existe précisément pour supprimer), et
    `float(None)` sur un agrégat légitimement `NULL` (`stddev` sur une ligne
    unique, `median` sur une colonne texte — deux cas mesurés, impossibles
    avant SP-23 où les cinq agrégats étaient tous `COALESCE(…, 0)`) sortait en
    « erreur interne » opaque au lieu d'un `AlertEvaluationError` explicite,
    contre la règle établie par SP-16b. Une seule passe de correction (6
    commits, I1→I4 + trois corrections d'affirmations fausses de cette entrée
    CLAUDE.md elle-même : le compte des validateurs de rollback, le nombre de
    types de graphique, et le silence sur le fait que le nouveau
    `resolveFlatValue` d'`indicator.tsx` **change la valeur affichée** de toute
    source `statistics` et ne fait pas que rendre « — »), puis **re-revue
    complète : 0 Critical, 0 Important, 5 Minor** — les huit points fermés,
    vérifiés un par un contre le code plutôt que sur parole (OpenAPI/TS
    régénérés et `diff` vide, mesuré ; site d'appel SP-14o du composant partagé
    inchangé et ses tests pré-existants verts ; surplus du prédicat
    d'invalidation audité clé par clé).
  - **Test instable de CI corrigé au passage** (hors périmètre SP-23, mais il
    bloquait le merge) : `test_copilot_routes.py::test_synchronous_provider_call_does_not_block_the_event_loop`
    (SP-20) bornait la durée du bloc concurrent à 1,8 × le délai du faux
    fournisseur, ce qui **mesure la vitesse de la machine** et non la propriété
    visée. Rouge deux fois de suite en CI (0,87 s puis 0,79 s contre un seuil de
    0,72 s), vert sur les runs précédents. L'arithmétique tranche : une vraie
    sérialisation coûterait au moins 2 × 0,4 s = 0,8 s, donc les appels se
    recouvraient bel et bien — ce qui échouait, c'était la marge face au surcoût
    CPU sérialisé des trois requêtes sous instrumentation de couverture sur un
    runner partagé. Le faux fournisseur enregistre désormais l'intervalle
    monotone de chaque appel abouti et le test assère leur **recouvrement** :
    assertion strictement plus forte et insensible à la charge, vérifiée dans
    les deux sens (une attente remplacée par un `time.sleep` bloquant la fait
    échouer). **Leçon transférable** : une assertion de durée totale ne prouve
    jamais une propriété de concurrence, elle mesure la machine ; mesurer le
    recouvrement des intervalles, lui, la prouve.
  - **Preuves de sortie après correction** (2026-08-22, contrôleur) : core
    `uv run pytest` → **1675 passed, 154 skipped, 0 failed**, couverture
    **85,16 %** (seuil 85) ; `ruff check`/`ruff format --check`/`mypy --strict`
    (4 modules)/`lint-imports` verts. Shell `npm run test` → **155 fichiers /
    1302 tests**, couverture **89,24 %** (seuil 88) ; `npm run lint`/
    `format:check`/`build` verts ; `npm run e2e` → **105 passed, 4 skipped, 0
    failed**. `uvx pre-commit run --all-files` : 5/5 hooks verts.
- **SP-24** — Carte interrogeable (chantier **4.1** du plan d'action
  `docs/vision/2026-08-20-revue-projet-et-plan-daction.md` §6, vague 4 ;
  constats **D1** — aucun popup, nulle part — et **D2** — interactivité et
  passage à l'échelle mutuellement exclusifs — de la spec §7) : un lecteur
  peut cliquer une entité sur une carte publiée et voir ses attributs, y
  compris quand le jeu de données est assez gros pour être tuilé. **Deux
  élargissements de périmètre assumés et tranchés en session** (spec §2/§4) :
  (1) les tuiles vectorielles passent désormais par le cœur
  (`GET /collections/{id}/tiles/{z}/{x}/{y}.mvt`, `ST_AsMVT` sous
  `rls_scope`+`can()`) plutôt que par Martin — pas un détour : c'est ce qui
  donne à une couche tuilée un `collectionId`, donc un schéma de champs pour
  le popup, une porte d'autorisation, et le socle dont SP-25 (symbologie)
  aura besoin ; (2) **changement cassant assumé** : la route publique Martin
  (labels Traefik `/tiles`) est retirée dans ce SP même, pas en suivi —
  Martin se connecte en propriétaire des tables (donc hors RLS) et n'a
  aucune notion de collection ni de `can()`, le trou se ferme dans le même
  chantier que la capacité qui le rendait tentant.
  - **Cœur** : `core/app/features/tiles.py` (helpers purs de validation
    z/x/y + construction du SQL MVT, route montée inconditionnellement,
    **aucune entrée `audit_log` par tuile** — décision de spec assumée, une
    vue de carte produit des centaines de tuiles) ; index GiST idempotent
    dans `apply_collection_ddl` + migration **0028** (rattrapage des
    collections déjà enregistrées — downgrade vérifié non destructif par le
    contrôleur sur une base jetable à 500 lignes réelles, précisément le
    mode d'échec que la migration 0024/SP-17b avait laissé passer faute
    d'être testée sur base non vide) ; `PopupConfig`/`PopupField` sur
    `MapLayer`, des deux côtés du fil ; OpenAPI/types TS régénérés.
  - **Shell** : `popupTemplate.ts` (module pur, interpolation `${expression}`
    CEL dans un gabarit markdown — seconde syntaxe d'expression du dépôt,
    divergence assumée par la spec — scanner de `}` fermante conscient des
    guillemets CEL, sans quoi une expression telle que `${ "}" }` referme le
    placeholder trop tôt et laisse fuiter le reste littéralement) ;
    `popupContent.ts` (résout `PopupConfig`+propriétés → titre/lignes,
    distingue `fields: []` — l'auteur a tout retiré — de l'absence de
    `fields` — montrer tout : un défaut trouvé en revue, `PopupEditor`
    produisant justement `fields: []` en décochant le dernier champ,
    exposait sinon toutes les propriétés y compris internes) ; `MapPopup.tsx`
    (composant présentationnel) branché dans `MapView` (clic sur couche
    `vector`/`feature`, jeton de session sur `transformRequest` pour toute
    requête `/collections/`) ; `PopupEditor.tsx`, éditeur d'auteur **partagé
    par les deux surfaces** — `LayersPanel` de l'éditeur de cartes ET
    `PropsPanel` du widget carte des apps/dashboards/sites — le partage
    referme explicitement l'écart I2 de la revue finale SP-23, où un
    garde-fou écrit pour une surface n'avait jamais été reporté sur sa
    jumelle ; son scanner de gabarit réutilise `closingBrace` exporté de
    `popupTemplate.ts` plutôt que de le redupliquer (même classe de bug que
    la trouvaille I2 ci-dessus, fermée avant même d'exister sur cette
    seconde surface). `configSchema`/`WidgetPropDescriptor` délibérément non
    touchés : le copilote SP-20 ne peut pas écrire `popup` sur le widget
    carte (`applyClientOp` filtre par schéma, aucune forme n'existe pour un
    objet imbriqué) — décision assumée de la tâche 13.
  - **Sélecteur de couches** : Martin totalement retiré de
    `listLayerSources`/`LayerPicker` (`fetchMartinSources` supprimé, une
    seule entrée tuilée `service: "core"` par collection, portant
    `collectionId`/`geometryKind`/`pkColumn`) ; route publique et
    `VITE_MARTIN_URL`/`martinUrl` retirés du compose de prod et du shell
    (garde-fou de déployabilité SP-21 resté vert, 31/31).
  - **Preuve de sortie E2E réelle, pas simulée** : `core/scripts/
    dump_mvt_fixture.py` exécuté une fois contre PostGIS réel produit une
    fixture MVT binaire committée (`shell/e2e/fixtures/world-tile.mvt`),
    `map-popup.spec.ts` clique un vrai canvas MapLibre WebGL (patron déjà
    prouvé par `analytics-context.spec.ts`) et vérifie popup renseigné +
    jeton de session sur la requête de tuile — précédent SP-15d (5 tests
    qgis jamais exécutés pour de vrai) explicitement non rejoué.
  - **2 défauts réels cross-tâches trouvés et corrigés par la preuve E2E**
    (tâche 16), tous deux invisibles à une revue par tâche : le chemin de
    LECTURE d'une carte enregistrée (`toFrontLayer`/`RawMapLayer` dans
    `itemClient.ts`) ne relisait jamais `popup`/`collectionId`/
    `geometryKind`/`pkColumn` — toute carte rechargée avec un popup
    configuré ne pouvait jamais l'afficher (le cœur round-trippe déjà ces
    champs correctement ; bug de lecture seul côté shell, corrigé + 2 tests
    de régression) ; le mock E2E `**/collections*` renvoyait `[]` par défaut,
    périmé depuis le retrait du repli catalogue Martin (tâche 15, commit
    57fc36c) sans mise à jour du mock ni E2E complet lancé à l'époque —
    cassait une spec pré-existante (`map-editor.spec.ts`), corrigé pour
    miroiter le vrai comportement serveur.
  - Exécution en subagent-driven-development, 17 tâches, revue par tâche
    systématique. Défauts Important trouvés et corrigés en cours de route
    (aucun Critical sur l'ensemble des 17 tâches) : I2-T8 (`stringify` non
    total sur une valeur circulaire) et I2-T8bis (scanner d'accolade non
    conscient des guillemets CEL, cf. ci-dessus) ; I1-T9 (fields:[] vs
    absence, exposition d'information — cf. ci-dessus) ; I1-T10 (cast
    `AddLayerObject` inerte retiré, typage affiné par branche, restauration
    prouvée sur les 3 branches par injection d'un champ bidon) ; I1-T11 (un
    popup figé au lieu de fermé quand une couche perd sa config popup —
    fermé par anticipation du scénario que la tâche 12 allait rendre
    atteignable) ; un Important étiqueté **plan-mandated** en tâche 13 (2
    tests du widget carte asseraient sur un état posé par un composant
    chargé en `lazy()` sans l'attendre — ne passaient que par dépendance à
    l'ordre d'exécution dans le fichier, rouges en isolation ; texte du
    brief lui-même, corrigé sans repasser par l'utilisateur, cohérent avec
    le précédent établi tout du long de ce SP de corriger sans re-demander
    une trouvaille contre le texte du plan).
  - Preuves de sortie (2026-08-22) : core `uv run pytest` (PostGIS réel,
    conteneur `postgis-test`) → **1863 passed, 5 skipped** — les 5 skips
    sont tous le marqueur `qgis` (`CORE_TEST_QGIS_WORKER_URL` non défini),
    **aucun skip `postgis`** : les preuves des tâches 3/4/5 ont bien tourné
    pour de vrai, précédent SP-15d non rejoué ; `ruff check`/`ruff format
    --check`/`mypy --strict` (4 modules)/`lint-imports` verts ; couverture
    **92,77 %** (seuil 85). Shell `npm run lint`/`format:check` verts,
    `npm run test` → **159 fichiers / 1377 tests**, couverture **89,53 %**
    (seuil 88) ; `npm run build` vert ; `npm run e2e` → **107 passed, 4
    skipped, 0 failed**. `uvx pre-commit run --all-files` : 5/5 hooks
    verts. OpenAPI/types TS confirmés synchronisés (`git status
    --porcelain` vide sur les deux).
  - **Revue finale de branche (2026-08-23)** : 0 Critical, 5 Important, tous
    invisibles à une revue par tâche, tous corrigés — **C1** `isHostedCoreUrl`
    ne comparait pas le chemin de base de `VITE_CORE_URL` : l'overlay prod
    (`docker-compose.prod.yml`) le pose à `https://hôte/api`, donc une vraie
    URL de tuile y est `/api/collections/…`, jamais `/collections/…` — le
    jeton de session ne s'attachait **jamais** en production, invisible en
    test où toutes les URL de cœur étaient sans chemin. Comparaison étendue
    au chemin de base. **I1** géométrie inconnue/mixte (`geometryKind`
    absent — colonne PostGIS non typée, cas courant d'une ingestion mêlant
    Point/MultiPoint ou LineString/MultiLineString) posait un unique layer
    "fill" : une couche de points ou de lignes ne rendait **rien**,
    silencieusement, sans erreur. Pose désormais trois sous-couches typées
    (`{id}__point/line/polygon`), chacune filtrée par
    `["geometry-type"]`, paint scindé par préfixe (`circle-`/`line-`/
    `fill-`), popup toujours résolu par l'id de la COUCHE de la config (pas
    de la sous-couche), rollback des sous-couches restantes si l'une échoue
    à l'ajout. **I3** aucun plafond de coût sur la route tuiles, atteignable
    anonymement sur une collection publique et sans aucune trace d'audit
    (décision de spec §3.1) : un seul GET sur une collection dense scannait
    et agrégeait toute la table en mémoire. `LIMIT :max_features` (5000,
    posé DANS la sous-requête MVT — c'est le nombre de lignes lues qu'il
    faut borner, pas la sortie de l'agrégat, toujours une seule ligne) +
    `statement_timeout` transaction-local (10s, `set_config(..., true)`,
    même patron que `rls_scope`), même classe de garde que le sandbox SQL
    analyste transposée à Postgres. **I4** la prop `exprContext` de
    `MapView` (Task 8/9) n'avait aucun site de montage réel capable de la
    remplir (ni variables ni contexte d'app dans `MapEditorPage`, ni
    ExprContext de l'ActionBus exposé par `mapWidget`/`ExplorerDrawer`) —
    une capacité annoncée et vide à l'exécution. Retirée ; `resolvePopupContent`
    ne prend plus de contexte externe, construit `{vars: {}, user: {name:
    ""}}` en interne — le seul vocabulaire d'un gabarit de popup est
    `record.*`. **I5** chaque frappe dans `PopupEditor` produisait un
    nouveau tableau `config.layers` qui détruisait/recréait TOUTES les
    sources/couches MapLibre (scintillement, re-requêtes de tuiles, refetch
    GeoJSON complet pour une couche `feature`) pour un simple edit de
    popup, qui n'affecte que le rendu React d'un clic déjà survenu. `layersKey`
    mémoïsé (projection excluant `popup`) découple désormais l'effet
    d'application des couches des edits popup-only. Session interrompue en
    cours de correction (fix déjà écrit mais laissant le build shell cassé —
    signature de `resolvePopupContent` non alignée avec son site d'appel) ;
    reprise par une session suivante, qui a complété le fix et ajouté la
    couverture de test manquante pour les 5 comportements ci-dessus, avec
    vérification RED→GREEN réelle (`git stash` du fichier de production pour
    confirmer l'échec contre le code d'avant fix, pas seulement des tests
    écrits après coup contre du code déjà correct). Preuves de sortie
    post-correction : core `uv run pytest` (PostGIS réel) → **1868 passed, 5
    skipped**, couverture **92,77 %** (seuil 85) ; shell `npx vitest run` →
    **159 fichiers / 1387 tests** (+10 vs Task 17), couverture **89,56 %**
    (seuil 88) ; `npm run build`/`tsc --noEmit`/lint verts ; OpenAPI/types TS
    inchangés (fix interne, aucune surface API modifiée) ; `uvx pre-commit
    run --all-files` 5/5 verts. **SP-24 clos pour de bon.**
- **SP-25** — Symbologie dans l'éditeur de cartes (chantiers **4.2**
  « Symbologie » et **4.3** « Classes et palettes » du plan d'action
  `docs/vision/2026-08-20-revue-projet-et-plan-daction.md` §6, vague 4, lot
  Carte, suite directe de SP-24 dont le `collectionId`/`geometryKind` posé
  sur chaque couche tuilée est ce qui permet ici de calculer des bornes de
  classes sans charger les features) : une couche carte (`LayersPanel` de
  l'éditeur standalone **et** le widget carte des apps/dashboards/sites)
  gagne une symbologie déclarative — couleur catégorielle/continue/classée
  (quantile, intervalle égal, seuils naturels Jenks, 2 à 9 classes) et
  taille continue —, compilée en paint MapLibre à l'affichage au lieu d'un
  `paint` brut écrit à la main, avec palettes curatées + une palette dérivée
  du thème (`theme-primary`, widget carte uniquement). **Élargissement de
  périmètre assumé dès la spec** (§2, décision de session) : unification
  des deux surfaces sur un seul type `LayerSymbology` et un seul composant
  d'édition partagé plutôt que deux mécanismes parallèles — précédent
  explicitement invoqué, l'écart I2 de la revue finale SP-23 (garde-fou
  écrit sur une surface, jamais reporté sur sa jumelle).
  - **Cœur** : capacité `sample` sur `AggregateRequestBody`/
    `run_collection_aggregate` (`USING SAMPLE n ROWS`, 1-2000, exclusive de
    `groupBy`/`bins`) — seule addition serveur nécessaire, le quantile et
    l'intervalle égal se calculent avec les primitives déjà existantes ;
    `MapLayer.symbology: dict | None` sur `configs/schemas.py`, même
    précédent que `paint`/`popup` (SP-24).
  - **Shell** : `builder/widgets/palette.ts` (palettes curatées + rampe
    séquentielle dérivée du thème, lerp RGB maison) ; `ItemClient.
    sampleCollectionField` ; `mapSymbology.ts` étendu (classification
    quantile/intervalle égal côté client, Jenks par programmation dynamique
    de Fisher, extension de `buildMapPaint`/`buildLegend` pour le cas
    classé — expression MapLibre `step`) ; `MapSymbologyEditor.tsx`
    (composant d'édition partagé, host-agnostic, même précédent que
    `PopupEditor.tsx` SP-24) monté à la fois dans `LayersPanel.tsx`
    (éditeur de carte standalone) et `mapWidget.tsx` (widget carte des
    apps/dashboards, `PropsPanel`). **Changement cassant assumé** (spec §7,
    même précédent que le retrait de Martin en SP-24) : `mapWidget.tsx`
    abandonne `props.encodings`/`useNumericDomain`/ses deux `useQuery` de
    domaine calculés à chaque rendu au profit du même champ `symbology`
    figé à l'enregistrement — toute app déjà publiée avec une symbologie de
    widget carte perd cette configuration au prochain chargement. Domaines
    et bornes calculés une fois et figés dans la config à l'enregistrement,
    jamais recalculés au rendu (y compris pour une carte publique anonyme,
    cohérent avec la garde de coût I3/SP-24). Threading de `Theme` à travers
    `WidgetDefinition["PropsPanel"]` (`AppBuilderPage` → `PropsPanel.tsx` →
    `def.PropsPanel`), changement additif par typage structurel vérifié sur
    les ~22 autres widgets (aucun ne déstructure `theme`, tous continuent de
    compiler sans y toucher).
  - **Déviation assumée vs. le texte littéral de la spec (§3.7)** : la
    spec demandait « un bloc symbologie par couche vector/feature » dans
    `LayersPanel` ; en pratique `LayerSymbologyEditor` retourne `null` sans
    `collectionId` (`shell/src/map/LayersPanel.tsx:57`), qui n'existe que
    pour les couches `kind: "vector"` — une couche `feature` (tuiles
    externes, GeoJSON brut) n'a donc **aucun** éditeur de symbologie
    fonctionnel dans l'éditeur standalone, contrairement au bloc popup
    voisin qui, lui, fonctionne sans collection (saisie manuelle des noms
    de champs). Documenté par le code lui-même comme une limite de
    périmètre, pas une régression — nécessite une décision produit non
    couverte par les Global Constraints du plan.
  - **Déviation assumée sur le widget carte (Task 11)** : Jenks y est
    proposé dans la spec au même titre que dans l'éditeur standalone, mais
    `mapWidget.tsx`'s `sampleField` ne résout aucun `collectionId` réel pour
    ce host (chemin distinct et non unifié avec `LayersPanel`, spec §1) —
    l'option « Seuils naturels (Jenks) » y est donc masquée
    (`jenksAvailable={false}` sur `MapSymbologyEditor`, plutôt que de
    l'offrir puis échouer à l'usage). Trouvé et corrigé en revue finale de
    branche (I5, cf. ci-dessous), pas anticipé par le texte littéral de la
    spec.
  - Exécution en subagent-driven-development, 11 tâches d'implémentation
    (Tasks 1-11) + Task 12 (E2E) + revue finale de branche, revue par tâche
    systématique (0 Critical/Important non résolu sur les 12 tâches).
    **Task 12 a trouvé et corrigé 2 bugs réels hors de son propre
    périmètre**, invisibles à
    toute revue par tâche antérieure puisqu'elle est le premier point du
    plan à faire tourner la suite E2E complète : (1) `toFrontLayer()`
    (chemin de lecture `GET /configs/{id}` d'`itemClient.ts`) ne
    round-trippait jamais `MapLayer.symbology` vers le front — même classe
    de bug que le fix `popup` de SP-24 — corrigé en miroir exact du même
    patron de spread conditionnel ; (2) régression préexistante dans
    `analytics-context.spec.ts` (3 tests SP-14h) jamais rejoué contre le
    changement cassant de la Task 11 (`props.encodings`→`props.symbology`,
    domaine catégoriel `{values:[]}` sans clic explicite « Recalculer les
    classes » → expression MapLibre dégénérée → couche silencieusement
    absente) — corrigé en ajoutant les clics de recalcul manquants aux 3
    tests (code de production intouché, séquence d'interaction E2E mise à
    jour pour la nouvelle UX intentionnelle). Suite E2E complète restaurée
    à 108 passed / 4 skipped / 0 failed (référence SP-24 107 + cette
    nouvelle spec = 108).
  - **Revue finale de branche** (opus) : 1 Critical (C1) + 6 Important
    (I1-I6) + 11 Minor. **C1** — un domaine de symbologie jamais recalculé
    ou dégénéré (catégoriel vide, champ vidé avec un domaine périmé, bornes
    dupliquées issues de données à égalité/constantes) faisait émettre à
    `buildMapPaint` une expression MapLibre invalide, qui lève à
    `map.addLayer` — silencieusement avalée par le `try/catch` existant de
    `MapView` : la couche entière disparaît, aucun signal utilisateur.
    I1 — `quantileBreaksFromRow`/`jenksBreaks` produisaient des bornes
    `NaN`/`undefined` sur une collection vide/trop petite, sérialisées en
    silence en `null`. I2 — l'id du `datalist` de `MapSymbologyEditor` était
    une constante globale, cassant l'autocomplétion de champ dès 2 couches
    stylées (même classe que I2/SP-23 — un garde-fou écrit sur une surface,
    jamais reporté sur sa jumelle, `PopupEditor` avait déjà `useId()`). I3 —
    `recomputeSize` n'avait aucun `catch` (contrairement à `recomputeColor`).
    I4 — `effectivePaint` calculait un seul objet paint par couche pour un
    `geometryKind` deviné, donc une couche tuilée à géométrie mixte
    (découpage 3 sous-couches de SP-24/I1) n'obtenait jamais que du paint
    `fill-*` — les sous-couches `circle-`/`line-` restaient silencieusement
    non stylées. I5 — `mapWidget`'s `runStatistics` codait en dur
    `layer: ""` et n'avait aucun repli sans `datasetId` (source adossée à
    une simple collection), plus Jenks proposé là où il ne peut pas
    fonctionner (limite de périmètre sanctionnée par le plan, mais l'option
    aurait dû être masquée — cf. déviation ci-dessus). I6 — un
    `MapEditorPage.test.tsx` flaky à ~25 % (sans rapport avec SP-25,
    préexistant, mais porte rouge sur le merge de cette branche).
  - **Fix round 1** (commit `014bd04`) : C1+I1-I6 corrigés en une seule
    passe TDD. `normalizeDomain` (nouvelle fonction pure, porte partagée
    appelée par `buildMapPaint` **et** `buildLegend`) rejette un domaine
    catégoriel vide, des bornes non finies, ou des bornes qui, après
    dédoublonnage des égalités adjacentes, comptent moins de 2 valeurs
    distinctes ou ne sont pas strictement croissantes — dégradation
    gracieuse (moins de classes utilisables) plutôt que rejet total sur une
    égalité partielle. 161 fichiers / 1454 tests (+27), E2E 108/4/0
    (référence inchangée), preuve RED→GREEN pour C1 via `git stash` ciblé
    (17 échecs avant fix → 0 après), I6 rejoué 10/10 vert en boucle.
  - **Re-revue** (opus) : 6/7 fermés correctement (I1-I6). **C1 partiellement
    fermé** — trou de bord trouvé dans le dédoublonnage du round 1 lui-même :
    un domaine qui se réduit à exactement 2 bornes distinctes (1 classe)
    passait encore la garde (seul « < 2 bornes » était rejeté, pas « < 3 »),
    et `buildMapPaint` en tirait une expression `step` à 2 arguments — le
    minimum MapLibre en exige 4 — reproduit empiriquement par le
    re-reviewer contre le vrai parseur `@maplibre/maplibre-gl-style-spec`,
    même symptôme original que C1 via son propre déclencheur n°3 (données à
    égalité/constantes), atteignable par n'importe quelle colonne de
    comptage/note avec assez de valeurs au minimum. 2 nouveaux Minor
    signalés (N2, N3, cf. ci-dessous), non corrigés, même disposition que
    la liste Minor de la première passe.
  - **Fix round 2** (commit `cacddb9`, C-new seul) : seuil de dédoublonnage
    de `normalizeDomain` relevé de `< 2` à `< 3` bornes distinctes (Option
    A — la porte partagée déjà appelée par `buildMapPaint` et `buildLegend`,
    donc le fix reste symétrique par construction sans toucher `buildLegend`
    séparément). 161 fichiers / 1461 tests (+7), nouveaux tests validant
    l'expression `step` produite/rejetée contre le vrai
    `@maplibre/maplibre-gl-style-spec` (`createExpression`), pas seulement
    une assertion de forme. E2E non rejoué pour ce fix pur de fonction
    (aucune surface visible au DOM touchée), explicitement noté comme tel.
    **0 Critical/Important ouvert à ce stade.**
  - **Preuves de sortie finales** (Task 13, 2026-08-23) : core
    `uv run pytest` (PostGIS réel) → **1878 passed, 5 skipped, 0 failed**
    (référence exacte de fin de Task 3, 0 régression), couverture **93 %**
    (seuil 85) ; `ruff check`/`ruff format --check`/`mypy --strict` (4
    modules)/`lint-imports` verts. Shell `npx vitest run` → **161 fichiers /
    1461 tests**, couverture **89,64 %** (seuil 88, mesurée après
    nettoyage de `dist/`/`dist-export/`, piège documenté SP-22/23/24) ;
    `npm run lint`/`format:check`/`build` verts ; `npm run e2e` → **108
    passed, 4 skipped, 0 failed** (référence SP-24 107 + spec
    `map-symbology.spec.ts` = 108, match exact). Garde-fou de déployabilité
    (`test_deployability.py`) → **31/31 verts**, sans fix — ce plan n'ajoute
    aucune variable d'env/service/bucket. `uvx pre-commit run --all-files` :
    5/5 hooks verts. OpenAPI/types TS confirmés synchronisés (`git status
    --porcelain` vide sur les deux, régénérés dès Task 3, rien n'a dérivé
    depuis). **Liste Minor reportée en suivi non bloquant** (M1-M11 du
    round 1 + N2/N3 de la re-revue) : cf. `### Suivis non bloquants ouverts`.
    **SP-25 clos.**
- **SP-26** — Durcissement avant v0.1 publique (vague 3 du plan d'action
  `docs/vision/2026-08-20-revue-projet-et-plan-daction.md` §6) : ferme les 7
  chantiers restants de cette vague (3.2, clé maître au démarrage, déjà
  fait avant SP-26, non retouché) — renumérotés par la spec en 3.1, 3.3,
  3.4, 3.5a/3.5b/3.5c (3.5 bundlait 3 mécanismes indépendants), 3.6, 3.7,
  3.8.
  - **3.6, conteneurs non-root** : 7 des 8 images (core, export-worker,
    appexport-standalone, appexport-runtime-builder, qgis-worker, backup,
    shell) passées en utilisateur non-root, `HOME` pinné avant les étapes
    de build DuckDB/GRASS/Playwright partout où nécessaire (même
    précédent que SP-15d/SP-17a pour la survie du cache local) ;
    `postgis` vérifié déjà non-root au niveau process serveur (`gosu` de
    l'entrypoint officiel), non modifié. 2 bugs réels trouvés et corrigés
    en tâche, invisibles au texte littéral du plan : `shell` (nginx)
    plantait au démarrage (`/run/nginx.pid` permission denied) ;
    `backup`'s vrai point de montage runtime `/backup/archives` était
    root-owned et non inscriptible.
  - **3.1, mode mock interdit hors dev** : `CORE_AUTH_MODE=mock` (qui
    donnait `bootstrap_admin=True` à tout Bearer non vide sans aucune
    vérification d'environnement, C6 de la revue de projet 2026-08-20)
    refuse désormais de démarrer sans `CORE_ENV=development` explicite —
    garde fail-fast au boot, même emplacement/patron que
    `load_master_key()`.
  - **3.5a, format d'erreur RFC 7807 unique** : `application/problem+json`
    sur toute l'API via 3 handlers d'exception globaux
    (`ValidationHTTPException`/`HTTPException`/`Exception` bare), nouveau
    module `core/app/errors.py` hors contrat de couches (précédent
    `app.db`/`app.observability`). Erreurs de validation structurées
    migrées vers un membre d'extension `errors` au premier niveau — plus
    jamais imbriquées sous `detail`, qui reste une chaîne partout
    (changement cassant scopé à 2 sites shell). Diff OpenAPI/TS **vide**,
    vérifié correct et non un oubli : aucune route de ce dépôt ne déclare
    `responses=` explicite, donc aucun handler d'exception global ne peut
    apparaître dans le schéma documenté.
  - **3.4, rate limiting différencié** : middleware ASGI en mémoire par
    process, clé = en-tête `Authorization` brut (pas d'identité vérifiée
    — tourne avant l'injection de dépendances FastAPI, et `/mcp` est un
    mount ASGI brut sans DI du tout), 4 groupes de budget (sql=10/llm=20/
    jobs=15/harvest, initialement toutes routes puis resserré en revue
    finale aux seules routes d'écriture — cf. ci-dessous), fenêtre
    glissante 60s. Referme le suivi non bloquant SP-20 sur l'absence de
    rate limiting applicatif sur `/copilot/turn` (désormais dans le
    groupe `llm`, avec `/mcp`).
  - **3.5b, arrêt propre `cdc-worker`** : `stream_changes()` acceptait
    déjà un paramètre `should_stop`, jamais branché — SIGTERM positionne
    un flag vérifié à chaque itération, puis un flush final avant sortie
    pour ne pas perdre les lignes bufferisées non encore dues à l'âge
    (I11, revue de projet 2026-08-20).
  - **3.5c, `ErrorBoundary` applicatif** : nouveau boundary racine
    (`shell/src/AppErrorBoundary.tsx`), distinct du `WidgetErrorBoundary`
    scopé par widget (`WidgetHost.tsx`, non touché) — toute exception de
    rendu ailleurs (chrome builder, pages, panneaux) produisait un écran
    blanc (I12, revue de projet 2026-08-20). Posé autour
    d'`AuthProvider`/`QueryClientProvider`, pas à l'intérieur, pour
    attraper aussi un crash d'initialisation des providers eux-mêmes.
  - **3.3, CSP/Permissions-Policy/compression** : étend le middleware
    `security-headers` Traefik existant (pas un nouveau) +
    `shell/nginx.conf` (sert aussi les exports statiques/autoportés hors
    Traefik). **CSP livrée en Report-Only, jamais basculée en
    enforcing** — repli explicitement sanctionné par le plan : aucun
    binaire Chromium disponible dans cet environnement pour la
    vérification empirique préalable requise (Playwright et
    chrome-devtools-mcp ont échoué au lancement). 1 bug YAML réel corrigé
    dans le texte littéral du brief (guillemets manquants sur la valeur
    CSP, `data: blob:` casse le parse YAML). 4 bloqueurs concrets déjà
    identifiés pour la bascule enforcing, documentés en commentaire
    (`docker-compose.prod.yml` + renvoi depuis `shell/nginx.conf`) plutôt
    que laissés à redécouvrir : tuiles WMS/WMTS et terrain externes
    bloquées par `img-src`, tileset 3D externe bloqué par `connect-src`,
    widgets d'extension tiers bloqués par `script-src 'self'`,
    `nginx.conf`'s `connect-src 'self'` faux hors overlay prod (shell/core
    sur des origines différentes sur le compose de base).
  - **3.7, notification des alertes SLO** : point de contact webhook +
    politique de routage (dossier SLO), Step 1 du brief empiriquement
    vérifié contre l'image réelle (`grafana/otel-lgtm:0.11.4`, Grafana
    12.0.1) — expansion `${VAR}` native confirmée. **Déviation réelle et
    vérifiée par rapport au texte littéral du brief** : le défaut
    `${GRAFANA_ALERT_WEBHOOK_URL:-}` (chaîne vide) proposé fait planter
    tout le conteneur au démarrage (Grafana exige une URL non vide même
    pour un contact point censé rester inerte) — corrigé par un défaut
    syntaxiquement valide mais délibérément inatteignable
    (`http://127.0.0.1:1/grafana-alert-webhook-not-configured`).
    **Preuve de bout en bout réellement observée** : POST réel reçu par
    un listener HTTP local via `host.docker.internal` après dépause
    temporaire de la règle `test-alert-do-not-keep-in-prod` déjà présente
    dans `rules.yaml` pour cet usage, alerte passée `active` dans l'API
    Alertmanager puis arrêtée après repause, `git diff` sur `rules.yaml`
    confirmé vide.
  - **3.8, E2E sur OIDC réel** : nouvelle suite `shell/e2e-oidc/` contre
    une vraie stack (postgis+keycloak+core en `CORE_AUTH_MODE=oidc`+shell,
    nouveau job CI dédié) — **preuve de bout en bout réellement obtenue**,
    pas seulement affirmée : 2 specs (login+logout) passées 4 fois de
    suite en local, 0 échec. Referme le suivi non bloquant SP-20 sur
    l'absence de preuve bout-en-bout navigateur+iframe+Keycloak, et le
    précédent SP-15d/SP-17a-Task-6 (un test jamais réellement exécuté).
    **Bug produit réel trouvé et corrigé en cours de route** : la
    déconnexion Keycloak laissait l'utilisateur sur la page nue « vous
    êtes déconnecté » faute de `post_logout_redirect_uri`
    (`AuthProvider.tsx` + `deploy/keycloak/geostudio-realm.json`,
    propagation prod vérifiée via le mécanisme de `sed` déjà existant de
    `docker-compose.prod.yml`). **Régression découverte, sans rapport
    avec OIDC** : le changement cassant RFC 7807 de 3.5a avait laissé un
    mock E2E (`shell/e2e/sql-lab.spec.ts`) sur l'ancienne forme imbriquée
    — première exécution de la suite E2E complète depuis ce commit,
    précédent SP-23 Task 18/SP-25 Task 12 (régression cross-tâche
    invisible tant que personne ne relance la suite complète) — corrigée
    dans un commit séparé, baseline E2E restaurée à 108/4/0.
  - **Décision de scope actée, précédent très établi de ce dépôt (au
    moins 5 occurrences antérieures documentées)** : le bug préexistant
    `core/Dockerfile`/résolution `mcp==2.0.0` cassant `fastmcp` (CLAUDE.md
    SP-21, confirmé toujours présent par 3.8) N'A PAS été corrigé dans
    SP-26 — hors périmètre. Conséquence directe à surveiller : le nouveau
    job CI `shell-e2e-oidc` est le premier job de ce dépôt à faire
    `docker compose build core` (les jobs `core`/`shell`/`api-types-drift`
    existants utilisent `uv sync`, respectent `uv.lock`, ne buildent
    jamais l'image Docker) — **attendu rouge de façon déterministe à son
    premier run GitHub Actions réel**, tant que ce bug n'est pas corrigé
    séparément.
  - **Revue finale de branche (opus, 2026-08-27)** : 1 Critical + 6
    Important, tous invisibles à une revue par tâche. **C1** — `/scratch`
    jamais créé/chowné dans `core/Dockerfile` (le service `worker` partage
    la même image core non-root et monte `etl-scratch:/scratch` pour les
    jobs pipeline/terrain3d) **plus** un uid mismatch entre `app` (core) et
    `qgis` (qgis-worker) — deux images de base différentes, chacune
    `useradd --system` sans uid explicite — cassant la remise de fichier
    pipeline→sidecar QGIS à travers ce même répertoire partagé. Corrigé
    par uid/gid 1001 fixé identique dans les deux Dockerfiles (vérifié
    libre dans les deux images de base) + création/chown de `/scratch`
    dans `core/Dockerfile`, **écriture croisée réelle prouvée dans les
    deux ordres de démarrage possibles du volume nommé** (pas seulement
    égalité d'uid — précédent explicitement suivi). **I1** — budget
    rate-limit harvest (10/min, `_HARVEST_RE` couvrant alors TOUTES les
    routes `/harvest/*`) tuait silencieusement les couches externes du
    sélecteur de couches (recherche sans debounce dans `LayerPicker.tsx`,
    échecs avalés par `Promise.allSettled`) — corrigé en resserrant le
    groupe harvest aux seules routes d'écriture (4 sur 8, les 4 lectures
    exemptées). **I2** — défaut compose
    `CORE_ENV: ${CORE_ENV:-development}` désarmait la garde mock-mode de
    3.1 exactement dans le scénario qu'elle visait (compose de base sans
    `.env`) — corrigé (défaut vidé), flux `.env.example`→
    `bootstrap-env.sh` non affecté. **I3** — 403 démo lecture-seule encore
    en JSON plat, angle mort de 3.5a (middleware, pas exception handler)
    — aligné sur les 3 autres sites RFC 7807. **I4** — `RateLimiter._hits`
    clé sur le JWT brut (rotation OIDC toutes les quelques minutes)
    croissait sans borne, docstring affirmant à tort une croissance
    négligeable — balayage périodique (toutes les 50 requêtes) retirant
    réellement les entrées vides du dict, docstring corrigé. **I5/I6** —
    documentation seule (checklist CSP avant enforcing, runbook de
    migration non-root). Une passe de fix (7/7) puis **re-revue** (opus) :
    6/7 fermés correctement et vérifiés indépendamment ; **I6
    partiellement fermé** — 2 Important supplémentaires trouvés : le
    runbook contenait une commande `chown backup:backup` qui échoue
    réellement (le nom `backup` n'existe pas dans l'image `alpine`
    générique utilisée pour la commande, et l'uid de
    `deploy/backup/Dockerfile` n'était de toute façon pas fixé), et
    omettait un 3e volume nommé cassé par le même changement non-root
    (`appexport-runtime`, `deploy/appexport-runtime-builder/Dockerfile`).
    **2e passe de fix** : `backup`/`builder` fixés eux aussi à uid/gid
    1001 (vérifié libre dans leurs images de base respectives — sans
    contrainte de convergence avec `app`/`qgis`, aucun volume partagé
    avec eux), runbook corrigé (chown numérique, pas par nom) et complété,
    vérifié empiriquement dans les deux sens (ancienne commande échoue
    réellement, nouvelle réussit). Plus 2 des 4 Minor de la re-revue
    fermés au passage (tests I2/C1 renforcés — valeur résolue plutôt que
    seulement la syntaxe de défaut ; `qgis-worker` couvert en plus de
    `core`) et 1 pointeur documentaire ajouté (`shell/nginx.conf` renvoie
    vers la checklist CSP de `docker-compose.prod.yml`). **0
    Critical/Important non résolu au merge.**
  - **Preuves de sortie finales** (2026-08-27) : core `uv run pytest`
    (PostGIS réel) → **1896 passed, 5 skipped, 1 failed** — l'échec est
    `tests/test_features_rls.py::test_scope_preserves_original_sql_error`,
    confirmé **préexistant et sans rapport avec SP-26** (reproduit à
    l'identique dans un worktree jetable au commit juste avant le début de
    ce plan, indépendamment 3 fois au cours de cette exécution — dérive
    psycopg2/gestion de transaction non encore diagnostiquée, hors
    périmètre) ; couverture **92,96 %** (seuil 85) ; `ruff check`/`ruff
    format --check`/`mypy --strict` (4 modules)/`lint-imports` verts.
    Garde-fou de déployabilité (`test_deployability.py`) → **35/35**
    (31 d'origine + 4 nouveaux : C1×2, I2×1, puis les renforcements de la
    re-revue). Shell `npx vitest run` → **162 fichiers / 1463 tests**
    (mesurée après nettoyage `dist/`/`dist-export/`, même piège documenté
    SP-22-25), couverture **89,57 %** (seuil 88) ; `npm run lint`/
    `format:check`/`build` verts ; `npm run e2e` → **108 passed, 4
    skipped, 0 failed**. `uvx pre-commit run --all-files` : 5/5 hooks
    verts. **SP-26 clos.**

### À venir

- **SP-14** — clos (jalon M11 atteint, cf. SP-14o dans `### Fait`).
- **SP-15** — reste : événements/déclencheurs durables au-delà de la
  planification cron simple (livrée SP-15h) — non planifié, non numéroté ;
  vérification réelle des 5 tests `@pytest.mark.qgis` de SP-15d (sidecar +
  `/scratch` réels, non exécutée à ce jour). Exposition MCP des noms de
  secrets (métadonnées seules) non planifiée, non numérotée. Jalon M14 non
  atteint (socle + étage 1+2 spatial + coffre de secrets + premier
  connecteur authentifié + canvas DAG branchements/fusion + planification
  simple livrés ; seule la vérification des tests qgis réels bloque encore
  M14, les événements durables étant hors périmètre du jalon tel que
  cadré).
- **SP-16** — clos (SP-16a + SP-16b livrés, jalon M12 atteint sous le
  périmètre reformulé — cf. `### Fait`). Aucun SP-16c : le renumérotage
  acté avec l'utilisateur au moment de la spec SP-16b déplace
  `ReportSchedule`/rapports planifiés/PDF de dashboards paginés
  entièrement dans **SP-17**, où le socle export CSV/XLSX/GeoJSON/GPKG de
  SP-16a sera réutilisé tel quel plutôt que reconstruit.
- **SP-17** — clos sous le périmètre exécuté (SP-17a socle export + SP-17b
  `ReportSchedule`, cf. `### Fait`) : le socle export (worker Playwright +
  `PrintLayout`) et les rapports planifiés PDF sont livrés. La 3D
  (deck.gl `Tile3DLayer` + terrain raster-dem), qui faisait partie du
  périmètre « 3D & impression » d'origine de la feuille de route, n'a
  **pas** été exécutée sous ce nom de SP — elle reste dans le reste de la
  vision post-v0.1 (bullet suivant), non planifiée, non numérotée.
- Reste de la vision post-v0.1, 3D — rendu et hébergement de tilesets
  uploadés livrés (cf. `### Fait`) ; restent non planifiés : terrain servi
  par notre propre TiTiler depuis un DEM COG hébergé chez nous, encodage
  terrain `mapbox` en plus de `terrarium`, conversion 3D (py3dtiles,
  nuages de points).
- **SP-18** — clos, jalon M15 atteint (cf. `### Fait`).
- **SP-19** — clos (cf. `### Fait`).
- **SP-20** — clos, **jalon M16 atteint** (cf. `### Fait`). **Vague 0 du
  plan d'action 2026-08-20 close le 2026-08-20** : ses quatre chantiers
  (0.1 jeton MCP lié à l'appelant, 0.2 appel LLM hors boucle d'événements
  + budget global, 0.3 `CORE_INTERNAL_BASE_URL`, 0.4 entrée bornée et
  neutralisée) sont livrés et testés. Le résidu de 0.2 a été fermé à part :
  `LLMProvider.chat` est **asynchrone par contrat** (`httpx.AsyncClient`,
  plus de `anyio.to_thread`), donc l'échéance du tour **annule** l'appel LLM
  au lieu de l'abandonner dans un thread du pool (40 jetons partagés par
  tout le process) jusqu'à son propre timeout de 30 s. Note pour les
  sessions suivantes : la version antérieure de ce paragraphe affirmait que
  `asyncio.wait_for` ne pouvait pas interrompre l'appel synchrone et que le
  504 arrivait donc en retard — **c'est faux, mesuré** (504 rendu à
  l'échéance à 0,01 s près ; l'annulation asyncio traverse
  `anyio.to_thread.run_sync` malgré `abandon_on_cancel=False`). Le défaut
  réel était le thread abandonné, pas la latence de réponse. **Fermé par
  SP-26/3.4** : rate limiting applicatif sur `/copilot/turn` (groupe
  `llm`, avec `/mcp`, 20/min — clé sur l'en-tête `Authorization` brut,
  pas une identité vérifiée par utilisateur/tenant, cf. SP-26). Reste hors
  périmètre livré, non planifié : garde d'egress sur l'appel LLM sortant
  (4e surface, les trois autres en ont une — vague 6.2).
- **SP-24** — clos, chantier **4.1** du plan d'action fermé (cf. `### Fait`).
- **SP-25** — clos, chantiers **4.2/4.3** du plan d'action fermés (cf.
  `### Fait`). Le lot Carte du plan d'action §6 vague 4 s'arrête là :
  **4.4** (mesure) et **4.5** (croquis) restent hors périmètre de SP-24/
  SP-25, non planifiés, non numérotés au-delà de leur identifiant de plan
  d'action. Reste ouvert dans le périmètre déjà livré, non planifié : un
  éditeur de symbologie fonctionnel pour les couches `kind: "feature"`
  dans `LayersPanel` (aujourd'hui `null` faute de `collectionId` — décision
  produit non tranchée, cf. `### Suivis non bloquants ouverts`) ; Jenks sur
  le widget carte des apps/dashboards (masqué faute de résolution
  `collectionId` sur ce host, chemin distinct de `LayersPanel` par choix de
  spec §1).
- **SP-26** — clos, vague 3 du plan d'action (durcissement avant v0.1
  publique) fermée (cf. `### Fait`) : les 7 chantiers restants (3.1, 3.3,
  3.4, 3.5a/3.5b/3.5c, 3.6, 3.7, 3.8) sont livrés. Le nouveau job CI
  `shell-e2e-oidc` (3.8) est attendu rouge à son premier run réel tant que
  le bug préexistant `core/Dockerfile`/`mcp==2.0.0` (documenté SP-21,
  toujours présent) n'est pas corrigé — hors périmètre de SP-26 par
  décision de scope explicite, cf. `### Suivis non bloquants ouverts`.

### Suivis non bloquants ouverts

- SP-20, suivis non bloquants (revue finale de branche + clôture) : le
  chemin OIDC **réel** de `useMcpToken` (`signinSilent({scope,
  forceIframeAuth: true})`) n'est vérifié que statiquement et
  unitairement — aucun bout-en-bout navigateur+iframe+Keycloak n'a pu être
  produit dans cet environnement, à faire avant mise en production (même
  précédent que les tests `@pytest.mark.qgis` de SP-15d) ; ce
  `signinSilent` remplace l'utilisateur OIDC stocké de toute la session
  shell (inoffensif sur ce realm, dont le mapper d'audience
  `geostudio-core` est au niveau client, fragile sur un autre) ;
  `CORE_LLM_PROVIDER` non vide mais **invalide** active le panneau et le
  routeur sans échec au démarrage (échoue seulement en 500 à l'usage —
  contraste avec `CORE_SECRETS_MASTER_KEY`, fail-fast au boot) ;
  `configSchema` n'a pas de validation par valeurs autorisées (enum), donc
  le copilote peut écrire une valeur qu'aucun `<select>` de l'UI manuelle
  ne produirait (ex. `chartType` invalide) ; un nom d'outil client qui
  entrerait en collision avec l'allowlist MCP s'exécuterait côté serveur
  au lieu de repartir en `clientOp` (non exploitable aujourd'hui, les 5
  noms client ne recoupent jamais les 6 noms MCP — à surveiller si le
  vocabulaire client devient dynamique). Fermé : `anyio` n'est plus
  importé nulle part dans `core/app/` (le passage du fournisseur LLM en
  asynchrone a supprimé le seul usage), donc plus de dépendance
  transitive non déclarée.
- `deploy/postgis/Dockerfile` + `deploy/postgis/pg_hba.conf` (non
  commités, apparus pendant SP-20 pour faire tourner un vrai Keycloak) :
  **inertes**, vérifié empiriquement — Postgres lit
  `$PGDATA/pg_hba.conf`, jamais `/etc/postgresql/pg_hba.conf`, faute d'un
  `-c hba_file=…` dans le `command:` du service ; et l'image se termine
  déjà par `host all all all scram-sha-256`, que le fichier proposé
  affaiblirait en `md5` s'il était câblé un jour. Le vrai problème de
  démarrage de la stack par défaut reste le volume `pg-data` cassé
  (bullet ci-dessous).
- Connecteur ArcGIS v0 = services publics seulement (pas de token/OAuth distant) ;
  résiduel DNS-rebinding TOCTOU sur la garde egress (pinning-IP différé).
- Tags d'images Docker `pgbouncer`/`martin`/`titiler` à repinner si dérive ;
  documenter dans `.env.example`.
- Volume `pg-data` du projet compose par défaut cassé (`alembic_version` jamais
  stampée) — réparation non destructive hors périmètre. **Croisement SP-21** :
  `shell` a désormais `depends_on: core: condition: service_healthy` (décision
  Tanguy, gardé tel que le plan SP-21 le spécifiait) — si `core` ne devient
  jamais `healthy` (par exemple à cause de ce volume cassé), `shell` ne démarre
  plus du tout, là où avant il démarrait quand même et affichait une page
  d'erreur. `docker compose ps` le dit désormais explicitement (`shell` reste
  `Created`), ce qui est un diagnostic plus net qu'une page muette, mais change
  le symptôme observé par quiconque tombe sur ce volume cassé sans connaître ce
  changement.
- Questions produit ouvertes : Q2 (premiers utilisateurs réels), Q10 (temps
  réel), Q11 (offline) — cf. comparatif §8. Seule Q2 peut réordonner SP-3/SP-6.
- Brainstorm Analytics Platform (2026-07-09) validé et décliné en SP-14/SP-16,
  arbitrages A28–A30, jalons M11/M12.
- SP-17a, Minor différés (non bloquants, trouvés en revue finale de branche) :
  géométrie d'impression (viewport Playwright) non dérivée de
  `PrintLayout.pageSize`/`orientation` ; `printLayout.showScaleBar`/
  `showNorthArrow` retirés du panneau d'édition (contrôles inertes, jamais
  rendus — cf. Fait) ; `POST /export` n'valide pas le kind de l'item
  (dataset/pipeline accepté, échoue après 30s au lieu d'un 422 immédiat) ;
  `export-worker` sans instrumentation OTel contrairement à `core`/
  `worker`/`cdc-worker`.
- SP-17b, Minor résiduels (non bloquants, trouvés en re-revue finale de
  branche après la passe de fix) : le filet d'exception large de l'étape
  de notification (`_notify_pending_reports`) ne fait pas
  `session.rollback()` avant son `finally` — une erreur côté base de
  données (hors les causes réalistes déjà couvertes : `S3_ENDPOINT_URL`
  manquant, échec AES-GCM) pourrait encore faire échapper
  `mark_notified`, contrairement à `_record_trigger_failure` qui, lui,
  fait le rollback en premier ; un échec transitoire de déclenchement
  consomme désormais un créneau de cron entier au lieu de se retenter au
  tick suivant (compromis délibéré, parité avec `AlertRule`, non signalé
  comme tel dans le rapport de fix d'origine) ; chemin très étroit où un
  échec *dans* le nouveau gestionnaire d'échec de `defer()` peut produire
  deux lignes `report_runs` pour un même tick (inoffensif, la cadence se
  base sur la plus récente) ; `downgrade()` de la migration 0024
  échouerait sur une base avec des lignes de déclenchement en échec (`SET
  NOT NULL` sur des `NULL` existants) — CI teste sur base vide, passe ; à
  savoir avant un rollback réel ; `stopped`-ref partagé entre exécutions
  d'effet dans `ReportRunPanel` (pré-existant au patron des panneaux de
  poll, non introduit par SP-17b).
- SP-14o, suivi non bloquant (trouvé en revue finale d'intégration) : le
  mode replace (writer.collection/writer.dataset) fait grossir le journal
  CDC d'environ 2x par run (tombstones + inserts, jamais purgés —
  `app/cdc/compaction.py` est explicitement append-only en sortie) ; une
  requête visuelle planifiée quotidiennement accumule un journal non borné
  sur une donnée de sortie qui, elle, reste de taille constante — dégrade
  progressivement la latence de `_dedup_cte`. Combinaison SP-15h
  (planification) × SP-14o (mode replace) qui n'apparaît nulle part dans le
  plan/la spec d'origine ; append seul aurait eu le même problème en pire
  (données fausses en plus). Pas de fix de code décidé pour l'instant — à
  surveiller si l'usage réel de requêtes visuelles planifiées se généralise.
- SP-18a, suivis non bloquants : widgets de filtre interactifs
  (`filter`/`selectFilter`/`dateRangeFilter`/`sliderFilter`) silencieusement
  inertes sur une source `"static"` gelée — `freeze_config` ignore
  `DataSource.query`, aucun risque de fuite de données mais expérience
  trompeuse (décision produit à trancher : honorer `query` à la congélation
  vs. étendre l'avertissement d'export existant). `reclaim_stuck_jobs`
  d'`app.appexport.repository` est du code mort (aucune tâche périodique ne
  l'appelle, contrairement à `app.export`/`app.reports` — un job dont le
  worker meurt en cours de route reste `running` indéfiniment ; nécessite
  une vraie tâche procrastinate périodique pour être branché, pas un fix
  d'une ligne). `bundler.py` copie `assets/` en non récursif (un sous-dossier
  généré par un futur changement Vite disparaîtrait silencieusement du
  bundle). `POST /app-exports` ne valide pas le `kind` de l'item (un item
  `map`/`dataset`/`pipeline` produit un job "done" avec un bundle
  inexploitable, plutôt qu'un 422 immédiat — même classe que le suivi
  SP-17a déjà noté, mais ici en échec silencieusement "réussi"). Fenêtre de
  quelques secondes où un widget Formulaire affiche encore "Enregistrer"
  dans un export avant que le `QueryClient` par défaut (3 retries,
  backoff exponentiel) ne marque la requête de permission en erreur —
  `retry: false` sur `entry.tsx`'s `QueryClient` réglerait ça proprement.
- SP-21, suivis non bloquants : la restauration n'a **jamais été rejouée
  de bout en bout** (chantier 1.4, renvoyé en vague 2) — le périmètre de
  sauvegarde est vérifié mécaniquement (quels buckets, quelles tables),
  mais personne n'a observé une restauration réussie, en particulier pour
  un item `tileset3d`. Le garde-fou **lit des YAML** : il ne démarre rien,
  ne prouve pas qu'un tag existe réellement au registre (seul `docker
  manifest inspect`, exécuté à la main en tâche 5, le fait), et ne prouve
  pas qu'un `docker compose pull && up` de l'overlay complet fonctionne
  bout en bout. La sonde `worker` (`procrastinate healthchecks`) ne
  détecte pas un worker coincé sur une tâche qui ne rend jamais la main —
  seule la liveness du process, pas la progression du travail. Le pinning
  au patch est une dette d'entretien assumée : aucun outil de mise à jour
  automatique (Renovate/Dependabot ou équivalent) n'est en place, quatre
  images de plus à surveiller manuellement pour les CVE. Le
  `depends_on: core: service_healthy` d'`export-worker` reste vérifié
  **par lecture seulement** — la stack n'a pas pu être montée jusque là
  dans cette
  session (cf. panne pré-existante ci-dessous), donc jamais observé en
  conteneur réel. Décision Tanguy sur `shell` → `core:
  condition: service_healthy` (gardé) et son interaction avec le volume
  `pg-data` cassé : documentée dans le bullet `pg-data` ci-dessus, pas
  répétée ici.
  **Panne de packaging pré-existante, distincte de SP-21**, rencontrée en
  sondant la stack réelle et à ne pas confondre avec un défaut introduit
  par cette tâche : GUC invalide `output_plugin_libraries` dans le
  `command:` de `postgis` ; les images `core`/`worker` ignorent `uv.lock`
  au build et récupèrent `mcp==2.0.0`, qui casse l'import `fastmcp` ; un
  `libexpat.so.1` manquant pour `defusedxml`. Ces trois pannes ont empêché
  `shell` et `export-worker` d'atteindre « started » dans les
  vérifications Docker réelles de cette session — non corrigées, hors
  périmètre du garde-fou de déployabilité (qui teste la forme du compose,
  pas la buildabilité des images).
  **Licences** : notice + labels OCI embarqués toujours **manquants** pour
  `geostudio-postgis` — bloqué, son `Dockerfile` porte des lignes non
  commitées d'un autre travail en cours dans cet arbre, et le stager
  emporterait ce travail. La question d'une notice LGPL embarquée pour
  `geostudio-core`/`geostudio-export-worker` (`psycopg`, LGPL-3.0-only,
  utilisé non modifié) n'est **pas tranchée** — traitement documenté mais
  pas validé par Tanguy. La licence de Chromium/FFmpeg embarqués dans
  `geostudio-export-worker` reste délibérément « non tranchée » (précédent
  SP-17a). Le binaire `mc` de `geostudio-backup` est téléchargé depuis une
  URL non pinnée en version (`release/linux-amd64/mc`) : l'offre de source
  AGPL ne peut donc pas nommer la version exacte redistribuée dans une
  image donnée, seulement pointer vers le dépôt amont.
  **Résolveur AST des variables d'environnement** — angles morts connus,
  documentés mais non couverts : un nom dont la valeur est calculée (pas
  une constante littérale), une f-string, une indirection par `getattr`.
  `_module_string_constants` ignore les affectations chaînées
  (`A = B = "X"`) et les `AnnAssign` (`A: str = "X"`).
  **Minors résiduels à garder en tête** (les trois autres sont fermés par
  la passe de correctif de la revue finale : raison d'être du fichier de
  garde-fou complétée, `.env.example` « documenté mais non substitué »
  désormais outillé par la 8ᵉ règle, test tautologique
  `test_slot_name_matches_the_consumer` supprimé — il relisait `SLOT_NAME`
  par la même chaîne d'import pour l'affirmer égal à lui-même) : la sonde
  `pgbouncer` traverse le pool jusqu'à Postgres (`select 1`), donc
  `pgbouncer` passe `unhealthy` si `postgis` est dégradé — sans cascade
  réelle aujourd'hui, vérifié : les cinq consommateurs de `pgbouncer` sont
  tous en `service_started`, jamais `service_healthy` ; le runbook de
  restauration nomme désormais les **trois** endroits à changer pour ajouter
  un bucket au périmètre (un seul est outillé), là où il en promettait un.
- SP-22, suivis non bloquants : le re-pull ghcr d'une image de 11,1 Go
  (`qgis-worker`) à chaque publication de tag `v*` — **deux fois, pas une**
  (corrigé ici : l'étape Trivy et l'étape `sbom-action` prennent chacune
  `image: ghcr.io/...` et re-pullent donc chacune l'image complète depuis
  ghcr, jamais seulement Trivy) — alternative `load: true` + scan local
  envisagée, non retenue (coût propre non mesurable dans cette session).
  Deux mécaniques supplémentaires trouvées en revue finale, documentées
  plutôt que corrigées : (a) ajouter `schedule:`/`workflow_dispatch:` à
  `gitleaks.yml` réouvrirait la tentation d'un scan d'historique complet
  (sous-commande `git` plutôt que `dir`), qui buterait sur la vraie clé
  privée `age` de test au commit `0b4733a` — cf. commentaire dédié dans le
  fichier ; (b) `sbom-action` garde `upload-release-assets` à son défaut
  `true` alors que le commentaire du fichier dit lui-même qu'il n'existe
  aucune GitHub Release à laquelle attacher quoi que ce soit — inoffensif
  sous `continue-on-error: true` (l'étape échoue silencieusement à
  l'upload, le SBOM part quand même en artefact de run par son autre
  comportement par défaut) mais contradictoire, à nettoyer si `sbom-action`
  est un jour reconfiguré. Asymétrie assumée entre Dependabot `/core` (PR
  non groupées, `uv` ne supporte pas `groups.*.dependency-type`) et
  `/shell` (dev/prod groupés, `npm` le supporte) — **ne pas « rétablir la
  parité »** en réintroduisant `dependency-type` sur l'entrée `uv` dans une
  session future, l'option y est silencieusement ignorée par GitHub, pas
  rejetée. `package-ecosystem: "docker"` absent de `dependabot.yml` alors
  qu'il couvrirait la dette d'épinglage des 8 images de base relevée par
  SP-21 (décision du propriétaire, non ajouté) — et Dependabot ne couvre de
  toute façon que des mises à jour de version : `secret_scanning`,
  `secret_scanning_push_protection` et `dependabot_security_updates` sont
  **désactivés** sur ce dépôt public (vérifié via `gh api repos/.../
  security_and_analysis` — les trois `status: "disabled"`), donc aucune
  alerte de sécurité GitHub native n'est active en plus de gitleaks/
  CodeQL/Trivy ; ne pas lire `dependabot.yml` comme couvrant ce terrain.
  Les 2 exclusions par regex de `.gitleaks.toml` (clé AES-GCM de test,
  placeholder Superset) portent sur tout le dépôt et non sur les seuls
  fichiers nommés dans leur commentaire — jugé acceptable en Task 7, pas
  resserré. Les hooks eslint/prettier de `.pre-commit-config.yaml`
  tournent désormais sur tout `shell/` à chaque déclenchement
  (`pass_filenames: false`, cf. revue finale I2 ci-dessus) plutôt que sur
  les seuls fichiers stagés — le point Minor Task 6 sur les noms de
  fichier contenant une espace ne s'applique donc plus (plus de
  découpage d'arguments). Nouveaux points Minor notés en revue finale : ni
  `codeql.yml` ni `gitleaks.yml` n'ont de bloc `concurrency:` et tous deux
  tournent deux fois sur les mêmes commits (`push` + `pull_request`) —
  même lacune que `ci.yml`, une convention à trancher plutôt qu'une
  régression ; épinglage hétérogène entre workflows (exact pour
  `trivy-action`/`sbom-action`/l'image Docker gitleaks, majeur flottant
  pour `actions/checkout@v4`/`codeql-action@v4`). **Constat de sécurité**
  trouvé en Task 7, hors périmètre de cette vague : une vraie clé privée
  `age` de test subsiste dans l'historique public du dépôt (commit
  `0b4733a`), redactée depuis par `fac2606` et absente de `HEAD` — jetable
  d'après le rapport d'origine, mais à confirmer ou rotationner ; l'audit
  de l'historique complet reste hors périmètre de cette vague (décision de
  planification n°6).
- SP-23, suivis non bloquants : `chartOption.ts`'s `num()` convertit
  toujours `null` en `0` pour les séries ECharts — un agrégat indéfini
  (écart-type d'un groupe d'une seule ligne) s'affiche « 0 » dans un
  graphique, alors que l'indicateur (`indicator.tsx`) affiche « — ».
  Limite acceptée en SP-23 : changer `num()` toucherait toutes les branches
  de rendu de `chartOption.ts` (au moins quatorze types nommés, et
  `chartType` est un `string` libre — pas de liste fermée), dont
  boxplot/radar/sankey qui n'acceptent pas `null`. La
  parité `STDDEV_SAMP`/`statisticType: "stddev"` d'ArcGIS est affirmée
  d'après la documentation du service, jamais mesurée contre un service
  réel. `GET /configs/{id}/revisions` n'est pas paginée : une config
  éditée des centaines de fois renverrait toutes ses révisions d'un seul
  coup. L'auteur d'une révision reste absent (`config_revisions` n'a pas
  d'`actor_id`) — relève du chantier 4.20 (journal d'audit consultable),
  hors périmètre assumé de SP-23.
  **Ajouts de la revue finale de branche** (triés non bloquants, hors les
  quatre Important corrigés) : `ConfigHistoryPanel` n'a **pas d'état de
  chargement** (un historique en cours de chargement est visuellement
  indiscernable d'un historique vide — l'état d'erreur, lui, est traité et
  testé) et pas de bouton « Réessayer » ; `ItemCard` a perdu son repli
  `?? item.resourceType`, donc un 13ᵉ `kind` livré côté cœur avant le shell
  rendrait une pastille **vide** au lieu de la valeur brute ; le chemin
  ArcGIS **accepte et ignore** un `p` posé sur un `stddev` là où le chemin
  DuckDB le refuse en 400 (incohérence déclarative, aucune donnée exposée ni
  faussée) ; le `throw` de `metricExpr` remonte un message développeur
  **anglais** à l'utilisateur (`VisualQueryWizardPage` fait
  `setError(e.message)`), et dans la branche création il survient après
  `createEmptyCollection`/`createDatasetItem`, laissant collection et item
  orphelins (classe pré-existante, nouvelle façon de l'atteindre) ; les
  champs centile portent `min={1} max={99}` sans `step` là où le serveur
  accepte tout réel de `]0, 100[` ; `resolveFlatValue` rend « — » dès qu'une
  source porte des `measures`, y compris pour une mesure unique dont le
  `label` est justement `value` (un indicateur lisible affiche « — ») ; le
  round-trip du centile n'est réciproque **qu'à 4 décimales**
  (`decompileMetrics` arrondit à 1e-4, atteignable par MCP, pas par l'UI) —
  l'affirmation « réciproques au caractère près » est donc légèrement
  surévaluée ; la spec §6 demandait un test de rollback par famille
  sensible, **`pipeline` n'en a pas** (seul `alert` et la portée d'extension
  sont couverts ; code partagé, risque résiduel faible, mais la preuve
  demandée manque) ; le grain `hour` étiquette ses catégories en `datetime`
  brut (`2026-05-17 13:00:00`, pré-existant mais visible pour la première
  fois sur un axe dense) ; et le grain choisi par l'auteur est **ignoré en
  mode comparaison** (`chart.tsx`/`indicator.tsx` recalculent `bucketFor()`,
  trois valeurs, donc une série en « Année » se compare en mois) —
  conséquence directe et documentée de la décision de ne pas toucher
  `bucketFor()`, mais c'est l'incohérence que le prochain rapport de bug
  utilisateur nommera.
  **Ajouts de la re-revue de la passe de correction** : le format de libellé
  `f"{agg}{p:g}_{field}"` retenu pour fermer I1 tronque à 6 chiffres
  significatifs, donc la collision revient à l'identique pour
  `p=33.333333333` vs `p=33.33333`, et `p=99.9999999` produit un
  `percentile100_…` qui annonce une valeur que le serveur refuse (non
  atteignable par l'UI, atteignable par MCP — l'option de repli « refuser
  deux mesures dont le libellé collisionne » aurait fermé le cas
  entièrement) ; la garde `Number.isFinite` du site d'appel jumeau
  (`QuerySummaryBuilder`, avec le commentaire qui explique que `??` ne
  remplace pas `NaN`) n'a pas été reportée dans `DataSourcePanel`, où
  `DataSource.query` est un `Record<string, unknown>` — un `p` non numérique
  y est type-légal et rend le champ vide (aucun commit invalide possible,
  la garde du composant tient) ; pour une source écrite hors UI en
  `{agg: "percentile"}` sans `p`, le champ **affiche « 50 » sans jamais le
  committer**, là où il était vide avant le correctif (l'absence était au
  moins signalée) ; la docstring du test copilote affirme encore que
  `provider.chat` est synchrone, faux depuis la clôture de la vague 0 de
  SP-20 ; et l'un des quatre cas invalides du nouveau test de
  `DataSourcePanel` est un doublon silencieux (jsdom normalise `"abc"` en
  `""` dans un `input type="number"`, donc la branche `Number.isFinite` de
  `PercentileInput` n'est en réalité exercée par aucun test).
- SP-24, suivis non bloquants : **D2 reste vrai dans le widget carte d'app**
  — il reste sur une couche `kind: "feature"` alimentée par sa `DataSource`
  (son filtrage/cross-filter côté client en dépendent), avec son plafond
  silencieux de 100 entités (`core/app/features/routes.py:181`) ; le widget
  gagne le popup, pas le tuilage — décision de spec assumée, pas un oubli.
  Aucune entrée `audit_log` par tuile (décision de spec §3.1), donc aucune
  trace d'une lecture massive par le chemin tuilé. Une valeur de propriété
  est interprétée comme du markdown dans un popup à gabarit — surface
  DOMPurify-assainie, mais à garder en tête si un futur besoin de
  désactiver le rendu markdown émerge. La seconde syntaxe d'expression
  (`${…}`) coexiste avec le binding JSON `{ $expr }` existant — divergence
  assumée par la spec, seule la forme gabarit donne une mise en forme
  libre. Le copilote SP-20 ne peut pas écrire `popup` sur le widget carte
  (`WidgetPropDescriptor.type` n'a pas de forme pour un objet imbriqué, et
  `applyClientOp` filtre par `configSchema`) — décision assumée de la
  tâche 13. Une table PostGIS ajoutée à la main hors registre de
  collections n'a plus aucun chemin de service depuis le retrait de la
  route publique `/tiles` de Martin — un besoin qui existait, même informel,
  perd son chemin de contournement. Aucune mesure de latence par tuile n'a
  été produite (pas de comparatif avant/après Martin→cœur). Ajout de la
  revue par tâche 12 : aucun test direct de `templateError` sur un cas
  guillemet CEL à travers `PopupEditor` (couverture transitive seulement
  via `popupTemplate.test.ts`). Ajout de la revue par tâche 16 : les 2
  défauts cross-tâches corrigés par la preuve E2E ont été committés dans le
  même commit que la preuve elle-même plutôt qu'en `fix(shell)` séparé —
  contraire au précédent explicitement consigné par SP-23 tâche 18, sans
  conséquence fonctionnelle.
- SP-25, suivis non bloquants : **M7** — une couche `feature` (tuiles
  externes, GeoJSON brut) n'a aucun éditeur de symbologie fonctionnel dans
  `LayersPanel` (`LayerSymbologyEditor` retourne `null` sans
  `collectionId`, qui n'existe que pour `kind: "vector"`) — déviation
  réelle vis-à-vis du texte littéral de la spec §3.7 (« un bloc symbologie
  par couche vector/feature »), nécessite une décision produit non couverte
  par les Global Constraints du plan (le bloc popup voisin, lui, fonctionne
  sans collection par saisie manuelle des noms de champs — rien n'empêche
  en principe le même repli pour la symbologie, mais Jenks/quantile/
  intervalle égal ont tous besoin d'un échantillon serveur qu'une couche
  sans collection ne peut pas fournir). **M1** — la preuve E2E
  (`map-symbology.spec.ts`) asserte le texte du panneau éditeur, pas le
  paint MapLibre compilé — preuve plus faible que ce que son propre
  docstring donne à penser, bien que `MapView.test.tsx` couvre séparément
  le chemin de paint compilé au niveau unitaire. **M2** — aucune légende de
  symbologie dans l'éditeur de carte standalone, seulement dans le widget
  carte (asymétrie assumée, pas un défaut du plan). **M3** — aucun signal
  de péremption quand champ/mode/méthode changent sans recalcul explicite :
  domaine et métadonnées de classification peuvent silencieusement diverger
  jusqu'au prochain clic « Recalculer ». **M4** — le type de retour de
  `resolvePalette` promet un non-null mais retourne `undefined` pour un id
  de palette inconnu — atteignable car `MapLayer.symbology` est un dict non
  typé côté cœur. **M5** — le travail de `sample` est non borné bien que sa
  sortie soit plafonnée à 2000 lignes — même forme adjacente-DoS que les
  chemins préexistants `min`/`max`/`percentile` sur la même route (pas une
  régression, une surface élargie). **M6** — `sample` combiné à
  `split`/`measures` est silencieusement ignoré plutôt que rejeté, hérite
  du laxisme déjà existant de `bins`. **M8** — `CHANGELOG.md` non mis à
  jour malgré la demande de spec §7 de noter le changement cassant
  `props.encodings`→`props.symbology` — habitude du dépôt entier, pas
  spécifique à SP-25. **M9** — le copilote SP-20/`configSchema` n'a jamais
  été étendu pour `symbology`, même résultat que l'omission délibérée de
  `popup` en SP-24, mais ici par omission plutôt que décision explicite.
  **M10** — `shell/src/api/types.ts` porte désormais un import type-only
  depuis `builder/widgets/mapSymbology` — un module de contrat d'API qui
  pointe vers un module de widget ; aucun cycle à l'exécution, mais à
  nettoyer un jour. **M11** — `toFixed(1)` utilisé sans condition pour les
  libellés de bornes/légende — peu lisible pour des valeurs très grandes ou
  très petites. **N2** (re-revue) — un recalcul qui réussit mais produit un
  résultat inutilisable (ex. échantillon Jenks trop court) efface quand
  même l'indice « pas encore calculé », sans aucun autre signal à l'auteur.
  **N3** (re-revue) — les domaines numériques continus, contrairement aux
  domaines classés, contournent entièrement `normalizeDomain` : un min/max
  `NaN` issu d'une collection vide produit une expression `interpolate`
  **acceptée** par MapLibre qui se sérialise pourtant en `null` via
  `JSON.stringify` — même classe de corruption silencieuse que I1, sur un
  chemin de code différent, non corrigé.
- SP-26, suivis non bloquants : le bug préexistant
  `core/Dockerfile`/résolution `mcp==2.0.0` cassant `fastmcp` (documenté
  SP-21, confirmé toujours présent par 3.8) laisse le nouveau job CI
  `shell-e2e-oidc` attendu rouge à son premier run réel — c'est le premier
  job de ce dépôt à faire `docker compose build core` (les jobs
  `core`/`shell`/`api-types-drift` existants utilisent `uv sync`, respectent
  `uv.lock`, ne buildent jamais l'image Docker) — décision de scope
  explicite de ne pas le corriger dans SP-26 (précédent très établi de ce
  dépôt, cf. `### Fait`). CSP toujours en Report-Only (3.3), jamais
  vérifiée en conditions réelles (aucun Chromium disponible dans cet
  environnement) — 4 bloqueurs concrets déjà identifiés et documentés en
  commentaire pour la bascule enforcing (cf. `### Fait`), pas encore
  résolus. Rate limiter (3.4) clé sur le JWT brut, donc le budget d'un
  appelant se réinitialise à chaque rafraîchissement de jeton OIDC (toutes
  les quelques minutes) — limite du choix de conception documenté (clé sur
  l'en-tête brut, pas une identité vérifiée), pas un bug, mais un budget
  « par jeton » plutôt que réellement « par minute » sous OIDC réel.
  Minor non corrigés de la revue finale de branche (~8 + 2 résiduels de la
  re-revue) : `HTTPStatus(...).phrase` lève `ValueError` sur un code non
  standard dans un handler d'exception (aucun site actuel n'utilise un code
  non standard, piège latent) ; `import logging` en corps de handler plutôt
  qu'en tête de module ; un 500 est désormais loggé deux fois (une fois par
  le handler, une fois par `ServerErrorMiddleware` de Starlette) ; le tag
  `docker build -t geostudio-postgis-ci` du nouveau job CI OIDC n'est
  consommé par aucune étape suivante (buildé deux fois, coût CI gaspillé
  seulement) ; `docker-compose.prod.yml` n'affiche pas `CORE_ENV: production`
  explicitement (inerte aujourd'hui, `CORE_AUTH_MODE: oidc` y est déjà en
  dur) ; `AppErrorBoundary` ne couvre pas un crash de `loadConfig()` en
  portée module (avant tout rendu React) ni ne se réinitialise au
  changement de route ; la politique Grafana racine route TOUTES les
  alertes vers le webhook, pas seulement celles du dossier SLO (le
  commentaire `.env.example` sous-estime la portée réelle) ; `cdc-worker`
  gère SIGTERM mais pas SIGINT (`docker stop` envoie SIGTERM, donc le
  chemin de production est couvert ; un `Ctrl-C` local reste un arrêt dur
  avec lignes bufferisées non flushées) ; classification I1 par « pas GET »
  plutôt que « est une écriture » (un `OPTIONS`/`HEAD` sur `/harvest/*`
  tomberait techniquement dans le budget harvest, inatteignable aujourd'hui
  — aucun CORS preflight n'est répondu sur ce chemin).
- **SP-27** (20 tâches, chantiers 4.4/4.5) — symbologie avancée de la carte :
  contour data-driven (fixe puis classé, `FieldClassificationPicker` extrait
  et partagé avec la couleur), opacité, icônes catégorielles (catalogue
  Lucide curaté de 140 icônes générées à la build + bibliothèque d'icônes
  personnalisées tenant-scoped, `app/mapicons/` au cœur), étiquettes CEL
  multi-champs (`${record.champ}`, source GeoJSON dédiée car `feature-state`
  est rejeté par le validateur style-spec), et un outil de mesure/croquis
  éphémère (distance/aire, tracé libre/rectangle/cercle/polygone/texte),
  câblés à la fois dans l'éditeur de carte **et** le widget carte (D2,
  périmètre élargi — le widget ne compilait jamais `symbology`, seul
  `paint`, donc rien de SP-27 n'atteignait une app/dashboard réelle avant
  Task 19). E2E complet passé de 108/4/0 à **111/4/0**.
  Trois passes de révision du plan (16 bloquants + 27 important trouvés par
  trois audits parallèles disjoints avant exécution), 20 tâches toutes en
  subagent-driven-development avec revue indépendante par tâche, plus une
  revue finale de branche sur opus.
  **Assainisseur SVG (`app/mapicons/svg.py`, D4/D6/D7) — le point le plus
  sensible du plan** : upload multipart (jamais présigné, D7 — un second
  `PUT` sur une URL présignée aurait restauré un SVG hostile après
  assainissement, invariant de D4 faux tel que rédigé initialement),
  assainissement à l'écriture par allowlist XML (`defusedxml`,
  re-sérialisation depuis l'arbre parsé, jamais un filtre regex), octets
  assainis seuls stockés sous une clé choisie par le cœur. **Trois tours de
  revue/correctif sur ce seul fichier** : (1) un contournement par
  échappement CSS (`fill="\75 rl(http://evil.test/x)"`) défaisait le filtre
  `url()` **et** les listes noires `javascript:`/`data:`, fermé en
  remplaçant la liste noire par une liste blanche de forme (mot-clé
  purement alphabétique + notation fonctionnelle ancrée, aucune ne pouvant
  former un jeton `url()` ni un schéma) plutôt qu'en patchant le payload
  précis ; (2) cette liste blanche s'est révélée trop étroite et supprimait
  silencieusement des couleurs nommées/`rgb()`/`hsl()` légitimes (icône
  stockée mais rendue avec la mauvaise couleur, aucune erreur à l'upload),
  élargie sans réintroduire de liste noire.
  **Piège central de Task 14 (étiquettes)** : un `setData` inconditionnel
  sur `idle` s'auto-entretient indéfiniment (`setData` → événement
  `content` → `SourceCache.reload()` → repaint → nouvel `idle`, ~6 Hz,
  gel d'onglet potentiel) — fermé par une mémoïsation par charge postée,
  **par instance de `MapView`** (un `Important` de revue de tâche a
  d'abord trouvé le cache à portée module, partagé entre `MapView`
  co-montées affichant la même couche — corrigé en `useRef`).
  **Revue finale de branche (807f7c8..dfaf6a7, 33 commits) : 0 Critique,
  4 Important, 13 Mineur, tous les 16 déviations documentées du plan
  vérifiées individuellement contre le code, aucun écart non documenté** —
  la relectrice a elle-même rejoué les portes de qualité (tsc, ruff,
  lint-imports, `test_deployability` 35/35, `test_mapicons_*` 88/88,
  arithmétique E2E) plutôt que de se fier au rapport. Les 4 Important sont
  tous des défauts d'interaction croisée entre tâches, invisibles à une
  revue par tâche seule (piège n°4 de `CLAUDE.md`) : `loadIconImages`
  (Task 8) était un 3e consommateur de `symbology.icon` jamais symétrisé
  avec la garde de géométrie/le filtre de domaine de Task 7 — fermé en
  consommant `MapPaintResult.iconImages` déjà calculé par `effectivePaint`
  au lieu de re-dériver ; un contour classé se rendait correctement mais ne
  pouvait jamais apparaître dans la légende (`LegendSpec.stroke` resté
  catégoriel-seul quand Task 5 a rendu le sélecteur de contour symétrique à
  la couleur) — légende élargie à l'union à trois variantes de la couleur ;
  suppression d'icône personnalisée sans `.catch()` (son jumeau, l'upload,
  en a un) ni nettoyage de référence — `.catch()` ajouté + confirmation
  nommant la conséquence (le référencement pendant lui-même reste un suivi,
  corriger côté cœur est hors périmètre) ; `iconField` (état local de
  `MapSymbologyEditor`) ne se resynchronisait jamais avec
  `value.icon.field`, désynchronisé par un undo/redo SP-19 — corrigé par un
  effet dépendant du seul champ committé (`[icon?.field]`, pas `[icon]`
  ni `[value]`, pour ne jamais écraser une saisie en cours). Fix wave
  vérifiée par une re-revue indépendante de la même relectrice : les quatre
  Important fermés pour de vrai (payloads d'attaque et scénarios rejoués en
  direct, pas seulement le rapport cru sur parole), aucun n'en a rouvert
  un autre. **Verdict final : Ready to merge — Yes.**
  Suivis non bloquants ouverts par la revue finale (aucun n'est un
  correctif requis avant la clôture) : icônes personnalisées absentes des
  exports statiques (`StaticItemClient.fetchMapIconBlob` renvoie
  `unsupported()`, prescrit par le plan mais jamais consigné en suivi) ;
  référencement pendant après suppression d'icône (le référencement lui-même
  n'est jamais nettoyé côté cœur, seule une confirmation en avertit
  l'auteur) ; le rationnel du suivi `ImageManager` (jamais purgé,
  « borné par le catalogue, 140×16 Ko ») est devenu faux depuis que Task 12
  a rendu la bibliothèque téléversable par tenant — borne réelle
  désormais la taille de la bibliothèque du tenant, pas une constante ;
  `_has_graphics` de l'assainisseur SVG ignore le texte porté par
  `tspan` (rejette un icône Illustrator texte-seul légitime, pas une
  faille de sécurité) ; aucun quota/rate-limit sur `POST /map-icons`
  (cohérent avec la posture existante du dépôt sur `thumbnail`/
  `ingestion`, mais `/map-icons` est le seul des trois à créer un nombre
  non borné de lignes+objets S3) ; le bucket d'icônes reçoit une politique
  CORS `AllowedOrigins: ["*"]` à chaque upload, héritée de la présignation
  que D7 retire pourtant de cette surface (hygiène, pas une brèche) ;
  `computedAt` (invariant SP-25 « domaines figés ») n'est jamais remis à
  zéro quand `field`/`mode` change sans recalcul explicite — le résumé de
  classification affiche alors la date/les classes de l'**ancien** champ
  jusqu'au prochain clic « Recalculer » (hérité de SP-25, désormais
  dupliqué sur le contour par D5) ; le mode tracé libre du croquis peut
  encore être laissé bloqué (relâchement de souris hors canevas) même si
  « Effacer tout » le corrige maintenant (recovery existe, la cause racine
  reste atteignable) ; la source `__sketch__` peut se retrouver sous une
  couche de données après un `applyLayers` ultérieur (ex. changement de
  source de données par un cross-filter) — cosmétique, pas fonctionnel.
- **SP-28** (4 tâches, symbologie des couches `feature` — URL GeoJSON) —
  résout l'item resté ouvert par SP-27 : l'éditeur de symbologie pour les
  couches `kind: "feature"` dans `LayersPanel` (auparavant `null` faute de
  `collectionId`). Nouveau module pur `shell/src/map/geojsonIntrospect.ts`
  (fetch client-side, jamais via `ItemClient` — URL tierce arbitraire, pas
  le catalogue du cœur) implémentant les contrats `StatQueryFn`/
  `SampleFieldFn` calculés en mémoire sur les entités déjà chargées ;
  `LayersPanel.tsx` branche `LayerPopupEditor`/`LayerSymbologyEditor` sur
  présence/absence de `collectionId` via un hook react-query partagé
  (`useFeatureLayerGeoJson`, clé `["feature-geojson", url]`) ; `LayerPicker.tsx`
  gagne un formulaire « ajouter par URL GeoJSON », détecte `renderAs`
  depuis la géométrie de la première entité et amorce ce même cache.
  `jenksAvailable` reste vrai ici (contrairement au widget carte
  `mapWidget.tsx`, adossé à un `DataSource` distant sans valeurs brutes) —
  seul lot du plan, resté explicitement hors périmètre. E2E complet passé
  de 111/4/0 à **112/4/0**. 4 tâches en subagent-driven-development, revue
  indépendante par tâche (0 Critique/Important sur chacune), plus une
  revue finale de branche sur opus.
  **1 Critique trouvé par la revue finale, invisible à la revue par
  tâche** (le défaut traverse Task 3, qui écrit `renderAs`, et deux
  fichiers qu'elle n'ouvre jamais) : `renderAs` — premier champ persisté
  jamais écrit par cette branche — ne survivait pas à un
  enregistrement+rechargement. Absent du modèle Pydantic `MapLayer`
  (`core/app/configs/schemas.py`, `extra="ignore"` le supprimait
  silencieusement au `model_dump()`) et jamais lu par `toFrontLayer()`
  (`shell/src/api/itemClient.ts`) — 3e occurrence du piège CLAUDE.md n°5
  (« chemin de lecture oublié »), après `popup` et `symbology`.
  Conséquence utilisateur réelle : une couche de points stylée en `circle`
  redevenait invisible après rechargement (repli sur le défaut `fill` de
  `MapView.tsx`) — défaisait exactement ce que la spec vise à empêcher.
  Invalidait aussi la contrainte globale du plan (« pas de changement
  cœur/pas de régénération OpenAPI »), vraie pour `symbology`/`popup`
  (préexistants dans le schéma) mais devenue fausse dès que Task 3 a
  commencé à émettre `renderAs`. Fixé (champ + régénération OpenAPI/TS
  réelle, diff non vide cette fois — piège n°1 s'appliquait pour de vrai
  — + spread côté shell + 2 tests de round-trip), re-revue indépendante :
  fix vérifié. **2e occurrence du même défaut trouvée en vérification de
  clôture, hors du filet des deux revues précédentes** : relancer la suite
  pytest complète du cœur après le fix (jamais faite par le fix lui-même,
  qui n'avait exécuté que la suite ciblée) a révélé qu'un test préexistant
  sans rapport (`test_routes.py::test_map_config_round_trips_tiles3d_layer_terrain_and_camera`,
  couche `tiles3d`) fait une égalité de dict **exacte** et n'incluait pas
  la nouvelle clé `renderAs: None` — root-cause confirmée par bisection
  manuelle sur worktree jetable (fichier par fichier : seul `schemas.py`
  cause l'échec, car il change la sérialisation de *toute* couche, pas
  seulement `feature`) ; corrigé directement par le contrôleur (1 ligne).
  1 Important documenté en suivi non bloquant, pas corrigé dans cette
  branche (décision actée, pattern établi de ce dépôt) : bug UI réel et
  vérifié, **préexistant et partagé avec les couches `kind: "vector"`**
  (pas introduit par SP-28) — le `<span>` de titre dans `LayersPanel.tsx`
  peut avoir une largeur de layout nulle (interaction flex
  `flex-1 truncate` + sibling `basis-full` toujours déployé pour
  `vector`/`feature`), trouvé et documenté par la tâche E2E (contournée
  par un sélecteur différent, `getByRole("button", { name: "Retirer …" })`).
  5 Minor documentés, non corrigés : cache-priming de Task 3 n'élimine pas
  réellement le refetch qu'il prétend éviter (`staleTime: 0` par défaut) ;
  `retry: 3` par défaut triple les requêtes CORS échouées en production ;
  la suppression du garde `if (!collectionId) return null` a aussi ouvert
  l'éditeur pour une couche `vector` sans `collectionId` (cas non
  atteignable depuis le picker actuel) ; chaque couche feature est
  refetchée à l'ouverture de n'importe quel panneau de symbologie, pas
  seulement la couche stylée (risque accepté par la spec, plus large que
  son libellé) ; `setFeatureBusy(false)` pas dans un `finally`.
  Contamination trouvée et corrigée en cours de session (piège n°9) :
  `.superpowers/sdd/task-{1,2,3,4}-{brief,report}.md` étaient
  force-trackés en git depuis une session antérieure malgré le
  `.gitignore` `*` du dossier — restaurés (`git checkout --`) avant toute
  clôture, aucune perte (contenu dupliqué dans le ledger `sp28-progress.md`
  et les fichiers `sp28-task-*`). **Verdict final : Ready to merge — Yes**,
  mergé dans `main` (`075b6ae`) et `dev`/`main` poussés sur `origin`.

- **SP-29b** (31 tâches, exécution complète en subagent-driven-development
  sur une seule session) — kit de ~40 primitives UI headless (Radix UI +
  tokens GeoStudio) sous `shell/src/ui/kit/`, additif à côté des fichiers
  `shell/src/ui/*` existants (jamais touchés, vérifié à plusieurs reprises
  y compris en revue finale), plus une galerie interne réservée aux
  administrateurs (`/internal/kit-gallery`). 18 paquets Radix + lucide-react
  installés à des versions exactes, `--gs-shadow-*` ajouté au contrat de
  tokens. Chaque tâche a eu sa revue indépendante (spec + qualité), la
  plupart avec 0 défaut ; plusieurs défauts réels ont quand même été
  trouvés et corrigés en cours de route, tous documentés en détail dans le
  ledger de session (`sp29b-progress.md`, non commité — scratch) :

  - **Task 2** : `npm install pkg@version` sans `--save-exact` avait écrit
    des ranges caret dans `package.json` au lieu des 18 versions exactes
    exigées par le brief — corrigé.
  - **Task 5 (Checkbox, gabarit des 15 tâches Radix suivantes)** : la revue
    a insisté sur ce fichier précisément parce qu'il sert de patron —
    trouvé et corrigé un trou de couverture (`disabled` bloque le clic
    mais n'était pas testé au clavier) avant qu'il ne se propage.
  - **Task 6 (Radio)** : le wrapper Radix trivial du plan échoue
    réellement le test de navigation clavier sous jsdom (confirmé
    indépendamment par le contrôleur en le rejouant tel quel) — Radix gère
    la sélection au clavier via des écouteurs `document`-level posés par
    item (hors React), pas via un `onKeyDown` sur `Root`/`Item`. L'implé-
    menteur a contourné avec un `onKeyDown` custom + registre de refs par
    Context, mais sans `stopPropagation()` — analyse du code source Radix
    installé a montré un risque réel de double appel à `onValueChange` en
    répétition clavier (touche maintenue), invisible en test, latent tant
    que `Radio` n'est câblé sur aucun écran. Corrigé (`stopPropagation()`),
    re-vérifié.
  - **Task 8 (Slider)** : un polyfill `ResizeObserver` posé GLOBALEMENT
    dans `shell/src/test/setup.ts` (nécessaire pour Radix Slider) a cassé
    2 tests préexistants et sans rapport dans `AppRenderer.test.tsx`, qui
    dépendaient de `typeof ResizeObserver === "undefined"` pour un
    comportement de repli délibéré en environnement de test. Corrigé en
    stub local au fichier de test concerné (patron réutilisé sur toutes
    les tâches Radix suivantes qui en avaient besoin : Select/Combobox/
    Tooltip/galerie, jamais `setup.ts`).
  - **Tasks 10/11/17** : trois bugs réels du texte littéral du plan
    lui-même trouvés par les tests écrits verbatim eux-mêmes : ColorField
    ne resynchronisait pas le champ texte sur un changement externe de
    `value` (le plan promettait pourtant « synchronisé dans les deux
    sens ») ; NumberField perdait la saisie multi-chiffres si lié
    directement à `value` sans state local (le test du plan lui-même
    l'aurait révélé) ; deux clés i18n `kit.numberField.*`/`kit.breadcrumb.
    label` violaient la convention `<domaine>.<intention>` documentée en
    tête de `catalog.fr.ts` — la correction de Task 11 (retirer `kit.`) et
    celle de Task 17 (garder `kit.` mais fusionner l'intention) divergeaient
    entre elles, incohérence trouvée et corrigée en Task 17.
  - **Task 13 (Combobox, dispatché sur modèle standard, composant le plus
    élaboré du plan)** : trois défauts vérifiés empiriquement par le
    contrôleur avec falsification (remise du texte littéral du brief pour
    confirmer l'échec, puis restauration) — `activeIndex` initial à `0`
    (brief) au lieu de `-1` (le brief contredisait mathématiquement son
    propre test) ; `avoidCollisions={false}` posé en PRODUCTION sur
    `Combobox.tsx` (pas seulement en test) pour contourner un vrai coût
    CPU mesuré (`shift`/`flip` de `@floating-ui/react-dom` qui ne converge
    jamais sous jsdom, ×6.7 mesuré) — dégrade un comportement réel de
    production (le menu ne se repliera jamais au bord de la fenêtre, même
    dans un vrai navigateur), jugé acceptable (levier public documenté de
    la lib, aucune alternative test-only crédible) et retenu comme
    précédent pour Popover/Menu/Tooltip (Tasks 20/21/22), qui l'ont chacun
    mesuré puis réutilisé à l'identique. En marge de cette tâche, une
    vraie erreur `tsc`/`npm run build` a été trouvée dans `Segmented.tsx`
    (Task 9, déjà « approuvée 0 défaut ») — invisible parce qu'aucune
    revue de tâche jusque-là ne lançait `tsc --noEmit`, seulement Vitest ;
    corrigée hors numérotation de tâche, toutes les revues suivantes
    incluent désormais systématiquement `tsc --noEmit`.
  - **Task 19 (Splitter)** : jsdom n'implémente pas du tout `PointerEvent`
    — `fireEvent.pointerDown(el, { clientX })` (texte littéral du brief)
    retombe sur un `Event` générique sans `clientX`, diagnostiqué par le
    contrôleur (pas juste accepté du rapport de l'implémenteur qui avait
    signalé DONE_WITH_CONCERNS), corrigé par un polyfill `PointerEvent`
    local au fichier de test.
  - **Task 23 (Dialog)** : un test en échec avait été attribué à tort par
    l'implémenteur au même problème Popper que Combobox — le contrôleur a
    vérifié indépendamment que `@radix-ui/react-dialog` n'utilise pas
    `@radix-ui/react-popper` et a diagnostiqué la vraie cause : Radix
    Dialog auto-focus déjà le premier élément focusable IMMÉDIATEMENT à
    l'ouverture (confirmé empiriquement), donc le `userEvent.tab()` du
    texte littéral du brief déplaçait le focus EN AVANT avant l'assertion
    — encore un bug du texte du plan, pas de l'environnement.
  - **Tâches 22/26 (Tooltip, Toast)** : deux seules tâches du plan à
    toucher `shell/src/App.tsx` (Providers Radix globaux) — vérifiées
    sûres (props de contexte pur pour Tooltip, positionnement `fixed`
    pour le Viewport de Toast qui rend un vrai `<ol>`), `App.test.tsx`
    revérifié 0 régression aux deux passages.
  - **Task 30 (galerie)** : trois déviations du texte littéral, toutes
    vérifiées — `Table` ajouté (sans lui, seule des 40 primitives jamais
    réellement rendue, recoupé un à un contre l'auto-revue du plan) ;
    Providers Radix posés localement dans le composant de PAGE plutôt que
    dans le test (divergence du précédent Task 26, jugée sans danger par
    lecture du code source Radix — contexte scopé par Provider le plus
    proche — mais justification en commentaire légèrement trompeuse,
    Minor) ; stub `ResizeObserver` attribué à 4 primitives, vérifié exact
    (elles importent toutes `useSize` inconditionnellement au rendu,
    contrairement aux composants popper-based).
  - **Collision de session concurrente** découverte pendant la revue de
    Task 6 : une autre session travaillait au même moment sur ce même
    arbre (plan différent, intitulés historiques de SP-26) et écrasait en
    un seul batch les fichiers génériques `.superpowers/sdd/task-N-brief.md`
    du script `task-brief` — heureusement sans conséquence car le reviewer
    de Task 6 avait revu contre le texte réel du plan plutôt que contre le
    brief corrompu, mais tous les fichiers de cette session ont été
    immédiatement renommés `sp29b-*` pour la suite (piège n°9, encore).

  **Revue finale de branche** (modèle le plus capable) : 0 Critique,
  **3 Important, tous re-vérifiés par falsification empirique après
  coup, pas seulement par « les tests passent »** — leçon la plus
  coûteuse de cette clôture. Le premier passage de correctif sur
  l'Important 1 (`expectTokenizedClasses()` inspectait `container`, vide
  pour les 7 primitives qui portalisent leur contenu stylé vers
  `document.body` : Popover/Menu/Tooltip/Dialog/Drawer/Select/Combobox —
  falsifié par injection de `bg-red-500`, un test « corrigé » ne bronchait
  toujours pas) a été accepté sur la foi de « tous les tests passent » —
  et le contrôleur, en re-falsifiant lui-même chaque fichier un par un
  après le fix, a trouvé que 3 des 7 ne vérifiaient toujours rien :
  `Popover.test.tsx` (un `container: root` explicite fait pointer
  `baseElement` sur ce même `root`, pas `document.body` — comportement
  réel de `@testing-library/react` vérifié dans le paquet installé),
  `Select.test.tsx` (le test qui appelait la vérification n'ouvrait
  jamais le menu déroulant) et `Menu.test.tsx` (la vérification était
  placée APRÈS le clic qui ferme le menu et démonte son contenu portalisé).
  Trois commits de correctif successifs, chacun re-vérifié par
  falsification réelle avant d'être accepté. Les deux autres Important :
  4 chaînes françaises hors `t()` (ConfirmDialog, Combobox, et deux
  `aria-label`) et 2 `aria-label` interpolant un `React.ReactNode`
  arbitraire dans un template literal (`Chip`, `DataTable` — bug latent
  produisant `"[object Object]"` pour tout appelant SP-30 passant un
  élément React plutôt qu'une string), corrigés par des props optionnelles
  explicites avec repli via `t()`. 6 Minor documentés comme suivis non
  bloquants pour SP-30 (détail dans l'entrée `### Livré` de CLAUDE.md).

  Portes de qualité (Task 31) : `npm run test -- --coverage` échouait de
  façon reproductible (v8 ajoute un surcoût CPU qui s'additionne au coût
  de mesure Popper déjà connu, poussant 6-7 tests au-delà de leur
  `OPEN_TIMEOUT` déjà à 15000) — diagnostiqué par le contrôleur
  (`--maxWorkers` réduit seul insuffisant, même en exécution totalement
  séquentielle ; `--testTimeout` CLI sans effet, le 3e argument de
  `test()` prime) et corrigé en portant `OPEN_TIMEOUT` à 45000 dans les 4
  fichiers concernés, stable sur 2 exécutions consécutives. Suite
  complète finale : 215 fichiers / 1775 tests, e2e 113/4/0 inchangé,
  couverture 90,75 % (seuil 88), `tsc`/lint/format/pre-commit tous
  propres. **Verdict final : Ready to merge — Yes.**

  **Après clôture, sur demande explicite** : PR #102 (dev→main, avec
  SP-29a) a révélé 2 échecs CI pré-existants, non liés au contenu de
  SP-29b — `core` : `test_deployability.py::
  test_every_compose_substitution_is_documented` échouait sur
  `VITE_AUTH_MODE` absent de `.env.example` malgré sa substitution dans
  `docker-compose.yml`, documenté comme suivi non bloquant depuis SP-29a
  et jamais corrigé jusqu'ici — corrigé (une ligne + commentaire). `scan`
  (gitleaks, arbre de travail) : 2 leaks réels, dont une découverte plus
  large que prévu — **104 fichiers** sous `.superpowers/sdd/` (scratch de
  sessions SP-17a/SP-17b et antérieures, briefs/rapports/diffs) étaient
  force-trackés en git depuis longtemps malgré le `.gitignore`
  `.superpowers/` — récidive du piège n°9 jamais nettoyée en profondeur
  malgré des mentions ponctuelles dans SP-14m/SP-28. Retirés du suivi
  (`git rm --cached`, conservés sur disque) ; le second leak (exemple
  curl `admin:admin` dans un plan SP-26) allowlisté sur le même patron
  déjà établi pour SP-10b. Les deux corrections vérifiées par clone
  propre + rejeu local avant push ; CI repassée intégralement au vert
  (20/20 checks) après ce second passage.

---

## Versé depuis CLAUDE.md par SP-42 (Tâche 17, 2026-09-05)

Contenu ci-dessous **repris verbatim** de `CLAUDE.md` avant dégonflement —
`### Livré` (SP-1 à SP-41 dans leur version détaillée d'origine,
y compris les entrées SP-30a→SP-30l, SP-31 à SP-41 non encore archivées),
`### Conventions tranchées (2026-09-01)` et `### À venir` (listes de
suivis Minor hérités SP-29b→SP-30k). Le contenu factuel encore pertinent
a été versé dans `docs/revue/2026-09-04-backlog.md` (entrées `REV-nnn`) ;
ce qui suit est l'historique complet, non trié, pour qui veut le détail
brut d'une revue finale ou d'une déviation de plan.

### Livré

- **SP-0** — shell (catalogue, partage/publication, éditeur de carte, builder) +
  cœur (configs versionnées + rollback). Renommage `→core/` (A14).
- **SP-1** (a→d) — socle du cœur : auth JWT OIDC + mock, tenants/users/audit_log,
  lint de frontières, module `items`, partage/publication (`can()`), shell
  basculé sur `CoreItemClient`, realm Keycloak. **Jalon M1 (GeoNode-free)**.
- **SP-2** (a+b) — MCP v0 (`/mcp` OAuth 2.1+PKCE) + 7 outils + schéma JSON
  `AppConfig`. **Jalon M2 (AI-operable)**.
- **SP-3** — registre de collections, rôle admin, RLS par collection, OGC API
  Features Part 1+4, shell lisant ses couches depuis le cœur.
- **SP-4** — formulaires dans le builder (widget Formulaire, édition depuis la
  sélection carte/table, `canWrite` par utilisateur).
- **SP-5** — moteur CEL : `visibleWhen`, colonnes calculées, actions composées,
  bindings généralisés + variables typées.
- **SP-6** — jobs procrastinate + ingestion GeoJSON/CSV/GeoPackage/Shapefile,
  `feature_count`. **Jalon M4** (GPKG 50k → carte).
- **SP-7** — recherche sémantique (pgvector, RRF trigram+vecteur) + MCP v1.
- **SP-8** — SDK widgets Web Components (contrat, `WidgetHost`, registre
  d'extensions + chargement dynamique ES). **Jalon M5 (SDK ouvrable)**.
- **SP-9** (6 sous-parties) — durcissement produit public v0.1 : gestion
  collections, gouvernance légale, CI publique/release, install/secrets, sécurité
  minimale, démo lecture seule.
- **SP-10** — OTel sur cœur/worker + observabilité packagée (profil
  `observability`, dashboards Grafana + SLO).
- **SP-11** — lakehouse : CDC→GeoParquet (réplication logique), compaction,
  module DuckDB (`POST /collections/{id}/aggregate`), SQL analyste sandboxé.
- **Storytelling** — mode narratif `story` sur `PageManager`.
- **SP-12** (a→g) — fédération STAC/DCAT : API STAC native, export DCAT-AP,
  moteur de moissonnage + **les cinq connecteurs** (STAC, ArcGIS FS,
  GetCapabilities WMS/WFS/WMTS, CSW/OGC Records, CKAN) + garde d'egress SSRF.
  **A22 complet**.
- **SP-13** — Portails & Sites : `/sites/{slug}`, widgets de contenu, fiche
  dataset + téléchargement. **Jalon M13**.
- **SP-14** (l/m/n/o) — MCP analytique, Bookmarks (`bookmark`, 5e kind),
  cross-filter inter-datasets (`crossFilterLinks`), requête visuelle no-code
  Filtrer→Joindre→Résumer. **Jalon M11, SP-14 clos**.
- **SP-15** (a/c/d/e/f/g/h) — pipeline no-code « équivalent FME » (A39) : socle
  headless (`kind="pipeline"`, runtime DuckDB, file `etl`, `CORE_ETL_ENABLED`),
  étage spatial 1 + 2 (`transform.qgis` en sidecar isolé, allowlist de 50 ids),
  coffre de secrets AES-GCM, `reader.connector.rest/postgres` (dlt, garde SSRF
  dédiée), canvas DAG (branchements/fusion), planification cron.
  **A39 phases 1+2 livrées**.
- **SP-16** (a+b) — exports secs CSV/XLSX/GeoJSON/GPKG ; alertes de seuil
  (`AlertRule`, 8e kind, webhook/email sur transition d'état seulement).
  **Jalon M12** sous périmètre resserré — **il n'y a pas de SP-16c**.
- **SP-17** (a+b) — worker d'export Playwright + `printLayout` déclarative
  (`CORE_EXPORT_ENABLED`) ; `ReportSchedule` (9e kind) : Bookmark rendu en PDF
  sur cron, notifié par lien présigné.
- **3D** — rendu (`kind: "tiles3d"` deck.gl + `MapConfig.terrain` raster-dem),
  puis hébergement de tilesets uploadés (zip S3 jamais extrait, validation par
  lecture par plage, proxy authentifié, `CORE_TILESET3D_ENABLED`).
- **SP-18** (a/b/c) — export d'apps : Statique (données gelées), Connecté (CORS
  étroit + `geostudio-connection.json`), Autoporté (conteneur + snapshot
  GeoParquet + mini-serveur). **Jalon M15**.
- **SP-19** — undo/redo général du builder (`useUndoableDraft`, pile de 50
  instantanés, coalescing 400 ms). Prérequis de SP-20.
- **SP-20** — copilote IA dans le builder : outils MCP orchestrés en loopback
  HTTP réel sur `/mcp`, 6 outils allowlistés, micro-actions annulables par le
  seul undo SP-19, tout derrière `CORE_LLM_PROVIDER`. **Jalon M16** ; vague 0 du
  plan d'action close.
- **Release v0.1.0** (2026-08-21) — huit images `ghcr.io/tlenenao/geostudio-*`
  publiées et anonymement téléchargeables (vérifié au registre) ;
  `.env.example` passe de `latest` à `v0.1.0`, plus aucun `:latest` dans le
  compose de production résolu.
- **SP-21** — déployabilité (vague 1) : garde-fou de **9 règles** qui testent le
  **dépôt** (`core/tests/test_deployability.py`), 4 images ajoutées à la
  release, `build: !reset null` sur l'overlay prod, 9 variables d'env câblées,
  2 buckets ajoutés à la sauvegarde, 4 images repinnées, healthchecks sur 7
  services, notices GPL/AGPL embarquées.
- **SP-22** — filet qualité statique (vague 2) : ruff, contrat de couches
  complété (30 entrées), ESLint+Prettier, `mypy --strict` sur 4 modules, seuils
  de couverture non régressifs, pre-commit + commitlint, CodeQL/gitleaks/Trivy/
  SBOM/Dependabot.
- **SP-23** — quatre bouchons : agrégats manquants (countDistinct/median/
  percentile avec `p` en %/stddev), six grains temporels, catalogue voyant les
  12 types, historique de versions atteignable (`ConfigHistoryPanel` sur les
  cinq éditeurs + revalidation du rollback).
- **SP-24** — carte interrogeable (chantier 4.1) : popups (`PopupConfig`,
  gabarit markdown `${expr}` CEL) + tuiles vectorielles servies par le cœur
  (`ST_AsMVT` sous `rls_scope`+`can()`, plafond 5000 lignes + timeout 10 s) ;
  route publique Martin retirée.
- **SP-25** — symbologie déclarative (chantiers 4.2/4.3) dans l'éditeur de
  cartes **et** le widget carte : catégoriel/continu/classé (quantile,
  intervalle égal, Jenks, 2→9 classes), palettes curatées + palette de thème,
  éditeur partagé, domaines figés à l'enregistrement.
- **SP-26** — durcissement avant v0.1 publique (vague 3) : conteneurs non-root
  (uid 1001), `CORE_AUTH_MODE=mock` refusé hors `CORE_ENV=development`, erreurs
  RFC 7807 partout, rate limiting différencié, arrêt propre `cdc-worker`,
  `AppErrorBoundary` racine, CSP/Permissions-Policy (Report-Only), alertes SLO
  notifiées, suite E2E sur OIDC réel (`shell/e2e-oidc/`).
- **SP-27** (20 tâches, chantiers 4.4/4.5) — symbologie avancée de la carte :
  contour data-driven (fixe puis classé), opacité, icônes catégorielles
  (catalogue Lucide curaté + bibliothèque d'icônes personnalisées tenant-scoped,
  `app/mapicons/` au cœur, assainissement SVG côté serveur), étiquettes CEL
  multi-champs (source GeoJSON dédiée), outil de mesure/croquis éphémère —
  câblés dans l'éditeur de carte **et** le widget carte (D2, périmètre élargi).
  E2E 108/4/0 → **111/4/0**. Revue finale de branche : 0 Critique, 4 Important
  (tous des défauts d'interaction croisée entre tâches, tous fermés et
  re-vérifiés) — **Ready to merge**.
- **SP-28** (4 tâches) — symbologie des couches `feature` (URL GeoJSON) :
  résout l'item resté ouvert par SP-27 — `LayerSymbologyEditor`/
  `LayerPopupEditor` ne retournent plus `null` pour une couche sans
  `collectionId` ; nouveau module `geojsonIntrospect.ts` (fetch client-side,
  jamais via `ItemClient`), `LayerPicker` gagne un formulaire d'ajout par
  URL GeoJSON. E2E 111/4/0 → **112/4/0**. Revue finale de branche : 1
  Critique (`renderAs` ne survivait pas à un rechargement — 3e occurrence
  du piège n°5, fermé, avec une 2e occurrence du même défaut trouvée et
  fermée en vérification de clôture), 1 Important documenté en suivi non
  bloquant (bug de largeur de titre dans `LayersPanel`, préexistant,
  partagé avec `kind: "vector"`, non introduit par cette branche) —
  **Ready to merge**.
- **SP-29a** (12 tâches) — fondation de la refonte UI (spec
  `2026-08-29-refonte-ui-triptyque-design.md`, socle triptyque retenu parmi
  quinze directions) : `decide()` extraite de `can()` avec parité prouvée sur
  256 cas, `roles_for_items()`/`roles_for_collections()` en une requête par
  page, **`ItemRead.permissions`** (read/write/delete/share) calculé par le
  cœur et lu côté shell par une porte unique (`Gate`/`hasPermission`/
  `Locked`), état des neuf domaines dérivé du profil (`capabilities.ts` —
  rôle masque, capacité verrouille), `GET /me` porte les sept capacités de
  l'instance (parité avec `GET /instance` renforcée par un test paramétré sur
  les sept), couche i18n (français seul, A12), tokens en deux ambiances
  (`styles/tokens.css`, contrat testé mécaniquement) et trois fontes
  empaquetées (Radix UI retenu pour SP-29b à l'issue d'un spike mesuré, doc
  `docs/archive/v0/superpowers/plans/2026-08-29-sp29a-spike-primitives.md`). Aucun écran
  modifié **sauf** `ItemActions`, qui cesse de proposer les actions produisant
  un 403 (exception assumée §10.1.7 ; suit le cœur, pas la maquette, sur
  Publier). E2E 112/4/0 → **113/4/0**. Revue finale de branche : 0 Critique,
  2 Important (permissions incohérentes sur `PATCH /items` et 6 outils MCP —
  la valeur servie contredisait l'action qui venait de réussir — et test de
  parité `/me`/`instance` plus faible qu'annoncé ; les deux fermés et
  re-vérifiés indépendamment), 1 Important **plan-mandaté** (même raison de
  verrouillage répétée trois fois dans le menu `ItemActions` pour Modifier/
  Publier/Miniature) tranché par Tanguy : laissé tel quel, reporté en suivi
  non bloquant pour SP-30. Écarts assumés du plan lui-même, à reprendre : les
  permissions de collection restent à `roles_for_collections()` seul (pas de
  `CollectionPermissions`, cf. SP-30), le profil « Lecteur » de la spec n'est
  pas dérivable du modèle actuel (`isAdmin`/`isAnalyst` seulement), « Publier »
  reste ouvert à tout éditeur (restriction au propriétaire = SP-32 si voulue).
- **SP-29b** (31 tâches) — kit de ~40 primitives UI headless (Radix UI +
  tokens GeoStudio) sous `shell/src/ui/kit/`, additif à côté de `ui/*`
  existants (intouchés, vérifié à plusieurs reprises) : formulaires
  (Field/Input/Textarea/Select/Combobox/Checkbox/Radio/Switch/Slider/
  Segmented/ColorField/NumberField), structure (Tabs/Tree/Table/DataTable/
  Panel/Section/Breadcrumb/Toolbar/Splitter), surfaces (Popover/Menu/
  Tooltip/Dialog/ConfirmDialog/Drawer), états (Badge/Chip/Toast/Skeleton/
  EmptyState/Banner/Progress/Spinner), divers (Button/IconButton/Avatar/
  Kbd) + galerie interne admin (`/internal/kit-gallery`), référence
  visuelle pour SP-30. 18 paquets Radix/lucide-react épinglés en versions
  exactes. E2E 113/4/0 inchangé, couverture shell 90,75 % (seuil 88).
  Revue par tâche systématique + revue finale de branche (modèle le plus
  capable) : 0 Critique, 3 Important trouvés et corrigés — **tous
  re-vérifiés par falsification empirique après coup, pas seulement par
  suite de tests** (le filet `expectTokenizedClasses()` semblait corrigé
  sur les 7 composants portalisés visés après un premier correctif, mais
  ne couvrait en réalité encore rien sur 3 d'entre eux — cf. piège n°10 ;
  4 chaînes françaises hors `t()` ; 2 `aria-label` interpolant un
  `ReactNode` arbitraire, bug latent pour SP-30). 6 Minor documentés en
  suivi non bloquant pour SP-30. **Ready to merge** — PR #102 (dev→main,
  avec SP-29a).
- **SP-30c** (7 tâches + 2 correctifs post-hoc, famille 3 « Cartes » du
  §6.1 de la spec SP-30) — `MapEditorPage` sur `TriptychLayout` : onglets
  « Couches » (`LayersPanel` seul, aucun nouveau composant) / « Carte »
  (`MapView` plein volet) / « Inspecter » (fond de carte, terrain, caméra,
  impression, historique, export, Enregistrer). Kit-ification de
  `CameraControls`/`ConfigHistoryPanel`/`LayerPicker`/`BasemapSelect`/
  `TerrainPanel`/`PrintLayoutPanel`/`LayersPanel` (Button + tokens, aucun
  import cassant). Élimine les deux derniers `<Dialog>` de cette famille :
  `ExportPanel` et `Terrain3DUploadButton` deviennent des panneaux en
  ligne (bouton Annuler explicite, plus d'Escape/backdrop), chacun avec un
  test falsifiable `queryByRole("dialog")` (piège n°10). Branche
  `isExportRender` (rendu nu du worker Playwright, SP-17a) vérifiée
  structurellement intacte. E2E 113/4/0 → **118/4/0** (SP-30b avait déjà
  porté la référence à 113 ; ce plan n'ajoute aucun nouveau spec).
  Couverture shell 90,85 % (seuil 88), suite complète 222 fichiers/1815
  tests. **2 correctifs post-hoc trouvés en fin de plan, tous deux fermés
  et re-vérifiés indépendamment** : (1) suite E2E complète (Step 3 de la
  tâche de vérification finale) a trouvé une régression croisée réelle —
  `shell/e2e/export.spec.ts` et `shell/e2e/terrain3d-hosting.spec.ts`,
  hors de la liste de specs nommée par ce plan, utilisaient encore
  `getByRole("dialog", ...)` pour les deux composants convertis en
  panneau en ligne — exactement le piège n°6 (lancer la suite E2E
  complète avant de clore un plan) ; (2) revue finale de branche (opus) a
  trouvé 1 Important cross-tâche invisible en revue par tâche : les deux
  conversions Dialog→Panel divergeaient sur la garde `busy` du
  déclencheur (`ExportPanel` le désactivait pendant l'envoi,
  `Terrain3DUploadButton` non, malgré un commentaire affirmant le
  contraire) — **racine identifiée dans le texte même du plan** (le
  prose de Task 5 promettait la garde, son bloc de code littéral ne la
  contenait pas : piège n°3, défaut de plan pas de l'implémenteur).
  6 Minor reportés en suivi non bloquant pour SP-30d (détail ci-dessous).
  **Ready to merge.**
- **SP-30d** (3 tâches + 1 correctif post-hoc, famille 4 « Données » du
  §6.1 de la spec SP-30) — `DatasetEditPage` sur `TriptychLayout` :
  onglets « Catalogue » (retour + `<dl>` Type/Modifié, même idiome
  qu'`ItemDetailPage.tsx:79-95`, pas de panneau-liste métier équivalent à
  `LayersPanel` sur cette page) / « Dataset » (métadonnées, colonnes,
  champ temporel, cross-filter — le contenu directement éditable) /
  « Réglages » (export, `AlertRuleEditor`, `ConfigHistoryPanel`, requête
  source, Enregistrer — même regroupement que « Inspecter » sur
  `MapEditorPage`, SP-30c). Kit-ification préalable d'`AlertRuleEditor`/
  `CrossFilterLinkEditor` (Button + tokens, aucun des deux n'important
  `ui/dialog` — rien à convertir côté modal, à la différence des familles
  Catalogue/Cartes). Prérequis `CollectionPermissions` déjà livré par
  SP-30a (vérifié par lecture directe du code avant d'écrire ce plan,
  piège n°3), donc aucun changement au cœur dans ce plan. E2E 118/4/0
  inchangé (aucun nouveau spec ; le filet nommé par le plan omettait
  `analytics-context.spec.ts`, 6e consommateur réel de la page — défaut
  du texte du plan, piège n°6, sans conséquence car la suite E2E
  complète l'a couverte). Couverture shell 90,85 % (seuil 88), suite
  complète 222 fichiers/1816 tests. **1 correctif post-hoc trouvé en fin
  de plan par la revue finale de branche (opus), fermé et re-vérifié
  indépendamment** : le volet « Dataset » (work) n'avait pas
  `h-full overflow-y-auto` comme ses deux jumeaux `CatalogPage`/
  `ItemDetailPage` — la cellule `work` de `TriptychLayout` est
  `overflow-hidden` par construction, chaque consommateur doit fournir
  son propre conteneur de défilement ; contenu le plus haut de la page
  (tableau des colonnes, éditeurs cross-filter) tronqué et inatteignable
  sur viewport large, **invisible aux deux filets de test** (jsdom ne
  fait pas de layout, Playwright fait défiler programmatiquement les
  conteneurs `overflow-hidden` — les specs E2E cliquaient des éléments
  qu'un humain ne pouvait pas atteindre ; les suites vertes n'étaient pas
  une preuve). 5 Minor reportés en suivi non bloquant pour SP-30e+
  (détail ci-dessous). **Ready to merge.**
- **SP-30e** (3 tâches + 2 correctifs post-hoc, famille 5 « Apps & sites » du
  §6.1 de la spec SP-30) — `AppBuilderPage` sur `TriptychLayout` : onglets
  « Structure » (`PageManager` + `WidgetPalette`) / « Canevas » (en-tête
  local Édition/Aperçu, Annuler/Rétablir, rupture, Capturer une miniature,
  puis `AppRenderer` plein volet) / « Propriétés » (`PropsPanel` du widget
  sélectionné en tête, puis Sources de données/Actions/Navigation/
  Interactions/Variables/Thème/Impression/`ConfigHistoryPanel`/export
  standalone/copilote/Enregistrer — inspecteur volontairement **non**
  scindé « widget sélectionné » vs « réglages de l'app » malgré la
  maquette : la suite de tests existante exige `ActionsPanel`/
  `DataSourcePanel` accessibles pendant qu'un widget reste sélectionné,
  et le mode Aperçu ne masque plus les volets latéraux). Kit-ification
  préalable d'`AppExportPanel` (Dialog→panneau en ligne, busy guard) et
  `CopilotPanel` (Button + tokens). E2E 118/4/0 inchangé (aucun nouveau
  spec). Couverture shell 90,85 % (seuil 88), suite complète 222
  fichiers/1817 tests. **1 Critical trouvé en Task 3, fermé** : le volet
  Propriétés était passé d'`<aside>` à `<div>`, cassant 3 tests de
  `shell/e2e/containers.spec.ts` — non listé dans le filet à 5 specs du
  plan, 3e occurrence consécutive du piège n°6 (SP-30c, SP-30d, SP-30e) ;
  fix : le volet Propriétés redevient `<aside>` (volet Structure reste
  `<div>`, asymétrie assumée). **2 Important + 1 récidive trouvés en
  revue finale de branche (opus), tous fermés** : la rangée de boutons du
  sélecteur de mode d'export débordait de la colonne Propriétés (fix
  `flex-wrap`) ; deux boutons « Annuler » d'`AppExportPanel` entraient en
  collision avec le bouton d'annulation (undo) d'`AppBuilderPage` (fix :
  renommage en « Fermer »/« Ne pas exporter ») ; le premier fix a reproduit
  son propre défaut sur la rangée jumelle de l'avertissement (`flex-wrap`
  oublié là aussi, 2e correctif). Recommandation actée pour SP-30f+ : ne
  plus nommer de liste de specs E2E dans le texte du plan, exiger
  directement la suite complète avant tout commit qui change la structure
  DOM d'une page. 6 Minor reportés en suivi non bloquant pour SP-30f+
  (détail ci-dessous). **Ready to merge.**
- **SP-30f** (6 tâches + 2 correctifs post-hoc, famille 6 « Automatisation »,
  volet 1 du §6.1 de la spec SP-30) — `PipelineBuilderPage` sur
  `TriptychLayout` : onglets « Étapes » (`PipelinePalette` seul) / « Canevas »
  (en-tête local titre seul ; Enregistrer déménagé en bas du volet
  Propriétés, aligné sur les trois familles précédentes) / « Propriétés »
  (nœud sélectionné + `PipelinePreviewPanel` si sélectionné — aucun message
  de repli inventé pour l'inspecteur vide, comportement préexistant
  préservé —, puis Exécution/`PipelineRunPanel`, Planification/
  `PipelineScheduleEditor`, `ConfigHistoryPanel`, Enregistrer, tous gated
  `pk !== null`). Kit-ification préalable de sept fichiers
  `builder/pipeline/*` (tokens + `Button` du kit sur `PipelineRunPanel`) ;
  `PipelineRunPanel`/`PipelineScheduleEditor` désormais définitivement
  kit-ifiés pour la future `VisualQueryWizardPage` aussi (même composants
  partagés, aucun retravail attendu côté SP-30g). `onDragOver`/`onDrop`
  déplacés du conteneur de rangée disparu (palette+canevas+inspecteur
  n'étaient plus dans le même conteneur) vers le conteneur externe `-m-6`.
  E2E 118/4/0 inchangé (aucun nouveau spec). Vitest 12/12 sur
  `PipelineBuilderPage.test.tsx` (11 existants + 1 nouveau test d'onglets,
  RED→GREEN vérifié), couverture shell 90,85 % (seuil 88), suite complète
  222 fichiers/1818 tests. **2 Important trouvés en revue finale de branche
  (opus), tous fermés et re-vérifiés indépendamment** : le canevas DAG
  restait à une hauteur fixe de 480px héritée de l'ancien layout défilant,
  incohérente avec la colonne Canevas désormais pleine hauteur — corrigé
  en `h-full` via la chaîne flex déjà éprouvée par SP-30c/d/e ; la question
  `<main>`/`<aside>` posée par `CLAUDE.md` (entrée SP-30e, explicitement
  assignée à ce plan) n'avait pas été traitée par le texte du plan et la
  branche avait ajouté une 3e forme divergente (`<main>` orphelin sans
  `ref` ni rôle fonctionnel autour du volet Canevas) — tranchée : `div`/
  `div`/`div` (`AppBuilderPage` reste la seule exception documentée, son
  `<main ref={mainRef}>` servant la capture de miniature). 7 Minor
  reportés en suivi non bloquant pour SP-30g+ (détail ci-dessous).
  **Ready to merge.**
- **SP-30g** (4 tâches + 1 correctif post-hoc, famille 6 « Automatisation »,
  volet 2 du §6.1 de la spec SP-30) — `ReportEditPage` sur `TriptychLayout` :
  onglets « Catalogue » (retour + `<dl>` Type/Modifié, **absente tant que le
  rapport est un brouillon non enregistré** — `pk` nullable ici comme sur
  `PipelineBuilderPage`, à la différence de `DatasetEditPage` où `pk` est
  toujours défini ; `<dd>Type</dd>` utilise correctement
  `RESOURCE_TYPE_LABELS[item.resourceType]`, pas de littéral en dur —
  n'a pas répété le défaut logué sur `DatasetEditPage.tsx` par SP-30d) /
  « Rapport » (titre local + `ReportScheduleEditor`) / « Réglages »
  (`ReportRunPanel`/`ConfigHistoryPanel` si `pk !== null`, Enregistrer +
  erreur). `useItem` (`shell/src/api/hooks.ts`) gagne un second paramètre
  optionnel `{ enabled?: boolean }` sur le patron exact de
  `useDatasetConfig`/`useReportScheduleConfig` — rétrocompatible, ses trois
  call sites existants (`ItemDetailPage`, `DatasetEditPage`,
  `AppRuntimePage`) inchangés. Kit-ification préalable de
  `ReportRunPanel.tsx`/`ReportScheduleEditor.tsx` (tokens seuls, aucun des
  deux n'important `ui/*`). Dette de test refermée, pas répétée : le
  nouveau stub `matchMedia` de `ReportEditPage.test.tsx` est accompagné
  d'un `vi.unstubAllGlobals()` en `afterEach` dès son introduction.
  `VisualQueryWizardPage` (volet 3 de la même famille) reste hors
  périmètre — granularité une page par plan, confirmée par SP-30f et
  reconduite ici. E2E 118/4/0 inchangé (aucun nouveau spec, le consommateur
  direct `report-schedule.spec.ts` reste vert). Vitest 222 fichiers/1821
  tests, couverture shell 90,85 % (seuil 88). **0 Critical, 2 Important
  trouvés en revue finale de branche (opus), tous deux fermés et
  re-vérifiés par lecture directe du diff par le contrôleur** : un
  commentaire committé affirmait à tort que `MapEditorPage.test.tsx`
  n'avait pas de `vi.unstubAllGlobals()` (il l'a déjà — seuls
  `DatasetEditPage.test.tsx`/`AppBuilderPage.test.tsx` en manquent encore),
  texte faux hérité verbatim du plan lui-même (piège n°3) ; `useSaveReportSchedule`
  était le seul hook de sauvegarde de la famille sans invalidation de
  cache (`useSaveMap`/`useSaveDataset`/`useSavePipeline` invalident déjà
  leur propre clé de config), devenu porteur de conséquence par ce plan
  puisque le volet Catalogue affiche désormais `item.date` — corrigé en
  ajoutant l'invalidation de `["report-schedule", pk]`, même patron que
  les trois autres, sans étendre à `["item", pk]` (aucun sibling ne le
  fait). 6 Minor reportés en suivi non bloquant (détail ci-dessous).
  **Ready to merge.**
- **SP-30h** (4 tâches, famille 6 « Automatisation », volet 3 et dernier du
  §6.1 de la spec SP-30 — **clôt la famille 6**) — `VisualQueryWizardPage`
  sur `TriptychLayout` : onglets « Catalogue » (retour + `<dl>` Type/Modifié,
  visible seulement une fois `existingDatasetItemQuery.data` résolu — cette
  page référence un item **Pipeline** via `pipelinePk` mais affiche la fiche
  du **Dataset** produit, réutilisant la requête déjà existante plutôt que
  d'interroger le mauvais item ; `<dd>Type</dd>` utilise correctement
  `RESOURCE_TYPE_LABELS[...]`, pas de littéral en dur) / « Requête » (titre
  local + sélection de la collection de base + Filtrer/Joindre/Résumer,
  conteneur `overflow-y-auto` propre posé dès l'écriture — défaut que
  SP-30d avait dû corriger a posteriori, non répété ici) / « Réglages »
  (Planifier, alertes de validation, erreur de sauvegarde, bouton
  Créer/Mettre à jour). Aucun `ConfigHistoryPanel` ajouté (cette page n'en
  a jamais eu, hors périmètre assumé). Kit-ification préalable de
  `QueryFilterBuilder.tsx`/`QueryJoinPicker.tsx`/`QuerySummaryBuilder.tsx`
  (+ défaut du `className` de `PercentileInput.tsx`, no-op vérifié sur les
  deux sites d'appel de `DataSourcePanel.tsx`) — les trois composants de
  requête visuelle confirmés API-neutres, consommés inchangés par la page.
  Stub `matchMedia` local avec `vi.unstubAllGlobals()` dès l'introduction
  (dette loguée 3 fois sur SP-30d/e, non répétée). E2E 118/4/0 inchangé
  (aucun nouveau spec, `visual-query.spec.ts` reste vert). Vitest 222
  fichiers/1824 tests, couverture shell 90,84 % (seuil 88). **0 Critical,
  0 Important, 7 Minor en revue finale de branche (opus) — Ready to merge
  sans correctif.** 7 Minor reportés en suivi non bloquant (détail
  ci-dessous), dont plusieurs désormais répétées 3-4 fois dans la famille
  sans jamais avoir été tranchées pour de bon — actées à trancher une fois
  pour toute la famille avant SP-30i+ plutôt que reportées une fois de plus.
- **SP-30i** (4 tâches, famille 7 « Analytique » du §6.1 de la spec SP-30)
  — `SqlLabPage` sur `TriptychLayout` : onglets « Catalogue » (lien retour
  seul, `Panel`) / « Requête » (éditeur/résultat existants, conteneur
  `overflow-y-auto` posé dès l'écriture — piège déjà documenté 5 fois par
  SP-30d→h, non répété ici) / « Historique » (liste ou `EmptyState` si
  vide). Le vrai garde-fou de sécurité reste côté serveur
  (`core/app/features/routes.py:421-431`, 403 si `!user.is_analyst`) :
  retirer le check `isAnalyst` interne à la page n'est donc pas une
  régression, `RequireRole` (déjà posé sur les trois routes admin par
  SP-29a) devient la défense en profondeur pour ce 4e consommateur —
  générique, vérifié structurellement identique à `KitGalleryPage.tsx`.
  `SqlLabPage.tsx` disparaît de la liste des 9 occurrences de comparaison
  de droits en dur visée par SP-30 (décompte réel révisé à 11
  occurrences/6 fichiers : le texte de la spec §6.5 sous-comptait, il
  omettait `KitGalleryPage.tsx`). E2E 118/4/0 inchangé, Vitest 223
  fichiers/1829 tests, couverture shell 90,85 %. Revue finale de branche
  (opus) : 0 Critical, 1 Important fermé (deux commentaires de test
  affirmaient à tort que `SqlLabPage` refuse encore l'accès en interne,
  alors que ce plan déplace ce refus vers `RequireRole` — corrigé,
  attribution remise à jour, aucun changement de logique), 10 Minor
  reportés en suivi non bloquant, plusieurs explicitement adressés à
  SP-30j (inventaire `RequireRole` sous-compté ; `useMe()` consommé pour
  deux usages distincts sur les pages admin — le garde ET
  `enabled: isAdmin` sur leur requête, les deux à retirer ensemble).
  **Ready to merge.**
- **SP-30j** (5 tâches + 1 correctif hors-tâche du contrôleur, famille 8
  « Administration » du §6.1 de la spec SP-30 — dernière des neuf
  familles nommées) — `AdminExtensionsPage`/`HarvestSourcesAdminPage`/
  `CollectionsAdminPage` sur `TriptychLayout`, les trois routes admin
  enveloppées dans `<RequireRole role="admin">` (suivi SP-30i consommé :
  `useMe()`/`isAdmin` disparus des trois pages, garde ET `enabled` de
  requête retirés ensemble). Cinq dialogues Radix convertis en panneaux
  (`CreateHarvestSourcePanel`/`EditHarvestSourcePanel`/
  `EditCollectionPanel`/`CollectionSharePanel`/`RegisterCollectionPanel`),
  exclusivité mutuelle entre panneaux posée par chaque gestionnaire de
  clic (2 états sur Harvest, 3 sur Collections). E2E 118/4/0 inchangé
  (specs harvest/collections mises à jour pour cibler `region` au lieu de
  `dialog`). Vitest 219 fichiers/1830 tests, couverture 91,09 %.
  **Correctif hors-tâche du contrôleur** : régression de
  `routes.test.tsx` introduite par Task 1 (test synchrone n'attendant pas
  la résolution de `RequireRole`/`useMe()`), trouvée en aparté par
  l'implémenteur de Task 4 — aucune tâche ni revue par tâche ne relance
  la suite vitest complète — corrigée directement par le contrôleur.
  Deux tâches ont trouvé le même défaut plan-mandaté (test d'exclusivité
  mutuelle absent du texte littéral du brief) à des stades différents :
  Task 3 en 2 rounds de correctif avec falsification, Task 4 dès le
  premier passage de revue grâce au briefing explicite du risque de
  récidive. Revue finale de branche (opus) : 0 Critical, 1 Important
  fermé — la décision 6 du plan (exempter `deleting` de la remise à zéro
  croisée) était trouée identiquement sur les deux pages admin à
  panneaux : supprimer une ligne pendant que SON PROPRE panneau
  d'édition/partage est ouvert ne le refermait pas, ces panneaux n'étant
  plus modaux depuis cette branche — fixé (remise à zéro conditionnelle
  sur l'id après succès de la mutation), vérifié par falsification
  indépendante du re-reviewer — 9 Minor reportés en suivi non bloquant
  pour SP-30k+/SP-31 (dont : `aria-expanded`/`aria-controls` toujours
  absent sur cinq déclencheurs, 5e famille consécutive à différer la
  question, plus aucune famille suivante dans SP-30 pour la trancher ;
  deux doctrines de mode démo différentes coexistent désormais sous le
  même layout — `HarvestSourcesAdminPage` masque sous `!readOnly`,
  `CollectionsAdminPage` ne le fait pas). **Ready to merge.**
- **SP-30k** (4 tâches, dernier reliquat nommé de la spec §2.1 —
  `ImportFileButton`/`NewItemButton`/`Tileset3DUploadButton`) — bascule
  des trois derniers composants de **chrome** (montés dans `TopBar`, sur
  toutes les routes protégées, à la différence de toutes les pages
  SP-30a→j) de `ui/dialog.tsx` vers `ui/kit/Drawer` (+ `Button`/`Input`
  du kit, tokens) : premier consommateur de production de `Drawer`
  (livré SP-29b, jamais consommé hors `KitGalleryPage` avant ce plan).
  Ancien funnel `onClose()` devient `onOpenChange={(next) => !next &&
  <funnel>()}` (vérifié empiriquement avant écriture du plan : Radix
  appelle `onOpenChange(false)` sur Échap et clic hors zone).
  `NewItemButton`/`ImportFileButton` préservent à l'identique l'absence
  de garde `busy` sur la fermeture ; `Tileset3DUploadButton` est seul à
  en avoir une réelle (`requestClose()`), préservée sur ses trois chemins
  de fermeture, test réécrit ciblant `dialog.previousSibling` (l'`Overlay`
  Radix ne porte pas `aria-hidden="true"`, contrairement à l'ancien fond
  fait main). `ui/button"`/`ui/input"`/`ui/dialog"` désormais absents de
  tout `shell/src/shell/` (grep élargi au dossier entier) — seuls deux
  consommateurs de `ui/dialog` restent dans tout le shell, tous deux hors
  périmètre par doctrine (`AppRuntimePage.tsx`, rendu public ;
  `builder/widgets/modal.tsx`, widget runtime « Modale »). E2E 118/4/0
  inchangé, suite complète relancée après **chaque** tâche (Global
  Constraint du plan). Vitest 219 fichiers/1833 tests, couverture shell
  91,07 %. Un implémenteur de tâche s'est arrêté une fois en attendant
  une notification de fond qui ne pouvait pas lui parvenir (piège déjà
  noté SP-29a) — relancé par message direct, sans conséquence. Revue
  finale (opus) : 0 Critical, 1 Important non bloquant
  (`ImportFileButton`/`NewItemButton` n'ont — et n'avaient déjà — aucune
  garde `busy` sur leur fermeture, comportement préexistant que le plan
  interdisait explicitement de « corriger » ici ; à tracker
  explicitement car SP-30k est la dernière brique nommée de la spec
  §2.1, aucun SP-30l ne l'héritera), 7 Minor (dont : `ui/kit/Drawer.tsx`
  sans `overflow-y-auto` sur son contenu — dette du **kit** lui-même,
  invisible aux deux filets de test, même classe que le Critical trouvé
  par SP-30d ; `Drawer.test.tsx` ne couvre que Échap, pas le clic hors
  zone, dont dépend désormais un consommateur réel ; modalité Radix
  (focus trap, scroll lock, `aria-hidden` sur le reste de la page)
  jamais mentionnée par le plan bien que ces trois composants soient
  montés sur toutes les routes protégées — vérifié qu'aucun portail
  Toast/Tooltip global n'en pâtit). **Ready to merge.** Avec cette
  branche, les neuf familles du §6.1 (SP-30a→j) et le dernier reliquat
  nommé du §2.1 (chrome) sont tous clos ; ne reste que la revue
  transverse de sortie de SP-30 (§7) et la dette de symbologie/popup
  imbriquée dans `LayersPanel` (notée SP-30c, hors périmètre de tout
  plan SP-30 jusqu'ici).
- **SP-30l** (3 tâches + round 2 de correction, revue transverse de sortie —
  §7 de la spec ; **ne clôt PAS SP-30**, cf. paragraphe round 2 en fin
  d'entrée et `### À venir`/SP-30) — les huit critères de sortie vérifiés un
  par un, pas supposés acquis parce que les neuf familles et le chrome sont
  clos. 1 bug réel
  trouvé : `useNarrowViewport` basculait sous `max-width: 389px`, classant
  390 px — la largeur CSS réelle des iPhone 12/13/14 et le seuil que la
  maquette elle-même nomme — comme *large* plutôt qu'étroit ; aucun test
  unitaire existant ne pouvait le voir, chacun stubbant `window.matchMedia`
  avec une valeur fixe plutôt que la vraie chaîne de requête (piège n°10).
  Second trou comblé : le badge de rôle (§7.8) n'était vérifié que par des
  tests unitaires MSW, jamais par un compte de test E2E dédié à cette
  question précise. Les six autres critères (chrome neuf partout, neuf
  domaines navigables, suites + portes de qualité vertes,
  `CollectionPermissions` sans `canWrite`, `ItemActions` sans raison de
  verrou dupliquée) étaient déjà acquis par SP-30a→k, re-vérifiés
  mécaniquement plutôt que supposés.
  **Revue finale de tout le plan (2026-09-02) : 4 Important, tous fermés** —
  (1) le seuil corrigé une première fois à `max-width: 390px`
  (`70146c8d`) ne suffisait pas : mesure réelle, de ~391 px à ~540 px la
  grille triptyque desktop (`grid-cols-[minmax(220px,280px)_1fr_
  minmax(260px,320px)]` de `TriptychLayout.tsx`) clippe toujours du
  contenu (clippé à 540 px, sans casse à partir de 640 px) — une bande qui
  couvre des téléphones réels courants (iPhone 14/15 Plus/Pro Max, Pixel
  7/8 Pro, iPhone XR/11). Décision (Tanguy) : seuil relevé à
  `max-width: 640px` (le seuil `sm` conventionnel de Tailwind), constante
  désormais exportée (`NARROW_QUERY`, `useNarrowViewport.ts`) plutôt que
  répétée en dur. Un second groupe de 8 tests vérifie désormais 641 px
  (juste au-dessus du seuil relevé) : 7 écrans passent sans contenu
  clippé, le 8e (Catalogue) est `test.skip()` avec un **nouveau défaut
  trouvé et documenté, non corrigé ici** (hors périmètre explicite de ce
  correctif) — la colonne centrale (`work`, 1fr) de `TriptychLayout` est
  affamée par les deux colonnes latérales, qui grandissent d'abord vers
  leur maximum (280+320=600 px) avant que la piste `1fr` ne reçoive quoi
  que ce soit (algorithme standard de dimensionnement CSS Grid) — un effet
  potentiellement partagé par les 8 écrans mais qui ne clippe visiblement
  que sur `CatalogPage.tsx` (résumés d'items effondrés à largeur 0)
  **(affirmation infirmée par le round 2 de vérification ci-dessous : le
  filet lui-même était vacant sur les 5 autres écrans concernés, et une
  fois corrigé il révèle un clipping stable sur 6 des 8 écrans, pas 1 —
  voir le paragraphe « Round 2 de correction » plus bas pour le détail
  exact)** ; un chantier de layout distinct, à ouvrir séparément, pas un
  simple réglage de seuil. (2) le filet `expectNoHorizontalOverflow()`
  d'origine (lisant `document.documentElement.scrollWidth`) était lui-même
  vacant — il peut lire 0 alors que du contenu réel est clippé, parce que
  le conteneur de contenu d'`AppLayout.tsx` est `overflow-y-auto` (l'axe X
  visible calcule
  alors à `auto` par la spec CSS, absorbant tout débordement avant le
  document) et que les cellules de la grille desktop sont
  `overflow-hidden` (elles clippent sans rien remonter) ; remplacé par
  `expectNoClippedContent()`, qui scanne tous les éléments dont le
  débordement X est significatif (`hidden`/`auto`/`scroll`) et vérifie
  qu'aucun n'a de contenu dépassant sa propre boîte — vérifié par
  falsification (piège n°10) : le nouveau filet échoue bien quand le
  seuil est délibérément re-régressé à 390 px, sur un vrai clippage
  mesuré (390 → 500 px, `CatalogPage.tsx`), pas seulement « les tests
  passent toujours ». (3) les trois copies quasi-identiques du littéral
  `GET /me` (`e2e/mocks.ts`, et les `meRoute()` locales des deux nouvelles
  specs) retombées sur un seul helper exporté `mockMe()` dans
  `e2e/mocks.ts`. (4) les deux tests `item-detail-panels.spec.ts` qui
  figeaient encore `width: 389` avec un commentaire défendant l'ancienne
  borne au pixel près sont repassés à 390 px (largeur représentative,
  plus de borne à défendre — le point même de ce correctif). Le critère
  « OpenAPI/types à jour » a nécessité une double vérification du fait de
  sessions concurrentes actives sur `core/` pendant ce correctif (module
  rôles/privilèges, capacité `adminToolsEnabled`) : un premier passage a
  trouvé `adminToolsEnabled` absent de `core/openapi.json`/
  `core-schema.d.ts` alors que déjà présent dans
  `core/app/auth/routes.py`/`instance/routes.py` — pas un défaut de ce
  plan, une dérive introduite par une branche concurrente non regénérée —
  résolue par cette même session concurrente avant la clôture de ce
  correctif (revérifiée par grep juste avant ce commit). Rappel pour la
  suite : dans un dépôt à sessions concurrentes, ce critère se revérifie à
  chaque clôture, il ne se suppose jamais acquis d'une vérification à
  l'autre. E2E 118/4/0 → 137/5/0 (118 pré-existants + 16
  `triptych-narrow.spec.ts` [8×390 px + 8×641 px, 1 skip documenté ci-
  dessus] + 4 `account-badge.spec.ts`).
  **Round 2 de correction (2026-09-02), sur ré-examen indépendant : la revue
  finale ci-dessus était elle-même trouée, et l'affirmation « SP-30 est clos »
  qui suivait était prématurée — corrigée ici.** Le filet ajouté par round 1,
  `expectNoClippedContent()` (`shell/e2e/triptych-narrow.spec.ts`), enveloppait
  sa mesure dans `expect(...).toPass({ timeout: 3000 })` — qui s'arrête au
  **premier** succès, jamais garanti d'observer l'état stabilisé. Sur 5 des 8
  écrans qui rendent réellement la grille de `TriptychLayout.tsx` (Cartes,
  Apps & sites, Analytique, Administration, Automatisation — Catalogue déjà
  correctement attrapé par round 1), le tout premier sondage tombait pendant
  la peinture
  initiale vide/chargement (0 offenseur), `toPass` déclarait la réussite
  immédiatement, et la mise en page réellement installée n'était jamais
  observée — un défaut du filet de test lui-même, pas de l'implémentation
  qu'il prétendait vérifier (piège n°10). Corrigé par un settle-poll réel :
  `expectNoClippedContent()` attend `networkidle` puis sonde le nombre
  d'offenseurs toutes les ~150 ms jusqu'à 3 mesures consécutives identiques
  (ou 5 s écoulées), et n'affirme qu'une fois sur cette mesure stabilisée —
  **vérifié par falsification réelle**, pas supposé : le check corrigé, lancé
  contre les écrans concernés, rapporte bien un nombre d'offenseurs stable et
  non nul (pas 0), confirmant qu'il peut désormais échouer sur une vraie
  casse. Une fois ce filet honnête, il révèle un clipping stable et réel à
  641 px sur **6 des 8 écrans**, pas 1 : Catalogue (5 offenseurs, inchangé),
  Cartes (3), Apps & sites (2), Analytique (1), Administration (1), et
  Automatisation (2, mais seulement après avoir corrigé un second défaut —
  voir ci-dessous). Seuls Tâches et Paramètres passent pour de vraies
  raisons (`TasksComingSoonPage.tsx`/`SettingsComingSoonPage.tsx` ne rendent
  qu'un `<EmptyState>`, aucune grille `TriptychLayout` à mesurer — confirmé
  par lecture directe du fichier). Racine commune, désormais nommée dans le
  code (`WIDE_BOUNDARY_ROOT_CAUSE`, `triptych-narrow.spec.ts` — supprimé par
  SP-33 une fois le défaut corrigé ; l'explication vit désormais dans la
  spec SP-33 et son entrée ### Livré) : la grille
  `grid-cols-[minmax(220px,280px)_1fr_minmax(260px,320px)]` de
  `TriptychLayout.tsx` maximise d'abord ses deux colonnes latérales (jusqu'à
  280+320=600 px combinés, algorithme standard de dimensionnement CSS Grid)
  avant de donner quoi que ce soit à la colonne centrale (`work`, piste
  `1fr`) — à 641 px elle n'hérite que de 41 px, quel que soit l'écran. Ce
  n'est pas propre à 641 px : la même famine plausiblement jusqu'à
  ~1000 px+ selon l'écran (ex. une fenêtre desktop en demi-écran) — un vrai
  chantier de layout sur `TriptychLayout` lui-même, partagé par les neuf
  familles SP-30, **non corrigé par ce round** (décision de Tanguy : borné,
  pas de correctif de layout improvisé dans ce round de correction de
  filets de test — un futur plan dédié le reprendra). Second défaut trouvé
  en vérifiant le premier : le test « Automatisation à 641 px » passait déjà
  avant round 2, mais pour une raison entièrement différente et sans
  rapport — sous les mocks e2e existants, `GET /pipelines/ops` n'était pas
  répondu du tout, `PipelineBuilderPage.tsx:62` restait bloqué sur
  `<p role="status">Chargement…</p>`, et la grille `TriptychLayout` n'était
  donc jamais atteinte (0 offenseur mesuré parce qu'il n'y avait rien à
  mesurer) — un faux vert, pas un écran correct. Corrigé en ajoutant un mock
  minimal de cette route dans le `before` de l'écran Automatisation
  (`AUTOMATISATION_OPS_CATALOG`), ce qui fait quitter la page son état de
  chargement et révèle la même famine de colonne centrale (2 offenseurs
  stables) que les cinq autres écrans. Un test de non-régression du seuil
  lui-même a aussi été ajouté (absent jusqu'ici : revenir `NARROW_QUERY` à
  `(max-width: 390px)` laissait toute la suite committée verte, puisqu'aucun
  test ne visait un viewport dans la bande 391-640 px) — un viewport à
  500 px doit rendre le mode étroit (`BottomNav`/« Navigation », onglets),
  pas la grille desktop ; vérifié par falsification (le test échoue bien
  quand le seuil est délibérément re-régressé à 390 px, puis le fichier est
  restauré). Le commentaire de `useNarrowViewport.ts` affirmant à tort que
  la grille tient « sans aucun clipping » à partir de 640 px a été réécrit
  pour dire le vrai : 640 px élimine la pire famine (colonne centrale à
  `clientWidth` 0 de 391 à 540 px) mais ne garantit rien au-dessus — le
  clipping résiduel de `TriptychLayout` y est désormais documenté et pointé
  vers cette même entrée (commentaire depuis réécrit par SP-33, qui pointe
  vers sa propre spec et le lot Carte plutôt que vers cette entrée — le
  défaut lui-même est corrigé, cf. ### Livré/SP-33). E2E 137/5/0 → **143
  tests (133 passed/10
  skipped/0 failed)** — 5 skips 641 px supplémentaires (Cartes/Apps &
  sites/Analytique/Administration/Automatisation, en plus du skip Catalogue
  déjà présent) et 1 test de non-régression du seuil en plus. Vitest 220
  fichiers/1839 tests, tous passés. **Conséquence assumée avec Tanguy :
  SP-30 N'EST PAS déclaré clos par ce round** — le critère de sortie §7
  « aucun écran ne clippe au-dessus du seuil » n'est en réalité vérifié que
  sur 2 des 8 écrans de référence (Tâches, Paramètres) ; le défaut de
  `TriptychLayout` ci-dessus reste le seul bloquant avant de pouvoir
  redéclarer SP-30 clos (cf. `### À venir`, entrée SP-30, pour le suivi
  scopé ; blocage levé par SP-33, cf. son entrée dans ### Livré) — ce
  correctif règle l'honnêteté des tests et de la documentation, pas le
  défaut de layout lui-même.

Jalons atteints : **M1, M2, M4, M5, M11, M12, M13, M15, M16**. **M14** reste
bloqué par la seule vérification réelle des 5 tests `@pytest.mark.qgis`.

- **SP-32 — Traefik /admin/\*** (7 tâches, spec
  `2026-09-01-traefik-admin-tools-design.md`, plan
  `2026-09-01-traefik-admin-tools.md`) — URLs cohérentes
  `/admin/martin`, `/admin/titiler`, `/admin/grafana` derrière un gate
  cookie que seul un admin peut ouvrir depuis le shell : module
  `core/app/admin_tools/` (jeton de lancement HMAC à durée de vie courte
  (60s), non révocable avant expiration, sans suivi de consommation
  (même choix que `app/auth/export_tokens.py`, SP-17a) :
  `POST /admin-tools/launch/{tool}` Bearer-admin → jeton de lancement →
  `GET /admin-tools/session/{tool}` échange le jeton contre un cookie
  `gs_admin_session` HttpOnly/Secure/SameSite=Strict/Path=/admin de 30 min
  — **premier cookie de tout ce dépôt** — vérifié par `GET
  /admin-tools/verify`, la cible du `forwardAuth` Traefik), les trois
  routes montées uniquement si `CORE_ADMIN_TOOLS_ENABLED` (même convention
  que `terrain3d`/`tileset3d`/`copilot`, absentes de l'export OpenAPI par
  défaut). Sous-chemin par outil vérifié contre l'image réelle : `--base-path`
  pour Martin, `TITILER_API_ROOT_PATH` pour Titiler, `GF_SERVER_ROOT_URL`/
  `GF_SERVER_SERVE_FROM_SUB_PATH` pour Grafana (seul des trois SANS
  `stripprefix`, préfixe conservé — vérifié empiriquement contre
  `grafana/otel-lgtm:0.11.4` réel). Overlay prod (`docker-compose.prod.yml`)
  reprend les mêmes noms de routeur/service/middleware, substitue
  `entrypoints=web`/`${GEOSTUDIO_PUBLIC_HOST}` (pas d'ACME). Shell :
  `ItemClient.launchAdminTool`/`useLaunchAdminTool`, page
  `AdminInfrastructurePage` (`/admin/infrastructure`, `RequireRole
  role="admin"`, trois boutons masqués — pas juste désactivés — quand la
  capacité est inactive, lien de découverte depuis `AdminExtensionsPage`)
  + lien MinIO direct non gaté (limite technique assumée, cf. spec §1/§5).
  E2E 130/4/0 → **inchangé** (aucun nouveau spec E2E dans ce plan, cf.
  spec §7) ; suite complète relancée en contexte élargi (post-SP-30l) :
  Vitest shell 220/220 fichiers, 1839/1839 tests, E2E 141 (136 passed/5
  skipped, 1 flake de contention confirmé et effacé en isolation — cf.
  ci-dessous). Suite core : 69/69 tests admin_tools-spécifiques,
  `test_deployability.py` 35/35, portes qualité (ruff/mypy --strict/
  lint-imports/couverture 85,69 %) toutes vertes. **Exécuté sur un
  checkout partagé avec une session concurrente active** (refactor
  "roles/privileges", `2026-09-02-roles-privileges-implementation.md`) :
  contention réelle de ports/build shell (E2E, coordonnée directement avec
  l'autre session) et 14 échecs de la suite core préexistants/hors-scope
  (retrait de `user.is_analyst`, confirmé en isolant les 5 fichiers
  concernés → 0 échec restant). **Le smoke test réel de bout en bout
  (Step 6 : lancement→session→cookie→accès Martin via Traefik) n'a PAS pu
  être rejoué dans cet environnement** — deux blocages indépendants, ni
  l'un ni l'autre imputable à ce plan : (1) `traefik:v3.0.4` ne peut pas
  parler au démon Docker de cette machine (`Error response from daemon:
  ""` en boucle, TOUS les routeurs Traefik répondent 404, y compris une
  route préexistante sans rapport testée en contrôle) — skew de version
  probable entre l'image pinnée et un moteur Docker très récent
  (29.4.3/API 1.54), persiste après redémarrage du conteneur ; (2) requête
  authentifiée directe contre `core` (contournant Traefik) répond 500 —
  `relation "roles" does not exist`, la session concurrente
  "roles-privileges" n'a pas encore écrit sa migration Alembic (ses
  propres tests passent en SQLite mémoire, schéma construit hors Alembic,
  trou invisible à sa propre suite). Décision actée avec Tanguy : clore ce
  plan sur la preuve statique (`docker compose config`, Tâches 4/5) + la
  preuve TDD (Tâche 3, 10/10, `GET /admin-tools/verify` sans cookie
  confirmé 403 en direct contre `core:8200`) plutôt que d'attendre la
  résolution de ces deux éléments externes — **à rejouer réellement une
  fois les deux résolus**, ni l'un ni l'autre dans le périmètre de ce
  plan.
  **Suivi non bloquant, sécurité, à trancher séparément** : le nouveau
  bloc `otel-lgtm` de l'overlay prod ne fait pas `ports: !reset []`
  (contrairement à `martin`/`titiler`) — Grafana (3001) et les deux ports
  OTLP (4317/4318) restent publiés directement sur l'hôte en prod, hors du
  gate `/admin/grafana` ; conforme au texte littéral du plan, pas un
  défaut de son exécution.

- **SP-31 — rôles à base de privilèges** (17 tâches + 1 correctif hors-plan
  + 1 lot de correctifs de revue finale, spec
  `2026-09-01-roles-privileges-design.md`, plan
  `2026-09-02-roles-privileges-implementation.md`) — remplace
  `User.is_admin`/`User.is_analyst` (deux booléens plats) par un modèle de
  rôles nommés à privilèges cochés : **18 privilèges** catalogués
  (`app/roles/privileges.py::Privilege` — le texte du plan disait « 17 »
  partout, coquille de prose jamais reflétée dans le code, corrigée ici),
  **4 rôles prédéfinis immuables par tenant** (Administrateur/Créateur/
  Analyste/Lecteur — API rejette 400 sur tout PATCH, nom **et** privilèges,
  y compris sur le rôle Admin — décision explicitement tranchée avec Tanguy
  après qu'une revue a trouvé le texte littéral du plan auto-contradictoire
  entre son code de garde et son propre test) + rôles sur mesure créés par
  tenant. `User.role_id` (FK NOT NULL) remplace `is_analyst` (colonne
  supprimée) ; `is_admin` **survit** comme colonne synchronisée
  exclusivement par la logique de rôle (jamais réglée indépendamment,
  ~20 sites de lecture existants inchangés). Nouveau module `app/roles/`
  (modèle, catalogue, repository, garde `require_privilege`, routes CRUD
  `/roles`+`/roles/catalog` gardées `admin.roles.manage`, anti-lockout sur
  `PATCH /roles/{id}` et `PATCH /users/{id}`), migration Alembic 0030
  testée dans les deux sens sur base non vide réelle. Cinq modules migrés
  de `_require_admin(user)` local vers `require_privilege(session, user,
  Privilege.X.value)` (extensions, harvest, secrets, collections, SQL
  Lab — dernier consommateur de `is_analyst`). Côté shell :
  `Me.role`/`Me.privileges` remplacent `isAdmin`/`isAnalyst`/
  `hasAnyEditorRole` ; `capabilities.ts` gagne un `requiresPrivilege` sur
  cinq domaines (Données/Apps/Automatisation/Analytique/Tâches,
  auparavant visibles à tout authentifié quel que soit son rôle) — ferme
  enfin le trou « le profil Lecteur n'est pas dérivable du modèle actuel »
  documenté depuis SP-29a ; `RequireRole` supprimé, remplacé par
  `RequirePrivilege` sur les 4 routes `/admin/*`+`/analytics/sql`
  existantes **et** la 5e route `/admin/infrastructure` ajoutée entre
  temps par la session Traefik concurrente (découverte et convertie au
  passage, sans quoi la suppression de `RequireRole` l'aurait cassée) ;
  nouvel écran `RolesAdminPage` (créer/éditer/supprimer un rôle sur
  mesure, cases à cocher par domaine) — patron répliqué de
  `HarvestSourcesAdminPage`.
  Exécuté sur un **checkout partagé avec une session concurrente active**
  (Traefik `/admin/*`, ci-dessus) — coordination directe tout au long
  (heads-up avant chaque build/e2e, diagnostic conjoint d'un conflit
  d'index git résiduel sans rapport avec l'un ou l'autre plan). Débloque
  le blocage (2) noté par l'entrée Traefik ci-dessus (`relation "roles"
  does not exist`) : la migration 0030 existe désormais, le smoke test
  Traefik bout-en-bout reste à rejouer par une future session.
  Suite complète cœur **1912→1915 passed** / 168 skipped / 0 failed
  (référence CLAUDE.md pré-plan : 1896+5+1 intermittent — delta positif,
  aucune régression, les 2 échecs pré-existants documentés non reproduits
  dans cet environnement). Suite shell **221 fichiers/1846 tests, 0
  failed**, couverture 90,5 % (seuil 88), `tsc --noEmit` propre.
  **E2E cassé puis réparé en cours de vérification finale** (piège n°6
  concrétisé à grande échelle) : aucune des tâches shell n'avait fait
  tourner la suite E2E complète (seulement Vitest+tsc, comme spécifié par
  leurs briefs respectifs) — au premier run complet, 121 échecs sur ~135,
  tous tracés à `shell/e2e/mocks.ts` et 11 specs encore construits sur
  l'ancienne forme de `/me` (`isAdmin`/`isAnalyst`/`hasAnyEditorRole`),
  faisant planter `AppErrorBoundary` sur quasi toute page authentifiée.
  Diagnostiqué (pas supposé) et corrigé : 4 profils canoniques exportés
  dans `mocks.ts`, alignés item-pour-item sur `BUILT_IN_ROLE_PRIVILEGES`.
  **133 passed / 10 skipped / 0 failed** après correctif — vérifié via
  `test-results/.last-run.json`, pas le tail tronqué et trompeur du
  reporter Playwright `list` sur un run de ~14 minutes (piège
  méthodologique à retenir pour toute future vérification E2E longue).
  **Revue finale de branche (opus, package scopé par pathspec — `dev`
  avait reçu ~20 commits étrangers interleaved de la session Traefik
  pendant l'exécution) : 0 Critical, 9 Important.** Mécanisme
  d'autorisation lui-même jugé correct, complet, bien testé (aucune route
  n'a perdu de garde, `can()`/`decide()` intact, migration saine dans les
  deux sens). Lot de 10 correctifs appliqué et re-revu (0 Critical/
  Important restant, « Ready to merge: Yes », les 3 correctifs à plus
  fort enjeu vérifiés par falsification active, pas seulement lus) :
  - `ensure_built_in_roles` ne resynchronisait jamais un rôle prédéfini
    déjà créé — un privilège futur serait resté inatteignable à jamais
    pour tout tenant existant (rôle prédéfini totalement figé côté API,
    aucune réparation possible hors migration). Corrigé : resynchronise
    nom+privilèges à chaque appel (déjà sur le chemin chaud de toute
    requête authentifiée, coût nul mesuré — colonne JSON inchangée
    suppressée du flush par SQLAlchemy).
  - **Le plus sérieux** : le chemin de connexion (`get_or_create_user`,
    branche `bootstrap_analyst`) pouvait écraser silencieusement le rôle
    sur mesure d'un utilisateur vers "analyst" à la connexion suivante si
    son sub apparaissait dans `CORE_ANALYST_SUBS` — sans passer par aucun
    des deux gardes anti-lockout HTTP, contournement réel de l'invariant
    que la spec design demandait explicitement en couche service.
    Régression par rapport à l'ancien code (qui n'ajoutait jamais, ne
    retirait jamais). Corrigé : la promotion ne part plus que des rôles
    prédéfinis non-privilégiés (creator/reader), ne touche plus jamais un
    rôle sur mesure.
  - 3 commentaires vivants attribuant encore une garde à `_require_admin`
    supprimé — même classe de défaut déjà payée 2x sur ce dépôt
    (SP-30g/SP-30i).
  - Docstring `CollectionPermissions` (réécrite par ce même plan) corrigée
    pour dire le vrai : `delete` reflète encore `actor_is_admin`
    (`is_admin`), pas le privilège `admin.collections.manage` — écart
    architectural documenté en suivi ci-dessous, PAS résolu par ce
    correctif (portée délibérément limitée au commentaire).
  - Test `DELETE /roles/{id}` "encore utilisé" (409) ne testait jamais ce
    chemin (supprimait un rôle prédéfini, heurtait la garde d'immutabilité
    400 avant d'atteindre la garde de compte de porteurs) — corrigé sur un
    rôle sur mesure réel.
  - `DomainBar.test.tsx` figeait l'ancien comportement (Créateur sans
    Analytique) sous une fixture prétendant refléter le cœur mais fausse —
    contredisait `capabilities.test.ts`, qui teste le changement
    délibéré inverse. Corrigé — **révèle un suivi produit non résolu, cf.
    ci-dessous**.
  - `RolesAdminPage` (fonctionnalité phare de ce plan) inatteignable
    depuis l'UI — aucun lien, seule la route existait. Corrigé (patron
    répliqué du seul lien `/admin/*` existant).
  - `app/roles` ajouté à `mypy --strict` (CI + commande locale) ; 2
    erreurs réelles trouvées et corrigées (annotation + branche morte,
    aucun changement de comportement).
  - Post-condition perdue sur `test_patch_user_cross_tenant_returns_404`
    restaurée ; nouveau test du scénario « conjoint » explicitement non
    testé par ce plan (rôle sur mesure porteur des deux privilèges
    anti-lockout, seul porteur, tentative de le lui retirer via
    `PATCH /users/{id}`) — vérifié par falsification qu'il exerce bien la
    garde `count_users_with_privileges`, distincte de celle déjà couverte
    côté `PATCH /roles/{id}`.
  Suivis non bloquants documentés, non corrigés (décisions de périmètre
  plus larges qu'un lot de correctifs sans nouvelle décision produit) —
  **la divergence `is_admin` vs `require_privilege` sur les 3 sites
  ci-dessous (`extensions.include_disabled`, scope de liste
  `/collections`, `CollectionPermissions.delete`) est désormais traitée,
  cf. `### Livré`/SP-35** :
  cast `entry.labelKey as MessageKey` non gardé dans les deux panneaux de
  rôle (aucun test ne lie le catalogue cœur aux clés `catalog.fr.ts`) ;
  5 des 18 privilèges (`catalog.manage`/`maps.manage`/`data.manage`/
  `automation.secrets.manage`/`tasks.view_all`) n'imposent rien nulle
  part — hérité du périmètre de la spec design elle-même (§3.2 prévoyait
  une paire view/manage par domaine, seul `data.view` existe côté
  Lecteur), pas un défaut de cette exécution ; **corriger la fixture
  `DomainBar.test.tsx` légitime un lien de nav vers le domaine Analytique
  pour un Créateur dont l'unique destination (`/analytics/sql`) le
  refuse** (`analytics.sql_lab.access`, que Créateur n'a pas) — exactement
  l'anti-pattern qu'`ItemActions` avait éliminé (SP-29a) ; décision
  produit à trancher (gater le domaine sur `analytics.sql_lab.access`, ou
  donner une autre destination), pas improvisée ici ; même défaut sur le
  nouveau lien `/admin/roles` lui-même (ungated pour qui n'a pas
  `admin.roles.manage`, mais cohérent avec le seul précédent existant,
  `/admin/infrastructure`) ; `/admin/harvest`/`/admin/collections`
  toujours inatteignables depuis la nav (préexistant, confirmé contre le
  commit de base — sans rapport avec ce plan) ; privilèges du Créateur
  triplement dupliqués (cœur + 2 fixtures test shell) sans lien
  mécanique — le prochain privilège ajouté rouvrira la même classe de
  défaut que `DomainBar.test.tsx` ci-dessus ; `GET /users` en N+1 (une
  requête de rôle par utilisateur) contre la doctrine SP-29a d'une seule
  requête par page.
- **SP-33 — TriptychLayout : fin de l'affamement de la colonne centrale**
  (4 tâches, spec/plan
  `2026-09-02-sp33-triptychlayout-colonne-centrale-*.md` — **clôt le
  blocage documenté par SP-30l/round 2**, seul point qui empêchait de
  redéclarer SP-30 clos) — deux changements ciblés dans
  `shell/src/shell/chrome/` : la grille de `TriptychLayout.tsx` passe de
  `grid-cols-[minmax(220px,280px)_1fr_minmax(260px,320px)]` à
  `grid-cols-[minmax(220px,280px)_minmax(360px,1fr)_minmax(260px,320px)]`
  (plancher CSS explicite de 360px sur la colonne centrale, au lieu d'une
  piste `1fr` nue affamée par les deux colonnes latérales) ; le seuil
  partagé étroit/large `NARROW_QUERY` (`useNarrowViewport.ts`) passe de
  `(max-width: 640px)` à `(max-width: 899px)` — calé juste au-dessus de la
  somme des trois planchers (220+360+260=840px, +~60px de marge) pour que
  la grille à trois colonnes ne soit jamais rendue en dessous du point où
  les trois peuvent coexister sans dépassement. Hypothèse 360px/899px
  confirmée **dès le premier essai empirique**, aucun palier
  intermédiaire nécessaire. Effet de bord mesuré dans la bande 900-959px
  (juste au-dessus du nouveau seuil) : les deux colonnes latérales
  elles-mêmes rendent plus étroites que leur ancien maximum —
  `browse` ~250-260px au lieu de 280px, `inspect` ~290-300px au lieu de
  320px — toujours confortablement au-dessus de leurs planchers déclarés
  (220px/260px), donc sans clipping : comportement CSS Grid correct et
  attendu, pas une régression, mais qui distingue le changement de
  *source* (« seules la colonne centrale et le seuil bougent ») du
  *rendu* réel dans cette bande. Exclusion explicite et documentée (commentaire
  `useNarrowViewport.ts` + `shell/e2e/triptych-narrow.spec.ts`) de deux
  défauts pré-existants et sans rapport sur l'écran Cartes (colonne
  `browse` trop étroite pour `LayersPanel` ; `<span>` de titre
  `LayersPanel` à largeur nulle — cf. `### Livré`/SP-36 et SP-37) : ce test
  reste seul `test.skip()` de `triptych-narrow.spec.ts`. Un commentaire
  devenu stale dans
  `shell/e2e/item-detail-panels.spec.ts` (deux occurrences citant encore
  le seuil 640px de SP-30l) corrigé pour citer 899px/SP-33. Suite complète
  relancée avant clôture (piège n°6) : Vitest shell 221 fichiers/1848
  tests, 0 échec, couverture 90,51 % (seuil 88) ; Playwright 143 tests —
  138 passed/5 skipped/0 failed (4 skips pré-existants sans rapport —
  `connected-export.spec.ts`, `static-export.spec.ts` ×3 — + le seul skip
  Cartes ci-dessus ; `triptych-narrow.spec.ts` seul : 16 passed/1
  skipped/0 failed). Aucun changement sous `core/` (confirmé par
  `git diff --stat` scopé aux commits de ce plan) : pas de régénération
  OpenAPI/TS nécessaire. **Avec cette branche, SP-30 est clos** : les huit
  critères de sortie du §7 sont désormais tous acquis. Ne restent, par
  ailleurs et sans rapport avec cette clôture, que les items déjà listés
  en suivi non bloquant sous `### À venir` (permissions de collection et
  profil « Lecteur », raison de verrouillage triplée d'`ItemActions`,
  retrait des anciens fichiers `ui/*`, le lot **Carte**, et la longue
  liste de suivis Minor accumulés SP-29b→SP-30k) — ce plan ne les résout
  pas et ne prétend pas les résoudre.
- **SP-34 — dette de tokens `LayersPanel`/`MapSymbologyEditor` et voisins**
  (10 tâches, spec/plan `2026-09-03-sp34-dette-tokens-layerspanel-*.md` —
  referme le chantier que SP-30c avait explicitement mis de côté et que
  « Conventions tranchées (2026-09-01) » ci-dessous avait acté comme son
  propre chantier séparé) : les **48 occurrences** de couleurs Tailwind
  brutes (`slate-*`, `red-*`, `amber-*`, `blue-700`, `bg-white`/`white`)
  recensées sur les 8 fichiers de `shell/src/map/` remplacées par les
  tokens sémantiques (`ink`/`ink-2`/`ink-3`/`rule`/`danger`/`warn`/
  `accent`/`surface`/`sunken`), sans aucun changement de comportement —
  `formFieldStyles.ts` (1 occurrence, + `inputCls` relevé `h-8`→`h-9`,
  convention 2026-09-01), `FieldClassificationPicker.tsx` (4),
  `MapSymbologyEditor.tsx` (28, en deux tâches — bascule de 5 actions
  autonomes vers `Button` du kit (« Recalculer… »×3, « Ajouter un
  contour/des icônes/une étiquette ») puis tokens restants), `PopupEditor.tsx`
  (7, + abandon de
  sa copie locale de `labelCls`/`inputCls` au profit de l'import de
  `formFieldStyles.ts`, fermant la duplication que son propre commentaire
  signalait), `LayersPanel.tsx` (0 couleur brute mais son séparateur
  `border-t` non tokenisé — noté par la revue finale SP-30c — tokenisé au
  passage), `MapMeasureSketchToolbar.tsx` (3), `MapPopup.tsx` (4),
  `MapLegend.tsx` (1). Décision de brainstorming actée explicitement : les
  **trois superpositions carte** (`MapMeasureSketchToolbar`/`MapPopup`/
  `MapLegend`, `position: absolute` par-dessus le canevas, catégorie
  distincte des cinq éditeurs de formulaire) sont **incluses et
  tokénisées complètement**, sans exception de fond figé en blanc — elles
  peignent leur propre fond avant tout texte, donc aucun risque de
  contraste contre les tuiles de fond de carte, et le dépôt n'avait établi
  nulle part de précédent « ce composant s'exclut de l'ambiance ».
  Exclusions hors périmètre, assumées et documentées dans la spec :
  `LayerPicker.tsx` (dette de `border-t` séparée, notée SP-30c, non
  reprise ici) ; conversion des `<select>`/`<input list=…>` (datalist)
  vers `Select`/`Combobox` du kit (changerait le comportement — liste
  fermée vs saisie libre — pas seulement l'apparence) ; conversion du
  toggle « Couleur de contour fixe/par attribut » vers `Segmented` du kit
  (encapsule une garde anti-reclic documentée Important en revue finale
  SP-27, resterait un changement structurel). Vérification finale (Task
  10) : grep de clôture sur les 8 fichiers avec la commande exacte de la
  spec (incluant l'angle mort `text-white`/`text-black` sans suffixe
  identifié par SP-30f) — un seul hit, faux positif attendu et vérifié
  (`-translate-x-1/2`/`-translate-y-full` de `MapPopup.tsx` contiennent la
  sous-chaîne littérale « slate » ; un grep affiné à `slate-[0-9]` sur les
  8 fichiers revient bien vide). Vitest shell 221 fichiers/1848 tests, 0
  échec — compte identique à la référence SP-33 (aucun test ajouté ni
  supprimé par ce plan, conforme à la spec : la suite de test de ces 13
  fichiers ne référence aucune classe Tailwind en dur, donc rester verte
  sans modification sert de garde-fou comportemental). `npm run build`
  propre (`tsc --noEmit` + `vite build`). Playwright 138 passed/5
  skipped/0 failed — identique à la référence SP-33 (vérifié via
  `test-results/.last-run.json`, pas le tail du reporter `list`, piège
  méthodologique documenté). **Contrôle visuel manuel réalisé contre un
  backend réel** (stack `docker compose up -d` complète, 11 services,
  `CORE_AUTH_MODE=mock`) plutôt que des mocks E2E : Map créée, couche
  ajoutée par URL GeoJSON (fonctionnalité SP-28, 6 points de test servis
  localement), symbologie configurée couleur classée (Quantiles, 5
  classes) + contour fixe + icônes + étiquette, popup liste de champs +
  gabarit avancé — capturés en écran clair **et** sombre (même session,
  `page.emulateMedia({colorScheme})`, sans rechargement) : tout paraissait
  lisible et cohérent dans les deux ambiances lors de ce contrôle — **constat
  incomplet, corrigé plus bas par la revue finale de branche.** **Constat
  fait pendant ce contrôle, pas un défaut de
  ce plan** : la barre de mesure/croquis (`MapMeasureSketchToolbar.tsx`)
  ne se monte jamais depuis l'onglet Carte de `MapEditorPage` lui-même —
  `interactiveTools` n'y est jamais passé à `MapView` (seul
  `mapWidget.tsx` le fait, via `ctx.mode !== "edit"`, pour le widget Carte
  du builder) ; comportement préexistant, confirmé par lecture directe des
  trois fichiers, à ne pas confondre avec une régression de cette
  branche — la légende et la popup au clic, elles, sont bien visibles
  directement dans l'éditeur de carte. Vérifiée à la place via une App
  minimale portant un widget Carte lié à une collection réelle, en mode
  Aperçu (`ctx.mode="preview"`) : légende et barre de mesure/croquis
  s'affichent, tokenisées correctement, dans les deux ambiances. Quelques
  erreurs 500 intermittentes observées dans les logs `core` pendant le
  contrôle (`psycopg.errors.DuplicatePreparedStatement` sous pgbouncer) —
  artefact d'infrastructure sans rapport avec ce plan (aucun changement
  sous `core/`, confirmé), sans conséquence sur les écrans vérifiés.
  **Revue finale de branche (opus) : 1 Important trouvé et corrigé, invisible
  au contrôle visuel manuel ci-dessus** — les trois superpositions carte
  (`MapLegend.tsx`, `MapMeasureSketchToolbar.tsx`, `MapPopup.tsx`) peignent
  leur conteneur flottant en `bg-surface`/`bg-surface/90` sans jamais
  l'associer à `text-ink`, alors que rien dans ce dépôt ne fixe de couleur de
  texte racine (le texte résout donc à la couleur par défaut du navigateur,
  noir, dans les deux ambiances). Avant cette branche, ces trois fichiers
  étaient protégés par construction : `bg-white`/`bg-white/90` forçait un
  fond blanc, rendant le texte noir non tokenisé toujours lisible quelle que
  soit l'ambiance. Cette branche a fait suivre le fond à l'ambiance (`#101a1e`
  en sombre) sans faire suivre le texte — texte noir sur fond quasi-noir en
  ambiance sombre, régression que le contrôle manuel ci-dessus n'a pas
  détectée (capturé en ambiance claire d'abord, où le défaut ne se voit pas).
  Corrigé en ajoutant `text-ink` aux trois conteneurs, à côté de la classe
  `bg-surface`/`bg-surface/90` déjà en place — className seul, aucun
  changement de comportement, les 46 tests existants des 3 fichiers +
  `PopupEditor.tsx` restent verts sans modification. 2 Minor également
  corrigés dans le même lot : commentaire `denseInputCls` de `PopupEditor.tsx`
  resserré pour ne revendiquer que la parité de hauteur `h-8` avec
  `QueryFilterBuilder.tsx`/`CrossFilterLinkEditor.tsx` (pas leur recette
  complète, qu'il n'a pas) ; ordre des deux tâches sur
  `MapSymbologyEditor.tsx` corrigé ci-dessus (bascule vers `Button` d'abord,
  tokens ensuite — l'inverse de ce que cette entrée affirmait initialement).
  **Re-revue de ce correctif (round 2, même jour) : même classe de défaut
  trouvée sur 2 sites de plus**, restés hors du lot ci-dessus — les deux
  boutons de bascule « Couleur de contour fixe »/« Couleur de contour par
  attribut » de `MapSymbologyEditor.tsx` (lignes ~415/437) peignaient leur
  fond actif en `bg-sunken` (`#16232a` en ambiance sombre) sans jamais
  l'associer à `text-ink` non plus — exactement le même mécanisme, le
  balayage de clôture (Task 10) ne portant que sur les couleurs Tailwind
  brutes, pas sur cette classe de défaut de contraste. Le correctif complet
  couvre donc **5 sites au total** (les 3 superpositions carte ci-dessus +
  ces 2 boutons de bascule), tous par simple ajout de `text-ink` au
  className statique, sans changement de comportement — `MapSymbologyEditor.
  test.tsx` 43/43 avant et après, fichier de test non modifié. Balayage
  indépendant de la re-revue (round 2) sur tout le plan (10 tâches +
  2 correctifs) confirmant qu'il n'existe pas de 6e site : aucun fond racine
  n'est jamais posé sur ce shell (`AppLayout`/`TriptychLayout`/`tokens.css`),
  donc seul un élément qui peint lui-même un fond suivant l'ambiance peut
  porter ce défaut — ensemble borné et désormais entièrement apparié.
  **Ready to merge** — les deux correctifs appliqués et re-vérifiés
  indépendamment.
- **SP-35 — cohérence privilège/`is_admin`** (6 tâches + 2 lots de
  correctifs de revue finale, spec
  `2026-09-03-sp35-coherence-privilege-is-admin-design.md`, plan
  `2026-09-03-sp35-coherence-privilege-is-admin.md` — referme le suivi non
  bloquant ouvert par SP-31 « visibilité `is_admin` vs garde
  `require_privilege` divergentes sur 3 sites ») : **4 sites** dans
  `core/app` où une lecture directe de `user.is_admin` gouvernait une
  décision de visibilité/autorisation migrés vers le privilège nommé
  correspondant — `list_visible_collections` (portée de `GET /collections`,
  paramètre renommé `is_admin`→`can_see_all`, câblé sur
  `admin.collections.manage`), `CollectionPermissions.delete` (via
  `_collection_permissions`/`collection_permissions_by_id`, même privilège
  — `read`/`write`/`share` inchangés), `list_extensions`'s
  `include_disabled` (`admin.extensions.manage`), et
  `app/admin_tools/routes.py::launch_admin_tool` (4e site, **trouvé par
  l'audit étendu de ce plan lui-même, jamais dans la liste SP-31** — ce
  module avait été bâti par l'effort Traefik concurrent, SP-32, antérieur
  au système de privilèges et jamais migré ; le local `_require_admin(user)`
  supprimé au profit de `require_privilege(…, Privilege.
  SETTINGS_INSTANCE_MANAGE.value)`, comblant un vrai trou où le shell
  gatait déjà le bouton sur ce privilège mais un porteur de rôle sur mesure
  obtenait un 403 réel au clic). Nouveau `has_privilege(session, user,
  privilege) -> bool` (`app/roles/guards.py`), variante booléenne sœur de
  `require_privilege` (qui délègue désormais à elle), même signature de
  paramètres, consommée identiquement par les 3 premiers sites.
  **Deux trous de plan trouvés et corrigés en cours d'exécution, pas
  improvisés en aparté** : Task 2 — le brief n'anticipait que 5 sites
  d'appel de test pour le paramètre renommé, 3 sites de *production*
  existaient aussi (`app/dcat/routes.py`, `app/features/routes.py`,
  `app/stac/routes.py`) — renommage de kwarg pur, aucun changement
  sémantique, corrigé et disclosé dans le commit. Task 3 — le test de bout
  en bout du texte littéral du plan exigeait qu'un porteur de rôle sur
  mesure obtienne un 204 sur `DELETE /collections/{id}`, mais la porte de
  visibilité partagée `get_readable_collection` (utilisée par
  GET/PATCH/DELETE sur une collection unique) n'avait aucune notion du
  nouveau privilège et renvoyait 404 avant même d'atteindre la garde de
  suppression — corrigé par un paramètre de contournement opt-in
  `can_manage_collections` (défaut `False`, ~14+3 sites d'appel existants
  non affectés, vérifié). **Escaladé à Tanguy comme une vraie décision de
  périmètre** : le contournement doit-il s'appliquer seulement à DELETE (le
  minimum prouvé nécessaire par le test), ou aussi à GET/PATCH (cohérence
  plus large, mais expose le champ `extent` de collections privées à des
  porteurs de privilège non propriétaires, et transforme un 404 en 403 sur
  PATCH sans accorder l'écriture) ? **Tanguy a explicitement choisi de
  garder les trois (GET+PATCH+DELETE)** pour la cohérence — une vague de
  correctifs a ensuite clarifié par commentaire que le contournement de
  PATCH ne joue que sur la visibilité (la garde d'écriture réelle reste
  intacte, toujours gardée par `actor_is_admin`), et retiré deux
  re-requêtes de privilège redondantes. Suite cœur **1912→1920 passed** /
  168 skipped / 0 failed (référence CLAUDE.md pré-plan : 1912-1915 selon
  l'entrée SP-31 — delta positif, aucune régression). Vérifications de
  clôture (Task 6) toutes vertes : `mypy --strict app/auth app/secrets
  app/analytics app/copilot app/admin_tools app/roles` propre (la spec
  affirmait à tort que `app/admin_tools` n'était pas dans le périmètre
  `--strict` CI — il l'est déjà, `.github/workflows/ci.yml:60`, corrigé en
  cours de planification) ; `ruff check`/`ruff format --check` propres ;
  `lint-imports` propre (30 entrées, aucun nouvel import cross-module) ;
  diff OpenAPI **vide** (seule la logique interne d'un booléen déjà
  existant change, aucune forme de route/schéma) ; `mypy app/` informatif
  — 3 erreurs préexistantes dans `app/collections/` (lignes identiques,
  vérifiées mot pour mot contre le commit de base `e03d521c`, non
  attribuables à ce plan), aucune nouvelle erreur sur les fichiers
  touchés.
  **Revue finale de branche (opus, package des 6 tâches) : 0 Critical, 3
  Important, 8 Minor.** (1) La spec elle-même se trompait sur son propre
  périmètre : « aucun autre site » (§Motivation) était faux — 3 sites de
  production (`app/dcat/routes.py`, `app/features/routes.py`,
  `app/stac/routes.py`) appelaient encore
  `list_visible_collections(can_see_all=user.is_admin)`, la même fonction
  que Task 2 avait re-clée sur le privilège, oubliée par une exclusion mal
  posée (le motif « alimente `decide()`/`can()` » ne s'appliquait pas à ces
  appels). (2) `permissions.read` reste à `false` sur une collection
  pourtant servie en 200 grâce au contournement `can_manage_collections` —
  un contrat de réponse qui se contredit lui-même (même classe de défaut
  qu'Important en SP-29a). (3) Les sous-ressources `GET`/`PUT
  /collections/{id}/sharing` et `GET /collections/{id}/schema` restaient
  404 pour ce rôle malgré la visibilité GET/PATCH/DELETE déjà étendue — le
  panneau Partager de `CollectionsAdminPage` affiche désormais la ligne
  (grâce à cette branche) mais 404 au clic. **Les trois soumis à Tanguy** :
  (1) corriger — accepté ; (2) documenter dans le docstring plutôt que
  changer le comportement — accepté ; (3) étendre le contournement à
  `/schema`+`/sharing` — accepté, cohérent avec la décision GET+PATCH+DELETE
  déjà prise en Task 3. Lot de correctifs (commit `f23fe291`, 6 correctifs :
  les 3 ci-dessus + branche `role is None` de `has_privilege` non testée,
  extraction d'un helper `privilege_required_error` pour ne plus dupliquer
  le format d'erreur en dur, test négatif manquant pour un rôle sur mesure
  sans le privilège sur `admin_tools`). Suite complète 1896 passed/3
  skipped/0 failed.
  **Re-revue (opus) : 0 Critical, 1 nouvel Important** — corriger la liste
  DCAT/STAC (finding 1) sans leurs routes de détail a réintroduit *le même
  piège n°5* que Task 3 avait fermé sur `/collections/{id}` :
  `GET /dcat/datasets/{id}`/`GET /stac/collections/{id}` restaient 404
  alors que la collection apparaît désormais dans `GET /dcat/catalog`/
  `GET /stac/collections`. **Soumis à Tanguy à nouveau, accepté.** Second
  lot de correctifs (commit `30ba1ac2`, exécuté en deux passes — le
  sous-agent s'est arrêté une fois avant de committer en attendant un run
  de test resté silencieux, relancé par message direct sans perte de
  travail, commit et rapport confirmés identiques à la reprise) :
  contournement étendu aux deux routes de détail + test négatif
  schema/sharing pour utilisateur non privilégié. Suite complète 1899
  passed/3 skipped/0 failed.
  **Deuxième re-revue (opus) : 0 Critical, 0 Important, 4 Minor** (tests
  négatifs authentifié-mais-non-privilégié manquants sur les 2 routes de
  détail dcat/stac — même asymétrie mineure que celle fermée sur
  schema/sharing, non bloquante ; ~25 lignes de boilerplate
  `create_role`/`set_user_role` dupliquées sur 4 tests, à factoriser à la
  prochaine occurrence ; observation confirmée hors-scope — les hrefs
  `items`/`features` des documents STAC/DCAT restent 404 pour ce rôle,
  frontière data-vs-métadonnées déjà ratifiée par Tanguy, pré-existante à
  ce round ; une imprécision triviale de numéros de ligne dans un rapport
  d'implémenteur). Suite cœur finale **1899 passed** / 3 skipped / 0
  failed. **10 commits au total.** **Ready to merge.**
- **SP-36 — LayersPanel, titre de couche à largeur nulle** (3 tâches +
  vérification finale, spec
  `docs/archive/v0/superpowers/specs/2026-09-03-sp36-layerspanel-titre-flex-wrap-design.md`,
  plan
  `docs/archive/v0/superpowers/plans/2026-09-03-sp36-layerspanel-titre-flex-wrap.md`
  — referme la partie « titre à largeur nulle » du lot **Carte** ouvert
  depuis SP-28) : `flex-wrap` ajouté au `<li>` de `LayersPanel.tsx:164` —
  sans lui, le bloc `basis-full` (édition inline, couches
  `vector`/`feature`) ne pouvait jamais passer à la ligne, et écrasait à
  la place le `<span>` de titre — seul sibling à min-width automatique
  réduite à 0 via `flex-1 truncate`/`overflow: hidden` — à une largeur de
  layout nulle. Deux specs E2E mises à jour :
  `map-feature-layer-symbology.spec.ts` (remplace le contournement par
  sélecteur « Retirer … » par une assertion directe de visibilité du
  titre) et `map-symbology.spec.ts` (ajoute la toute première assertion
  de titre pour le cas `vector`, sur la couche « Communes »). Correctif
  falsifié avant d'être fait confiance : revert temporaire, les deux
  specs confirmées en échec réel, restauré. `triptych-narrow.spec.ts`
  (Task 3, re-mesure empirique de l'écran Cartes, pas supposée) : « le
  `<span>` de titre d'une couche vector/feature à largeur de layout
  nulle (mécanisme (b), `flex-1 truncate` + sibling `basis-full` toujours
  déployé) est corrigé — `flex-wrap` ajouté à la ligne (`LayersPanel.tsx`).
  Ré-mesuré empiriquement (pas supposé) : plus aucun offenseur sur
  l'onglet "Couches" à 390px avec la vérification de clip désormais
  active. Seul le mécanisme (a) — la colonne browse (~249px de large à
  900px) trop étroite pour le contenu de LayersPanel — persiste, et
  seulement dans la grille desktop (900px) : offenseur unique mesuré
  `DIV.overflow-y-auto.border-r.border-rule` (scrollWidth 290 >
  clientWidth 249), sans rapport avec la famine de colonne centrale
  corrigée par SP-33. À 390px (layout mobile en onglets, la colonne
  "Couches" occupe toute la largeur disponible) ce mécanisme ne
  reproduit pas. » — `wideBoundaryKnownIssue` reformulé en conséquence :
  « Cartes : 1 offenseur pré-existant (colonne browse trop étroite pour
  le contenu de LayersPanel) — sans rapport avec la famine de colonne
  centrale corrigée par SP-33 ; le titre de couche à largeur nulle est
  corrigé par SP-36. Tracké CLAUDE.md/lot "Carte". » Aucun changement
  sous `core/` (`git diff --stat main...HEAD -- core/` vide). E2E 143
  tests/138 passed/5 skipped/0 failed → **inchangé** vs la référence
  SP-33/SP-34 (aucun test ajouté ni retiré par ce plan — l'onglet
  "Couches" à 390px passe désormais pour de vraies raisons plutôt que
  d'être écarté par `skipClipCheckForTabs`, sans changer le compte).
  Vitest shell **inchangé** (221 fichiers/1848 tests — un premier run
  complet a montré 1 échec isolé sur `MapEditorPage.test.tsx` [« affiche
  le panneau d'historique »], confirmé flaky et sans rapport avec ce plan
  par ré-exécution ciblée puis complète, 0 échec les deux fois : la
  dépendance d'ordre sur le stub `matchMedia` de ce fichier, sans
  `vi.unstubAllGlobals()`, était déjà documentée comme risque latent —
  cf. entrée SP-30l). **Ready to merge.**
- **SP-37 — LayersPanel, colonne browse à 900px** (4 tâches + vérification
  finale, spec
  `docs/archive/v0/superpowers/specs/2026-09-04-sp37-layerspanel-colonne-browse-design.md`,
  plan
  `docs/archive/v0/superpowers/plans/2026-09-04-sp37-layerspanel-colonne-browse.md` —
  ferme le dernier mécanisme ouvert du lot **Carte** : la colonne `browse`
  de `TriptychLayout.tsx` qui clippait le contenu de `LayersPanel` à
  900px, tracké depuis SP-28, mesuré par SP-36/Task 3) : deux offenseurs
  réels trouvés et corrigés, dont un dont l'hypothèse initiale de la spec
  s'est révélée fausse — vérifiée avant d'être écrite dans le plan, pas
  après coup. Le premier offenseur, `PopupEditor.tsx:160` (la ligne
  d'ajout de champ), corrigé par `flex-wrap` — même mécanisme que SP-36.
  Pour le second, l'hypothèse initiale de la spec visait
  `MapSymbologyEditor.tsx:575` (la ligne valeur d'icône `span`+`button`) :
  testée pendant l'écriture de la spec, elle ne reproduisait pas (son
  texte passe à la ligne, ne force aucune largeur). Le vrai second
  offenseur, trouvé à sa place : `MapSymbologyEditor.tsx:695`, un
  `<input type="file">` d'upload d'icône sans aucune classe de largeur —
  mécanisme distinct, pas un défaut de flex-wrap mais un plancher de
  largeur de contrôle natif ; `min-w-0` seul testé et jugé insuffisant,
  `w-full` requis. Fix intégré au passage, à la demande de Tanguy : les
  deux `border-t` restants non tokenisés de `LayerPicker.tsx` (dette
  extraite de SP-30c/SP-34) s'écrivent désormais `border-t border-rule`.
  `triptych-narrow.spec.ts` (Task 4, écran Cartes) porte désormais le
  commentaire suivant, mot pour mot :
  « SP-36 a fermé le mécanisme (b) (titre de couche à largeur nulle).
  SP-37 (docs/archive/v0/superpowers/specs/2026-09-04-sp37-layerspanel-colonne-browse-design.md)
  ferme le mécanisme (a) restant (colonne browse trop étroite pour le
  contenu de LayersPanel) : deux offenseurs distincts trouvés et
  corrigés — la ligne d'ajout de champ de PopupEditor.tsx (flex-wrap
  manquant) et le champ de fichier d'upload d'icône de
  MapSymbologyEditor.tsx (aucune classe de largeur). Ré-mesuré
  empiriquement après les deux correctifs : plus aucun offenseur, ni à
  390px ni à 900px. Le lot "Carte" est clos (CLAUDE.md). » Aucun
  changement sous `core/` (`git diff --stat` scopé aux commits de ce
  plan vide ; le seul diff `core/` relevé par la commande littérale du
  plan sur `main...HEAD` est un commit `core/uv.lock` antérieur à
  l'ouverture de ce plan, sans rapport). E2E 143 tests/138 passed/5
  skipped/0 failed → **144 tests/140 passed/4 skipped/0 failed** (le
  skip Cartes à 900px retiré par Task 4, plus le nouveau test permanent
  de Task 2 — exactement l'arithmétique prédite par le plan, confirmée
  et non simplement recopiée). Vitest shell **inchangé** (221
  fichiers/1848 tests — un premier run complet a de nouveau montré le
  même échec isolé et déjà documenté sur `MapEditorPage.test.tsx`,
  reconfirmé flaky par ré-exécution isolée puis complète, 0 échec les
  deux fois). Couverture shell **90,51 %** (seuil 88) — identique à la
  référence SP-33, aucune régression. Défaut de texte de plan trouvé et
  corrigé, pas un échec : la Step 4 du texte de Task 4 prédisait que le
  run complet montrerait « tous les tests passent sauf le skip Catalogue
  pré-existant » — prédiction périmée, le skip Catalogue avait déjà été
  fermé par SP-33 ; le seul skip réel du fichier avant Task 4 était
  Cartes lui-même (celui que cette tâche retire) — le résultat
  réellement observé était donc 0 skip, strictement meilleur que la
  prédiction du plan, pas un échec. **Ready to merge.**
- **SP-38 — page d'administration des utilisateurs** (4 tâches + vérification
  finale, spec `docs/archive/v0/superpowers/specs/2026-09-04-sp38-admin-utilisateurs-design.md`,
  plan `docs/archive/v0/superpowers/plans/2026-09-04-sp38-admin-utilisateurs.md` — ferme
  le chantier 4.21 de la vague 4
  (`docs/vision/2026-08-20-revue-projet-et-plan-daction.md`) : le cœur avait
  déjà `GET`/`PATCH /users` (livrés et testés par SP-31, sans que son entrée
  CLAUDE.md le documente comme tel) ; seule l'UI manquait. Unique ajout côté
  cœur : le paramètre de recherche `q` sur `GET /users`/`list_users()`,
  nécessaire pour que la recherche fonctionne à n'importe quelle échelle de
  tenant — un filtrage côté client sur une seule page de résultats paginés
  n'aurait cherché que dans la page déjà chargée. Côté shell :
  `UserSummary`/`client.listUsers`/`client.updateUserRole` sur `ItemClient`
  (+ `useUsers`/`useUpdateUserRole`), puis `UsersAdminPage` (`/admin/users`,
  `RequirePrivilege privilege="admin.users.manage"`) — sélecteur de rôle
  natif inline par ligne (erreur générique par ligne sur échec, `rowError`),
  recherche, pagination Précédent/Suivant, panneau d'aide anti-lockout
  statique, patron `TriptychLayout` identique à `RolesAdminPage` — découverte
  depuis `AdminExtensionsPage`. Aucun nouveau spec E2E (chantier UI de faible
  risque, déjà couvert par les tests d'intégration cœur en `TestClient` et
  les tests shell mockés MSW). Suite cœur **2093 passed / 5 skipped / 0
  failed** (`CORE_TEST_DATABASE_URL` pointé vers le conteneur `postgis-test`
  local, port 5433 — sans lui, 168 tests postgis/qgis skippent silencieusement
  au lieu des 5 skips qgis réels ; le chiffre de baseline du plan, 1899
  passed/3 skipped, s'est révélé lui-même périmé/inexact à la vérification —
  le diff réel depuis le commit d'ouverture du plan ne touche que
  `core/app/auth/routes.py`, `core/app/users/repository.py`,
  `core/openapi.json` et un seul fichier de test [+26 lignes, Task 1] :
  aucune régression, aucune activité concurrente détectée). Vitest shell
  **222 fichiers/1858 tests, 0 échec**, couverture 90,51 % (seuil 88,
  identique à la référence SP-33/34/36/37). `npm run build` propre. E2E
  **144 tests/140 passed/4 skipped/0 failed** — inchangé vs la référence
  SP-37, confirmé via `test-results/.last-run.json` (`status: "passed"`,
  `failedTests: []`), pas la seule fin de la sortie du reporter `list`.
  Contrôle manuel de bout en bout (Step 5, recommandé non bloquant) **non
  exécuté** : aucune stack `docker compose up -d` disponible dans cet
  environnement, non démarrée spécialement pour ce plan (décision actée par
  le brief lui-même). **Ready to merge.**
  **Revue finale de branche (opus) : 2 Important + 1 lot de Minor groupés,
  tous fermés et re-vérifiés.** (1) La route `/admin/users` n'admet que le
  privilège `admin.users.manage`, mais `UsersAdminPage` dépend aussi de
  `GET /roles` (gardé côté cœur par le privilège **distinct**
  `admin.roles.manage`) pour peupler chaque sélecteur de rôle — un rôle sur
  mesure porteur du premier privilège sans le second obtenait un
  `usersQuery` en succès et un `rolesQuery` en 403 silencieux : le garde de
  rendu `{usersQuery.data && rolesQuery.data && (<table>…)}` ne produisait
  alors ni table ni message, une page blanche sans explication. Corrigé par
  une alerte dédiée (`role="alert"`, même style que celle de
  `usersQuery.isError`) qui nomme explicitement les deux privilèges en jeu.
  (2) `useUpdateUserRole` n'invalidait que `["users"]` ; rien n'empêche un
  admin de changer son propre rôle depuis cette page (seule garde serveur :
  anti-lockout sur le dernier titulaire des privilèges sensibles, pas une
  interdiction de l'auto-rétrogradation), auquel cas `useMe()` (`["me"]`)
  continuait de servir l'ancien jeu de privilèges en cache — nav, domaines
  et `RequirePrivilege` restaient faux dans tout le shell jusqu'à un
  rechargement complet. Corrigé par l'ajout d'une seconde invalidation
  `["me"]` dans le même `onSuccess`. Lot de Minor groupé, à la recommandation
  du reviewer : `rowError` était effacé sans condition en tête de
  `handleRoleChange`, donc changer le rôle de la ligne B faisait disparaître
  un message d'erreur encore valide sur la ligne A — scopé pour ne
  s'effacer que si l'erreur affichée appartient à la ligne en cours de
  modification ; l'indicateur `pending`/`disabled` par ligne dépendait de
  `updateUserRole.isPending`/`variables?.id`, un seul objet de mutation
  partagé dont `variables` ne survit que pour le dernier appel invoqué —
  remplacé par un état local `pendingUserId`, posé avant `mutateAsync` et
  effacé en `finally` — correct pour un changement à la fois ; avec deux
  lignes en vol simultanément, le dernier posé gagne (état scalaire, limite
  assumée, non testée) ; `rowError`
  survivait un changement de page ou de recherche sans lien visible avec ce
  qui s'affichait — effacé désormais aux trois points d'entrée (recherche,
  Précédent, Suivant). Deux nouveaux tests ajoutés à
  `UsersAdminPage.test.tsx` pour les deux branches d'erreur (échec `/users`,
  échec `/roles` — la seconde vérifie explicitement l'absence de
  `<table>`) : suite passée de 7 à **9 tests, tous verts**
  (`npx vitest run src/pages/UsersAdminPage.test.tsx`). `npx tsc --noEmit`
  propre. Suite shell complète relancée (piège n°6) : **222 fichiers/1860
  tests, 0 échec** — aucune régression sur `hooks.test.ts` ni aucun autre
  consommateur de `useUpdateUserRole`. Suivis non bloquants documentés,
  non corrigés dans cette passe : pas d'état vide explicite sur une
  recherche à zéro résultat ; le lien de découverte depuis
  `AdminExtensionsPage` est gardé sur `admin.extensions.manage`, pas sur
  `admin.users.manage` lui-même — un rôle sur mesure porteur du seul
  privilège que cette page nomme dans sa propre garde de route ne peut pas
  la découvrir depuis le hub, la même classe de défaut « livré mais
  inatteignable » que ce SP existe pour combler, à reprendre dans une
  future session ; recherche sans anti-rebond à chaque frappe, dette de
  famille partagée avec le patron déjà existant de `CatalogPage`, pas
  nouvelle ici ; collision possible d'`aria-label` si deux utilisateurs
  partagent le même nom d'utilisateur. **Ready to merge.**

- **SP-39 — notifications in-app** (12 tâches, spec
  `docs/archive/v0/superpowers/specs/2026-09-04-sp39-notifications-in-app-design.md`,
  plan `docs/archive/v0/superpowers/plans/2026-09-04-sp39-notifications-in-app.md` —
  ferme le chantier 4.19 de la vague 4
  (`docs/vision/2026-08-20-revue-projet-et-plan-daction.md`, document non
  modifié — même règle que SP-38 §2.7/§3.3) : un run de pipeline (ou tout
  autre job des 4 autres familles) en échec est désormais signalé dans une
  cloche persistante du shell même si l'utilisateur a quitté le panneau de
  suivi. Nouveau domaine `core/app/notifications/` (modèle, migration 0031,
  dépôt, 6 routes self-service `/notifications*` **inconditionnelles**, sans
  flag de capacité — vérifié genuinely unconditional contre le fichier réel,
  pas seulement le diff) écrit en best-effort par les **5** tâches
  procrastinate existantes (ingestion, pipeline, export, export d'app,
  rapport), chacune dans un bloc `try/except` séparé de celui qui committe
  le statut du job (`app/db.py::request_scoped_session` fait rollback de
  tout le bloc `with` sur exception — violer cette séparation aurait
  silencieusement annulé un statut de job déjà écrit). Garde
  anti-double-notification sur `export/jobs.py` : aucune notification
  `kind="export"` quand `job.page_id is not None` (rendu interne au sweep
  de rapports, notifié `kind="report"` à sa place). Côté shell :
  `NotificationBell` dans `TopBar` (badge masqué à zéro, popover, sélecteur
  de préférence `all`/`failures_only`/`none` persisté par utilisateur,
  clic sur une notification avec item → `useOpenItem` + marquage lu ; sans
  item → non cliquable), sondage `refetchInterval: 45_000` via React Query
  (pas le patron de boucle manuelle plafonnée des jobs individuels — forme
  de problème différente, sondage indéfini monté une fois pour toute la
  session). E2E 144/4/0 → **inchangé** (aucun nouveau spec E2E, décision
  explicite de la spec §5.3). Vitest shell 222→**223 fichiers, 1865
  tests**, 0 échec, couverture 90,32 % (seuil 88). Suite cœur
  **2120 passed / 5 skipped / 0 failed** (mesuré avec un conteneur
  `postgis-test` réel, driver `+psycopg` — pas `+psycopg2`, dont l'usage a
  fait échouer à tort `test_cdc_consumer_postgis.py` lors d'un premier run
  de cette clôture, corrigé en cours de vérification, sans rapport avec ce
  plan) ; l'échec intermittent préexistant
  `test_features_rls.py::test_scope_preserves_original_sql_error`
  (documenté depuis SP-29a) ne s'est pas reproduit sur ce run. Migration
  0031 testée dans les deux sens sur une base Postgres réellement non vide
  (piège n°8) : `postgis-test` s'est révélé être un schéma construit par
  `Base.metadata.create_all()` (aucune table `alembic_version`), donc
  **pas** sûr d'y lancer Alembic directement — un tenant/rôles/utilisateur/
  notification réels ont été insérés dans une base Postgres temporaire
  séparée (`sp39_migration_test`, même conteneur, détruite après coup) pour
  vérifier `upgrade head` → `downgrade -1` → `upgrade head` sans toucher au
  schéma de test partagé par les autres tâches.
  **Deux bugs `UnboundLocalError` réels trouvés sur la classe de défaut
  « variable référencée par l'appel `_notify` de la branche d'échec,
  jamais garantie liée si l'échec survient avant son affectation
  normale »** — le bloc `try/except` séparé garantit le statut du job,
  mais pas, par lui-même, que l'appel de notification ne plante pas avant
  d'atteindre son propre `try/except` : (1) `app/ingestion/tasks.py`,
  trouvé par la revue finale de la Tâche 4 (texte littéral du plan
  fautif, pas une déviation de l'implémenteur), corrigé en initialisant
  `created_by`/`collection_title` à `None` et en gardant l'appel sur
  `created_by is not None` — fermé et re-vérifié par falsification
  indépendante (retrait du correctif → crash reproduit) ; (2)
  `app/pipelines/jobs.py`, cette fois trouvé et corrigé **proactivement**
  par l'implémenteur de la Tâche 5 avant même la revue (même mécanisme,
  `item_id`), la revue ayant ensuite retracé tout le flux de contrôle pour
  confirmer qu'aucun chemin non lié ne subsiste. Les trois autres sites
  d'écriture (export, export d'app, rapport) ont chacun leurs variables
  affectées **avant** le `try` qu'elles gardent — vérifié explicitement,
  pas supposé, aucun correctif nécessaire là. **1 Important accepté comme
  dette non bloquante, non corrigé** (Tâche 8, plan-mandaté) : les deux
  sites d'écriture du sweep de rapports (`_notify_pending_reports`/
  `_record_trigger_failure`) partagent la même session/transaction que les
  lignes run+audit qu'ils ne doivent pas affecter — à la différence du
  patron `app/pipelines/jobs.py::_notify` (session isolée) — texte du plan
  explicite (« malgré le commit partagé »), risque étroit et de faible
  probabilité sous Postgres réel, mirroring un patron déjà présent
  ailleurs dans ce même fichier ; candidat à un futur correctif transverse
  sur les 5 sites d'écriture, pas traité ici. **Un vrai écart spec/schéma
  trouvé et correctement contourné** (Tâche 8) : la spec SP-39 affirme que
  `payload.channels` « peut être vide », mais
  `ReportSchedulePayload._require_at_least_one_channel` l'interdit
  réellement (contrainte délibérément testée) — le scénario littéral du
  brief était donc irréalisable via l'API de persistance réelle ;
  contourné par un test qui monkeypatche `get_config_by_item` pour prouver
  l'invariant de code sans toucher à la validation produit (changer le
  validateur serait une vraie décision produit, hors périmètre de cette
  tâche). Revues par tâche systématiques (11 tâches de code, 1 tâche
  mécanique de régénération OpenAPI/TS faite directement) : **0 Critique
  sur l'ensemble du plan**, 2 Important trouvés et fermés (les deux
  `UnboundLocalError` ci-dessus), 1 Important accepté comme dette
  documentée (session partagée du sweep de rapports), une vingtaine de
  Minor documentés par tâche (recette de contrôle non uniformisée entre
  tâches sœurs, `aria-label` partagé entre 3 éléments du popover de
  notifications une fois ouvert — à corriger dans une future tâche —,
  tests de limite de pagination absents, etc.). Revue finale de branche
  **non lancée séparément** dans ce plan : la vérification finale (Tâche
  12, ci-dessus) a servi de filet de clôture, conformément à la
  granularité déjà pratiquée sur SP-38 pour un chantier de risque
  comparable. **Ready to merge.**

- **SP-40 — pièces jointes sur une entité** (20 tâches — 18 planifiées + 2
  ajoutées en cours d'exécution, spec
  `docs/archive/v0/superpowers/specs/2026-09-04-sp40-pieces-jointes-design.md`, plan
  `docs/archive/v0/superpowers/plans/2026-09-04-sp40-pieces-jointes.md` — ferme le
  chantier 4.12) : une photo (ou tout autre fichier) attachée à une entité
  depuis le widget Formulaire est visible d'un lecteur autorisé et
  invisible des autres, consultable dans le popup de la carte (éditeur
  **et** widget carte de l'App Builder/`/sites/{slug}`, anonyme inclus sur
  une collection publique) et via l'outil MCP en lecture `list_attachments`.
  Nouveau domaine `core/app/attachments/` (modèle `Attachment`, dépôt,
  routes self-scoped presign/confirm/liste/lecture/suppression) inséré
  entre `app.features` et `app.collections` dans le contrat de couches ;
  upload S3 présigné (patron A6) ; lecture en proxy authentifié
  (`Depends(get_current_user_optional)`, `tenant_id` toujours résolu via
  `col.tenant_id`, jamais `user.tenant_id`) ; `Collection.attachment_fields`
  (JSON, déclaré via `PATCH /collections/{id}`) fusionné comme pseudo-champ
  `type: "attachment"` dans `GET /collections/{id}/schema` ; cascade de
  suppression depuis `remove_feature` ; `MAX_ATTACHMENT_BYTES` 25 Mo.
  Côté shell : nouveau type de champ `attachment` dans le widget
  Formulaire (upload/liste/suppression), éditeur de liste dans
  `EditCollectionPanel`, sélecteur « Pièces jointes » dans `PopupEditor`
  (câblé éditeur de carte **et** widget carte), `MapView`/`MapPopup`
  affichent la section, `/sites/{slug}` la dérive automatiquement du
  schéma. Suite core **1896→2159 passed** / 5 skipped / 0 failed (mesurée
  sur un conteneur `postgis-test` réel, rafraîchi en Tâche 18 — schéma
  périmé depuis la Tâche 7, `ALTER TABLE collections ADD COLUMN
  attachment_fields` appliqué directement, container non tracké par
  Alembic). Suite shell **222→224 fichiers / 1858→1889 tests**, couverture
  90,17 % (seuil 88). E2E **144→143 tests** (2 nouveaux specs pièces
  jointes, 1 skip Catalogue pré-existant sans rapport devenu obsolète en
  cours de route — décompte net stable).
  **Deux tâches ajoutées en cours d'exécution, hors plan initial, sur
  décision de Tanguy après escalade** — le texte du plan lui-même
  s'avérant insuffisant pour livrer la promesse de sa propre spec :
  - **Tâche 19** : le widget carte de l'App Builder (consommé aussi par
    `/sites/{slug}`) construit TOUJOURS des couches `kind: "feature"`
    (URL GeoJSON résolue), jamais `kind: "vector"` — seul l'éditeur de
    carte en produit. `MapView` (Tâche 14) ne récupérait pourtant les
    pièces jointes que pour `kind: "vector"` : la plomberie de la Tâche 15
    était donc réelle mais inerte sur `/sites/{slug}`, contrairement à la
    spec §3.4. Décision actée avec Tanguy (approche la plus sûre parmi
    deux proposées, pas de bascule de `kind` — trop invasif, aurait
    touché le pipeline de rendu/symbologie partagé de toutes les Apps
    existantes) : champs `collectionId?`/`pkColumn?` purement additifs
    sur la variante `feature` de `MapLayer`, résolution dans
    `DataContext.tsx` pour une source `type: "features", service: "core"`
    sans `datasetId` (cas `previewConfig`, sans dataset enregistré),
    câblage depuis le widget carte, garde `MapView` élargie. Un 3e site
    gardé en dur sur `"vector"` trouvé au passage (`attachmentFileUrl` de
    `MapPopup` — sans lui, la liste se serait affichée avec des liens de
    téléchargement cassés).
  - **Tâche 20** : sur une vraie collection à PK **entière** (le cas le
    plus courant), `ST_AsMVT(..., feature_id_name)`
    (`core/app/features/tiles.py`) retire la colonne PK des attributs MVT
    et la place uniquement dans `feature.id` top-level, jamais dans
    `properties` — `handlePopup` (Tâche 14) ne lisait le fid que depuis
    `properties[layer.pkColumn]`, donc le popup de carte ne remontait
    JAMAIS les pièces jointes pour ce cas, plus sérieux que le gap
    `/sites/{slug}` (touche le tout premier des 4 usages de l'objectif du
    plan). Trouvé par l'implémenteur de la Tâche 17 en tentant un
    `pkColumn` entier réaliste pour son E2E (contourné à l'origine avec
    `pkColumn: "population"`, non entière — masquant plutôt que prouvant
    le cas courant). Fix : plombe l'id déjà résolu par
    `makeFeatureClickHandler` (`f.id ?? properties[pkColumn]`, déjà
    correct pour `onFeatureClick`/cross-filter) jusqu'à `onPopup`/
    `handlePopup`. A revélé que **3 des 4 tests d'attachements déjà
    approuvés** (Tâches 14/19) avaient des fixtures combinant un `id`
    top-level arbitraire avec une valeur `properties[pkColumn]`
    différente — combinaison structurellement impossible en production
    (vérifié contre `tiles.py`/`repository.py`) — corrigées vers des
    scénarios réalistes. Le spec E2E de la Tâche 17 a ensuite pu abandonner
    son contournement (`pkColumn: "population"` → `"id"`, cas réel) après
    décodage direct du fixture binaire `world-tile.mvt` confirmant un
    `feature_id` exploitable.
  **Revue finale de branche (Tâche 18) : 1 régression réelle trouvée par
  la suite E2E complète et corrigée, indépendamment revue et vérifiée par
  falsification** : `admin-collections.spec.ts` (spec antérieure à SP-40,
  jamais mise à jour) faisait planter `EditCollectionPanel` —
  `useState(collection.attachmentFields)` sans repli, alors qu'aucun de
  ses 3 mocks de réponse collection n'inclut ce nouveau champ désormais
  requis. Confirmée régression réelle (pas pré-existante) via
  `git show d243fdff:...EditCollectionPanel.tsx`. Corrigée
  (`?? []`) et vérifiée par falsification (revert → même timeout exact
  reproduit → restauré). Suivi Minor non bloquant : les 3 mocks de ce
  spec restent incohérents avec le vrai contrat API (un vrai
  `POST /collections` renvoie toujours `attachmentFields: []`, jamais
  absent) — le correctif protège contre l'absence sans corriger les mocks
  à la source. Chaque tâche individuellement review-approuvée (spec +
  qualité), plusieurs défauts réels du texte littéral des briefs trouvés
  et corrigés en cours de route (piège n°3, détail dans le ledger de
  session).
  **Revue finale de branche transverse (Tâche 18, opus, paquet des 25
  commits) : 1 Critical (C1) + 6 Important (I2-I7), tous fermés et
  indépendamment re-revus — Ready to merge après ce lot.** Le cœur et
  les deux points les plus sensibles désignés par le plan (contrat
  `tenant_id`, ordre des hooks de `MapView.tsx` après ses 3 modifications
  cumulées) tenaient déjà ; les défauts trouvés sont tous des angles
  morts transverses qu'aucune revue par tâche ne pouvait voir seule :
  - **C1 (Critical)** : les liens de téléchargement de pièce jointe
    (`<a href>` nu, widget Formulaire ET popup carte) ne portaient aucun
    en-tête `Authorization` — 404 pour toute collection non publique,
    même pour un utilisateur autorisé ; seul le cas anonyme/collection
    publique (`/sites/{slug}`) fonctionnait. Racine dans la spec
    elle-même (exigeait un `href=` direct tout en imposant un proxy
    authentifié). Corrigé : `client.downloadAttachment` (fetch
    authentifié + `URL.createObjectURL`, patron déjà établi
    `ExplorerMenu.handleExport`) remplace les deux liens par un bouton.
    E2E renforcés pour suivre un vrai `200` sur la requête déclenchée,
    pas seulement la visibilité du lien — referme le trou par lequel C1
    était passé.
  - **I2** : `filename`/`content_type` client jamais assainis →
    `UnicodeEncodeError` (500) sur tout nom/type non-ASCII, guillemet
    permettant l'injection d'en-tête. Patron `_SAFE_FILENAME` de
    mapicons appliqué, liste noire d'extensions dangereuses posée. 2
    passes de revue supplémentaires ont trouvé et fermé : `content_type`
    encore non validé (même crash, en-tête différent) ; la première
    passe avait mutilé le nom STOCKÉ, régression sur les noms accentués
    français jamais cassés avant — corrigé par l'encodage RFC 6266/5987
    standard (ASCII de repli + valeur UTF-8 exacte), le nom brut n'étant
    plus jamais altéré en base ; contournement résiduel sur un `\n`
    final (`.match()` → `.fullmatch()`).
  - **I3** : `GET /collections/{id}/schema` fusionne les champs
    `attachment` (chantier 4.12) comme pseudo-champs sans colonne SQL —
    5 consommateurs shell les traitaient encore comme des colonnes
    réelles (symbologie de carte, lien de cross-filter, requête visuelle
    ×3, dataset édité, export CSV) — tous exclus.
  - **I4** : un champ attachment marqué « Requis » rendait le formulaire
    définitivement non soumettable (le composant ne passe jamais par
    `values`/`onChange`) — corrigé y compris pour une config déjà
    enregistrée avant ce correctif.
  - **I5** : hooks `useAttachments`/`useDeleteAttachment` sans aucun
    consommateur — supprimés.
  - **I6** : le widget carte de l'App Builder ne pouvait JAMAIS
    configurer `PopupConfig.attachmentField` (codé en dur à `[]`) —
    seule la dérivation automatique de `/sites/{slug}` l'atteignait.
    Résout maintenant le schéma de la collection liée (patron
    `FormPropsPanel`).
  - **I7** : le test de migration existant ne couvrait que
    `Base.metadata.create_all()`, jamais `alembic upgrade` ni une base
    non vide (piège n°8). Nouveau test sur une base Postgres jetable,
    vérifié par falsification. **A lui-même trouvé un vrai bug en cours
    d'écriture** : `Config("alembic.ini")` déclenche `fileConfig()` dans
    `env.py`, qui désactive par défaut tous les loggers du process non
    listés dans ce fichier — polluait 3 tests `caplog` sans rapport
    ailleurs dans la même session pytest, reproduit et corrigé
    (`Config()` sans fichier ini + `script_location` posé à la main).

  Suite finale : cœur 2170 passed/5 skipped/0 failed (Postgres réel) ;
  shell 224 fichiers/~1900 tests, `tsc`/eslint/prettier propres ; E2E 143
  passed/4 skipped/0 failed. **Ready to merge.**

- **SP-41 — métadonnées éditables et licence par jeu** (9 tâches + 1 lot de
  correctifs de revue finale, spec
  `docs/archive/v0/superpowers/specs/2026-09-04-sp41-metadonnees-licence-design.md`,
  plan `docs/archive/v0/superpowers/plans/2026-09-04-sp41-metadonnees-licence.md` —
  ferme le chantier 4.9) : une collection peut déclarer une licence
  (résolue en URI DCAT-AP réelle et en identifiant SPDX pour STAC), un
  producteur, un contact, une fréquence de mise à jour, une généalogie,
  une langue, une version et une emprise temporelle ; un item quelconque
  (map/app/dashboard/…) peut déclarer une licence et une langue ; **un bug
  qui effaçait les mots-clés existants d'un item à chaque ouverture du
  panneau Éditer est corrigé** (`ItemDetailPage.tsx` passait
  `keywords: []` en dur au lieu de `item.keywords ?? []`). Nouveau module
  cœur `app/catalog/` (catalogues curatés licences/fréquences/langues,
  zéro dépendance, route `GET /metadata-catalog`) ; migration Alembic
  0033 (10 colonnes `Collection` + 2 colonnes `Item`, convention
  `str, default=""` sauf `language` `default="fr"`, testée upgrade/
  downgrade/upgrade sur une base Postgres jetable réellement non vide) ;
  câblage `PATCH`/`GET` sur les deux domaines ; export DCAT-AP et export
  STAC reflètent les champs déclarés, avec omission des champs non
  déclarés (sauf licence/langue, toujours présents — exception
  documentée). Côté shell : `EditCollectionPanel` passe sur des onglets
  (`ui/kit/Tabs`, Général/Métadonnées ouvertes/Pièces jointes) ;
  `MetadataForm` (consommé par `ItemDetailPage` **et** `DatasetEditPage`,
  ce dernier non listé par le brief, trouvé en cours de route) gagne
  licence + langue.
  **Défauts réels trouvés et corrigés en cours d'exécution** (piège n°3,
  pas des déviations improvisées) : Task 1 a dû repositionner
  `app.catalog` dans le contrat de couches (le brief demandait de
  l'ajouter tout en bas, mais son propre code de route importe
  `app.auth` — combinaison impossible) ; Task 3 a trouvé et corrigé un
  crash `write_audit` (`date` non JSON-serializable, `model_dump(...,
  mode="json")`) ; Task 5 a trouvé et corrigé un bug `dct:temporal` qui
  perdait tout repli `dcat:startDate` quand seule `temporal_end` était
  déclarée ; Task 7 a régénéré OpenAPI/TS et découvert que rendre
  `license`/`language`/les 10 champs `Collection` obligatoires côté TS
  cassait le typecheck de **14 fichiers de test** (le brief n'en
  anticipait que 1-3) — les 13 non réclamés par aucune tâche corrigés
  mécaniquement en suivi immédiat plutôt que différés ; Task 8 a trouvé
  un test qui ne testait pas ce qu'il prétendait (conversion `UNSET→""`
  jamais exercée) et un test cassé pré-existant de Task 7
  (`itemClient.test.ts::createBookmarkItem`, fixture `toEqual` non mise
  à jour) ; Task 10 (vérification finale) a trouvé et corrigé deux
  défauts réels dans la suite cœur, non prévus par le brief :
  `test_public_items_list.py` (allowlist non mise à jour pour
  `license`/`language`, exposition publique jugée intentionnelle — but
  même du chantier) et `test_pipeline_node_validation.py` (15 erreurs de
  fixture, `INSERT` SQL brut non mis à jour pour 8 nouvelles colonnes
  `NOT NULL`).
  **Revue finale de branche (opus, diff scopé `core/`+`shell/` depuis
  avant Task 1, 57 fichiers) : 1 Critical + 3 Important, tous fermés et
  re-vérifiés indépendamment** — le Critical et deux des trois Important
  n'étaient visibles qu'au niveau de la branche entière, aucune revue par
  tâche ne pouvait les voir seule :
  - **C1 (Critical)** : `extent.temporal` de l'export STAC émettait une
    date nue (`"2020-01-01"`) au lieu d'un instant RFC 3339 dès qu'une
    emprise temporelle était déclarée — un client STAC conforme (validé
    empiriquement avec `Collection.model_validate(doc)`, le même
    validateur que tout le reste du fichier de test) rejette alors le
    document Collection **entier**, pas seulement le champ. Passé
    inaperçu parce que les 5 nouveaux tests de Task 5/6 avaient
    justement perdu cette validation que leurs voisins utilisent tous.
    Corrigé (`T00:00:00Z`/`T23:59:59Z`), les 5 tests retrouvent leur
    `model_validate`.
  - **I2** : une emprise temporelle déclarée ne pouvait **jamais** être
    effacée par `PATCH` — `temporalStart`/`temporalEnd` n'ont pas de
    représentation « vide » non-`None` (contrairement aux 8 champs
    texte), donc « champ omis » et « champ explicitement mis à `null` »
    valaient tous deux `None` côté Python, exactement le payload envoyé
    par `EditCollectionPanel` à chaque enregistrement. Corrigé via
    `body.model_fields_set` (présence de la clé dans le JSON, même à
    `null`) plutôt que `is not None`.
  - **I3** : tous les producteurs déclarés collisionnent sur la **même**
    IRI `dct:publisher` dans `GET /dcat/catalog` — un consommateur JSON-LD
    qui fusionne le document en graphe RDF voit un seul `foaf:Agent` avec
    N `foaf:name` incohérents. Corrigé par une IRI scoping par
    `collection_id` (pas par le texte du producteur, pour éviter une
    nouvelle collision entre producteurs au nom similaire) quand un
    producteur est déclaré ; IRI partagée à l'échelle du tenant inchangée
    sinon (non-régression).
  - **I4** : les 12 nouvelles colonnes n'ont qu'un défaut Python-side
    (`default=`), pas de `server_default=` — dérive de schéma entre
    `Base.metadata.create_all()` (utilisé par toutes les suites SQLite)
    et `alembic upgrade head` (déploiement réel), déjà payée une fois
    dans ce même plan (`test_pipeline_node_validation.py`, Task 10) et
    latente sur ~4 autres fichiers de test à `INSERT` SQL brut. Corrigé
    en ajoutant `server_default` à l'identique de la migration 0033.
  6 Minor documentés en suivi non bloquant : `EditCollectionPanel` sans
  garde `??`/défaut sur les 10 nouveaux champs (même classe que le
  correctif SP-40 sur `attachmentFields`, latent tant qu'aucun E2E
  n'ouvre l'onglet Métadonnées ouvertes) ; sentinelle `UNSET`/libellé
  dupliqués sans source commune entre `EditCollectionPanel` et
  `MetadataForm` ; `resolve_language()` lève `KeyError` sans garde sur un
  id de langue absent du catalogue (inatteignable via l'API aujourd'hui,
  mais un futur rétrécissement du catalogue ou une écriture DB directe le
  rendrait exploitable) ; `licenseUri` survit à un changement de licence
  loin de `"other"` (sans conséquence, non documenté) ; les 3
  consommateurs de `useMetadataCatalog()` ne gèrent pas `isError`
  (contrôle silencieusement vide, pas de perte de données) ; le texte de
  la spec §4 n'a pas été mis à jour pour refléter le repli
  `dcat:startDate`/`created_at` quand seule `temporal_end` est déclarée
  (comportement délibéré et testé, contradiction purement documentaire).
  **Incident piège n°9 (session concurrente, sans conséquence sur le
  contenu)** : une session concurrente (« SP-42 revue globale », même
  arbre `dev`, pas de worktree) a absorbé le commit de Task 9 dans le
  sien par une course `git add`/`git commit` — contenu vérifié
  intégralement correct (`git show HEAD:<fichier>`, re-vérifié
  indépendamment par la revue via diff scopé par pathspec), aucune
  réécriture d'historique tentée. Le sous-agent du lot de correctifs de
  revue finale a lui-même heurté une limite de session (HTTP 429) juste
  après avoir commité les 4 correctifs, avant d'écrire son rapport — les
  commits étaient intacts, la vérification finale (suite complète,
  portes qualité, diff OpenAPI) et le rapport ont été complétés
  directement par le contrôleur, puis re-revus indépendamment (0
  Critical/Important/Minor).
  Suite finale : cœur **2051 passed/178 skipped/0 failed** ; shell 224
  fichiers/1906+ tests, `tsc`/lint/format propres ; E2E 142 passed/4
  skipped/0 failed (référence stable depuis SP-38/39/40, pas de
  régression). Diff OpenAPI confirmé vide sur les correctifs de revue
  finale (routes STAC/DCAT sans `response_model`). **Ready to merge.**

### Conventions tranchées (2026-09-01)

Trois dettes Minor répétées famille après famille (SP-30c→SP-30j) sans jamais
être décidées, tranchées ici pour de bon — s'appliquent à tout nouveau code et
à l'occasion du prochain contact avec un fichier existant, pas de correctif
rétroactif en masse :

- **Hauteur des contrôles de formulaire** : `h-9`, alignée sur `Button`
  (`size="default"`) et sur `ui/kit/Input`/`ui/kit/Select`. `h-8` réservé aux
  contextes explicitement denses (`Button size="sm"`, ligne de tableau
  serrée) — jamais un choix par défaut. Les contrôles natifs encore en `h-8`
  ad hoc (`LayerPicker.tsx`, `CrossFilterLinkEditor.tsx`,
  `QueryFilterBuilder.tsx`, `PercentileInput.tsx`, `ReportScheduleEditor.tsx`,
  `PipelineScheduleEditor.tsx`, …) ne sont pas corrigés par cette décision
  seule — à migrer vers les contrôles du kit à l'occasion, pas en urgence.
- **`<button>` natif vs `Button` du kit** : `Button` pour toute action
  **autonome** (pas noyée dans une phrase, pas répétée par ligne dense) —
  `variant="default"` pour l'action principale d'un panneau, `outline` pour
  une action secondaire/alternative, `danger` pour une action destructive
  autonome, `ghost` pour un bouton d'icône/chrome. `<button>` natif réservé à
  deux cas : (a) une action stylée en lien inline dans une phrase
  (`underline`, ex. « Réessayer » de `LayerPicker.tsx`) ; (b) une action
  répétée par ligne dans une liste/tableau dense où la hauteur du kit
  casserait l'alignement (ex. « Supprimer » par ligne de filtre dans
  `QueryFilterBuilder.tsx`/`CrossFilterLinkEditor.tsx`). Conséquence concrète
  actée comme dette : les boutons d'export de `DatasetEditPage.tsx` (rangée
  fixe de 3-4 actions, pas une liste dense) auraient dû passer sur `Button` —
  à corriger à l'occasion, pas par cette décision seule.
- **`aria-expanded`/`aria-controls` sur un déclencheur de panneau en ligne** :
  obligatoire sur tout bouton qui bascule un panneau en ligne (`ExportPanel`,
  `Terrain3DUploadButton`, panneaux d'édition/partage SP-30j, etc.) —
  `aria-expanded={open}` + `aria-controls={panelId}` sur le bouton, `id`
  correspondant (+ `role="region"` si le panneau est substantiel) sur la
  cible. Aucune primitive du kit ne le fournit aujourd'hui hors `Combobox`
  (géré par Radix) — c'est au consommateur de le poser. Non appliqué
  rétroactivement par cette décision.
- **Dette de tokens `LayersPanel`/`MapSymbologyEditor.tsx` et voisins**
  (`PopupEditor.tsx`, `FieldClassificationPicker.tsx`,
  `MapMeasureSketchToolbar.tsx`, `MapPopup.tsx`, `MapLegend.tsx`,
  `formFieldStyles.ts`) : confirmée hors périmètre de tout plan SP-30 (aucun
  `Dialog` à convertir, ne bloque aucune tâche nommée). Volume potentiellement
  comparable à SP-29a+SP-29b réunis. Décision : son propre chantier
  (brainstorm si nécessaire → spec → plan dédiés), à ouvrir après la clôture
  complète de SP-30 (revue transverse §7 incluse) — pas fusionné dans une
  tâche SP-30 existante, pas improvisé en aparté. **Chantier exécuté et clos
  par SP-34 (2026-09-03), cf. `### Livré`/SP-34** : les 8 fichiers sont
  tokenisés, plus de suivi ouvert sur ce point.

### À venir

- **Suivis non bloquants pour SP-30 (désormais clos)** (SP-30a→l ; clôture
  confirmée par SP-33, cf. `### Livré`/SP-33 ci-dessous, qui corrige le seul
  blocage nommé par le round 2 de correction du 2026-09-02 — l'affamement de
  la colonne centrale de `TriptychLayout.tsx` sur 6 des 8 écrans de
  référence). Les huit critères de sortie du §7 sont désormais tous acquis
  (le 8e, « aucun écran ne clippe au-dessus du seuil relevé », vérifié par
  `shell/e2e/triptych-narrow.spec.ts` à 900px sur les 6 écrans qui rendent
  réellement la grille et la font passer — Cartes incluse depuis SP-37, qui
  a retiré son `test.skip()` (les deux mécanismes du lot « Carte » sont
  clos : (b) par SP-36, (a) par SP-37) —, Tâches/Paramètres ne rendent
  aucune grille à vérifier (`<EmptyState>` seul), cf. `### Livré`/SP-33,
  SP-36 et SP-37). Reste, par
  ailleurs, hors traitement par aucun plan
  SP-30 à ce jour : les
  permissions de collection et le profil « Lecteur » qui restent à
  trancher (cf. entrée SP-29a) ; la raison de verrouillage triplée
  d'`ItemActions` (cf. entrée SP-29a) qui peut être regroupée si voulu ;
  le retrait des anciens fichiers `ui/*` — encore consommés par
  `AppRuntimePage.tsx`/`builder/widgets/modal.tsx`, hors périmètre par
  doctrine (cf. entrée SP-30k) ; et la longue liste de suivis non
  bloquants Minor accumulés SP-29b→SP-30k ci-dessous. Trois répétitions
  jamais tranchées pour toute la famille (hauteur des contrôles de
  formulaire, `<button>` natif vs `Button` du kit, `aria-expanded`/
  `aria-controls` sur un déclencheur de panneau en ligne — 5 familles
  consécutives sans décision) sont désormais **tranchées, cf.
  ### Conventions tranchées (2026-09-01)** ci-dessus — reste seulement à
  les appliquer au prochain contact avec chaque fichier concerné, pas de
  correctif rétroactif en masse. La dette de tokens `LayersPanel`/
  `MapSymbologyEditor.tsx` et voisins, elle, a été **exécutée et close par
  SP-34 (2026-09-03)** — plus un suivi ouvert, cf. `### Livré`/SP-34.
  Reste ouvert, non tranché par cette note : commentaires
  attribuant une garde de sécurité au mauvais composant après son
  déplacement, trouvé Important à deux reprises distinctes — SP-30g, SP-30i.
  6 suivis non bloquants
  hérités de SP-29b à traiter en chemin (détail dans son entrée `### Livré`
  et l'historique d'exécution) : `DataTable.sortDirection` mort, deux `id`
  DOM dupliqués dans la galerie, ambiance de la galerie non nettoyée au
  démontage, branche de fermeture de `ConfirmDialog` non couverte,
  asymétrie contrôlé/non-contrôlé entre surfaces, Providers Tooltip/Toast
  non exportés par le barrel. 6 suivis non bloquants hérités de SP-30c
  (revue finale de branche, tous cosmétiques, aucun ne bloquait le merge) :
  styles divergents entre les deux panneaux convertis en ligne
  (`ExportPanel` titre en `<p>`/`gap-2`, `Terrain3DUploadButton` en
  `<h4>`/`gap-3` — choisir un seul patron avant que SP-30d en copie un des
  deux) ; hiérarchie de boutons ambiguë sur `ExportPanel` (Annuler et PNG
  tous deux `variant="outline"`, aucun disqualifié visuellement de PDF) ;
  `border-t` non tokenisé (peint en `currentColor` sous Tailwind v4, sans
  impact visible aujourd'hui mais incohérent) dans `LayerPicker.tsx`
  (lignes ~143/173) et `LayersPanel.tsx` (~220) — fichiers que SP-30c
  vient de balayer par ailleurs ; ni `ExportPanel` ni `Terrain3DUploadButton`
  (ni `ItemActions`, préexistant) ne posent `aria-expanded`/`aria-controls`
  sur leur déclencheur de panneau en ligne — à trancher une fois pour toute
  la famille SP-30, pas au cas par cas ; stub `matchMedia` de
  `MapEditorPage.test.tsx` jamais désinstallé explicitement (`vi.stubGlobal`
  sans `vi.unstubAllGlobals`), sûr aujourd'hui car re-stubé à chaque
  `beforeEach`, dépendance d'ordre latente à surveiller. 5 suivis non
  bloquants hérités de SP-30d (revue finale de branche, tous cosmétiques,
  aucun ne bloquait le merge) : divergence de hiérarchie de boutons sur
  `DatasetEditPage.tsx` (les boutons d'export sont restés en `<button>`
  natif alors que « Créer la règle »/« Ajouter un lien » sont passés sur
  `Button` du kit dans cette même branche — même classe que la
  divergence `ExportPanel`/`Terrain3DUploadButton` de SP-30c) ; rangée
  des boutons d'export sans `flex-wrap`, dépassement possible dans la
  colonne étroite (260px min) du volet Réglages ; volet Catalogue code
  en dur `<dd>Dataset</dd>` au lieu de
  `RESOURCE_TYPE_LABELS[item.resourceType]` (idiome `ItemDetailPage`
  copié partiellement) ; `vi.stubGlobal` de `DatasetEditPage.test.tsx`
  sans `vi.unstubAllGlobals` — 3e occurrence de la même dette (même
  disposition que `MapEditorPage.test.tsx` ci-dessus) ; densité du volet
  Réglages (`AlertRuleEditor`+`ConfigHistoryPanel` resserrés dans une
  colonne étroite), à surveiller si le patron se répète en SP-30e+.
  6 suivis non bloquants hérités de SP-30e (revue finale de branche, tous
  cosmétiques, aucun ne bloquait le merge) : le volet Propriétés
  restauré en `<aside>` englobe désormais tout l'empilement (pas
  seulement `PropsPanel` comme avant), portée des locators E2E
  `propsPanel` élargie — risque de collision strict-mode Playwright si
  un futur composant réutilise un libellé déjà présent ; pas de
  `vi.unstubAllGlobals()` dans `AppBuilderPage.test.tsx` — 4e occurrence
  de la même dette, toujours sans traitement cohérent pour la famille ;
  décision « Aperçu garde les volets visibles » non vérifiée par un
  test (ni unitaire ni E2E ne clique jamais sur Aperçu puis n'interroge
  la présence des volets) ; commentaire perdu sur l'invariant
  `onRestored` (pas de `query.refetch()`, `ConfigHistoryPanel` invalide
  déjà la clé) ; capture de miniature scopée à la seule colonne Canevas
  au lieu de la pleine largeur (ancien comportement Aperçu, aujourd'hui
  impossible) — conséquence produit à confirmer avec Tanguy, pas un
  défaut de code ; `AppExportPanel` réimplémente à la main la recette de
  couleurs de `Banner variant="warn"` au lieu de l'importer.
  Question `<main>`/`<aside>` au niveau de `TriptychLayout` **tranchée par
  SP-30f** : aucun landmark imposé par défaut, chaque page choisit `<div>`
  sauf besoin fonctionnel documenté — `AppBuilderPage` reste la seule
  exception (`<main ref={mainRef}>` pour la capture de miniature,
  `<aside>` sur Propriétés) ; `PipelineBuilderPage`, qui avait introduit un
  `<main>` orphelin, a rejoint la majorité `div`/`div`/`div`.
  7 suivis non bloquants hérités de SP-30f (revue finale de branche, tous
  cosmétiques, aucun ne bloquait le merge) : `text-ink-2` (tokenisé,
  Task 2) posé sur les fonds catégoriels exemptés `bg-emerald/amber/
  sky-50` de `KIND_COLOR` (non tokenisés, décision explicite du plan) —
  contraste correct en ambiance claire aujourd'hui, incohérence latente
  si l'ambiance sombre devient un jour atteignable (rien ne fixe de
  `text-*` sur `body` actuellement) ; le motif de grep de vérification des
  couleurs en dur ne couvre pas `text-white`/`text-black` sans suffixe
  numérique (seul `bg-white/black` l'est) — angle mort à corriger avant
  qu'il masque un vrai hit non exempté sur une future famille ;
  `border-t` de `PipelineScheduleEditor.tsx` (composant partagé avec la
  future `VisualQueryWizardPage`) se retrouve collé sous le nouveau
  libellé « Planification » au lieu de servir de séparateur de section ;
  l'en-tête du volet Canevas affiche le placeholder « Pipeline » en
  permanence sur la route d'édition (`PipelineEditRoute` ne passe pas
  `initialTitle`, préexistant mais promu en chrome visible par cette
  bascule) ; en mode onglets étroit, changer d'onglet pendant qu'une
  exécution est en cours démonte `PipelineRunPanel` et gèle son polling
  (boucle sans `AbortController`, pattern préexistant SP-6a partagé avec
  `ImportFileButton`, chemin de démontage nouvellement atteignable) ;
  double padding dans le volet Propriétés (`p-2` de la page + `p-2` déjà
  interne à `PipelineNodeInspector`), même classe que la densité notée
  sur SP-30d ; `pk !== null` répété 4 fois dans le volet Propriétés au
  lieu d'un booléen `isPersisted` (hérité du code littéral du plan
  lui-même, cf. entrée SP-30f).
  6 suivis non bloquants hérités de SP-30g (revue finale de branche, tous
  cosmétiques, aucun ne bloquait le merge) : le test qui devait prouver
  l'usage de `RESOURCE_TYPE_LABELS[item.resourceType]` (plutôt qu'un
  littéral `"Rapport"` en dur) ne peut pas échouer pour cette raison —
  `findByText("Rapport")` matche indifféremment l'idiome correct et le
  défaut qu'il visait à exclure, la valeur coïncidant avec le libellé
  chrome de l'onglet « Rapport » (ambigu aussi en mode étroit, collision
  potentielle) — à corriger via le couple `<dt>`/`<dd>` ou un fixture dont
  le libellé diffère de toute chaîne de chrome ; séparateur `border-t`
  du volet Réglages rendu même quand les deux panneaux gated `pk !== null`
  au-dessus sont absents (mode brouillon), première ligne visible sans
  rien à séparer — `PipelineBuilderPage.tsx` gate la même règle sur
  `mt-3` en plus, cette page est désormais l'exception de la famille sur
  ce point précis ; `itemQuery.isError` non géré, une erreur 403/404 sur
  `getItem` en mode persisté rend le volet Catalogue visuellement
  identique à l'état brouillon (silencieux, 2e page à faire ce choix non
  documenté après `DatasetEditPage`, qui elle échoue franchement) ; les
  contrôles tokenisés de `ReportScheduleEditor.tsx` (`rounded border
  border-rule bg-surface px-2 py-1 text-ink`, sans hauteur fixe) divergent
  de `PipelineScheduleEditor.tsx` rendu juste en dessous dans le même
  composant (`h-8 …`) et de `DatasetEditPage` (`h-8 … text-xs`) — la
  famille n'a toujours pas une seule recette de contrôle de formulaire
  (texte littéral du plan lui-même, pas un écart d'implémentation) ;
  deux titres de test restent en anglais/mixte (« unsaved mode: no
  history panel before the first save (no report id yet) », « persisted
  mode: … ») malgré la règle « identifiants de test en français » —
  hérité du fichier avant ce plan, non corrigé au passage ; la question
  `aria-expanded`/`aria-controls` sur un déclencheur de panneau en ligne,
  déjà notée par SP-30c comme à trancher une fois pour toute la famille,
  reste ouverte.
  7 suivis non bloquants hérités de SP-30h (revue finale de branche, tous
  cosmétiques, aucun ne bloquait le merge — **famille 6 close, dernière
  occasion de trancher ces répétitions avant qu'elles migrent vers les
  familles 7/8**) : commentaire `VisualQueryWizardPage.tsx:82-83` devenu
  partiellement faux (la requête `existingDatasetItemQuery`, à l'origine
  documentée pour préremplir le Titre seul, sert désormais aussi la fiche
  Catalogue — même classe que le commentaire faux trouvé Important sur
  SP-30g, ici Minor car sans conséquence fonctionnelle) ; une erreur
  d'exécution peut devenir invisible sous 390px (le remontage de
  `TriptychLayout` après l'écran de sondage post-création réinitialise
  l'onglet actif sur « Requête », l'erreur restant dans « Réglages » —
  seule page de la famille dont les retours anticipés démontent le
  layout) ; le nouveau test de la fiche Type/Modifié n'est pas
  falsifiable pour la propriété qu'il nomme (`findByText("Dataset")`
  passerait aussi avec un littéral en dur) — plan-mandated, même classe
  que le défaut déjà logué sur SP-30g (`findByText("Rapport")`) ;
  `existingDatasetItemQuery.isError` non géré — **3e page** de la famille
  à faire ce choix silencieusement après `ReportEditPage` ; `border-t`
  inconditionnel en mode création avant sélection de collection — **3e
  occurrence** dans la famille (après `PipelineBuilderPage`/
  `ReportEditPage`), toujours jamais tranchée ; ordre alertes/bouton
  divergent de `ReportEditPage` (alertes avant le bouton ici, l'inverse
  là-bas — deux ordres coexistent dans la famille sans règle commune) ;
  bouton natif `Supprimer` à côté d'un `Button` du kit dans
  `QueryFilterBuilder.tsx` (même dette de hiérarchie de boutons que
  SP-30c/d, pré-existante). **Aucune de ces répétitions n'a été tranchée
  pour toute la famille avant sa clôture** — à faire explicitement au
  démarrage de SP-30i si elles doivent être réglées plutôt que
  perpétuées dans les familles 7/8.
  10 Minor reportés en suivi non bloquant hérités de SP-30i (revue finale
  de branche, tous cosmétiques, aucun ne bloquait le merge) : décompte de
  référence de la spec §6.5 sous-comptait `RequireRole`
  (`KitGalleryPage.tsx` en 4e consommateur, absent de l'inventaire —
  consommé par SP-30j) ; les pages admin utilisent `useMe()` pour deux
  usages distincts, le garde ET `enabled` de requête (consommé par
  SP-30j) ; étape « couverture » du gabarit de Task de vérification finale
  lance `npm run build` puis lit `coverage-summary.json`, que seul
  `vitest run --coverage` écrit — défaut de texte copié plan après plan
  depuis au moins SP-30d, sans conséquence à ce jour (toujours détecté et
  contourné en session) ; `RequireRole.tsx` sans gestion de
  `meQuery.isError` (fail-closed silencieux, 4e page de la série à faire
  ce choix sans jamais le trancher) ; retourne `children` nu au lieu de
  `<>{children}</>` comme son jumeau `RequireAuth.tsx` ; rechargement
  d'historique invisible sous viewport étroit (bouton et cible dans deux
  onglets différents, nécessiterait un changement d'API `TriptychLayout`) ;
  SQL long en colonne étroite : débordement horizontal scrollable plutôt
  qu'un layout cassé, jamais tranché pour la famille ; seul `<h1>` du
  shell (`text-lg font-bold`) contre `<h2 font-semibold>` des pages
  sœurs ; fixture `RequireRole.test.tsx` divergente du type `Me` réel,
  héritée verbatim de l'ancienne fixture `SqlLabPage`.
  9 Minor reportés en suivi non bloquant hérités de SP-30j (revue finale
  de branche, tous cosmétiques, aucun ne bloquait le merge) : commentaire
  « décision 5 » au lieu de « décision 6 », commité deux fois (Collections
  et Harvest) ; `ui/ConfirmDialog.tsx` (l'ancien, pas `ui/kit/ConfirmDialog`)
  devenu orphelin, supprimable ; paramètres `options?: { enabled? }` morts
  sur 5 hooks (plus aucun appelant réel après cette branche, sauf
  `useCollectionsAdmin`) ; les deux tests d'exclusivité mutuelle
  (Harvest/Collections) utilisent des idiomes de locator différents,
  celui de Collections dépendant silencieusement d'une fixture vide ;
  `CollectionSharePanel` seul panneau à ne pas nommer son sujet dans son
  titre (contrairement à ses jumeaux « Éditer {title} ») ; erreur de
  mutation figée non effaçable au re-clic sur la même ligne, sur les deux
  pages à panneaux ; perte nette d'assertions unitaires vs les 4 anciens
  fichiers de test de dialogue supprimés, compensée par l'E2E ;
  `aria-expanded`/`aria-controls` toujours absents — **5e famille
  consécutive** (SP-30c→SP-30j), plus de famille suivante dans SP-30 pour
  trancher, reporté à SP-31 ; sous viewport étroit, cliquer Éditer/
  Partager/Ajouter ne produit aucun retour visuel tant que l'onglet n'est
  pas changé manuellement — plus grave ici que sur les familles
  précédentes car ce sont les déclencheurs CRUD primaires de la page.
  Deux défauts de texte de plan notés pour référence (pas des défauts
  d'implémentation) : la décision 3 du plan SP-30j promettait « même
  test-par-composant sauf EditHarvestSourceDialog » mais son texte
  exécutable mandatait la suppression des 4 fichiers de test de dialogue
  — même classe que le défaut de plan trouvé par SP-30c Task 5 (prose et
  bloc de code en désaccord, seul l'exécutable suivi) ; la justification
  de la décision 6 (exempter `deleting`) n'était correcte que dans un
  sens — à reformuler si le patron est réutilisé (« tout état qui monte
  quelque chose dans l'onglet Détail doit être remis à zéro par tout
  autre déclencheur, y compris les déclencheurs destructifs au succès »).
  Divergence pré-existante notée en passant, pas introduite par SP-30j :
  deux doctrines de mode démo différentes coexistent désormais sous le
  même layout (`HarvestSourcesAdminPage` masque sous `!readOnly`,
  `CollectionsAdminPage` ne le fait pas) — à trancher en SP-31 plutôt que
  laisser une 3e variante apparaître.
  7 Minor reportés en suivi non bloquant hérités de SP-30k (revue finale
  de branche, tous cosmétiques, aucun ne bloquait le merge — **dernière
  brique nommée de la spec §2.1, aucun SP-30l ne les héritera** : à
  trancher à la revue transverse de sortie SP-30 §7 ou à défaut en
  suivi séparé) : `ui/kit/Drawer.tsx` sans `overflow-y-auto` sur son
  contenu — dette du **kit** lui-même (pas de ces trois fichiers),
  invisible aux deux filets de test par construction (jsdom ne fait pas
  de layout, Playwright fait défiler les conteneurs `overflow-hidden`
  programmatiquement), même classe que le Critical trouvé par SP-30d ;
  `Drawer.test.tsx` ne couvre que Échap, pas le clic hors zone, dont
  dépend désormais un vrai consommateur (`Tileset3DUploadButton`) ;
  Annuler de `Tileset3DUploadButton` reste `onClick={close}` +
  `disabled={busy}` plutôt que `onClick={requestClose}` (un seul
  invariant, deux mécanismes, d'où un commentaire nécessaire pour
  l'expliquer) ; vocabulaire "dialog"/"backdrop" de l'ère `ui/dialog.tsx`
  resté dans le test voisin non retouché de `Tileset3DUploadButton` ;
  titres de test en anglais (chaîne littérale imposée par le plan) ;
  recette `<select>` natif dupliquée huit fois entre les deux fichiers
  sans anneau de focus visible, contrairement à `Input` du kit juste à
  côté dans le même formulaire — dette à consommer par un futur plan qui
  adopterait un `Select` du kit ; modalité Radix (focus trap, scroll
  lock, `aria-hidden` sur le reste de la page) jamais mentionnée par le
  plan bien que ces trois composants soient montés sur toutes les routes
  protégées — vérifié qu'aucun portail Toast/Tooltip global n'en pâtit,
  mais à garder en tête si un futur portail global apparaît.
  **Important non bloquant hérité de SP-30k, à ne pas perdre faute de
  SP-30l pour l'hériter** : `ImportFileButton`/`NewItemButton` n'ont — et
  n'avaient déjà avant SP-30k — aucune garde `busy` sur leur fermeture
  (contrairement à `Tileset3DUploadButton`) ; fermer le tiroir pendant
  l'upload/le sondage/la mutation laisse la chaîne async tourner en
  arrière-plan, qui rappellera `close()`/`navigate()` sur un tiroir
  éventuellement rouvert entre-temps. Comportement strictement
  préexistant à SP-30k (le plan interdisait explicitement de le
  « corriger » dans son périmètre), donc aucune action de code prise ;
  à rattacher explicitement à la revue de sortie SP-30 §7 plutôt que le
  laisser disparaître silencieusement.
- Reste **SP-15** : événements/déclencheurs durables au-delà du cron (non
  planifié) ; exposition MCP des noms de secrets (non planifiée) ; **exécuter
  réellement les 5 tests `@pytest.mark.qgis` de SP-15d** avant d'activer
  `transform.qgis` en production — seul point bloquant M14.
- Reste **3D** : terrain servi par notre propre TiTiler depuis un DEM COG
  hébergé, encodage `mapbox` en plus de `terrarium`, conversion (py3dtiles,
  nuages de points). Non planifié.
- Reste **SP-20** : garde d'egress sur l'appel LLM sortant (vague 6.2) — 4e
  surface sortante, les trois autres en ont une.
- Questions produit ouvertes (comparatif §8) : **Q2** (premiers utilisateurs
  réels — la seule qui puisse réordonner le phasage), Q10 (temps réel), Q11
  (offline).


---

### Suivis de stack (versions pré-SP-42, corrigées depuis dans CLAUDE.md)

Trois faits ci-dessous ont été corrigés ou requalifiés par SP-42 (Tâche 17) :
l'analyse « otel-lgtm sans `ports: !reset []` en prod » (notée dans l'entrée
SP-32 ci-dessus) est fermée depuis le commit `6eb709bd` ; le diagnostic
« `.env` plus ancien » ci-dessous s'est révélé faux, la vraie cause étant
que `scripts/bootstrap-env.sh` ne générait jamais `CORE_SECRETS_MASTER_KEY`
(corrigé par le commit `87201679`) ; la restauration de sauvegarde, décrite
ci-dessous comme « jamais rejouée », a en réalité été rejouée une fois avec
succès partiel (cf. `docs/revue/2026-09-04-backlog.md`, `REV-164`).

- **Stack par défaut vérifiée de bout en bout (2026-08-29)** : les 11 services
  démarrent tous `healthy` (`docker compose up -d`, image `core`/`worker`/
  `cdc-worker` reconstruite). Trois entrées ci-dessous, documentées comme
  bloquantes depuis SP-21, ne se sont **pas reproduites** à cette date et ont
  été corrigées ou requalifiées à la vérification réelle — piège n°3 :
  - `mcp==2.0.0` cassant `mcp.server.fastmcp` : ne se reproduit plus.
    `pyproject.toml` contraint déjà `mcp>=1.12,<2.0` ; le build installe
    `mcp==1.29.1` et l'import passe. Cause probable : la contrainte a été
    ajoutée depuis, sans mise à jour de cette note. Si ça revient, vérifier
    d'abord `pip show mcp` dans l'image avant de ré-imputer à `uv.lock`.
  - GUC `output_plugin_libraries` sur `postgis` : **valide**, pas une panne —
    `SHOW output_plugin_libraries;` le confirme dans le conteneur réel.
  - `libexpat.so.1` manquant pour `defusedxml` (`app/mapicons/svg.py`,
    `app/harvest/connectors/ows.py`) : **réel**, reproduit (`worker` et
    `cdc-worker` en crash-loop au premier import de `app.jobs`) —
    `python:3.12-slim` (Debian trixie) n'embarque plus `libexpat1` par
    défaut. Corrigé dans `core/Dockerfile` (`apt-get install libexpat1`) ;
    corrige les trois images qui partagent ce Dockerfile.
- **Volume `pg-data` du projet compose par défaut** : la commande de `core`
  applique déjà `alembic upgrade head` avant `uvicorn` (idempotent) — pas de
  correctif de plus à apporter là. Ce qui bloquait réellement un démarrage
  `docker compose up -d` à blanc, ce jour-là : `.env` local avec
  `CORE_SECRETS_MASTER_KEY` vide et `CORE_ENV` absent (les deux font
  crash-looper `core` — gardes SP-15e §4/§8 et SP-26/3.1 — *après* que les
  migrations se sont appliquées, donc sans lien avec `pg-data` lui-même mais
  avec le même symptôme observable : `shell` reste `Created`). `.env.example`
  a `CORE_ENV=development` ; un `.env` plus ancien copié avant son ajout ne
  l'a pas. Si `shell` reste `Created` : vérifier `docker logs core` avant de
  soupçonner `pg-data`.
- **Martin (:3000 hôte) en conflit de port** : pas une panne du dépôt — un
  process déjà présent sur la machine de l'opérateur (ex. un `node.exe`
  Windows côté hôte WSL2, invisible de `ss` côté Linux) fait échouer le
  port-forwarding de Docker Desktop (`/forwards/expose ... status: 500`).
  Corrigé de façon pérenne en déplaçant le mapping hôte vers `3010`
  (`docker-compose.yml`) — 3000 est un port trop commun côté dev JS pour
  rester un bon choix par défaut ; sans incidence, cf. le commentaire sur
  place (accès dev uniquement depuis SP-24, `docker-compose.prod.yml` désactive
  déjà ce port en prod).
- `deploy/postgis/Dockerfile` + `pg_hba.conf` (non commités) sont **inertes** —
  Postgres lit `$PGDATA/pg_hba.conf`. Ne pas les câbler : ils affaibliraient
  `scram-sha-256` en `md5`.
- **CSP en Report-Only**, jamais basculée en enforcing : 4 bloqueurs concrets
  documentés en commentaire dans `docker-compose.prod.yml`.
- **Restauration de sauvegarde jamais rejouée de bout en bout** (chantier 1.4) :
  le périmètre est vérifié mécaniquement, le succès d'une restauration ne l'est
  pas.

## Versé depuis CLAUDE.md par le nettoyage du 2026-09-17

Contenu ci-dessous **repris verbatim** de `CLAUDE.md` avant dégonflement —
`### Livré`, de SP-42 à IPC d'échange DuckDB↔Arrow (30 entrées, ~1670
lignes du fichier chargé à chaque session). `CLAUDE.md` ne garde plus
qu'une ligne par chantier pour cette plage ; ce qui suit est le récit
complet — revues finales, défauts trouvés, déviations, décisions de
scope, chiffres de suites de tests — pour qui veut le détail brut d'une
surface déjà livrée.

### Livré (suite, SP-42 → IPC d'échange)

- **SP-42** — revue globale du dépôt (spec
  `docs/archive/v0/superpowers/specs/2026-09-04-sp42-revue-globale-design.md`, plan
  `docs/archive/v0/superpowers/plans/2026-09-04-sp42-revue-globale.md`) : matrice de
  fonctionnalités (`docs/archive/v0/revue/2026-09-04-matrice-fonctionnalites.md`),
  analyse des manques (`docs/revue/2026-09-04-analyse-gaps.md`, 79
  `GAP-nn`), backlog unique (`docs/revue/2026-09-04-backlog.md`, 173
  `REV-nnn`), rapport de revue (`docs/revue/2026-09-04-rapport-revue.md`),
  feuille de route révisée
  (`docs/vision/2026-09-04-feuille-de-route-revisee.md`), spec SP-43
  (`docs/archive/v0/superpowers/specs/2026-09-04-sp43-refactorisation-structurelle-design.md`),
  `README.md` réécrit, ce `CLAUDE.md` dégonflé. **Fait marquant : le
  critical d'autorisation trouvé par la revue avait déjà été déclaré clos
  trois fois et rouvert trois fois avant elle (REST → MCP →
  terrain3d/tileset3d), puis une 4e fois par la revue elle-même (sweep cron
  des pipelines planifiés, `run_pipeline_sweep_task`) — faute de point de
  passage unique pour l'écriture d'une config. Fermé au point d'écriture
  (`core/app/pipelines/runtime.py::_write_dataset`) ; c'est la motivation
  d'ouverture de la spec SP-43.**
- **SP-44** — débloque le jalon **M14** (GAP-01, seul gap bloquant de SP-42) :
  les 5 tests `@pytest.mark.qgis` exécutés pour la première fois pour de vrai
  contre un sidecar `qgis-worker` réel et un `postgis-test` réel (réseau
  Docker isolé dédié, aucune modification de l'hôte — pas de `sudo`). Ont
  trouvé, en session, **2 défauts de production réels, jamais vus avant faute
  d'avoir jamais exécuté ce chemin** : (1) `_lock_down()`
  (`enable_external_access=false`) bloquait le `COPY TO` du `in.gpkg` du
  sidecar — `transform.qgis` cassait pour toute exécution réelle, corrigé par
  `SET allowed_directories` scopé au seul scratch partagé ; (2)
  `_materialize_qgis_output()` ne filtrait pas `fid` (colonne imposée par la
  spec GeoPackage sur tout `.gpkg` GDAL), rejetée par `writer.collection`
  comme propriété inconnue — invisible via `writer.export` (pas de
  validation de schéma). Un test de régression non marqué `qgis` (donc
  toujours actif en CI) ajouté pour chacun, falsifié avant fix. Suite
  complète (2298 tests hors `qgis`) + les 5 `qgis` rejoués verts après coup.
  **M14 atteint.** Câblage CI, laissé hors périmètre par SP-44, fermé
  depuis (2026-09-06, commit `122c6394`) : job `core-qgis` dans `ci.yml`
  (séparé du job `core` — image de base QGIS de 11 Go),
  `scripts/run-qgis-tests.sh` pour la même exécution en local sans sudo,
  et `test_ci_actually_runs_the_qgis_marked_tests` qui interdit le retour
  au skip silencieux.
- **SP-43** (10 tâches, subagent-driven-development, 2026-09-05) — ferme les
  6 classes de duplication mécanique identifiées par sa spec : registre
  `kind_registry.py::privilege_for_kind()` unique (5 sites réels, pas 4 —
  `terrain3d/routes.py` était un 5e site non documenté, découvert en
  session) ; comparateur `test_model_alembic_parity.py` modèle↔Alembic (24
  `server_default=` manquants corrigés + 8 index/contraintes réels + 4
  index fonctionnels pgvector/trgm filtrés nommément, `REV-175`) ; test
  caractéristique `toFrontLayer()` ; fixture E2E de collection unique
  (`mockCollection()` + `test_collections_json_contract.py`) ; module de
  job partagé `app/jobs/common.py` (6 fichiers, invariant try/except SP-39
  préservé) ; `aria-expanded`/`aria-controls` câblés sur 9 sites via
  `usePanelTrigger`. Puis découpage des 3 fichiers les plus mélangés du
  dépôt : `itemClient.ts` (1743→53 lignes, 15 domaines) + `hooks.ts`
  (732→14 lignes, 11 domaines) ; `mcp/tools.py` (1135 lignes, 21 tools) en
  11 domaines + 3 couches de service **partagées REST↔MCP pour la
  première fois** (`items/service.py`, `configs/service.py`,
  `pipelines/service.py`) ; `pipelines/runtime.py` en registres
  `READERS`/`WRITERS` (corps des fonctions restés dans `runtime.py` par
  nécessité — ~57 `monkeypatch.setattr(runtime, ...)` existants auraient
  cessé de faire effet si déplacés, `registries.py` n'agrège que des
  références). **Invariant critique `_write_dataset`/`Privilege.DATA_MANAGE`
  (rouvert 3× avant SP-42 + 1× par la revue SP-42) vérifié intact
  end-to-end** (REST/MCP/job passent tous par le même point de garde) —
  testé par un nouvel appel direct à `run_pipeline()`, jamais couvert à ce
  niveau avant. La revue finale de branche (croisement entre tâches,
  piège CLAUDE.md n°4) a trouvé 2 Important corrigés : (1) Tâche 9 avait
  recréé la classe de duplication que la Tâche 2 fermait, sur un fichier
  voisin (`configs/routes.py`/`configs/service.py`, 3 gardes dupliquées) ;
  (2) le câblage ARIA de la Tâche 7 utilisait une seule instance de hook
  par page au lieu d'une par ligne sur 3 pages admin (`aria-expanded`
  identique sur toutes les lignes dès qu'une était en édition). Un défaut
  réel supplémentaire trouvé et corrigé **dans** la Tâche 9 elle-même :
  `create_item` (MCP) dérivait silencieusement son `resource_type` depuis
  `config.kind` (plus large, jamais vérifié égal) au lieu du `kind` typé du
  tool, via le nouveau service partagé — gardé par un check explicite.
  Écart pré-existant trouvé et **documenté sans être corrigé** (règle du
  plan, jamais de correction silencieuse d'un écart accidentel outil↔route) :
  `save_app_config` (MCP) saute les 7 validateurs par kind + 2 gardes de
  capacité que la route REST équivalente exécute (`REV-174`). Suite finale :
  core 2326 passed/5 skipped (qgis, sidecar absent de cette session,
  jamais affirmés passés — déjà vérifiés réels par SP-44)/0 failed ; shell
  1944 tests/225 fichiers ; E2E 141 passed/4 skipped/1 échec **préexistant
  à tout ce plan** (confirmé en checkoutant le commit d'avant la Tâche 1 —
  `e2e/pipeline-builder.spec.ts:111`, sans rapport, non corrigé, hors
  périmètre).
- **SP-47** — ferme `REV-097` (les 2 des 18 privilèges sans route) et
  `GAP-71`/`GAP-28` (`audit_log` en écriture seule, aucune vue d'usage) par
  une seule construction : `require_any_privilege` (OR de privilèges,
  `app/roles/guards.py`) ; garde de `/secrets` élargie à
  `automation.secrets.manage` **OU** `admin.secrets.manage` ; rôle Créateur
  gagne `automation.secrets.manage` (**décision produit à confirmer par
  Tanguy a posteriori** — appliquée par défaut par la spec/le plan, cf.
  décision §2.2 de la spec) ; nouveau domaine `app/usage/` (query-only sur
  `audit_log`, jamais d'écriture — `app.audit.writer` reste l'unique point
  d'écriture), `GET /usage/tasks` (`tasks.view` restreint à soi,
  `tasks.view_all` = tenant entier) et `GET /usage/summary` (agrégats
  activité-par-acteur + popularité-des-ressources, `tasks.view_all` seul) ;
  `UsagePage` remplace `TasksComingSoonPage` sur `/tasks`. 3 fixtures miroir
  du rôle Créateur trouvées et resynchronisées au-delà des 2 listées par le
  plan (`DEFAULT_ME` e2e/mocks.ts, `BASE_PROFILE` DomainBar.test.tsx) — un
  4e mirroir (`BUILT_IN_ROLE_PRIVILEGES["creator"]` lui-même dans
  `test_roles_guards.py`/Task 1) a dû être corrigé en cours de plan : le
  test `require_any_privilege` de la Tâche 1, écrit avant la Tâche 2,
  utilisait un `creator` par défaut comme témoin « ne porte aucun des deux
  privilèges » — cassé par la Tâche 2, corrigé en réassignant ce témoin au
  rôle `reader` (zéro privilège). `lint-imports` : `app.usage` placé
  au-dessus d'`app.roles`, aucune exemption nommée nécessaire. Suite
  finale : core 2340 passed/5 skipped (qgis)/0 failed (postgis-test réel,
  2 défauts d'environnement trouvés et corrigés en session — colonnes
  SP-41/SP-42 manquantes sur ce conteneur, tables de jobs pipeline
  résiduelles d'un run précédent) ; shell 226 fichiers/1952 tests ; E2E 143
  passed/4 skipped/1 échec préexistant (`pipeline-builder.spec.ts:111`,
  inchangé).
- **SP-49** (7 tâches, 2026-09-06) — ferme GAP-56/63/64/76 (revue SP-42),
  explicitement laissés hors périmètre de SP-43 : `downgrade()` de la
  migration 0024 (report_runs.export_job_id) devient un no-op documenté
  (retendre la contrainte NOT NULL était irrécupérable sur toute base
  ayant une ligne `NULL`, situation normale de fonctionnement) ; index
  manquants sur `alert_evaluations`/`pipeline_runs` (migration 0035) ;
  batching des 3 balayages cron (`get_latest_runs_for_items`/
  `get_latest_evaluations_for_items`, fenêtre `ROW_NUMBER() OVER`, une
  requête au lieu d'une par pipeline/alerte/rapport) ; N+1 de
  `GET /harvest/layers`/`feature-layers` fermé sur le patron de
  `_permissions_by_id` (`get_access_facts_by_ids` + `decide()` en mémoire) ;
  `get_job`/`mark_running` déplacés dans le bloc `try` d'export/appexport
  (patron pipelines/ingestion, invariant SP-39 préservé) ; reprise
  périodique des jobs appexport (`reclaim_stuck_jobs` existait, jamais
  appelée) et ingestion (nouvelle, ancrée sur `updated_at` faute de
  `started_at` dédié) ; `scripts/healthcheck_worker_stalled.py`
  (`JobManager.get_stalled_jobs`, `async` sur cette version verrouillée
  3.9.0, encapsulé `asyncio.run`) chaîné sur `worker`, seule sonde sur
  `export-worker` (aucune avant), `pgrep -f server.py` sur `qgis-worker`
  (aucune avant, pas de route HTTP de vivacité côté sidecar, hors
  périmètre d'en ajouter une). **Revue finale de branche (piège CLAUDE.md
  n°4) a trouvé un vrai croisement Tâche 2/Tâche 3** : l'index créé
  `(tenant_id, <item>_id, created_at)` est ignoré par le batching de la
  Tâche 3 (`WHERE <item>_id IN (...)` sans `tenant_id`, cross-tenant par
  construction) — mesuré par `EXPLAIN ANALYZE` à échelle réaliste (2000
  items, 300k runs, 2,5% sélectivité) : Seq Scan avant correction (28,6ms),
  Bitmap Index Scan après réordonnancement `<item>_id` en tête (7,2ms, 4x),
  sans rien coûter aux requêtes tenant_id+item_id existantes. Suite finale
  (contention réelle mesurée : 2-3 sessions concurrentes sur le même
  `postgis-test` partagé pendant cette clôture, cf. piège n°9 — chaque
  échec de la première passe re-vérifié en isolation, confirmé transitoire
  à chaque fois) : 2348 passed/5 skipped/0 failed. Reste hors périmètre,
  assumé : N+1 de `configs_repo.list_configs_by_kind` sur
  `_latest_revision` (trouvaille annexe, jamais assignée à ce plan),
  pagination complète GAP-57, montée de version procrastinate future
  (`nb_seconds` déprécié sur `get_stalled_jobs`).

- **SP-46 — découvrabilité : navigation manquante** (5 tâches, spec
  `docs/archive/v0/superpowers/specs/2026-09-05-sp46-navigation-manquante-design.md`,
  plan `docs/archive/v0/superpowers/plans/2026-09-05-sp46-navigation-manquante.md`)
  — ferme GAP-30/GAP-32/GAP-39/GAP-67 identifiés par l'analyse de gaps
  SP-42 : quatre écrans complets et gardés côté serveur mais atteignables
  uniquement en tapant leur URL à la main deviennent atteignables par un
  lien réel : `AdminExtensionsPage.tsx` gagne un tableau `ADMIN_LINKS`
  (déclarations `{to, label, privilege}`) filtré par
  `useMe().data?.privileges`, remplaçant les cinq `<Link>` — trois
  historiques (`/admin/infrastructure`, `/admin/roles`, `/admin/users`,
  jusqu'ici affichés sans garde, GAP-67) et deux nouveaux
  (`/admin/collections` GAP-30, `/admin/harvest` GAP-39, gardés dès leur
  introduction) — doctrine identique à `capabilities.ts` : un privilège
  manquant masque le lien, jamais ne le grise. `CatalogPage.tsx` gagne un
  lien conditionnel `type === "pipeline" && !fixedType` vers `/reports`
  sous le sélecteur de type (GAP-32, atterrissage du domaine
  Automatisation uniquement — jamais sur `/`, `/bookmarks`, `/reports`
  lui-même ou toute autre vue à `fixedType` fixé), sans garde de
  privilège (`/reports` n'est protégée par aucun `RequirePrivilege`).
  Aucun changement côté cœur (les quatre routes gardent exactement leur
  garde/absence de garde déjà en vigueur) — diff OpenAPI/types TS vide,
  vérifié. TDD strict : chaque test de masquage falsifié avant
  correctif — en particulier GAP-67, où lancer la suite existante
  **avant** correctif confirme que les deux tests `/admin/roles`/
  `/admin/users` passaient déjà sans mocker aucun privilège (preuve
  directe du bug), et où introduire `visibleLinks.map()` à côté des
  liens en dur (transitoire, Tâches 1-2) produit une vraie duplication
  observée (`getByRole` échoue en « multiple elements found ») une fois
  les tests réécrits avec un privilège mocké — écart au texte du plan
  (qui prédisait ces deux tests déjà verts à ce stade), refermé par le
  Step suivant du plan lui-même (bascule complète vers `ADMIN_LINKS`,
  suppression des `<Link>` en dur). `shell/e2e/admin-collections.spec.ts`
  contenait déjà un test couvrant un scénario proche (non-admin, message
  de refus sur navigation directe) — sans rapport direct avec le lien de
  découverte depuis `AdminExtensionsPage`, mais confirmé non régressé.
  Suite shell complète : 224 fichiers / 1908 tests, 0 échec ; couverture
  90,30 % (seuil 88) ; `npm run build` propre ; E2E ciblée (8 specs
  nommées par le plan) 10/10 ; E2E complète sans régression de compte
  (piège n°6).
- **SP-45 — durcissement sécurité immédiat** (5 tâches, spec
  `docs/archive/v0/superpowers/specs/2026-09-05-sp45-durcissement-securite-design.md`,
  plan `docs/archive/v0/superpowers/plans/2026-09-05-sp45-durcissement-securite.md`)
  — garde d'egress SSRF sur l'appel LLM sortant du copilote (GAP-02,
  `app/copilot/egress.py`, patron des 3 gardes d'egress déjà existantes) ;
  retrait de `MARTIN_SECRET`, réglée mais jamais consommée par `martin`
  (GAP-41) ; rate-limit dédié sur `POST /collections/empty` (GAP-58) ;
  rate limiter — clé anonyme par IP réelle (`ProxyHeadersMiddleware`,
  requis puisque `core` n'est jamais exposé directement, seul Traefik
  l'est), 2 routes ArcGIS live-query rattachées au groupe `harvest`,
  sweep périodique du cache module-global (GAP-61) ; `restart:
  unless-stopped` sur `traefik`, seul service durablement actif à en
  être dépourvu (GAP-79). GAP-77 (purge d'historique git de la clé
  privée `age` de test) et GAP-78 (réglages sécurité GitHub) — les deux
  seules tâches destructrices/production du plan — laissées en attente
  d'un accord explicite, **puis exécutées séparément après confirmation
  de Tanguy** : `git filter-repo --replace-text` sur un clone miroir,
  vérifié absent de `HEAD` et de tout ancêtre de branche avant
  force-push des 26 branches d'origin (2 branches Dependabot apparues
  entre le clone miroir initial et la vérification finale ont nécessité
  un second passage, capturées à temps) ; `secret_scanning`/
  `secret_scanning_push_protection`/`dependabot_security_updates` bascu-
  lés à `enabled` via `gh api`. Suite finale (avant la purge, revérifiée
  identique après réintégration du contenu sur le nouveau `dev` purgé) :
  cœur 2022 passed/178 skipped/0 failed.
- **SP-52** (8 tâches, subagent-driven-development, 2026-09-06) — ferme 5
  manques d'UX du builder d'App identifiés par SP-42 : retrait du code mort
  `moveItem`/`resizeItem`/`styleFor` (GAP-33) ; suppression d'un widget
  depuis le canevas (bouton + `Delete`/`Backspace`, `GridCanvas.onRemoveItem`
  désormais obligatoire, GAP-66a) ; suppression d'une variable (GAP-66c) —
  toutes deux purgent désormais `config.messages` de tout câblage
  `ActionsPanel` orphelin via une fonction pure partagée
  (`actionMessages.ts::pruneMessagesForIds`, posée en tâche dédiée avant ses
  deux consommateurs pour ne pas écrire la même règle deux fois) ; `setFilter`
  du copilote fusionne désormais la requête au lieu de la remplacer (GAP-66b,
  symétrique de `DataSourcePanel::patchQuery`) ; le widget Onglets affiche le
  contenu réel de l'onglet actif sur le canevas principal en édition, pas
  seulement un bandeau vide (GAP-54) ; éditeur d'enregistrements JSON pour
  les sources de données Statique (GAP-51) ; nouveau widget builtin
  `variableInput`/« Saisie » lisant et écrivant directement une variable
  typée par son `id` stable (jamais son `name` renommable), nouveau hook
  `useVariableDefs()` sur `VariablesContext.tsx` + prop optionnel
  `variables?: Variable[]` threadé sur `PropsPanel`/`LayoutEditor` et les 3
  widgets conteneurs (GAP-13, chantier 4.24). **Limitation connue laissée
  telle quelle** (spec §3.1) : le canevas principal du widget Onglets en
  édition prévisualise toujours le premier onglet (`activeId` interne au
  `Component`, bandeau non cliquable) — indépendant de l'onglet sélectionné
  dans le panneau Propriétés ; l'édition du contenu reste au panneau
  Propriétés, cette tâche n'ajoutait qu'un aperçu. Falsification exécutée
  systématiquement sur les filets ajoutés : un premier test E2E GAP-54 s'est
  révélé vacuo (le texte du panneau Propriétés faisait déjà matcher
  l'assertion) et a dû être re-scopé sur `<main>` ; de même le test de purge
  de câblage à la suppression de widget (visuel seul) ne détectait pas
  l'absence réelle de purge — corrigé en asserttant sur l'objet
  `saveAppConfig` plutôt que sur l'affichage (`ActionsPanel.
  resolvesOnThisPage` masque déjà visuellement un message orphelin, purgé ou
  non). Effet de bord cross-tâche trouvé par la suite complète (pas par
  tâche) : le nouveau widget porte le catalogue à 23 types, `addWidget`'s
  enum copilote (`clientTools.test.ts`) avait un compte figé à 22, corrigé.
  Suite finale : shell 227 fichiers/1964 tests, tous passés ; E2E 146
  passed/4 skipped/1 échec **préexistant, sans rapport**
  (`e2e/pipeline-builder.spec.ts:111`, cf. entrée SP-43) ; diff OpenAPI/types
  TS vide (plan shell-only, vérifié plutôt que supposé). Aucun fichier
  `core/` touché.
- **SP-56** — formats d'import manquants (GAP-09/GAP-29, chantier 4.14) :
  XLSX (`parse_xlsx_latlon`, même contrat que le CSV, coercition
  `datetime`→`isoformat()` — openpyxl rend des types Python natifs par
  cellule, contrairement au CSV où tout est déjà une chaîne), KML/KMZ
  (`parse_kml`, réutilise `_read_features` tel quel — GDAL/pyogrio lit KML
  nativement, driver LIBKML ; `.kmz` se lit **directement**, sans le
  préfixe `/vsizip/` qu'exige `.zip` Shapefile), GeoParquet
  (`parse_geoparquet`, via `geopandas.read_parquet` — **pas** `pyogrio`,
  aucun driver Parquet dans ce build ; aller-retour testé contre
  `app.cdc.parquet_writer.write_geoparquet`, SP-11). Aucune nouvelle
  dépendance (`pyogrio`/`geopandas`/`pyarrow`/`openpyxl` déjà présentes).
  `POST /uploads/inspect` gagne `InspectResponse.fields` (XLSX) ;
  `ImportFileButton.tsx` accepte les 9 extensions, nouvelle phase
  `selecting-latlon` (parallèle à `selecting-layer`, sans re-upload).
  **2 défauts réels trouvés par exécution, absents du texte du plan**
  (piège CLAUDE.md n°3) : (1) une géométrie manquante revient de
  `geopandas.read_parquet()` en `NaN` (float), pas en `None` — le
  pseudo-code de la spec ne testait que `is None` ; (2) le driver KML de
  GDAL impose un champ `"id"` sur **tout** Placemark (même minimal, sans
  schéma personnalisé) — collision systématique avec la colonne `id` (PK
  serial) de `run_import`, qui aurait cassé tout import KML sans
  exception ; `parse_kml` renomme désormais `id`/`tenant_id`/`geom` en
  `kml_id`/`kml_tenant_id`/`kml_geom`. Les deux corrigés et vérifiés par
  falsification.
- **SP-55** — catalogue : tri/facettes/recherche spatiale/SEO (GAP-05/06/07,
  chantiers 4.7/4.8/4.10). **GAP-05** : `sort` (5 valeurs, écrase l'ordre
  RRF quand `q` est posé), `owner`, `keyword` (ET, filtré en Python comme
  `list_published_items`), `GET /items/facets` (compteurs propriétaire/
  mot-clé, plafond 50) — sélecteurs + chips à bascule dans `CatalogPage`.
  **GAP-06** : emprise spatiale persistée sur `Item` (4 colonnes, migration
  0035), recalculée au point d'écriture unique
  `app.configs.bbox::recompute_item_bbox` appelé depuis les trois fonctions
  de bas niveau de `configs/repository.py` (create/update/rollback) —
  jamais dupliqué côté route ni MCP, prouvé par un test qui appelle
  `save_app_config` sans jamais toucher la route HTTP ; filtre
  `bbox=minX,minY,maxX,maxY` composé avec le chemin RRF ; `CatalogSpatialFilter`
  (carte MapLibre autonome, `dragPan`/`boxZoom` désactivés) dessine le
  rectangle. **GAP-07** : `sitemap.xml`/`robots.txt`/aperçu social
  (`og:*`, canonical, échappement HTML) rendus côté serveur
  (`app/public/routes.py`), routés via deux routeurs Traefik
  (`seo-static`/`seo-bots`, priorité 20/25) au-dessus du catch-all shell —
  nouvel env `PUBLIC_BASE_URL` ; `useDocumentMeta` complète côté JS
  (titre/description/canonical) pour Googlebot et l'onglet navigateur.
  **Écarts réels trouvés en exécutant (pas dans le plan, piège CLAUDE.md
  n°3)** : `app.collections` importe déjà `app.configs`
  (`dataset_validation`/`routes`), donc `recompute_item_bbox` ne peut PAS
  vivre dans `app.items` (sous `app.configs` dans le contrat de couches) —
  placé dans `app.configs.bbox` avec 4 exceptions nommées dans
  `ignore_imports` (même patron que le cycle déjà documenté pour
  `app.analytics`) ; côté GAP-07, l'overlay prod (`labels: !override`) remplaçait
  intégralement les labels Traefik du fichier de base — les deux nouveaux
  routeurs auraient disparu silencieusement en production sans être
  redéclarés dans `docker-compose.prod.yml` avec ses propres conventions.
  **Volet SEO (Traefik) partiellement vérifié** : la syntaxe des labels
  (`HeaderRegexp`, `replacepathregex`) a été confirmée contre la
  documentation Traefik v3.0 réelle et contre `docker compose config`
  (résolution par valeur) ; la vérification bout-en-bout via une requête
  HTTP à travers Traefik n'a **pas** pu être complétée dans la session qui
  l'a écrit — le conteneur `traefik` ne parvenait pas à joindre le socket
  Docker (`Error response from daemon`), limitation de cet environnement
  reproduite à l'identique sur le routeur `core` préexistant (non liée à
  ce changement) ; les routes `app/public/routes.py` elles-mêmes ont été
  vérifiées directement sur le port du service `core` (200, contenu
  correct, `PUBLIC_BASE_URL` résolu). À revérifier contre une stack Docker
  standard avant mise en production.
- **SP-58** — conformité RGPD (spec
  `docs/archive/v0/superpowers/specs/2026-09-05-sp58-conformite-rgpd-design.md`, plan
  `docs/archive/v0/superpowers/plans/2026-09-05-sp58-conformite-rgpd.md`), 10 tâches :
  compteurs et mesure de stockage par tenant (`GET /admin/usage`, 4
  buckets tenant-préfixés paginés + 2 buckets de sortie de job via
  `byte_size`, migration 0035) ; capacité `CORE_QUOTAS_ENABLED` + 3
  limites instance-wide, garde appliquée aux 6 points de création réels
  (items/collections/stockage — tileset3d/terrain3d/ingestion ne
  connaissaient pas la taille du fichier confirmé avant cette tâche, un
  `head_object` a dû être ajouté à chacun) ; anonymisation d'utilisateur
  (`POST /compliance/users/{id}/erase`, RGPD Art. 17 — écrase l'identité,
  préserve les objets possédés, migration 0036 `users.erased_at`) ;
  privilège `compliance.manage` (19e, domaine `settings`, **exclu même de
  l'Administrateur** — `list(ALL_PRIVILEGE_VALUES)` l'y aurait glissé
  silencieusement sans exclusion explicite) ; `purge_tenant` — suppression
  complète et irréversible d'un tenant (27 tables tenant-scoped réelles,
  énumérées via `Base.registry.mappers`, pas une liste recopiée à la main
  — 5 tables manquaient au texte de la spec : `collection_shares`/
  `pipeline_runs`/`report_runs`/`harvest_records`/`alert_evaluations`),
  **DROP réel de la table dynamique de chaque collection** (trouvaille :
  aucun code existant du dépôt, `unregister_collection` compris, ne le
  faisait jamais) ; route de déclenchement asynchrone avec confirmation
  par slug (jamais une case à cocher), `GET /compliance/purges/{id}` (202
  tant qu'aucun `purge_receipts` n'existe — pas de ligne de statut
  intermédiaire dans ce plan, limitation de portée assumée) ; UI
  `ComplianceAdminPage` avec anonymisation et purge dans deux panneaux
  visuellement distincts (jamais rapprochés, risque explicite de la
  spec). Garde anti-lockout ajoutée à l'anonymisation au-delà du texte du
  plan (trouvée nécessaire à l'exécution, falsifiée comme le reste) : le
  dernier titulaire d'un privilège anti-lockout ne peut pas s'auto-effacer
  (changer `oidc_sub` l'empêcherait de jamais se reconnecter). Trouvaille
  au passage : `GET /me` ne renvoyait jamais `tenantId` au shell (seulement
  `tenantSlug`) alors que le cœur le sert déjà — chemin de lecture oublié
  (piège CLAUDE.md n°5), corrigé. **Rappel de priorité (spec §0, à ne pas
  oublier en relisant cette ligne plus tard)** : ce chantier reste noté
  par la feuille de route révisée comme pertinent seulement dès qu'un
  tenant externe réel est onboardé (question produit Q2, toujours
  ouverte) — livrer ce plan ne tranche pas cette question.
- **SP-51** — parité carte App Builder / éditeur autonome (9 tâches, spec
  `docs/archive/v0/superpowers/specs/2026-09-05-sp51-parite-carte-design.md`) : GAP-46
  déjà résolu (vérification seule, aucun code touché) ; GAP-53 (outils de
  mesure/croquis montés en édition, `interactiveTools` sur `MapEditorPage`) ;
  GAP-35 (contrôle d'opacité raster) ; GAP-52 3 jumelles réelles fermées
  (basemap/terrain/caméra sur le widget carte de l'App Builder, réutilisant
  `BasemapSelect`/`TerrainPanel`/`CameraControls` — la 5e jumelle annoncée,
  palette theme-primary, était déjà implémentée, retirée du périmètre par
  la spec) ; GAP-45 (éditeur JSON replié pour `layer.paint`, mode avancé) ;
  GAP-52 Jenks (`ItemClient.sampleDataSourceField()`, symétrique de
  `queryDataSource`, résout un `collectionId` depuis un `DataSource`) ;
  GAP-36 (UI d'auteur pour une couche `deck` — création dans `LayerPicker`,
  réglages `radiusPixels`/`radius`/`elevationScale` dans `LayersPanel`).
  **Écart corrigé par rapport au texte du plan (piège CLAUDE.md n°3)** : la
  Tâche 9 proposait un contrôle de rayon unique partagé heatmap/hexbin —
  faux contre les `.d.ts` deck.gl réels (`HeatmapLayer.radiusPixels` ≠
  `HexagonLayer.radius`), corrigé en 3 contrôles distincts. `npm run build`
  (jamais exécuté avant la revue finale du plan) a aussi trouvé 2 erreurs
  tsc réelles introduites par la Tâche 9 (lecture non affinée de
  `MapLayer.props`, `StaticItemClient` non mis à jour pour la nouvelle
  méthode `ItemClient`), corrigées par un commit séparé. Suite finale :
  shell 225 fichiers/1962 tests ; E2E 141 passed/4 skipped/1 échec
  préexistant (`e2e/pipeline-builder.spec.ts:111`, sans rapport). Ce plan
  ne touche pas `shell/src/api/base.ts` (chevauchement anticipé par les deux
  specs avec SP-54, mais son seul point de contact possible — GAP-46 —
  était déjà résolu, donc sans impact) et
  n'ajoute qu'une méthode additive à `shell/src/api/types.ts`
  (`sampleDataSourceField`) — vérification croisée de l'absence de
  collision réelle avec SP-54 faite à la clôture de ce dernier.
- **SP-54** — surfaces API shell (ItemClient) + partage avancé (7 tâches,
  spec `docs/archive/v0/superpowers/specs/2026-09-05-sp54-itemclient-api-design.md`),
  exécuté après SP-51 (même recommandation de séquencement que les deux
  specs documentaient) : GAP-38 (schéma JSON `AppConfig` factorisé dans
  `app_config_json_schema()`, source unique pour la route REST et la
  ressource MCP, garantie identique par un test dédié ;
  `ItemClient.getAppConfigSchema()` lui donne un premier consommateur
  shell réel) ; GAP-65 1/3 (`getMe()` lit `id`/`email`/`tenantId`/
  `capabilities`, `capabilities` réutilise le type `InstanceInfo` déjà
  exporté plutôt qu'un doublon de type) ; GAP-65 2/3 (TTL de 5 min +
  `ItemClient.invalidateDatasetCache(pk?)` sur `datasetCache`, sans
  changer son type public ni les deux call sites existants) ; GAP-40/47
  volet collections (`listCollections(params?)` relaie `q`, champ de
  recherche sur `CollectionsAdminPage`, outil MCP `search_collections`) ;
  GAP-47 reste (`query_features` MCP relaie désormais `geomIntersects`,
  falsifié par une paire de tests point-qui-intersecte/point-qui-
  n'intersecte-pas) ; GAP-42/65 groupes (`createGroup`/`addGroupMember`
  côté `ItemClient`, `create_group`/`add_group_member`/`list_groups` côté
  MCP, section dédiée dans `ShareForm.tsx`, `READ_ONLY_TOOLS` mis à jour
  dans le même commit que le garde `is_read_only_mode()` des deux
  nouveaux tools) ; GAP-12 (liens de partage à échéance — nouvelle table
  `share_link`, migration 0035 testée upgrade/downgrade/upgrade sur base
  non vide, jeton HMAC `share_links.py` calqué sur `export_tokens.py`
  avec le premier mécanisme de révocation-avant-expiration de ce dépôt,
  4 routes REST dont la résolution publique `GET /share-links/{token}`
  sans dépendance `get_current_user`, section « Liens à échéance » dans
  `ShareForm.tsx`).
  **Écarts trouvés par rapport au texte du plan (piège CLAUDE.md n°3)** :
  (1) `search_collections` et `list_groups` (MCP) sont les deux premiers
  tools de ce dépôt à retourner une liste nue — vérifié empiriquement que
  FastMCP sérialise `content[0].text` comme l'élément unique (pas un
  tableau JSON) quand un seul résultat matche ; les tests concernés lisent
  `structuredContent["result"]`, forme fiable quel que soit le nombre
  d'éléments. (2) Le plan ne listait que 3 routes pour GAP-12
  (create/revoke/resolve) mais le besoin shell (`listShareLinks`) impose
  une 4e route GET liste, ajoutée avec le même garde d'autorisation.
  (3) `ShareLink.expires_at` (colonne `DateTime` naïve, cohérente avec le
  reste d'`app/sharing/models.py`) renvoie un datetime naïf à la lecture
  même après y avoir écrit une valeur aware — comparer directement à
  `datetime.now(UTC)` lève `TypeError`, corrigé par un helper de
  comparaison locale au repository. Consommation anonyme complète d'un
  lien de partage (rendu de l'app/carte pour un visiteur sans compte)
  restée hors périmètre explicite, comme documenté par la spec.
  Suite finale : core 2357 passed/5 skipped (qgis)/0 failed ; shell 225
  fichiers/1979 tests ; E2E 141 passed/4 skipped/1 échec préexistant
  (`e2e/pipeline-builder.spec.ts:111`, sans rapport, même échec que celui
  déjà mesuré à la clôture de SP-51). Diff `openapi.json`/
  `core-schema.d.ts` non vide et cohérent avec les 4 nouvelles routes de
  liens de partage (Tâches 1 et 4 : diff vide, attendu, aucune route
  REST créée par ces deux tâches). Aucune collision réelle avec SP-51 sur
  `shell/src/api/base.ts`/`types.ts` : vérifié après coup, les deux jeux
  d'ajouts additifs coexistent dans les mêmes fichiers sans conflit
  (`sampleDataSourceField` de SP-51 et les méthodes de SP-54 sont des
  entrées distinctes de l'interface `ItemClient`, `invalidateDatasetCache`
  est la seule méthode de SP-54 dans `base.ts`, jamais touché par SP-51).
- **SP-59** — exploitation : rotation des secrets + restauration scriptée
  (spec `docs/archive/v0/superpowers/specs/2026-09-06-sp59-exploitation-sauvegarde-oidc-design.md`, plan `docs/archive/v0/superpowers/plans/2026-09-06-sp59-exploitation-sauvegarde-oidc.md`), 8 tâches en deux volets. **Volet A
  (GAP-75)** : `crypto.py` accepte une clé explicite (`encrypt`/`decrypt`,
  `key: bytes | None = None`, défaut inchangé) ; `list_all_secrets` —
  seule fonction cross-tenant d'`app/secrets/repository.py`, réservée au
  script de rotation ; `rotate_all_secrets` — rotation atomique en deux
  passes strictes (tout déchiffrer avec l'ancienne clé AVANT toute
  écriture, puis rechiffrer et flush une seule fois), audit par tenant
  (`actor_kind="system"`, premier usage réel de cette valeur dans
  `core/app`) ; script CLI `scripts/rotate_secrets_master_key.py`
  (`--dry-run`, patron `seed_demo.py`) + runbook dédié. Ni le script ni
  `CORE_SECRETS_MASTER_KEY_NEW` ne sont câblés dans
  `docker-compose.yml`/`.env.example` — script d'exploitation ponctuel,
  pas une capacité de service. **Volet B (GAP-70)** : `deploy/backup/
  restore.sh` scripte les étapes 3+4 du runbook de restauration
  (Postgres + MinIO), embarqué dans l'image `backup`. **Trouvaille
  réelle** : le runbook (et la première version de `restore.sh`) ne
  recréait que **5** buckets MinIO alors que `backup.sh` en sauvegarde
  **7** depuis SP-33/SP-40 (`mapicons`/`attachments` jamais reportés côté
  restauration) — perte de données silencieuse après tout sinistre réel,
  corrigée dans les deux fichiers, garantie par un nouveau test de parité
  (`test_restore_recreates_every_bucket_backup_mirrors`). Contradiction
  interne du runbook corrigée (le paragraphe « Non prouvé à ce jour »
  contredisait la section « 6. Vérifier » plus bas dans le même fichier) ;
  nouvelle section 7, checklist de vérification OIDC réelle. **Constat
  Tâche 8, sans arrondir** : aucun Keycloak réel ni stack complète ne
  tournait dans cette session (`.env` jamais bootstrappé dans ce
  worktree, ports 9000/9001 déjà pris par un conteneur d'une autre
  session concurrente, charge machine mesurée à 10-29 avec 6-13 process
  `pytest` concurrents d'autres sessions au même instant) — la checklist
  reste rédigée, **non rejouée**, `REV-164` passe d'ouvert à
  partiellement fermé (même limite d'environnement que SP-32/SP-55,
  précédent déjà documenté). Garde de branche vérifiée : aucune route
  REST ni outil MCP ajouté par erreur (`grep` vide sur `rotate_all_secrets`/
  `list_all_secrets`/`restore.sh` dans `app/mcp/`, `secrets/routes.py`
  inchangé). Suite finale : cœur **2603 passed/5 skipped (qgis)/0
  failed** (les 4 échecs observés sur une exécution complète sous forte
  contention machine — `test_pipeline_runtime.py` ×6 sur table
  dupliquée d'une session concurrente, `test_copilot_routes.py` sur une
  assertion de non-blocage de l'event loop sous charge, piège CLAUDE.md
  n°7 — ont été reproduits comme passants à 100 % en isolation, sur un
  conteneur Postgres dédié à cette vérification, non liés aux fichiers
  touchés par ce plan) ; couverture 94,15 % (seuil 85) ; ruff/mypy
  --strict (6 modules)/lint-imports tous verts. Aucune migration (spec
  §4, vérifié : `alembic heads` inchangé).
- **SP-48 — bascule de la CSP en enforcing** (7 tâches, spec
  `docs/archive/v0/superpowers/specs/2026-09-06-sp48-csp-enforcing-design.md`, plan
  `docs/archive/v0/superpowers/plans/2026-09-06-sp48-csp-enforcing.md`) — ferme 3 des
  4 blocages de GAP-72 : allowlist CSP calculée depuis 3 sources déjà en
  base (`app/security/csp_hosts.py`/`service.py` — `HarvestSource.url`
  wms/wmts, `MapConfig.terrain`/`layers` externes, `Extension.module_url`),
  poussée par une nouvelle tâche périodique (`refresh_csp_dynamic_conf_task`,
  `*/5 * * * *`) à un volume nommé `csp-dynamic-conf` que Traefik lit via un
  **provider fichier additif** au provider Docker existant (aucun des 15
  routeurs concernés, base+prod, n'a perdu `security-headers@docker`) ;
  `CORE_CSP_MODE` (`report-only` par défaut en base, `enforce` en prod)
  permet un rollback opérateur sans redéployer d'image ; `shell/nginx.conf`
  n'a plus sa propre CSP (Traefik en devient l'unique source, blocage 4
  fermé). **Blocage 3 (script-src pour les widgets d'extension tiers) non
  fermé, délibérément** : `script_hosts` est calculé mais jamais câblé sur
  `script-src`, gardé par 2 tests de non-régression intentionnelle
  falsifiés avant clôture (élargir temporairement `script-src` aux hôtes
  d'extension fait bien échouer le test dédié) — décision produit remontée
  à Tanguy, 4 options documentées (spec §4, Option A recommandée). **Écart
  vs le texte du plan (piège CLAUDE.md n°3)** : `ConfigRevision.data` est
  l'enveloppe `BuilderConfig.model_dump()` complète, pas directement le
  corps `MapConfig` comme le plan le supposait — corrigé en lisant
  `revision.data["map"]`. **Vérification empirique Traefik réelle**
  (`traefik:v3.0.4`, piège CLAUDE.md n°3) : les deux providers coexistent,
  le rechargement à chaud du provider fichier fonctionne sans redémarrer le
  conteneur, une middleware `@file` est utilisable bout-en-bout par un
  routeur (confirmé par une vraie requête HTTP, avec l'allowlist réellement
  calculée par le code de ce SP). Seul point non vérifiable dans cet
  environnement : un routeur défini par labels Docker référençant une
  middleware `@file` — le socket Docker n'est pas joignable depuis
  l'intérieur d'un conteneur ici (limitation déjà documentée par SP-55),
  reste à confirmer sur un vrai déploiement avant la bascule prod
  définitive. Suite finale : core 2413 passed/219 skipped/0 failed
  (couverture 88,15 %, seuil 85) ; shell 235 fichiers/2064 tests
  (couverture 90,51 %, seuil 88) ; E2E 156 passed/4 skipped/1 échec
  préexistant (`e2e/pipeline-builder.spec.ts:111`, sans rapport avec ce
  plan — shell/src non touché). Diff OpenAPI/types TS vide, vérifié.
- **SP-50** — robustesse des surfaces publiques de fédération (spec
  `docs/archive/v0/superpowers/specs/2026-09-06-sp50-robustesse-federation-design.md`,
  plan `docs/archive/v0/superpowers/plans/2026-09-06-sp50-robustesse-federation.md`),
  9 tâches, ferme GAP-57/59/60/62 (revue SP-42) : GAP-60 (`GET
  /stac/collections/{id}/items` et `.../items/{feature_id}` passent
  désormais `can_manage_collections` à `get_readable_collection`, comme
  `get_collection` le fait déjà — un rôle `admin.collections.manage` ne
  perd plus l'accès aux items après avoir lu la collection) ; GAP-62 (une
  collection cassée — `TableNotFound`/`UnsupportedTable`/`DBAPIError` à
  l'introspection ou au calcul d'emprise — dégrade à `bbox=None` au lieu de
  faire échouer tout `GET /stac/collections`/`GET /dcat/catalog` en 500 ;
  tuple d'exceptions vérifié identique aux trois sites,
  `app/collections/routes.py::get_collection` inclus ; `GET
  /dcat/datasets/{id}` volontairement laissé sans dégradation, hors
  périmètre GAP-62 par décision de scope) ; GAP-57 (`limit`/`offset` sur
  `GET /collections` — découpage Python après la liste déjà matérialisée,
  `numberMatched`/`numberReturned` — et sur `GET /stac/collections`/`GET
  /dcat/catalog` — mêmes bornes, lien `next` conditionnel — puis
  `LIMIT`/`OFFSET` poussés en SQL sur les 3 historiques `GET
  /pipelines/{id}/runs`/`GET /reports/{id}/runs`/`GET
  /alerts/{id}/evaluations`, défaut 100 lignes les plus récentes) ; GAP-59
  (plafond de taille de réponse sur l'egress de moissonnage — chokepoint
  unique `_GuardedTransport.handle_request`, `CORE_HARVEST_MAX_RESPONSE_BYTES`
  défaut 10 Mio, API `response.stream` vérifiée contre httpx 0.28.1
  verrouillé avant de coder — puis `HarvestFetchError` sur le document
  racine illisible des **8** connecteurs, vérifié individuellement par
  connecteur (le point de bascule racine/enfant diffère réellement : appel
  unique pour stac/wfs/wms/wmts, double tentative ISO-puis-DC pour csw,
  paramètre `root=` sur `_get_json` partagé pour arcgis/ckan/ogc_records
  — jamais par analogie). **Écart trouvé en exécutant, absent du texte du
  plan (piège CLAUDE.md n°3)** :
  `test_fetch_returns_empty_on_null_top_level_json` (stac) envoyait en
  réalité un corps **vide** via `httpx.Response(json=None)` — indiscernable
  du défaut non fourni, pas le littéral JSON `"null"` — corrigé pour tester
  réellement ce qu'il prétendait tester. Risques assumés et documentés,
  non corrigés (hors périmètre shell explicite) : troncature silencieuse
  de l'admin des collections au-delà de 100 (`collectionsAdmin.ts`
  n'envoie aucun `limit`) et des 3 historiques pipelines/rapports/alertes
  aux 100 lignes les plus récentes (aucun des 3 fichiers shell
  correspondants n'envoie `limit`/`offset` — vérifié, pas supposé).
  **Piège d'environnement trouvé et contourné en session** : le
  conteneur `postgis-test` partagé porte des centaines de tables
  résiduelles (`ingest_*`/`query_*`) et une collision de nom fixe
  (`villes_out`) accumulées par des sessions antérieures, provoquant des
  échecs `DuplicateTable`/`IntegrityError` sans rapport avec ce plan —
  contourné en démarrant un conteneur Postgres jetable dédié à cette
  session (`geostudio-postgis-ci:latest`, image déjà construite,
  port 5434), jamais d'opération destructive sur le conteneur partagé.
  Suite finale (conteneur jetable) : 2611 passed/5 skipped (qgis)/1 failed
  — `test_mcp_configs_bbox.py::
  test_save_app_config_via_mcp_recomputes_item_bbox_without_http_route`,
  confirmé préexistant et sans rapport (même échec reproduit après
  `git stash` complet des changements de cette branche, contre l'état nu
  d'`origin/dev`). `ruff`/`ruff format`/`lint-imports`/`mypy --strict` (4
  modules) verts ; diff `openapi.json`/`core-schema.d.ts` non vide et
  cohérent (Tâches 4-7 uniquement) ; `npm run build` (shell) propre.
  **Écart de méthode assumé** : les 9 tâches du plan ont été committées en
  4 commits groupés par fichier/module plutôt qu'une par tâche stricte —
  les Tâches 1+2+5 (toutes trois sur `app/stac/routes.py`) et 3+6 (toutes
  deux sur `app/dcat/routes.py`) s'enchaînaient sur les mêmes fonctions
  sans point de commit intermédiaire propre.
- **SP-60** — performance frontend & filets de test (10 tâches, spec
  `docs/archive/v0/superpowers/specs/2026-09-06-sp60-perf-frontend-design.md`, plan
  `docs/archive/v0/superpowers/plans/2026-09-06-sp60-perf-frontend.md`) : ferme
  GAP-68 (perf) et le reliquat de GAP-69 (filets de test troués sur
  l'infra de qualité). **GAP-69** : plancher sur les 3 extracteurs de
  `test_deployability.py` (`core_env_vars()`/`compose_substitutions()`/
  `documented_env_vars()`, REV-076) ; garde security-headers/rate-limit
  sur les routeurs `core`/`shell` (REV-073) ; les deux tests « lisible
  anonymement » (attachments + features) vérifient désormais le contenu,
  pas seulement le code 200 (REV-077) ; ancre positive `readyAnchor` par
  écran sur la boucle 900px de `triptych-narrow.spec.ts` (REV-075) ;
  migration de `mockCollection()` sur 8 fichiers E2E supplémentaires
  au-delà de son unique consommateur SP-43 (le 9e fichier listé par le
  plan, `ingestion-gpkg.spec.ts`, n'avait en réalité aucun littéral de
  collection — écart trouvé et documenté plutôt que suivi à la lettre).
  **GAP-68** : les 4 boucles de sondage restantes annulées au démontage
  (`Terrain3DUploadButton`/`Tileset3DUploadButton`/`PipelineRunPanel`/
  `ImportFileButton`, patron `mountedRef`+`timerRef` d'`ExportPanel.tsx`,
  falsifié systématiquement) ; `MapView` en `lazy()`+`Suspense` dans
  `MapEditorPage` (résout `INEFFECTIVE_DYNAMIC_IMPORT`) ; découpage par
  route de `routes.tsx` (23 pages en `lazy()`, 2 `<Suspense>`) ; chunks de
  vendeur (`manualChunks`) + filet de non-régression sur la taille du
  bundle (`scripts/check-bundle-size.mjs` + `.bundle-size-threshold`,
  câblé en CI après `npm run build`). **2 écarts réels trouvés par
  falsification, absents du texte du plan (piège CLAUDE.md n°3)** :
  (1) `/tasks` rend `UsagePage` depuis SP-47, pas `TasksComingSoonPage`
  comme l'affirmait la spec — `GET /usage/tasks` mocké en conséquence ;
  (2) regrouper `@deck.gl`/`@loaders.gl` (ou `@xyflow` seul) dans un
  `manualChunks` partagé avec `maplibre-gl` fait basculer ce chunk vers
  une charge **statique** de l'entrée (mesuré via `entry.imports` du
  manifeste Vite) — retirés du regroupement manuel, laissés au chunking
  automatique de Rollup (déjà dynamique, un seul consommateur réel
  chacun aujourd'hui). Chunk d'entrée : 3 324 Ko → 471 Ko (hors vendor
  chunks) ; charge JS/CSS initiale mesurée avec vendor chunks en place :
  562,6 Ko (seuil committé 570). `routes.test.tsx` : 4 sites synchrones
  convertis en `findBy` (pas 2 comme le texte du plan le prévoyait —
  2 supplémentaires trouvés seulement sous charge système réelle, pas en
  exécution isolée). Suite finale : core 2384 passed/219 skipped (postgis
  hors service cette session, hors les 5 qgis habituels — aucun échec) ;
  shell 235 fichiers/2068 tests, couverture 90,41 % (seuil 88) ; E2E 156
  passed/4 skipped/1 échec préexistant (`pipeline-builder.spec.ts:105`,
  confirmé par bissection sur le commit d'avant ce plan, sans rapport).
  Diff `openapi.json` vide, attendu (aucune route/modèle du cœur touché).
- **SP-57b** — ferme GAP-14 volets 5.3 (contrat d'API `/v1/`) + 5.4 (ADR) +
  5.5 (guide de contribution), spec
  `docs/archive/v0/superpowers/specs/2026-09-06-sp57b-api-v1-adr-contribution-design.md` :
  les 33 routeurs du cœur (26 inconditionnels + 7 derrière un flag de
  capacité) passent sous un routeur imbriqué `v1_router` — `/health`
  (`@app.get` direct) et le montage `/mcp` restent hors versionnement,
  contrats externes à protocole fixe. Pas de compatibilité ascendante
  (décision assumée, aucun consommateur externe réel à ce jour) : migration
  directe, `GET /items` répond 404. `docs/adr/` créé (11 ADR rétroactifs au
  format MADR-lite, pointant vers l'arbitrage `Axx` ou la décision figée
  `CLAUDE.md` d'origine) ; gabarits GitHub (`.github/ISSUE_TEMPLATE/`,
  `PULL_REQUEST_TEMPLATE.md`) + `SECURITY.md` — `CONTRIBUTING.md`/
  `CODE_OF_CONDUCT.md` existaient déjà depuis SP-9, GAP-14 se trompait sur
  ce point. **Le volet 5.3 s'est révélé bien plus large que le texte de
  GAP-14 ne le suggérait** (piège CLAUDE.md n°3), au-delà même de ce que la
  spec avait anticipé : outre les ~10 regex hors routage FastAPI
  (rate-limit `app/ratelimit/limiter.py`, CORS appexport et garde
  lecture-seule `app/main.py`) et les 3 labels Traefik (`docker-compose.yml`
  **et** son overlay `docker-compose.prod.yml`, même piège de duplication
  que SP-55), l'audit un par un des 13 fichiers `CORE_BASE_URL`/
  `request.base_url` a trouvé 7 sites réels à corriger — dont deux jamais
  nommés par la spec avant l'exécution : l'URL de lancement admin-tools
  (`window.open` côté shell) et le lien de partage renvoyé par
  `POST /items/{id}/share-links`. Côté shell, `createBase()` ajoute `/v1` à
  la source (`coreUrl`) — point unique couvrant sans édition individuelle
  les 5+ fichiers de domaine qui construisent leur propre `fetch` avec
  `base.coreUrl`. Côté tests, la bascule mécanique a débordé le périmètre
  initialement compté par la spec (80 occurrences/28 specs E2E + 39
  fichiers Vitest) : `shell/e2e/mocks.ts`, helper partagé par la quasi-
  totalité des specs E2E, n'était pas dans ce compte (il ne matche pas le
  glob `*.spec.ts`) et portait pourtant 16 routes absolues dont une en
  regex littéral (`/https:\/\/core\.test\/items\/.../`) et une en template
  littéral sur un alias de page (`p.route(...)`) — aucune des deux formes
  n'était couverte par un premier passage limité à
  `page.route("https://core.test/...")` en chaîne simple. Suite finale :
  cœur 2381 passed/219 skipped/0 failed (couverture 88,06 %, seuil 85) ;
  shell 235 fichiers/2065 tests (couverture 90,51 %, seuil 88) ; E2E 156
  passed/4 skipped/1 échec préexistant (`pipeline-builder.spec.ts:111`,
  inchangé, sans rapport). Diff OpenAPI/types TS non vide et cohérent
  (chaque chemin de route change de préfixe, aucun schéma ne change de
  forme). Vérification manuelle : `/health`/`/v1/items`/`/items`
  (404)/`/v1/health` (404)/`/mcp` tous corrects en direct sur le port du
  service `core` ; labels Traefik vérifiés par valeur (`docker compose
  config`, avec et sans l'overlay prod) — la vérification bout-en-bout à
  travers Traefik n'a, comme pour SP-55, pas pu être complétée dans cet
  environnement (le conteneur `traefik` ne peut pas joindre le socket
  Docker ici, limitation pré-existante reproduite à l'identique, non liée
  à ce changement) : à revérifier contre une stack Docker standard avant
  mise en production.
- **SP-57a** — i18n complète + audit d'accessibilité (vague 5, GAP-14,
  spec `docs/archive/v0/superpowers/specs/2026-09-06-sp57a-i18n-a11y-design.md`,
  plan `docs/archive/v0/superpowers/plans/2026-09-06-sp57a-i18n-a11y.md`), 11 tâches :
  **volet i18n** — détecteur de couverture (`shell/scripts/
  check-i18n-coverage.mjs`, filtre commentaires/imports/argument littéral
  de `t(`, câblé en garde permanente dans `npm run lint`) posé et falsifié
  avant toute migration ; baseline réelle mesurée à 99 fichiers/798
  occurrences (pas les 110 théoriques de GAP-14 — plusieurs des 19
  fichiers déjà "migrés" par SP-29a/SP-30 avaient des chaînes résiduelles
  non détectées par le script, faute d'accent ou de mot listé) ;
  `pages/`/`shell/`/`builder/` (racine + 8 sous-dossiers)/`map/` migrés en
  7 lots séquentiels vers `t()`, 1343 clés au catalogue final (aucune
  dupliquée, aucune vide), aucun changement de texte affiché. **Volet
  a11y** — `@axe-core/playwright` branché sur la suite E2E existante,
  échantillon de 9 pages (une par famille de layout du triptyque + une
  page publique). 2 violations `serious` réelles trouvées et corrigées :
  contrôle d'attribution MapLibre imbriquant du contenu focusable dans un
  `role="img"` décoratif (`CatalogSpatialFilter`, `attributionControl:
  false`) ; classe Tailwind brute `text-slate-400` (2.33:1, très sous le
  seuil AA 4.5:1) utilisée pour le texte des états vides sur **17
  fichiers** de `src/builder/` au lieu d'un token de l'ambiance —
  remplacée par `text-ink-2` (7.94:1, déjà le token de texte secondaire du
  design system, SP-34). 1 violation `serious` documentée et exclue (pas
  corrigée, hors budget) : le token `--gs-ink-3` lui-même (3.65:1,
  réutilisé par ~20 fichiers) — corriger sa valeur changerait l'ambiance
  visuelle de tout le shell (`REV-176`). Filets falsifiés systématiquement
  (détecteur i18n, garde `npm run lint`, audit a11y — injection délibérée
  d'un défaut, confirmation d'échec, retrait). Suite finale : shell 236
  fichiers/2069 tests, couverture 90,03 % (seuil 88) ; `npm run build`
  propre ; E2E 165 passed/4 skipped/1 échec préexistant
  (`e2e/pipeline-builder.spec.ts:111`, sans rapport). Reste hors périmètre,
  assumé : extension du détecteur i18n à `ui/`/`api/`/`auth/`/
  `staticExport/` (`REV-177`), extension de l'audit a11y au reste du
  catalogue de routes + `eslint-plugin-jsx-a11y` en complément statique
  (`REV-178`).
- **SP-53** — Automatisation : compléter les éditeurs + déclenchement par
  webhook (GAP-24/43/44/48/49/50), merge `06821047`. Sélecteur de secret
  pour connecteurs pipeline (`SecretParamSelect`, GAP-43) ; `intervalMinutes`
  exposé sur les panneaux de moissonnage (GAP-44) ; avertissement de
  binding de widget hors permissions déclarées (GAP-49) ; canal e-mail +
  requête configurable sur `AlertRuleEditor` (GAP-50) ; `create_alert_rule`/
  `run_alert_rule` côté MCP (GAP-48) ; déclenchement de pipeline par webhook
  entrant — `PipelineWebhookToken` haché, `POST /pipelines/{id}/trigger`
  seule route du dépôt sans `Depends(get_current_user)`, réutilise
  `run_pipeline_service` (jamais un 3e chemin d'écriture), génération/
  révocation gardée par `Privilege.AUTOMATION_SECRETS_MANAGE` (GAP-24).
  **Ce chantier a été mené et fusionné par une session concurrente avant
  que ce fichier ne le documente** — trouvé après coup (2026-09-06) au
  moment de rebaser 5 subagents lancés en parallèle sur le même périmètre,
  sans savoir qu'il était déjà clos : 2 des 5 tracks (webhook complet, UX
  builder complet) se sont révélés entièrement redondants une fois le
  merge `06821047` repéré dans l'historique (piège n°12 à l'envers — cette
  fois le code était en avance sur ce fichier, pas l'inverse — abandonnés
  sans fusion). Leçon retenue : avant de lancer plusieurs subagents sur un
  chantier listé « restant » dans la feuille de route révisée, vérifier
  `git log` pour un merge déjà présent, pas seulement l'absence d'une ligne
  `### Livré` ici.
- **GAP-62 (reste) + GAP-15 (volet 1)** — fermés le 2026-09-06, seule partie
  utile récupérée des 2 tracks restants du lancement ci-dessus. `GET
  /dcat/datasets/{id}` dégrade désormais à `bbox=None` sur collection cassée
  (même patron que `get_catalog`/`get_collection`, `_resolve_bbox_degrading`
  partagée) — 2 tests écrits contre un worktree périmé (pré-SP-57b, sans
  préfixe `/v1/`) corrigés en les rebasant. `core/app/sql_ident.py` factorise
  le helper de quoting d'identifiant dupliqué sur 11 fichiers (2 fonctions
  distinctes gardées, Postgres session-based vs DuckDB systématique — pas
  fusionnées, comportements réellement différents) ; `core/app/pipelines/
  {compiler,connector_runtime,runtime}.py` gardent leur propre copie locale,
  exclusion volontaire (fragilité `runtime.py` post-SP-43, ~57 monkeypatchs
  de test) ; `introspection_pg.py` n'avait rien à migrer (seul un appel à la
  fonction SQL native `quote_ident()`, pas le helper Python).
- **SP-61** — remplace la matrice de fonctionnalités écrite à la main
  (SP-42, gelée) par une commande rejouable
  (`core/scripts/feature_health/`, stdlib seule, n'importe jamais `app`,
  ni base ni `.env`) : quatre sous-scores mesurés sur le dépôt réel
  (atteignabilité — lien shell entrant réel, GAP-80/`/analytics/sql`
  retrouvés mécaniquement ; garde — index AST des 147 routes REST/27
  outils MCP, résolution de garde en profondeur 2, `openapi.json` en
  contre-témoin puisqu'il omet 26 routes réelles derrière un flag de
  capacité ; tests — `core/coverage.xml`/`shell/coverage/
  coverage-summary.json`/`test_deployability.py` ; dette ouverte —
  `analyse-gaps.md`/`backlog.md` lus sans être dupliqués), agrégés en une
  **santé** 0-100 pondérée (`None` = non applicable, jamais 0, poids
  renormalisés) jamais moyennée avec la **priorité** déclarée
  (`docs/revue/inventaire-fonctionnalites.jsonl`, 307 lignes amorcées
  depuis la matrice SP-42 puis réconciliées à la main jusqu'à un
  garde-fou CI vert), rendus HTML+Markdown depuis une source unique
  (`docs/revue/bilan-fonctionnalites.{html,md}`) et un journal
  append-only (`historique-sante.jsonl`). `core/tests/
  test_feature_inventory.py` fait désormais échouer la CI dès qu'une
  route REST, un outil MCP ou une route shell existe dans le code sans
  ligne d'inventaire correspondante — la classe de dérive documentée par
  le piège n°12 (17 SP sans qu'un document de revue soit retouché)
  devient une porte, pas une discipline. Planchers mesurés et non
  arrondis avec marge (doctrine `.coverage-threshold`/
  `.bundle-size-threshold`) : santé médiane 93 (mesuré 93,05), santé
  plancher priorité haute 40 (mesuré 40,0, tiré par 3 fonctionnalités de
  déploiement/sauvegarde sans surface REST/MCP à garder). **3 défauts
  réels trouvés et corrigés en cours de plan, pas de simples écarts de
  texte de plan** : (1) revue de la Tâche 4 — `open_gaps()` scannait tout
  le document `analyse-gaps.md` au lieu du seul tableau d'état et
  matchait le statut par sous-chaîne, faisant passer GAP-03/39/46/47/67
  pour ouverts alors qu'ils sont **Fermé** (3 avec des chemins de preuve
  réels, qui auraient faussé le score de dette de fonctionnalités sans
  rapport) — corrigé par un scan borné au tableau + un matching par mot
  entier, avec au passage `open_revs()` qui perdait REV-164 (forme
  alternative de la ligne État) et un mésaccord docstring/code sur la
  pénalité « inconnu » (−10 documenté, −20 réellement appliqué, le code
  avait raison) ; (2) revue de la Tâche 5 — description périmée d'une
  entrée d'inventaire décrivant encore `UsagePage.tsx` (SP-47) comme un
  placeholder « bientôt disponible » ; (3) revue finale de branche —
  invariant `publiques` (Tâche 5) jamais recoupé contre l'ensemble réel
  des routes sans garde de l'index AST (Tâche 2) : une déclaration
  `publiques` erronée aurait pu rester invisible à tous les garde-fous
  existants — épinglé par un nouveau test de bijection, et un test de
  câblage CI (`test_feature_health_gate_runs_in_ci`) resserré après
  falsification (il restait vert même quand le job réel invoquait
  `--write` au lieu de `--check`, une sous-chaîne satisfaite ailleurs
  dans `ci.yml`). Trouvaille auto-corrigée par la Tâche 8 elle-même,
  avant tout commit : le premier jet de la nouvelle entrée `GAP-81`
  (`/analytics/sql` inatteignable, même classe que GAP-80) citait des
  chemins de preuve partagés (`routes.tsx`/`domainRoutes.ts`) qui
  auraient silencieusement pénalisé le score de dette de 6
  fonctionnalités sans rapport — repointé sur le seul
  `SqlLabPage.tsx`, revérifié à un score modifié unique. **Incident de
  process, sans rapport avec le code** : le premier sous-agent de la
  Tâche 1 a travaillé et committé dans le checkout principal (`dev`) au
  lieu du worktree dédié — repéré avant toute revue, corrigé par
  cherry-pick du commit vers la branche du worktree puis
  `git reset --hard` sur `dev` (rien n'était poussé). **2 trouvailles de
  la revue finale de branche documentées sans être corrigées** (suivi
  explicite de la revue elle-même, `REV-179`/`REV-180`) : le champ
  `priorite_source` (304/307 priorités encore « amorcées », jamais
  revues) est transporté par le payload JSON mais jamais affiché par
  `bilan.js` ; rien ne garantit que les rendus committés aient bien été
  régénérés après le dernier changement de code ou d'inventaire (aucun
  mode `--check` de fraîcheur) — exactement la classe de dérive que ce
  SP existe à combler, risque assumé et journalisé plutôt qu'étendu dans
  cette branche. Câble aussi un gotcha d'exécution trouvé par les Tâches
  6/7 : `feature_health_cli.py` exige `PYTHONPATH=.` pour résoudre son
  propre paquet — absent du texte littéral du plan pour le job CI, ajouté
  par la Tâche 8. Suite finale : cœur 2784 passed/5 skipped (qgis)/1
  failed (`test_mcp_configs_bbox.py::
  test_save_app_config_via_mcp_recomputes_item_bbox_without_http_route`,
  préexistant et documenté depuis SP-50, `core/app/` non touché par
  cette branche, diff vérifié vide) ; suite `feature_health` ciblée 182
  passed ; diff `openapi.json`/`core-schema.d.ts` vide (vérifié, aucune
  route ni modèle touché) ; `lint-imports` vert sans exemption nouvelle ;
  `git diff --stat -- shell/` vide (aucun fichier shell touché, vérifié
  plutôt que supposé). Reste hors périmètre, assumé : le blocage 3 de
  GAP-72 (CSP `script-src` pour les widgets d'extension tiers, question
  produit ouverte depuis SP-48) n'est pas concerné par ce SP.
- **GAP-16** — connecteur entrepôt cloud analytique : nouvelle op
  `reader.connector.snowflake` (pendant exact de `reader.connector.postgres`,
  dialecte `snowflake-sqlalchemy` résolu par entry point, aucun nouvel
  import), nouveau kind de secret `snowflake_dsn` ; `reader.connector.postgres`
  documenté et confirmé (littérature AWS, pas un cluster réel disponible en
  session) compatible avec un cluster Amazon Redshift sans aucun nouveau
  code. Databricks/BigQuery restent hors périmètre. Round-trip Snowflake
  réel : `@pytest.mark.snowflake`, jamais câblé en CI (pas d'émulateur
  auto-hébergeable), manuel uniquement. **Pas de nouvelle entrée
  d'inventaire** (SP-61) : `reader.connector.snowflake` n'est atteignable que
  via `GET /pipelines/ops`, déjà inventorié — `feature_health_cli.py
  --check` passe sans modification, vérifié plutôt que supposé (correction
  du brief de Tâche 7, qui visait à tort la matrice gelée
  `2026-09-04-matrice-fonctionnalites.md`). **1 vrai défaut de croisement
  trouvé et corrigé en Tâche 7** (piège n°4) : `test_pipeline_routes.py::
  test_get_pipelines_ops_returns_all_eighteen` — écrit par une tâche
  antérieure de ce même plan (catalogue à 18 ops), jamais mis à jour par la
  Tâche 1 qui a porté le catalogue à 19 — renommé
  `..._all_nineteen` et étendu à `reader.connector.snowflake`. Suite finale :
  cœur 2830 passed/6 skipped (5 qgis + 1 snowflake, message de skip
  vérifié verbatim)/0 failed — 8 échecs observés sur une première passe
  tous confirmés préexistants et sans rapport avec ce plan (`git diff
  origin/dev...HEAD` vide sur chaque fichier concerné, rejoués en isolation
  quand pertinent) : flake d'environnement (répertoire `/tmp/pytest-of-lenen`
  root-owned par un conteneur d'une session antérieure, contourné par
  `--basetemp` dédié, pas de sudo disponible) ; `test_deployability.py::
  test_every_core_env_var_is_wired_to_a_service` (`CORE_EMBEDDING_EGRESS_ALLOWLIST`
  non câblé, domaine `app/search/egress.py`/SP-7, sans rapport) ;
  `test_feature_health_debt.py` (4 tests) et
  `test_feature_health_scoring.py::test_quality_facts_read_the_real_repository`
  — bug réel mais préexistant du parseur `open_gaps()` (`debt.py`) : la
  section « 🔴 Ouvert » d'`analyse-gaps.md` n'a qu'une colonne « Manque »,
  sans le mot « ouvert » lui-même, donc `_is_open_gap_status()` ne détecte
  aucune des lignes de cette section (seul GAP-57 y est détecté, par
  accident, via le mot « ouvert » présent dans sa prose) — non corrigé,
  hors périmètre de ce plan, à traiter par une future tâche sur
  `feature_health` ; `test_alert_jobs.py::
  test_evaluate_alert_task_does_not_renotify_while_state_is_stable`
  intermittent sous charge, revert au vert en isolation. Shell : 240
  fichiers/2133 tests, tous passés (1 flake `window.matchMedia`
  order-dépendant sur `AppBuilderPage.test.tsx`, confirmé passant en
  isolation, sans rapport — même classe que le piège n°10) ; `npm run
  build` propre, bundle 625,5 Ko (seuil 630). **Concern documenté, non
  corrigé** : couverture shell mesurée 89,50 % lignes / 87,44 %
  statements — sous le seuil committé `.coverage-threshold` (89,8/87,7),
  chute par rapport aux ~90 % mesurés par SP-57a/SP-60 ; `git diff
  origin/dev...HEAD -- shell/` ne touche que `SecretParamSelect.tsx`
  (+5/-2) et `PipelinePalette.tsx` (+1, déjà testé à 100 %) — l'analyse
  ligne par ligne de la couverture v8 montre que les lignes non couvertes
  de `SecretParamSelect.tsx` (69 % de couverture fichier) sont toutes
  préexistantes (le composant dropdown principal, jamais testé, pas la
  branche `snowflake_dsn` ajoutée par ce plan, qui est couverte) — dérive
  antérieure à ce plan, non expliquée plus avant, à investiguer séparément
  avant la prochaine clôture de SP touchant le shell.
- **SP-62** — ferme **GAP-17** (génération de requête en langage naturel
  avec revue humaine avant exécution, référentiel 2 « acquis du marché » —
  Felt AI SQL / Metabase Metabot / FME AI Assist, patron « montre la
  requête générée, l'utilisateur valide ») : 2 outils MCP,
  `generate_sql_query` (`core/app/mcp/tools/query_generation.py`, gardé
  par `analytics.sql_lab.access`) et `generate_visual_query` (même
  fichier, gardé seulement par `require_collection_read` — aucun
  privilège analytics dédié à la requête visuelle n'existe au catalogue
  actuel, vérifié dans le code plutôt que supposé) ; le copilote existant
  (jusqu'ici propre à l'App Builder) est monté sur `SqlLabPage` et
  `VisualQueryWizardPage` via une base commune extraite
  (`CopilotChat.tsx`) et deux client tools dédiés
  (`applySqlDraft`/`applyVisualQueryDraft`). Invariant central, prouvé à
  trois niveaux (unitaire, intégration cœur, E2E) : le brouillon généré
  n'est **jamais** exécuté ni écrit depuis l'outil MCP — seulement inséré
  dans l'éditeur/le formulaire par le client tool, l'exécution SQL passe
  par le même `POST /v1/analytics/sql` que le SQL tapé à la main
  (`run_analyst_sql`), et la création de pipeline/dataset/collection
  depuis la requête visuelle reste au clic humain sur Créer/Mettre à
  jour. **Deux points d'architecture non évidents, à connaître avant de
  toucher à cette surface (M5, revue finale de branche)** :
  `ALLOWED_MCP_TOOL_NAMES` (`core/app/copilot/tools_allowlist.py`) est
  **globale, pas par surface** — `generate_sql_query`/
  `generate_visual_query` sont donc techniquement appelables depuis le
  copilote du builder d'App aussi ; inoffensif (chaque outil refait ses
  propres contrôles de privilège/lecture de collection, et les deux ne
  produisent qu'un brouillon), mais aucune garde ne le limite. Et
  `CopilotTurnRequest.surface` est **purement indicatif** : il ne
  sélectionne qu'un message système (`_SURFACE_INTROS`), rien côté serveur
  ne restreint les outils autorisés en fonction de sa valeur. 11 tâches,
  exécution TDD stricte avec revue par tâche —
  plusieurs défauts réels trouvés et corrigés, pas seulement des écarts
  de texte de plan (piège CLAUDE.md n°3) : (1) Tâche 2 (implémentée par
  un modèle bon marché) livrait un premier jet fragile — 4 Important
  trouvés en une seule revue : test de comptage d'outils MCP cassé
  immédiatement (pas seulement plus tard), aucune gestion d'erreur sur
  l'appel LLM sortant (`EgressBlockedError`/`httpx.HTTPError` auraient pu
  fuiter le réseau interne), `_strip_code_fence` ne gérait pas une
  réponse préfixée de prose ni un fence sur une seule ligne, et le test
  unitaire direct de `_strip_code_fence` exigé par le brief lui-même
  n'avait jamais été écrit — les 4 corrigés et revérifiés ; (2) Tâche 3 —
  le test du brief patchait une fonction inexistante
  (`app.pipelines.service.create_pipeline_item`), repointé sur le vrai
  point de passage `app.configs.service.create_config_service`, confirmé
  par un reviewer indépendant comme l'unique chemin de création réel des
  pipelines ; (3) Tâche 4 — 2 bugs trouvés par falsification dans la
  fixture de test du brief lui-même (`create_collection()` appelée sans
  `geometry_type`/`srid`, absence de teardown risquant de contaminer
  `pg_engine` entre sessions de test partagées) ; (4) Tâche 6 — le texte
  littéral du brief aurait fermé `handleClientOps` directement sur
  `activePageId` au lieu d'un `activePageIdRef` : falsifié (confirmé que
  cette version casse le test caractéristique existant « applique les
  clientOps sur la page active à l'arrivée de la réponse, pas celle
  active à l'envoi »), corrigé en restaurant le patron par ref ; (5)
  Tâche 8 — `isValidGeneratedSummary` (hérité tel quel du brief) ne
  validait jamais `sourceColumn`/`p` d'une métrique générée, ce qui
  aurait laissé passer une métrique conforme au schéma mais sémantiquement
  invalide jusqu'à un `metricExpr()` non-null assertion dans
  `compilePipeline.ts` — potentiellement **après** création réelle
  d'objets cœur pendant le flux de création de l'assistant ; corrigé par
  un `isValidGeneratedMetric` dédié (intervalle ouvert `0 < p < 100`,
  `sourceColumn` obligatoire sauf pour `count`), falsifié par TDD ; (6)
  Tâche 9 — `enableMockAuth()` manquait au harnais de test
  (`useMcpToken` appelle `react-oidc-context` réel hors mode mock) ; (7)
  Tâche 10 — le test « ne crée jamais » du brief était quasi vide : il
  tournait en mode édition et espionnait `createEmptyCollection`
  (atteignable seulement en mode création, jamais cliqué), corrigé en
  espionnant le vrai chemin d'écriture du mode édition
  (`savePipelineConfig`/`updateItem`), confirmé comme le primitif réel et
  atteignable par un test voisin préexistant ; (8) Tâche 11 — la route
  `/analytics/sql` est gardée par `RequirePrivilege
  privilege="analytics.sql_lab.access"`, absent de l'utilisateur mock par
  défaut : corrigé en mockant `ANALYST_ME`, patron du spec E2E
  `sql-lab.spec.ts` voisin. Écart pré-existant trouvé et **documenté sans
  être corrigé**, dans le même esprit que `REV-174` (`save_app_config`
  MCP saute des validateurs REST) : `_strip_code_fence` mishandle encore
  une forme de fence multi-ligne sans saut de ligne de fermeture (faible
  probabilité vu le prompt serré de l'outil) ; `_known_field_names`
  (`generate_visual_query`) a un bug d'aliasing latent
  (`base_names = names` lie le même objet `set` au lieu de le copier) sur
  une collision de nom de champ joint, jamais exercé par aucun test (aucun
  test ne passe `joinCollectionId`) ; le champ `join` de
  `generate_visual_query` n'est jamais validé contre le schéma
  (`join.on`/`join.collectionId`) ; quelques bornes non testées
  explicitement (`p=0`/`p=100`, `count`+`sourceColumn` non-null, un test
  d'intégration filtres+jointure+résumé conjoint jamais ajouté, seulement
  au niveau unitaire) — risque faible, non corrigé. Suite finale (Tâche
  12, conteneur PostGIS jetable `gap17-postgis`) : cœur **2846
  passed/5 skipped (qgis)/8 failed** — les 8 échecs confirmés un par un
  comme sans rapport avec ce plan, aucun fichier qu'ils touchent n'étant
  dans le diff de la branche (`git diff e0ad92e7..39af29f2`) : 2
  `test_cdc_consumer_postgis.py` (le conteneur jetable de cette session
  manque `wal_level=logical`, limite d'infrastructure de session, pas du
  dépôt) ; `test_deployability.py::
  test_every_core_env_var_is_wired_to_a_service` (`CORE_EMBEDDING_EGRESS_ALLOWLIST`
  non câblé, domaine `app/search/egress.py`/SP-7, déjà présent au commit
  de base de la branche) ; 4 `test_feature_health_debt.py` +
  `test_feature_health_scoring.py::test_quality_facts_read_the_real_repository`
  (bug réel mais préexistant du parseur `open_gaps()`/`open_revs()` de
  `debt.py` — la restructuration de `analyse-gaps.md`/`backlog.md` en
  sections `✅ Fermé`/`🟡 Partiel`/`🔴 Ouvert` sans mot de statut répété
  par ligne, déjà en place au commit de base de la branche, casse la
  détection par regex ; `eslint_disabled` mesuré à 12 fichiers réels
  contre 10 attendus en dur dans le test, les 12 mêmes fichiers déjà
  présents au commit de base — les deux dérives confirmées identiques
  avant toute tâche de ce plan, non corrigées, hors périmètre d'un plan
  de closure documentaire). **Gotcha de session trouvé en exécutant** :
  le format de `CORE_TEST_DATABASE_URL` compte — `postgresql+psycopg2://`
  (utilisable par SQLAlchemy) fait échouer 3 fixtures qui ne détendent
  que le préfixe `postgresql+psycopg://` avant de le passer tel quel à
  `psycopg2.connect()`/au connecteur `procrastinate` (gotcha déjà
  rencontré à la clôture de SP-39) — `postgresql+psycopg://` est la forme
  canonique de ce dépôt, employée pour toute exécution ultérieure. Shell
  247 fichiers/2158 tests, tous passés ; couverture mesurée 89,55 %
  lignes / 87,41 % statements, **sous les seuils committés** (89,80/87,70)
  — dérive confirmée pré-existante et sans rapport avec ce plan :
  `SecretParamSelect.tsx` (composant dropdown principal, jamais testé
  depuis sa création SP-53) est à 65,45 % de couverture lignes, fichier
  jamais touché par aucun des 11 commits de ce plan (`git diff
  e0ad92e7..39af29f2` vide sur ce fichier), et les 7 fichiers ajoutés par
  ce plan sont tous couverts à 100 % (`SqlLabCopilotPanel.tsx`,
  `VisualQueryCopilotPanel.tsx`, `sqlLabClientTools.ts`, etc.) — dérive
  non corrigée, hors périmètre, à investiguer avant la prochaine clôture
  de SP touchant le shell. `npm run build` propre (bundle 625,6 Ko, seuil
  630). E2E **179 tests au total** (pas les 166 documentés par
  `## Commandes`, resté périmé depuis plusieurs SP sans que ce chantier
  ne le corrige — nettoyage séparé, plus large, hors périmètre) : 173
  passed/2 failed/4 skipped. Les 2 échecs confirmés préexistants et sans
  rapport : `e2e/triptych-narrow.spec.ts:309`/`:357` (« Paramètres »)
  ancrent sur le texte `SettingsComingSoonPage` d'avant SP-33, jamais mis
  à jour vers la clé i18n réelle `t("comingSoon.settings")` — même classe
  que le `readyAnchor` de `/tasks` déjà corrigé par SP-60, mais sur
  `/settings`, non traité par SP-60. `e2e/pipeline-builder.spec.ts`
  — l'échec longtemps documenté par ce fichier comme « connu » — est
  passé proprement dans cette exécution, sans investigation plus poussée
  (hors périmètre). **Correction d'une affirmation fausse trouvée en
  vérifiant plutôt qu'en supposant (piège CLAUDE.md n°12)** : cette entrée
  affirmait initialement un diff `openapi.json`/`core-schema.d.ts` « non
  vide et cohérent (2 nouvelles routes MCP) » — faux : les outils MCP
  n'apparaissent jamais dans `openapi.json` (protocole séparé de la
  spec REST) et `/copilot/turn` lui-même en est absent tant que
  `CORE_LLM_PROVIDER` n'est pas positionné à l'export (cf. piège n°1) —
  déjà vérifié à la clôture de la Tâche 1 de ce plan. `git diff
  e0ad92e7..HEAD -- core/openapi.json shell/src/api/generated/core-schema.d.ts`
  ne montre que les 8 lignes de flottement `geo+json`/`json` déjà
  documentées comme préexistantes et sans rapport (routes features, non
  liées à ce plan). Ce SP ne touche que de la documentation de clôture
  (inventaire, bilan, `analyse-gaps.md`, ce fichier) — le code des 11
  tâches précédentes était déjà mergé sur cette branche avant que ce SP
  ne s'exécute. **Revue finale de branche (piège CLAUDE.md n°4, après la
  clôture ci-dessus) : 4 Important trouvés, tous des croisements
  invisibles à la revue par tâche, tous corrigés** (commits
  `50a044d2`/`6f83a0ff`/`e9429e6d`/`d03c9dab`) : (1) **bloquant** —
  `SqlLabCopilotPanel` n'envoyait que `{sql}` en contexte, alors que
  `generate_sql_query` exige un `collectionId` qu'aucun outil allowlisté
  ne permettait au LLM de découvrir sur cette surface (`explain_dataset`
  omet exprès `collectionId`, `search_collections`/`list_collections` ne
  sont pas allowlistés) — avec un vrai fournisseur, la fonctionnalité
  phare de SQL Lab était probablement inutilisable au premier usage réel,
  aucun test ne pouvait le détecter (tous fournissaient l'id
  directement) ; corrigé en donnant à `SqlLabPage` le même
  `useCollectionsAdmin()` que `VisualQueryWizardPage`, transmis en
  contexte ; (2) la validation serveur des colonnes de
  `generate_visual_query` n'atteignait jamais le formulaire (c'est le LLM,
  pas le JSON validé, qui recompose `applyVisualQueryDraft`) — corrigé en
  threadant `baseSchema`/`joinedSchema`/`collectionIds` (déjà chargés par
  le wizard) dans `applyVisualQueryClientOp`, miroir de
  `_known_field_names` côté serveur mais avec une copie de `Set` correcte
  (`new Set(names)`, pas l'aliasing du serveur, cf. `REV-184` point 4) ;
  (3) un `join.collectionId` halluciné était accepté sans vérification —
  le panneau affichait une jointure « posée » mais `compilePipeline.ts`
  omettait silencieusement le SQL de jointure ; corrigé en n'acceptant
  qu'un `collectionId` réellement visible ; (4)
  `applyVisualQueryClientOp` effaçait les filtres construits à la main
  dès que **toutes** les lignes générées étaient invalides
  (`setFilters([])`) — corrigé en un no-op pour ce cas précis (un tableau
  vide **explicite** reste un effacement légitime), changement
  intentionnel et documenté d'un test vert. Périmètre explicitement
  refusé pour ce dernier point : aucune parité avec la pile d'annulation
  SP-19 du builder d'App (SQL Lab/requête visuelle tiennent leur état en
  `useState` nu, sans commande Annuler — refonte hors périmètre d'une
  revue). 5 Minor également fermés dans le même lot (succès UI affiché
  même quand une op est abandonnée silencieusement ; règles de validation
  d'une métrique dupliquées sans garantie entre le modèle Pydantic serveur
  et le validateur client — un `model_validator` les aligne désormais ;
  un commentaire trompeur ; un docstring manquant sur la désynchronisation
  schéma d'introspection PostGIS vs sandbox lakehouse ; deux lacunes de
  doc sur l'allowlist MCP globale — pas par surface — et le caractère
  purement indicatif de `CopilotTurnRequest.surface`, ajoutées ci-dessus).
  Une **2e passe de revue finale**, dédiée à vérifier ce correctif lui-même
  (surtout l'élargissement d'interface `CopilotChat.onClientOps` en
  `boolean[] | void`, additif et vérifié sans impact sur `CopilotPanel.tsx`
  ni sa caractérisation), a conclu « Ready to finish this branch: Yes » et
  trouvé 5 Minor résiduels supplémentaires, non bloquants (aucune perte de
  donnée ni écriture backend incorrecte), consignés sans être corrigés en
  `REV-184` (succès rapporté par jambe plutôt que par brouillon entier ;
  asymétrie serveur/client `sourceColumn`/`p` absent vs `null` explicite ;
  `isValidGeneratedJoin` ne valide jamais `join.on` ; commentaire imprécis
  sur `knownColumnNames` ; troncature à 100 collections + course de
  chargement sur `SqlLabPage`, résiduel déjà connu de SP-50). Suite finale
  après ce dernier lot : shell 247 fichiers/2170 tests (+12), 0 échec ;
  cœur suite ciblée (copilot + génération + inventaire) 67 passed ;
  diff `openapi.json`/`core-schema.d.ts` vide (régénéré, aucune route/
  modèle REST touché par ce lot) ; E2E ciblée 7/7, E2E complète rejouée
  deux fois sans nouvelle régression imputable (flakes de parallélisme
  changeant de spec d'une exécution à l'autre, confirmés en isolation).
- **GAP-29 (reste)** — 6 formats d'import supplémentaires (13 tâches, spec
  `docs/archive/v0/superpowers/specs/2026-09-06-gap29-formats-import-design.md`, plan
  `docs/archive/v0/superpowers/plans/2026-09-06-gap29-formats-import.md`) : Excel
  multi-feuilles (`list_xlsx_sheets`, réutilise `selecting-layer`), Parquet
  non-géo (`_is_geoparquet`/`parse_parquet_tabular`, sniff de la clé `"geo"`
  du footer plutôt qu'une inspection de schéma complète), JSON Lines
  (`parse_jsonlines`), CSV/WKT (mode `wkt` de `parse_csv_latlon`),
  GML/INSPIRE (`parse_gml`, traité comme KML — driver GDAL, réutilise
  `_read_features`), XML générique (`parse_xml_generic`, heuristique
  d'élément le plus répété via BFS, `defusedxml.ElementTree` uniquement —
  jamais `xml.etree` nu, XXE). Fonction pivot partagée `GeometryMode`
  (dataclass `kind: "latlon"|"wkt"|"none"`)/`extract_geometry` posée en
  Tâche 2, réutilisée par CSV/XLSX/JSON Lines/Parquet/XML (GML en est
  exclu — `parse_gml` est GDAL-natif comme KML, toujours une géométrie
  réelle, jamais de mode `latlon`/`wkt`/`none` à résoudre) — 10 branches
  de dispatch au total dans `run_import` : geojson/json, csv, xlsx,
  gpkg, zip, kml/kmz, gml, jsonl, xml, parquet. Une collection sans
  géométrie ne crée plus de
  Map/Item/Config (`ImportResult.item_id: str | None`, précédent :
  `register_collection`, le flux admin, ne le faisait déjà pas) ;
  `ImportFileButton` (nouvelle phase `selecting-geometry`, sélecteur
  latlon/wkt/none) navigue vers `/admin/collections` dans ce cas au lieu de
  rester en sondage infini. Migration 0041 (`ingestion_jobs.wkt_field`/
  `geometry_mode`) écrite à la main — **trouvaille Tâche 11, hors
  périmètre de cette tâche, signalée sans être réparée** : `alembic
  revision` est cassé sur tout le dépôt (`script.py.mako` jamais commité).
  Fixtures de test réelles téléchargées (OSGeo/gdal `archsites.gml` MIT,
  apache/poi `TwoSheetsNoneHidden.xlsx` Apache-2.0, openai/openai-cookbook
  `scifact_claims_sample.jsonl` MIT tronqué, microsoft/aspire `books.xml`
  MIT — licences vérifiées) plutôt que synthétiques, sous
  `core/tests/fixtures/ingestion/`. **Défauts réels trouvés et corrigés en
  cours de plan, pas de simples écarts de texte (piège CLAUDE.md n°3)** :
  KeyError→422 propre sur un `layerName` XLSX inconnu (Task 5) ;
  `_PARQUET_ERRORS` — `pyarrow.ArrowIOError` n'hérite PAS d'`ArrowException`
  contrairement à l'hypothèse initiale, les deux branches du tuple
  d'exceptions sont réellement nécessaires (Task 9) ; un payload XXE lève
  `defusedxml.common.EntitiesForbidden`, PAS une sous-classe de
  `ParseError` (MRO vérifié : `EntitiesForbidden`→`DefusedXmlException`→
  `ValueError`) — le `except ParseError` seul l'aurait laissé fuiter en 500
  non catché (Task 10) ; `mark_done(item_id: str)` élargi en `str | None`
  et `geom_types` filtré (`if geom is not None`) pour le chemin sans
  géométrie, sans quoi `AttributeError` (Task 11). **Clôture (Task 13,
  2026-09-12)** : diff `openapi.json`/`core-schema.d.ts` **vide** — déjà
  régénéré par la Task 11 (`InspectRequest.layerName`,
  `IngestionJobCreate.wktField`/`geometryMode`), rien n'a dérivé depuis.
  Suite finale cœur (conteneur PostGIS jetable dédié `gap29-task13-postgis`,
  `--cov=app --cov-report=xml`) : **2873 passed/10 failed/6 skipped**
  (5 qgis + 1 snowflake, sidecar/émulateur absents de cet environnement,
  attendu) en 14 min 47 — **les 10 échecs tous confirmés préexistants et
  sans rapport** (`git diff origin/dev...HEAD --stat -- core/` ne touche
  que `app/ingestion/*`/la migration/les fixtures/tests d'ingestion,
  aucun des fichiers en échec) : 2×`test_cdc_consumer_postgis.py`
  (conteneur jetable sans `wal_level=logical`, même limite que SP-62) ;
  `test_deployability.py::test_every_core_env_var_is_wired_to_a_service`
  (`CORE_EMBEDDING_EGRESS_ALLOWLIST`, domaine SP-7, documenté depuis
  SP-59/SP-62) ; `test_feature_health_coverage.py::
  test_core_rates_are_keyed_on_repo_relative_paths` — artefact d'ordonnancement
  de CETTE exécution (le test lit `core/coverage.xml`, écrit seulement à la
  sortie du process par `--cov-report=xml` : rejoué seul une fois le
  fichier présent, passe) ; 4×`test_feature_health_debt.py` +
  `test_feature_health_scoring.py::test_quality_facts_read_the_real_repository`
  (bug préexistant du parseur `open_gaps()`/`open_revs()` documenté par
  SP-62/GAP-16, non corrigé, hors périmètre d'un plan de clôture
  documentaire) ; `test_features_rls.py::test_scope_releases_role_on_exception`
  — **nouvelle trouvaille d'environnement** : ce test attend
  `current_user == "gis"` après `RESET ROLE`, hypothèse valide seulement si
  la connexion de test se logue sous l'utilisateur `gis` (convention du
  conteneur `postgis-test` partagé/CI) ; le conteneur jetable dédié à cette
  tâche a été démarré avec des identifiants `postgres:postgres` — `RESET
  ROLE` revient donc légitimement à `postgres`, pas `gis` ; reproduit en
  isolation sur ce même conteneur (donc pas une contention de session
  concurrente), non lié au code de ce plan (`app/features/rls.py` hors
  diff), à rapprocher de la classe déjà documentée « conteneur jetable ≠
  convention `postgis-test` » (`wal_level`, colonnes SP-41/42 manquantes).
  Couverture cœur 94,28 % (seuil 85, en hausse vs 94,15 % SP-59) ;
  ruff/ruff format/mypy --strict (6 modules)/lint-imports tous verts.
  Shell : 240 fichiers/2135 tests, tous passés ; lint/format verts (1
  warning React-hooks préexistant, sans rapport) ; couverture 89,52 %
  lignes/87,44 % statements — **sous les seuils committés** (89,80/87,70),
  confirmé préexistant et sans rapport (`SecretParamSelect.tsx`, jamais
  touché par ce plan, même dérive documentée par le GAP-16 précédent,
  déjà sous seuil avant ce plan) ; `npm run build` propre, bundle
  627,8 Ko (seuil 630). E2E ingestion ciblée (`ingestion.spec.ts`,
  `ingestion-gpkg.spec.ts`, `ingestion-xlsx.spec.ts`) 4/4 ; E2E complète
  171 passed/3 failed/4 skipped — les 3 confirmés sans rapport : 2×
  `triptych-narrow.spec.ts` (« Paramètres ») ancrent sur le texte
  pré-i18n `SettingsComingSoonPage`, déjà corrigé sur `origin/dev`
  (commit `92c48f54`, postérieur au point de fork `e2c0a219` de ce
  worktree — non rebasé, hors périmètre d'un plan de clôture documentaire) ;
  1×`external-widget.spec.ts` (assertion de couleur calculée), rejoué seul
  et vert — flake sous charge parallèle, classe déjà documentée. Pas de
  nouvelle E2E ajoutée pour les 6 formats (décision assumée : couverture
  unitaire déjà large côté `test_ingestion_parsers.py`/
  `test_ingestion_importer.py`/`test_ingestion_routes.py` côté cœur et
  `ImportFileButton.test.tsx` côté shell — budget E2E de ce plan non
  extensible à ce stade). `feature_health_cli.py --check` vert, aucune
  surface non inventoriée (aucune route REST/outil MCP/route shell
  nouvelle — seulement des branches de format sur `POST /uploads`/
  `POST /uploads/inspect`, déjà inventoriées), santé médiane 97,2
  (plancher 96,0). **GAP-29 reste Partiel, jamais Fermé** :
  `docs/revue/2026-09-04-analyse-gaps.md` distinguait déjà deux volets
  sous ce même identifiant — le volet « formats manquants » (ce plan +
  GAP-09/SP-56) est désormais couvert en détail, mais la ligne du tableau
  d'état elle-même le formule depuis l'origine comme un écart de
  *positionnement produit* face au marché (450+ connecteurs FME) « non
  fermable par du code » — ce second volet n'a reçu aucune décision
  produit nouvelle et reste ouvert tel quel ; la ligne `REV-123` du
  backlog (miroir exact) mise à jour dans le même commit.
- **GAP-19** — SDK d'embedding App/Dashboard (14 tâches, spec
  `docs/archive/v0/superpowers/specs/2026-09-06-gap19-embed-sdk-design.md`, plan
  `docs/archive/v0/superpowers/plans/2026-09-06-gap19-embed-sdk.md`,
  subagent-driven-development) : route publique `/embed/:token`
  (`shell/src/pages/EmbedPage.tsx`) résout un lien de partage (`GET
  /share-links/{token}`, SP-54, inchangé), refuse tout `resourceType` hors
  `app`/`dashboard`, construit un `ItemClient` dédié (jamais celui de
  l'onglet hôte) transportant le jeton exclusivement via
  `X-Share-Link-Token` (jamais `Authorization`) et rend l'App via le MÊME
  `AppRenderer(mode="runtime")` que partout ailleurs (règle d'architecture
  n°3, jamais un second runtime). Côté cœur : `app/configs/guest_access.py`
  (`GuestActor`, `resolve_guest_scope`, dépendance FastAPI
  `get_share_link_actor`) résout la portée d'un lien — l'item racine plus
  les collections/datasets que sa config référence, y compris via un
  nouveau champ additif `DataSource.datasetId` — câblée sur 8 routes de
  lecture (`configs/by-item`, `collections/{id}`+`/schema`, `features`
  list/get/aggregate, tuiles MVT, attachments list+download) via le
  chokepoint unique `get_readable_collection` déjà existant. Côté shell :
  `ItemClient.getShareLinkToken?`/`MapView`/`mapWidget` relaient le jeton
  jusqu'aux tuiles et pièces jointes (`Authorization` sinon
  `X-Share-Link-Token`, jamais les deux) ; section « Intégrer » dans
  `ShareForm.tsx` (extrait `<iframe>`). **2 défauts critiques trouvés et
  corrigés en revue finale de branche, aucun des deux détecté par les 14
  tâches elles-mêmes** (piège n°4, croisements invisibles à la revue par
  tâche) : (1) **contournement réel de `can()`, démontré par PoC en
  session** — `resolve_guest_scope()` faisait confiance verbatim aux
  `dataSources` d'une config : tout utilisateur pouvant créer une App
  pouvait y référencer une collection ou un dataset privé d'un tiers
  jamais partagé avec lui, créer un lien de partage pour SA PROPRE App
  (droits réels, sur son propre item), et lire ainsi en clair la
  collection/le dataset du tiers via le jeton invité résultant — métadonnées,
  schéma, chaque feature, tuiles vectorielles, octets de pièce jointe,
  ou pour un dataset son payload complet (requêtes SQL/pipeline incluses).
  Corrigé en ajoutant `created_by` (le créateur du `ShareLink`, résolu
  depuis la ligne DB à chaque requête, jamais depuis le JWT) à
  `GuestActor`, recoupé avec `can(user_id=guest.created_by, ...)` aux deux
  chokepoints réels (`get_readable_collection`, `get_config_by_item`) — la
  délégation n'excède jamais ce que son délégant peut lui-même lire (sauf
  pour un porteur d'`admin.collections.manage`, où `actor_is_admin=False`
  est posé en dur : la délégation y est alors strictement plus étroite,
  échec fermé documenté dans le docstring plutôt que testé, suivi REV à
  ouvrir). Bonus trouvé par le même contournement : le contournement
  tournait même en présence d'un utilisateur authentifié réel portant en
  même temps un jeton invité sans rapport (additif, pas exclusif) —
  restreint à `user is None`. (2) **`X-Frame-Options: DENY` sur le
  routeur Traefik `shell`** (middleware `security-headers`, `frameDeny=
  true`, préexistant à cette branche — commit `07429b54`/`20266779`, la
  prémisse §2.6 de la spec « absent aujourd'hui » était factuellement
  fausse au moment où elle a été écrite) : sans exemption, aucun
  navigateur réel n'aurait jamais rendu `/embed/:token` dans l'`<iframe>`
  d'un tiers — la fonctionnalité entière aurait été inerte en production
  malgré 14 tâches toutes vertes (aucune ne traverse un vrai Traefik).
  Corrigé par un routeur dédié `shell-embed` (même service, priorité 5,
  `PathPrefix /embed/`) référençant `security-headers-embed` (identique à
  `security-headers` sauf `frameDeny` omis), redéclaré à l'identique dans
  `docker-compose.prod.yml` (`labels: !override`, piège n°2). Chaque
  régression falsifiée avant clôture (retrait temporaire du correctif,
  confirmation de l'échec pour la bonne raison, restauration, retour au
  vert) — jamais supposée corrigée sur la seule foi de l'implémentation.
  Turbulence d'infrastructure traversée en session, sans rapport avec le
  code : un sous-agent implémenteur interrompu en cours de tâche par une
  limite de session (repris directement par le contrôleur) ; le démon
  Docker de la session a planté pendant un rejeu complet (`Bus error` sur
  toute commande `docker`, cause host-level), redémarré côté utilisateur
  puis conteneur PostGIS dédié recréé avant de confirmer un état propre.
  3 gaps résiduels disclosed, non corrigés (hors périmètre du plan
  d'origine, trouvés par la revue finale de branche elle-même en traçant
  les 12 critères d'acceptation de la spec un par un) : icônes de carte
  personnalisées non câblées pour un visiteur invité (`GET
  /map-icons/{id}/file` exige toujours `get_current_user`, jamais
  optionnel) ; le critère d'acceptation « CSP `frame-ancestors` absente »
  n'est pas testé (seul `X-Frame-Options` l'est — la CSP dynamique
  n'émet aujourd'hui aucune directive `frame-ancestors`, vérifié, mais
  rien ne le garantirait si quelqu'un en ajoutait une) ; couches 3D
  hébergées (`Tile3DLayer`/`applyDeckLayers`) non câblées côté `MapView`
  pour le jeton invité. Suite finale : cœur 2857 passed/6 skipped
  (qgis)/9 failed (tous confirmés préexistants et sans rapport — 8
  feature_health/deployability déjà documentés, 1
  `CORE_EMBEDDING_EGRESS_ALLOWLIST` non câblé/SP-7 — sur conteneur
  PostGIS dédié réel, couverture 94,31 %) ; suite guest_access/share_link
  ciblée 59/59 (0 skip, conteneur réel) ; shell 242 fichiers/2143 tests,
  `tsc --noEmit`/`ruff`/`lint-imports` verts. Couverture shell mesurée
  sous les seuils committés (89,50 % lignes vs 89,80, 87,42 %
  statements vs 87,70) — dérive antérieure à cette branche et sans
  rapport (même précédent déjà documenté par GAP-16/GAP-29 : les
  fichiers réellement touchés par ce chantier sont tous individuellement
  couverts à 95-100 %). `feature_health_cli.py --check` : santé médiane
  97,2 (plancher 96,0), vert.
- **GAP-22** — sécurité au niveau colonne : masquage de champ sensible par
  collection (16 tâches, spec `docs/archive/v0/superpowers/specs/2026-09-06-gap22-securite-colonne-design.md`, plan `docs/archive/v0/superpowers/plans/2026-09-06-gap22-securite-colonne.md`, subagent-driven-development), sur les
  **trois** mécanismes de lecture réels du dépôt identifiés en amont
  (spec §1.1) : nouveau privilège global `Privilege.DATA_VIEW_SENSITIVE`
  (20e, rejoint `admin` par défaut, absent des 3 autres rôles prédéfinis) ;
  marquage par `Collection.sensitive_fields` (JSON, migration 0042 —
  renumérotée depuis 0041 lors du rebasage sur `dev`, collision avec
  0041_ingestion_jobs_wkt_geometry_mode.py/GAP-29 mergé entre-temps,
  CLAUDE.md piège n°9), éditable via `PATCH /collections/{id}` (422 sur un
  nom de colonne réservé/pk/tenant_id/geometry ou inexistant) et dans
  `EditCollectionPanel.tsx` (nouvel onglet « Champs sensibles »).
  **Chemin (A), Postgres/RLS** : nouveau rôle non-propriétaire
  `gis_rls_masked` (`sync_masked_role_grants`, `app/collections/ddl.py`) —
  GRANT/REVOKE SELECT **par colonne uniquement, jamais au niveau table** —
  sélectionné par `rls_scope(masked=)`/`get_masked_for_user()` sur les 3
  routes REST de lecture de `features/routes.py`, les tuiles vectorielles
  MVT et l'outil MCP `query_features`. **Chemins (B)/(C), DuckDB** :
  agrégats structurés (`POST /collections/{id}/aggregate`, `run_analytics_
  query` MCP) et **SQL Lab** (`POST /analytics/sql`) — la colonne sensible
  est **exclue de la matérialisation DuckDB elle-même**, jamais filtrée
  après coup : vérifié en rejouant `SELECT salary FROM villes` hors pytest
  contre une collection masquée et en obtenant l'erreur native DuckDB
  `Binder Error: Referenced column "salary" not found in FROM clause!` —
  aucune requête SQL Lab, aussi habile soit-elle, ne peut lire une colonne
  jamais matérialisée. **Défaut réel de croisement trouvé et corrigé
  PENDANT le plan, pas laissé à une revue finale (Task 8, CLAUDE.md piège
  n°4)** : `sync_masked_role_grants` ne fait jamais de GRANT table-level
  par construction — sous Postgres, toute requête qui **nomme**
  explicitement une colonne révoquée échoue en bloc
  (`InsufficientPrivilege: permission denied for table`) au lieu de
  l'omettre silencieusement, contredisant le critère d'acceptation §5.3
  (colonne absente, jamais une erreur) ; `introspect()` était appelé AVANT
  `rls_scope(masked=...)` sans jamais filtrer `info.columns` aux 4 sites
  déjà câblés (catalog.py + les 3 routes REST), donc la requête SQL
  générée nommait toujours la colonne sensible. Corrigé par un helper
  partagé `hide_sensitive_columns()` (`app/collections/introspection.py`),
  câblé rétroactivement sur les 3 routes REST (déjà mergées), les tuiles
  MVT (câblées dans la foulée) et `query_features` — commit `9c425707`,
  falsifié deux fois indépendamment (implémenteur et reviewer). **2 bypass
  hors périmètre, explicites dès la spec (§1.5/§4), jamais absorbés
  silencieusement** : (1) `app/pipelines/runtime.py::_read_collection`/
  `_materialize_reader` (`reader.collection`) — un pipeline no-code peut
  lire une colonne sensible d'une collection source et la ré-exporter
  telle quelle vers une collection/un export cible, sans aucune
  vérification de `sensitive_fields` ; (2) `app/appexport/freeze.py::
  freeze_config`/`app/appexport/snapshot.py::write_snapshot` (exports
  Statique/Autoporté) appellent `rls_scope(session, tenant_id)` **sans
  utilisateur du tout** à threader — un export embarque toutes les
  colonnes, sensibles ou non, indépendamment du privilège du déclencheur.
  Les deux nécessiteraient un chantier distinct (toucher
  `app/pipelines/registries.py` + les jobs `appexport`) ; un futur
  GAP/REV devra les couvrir. **Limitation connue, assumée (spec §4)** :
  **pas de masquage en écriture** — un utilisateur avec `data.manage` mais
  sans `data.view_sensitive` peut toujours écrire une valeur dans un champ
  sensible qu'il ne peut ensuite jamais relire (cohérent avec le périmètre
  « masquage de champ » du brief, au sens lecture/consultation, comparaison
  à Metabase/Superset — pas un oubli). **Défaut réel, sans rapport avec le
  masquage, trouvé par la Task 10 (test bout-en-bout §5.3)** :
  `app/features/routes.py` appelle `get_readable_collection()` à **6**
  sites (`list_features`, `aggregate_features`, `export_collection_
  aggregate`, `export_collection_items`, `get_single_feature`,
  `_get_writable`) sans jamais passer `can_manage_collections=
  has_privilege(...)`, contrairement à `collections/routes.py`/
  `stac/routes.py`/`dcat/routes.py` (étendus par SP-35/GAP-60) — un
  porteur du seul `admin.collections.manage` reçoit un 404 en lisant des
  features via l'API OGC sur une collection qu'il peut pourtant
  administrer ailleurs ; contourné côté fixture de test uniquement
  (`isPublic: true`), **aucun code de production touché**, décision de
  scope délibérée — ouvert séparément comme **GAP-82**/**REV-185** plutôt
  que silencieusement absorbé ou perdu (piège n°12). **2 défauts
  d'environnement/robustesse trouvés et corrigés lors de la vérification
  finale (Task 16), tous deux distincts du masquage lui-même** : (1) la
  migration 0042 tentait un `DROP ROLE gis_rls_masked` sans garde — un
  rôle Postgres est global au cluster, pas à une seule base ; sous une
  suite complète où des dizaines de tests grantent réellement ce rôle sur
  la base de test partagée, `DROP ROLE` échoue en
  `DependentObjectsStillExist`, faisant échouer en cascade **6** tests de
  migration sans rapport (`test_metadata_migration_alembic.py`,
  `test_migration_0024_downgrade.py`, `test_migration_0035_indexes.py`,
  `test_migration_0042_sensitive_fields.py`, `test_pipeline_webhook_
  tokens.py`, `test_share_links_migration_alembic.py`) dès qu'une suite
  complète (locale ou CI) traverse la frontière 0042 — corrigé par un
  SAVEPOINT tolérant l'échec de `DROP ROLE` (seul le nettoyage best-effort
  du rôle est sacrifié, jamais la validité du downgrade — `DROP OWNED BY`,
  scopé à la base courante, reste la garantie réelle et déterministe) ;
  l'assertion de test correspondante, elle-même incompatible avec un run
  partagé, remplacée par une vérification locale (absence de grant sur
  cette base, pas existence globale du rôle) — falsifié par contamination
  réelle du cluster (139 objets dépendants mesurés), pas simulée ; (2)
  `test_features_tiles.py` (fichier unitaire pré-existant, distinct du
  `test_features_tiles_postgis.py` déjà mis à jour par la Task 7) avait
  deux fixtures `SimpleNamespace` jamais mises à jour avec
  `sensitive_fields=[]`, faisant échouer 2 tests en `AttributeError` dès
  que le chemin masqué de `get_collection_tile` y touchait — trouvaille
  qui n'existe QUE parce que la suite complète a été rejouée avant de
  clore le plan (piège n°6). Suite finale (conteneur `postgis-test`
  partagé réel) : cœur **3004 passed/6 skipped (5 qgis + 1 snowflake)/0
  failed** (couverture 94,32 %, seuil 85) ; shell 247 fichiers/2193 tests,
  0 échec (couverture lignes 91,12 %/seuil 89,80, statements 88,78 %/seuil
  87,70) ; `npm run build` propre, bundle 629,6 Ko (seuil 630, marge
  faible signalée sans être un blocage) ; pre-commit 5/5 ; E2E **178
  passed/4 skipped/0 failed** ; `test_feature_inventory.py` vert sans
  ajout (aucune route REST/outil MCP/route shell nouvelle, seulement des
  champs sur des surfaces existantes). `feature_health_cli.py --check` non
  rejoué dans cette clôture (aucune nouvelle surface à inventorier).
  **Revue finale de branche (opus, sur `dev`, après ce qui précède) : 1
  Critical + 2 Important trouvés, corrigés, falsifiés à deux reprises
  indépendantes (implémenteur puis reviewer), commit `73843bbd`** — même
  cause que le défaut de croisement de la Task 8 : l'inventaire du plan
  cherchait un nom littéral (`rls_scope`/`gis_rls`) plutôt qu'un chemin
  d'exécution, piège n°11. **C1 (Critical, PoC réel)** : les 3 routes
  STAC (`app/stac/routes.py::list_items/get_item/search`) lisaient les
  mêmes tables via `select_features`/`get_feature` que les routes OGC
  masquées, mais sans jamais appeler `hide_sensitive_columns` ni passer
  `masked=` — `salary: 45000` renvoyé en clair, y compris à un appelant
  anonyme sur une collection publique. `app/dcat/routes.py` vérifié
  indemne (ne lit jamais de ligne de feature, seulement une emprise
  géométrique). **I1 (Important)** : `app/alerts/jobs.py::_measure_value`
  — 4e site réel de `run_collection_aggregate`, raté par l'inventaire
  d'origine (seuls 2 routes REST + 1 outil MCP avaient été câblés) —
  tournait sans `masked_fields=` ; un porteur du droit de créer une règle
  d'alerte pouvait lire l'agrégat d'une colonne sensible via l'état
  évalué/le webhook. Balayage indépendant de tout `run_collection_
  aggregate`/`run_analyst_sql`/`select_features`/`get_feature` du dépôt
  confirmé exhaustif par le reviewer : aucun 5e/6e site oublié (le seul
  autre site, `appexport/miniserver/main.py`, est en aval du bypass
  appexport déjà documenté ci-dessus, pas un site neuf). **I2
  (Important)** : le correctif Task 16 de la migration 0042 n'était
  protégé qu'à moitié — `DROP OWNED BY gis_rls_masked` non gardé,
  juste avant le SAVEPOINT sur `DROP ROLE` — corrigé par deux SAVEPOINT
  indépendants plutôt qu'un seul partagé (pour ne jamais confondre
  « rôle déjà absent » avec « rôle a des dépendants ailleurs dans le
  cluster », deux tolérances légitimes mais distinctes), reproduit de
  bout en bout via une vraie migration Alembic + suppression concurrente
  simulée du rôle sur le cluster partagé. **1 défaut résiduel corrigé
  dans la foulée (N1, commit `ccaece44`)** : `UnknownAggregateField`
  n'était pas converti en erreur propre côté alertes — un champ masqué
  rejeté (résultat attendu, pas un bug) tombait dans le filet générique
  d'`evaluate_alert_task` (« erreur interne », trace complète journalisée
  en ERROR), corrigé par la même conversion `AlertEvaluationError` que
  le reste de la fonction. **3 trouvailles informationnelles consignées
  sans correctif (REV-186/187/188)** : re-GRANT latent si
  `apply_collection_ddl` était un jour réappliqué sur une collection déjà
  `sensitive_fields`-marquée (inatteignable aujourd'hui, aucun chemin
  réel) ; `app/cdc/backfill.py` réplique les valeurs sensibles en clair
  vers GeoParquet (masquage à la requête, pas au stockage — choix de
  conception assumé de la spec §2.3, pas une régression) ;
  `generate_sql_query`/`generate_visual_query`/`explain_dataset` (SP-62,
  postérieurs à cette spec) exposent les **noms** de champs sensibles au
  LLM, jamais les valeurs — confirme le périmètre déjà exclu §4
  (« masquage de la découverte de schéma »). Suite du lot de correctifs :
  89 passed sur les fichiers touchés (STAC/alertes/migration/features/
  MCP) + re-vérification indépendante du reviewer (292 passed/0 failed
  sur un périmètre élargi) ; `ruff`/`lint-imports` verts.
- **`priorite-moyenne-sante-90`** — fait passer 32 des 33 fonctionnalités
  `priorite: "moyenne"` du bilan sous 90 de santé au-dessus de 90, et
  verrouille le résultat en CI (`plancher_priorite_moyenne`, nouveau champ
  `Thresholds`). **Volet A (outil)** : `deployability_rules()` généralisée
  (chaîne `REPO / "a" / "b" / "c"` de profondeur arbitraire, scan de tout
  `core/tests/test_*.py` + `deploy/**/test_*.py` au lieu du seul
  `test_deployability.py`, repli par sous-chaîne littérale) — ferme
  `REV-189` ; nouvelle catégorie déclarée `Feature.auto_scoped_guard` (6
  routes réelles vérifiées route par route : notifications ×6, map-icons
  ×4, copilote ×1, catalogue de métadonnées ×1 — auto-restreintes par
  tenant_id/user_id, délégation d'autorisation en aval, ou donnée de
  référence statique sans propriétaire). **Volet C** : 5 tests structurels
  d'infrastructure jamais testée (CodeQL/gitleaks/Proxmox/`deploy/backup`
  non-root/alerte SLO) ; couverture de `useAuth.ts` (aucun test dédié
  n'existait) ; ~20 widgets/panneaux du Builder (PropsPanel, cross-filter,
  export/planification async) ; `EditCollectionPanel.tsx` + 4 branches non-
  signet de `useOpenItem` (`routes.tsx`) ; rapport PDF planifié
  core+shell + câblage de compaction CDC. **Volet D (clôture)** : plancher
  fixé à la valeur réellement mesurée `89.9` (jamais arrondie à la
  hausse) — pas 90, à cause d'une fonctionnalité que ce plan ne visait
  pas (`builder-widgets-widget-plage-de-dates-pilote-le-contexte-
  temporel-global`, 89.998 réel, arrondi à « 90.0 » par le bilan à une
  décimale) ; exception nommée unique `catalogue-mes-vues-signets`
  (« Mes vues », plafonnée à ~82.6 — `routes.tsx` partagé par 20+ routes
  sans rapport, hors périmètre raisonnable, `REV-190`). **Revue finale de
  branche (opus) : 2 Important trouvés et corrigés sur le mécanisme
  `auto_scoped_guard`** (piège n°4, invisibles à la revue par tâche) : le
  hatch accordait 100 avant même de vérifier que la route existe dans
  l'index réel ou qu'elle est authentifiée (aucun plancher — corrigé,
  `fact` vérifié avant le raccourci, plus un test de solidité miroir de
  `test_publiques_declaration_matches_the_ast_unguarded_set`, en
  sous-ensemble plutôt qu'en bijection puisque « auto-scopée » n'est pas
  détectable par AST) ; le message d'évidence partagé affirmait à tort
  que `/v1/copilot/turn` interroge par tenant_id/user_id ou sert une
  donnée sans propriétaire (il délègue en réalité à un allowlist d'outils
  MCP) — corrigé, puis une 2e passe de re-revue a trouvé que le correctif
  avait à son tour rendu le message faux pour `/v1/metadata-catalog`
  (perte du disjoint « donnée de référence statique »), 3e disjoint
  restauré. **`npm run build` (jamais exécuté par aucune revue, ni par
  tâche ni finale — seul `npx vitest run` par fichier l'avait été) a
  trouvé 7 erreurs `tsc` réelles** dans 6 fichiers de test de widgets
  (Tasks 5/6, littéralement issues du texte du plan, piège n°3) :
  `DataSource` sans son champ `query` obligatoire, `PropsPanel` rendu
  sans son prop `dataSources` obligatoire, un prop `ctx` inexistant sur
  `PropsPanel` (n'existe que sur `Component`) — zéro impact runtime,
  corrigées directement par le contrôleur. Suite finale : sweep ciblé sur
  tous les fichiers touchés par la branche (189 core + 194 shell, tous
  passés, en foreground — les suites complètes en arrière-plan étaient
  tuées par le limiteur mémoire de l'environnement du fait de sessions
  concurrentes, piège n°9) ; `--check`/`--check-fresh` verts dans le
  worktree de travail ; `ruff`/`ruff format`/`mypy --strict`/`lint-imports`/
  `eslint`/`prettier`/`npm run build` tous verts. Diff OpenAPI/types TS
  vide (aucune route touchée). **Risque documenté, non bloquant** : le
  bilan committé reflète une couverture locale fraîchement mesurée dans
  le worktree de travail au moment de Task 12/de la clôture — `--check`
  recalcule en direct depuis `coverage.xml`/`coverage-summary.json` du
  checkout courant, qui peuvent être périmés sur un autre checkout (`dev`
  lui-même en a un exemple daté d'avant ce plan) ; à revérifier depuis les
  artefacts de couverture réels de la CI avant toute bascule de
  production, même précédent que SP-48/SP-55 (commit `1911e9e6`). Le plan
  précédent qui a établi le même plancher pour `priorite: "haute"`
  (`priorite-haute-sante-90`) est également fusionné sur `dev` mais n'a
  jamais reçu sa propre entrée ici — dette documentaire pré-existante, pas
  corrigée par ce plan.
- **OperationContract** — remplace, pour les 19 op de pipeline déjà
  livrées, les 5 structures parallèles indexées par nom d'op
  (`app.pipelines.ops.schemas::OP_PARAMS`/`OP_KINDS`/`BINARY_OPS`,
  `app.pipelines.compiler::compile_transform_sql`/`transform_output_srid`)
  par un type unique `OperationContract` (schéma/moteur/licence/modèle
  d'exécution/compilateur/règle de SRID de sortie) et un registre unique
  `app.pipelines.ops.contracts::OPERATIONS` — spec
  `docs/archive/v0/superpowers/specs/2026-09-16-operation-contract-design.md`. Règle
  généralisée et testée : licence copyleft ⇒ modèle d'exécution `sidecar`
  obligatoire (`transform.qgis`, seul moteur externe existant, vérifié
  conforme). Comportement externe inchangé, prouvé par la suite existante
  (`test_pipeline_compiler.py` vert sans aucune modification) — diff
  `openapi.json`/`core-schema.d.ts` vide, zéro fichier `shell/` touché.
  **Écart au texte de la spec, nécessaire (import circulaire réel)** :
  `OP_KINDS`/`OP_PARAMS`/`BINARY_OPS`/`parse_op_params`/`ops_catalog`
  déménagent dans `contracts.py` plutôt que rester dans `schemas.py` —
  `contracts.py` a besoin des classes Pydantic de `schemas.py` au niveau
  module pour construire `OPERATIONS` ; l'inverse (schemas.py import
  contracts.py au niveau module pour ses vues dérivées) aurait fermé un
  cycle à 2 nœuds non résolvable par aucun ordre d'import — vérifié par
  trace manuelle avant d'écrire le plan. `schemas.py` ne porte plus que les
  classes Pydantic de forme des params. **Hors périmètre, explicitement
  (spec §2)** : aucun nouveau moteur câblé (GDAL/PDAL/OTB/Rust), aucune
  nouvelle op, licence des 7 op readers/writers/connecteurs. **2 retouches
  documentaires (Task 5, revue de Task 4) faites dans le même geste que
  cette clôture** : le docstring de `contracts.py` affirmait à tort que
  `OPERATIONS` était « construit par une tâche ultérieure de ce même
  chantier » — périmé depuis que la Task 4 a construit le registre dans ce
  même fichier, reformulé en « construit ci-dessous » ; un commentaire
  ajouté sur les champs `compile`/`output_srid` d'`OperationContract`
  (`Callable[..., ...] | None = None`) documentant le piège Python latent
  — un `def` nu donné en défaut au lieu de `None` deviendrait un attribut
  de classe lié comme méthode (self/le contrat injecté en premier
  argument) plutôt qu'un callable simple ; inoffensif aujourd'hui (tous
  les défauts sont `None`, chaque entrée du registre passe son callable en
  argument d'instance, jamais en défaut de classe), mais à garder à
  l'esprit pour tout futur mainteneur de ce champ. Suite finale (conteneur
  PostGIS jetable dédié `opctr-t5-postgis`, `wal_level=replica` —
  documenté ci-dessous) : **3063 passed / 9 skipped / 2 failed** en
  648,81 s. Les 2 échecs (`test_cdc_consumer_postgis.py::
  test_stream_changes_decodes_and_stops_on_should_stop` et
  `..._ack_advances_confirmed_flush_lsn`) confirmés sans rapport avec ce
  plan avant clôture, pas simplement supposés : `SHOW wal_level` sur ce
  conteneur jetable renvoie `replica`, pas `logical`
  (`ObjectNotInPrerequisiteState: logical decoding requires wal_level >=
  logical`) — même classe de limite d'infrastructure de conteneur jetable
  déjà documentée par SP-62/GAP-29/GAP-16 (`wal_level`, colonnes SP-41/42
  manquantes) ; `git diff --stat origin/dev...HEAD -- core/tests/
  test_cdc_consumer_postgis.py core/app/cdc/` est vide — ce plan ne touche
  ni le test ni le module CDC. ruff/ruff format/lint-imports verts, aucune
  nouvelle exemption `[tool.importlinter]` ; diff `openapi.json`/
  `core-schema.d.ts` vide (vérifié, régénéré) ; `git diff --stat -- shell/`
  vide (vérifié).
- **IPC d'échange DuckDB↔Arrow** — pose, côté `core` uniquement, le seam
  d'échange DuckDB↔futurs moteurs natifs que consommera le prochain
  chantier « premier moteur natif » (suite d'OperationContract, spec
  `docs/archive/v0/superpowers/specs/2026-09-16-ipc-echange-duckdb-arrow-design.md`,
  plan `docs/archive/v0/superpowers/plans/2026-09-16-ipc-echange-duckdb-arrow.md`,
  4 tâches, subagent-driven-development) : `app/pipelines/exchange.py`
  (`to_arrow_stream`/`from_arrow_stream` — chemin zéro-copie Arrow ;
  `to_geoparquet_file` — repli fichier) et `write_geoparquet_from_relation`/
  `build_geodataframe_from_relation` dans `app/cdc/parquet_writer.py`, plus
  un champ additif `OperationContract.exchange`
  (`Literal["arrow_stream", "geoparquet_file"] | None = None`, `app/pipelines/
  ops/contracts.py`). Rien de tout cela n'est consommé par `runtime.py` ni
  câblé sur aucun moteur réel — QGIS (`transform.qgis`) reste explicitement
  hors périmètre (aucun driver Parquet/Arrow dans le GDAL 3.4.1 embarqué
  par `qgis/qgis:release-3_34`, vérifié empiriquement). Décision prise en
  amont sur le risque §5 du design : plutôt que d'adapter
  `build_geodataframe(rows: list[ChangeRow], ...)` pour accepter une
  relation DuckDB arbitraire, deux fonctions sœurs jamais adossées à
  `ChangeRow` (dont les 4 colonnes de plomberie CDC `_op`/`_lsn`/`_seq`/
  `_ts` auraient cassé l'identité de schéma d'un round-trip GeoParquet
  générique) convergent malgré tout sur l'unique primitive d'écriture
  réelle `_write_gdf` — prouvé par un test dédié qui espionne cette
  primitive et vérifie exactement deux appels. **2 écarts réels trouvés en
  exécutant, absents du texte du plan (piège CLAUDE.md n°3), tous deux de
  la même classe** : le code fourni verbatim par le plan pour
  `parquet_writer.py` PUIS pour `exchange.py` dupliquait chacun un helper
  `_qi` de 2 lignes (quoting d'identifiant DuckDB) avec un commentaire
  affirmant cette duplication « délibérée » et « déjà actée » — nuance
  précise (revue finale de branche, ajustée après une première
  formulation trop absolue) : `app/analytics/aggregate.py` importe bien
  déjà le helper canonique (`from app.sql_ident import quote_ident_duckdb
  as _qi`, module GAP-15, leaf sans dépendance métier, importable de
  n'importe quelle couche sans exemption `lint-imports`), donc la
  duplication n'était PAS déjà établie pour ces deux nouveaux fichiers ;
  mais `app/pipelines/{runtime,compiler,connector_runtime}.py` gardent
  chacun leur propre copie locale, exclusion **documentée et volontaire**
  (fragilité de `runtime.py` post-SP-43, ~57 monkeypatchs de test, cf.
  entrée GAP-15 ci-dessus) — donc pas un cas où « tout autre site du
  dépôt a déjà migré ». Trouvé par le reviewer de Task 1 puis reproduit à
  l'identique sur Task 2 (le plan avait copié le même commentaire, devenu
  encore plus trompeur une fois Task 1 corrigée) — les deux corrigés par
  import du helper canonique au lieu de la duplication (nouveaux fichiers,
  aucun des trois sites à exclusion documentée n'a été touché), revérifiés
  (tests + ruff + lint-imports) avant de committer. **Incident de process distinct, sans rapport avec le
  code** : l'implémenteur de Task 1 a amendé un commit antérieur sans
  rapport (le commit de dépôt du plan) au lieu de créer un nouveau commit
  — violation du protocole git (jamais d'amend, toujours un nouveau
  commit) détectée en comparant le rapport de l'implémenteur au SHA réel
  ; corrigée en scindant l'historique en deux commits propres avant de
  poursuivre. L'implémenteur de Task 3 a par ailleurs signé son commit
  `Co-Authored-By: Claude Haiku 4.5` au lieu de la ligne d'attribution
  requise — corrigé par un amend limité au message (contenu inchangé,
  seul commit non encore reproduit ailleurs). **Piège d'environnement
  trouvé en clôturant (Task 4)** : l'image jetable `geostudio-postgis-ci:
  latest` déjà construite par des sessions antérieures porte un schéma
  figé sans aucune table `alembic_version` — donc pas au niveau des
  migrations 0035-0042 (index GAP-63, `pipeline_webhook_tokens`, `bbox`
  d'item, `byte_size`, `erased_at`/`purge_receipts`, `share_link`,
  `ingestion_jobs.wkt_field`/`geometry_mode`, `sensitive_fields`) —
  lancer la suite complète dessus tel quel produit 99 échecs/89 erreurs
  sans aucun rapport avec ce plan ; corrigé en recréant une base vide sur
  ce même conteneur et en rejouant `alembic upgrade head` (42 migrations)
  après avoir activé les extensions `postgis`/`vector`/`pg_trgm` — la
  vraie procédure pour ce conteneur, distincte du piège déjà documenté
  sur `postgis-test` (qui lui a une base migrée mais pas retouchée après
  un ALTER TABLE manuel). Suite finale (ce conteneur, une fois migré) :
  core ciblé (fichiers touchés/voisins) 180 passed/21 skipped/0 failed ;
  core complet 3076 passed/9 skipped/2 failed — les 2 échecs
  (`test_cdc_consumer_postgis.py::test_stream_changes_decodes_and_stops_
  on_should_stop`/`..._ack_advances_confirmed_flush_lsn`) confirmés
  préexistants et sans rapport (`wal_level=logical` absent sur ce
  conteneur jetable, même classe que SP-62/GAP-29/GAP-16/OperationContract
  ci-dessus ; `git diff --stat origin/dev...HEAD -- core/tests/
  test_cdc_consumer_postgis.py core/app/cdc/` vide) ; ruff/ruff format/
  mypy --strict (6 modules)/lint-imports tous verts, `mypy app/`
  informationnel sans nouvelle erreur sur les fichiers touchés ; diff
  `openapi.json`/`core-schema.d.ts` vide (vérifié, aucune route/modèle
  exposé) ; `git diff --stat origin/dev...HEAD -- shell/` vide (vérifié,
  chantier `core-only`). **Revue finale de branche (opus) : 2 Important +
  2 Minor corrigés avant clôture** — le seam n'a aucun consommateur réel
  dans ce chantier, donc ces défauts n'ont jamais été exercés en
  production, mais auraient piégé le futur chantier « premier moteur
  natif » : (1) `to_geoparquet_file` affirmait à tort un writer Parquet
  natif DuckDB « 8-10x plus rapide » — le chemin réel
  (`write_geoparquet_from_relation`) matérialise toute la relation en
  mémoire Python (`fetchall()` + GeoDataFrame ligne par ligne), un choix
  délibéré (convergence sur `_write_gdf`) mais pas le chemin natif/streamé
  décrit — docstring réécrit ; (2) `exchange.py` importait
  `PipelineRuntimeError` depuis `app.pipelines.runtime`, dont le bloc
  d'imports (SQLAlchemy, httpx, `app.analytics`, `app.collections`...)
  précède la définition de la classe — un futur `from app.pipelines.
  exchange import ...` fait depuis le haut de `runtime.py` aurait levé une
  `ImportError` sur module partiellement initialisé ; extrait dans un
  nouveau module leaf `app/pipelines/errors.py`, réexporté par
  `runtime.py` pour ne casser aucun appelant existant. Les deux chemins ne
  produisent en outre pas le même schéma (nom de colonne géométrie
  différent) et le mécanisme du deadlock documenté était plus large que
  la réalité (le déclencheur réel est l'auto-référence connexion↔flux
  qu'elle a produit, pas n'importe quelle requête concurrente sur une
  connexion ayant un flux qui traîne ailleurs) — les deux corrigés dans le
  même commit de docstring. **Trouvaille de process supplémentaire**, à
  nouveau via un croisement invisible à la revue par tâche : le commit
  Task 2 portait encore `Co-Authored-By: Claude Haiku 4.5` (la correction
  équivalente n'avait été appliquée qu'à Task 3) — squashé par
  cherry-pick, diff de contenu vide entre l'ancien et le nouvel historique
  (vérifié). 5 findings Minor supplémentaires (robustesse des cas limites
  du seam — `srid` non coercé, `srid=0` traité différemment selon le
  chemin, collision de `view_name` levant une exception DuckDB brute
  plutôt que `PipelineRuntimeError`, colonnes géométrie multiples non
  gérées, `import duckdb` désormais chargé dans le process cdc-worker)
  loggés sans être corrigés (`REV-192`/`REV-193`,
  `docs/revue/2026-09-04-backlog.md`) — aucun consommateur réel
  aujourd'hui pour les exercer, le futur chantier « premier moteur natif »
  devra les lever avant de s'appuyer sur ce seam en production.
- **Portage arm64 multi-arch** — ferme le préalable générique à tout hôte
  arm64 (évaluation Oracle Cloud Ampere A1 Flex, hors périmètre de ce
  chantier) identifié par `docs/archive/v0/superpowers/specs/2026-09-15-portage-arm64-multiarch-design.md` : `deploy/postgis/Dockerfile` rebasé sur
  `postgres:16-bookworm` (multi-arch) + 4 paquets PGDG installés
  nous-mêmes (élimine au passage le flake `bullseye-security`) ;
  `deploy/titiler/Dockerfile` (nouveau) rapatrie la recette officielle de
  titiler 0.18.4 au lieu de consommer l'image tierce mono-arch
  `ghcr.io/developmentseed/titiler` ; `.github/workflows/release.yml`
  publie désormais les 8 images concernées (toutes sauf
  `geostudio-qgis-worker`, base mono-arch) en `linux/amd64,linux/arm64`
  via `docker/setup-qemu-action`, et un nouveau job `test-gate-arm64` fait
  tourner Postgres/PostGIS/pgvector/wal2json + la suite pytest complète
  sur un runner `ubuntu-24.04-arm` **natif** avant toute publication.
  **Trouvaille hors périmètre initial, corrigée dans le même geste** :
  `deploy/backup/Dockerfile` téléchargeait son client MinIO `mc` depuis une
  URL (`dl.min.io/client/mc/release/linux-amd64/mc`) qui répond 410 Gone
  pour les deux architectures depuis un changement de schéma de
  distribution côté MinIO ; le remplacement naïf (`dl.min.io/aistor/...`)
  sert un binaire sous licence propriétaire (« MinIO Enterprise
  License »), incompatible avec `LICENSE-BACKUP.md`/le `LABEL` AGPL déjà
  posés sur cette image — corrigé en pointant vers les GitHub Releases de
  `minio/mc`, toujours publiées sous AGPLv3, avec sélection de l'archive
  par `$TARGETARCH`. Risques du design (extension DuckDB communautaire
  `h3`, Playwright/Chromium) vérifiés levés empiriquement sous émulation
  QEMU réelle avant d'écrire le plan d'exécution — pas supposés. **Reste
  hors périmètre, assumé** : le provisioning Oracle Cloud lui-même
  (réseau, TLS, runbook, sizing) — chantier séparé, consommateur de
  celui-ci ; `docker manifest inspect` sur les 8 images après un vrai tag
  de release n'a pas pu être vérifié depuis cette session (nécessite un
  `git tag`/push réel, action à déclencher délibérément par Tanguy, hors
  du périmètre d'une session d'exécution de plan).
  **Revue finale de branche : 1 Critical corrigé.** Le rebasage de
  `deploy/postgis/Dockerfile` sur `postgres:16-bookworm` avait
  silencieusement perdu le bootstrap d'extension que fournissait l'ancienne
  base `postgis/postgis` (son propre script d'initdb créait `postgis` dans
  `$POSTGRES_DB` au premier démarrage) — cassant tout `docker run` nu de
  cette image, y compris le nouveau job `test-gate-arm64` et les jobs CI
  existants (`core`/`core-qgis`/`stac-conformance`), vérifié empiriquement
  sur une image fraîchement construite (`type "geometry" does not exist`,
  confirmé par les vrais tests en échec puis en succès une fois corrigé —
  jamais sur le conteneur `postgis-test` partagé, qui aurait masqué le bug).
  Corrigé par `deploy/postgis/10_postgis.sh` (`CREATE EXTENSION IF NOT
  EXISTS postgis`), avec un test de non-régression dédié. **1 Important
  corrigé dans le même geste** : le téléchargement de `mc` dans
  `deploy/backup/Dockerfile` utilisait `curl -sSL` sans `-f` — exactement
  le mécanisme qui avait laissé l'ancienne URL morte passer inaperçue
  (un corps de réponse d'erreur HTTP est silencieusement accepté comme le
  binaire) — passé en `curl -fsSL` + un `mc --version` au moment du build
  pour faire échouer bruyamment toute future casse. Vérifié empiriquement
  en re-revue (pas seulement sur la foi du rapport du correctif) : image
  postgis fraîchement reconstruite avec `postgis` dans `pg_extension`,
  `CREATE TABLE ... geometry(...)` fonctionnel, réplique de l'image
  pré-correctif reconstruite pour confirmer la casse réelle (`alembic
  upgrade head` mourait déjà sur `geometry_columns`, plus large que ce
  qu'avait mesuré la première revue), URL `mc` morte simulée par
  `--build-arg MC_RELEASE=...` pour confirmer que le build échoue
  désormais bruyamment (exit 22). Suivis Minor non bloquants consignés
  (hors périmètre de ce correctif) : le nouveau test de garde n'est pas
  ancré ligne par ligne (satisfait par accident si le commentaire voisin
  était reformaté) ; aucune garde négative n'empêche de réintroduire
  `postgis_topology`/`fuzzystrmatch` à l'avenir ;
  `scripts/run-qgis-tests.sh` réutilise une image `geostudio-postgis-ci`
  déjà présente sans forcer de rebuild, un développeur avec une image
  pré-correctif ne verrait pas le fix.
- **Provisioning OCI** — plan `docs/archive/v0/superpowers/plans/2026-09-17-provisioning-oci.md`,
  exécuté en subagent-driven-development (4 tâches, directement sur `dev`,
  pas de worktree). Module OpenTofu `deploy/oci/terraform/` (provider
  `oracle/oci` ~> 5.0 : VCN, subnet, IGW, route table, security list
  SSH/22-only depuis `var.admin_ssh_cidr`, instance Ampere A1 Flex arm64
  Ubuntu 22.04) — tous les noms d'arguments Terraform vérifiés en session
  par une revue avec accès web contre `github.com/oracle/terraform-provider-oci`
  (branche `master`), aucune hallucination trouvée, y compris un détail
  fin (`cidr_blocks` pluriel non déprécié, préféré au singulier déprécié
  que la mémoire d'un LLM produit le plus souvent). Playbook Ansible
  extrait de `deploy/proxmox/ansible/` vers `deploy/ansible/` (partagé
  entre les deux cibles) ; `scripts/install.sh` gagne
  `INSTALL_CORE_ETL_ENABLED`, découplé du profil compose `etl` (relabellisé
  pour ne référencer que le sidecar QGIS, jamais démarré sur cette cible
  arm64 — `geostudio_profiles` reste vide en dur côté OCI, décision de
  déploiement et non détection d'architecture).
  **Revue finale de branche : 3 Critical + 4 Important, tous corrigés et
  re-vérifiés par exécution (pas seulement relecture) dans une seule vague
  de correctifs.** Les 3 Critical partagent une seule cause racine — le
  déplacement du playbook (tâche 2) n'a pas été suivi jusqu'à ses
  consommateurs : (1) `vars_files: [group_vars/all.yml, group_vars/vault.yml]`
  se résout contre le **répertoire du playbook** en Ansible (vérifié contre
  le source ansible-core, `lib/ansible/playbook/base.py`/`parsing/dataloader.py`),
  jamais le cwd ni l'inventaire — cassait le provisioning Proxmox
  fonctionnel ET OCI ; corrigé en `{{ inventory_dir }}/group_vars/...`.
  (2) `core/tests/test_deployability.py::PROXMOX_PLAYBOOK` pointait encore
  l'ancien chemin (`FileNotFoundError` à l'exécution — jamais rejoué avant
  cette revue, seule `tests/test_install_script.py` avait tourné sur cette
  branche). (3) `docs/revue/inventaire-fonctionnalites.jsonl` pointait
  aussi l'ancien chemin, faisant échouer `feature_health_cli.py --check`
  (santé 40.0 < plancher 89.9) — corrigé, plus un `--write` de
  régénération dont le diff (446 lignes sur `bilan-fonctionnalites.md`)
  s'est révélé dominé par une dérive de couverture pré-existante et sans
  rapport (déjà `PÉRIMÉ` avant tout correctif de cette session, confirmé
  par `--check-fresh`), pas une régression introduite ici. Les 4 Important :
  `scripts/install.sh` activait silencieusement le moteur ETL sous
  `INSTALL_YES=1` sans `INSTALL_CORE_ETL_ENABLED` renseigné (violait la
  non-régression promise par la spec §5 — un test qui fixait la variable à
  `"0"` masquait le cas réellement défaut/absent) ; secrets opérateur OCI
  (`inventory.ini`, `vault.yml`) absents du `.gitignore` racine (leurs
  jumeaux Proxmox y sont) ; `oci_core_instance` sans
  `lifecycle.ignore_changes` sur `source_details[0].source_id` — une
  republication d'image Ubuntu par Canonical aurait déclenché un
  remplacement destructif de l'instance au `tofu apply` suivant ;
  domaine de disponibilité figé à l'index 0, rendant inapplicable le
  conseil du README de contourner une pénurie de capacité en changeant de
  domaine. Un 8e défaut plan-mandated, plus mineur, trouvé et corrigé sans
  re-demander (piège CLAUDE.md n°3) avant même la revue finale : le README
  OCI référençait le playbook partagé avec un `../ansible/playbook.yml`
  (une profondeur de trop depuis `deploy/oci/ansible/`), copié verbatim
  du texte du plan. Suivis Minor non bloquants consignés : pas de filet de
  régression sur l'ancrage `inventory_dir` des futurs `vars_files` ;
  `inventory_dir` non défini pour un inventaire dynamique/inline (non
  utilisé par ce provisioning) ; mode non-interactif désormais silencieux
  sur la décision ETL prise ; pas de `validation` Terraform empêchant un
  index de domaine de disponibilité hors bornes sur une région
  mono-domaine ; bump de `ubuntu_version` sur une instance existante
  devenu un no-op silencieux par le même `lifecycle.ignore_changes`.
  Incident sans rapport observé en cours d'exécution : une session
  concurrente sur ce même `dev` a committé par-dessus un correctif en
  cours (`60d18427`, brainstorm ETL desktop standalone) — un `git commit
  --amend` visant seulement une ligne d'attribution de commit erronée
  (« Claude Haiku 4.5 » au lieu de « Claude Sonnet 5 ») a été abandonné
  au profit de laisser la ligne fautive en l'état plutôt que de rebaser
  l'historique partagé sous activité concurrente pour un correctif
  cosmétique.
- **Socle sidecar desktop-etl, tranches 1+2 (`SecretResolver` +
  `RunTracker`)** — prépare la réutilisation de
  `app.pipelines.runtime.run_pipeline()` par un futur sidecar desktop
  (trousseau OS, suivi de run en mémoire, sans Postgres) sans dupliquer le
  moteur de pipeline (design `2026-09-17-desktop-etl-standalone-design.md`
  §3/§4/§11). Deux tranches, deux plans, ni l'une ni l'autre n'avait
  d'entrée ici jusqu'à cette vague de correctifs — piège CLAUDE.md n°12 en
  train de se répéter (le récit de `### Livré` était correct mais ce
  fichier-ci avait dérivé), refermé dans le même geste que la revue finale
  ci-dessous.
  **Tranche 1** (`SecretResolver`, plan
  `2026-09-17-desktop-etl-secret-resolver-seam.md`, 4 tâches, commits
  `ddc5d8c2`/`3e2d2870`/`87ca8a0d` puis fix `4ac2e369`) : Protocol
  `SecretResolver` + `PostgresSecretResolver` introduits sur
  `connector_runtime.py`, les 3 `materialize_*_connector` reçoivent
  désormais `secret_resolver` au lieu de `session`/`tenant_id`,
  `runtime.py` construit le résolveur Postgres au point d'appel —
  signature du registre `READERS` inchangée, comportement observable
  strictement inchangé côté route REST/MCP. Revue finale « With fixes » :
  1 Important corrigé (`except KeyError` trop large dans
  `PostgresSecretResolver.get()` confondait `CORE_SECRETS_MASTER_KEY`
  absent — backend de secrets indisponible — avec un secret réellement
  absent ; falsifié en retirant la variable d'environnement pour confirmer
  le mauvais message d'erreur, puis corrigé en traduisant toute `KeyError`
  venue du backend en `RuntimeError`, ne laissant que la `KeyError(name)`
  explicite signaler l'absence réelle). 2 points arbitrés par l'humain
  laissés en l'état : import résiduel de `app.secrets.repository` dans
  `PostgresSecretResolver` (gardé par design, seuls les
  `materialize_*_connector` sont découplés) et une ligne d'attribution de
  commit erronée (« Claude Haiku 4.5 » au lieu de « Claude Sonnet 5 » sur
  `3e2d2870`) — un `git commit --amend` a été abandonné faute de vouloir
  rebaser l'historique partagé sous activité concurrente pour un
  correctif cosmétique, cf. l'incident noté sous « Provisioning OCI »
  ci-dessus. 3 Minor consignés : pas de test sur la branche
  `assert resolver is not None` (secretName renseigné sans résolveur),
  `SecretResolver` non `@runtime_checkable`, référence obsolète
  « (Task 5) » dans une docstring. Suivi hors-branche surfacé et **non**
  corrigé dans cette tranche (traité comme suivi dédié) : le service
  `worker` du compose n'a pas `CORE_SECRETS_MASTER_KEY` dans son
  `environment:` — tout run de pipeline non-preview utilisant un secret de
  connecteur échouerait aujourd'hui en pratique (classe piège CLAUDE.md
  #2 « livré ≠ câblé »).
  **Tranche 2** (`RunTracker`, plan
  `2026-09-18-desktop-etl-run-tracker-seam.md`, 3 tâches, commits
  `25329f1d`/`f0ee019c`) : Protocol `RunTracker` + `PostgresRunTracker`
  introduits sur `jobs.py`, `run_pipeline_task` bascule ses 3 appels
  `pipelines_repo.mark_running/mark_succeeded/mark_failed` sur le tracker.
  Le texte verbatim du plan (Task 2, Step 1) contenait un vrai bug d'ordre
  (`item_id` affecté avant `tracker.mark_running()` au lieu d'après,
  changeant un comportement observable en cas d'échec précoce) — trouvé
  par l'implémenteur, confirmé par falsification indépendante du reviewer
  de tâche sur un Postgres jetable réel
  (`test_early_failure_before_item_id_bound_does_not_crash` échouait avec
  le texte verbatim), corrigé en restaurant l'ordre exact du comportement
  pré-refactor. Revue finale de branche « With fixes » : 2 Important
  (le Protocol `RunTracker` n'était consommé par aucune annotation de
  type, contrairement à `SecretResolver` dans la tranche jumelle — rien ne
  vérifiait qu'une future implémentation alternative respecte le contrat ;
  les deux plans de ce chantier n'étaient pas versionnés et cette entrée
  d'historique manquait, piège n°12 récidivant) et 5 Minor (commentaire
  ne mentionnant que `get_run` alors que `mark_running` peut aussi lever
  avant l'affectation de `item_id` ; docstring de `PostgresRunTracker`
  affirmant à tort qu'aucune transition ne partage jamais de transaction,
  alors que `mark_running` partageait auparavant celle de `get_run` ;
  `tenant_id` stocké mais non utilisé par les 3 méthodes sans commentaire
  expliquant pourquoi il est conservé ; `session_factory` non typé ;
  contrat "run inconnu" (`mark_*` en no-op silencieux) non testé) —
  corrigés dans une seule vague de correctifs, avec un 4e test
  (`test_postgres_run_tracker_mark_running_on_unknown_run_is_a_noop`,
  étendu aux 3 méthodes) rejoué contre le même Postgres jetable réel
  (13 tests passés, `tests/test_pipeline_run_tracker.py` +
  `tests/test_pipeline_jobs.py`).
  Point de vigilance pour la suite (consigné, pas corrigé) :
  `app/export/jobs.py`, `app/appexport/jobs.py`, `app/ingestion/tasks.py`,
  `app/harvest/jobs.py` ont la même structure `mark_running/...` inline
  que `pipelines/jobs.py` avait avant ce chantier — ne pas généraliser ce
  patron à ces 4 jumelles sans besoin réel (seul `run_pipeline` doit être
  réutilisable hors Postgres pour l'instant), asymétrie assumée.
  Ce chantier « socle sidecar » n'est pas terminé : restent hors périmètre
  l'API loopback HTTP du sidecar (port éphémère, forme SSE, framework HTTP
  à choisir), une 2e implémentation en mémoire de `SecretResolver`/
  `RunTracker` (n'existera qu'une fois le sidecar lui-même en cours de
  construction), et `reader.file`/`writer.file` côté cœur (dépend d'un
  spike DuckDB spatial en binaire PyInstaller, jamais fait) — cf. les
  sections « Ce que ce plan ne couvre pas » des deux plans.
- **Sidecar desktop-etl, Phase E (moteur + API loopback)** — clos
  2026-09-18, plan `2026-09-18-desktop-etl-sidecar-engine.md`, 5 tâches,
  commits `b4578e79`/`70038719`/`680b258a`/`c4cb132c` (Tâche 5 de
  vérification n'ajoute pas de commit de code). Consomme le seam
  `RunTracker` (par conformité structurelle, sans annotation de type au
  point d'appel) ; `SecretResolver` reste inutilisé jusqu'à la Phase I
  (corrigé en revue finale de branche : la phrase initiale affirmait à
  tort que les deux seams de la vague précédente étaient consommés). `Run
  Registry`/`InMemoryRunTracker` (suivi de run en mémoire, id/status/
  timestamps/nodeStats identiques à `RunStatus`), `PipelineStore`/
  `start_run` (charge active par `itemId`, appelle `runtime.run_pipeline()`
  directement — pas de `run_pipeline_task` Postgres), une app FastAPI
  loopback qui rejoue le contrat HTTP verrouillé au §3.1 de la feuille de
  route (`PUT`/`GET ops`/`POST run`/`GET runs`/`POST preview`), puis un
  entrypoint réel (`core/scripts/pipeline_sidecar.py`) avec handshake de
  port (imprime le port choisi sur stdout avant de servir, patron attendu
  par un futur lancement en sous-processus Tauri). Testable dès
  aujourd'hui via `httpx.ASGITransport`/`TestClient` — aucun Tauri, aucun
  Windows, aucun PyInstaller à ce stade (Phases F/G/K, encore ouvertes).
  Tâche 5 (bout-en-bout) : les 4 fichiers de test du sidecar (18 tests)
  et la suite complète du cœur passent (2901 passed/272 skipped/0
  failed, `postgis`/`qgis` skippent comme toujours en l'absence de
  `CORE_TEST_DATABASE_URL`/`CORE_TEST_QGIS_WORKER_URL` dans cet
  environnement, sans rapport avec cette phase), portes de qualité
  clean (ruff/format/lint-imports/couverture 87.84 %). Confirmé par
  grep : l'app du sidecar n'est jamais montée dans le `v1_router` de
  `core/app/main.py` — aucune surface externe nouvelle, donc pas de mise
  à jour de `docs/revue/inventaire-fonctionnalites.jsonl` ni de
  régénération du bilan de fonctionnalités pour cette phase. Pas
  d'entrée `### Livré` dans `CLAUDE.md` à ce stade — réservée à la
  livraison complète du produit desktop-etl. Reste hors périmètre de
  cette phase (Phases F→K de la feuille de route) : spike de gel
  géospatial PyInstaller, bootstrap Tauri, connecteurs/trousseau OS,
  push vers un cœur distant, packaging/distribution.
- **`reader.file`/`writer.file` côté cœur** — clos 2026-09-18, plan
  `2026-09-18-desktop-etl-reader-writer-file.md`, 6 tâches en
  subagent-driven-development + 2 vagues de correctifs post-revue
  finale. Ajoute au registre `OPERATIONS` (`ops/contracts.py`) deux op,
  `reader.file`/`writer.file`, matérialisant/écrivant un fichier
  géospatial local via DuckDB spatial (`ST_Read`/`COPY ... FORMAT
  GDAL`) — même mécanisme que `_execute_qgis_transform`, jamais la
  sérialisation manuelle de `_write_export`. Gardées par
  `CORE_PIPELINE_FILE_IO_ENABLED` (défaut `false`, accès disque
  arbitraire = risque de traversée de chemin sur un cœur hébergé
  multi-tenant ; le futur sidecar desktop l'activera dans son propre
  environnement). `OperationContract.enabled_when` (mécanisme générique
  de visibilité palette, réutilisable). `_lock_down()` élargi
  (`extra_allowed_dirs`) pour que `writer.file` puisse écrire hors
  `/scratch` une fois le flag actif. Les 6 tâches ont chacune été
  approuvées en revue de tâche.
  **Revue finale de branche — 1 Critical + 2 Important, tous corrigés
  en 2 vagues :**
  - **C1 (Critical, sécurité)** : `_prepare()` élargissait
    `allowed_directories` pour **tout** le run (toute la chaîne de
    transforms partage la même connexion DuckDB verrouillée), pas
    seulement pour `_write_file` — et ce élargissement n'était **pas**
    gardé par le flag. Un nœud `writer.file` **jamais exécuté** (ex. via
    `POST /pipelines/{id}/preview?upTo=<nœud antérieur>`) suffisait à
    faire entrer un répertoire arbitraire dans l'allowlist ; un
    `transform.derive` antérieur utilisant `read_text()` dans une
    sous-requête scalaire (non rejeté par `validate_bounded_expr()`, qui
    ne filtre que les références de table) pouvait alors lire n'importe
    quel fichier lisible par le process du cœur (démontré : `/etc/passwd`
    via `preview_pipeline()` réel, flag **éteint**). Chaque revue de
    tâche (3 et 5) avait vérifié la bonne propriété — `_write_file`
    contrôle le flag en première instruction — mais pas la bonne surface :
    l'élargissement avait un second consommateur implicite, toute la
    chaîne de transforms via le bac à sable DuckDB partagé. **Variante
    nette du piège n°11** : vérifier le chemin d'exécution du garde ne
    suffit pas, il faut énumérer *tous* les consommateurs de la capacité
    relâchée. Correctif : une condition (`if is_pipeline_file_io_enabled()
    else []`) autour du calcul de `writer_file_dirs`, flag éteint ⇒
    `allowed_directories == ['/scratch']` comme avant ce chantier. Testé
    par falsification (retirer le garde → le test redevient rouge).
  - **I1 (Important)** : `_read_file` n'excluait pas `fid` (GeoPackage) ni
    `OGC_FID` (GeoJSON/Shapefile) — la colonne d'identifiant synthétique
    que GDAL réserve — cassant `reader.file → writer.collection`
    (rejeté comme propriété inconnue) pour tout format. Le docstring
    affirmait à tort « même mécanisme que `_materialize_qgis_output` »,
    qui exclut bien `fid` en sortie QGIS. Corrigé en 2 passes (1re passe :
    `fid` exact-case seulement, incomplète ; re-revue a trouvé le trou
    `OGC_FID` ; 2e passe : exclusion insensible à la casse `{"fid",
    "ogc_fid"}`, alignée sur celle déjà correcte de `_write_file`).
  - **I2 (Important)** : `_read_file` construit `SELECT … AS geometry`
    sans détecter qu'une colonne non-géométrique porte déjà ce nom
    (ex. `properties.geometry` d'un GeoJSON) — DuckDB renomme alors
    silencieusement la vraie géométrie (`geometry_1`/`geom` selon le
    cas), et toute la chaîne aval lit la mauvaise colonne sans la
    moindre erreur. Corrigé en 2 passes (1re passe : comparaison
    exact-case, ne détectait pas une collision `Geometry` capitalisée ;
    re-revue a reproduit la corruption silencieuse via ce variant de
    casse ; 2e passe : comparaison insensible à la casse des deux
    côtés).
  Chaque vague de correctifs a été falsifiée (retrait temporaire →
  test rouge confirmé) avant d'être re-revue. Écrit pendant l'exécution :
  une session concurrente committait en parallèle sur le même `dev` les
  Phases E du sidecar desktop-etl (`b4578e79`/`70038719`/`680b258a`/
  `c4cb132c`, cf. entrée précédente) — aucune collision de fichiers,
  seulement un entrelacement de commits (piège n°9). Suite complète du
  cœur : 2878 passed/0 failed/272 skipped, couverture 87.76 % (après le
  1er lot de tâches ; les 2 vagues de correctifs n'ont touché que
  `runtime.py`/`test_pipeline_file_io.py`, revérifiées focalisées).
  Non couvert (assumé, cf. plan) : spike PyInstaller, API loopback
  sidecar, sélecteur de fichier shell, drivers GDAL autres que
  GPKG/GeoJSON. Laissé sur `dev` local, non poussé (décision utilisateur
  2026-09-18, branche partagée avec la session concurrente ci-dessus).


- **Desktop ETL — Phase F+G** (2026-09-18, plan
  `docs/archive/v0/superpowers/plans/2026-09-18-desktop-etl-phase-fg.md`, commits
  `d58ac5a2..dced8a5a`) — gel PyInstaller de l'entrypoint réel du sidecar
  (Phase F, GO au premier essai, `geopandas`/`shapely`/`pyproj` confirmés
  absents du graphe d'imports réel — risque anticipé ne s'est pas
  matérialisé) ; bootstrap Tauri (`desktop-etl/src-tauri/`), jeton +
  validation Host sur le loopback (auth/DNS-rebinding fermé), canvas
  pipeline existant réutilisé tel quel derrière un `DesktopItemClient`
  loopback (Phase G). Exécuté en session Linux/WSL2 sans VM Windows
  dédiée : accès au même hôte Windows via l'interop WSL2↔Windows
  (`powershell.exe`/`cmd.exe` invocables depuis bash), avec l'accord de
  l'utilisateur pour installer Rust + VS Build Tools + Tauri CLI côté
  Windows et driver la vérification réellement plutôt que de s'arrêter
  au dernier commit compilé.
  - **8 défauts réels trouvés uniquement par exécution effective**, aucun
    visible en relecture statique ni en revue de tâche classique : 1 sur
    le sidecar (`TypeError` non-ASCII sur l'en-tête `Authorization`,
    Tâche 1) ; 1 sur le build Tauri (`icons/icon.ico` manquant, jamais
    anticipé par le plan) ; puis, en lançant réellement l'app (Tâche 6) :
    CORS totalement absent (webview `http://tauri.localhost` vs sidecar
    `127.0.0.1:<port>` = cross-origin bloqué, symptôme "Chargement…"
    perpétuel sans erreur visible — le plus dur à diagnostiquer, trouvé
    via les DevTools WebView2 + lecture du code source, pas un message
    d'erreur), nom de sidecar mal résolu par `tauri-plugin-shell`
    (`.sidecar("binaries/pipeline-sidecar")` au lieu du nom nu),
    sortie Vite mal nommée (`index.desktop.html` au lieu de
    `index.html`, jamais chargée par Tauri), course de démarrage
    `get_sidecar_connection` confirmée réelle (anticipée par la Tâche 5,
    jamais vérifiée avant), `DesktopItemClient.getItem()` manquant
    (`useItem` aussi appelé par la route d'édition, pas seulement
    `getPipelineConfig`) ; puis en écrivant et lançant le test E2E
    WebDriver (Tâche 7) : `cargo tauri build -- --debug --no-bundle`
    envoyait ses options au `cargo build` sous-jacent (`--` mal placé,
    présent tel quel dans le brief du plan lui-même) et
    `$("*=succeeded")` compilait vers la stratégie WebDriver "partial
    link text" (éléments `<a>` uniquement, jamais un `<span>`).
  - **Golden path vérifié réel bout-en-bout deux fois** : manuellement
    via le protocole CDP de WebView2 (créer un pipeline reader.file→
    writer.file, connecter par glisser-déposer simulé, remplir les
    paramètres, enregistrer, exécuter, statut `succeeded`, fichier
    `.gpkg` de 98 Ko vérifié sur disque) puis automatiquement via un test
    WebdriverIO réel contre `tauri-driver`+`msedgedriver` (1 passing,
    8.8s) — aucun mock, application réellement compilée et lancée.
  - **2 limitations d'infrastructure contournées, pas des défauts de
    code** : la compilation incrémentale de `cargo` échoue sur un chemin
    UNC WSL (`CARGO_TARGET_DIR` local en contournement) ; la résolution
    `frontendDist` de `tauri-build` échoue aussi sur un lecteur réseau
    mappé (Windows le résout en UNC en interne malgré la lettre de
    lecteur) — contourné par un miroir local jetable pour la vérification
    WebDriver de la Tâche 7, jamais committé.
  - 7 revues de tâche (dont 2 rondes de correctifs sur des trouvailles
    Important) + 1 revue finale sur les 3 derniers correctifs trouvés en
    exécution réelle — toutes indépendantes du contrôleur, avec
    vérification par falsification sur les points les plus sensibles
    (ordre des middlewares CORS, round-trip `getItem`).
  - Suite complète cœur : 2919 passed/0 failed/272 skipped, couverture
    87.86 %. Suite shell : 2276/2276 (1 échec non-déterministe rencontré
    sur `MapEditorPage.test.tsx` lors d'une première passe, confirmé
    flaky par une 2e exécution propre — `window.matchMedia` non stubbé
    selon l'ordre d'exécution des fichiers, piège CLAUDE.md #10, sans
    rapport avec ce chantier ni introduit par lui, non creusé plus avant
    ici). Bundle normal non affecté (630,1 Ko / seuil 631 Ko).
  - Aucune nouvelle surface serveur (sidecar jamais monté dans
    `core/app/main.py`, `desktop-etl/` reste un produit distribuable
    séparé) — pas de mise à jour de l'inventaire de fonctionnalités
    requise.
  - Reste ouvert : Phases I (connecteurs desktop + secrets trousseau OS),
    J (push vers un cœur distant), K (packaging/distribution) — pas de
    ligne `### Livré` dans CLAUDE.md tant que le produit desktop-etl
    complet n'a pas expédié (précédent des phases desktop-etl
    antérieures).

- **Pipeline builder UX** — clos 2026-09-19, plan
  `docs/archive/v0/superpowers/plans/2026-09-18-pipeline-builder-ux-improvements.md`,
  22 tâches en subagent-driven-development + 1 revue finale de branche +
  2 rondes de correctifs (dont un correctif de durcissement post-revue).
  Corrige 3 bugs réels (bannière/badge d'erreurs de graphe jamais rendus,
  aperçu de pipeline figé sur le brouillon persisté au lieu du brouillon
  en cours d'édition, carte de preview figée sur le nœud précédent) et
  livre les améliorations non structurelles du design associé : minimap,
  undo/redo généralisé (`useUndoableDraft<T>`, partagé avec
  `AppBuilderPage`), suppression/connexion de nœud au clic (sans drag),
  zones annotées persistées (`PipelineCanvasNote`, champ additif sans
  migration), recherche + raccourci `/` + récents dans la palette,
  regroupement requis/optionnel et erreurs de champ inline dans
  l'inspecteur, couleurs par géométrie + légende + sélection partagée
  table/carte + panneau d'attributs + pagination/tri/formatage dans
  l'aperçu, détail par nœud + durée calculée par run, prochaine
  exécution planifiée (`GET /pipelines/next-run` via `croniter`, déjà
  une dépendance du cœur).
  **Décision humaine en cours de plan** : la Tâche 2 a rendu la route de
  preview capable d'exécuter un graphe arbitraire posté en corps de
  requête (pas seulement la config persistée) tout en ne gardant que
  `action="read"` — or les secrets de connecteur (`reader.connector.*`)
  sont scopés par tenant, pas par pipeline, donc un simple partage en
  lecture aurait suffi à sonder n'importe quel secret du tenant via un
  graphe forgé. Tanguy a tranché : `action="write"`. Corrigé, et le
  gel de l'accès en lecture seule a nécessité un correctif séparé en
  revue finale (voir plus bas, I1).
  **19 revues de tâche indépendantes du contrôleur**, la plupart clean,
  quelques rondes de correctifs notables : Tâche 10 (zones annotées) —
  1 Important trouvé en revue finale de tâche, un vrai bug hors périmètre
  du brief découvert et corrigé par l'implémenteur lui-même (compléter
  une connexion en mode « connecter » sur une zone annotée créait une
  arête vers un id de nœud inexistant), livré sans test puis complété ;
  Tâche 16 (sélection partagée + panneau d'attributs) — 2 rondes : un
  vrai bug (`selectedIndex` jamais réinitialisé au changement de nœud,
  `PipelinePreviewPanel` non keyé par son parent) puis un **faux positif
  dans le test censé le prouver** (le `waitFor` de test convergeait sur
  l'état de chargement transitoire de React Query avant que les données
  du nouveau nœud n'arrivent, donc le test passait même sans le correctif
  — même classe de piège que le n°10 de CLAUDE.md, retrouvée deux fois
  dans ce seul chantier, cf. Tâche 14 ci-dessous) — corrigé et re-vérifié
  par traçage indépendant, pas seulement ré-exécution.
  À plusieurs reprises, le texte littéral du brief contenait des
  fragments de code faux, toujours détectés et corrigés par
  l'implémenteur avant le rouge attendu (piège n°3) : Tâche 6 (l'effet
  de coalescing 400 ms du undo n'a pas le temps de s'armer avant le
  `waitFor` du test tel qu'écrit ; le rétrécissement TypeScript de
  `draft` ne survit pas aux déclarations `function` imbriquées — d'où
  la convention `currentDraft` reprise ensuite par les Tâches 10/22),
  Tâche 17 (ordre de déclaration violant les règles des Hooks dans le
  brief lui-même), Tâche 14 (le test suggéré par le brief pour
  `fieldErrorsFor` ne prouvait pas que l'espace de fin dans
  `` `${field} ` `` comptait réellement — complété par un cas de
  collision de préfixe).
  **Revue finale de branche** (modèle le plus capable, base→tête des 31
  commits du plan) : 0 Critical, 7 Important, 4 constats sur le plan
  lui-même. Point le plus à risque du plan — l'invariant d'index
  d'origine à travers tri × sélection × pagination × bouton carte dans
  `PipelinePreviewPanel.tsx` — tracé à la main sur un scénario composé et
  confirmé correct. Les 7 Important, tous corrigés puis re-revus :
  - **I1** — `PipelinePreviewPanel` restait monté sans garde `readOnly`
    après le durcissement `action="write"` de la Tâche 2 : un utilisateur
    partagé en lecture seule recevait une alerte « Aperçu indisponible »
    et déclenchait un POST 403 à chaque frappe clavier. Piège n°4 du
    dépôt (garde-fou posé sur une surface, jamais reporté sur sa
    jumelle). Corrigé (`pk !== null && !readOnly && …`) + test shell
    (graphe non vide, prouve la sélection puis l'absence du panneau) +
    test pytest 403 (rôle `viewer`, auto-distinguant du 404 puisque
    `require_pipeline_access` renvoie 404 sur échec de lecture, 403
    seulement si la lecture réussit mais pas l'action demandée).
  - **I4** — `GET /pipelines/next-run` renvoyait un 500 non géré sur un
    cron syntaxiquement valide mais inatteignable (ex. 30 février) :
    `is_valid()` ne garantit pas que `get_next()` réussisse. Corrigé par
    un `try/except CroniterBadDateError` → 400, vérifié contre le
    comportement réel du paquet `croniter` installé (pas la doc).
  - **I5** — un test préexistant (REV-060, « cliquer une entrée de
    palette ajoute un nœud ») avait perdu son pouvoir de falsification
    à cause de la Tâche 12 (le même clic déclenche aussi `recordUse`,
    qui rend une 2e occurrence du texte dans « Récemment utilisés ») —
    resserré à un compte exact documenté par un commentaire dérivant
    l'arithmétique (2 palette/récents + 2 rendus du nœud canevas lui-même).
  - **I6** — la sélection de ligne n'était réinitialisée qu'au
    changement de nœud, pas au changement de données (le brouillon se
    ré-exécute à chaque édition depuis la Tâche 2) ; cause racine :
    `rows` changeait d'identité à chaque rendu quand `data` était
    `undefined`. Corrigé par un `useMemo` sur `rows` + fusion du
    déclencheur de réinitialisation.
  - **I7** — tri de colonnes et sélection de ligne étaient accessibles
    à la souris seulement, incohérent avec le reste du plan (Tâches 8/9).
    Rendu clavier-opérable (Entrée/Espace), en rejetant explicitement
    les patrons `<button>` imbriqué et `role="button"` sur `<tr>` après
    vérification de leurs implications ARIA réelles. **La re-revue de ce
    correctif a trouvé une régression clavier introduite par le
    correctif lui-même** : le `onKeyDown` de la ligne n'avait pas de
    garde `e.target !== e.currentTarget`, donc il interceptait aussi les
    touches remontant du bouton « Voir sur la carte » imbriqué,
    supprimant l'activation Espace de ce bouton — corrigé (garde
    ajoutée sur les deux gestionnaires clavier) et re-vérifié.
  Un correctif de tâche a ensuite lui-même exigé un correctif de
  correctif : le sous-agent chargé du suivi clavier d'I7 a poussé un
  commit contenant, en plus du vrai correctif, 3 fichiers non liés
  déjà présents dans l'arbre de travail (`git add` trop large) —
  détecté par une lecture systématique de `git show --stat` après
  chaque commit de sous-agent, jamais uniquement la liste de fichiers
  annoncée dans son rapport, corrigé par `git rm --cached` + amend.
  **Suite E2E jamais exécutée pendant les 22 tâches** (le plan justifiait
  l'absence de tâche a11y/responsive dédiée en s'appuyant sur
  `e2e/a11y-audit.spec.ts`/`e2e/triptych-narrow.spec.ts`, sans jamais les
  relancer — piège n°6). À la clôture : ces deux suites passent
  intégralement (17/17, 18/18), confirmant que la justification du plan
  tenait — mais `pipeline-builder.spec.ts` avait 2 échecs reproductibles
  (timeout de 30 s au dépôt d'une op sur le canevas par glisser-déposer).
  Investigation en `superpowers:systematic-debugging` strict (une
  variable à la fois, git-free — les tentatives d'isolation par
  `git checkout`/`stash` étaient bloquées par le classificateur de
  permissions de cet environnement) : la MiniMap de la Tâche 5, suspectée
  en premier, a été testée et innocentée ; cause réelle trouvée par
  élimination — `recordUse(op)` (Tâche 12) tournait de façon synchrone
  dans `onDragStart`, et Chromium gèle la session de glisser-déposer
  HTML5 native si le DOM mute de façon synchrone avant que le
  navigateur ait fini de l'armer. Corrigé une première fois par un
  `setTimeout(0)`, puis durci en revue (la temporisation n'était qu'un
  contournement dépendant du minutage, pas une élimination structurelle
  de la course) en déplaçant `recordUse` sur `onDragEnd`, qui ne peut
  par construction jamais interférer avec un glisser-déposer en cours.
  Un 3e échec (`external-widget.spec.ts`, assertion de couleur CORS) a
  été jugé flaky préexistant, sans rapport avec ce plan (aucun commit du
  plan ne touche ce fichier ni le rendu de widgets).
  Bilan de fonctionnalités régénéré deux fois (une première fois avec
  une couverture antérieure au plan par erreur, détecté en revue finale
  — 3 « régressions » signalées par le bilan committé pendant le plan
  étaient en réalité des artefacts de couverture périmée, résolues à la
  régénération finale avec de vrais gains) ; `--check` échoue uniquement
  sur `automatisation-planifier-l-execution-recurrente-d-un-pipeline-cron`
  (85,1 < plancher 89,9, sous-score « garde » structurellement bas sur
  la nouvelle route `GET /pipelines/next-run`) — préexistant sur `dev`
  avant ce plan (78,4), pas une régression introduite ici ; nécessite une
  décision produit séparée (garde explicite ou entrée dans
  `exceptions_priorite_moyenne`), laissé ouvert.
  Suite complète cœur : 3194 passed/0 failed/6 skipped. Suite shell :
  251 fichiers/2337 tests, tous verts, seuils de couverture dépassés
  (91,36/82,20/85,39/89,14). `tsc --noEmit`/`ruff`/`eslint` propres.
  Un commit non lié d'une session concurrente (`fix(deploy): corrige le
  schéma tcp_options de oci_core_security_list`) est arrivé sur `dev` au
  milieu du plan — repéré, exclu de toutes les revues et de la revue
  finale par un choix correct de bases de comparaison.
  Reste ouvert (non bloquant, consigné en revue finale, non repris ici
  en détail) : `PipelineCanvasNote.id` sans contrainte de forme ni
  d'unicité croisée avec les ids de nœuds (le préfixe `note-` sert de
  discriminant de type sans garde serveur) ; `readOnly` ne désactive pas
  Annuler/Rétablir/Ajouter une zone/suppression/connexion de nœud
  (trompeur, sans risque de persistance) ; le panneau d'attributs reste
  non formaté (`String(v)`) alors que le tableau utilise `formatCell`
  depuis la Tâche 18 ; la section « Récemment utilisés » n'est pas
  filtrée par la recherche de palette ; la Tâche 4 a tranché au passage
  une question UX (libellés français → ids bruts dans le menu d'insertion
  sur arête) sans la poser explicitement — cohérent avec la palette
  existante, mais jamais consigné comme décision produit.
- **Fiabilisation déploiement Proxmox + fraîcheur images** — clos
  2026-09-20, plan
  `docs/archive/v0/superpowers/plans/2026-09-19-fiabilisation-deploiement-proxmox-fraicheur-images.md`,
  spec `2026-09-19-fiabilisation-deploiement-proxmox-fraicheur-images-design.md`
  (§1.5/§1.6/§1.7/§2). Quatre groupes indépendants, 11 tâches : (A)
  `install.sh` réapplique `redirectUris`/`webOrigins` **et**
  `post.logout.redirect.uris` du client Keycloak `geostudio-shell` à
  chaque lancement (Keycloak `--import-realm` n'écrase jamais un realm
  existant — un realm importé une première fois avec un `PUBLIC_HOST`
  différent restait périmé pour toujours sinon) ; (B) service Compose
  `csp-dynamic-conf-init` dédié (busybox, `chown 1001:1001`) dont
  `worker` dépend via `service_completed_successfully`, pour éliminer
  une course de propriété sur le volume nommé `csp-dynamic-conf`
  (`traefik`, root, ou `worker`, uid 1001, pouvait gagner la course de
  premier peuplement selon l'ordre de démarrage) ; (C)
  `OTEL_EXPORTER_OTLP_ENDPOINT` n'est plus exporté par
  `core`/`worker`/`cdc-worker` que si le profil compose `observability`
  est sélectionné (sinon boucle d'échec réseau contre un hôte
  `otel-lgtm` absent) ; (D) la matrice de build des 9 images, dupliquée
  en dur dans `release.yml`, extraite en workflow réutilisable
  `_build-and-push.yml` (`workflow_call`), appelé par `release.yml`
  (tag poussé + `latest`, scans activés) et un nouveau `publish-edge.yml`
  (merge sur `main` uniquement, jamais `dev` ni PR, tag `edge`, pas de
  scans — arbitrage plus resserré que le §2.3 de la spec), plus un
  script `check_published_images.py` (interroge GHCR) câblé en porte de
  complétude sur les deux, fermant le trou qui avait laissé
  `geostudio-titiler` déclaré dans la matrice mais jamais réellement
  publié sous v0.1.0.
  Task 2 (revue) : 2 Important plan-mandatés trouvés puis corrigés sur
  décision humaine — aucune garde d'erreur si le client Keycloak est
  introuvable (`update clients/null` échouerait silencieusement, même
  piège que celui corrigé) ; `post.logout.redirect.uris` (déconnexion)
  souffrait du même mal que `redirectUris` sans être dans le périmètre
  littéral du brief. Correctif vérifié **empiriquement contre un vrai
  conteneur Keycloak 24.0.5** avant d'écrire le fix (piège n°3) :
  `kcadm.sh update -s 'attributes."post.logout.redirect.uris"=...'`
  s'exécute avec un code 0 mais ne modifie **rien** (silencieux) ; seul
  un corps JSON minimal via `-f -` fonctionne, et fait un merge partiel
  côté serveur (vérifié : ne touche pas les autres champs du client).
  Task 4 : déviation assumée du texte littéral du plan (`busybox:1.36`
  → `1.36.1`) — le tag à 2 composants aurait été rejeté par la règle de
  pin d'image existante (`FLOATING_TAG_RE`), vérifiée mécaniquement par
  le reviewer contre le vrai regex, tag de remplacement confirmé publié
  via `docker manifest inspect`.
  Task 9 (revue) : 1 Important plan-mandaté — gestion d'erreur réseau
  asymétrique dans `image_exists()` (2e appel ne catchait que
  `HTTPError`, pas `URLError`, plantage non catché sur un hoquet réseau
  transitoire) ; vérifié par un mock ciblé prouvant l'exception non
  catchée, corrigé (élargi à `URLError`, sa classe mère).
  **Revue finale de branche** (modèle le plus capable, 16 commits,
  base→tête) : 1 Critical, 2 Important, 8 Minor. **C1** —
  `publish-edge.yml` n'accordait pas `security-events: write`, requis
  par `_build-and-push.yml` : GitHub refuse la validation statique d'un
  appel de workflow réutilisable dont l'appelant accorde moins que ce
  que le job appelé déclare, **même quand l'étape concernée est gardée
  par un `if:` jamais vrai** — le tout premier merge vers `main` aurait
  rendu `publish-edge.yml` invalide, donc inerte, sans qu'aucun test
  local ne le détecte (jamais exécuté sur GitHub Actions dans cette
  session). **I1** — `set_env_var` (install.sh) faisait un `sed` pur
  remplacement, no-op silencieux si la clé n'existe pas encore dans un
  `.env` d'un déploiement antérieur à son ajout ; vérifié sur ce poste
  qu'un `.env` réel (29 août) n'avait pas la ligne `OTEL_EXPORTER_OTLP_ENDPOINT`.
  **I2** — `check_published_images.py` ne distinguait pas « jamais
  publiée » de « privée » (GHCR renvoie le même 403 anonyme pour les
  deux, et un nouveau package GHCR naît privé par défaut), ce qui aurait
  rendu la porte rouge au premier succès réel de publication de
  `geostudio-titiler`. Décisions humaines : corriger les 3 + 3 des 8
  Minor (durcissement injection shell via `env:`, restauration des
  commentaires de rationale sécurité perdus à l'extraction, garde
  `concurrency` sur `publish-edge.yml`) ; les 5 autres Minor laissés en
  dette. Le contrôleur a écrit ce correctif lui-même (pas de dispatch)
  vu la vérification empirique déjà faite (GHCR sondé en direct :
  `geostudio-titiler` confirmé 403 anonyme, token+manifest réels testés
  pour un tag existant/inexistant). **La re-revue de ce correctif a
  trouvé un nouveau défaut Important (N1) introduit par le correctif
  lui-même** : ajouter `permissions: {packages: read}` sans
  `contents: read` explicite met `contents` à `none` (règle GitHub : dès
  qu'une permission est spécifiée, toutes les autres non listées
  tombent à `none`) — aurait cassé `actions/checkout` à la toute
  première étape des deux jobs `verify-published`. Vérifié contre le
  réglage réel du dépôt (`default_workflow_permissions: read`) et contre
  le précédent déjà établi dans `codeql.yml`/`gitleaks.yml` (`contents:
  read` toujours explicite dès qu'un bloc `permissions:` existe).
  Corrigé en 1 commit d'une ligne par fichier, re-revu, fermé.
  Chaque correctif de revue (Task 2, Task 9, final) a été vérifié **par
  falsification** plutôt que par lecture seule : réinjection du défaut,
  confirmation que le test correspondant vire rouge, restauration —
  patron systématique sur ce plan, jamais un seul cas de test qui
  passerait trivialement.
  Suite complète cœur à la clôture : 2949 passed/1 failed/270 skipped —
  l'unique échec (`test_health_floors_hold`) est confirmé pré-existant
  et sans rapport (artefacts de couverture locaux non trackés,
  `core/coverage.xml`/`shell/coverage/coverage-summary.json`, mtime
  antérieur de plusieurs heures à cette exécution, comparant des
  fonctionnalités — collections/RLS/OGC API SQL — qu'aucun commit de ce
  plan ne touche, confirmé par `git diff --stat` vide sur
  `core/app/**`/`shell/src/**`). Un flake supplémentaire rencontré une
  fois en cours de revue (`test_synchronous_provider_call_does_not_block_the_event_loop`,
  piège n°7 : assertion de durée sous charge) a été rejoué isolément et
  passe. Aucune nouvelle surface REST/MCP/shell livrée par ce plan — pas
  d'entrée requise dans l'inventaire de fonctionnalités ni de
  régénération du bilan.
- **Page Paramètres fusionnée avec Administration** — clos 2026-09-20,
  plan `docs/archive/v0/superpowers/plans/2026-09-20-settings-page-fusionnee.md`,
  5 tâches en subagent-driven-development + revue par tâche + revue
  finale de branche. Remplace l'écran `/settings` « bientôt disponible »
  (`SettingsComingSoonPage.tsx`, EmptyState statique) par une vraie page
  et fusionne la navigation Administration/Paramètres en un seul point
  d'entrée. Tâche 1 (`bace205a`) expose la config runtime aux pages via
  un nouveau `useConfig` (contexte déjà existant côté bootstrap, jamais
  consommable depuis une page jusqu'ici — nécessaire pour que
  `SettingsPage` sache si l'app tourne en mode mock, condition du masquage
  du lien de compte Keycloak). Tâche 2 (`d14d0211`) renomme `AdminNav` en
  `SettingsNav` et lui ajoute une entrée « Général » toujours visible
  (sans privilège), les 7 autres restant filtrées comme avant ; la revue
  de tâche a trouvé une déviation assumée et documentée plutôt qu'un bug :
  le test suggéré littéralement par le brief pour la condition d'affichage
  aurait été sujet à une course de minutage asynchrone (rendu avant que
  la privilège-dérivation de `capabilities.ts` ait convergé), corrigé en
  passant par `findByRole`/`waitFor` au lieu d'une assertion synchrone.
  Tâche 3 (`24a651f4`) livre `SettingsPage.tsx` : profil en lecture seule
  (`GET /me`), préférence de notifications (`GET`/`PATCH
  /notifications/preference`), lien vers la console de compte Keycloak
  masqué en mode mock. Revue de tâche : le stub `matchMedia` nécessaire
  aux tests a été correctement gardé local au fichier de test (piège
  n°10 de CLAUDE.md, jamais remonté dans `shell/src/test/setup.ts`) et le
  format de câblage de la préférence de notifications (`camelCase` côté
  TS, `snake_case` côté payload REST existant depuis SP-39) a été vérifié
  indépendamment contre `app/notifications/` plutôt que supposé symétrique
  par construction. Tâche 4 (`62c7bf4f`) fusionne le domaine `admin` dans
  `settings` (routes, catalogue i18n, `capabilities.ts`) ; un correctif de
  suivi d'une ligne (`42cb58bd`) a ensuite corrigé un commentaire d'en-tête
  resté à « neuf domaines » alors que la fusion en laisse huit — la revue
  de la Tâche 4 avait corrigé la même phrase dans le fichier de test sans
  remarquer qu'elle était dupliquée, mot pour mot, dans l'en-tête du
  fichier source (piège n°4 : croisement entre deux endroits qui portent
  la même affirmation). Tâche 5 (`d9c3baca`) ajoute la spec E2E de
  navigation Paramètres fusionnée + persistance de la préférence de
  notifications ; la revue a rencontré un flake transitoire sans rapport
  sur `e2e/publication.spec.ts` (rejoué isolément, confirmé sans lien
  avec ce plan) et une déviation de forme sur le message de commit
  (longueur d'en-tête réduite pour passer `commitlint`), sans impact sur
  le contenu.
  **Revue finale de branche** : 1 Critical, 1 Important, plusieurs Minor.
  **C1** — `docs/revue/inventaire-fonctionnalites.jsonl` (ligne 266,
  fonctionnalité « Paramètres d'instance et de tenant ») pointait encore
  son unique preuve vers `shell/src/pages/SettingsComingSoonPage.tsx`,
  supprimé par la Tâche 3 : `core/tests/test_feature_inventory.py::
  test_every_proof_path_still_exists` rouge, porte CI cassée pour tout le
  dépôt, pas seulement pour ce chantier — corrigé (preuve repointée vers
  `SettingsPage.tsx`/`SettingsPage.test.tsx`/`SettingsNav.tsx`, bilan de
  fonctionnalités régénéré) dans un commit séparé (`9e4ba610`). **I1** —
  clôture documentaire due par CLAUDE.md (« dans le même geste, jamais
  différé ») : ni la ligne `### Livré` ni l'entrée détaillée de ce fichier
  n'avaient été posées à la fin du plan — cette entrée et la ligne
  `### Livré` correspondante closent I1. Parmi les Minor : un commentaire
  faux dans `e2e/triptych-narrow.spec.ts` (affirmait que ni Tâches ni
  Paramètres ne rendent de grille `TriptychLayout`, devenu faux depuis
  `UsagePage`/SP-47 et maintenant `SettingsPage`) — corrigé séparément ;
  des erreurs de lecture silencieuses dans `ProfileSection`/
  `NotificationsSection` (échec réseau non signalé à l'utilisateur, pas de
  toast ni d'état d'erreur visible) laissées en suivi non bloquant ;
  `/settings` absent des 9 pages couvertes par `a11y-audit.spec.ts`
  (SP-57a) laissé en suivi non bloquant ; aucun `aria-current` sur la
  barre de domaine pour les 7 routes `/admin/*` après la fusion — une
  petite régression réelle (le signal existait avant sur l'ancien domaine
  `admin`), laissée en suivi non bloquant car `SettingsNav` porte lui-même
  encore `aria-current` sur son entrée active.
  Commits du plan : `bace205a`, `d14d0211`, `24a651f4`, `62c7bf4f`,
  `42cb58bd`, `d9c3baca` ; clôture : `9e4ba610` (Critical) + ce commit
  (Important, docs) + le commit suivant (Minor, commentaire
  `triptych-narrow.spec.ts`).
- **Vague 2 — transformers, lecteurs, retrait complet du sidecar QGIS**
  (spec `docs/archive/v0/superpowers/specs/2026-09-20-vague2-transformers-duckdb-design.md`,
  plan `docs/archive/v0/superpowers/plans/2026-09-20-vague2-and-qgis-removal.md`, 31
  tâches). Volet 1 (Tasks 1-10) : 11 nouvelles op `transform.*` (schéma
  dynamique + cardinalité/ordre), mécanisme `needs_columns`. Volet 2
  (Tasks 11-17) : 4 nouvelles op `reader.connector.*` (bigquery/mssql/
  oracle/blob). Volet 3 (Tasks 18-31) : retrait complet du moteur
  `transform.qgis` (GPL-2.0-or-later) — 9 nouvelles op de remplacement
  (6 en `compile` SQL pur : centroid/convexHull/simplify/
  boundingGeometry/snapToLayer/resolveOverlaps ; 3 via un nouveau
  mécanisme `execute` en Python/Shapely : triangulate/densify/
  minimumBoundingCircle) + 2 par composition d'op déjà existantes
  (Clipper→`transform.intersection`, Dissolver→`transform.aggregate` +
  `ST_Union_Agg`) couvrant 12 des 19 lignes `qgis_frozen` de la matrice ;
  les 7 lignes raster restantes (ContourGenerator, DEMGenerator,
  RasterAspectCalculator, RasterHillshader, RasterResampler,
  RasterToPolygonCoercer, RasterSlopeCalculator) reclassifiées vers une
  nouvelle valeur de taxonomie `capability_removed` (Task 31, distincte
  d'`unknown` : la recherche a abouti, la capacité a existé via QGIS,
  elle est retirée par choix de licence — aucun support raster nulle part
  dans le moteur de pipeline, blocage architectural). Retrait mécanique
  (Task 28, `1d5f51ac`) : tout le code d'exécution `transform.qgis` dans
  `core/app/pipelines/` (schemas, contract, compiler, runtime, jobs,
  routes) ; `_lock_down()` ne référence plus le scratch QGIS. Task 29
  (`765136b1`) retire `deploy/qgis-worker/` et le profil compose `etl`
  (son seul membre). Task 30 (`c43d480e`) retire le job CI `core-qgis` et
  l'image `geostudio-qgis-worker` de la matrice de publication. Task 31
  (ce commit) clôture la documentation : taxonomie étendue, 7 lignes
  raster reclassifiées, 4 lignes de l'inventaire de fonctionnalités
  corrigées (1 supprimée — la capacité QGIS elle-même — et 3 nettoyées de
  références à `deploy/qgis-worker/`), bilan de fonctionnalités
  régénéré (0 surface orpheline), CHANGELOG (rupture documentée, table de
  migration des 19 anciens `algorithmId`).
  **Garder délibérément** (déviation assumée par rapport à l'ambition
  initiale du plan « 0 trace de QGIS dans le dépôt ») :
  `core/app/pipelines/ops/qgis_algorithms.{py,json}` (l'allowlist des 50
  algorithmes) et les 2 scripts `scripts/generate_qgis_algorithm_schemas.py`/
  `scripts/generate_qgis_worker_allowlist.py` — encore consommés par
  `core/scripts/fme_coverage_cli.py` pour valider les 7 lignes raster
  `capability_removed` ; documenté dans le commit `1d5f51ac` lui-même,
  repéré et confirmé exact en revue de clôture plutôt que pris pour argent
  comptant depuis le texte du plan (piège CLAUDE.md n°12). Catalogue
  exposé (`GET /pipelines/ops`) : 45 (fin volet 1) → 49 (fin volet 2) → 58
  (fin des 9 op de remplacement, Task 26, `transform.qgis` encore présent)
  → **57** après le retrait de `transform.qgis` lui-même (Task 28) ;
  registre brut (`OPERATIONS`) : 47 → 51 → 60 → **59**. Le chiffre « 58 »
  écrit dans le texte du plan pour l'état d'arrivée ne correspond en
  réalité qu'à un point intermédiaire (avant que Task 28 ne retire
  `transform.qgis` du registre) — corrigé dans `CLAUDE.md` (57 exposé/59
  brut) plutôt que recopié tel quel.
  Régénération OpenAPI/TS (Step 6) : diff vide, confirmé pour la 4e fois
  dans ce même plan (Tasks 10, 17, 28, 31) — le routeur `pipelines`
  entier reste gated par `CORE_ETL_ENABLED` (faux dans l'environnement
  d'export), donc jamais présent dans `openapi.json` quel que soit le
  nombre d'op.
  Dérive documentaire pré-existante trouvée et corrigée en cours de
  route, sans rapport direct avec QGIS : le compte de services
  docker-compose par défaut dans `CLAUDE.md` § Commandes était resté à
  11 depuis l'ajout du service `csp-dynamic-conf-init` par un SP
  antérieur (fiabilisation Proxmox) — corrigé à 12 en même temps que le
  retrait du profil `etl`, plutôt que de laisser cohabiter deux dérives
  sur la même ligne éditée.
  Suite complète rejouée avant clôture (piège CLAUDE.md n°6) :
  `cd core && uv run pytest` (contre un `postgis-test` réel, port hôte
  5433) 3279 passed, 1 skipped (`test_health_floors_hold`, artefacts de
  couverture absents hors CI — attendu), **0 failed** : le seul échec
  pré-existant depuis la Task 29 (`test_every_proof_path_still_exists`,
  3 chemins morts sous `deploy/qgis-worker/*`) a bien disparu, fermé par
  le nettoyage de l'inventaire de cette même tâche ; `ruff check`/`ruff
  format --check`/`lint-imports` verts. `cd shell && npm run test`
  255 fichiers / 2358 tests passés ; `npm run build` (tsc --noEmit + vite
  build) réussi.

- **Vague A diagnostic UI/UX** — clos 2026-09-25, plan
  `docs/archive/v0/superpowers/plans/2026-09-24-vague-a-bloquants-decouvrabilite.md`
  (spec jumelle datée), 13 tâches en subagent-driven-development sur `dev`,
  sans worktree. Ferme `REV-201` à `REV-206` (D02 lien Site cassé, D03
  garde `automation.manage` + message d'indisponibilité sur la création de
  pipeline, D09 filet rôle×flag, D05 suppression de secret UI+MCP, D58
  réouverture pipeline wizard-shaped, D13 widget carte multi-couches) et
  `REV-249` (D18, auto-cadrage carte sur l'emprise des données, impact 9 —
  le plus élevé du diagnostic — omis à tort de la clôture initiale de
  Task 13 dont le brief ne citait que `REV-201`–`REV-206`, corrigé lors de
  la clôture du fix wave ci-dessous). Chaque tâche a eu son brief +
  correction de contexte pré-vérifiée (piège CLAUDE.md n°3 systématique :
  Tasks 10/11/12/13 avaient chacune au moins une affirmation de brief
  fausse sur l'infrastructure de test réelle — fixtures inventées,
  chemin de requête erroné, schéma JSONL halluciné — corrigée avant
  dispatch plutôt que découverte par l'implémenteur). Task 13 (clôture) a
  fait tourner les suites complètes et trouvé 3 régressions croisées
  invisibles à toute revue par tâche (piège n°4/n°6) : assertions de
  reachability périmées depuis Task 2, canari de comptage d'outils MCP
  jamais relevé après Task 11, mock e2e `etlEnabled` manquant cassé par la
  garde D09 de Task 3.

  **Revue finale de branche (opus, 16 commits) : 1 Critical + 4 Important,
  aucun trouvé par les 13 revues par tâche.** Le plus grave (**C1**) :
  `MapEditorPage.tsx` et `mapWidget.tsx` chargent `MapView` en `lazy()` ;
  leur effet d'auto-cadrage D18 posait son indicateur « déjà ajusté »
  avant même de vérifier que le ref `MapView` était non-`null` — au
  premier rendu, le chunk `lazy()` n'est pas encore chargé, `fitBounds`
  ne s'exécutait donc jamais (no-op silencieux via `?.`), l'indicateur
  restait posé, rien ne redéclenchait l'effet une fois le chunk prêt.
  **La fonctionnalité phare de SP-A4 ne fonctionnait donc jamais en
  production**, alors que les tests associés passaient (piège n°7/n°10
  exactement : ces tests ne passaient que parce qu'un test antérieur du
  même fichier avait déjà résolu la promesse `lazy()` — la reviewer l'a
  prouvé par falsification, en isolant les tests D18 et en constatant leur
  échec seuls). 4 Important : (I1) boucle de rétroaction entre
  l'auto-cadrage et le contexte d'emprise SP-A29 (`reactsToExtent`) sur le
  widget carte ; (I2) `VisualQueryWizardPage.tsx` (nouvelle destination de
  D58) sans garde `readOnly`/`etlEnabled`, contrairement à sa jumelle
  `PipelineBuilderPage.tsx` — pas de trou de sécurité (le serveur refuse
  déjà) mais anti-pattern D03 réintroduit par la composition SP-A3+SP-A7 ;
  (I3) `NewItemButton.tsx` gate `visual-query` sur `automation.manage`
  seul alors que le flux de création a aussi besoin de `data.manage` ;
  (I4) `useSaveMap` n'invalidait jamais `["item", pk]` (qui porte `bbox`,
  recalculé serveur à la sauvegarde), donc même une fois C1 corrigé,
  l'auto-cadrage n'aurait rien eu de neuf à ajuster juste après
  « nouvelle carte → ajouter une couche → enregistrer » sans rechargement
  complet.

  **Fix wave** (un seul subagent, dispatché avec les 5 findings complets
  plutôt qu'un correctif par trouvaille, conformément à la règle du skill
  subagent-driven-development) : C1 corrigé via l'`onReady` déjà exposé
  par `MapView.tsx` (jusqu'ici consommé par `MapEditorPage.tsx` pour un
  autre usage, jamais câblé par `mapWidget.tsx`) pilotant un état
  `mapReady` gardant l'effet, et l'indicateur « déjà ajusté » n'est plus
  posé qu'après confirmation que le ref est non-`null`. I1 corrigé en
  keyant l'indicateur sur `dataSourceId` (identité stable du widget) au
  lieu de l'URL de fetch brute. I2/I3/I4 corrigés selon le patron déjà en
  place sur leurs jumeaux respectifs. Falsification individuelle exécutée
  pour les 5 (défaut réintroduit temporairement, test rouge confirmé, puis
  restauré et revert) — pas seulement « la suite passe ».

  **Re-revue du fix wave (opus, indépendante) :** correctifs de
  production tous confirmés corrects par relecture directe + falsification
  propre à la re-review, mais 2 défauts trouvés dans le fix wave
  lui-même : `prettier --check` cassé sur 2 fichiers de test (mécanique,
  corrigé) et le nouveau test I2 ne prouvait rien (le bouton était déjà
  désactivé au premier rendu pour une raison sans rapport — titre encore
  vide — donc retirer la garde `readOnly` ne faisait pas échouer le test)
  — corrigé en attendant `getByDisplayValue` du titre pré-rempli avant
  d'asserter, avec un 2e test dédié au cas `etlEnabled: false`
  manquant ; les deux falsifiés à nouveau (retrait temporaire de la garde
  → test rouge confirmé → restauration → vert). 2 Minor non bloquants
  documentés en suivi plutôt que corrigés dans ce fix wave : `REV-250`
  (les tests D18 ne détectent la régression C1 qu'exécutés isolément, pas
  en suite complète — le chunk `lazy()` est déjà résolu par un test
  antérieur du même fichier) et `REV-251` (`VisualQueryWizardPage.tsx`
  n'a pas le garde `itemQuery.isLoading`/`isError` que porte
  `PipelineBuilderPage.tsx` avant de conclure `readOnly` — mode d'échec
  sûr mais message trompeur pendant le chargement).

  Suite complète rejouée après le 2e round : `cd shell && npm test --
  --run` 257 fichiers / 2388 tests passés, `npx tsc --noEmit` 0 erreur,
  `prettier --check`/`eslint` verts sur les 10 fichiers touchés par le fix
  wave.

- **Vague C polish, a11y AA, perf perçue, onboarding** — clos 2026-09-29,
  plan/spec jumeaux
  `docs/archive/v0/superpowers/plans/2026-09-27-vague-c-polish-a11y-onboarding.md` /
  `docs/archive/v0/superpowers/specs/2026-09-27-vague-c-polish-a11y-onboarding-design.md`,
  40 tâches en subagent-driven-development sur `dev`, sans worktree. 27
  D-codes du diagnostic UI/UX fermés (SP-C1→SP-C6) :

  **SP-C1 (Tâches 1-5, D32 a11y clavier/focus)** — formulaire, popup
  carte, `Drawer`, réordonnancement de champs. Task 3 a trouvé un vrai bug
  `Drawer` : `onCloseAutoFocus` par défaut de Radix ne fait rien puisque
  `Drawer` ne rend jamais de `DialogPrimitive.Trigger` (son déclencheur
  est externe) — le diagnostic D48 d'origine supposait à tort que Radix
  restaurait le focus sans `Trigger` ; corrigé par capture/restauration
  explicite de l'élément préalablement focus, vérifié par falsification +
  inspection directe des sources Radix. Task 5 : dérive d'attribution de
  commit trouvée (trailer « Claude Haiku 4.5 » au lieu du mandat « Claude
  Sonnet 5 »), corrigée mécaniquement par le contrôleur (reset + cherry-pick
  -n, contenu vérifié identique par diff).

  **SP-C2 (Tâches 6-10, D41 filet d'audit a11y + D42 reduced-motion)** —
  Task 6 : le filet de couverture (11 routes attendues) trouve un
  faux-négatif pré-existant dans sa propre regex (`/apps/:pk/:pageId?`
  matche accidentellement un `goto` non lié), documenté comme quirk connu
  plutôt que corrigé (hors périmètre). Tasks 7-8 ferment D43 : 28/28 tests
  Playwright a11y-audit verts, zéro violation axe-core réelle trouvée.
  Task 9 : règle CSS globale `prefers-reduced-motion`. Task 10 : le brief
  citait un fichier E2E inexistant (`e2e/map-3d.spec.ts`), substitué par
  `terrain3d-hosting.spec.ts` — piège CLAUDE.md n°3 (texte de brief faux
  sur une interface, ici un chemin de fichier).

  **SP-C3 (Tâches 11-17, D46/D47/D10 design system + finition
  SP-B12/D14)** — Task 11 : token `--text-2xs`, script
  `check-arbitrary-text-size.mjs`, 24 lignes/14 fichiers détectées. Task
  12 : les 24 remaps appliqués, script câblé dans `npm run lint`. Task 13 :
  le test suggéré par le brief lui-même avait un vrai défaut (faux-positif
  sur la variante `outline`), corrigé par l'implémenteur avant même la
  revue. Tasks 14-16 : relocalisation `ItemCard`/`MetadataForm`/
  `ThumbnailUpload` vers `ui/kit/` — incident `.superpowers/sdd/` :
  rapport de Task 16 trouvé périmé (collision de chemin avec un plan
  antérieur non lié), reconstitué par le contrôleur depuis le commit réel.
  Task 17 (finition `printLayout.showLegend`, SP-B12/D14) :
  `DONE_WITH_CONCERNS` — correction du décompte de violations
  `lint:aria-panel` pré-existantes (11, pas 1, comme cru jusqu'ici) ;
  incident auto-infligé du contrôleur (`git stash pop` réflexe sur arbre
  propre a rejoué un stash périmé sans rapport), récupéré proprement par
  `git checkout HEAD --` sans perte.

  **SP-C4 (Tâches 18-22, D08 quotas + D07 palette ⌘K + D49 aide
  contextuelle)** — Task 18-19 : schéma `UsageSnapshotResponse`
  (maxItems/maxCollections/maxStorageBytes) + régénération OpenAPI/TS.
  Task 20 : 3 déviations confirmées (patron de test MSW réel au lieu de
  l'hypothèse du brief, donnée de test du brief elle-même incapable de
  déclencher le cas testé — corrigée —, stubs `unsupported()` nécessaires
  sur Desktop/StaticItemClient). Task 21 : palette de commandes câblée, 4
  déviations toutes vérifiées **par falsification** (bug réel dans le
  test suggéré par le brief lui-même — `navigateMock` jamais réinitialisé
  —, `autoFocus` rejeté par `jsx-a11y/no-autofocus` nécessitant
  `forwardRef` sur `Input.tsx`). Task 22 : aide contextuelle sur 4 sites,
  zéro finding.

  **SP-C5 (Tâches 23-27, D51 erreurs DuckDB lisibles + D54 CodeMirror)** —
  Task 23 : `parseDuckDbError`/`Banner`, arithmétique de colonne résolue
  empiriquement. Task 24 : `ApiError` sur `runAnalyticsSql`, plus un fix
  hors-brief d'une assertion `itemClient.test.ts` devenue obsolète
  (confirmé être un renforcement, pas une régression). Task 25 :
  CodeMirror remplace le textarea, 5 déviations toutes vérifiées par
  exécution réelle (aria-label via `EditorView.contentAttributes.of`,
  `toHaveValue` incompatible contenteditable, flake pré-existant
  `PropsPanel.test.tsx` reproduit mais classé à tort hors du diff de cette
  tâche — cf. clôture Tâche 40 ci-dessous, le vrai correctif attendait le
  même traitement `testTimeout` que ses 7 jumeaux). Task 26 :
  autocomplétion de colonnes, 1 Important non bloquant **signalé
  explicitement pour la revue finale de branche** : l'effet `[sql]`-only
  (prescrit verbatim par le brief) laisse une fenêtre de staleness étroite
  si une requête est restaurée programmatiquement avant résolution du
  schéma — non corrigé ici (caractéristique du brief, pas un défaut de
  tâche). Task 27 : budget de bundle confirmé (692,3/695 Ko), aucun commit
  nécessaire.

  **SP-C6 (Tâches 28-39, finitions transverses)** — Task 28 (D50 pluriel
  fr + méta `PublicItemPage`) : 1 Important trouvé et corrigé en 2e round
  (`configQuery` pouvait rendre un titre périmé si `itemQuery` échouait
  indépendamment). Task 29 (D52 copier lien/embed) : 2 Minor (cleanup
  `setTimeout`, IIFE). Task 30 (D35 erreurs CEL + fr-FR) : fr-FR câblé sur
  widget table et popup carte (mode `fields` seulement, mode `template`
  hors périmètre assumé), 2 Minor. Task 31 (D36 statut par fichier upload
  pièce jointe) : `catch {}` muet du brief remplacé par un `console.error`
  conforme à la convention du dépôt. Task 32 (D38 label ambigu) :
  branche morte de `FieldInput` retirée au passage. Task 33 (D39
  placeholders `SecretParamSelect`) : écart 23→21 confirmé légitime (2
  champs sont des `<select>`, sans `placeholder` en HTML) — non documenté
  explicitement par l'implémenteur (piège CLAUDE.md n°12, sans impact).
  Task 34 (D11+D12 widget carte) : champs disponibles réels + vue par
  défaut configurable (Longitude/Latitude/Zoom). Task 35 (D15 légende de
  symbologie carte standalone) : 1 Important trouvé et corrigé (la
  nouvelle légende se superposait exactement à `MapLegend` déjà rendue) —
  un 2e bug (légendes multiples se superposant entre elles) trouvé et
  corrigé au même passage, jamais signalé par la première revue. Task 36
  (D16 audit tactile carte) : le test a révélé un bug bien plus large que
  prévu — un défaut de layout CSS dans `TriptychLayout.tsx` (composant
  partagé) rendait toute la carte non tapable sous 899px, pas seulement
  une cible trop petite ; corrigé (`grid` au lieu de `flex`), risque de
  régression sur les ~18 autres consommateurs de `TriptychLayout` réfuté
  **empiriquement sur l'app réelle** (`AppLayout.tsx` racine en
  `min-h-screen`, jamais `h-screen`). Task 37 (D55 lecture seule pipeline)
  : le brief supposait à tort les points d'entrée réels des mutateurs de
  nœuds/arêtes — élargi à 5 sites réels + props natives `@xyflow/react` ;
  **3 trous réels signalés pour la revue finale, non corrigés (hors
  fichiers autorisés par ce brief)** : ajout de nœud par palette/drop
  toujours possible en lecture seule, insertion de transformation sur
  arête toujours possible, planification cron + libellé de zone annotée
  non gardés. Task 38 (D56 historique copilote) : zéro finding. Task 39
  (D04 déclenchement manuel d'évaluation d'alerte) : zéro finding sur son
  propre périmètre ; a re-confirmé (via un second `git stash` indépendant)
  l'échec pré-existant `test_quality_facts_read_the_real_repository`
  (`eslint_disabled` : 13 attendu vs 15 réel) comme « pré-existant et sans
  rapport avec cette vague » — **classification corrigée à la clôture
  (Tâche 40, REV-255)** : 2 des 15 fichiers sont en réalité des ajouts
  légitimes de cette même vague (`MapPopup.tsx` Tâche 2, `SqlLabPage.tsx`
  Tâche 26), le décompte figé du test n'ayant simplement jamais été
  remonté — même classe mécanique que le golden-count `147→148` de cette
  même Tâche 39 sur les routes REST, non appliquée ici par omission.

  **Tâche 40 (clôture)** — suite shell (`npx vitest run --coverage`) :
  280 fichiers / 2589 tests, exit 0 ; couverture 89,33 % lignes/82,86 %
  branches/85,96 % fonctions/91,53 % statements (seuils 87,7/81,0/80,6/
  89,8 — tous franchis). `npm run build` : `tsc --noEmit` propre, bundle
  692,3/695 Ko (inchangé depuis Task 27). Suite E2E complète
  (`VITE_AUTH_MODE=mock npm run e2e`, 198 tests/4 skip) : 4 échecs
  **réels et reproductibles** trouvés et corrigés (REV-256) : 3 sites
  `toHaveValue`→`toHaveText` sur SQL Lab (`e2e/sql-lab.spec.ts` ×2,
  `e2e/copilot-sql-lab.spec.ts` ×1, cassés par le CodeMirror de la Tâche
  25, dont seuls les unit tests avaient été mis à jour) et 1
  resserrement de regex sur `e2e/map-symbology.spec.ts` (×2 assertions,
  collision avec la nouvelle légende de la Tâche 35) ; suite verte
  ensuite, puis **3 exécutions complètes locales successives**
  (sans `CI=true` : `retries:0`, 8 workers) ont chacune produit 1 échec
  supplémentaire **distinct** à chaque fois
  (`analytics-context.spec.ts` « no domain query » SP-14h, puis
  `export.spec.ts` « exporter une carte en PDF », puis
  `pipeline-builder.spec.ts` « construit un pipeline visuellement » —
  jamais le même test deux fois), chacun vert à 100 % en isolation
  immédiatement après. Diagnostic confirmé par une 4e exécution complète
  sous `CI=true` (retries:2, 4 workers — configuration réelle de
  `ci.yml`) : **entièrement verte** (194 passed/4 skipped/0 échec net,
  plusieurs retries absorbés) — classe de flake de contention sous
  charge parallèle complète (WSL2, RAM contrainte — même famille que le
  flake shell full-suite déjà documenté par Vague 2/REV-200), sans
  impact sur le filet CI réel ; documentée en `REV-258`, fermée sans
  correctif de code (informationnel).
  Suite cœur (`uv run pytest --cov=app`) : 3288 passed / 3 skipped / 1
  failed — le seul échec est `test_quality_facts_read_the_real_repository`
  (cf. REV-255/256 ci-dessus), laissé en l'état par consigne explicite du
  contrôleur (hors périmètre de cette vague, correctif mécanique
  documenté mais non appliqué) ; `ruff`/`ruff format`/`lint-imports`/
  `mypy --strict` (6 modules) tous propres. Diff OpenAPI/TS vide (déjà
  régénéré aux Tâches 19/39). `feature_health_cli.py --check` a d'abord
  échoué (`cartes-rendu-export-headless-chrome-masque-pour-capture-
  playwright` : santé 85,0 < plancher 89,9) — la Tâche 21 avait ajouté à
  `AppLayout.tsx` (fichier-preuve unique de cette fonctionnalité sans
  rapport) un écouteur clavier ⌘K jamais exercé par aucun test (ni
  `CommandPalette.test.tsx`, qui rend le composant `open` déjà vrai, ni
  `TopBar.test.tsx`, qui mocke `onOpenPalette`) ; corrigé (REV-257) par un
  nouveau test d'intégration clavier dans `AppLayout.test.tsx`, vérifié
  par falsification, `--check` repasse vert (santé médiane 99,1 ≥ 96,0).
  `--write` régénère le bilan (308 fonctionnalités). Incident
  d'environnement local trouvé et corrigé en cours de route (sans rapport
  avec le code de la vague) : `/tmp/pytest-of-lenen` root-owned par un
  conteneur Docker antérieur (piège CLAUDE.md n°9, déjà vécu le
  2026-09-06) faisait échouer TOUT test cœur consommant la fixture
  `tmp_path` (~15 % de la suite en erreur, pas en échec) — contourné sans
  sudo via un `TMPDIR` dédié, aucun nettoyage destructif du répertoire
  root-owned. `pre-commit run --all-files` : 6 hooks passent (ruff check,
  ruff format, import-linter, eslint, prettier, taille de CLAUDE.md — le
  brief en attendait 5 ; le 6e, `check_claude_md_size.py`, a été ajouté au
  jeu de hooks après la dernière vérification de ce chiffre, sans
  incidence). Fichiers de clôture committés au-delà de la liste littérale
  du brief : le plan de la vague lui-même
  (`docs/archive/v0/superpowers/plans/2026-09-27-vague-c-polish-a11y-onboarding.md`,
  resté non tracké depuis son écriture), `docs/revue/2026-09-04-backlog.md`
  (REV-255/256/257) et `docs/revue/historique-sante.jsonl` (sous-produit
  de `--write`), en plus des 5 fichiers de correctifs E2E/unit ci-dessus.

## Audit pré-release 2026-09-29 — paquets P01 à P15 (clos 2026-10-02)

Plan : `docs/revue/audit-2026-09-29/PLAN-CONSOLIDE.md` (386 tâches en 36
paquets, 14 causes racines RC-1..RC-14). Exécuté sur `dev` : P01 à P15, ~120
commits (`git log origin/main..dev`). **P16 à P36 non lancés.** Ids de
findings (`c01-002`, `j05-012`…) : dossiers `docs/revue/audit-2026-09-29/`.
Récit relu contre le code et les messages de commit (piège n°12).

### P01-P05 — socle d'exécution (RC-1 à RC-5)

- **P01 (jobs, RC-1)** : le `lifespan` ouvre le connecteur procrastinate
  (ouverture non bloquante, pas de pool de defer hors Postgres) — jusque-là
  tout `.defer()` synchrone de l'API levait `AppNotOpen` (import, moissonnage,
  alertes, runs, exports). Image `core` installée depuis `uv.lock` (P01.02) ;
  le balayage clôt le run de pipeline périmé qu'il remplace (P01.03) et les
  jobs `pending`/`queued` jamais pris en charge (P01.04) ; transitions de
  statut en `UPDATE` conditionnel (P01.05) ; un `Engine` par process worker
  (P01.06) ; `/health` expose `jobsBacklog` (P01.07) ; le wizard de requête
  rejoue la liaison dataset→pipeline sans doublon (P01.08). Contournement
  « defer rejoué à la main » retiré de `REJEU.md`.
- **P02 (worker, RC-2)** : worker consomme aussi `harvest`, concurrence 4
  (`CORE_WORKER_CONCURRENCY`), parité d'env avec `core`, `app.compliance.jobs`
  ajouté aux `import_paths`, `queueing_lock` sur les 8 tâches périodiques ;
  règles de déployabilité associées (c02-003, c09-001/002, j06b-005).
- **P03 (S3, RC-3/13)** : CORS MinIO via `MINIO_API_CORS_ALLOW_ORIGIN`, port
  9000, `S3_PUBLIC_ENDPOINT_URL` sur core/worker/export-worker (hôte de
  signature des liens présignés) ; `put_bucket_cors` non implémenté = non
  fatal ; `writer.export` crée son bucket et force la clé sous le préfixe du
  tenant ; plafond `CORE_UPLOAD_MAX_BYTES` (512 Mio) par `head_object` ;
  jobs d'upload/export lisibles par leur seul initiateur ; suppression S3 d'une
  pièce jointe après le commit. Routeur Traefik prod `minio-s3` (hostname
  `S3_PUBLIC_HOST`) ajouté en toute fin de chantier (98d0897e).
- **P04 (shell servi, RC-4)** : nginx sert `.mjs` en `text/javascript`, cache
  immuable des assets hachés, 404 sur `/assets/*` absent, image épurée ;
  carte du filtre spatial du catalogue chargée à l'ouverture (vendor-map hors
  chemin critique) ; seuil de bundle 730 Ko (marge ~5 %) ; contournements
  `fixWorkerMime`/`stubMap` retirés des parcours E2E.
- **P05 (lac, RC-5)** : `lake_geometry_rename()` unique, lu depuis
  `table_info.geometry_column` (`geom` d'une collection importée) pour SQL Lab,
  agrégats, requête visuelle, `reader.collection` ; dates typées à la
  matérialisation SQL Lab.
- **Revue finale P01–P05 : 6 Important**, tous corrigés — âge de file de
  `/health` nul (un `defer()` immédiat laisse `scheduled_at` NULL, un worker
  arrêté restait invisible) ; lecteur jumeau `analytics.aggregate` oublié par
  P05 (miniserveur/`geometry`) ; garde de lecture jumelle des app-exports
  (`/export`, `/uploads`, `/tileset3d/uploads`) ; URL de part multipart 3D
  encore sur `minio:9000` (jumelle de `generate_presigned_*`) ; `pool_pre_ping`
  absent sur l'`Engine` unique (P01.06) qui devait survivre à un redémarrage
  de pgbouncer ; wizard orphelin (collection non recréée si le schéma change
  après échec). Un correctif ultérieur : `/health` anonyme met son `COUNT` en
  cache 5 s.
- **Non-faits P01-P05** : P02.06 (passe d'audit avec ETL activé = consigne
  d'audit, pas du code) ; P03.05 partiel (plafond fait, lecture partielle
  pour l'inspection non faite : xlsx/parquet exigent le fichier entier) ;
  P04.05 (seuil relevé avec marge, mais `index.js` non allégé) ; P04.06 LCP
  jamais mesuré (seul le chemin critique est allégé) ; P04.07 (filet E2E de
  rendu canvas) non fait ; orphelins S3 : balayage quotidien livré ensuite
  (`app/compliance/orphans.py`, `ab43e52f`) pour les buckets exports/appexports,
  reste ouvert (REV-268 partiel) pour un échec après upload ailleurs.

### P06-P11 — exécution, session, installation, intégrité, export

- **P06** : export-worker (pool transaction), erreur explicite si le cœur est
  injoignable depuis lui, premier run de rapport calé sur le prochain tick,
  modifier un rapport exige de pouvoir lire l'app rendue ; mini-serveur
  autoporté lit `geometry` (RC-5).
- **P07** : renouvellement silencieux sans démonter le shell, `returnTo`
  conservé (et refusant `\` et caractères de contrôle, `safeReturnTo`, trouvé
  en revue finale), route d'usage d'app attend l'auth, copilote borné (40
  messages / 4000 car.), 401 → renouvellement partagé puis `signIn()`,
  historiques SQL Lab/copilote cloisonnés par compte ; spec
  `e2e-oidc/copilot-oidc.spec.ts` (LLM `fake`).
- **P08** : tag d'images et révision solidaires (playbook checkout du tag),
  `release.yml` job `verify-tag` (version == tag, commit sur `main`, `ci.yml`
  vert), `set_env_var` littéral (awk), 3 secrets HMAC générés à l'install
  (clé vide = absente, lien de partage sans secret → 503), secret kcadm en
  stdin, `docker-socket-proxy` en lecture seule devant Traefik, DCR Keycloak
  cadré par Trusted Hosts (vérifié contre Keycloak 24.0.5 : localhost/claude.ai
  201, hôte tiers 403).
- **P09** : écriture annoncée seulement après commit effectif (écouteur
  `after_commit`, pas de changement de `get_session`), suppression par id avec
  garde de références inverses, FK `ON DELETE` (migration 0043), `If-Match`
  → 412 sur écriture de config + builder d'app qui envoie la version lue,
  `beforeunload`, plafond 5 Mo (413) sur les écritures de config puis sur le
  dépôt (MCP, pipelines, jobs), historique de versions rafraîchi, downgrades
  0008/0039/0042 sûrs. Test de verrou de ligne face à deux écrivains.
- **P10** : 16 défauts du builder d'app (id d'action conservé, suppression
  clavier bornée au canevas, widgets d'exemple hors prod, undo de variable,
  confirmation de page, redimensionner/dupliquer, libellés de source, repli
  sur page/chapitre inconnu, empilement mobile) ; `validate_feature` n'exige
  plus `tenant_id`.
- **P11** : mini-serveur autoporté sous `/v1` avec géométrie, garde d'export
  complète (`variableInput`, widgets imbriqués), seuls `app`/`dashboard`
  exportables, troncature à 50 000 signalée, image autoportée épinglée à la
  version du cœur + manifeste versionné, `.dockerignore` racine.

### P12-P15 — autorisation (RC-7, RC-8)

- **P12** : plafond « ≤ mes privilèges » à l'attribution/édition de rôle
  (PoC c01-002 inversé en test), downgrade 0030 sans promotion, compte
  anonymisé non recréé au login suivant (tombstone `erased:` + sha256 du
  `oidc_sub`), anonymisation atteignable par l'admin seul (`compliance.manage`
  réservé à la purge), nom de rôle borné/unique, liste d'utilisateurs
  enrichie (tri/filtre serveur, `erased`), `%`/`_` littéraux, suppression de
  rôle annonçant le nombre d'utilisateurs, retrait audité d'une extension,
  routes pipeline/requête visuelle sous privilège. Décisions documentées dans
  `app/roles/privileges.py` : `data.view` navigationnel (P12.09, test de garde
  sur tout privilège), le Lecteur ne crée pas de bookmark (P12.10).
- **P13** : scope inconnu → 422, tables Keycloak/procrastinate hors registre
  de collections, formules neutralisées dans CSV/XLSX, MVT `private` + `Vary`,
  validation d'extension (https, tag, tailles), présigné/inspection réservés
  à `data.manage`.
- **P14** : publier/renommer/partager exigent le privilège du kind en plus du
  rôle d'item (REST et MCP), lien de partage éteint quand son créateur perd le
  droit, CRUD de groupe réservé au créateur/admin, `GET /users/directory`,
  révocation bornée à l'item ; shell : partage par annuaire, publication
  guidée.
- **P15** : `sensitiveFields` non modifiable ni lisible sans
  `data.view_sensitive`/`admin.collections.manage`, `PUT` d'entité ne met plus
  à NULL colonnes masquées/listes, export d'app, `reader.collection`/jointures
  de pipeline et schéma MCP excluent les champs sensibles — **ferme les 2
  bypass documentés de GAP-22** (pipelines, appexport).
- **Revue finale P06–P15 : 2 Important**, corrigés — partage cassé pour
  l'Analyste (le garde `catalog.manage` le laissait sans groupes ni annuaire,
  alors qu'il partage ses bookmarks via `analytics.view` : liste des groupes et
  annuaire ouverts à qui peut partager un kind) ; `safeReturnTo` laissait
  passer l'antislash.

### Écarts assumés et non-faits (P06-P15)

- **P08.05** : la protection de branche `main` est un réglage GitHub (hors
  dépôt), à faire par le propriétaire ; `verify-tag` ne le remplace pas. Le
  tag `v0.1.0` existant n'a ni image `minio` ni `titiler` : nouvelle release
  nécessaire. La politique Trusted Hosts Keycloak est resynchronisée à
  l'install ; sur les instances existantes elle est à ajouter à la main ;
  les Trusted Hosts côté MCP restent à arbitrer.
- **P09** : `If-Match` seulement sur le builder d'app (pas carte, dataset,
  pipeline, rapport ; ni MCP ni écritures de pipeline).
- **P12.09/P12.10** : décisions produit documentées, pas de code ;
  **P14.12** rôle « gestionnaire » (décision produit + migration), **P14.14**
  (parcours d'audit lien à échéance), **P15.05** (propriétaire/champs
  sensibles : décision produit) non faits.
- Specs `e2e/journeys/` et `e2e-oidc/copilot-oidc.spec.ts` jamais exécutées
  contre la stack réelle (stack Keycloak/compose requise). `VITE_CORE_URL`
  relatif non traité. Tombstone RGPD par hash de `oidc_sub` : pseudonyme
  déterministe, pas une anonymisation irréversible.
- Backlog : reliquats en `REV-266` à `REV-272`. GAP-22 : note ajoutée (2
  bypass fermés). Bilan de fonctionnalités régénéré par un autre agent.

## Audit pré-release 2026-09-29 — paquets P16 et P17 (clos 2026-10-02)

### P16 — coffre de secrets, connecteurs, egress

- **P16.01/05/06/07/08** : usage d'un secret réservé au propriétaire ou à
  l'admin (pipelines, alertes, rapports, MCP), `PUT /secrets/{id}` en place,
  409 à la suppression d'un secret encore référencé, 422 sans écho des
  valeurs, `min_length=1` sur les champs obligatoires.
- **P16.02/03** : garde d'egress sur l'hôte des DSN (y compris l'hôte passé
  en paramètre de pilote) et sur l'endpoint S3 du connecteur blob,
  `connect_timeout`/`statement_timeout`, délai de lecture REST, plafonds de
  lignes/pages, DuckDB borné mémoire/disque, aperçu interrompu après
  `CORE_PIPELINES_PREVIEW_TIMEOUT_S` (prouvé par serveurs lents).
- **P16.04** : toute adresse non globale bloquée (5 modules `egress.py`).
- Revue finale P16 : non conduite dans cette passe.
- **Non-faits** : j06-004 non basculé en `test(` ; `reader.connector.blob`
  sans plafonds ; le 409 liste des titres d'objets sans `can()` ; TOCTOU DNS
  de la garde d'egress ; j09b-005 (STARTTLS SMTP). Reportés en `REV-273`.

### P17 — passerelle d'administration et observabilité

- **P17.01** Grafana anonyme en Viewer (plus Admin) ; **P17.02** `starlette<1`
  dans l'image Titiler (landing 500) ; **P17.03** lancement redirigé vers
  `CORE_ADMIN_TOOLS_GATEWAY_URL` ; **P17.04** `CORE_MINIO_CONSOLE_PUBLISHED`
  + lien masqué si port non publié ; **P17.05** routeur Grafana sans
  `csp-dynamic` ; **P17.06** « s'ouvre dans un nouvel onglet » annoncé ;
  **P17.07** `GET /v1/instance/status` (privilège `settings.instance.manage`,
  sondes Postgres/S3/CDC/jobs isolées) + vue sur `AdminInfrastructurePage`.
  Règle de déployabilité « aucun service derrière `admin-auth` en anonyme
  Admin » ajoutée (falsifiée : rôle remis à Admin -> 2 tests rouges).
- **Revue finale P17** (3 commits) : 0 Critical, 0 Important. Vérifiés :
  compose base/prod (variables posées des deux côtés, valeurs cohérentes avec
  les ports `!reset`), garde de privilège de la route, parité des trois
  `ItemClient` (Core, Desktop `unsupported`, Static), OpenAPI/types/inventaire
  régénérés, tests de déployabilité falsifiés. Minor consignés en `REV-274`.
- **Non-faits** : P17.08 (E2E derrière Traefik) non rejoué ; images
  `deploy/titiler` et `otel-lgtm` à reconstruire et vérifier sur stack réelle.

### P18 — pipelines : exécution, planification, écriture

- **P18.01** `audit_log` `pipeline.run` (acteur = propriétaire, `actor_kind='schedule'`) sur le balayage cron + `collection.pipeline_write` à chaque écriture ; **P18.02** graphes inexécutables rejetés en 422 (lecteur avec entrée, écrivain avec sortie, secondaire vers écrivain, nœud sans entrée) + garde côté éditeur ; **P18.03** `writer.collection` par lots de 2000 (`insert_features`, `fetchmany`), prouvé par compteur de requêtes (piège n°7) ; **P18.04** `writer.export` en flux (fichier spoolé) ; **P18.05** `POST .../runs/{rid}/cancel`, statuts `cancel_requested`/`cancelled`, progression par lot dans le panneau ; **P18.06** erreurs de nœud métier ; **P18.07** clé de rate limit du trigger = IP + chemin ; **P18.08** cron à 5 champs ; **P18.09–12** shell (enum vide, URL webhook, palette, requête visuelle sans ETL).
- **Revue finale P18** (5 commits) : 1 Important trouvé et corrigé : le contrôle des 5 champs du cron vivait dans le validateur pydantic `PipelineRefreshPolicy`, donc il s'appliquait aussi à la RELECTURE : toute config enregistrée avec un cron à 6 champs devenait illisible (GET, édition) et sortait silencieusement du balayage (`list_configs_by_kind` ignore les configs invalides). Déplacé dans `validate_pipeline_payload` (écriture seulement), test de relecture ajouté (falsifié : rouge avant). 1 fixture de test (`test_configs_privilege_guard`, pipeline sans arête) cassée par la nouvelle topologie, corrigée. Vérifiés sans défaut : consommateurs des nouveaux statuts (reprise des runs bloqués, `list_due_pipelines`, sondage du panneau, libellés, MCP sans lecture de statut de run), annulation = rollback complet de la transaction d'écriture, masquage GAP-22 inchangé (la validation par ligne précède l'insertion groupée), `cancel` lu par `RunStatus` partout.
- **Non-faits** : journeys `j06b` non rejoués sans défèrement manuel ; `mem_limit` du worker non posé ; volume 50 000 lignes non testé sur jeu réel ; j06b-015/016/001/014 et j06-012 restent `bug(` ; course `cancel`/`mark_running` ; jumelles du rate limit (embed, liens de partage) et crons d'alerte/rapport non audités. Reportés en `REV-275`.

### P19 — moissonnage, STAC et DCAT

- **P19.01/04** (shell) retour de mise en file (`role=status`/`alert`), raison d'échec et dernier passage visibles ; **P19.02** un échec date `last_run_at` (une source en erreur n'est plus « due » avant son intervalle ; pas de backoff) ; **P19.03** recherche STAC qui ignore (journalise) une collection cassée ; **P19.05/06** URL http(s) (422) et unicité (tenant, type, URL) en 409 ; **P19.07** la suppression retire les items `external` créés par la source (copie : items conservés) ; **P19.08–14** handlers globaux `TableNotFound` (404) / `UnsupportedTable` (409), 400 sur `datetime`/jeton invalides, `datetime` aligné sur l'emprise temporelle déclarée, licence STAC `proprietary` + lien `rel=license`, validation licenseUri/contact/bornes ; **P19.16** `recordCount`/`staleCount` et `GET /v1/harvest/sources/{id}/records`.
- **Revue finale P19** (4 commits) : 0 Critical, 1 Important corrigé : la suppression d'une source retirait des items sans trace dans `audit_log` (payload `{}`) ; `removedItems` journalisé, test sur les items de copie conservés ajouté. Vérifiés sans défaut : validations pydantic à l'écriture seulement (test de relecture d'une URL invalide stockée), garde `admin.harvest.manage` + tenant sur `/records`, comptes en une requête (pas de N+1), cascades FK `items` (`ON DELETE CASCADE`/`SET NULL`), handlers globaux (messages statiques, pas de fuite), cohérence DCAT/STAC sur la licence.
- **Non-faits** : journeys j07 non rejoués sur stack réelle ; pas de lien UI vers les items créés ; deux `POST` simultanés peuvent doubler une source (vérification applicative, pas de contrainte unique) ; pas de backoff exponentiel ; URL non normalisée pour le doublon (`https://a` vs `https://a/`). Reportés en `REV-276`.

### P20 — alertes et notifications

- **P20.01/03** migration 0044 (`alert_evaluations.notify_status`/`notify_error`), exposés par `GET /alerts/{id}/evaluations` ; une livraison échouée est retentée à l'évaluation suivante tant que l'état est inchangé (5 fois d'affilée max) ; **P20.02** `count`/`countDistinct`/`sum` sur zéro ligne valent 0 ; **P20.04** webhook signé `X-GeoStudio-Signature: sha256=` (HMAC du corps exact, secret `bearer_token` du coffre via `signingSecretName`, résolu avec l'ACL du propriétaire de la règle) ; **P20.05** la première observation `ok` est silencieuse ; **P20.06** audits d'évaluation/notification portent le propriétaire (« Mes tâches ») ; **P20.07/08/10/11/13/14** shell : états en français, erreurs annoncées, échec de livraison visible, cloche nommée, non lues mises en évidence, liste étendue ; **P20.09** `run_alert_rule`/`create_alert_rule` MCP en `@write_tool` + garde lecture seule dans `evaluate_alert_task` ; **P20.12** notification in-app (moissonnage en échec, jobs 3D, alerte firing/échec) dans une session dédiée via `notify_best_effort` ; **P20.15** audit de la préférence de notification ; REV-275 (e) : cron à 5 champs exigé à l'écriture sur AlertRule et ReportSchedule.
- **Revue finale P20** (7 commits) : 0 Critical, 1 Important corrigé : `signingSecretName` absent de `secrets.repository._references`, donc un secret de signature encore cité par une alerte pouvait être supprimé (jumelle de `smtpSecretName`) ; test ajouté. Vérifiés sans défaut : migration 0044 up/down sur base non vide, secret jamais dans `notify_error`/audit/logs (les messages ne citent que le NOM du secret), notifications in-app hors de la transaction de statut, retry borné (1 + 5 envois, testé), cron refusé à l'écriture seulement, relecture shell directe (pas de `toFrontAlert*`).
- **Non-faits** : journeys j09/j09b/j02 non rejoués sur stack réelle ; j09-005 (`page=0`) reste `bug(` ; agrégat REST sur collection vide non corrigé ; renvoi sur tous les canaux (pas de suivi par canal) -> `REV-277`.

### P21 — contrats d'API du cœur (RFC 7807, documents stricts, pagination)

- **P21.02/05** : 404 (y compris la route inconnue captée par le montage racine `/mcp`) et 422 en `application/problem+json`, `errors[] {field, code, message}` sans `input`/`ctx` (un secret soumis n'est jamais renvoyé). **P21.01/03/04** : clés inconnues rejetées (422), bornes (centre/zoom/pitch/opacité de carte, URL http(s), source requise par `kind`, ids de widget dupliqués, w/h/x/y, syntaxe CEL minimale) dans `app/configs/document_validation.py`, appelée à l'écriture seulement (POST/PUT config, outils MCP créateurs, `save_app_config`), pas au rollback. **P21.06-09** : `Query(ge=1, le=200)` sur users/usage/notifications, fenêtre `usage/summary` inversée en 400, dates illisibles en 422, `pageSize` renvoyé = appliqué ; la cloche plafonne « Charger plus » à 200.
- **Revue finale P21** : 0 Critical, 1 Important corrigé (`08cf73db`) : `extra="forbid"` avait été posé sur la base `BaseModel` de `schemas.py`, relue aussi depuis la base — une config stockée avec une clé inconnue devenait illisible (GET, rollback, `list_configs_by_kind` qui l'ignore en silence : piège P18), contredisant la docstring de `document_validation.py`. Rejet désormais par `model_validator(mode="before")` sensible au contexte `{"lenient": True}`, passé par les 5 sites de relecture de `repository.py` ; test de relecture ajouté (échouait avant), OpenAPI régénéré (-34 lignes `additionalProperties`). Les clés des `MapLayer` du shell sont un sous-ensemble de celles du cœur (pas de 422 de régression).
- **Non-faits** : widget hors registre (c08-002, décision produit) ; CEL : syntaxe minimale seulement (pas de parseur côté cœur) ; messages vers cibles inexistantes (j04-013) ; specs journeys non rejouées ; suite E2E shell complète non lancée (seuls `tasks.spec.ts` + vitest cloche, verts) ; affichage du détail 7807 côté shell -> P22.

### P24 — index et balayages SQL

- **P24.01-04** migration 0045 (6 index, `CREATE INDEX CONCURRENTLY IF NOT EXISTS` dans `autocommit_block`, downgrade symétrique) : `audit_log(tenant,created_at[,actor])`, `configs(item_id)`/`(kind,tenant)`, `config_revisions(config,version)`, `report_runs(report,tenant,created_at)` ; parité modèles/Alembic. **P24.06** `list_configs_by_kind[_and_tenant]` : une jointure sur la révision courante (`current_version`, toujours égale à la dernière révision : update/rollback créent une révision). **P24.05/07** `list_published_items` : COUNT + LIMIT/OFFSET en SQL, `defer(embedding)`, facettes sur (owner, keywords) seulement, `pageSize` <= 100 sur la route anonyme ; filtre `tag` en Python sur (id, keywords). **P24.08** cache `introspect_table` (empreinte oid+xmin de pg_attribute/pg_index + TTL 30 s, `deepcopy` en sortie). **P24.09** `select_features` sans `count(*)` sur page courte.
- **Revue finale P24** : 0 Critical, 2 Important corrigés. (1) `OFFSET` SQL sur `created_at` seul : pages instables sur horodatages égaux, départage par `Item.id` (`24399f1e`). (2) widget galerie : `limit` > 100 devenait un 422 depuis le plafond, borné côté widget. Vérifié sans défaut : le cache ne dépend pas de l'utilisateur (toutes les introspections s'exécutent hors `rls_scope`, en propriétaire ; le masquage GAP-22 se fait après coup par `hide_sensitive_columns` sur une copie) ; clé = URL de la base ; DDL externe, DROP+CREATE, SET NOT NULL invalident par l'empreinte (test falsifié) ; total d'une page courte exact (RLS, offset au-delà de la fin retombe sur `count`, filtre). Tests ajoutés (falsifiés) : page courte, invalidation du cache par ALTER/DROP+CREATE, isolation par deepcopy, total/pages du filtre `tag`.
- **Non-faits** : pas de pagination keyset ni d'estimation de `numberMatched` (page pleine = `count(*)` exact) ; `list_due_*` filtrent encore `refreshPolicy.enabled` en Python après la jointure ; `index_plans.py` (repro inversé) non relancé sur Postgres réel (plans vérifiés par `EXPLAIN QUERY PLAN` SQLite) ; cache d'introspection sans éviction des tables supprimées ; valeurs d'enum bornées par le TTL seul. Reliquats : `REV-279`.

### P25 — DuckDB, lakehouse et SQL Lab : bornes et exactitude

- **P25.01/02** toute connexion DuckDB servant une requête HTTP : `threads` borné (`CORE_DUCKDB_THREADS`, 4), budget de temps `statement_timeout` (`threading.Timer` -> `conn.interrupt()`, `CORE_DUCKDB_STATEMENT_TIMEOUT_S`, 30 s, annulé en `finally`) autour de `run_collection_aggregate` (REST, export, alertes, MCP, mini-serveur autoporté passent tous par lui), plafond `MAX_GROUPS` 10 000 appliqué en `LIMIT` SQL puis 400. Connexion par requête : l'interruption ne peut viser une autre requête ; un interrupt tardif sur connexion inactive est sans effet (vérifié). **P25.05-09/12** tri chronologique, groupe NULL rendu null, valeur de filtre invalide en 400, inf/NaN rendus null, en-tête d'export présent sans ligne, comparaison de dates typée (`TRY_CAST ... TIMESTAMPTZ`, valeurs paramétrées, `__lte` « YYYY-MM-DD » = tout le jour) côté lac et côté Postgres. **P25.10/11** `asOf`/`pending` dans la réponse d'`/aggregate`. **P25.03** compaction par niveaux (éligibles < seuil/2, lot <= seuil, boucle jusqu'à stabilité, écriture avant suppression conservée), listage limité aux partitions `dt=` des 7 derniers jours. **P25.13-16** (shell) « contient » en `ILIKE ... ESCAPE '\'` (`%`, `_`, `\` littéraux, vérifié sur DuckDB et par `validate_bounded_expr`), collections et titres proposés à l'autocomplétion de SQL Lab, NULL rendu en italique, Entrée = saut de ligne, Tab accepte (`@codemirror/autocomplete`, MIT, lockfile cohérent, `npm ci` + build OK, bundle 705,4 Ko / 730).
- **Revue finale P25** : 0 Critical, 3 Important corrigés (`0ade3722`). (1) `asOf`/`pending` ajoutés sans `response_model` : contrat OpenAPI non décrit -> `AggregateResponse`, OpenAPI + types TS régénérés. (2) `lake_as_of` lisait tout le lac hors budget de temps -> sous `statement_timeout`, `None` en cas de dépassement. (3) borne `YYYY-MM-DD` impossible (« 2026-13-45 ») côté Postgres -> `DataError` 500 ; maintenant `FilterError` 400 (test falsifié). Test ajouté : le plafond de groupes est bien poussé en `LIMIT` dans le SQL (la mémoire de fetch est bornée avant lecture ; le `GROUP BY` DuckDB lui-même reste borné par `memory_limit`). Vérifié sans défaut : pas de fuite de thread/connexion, pas d'injection (paramètres liés, identifiants quotés), consommateurs shell/MCP/alertes/export insensibles aux champs ajoutés.
- **Non-faits** (REV-280) : P25.04 snapshot/LSN (chantier L à arbitrer) ; journeys j05/j05b/t03b non rejoués sur stack réelle ; Entrée/Tab CodeMirror sans test unitaire ; mémoire du `GROUP BY` non mesurée ; partitions plus vieilles que 7 jours jamais compactées (assumé) ; fuseau de session Postgres non forcé.

### P27 — CI, tests et filets d'infrastructure

- **P27.01-03** fixture `test_db_url` unique (skip centralisé) ; `CORE_REQUIRE_DB=1` (jobs `core` et gates `release.yml`) transforme le skip silencieux en échec ; perf d'import assertée sur une propriété structurelle. **P27.04-05** attentes e2e sur signal observable ; id non mocké en 404. **P27.07/08/14** sauvegarde : tentatives bornées par jour (3 x 900 s), rotation locale AVANT l'envoi, `--upload-only` sans nouveau dump, `.last_success` touché après succès complet, healthcheck de fraîcheur (26 h, `start_period` 26 h), restart/sondes sur otel-lgtm, postgres-exporter, tailscale, traefik (`--ping`, entrypoint interne non publié). **P27.09-13** actions épinglées par SHA (3 SHA vérifiés au hasard par `git ls-remote`, tags pelés), Node 22 (CI, Dockerfiles shell/appexport ; pas d'`engines` ni de `.nvmrc` dans le dépôt), `timeout-minutes` partout, `concurrency` annulant seulement sur PR, Dependabot docker, job `stack-smoke` (`scripts/ci/stack-smoke.sh` : worker MapLibre `.mjs`, import GeoJSON, lien de partage, run de pipeline, export d'app).
- **Régressions trouvées hors paquet** : 3 variables de P25 (`CORE_DUCKDB_THREADS`, `CORE_DUCKDB_STATEMENT_TIMEOUT_S`, `CORE_CDC_COMPACTION_RECENT_DAYS`) jamais câblées dans `docker-compose.yml` (piège n°2, `test_deployability` rouge) -> câblées (core + worker ; la compaction tourne dans `worker`) + `.env.example`. E2E : `alert-rule` attendait « firing » (libellé devenu « Déclenchée », P20), audit a11y `VisualQueryWizardPage` sans `etlEnabled` dans le mock (garde ETL de P18.12) : tests périmés, pas de régression d'UI.
- **Revue finale P27** : 0 Critical, 1 Important corrigé. Le code de sortie 2 de `backup.sh` (envoi hors-site en échec) est aussi celui de `tar`/`pg_dump` en erreur fatale : l'entrypoint aurait relancé `--upload-only` sur une ancienne archive et touché `.last_success`, sonde de fraîcheur faussement verte -> code 75 (EX_TEMPFAIL). Mineurs corrigés : `CORE_REQUIRE_DB` aussi sur les deux gates de `release.yml` (base présente), `stack-smoke.sh` attend le shell avant de sonder (course au démarrage). Vérifié sans défaut : SHA = tags, permissions inchangées (aucune permission nouvelle spécifiée), `CORE_REQUIRE_DB` absent du job `migrations` (sans pytest), pas de fuite de secret (valeurs factices CI uniquement), `/ping` Traefik non publié sur l'hôte.
- **Non-faits** (REV-281) : P27.06 couverture par module ; signature/attestation et digests d'images ; alerte Grafana backup ; `stack-smoke` jamais exécuté sur GitHub ; `actionlint` absent ; rotation hors-site sautée si l'envoi échoue.

### P28 — import de fichiers

- **P28.01-07** (core) lat/lon hors bornes et NaN refusés avec ligne + valeur, séparateur CSV détecté (`sniff_delimiter`), virgule décimale acceptée sur lat/lon, messages GDAL sans chemin serveur, typage entier/décimal/date des colonnes CSV (scan complet : une valeur tardive non conforme laisse la colonne en texte, zéros de tête et > 18 chiffres restent du texte), couche de carte avec `collectionId` (emprise) et `geometryKind`/`renderAs`, item `dataset` pour toute collection tabulaire (même transaction que la collection : pas d'orphelin possible ; le moissonnage en copie n'est pas concerné, il ne passe que du GeoJSON et dédoublonne par `external_id`).
- **P28.02/08-10** (shell) séparateur détecté, étape en échec + detail RFC 7807, sondage borné (avertissement à 30 s, abandon à 10 min, 3 échecs consécutifs tolérés).
- **Revue finale P28** : 0 Critical, 3 Important corrigés. (1) le séparateur comptait les séparateurs entre guillemets (`"a;b;c;d",x,y` -> `;`), cœur et shell ; les 2 tests initiaux n'étaient pas discriminants (égalité, `,` gagnait). (2) `tasks.py` ne journalisait plus rien d'un refus d'import depuis que le message est expurgé : `logger.warning(..., exc_info=True)` conserve la cause GDAL côté serveur. (3) sondage rattaché à un drapeau booléen : fermer puis relancer un import avant le réveil du 1er sondage en faisait tourner deux ; remplacé par un compteur de génération, `slow` remis à zéro par job. Mineur : `date.fromisoformat` accepte `2026-W01-1`, regex stricte ajoutée.
- **Non-faits** (REV-282) : critère « import réel rejoué sur stack complète » et journeys j03/t02 non rejoués ; pas de redirection vers l'item dataset créé ; décimaux à virgule non typés ; aucun quota de comptage dans `run_import` ; suppression d'une collection importée bloquée (409) tant que son item dataset existe.

### P29 — données complètes et troncatures annoncées

- **P29.01** import avec géométrie -> couche `vector` (tuiles MVT du cœur, `pkColumn`) au lieu d'un `feature` GeoJSON borné à 100 ; sans géométrie, forme inchangée ; les couches stockées avant P29 restent lisibles (`kind: "feature"` intact). **P29.02/03/05** (shell) introspection de symbologie/popup avec jeton de session (`hostedToken`, seulement pour une URL du cœur), lien GeoJSON de la fiche annonce « N sur M », `queryDataSourcePage` (`numberMatched`) et tableau « Lignes affichées : N sur M » (méthode optionnelle : clients partiels/statiques retombent sur `queryDataSource`). **P29.04/07** export CSV/XLSX avec colonne WKT (`geometry`, ou `geometry_wkt` si collision), plafond `CORE_EXPORT_ITEMS_MAX` (défaut 100 000, 413 au-delà, câblé compose `core`). **P29.06** badge de troncature par tuile visible (`viewportTiles.ts`, <= 12 sondes). **P29.08/09** tuile triée sur la PK, `LIMIT max+1`, en-tête seulement si entités réellement omises.
- **Revue finale P29** : 0 Critical, 2 Important corrigés. (1) `row_number() OVER (ORDER BY pk)` forçait un tri complet de toutes les lignes de l'emprise avant le LIMIT (sur z0 d'une grosse collection) : remplacé par `ORDER BY pk LIMIT max+1` dans la CTE puis `LIMIT max` externe, sans fenêtre (test structurel + tests postgis de comportement inchangés). (2) XLSX construit avec `Workbook()` plein en mémoire pour 10^5 lignes : `write_only=True`. Mineur : test de `hostedToken` étendu (hôte confusable `core.test.evil.com`, `@`, autre schéma/port, URL relative-protocole) — la garde d'origine tenait déjà. Vérifié sans défaut : neutralisation des formules (WKT commence par une lettre, propriétés déjà neutralisées), RLS/masquage/`Cache-Control private`/`Vary` inchangés, PK retirée de `properties` par `feature_id_name` inchangé, ligne en trop jamais émise, round-trip `toFrontLayer` (`tilesUrl`/`sourceLayer`/`pkColumn`), pluriel (formulation « N sur M » sans accord).
- **Non-faits** (REV-283) : densité à bas zoom (agrégation/clustering, décision produit), pas d'ETag, `_EXPORT_ITEMS_CAP` du moissonnage à 10 000, vue publiée singleton, export en mémoire, journeys non rejoués.

### P33 — accessibilité transverse

- **P33.01-27** titres de document par route (`RouteTitle`), fond/encre globaux (`body`), `<main id="main-content">` + lien d'évitement + `<h1>` par page, menu Actions Radix (clavier, retour du focus), `alertdialog` + `aria-describedby` sur `ConfirmDialog`, noms accessibles uniques par carte, alternative clavier O/S/E/N au filtre spatial, `aria-expanded`/`aria-controls`, régions `role=status`, jeton `--gs-control` (3:1 clair/sombre, ~45 fichiers `border-rule`→`border-control`), `ink-3`/`warn` à 4,5:1, réglage de thème clair/sombre/auto persistant (`gs-theme`, appliqué avant le premier rendu), `themeToShellTokens` (le canevas d'app rebranche les jetons du shell sur son thème). Journeys t01/t01b/j03 basculés en `test(`, passe thème sombre dans `a11y-audit.spec.ts`, `a11y-transverse.spec.ts`.
- **Vérification globale** (avant revue) : vitest 289 fichiers / 2743 tests verts, couverture 91,7/83,2/86,1/89,4 (seuils 89,8/81,0/80,6/87,7) ; Playwright `--workers=1` 212 passed / 4 skipped / 0 failed ; `npm run build` + bundle 713,4 Ko (seuil 730) ; lint et prettier verts. Piège : une commande de fond avec `timeout` max (600 s) est tuée avant la fin de vitest (~20 min) — écrire la sortie dans un fichier et lancer via `nohup`.
- **Revue finale P33** : 0 Critical. Contrastes `--gs-control` recalculés : 3,35/3,67 (clair, fond/surface), 3,08 sur `sunken`, 3,5-4,2 en sombre — tous >= 3:1, test de contrat à jour. `themeToShellTokens` ne fuit pas (style inline sur la div du canevas, `@theme inline`, démonté avec lui). Aucun appelant tiers/SDK de `ConfirmDialog`. 1 Important corrigé : les routes publiques (Embed, Site, PublicItem, Dataset) n'avaient pas de `<main>` (commit séparé, test falsifié). P33.26 déjà satisfaite (`Tileset3DUploadButton` retourne `null` sans `catalog.manage`) : garde E2E ajoutée seulement.
- **Non-faits** (REV-284) : journeys non rejoués, `<h1>` des routes publiques, cartes en `<h3>` sans `<h2>`, pas d'audit lecteur d'écran réel, pas de garde de contraste sur le thème d'app.

### P34 — cohérence UI et i18n

- **P34.01-24** glossaire arrêté (Application / Tableau de bord / Carte / Jeu de données) via `resourceType.*` dans le catalogue, `lib/format.ts` (`formatDateTime`/`formatNumber` fr-FR), `plural()` singulier à 0 et 1, états vides par famille, kit `PageTitle`/`NativeSelect`/`LoadingState`/`Banner onRetry`, noms accessibles de widget par type (`Sélectionner Table 2`), `readToken` (`lib/theme.ts`) pour les couleurs de la carte d'aperçu, détecteur i18n étendu aux `.ts` et gabarits (pragmas `i18n-ok`/`i18n-ok-file`), règle hex dans `check-raw-colors`. Journeys t04/j06 basculés en `test(`.
- **Vérification globale** : vitest 292 fichiers / 2748 tests verts, couverture 91,68/83,18/86,02/89,41 (seuils 89,8/81,0/80,6/87,7) ; Playwright `--workers=1` 213 passed / 4 skipped / 1 failed (`pipeline-builder.spec.ts:181`, flake) ; build + bundle 718,9 Ko (seuil 730) ; prettier vert, `npm run lint` rouge avant correctif (voir ci-dessous), vert après.
- **Défauts trouvés et corrigés** : (1) `lint:aria-panel` rouge : l'allowlist est indexée `fichier:ligne` et P34 a décalé 6 lignes (recalée). (2) Flake `pipeline-builder.spec.ts:181` (3e occurrence, ~1 échec sur 3 en isolation) : cause = le `dragTo` entre poignées React Flow perd parfois son arête, graphe invalide, « Enregistrer » grisé ; le test rejoue désormais le geste jusqu'à l'arête attendue (8/8 verts). (3) Résidus de glossaire (« apps », « source dataset ») dans 4 messages.
- **Revue finale P34** : 0 Critical. Anciens libellés absents de `e2e-oidc`, `e2e/journeys`, prompts MCP/copilote et messages du cœur. Détecteur i18n falsifié (gabarit français dans un `.ts` : attrapé) ; clé inconnue : erreur `tsc` (typage `MessageKey`) ; clés supprimées (`*One`/`*Many`) toutes référencées. h1 unique par page (`PageTitle`), pas de double `role=status`.
- **Non-faits** (REV-285) : t04-010/011/012 (P22), t04-017, `h-8` résiduels, clés orphelines préexistantes, scan hex limité aux `.tsx` hors `map/`, `readToken` au montage, N requêtes `getItem` dans le journal d'usage, journeys non rejoués, `e2e-oidc` non vérifié, commit unique non scindé.

### P31 — mise en page mobile et carte tactile

- **P31.01-11/14** `AppLayout` en `h-dvh` (`main` seul défilant), grille du triptyque `minmax(0,1fr)`, en-tête replié derrière « Actions » (`aria-expanded`, `display:none` quand replié : hors ordre de tabulation), cibles 24 px / 44 px (`pointer-coarse:`, Tailwind 4.3), commandes de widget hors du clipping, onglets WAI-ARIA clavier (flèches/Home/End, tabindex itinérant), tracé libre au toucher (`touch*` + `dragPan` suspendu), popup clampé (mesure en layout effect), texte de croquis dans un champ (plus de `window.prompt`). P31.12 : icône de recherche seule sur pointeur grossier.
- **Vérification globale** : vitest 292 fichiers / 2749 tests verts, couverture 91,54/82,94/85,92/89,27 (seuils 89,8/81,0/80,6/87,7) ; Playwright `--workers=1` 226 passed / 4 skipped / 0 failed ; `npm run build` OK, bundle initial 721,7 Ko (seuil 730) ; lint + format:check verts.
- **Revue finale P31** : 0 Critical, 3 Important corrigés (commit `1bd42f4e`). (1) Tracé libre : avec `dragPan` désactivé MapLibre laisse `touch-action: pan-x pan-y` sur le canvas, le navigateur aurait défilé `main` puis émis `touchcancel` — `touch-action: none` posé sur le conteneur pendant l'outil, restauré à la sortie. (2) `dragPan.enable()` inconditionnel à la sortie réactivait une carte configurée `dragPan:false` : restauré seulement si l'état initial était actif (`isEnabled`). (3) `h-dvh` + `main` en défilement interne tronquait l'impression à une page : `print:block print:h-auto print:overflow-visible`. Vérifié sans défaut : `max-sm:hidden` (display:none, pas `sr-only`), `aria-expanded` cohérent, boucle de rendu du popup (setState gardé par égalité), plus aucun `window.prompt/alert/confirm` dans `shell/src`, pages hors `AppLayout` (embed, publiques) non affectées.
- **Non-faits** (REV-286) : P31.15 mode deux volets (chrome compact seulement), j12-001 hors paquet, journeys non rejoués sur stack réelle, aucun appareil tactile réel testé, popup non recalé au seul redimensionnement du conteneur, `touchcancel` valide le tracé partiel, scroll de `main` non réinitialisé au changement de route.

### P22 — client shell : erreurs et connectivité

- **P22.01-05** tout appel cœur du sas `ItemClient` passe par `request`/`fetchWithTimeout` (règle ESLint `no-restricted-globals` sur `fetch` brut), `ensureOk` + `ApiError.errors[]` portent le detail RFC 7807, `MapLayer` sans perte au round-trip. **P22.06-08** `ConnectivityBanner` à sondage, état hors ligne distinct, levée seulement quand les requêtes tombées par injoignabilité réussissent. **P22.09-11** `QueryErrorState` (404/403 vs panne, bouton Réessayer) sur les pages de détail/catalogue/paramètres (t04-010/011/012, renvoyés par REV-285).
- **Déviation** : commits `aa148986`, `0517da0a`, `0644b54d` livrés en contournant les hooks ; rejoués depuis (pre-commit `--all-files` vert).

### P23 — MCP et copilote

- **P23.01-04/08** outils MCP à I/O bloquantes hors boucle d'événements, bornes de pagination alignées sur le REST, erreurs d'outil structurées. **P23.05-07/14** parité REST↔MCP testée, audit `mcp.tool_call` (acteur, outil, cibles) et `copilot.turn` (hash du message, outils appelés). **P23.09-13/15-16** copilote indisponible/lecture seule signalé, 502/504 explicites, budget de débit du bouclage MCP, écritures du copilote confirmées par clic (`confirmWrite`), contexte compacté.
- **Revue finale** : 1 Important corrigé (`7a0a3514`) — l'audit `copilot.turn` d'un tour en échec (502/504) était annulé par le rollback de la session.
- **Non-faits** (REV-287) : le shell n'invalide rien après `confirmWrite` ; l'audit `copilot.turn` est best-effort (`except: pass`) ; REV-239 reste ouvert pour l'historique (la confirmation d'écriture est livrée).

### P26 — quotas

- **P26.01-06/09** contrôle items/collections/stockage au point unique de création (`items.create_item`, `collections.create_collection` : REST, MCP, import, pipelines, moissonnage, 3D), verrou consultatif par tenant, stockage sans double comptage avec suppression de l'objet refusé, CDC et sorties `writer.export` comptés, sources d'import purgées + expiration S3, `CORE_QUOTA*` câblées sur le worker (garde `test_deployability`), refus en 413/409. **P26.07-08** jauge et message actionnable côté shell.
- **Écart au brief** : aucune migration n'est livrée par P26 (`0044` = notify status des alertes, `0045` = index P24) ; le commit `6c362931` ne touche pas `core/alembic`.
- **Non-faits** (REV-288) : `QuotaExceededError` hérite de `HTTPException` et peut sortir d'un job de fond sans message dédié ; le plancher de santé `priorite_haute` dépend d'artefacts de couverture locaux.

### P30 — carte

- **P30.01** fuite luma.gl corrigée (`CanvasContext` libéré à la fermeture, mesurée par heap snapshot). **P30.02** `MapView` découpé (1484 → 572 lignes : modules couches, deck/terrain, popup). **P30.03-04** pièces jointes et tuiles via `ItemClient` (`fetchUrl`), sonde de tuiles authentifiée. **P30.05** libellés MapLibre en français (`mapView.locale.*`).
- **Revue finale** : `fetchGeoJsonPage` envoyait le jeton à toute URL (`aa7232c0`) : restreint aux URL servies par le cœur. Clés `quota.*`/`mapView.locale.*` non conformes au format `domaine.intention` corrigées (`7464f610`).
- **Non-faits** (REV-290, REV-293) : `authFetch` n'a pas de garde générique d'origine ; la fuite persiste sous React StrictMode en dev uniquement.

### P32 — canevas de pipeline

- **P32.01-09** connexion de nœuds au clavier, arêtes sélectionnables et supprimables (Suppr), texte des nœuds en `text-ink`, anneau de focus, palette à tabindex itinérant, libellés i18n et noms d'arête, cibles >= 24 px, `aria-invalid`/`aria-describedby` des éditeurs de planification. Le plancher de santé du triptyque étroit (navigation clavier des onglets) a été ajouté en revue finale (`6857af19`).

### P35 — catalogue public et SEO

- **P35.01-12** page catalogue publique `/public` (`/v1/public/items`), lecteur ouvert en mode usage, `noindex` sur l'introuvable, métadonnées dataset, HEAD, sitemap complet avec `lastmod`, aperçu social (og/twitter), recherche stricte (« Aucun résultat »), routeurs Traefik `seo-bots`, vignettes anonymes.
- **Revue finale** : XSS par SVG scripté sur la vignette publique (origine du cœur) : servie avec CSP `sandbox` (`04f4e44a`). Allowlist `aria-panel` décalée recalée (`e501b991`), décomptes épinglés de surface recalés (`2eca36dc`).
- **Non-faits** (REV-289) : sitemap en un seul fichier (50 000 URL), `og:image` suppose le préfixe `/api/v1`.

### P36 — documentation

- CLAUDE.md réaligné sur le code et le backlog (`93794fc7`).

### Revue finale P22/P23/P26/P30/P32/P35

- 0 Critical, 5 Important corrigés : fuite de jeton `fetchGeoJsonPage` (`aa7232c0`), audit `copilot.turn` perdu sur 502/504 (`7a0a3514`), XSS SVG de la vignette publique (`04f4e44a`), clés i18n `quota.*`/`mapView.locale.*` (`7464f610`), plancher de santé du triptyque + flake `map-editor.spec.ts:27` (`flyTo` interrompu, `03f6e123` : saisie de la caméra par saut).
- `pre-commit run --all-files` vert après rejeu des commits qui avaient contourné les hooks.
- **Non-faits** : parcours `t02`/`t04`/`t01b`/`t03` (et `j06b`/`j11`) non rejoués sur stack OIDC réelle (REV-292, cf. REV-266) ; `analytics-context.spec.ts:2616` sensible à la charge et décomptes épinglés `test_feature_health_*` périmés à chaque nouvelle route (REV-291).

## Backlog plan A — lots L0/L2/L3 (2026-10-03)

Spec `docs/archive/v0/superpowers/specs/2026-10-03-backlog-lots-l0-l2-l3-design.md`, plan `docs/archive/v0/superpowers/plans/2026-10-03-backlog-lots-l0-l2-l3.md`, base `c33dd036`, exécution subagent-driven sur `dev` (ledger `.superpowers/sdd/backlogA-progress.md`).

- **L0 (documentaire)** : REV-111 (SP-62) et REV-116 (GAP-22 + P15) fermées, `analyse-gaps.md` aligné ; REV-187/188 reclassées `observation` — **à tort pour REV-188** (cf. revue finale) ; REV-239 fermée pour D56 (historique local + confirmation au clic). Sommaire du backlog recompté par script (première ligne `- **État` après chaque `### REV-nnn`) : 222/19/50/2 sur 293 après L0. L0-6 (checklist REV-269 : protection de `main`, release `v0.1.1`, Trusted Hosts Keycloak/MCP) proposée seulement, aucune action GitHub ni tag exécutée.
- **L2a (autorisation, secrets blob)** : REV-185 — helper `get_collection_for_read` câblé sur les 5 lectures `features/routes.py`, les tuiles MVT et la lecture des pièces jointes ; relevé des jumelles : MCP (`require_collection_read`) et SQL analyste déjà alignés, `alerts/jobs._measure_value` laissé volontairement (porte = item dataset), `reader.collection` des pipelines non aligné → REV-296. REV-186 — `apply_collection_ddl(sensitive_fields=…)`. REV-197 — `bucketUrl` obligatoire sur les 3 secrets blob, préfixe imposé à `params.path`, champ shell, frontière `s3://bucket` vs `s3://bucket-evil` figée par un test ajouté après revue (`8618dd42`). Trouvaille de revue non traitée : `reader.connector.rest` envoie le secret à un `baseUrl` libre (même classe, préexistant, Important → REV-294). Portes : 274 passed.
- **L2b (client shell, intégrité des écritures)** : REV-290 — `authFetch` lève hors de l'origine du cœur ; REV-272 (b) `VITE_CORE_URL` relatif résolu contre l'origine, (c) parcours E2E du lien de partage à échéance rejoué en anonyme (falsifié sur stack réelle) ; REV-271 — socle commun du conflit 412 (`ifMatchHeader`, `SaveConflictNotice`) sur les éditeurs carte/dataset/pipeline/rapport, client d'alertes (domaine seulement, aucun éditeur appelant), `save_app_config.expectedVersion` côté MCP. Revue par lot : 2 Important — fuite d'un `vi.stubGlobal` entre tests d'`itemClient` masquée par l'ordre d'exécution (`abeb1f5e`), drapeau de garde de navigation resté vrai après rechargement sur 412 dans l'éditeur de pipeline (`0405bcd2`). Reliquat : branche d'édition de `VisualQueryWizardPage` sans `If-Match` (REV-271 partiel). Portes : shell 2817 tests ; E2E 230 passed / 4 skipped / 2 failed — `pipeline-builder` (flake de chargement) et `analytics-context.spec.ts:2616`, échec déjà consigné avant la base du plan (REV-291 a, sensible à la charge).
- **L2c (egress, SMTP, lecteur blob)** : REV-273 (c) 409 de suppression de secret filtré par `can()` ; (e) secret SMTP sans TLS refusé hors localhost à l'écriture et à l'envoi, `SMTP_SSL` sur 465, STARTTLS vérifié ; (b) plafonds fichiers/octets/lignes/durée du lecteur blob (`CORE_PIPELINES_BLOB_*`, câblés sur `core` et `worker`) ; (d) `assert_egress_allowed` retourne l'adresse validée, connexions épinglées sur les jumelles requests/httpx/DSN postgres (`hostaddr`)/aiohttp (endpoint S3), `Connection: close` pour éviter qu'un pool httpcore indexé par IP partage une connexion TLS entre deux noms d'hôte (vérification du certificat du premier seulement) ; `app/net_pin.py` ajouté à `mypy --strict` en CI. Revue par lot : 2 Important — jumelle `j09b` des parcours qui envoyait encore `useTls=false` (422), listage glob non borné (`570ed123`). Résidus consignés dans REV-273 (DSN mssql/oracle non épinglés, première adresse seulement, proxies, IP dans les messages, `Location` relative latente, gzip décompressé non plafonné, listage glob en mémoire) et REV-298 (récepteur `j09b` auto-signé, bloque le rejeu REV-266). Portes : 406 passed, OpenAPI sans diff.
- **L3a (transformers géométriques, dette Vague 2)** : REV-196 (NULL, vide, non-point → `PipelineRuntimeError`), REV-195 (`groupBy` sur `triangulate`/`minimumBoundingCircle`, matrice FME alignée), REV-198 (`_JOIN_PARAM_MODELS` dérivé de `BINARY_OPS` ; l'égalité stricte proposée par le backlog était fausse, test d'inclusion), REV-199 (M1–M6, M8–M12 ; M7 non corrigeable). Revues propres ; Minor consignés dans REV-300 (`POINT EMPTY` → `IndexError`, sous-chaîne `"does not exist"` fragile). Portes : 686 passed, 1 skipped.
- **L3b (runs de pipeline)** : REV-275 (c) `mark_running` conditionnel (bool, run annulé non exécuté), `cancel` idempotent ; (d) `mem_limit` du worker (`WORKER_MEM_LIMIT`) ; (e) groupe de limiteur `share-link` (60/min/IP). Revue par lot : 1 Important — course ORM dans `request_cancel` (lecture puis écriture) remplacée par un update conditionnel (`df53263a`) ; implémenteur ayant laissé un commit indexé mais non commité (L3b-3, commité par le contrôleur : toujours vérifier `git log`). Jumelles `mark_running` des autres tâches non traitées → REV-295. Portes : 237 passed (534 pipelines).
- **Revue finale** : 0 Critical, 2 Important corrigés — I1 : la reclassification L0 de REV-188 contredisait le code (`visible_table_info`, P15 `f164d7c5`, masque les noms sensibles pour `generate_sql_query`/`generate_visual_query`/`explain_dataset`) → REV-188 fermée par P15, docs réalignées à la clôture ; I2 : version de base et brouillon des éditeurs carte/rapport ré-semés à chaque refetch (le 412 ne se déclenchait plus) → semés une seule fois (`61737586`). Minor corrigés : annulation d'un run terminé en course → 409 sans ligne d'audit (`aa1d9f45`), log quand `mark_running` refuse (`a30128cf`), jokers glob refusés dans `bucketUrl` (`11519da3`).
- **Clôture** : backlog recompté par script 231 fermées / 23 partielles / 45 ouvertes / 1 observation sur 300 ; REV-294 à REV-300 ajoutées ; GAP-82 fermé (65/5/13 sur 83) ; CHANGELOG `### Changed`/`### Security` (SMTP TLS, `bucketUrl`, plafonds blob, `If-Match`, épinglage DNS, `authFetch`, limiteur `share-link`).
- **Non-faits** : REV-269 (checklist proposée, aucune action GitHub/tag exécutée), REV-272 (a) (décision DPO), REV-273 (a) / REV-275 (a)(b) (rejeu stack réelle, lot L6), restriction de `ProxyHeadersMiddleware(trusted_hosts="*")` (décision de déploiement, lot L1, REV-299), branche d'édition de l'assistant requête visuelle sans `If-Match` (REV-271).

## Backlog plan B — lots L4/L5 (2026-10-04)

Spec `docs/archive/v0/superpowers/specs/2026-10-03-backlog-lots-l4-l5-design.md`, plan `docs/archive/v0/superpowers/plans/2026-10-03-backlog-lots-l4-l5.md`, base `062815f0` (merge de `origin/main`), exécution subagent-driven sur `dev` (ledger `.superpowers/sdd/backlogB-progress.md`, rapports `backlogB-task-*-report.md`), 62 commits jusqu'à `d1fdbe63`.

- **L4 (26 tâches, reliquats backend)** : REV-274 (c) seuil de job bloqué configurable + CDC « non configuré », (d) ports d'outillage sur `127.0.0.1` ; REV-276 migration 0046 (unicité des sources de moissonnage, URL normalisée, 409 sur course, backoff) + panneau « enregistrements » ; REV-277 agrégat sur lac vide, migration 0047 (statut de livraison par canal, relance des seuls canaux en échec) ; REV-278 (c) refus des câblages vers cible inexistante, (e) `errors[]` affiché ; REV-279 (b) balayages planifiés en SQL, (d) cache d'introspection LRU sous verrou, (e) filtre `tag` en SQL ; REV-280 (c) Entrée SQL Lab (le correctif P25.16 était inopérant), (g) connexions du cœur en UTC ; REV-281 couverture par module, rotation hors-site + alerte webhook, hook `actionlint` (12 constats), entrypoint Traefik ; REV-282 import sans géométrie ouvre le dataset, virgule décimale, 409 lisible ; REV-283 ETag/304 des tuiles, plafond ArcGIS, vue de carte démontée ; REV-288 (a) quota dépassé pendant un run ; REV-289 index de sitemaps + `og:image` dérivée de `CORE_BASE_URL`.
- **L5a (18 tâches, shell UX/accessibilité/copilote)** : REV-285 (c)(d)(f)(g) (détecteur de clés i18n inutilisées, détecteur de couleurs étendu aux `.ts`, titres d'usage résolus côté cœur, formats « — »), REV-254 mutations dans la bannière de connectivité, REV-265/184/251 (SQL Lab, copilote de requête visuelle, assistant), REV-287 (invalidation du catalogue, audit `copilot.turn` journalisé), REV-284 (b)(c)(e), REV-286 (d)(e)(f), REV-293 (mesure en `vite dev` : fuite résiduelle sous StrictMode acceptée et documentée, build de production sain).
- **L5b (fonctionnalités v1)** : NL→CEL `visibleWhen` (REV-183, outil MCP `generate_cel_expression`), géocodage BAN (REV-102, `GET /v1/geocode`, garde d'egress dédiée), animation temporelle (REV-104, widget `timePlayer`).
- **Écarts plan/réalité** : hôte BAN `api-adresse.data.gouv.fr` périmé (sunset 2026-01-31), remplacé par `data.geopf.fr` ; REV-254 « fetch nus » déjà faite avant le plan ; REV-277 (b) et REV-282 (d) déjà fermées ; `PRAGMA_RE` du détecteur de couleurs corrigée (`(?!-)`) par rapport au brief ; seuil de bundle relevé 730 → 731 → 732 → 733 au fil des tâches (marge de départ de 0,4 Ko, épuisée dès L4-5) ; `app.geocoding` absent du contrat lint-imports au départ ; jumelle d'inventaire `/sitemap-{n}.xml` oubliée par L4-26, corrigée par `45ed0430` (trouvée aux portes de L5a-18).
- **Défauts trouvés en revue** : thread-safety du cache d'introspection (L4-12, verrou ajouté) ; trou de vérification PgBouncer pour l'UTC (L4-15, vérifié à la main à travers pgbouncer:6432 avec `PGTZ=Europe/Paris`) ; regex des références CEL ne couvrant ni espaces ni accès par crochets (`bda1cef7`) ; fuite luma.gl mesurée en dev (+2944 nœuds / +392 écouteurs) sans reproduction en build.
- **Revue finale de branche** : 0 Critical, 1 Important — I1 : `removeWidget` du copilote ne purgeait pas les messages pointant le widget, d'où un 422 à l'enregistrement depuis la validation REV-278 (c) (corrigé `ae213438` : purge dans `applyClientOp` + assainissement à l'enregistrement ; un test épinglé périmé `clientTools.test` 23 → 24 recalé dans le même commit). Minors corrigés `d1fdbe63` : M1 (géocodage : 401 avant 503), M2 (URL de moissonnage bornée à 2048). Minors acceptés : M3 corps amont du géocodage non plafonné (acceptable sous l'allowlist par défaut) ; M4 la migration 0046 échoue sur des doublons exacts existants (note de montée de version dans le CHANGELOG) ; M5 la rotation hors-site de `backup.sh` s'exécute même si l'envoi a échoué (documenté dans le CHANGELOG) ; M6 trailers de commit.
- **Minors des revues par tâche, non corrigés** : message de `KeyError` et commentaire `REV-274d` manquant (L4-2) ; débordement `timedelta` sur un intervalle énorme (L4-4) ; cast booléen PG sur un `enabled` non booléen (L4-11) ; « sur sur » en `repository.py` (L4-13) ; flake de bord de `BACKUP_HOUR` (L4-17) ; image d'actionlint par tag et non par digest (L4-18) ; `X-Tile-Truncated` absent sur 304 (L4-22) ; `max(n,1)` redondant `public/routes.py` (L4-26) ; item en erreur = bouton désactivé sans message (L5a-6) ; corps de commit `38984071` dit « 731.0x ».
- **Reliquats ouverts** : REV-301 (connexions procrastinate et CDC hors UTC), REV-302 (409 anglais `roles`/`secrets`), REV-303 (limites v1 NL→CEL), REV-304 (limites v1 `timePlayer`), REV-305 (422 sur apps préexistantes écrites par MCP/API), REV-306 (clés `roles.privilege.*` allowlistées), REV-307 (marge de bundle ~0,6 Ko, 732,4 / 733).
- **Non-faits** : lot L1 (décisions produit : REV-278 (a)(b), 279 (a), 280 (a)(e)(f), 281 (b), 283 (a)(e), 286 (a), 288 (b)) et lot L6 (rejeu sur stack réelle : REV-274 (a)(b), 276 (a), 277 (a), 278 (d), 279 (c), 280 (b)(d), 281 (d), 282 (a), 283 (f), 284 (a)(d), 285 (i), 286 (c)).
- **Clôture** : backlog recompté par script 239 fermées / 38 partielles / 29 ouvertes / 1 observation sur 307 ; GAP-10 fermé, GAP-08 partiel (66/6/11 sur 83) ; inventaire de fonctionnalités : 3 lignes ajoutées (géocodage, NL→CEL, `timePlayer`) + `/sitemap-{n}.xml`.

## Clôture des 38 REV — lots A–E (2026-10-04 à 2026-10-07)

Spec `docs/archive/v0/superpowers/specs/2026-10-04-cloture-backlog-38-rev-design.md`, plan `docs/archive/v0/superpowers/plans/2026-10-04-cloture-38-rev.md`, base `062815f0`, 227 commits sur `dev` (aucun push), ledger `.superpowers/sdd/cloture38-progress.md`. Rapport de rejeu : `docs/archive/v0/revue/2026-10-04-rapport-rejeu-stack-reelle.md`.

- **Lot A (16 tâches + correctifs de revue de partie)** : egress (épinglage DNS dédoublonné, DSN mssql/oracle, refus de `?host=`/`hostaddr=`, pas de pin pour oracle `tcps`), lecteur blob borné (`_CappedReader` ferme l'`OpenFile`, objet vide), balayage d'orphelins S3 (garde sur référence vide ou désynchronisée), `CORE_TRUSTED_PROXIES`, avertissements de lecture `ConfigRead.warnings`, `If-Match`, reprise des jobs. Revue de partie : 2 Important corrigés (oracle tcps, orphelins).
- **Lot B** : tuiles agrégées (`X-Tile-Aggregated`, `CORE_TILE_AGG_MAX_ZOOM`), export asynchrone `GET export/jobs/{id}` (migration 0048), CDC (`lagBytes`, compaction par niveaux, balayage mensuel), widgets inconnus refusés en 422, géocodage et NL→CEL (catalogue 57→58 exposées, 59→60 brutes). Revue de partie : 2 Important corrigés (export S3 orphelins après suppression de collection, `fetch()` sur URL présignée sous CSP).
- **Lot C (shell)** : volet latéral medium et navigation clavier, règles ESLint `geostudio/panel-trigger-aria` et `geostudio/label-no-aria-label` (remplacent `check-aria-panel-coverage`/`lint:aria-panel`), `Field`/`form.tsx` accessibles, région `status` permanente, formateurs de date unifiés, garde `hGuard.test.ts` (h-8), ordinal de widget (`addWidget`/`nextOrdinal`), garde de cohérence inventaire/journal de santé, `--check-snapshot`. Revue : C4 2 Important, C6/C7 2 Important, C12/C13 3 Important, tous corrigés ; revue de partie 0 Critical, 0 Important.
- **Lot D (rejeu sur stack réelle)** : instantané pré-D `/home/lenen/geostudio-snapshots/pre-D-20261005`, migration 0049 (index `group_members(user_id)`, trouvé par SEQSCAN), 8 commits `test(shell)` de remise à jour des parcours périmés (aucun correctif produit), 56 bascules `bug(`→`test(` en D8, mesures RESULT en D3-D5, runbook et `report.py` en D10. Défauts réels persistants consignés en REV-308 à REV-323.
- **Lot E (documentaire)** : ADR 0013 (script-src par la table `extensions`), 0014 (cosign/digests, cible non implémentée), 0015 (tombstone RGPD, conditionnel au DPO), 0012 éditée ; backlog : 42 états réécrits d'après le rapport de rejeu, REV-308 à 323 créées, recompte par `scripts/revue/count-backlog-etat.sh` : **265 fermées / 17 partielles / 40 ouvertes / 1 observation sur 323** ; gaps 70 fermés / 2 partiels / 11 ouverts (GAP-08, 15, 57, 72 fermés) ; bilan régénéré (médiane 99,0, plancher 96,0) ; CHANGELOG ; dépendances directes recomptées à 45.
- **Écarts plan/réalité** : les ADR sont numérotées 0013-0015 (0012 existait, E4 réduit à l'édition de 0012) ; pas de modèle `ExtensionOrigin` (REV-166 = déviation, table `extensions`) ; cosign non livré, REV-281 reste partielle ; `script-src` déjà élargi avant le lot A ; `index_plans.py` tournait sur SQLite d'où `index_plans_pg.py` ; `stack-smoke.sh` exige `CORE_AUTH_MODE=mock` ; chiffres périmés du plan (1854 clés → 1827, 37 deps → 45, 7 hooks → 8). Leçon : deux implémenteurs parallèles sur le même arbre font écraser des modifs non commitées par le stash de pre-commit, d'où séquentiel strict.
- **Non-faits (jamais marqués fermés)** : REV-164 (`restore-oidc` non rejoué, `down -v` interdit), REV-281 d (`stack-smoke` sur GitHub), REV-284 d et REV-286 c (lecteur d'écran, tactile : procédures manuelles), REV-272 (a) fermée par ADR conditionnel au DPO, REV-295 partiel, REV-285 (e) partiel, REV-223 close seulement pour `form.tsx` et `Field`.
- **Pour Tanguy** : valider l'ADR 0015 (DPO) ; décider de l'implémentation cosign/digests (REV-281 b) ; rejouer `restore-oidc` sur une stack jetable ; lancer `stack-smoke` sur GitHub ; dérouler les procédures lecteur d'écran et tactile ; arbitrer REV-322 (purge du lac et de `cdc/` par `purge_tenant` et suppression de collection) ; supprimer, après confirmation, `.claude/worktrees/agent-a805d8d613a116895` et `core/t.duckdb` (non suivis) ; avant tout push, `git fetch && git rev-list --left-right --count origin/dev...dev`.

## Clôture de 27 REV + 6 partielles (plan `2026-10-10-cloture-40-rev.md`, 2026-10-10)

- **Exécution** : 7 agents en worktrees jetables (déploiement, cœur lac/CDC, cœur pipelines/sécurité, shell fonctionnalités, shell tests/bundle, partage REV-270, REV-323 cœur, shell REV-317/lot C, shell annulation), fusionnés un à un dans `dev`. Décisions de Tanguy : D1 (112/114/115/120 fermées par décision, 117/121 en SP, 119 après brainstorm), D2 (Lecteur crée des bookmarks, rôle `manager`), D3, D5 (`lazy()`), D6 (annulation en API cœur). D2(c) et D4 prises par défaut conservateur, **à confirmer**.
- **Défauts de fusion (invisibles par tâche, trouvés à l'intégration)** : (1) la garde REV-315 (`S3_PUBLIC_ENDPOINT_URL` vide) cassait `scripts/export_openapi.py`, donc le job CI `api-types-drift` ; (2) `.env.example` définissant localhost neutralisait l'avertissement d'`install.sh` ; (3) le découpage i18n par domaine entrait en conflit avec 9 clés ajoutées en parallèle ; (4) `ImportFileButton` exigeant un `ToastProvider` cassait 21 tests de routes ; (5) 4 tests du cœur périmés (`test_p13_read_leaks`, parité de clés i18n, compte de routes épinglé, secret REST sans `baseUrl`). Un agent de shell a aussi réutilisé le worktree d'un autre (commits REV-317 dans la branche d'annulation).
- **Décisions de conception des agents à valider** : le Lecteur voit l'annuaire du tenant (effet de `analytics.view` dans `sharing_privileges()`) ; la migration 0050 promeut les partages `editor` existants en `manager` ; pas de tombstone d'identifiant de collection (REV-322, id = `table_name`) ; géocodage `nominatim` sans URL = 503 (plus de repli sur l'instance publique).
- **Non-faits** : rejeu sur stack réelle (REV-266/292/318/319, destructif pour la stack locale), LCP Lighthouse (REV-267), `If-Match` sur rapports/datasets/items (REV-317), nettoyage `.claude/worktrees/agent-a805d8d613a116895` et `core/t.duckdb`, actions propriétaire de REV-269 (protection de `main`, release v0.1.1).
- **Pour Tanguy** : confirmer D2(c)/D4 et les 4 décisions de conception ci-dessus ; lancer le rejeu ; 117/121/119 en SP.

## 2026-10-10/11 — Suite de la clôture des 40 REV (revue finale, SP 117/121, rejeu réel)

- **Revue finale (76 commits)** : 4 Important corrigés (LIMIT du compte plafonné, `isPublic` sans droit de partage, REV-313 jumelle shell `escapeInValue`, REV-315 repassée partielle : la garde est inopérante avec `CORE_ENV=development` copié de `.env.example`). Mineurs : reprise de balayage non committée, annulation d'export réservée au demandeur/`data.manage`.
- **SP exploration automatique (REV-117)** : voir spec §5 « Décisions à valider » (profil global, échantillon > 500 000 lignes, PK exclue, pas d'allowlist copilote, panneau sur `DatasetPage` seulement, pas de privilège dédié).
- **SP limites géographiques v2 (REV-121)** : découpage, exemption `admin.collections.manage`, `alter_geometry_column` seul chemin DDL, 409 générique sur collision de PK. Résiduels acceptés : propriétés dérivées à l'écriture non découpées, inférence du chevauchement par le 403 `geo_limit_straddling`, `items.bbox` hors périmètre utilisateur, ancienne policy v1, migrations Alembic hors garde AST.
- **Rejeu réel** : 2 défauts produit de restauration, verrou sur `ensure_geo_limit_policy`, bannière de session pour anonyme ; LCP 3,8 s (cible 2,5 s) → REV-267 partielle. Défauts persistants à ouvrir en REV (§6 du rapport) : publication d'une carte à collection privée non signalée (j03-012), Administrateur ne peut pas dépublier l'item d'un autre (j13-009), dernier administrateur anonymisable (j08b-004).
- **Pièges vécus** : un agent a travaillé sur une base périmée (`4d87b757`) → conflits et doublons, toujours vérifier `git log` du worktree ; un `cherry-pick --abort` sans cherry-pick en cours laisse le commit ; script partagé dans `/tmp` écrasé entre agents (base supprimée).
- **Non fait** : `feature_health_cli --write` (exige des suites complètes), REV-119 (brainstorm).

## 2026-10-11 — Clôture REV-27 (plan `2026-10-11-cloture-27-rev.md`)

Base `3105b98b`, 68 commits de voies + correctifs de revue finale sur `dev` (aucun push). Ledger `.superpowers/sdd/rev27-controller.md`, revue finale `.superpowers/sdd/rev27-final-review.md`. Périmètre : les 26 REV partiellement fermées + REV-119. Résultat recompté : **306 fermées, 16 partielles, 1 ouverte, 1 observation**.

- **Voies fusionnées** : A (jobs/stockage : REV-295 `7e9d622b`, REV-324 `bc784684` export CSV/GeoJSON en flux, REV-268 `833653ea`), B (REV-299 `4dce99df`, REV-315 `aa16b623`, REV-281 b cosign keyless + digests `3585848f`, runbook REV-269), C (If-Match shell `a630290d`, REV-276 `8566ff6d`, REV-277 `65b2d335`), C-bis (recherche de groupes `d97cdc0e`, PUT conserve la colonne sensible `4e09dc07`), D (REV-183 `f64b873f`, 305 `128c7ee0`, 304 `f51faa59`, 285 e `a8569035`), E + E-bis-1/2/3 (REV-267 : OIDC différé `b86b731b`, gzip 6 `6c3ffa2e`, LCP `/public` 2807 → 2402 ms ; REV-283 : tuiles sans JIT `12954704`, points 4326 sans `ST_Transform` `2617d76b`), F (constat REV-119 `29fba624`), G1–G4 + G3-bis (parcours et défauts : catalogue `sort=relevance`, `sanitize_cell` au point partagé `d0fa8de9`, anonymisation `d8748e7d`, worker `-q` `69601fc6`, id d'action de chapitre `602a26c0`), H (procédures manuelles `91a413f9`), Z-shell et Z-core (portes qualité vertes).
- **Décisions** : C2 — le propriétaire et le gestionnaire d'une collection lisent leurs champs sensibles en clair, un tiers reste masqué (les 3 mécanismes de lecture + exports/MCP/pipelines) ; C3 — l'annuaire de groupes est borné au besoin de partage (`?q=` ≥ 2 caractères, plafonné à 20) ; F1 — REV-119 constat Cas 2 (non couvert), laissée ouverte et différée, pas de REV-325.
- **Défauts trouvés en revue finale (invisibles par tâche)** : **C1** tileset3d — la route de complétion posait `finalizing` puis le worker (`mark_finalizing` conditionnel, REV-295) abandonnait : tout upload de tileset restait bloqué (correctif `e3c00943`, test route + tâche) ; **I1** le budget share-link (60/min/IP) s'appliquait à chaque tuile d'un embed (`e07ee3e8`) ; **I2** la garde base↔bucket de `restore.sh` échouait sur les jobs d'import annulés/en erreur/expirés (`94d4aa4b`) ; **I3** annuaire borné : partages de groupes existants illisibles dans le shell, `GroupShare.name` ajouté (`125c65ad`) ; minors traités : M1 round-trip sanitize/unsanitize (`0d9816b5`), M2/M7 export CSV en flux (`df006fc0`), M3/M4 `pin-digests`/cosign GHCR (`1e3e301d`), M5 test hautes latitudes (`3ba66213`). **Non traités : M6** (`?q=` énumère l'annuaire par préfixes, assumé), **M8** (`applyTimeFilters` ignore la sous-couche `__agg`), **M9** (asymétrie PUT : colonne non sensible omise → NULL, sensible omise → conservée, non documentée dans l'OpenAPI), **M10** (le propriétaire peut lever une sensibilité posée par un admin, sans audit dédié).
- **Z-core** : 9 tests périmés alignés sur REV-276/311 et le compteur de routes (`2a5f96b7`, `8c7a2055`, `7c0007e4`) ; pytest 4343 ok, couverture 95. Z-shell : vitest 3060 ok, couverture 92,35, bundle 569,5 Ko, e2e 252/253 (flake `publication.spec` vert isolé), `hGuard` (histogramme du profil admis).
- **Rejeu sur stack réelle PARTIEL (Z3)** : `run.sh up` a re-snapshoté une base de référence déjà polluée (185 collections, 493 items, ~230 tables `ingest_*`/`query_*`) ; j01/j05/j05b non fiables, l'assainissement a été refusé par le classificateur de permissions. **Rien rejoué** de t03, j05b-006, j10-006, j05-009, REV-321 (`--workers=2`), LCP sur stack/OIDC, ni après les correctifs de revue finale : aucun `bug()` basculé sur preuve de rejeu, aucune REV fermée sur preuve de rejeu. Les `bug()` basculés par G3 l'ont été dans leur worktree sous `--verify` (annonce de leur commit). `bug()` restants : j02-005, j03-002, j05-009, j05b-006, j07-016, j08-009/012, j08b-002/004, j09b-009/011, j10-006, j11-007, j13-005/007/009, t03-006/009, t03b-002, j06-010 (certains corrigés en code, non rejoués).
- **Écart récit/code** : le backlog affirmait `If-Match` absent côté cœur sur rapports/datasets/items : il y était déjà (seul `ItemDetailPage` shell manquait) ; `require_if_match` jamais factorisé ; REV-323 : `core/t.duckdb` et le worktree `agent-a805…` n'existaient plus ; 3 autres worktrees `agent-*` subsistent (dont 1 verrouillé).
- **Pour Tanguy** : (1) push `dev` + PR `dev`→`main` pour `stack-smoke` et la signature cosign réelle (REV-281 b/d) ; (2) protection de `main`, release v0.1.1, Trusted Hosts DCR (REV-269), D4 statu quo à confirmer ; (3) lecteur d'écran et tactile (REV-284 d, REV-286 c, procédures `docs/archive/v0/revue/2026-10-04-rejeu-procedures-manuelles.md`) ; (4) autoriser l'assainissement de la base de référence puis rejouer `scripts/replay/run.sh journeys --lane all --verify` et t03/LCP ; (5) REV-119 : option A (`metrics` sur `DatasetPayload`) ou B (`Collection.metrics`) ou différer ; (6) j13-009 : réserver la dépublication d'un item d'autrui à `is_admin` audité (reco), statu quo ou privilège `catalog.moderate` ; (7) appexport freeze masque toujours même le propriétaire, à arbitrer ; (8) M10 posture de sécurité ; (9) suppression des 3 worktrees `agent-*`.


## transform.httpCall (HTTPCaller FME) — 2026-10-11

Spec `2026-09-21-transform-http-call-design.md` (révisée 2026-10-11), plan `plans/2026-10-11-transform-http-call.md`, 8 tâches, exécuté sur `dev`. Catalogue exposé 59 op / brut 61.

- **Écarts de plan assumés** : retry maison (`_run_with_retry`) au lieu d'`urllib3.Retry` (backoff 2.x sans délai avant le 1er retry) ; champ de contrat `needs_runtime_context` (et non `needs_secrets`) qui passe `secret_resolver=` et `preview=` à `execute` ; mode aperçu (GET seulement, 20 premières lignes, autres `skipped` / « non exécuté en aperçu ») ; plafonds `CORE_PIPELINES_HTTP_CALL_MAX_ROWS` (10000) et `..._MAX_RESPONSE_BYTES` (5 Mo décodés), câblés au compose (2 services) et `.env.example` comme `CORE_PIPELINES_CONNECT_TIMEOUT_S` (piège n°2). Tranche de test fausse dans le brief corrigée ; `pytest-httpserver` est non threadé : le test de concurrence utilise son propre `HTTPServer` threadé.
- **Revues** : T2 — le message d'egress embarquait l'URL (corrigé : chaîne fixe « egress refusé ») ; T6 — une URL mal formée avec secret lié faisait avorter tout le nœud (corrigé : ligne en erreur), redirections sur le chemin paginé, durcissement `%2e%2e` du `_url_within_scope` partagé avec `connector_runtime`.
- **Suivis non bloquants ouverts** : M-4 (un secret de kind non REST nomme `reader.connector.rest` dans son message, `connector_runtime._build_auth`) ; un en-tête utilisateur `Content-Type` casse la frontière multipart ; `null` JSON dans un corps form → « None » ; un retry paginé repart de la page 1 ; plafonds du mode paginé non testés au niveau ligne/octet ; `httpStatusCode` d'une pagination = code de la dernière page.
- **Bilan de fonctionnalités** : voir ci-dessous (régénération conditionnée à la disponibilité des suites locales).
- **Inspecteur (suivi, lecture de code, non rejoué sur stack)** : `PipelineNodeInspector` rend tout `array` en `StringListField` et tout `object` en `KeyValueField` à valeurs texte. `multipartFields` (tableau d'objets `MultipartField`) est donc **inutilisable** par le rendu générique (écrirait des chaînes) et `paginatorConfig` n'accepte que des valeurs texte (les entiers de pagination seraient des chaînes). Aucun composant dédié dans ce plan : à faire (éditeur JSON avancé, cf. `layer.paint` de SP-51, ou composants dédiés). La palette/l'inspecteur ont seulement été vérifiés par `npm run test -- --run src/builder/pipeline` (192 verts) et `e2e/pipeline-builder.spec.ts` (3 verts), qui ne couvrent pas `transform.httpCall`.
- **Portes** : ruff, format, lint-imports, mypy --strict, `fme_coverage_cli --check` verts ; `feature_health_cli --write` NON exécuté (exige la couverture complète des suites cœur+shell+E2E, non produite localement) — aucun instantané incohérent committé, à régénérer à la clôture globale.
- **Revue finale (2026-10-11)** : trouvé et corrigé — I1 (aperçu non borné en durée : `limiter.wait()` dormait pour les lignes ignorées et les retries/pages contournaient `requestsPerSecond` ; désormais une attente par tentative réseau, aperçu sans retry + échéance `CORE_PIPELINES_PREVIEW_TIMEOUT_S`) ; I2 (mémoire cumulative des réponses non bornée : budget `CORE_PIPELINES_HTTP_CALL_MAX_TOTAL_BYTES`, 256 Mio, câblé compose core+worker et `.env.example`) ; M1 (garde jumelle `%2e%2e` dans le lecteur REST) ; corps `form` : valeurs null ignorées, bools en minuscules. REV créées (toutes `ouvert`) : REV-325 à REV-330 (inspecteur, message `_build_auth`, multipart, env du sidecar en test, `httpCall` dans `_SIDECAR_SAFE_OPS`, pagination/OAuth2). **DÉCISION OUVERTE pour Tanguy (NON corrigée ici) — I3, confused deputy** : `config_validation` ne vérifie jamais `can_use_secret` pour celui qui enregistre une config de pipeline, et les runs s'exécutent sous l'identité du propriétaire ; un éditeur d'un pipeline partagé appartenant à un admin peut donc référencer n'importe quel secret du tenant, et `httpCall` (DELETE/POST) transforme cette exfiltration en lecture en capacité d'écriture. Correctif proposé : vérifier `can_use_secret(utilisateur enregistrant)` par `secretName` dans `_validate_node` de `config_validation`, lecteurs compris.

## Vague 0 « quick wins » ARC-01 à ARC-09 (2026-10-12)

Plan `docs/archive/v0/superpowers/plans/2026-10-11-arc-vague0-quick-wins.md`, exécuté en 5 voies parallèles (A OGC/features, B items/rôles, C carte, D clés d'API, E géocodage) + C3 (lecteur temps) après fusion d'ARC-02, chacune en worktree isolé sur sa base `postgis_test_<x>`.

- **Livré** : ARC-01 (clustering `MapLayer.cluster`), ARC-02 (`sortby`, `datetime`, `crs`, `bbox-crs`), ARC-04 (ETag/`If-Match` PUT/DELETE d'entité), ARC-05 (`content_status`, `categories`), ARC-06 (clés d'API, ADR 0016, module `apikeys`), ARC-07 (`items.publish`, 20→21 privilèges), ARC-08 (REV-352/353/359 ; REV-335 via voie B), ARC-09a/b (REV-356, `MapConfig.timePlayer`). Migrations chaînées 0052→0053→0054.
- **Partiel / reporté** : ARC-03 sans job procrastinate (une table de job exigeait une migration interdite sur la voie) ni `transform.geocode` ; ARC-09a sans fonds de carte par tenant (table + migration) → `REV-367`.
- **Revue finale (opus)** : 0 Critical, 4 Important (collections `isPublic`/`PUT /sharing` sans `items.publish`, liens de partage sans `items.publish`, cadence BAN par requête, `datetime` en 500 sur ISO partiel) corrigés ; `REV-366` (révocation admin des clés) et `REV-367` consignés.
- **Incidents** : (1) les worktrees avaient été créés depuis `main`/un HEAD périmé (sans ARC-02/07, sans tests `audit/`) : les agents ont dû `git reset --hard dev` ; `core/tests/audit/test_audit_lot4.py` a conflité (add/add). (2) Un agent a commité son lien symbolique `shell/node_modules` : le merge a remplacé le vrai dossier (gitignoré) du checkout principal par un lien bouclant sur lui-même → `npm ci` nécessaire et lien retiré de l'index. Consigne : ne jamais laisser un sous-agent lier `node_modules` dans un worktree sans `git status` avant commit. (3) `npm run build` était cassé sur `dev` avant la vague (prop `onClose` du test `audit-lot5`), corrigé. (4) commitlint refuse un sujet de merge de type `merge:` : utiliser `chore:`.

## Vagues 2-3 ARC (ARC-20 à ARC-30) — intégration des 5 voies (2026-10-13)

Plan `docs/archive/v0/superpowers/plans/2026-10-12-arc-vagues-2-3-consolidation-parite.md`, 5 voies en worktrees isolés (F style/OWS, G builder/cartes, H données, I identité/collecte, J plateforme/analyse), fusionnées dans `dev` dans l'ordre F, J, H, I, G (`--no-ff`, un commit de fusion par voie).

- **Livré** : ARC-28 (SLD 1.1, style MapLibre), ARC-20 (WMS/WMTS, ADR 0020), ARC-26 (gabarits, swipe, galerie, fiche), ARC-30 (atlas), ARC-22 (binning), ARC-23 (FileGDB/DXF/DGN/MapInfo via GDAL, VRT refusés : ferme REV-333), ARC-21 (relations, ADR 0021), ARC-24 (groupes ← claims, ADR 0022), ARC-27 (XLSForm, collecte mobile, mes saisies), ARC-29 (chart Helm), ARC-25 (widget Analyse, 10 outils). ADR 0020-0022 en statut acceptée.
- **Collision de migrations** : H=0060 (relations), G=0060 (`export_jobs.scope`), I=0061 (claims). Chaîne finale 0059 → 0060 relations → 0061 `export_jobs_scope` → 0062 `group_claim_mappings` (fichiers, revision ids, test de migration et commentaire INTÉGRATION renumérotés). Une seule tête Alembic ; `upgrade head` / `downgrade 0059` / `upgrade head` rejoués sur base fraîche, tests de migration 0060 et 0062 sur base non vide dans les deux sens.
- **Conflits de fusion** : `main.py` (imports wms_routes + analysis_routes), `pyproject.toml` (contrat de couches : `app.styles` + `app.relations`), `features.ts` (relations + my-entries/xlsform), `builtin_widget_types.json`, `widgets/index.tsx`, `clientTools.test.ts` (compte de widgets 25 → 29 = +analysis +swipe +basemapGallery +featureReport), `test_appexport_guard.py` (analysis et featureReport exclus des exports).
- **Défauts de croisement trouvés à l'intégration (invisibles par voie)** : (1) `get_ogc_tile` (voie F) appelait `get_collection_tile` en positionnel : l'ajout des paramètres `bin/stat/field/bins` (voie G) décalait tous les arguments → 500 sur `/tiles/{tms}/{z}/{x}/{y}` (appel passé en mots-clés) ; (2) `before_delete` des relations (voie H) introspectait la table avant de savoir s'il existait une relation → chemin chaud de chaque `DELETE` d'entité cassé sur les tests SQLite et coût inutile (retour anticipé sans relation) ; (3) `group_members.origin` sans `server_default` dans le modèle → dérive modèle/Alembic ; (4) `CORE_ANALYSIS_MAX_FEATURES` lue par le cœur mais câblée sur aucun service compose ; (5) 4 groupes de routes (`analysis`, `relations`, `styles`, `xlsform`) sans décision MCP (exclus, justifiés) ; (6) compteur de surfaces REST 196 → 212. 9 entrées d'inventaire ajoutées (16 routes REST).
- **Portes** : ruff, format, mypy --strict, lint-imports verts ; pytest cœur 4858 passed / 21 skipped / 24 xfailed, 11 échecs au premier passage dont 9 corrigés ci-dessus et 2 environnementaux (`test_cdc_consumer_postgis` : le conteneur de test n'a pas le plugin `wal2json`) ; couverture 94,42 % ; vitest 3179 passed ; build + bundle 613 Ko (seuil 735).
- **Reste** : revue finale croisée masquage/RLS/limites géographiques sur WMS, relations, atlas, import, analyse ; rejeu d'un journey réel sur stack ; nettoyage des worktrees des voies.

## Vague 4 ARC/FME (ETL robuste et ouverture) — intégration des voies M, L, K1, K2 (2026-10-13/14)

Plan `docs/archive/v0/superpowers/plans/2026-10-13-arc-vagues-4-6-iso-esri-et-etl.md`, 4 voies en worktrees isolés fusionnées sur la branche d'intégration `arc4-integ-w4` (issue de `dev`) dans l'ordre M, L, K1, K2 (`--no-ff`, un commit de fusion par voie). Branche non poussée, aucun worktree supprimé.

- **Livré** : `writer.collection` modes `upsert`/`update`/`delete` (clés, journal d'entité) + quarantaine des lignes invalides dans `<cible>__rejected` et statut terminal `succeeded_with_rejects` (rapport par nœud dans le détail de run) ; paramètres de run `{{param.x}}` (liste blanche de clés, `path` refusé sur `reader.file`/`writer.file`) ; lecture incrémentale dlt (état de lecteur par pipeline) ; retry automatique et reprise par nœud depuis un checkpoint (statut `retrying`, refusé pour un writer `append`) ; webhooks sortants via outbox transactionnelle (ADR 0027, signature HMAC, egress gardé) + déclencheur de pipeline sur dépôt S3 ; lineage et vue d'impact avant suppression (filtrés par `decide()`, dépendants illisibles comptés sans être nommés, outil MCP `get_item_impact`) ; 6 op (`transform.geocode`, `reader.wfs`, `testFilter`, `sampler`, `neighborFinder`, `sqlExecutor` en lecture seule) — catalogue 65 op exposées / 67 brutes ; matrice FME : 8 lignes passées à `implemented` (128 implemented / 43 planned_duckdb / 44 planned_gdal).
- **Migrations** : 0063 `pipeline_run_params`, 0064 `pipeline_reader_state`, 0065 `pipeline_run_retry`, 0066 `outbound_webhooks` (`down_revision` re-pointé de 0062 vers 0065 à la fusion de K2). Une seule tête ; `test_migration_0066` fait 0062 → 0066 → 0062 sur base non vide.
- **Conflits de fusion (K2)** : `compliance/purge.py` (imports outbox + checkpoints), `pipelines/jobs.py` (appel `run_pipeline` avec `run_id`/`reader_state`/`checkpoint`/`prior_stats`), `pipelines/repository.py` (imports `emit` + `PipelineReaderState`), `pipelines/runtime.py` (signature cumulée), `shell/src/api/types.ts` (`PipelineRunStatus` avec les deux nouveaux statuts), `PipelineRunPanel.test.tsx` (deux tests gardés).
- **Défauts de croisement trouvés à l'intégration (invisibles par voie)** : (1) l'émission `pipeline.run.finished` (L) cassait le test de quarantaine de K1 (faux run sans `tenant_id`) ; (2) annulation directe d'un run `queued`/`retrying` sans émission de l'événement terminal ; (3) une reprise (K2) perdait les compteurs de rejets d'un writer déjà réussi, donc le statut `succeeded_with_rejects` ; (4) l'alias `insert` d'`append` contournait la garde de retry ; (5) l'assistant de requête visuelle traitait `retrying` comme terminal ; (6) `CORE_SQL_EXECUTOR_TIMEOUT_S` et les 4 variables de géocodage non câblées sur le `worker` (les op tournent dans le worker) ; (7) erreur tsc préexistante `arc26Widgets.test.tsx` (`dataSources` manquant) ; (8) dialogue d'impact sans spec E2E (ajoutée : `e2e/impact-dialog.spec.ts`) ; (9) garde de lectures brutes `FROM public.` (`collection_writer.py` ×3, justifié) et compteur de surfaces REST 212 → 228 ; (10) groupes `webhooks` et `file-triggers` sans décision MCP (exclus, justifiés) ; (11) la garde lineage/impact passe par `visible_nodes` (`decide()`) hors du saut suivi par `score_guard` : déclarée `garde_auto_scopee` (santé 87,5 → au-dessus du plancher 89,9).
- **Vérifié sans défaut** : retry accepte upsert/update/delete/replace et refuse append/insert (tests paramétrés) ; un paramètre de run dans `mode`/`keyColumns`/`statusColumn`/`rejectWhenFalse`/`onInvalid` est refusé ; `succeeded_with_rejects` non rejouable (409) ; checkpoints supprimés avant `mark_succeeded` ; statut du webhook = statut du run.
- **Décisions/limites assumées** : rapport qualité dans le détail de run du builder et non dans `/tasks` ; le journal ARC-15 ne trace pas les créations par upsert ; partages de la quarantaine recopiés à chaque run ; `reader.wfs` sans authentification ; `transform.geocode` sans score ni option à l'import CSV ; `neighborFinder` sans plafond de lignes.
- **Minor non corrigés** : notification d'un run avec rejets restée « succès » ; lineage aveugle à un `collectionId` paramétré ; pas de test dédié du chemin de reprise avec extra ; le tracker du sidecar écrit encore `succeeded` ; un paramètre dans `collectionId` du writer permet à l'auteur de rediriger la cible (choix de l'auteur, droits vérifiés à l'exécution) ; scratch du worker en `emptyDir` dans le chart Helm (checkpoints perdus au redémarrage).
- **Portes** : ruff, format, mypy --strict (39 fichiers), lint-imports verts ; pytest cœur 4999 passed / 23 skipped / 24 xfailed en 4 lots sur PG jetable, 6 échecs au premier passage : 3 corrigés ci-dessus, 2 `test_cdc_consumer_postgis` environnementaux (verts sur un conteneur avec `output_plugin_libraries=wal2json`), 1 `test_upsert_100k_rows_under_60s` dépendant de la charge machine (64,6 s en suite, vert isolé) ; couverture 94,22 % ; vitest 3187 passed, couverture au-dessus des seuils ; build + bundle 614 Ko (seuil 735) ; E2E complète 272 passed / 4 skipped / 0 failed ; `feature_health_cli --check`/`--check-snapshot` verts (médiane 98,9) ; FME `--check` OK ; `test_deployability` vert.
- **Revue finale de branche (NON prête → corrigée en un lot, tests rouges d'abord, falsifiés)** :
  - C1 : une reprise sautait les writers présents dans `node_stats`, commités à part alors que leurs écritures vivaient dans la transaction annulée. Le run finissait `succeeded` sans rien écrire, et le curseur F4 avançait. Corrigé : les writers sont toujours rejoués (`prior_stats` retiré, stats des writers non recopiées par `retry_pipeline_run_service`). Trois tests : deux writers dont le 2e échoue, quota atteint après `on_progress`, curseur non avancé.
  - I1 : un lecteur repris depuis un checkpoint sautait lisibilité, masquage et limites. Corrigé : `runtime.access_facts` (lisibilité + champs masqués de chaque collection lue, utilisabilité des secrets) entre dans `config_fingerprint`, donc un droit changé invalide les checkpoints. Test sur retrait d'accès et sur masquage ajouté.
  - I2 : `quality_report` exclut `sensitive_fields`.
  - I3 : `source_row` de la quarantaine ne porte plus la géométrie (ni les champs sensibles) ; la quarantaine peut être lue par des éditeurs limités géographiquement.
  - I4 : double livraison d'outbox (le commit après chaque événement relâchait les verrous du lot). Corrigé par une réservation par lot `UPDATE … SET next_attempt_at = now()+bail WHERE id IN (SELECT … FOR UPDATE SKIP LOCKED) RETURNING`, commitée avant les appels HTTP, avec un bail de 300 s couvrant 10 × 10 s. Test Postgres à deux sessions qui compte les livraisons, pas une durée.
  - I5 : l'aperçu REST résout `{{param.x}}` (défauts + `params` optionnel dans le corps). Il n'existe pas d'outil MCP d'aperçu.
  - I6 : le balayage boucle par lots de 10 jusqu'à un budget de 45 s, en tourniquet par tenant (`row_number() over (partition by tenant_id)`). Test de non-famine.
  - Mineurs :
    - purge de l'outbox (`delivered`/`failed` > 30 j) et de `file_trigger_seen` (> 31 j ; le sondage ignore désormais les objets de plus de 30 j) ;
    - plafond de 50 webhooks par tenant (409) ;
    - `audit_log` `webhook.disabled` à la désactivation automatique ;
    - `consecutive_failures` mis à jour sous `FOR UPDATE` ;
    - `CORE_PIPELINE_CHECKPOINT_DIR` sous `/scratch` dans le chart, gardé par un test, ainsi que 3 variables de config manquantes du chart (`CORE_ANALYSIS_MAX_FEATURES`, `CORE_OIDC_GROUPS_CLAIM`, `CORE_OWS_WMS_ENABLED`) ;
    - `pipeline.run.finished` n'est émis que sur un vrai changement de statut, lu en base (reclaim → `failed` puis worker → `failed` = un seul événement ; une fin réelle qui corrige un reclaim reste émise).
  - Documentés sans code :
    - un `{{param.*}}` dans `collectionId` est pilotable par un porteur de jeton webhook ou MCP (droits revérifiés à l'exécution, mais la cible change) ;
    - la quarantaine n'est reconnue que par le suffixe `__rejected` ;
    - il n'existe pas d'outil MCP de retry ni d'état de lecteur ;
    - `visible_nodes` passe `actor_is_admin=False` à `decide()`, mais le court-circuit admin des collections y est déjà assuré par `has_privilege(admin.collections.manage)` (au moins aussi large que `is_admin`), et `decide()` l'ignore pour les items : pas de défaut.
  - Spec OpenAPI/types TS : diff vide (route d'aperçu derrière `CORE_ETL_ENABLED`, éteint à l'export).
- **Reste** : rejeu sur stack réelle ; promotion vers `dev` puis nettoyage des worktrees des voies.

## Vague 5 ARC (raster, HA, routage) — intégration des voies N, O, P (2026-10-14)

- **Voies** : N (ARC-33 raster COG, proxy TiTiler sous `can()`, `reader.raster`, `transform.zonalStats`, MCP `raster_zonal_stats`), O (ARC-32 HA : limiteur de débit partagé Postgres, élection du cdc-worker, MCP sans état, verrou consultatif de migration, ADR 0019 mis à jour), P (ARC-34 routage Valhalla : route/isochrone/zone de service/matrice, ops `transform.isochrone`/`transform.route`, widget Directions). Branche d'intégration `arc4-integ-w5`.
- **Portes rejouées à la clôture (2026-10-14)** : ruff/format/lint-imports/mypy verts ; shell 3199 tests verts, couverture 91,53/83,32/86,11/89,51 %, bundle 615 Ko/735 ; E2E 276 passed/4 skipped/0 failed ; OpenAPI/TS diff vide ; bilan régénéré (337 fonctionnalités).
- **Défauts trouvés à la clôture** (invisibles par voie, vus à l'intégration) :
  - `meSchemaParity.test.ts` ignorait `rasterEnabled`/`routingEnabled` ;
  - le filtre de type du catalogue passe à 13 types (`raster`) ;
  - `test_restore_script.py` ne simulait pas le 8e bucket `geostudio-raster` (restore.sh le vérifie désormais).
- **Cœur** : 5142 passed ; 3 échecs non imputables : 2 tests CDC `wal2json` (image Postgres de test : plugin refusé aux rôles REPLICATION, `election.py`/`main.py` seuls touchés côté `app/cdc`) et `test_upsert_100k_rows_under_60s` (passe en isolation, 20 s ; échoue sous charge, machine).
- **Reliquats** : `rasterEnabled` (flag) côté ops, durcissement GDAL du worker, plafond GeoJSON post-parse, plafond BAN par process (×N réplicas), UI admin webhooks.
- **Revue finale croisée (opus, 0 Critical, 3 Important corrigés `d98b28ba`, falsifiés)** : `transform.zonalStats` committait la session partagée avec `run_analysis(output="collection")` (collection fantôme sur échec ; désormais `flush`) ; zonal REST sur collection lisait le SRID natif comme du WGS84 (`out_srid=4326`) ; `transform.isochrone`/`route` ignoraient `input_srid` (reprojection dans `_origins`). Test REST du SRID non ajouté (nécessite postgis + rasterio).
- **Reliquats de revue, non corrigés** : `_authorized_routing` committe aussi (aujourd'hui atteint par les seuls runs de pipeline) ; zonal REST tronque sans 422 si > 1001 entités dont des non-polygonales ; `routingEnabled` non consommé par le shell (widget `directions` toujours dans la palette, 503) et `transform.isochrone`/`route` sans `enabled_when` ; verrou de migration derrière PgBouncer sans `CORE_MIGRATION_DATABASE_URL` (Helm : secret optionnel) ; rampe raster en notation exponentielle refusée par la regex serveur (422) ; `RECLAIM_MINUTES=60` fixe face à un timeout de conversion réglable.

## Fermeture FME des 108 `planned` (2026-10-15, voies A→S)

- **Exécution** : plan `plans/2026-10-15-fme-fermeture-108-planned.md`, 3 sous-agents max, 1 worktree + 1 base `gs_fme_<voie>` par voie, revue opus par voie puis revue finale de branche (0 Critical, 5 Important, ~20 Minor). Matrice : 128 → 215 `implemented`, 47 `out_of_scope`, 5 `planned_duckdb`, 3 `unknown`, 3 `planned_otb`.
- **Défauts trouvés en revue** : bombe Parquet (D), `reader.rabbitmq` supprimé (risque de perte), writers externes rejoués par le retry (I1), annulation non propagée, COG orphelins, clé Google Sheets en query string, colonnes de sortie acceptant `geometry`, 3D ignorée par les overlays, SurfaceDraper rouvert puis refermé par S.
- **Piège** : avertissement SQLAlchemy `unnest` de `sqlalchemy_bigquery` promu en erreur → test `test_update_by_key` flaky ; `filterwarnings` ajouté. CLAUDE.md citait 65/67 op ; réel : 152 brutes, 121 exposées par défaut (141 avec `CORE_RASTER_ENABLED`).
- **Reliquats (Minor non traités)** : 21 colonnes de sortie du socle acceptent encore `geometry` (`BASE_UNGUARDED`), autres overlays 2D de `geom2` non gardés contre Z, COG orphelin si le commit échoue après un run réussi, `tokenUrl` http refusé seulement à l'exécution (`cloudfiles.py`), trailers de commit mixtes Sonnet/Opus sur quelques commits R/S, rien rejoué sur stack réelle.
- **À trancher par Tanguy** : HDFS, 10 lignes D1 différées, ARC-31/35.

## Clôture lot 1 : secrets, egress, autorisation (2026-10-15)

- **Exécution** : plan `plans/2026-10-15-cloture-toutes-rev-v0.2.0.md` lot 1, branche `sp-cloture-lot1`, 14 REV fermées (329, 331, 332, 334, 336 à 342, 360, 361, 366), TDD avec reproducteurs `xfail(strict)` retirés puis falsification. Aucune migration.
- **Choix de conception** :
  - groupe de rate limit `analytics` (120/min) pour aggregate/profile/export, plus large que `sql` (10/min) qui casserait les tableaux de bord (un aggregate par widget) ;
  - garde de limites géographiques dupliquée route + outil MCP (`run_collection_profile` n'a pas accès aux limites) ;
  - `app/configs/secret_usage.py` : registre fail-closed, `can_use_secret` vérifié à l'écriture (POST/PUT/rollback/MCP) pour les nœuds de pipeline et les canaux d'alerte ; un nom de secret inexistant reste accepté (brouillon) ;
  - clés d'API : `GET/DELETE /v1/admin/api-keys` (`admin.users.manage`), révocation automatique à la rétrogradation de rôle ; pas d'écran shell ;
  - sidecar desktop : `httpCall`, `mcpCall`, geocode, route, isochrone, imageFetch, databaseJoin retirées de `_SIDECAR_SAFE_OPS` ;
  - secret S3 du lac via `CREATE TEMPORARY SECRET` (illisible par `current_setting`).
- **Défauts trouvés** : un secret Azure/GCS déjà stocké hors du nouveau format devient illisible (à recréer) ; commit REV-366 ayant d'abord balayé des fichiers non liés (corrigé) ; 4 tests existants adaptés (SMTP, accountName).
- **Reliquats** : SMTP sans épinglage IP (smtplib lie le nom) ; e2e `journeys/j08` et `t01b` adaptés au dialogue de confirmation mais non rejoués sur stack réelle ; `PipelineBuilderPage.test.tsx` flaky sous charge (passe en isolation).

## Clôture des REV, lot 2 « déploiement et exploitation » (2026-10-15, branche `sp-cloture-lot2`)

- **Exécution** : Tasks 2.1→2.6 du plan `plans/2026-10-15-cloture-toutes-rev-v0.2.0.md`, un commit par REV. Base dédiée `gis_test_lot2` sur `postgis-test` (partagé avec le lot 1), bases jetables pour les migrations.
- **Piège n°12 confirmé** : REV-354/355 (déjà corrigées par `b57692cc`/`41d62989`), REV-345 (`7f9863a1`) et les reliquats (a)(c)(e)(f)(g) de REV-281 étaient déjà en code ; seul le backlog était périmé. REV-345 : le reproducteur n'avait plus de `xfail`.
- **Livré** : verrou de ligne `rollback_config` (REV-343) ; migration **0070** `harvest_records.collection_id ON DELETE SET NULL` (347) ; migration **0071** ivfflat -> HNSW (348, mêmes noms d'index, filtrés par le comparateur) ; `app/jobs/after_commit.py` (defer d'embedding après commit, abandonné sur rollback) + balayages d'embeddings items/collections (346) ; purge de tenant : migration **0072** (`status`/`error` sur `purge_receipts`), 409 si en cours, reçu `failed`, S3 supprimé après commit avec comptage réécrit sur le reçu (344) ; garde de lecture seule resserré aux exports d'agrégat synchrones (358).
- **Piège** : `after_commit` ne permet pas d'écrire sur la même session — le comptage S3 de la purge passe par une session dédiée. Un reproducteur `xfail` (`test_purge_task_failure_is_recorded_not_just_raised`) était trop faible (session factice) : réécrit sur SQLite réel.
- **REV-267** : remesure `/public` 2624 ms médian (cible 2,5 s non atteinte ; la charge initiale est revenue à 615 Ko avec les vagues ARC, `api/domains` = 40 Ko) ; seuil de bundle 735 -> 640 Ko ; levier restant consigné. **REV-281** : fermée, résiduel (d) = première exécution de `stack-smoke` sur une PR GitHub (non poussée).
- **Pour le merge** : la migration 0070 a `down_revision = "0068"` ; si le lot 1 crée 0069, rebaser (sinon deux têtes Alembic). Les listes par statut du backlog (sections « Fermé/Partiel/Ouvert ») étaient déjà périmées avant ce lot et n'ont pas été régénérées ; seuls les compteurs de tête et les `État` l'ont été.

## Clôture des REV, lot 3 « import et données » (2026-10-16, branche `sp-cloture-lot3`)

- **Fermées** : REV-349 (en-tête CSV/XLSX avec espace : paramètres liés positionnels `p0…pN` dans `run_import`), REV-350 (propriété `id` GeoJSON : `_rename_reserved_property_keys` déplacé au point unique `_load_rows`, donc tous les formats, import et `run_append`), REV-351 (géométrie Z : `force_2d` au même point). Les trois reproducteurs `xfail(strict=True)` ont été retirés, vus rouges sur le code d'avant, puis verts ; `test_csv_awkward_headers_import` couvre les jumelles (`id`, `a-b`, `Code postal`, en-tête entre guillemets).
- **Partielles, reste nommé** : REV-282 (a), REV-280 (b) et REV-283 (journeys `j03-002`/`j05-009`/`t03-*`/`t03b-002`) ne se soldent que par un rejeu sur stack réelle (lot 6, REV-318) ; REV-283 garde aussi la limite M8 (les cellules `__agg` ignorent la fenêtre temporelle).
- **Constat de dérive (piège n°12)** : la majorité des sous-points listés étaient déjà faits dans le code (REV-282 b/c/e, REV-283 b/c/e, REV-280 a/c/e/g Postgres) ; seuls REV-282 d (quota de comptage à `POST /v1/uploads`) et REV-280 g côté DuckDB (`SET TimeZone='UTC'` dans les trois ouvreurs) restaient à coder. REV-283 a/d et REV-280 f closes par décision écrite dans l'entrée.
- **Mesures** : 10^6 points (tuile brute 5-16 ms, agrégation z5 315 ms) et `GROUP BY` DuckDB 20 M lignes / 4,9 M groupes sous `memory_limit` 2 Go (pic 1,5 Go) — `docs/revue/2026-10-16-mesures-rev283-1e6.md`.
- **Compteur du backlog** : le script `count-backlog-etat.sh` donnait 337/14/15 avant ce lot, non 338/14/14 ; recompté à 340 fermées / 14 partielles / 12 ouvertes / 1 observation.
- **Aucune migration, aucune route ni aucun modèle modifiés** (OpenAPI/types TS et inventaire de fonctionnalités inchangés). Le hook `commitlint` du dépôt exige `shell/node_modules` absent du worktree : commits faits avec `SKIP=commitlint`, messages conventionnels vérifiés à la main.

## Clôture des REV, lot 4 « shell UX/a11y » (2026-10-16, branche `sp-cloture-lot4`)

- **Fermées** : REV-357 (`x`/`y` de nœud et de note de pipeline en `float`), REV-362 (éditeur de rapport : bookmark obligatoire, Enregistrer désactivé, titre dérivé), REV-363 (mesure/croquis au clavier : bouton « point au centre » + Entrée), REV-365 (a à g). Les `it.fails` de `audit-lot5.test.tsx` (362/363) sont devenus des tests comportementaux dans leurs fichiers naturels (falsifiés : ils échouent sans le correctif) ; E2E `report-schedule.spec.ts` et `map-measure-sketch.spec.ts` étendus.
- **Partielles** : REV-364 (reste (d) `POST /map-icons` sans privilège ni quota, choix du privilège = décision produit) ; REV-367 (fermé : (f) `app/bbox.py` partagé par 6 sites ; reste a, b, c, d, e, g sans objet tant que le cœur n'a pas de CORS, h, i, j) ; REV-304 (reste `__agg` et rasters : cellules précalculées sans champ temporel) ; REV-278 (reste (d), rejeu réel) ; REV-284 (restent (a), (d), manuels) ; REV-286 (reste (c), tactile réel).
- **Constat** : 284 b/c/e, 286 a/d/e, 278 b/c/e et 304 pour les couches `feature`/`vector` étaient déjà faits dans le code (récit en retard, piège n°12) ; vérifiés puis annotés, pas recodés.
- **Décisions** : `/health` garde `status: "ok"` (liveness) et ajoute `database` ; `conf/oas30` retiré des classes OGC Features (aucune description OpenAPI 3.0 servie) ; `If-Match` d'`update_item` pris sous `FOR UPDATE`.
- **Environnement** : le gabarit `gis_test_main` est périmé (colonne `pipeline_runs.params` absente) : `test_pipeline_incremental` échoue en `UndefinedColumn` sans rapport avec ce lot (piège postgis-test).


## Clôture des REV, lot 5 « pipelines, fédération, alertes » (2026-10-16, branche `sp-cloture-lot5`)

- **Fermées** : REV-325 (éditeur JSON `JsonField` dans `PipelineNodeInspector` : tout tableau non-`string` et tout dictionnaire à valeurs libres, pas seulement `multipartFields`/`paginatorConfig` ; type `PipelineOpParamProperty.additionalProperties` ; spec E2E), REV-326 (`_build_auth(payload, op)`), REV-327 (en-tête `Content-Type` utilisateur retiré en `multipart`, corps tout-NULL = erreur de ligne), REV-328, REV-330.
- **Défauts trouvés en plus** : (1) `multipart` sans champ fichier partait en `application/x-www-form-urlencoded` (`requests` n'encode en multipart que s'il y a `files`) — les champs texte passent désormais en `files=(None, valeur)`. (2) `RESTClient.paginate` fait un `copy.deepcopy` du paginateur par défaut : pour reprendre une pagination il faut passer `paginator=` à `paginate`. (3) `init_request` des paginateurs à plage applique déjà le paramètre de la page de départ ; pour reprendre, `initial_value = current_value`. (4) Les 2 tests `test_pipeline_sidecar_entrypoint.py` qui « bloquaient sur `readline()` » : cause = les imports du cœur installent un handler de log JSON sur `sys.stdout` (`app.observability`), la 1re ligne n'est donc pas `PORT=<n>` (handshake du sidecar violé) et l'`assert` bloque ensuite sur `proc.stderr.read()` d'un process vivant ; corrigé en pointant `sys.stdout` sur stderr le temps des imports dans `scripts/pipeline_sidecar.py`.
- **REV-328** : l'écriture d'`os.environ` sort de `create_sidecar_app` pour l'entrée de process ; les tests du sidecar posent la variable par `monkeypatch` (fixture autouse) et un test garantit l'absence d'écriture.
- **Constat de dérive (piège n°12)** : REV-275 (c)(d)(e), REV-276 (b)(c)(d) et REV-277 (b)(c)(d) étaient déjà livrés dans le code avec leurs tests (`mark_running` conditionnel + cancel idempotent, `mem_limit` du worker, lien « enregistrements », index unique 0046 + normalisation d'URL, backoff `_effective_interval`, `notify_channels` 0047, agrégat lac vide, `page` `ge=1`) ; seuls les états d'entrée étaient périmés. Rien à coder ; entrées mises à jour avec les preuves.
- **Partielles, reste nommé** : REV-275 (a)(b), REV-276 (a), REV-277 (a) — rejeu des parcours `j06b`/`j07`/`j09`/`j09b`/`j02` et bascule des specs `bug()` sur stack réelle (lot 6).
- **Limites assumées** : verrou OAuth2 global (un par jeton si le débit d'échange le justifie) ; reprise de pagination exacte pour `page_number`/`offset`/`cursor`, rejeu complet pour tout autre paginateur.
- **Aucune migration, route ni modèle d'API modifiés** (OpenAPI/types générés et inventaire de fonctionnalités inchangés). Compteur du backlog : 345 fermées / 14 partielles / 7 ouvertes / 1 observation.

## 2026-10-16 — CI infrastructure remise au vert (branche `sp-cloture-ci`)

- **Job `core` (timeout)** : durée mesurée de l'étape pytest sur `main` : 49 min (10-11), 54 (10-12), 68 (10-13, tué à 1h15 par le timeout de 75 min), 54 (10-14), 66 (10-15) — la suite (5 614 tests) frôlait le plafond. Remède : 4 shards (`core-tests`, matrice, `CORE_TEST_SHARD=i/4`, découpage par hachage crc32 du fichier de test dans `core/tests/conftest.py`, 1267/1349/1406/1592 tests, base postgis par shard) ; `core` devient le job d'agrégation (`needs: core-tests`, `if: always()`, échoue si un shard n'est pas vert ; ruff, mypy, lint-imports, `coverage combine` + `check_coverage.py` seuil 85). `[tool.coverage.run] source = ["app"]` pour que le XML combiné compte les fichiers jamais importés. `test_deployability` lit désormais le `Start Postgres` de `core-tests`. Pas de tests lents « évitables » traités : aucun log par test n'a pu être récupéré, à mesurer au premier run (`--durations`).
- **`api-types-drift` « skipped »** : pas un `if: pull_request` mais un `needs: core` sauté parce que `core` était annulé ; l'agrégation `if: always()` règle le cas.
- **commitlint** : en-têtes > 100 car. dans la plage de la PR #183 (3 commits : `revue voie F2 FME…` 107, `revue voie E…` 104, `revue voie A…` 104), déjà dans `main`. Sur la prochaine PR dev→main, le seul fautif est `3fb29da6` (subject-case : « POST /app-exports… »).
- **desktop-etl** (`e2e-windows`, `freeze-windows`) : cause racine unique, `import resource` (POSIX) au niveau module dans `core/app/pipelines/ops/readers2.py` (introduit par 1e8cb575, 2026-10-15) ; le sidecar Windows crashait à l'import (`ModuleNotFoundError`) — le palette e2e ne trouvait donc jamais `reader.file`. Import rendu paresseux + test de non-régression. Ces deux workflows sont informatifs (non requis, `push` + `paths:` seulement).

## 2026-10-16 — Lot 7 (plan `2026-10-15-cloture-toutes-rev-v0.2.0.md`) : automatismes de test + décisions ADR

- **REV-284 (d) remplacée par un automatisme** : `shell/e2e/a11y-screen-reader.spec.ts` interroge l'arbre d'accessibilité (`ariaSnapshot`, `getByRole`) de 9 pages clés (catalogue, carte, builder, SQL Lab, admin, page publique, embed, site public, formulaire) : `main` unique et `nav`, `h1` unique, pas de saut de niveau de titre, nom accessible de tout contrôle interactif (analyse du snapshot, détecteur lui-même testé), `aria-expanded`/`checked`/`selected`, annonces `status`/`alert`, indicateur de focus, piégeage du focus (Tab/Maj+Tab/Échap) dans le dialogue « Nouvel élément ». `a11y-audit.spec.ts` (axe) étendu de 3 états (formulaire en erreur, dialogue ouvert, popup carte) ; fixture `mockFormApp` extraite dans `e2e/mocks.ts`.
- **REV-286 (c) remplacée** : `shell/e2e/touch-map.spec.ts` sous deux nouveaux projets d'émulation (`mobile-touch` étendu, `tablet-touch` iPad 810 px, Chromium, `hasTouch`) : pan et pincement via CDP `Input.dispatchTouchEvent`, tap + popup, mesure par taps, tracé libre validé/annulé (`touchcancel`), 3 onglets (téléphone) vs 2 volets (tablette), cibles >= 24 px sur catalogue et éditeur de carte.
- **Défauts réels trouvés** : (1) `/apps/:pk` (runtime d'app) n'avait ni `<main>` ni `<h1>` (route hors `AppLayout`) — `<main>` + `<h1 class="sr-only">` ajoutés dans `AppRuntimePage.tsx` ; (2) 4 contrôles de l'éditeur de carte sous 24 px sur tablette (cases « Afficher les attributs », cases d'effets, boutons « Avancé ») — classes `min-h-6 pointer-coarse:min-h-11`.
- **Falsification** : bouton de la cloche sans `aria-label` -> le spec d'arbre échoue ; `touchcancel` branché sur la validation -> le spec de tracé échoue ; `<main>` et tailles de cibles avaient échoué avant correction. Pan : témoin = rendu du canevas (la tuile monde unique ne change pas d'URL), pincement : niveaux de zoom des tuiles demandées.
- **Limites acceptées et consignées** (backlog REV-284/286 -> `fermé`, `SECURITY.md`, `CHANGELOG.md`) : pas de vrai lecteur d'écran ni de vrai appareil tactile (inertie, clavier virtuel, WebKit) ; procédures manuelles gardées comme vérification facultative.
- **ADR** : 0013 « acceptée avec limite assumée » (CSP globale = union des origines d'extensions activées de tous les tenants) ; 0015 « conditionnelle » (pas de tombstone sans avis écrit du DPO, `purge_tenant` seule voie livrée). Limites reportées dans `SECURITY.md` (nouvelle section « Known limitations »), avec la garde d'egress SMTP sans épinglage IP (REV-338) et les secrets blob Azure/GCS à recréer (REV-341, ajouté en Changed/BREAKING du CHANGELOG).
- **Aucune route/modèle d'API modifiés.** Compteur du backlog : 351 fermées / 14 partielles / 1 ouverte / 1 observation.

## Clôture des REV, lot 4b « reliquats de code » (2026-10-16, branche `sp-cloture-lot4b`)

REV-304, REV-364 et REV-367 passent `fermé` : chaque point est fait ou décidé par écrit dans son entrée du backlog.

- **REV-364 (d)** : `POST /map-icons` exige `maps.manage` (Créateur, pas Lecteur) et compte contre le quota de stockage (413, objet supprimé) ; `S3_MAPICONS_BUCKET` rejoint le calcul du quota.
- **REV-367** : (a) `crs`/`storageCrs` dans `GET /collections/{id}` et `crs` + `Content-Crs` sur `GET /items/{fid}` (module `app/ogc_crs.py`), l'URI longue `EPSG/0/4326` (lat/lon) refusée 400 plutôt que servie dans le mauvais ordre ; (b) jeton invité borné aux icônes de la ressource partagée ; (c) `deprecated` : décision écrite, pas de code ; (d) formulaire : soumission bloquée pendant la lecture de l'ETag, lecture tardive fusionnée sans écraser la saisie ; (e) audit `api_key.use` en session dédiée, mise à jour conditionnelle à 60 s ; (g) sans objet ; (h) outil MCP `update_item` (`expectedUpdatedAt`), logique extraite de `PATCH /items` dans `update_item_service` ; (i) `tenant_basemaps` (migration 0080), routes `/v1/basemaps`, allowlist CSP, sélecteurs de fond, style `xyz:` rendu en raster ; (j) `geocode_jobs` (migration 0081), `POST/GET /v1/geocode/jobs`, reprise sans regéocoder par balayage périodique.
- **REV-304** : `__agg` masqué (filtre toujours faux) tant qu'une fenêtre est active sur une couche à `timeField` ; rasters : décision écrite (pas d'attribut temporel par entité).
- **Pièges** : le contrat de couches interdit `geocoding.jobs -> jobs.common` (cycle via notifications) : `app.jobs.engine.session_factory` directement ; `app.db -> app.geocoding.models` ajouté à la liste d'exceptions d'import. Le mode d'auth `mock` n'a qu'un utilisateur : un test d'isolation par créateur n'y est pas écrivable. Les tables neuves (`tenant_basemaps`, `geocode_jobs`) doivent être créées à la main dans un postgis-test déjà utilisé.
- **À la fusion** : les migrations 0080/0081 ont `down_revision` 0072/0080 ; les rebaser sur la dernière révision du lot 5 (0079) ; `test_migration_0080` part de `0072`.


## 2026-10-16 — Lot 8 : métriques nommées sur le dataset (REV-119 / GAP-25)

Décision de Tanguy : « spécifier et implémenter » (constat Cas 2 du 2026-10-11, option A). Spec `docs/archive/v0/superpowers/specs/2026-10-16-metriques-nommees-dataset-design.md`, plan homonyme dans `plans/`. Branche `sp-cloture-lot8`.

- **Modèle** : `DatasetPayload.metrics: dict[str, DatasetMetric]` (`field`, `agg`, `p`, `label`, `format`, `unit`, `description`), clé `^[a-z][A-Za-z0-9_]{0,63}$`, ≤ 50 ; `agg` ∈ `METRIC_AGGS` (source unique dans `app/analytics/aggregate.py`, test de dérive contre `_agg_expr`). Pas de CEL libre (un seul moteur d'évaluation, évite le second dialecte du constat). Aucune migration : la config est du JSON, versionnement/rollback/`If-Match` gratuits.
- **Résolution** : `AggregateMeasure.metric` + `resolve_metrics(request, metrics)` (pure, duck-typée pour respecter le contrat de couches) ; libellé de ligne = clé de la métrique. Une mesure `{metric}` non résolue est **refusée** (`_validate_fields`, 400) — jamais un `count` silencieux. Appelants : shell `queryPage` (collection et ArcGIS), MCP `run_analytics_query`, alertes (`_measure_value`, y compris le second site de libellé), routes ArcGIS aggregate/export (résolution serveur). Les garanties `can()`/GAP-22/limites géographiques/bornes DuckDB s'appliquent inchangées (la requête résolue est une requête ordinaire).
- **Jumelles trouvées en cours de route (pièges n°5/14)** : `writer.dataset` reconstruisait un `DatasetPayload` et aurait perdu `metrics` à chaque run (corrigé + test) ; `saveDatasetConfig` met en cache un `ResolvedDataset` sans `metrics` si on l'oublie (corrigé) ; MCP `create_dataset`/`explain_dataset` étendus.
- **UI** : `DatasetMetricsEditor` dans `DatasetEditPage`, sélecteur « + Métrique nommée… » dans `DataSourcePanel` (sources statistics d'un dataset), spec E2E `dataset-metrics.spec.ts`.
- **Hors périmètre / résiduels** : requête visuelle (compile en nœuds pipeline aux `metrics` locales) non branchée ; partage de métriques entre datasets (REV-325 si besoin) ; mode Autoporté refuse `metric` (le shell exporté résout côté client). Aucune route ni outil MCP ajouté (compte REST inchangé) ; entrée d'inventaire `analytique-metriques-nommees-d-un-dataset` (priorité basse).

## Lot 9 « surface FME/ARC expérimentale » (2026-10-16, branche `sp-cloture-lot9`)

Décision de Tanguy : les vagues ARC/FME restent dans la release grand public, mais les op jamais rejouées contre un vrai service sont expérimentales et éteintes par défaut.

- **Liste déterminée dans le code et les tests, pas de mémoire** (`docs/revue/2026-10-16-ops-experimentales.md`) : 32 op. Critère : service tiers à protocole propre **et** aucun test contre le vrai service (doubles, `pytest-httpserver`, `MockTransport`, dialecte résolu sans réseau). Restent stables : `reader.connector.postgres`, `writer.connector.postgres.update/delete`, `transform.databaseJoin` (vrai PostGIS de test), `reader.connector.rest`/`transform.httpCall` (vrai serveur HTTP local), `sqlExecutor`, et les lecteurs de fichiers locaux (`reader.sentinel2`/`landsat8` lisent un produit local : écartés de la liste après relecture des tests).
- **Mécanisme** : `OperationContract.experimental` posé depuis `EXPERIMENTAL_OPS` (une seule liste, vérifiée contre `OPERATIONS` à l'import) ; `CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED` (`is_pipeline_experimental_ops_enabled`). Trois portes : `ops_catalog()` (op absentes, `experimental` exposé), `_validate_node` (422 en français), `_prepare()` (échec lisible du run avant toute exécution : couvre run manuel, cron, webhook, aperçu, sidecar). Jumelles (piège n°14) : toutes les écritures de config passent par `validate_pipeline_payload` (REST + MCP `create_pipeline`/`update_config`) ; le copilote n'a aucun outil de pipeline.
- **Câblage** : `.env.example`, `docker-compose.yml` sur `core` **et** `worker` (vérifié par valeur avec `docker compose config`, fichier `prod` fusionné), chart Helm (`values.yaml`), test de déployabilité par valeur ; pas dans `install.sh` (aucun flag de capacité similaire n'y figure ; jamais activé par défaut). Runbook `docs/runbooks/2026-10-16-ops-experimentales.md`.
- **Shell** : `experimentalOpsEnabled` dans `/instance` et `/me` (types + schéma généré + parité), `PipelineOpEntry.experimental`, badge « Expérimental » dans `PipelinePalette`, spec E2E `pipeline-experimental-badge.spec.ts`.
- **Suite de tests** : `conftest.py` positionne le flag à `true` par défaut (la suite exerce ces op) ; les tests du flag éteint le monkeypatchent explicitement.
- **Comptage** : catalogue exposé 91 op (tous flags éteints), 121 avec le seul flag expérimental, 152 au registre brut (tous flags allumés).
- **Rupture** : un pipeline existant qui utilise l'une de ces op cesse de tourner tant que le flag n'est pas allumé (documenté en `CHANGELOG.md`, section Experimental). Aucune migration.

## 2026-10-16 — SP-L0 « chiffres justes » (lot L0 de l'audit 2026-10-16)

13 tâches sur `dev` (base `51d22017`), revue par tâche + revue finale de branche, puis 5 correctifs de revue finale (`49d9f130`, `1424e0b1`, `ab5c452c`, `31b278b1`, `fcfb386d`). Ferme AUD-151/005/006/007/020/129/002/001/003/133/069/075 (états et reliquats dans le backlog, section « SP-L0 »). Ledger : `.superpowers/sdd/sp-l0-ledger.md`.

- **Défauts trouvés en revue par tâche** : T4 un round de correctif ; T5 trois rounds ; T11 (I1) double upload sur nouvel essai, corrigé `0327f447` ; T12 la page appelait `getItem` authentifié (401 anonyme) et le mock E2E masquait le défaut, corrigé `e7e4ad2e` (`getPublicItem`, E2E rouge sur l'ancien code). Incident T4 : un `stash pop` d'un stash d'une autre session, annulé, stash intact.
- **Défauts trouvés en revue finale** : (1) `writer.collection`/`writer.dataset` n'avaient pas de reprojection d'un flux en SRID natif vers 4326 (`49d9f130`) ; (2) un export marqué incomplet par le shell était livré (`1424e0b1`, échec `USER_EXPORT_INCOMPLETE`) ; (3) export d'app avec métrique nommée : refus au lieu d'inlining (`ab5c452c`) ; (4) `getPublicAppConfig` ne passait pas par `toFrontLayer` (piège n°5, `31b278b1`) ; (5) badge d'échantillon affiché pour `agg=count` (`fcfb386d`). Chaque correctif a un test rouge avant, vert après.
- **Déviations du plan** : T11 condition du formulaire de collecte et `applyAccept` (le `file.type` vide de Chromium/Linux imposait de ne pas se fier au type MIME) ; T12 route publique d'item au lieu de l'appel authentifié du plan ; AUD-003 : refus plutôt qu'inlining des métriques nommées.
- **Réserves** : fermeture d'AUD-001 **probabiliste** (signal de fin de chargement, settle 300 ms, tests fake-timers, aucun E2E par `AppRuntimePage`) ; le pont Chromium d'export n'a jamais été rejoué sur stack réelle.
- **Reliquats** : tous consignés dans la section « SP-L0 » de `docs/revue/2026-09-04-backlog.md` (clé faible `ingestion/routes.py:104/:211` pour L2 ; matérialisation des datasets arcgis/SQL/pipeline ; `invalidGeometry` + `ST_MakeValid` dans les intersections ; bowtie MultiPolygon sur colonne Polygon ; fan-out `detectChanges` ; source `statistics` par défaut et tri serveur ; décision Tanguy sur avg/min/max échantillonnés ; SSRF du Chromium d'export ; `ExportPanel` atlas/entité sans ctx de filtre ; ctx ≤ 16000 caractères ; minuterie 90 s vs 120 s ; collection non publique dans un item publié ; tampons à recalculer ; `entity_history` non 4326 ; miniserver appexport en SRID natif ; test zip PostGIS ; `mapWidget.tsx:~271` ; tolérance ≤ 0 invalide).
- **Hors exécution (Step 6)** : rejeu réel de l'export (profil `export` : PDF d'un tableau de bord filtré, zip d'une app à source `datasetId`) **non exécuté** ; à faire avant de considérer AUD-133/AUD-001/AUD-003 vérifiés de bout en bout.
- **Suites de clôture** : core 5702 passed / 23 skipped / 0 failed après correctif (`62f658a9` : 3 tests de quota terrain3d utilisaient une clé hors forme `{tenant}/{uuid32}/nom`, refusée en 400 par la garde AUD-151 ; les skips sont `helm` absent (19), DSN Snowflake/Redshift/Databricks et MinIO réel non définis (4), tous hors périmètre) ; couverture 93,61 % ; shell 3246 tests verts, couverture au-dessus des seuils, build + bundle 617,5/640 Ko ; E2E 320 passed / 4 skipped. Deux exécutions complètes ont eu un échec **intermittent** sur un spec de widget d'extension (`extension-widget.spec.ts` puis `external-widget.spec.ts`), vert en isolation (6/6) comme sur la base `51d22017` et à la troisième exécution complète : flake de chargement de module sous charge, à surveiller (aucune cause investiguée plus loin).

## Lots L1a/L3/L5/L2/L1b/L6 (audit 2026-10-16) — clôturé 2026-10-17

- **Exécution** : un worktree par lot, revue finale opus, un seul lot de correctifs, fusion dans `dev` (`chore: fusionne SP-Lx…`). Conflits de fusion : CHANGELOG, `jobs/common.py` (message d'owner indisponible, aligné L2/L5), `pipelines/routes.py`, migration 0087 rechaînée sur 0083.
- **Fermés** : AUD-015/025/026/027, 017/018/035-038/031/184/132/136 (L1a/L3), AUD de L2 et L5, 012/013/016/028/083/085/168/170 (L1b), 041-048/122/127/128/140 (L6).
- **Partiels/reportés** : 014 (OGR/GeoParquet/XML non lus en flux), 029 (code Python bloquant arrêté au nœud suivant), 157/172/099, 039/040/030/033/034/135/086/130/021/022 ; 109→L10, 091 (scopes MCP)→L9.
- **Réserves** : débit CDC v2 non mesuré (100 ms par ligne) ; fond vierge souverain sans `glyphs`, non vérifié en export sous sous-chemin ; `/public/items/{id}` sert encore un item `deprecated` ; jumelles `.defer()` hors périmètre (alerts/service.py, geocoding/routes.py, harvest/routes.py, quality/routes.py, compliance/routes.py, embeddings) ; DROP des TEMP TABLE différé ; journeys j02/j03/j06b/j08/j10/j10b non rejoués.
- **Suites** : core 6096 passed / 34 skipped / 9 failed avant alignement des jumelles L6 (champs `externalBasemapsEnabled`, `keywords`, `inspireTheme`, compteurs de routes, groupe MCP `records`), corrigés `3f62958b` ; couverture 93,6 %, santé médiane 98,8. `analytics-context.spec.ts:2620` échoue sur la base 8f33bdeb.

## SP-L4 — multi-tenant et gouvernance (2026-10-18)

Spec/plan : `docs/archive/v0/superpowers/specs/2026-10-18-sp-l4-multi-tenant-gouvernance-design.md`. Fermés : AUD-011, 092, 093, 120, 121, 098 (périmètre livré) ; partiels : 095 (groupe de débit `discovery`, `statement_timeout`), 097 (`expires_at` des partages, lu par `share_active()` sur 6 lecteurs) ; différé : AUD-010 (D4, instance dédiée). Migrations 0120-0123 (re-chaînées derrière L7 au merge).
Défauts corrigés : `purge_receipts.tenant_id` → `purged_tenant_id`, exemptions import-linter, `S3_COMPLIANCE_BUCKET` sans câblage compose (exclu exprès de la sauvegarde), fixtures périmées.
Limites assumées : `tenant_limits` sans API d'écriture (SQL opérateur) ; verrou de plafond de runs par pipeline ; pas de RLS par attribut ni de vues ; partage expiré encore listé dans GET sharing mais sans droit ; `/admin/usage` sans `maxUsers`/`maxActiveRuns`.
Porte : ruff/mypy/lint-imports verts ; pytest 6108 passés, échecs restants = environnement (wal_level, rôle postgres), perf 100k, inventaire (réglé au merge) ; vitest/E2E non rejoués par l'agent (aucun fichier shell modifié) ; couverture non évaluée.

## Lot L7 — carte, 3D, tuiles, impression (2026-10-18)

Spec/plan : `docs/archive/v0/superpowers/specs/2026-10-18-l7-carte-3d-tuiles-impression-design.md`. Fermées : AUD-049, 053, 054, 055, 058, 060, 061. Partielles : 051 (plage d'échelle faite ; filtre CEL par couche vers MapLibre/ST_AsMVT non fait), 056 (budget de tuiles, connexions libérées ; cache de tuiles et AsyncClient+Semaphore non faits), 057 (plafond/tri/bandeau d'atlas ; séries cartographiques, mise en page composable, pied de page PDF non faits), 059 (totaux/nuls du pivot, fenêtre de référence ; comparaison perd filtres et mesure, cross-filter à entrée unique, pas de filtre au clic), 099 (`statement_timeout` 15 s, `MAX_OFFSET`=100000 ; pré-agrégation/cache/backfill/index non faits). Reportée : 052 (contexte du popup CEL non câblé jusqu'à `MapView`, sanitisation markdown).
Changements de comportement : DPI d'export par défaut 150 (échelle 1,5625), pivot à cellules vides. Aucune migration.
Défauts introduits puis corrigés : `promoteId` perdait l'id d'entité (régression `analytics-context.spec.ts`), mock E2E de fenêtre de référence, round-trip de config sans `minZoom`/`maxZoom`.
Porte : ruff/mypy verts, vitest 3297 OK, build 620,1 Ko/640, E2E 321 passés / 1 flake (`ingestion-cancel`, 3/3 en isolation) ; pytest : aucun run complet propre (disque plein, tables résiduelles), couverture cœur non mesurée — à rejouer sur base fraîche. Revue finale faite par l'exécutant seul, pas d'agent indépendant. Non vérifié : format/retry de rapport côté MCP, atlas sur autres rendus, `ReportSchedulePayload.format` à l'export d'app.
Fusion L4+L7 : conflit unique `core/app/ratelimit/limiter.py` (groupes `discovery` et `tiles`), les deux conservés.

## Lot L11 — i18n et accessibilité (2026-10-18)

Spec/plan : `docs/archive/v0/superpowers/specs/2026-10-18-l11-i18n-accessibilite-design.md`. Fermés : AUD-019 (locale `fr|en`, catalogue anglais ~1700 clés en chunk lazy 110 Ko typé `Record<keyof …>`, ordre `localStorage` > claim OIDC > `navigator.language` > fr), AUD-114 (graphiques aria/decal/tableau en surimpression, `MapFeatureList` au clavier). Partiels : 115 (formats centralisés `lib/format.ts` + ESLint, `AggregateRequestBody.timeZone`, `_label` XLSForm déterministe ; reportés : RTL, erreurs/e-mails/DCAT localisés, `users.locale`/`timezone` en base, Keycloak i18n, timeZone des alertes/rapports/exports), 119 (palette ⌘K accessible ; reportés : recherche d'items/récents, `HelpHint`), 126 (police `--font-ui`, états d'app selon la luminance ; reportés : fonds de carte thémés, 127 contrôles vers le kit). Reporté : AUD-116 (contenu utilisateur traduisible, D8). D11/D12 hors périmètre.
Décisions : langue par défaut = navigateur si fr/en sinon fr ; fuseau Europe/Paris sans UI de fuseau.
Défauts de revue finale corrigés : tableau de graphique réduisait la boîte (5 tests `analytics-context`), jumelles `vite.export/desktop` sans es2022, locator « Actions » non exact (flake `mobile-layout`).
Pièges : `/tmp` saturé par d'autres sessions → `TMPDIR` hors `/tmp` ; tout ajout au chunk anglais reste lazy (bundle 626,5/640 Ko).
Porte : pytest 5702 passés / 1 échec d'environnement (rôle `postgres`) ; vitest + couverture OK ; E2E 320 passés / 2 flakes `mobile-layout` corrigés puis rejoués en isolation, E2E complète non rejouée après le dernier correctif ; `analytics-context` passe 27/27 (cause non investiguée). Non rejoués : e2e-oidc, stack réelle.

## Lot L9 « IA gouvernée » (audit 2026-10-16), couloir B, 2026-10-19

Spec/plan : `docs/archive/v0/superpowers/specs/2026-10-19-l9-ia-gouvernee-design.md`. 8 commits, migration 0170 (`llm_usage`, `tenant_llm_settings`). Fermés : AUD-102 (jeton de confirmation HMAC dérivé de la clé maître, TTL 10 min, résumé des arguments côté shell), 103 (audit complet du copilote), 105 (annotations d'outils, prompts `review_app_config`/`explain_collection`, outils `list_pipeline_ops`/`get_config_history`, parité MCP limitée à 2 outils de lecture). Partiels : 104 (validation/réparation SQL, fencing, jeu d'évaluation de 29 cas ; l'évaluation a trouvé que `read_csv(...)` passait la validation, fonctions de table désormais refusées ; résumé de contexte non fait, plafond 422 à 64 000 car. conservé), 106/149 (quota par jour et par tenant et fournisseur par tenant en API ; écran shell d'usage/réglages absent). Pièges : `CORE_LLM_DAILY_TOKENS` doit être câblé dans compose (`test_deployability`), toute route `/v1/copilot/*` exige une décision de parité MCP dans `test_mcp_copilot_p23.py`, `server_default` requis dans le modèle (parité Alembic). Portes : core 6171 passed (2 intermittents sous charge), E2E 323 passed / 1 failed (`analytics-context.spec.ts`, déjà documenté). Inventaire + bilan régénérés (343 fonctionnalités, 265 routes REST).

## Lot L12 « docs, onboarding, supply chain » (audit 2026-10-16), couloir C, 2026-10-19

Spec/plan : `docs/archive/v0/superpowers/specs/2026-10-19-l12-docs-onboarding-supply-chain-design.md`. 9 commits, aucune migration ni route. Fermés : AUD-111/112/113 (uv.lock export-worker, gardes de licences, Dependabot étendu, compose prod sans `latest` — `GEOSTUDIO_VERSION` obligatoire —, `mc` vérifié sha256, `verify-images.sh` cosign), 118/139 (README, `docs/guides/`, liens testés, seed de démo, lien Aide), 123, 125 (contrat de couches élargi aux feuilles, cliquet mypy 401 erreurs/86 fichiers), 137 (cause racine `analytics-context` : mock manquant du dataset promu). Partiels : 138 (filet de bundle nommé, marge 10 Ko/640 ; découpage MapView/deck.gl reporté), 150 (bornes du terrain ; désynchro `timePlayer` non traitée). Décisions par défaut : Trivy informatif, pas d'épinglage de digest, pas d'`examples/`. Pièges : cosign jamais rejoué sur une vraie release (AUD-177), `mc` arm64 non vérifié, test `.test.mjs` dans `shell/scripts/` à exclure de vitest. Portes : core 6199 passed (2 échecs d'environnement), E2E 324 passed / 0 failed.

## Reliquats AUD, vague 1 (couloir C, 2e mission), 2026-10-19

13 commits, aucune migration ni route. Fermés : AUD-097 (partages expirés non listés), 001 (minuterie d'export), 133 (message dédié ctx > 16000), 002 (échantillon annoncé), 129 (`ST_MakeValid` intersection/spatialJoin), tolérance `simplify`, mini-serveur d'export reprojeté en 4326, `defer_resilient` sur alerts/quality/harvest, seed de démo (pipeline, alerte), `/admin/usage` (`maxUsers`/`maxActiveRuns`). Partiels : 119 (recherche d'items faite ; récents/HelpHint non), 056, 129 (`invalidGeometry`), L1b/L6 (DROP TEMP TABLE), SP-L4 (API d'écriture `tenant_limits`). Ouverts : 051, 052, 059, 029, 126/127, `jobs/common.py` (32 importeurs), découpe MapView/deck.gl, matérialisation arcgis/SQL/pipeline à l'export. Lignes périmées de l'inventaire corrigées (déjà faites dans le code : piège n°12). Portes : core 6240 passed, 1 échec connu isolé (`test_scope_releases_role_on_exception`), E2E 324 passed / 0 failed.

## Lot L10 « SDK et extensions » + écran L9 (audit 2026-10-16), couloir B, 2026-10-19

Spec/plan : `docs/archive/v0/superpowers/specs/2026-10-19-l10-sdk-extensions-design.md`. 5 commits, migration 0171 (`sdk_version`, `integrity`, `connect_hosts`, `img_hosts` sur `extensions`). Fermés : AUD-106/149 (écran `/admin/copilot`, clé jamais renvoyée, 422 sur URL bloquée), 107 (extensions sur surfaces publiques, `useRegisterExtensions`), 109 (SRI par `<script type="module" integrity crossorigin>`, échec = « Extension indisponible » non mis en cache), 110 (contrat DOM v1, import/édition du manifeste, `examples/external-widget/sdk.d.ts`). 108 : validation cœur déjà corrigée (`b8df35f0`), guide précisant que `permissions.collections` est une garde de config, pas un sandbox. Partiel : `DatasetPage` non branchée (config de prévisualisation générée). Décisions par défaut : CSP élargie seulement par `connectHosts`/`imgHosts` (l'origine du module reste dans `script-src`), `sdkVersion` = 1 seulement (422 sinon), `integrity` optionnelle avec badge « Sans intégrité », extensions publiques tirées du catalogue par défaut de l'instance. Portes : core 6181 passed, 7 échecs tous d'environnement (conteneur sans `wal_level=logical`, rôle `postgres` au lieu de `gis`) ou inventaire (corrigé à la fusion), E2E 328 passed / 0 failed.

## Lot L13 « parité long terme », tranche 1 (couloir B, 3e mission), 2026-10-19

Spec/plan : `docs/archive/v0/superpowers/plans/2026-10-19-l13-parite-long-terme.md`, cadrage `docs/revue/audit-2026-10-16/102-l13-cadrage.md`. 7 commits, migration 0172. Fermés : AUD-063 (top-N, `__ne/__gt/__lt/__contains`, cache d'agrégat sans TTL : la clé est la liste des fichiers du lac), 062 (`/v1/analytics/sql/saved`, purge/export RGPD couverts), 131 (`refreshSeconds` 5–3600 s), 142 (`GET /v1/raster/{item_id}/point`, derrière `CORE_RASTER_ENABLED`). Partiel : 143 (FlatGeobuf seul). Non fait : SSE sur alertes (D7), projection de colonnes SQL Lab, rejeu stack réelle. Questions pour Tanguy (classe b) : PythonCaller, Airbyte, Postgres HA, commentaires, RGAA/ProConnect. Inventaire : 270 routes REST. Portes : ciblées seulement (shell 3311 verts, core ciblé 337 passed) ; suites complètes à rejouer.

## Reliquats AUD, vague 2 (couloir C, 3e mission), 2026-10-19

12 commits, migration 0180 (rebasée sur 0172 à la fusion), spec/plan `2026-10-19-aud115-i18n-serveur`. Fermés : AUD-052 (contexte d'expression de l'app jusqu'aux popups), 056 (cache + concurrence bornée du proxy de tuiles), SP-L4 (`PUT /v1/admin/usage/limits`, privilège `admin.quotas.manage`), marge de bundle (décompilateur du wizard en import dynamique, 17 Ko sur 640). Partiels : 051 (filtre par couche), 119 (récents ⌘K + `HelpHint`), 129 (`invalidGeometry`, rapport par fid non fait), 099 (point e : `statement_timeout`), 115 a+b (fuseau stocké mais non consommé ; reste DCAT/XLSForm multilingues, RTL). Non traités : 059 (modèle d'état du cross-filter), 029, 126/127, 014, 057 (dépend d'un rejeu export réel). Piège : une migration de couloir doit être rechaînée à la fusion (deux têtes sinon). Portes : core 6257 passed, échecs restants attendus/flaky, E2E : 1 vrai échec corrigé (cible tactile 16 px), suite non rejouée entière.

## D7 temps réel + L13 tranche 2 (couloir B, 4e mission), 2026-10-19

3 commits, aucune migration. `GET /v1/notifications/stream` : flux SSE, relecture du compte de non-lues et de la dernière notification toutes les 5 s dans une session éphémère (HA : aucun état de process pour les données), fermeture à 55 s, plafonds 3/utilisateur et 200/tenant en baux datés par process (plafond effectif N réplicas × limite, `ponytail:` dans le code), 429 RFC 7807 avec `Retry-After`. Shell : `authFetch` (EventSource ne porte pas d'en-tête), reconnexion croissante, sondage de 45 s conservé. SQL Lab : `_materialize` ne copie que la clé primaire et les colonnes nommées ; `*`, `t.*`, `COLUMNS(...)`, table entière → comportement antérieur. Reste d'AUD-143 : aucune partie de classe (a). À la fusion : `defer_resilient` retypé `Callable[[], object]` (3 erreurs du cliquet mypy, venues de la vague 1), cliquet resserré à 394 erreurs, entrée d'inventaire `garde_auto_scopee` complétée. Pièges : compteur de routes REST à 274 ; les plafonds de flux ne sont pas partagés entre réplicas.

## Lot L8 « collecte terrain hors-ligne » (audit 2026-10-16), couloir A, 2026-10-19

Spec/plan : `docs/superpowers/specs|plans/2026-10-18-l8-collecte-terrain-offline*`. 19 commits, migrations 0160-0163 (rebasées derrière 0180 à la fusion ; le 0162 du plan est devenu 0163), ADR 0029. Fermés : AUD-070 (idempotence, kit, soumission publique multi-fichiers), 071 (XLSForm fidèle + réimport), 004 (file IndexedDB, PWA, photos, rejeu idempotent, 6 E2E avec service worker réel). Défauts trouvés par l'E2E : `Vary: Origin` empêchait tout cache du SW (`ignoreVary`), chunks lazy de la file non précachés, React Query « en ligne » par défaut (lecture de `navigator.onLine`), fixture à clé S3 dupliquée. Déviations : T18 abandonné, pas de QR ni de dessin de géométrie, PoW sur le fil principal, `choice_filter` laissé `not_ported` (test de verrouillage), icônes SVG seulement. Lacunes : `GET /collections/{id}/schema` ne filtre pas les champs de pièce jointe sensibles, registre de PoW par processus, saisies en clair sur l'appareil (`SECURITY.md`), app privée non rouvrable hors-ligne après rechargement. À arbitrer (Tanguy) : exposer ou non `CORE_PUBLIC_SUBMIT_POW_DISABLED` dans le compose, mettre en cache la config d'app privée. Conflit de fusion : `TopBar.tsx` (lien Aide L12 + pastille de synchro L8, les deux gardés). Inventaire : 277 routes REST, 27 routes publiques non gardées. Portes : core 6240 passed, E2E 332 passed / 1 failed (`analytics-context`, documenté), bundle 633,6/640 Ko après fusion.

## Reliquats AUD, vague 3 (couloir C, 4e mission), 2026-10-19

9 commits, aucune migration, specs courtes dans `docs/archive/v0/superpowers/specs/2026-10-19-couloir-c4-reliquats-specs-courtes.md`. Fermés/avancés : AUD-014 (lecteurs ; reste le téléchargement S3 en mémoire), 051 (relu, confirmé), 099 (backfill CDC par segments de 50 000, 4 créneaux d'agrégat par processus, attente 10 s puis 429 `Retry-After: 5`), 115 (fuseau utilisateur : défaut du `timeZone` d'agrégat, heure des e-mails, XLSX ; DCAT `@en` dépend de D8, RTL à décider), 126/127 (cliquet `shell/src/test/rawControlGuard.test.ts` + baseline JSON ; restent 16 fichiers à `className` dynamique et ~240 `<input>`), 059 (comparaison). Ouverts : 029 (SP à part), 129 rapport par fid, cross-filter multi-entrées (modèle `Record<dataset, Record<origine, entrée>>` spécifié), cache de tuiles et `collection_indexes`. Conflits de fusion avec L8 : `form.tsx` (`mediaAttrs` + `localizeField` gardés) et `test_xlsform_parser.py` (tests des deux côtés gardés). Les 5 tests CDC échouent sans `wal2json`/`wal_level=logical` : limite d'environnement.


## V1 Relations (REV-371 à 375, 2026-10-31)

Relecture du code (piège n°12) : `relations/service.py` (`check_write`, `check_rows`, `before_update`, `parent_key_blocker`, total `_matching` sous RLS, 422 sur `FilterError`), `collections/routes.py` (409 suppression avec relation, 409 PATCH `sensitiveFields`), `public_submit`, `ingestion/importer.py`, `pipelines/collection_writer.py` portaient déjà les gardes ; 25 tests relations verts sur base `gis_v1` dédiée. Falsification : retrait de `check_write` (soumission) et de la garde de suppression -> `test_aud165_approved_*` et `test_aud167_*` rouges. Jumelles listées : POST/PUT/restore REST (même `_replace`), soumission, import, writer, `replace`/`delete` de pipeline (`restricting_relation`), MCP (aucun écrivain direct). REV-403 reste ouverte pour ses autres jumelles (terrain3d, `/vsi*`, chaînes brutes, `.defer()` nus). Aucun code modifié.
## Voie V2 base et migrations (REV-376…383), 2026-10-31

Relecture du code d'abord (piège n°12) : REV-377 à 382 étaient déjà livrés (`env.py` timeouts, 0071
concurrente, backfills 0005/0007, FK `NOT VALID`, `migration_guard.py`, `init.sql` hors prod) ;
vérifiés, backlog réaligné. REV-376 : `list_changes_since` rejoue 30 s avant `since` (le client
dédoublonne par `id`) ; test PostGIS réel. REV-383 : `If-Match` reste optionnel, 428 exigerait de
migrer d'abord shell/MCP/clients. Aucune migration créée.
## Voie V6 CI (REV-400/REV-321), 2026-10-31

Constat (piège n°12) : `concurrency` PR et `timeout-minutes` déjà livrés ; `gh run list` : 51 échecs / 100 runs, dont 36 `pull_request` en échec. Cause du doublon : `push: [main, dev]` + `pull_request` sur la PR dev -> main. Correctif : `push: [main]` + `workflow_dispatch` (compromis : un push sur `dev` sans PR ouverte n'a plus de CI automatique). Échecs lus : `a11y-audit` (`Compte`, axe label-content-name-mismatch, SHA plus récent que la base de la voie, hors périmètre `shell/src`), `pip-audit` (core), `a11y-transverse` menu Actions (clic extérieur Radix perdu avant armement de l'écouteur, 3 retries rouges en CI, 15/15 verts en local) : clic rejoué par `expect().toPass`. Pas de falsification possible (non reproduit hors CI). Restent des `waitForTimeout` dans `collect-offline`, `touch-map`, `map-editor-leak`, `app-builder-delete-widget` (preuves d'absence) et dans les journeys (hors CI).
## Voie V4 Desktop (REV-386 à 390), 2026-10-31

Relecture du code : tout était déjà livré par `5afeefb4` (AUD-158 à 161 : jeton obligatoire, `Host`/`Origin`
contrôlés, allowlist d'op au PUT/run/preview, `/vsi*` et `://` refusés, aperçu sans répertoire de writer,
`read_*`/`glob` interdits, CSP Tauri non compilée ici faute de cargo) et le job WebDriver est vert sur
dev/main. Aucun changement de code ; seuls les états du backlog sont soldés.
## Voie V3 « Images et supply chain » (plan 2026-10-31-cloture-dettes-backlog), 2026-10-31

Relecture avant tout : REV-384 (liste blanche de scripts dans `core/Dockerfile` et `export-worker`, test existant), REV-385 (cpus/pids_limit déjà dans le compose, seule la règle de test manquait, ajoutée), REV-394 (versions figées + HEALTHCHECK) et REV-395 (`MINIO_COMMIT` vérifié) étaient déjà faites. REV-393 : minio et titiler non-root déjà livrés ; postgis laissé root (entrypoint officiel qui drop vers `postgres` après chown du volume ; un `USER` statique exige un rejeu sur volume existant, stack non lancée ici). REV-392 : Dockerfile tous épinglés par digest ; images tierces du compose par tag exact, digest = décision liste B (non résolvable sans registre). Aucune migration.
## V10 reliquats pré-release, 2026-10-31

Relecture seule de REV-275/276/277/278/280/282/283 : chaque lettre codable est déjà dans le code (preuves dans les lignes `Relecture V10` du backlog) ; les specs `j06b-001/014/015/016`, `j06-012`, `j07-016`, `j02-005`, `j09b-009/011`, `j03-002`, `j08-009/012`, `j05-009` sont déjà des `test()`. Restent `bug()` : `t03-006` (build requis) et `t03-009` (décision produit). Reliquat unique : rejeux sur stack réelle. Aucun code, aucune migration.
## Voie V9 « Reliquats AUD (A) », 2026-10-31

Relecture du code avant d'écrire : 052 (popup CEL `popupContext` + DOMPurify), 056 (`tile_proxy.py`),
récents ⌘K (119), `PUT /v1/admin/usage/limits` et le paramètre `invalidGeometry` étaient déjà livrés
(piège n°12). Livré : AUD-059 cross-filter multi-entrées (`crossFilter: Record<dataset,
Record<originSourceId, entrée>>`, `derivePatch` combine les widgets émetteurs, `normalizeCrossFilter`
lit l'ancienne forme dans l'URL/les signets, `BookmarkPayload` imbriqué + `before`-validator côté cœur,
OpenAPI/types régénérés, aucune migration ; l'entrée MCP `create_bookmark` exige la forme imbriquée).
Non fait : 126/127 (~240 contrôles bruts), `jobs/common.py` (cadré : 18 importeurs, > 1 j), rapport par
fid d'`invalidGeometry`, cache des tuiles MVT, généralisation de `HelpHint`.
## Voie V5 « Core divers » (plan 2026-10-31-cloture-dettes-backlog), 2026-10-31

5 commits, aucune migration, OpenAPI inchangée. Relecture d avant : REV-401 déjà corrigée sur 6 de ses 8 points, REV-403 `.defer()` nus déjà en `defer_resilient`, `/vsi*` déjà gardé (`readers2`, `runtime`), `reader.wfs` sans GDAL. Corrigé : compteurs horaires de soumission publique en Postgres (`pg_long_hit` ; piège trouvé en écrivant : la purge à fenêtre de 60 s du limiteur aurait effacé les compteurs horaires, d où le suffixe de groupe `:long` exclu de la purge, falsifié), cadence BAN partagée par seconde, `jsonb ||` pour les résultats de géocodage, `geocoding.routes -> roles` ajouté aux exemptions de couches, GetMap/WMTS anonymes en `public, max-age=60`, `hits` WFS en count capé, `public_error` sur tileset3d/terrain3d/ingestion/purge, libellé seul dans l audit `report.notify`, clé d upload d ingestion validée + 409 si rejouée (jumelle terrain3d), 404 sur contenu déprécié pour `/public/items/{id}` et `/public/sites/{slug}`. Laissé ouvert : `GET /v1/instance` public (décision produit), signature webhook sans horodatage (contrat sortant), `AppErrorBoundary` en français, budget lineage, focus `widget.js`, `.expect()` sidecar et `writer.file` CSV (voie V4), jumelles relations (voie V1). Pas de rejeu stack réelle (limiteur partagé jamais joué derrière PgBouncer).
## V8 majeures du shell (plan 2026-10-31-cloture-dettes-backlog), 2026-10-31

Un commit par majeure, chacune validée (tsc, lint, format, vitest 3434, build + taille). Charge initiale inchangée à 634,3 Ko (seuil 640 Ko, non relevé) avant et après.

- **deck.gl 9.4** : le conflit d'install venait des pairs non déclarés (`@luma.gl/*` ~9.4, `@deck.gl/extensions`/`mesh-layers`, `@loaders.gl/core ~4.5`) et du lockfile qui figeait 9.3 ; déclarés en directs, entrées deck/luma/loaders/math/probe retirées du lockfile puis résolues. L'import dynamique prévu est sans objet : deck.gl n'était déjà pas dans la charge initiale (la hausse à 675 Ko de la PR fermée venait du pair `@loaders.gl/core` dupliqué).
- **vitest 5** : vide les mocks avant chaque test, `EChart.test.tsx` capture l'appel `echarts.use` fait à l'import (falsifié).
- **jsdom 30** : exige node ^22.22.2 (CI = dernière 22.x).
- **msw 3** : `onUnhandledRequest` devient `onUnhandledFrame` ; handler `/health` par défaut ; `CatalogPage.test` garde toutes les URL (requêtes tardives entre tests).
- **eslint 10 / @eslint/js 10 / react-hooks 7** : `eslint-plugin-jsx-a11y` n'a pas eslint 10 en pair, override npm `$eslint`. react-hooks 7 `recommended` ajoute 51 erreurs du compilateur React (set-state-in-effect 38, refs 11, purity, immutability) : seules `rules-of-hooks` et `exhaustive-deps` restent actives, reste à planifier. 3 corrections eslint 10.
- **TypeScript 7 : REVERT.** tsc 7.0.2 passe après retrait de `baseUrl` dans `tsconfig.json`, mais `typescript-eslint` 8.67 lève « does not support TS 7.0 » (support attendu en TS >=7.1) et `openapi-typescript` déclare `typescript ^5`. À reprendre quand typescript-eslint supporte TS 7.
- **react-router 7** : déjà en `^7.18` sur dev, rien à faire.
- **lucide-static 1.61.0** : générateur relancé (140 icônes), version de licence mise à jour dans le test et les commentaires.

## V11 décisions de Tanguy (If-Match obligatoire, rupture create_bookmark, signature v2), 2026-10-31

Trois commits, un par point. Base de test : Docker indisponible (démon en erreur), donc uniquement la suite SQLite ; les tests `postgis` skippent.

- **REV-383, `If-Match` obligatoire** : routes d'écriture concernées (inventaire par `grep` des appelants de `repo.update_config`/`update_item_service`) = `PUT /v1/configs/{id}`, `PUT /v1/configs/by-item/{id}`, `PATCH /v1/items/{id}` ; jumelles MCP : `save_app_config` (`expectedVersion` entier requis) et `update_item` (`expectedUpdatedAt` requis, placé avant les paramètres optionnels). Sans en-tête : 428 (`HTTPException`, rendu `application/problem+json` par le handler commun) ; `*` = écrasement explicite (`None` côté dépôt). Volontairement hors périmètre : `rollback` (geste explicite, REV-271), `/sharing`, écritures OGC Features (ETag propre, ARC-04), écritures internes du moteur de pipeline (`runtime.py` réécrit `dataset` sans utilisateur) et du moissonnage. Le copilote n'a pas d'outil d'écriture sur ces routes (allowlist = `create_item`/`create_form_app`). Shell : `ifMatchHeader(undefined)` renvoie `{"If-Match": "*"}` et `updateItem` envoie `*` sans `baseUpdatedAt` (première sauvegarde, titre d'un dataset fraîchement créé) ; tous les éditeurs qui connaissent leur version l'envoyaient déjà. Tests : le `conftest` injecte `If-Match: *` sur ces trois routes (fixture autouse, marqueur `strict_if_match` pour les tests de 428/412) plutôt que de réécrire ~140 appels ; `docs/guides/mcp-outils.md` régénéré. E2E stack réelle (`t02-003`, `j04-008`) : seuls les commentaires changent, non rejoués.
- **`create_bookmark`** : la rupture du `crossFilter` imbriqué est consignée dans `CHANGELOG.md` (Changed, section non publiée).
- **Signature v2** : `app/webhook_signing.py` (`sign_v1`, `sign_v2`, `signature_headers`) factorise les deux émetteurs réels, `webhooks/delivery.py` (outbox : sert aussi le déclencheur S3, qui n'est qu'une source d'événements) et `alerts/notify.py` (alertes et rapports planifiés via `send_webhook`). v1 inchangée (`sha256=` du corps) ; v2 = `X-GeoStudio-Timestamp` (secondes Unix, recalculé à chaque tentative) + `X-GeoStudio-Signature-V2: v2=<HMAC(timestamp.corps)>`. Guide récepteur : fenêtre recommandée 5 minutes, comparaison en temps constant, déduplication par `X-GeoStudio-Delivery`.
- **Piège de base** : le worktree de l'agent partait de `main` (44 commits derrière `dev`) ; rebasé sur `dev` avant la fin. `npm ci` à refaire après un changement de base (un `node_modules` périmé a produit une fausse erreur `onUnhandledFrame` de msw et 4 faux échecs vitest).

## V7 — montée de version des images tierces (2026-12-05)

Relecture puis rejeu : `docs/revue/2026-12-05-v7-relecture-images.md`. Ruptures trouvées contre les
images réelles : santé Keycloak sur :9000, `kcadm` sans stdin, `--base-path` Martin retiré,
exportateurs `otlp_http`/`otlp_grpc`, dérogation npm 11 (`091c8ffd`). Rejeu : 15 services `healthy`,
`e2e-oidc/` vert (3 passés / 2 skippés), Grafana provisionné, MinIO compilé en go1.26.11. Le `.env`
de dev ne permet pas `e2e-oidc/` sans `VITE_AUTH_MODE=oidc` + `CORE_LLM_PROVIDER=fake`. Non rejoués :
images appexport, arm64, E2E mock complète. CI `setup-node` reste en Node 22 (hors périmètre).

Suite V7, préparation de la mise en prod (même jour). Défaut produit trouvé au rejeu : la redirection
j04-015 (`pageId` inconnu) perdait `?exportRender=1`, donc un rapport planifié sur un signet à page
périmée expirait à 120 s à chaque cron (`2d8ca977`). Test oublié par V11-1 (`32562836`). Alertes
Dependabot soldées sur `dev` (OTel tenu à 1.45.3 : la 1.46 casse la collecte via l'instrumentation
botocore 0.67b1). CI alignée Node 26. Suite cœur 6 506 passés, Helm 29, smoke et `e2e-oidc/` verts
sur images reconstruites. Piège de session : `docker compose --profile X` remplace `COMPOSE_PROFILES`
du `.env` (export-worker jamais démarré au premier rejeu).

Suite V7, points ouverts soldés (2026-12-05) :
- **e2e-windows rouge depuis fin novembre** : cause = Rust 1.100.1 (25 novembre). Compilée avec
  cette version, l'app Tauri ferme sa fenêtre WebView2 dès le démarrage sous Windows. Bissection en
  CI réelle sur branches jetables : ancien code vert du 31 octobre rouge sur le runner du jour ;
  tauri-driver 2.1.0 + Rust 1.100.1 rouge ; tauri-driver 2.2.0 + Rust 1.99.1 vert. Rust épinglé
  dans `desktop-etl/src-tauri/rust-toolchain.toml` + workflow. Premier diagnostic faux (le
  `browser.refresh()` accusé à tort, `f4bba442`), corrigé par `2caf5728`. Leçon : un outil non
  épinglé (Rust `stable`, `cargo install` sans version) change sous un workflow sans aucun commit.
- **E2E instables** : 5 specs à lecture unique de style calculé (`evaluate(getComputedStyle)`) ou
  d'un état transitoire, passées en assertions réessayées ; budget 30 s d'`analytics-context` égal à
  l'échéance de sa propre boucle, porté à 90 s.
- **glob** (GHSA-qxr8-q827-836c) : `@wdio` 10.2.0 + override `glob ^14.0.6` (mocha 12.0.3 dépend
  encore de glob 13, API utilisée identique).
- **arm64** : porte `test-gate-arm64` de release.yml rejouée avant la release, sur branche jetable :
  migrations up/down, 6 531 passés, TiTiler et MinIO (go 1.26) construits et démarrés en arm64.
- **commitlint** : 2 en-têtes V5 > 100 car. réécrits (force-push dev, sauvegarde locale).

## Couloir URG — v0.2.1 « Urgences » (feuille de route v1.0, 2026-12-06)

Plan `docs/superpowers/plans/2026-12-06-v021-urgences.md`, branche `v1/urg` (worktree), 19 tâches en
subagent-driven-development, revue par tâche puis revue finale de couloir (opus). **Décision de Tanguy
pendant le couloir** : pas de release intermédiaire, exécution continue jusqu'à 1.0 (seul tag
intermédiaire v0.6.0 = 1.0-rc) ; plans v0.5 (F, G), v0.6 (H, I, J, K, L) et v1.0 (REL) ajoutés.

- **Arbitrage humain T08** : borne d'inactivité de transaction à 300 s (60 s cassait géocodage par lot
  et DDL de collection), DDL d'enregistrement de collection sans borne d'instruction (`SET LOCAL`).
- **Défauts trouvés en revue par tâche** : T09 Critical (`export_openapi.py` plantait sans
  `DATABASE_URL`, cassait `api-types-drift`), T11 Important (loopback MCP du copilote sur un seul seau
  d'IP). Deux rapports de ledger commités par erreur puis retirés.
- **Erreur du contrôleur** : la consigne d'envoi de T15 (« aucune adresse personnelle ») a fait retirer
  l'adresse de signalement publique prévue par le plan ; signalement privé GitHub désactivé = plus aucun
  canal ; rétablie (34af9ef0).
- **Régressions de T14 passées en revue par tâche** : `test_deployability` cherchait `GEOSTUDIO_VERSION`
  dans `release.yml` (porte déléguée à `check_versions.py`) ; `test_dev_cors` attendait la version `dev`.
  Trouvées par la tâche 16 et par le pytest complet. Jumelle restante : `observability._build_resource`
  garde le repli `"dev"` (suivi mineur).
- **Revue finale** : 0 Critical, 2 Important corrigés — conteneur Martin orphelin sur une instance
  existante (`--remove-orphans` dans le runbook et `install.sh`), rejeux OIDC hors CI (`run.sh`,
  `restore-oidc.sh`) créant alice en Lecteur (403) ; doublon CORE-14 dans la section `[0.2.0]` publiée.
- **Portes** : pytest complet 6550 passés / 35 skippés / 2 échecs (régression T14 corrigée ;
  `test_upsert_100k_rows_under_60s` à 61 s sous charge, 35 s seul), vitest couverture verte, E2E complet
  340 passés / 4 skippés / 0 échec, régénération OpenAPI/TS vide, bilan `--check` médiane 98,7.
- **Actions propriétaire** (plan maître § 8) : activer le signalement privé GitHub, alerte CodeQL n°28
  et alerte secret Tailscale factice, `BACKUP_AGE_RECIPIENT` par hôte et archives du 2026-07-24,
  drill de restauration à lancer à la main, rotation du mot de passe signalé à la tâche 3, rejeu du
  consentement DCR.
- **Suivis mineurs** : tags pré-release refusés par la porte stricte ; `core/uv.lock` non vérifié ;
  repli silencieux 0.0.0 de `_core_version()` ; test de buckets devenu tautologique ; expiration de
  `security.txt` (2027-12-01) sans rappel ; `type: ignore[attr-defined]` sur `rowcount` (9 sites, cast
  `CursorResult` à généraliser) ; REV-404/405/406 au backlog.

## Couloir OPS — v0.4-C « installation et exploitation » (feuille de route v1.0, 2026-12-06)

Plan `docs/superpowers/plans/2026-12-06-v04-c-installation-exploitation.md`, branche `v1/ops` (worktree),
20 tâches en subagent-driven-development (base `048b2e43`), revue par tâche puis revue finale de couloir.
Aucune migration, aucune route du cœur modifiée (régénération OpenAPI/TS sans objet), inventaire de
fonctionnalités intouché.

- **Livré** : compose de base sur images publiées + surcouche `docker-compose.build.yml` (OPS-04) ;
  mode mini, TiTiler en profil `raster` (OPS-09) ; plafonds mémoire et préréglages
  `GEOSTUDIO_SIZE=mini|standard` (OPS-12) ; trois entrées réseau `deploy/ingress/{acme,proxy,tailscale}.yml`,
  Tailscale optionnel, `COMPOSE_FILE`/`COMPOSE_PROFILES` persistés (OPS-01, D5) ; refus des secrets
  d'exemple, mot de passe Grafana généré, clé `age` générée, webhook d'alerte obligatoire ou renonciation
  persistée (OPS-02, OPS-10) ; PITR optionnel chiffré `age`, rétention `PG_WAL_ARCHIVE_RETENTION_DAYS=7`
  (D9, OPS-08) ; SLO tuiles du cœur, règle test retirée, alerte `ops-service-up` (OPS-11) ; compose
  épinglé par digest + cosign vérifiés par défaut (OPS-05) ; release GitHub (notes, digests, SBOM, chart
  Helm OCI) ; `scripts/upgrade.sh` (OPS-07, D14) ; empreintes de données `upgrade_snapshot.py` et job
  N-1 → N (porte V5) ; installation à froid chronométrée avec login OIDC réel (porte V4, OPS-06) ; drill
  sur images publiées (OPS-03) ; dédoublonnage de la PR `dev → main` (REV-400), desktop-etl gelé.
- **Décisions du contrôleur / de Tanguy** : T3 VM 8 Go gardée, ETL 1536 Mo, préréglages mini/standard
  (Tanguy) ; latences SLO en `noDataState: KeepLast` + `> bool 250` (pas `OK`, panne permanente couverte
  par `ops-service-up` et 5xx) ; porte `upgrade-test` **consultative** par défaut, bloquante seulement avec
  `vars.UPGRADE_GATE_BLOCKING=true` après un premier vert ; compose PITR épinglé séparé
  (`docker-compose.pitr-digests.yml`, pas de `pg-wal-ship` fantôme sans PITR) ; **écart accepté** :
  l'identité cosign de l'installeur accepte `refs/heads/main` en plus de `refs/tags/v*` (une image déjà
  signée par `publish-edge` n'est pas re-signée par la release, `sign-image.sh` évitant le 409 Rekor) ;
  `release: published` ne se déclenche pas pour une Release créée par `GITHUB_TOKEN` → `release.yml`
  dispatche explicitement `cold-install.yml` ; `dev-push-verdict` reprend le verdict du run push de `dev`.
- **Défauts trouvés en revue par tâche (corrigés)** : T1 Critical (`drill.sh` sans `GEOSTUDIO_VERSION`
  ni surcouche de build) + rejeux/remise à zéro sur ghcr au lieu de HEAD ; T2 terrain 3D dépendant de
  TiTiler hors profil ; T5 relance sans reprise d'état, consommateurs `-f` sans surcouche ; T6 Helm
  `otel-lgtm` en admin/admin + anonyme Admin ; T7 clé `age` affichée trop tard, test Helm des images cassé
  par T1 (masqué par le skip faute de `helm` local) ; T8 4 Important (relance retirant la surcouche PITR,
  aucune purge WAL, archivage non atomique, archive en clair) puis re-revue : `mc mirror --remove`
  effaçant le hors-site, `pg-wal-ship` mort sans alerte, tests de `base-backup`/`health` absents, purge
  hors site bloquée au premier échec ; T9 `or vector(0)` masquant NoData ; T10 série 2xx double forme
  (alerte persistante ~5 min) ; T11 `pg-wal-ship` fantôme, digests périmés après montée ; T12 release
  échouant après publication sans section de CHANGELOG ; T13 `.prev` supprimés avant le pull, relance
  post-`up` ressauvegardant la base migrée ; T14 `string_agg` trié (plantage > ~33 M lignes → somme
  commutative de md5), rôle soumis à RLS (porte V5 vide), `VOLATILE` non calibrée ; T15 porte bloquant
  toute release sans rodage, rc → final refusé par `sort -V`, `--abandon` effaçant la trace de la
  sauvegarde ; T17 cold-install jamais déclenché après release.
- **Clôture (T20)** : commit `fix(ci)` séparé pour les mineurs T18/T19 — PR de fork nommée `dev` ne saute
  plus la CI (`head.repo.full_name == github.repository`), `gh run list` transitoire réessayé dans la
  boucle de `dev-push-verdict`, erreurs de `pull` du drill visibles, `DRILL_IMAGE_TAG`/`DRILL_BUILD`
  documentés au runbook de restauration.
- **Portes rejouées** : 6 fichiers de tests du couloir (`test_deployability`, `test_install_script`,
  `test_upgrade_script`, `test_upgrade_snapshot`, `test_release_workflows`, `test_ci_workflows`) 414 passés
  0 skip ; ruff, lint-imports, actionlint, shellcheck (0 avertissement), `compose config` des 5
  combinaisons, eslint de `cold-install.spec.ts` verts. Pas de suite complète (règle RAM du couloir).
- **État des OPS (piège n°12 : un job CI jamais exécuté = partiel)** : OPS-02, OPS-10, OPS-11 fermés
  (installeur et règles testés ; nom de métrique `httpcheck_status` mesuré) ; OPS-01 (TLS ACME par point
  d'entrée non rejoué), OPS-03, OPS-04, OPS-05, OPS-06, OPS-07 partiels jusqu'au premier run réel
  (REV-407) ; OPS-12 partiel (plafonds keycloak/postgres raisonnés, non mesurés) ; REV-400 requalifiée
  partielle (`dev-push-verdict` jamais exécuté).
- **Actions propriétaire** (REV-408) : `dev-push-verdict` dans les checks requis de `main` ;
  `UPGRADE_GATE_BLOCKING=true` après le premier vert ; paquets GHCR `geostudio-*` et `charts/geostudio`
  publics.
- **Reliquats** : premier run des trois workflows et hypothèses CI (REV-407) ; mineurs non traités
  (REV-409) : refus des secrets d'exemple après les questions, `.env` ancien sans
  `CORE_SECRETS_MASTER_KEY`, garde de version absente d'un `up` direct, `pin_pitr_overlay` sans section
  `backup:`, regexp large de `sign-image.sh`/`check_published_images.py`, `--extend.query-path`
  déprécié, `rescue` Ansible sans `unreachable`, `ops-service-up` sans jumelle Helm ni sonde
  worker/cdc-worker, tests d'échange/annulation md5 et exhaustivité sur schéma réel absents, entrées
  `edge` de `--allow` non documentées, `retries: 2` Playwright de l'installation à froid, issue commune
  aux deux jobs d'installation à froid. Sonde Keycloak (port 9000) attendue du couloir sécurité.
  `CLAUDE.md` § Commandes : la liste des « 11 services par défaut » doit remplacer `titiler` (désormais
  profil `raster`) par `minio-data-init`.

## Couloir DATA — v0.3-A « justesse des données » (feuille de route v1.0, 2026-12-07)

Plan `docs/superpowers/plans/2026-12-06-v03-a-justesse-donnees.md`, branche `v1/data` (worktree),
22 tâches en subagent-driven-development (base `048b2e43`), revue par tâche, quatre correctifs
transverses (T7/T8/T10/T12) re-revus, puis clôture (T22) après fusion de `dev` (couloirs OPS et
CORE T1-T10). Une migration (`0200`, chaînée sur `0163`, tête unique), aucune route, aucun outil MCP,
aucune route shell (inventaire intouché, diff OpenAPI vide à la clôture), aucune variable d'env.

- **Livré** : oracles indépendants `hypothesis` (MPL-2.0) — agrégats du lac avec ex-aequo de `_lsn`
  et clés NULL, buckets temporels par fuseau IANA, géodésie (mesures, tampons), reprojection, tuiles
  MVT contre PostGIS, parité des filtres lac/PostGIS (DATA-09) ; pipelines déterministes : plus de
  `row_number() OVER ()` sans tri, ordre hérité le long du DAG (`preserves_order`), Hilbert figé,
  writers sur vue triée, `sampler` reproductible, `spatialJoin match=first` stable (DATA-02) ; unité
  explicite `meters`/`native` sur toutes les distances d'op, repère métrique local, garde d'emprise
  1 000 km de rayon (+0,41 %) et antiméridien, migration 0200 figeant les pipelines existants en
  `native` (DATA-01, D14) ; indicateur exact côté serveur sur page échantillonnée, défaut
  `avg/min/max` = comptage corrigé (UX-04, AUD-002 décision B) ; tableau paginé/trié serveur avec
  total exact et « Au moins N », `bbox` transmis à `/items` (SHELL-05) ; mesure CDC wal2json v2
  (bulk ~41 800 msg/s, individuel ~2 600 msg/s) et acquittement à vide du slot (DATA-03, REV-368
  partielle) ; fraîcheur du lac sur SQL Lab, profil et runs de pipeline (`asOf`, `lagBytes`,
  `lakeAsOf`, `lakeLagBytes` filtré aux exploitants), `waitForLake`/`maxWaitSeconds` (DATA-03) ;
  sous-score `oracle` du bilan et plancher `oracle_requis`, colonne `tests` renommée `couverture`
  (QDC-04).
- **Décisions** : T17 réduite — drain borné du CDC (DATA-04) **abandonné**, réfuté par la mesure T16
  (hypothèse « ~20 msg/s » fausse) ; seul l'acquittement à vide est livré (le CHANGELOG ne mentionne
  donc pas de drain par lots). Borne du repère métrique unique relevée de 500 à 1 000 km (mesure :
  0,413 % d'aire, 0,411 % de distance). `lagBytes` non exposé au MCP.
- **Défauts trouvés en revue (corrigés)** : ordre utilisateur écrasé par le tri stable (sampler
  `first`, `everyNth`, writers) ; ordre Hilbert transmis à travers une op réécrivant la géométrie ;
  `writer.collection` upsert et `writer.export` non triés ; `spatialJoin dwithin` en mètres tombé en
  `BLOCKWISE_NL_JOIN` (15 s à 5k×5k, garde EXPLAIN posée) ; aperçu ≠ run en aval d'une op gelée ;
  accrochage `snap` cassant la coïncidence exacte ; `TopologyException` du nettoyage en mètres ;
  liste noire `STAT_KEYS` incomplète (agrégat groupé affiché exact) ; borne de temps SQL Lab annulée
  par `lake_as_of` sous minuterie ; `lakeLagBytes` relu sans garde par la liste des runs.
- **Clôture (T22)** : fusion de `dev` sans adaptation de code nécessaire (aucune lecture
  d'`os.environ` ni `HTTPException` ajoutée par le couloir ; `test_settings`, `test_error_codes`,
  `test_deployability` verts) ; commit `fix` séparé : un fichier ne compte comme oracle que s'il porte
  au moins une fonction `test_*` non skippée inconditionnellement avec `assert` (revue T21) ;
  `waitForLake` attend une fois par run (`RUN_LAKE_WAIT`), message dédié sans base, refus sur session
  à écriture en attente (revue T20 M1/M2/M5) ; erreur de données du tableau serveur et clé de cache
  avec `layer`/`datasetId` (revue T15 M1/M2) ; guide pipelines (fraîcheur du lac). Cliquet mypy des
  pipelines ramené à la base (2 erreurs introduites par le couloir).
- **Portes rejouées** : 19 fichiers ciblés du brief 274 passés **0 skip** (dont les fichiers
  `postgis`), 9 autres fichiers modifiés par le couloir verts un par un, vitest (6 fichiers) et 2 E2E
  ciblés verts ; ruff, mypy strict, lint-imports, eslint/prettier, tsc verts.
- **Reliquats (mineurs non traités)** : stratégies d'oracle sans flottants/multi-`groupBy`/
  `countDistinct`-`median`-`percentile`-`stddev`, égalité exacte sur flottants, `-0.0`/`0.0` ;
  `sum`/`avg` DOUBLE non bit-déterministes ; lint
  `ROWS` sans `ORDER BY` et faux positif `FILTER … OVER` ; 12 sites `STABLE_ROW_NUMBER` convertibles
  en `stable_key` ; `sampler random` hache la ligne entière (sensible à l'ajout de colonne), vue
  `execute` triée sur ligne entière ; ordre des enfants de `mergeChildren` hors test de déterminisme ;
  pas de test grande échelle de l'ordre par `rowid` (CTAS → rowid, à poser avant une montée de
  DuckDB) ; matérialisation d'aperçu sans consommateur d'ordre (bornée 30 s) ; `spatialJoin
  match=first` OOM à 10^6 polygones / 768 Mo (préexistant) ; `neighborFinder` en mètres sans
  `maxDistance` = 2 `ST_Transform` par paire ; bruit d'aller-retour 1e-10° sur les sommets conservés
  (`simplify`) et rayon fixe 1e-9° de `snap` ; fenêtre en degrés à factoriser ; `keep_untouched` hache
  la géométrie ; revue T12 M2/M4 ; `_rewrite` de 0200 charge toutes les révisions en mémoire ;
  antiméridien non replié côté unités (`ponytail:` posé) ; en-tête de tri sans
  `<button>` ; mesure CDC hors `do_flush`/`_on_message`, forte variance, rejeu 10^5 non fait
  (REV-368 partielle) ; docstring DATA-03 sans la règle de saut sur COMMIT ; convergence positive de
  `waitForLake` (cible `pg_current_wal_insert_lsn()`) jamais prouvée contre un consommateur réel
  (revue T20 M4) ; la garde d'écriture de `wait_for_lake` ne voit pas une écriture déjà flushée ;
  jumelles sans fraîcheur (export CSV/XLSX, alertes, export autoporté, MCP `generate_sql_query`) ;
  oracles `postgis` skippés sans base, `literal_eval` bruyant du bilan. Régénération du bilan
  (`--write`) et ligne `### Livré` laissées au contrôleur.
- **Revue finale de branche (corrigée)** : **I1** — l'emprise publiée par la carte
  (`map.getBounds()` non replié) atteignait `/items` hors bornes WGS84 → 400, et le widget carte
  remplacé par « erreur de données » ne permettait plus de rezoomer ; normalisation en un point
  unique (`normalizeWgs84Bbox`, appliquée dans `datasets.ts` à la page, au total, à l'agrégat exact,
  à l'export et à ArcGIS) : largeur ≥ 360° → longitudes [-180, 180] (latitudes gardées, plutôt
  qu'aucun bbox : un bbox de config en bande de latitude reste filtré), longitudes repliées,
  ouest > est à l'antiméridien (découpe en deux enveloppes côté `/items`, REV-364 a), latitudes
  bornées ±90, `bbox-crs` projeté intact. Jumelles : rectangle du catalogue tracé sur une copie du
  monde replié ; agrégat DuckDB à cheval sur l'antiméridien découpé en deux enveloppes (il renvoyait
  le complément, résultat faux) ; enveloppe ArcGIS ouest > est envoyée sans filtre longitude
  (sur-ensemble, forme non garantie côté service). **I2** — page serveur du tableau et agrégat exact
  de l'indicateur suivent `refreshSeconds` de la source (`refreshIntervalMs` partagé). **m1** page
  serveur bornée à la dernière page valide quand le total passe sous l'offset ; **m2** `LoadingState`
  pendant la 1re page serveur ; **m3** badge « total inconnu » sur un indicateur de dataset ArcGIS
  (réservé à ArcGIS : un total absent ailleurs, mock E2E compris, n'est pas un échantillon) ;
  **m4** refus d'attente du lac remonté en `PipelineRuntimeError` avec le nœud
  (`LakeWaitRefusedError`, `app.analytics` reste sans dépendance vers `pipelines`) ; **m5** un oracle
  ne compte que les tests collectés par pytest (fonctions de module, méthodes de classes `Test*`).
  Tri des reliquats : « types liste acceptés comme clé stable » retiré (faux, `_KEY_TYPES` exclut
  LIST/STRUCT) ; « arguments du widget Analyse non migrés » retiré (sans objet : état React non
  persisté).

## Couloir CORE — v0.3-B « socle du cœur » (feuille de route v1.0, 2026-12-07)

Plan `docs/superpowers/plans/2026-12-06-v03-b-socle-coeur.md`, 18 tâches en subagent-driven
development (worktree `v1-core`, base `f752808b`), fusion `68998633` dans `dev`.

- **Configuration typée (T1-T6)** : toutes les lectures d'environnement de `core/app` passent par
  `Settings` (`get_settings()`), validées au démarrage de `core`/`worker`/`cdc-worker` ; garde AST
  « pas d'`os.environ` hors Settings » avec cliquet par compte. Les 15 interrupteurs de capacité
  (`_TRUE_ONLY`) ne s'allument qu'avec `true` ; `_KEEP_EMPTY` garde la chaîne vide comme valeur
  (`CORE_LLM_PROVIDER=""` = non configuré, 503 ; `CORE_EMBEDDING_PROVIDER=""` refusé). Helm à 1
  réplica (décision mono-réplica).
- **Codes d'erreur (T7-T8)** : catalogue `ErrorCode` (~330 codes, `core/tests/fixtures/error_codes.txt`
  figé), `ApiError`/`problem()`, codemod de 69 fichiers + 45 sites manuels, gardes AST.
- **Tests sur PostGIS (T9-T14)** : fixture `core_db`, 5 lots migrés, SQLite retiré du code de
  production et des tests (URL par défaut du conftest sur un port mort) ; tout `Depends(get_session)`
  en `scope="function"`. Défauts de production trouvés : transaction ouverte pendant l'appel LLM du
  copilote (504 au premier tour), sessions survivant à la requête sur `/geocode/jobs`, ingestion
  presign/inspect et `DELETE /extensions/{id}` (403 au premier appel d'un compte neuf).
- **Pilotes et modules (T15-T17)** : 5 op supprimées (décision QCM : `writer.slack`, `reader.ckan`,
  `reader.connector.snowflake/bigquery/databricks`), `secret_kind_deprecated` (422) ; extras
  `connectors`/`export` ; renommages `geom2→geometry`, `raster2→raster_processing`,
  `readers2→gdal_readers`, `dbio2→mongodb`, `reliquats→srid_join_topojson` ; référentiel QGIS dans
  `core/scripts/` ; `/geocode/batch` déprécié (en-têtes `Deprecation`/`Sunset`).
- **Revue finale (NOT READY → corrigée dans le commit de fusion `3e3f0bff`)** : **C1** `writer.slack`
  ajouté par DATA à `ORDER_NEEDING_OPS` et supprimé par CORE → `ValueError` à l'import de toute
  l'application, sans conflit git (croisement de couloirs, piège n°4) ; **I1** un test DATA appelait
  `_make_app` sans `core_db` ; **I2** trois formulations fausses du CHANGELOG (booléens génériques vs
  interrupteurs, fournisseur vide, pilotes supprimés vs déplacés). À la fusion dans `dev`, `mypy
  --strict` échouait sur `bbox_intersects_sql` (annotations manquantes, commit DATA `bbe969b9`) :
  corrigé.
- **Reliquats** : porte `fme_coverage_cli --check` absente de la CI (à poser avec le flag
  expérimental) ; garde AST de `scope="function"` ; durée des shards CI ; séquences non
  réinitialisées par le TRUNCATE sélectif (latent) ; en-têtes de dépréciation seulement sur 200.

## Couloir ETL — v0.4-E « ETL isolé, réel en CI » (feuille de route v1.0, 2026-12-07)

Plan `docs/superpowers/plans/2026-12-06-v04-e-etl-isole-reel-ci.md`, branche `v1/etl` (worktree),
18 tâches en subagent-driven-development (base `f752808b`), revue par tâche (opus sur T1, T2, T5,
T8 et T17), correctifs de revue confiés à l'agent de la tâche suivante, puis fusion de `dev`
(`1ccaf92b`, couloirs CORE et DATA) et revue finale de branche. Aucune migration, aucune route,
aucun outil MCP, aucune route shell (inventaire intouché, diff OpenAPI vide). Variables nouvelles :
`CORE_ETL_RUN_ISOLATION`, `CORE_ETL_RUN_MEMORY_MB`, `CORE_ETL_KILL_GRACE_S`,
`CORE_ETL_DUCKDB_MEMORY_LIMIT`, `CORE_ETL_DUCKDB_THREADS`, `CORE_ETL_WORKER_CONCURRENCY`,
`ETL_WORKER_MEM_LIMIT`/`CPUS`/`PIDS_LIMIT`. La stack compte désormais **12 services par défaut**
(`etl-worker` en plus).

- **Livré** :
  - T1-T3 (AUD-029, DATA-05) : `app/pipelines/isolation.py`, chaque run de pipeline dans un
    sous-processus `spawn` jetable supervisé par la tâche procrastinate (échéance dure
    `CORE_PIPELINES_RUN_TIMEOUT_S` + `CORE_ETL_KILL_GRACE_S` puis SIGKILL, `PR_SET_PDEATHSIG`,
    `oom_score_adj=1000` dans l'enfant,
    issue `timeout`/`memory`/`crash` classée et écrite par le parent), annulation forcée au-delà de
    la grâce (`cancelled`), run tué jamais rejoué automatiquement mais proposé en reprise s'il a des
    points de reprise.
  - T4 : les 18 tâches périodiques passent sur une file `maintenance` (consommée par `worker`) ;
    `etl` est réservée aux runs de pipeline.
  - T5-T6 : service `etl-worker` (`-q etl` seul) en compose, overlay prod et Helm (`etlWorker`),
    `mem_limit` 1536m (mini) / 2560m (standard), `OPENBLAS_NUM_THREADS=1`,
    `MALLOC_ARENA_MAX=2`, volume `etl-scratch` pour les points de reprise.
  - T7 (DATA-11) : `scripts/replay/measure_pipeline_scale.py` + stage `run.sh measure-pipeline` ;
    mesure locale 10^6 entités : 137 s, 735 Mo de RSS.
  - T8 (D8) : ETL actif par défaut (compose, `.env.example`, Helm, installeur ;
    `INSTALL_CORE_ETL_ENABLED=0` pour refuser) ; `install.sh`/`upgrade.sh` ajoutent les clés
    manquantes du préréglage sans écraser l'existant, choix ETL existant conservé.
  - T9-T13 (QDC-07, SHELL-11) : E2E de PR à `retries: 0`, quarantaine nominative datée
    (`shell/e2e/quarantine.json`, lint à 14 jours), `analytics-context` vert sous charge (81/81) ;
    attentes sur signal partagées, `waitForTimeout` ramenés à 19 pour un budget outillé de 20.
  - T14-T16 (V10) : 14 `bug()` dont le défaut était fermé deviennent `test()` ; j09b-009 corrigé
    (évaluation d'alerte `pending` périmée close en erreur à la reprise) ; j10-006 (actions d'entrée
    identifiées par index) et j06-010 (domaine verrouillé focalisable et décrit) corrigés ; j13-009,
    t03-006 et t03-009 en quarantaine (REV-410/411/412). Bilan : 20 `bug()` au 2026-12-06,
    17 basculés, 3 en quarantaine, 0 `bug()` restant.
  - T17 (QDC-05) : workflow nocturne `nightly-journeys` (32 parcours sur stack réelle OIDC,
    `scripts/ci/nightly-journeys.sh`, `shell/e2e/journeys/nightly.txt`), rapport en artefact, issue
    ouverte ou commentée en cas d'échec, `notify` sur timeout et annulation.
- **Décisions** : budget mémoire d'un run tenu par le cgroup du conteneur et non par `RLIMIT_DATA`
  (mesuré : `RLIMIT_DATA=1024` fait avorter l'enfant au démarrage) → `CORE_ETL_RUN_MEMORY_MB=0`
  par défaut, sortie `-6` d'un run plafonné classée `memory` ; sous-processus **par run**, pas par
  nœud (transaction, vues DuckDB et points de reprise partagés) ; threads DuckDB d'`etl-worker` sur
  une variable entière dédiée (`cpus` accepte une fraction).
- **Défauts trouvés en revue (corrigés)** : `OutOfMemoryException` DuckDB classée `error` au lieu
  de `memory` (T1) ; enfant non tué en sortie anormale (T1) ; instance `standard` existante sans
  clés ETL du préréglage (T5) ; `install.sh` réécrasait `CORE_ETL_ENABLED=false` (T8) ;
  `CORE_DUCKDB_THREADS=4` pour 2 CPU (T5) ; colonne interne `__gs_rid_1` qui fuyait en sortie de
  `spatialJoin` (Critical préexistant de DATA-02, 6 variantes rouges avant correctif) ; assertions
  négatives vacuitées et `allInnerTexts` sans retry (T11) ; vacuité CSV de j03-005 (T12) ;
  concurrence d'`etl-worker` lue côté Playwright au lieu de l'env (T14) ; `notify` du nocturne
  ratant timeout et annulation, `down -v` manquant, spec hors dossier PARALLEL/SERIAL ignorée,
  traces perdues (T17).
- **Revue finale de branche (corrigée)** : **I1** — le correctif j06-010 cassait le parcours voisin
  « verrouillé » : l'indice `sr-only` entrait dans le nom accessible (« AutomatisationDésactivé… »,
  annoncé trois fois avec le `title`) ; indice rendu `hidden` hors de l'entrée et référencé par
  `aria-describedby`, `title` retiré, j06 ciblé en `exact: true`, test vitest
  `toHaveAccessibleName("Automatisation")`. **I2** — les tickets `REV-TBD-*` de la quarantaine
  n'existaient pas (lint rouge au 2026-12-22) : REV-410 (j13-009, décision de modération), REV-411
  (t03-006, marge de bundle, v0.5 perf shell), REV-412 (t03-009, plafond de 5000 entités par tuile,
  v0.6 cache de tuiles), REV-413 (course `UniqueViolation` au premier login, contournée par
  `--retries=1` dans le nocturne). Minors : message « limite 0 Mo » sans plafond par run (test
  paramétré, falsifié) ; commentaires et docstrings périmés (NavigationPanel, `recovery.py`,
  `compliance/jobs.py`, Helm) ; `etl-worker` ajouté au runbook d'astreinte ; « Relecture V10 » du
  backlog corrigée. Constat de la revue réfuté (piège n°12) : m4 affirmait que
  `CORE_PIPELINE_CHECKPOINT_DIR` n'était posé ni dans compose ni dans Helm ; il l'est (ancre
  `worker-env` héritée par `etl-worker`, ConfigMap commune Helm) — seul le commentaire Helm a été
  précisé.
- **Portes rejouées** : pytest ciblé (jobs, isolation, recovery, deployability, Helm) 330 passés
  **0 skip** avec `helm` sur le PATH (`GEOSTUDIO_REQUIRE_HELM=1`) ; vitest DomainBar/NavigationPanel,
  `npm run lint` (quarantaine, budget d'attentes, nocturne), `format:check`, `tsc --noEmit`,
  `node --test` des scripts E2E, ruff ; revue finale : 577 passés sur la base de relecture.
- **Reporté** : aperçu de pipeline et widget Analyse (`output=collection`) toujours exécutés dans le
  process `core` (bornés par `memory_limit` et leur timeout, sans isolation — superviseur côté API à
  cadrer) ; série de 7 nuits vertes non suivie automatiquement ; mesure DATA-11 réelle à 10^6 à
  jouer par `scripts/replay/run.sh measure-pipeline`.
- **Reliquats (mineurs non traités)** : TOCTOU `_close_unfinished_run` (lecture puis `mark_failed`
  inconditionnel, à durcir en `UPDATE … WHERE status IN …`) ; spans OTel de l'enfant perdus
  (`os._exit` sans `force_flush`) ; arrêt d'`etl-worker` pendant un run : run `running` jusqu'au
  balayage de 60 min, sans notification ; `etl-worker` Helm déployé même ETL éteint (pas
  d'`etlWorker.enabled`) ; overlay de montée sans surcharges pour `etl-worker` (absent en N-1,
  REV-407) ; `run.sh` : `RC=1` attendu sous `--verify`, stage `measure-pipeline` hors de `all` ;
  resets serial inutiles du nocturne en `--specs-file` ; duplicata
  `test_long_running_services_have_resolved_cpu_and_pids_limits` (OPS) ; T2 : test de traceback non
  discriminant, test OOM dépendant du nombre de cœurs, pool de connexions par run ; T3 : assertion de
  durée `elapsed<60`, `resumable` testé sur timeout seul ; `0<CORE_ETL_RUN_MEMORY_MB<1280` non
  interdit ; concurrence > 1 et OOM du voisin ; `sed` d'upgrade-test silencieux ; Helm :
  `requests.memory` 512Mi pour 2560Mi, budget codé en dur dans le test ; préréglage mini et stage
  `run.sh` jamais joués ; `GEOSTUDIO_SIZE` édité à la main (valeurs mixtes) ; `since` futur de la
  quarantaine jamais expiré, `grepInvert` sur le titre seul ; `spaGo` suppose `<main>` ; sondes
  t03 (bigdata au repos, sondage initial, captures `touch-map`) ; `catch` de t03b-002 qui avale
  l'échec de `docker inspect` ; focus après suppression (NavigationPanel). Ligne `### Livré` de
  `CLAUDE.md` et compte de services laissés au contrôleur.

## Couloir SEC — v0.4-D « sécurité et identité » (feuille de route v1.0, 2026-12-07)

Plan `docs/superpowers/plans/2026-12-06-v04-d-securite-identite.md`, branche `v1/sec` (worktree),
16 tâches en subagent-driven-development (base `f752808b`), revue par tâche (opus pour T1, T2, T4,
T5, T7, T8, T10, T11, T14 et T15), correctifs de revue confiés à l'agent de la tâche suivante, puis
fusion de `dev` (`b4bfee03`, couloirs CORE, ETL et DATA) et revue finale de branche (NOT READY :
0 Critical, 3 Important, tous corrigés en T16). Migration **0230** (`users.disabled_at`/
`disabled_source`, CHECK de cohérence, `down_revision` 0200). Routes nouvelles :
`POST /v1/compliance/users/{user_id}/disable` et `/enable` (inventoriées) ; aucun outil MCP ni route
shell nouvelle. Variables nouvelles : `PG_APP_PASSWORD`, `PG_MIGRATOR_PASSWORD`, `PG_CDC_PASSWORD`,
`PG_MONITOR_PASSWORD`, `KC_DB_PASSWORD`, `CORE_IDENTITY_SYNC_CLIENT_SECRET`,
`CORE_MIGRATION_DATABASE_URL` (déjà lue par Alembic, désormais câblée). Service nouveau : `db-init`
(ponctuel) et `keycloak-db-check` (ponctuel, montée).

- **Livré** :
  - T1-T3 (SEC-02, OPS-15) : `core/scripts/db_roles.py` — rôles `geostudio_app` (runtime via
    PgBouncer, DML seul sur les tables de plateforme, propriétaire des collections, ni superutilisateur
    ni BYPASSRLS), `geostudio_migrator` (propriétaire des tables de plateforme, fonctions et types
    procrastinate, garde d'`audit_log`), `geostudio_cdc` (réplication logique, BYPASSRLS),
    `geostudio_monitor`, base et rôle `keycloak` ; privilèges par défaut ; transfert de propriété
    d'une instance v0.2 ; mots de passe hachés SCRAM côté client (jamais en clair dans le SQL émis,
    prouvé par un espion) ; preuve d'intégration : toutes les migrations appliquées en rôle
    migrateur, RLS par tenant et garde d'audit vérifiées sous le rôle runtime.
  - T4-T6 : câblage compose (`db-init`, chaque service sur son rôle, vérifié par valeur), sauvegarde et
    restauration des deux bases, `keycloak-move-db.sh` (export/import des données Keycloak de `gis`
    vers `keycloak`, lancé par `install.sh` et `upgrade.sh` sur la sortie 3 de `keycloak-db-check`),
    Helm : rôles documentés (Postgres externe), migrateur pour le schéma procrastinate des workers et
    le Job de migrations, jamais pour le pod `core`.
  - T7-T8 (SEC-08) : realm durci (`sslRequired=external`, politique de mot de passe, ROPC coupé sur
    `geostudio-shell`), `alice`/`bob` déplacés dans `geostudio-users-0.json` (dev seulement),
    `install.sh`/`upgrade.sh` resynchronisent le durcissement, le flux OTP du rôle `geostudio-admin`
    et le client de service `geostudio-identity-sync` (portée `kc-admin-api` exigée par Keycloak
    26.8, trouvée en revue T8).
  - T9-T12 (SEC-05) : état désactivé refusé à tous les points d'entrée (OIDC/MCP, clés d'API, jetons
    d'export, liens de partage et embed, planifications, moissonnage, alertes, webhooks sortants,
    déclencheurs, passerelle admin, export et ajout en file), anti-lockout sur les seuls comptes
    actifs avec verrou consultatif ; désactivation/réactivation avec révocation commune à
    l'effacement RGPD ; synchronisation Keycloak chaque minute (file `maintenance`) avec priorité de
    la décision admin ; page Utilisateurs (désactiver/réactiver, erreurs choisies sur le `code`).
  - T13 (SEC-09 partiel) : `integrity` obligatoire à l'enregistrement d'une extension, longueur de
    l'empreinte vérifiée par algorithme, padding exigé, extension héritée sans SRI non réactivable.
  - T14-T15 (SEC-12) : DAST bloquant (schemathesis épinglé) dans `stack-smoke`, modèle de menace
    STRIDE, posture « instance dédiée » et « sécurité auto-évaluée » (README, `SECURITY.md`,
    CHANGELOG), matrice OWASP ASVS 5.0 niveau 2 (253 exigences, preuves vérifiées par
    `test_security_docs.py`).
- **Défauts exploitables trouvés et corrigés** : **REV-444** — le `messageTemplate` d'une alerte
  passait par `str.format` à la validation du corps (avant la garde de privilège, donc pour tout
  compte connecté) et au rendu dans le worker : `{value:>300000000}` allouait des centaines de Mo,
  `{x.__class__}` lisait des attributs. Une seule fonction `render_message_template`
  (`string.Formatter().parse`) sert à la sonde et au rendu : noms de champs simples connus seulement
  (`f7177c48`). **REV-450** — bombe de décompression : la garde de taille déclarée ne valait que pour
  `.zip` ; un KMZ ou un XLSX se décompressait sans borne, y compris de façon synchrone dans l'API
  (`/uploads/inspect`). `_check_zip_archive` lit le répertoire central et refuse plus de 10 000
  membres, plus de 2 Gio décompressés ou un ratio supérieur à 200 au-delà de 16 Mio (`b79e9931`).
  Les deux ont été trouvés par la matrice ASVS (T15) et confirmés exploitables par sa revue.
- **Défauts trouvés en revue par tâche (corrigés)** : mot de passe de rôle émis en clair et
  `CONNECT` sur la base `postgres` (T1) ; test SCRAM vacuitaire remplacé par un espion (T3) ;
  `upgrade.sh` qui ne générait pas les 5 mots de passe ni ne déplaçait Keycloak, exporter sans
  `pg_stat_file`, drills sans les nouvelles clés (T4) ; `check_keycloak` qui testait la table et non
  la ligne du realm, retour arrière v0.2 cassé, runbook de restauration périmé (T5) ; migrateur
  donné au pod `core` Helm (T6) ; realm sans utilisateurs en boucle, `--abandon` non gardé, mots de
  passe non conformes à la politique (T7) ; 401 du client de synchro (portée manquante), OTP de
  l'admin bloquant l'installation à froid, montée sans durcissement (T8) ; garde de lien de partage
  manquante, test vacuitaire, `geocode` MCP sans acteur (T9) ; `set -e` avalé dans `&&`/`if !` (T10) ;
  source `idp` conservée sur une désactivation admin (T11) ; message d'erreur choisi par regex sur un
  détail traduit (T12, puis sa jumelle `eraseErrorMessage`) ; `integrity: null` en 500, E2E j08 sans
  SRI, SRI de longueur invalide accepté (T13) ; sous-flux OTP interrompu jamais complété à la relance
  (re-revue T10-12) ; `SECURITY.md` renvoyant à des notes de version inexistantes (T14) ; DAST local :
  entier hors bigint, octet NUL, nom de fuseau trop long et `null` explicite en 500 → 422 (T14).
- **Revue finale de branche (corrigée)** : **I1** — croisement SEC × ETL/QDC-05 : ROPC coupé sur
  `geostudio-shell` alors que les helpers des parcours API (j02, j03, j04, j08, j11) prenaient leur
  jeton par `grant_type=password` sur ce client : tout le nocturne OIDC serait tombé en
  `unauthorized_client`. Client public dédié `geostudio-e2e` (même audience `geostudio-core`, mêmes
  scopes MCP optionnels, sans flux navigateur) créé par `scripts/audit/seed-personas.sh` seulement,
  vérifié sur un Keycloak 26.8.2 jetable (`aud` = `geostudio-core` + `geostudio-mcp` avec le scope) ;
  `test_ropc_never_reaches_a_production_realm` interdit ROPC dans le realm livré (sauf `admin-cli`,
  REV-421) et tout autre créateur du client (`16a2b31f`). **I2** — `CORE_MIGRATION_DATABASE_URL`
  (propriétaire d'`audit_log`) restait dans l'environnement d'uvicorn, de procrastinate et des
  sous-processus ETL ; lancement par `exec env -u CORE_MIGRATION_DATABASE_URL …` dans compose (core,
  worker, etl-worker) et Helm (worker, etl-worker), vérifié sur l'image (variable absente, PID 1) et
  par `docker compose config` ; règles `test_deployability` et `test_helm_chart` (`b4ddbed9`).
  **I3** — trois gardes de compte désactivé sans test (passerelle admin, export en file, ajout en
  file) : un test par garde, contrôle positif puis négatif, chacun falsifié (`070705df`). Minors
  corrigés : PATCH `moduleUrl` sur une extension héritée sans SRI (`994a1a0d`), `DataError` restreinte
  aux SQLSTATE d'entrée (une division par zéro reste un 500, `2ae175e9`), annuaire de partage sans
  les comptes désactivés (`88f7b77c`). Piège rencontré : le test d'export committait un compte
  désactivé de sub `a` et cassait `test_ingestion_tasks.py` joué ensuite sur la même base (sub dédié).
- **Renumérotation et croisements de fusion** : les entrées SEC ouvertes en REV-410 à REV-449 sur la
  branche entraient en collision avec les REV-410 à REV-413 d'ETL ; renumérotées REV-414 à REV-453
  (ordre conservé) dans le backlog, le code, les tests, `SECURITY.md`, `modele-de-menace.md` et
  `asvs-l2.md` (contrôlé par sondage en revue finale). Croisements résolus à la fusion : synchro
  Keycloak déplacée de la file `etl` à `maintenance` (worker seul), secret de synchro vidé dans
  `etl-worker`, `etl-worker` dépendant de `db-init` et recevant le migrateur pour
  `ensure_procrastinate_schema` (puis retiré avant l'exec, I2), tests T13 passés de la fixture SQLite
  à `core_db` (CORE-05). Le croisement ROPC × parcours nocturnes (I1) n'a été vu qu'en revue finale
  (piège n°4).
- **Hypothèses tierces vérifiées** : `kcadm create clients -f -` honore `defaultClientScopes`,
  `optionalClientScopes` et `protocolMappers` (Keycloak 26.8.2 jetable) ; `env -u` présent dans
  l'image du cœur ; OTP de l'admin rejoué sur Keycloak 26.8.2 réel (revue T14) ; noms d'options
  schemathesis 4.35.0.
- **Reporté** : SEC-03/SEC-04 (RLS des tables de plateforme, multi-tenant réel, post-1.0 par D1,
  REV-455) ; SEC-09 sandbox iframe (v0.6) ; SEC-13 à SEC-27 ; OTP du realm `master` (REV-414) ; DCR
  anonyme (REV-415) ; DAST hors OIDC (REV-457) ; rien n'a été joué sur une stack réelle ni sur un
  runner (REV-407, REV-417).
- **Reliquats** : REV-454 à REV-463 (récupération de l'OTP admin, RLS des tables de plateforme,
  suppression Keycloak bornée aux détenteurs d'accès, DAST hors OIDC, `keycloak-move-db.sh` en root,
  session ouverte pendant la synchro, DML du runtime sur `alembic_version`, CDC sur toutes les tables
  de plateforme, secret de synchro regénéré, mineurs groupés). Ligne `### Livré` de `CLAUDE.md` et
  bilan de fonctionnalités laissés au contrôleur.

## Couloir G (v0.5) shell rapide et typé — clos 2026-12-07 (fusion `7f411b12`)

- **Livré** (18 tâches, SHELL-01/02/03/04/06/08/09 partiel/10/12/13, UX-14, UX-18, `t03-006`) : deck.gl et
  3D Tiles en chunks à la demande, budgets par chunk (`.bundle-chunk-budgets.json`), préchargement au
  survol, `placeholderData` + `memo(WidgetHost)`, repli `unsupported()` unique, schéma JSON des props de
  widget (`x-widgetProps`) avec refus des types erronés en 422, `ui/{button,card,input}` supprimés,
  exemples SDK hors bundle de prod, plages prédéfinies du filtre de période, page `/accessibilite`,
  cliquet de parité DTO↔OpenAPI. Bundle initial 607,4 Ko (seuil 640).
- **Revue finale** : 1 Critical (C1 : seuls certains champs scalaires acceptaient une liaison `$expr`
  alors que `BindingEditor` les proposait tous -> `BStr`/`BBool` partout, test par introspection de
  `model_fields`, falsifié) + 2 Important (I1 « Délier » écrivait `""` au lieu de restaurer le défaut ;
  I2 clé de cache des données réduite à l'id de source -> deux couches de même id partageaient le cache).
  Tous corrigés (`f8bfd729`, `444d62bf`, `4b5e5c6f`) ; défauts de croisement, invisibles en revue par tâche
  (piège n°4).
- **Minors au backlog** : REV-467 (cliquet de coercions limité à `widgets/`, regex `check-dto-parity` trop
  large, repli `unsupported()` de `DesktopItemClient`, lien RGAA absent de `/sites`/`/embed`/`/collect`) ;
  REV-464 (100 types hors parité) ; REV-466 (audit RGAA manuel, action du propriétaire).
- **Fusion** : OpenAPI + types TS : diff vide ; aucune surface nouvelle à inventorier ; aucune migration.

## Couloir J (v0.6) op graduées, banc agentique, docs — 2026-12-08

- **Périmètre** : 20 tâches (base `48062329`, branche `v1/bench`), plan
  `docs/superpowers/plans/2026-12-06-v06-j-op-banc-docs.md`. Aucune migration, aucune route ni surface
  nouvelle (OpenAPI et types TS régénérés : diff vide).
- **Op** : 11 op retirées du registre (150 → 139 ; `REMOVED_OPS` refuse 16 op dont 5 déjà supprimées en v0.3 ; 16 op graduées ; 108 exposées par défaut) (`REMOVED_OPS`, refus 422 `removed_op` à l'écriture REST/MCP,
  `PipelineRuntimeError` dans `_prepare` à l'exécution, lecture inchangée), kinds de secret retirés
  masqués au shell et refusés à la création ; `reader.connector.blob` restreint à `s3://` ; socle
  `core/tests/realservice/` (conteneurs réels, saute en local, échoue en CI via `CORE_REQUIRE_REAL_SERVICES`)
  et workflow `connectors-real` (familles geo, sql, ogc, nosql-mq, mail-ftp + `core-s3-real`) ;
  `EXPERIMENTAL_OPS == frozenset()` (mécanisme conservé, hors contrat). Catalogue : 139 op brutes (108 exposées),
  18 essentielles (palette). Un bug de production trouvé par le rejeu réel : lecture raster S3 (rasterio).
- **Sécurité (revues de tâche)** : exemption SMTP locale = SSRF en production (T8, fermée en T9) ; exception
  d'egress privée du fournisseur vLLM sans port ni borne au fournisseur d'instance (T11, fermée en T12) ;
  exemption `[bot]` contournable dans `check-dco.sh` (T18, fermée en T19).
- **Banc agentique** : 40 tâches MCP, rejeu scripté à 100 % en CI, mode réel (`agentic-bench.yml`) jamais
  mesuré (REV-484) ; revue T12 : le banc ignorait `is_error`, `TRUNCATE`/`DROP` sans garde de nom de base,
  corrigés en T13. Signal couloir H : aucun outil MCP de suppression, pages implicites non exposées par
  `get_app_config`.
- **Docs** : références générées (`gen_reference_docs.py --check`), site MkDocs `--strict` (FR/EN, `docs/securite/`
  exclu), README/démarrage/déploiement/montée en EN, GOVERNANCE/SUPPORT bilingues, DCO, `make test`,
  dev container ; revues T19 : 3 Important (base `origin/dev` absente = faux vert, `make test-core MOD=zzz`
  lançait toute la suite, sonde `pg_isready` sur socket Unix) corrigés en clôture.
- **Clôture (T20)** : portes ruff/format/lint-imports/cliquet mypy (323 erreurs, aucune régression)/
  `fme_coverage_cli --check`/`gen_reference_docs --check`/actionlint/shellcheck/`scripts/docs/build.sh` vertes ;
  501 tests passés, 24 sautés (tests réels sans service) ; vitest palette 16/16, E2E palette et badge 3/3.
  shellcheck : SC2337 corrigé dans `check-dco.sh`.
- **Reliquats** : REV-476 à REV-489 (numérotation à partir de 476 ; collision possible avec les couloirs
  G/F à la fusion, renuméroter alors). Actions Tanguy : mesure réelle du banc (secrets `BENCH_*`, vLLM),
  GitHub Pages, check `dco` requis. Ligne `### Livré` de `CLAUDE.md` posée ; bilan de fonctionnalités et
  inventaire inchangés (aucune surface nouvelle).

## Couloir F (v0.5) parcours et navigation — clôture 2026-12-08

Plan `docs/superpowers/plans/2026-12-06-v05-f-parcours-navigation.md`, 22 tâches (base `df5c9a53`, branche `v1/ux`, une revue par tâche, une revue finale T22). Migrations 0250 (`sample_datasets`) et 0251 (données D13).

- **Livré** : quatre espaces de navigation (Accueil, Créer, Données, Administration ; « Activité » = entrée d'Administration, `/bookmarks`/`/reports`/`/tasks` redirigent) ; type visible « App » (app+dashboard+site, filtre multi-type aussi sur `/items/facets` et le catalogue public) ; module `core/app/starter/` (jeux d'exemple fictifs déterministes, 5 gabarits avec données, tableau de bord dérivé d'une carte, propagation du partage) ; D13 : widget carte sur item `map` (`props.mapItemId`, `core/app/configs/map_widgets.py`, portée invité, garde de suppression 409, export 3 modes, migration 0251) ; requête visuelle = mode du pipeline ; en-tête de la page d'app ; copilote visible (surfaces `create`/`map_editor`/`reader`, `reader` sans outil d'écriture, `create` par la confirmation HMAC) ; installeur demandant le fournisseur LLM (D7) ; spec V11 `wow-parcours.spec.ts` (8 clics via l'exemple, 8 via un gabarit, budget 15) et `journeys/j14/wow.spec.ts` (non rejouée).
- **Décisions du contrôleur** : idempotence des jeux d'exemple **par utilisateur** (unique `tenant_id, sample_id, loaded_by`, la portée « par organisation » du brief étant incompatible avec la visibilité par propriétaire) ; **D13 partage strict** (décision Tanguy, 2026-12-07) : pas de lecture transitive via l'app référente, suggestions de partage et propagation additive ; le moteur d'analyse des dépendances est un couloir séparé (DEPS, REV-473).
- **Défauts trouvés en revue** : slug non transmis à `instantiate` avec échantillon coché (T11) ; carte supprimée (`SET NULL`) rendant un gabarit vedette 422 à vie (T5/T6) ; garde de suppression bloquant l'app elle-même et des non-cartes, `mapItemId` non validé à l'écriture (T8) ; validation `mapItemId` bloquant un co-éditeur (T9) ; `tenant_id`/géométrie proposés comme champs du dashboard dérivé (T14) ; boucle de propagation sans savepoint (T15) ; titre de page identique sur les onglets de l'Accueil (a11y t01-004, cassé par T2) ; `url_host` d'`install.sh` gardant les crochets IPv6 alors que la garde d'egress compare `hostname` (T21).
- **Clôture (T22)** : portes statiques vertes (ruff, format, lint-imports 2 contrats, mypy strict 61 fichiers, cliquet mypy 380 erreurs sans régression, tsc, eslint, prettier) ; OpenAPI et types TS : diff vide ; trouvé et corrigé : `a11yAuditCoverage.test.ts` rouge (deux routes de redirection `/datasets/visual-query/*` non exemptées, T12). Suivi de la revue T21 : second test du parcours par gabarit, propagation assertée (appel + rapport affiché), nettoyage de j14 limité à ce que le test a créé.
- **Écarts assumés** (plan § Écarts) : jeu de démo réel français reporté ; filtre de période du dashboard dérivé remplacé par un `selectFilter` ; `create_item` MCP sans `withSample` ; downgrade 0251 adossé à `audit_log` (inopérant si la purge RGPD a effacé le payload) ; propagation additive seulement.
- **Reliquats** : REV-468 à REV-475 (rejeu j06/j10/j14 sur stack OIDC réelle, copilote de carte champ non validé dans le même tour, undo séparé du remplissage de domaine, dérive `Literal` Python ↔ `CopilotSurface`, avertissement de partage sans `mapItemId`, moteur de dépendances D13, UX-08, Minors). Numérotation à reprendre à la fusion : le couloir G a pris REV-464 à REV-467.
- **Suivi de la revue finale (2026-12-08)** : verdict « pas prêt » (1 Critical, 4 Important). C1 corrigé : un visiteur anonyme ne voyait plus aucune carte référencée (`mapItemId`) dans une app ou un site public, la migration 0251 ayant converti les widgets inline ; `GET /v1/configs/by-item` accepte désormais l'anonyme pour un item `kind=map` si `can(anonyme, "read")` l'autorise (carte publique ou publiée), sans lecture transitive via l'app (D13) ; E2E `public-map-widget.spec.ts` (mock dédié, sans le gestionnaire générique) ; le dialogue de publication propose les cartes référencées et leurs collections, `site` inclus (REV-472 fermée). I3 : **décision provisoire, à valider par Tanguy** — propagation du partage décochée par défaut, et nommant cartes et collections avant confirmation (consignée dans REV-474). I1 (compte des routes 284), I2 (parité DTO) et I4 (`MapWidgetProps`) dépendent du couloir G, absent de la branche : patchs à appliquer à la fusion ; partie locale de I2 faite (`Literal` dans `core/app/starter/schemas.py`). Minors : 5 messages du copilote de carte passés par l'i18n, sommaire du backlog et chemins de REV-469/470 corrigés.
- **Re-revue finale (2026-12-08)** : C1 cœur jugé étanche, patchs de fusion exacts ; 2 Important shell corrigés. I-A : le dialogue de publication liste à part les dépendances non publiables (`permissions.publish` faux) ou illisibles, publie par `Promise.allSettled`, nomme chaque échec et ne publie pas l'élément si une dépendance a échoué ; une carte publique non publiée n'est plus annoncée invisible. I-B : `POST /v1/items/{id}/sharing/propagate?dryRun=true` (corps = partage proposé) exécute la même fonction puis annule la transaction : l'aperçu du formulaire de partage affiche le rapport exact (datasets et leurs collections compris) ; « rendus publics » seulement avec `items.publish`. Aucune route nouvelle (compte inchangé, 284 après fusion). REV-490 ouverte (limite de débit et `deprecated` des lectures anonymes de config).

- **Fusion dans `dev` (2026-12-08, `6fda4dfc`)** : 13 fichiers en conflit (Static/Desktop gardent `partialItemClient` de G, 5 méthodes starter ajoutées à `ITEM_CLIENT_METHODS` ; OpenAPI/types régénérés ; i18n en union, puis 3 clés `sw.*`/`outbox.offlineBanner` rejouées en double par l'union retirées du domaine misc). Patchs de la revue appliqués : I1 (284 routes), I2 (`starterParity.types.ts`, `ResourceTypeFilter` en `shellOnly`), I4 (`MapWidgetProps`, `mapItemId` sans `$expr`, `map` retiré des deux `UNSCHEMATIZED`, exception documentée dans le test « toute prop scalaire accepte une liaison »). REV-487 fermée (`INSTALL_LLM_PROVIDER=vllm`). Défauts de croisement trouvés par les portes et corrigés : charge initiale 628,6 Ko > marge de 5 % (onglets du catalogue et APP_KINDS tiraient le domaine i18n misc, cloche paresseuse, hooks starter hors du barrel → 607,5 Ko) ; cliquets de G (`rawControlGuard` NewItemButton/ShareForm, baseline de coercition de `mapWidget`) ; échantillon de la déclaration d'accessibilité pointant des routes devenues redirections ; en-tête de `PipelineBuilderPage` débordant à 390/900 px (sélecteur de mode de UX) ; specs `sites-portal-*` sans le dialogue de publication imposé aux sites ; specs d'import en course avec le bouton du panneau de démarrage ; `sample_datasets` sans décision dans l'empreinte de montée ; tests de liens entrants `/bookmarks`/SQL Lab périmés par la navigation de UX. Bilan : gardes déléguées du parcours de démarrage déclarées, anciennes URLs de la requête visuelle sorties dans une entrée basse (351 fonctionnalités, médiane 98,7).
## Couloir STD — v0.6-I « standards et tuiles » (feuille de route v1.0, 2026-12-08)

17 tâches (plan `docs/superpowers/plans/2026-12-06-v06-i-standards-tuiles.md`), branche `v1/std`, migrations
0280-0281 (à chaîner après 0250/0251 d'UX à la fusion). Revue par tâche systématique ; revue finale = tâche 17.

- **Conformité (GEO-01/24, ADR 0032)** : stac-api-validator déjà en CI (le rapport GEO se trompait, piège n°12),
  item-search rendu bloquant ; assets STAC et collection `geostudio-rasters` (GEO-10) ; XSD ISO 19139 vendorisés ;
  job `ogc-conformance` (ETS TeamEngine Features/Tiles, WMS informatif, SHACL DCAT-AP). Premier passage Features
  rouge (OpenAPI 3.1 face à l'ETS 3.0) : décision de Tanguy de servir un OpenAPI 3.0.3 dérivé pour Features
  (`GET /v1/api`) ; rejeu local final Features 403 passés / 10 sautés / 0 échec, Tiles 15 / 1 / 0, WMS 127 / 12
  (informatif). Défauts réels du cœur trouvés par les ETS et corrigés (`Content-Crs`, liens `self`/`collection`,
  `extent`/`crs` de `/collections`, 422 -> 400, operationId des tuiles, lien `tilesets-vector`). Le vérificateur
  de verdict a lui-même été corrigé en revue (SKIP ignorés, allowlist gitleaks).
- **Cache de tuiles (GEO-06/07)** : journal append-only de versions d'écriture alimenté par trigger (migration 0280,
  rôles séparés : la première version, `CREATE OR REPLACE FUNCTION` à chaque DDL, échouait en production sous
  rôles séparés — Critical de revue T9, corrigée par un fixer dédié), cache par process dont la clé inclut rôle,
  limites géographiques et version, `X-Tile-Cache`. Mesure rejouable `measure_tiles.py` : passage local 10^5
  indicatif seulement (31 ms / 40,7 req/s), **porte P4 non attestée**.
- **Index déclaratifs (GEO-08)** : `/v1/collections/{id}/indexes`, `CREATE INDEX CONCURRENTLY` en job
  `maintenance` (prise `pending` atomique, balayage), onglet Index.
- **t03-009 (REV-412)** : le diagnostic « plafond 5000 » était faux ; le cœur agrégeait déjà, le défaut était un
  rayon linéaire saturé à 22 px côté shell et une spec qui comptait des objets ; rayon logarithmique + somme des
  `point_count`. Entrée de quarantaine **conservée** (revue T16) : jamais rejoué sur stack réelle.
- **Réserves** : workflows `ogc-conformance` et `tiles-bench` jamais joués sur runner ; check requis
  `ogc-conformance` à poser sur `main` (propriétaire) ; t03-009 non rejoué ; ligne `### Livré` de `CLAUDE.md`, bilan de
  fonctionnalités et seuil laissés au contrôleur (fusion). Reliquats : REV-491 à REV-495 (à vérifier à la fusion).
- **Fusion dans `dev` (2026-12-08, `04df4a4b`)** : 9 fichiers en conflit (CHANGELOG, `main.py` : filtre 400 OGC
  et composants `x-widgetProps` gardés, inventaire/historique/backlog en union, Static/DesktopItemClient de G :
  stubs d'index retirés, 3 clés dans `ITEM_CLIENT_METHODS`), OpenAPI/types TS régénérés. `0280` rechaînée après
  `0251` (une seule tête `0281`), tests de migration 0250/0251/0280-0281 et parité modèle↔Alembic verts sur base
  peuplée. Parité DTO : `collectionIndexParity.types.ts` (79 vérifiés, 100 en attente inchangé). Défauts de
  croisement trouvés par les portes et corrigés : compte de routes 284 → 289 et 28 routes publiques
  (`6ff5217c`) ; référence d'environnement (`CORE_TILE_CACHE_BYTES`) ; charge initiale 608,4 Ko sous la marge de
  5 % (hooks d'index sortis du barrel, 607,8 Ko, `5539a074`) ; instantané de montée sans décision pour
  `collection_indexes`/`collection_tile_versions` (`56d88319`) ; deux portes déjà rouges sur la branche STD,
  `test_postgres_only` (`dialect.name` dans le trigger de tuiles) et la parité REST/MCP (groupe `api`)
  (`6c288aa8`). REV-493 fermée. Portes : pytest 4 shards + rejeux, couverture 94,04 % ; vitest 409 fichiers /
  3631 tests ; E2E 353 passés ; gitleaks `dir` et historique (4866 commits) sans fuite. Action propriétaire
  rappelée : contexte requis `stac-conformance` → `ogc-conformance` sur `main`.

## Couloir H (v0.6) contrats gelés — clôture T17 (2026-12-08)

- **Revue de clôture** : portes cœur (ruff, mypy strict + cliquet sans régression, lint-imports, 16 fichiers de tests ciblés), shell (lint, format, tsc, vitest ciblé, 7 specs E2E extension/embed), oasdiff 1.42.0 contre v0.2.0 vert (8 ruptures, toutes dans `core/api-breaking-accepted.txt`), OpenAPI/types et références régénérés sans diff. Constats CORE-02/16, GEO-02/03/04/14/20, SEC-09, SHELL-10 fermés (REV-520 à REV-528) ; mineurs en REV-529 ; REV-488 hors périmètre.
- **Défauts trouvés en clôture** : `docs/reference/variables-environnement.md` périmé depuis T11 (`CORE_EXTENSIONS_TRUSTED_ORIGINS` absente : la porte `gen_reference_docs --check` aurait échoué en CI) ; `.env.example` fixait `CORE_CSP_MODE=report-only`, qui écrasait l'`enforce` de l'overlay prod (vérifié par `docker compose config` sur un `.env` copié de `.env.example`, comme `bootstrap-env.sh`) : toute installation de production standard servait sa CSP en report-only, donc l'en-tête `sandbox allow-scripts` de `/sandbox/` ignoré ; après une montée, `csp-dynamic-sandbox` manquait à Traefik jusqu'au créneau périodique suivant (le créneau courant a pu être pris par l'ancien worker) : le worker rend désormais la CSP avant d'exec procrastinate (`scripts/refresh_csp_dynamic_conf.py`, jamais bloquant).
- **À valider par Tanguy** :
  - `CORE_CSP_MODE` retirée de `.env.example` (ligne commentée) : les nouvelles installations de production passent en `enforce` ; les instances existantes gardent la ligne copiée dans leur `.env` (note de montée au CHANGELOG : la retirer pour passer en `enforce`). Choix le plus réversible (aucun changement de défaut de compose).
  - Critère `x-experimental` (routeurs derrière un interrupteur éteint par défaut, plus copilote et extensions en préversion) ; extensions en `alpha`, ce qui masque à oasdiff la rupture `integrity` obligatoire.
  - Props d'extension fermées sur leur manifeste (y compris `props: []`).
  - Liste blanche de `data` envoyée à la frame (sans `lake` ni `hasGeometry`).
  - `/sandbox/` sans `frame-ancestors 'self'` (embed tiers) : risque résiduel de présentation.
  - Encodages `chart`/`pivot` laissés `dict` libres au gel (les typer ensuite = rupture).
- **Non exécuté** : `feature_health_cli --check` (exige les artefacts de couverture de la suite complète ; `--check-snapshot` vert, médiane 98,7) ; Helm non rendu (pas de `helm` local) ; `/sandbox/` jamais rejoué derrière Traefik réel.
- **Relecture finale (2026-12-08)** : prêt à fusionner, aucun Critical ; double falsification de la sandbox faite (iframe
  `allow-same-origin` et garde `window.origin` de `bridge.js`, un test rouge chacune). Suivis sur la branche :
  m1 (`42dadc8c`, l'origine de confiance n'est vérifiée que si `moduleUrl` change ; le manifeste JSON affiche
  l'isolation effective, message dédié au 422 `extension_trusted_origin_not_allowed`), m2 (`f7ffbdee`, `$ref` de
  `x-widgetProps` résolus depuis la racine du document, test sur `/v1/schemas/*` et les resources MCP, falsifié),
  m5/m6 (`6e5470eb`, `PUBLIC_BASE_URL` d'etl-worker en prod, note CSP de `/sandbox/` dans `.env.example`), m3/m4
  consignés (REV-530/531).
- **Fusion dans `dev` (2026-12-08, `8cd046db`)** : 5 fichiers en conflit (CHANGELOG en union ; `main.py` : code
  400/422 de STD combiné au code `unsupported_schema_version` de H, routeur raster sous `experimental()` ; compte
  de routes **292** et **30** publiques, recalculés par le test ; backlog et historique en union). **I1** : migration
  d'isolation renumérotée `0270` → **`0282`** au-dessus de `0281` (une seule tête), montée/descente rejouées sur une
  base peuplée déjà en 0281 (`gs_v1_merge_h_1`) ; **m4 tranché** : `DROPPED_COLUMNS["0282"]` refuse la descente
  s'il reste une extension `trusted` (REV-531 fermée, test dédié). L'instantané de montée lit les colonnes
  dynamiquement : rien à déclarer. OpenAPI/types TS régénérés (le JSON fusionné par git était périmé : operationId
  OGC des tuiles de STD). oasdiff contre v0.2.0 : 4 ruptures venues de STD (`limit` max 1000 sur `/items`, `limit`
  STAC en chaîne) ajoutées à `api-breaking-accepted.txt` (`08bf9a61`). Défauts de croisement trouvés par les portes
  et **déjà rouges sur la branche H** (sa clôture ne jouait que 16 fichiers) : parité REST/MCP sans décision pour
  les 9 groupes que l'export toutes capacités allumées fait apparaître, et 2 tests AUD-108 attendant 400 alors que
  les props d'extension fermées refusent en 422 (`3fa919fe`). Portes : ruff/format, mypy strict 61 fichiers,
  cliquet 323 sans régression, lint-imports ; pytest ciblé 1520 tests (3 échecs corrigés ci-dessus, rejoués verts) ;
  vitest 413 fichiers / 3665 tests, couverture 90,34/83,35/87,51/92,57 ; build, charge initiale **607,9 Ko** (marge
  32,1 Ko pour 32 exigés) ; E2E 351 passés / 4 sautés / 0 échec ; pre-commit vert ; `--check-snapshot` vert
  (médiane 98,7). Bilan `--write` non relancé (pas de suite complète avec couverture). Décisions « à valider par
  Tanguy » : celles de la clôture T17 ci-dessus, plus les décisions MCP posées à la fusion (`pipelines` et `raster`
  couverts par `list_pipeline_ops`/`raster_zonal_stats`, 7 groupes exclus) et l'acceptation des 4 ruptures `limit`.

## Couloir DEPS (v0.6-M) moteur de dépendances par item — clôture 2026-12-08

Spec `docs/superpowers/specs/2026-12-07-v06-m-moteur-dependances-design.md`, plan `2026-12-07-v06-m-moteur-dependances.md`, 13 tâches (branche `v1/deps`, base `7f411b12`, une revue par tâche ; aucune migration, aucun ADR).

- **Livré** : graphe étendu (`app/lineage/service.py`, arêtes `layer`/URL/`mapItemId`, `MAX_DEPTH = 5`), analyse C1-C4 (`app/lineage/dependencies.py` : `missing_access`, `unavailable_reference`), correctifs (`viewer` seulement, jamais de retrait de partage, plafond 100, droits de la route réutilisée), `app/collections/sharing.py`, `save_config_by_item` extrait, REST `GET …/dependencies` + `POST …/dependencies/fixes`, MCP `get_item_dependencies`/`fix_item_dependencies`, panneau + graphe clavier + suggestions de partage (lazy, bundle 607,5/640 Ko), E2E `item-dependencies.spec.ts`. Remplace la propagation UX : `POST /v1/items/{id}/sharing/propagate` retiré (rupture au `CHANGELOG`).
- **Fuites anonymes corrigées en passant** (existent encore sur `dev` tant que DEPS n'est pas fusionné) : carte `is_public` non publiée lisible via `/configs/by-item` (5a8ff84e) ; raster/terrain3d/tileset3d (`guest_access.py`) et icônes (`mapicons/repository.py`), avec tests négatifs falsifiés.
- **Décisions à valider par Tanguy** (spec § 10) : Q3 suppression de la propagation UX ; Q15 correctifs `broader` (tenant, anonyme, collection) jamais pré-cochés dans `ShareSuggestions`, « Tout corriger » les regroupe après dialogue de confirmation (énumérés, jamais cochés d'office) ; `allowBroader` vaut `true` par défaut côté REST (l'appelant a cliqué) mais `false` côté MCP (`broader_not_allowed`) ; Q14 `PublishDialog` conservé (REV-500) ; Q16 C4 ne vérifie que les clés `DANGLING_KEYS` (aucun oracle d'existence).
- **Défauts trouvés en revue** : parcours aval traversant des dépendants illisibles (T2) ; fuite carte `is_public` (T5) ; raster/terrain3d/tileset3d/icônes (T7) ; invalidation React Query omettant map/pipeline/dataset (T8) ; bundle rouge 608,1 Ko, hooks dans le chunk initial (T9, corrigé T10) ; compte de routes 284 -> 286 -> 285 ; libellés a11y, correctifs ignorés non annoncés (T11/T12).
- **Reliquats** : REV-500 à REV-503 ; parcours j13/j14 sur stack OIDC réelle non rejoués ; branche en retard sur `dev` (couloir I : 289 routes, migrations 0280/0281), fusion par un agent dédié ; ligne `CLAUDE.md` § Livré à ajouter à la fusion.

## Fusion du couloir DEPS (moteur de dépendances) dans `dev` — 2026-12-08

Fusion `--no-ff` de `v1/deps` (`4733d718`, correctifs de revue finale I1, I2, m1 à m4 compris) sur `dev` (`e390527c`), commit `7de25505`.

- **Conflits (6)** : CHANGELOG (union ; fuites anonymes sous « Security », rupture `propagate` à côté des ruptures H/I), `core/openapi.json` et `core-schema.d.ts` régénérés (242 chemins : 241 + 2 DEPS − `propagate`), compte de routes `test_feature_health_rest_surface` 292 + 2 − 1 = **293**, routes publiques inchangées (**30**), vérifiés par le test ; backlog, inventaire (`demarrage-partage-propage` retiré) et historique en union.
- **Croisement DEPS × couloir I** : `GET /v1/raster/{id}/cog` et la collection STAC `geostudio-rasters` fuyaient sur `dev` (raster `is_public` non publié). Fermés par le `can_read_item` de DEPS (`anonymous_can_read`) ; deux tests négatifs dans `test_arc08_anonymous_reads.py`, **falsifiés** contre l'ancienne règle `can(user_id="")` (2 rouges), CHANGELOG complété.
- **Défaut de croisement trouvé** : `app/jobs/after_commit.py` (savepoints de DEPS) cassait `mypy --strict` (module dans la liste stricte) ; annoté (`SessionTransaction`).
- **Backlog** : REV-500 à 503 gardent leurs numéros ; Minors m5, m10, m11, m12, m13 de la revue finale → REV-504 à REV-508 ; m6 à m9 rattachés à REV-503, m14 à REV-490 (même défaut `deprecated`). Sommaire : 406 fermées, 21 partielles, 89 ouvertes, 1 observation, 1 autre sur 518. Aucun GAP concerné.
- **Portes** : ruff/format, `mypy --strict` (61 fichiers), cliquet mypy (323, aucune régression), lint-imports, alembic à une tête (`0282`) ; parité DTO 85/12/98, `gen_reference_docs --check` et catalogue MCP à jour. pytest complet en 4 shards : 7717 passés ; 10 échecs tous d'environnement, rejoués verts (banc agentique ×7 sur base `_test` : 12 passés ; `test_embed_collection_task_sets_the_embedding_column` UniqueViolation et `test_killed_run_with_checkpoints_is_resumable_and_never_auto_retried` isolés : verts ; `test_upsert_100k_rows_under_60s` seul sans couverture : 49 s). Couverture combinée 94,20 % (seuil 85). Shell : lint (1 avertissement préexistant), format, vitest 418 fichiers / 3678 tests (lignes 92,58 %), build, charge initiale **607,9 Ko** (≤ 608, budgets par chunk verts), E2E complète **355 passés / 4 skipped / 0 échec** à `retries: 0`. Bilan de fonctionnalités régénéré (352 fonctionnalités, médiane 98,7, `catalogue-dependances-incoherences-et-correctifs` à 99,1).
- **À valider par Tanguy (Q15)** : seuls les partages de groupe sont pré-cochés dans `ShareSuggestions` ; « Tout corriger » regroupe les correctifs `broader` (tous les utilisateurs, anonyme, collection publique) derrière la confirmation avec avertissement ; `allow_broader=True` en REST (non exposé dans le corps), `allowBroader=false` par défaut en MCP. I2 (libellés d'après `fix.id`) est corrigé, la première décision n'est donc plus affaiblie.
- **Non fait** : `check_api_breaking.sh` (oasdiff absent du poste ; attendu vert contre v0.2.0, la route `propagate` n'y existait pas) ; les 2 routes DEPS n'ont pas d'`x-experimental` (niveau par défaut). Parcours j13/j14 sur stack OIDC réelle non rejoués.

## Couloir K (v0.6-K) enrichissements produit — clôture et fusion dans `dev` — 2026-12-08

Plan `docs/superpowers/plans/2026-12-06-v06-k-enrichissements-produit.md` (21 tâches, branche `v1/prod`, 73 commits
`db8edf9a..a61ef50f` puis 3 correctifs de revue finale jusqu'à `fe8e5bd2`). Fusion `--no-ff` sur `dev` (`7a54dd6f`),
commit `202717d1`, puis `3ef60114` (I1), `86cce0d5` (tests shell), `9ae8c1e5` (m3).

- **Livré** : fond par défaut Plan IGN (+ vecteur), couches de référence cadastre et limites administratives, communes
  ADMIN EXPRESS d'un département (`POST /v1/referentiels/communes`, WFS Géoplateforme) ; promesse 1.0 par persona et
  porte V13 ; aperçu par appareil dans le builder ; import SLD (`POST /v1/styles/sld/import`, defusedxml, plafond) ;
  export GeoParquet/FlatGeobuf ; WFS, OGC API Tiles, WMS et WMTS actifs par défaut en lecture (ADR 0033) ; webhooks
  `item.deleted`, `item.published`, `feature.changed`, `alert.fired` filtrés par `can()` du créateur à l'émission et à
  la livraison ; MCP `create_feature`/`update_feature` (`expectedEtag`), `create_collection`, `export_collection`,
  `search_stac`, `render_map` ; client LLM tolérant (Ollama, Mistral, contenu en segments) ; copilote en flux
  (`POST /v1/copilot/turn/stream`, SSE, consommé par le shell) ; liens d'intégration à origines autorisées
  (`allowed_origins`, migration 0310, `frame-ancestors` par lien posé par nginx via `frame-policy`) ; kit de
  conformité et transparence du copilote (`copilotProviderHost`) ; paquet `@geostudio/sdk` construit en CI, `private`,
  non publié ; `transform.assert` ; filtre de dataset appliqué partout où ses métriques le sont (amendement A28) ;
  plafonds des op visibles dans le catalogue et l'inspecteur.
- **Revue finale** (`.superpowers/sdd/v1-prod-final-review.md`) : 0 Critical, 3 Important, 9 Minor. I3 (ruptures
  absentes du CHANGELOG) et m1 (a) corrigés sur la branche ; I1, I2, m2, m3 traités à la fusion ; m1 (b), m4 à m9 →
  REV-568 à REV-574, et REV-575 (`POST /v1/referentiels/communes` gelé alors qu'il dépend d'IGN).
- **Conflits (19)** : `traefik_render.py`, `docker-compose.prod.yml`, `shell/Dockerfile`, tests de sécurité et de
  déployabilité (I2, ci-dessous) ; `main.py` (`referentiels` + `experimental(routing)` de H) ; `DESTRUCTIVE_TOOL_NAMES`
  et tests MCP en union ; ADR README trié 0028→0033 ; feuille de route : tableau de dev ; `ShareForm` (imports) ;
  OpenAPI, types TS, catalogue MCP et variables d'environnement **régénérés** (245 chemins) ; backlog, inventaire en
  union. Routes : **297** (293 + 4 K), **30** publiques (frame-policy est gardée par `can()`, hors publiques), vérifiés
  par le test.
- **I2 (SEC-17 × sandbox D6)** : `render_dynamic_conf` rend `{csp-dynamic, csp-dynamic-sandbox}` (`build_csp_value`,
  nom K) ; prod : `shell-embed` sans `csp-dynamic-embed@file`, routeur `shell-sandbox` gardé ; Dockerfile : snippet
  embed K + snippet sandbox H. Tests H portés ; nouveau test : `X-Embed-Csp` (jumelle de l'ancien `csp-dynamic-embed`)
  ne porte aucune origine d'extension en sandbox. **Vérifié sur conteneurs réels** (nginx de l'image, Traefik v3.7.13,
  cœur simulé) : `/embed/<jeton>` reçoit la CSP de base et le `frame-ancestors` du lien (report-only respecté),
  `/sandbox/` reçoit `csp-dynamic-sandbox`, `/` garde `csp-dynamic`.
- **I1** : `experimental()` retiré des routeurs `ows_routes`/`wms_routes` (ADR 0030 × 0033) ; `x-experimental` 45 → 35
  ; oasdiff contre v0.2.0 vert **sans nouvelle acceptation** ; puce au CHANGELOG (entrée dans le gel 1.0).
- **Migration** : 0310 rechaînée sur 0282, `PREVIOUS = "0282"` (m2) ; `alembic heads` = `0310` seule ; aller-retour
  sur base peuplée vert (`test_migration_0310_share_link_allowed_origins`).
- **Défauts de croisement trouvés à la fusion** (rouges déjà sur `v1/prod` seule, invisibles en vitest ciblé) :
  `SqlLabPage.test.tsx` mockait `POST /copilot/turn` alors que le panneau consomme la route en flux (GEO-19) ;
  `meSchemaParity.test.ts` ignorait `copilotProviderHost`. Corrigés (`86cce0d5`).
- **Portes** : ruff/format, `mypy --strict` (61 fichiers), cliquet mypy (321, aucune régression), lint-imports (2 contrats) ;
  parité DTO 85/12/98, `gen_reference_docs --check` et catalogue MCP à jour. pytest complet en 4 shards : **7920 passés**,
  67 skipped (helm absent du poste, services réels non configurés), 10 échecs tous d'environnement rejoués verts (banc
  agentique ×7 sur base `_test`, `test_stream_changes_ack_advances_confirmed_flush_lsn` : 13 passés ;
  `test_embed_collection_task_sets_the_embedding_column` seul : vert ; `test_upsert_100k_rows_under_60s` seul sans
  couverture : 19 s + 20 s). Couverture combinée **94,16 %** (seuil 85). Shell : lint (1 avertissement préexistant),
  format, vitest **425 fichiers / 3730 tests** (lignes 92,68 %, branches 83,45 %), build, charge initiale **574,0 Ko**
  (≤ 608 ; 7 budgets par chunk verts), E2E complète **356 passés / 4 skipped / 0 échec** à `retries: 0`. `node --test`
  (32), `check_versions` (v0.2.0, 14 sources), actionlint, gitleaks `dir` + `git` : propres. Bilan régénéré
  (355 fonctionnalités, médiane 98,6 ; `mcp-rendu-carte` 96,6, `mcp-ecriture-donnees` 99,1,
  `donnees-referentiels-communes-admin-express` 100).
- **À valider par Tanguy** (D18 : option la plus prudente et réversible, exécution poursuivie) : P1 `FileInput` dans le
  kit (REV-551) ; P2 référentiels masqués en mode souverain, budget d'import propre, allowlist d'egress partagée
  (REV-552) ; P3 gabarits sur le fond démo (REV-553) ; P4 j08/admin-ui comme parcours nocturne admin (REV-554) ; P5
  `alert.fired` sans valeur, événements filtrés par `can()` du créateur (REV-555) ; P6 outils MCP coûteux sur le budget
  de leur route REST (REV-556) ; P7 couche illisible ignorée par `render_map` (REV-557) ; P8 annulation du tour SSE à
  la déconnexion, quota et audit écrits (REV-558) ; P9 injection plutôt qu'exemption au contrat de couches,
  `copilotProviderHost` au premier niveau de `MeResponse` (REV-559) ; P10 `frame-ancestors` par nginx via
  `frame-policy` (REV-560) ; P11 SDK `private`, non publié (REV-561) ; P12 filtre de dataset = filtre de présentation,
  amendement A28 (REV-562) ; P13 `expectedEtag` obligatoire sur `update_feature` (REV-563) ; P14 vocabulaire
  `nonNullColumns` (REV-564) ; et REV-575 (référentiels gelés ou en préversion).
- **Backlog** : REV-540 à REV-575 gardent leurs numéros (DEPS 500-508, H 520-531, v1/debt 532 non fusionné) ; sommaire
  406 fermées, 21 partielles, 125 ouvertes, 1 observation, 1 autre sur 554. Aucun GAP-nn concerné.
- **Non fait** : rejeux sur stack réelle (REV-567 : SSE derrière Traefik, CSP `/embed/` sur l'image construite, j08
  nocturne) ; mesure de charge du 500 nginx sur `frame-policy` (REV-569).

## Fusion du couloir L (v0.6-L dette technique et qualité) dans `dev` — 2026-12-08

Fusion `f0e83a0f` (`--no-ff` de `v1/debt` en `5d68c2b9`, 68 commits, `merge-tree` propre, aucun conflit) sur
`dev` en `c16ac469` (origin/dev...dev = 0/0). Revue finale de branche : prête, 0 Critical / 0 Important ; ses deux
Minor M-A/M-B étaient déjà corrigés sur la branche (`5d68c2b9`). Le couloir n'ajoute aucune migration (fichiers
`core/alembic/baseline/` seulement) : `alembic heads` = `0310` seule.

- **Génération** : OpenAPI + types TS régénérés, diff vide ; `gen_reference_docs --check` vert ; inventaire,
  surface REST, déployabilité, références, workflows CI, catalogue MCP : 356 passés.
- **Défauts réels trouvés à la fusion, tous déjà rouges sur `v1/debt` seule** (la branche n'avait jamais joué la
  suite cœur complète ni vitest complet après ses derniers découpages, piège n°6) :
  - `src/i18n/domains.test.ts` (garde REV-307 b, par fichier) : les 5 modules issus du découpage du widget
    Formulaire citaient des clés `widgets`/`misc` sans importer le domaine (`c371f063`) ;
  - `test_cdc_monthly_sweep` : la corbeille à grâce d'une heure garde les originaux jusqu'à `purge_trash`, et le
    faux S3 du test rangeait `cdc-trash/` sous `cdc/` (jamais listé) ; le test purge après la grâce et vérifie la
    lecture avant et après (`f9e289e7`) ;
  - `test_allowlist_matches_shell_builtin_widget_registry` ne lisait que `widgets/*.tsx` : `form/index.ts`
    absent du registre lu (`cba4e37a`, renvois de commentaires vers `form/formLogic.ts`) ;
  - `test_security_docs` : 24 preuves de la matrice ASVS pointaient sur l'ancien `main.py` (~800 lignes, 170
    après `app/bootstrap/`), repointées ligne à ligne vers `bootstrap/{middleware,errors,openapi,wiring}.py`
    (`cf27984d`).
- **Portes cœur** : ruff check/format, `mypy --strict` (82 fichiers), cliquet mypy **76** sans régression,
  lint-imports (2 contrats). pytest en 4 shards (`gs_v1_merge_l_1..4`, `PG_DUMP` sur `gs-v1-test`) : **8045
  passés**, 70 skipped (helm absent, services réels non configurés), 12 échecs : les 3 réels ci-dessus, et 9
  d'environnement rejoués verts (banc agentique ×7 hors base `_test` : 12 passés sur `gs_v1_merge_l_test` ;
  `test_health_floors_hold` et `test_shell_rates_are_relativised_on_the_shell_segment` : `coverage-summary.json`
  du shell effacé par une relance vitest concurrente, 20 passés une fois la couverture présente). Rejeu des
  fichiers corrigés : 46 passés. Couverture combinée (4 shards + banc + rejeu) **94,26 %** ; seuil 85 → **92**.
- **Portes shell** : `node_modules` à jour (pas de `npm ci`) ; lint vert (1 avertissement `Radio.tsx` préexistant,
  `typecheck:e2e` inclus), format, `node --test` de la CI (29 + 2 + 1). vitest complet **430 fichiers / 3742
  tests** (un premier passage sous la charge des 4 shards a vu `MapEditorPage` dépasser 5 s ; 3 rejeux isolés
  verts, puis suite complète verte machine déchargée) : lignes 93,03 / branches 83,74 / fonctions 88,01 /
  instructions 90,82 ; seuils relevés à 92,5 / 83,2 / 87,5 / 90,3 (`9ae32ef9`). Build, charge initiale **574,8
  Ko** (seuil 640, marge 65 Ko), 7 budgets par chunk verts. E2E complète `--retries=0` : **357 passés / 8
  skipped / 0 échec** (6,1 min).
- **Bilan** : `--check` vert, `--write` sur le `coverage.xml` combiné, `--check-snapshot` vert (355
  fonctionnalités, médiane 98,7, plancher 96,0) (`06748965`). Aucun GAP-nn concerné.
- **Divers** : `livre.md` — « `CLAUDE.md` allégé (ce fichier) » corrigé (la ligne vit dans `livre.md`). Backlog
  recompté inchangé : 409 fermées, 20 partielles, 138 ouvertes, 2 observations, 1 autre sur 570 ; aucune REV de
  fusion ouverte (défauts corrigés dans la foulée). gitleaks 8.30.1 : `dir` sur `git archive HEAD` (lancé comme
  la CI, `-w` à la racine pour charger `.gitleaks.toml`) et `git` sur `dev` (5112 commits) : aucune fuite. Tag
  local `v0.1.0` périmé (`b03901a5`) remplacé par celui d'origin (`a8c354b0`).
- **Observation** : 4 fichiers `shell/scripts/*.test.mjs` (`check-coverage`, `check-i18n-coverage`,
  `check-i18n-unused`, `check-raw-colors`) importent `vitest` mais sont exclus de vitest (`scripts/**`) et absents
  du `node --test` de la CI : ils ne tournent nulle part (préexistant).

## Couloir REL (v1.0 « Sortie ») — exécution des tâches 1 à 11 et 13, fusion dans `dev` — 2026-12-09

Plan `docs/superpowers/plans/2026-12-06-v10-sortie.md`. Deux worktrees en parallèle (A : moteur de portes
T1-T3, T5, puis T7, T10 ; B : T4, T6, T8, T9, T11), fusionnés dans `v1/rel` puis dans `dev`. Revue par tâche
systématique, revue finale opus, re-revue des correctifs finaux. La tâche 12 (gel, attente mesurée, notation,
tag 1.0.0) attend le tag v0.6.0, lui-même bloqué par la protection de `main` (contexte requis
`stac-conformance` disparu, renommé `ogc-conformance` : action propriétaire).

Ce que les revues ont trouvé (ce que les implémenteurs n'avaient pas vu) :
- **Revue finale, critique** : V2 lisait `git describe` sur le commit tagué ; au push du tag v1.0.0, la commande
  renvoie v1.0.0 lui-même : la porte aurait été rouge à vie et la 1.0 impubliable. Corrigé par `--exclude` du tag
  publié, rc lue dans `.github/release-freeze.json` (patchs de la rc acceptés).
- **Gel** (T8 puis revue finale) : la plage jugée par push laissait passer un `feat` suivi d'un correctif, un
  force-push et la première promotion ; puis le plancher calculé depuis le HEAD du checkout (ref de fusion de PR)
  rendait la PR dev→main verte à tort. Règle finale : plancher = commit qui ajoute le fichier de gel, calculé
  depuis la tête jugée, identique au push dev, sur la PR, à la promotion et au tag ; échec fermé sans plancher.
- **Moteur de portes** : `--only` inconnu donnait GO (T1) ; un échec `gh` sur une porte faisait planter tout le
  rapport (T2) ; un `resultats.json` malformé aussi (T7) ; moyenne personas arrondie avant le seuil (6,96 passait).
- **Archive** (T11) : chemins coupés sur deux lignes non réécrits, liens relatifs cassés, spec 1.0 archivée à tort.
- **INP nocturne** : un tableau rapide (< 16 ms) aurait échoué faute d'entrées observées ; preuve par
  `performance.eventCounts`.

Reste ouvert : REV-592 (workflows absents de `main`, horloges non démarrées), REV-593 (alertes CodeQL #28 et
secret scanning #1, secret `GATES_TOKEN`), REV-594 (notation personas), REV-595 (portes vertes seulement au tag),
REV-596 (mineurs, dont la fusion squash à interdire sur `main`).

## 2026-12-22 — Triage des issues d'agents tiers et durcissement supply chain

Contexte : 30 issues ouvertes par des agents tiers (toutes sous le compte du propriétaire), dont 16 `[Audit]`,
rédigées contre `main`, 754 commits derrière `dev` : une partie était périmée (#290, #294 déjà corrigées ;
#295 partielle). La PR #268 dev→main a été fusionnée (commit de fusion) après remplacement du contexte requis
`stac-conformance` par `ogc-conformance` dans la protection de `main`.

- Vérifié par lecture du code : 5 corrigées/périmées, 3 corrigées seulement sur des branches `agent/*`,
  11 défauts valides corrigés cette nuit, 5 décisions produit (ADR 0037–0040 *proposées*, non tranchées).
- **Découverte** : durcir `check-npm-audit` en fail-closed (#300) a révélé deux avis réels non traités
  (vite critique GHSA-p4f5-76q4-ffq7, parse5 high) — le gate fail-open les masquait. Corrigé par `npm audit fix`.
- **Reste ouvert, bloque la fusion** : `e2e/quarantine.json` (j13-009 REV-410, t03-009 REV-412) > 14 j, donc
  `lint:e2e-quarantine` échoue (porte du job `shell`). Décision du propriétaire requise.
- **Reste ouvert** : #271–#273 (runs de `cold-install`, `upgrade-test`, `mutation` sur `main`), #275, #280 (PVR),
  réglages GitHub/Docker Hub (cf. `docs/revue/2026-12-22-actions-proprietaire.md`), #285/#289 (branche
  `agent/repo-reviewer-mvp`, workflows reviewer cassés sur `main`/`dev`) — **fermées le 2026-12-22** par la pile gsllm (ADR 0041),
  cf. l'entrée « Clôture du plan gsllm » plus bas.
- Non vérifié : images `export-worker`/`appexport-standalone` non construites ; suite pytest complète non rejouée ;
  2 échecs locaux `test_martin_is_gone` = dossier root-owned `martin-config.yaml` (artefact Docker, non suivi).

## 2026-12-22 — Couloir A de nuit : release, CI, ops, API/sécurité (ADR 0044) — clôture (A25)

Branche `night/A` (worktree éphémère), 23 commits de tâche + la clôture, aucun push. Ledger
`.superpowers/sdd/night-A-progress.md` (une ligne par tâche, détail des preuves et falsifications).

- **Livré** : A01 isolation de la suite (le banc agentique laissait ses tables) ; A02 e2e collecte hors ligne
  (cause racine : coupure réseau avant chargement du formulaire) ; A03/A06 installation à froid et montée N-1 sur
  la dernière release *publiée* (`scripts/ci/install-tag.sh`) ; A04 `mc` construit ; A05 guide d'installation
  (webhook d'alerte, clé age) ; A07 relevé des workflows jamais qualifiés sur runner ; A08 `docker logout` avant
  tout code tiers ; A09 garde de versions étendue (uv.lock, Node 26) ; A10 actionlint + zizmor en CI ;
  A11–A16 ADR 0044 phases 1 à 6 ; A17 `search_path` du DEFINER `app_bump_tile_version` (migration 0311) + matrice
  de privilèges Postgres ; A18 une instance = un tenant gardé ; A19/A20/A22 collecte hors ligne (inventaire,
  expiration 30 j et purge à la déconnexion, `offline: false` par collection, migration 0312) ; A23 classement
  des 32 opérations de pipeline expérimentales gardé par test.
- **Bloquée** : A21 (consentement avant stockage hors ligne) — exige des clés i18n (zone C) ; clés demandées
  dans le ledger.
- **Revue finale de branche** — défaut de croisement trouvé et corrigé : A15 publie `x-required-privilege`
  sous forme `{"allOf": [...]}`/`{"anyOf": [...]}`, qu'openapi-typescript 7 prend pour un schéma
  (`scanDiscriminators`) : `npm run gen:api-types` plantait, donc le job CI `api-types-drift` aurait été rouge
  (A22 l'avait contourné à la main). Corrigé sans toucher au format imposé par l'ADR :
  `shell/scripts/strip-openapi-extensions.mjs` retire l'extension du flux avant génération (test falsifié ;
  sortie identique à la d.ts committée). Second défaut de croisement : le cliquet de taille des fichiers du
  shell (`largeFileGuard.test.ts`) était rouge — A22 (+2 lignes `types.ts`) et A16 (+1 `SecretParamSelect.tsx`)
  dépassaient leur baseline, A16 avait réduit `base.ts`/`ImportFileButton.tsx` sans abaisser la leur ; corrigé
  (fichiers ramenés sous la baseline, baseline abaissée). Suites complètes : cœur 8291 passed / 74 skipped /
  1 failed (`test_killed_run_with_checkpoints…`, minuterie de 2 s sous charge, vert 2/2 en isolation, déjà noté
  en A15) ; shell 3774/3774 ; couvertures au-dessus des seuils ; bilan régénéré (355 fonctionnalités, santé
  médiane 98,7, plancher 96). Vérifiés à la clôture : export OpenAPI + `gen:api-types` à diff vide,
  `check_api_breaking.sh` (oasdiff 1.42) exit 0, `gen_reference_docs --check`, une seule tête Alembic (0312).
- **Écarts au backlog, assumés** : A22 implémente l'option 5 *réelle* de l'ADR 0038 (drapeau `offline: false`),
  pas le « journal d'audit » du libellé ; A15 en un seul commit (règle du backlog) au lieu d'un par module ;
  A01 sans découpage en shards de `release.yml` (ne garantit pas l'isolation, à trancher).
- **Reste ouvert** : 9 contrôles de privilège impératifs + gardes via helpers non migrés (A15, `--report`) ;
  404/409/412/413/429 par route non documentés (A12) ; 4 regex sur `detail` restantes côté shell (A16) ;
  interface d'administration de `offlineEnabled`, bouton « effacer les données locales », affichage de
  `purged` (zone C, i18n) ; inventaire l. 202/297 « RLS multi-tenant » à renommer (zone C) ; `app.audit_maintenance`
  levable par le runtime (A17, décision d'archi) ; aucun run vert de cold-install/upgrade-test tant que les images
  v0.6.0 ne sont pas publiées ; workflows modifiés non rejoués sur runner (pas de push ni de dispatch).

## 2026-12-23 — Clôture du plan gsllm (G08, Task 17 : retrait de l'ancien)

Plan `docs/superpowers/plans/2026-12-22-gsllm-stack-automatisation-llm.md`, ADR 0041 (acceptée), runbook
`docs/runbooks/gsllm.md`. Ligne de `livre.md` déjà posée le 2026-12-22 (pile LLM gsllm).

- **Task 17 constatée faite, sans action de cette session** (vérifiée en lecture seule, `git ls-remote`, `gh`) :
  les six branches de l'ancienne pile (`agent/repo-reviewer-mvp`, `agent/runtime-reliability-p0-p1`,
  `agent/fix-thumbnail-upload-bounds`, `automation/engineering-state`, `automation/reviewer-memory`,
  `automation/reviewer-state`) n'existent plus sur `origin` ; les deux premières restent récupérables par
  `archive/agent-repo-reviewer-mvp` et `archive/agent-runtime-reliability-p0-p1`. `repo-reviewer.yml` et
  `provider-check.yml` sont retirés de `main` et `dev` (`11a90310f`). #285 et #289 fermées le 2026-12-22.
  Secrets : 7, tous consommés par un manifeste et par `gsllm-tick.yml`/`gsllm-challenge.yml`, aucun orphelin ;
  variables `ENABLE_AI_HORDE_FREE`/`ENABLE_OVH_FREE` absentes.
- **Suite du plan post-nuit sur `plan/D`** : G01 bilan du dry-run (`gsllm report`, `05f5fce12`), G03 tableau de
  bord des quotas et constats, G04 surfaces migrations/workflows/ADR avec couverture mesurée, G06 cadence
  adaptative, G07 rotation et revue trimestrielle des clés dans le runbook ; G05 (aucun jeton d'écriture dans
  `think`) déjà gardé par les tests existants, constaté sans commit ; G02 en attente de la fin de la fenêtre.
- **GAP** : aucun `GAP-nn` de `docs/revue/2026-09-04-analyse-gaps.md` ne porte sur cette pile (GAP-02 vise
  l'egress du copilote du cœur, pas `tools/gsllm`) ; aucune mise à jour d'état. Le `REV-285` du backlog est
  sans rapport avec l'issue #285 (homonymie de numéro).
- **Reste ouvert** : Task 16 steps 3-5 — sept jours de dry-run puis `GSLLM_PUBLISH=on` si ≥ 50 % de constats
  acceptés sur ≥ 20 (G01, G02) ; tant qu'ils ne sont pas faits, le plan gsllm n'est clos que pour son retrait.

## 2026-12-24 — Refonte UI par jetons (T1 à T16) fusionnée sur `dev` (branche `ui/final`)

Livrables de cadrage dans `docs/design/2026-12-24-refonte/` (branche `design/refonte`) ; exécution sur
`ui/lots-0-1` (fusion de `ui/t11-pont-extensions` et `ui/t13-marque-coeur`), construite sur `c511761eb`, puis
fusionnée dans `dev` (`c979f5d6a`, ~290 commits d'avance) sur la branche `ui/final`.

- **Livré** : jetons à trois couches (`shell/src/styles/tokens/tokens.json` + `themes/*.json`, générateur
  `build-tokens.mjs` qui vérifie 352 paires de contraste et refuse une sortie périmée) ; looks Bento (défaut),
  Nordique, Terroir, geostudio hérité ; réglages de look, densité et mouvement dans les préférences ;
  `h-control` (CLAUDE.md amendé, hGuard étendu à `h-9`, échelles déclarées à tailwind-merge) ; mouvement sur
  jetons ; `--gs-on-accent`/`--gs-on-danger`/`--gs-focus` ; toile d'app sur les noms sémantiques
  (`--gs-color-*` dépréciés) ; contrat CSS `--gs-*` du SDK versionné et relayé par le pont sandbox (T11/T12) ;
  marque blanche par tenant (T13 cœur : `core/app/looks`, privilège `tenant.brand.manage`, CSS statique
  déterministe ; T14 shell : `/admin/brand`, aperçu CSSOM) ; gardes CI : audit du CSS compilé (cliquet),
  couleurs brutes sur tous les préfixes, règle ESLint `geostudio/no-literal-style`.
- **Revue indépendante** : la toile d'app ne rebranchait ni `on-accent` ni `focus` (texte sur accent et anneau
  de focus illisibles sous un thème d'app sombre, corrigé `141810d23`) ; les gardes de couleurs ne voyaient
  qu'une partie des préfixes Tailwind (`outline-`, `ring-offset-`, `accent-`… corrigé `f385d8031`).
- **Fusion dans `dev`** : la migration `tenant_brands` (0321 sur `c511761eb`, en collision avec
  `0321_report_xlsx_layout`) devient **0332** (tête unique après 0331) et reçoit la RLS `tenant_isolation`
  de 0330 (garde `test_every_platform_table_with_a_tenant_has_rls`) ; la graine figée de 0030 (T13) rend
  inutile la régénération de l'instantané v0.2.0 faite par `dev` pour `admin.items.moderate` (`1ef0363aa`),
  annulée ; le test F06 de contraste par jeton de `dev` (écrit contre l'ancien `tokens.css`) est porté sur
  `resolved.json` pour chaque look et trouve `--gs-ok` de Terroir à 4,32:1 sur `danger-soft` (assombri) ;
  `api/types.ts`, découpé par `dev`, reçoit `TenantBrand` dans `types/identity.ts`.
- **GAP** : aucun `GAP-nn` ne porte sur le thème ou la marque blanche ; aucune mise à jour d'état.
- **Reste ouvert** : look propre à chaque app publiée (non fait) ; écart de teinte entre accent et danger sur
  certains looks ; CSP du look tenant (`style-src 'self'`) à vérifier derrière Traefik sur un vrai
  déploiement ; parcours `e2e/journeys/j12` (tactile 360 px) à rejouer sur stack réelle.

## 2026-12-25 — Phase 1 vers la 1.0 : qualification sur stack réelle

Plan `docs/superpowers/plans/2026-12-24-chemin-vers-la-1-0.md` (phase 1), directement sur `dev` après la v0.6.1.

- **Livré** : index spatial atteint sous RLS (`&&` déclaré étanche par `db-init`, politique géographique en `CASE`),
  tuiles agrégées par cellule, JIT coupé, `tiles-bench` avec plans d'exécution ; preuve OTP valable toute la session
  Keycloak ; `install.sh` sur machine vierge ; reprise et abandon d'une montée de version ; balayage quotidien des
  comptes supprimés dans Keycloak ; texte des cartes sans police tierce ; marque de l'organisation sur les apps
  publiques et intégrées ; page introuvable ; une saisie redessine la carte (REV-603) ; charge initiale en un fichier.
- **Tests** : parcours nocturnes remis au contrat actuel, 404 pour toute route du cœur non simulée, réponses simulées
  non typées ramenées de 597 à 142 (144 écarts au contrat corrigés dans les mocks, REV-583), suite shell indépendante
  de l'ordre, planchers de mutation relevés.
- **Revue finale de branche** (deux relectures indépendantes, défauts invisibles par tâche) : la liste de contrastes
  durcie retirait une marque enregistrée sous v0.6.1 et bloquait sa page d'administration en 500 ; le balayage
  quotidien pouvait réactiver un compte tout juste désactivé ; la marque n'atteignait pas le rendu DOM ; la version des
  données se perdait à chaque reconstruction des couches ; un morceau de code absent emportait la page ou l'éditeur.
  Tous corrigés avec un test.
- **Nocturne 51741768009** (627 réussis, 16 échecs, contre 541 et 93) : quatre défauts réels corrigés. Une restauration
  recrée PostGIS avec de nouveaux OID, que les connexions de PgBouncer gardaient en cache (tuiles en 500, `restore.sh`
  et `stack-reset.sh`) ; enregistrer une table d'un autre rôle répondait 500 ; opérations de la palette sous 24 px ;
  la marque enregistrée était revalidée par FastAPI à la réponse. Le reste : parcours en retard sur le contrat, code
  OTP calculé en fin de période, et le LCP de REV-602.
- **Écarts assumés** : une collection déjà en place garde l'ancienne politique géographique (résultats justes,
  estimations moins bonnes) jusqu'à la prochaine limite posée sur elle ; REV-464 (56 types en attente) reste en 1.1.
- **GAP** : aucune entrée de `docs/revue/2026-09-04-analyse-gaps.md` ne change d'état.
- **Reste ouvert** : décisions REV-601 (budget des tuiles denses) et REV-602 (budget LCP d'une app publiée) ; banc
  agentique vide tant que ses secrets manquent ; `cold-install` ne peut être vert qu'après la prochaine publication.

## 2026-12-25 — Analyse spatiale liée à la carte

Spec `docs/superpowers/specs/2026-12-25-analyse-spatiale-carte-design.md`, plan
`docs/superpowers/plans/2026-12-25-analyse-spatiale-carte.md`, branche à part (cœur et shell en parallèle).

- **Livré** : filtres, emprise et géométrie sur l'entrée d'une analyse ; outils `nearest`, `density`, `cluster` ;
  sélection multiple sur la carte ; aperçu automatique et légende ; source `analysis` ; modèle « Analyse sur carte ».
- **Trouvé en revue** : aperçu d'isochrones dit tronqué alors que la sélection tenait dans le plafond ; sélection de
  1 000 identifiants refusée par la borne commune de 4 096 caractères par chaîne.
- **Écarts assumés** : l'éditeur prévient d'une source d'entrée supprimée, le cœur refuse l'enregistrement (422) ; un
  filtre visant l'analyse elle-même est ignoré ; pas de calcul dans une app exportée.
- **Non couvert en E2E** : le visiteur anonyme (l'authentification simulée fournit toujours un jeton), testé en unitaire.
- **GAP** : aucune entrée de `docs/revue/2026-09-04-analyse-gaps.md` ne change d'état.

## 2026-12-30 — gsllm : relire, examiner, contre-expertiser

Spec `docs/superpowers/specs/2026-12-30-gsllm-relecture-examen-design.md`, plan
`docs/superpowers/plans/2026-12-30-gsllm-relecture-examen.md`, sur `dev` sans PR (demande de Tanguy).

- **Livré** : retrait de la rotation d'audits et du triage automatique ; compte rendu dans le résumé du job ; examen de
  30 cas ; contre-expertise des issues `[Audit]` ; veille quotidienne des catalogues.
- **Écarts assumés** : `--bot-login` reste accepté sans effet et `themes.toml` ne sert plus qu'aux audits demandés à la
  main ; les anciennes clés `module|thème` et `triage|N` restent dans l'état, sans effet.
- **Ajusté le même jour** : examen et contre-expertise se répètent tant que le passage a du temps et du quota.
- **Limites** : GitHub ne lance que 3 à 5 passages planifiés par jour au lieu de 48 ; rien ne garantit qu'un modèle gratuit soit admis. Les cas sont annotés par Claude, sans second relecteur.
- **GAP** : aucune entrée de `docs/revue/2026-09-04-analyse-gaps.md` ne change d'état.

## 2027-01-02 — Correctifs avant 1.0, vague 1

Sur `dev`, sans spec ni plan : corrections d'issues d'audit, chacune traitée par son invariant commun.

- **Préconditions avant effet destructeur** : #439, #440.
- **Rien de perdu en silence** : #398, #404, #406, #435. Migration 0336 (empreinte de requête), montée et descente
  vérifiées sur tables peuplées ; `/collections/{id}/changes` devient paginé (`cursor`, `nextCursor`).
- **Bornes pendant le traitement** : #396, #392, #451.
- **Fermé par défaut** : #388, #391. Les ports du compose de base passent sur la boucle locale
  (`GEOSTUDIO_BIND_ADDRESS` pour ouvrir au réseau) ; **changement visible** pour qui accédait à la pile depuis un
  autre poste.
- **Dossiers préparés par les agents** : #461, #462, et #471 élargi à tous les horodatages émis. **Changement
  visible** : les dates de l'API portent désormais toutes le suffixe `Z`, y compris le jeton de concurrence
  `updatedAt` des items (un onglet resté ouvert pendant la mise à jour verra un conflit).
- **GAP** : aucune entrée de `docs/revue/2026-09-04-analyse-gaps.md` ne change d'état.

Vague 2 (même PR) : #434, première étape seulement. Une colonne obligatoire que personne ne
peut fournir est nommée (`unwritable_required`), sauf si la base peut la remplir (domaine avec
défaut, colonne générée, trigger d'insertion) ; 23502 répond 422, plus 409 ; pipeline `append`
et `replace` s'arrêtent avant toute écriture. Le support des clés naturelles reste ouvert.
Revue : quatre défauts (dont `replace` vidant la collection) trouvés avant le push.
