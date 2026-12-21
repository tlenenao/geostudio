# v0.6-M « Moteur de dépendances » — conception (couloir DEPS)

> Spec écrite le 2026-12-07 en mode autonome (propriétaire absent 18 h), selon
> `superpowers:brainstorming`. Les questions tranchées sans lui sont listées en § 10 : **à valider**.
> Plan d'exécution : `docs/superpowers/plans/2026-12-07-v06-m-moteur-dependances.md`.

## 1. Contexte et décision du propriétaire

Décision de Tanguy du 2026-12-07 (**D13b**, reportée dans la feuille de route v1.0 § 6) :

- le partage d'une carte (`map`) référencée par une app reste **strict** : aucune lecture transitive
  via l'app ; le widget carte affiche « Carte introuvable ou non partagée. » à qui ne peut pas lire la
  carte (D13 : le widget carte référence un item `map`, livré par le couloir UX v0.5-F ; la feuille de
  route écrit « accès refusé » : c'est la même règle, formulée sans révéler l'existence de la carte,
  et ce libellé « introuvable ou non partagée » fait foi) ;
- mais le produit doit **suggérer** le partage des dépendances quand on partage un item, et montrer
  sur **chaque page d'item** un vrai moteur d'analyse et de visualisation des dépendances, avec
  « résoudre automatiquement les incohérences » : partage manquant, référence cassée, carte ou
  collection illisible par le public d'une app publiée ;
- le couloir fait partie de la 1.0 et s'exécute **avant le tag v0.6.0** (1.0-rc).

## 2. Ce qui existe déjà (lu dans le code, pas dans les récits)

| Brique | Où | Ce qu'elle fait réellement |
|---|---|---|
| Graphe de dépendances | `core/app/lineage/service.py` | `build_graph(session, tenant_id)` : 3 requêtes (items, collections, révision courante de chaque config du tenant). Arêtes repérées par **nom de clé** (`REF_KEYS` : `collectionId`, `datasetId`, `mapItemId`…) n'importe où dans le JSON ; une valeur qui ne désigne aucun item ni collection du tenant est **ignorée en silence**. `visible_nodes()` filtre par `decide()` en 2-3 requêtes. `impact()` (aval transitif) et `lineage()` (amont + aval + arêtes). Prouvé sans N+1 (`tests/test_lineage.py`, 5 000 items < 20 requêtes). |
| Routes | `core/app/lineage/routes.py` | `GET /v1/{items,collections}/{id}/{impact,lineage}` ; cible illisible ⇒ 404 indistinguable d'une absence. |
| MCP | `core/app/mcp/tools/lineage.py` | `get_item_impact` (lecture). |
| Shell | `shell/src/builder/pipeline/LineagePanel.tsx` | Liste « Sources / Utilisé par » sur `ItemDetailPage` et `PipelineBuilderPage`, via `ItemClient.getLineage`. |
| Autorisation | `core/app/sharing/authorization.py` | `decide()` pur ; `can()` ; rôles `viewer`/`editor`/`manager` par groupe ; `share` ⇔ propriétaire ou `manager`. Partages à échéance (`share_active`). |
| Partage d'item | `core/app/items/service.py` | `get_sharing_service` / `set_sharing_service` (lecture + `share` + privilège de kind ; `public` exige `items.publish`), audités `item.share`. `update_item_service` (publication `isPublished`, audit `item.publish`). |
| Partage de collection | `core/app/collections/routes.py:put_sharing` | Logique **en ligne dans la route** (pas de service). `Collection.is_public` = lisible par tous **y compris l'anonyme** ; les collections n'ont pas de « publication » distincte. |
| Publication anonyme | `core/app/public/routes.py` | L'anonyme lit un item si `is_published`, sa config par `/public/configs/by-item`, une collection si `is_public` (`get_readable_collection`, branche `user is None`). |
| Liens de partage | `core/app/configs/guest_access.py` | Délégation **déjà transitive** (sources de l'app, cartes D13) recoupée avec les droits du créateur du lien : rien à faire ici. |
| Couloir UX (v1/ux, non fusionné à la rédaction) | `core/app/configs/map_widgets.py`, `core/app/starter/propagation.py`, `ShareForm.tsx` | D13 livré (widget → `mapItemId`, garde de suppression d'une carte référencée, `validate_map_references`). Plus une **case « Partager aussi les cartes et données utilisées »** (`POST /v1/items/{id}/sharing/propagate`) qui ajoute en aveugle chaque groupe de l'app en `viewer` sur ses dépendances directes, avec **son propre parcours** des références (`_dependencies`) : second graphe, profondeur fixe, ne détecte rien. |

Trous constatés dans le graphe existant :

1. une source `features` d'app (`dataSources[].layer` = id de collection, clé `layer` absente de
   `REF_KEYS`) n'est **pas** une arête ;
2. une couche `raster`/`tiles3d` de carte référence son item par **URL** (`/v1/raster/{id}/…`,
   `/v1/tileset3d/{id}/…`) : pas d'arête non plus ;
3. une référence vers un objet supprimé disparaît du graphe : aucune « référence cassée » n'est
   détectable ;
4. le parcours est sans borne de profondeur (sans danger en mémoire, mais rien ne le limite).

## 3. Objectif et périmètre 1.0

**Objectif :** sur la page de chaque item, l'utilisateur voit ce que l'item utilise et ce qui
l'utilise (liste **et** graphe accessibles au clavier), les incohérences de dépendances qui le
concernent, et peut les corriger en un geste confirmé, **sous ses propres droits**, chaque écriture
auditée. Le dialogue de partage propose les mêmes correctifs juste après un partage.

**Dans le périmètre :**

- 4 vérifications codées en dur (§ 5), pas de moteur de règles ;
- 2 familles de correctifs : accorder la lecture d'une dépendance à une audience (`grant`), retirer
  une référence indisponible dans 2 cas sûrs (`remove_reference`) ;
- REST (2 routes), MCP (2 outils), shell (panneau de page d'item, vue graphe, suggestions dans le
  dialogue de partage) ;
- remplacement du parcours parallèle du couloir UX (`starter/propagation.py`) par le moteur.

**Hors périmètre (post-1.0 ou jamais) :** lecture transitive (refusée par D13b) ; dépendances des
collections vers autre chose (les collections ne consomment rien) ; vérification d'échéance croisée
des partages (une dépendance partagée jusqu'au 1er mars sous une app partagée jusqu'au 1er juin) ;
vérification par utilisateur individuel (le partage est par groupe) ; graphe interactif avec
zoom/déplacement ; recalcul en tâche de fond ou cache ; page de détail de collection.

## 4. Modèle des arêtes

Une arête `A → B` = « A utilise B ». Le graphe reste **dérivé des configs à la demande, sans table**
(ARC4-F15). Ce couloir l'étend dans `app/lineage/service.py`, sans en créer un second :

| Consommateur (kind) | Référence (clé ou forme) | Dépendance | Arête de rendu ? |
|---|---|---|---|
| `app`, `dashboard`, `site` | widget carte `props.mapItemId` (D13) | `map` | oui |
| `app`, `dashboard`, `site` | `dataSources[].datasetId`, `props.datasetId` | `dataset` | oui |
| `app`, `dashboard`, `site` | `dataSources[].layer` (source `service == "core"`, ni `static` ni `datasetId` ; une source externe porte un nom de couche WMS/WFS/ArcGIS, pas un id) — **nouveau** | collection | oui |
| `map` | `layers[].collectionId` | collection | oui |
| `map` | `layers[].url` de la forme `/v1/{raster,tileset3d,terrain3d,collections}/{id}/` — **nouveau** | `raster`, `tileset3d`, `terrain3d`, collection | oui |
| `dataset` | `collectionId` ; `arcgisItemId` | collection ; `external` | oui |
| `dataset` | `sourcePipelineId` ; `crossFilterLinks[].targetDatasetId` | `pipeline` ; `dataset` | non ; oui |
| `bookmark` | `appId` | `app`/`dashboard`/`site` | oui |
| `pipeline` | `params.collectionId` des nœuds | collection | non |
| `alert` | `datasetItemId` | `dataset` | non |
| `report` | `bookmarkItemId` | `bookmark` | non |

**Arête de rendu** : celle que le lecteur du consommateur doit pouvoir suivre pour voir le
consommateur fonctionner. Règle codée par kinds, sans métadonnée par clé :
consommateur ∈ `RENDER_CONSUMERS = {app, dashboard, site, map, dataset, bookmark}` **et** dépendance
∈ `RENDERED = {map, dataset, collection, raster, tileset3d, terrain3d, external, app, dashboard,
site}`. Les pipelines, alertes et rapports s'exécutent sous leur propriétaire : leurs arêtes servent
au lignage et aux références cassées, jamais aux contrôles d'audience.

Les références par URL ne sont jamais vérifiées par C4 (une URL peut être externe), **ni quand l'id
désigne un objet absent, ni quand il désigne un objet illisible** : elles ne créent qu'une arête de
lignage, et seulement si l'id désigne un objet du tenant.

**Références vérifiées (C4)** : `Graph.checked_refs` = toutes les valeurs, résolues ou non, des clés
`DANGLING_KEYS` (`collectionId`, `withCollectionId`, `datasetId`, `datasetItemId`, `targetDatasetId`,
`arcgisItemId`, `mapId`, `mapItemId`, `bookmarkItemId`, `appId`, `layer`) dans la config d'un
consommateur de `DANGLING_SOURCES` (`app`, `dashboard`, `site`, `map`, `dataset`, `bookmark`,
`alert`, `report`). Le critère ne dépend que de la clé et du kind du consommateur, **jamais de
l'existence de la cible** : `sourcePipelineId`, `pipelineItemId`, `pipelineId`, `itemId`, les
`params` des pipelines et les URL ne sont jamais signalés (relecture 2026-12-08, B1 : un critère
« arête vers un illisible, toute clé » confronté à « référence sans objet, certaines clés » était un
oracle d'existence).

**Profondeur** : `MAX_DEPTH = 5` (le plus long chemin de rendu réel : bookmark → app → dataset →
collection = 3 ; report → bookmark → app → map → collection = 4 en lignage). Les références des
objets de profondeur 5 sont vérifiées contre des cibles dont la lisibilité est connue (parcours de
lisibilité à 6) : la borne ne produit jamais de faux « introuvable ». Si un objet de profondeur 5 a
encore une dépendance de rendu lisible, le rapport porte `truncated: true` (« analyse limitée à 5
niveaux »), distinct de toute incohérence.

## 5. Les quatre vérifications

Toutes partent de l'item racine R (lisible par l'acteur, 404 sinon) et descendent par les arêtes de
rendu, **uniquement à travers des consommateurs que l'acteur peut lire** (on ne lit jamais la config
d'un objet illisible, même pour la compter).

| # | Code | Condition | Audience |
|---|---|---|---|
| C1 | `missing_access` | R est partagé à un groupe G (partage actif) et une dépendance D atteinte n'est lisible par G ni par partage actif, ni par `is_public`/`is_published` | `{type: "group", id, name}` |
| C2 | `missing_access` | R est `is_public` (tout le tenant) et D n'est ni `is_public` ni `is_published` (item) / ni `is_public` (collection) | `{type: "tenant"}` |
| C3 | `missing_access` | R est `is_published` (anonyme) et D n'est pas `is_published` (item) / `is_public` (collection) | `{type: "anonymous"}` |
| C4 | `unavailable_reference` | une référence vérifiée (§ 4, `checked_refs`) de la config d'un consommateur lisible (R ou une dépendance atteinte) ne désigne **aucun objet lisible par l'acteur** (absent ou illisible, indistinctement) | — |

C1 à C3 ne sont calculées que si l'acteur peut **gérer le partage** de R : `can(share)` **et** le
privilège du kind de R (`privilege_for_kind`), exactement la garde de `get_sharing_service` — ce
sont les seuls à voir déjà ses groupes. Sinon la réponse porte `sharingChecked: false` et seules les
C4 apparaissent.

**Pourquoi C4 fusionne « absent » et « illisible »** : distinguer les deux révélerait l'existence
d'un objet que l'acteur ne peut pas lire (§ 7). Le message est « Référence introuvable ou non
partagée avec vous » — la même formulation que le widget carte de D13.

## 6. Correctifs (« résolution automatique »)

Un correctif est **proposé** dans la réponse d'analyse, **appliqué** seulement sur demande explicite
(`POST …/dependencies/fixes` avec la liste des `fixId` cochés, après une confirmation qui énumère
chaque changement), **sous les droits de l'acteur**, chaque dépendance dans son propre savepoint,
chaque écriture auditée avec `payload.fixedFrom = <id de R>`. Le serveur **recalcule** l'analyse
avant d'appliquer et n'applique qu'un `fixId` encore proposé : l'endpoint n'est pas un moyen
détourné de partager n'importe quoi.

| Incohérence | Correctif | Écriture réutilisée | Droits exigés de l'acteur |
|---|---|---|---|
| C1 sur un item D | ajouter G en `viewer` sur D (partages existants conservés) | `set_sharing_service` | `share` sur D + privilège de kind |
| C1 sur une collection D | ajouter G en `viewer` sur D | `set_collection_sharing_service` (extrait de la route) | `share` sur D (ou `admin.collections.manage`) |
| C2 sur un item D | rendre D `is_public` | `set_sharing_service(public=True)` | `share` + `items.publish` |
| C2 sur une collection D | rendre D `is_public` — **marqué `broader: true`** : une collection publique l'est aussi pour l'anonyme | `set_collection_sharing_service` | `share` + `items.publish` |
| C3 sur un item D | publier D (`isPublished`) | `update_item_service` | `share` + `items.publish` |
| C3 sur une collection D | rendre D `is_public` | `set_collection_sharing_service` | `share` + `items.publish` |
| C4, couche d'une carte dont le `collectionId` est indisponible (une couche par URL n'est jamais signalée, § 4) | retirer la couche de la carte | `save_config_by_item` (extrait de `PUT /configs/by-item`) | `write` sur la carte + `maps.manage` |
| C4, `mapItemId` d'un widget carte indisponible | retirer `mapItemId` (le widget retombe sur la vue par défaut, comportement D13) | `save_config_by_item` | `write` sur l'app + privilège de son kind |
| C4, autres cas (source de données d'app, alerte, rapport, bookmark) | **aucun correctif automatique** : lien « Ouvrir » vers l'éditeur/la page du consommateur | — | — |

Chaque correctif porte `allowed` (calculé pour l'acteur avec **les gardes exactes du service
réutilisé**, privilège de kind compris : sinon un correctif `allowed` finirait `rejected`) et, sinon,
`reason` : `share_required` (aussi quand manque le privilège du kind de D), `publish_rights_required`
ou `write_required` (aussi quand manque le privilège du kind du consommateur).
Une erreur d'écriture d'un correctif (`ApiError`, config stockée devenue invalide sous le schéma
strict, conflit d'intégrité) annule ce seul correctif (`rejected`) dans son savepoint, jamais le lot. Un correctif non permis reste
affiché avec le nom du propriétaire de D (D est lisible par l'acteur, son propriétaire est déjà
visible dans `ItemRead.owner`) : « Demandez à <propriétaire> ».

Jamais : retrait d'un partage, rétrogradation, rôle supérieur à `viewer`, correctif sans
confirmation, correctif sur un objet que l'acteur ne lit pas.

## 7. Confidentialité : ce que le moteur ne révèle jamais

Invariant testé : **la réponse d'analyse d'un acteur ne contient ni l'existence, ni le titre, ni le
kind, ni la configuration, ni le partage d'un objet qu'il ne peut pas lire.**

- Un objet illisible n'apparaît que par l'**id brut** qui figure déjà dans une config que l'acteur lit
  (C4) ; la sortie est **identique octet pour octet** que l'objet existe (illisible) ou non (test).
- On ne descend jamais à travers un objet illisible (sa config n'est pas lue).
- Les audiences (groupes de R) ne sont exposées qu'à qui peut gérer le partage de R (`share` +
  privilège du kind de R, comme `GET /sharing`).
- Le lignage conserve sa règle existante (`hiddenCount` : compte sans nommer).
- Le seul fait nouveau exposé sur une dépendance D **lisible** est booléen : « G (groupe de R) ne lit
  pas D ». C'est l'objet même de la suggestion ; accepté (§ 10, Q5).
- MCP : mêmes fonctions de service, mêmes règles, écriture refusée sans scope `mcp:write` et en mode
  lecture seule.

## 8. Surfaces

### 8.1 REST

- `GET /v1/items/{item_id}/dependencies` → `DependencyReport` :
  `{target, nodes, edges, hiddenCount}` (identiques à `GET …/lineage`, que la page n'appelle plus) +
  `sharingChecked: bool` + `truncated: bool` (§ 4, profondeur) + `issues: Issue[]`.
  `Issue = {id, code, consumer: NodeRef, dependency: NodeRead | null, ref: str | null,
  audience: Audience | null, ownerName: str | null, fix: Fix | null}` ;
  `Fix = {id, kind: "grant" | "remove_reference", broader: bool, allowed: bool, reason: str | null}`.
  Ordre stable : `missing_access` (ordre de parcours des dépendances, puis audience), puis
  `unavailable_reference` (ordre de parcours des consommateurs, puis id brut).
- `POST /v1/items/{item_id}/dependencies/fixes`, corps `{fixIds: string[]}` (1 à 100) →
  `{applied: string[], skipped: [{fixId, reason}]}` ; `reason ∈ {not_offered, share_required,
  publish_rights_required, write_required, broader_not_allowed, rejected}` (`broader_not_allowed` :
  MCP sans `allowBroader`, jamais émis par REST). Refusé aux clés d'API (`forbid_api_key`,
  comme les liens de partage) et en mode lecture seule.
- **Supprimée** : `POST /v1/items/{item_id}/sharing/propagate` (couloir UX, jamais publiée dans une
  release) — remplacée par les correctifs `grant` (§ 10, Q3).

### 8.2 MCP

`get_item_dependencies(itemId)` (lecture) et `fix_item_dependencies(itemId, fixIds, allowBroader =
false)` (écriture, `@write_tool`, destructif au sens des annotations car il peut réécrire une
config) : mêmes services, catalogue `docs/guides/mcp-outils.md` régénéré. Sans `allowBroader: true`,
un correctif `broader` est sauté (`broader_not_allowed`) : l'agent ne l'envoie qu'après accord
explicite de l'utilisateur sur cette exposition (Q15). Non ajoutés à
l'allowlist du copilote (ses écritures passent par une confirmation HMAC propre ; hors périmètre).

### 8.3 Shell (via `ItemClient` exclusivement)

- `ItemClient.getDependencies(itemId)` / `applyDependencyFixes(itemId, fixIds)` ; hooks
  `useDependencies`, `useApplyDependencyFixes` (invalidation de `["dependencies"]`, `["sharing"]`,
  `["item"]`).
- **`DependenciesPanel`** remplace `LineagePanel` sur `ItemDetailPage` (le `LineagePanel` reste sur
  `PipelineBuilderPage`) :
  - en tête, « Incohérences (n) » : une ligne par incohérence, message localisé selon code et
    audience, bouton « Corriger » si `allowed`, raison sinon ; « Tout corriger (k) » ouvre un
    `ConfirmDialog` qui **liste chaque changement** (et signale en avertissement les `broader`) ;
    toast de bilan (appliqués / ignorés) ;
  - sélecteur `Segmented` « Liste » / « Graphe » (état dans l'URL : `?deps=graph`) ;
  - **liste** : « Utilise » / « Utilisé par » (le contenu actuel de `LineagePanel`), pastille sur
    les nœuds en incohérence ;
  - **graphe** : colonnes par profondeur (amont à gauche, item au centre, aval à droite), nœuds =
    liens (items) / boutons (collections, item courant ; le bouton épingle le surlignage de ses
    arêtes, `aria-pressed`) HTML natifs dans des listes `<ol>` étiquetées — jamais un élément non
    interactif rendu focalisable (`jsx-a11y`) —, arêtes en SVG `aria-hidden` ;
    au focus d'un nœud, ses arêtes sont surlignées et `aria-describedby` énonce « utilise … ;
    utilisé par … » ; ordre de tabulation = colonnes de gauche à droite. Pas de bibliothèque de
    graphe (`@xyflow/react` est installé mais apporte zoom/drag inutiles ici et un coût d'accessibilité).
- **Suggestions de partage** dans `ShareForm` (tout kind d'item, pas seulement les apps) : après un
  enregistrement réussi, le formulaire relit `GET …/dependencies` ; s'il existe des `missing_access`,
  il affiche « Ces éléments ne sont pas visibles pour les destinataires », chaque correctif `grant`
  `allowed`, **seuls les partages en lecture à un groupe nommé étant cochés par défaut** : un
  correctif qui élargit l'audience au-delà d'un groupe (audience `tenant`, publication anonyme,
  `broader`) est proposé **décoché**, avec l'avertissement `broader` le cas échéant (Q15) ; boutons
  « Appliquer (n) » et « Ignorer ». Remplace la case aveugle du couloir UX.
- `ShareSuggestions` **remplace** aussi le bouton « Partager la source » (`UnsharedSource`, j13-008) de
  `ShareForm` et la case de propagation UX-03 : un seul mécanisme de suggestion. `PublishDialog`
  (j03-012) est conservé (Q14).

i18n : clés fr + en dans le domaine `automation` (le typage `Record<keyof …>` impose la parité).

## 9. Performances

- Une analyse = `build_graph` (3 requêtes, inchangé) + visibilité (≤ 3) + partages de R (1) +
  partages des dépendances (2 : items, collections) + rôles de l'acteur sur les dépendances (2) +
  privilège de publication (1) + privilèges de kind (≤ 1 par privilège distinct) + configs des
  consommateurs à référence retirable (1) + noms de groupes et de propriétaires (2). **Constant**, indépendant de la taille du tenant : test de comptage
  de requêtes (< 30 sur 2 000 items, analyse + correctifs recalculés), même patron que `test_graph_of_5000_items…`.
- La page appelait déjà `GET …/lineage` (un `build_graph` par affichage) : elle appelle
  `GET …/dependencies` **à la place**, coût de page inchangé à 6-8 requêtes près.
- Application des correctifs : recalcul (constant) + une écriture par correctif, plafond 100 par appel.
- Pas de cache (D1 : instance dédiée ; le graphe complet tient en mémoire jusqu'à ~10^4 items,
  mesuré par l'existant) — à revoir si un tenant dépasse 10^4 configs (Écarts du plan).

## 10. Décisions prises en l'absence du propriétaire — à valider

| # | Question | Choix (le plus simple et réversible) | Alternative écartée |
|---|---|---|---|
| Q1 | Un second graphe dédié ? | **Non** : extension de `app/lineage/service.py` (arêtes `layer` et URL, `flags`, `dangling`, borne de profondeur) | graphe typé par kind |
| Q2 | Moteur de règles ? | **Non** : 4 vérifications codées (C1-C3 partagent le code `missing_access` avec une audience) | règles déclaratives |
| Q3 | Que faire de `POST /items/{id}/sharing/propagate` (UX) ? | **Supprimer** (jamais publié dans une release) ; le dialogue de partage utilise les correctifs | le garder en enveloppe du moteur (2 chemins d'écriture) |
| Q4 | Suggestions avant ou après l'enregistrement du partage ? | **Après** (l'analyse lit l'état réel, aucune simulation) | aperçu « et si » côté serveur |
| Q5 | Exposer « G ne lit pas D » à un acteur qui lit D sans pouvoir en gérer le partage ? | **Oui** (booléen, c'est l'objet de la suggestion ; réservé à qui gère le partage de R) | ne montrer que les D partageables |
| Q6 | Rôle accordé par un correctif | **`viewer` uniquement**, jamais de retrait | recopier le rôle de R |
| Q7 | Collection et audience « tenant » | correctif proposé mais **`broader: true`** (une collection publique l'est aussi pour l'anonyme), avertissement explicite, jamais pré-coché ni appliqué par le MCP sans `allowBroader` (Q15) | ne pas proposer |
| Q8 | Références cassées corrigées automatiquement | **2 cas** : couche de carte, `mapItemId` de widget ; le reste = lien « Ouvrir » | réécriture générique des sources de données |
| Q9 | Profondeur | `MAX_DEPTH = 5` | illimitée (l'existant) |
| Q10 | Absent vs illisible | **une seule incohérence** `unavailable_reference` (aucune fuite d'existence) | deux codes |
| Q11 | Vue graphe | colonnes HTML + SVG décoratif, sans bibliothèque | `@xyflow/react` |
| Q12 | ADR | **aucun** : la décision D13b est dans la feuille de route ; aucune table, aucun document déclaratif nouveau | ADR 0034 |
| Q13 | Migrations | **aucune** (tout est dérivé des configs) ; plage réservée au besoin : 0330-0339 | — |
| Q14 | Contrôle avant publication (`PublishDialog`, j03-012) | **conservé tel quel** : il simule l'audience anonyme avant d'avoir publié, ce que DEPS ne fait pas (pas de « et si ») ; il ignore les cartes D13 — à ouvrir en REV (tâche 13) | l'aligner sur DEPS par un paramètre `audience=anonymous` simulé |
| Q15 | Pré-cocher un correctif qui élargit l'audience ? (décision du **contrôleur**, 2026-12-08, propriétaire absent, choix prudent — **à valider par Tanguy**) | **Non** : dans `ShareSuggestions`, seuls les partages `viewer` à un groupe/utilisateur nommé sont pré-cochés ; `tenant`, publication anonyme et `broader` sont proposés décochés. MCP : `fix_item_dependencies` saute un correctif `broader` sauf `allowBroader: true` (testé) | tout pré-cocher avec un avertissement (« confirmé mais pas délibéré », contraire à « jamais d'élargissement silencieux ») |
| Q16 | Que vérifie C4 ? | les seules clés `DANGLING_KEYS` sous un consommateur de `DANGLING_SOURCES`, que la cible existe ou non (§ 4) ; jamais les URL ni les références de pipeline | signaler toute arête vers un objet illisible (oracle d'existence : relecture B1) |

## 11. Tests (résumé ; détail dans le plan)

- **Cœur** (PostGIS réel, `core_db`) : arêtes nouvelles (`layer`, URL) et `dangling` ; C1-C4 ;
  fuite (rapport **entier** identique absent/illisible pour une racine pipeline, un dataset
  `sourcePipelineId`, une couche par URL et un widget carte ; aucun titre d'objet illisible ; pas de
  descente à travers un illisible ; audiences masquées sans `share` ou sans privilège de kind) ;
  profondeur (`truncated`, jamais de faux « introuvable » à la borne) ; correctifs appliqués sous les droits de l'acteur,
  savepoint par correctif, audit `fixedFrom`, `not_offered` pour un id forgé, aucun retrait ;
  nombre de requêtes constant ; MCP (lecture, écriture, `broader` refusé sans `allowBroader`,
  refus en lecture seule, inventaire littéral de `test_mcp_read_only_mode.py`).
- **Shell** (Vitest) : panneau (incohérences, confirmation listant les changements, liste, graphe au
  clavier, `aria-describedby`), suggestions du dialogue de partage, client.
- **E2E** (Playwright, cœur mocké) : `item-dependencies.spec.ts` — page d'une app publiée avec une
  carte non publiée et une référence cassée → « Tout corriger » → confirmation → état propre ; vue
  graphe parcourue au clavier ; partage d'une app à un groupe → suggestions → « Appliquer ». Audit
  a11y de la page (axe) dans la même spec.
