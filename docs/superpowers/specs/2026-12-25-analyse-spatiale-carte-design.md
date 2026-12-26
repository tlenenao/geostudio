# Analyse spatiale liée à la carte — design

**Date** : 2026-12-25. **Statut** : validé par Tanguy (design et quatre arbitrages ci-dessous).
**Origine** : audit externe « Fonctionnalités & vision produit (thème 14) », vérifié contre le code.

## 1. Problème

Le widget `analysis` (ARC-25) expose treize outils, mais il est isolé : `events: []`, `actions: []`
(`shell/src/builder/widgets/analysis.tsx`). La carte ne sélectionne qu'une entité (`itemSelected`), le résultat
d'une analyse n'est affiché nulle part, et `directions` émet une géométrie que la carte sait seulement surligner.
« Tampon de 500 m autour des points choisis, visible tout de suite » demande de créer une collection.

## 2. Arbitrages (Tanguy, 2026-12-25)

| Sujet | Décision |
|---|---|
| Calendrier | Dans la 1.0 |
| Calcul de l'aperçu | Serveur seul : ni Turf ni second moteur |
| Outils | Plus proche équipement, densité, clustering |
| Accès anonyme | Connexion requise, message clair, avertissement à l'auteur |

L'audit demandait « aucune nouvelle op » : inexact. `transform.neighborFinder` compare un jeu à lui-même et aucun
clustering n'existe. Deux ops sont donc ajoutées.

## 3. Lot 1 — aperçu sur la carte

### 3.1 Cœur : filtrer l'entrée d'une analyse
`AnalysisRequest` gagne `filters`, `bbox` et `geomIntersects` (filtre croisé spatial), de même forme et de même
validation que `AggregateRequestBody`. Une sélection est le filtre `<pk>__in`. Le filtre devient un nœud placé juste après le
reader, donc après le retrait des champs masqués : filtrer sur un champ masqué ou inconnu rend 422, sans dire
lequel des deux. Au plus 1 000 valeurs dans un `__in`. Le plafond `core_analysis_max_features` reste vérifié sur
la collection entière (borne de lecture). Le chemin de lecture, les droits et le refus des limites géographiques
ne changent pas. Sans filtre, le pipeline généré est identique à aujourd'hui.

### 3.2 Carte : sélection multiple
- Clic : sélection simple (`itemSelected`, inchangé). Maj+clic : ajoute ou retire. Bouton « Sélectionner une
  zone » : rectangle dessiné ; les entités visibles de la couche liée qui l'intersectent sont sélectionnées.
- Événement `selectionChanged` : `{ collectionId, pkColumn, ids, count, truncated }`, `ids` borné à 1 000.
- Équivalent clavier : liste des entités de la carte existante (`MapFeatureList`), avec case à cocher.
- Bouton « Effacer la sélection », et Échap. Entités sélectionnées surlignées.
- Inactif en mode édition. L'emprise et la mesure gardent leurs gestes ; un seul outil actif à la fois.

### 3.3 Widget Analyse
- Action `setSelection` : remplit la source et limite l'analyse aux entités reçues ; la puce « 12 entités
  sélectionnées » permet de revenir à la collection entière.
- Aperçu automatique : après 400 ms sans changement, dès que les paramètres sont complets **et** qu'une sélection
  est active. Une requête dépassée est annulée. Sans sélection, le bouton « Lancer » reste nécessaire.
- Événement `resultComputed` : `{ tool, featureCollection, truncated }`, puis `resultCleared`.
- L'enregistrement en collection garde le même filtre que l'aperçu.

### 3.4 Carte : résultat temporaire
- Actions `showResult` et `clearResult`. `showResult` accepte `featureCollection` ou `geometry` (cas de
  `directions`, sans modifier son événement).
- Couche au-dessus des autres, jamais enregistrée dans la config. Au plus 5 000 entités (borne du cœur).
- Style et légende automatiques par `resultSymbology(tool, featureCollection)` dans `mapSymbology.ts` :
  isochrone = une couleur par `contour_minutes`, comptage et densité = rampe sur la valeur, clustering = couleur
  par `cluster_id` (hors groupe en neutre), voisin = rampe sur la distance, autres = couleur unie translucide.
- Nouveau modèle d'application « Analyse sur carte » : carte et analyse déjà reliées.

## 4. Lot 3 — trois outils

| Outil | Op | Paramètres | Colonnes ajoutées |
|---|---|---|---|
| `nearest` Plus proche équipement | **nouvelle** `transform.nearest` (deux jeux) | `count` 1–10, `maxDistance` m (défaut 10 000) | champs de l'équipement préfixés `near_`, puis `nearest_distance`, `nearest_rank` |
| `density` Densité par maille | `transform.h3Aggregate` | `resolution` 4–10 (défaut 8) | `h3Cell`, `count` |
| `cluster` Regroupement de points | **nouvelle** `transform.cluster` (DBSCAN) | `distance` m, `minPoints` 2–100 (défaut 5) | `cluster_id` (vide = hors groupe) |

- Distances en mètres, à vol d'oiseau, comme les ops existantes ; ce n'est pas un temps de trajet.
- `transform.h3Aggregate` suppose des coordonnées WGS84 : l'outil `density` insère une reprojection si la source
  est dans un autre CRS.
- Les deux ops sont des `OperationContract`, donc aussi disponibles dans l'éditeur de pipelines.
- DBSCAN : exécution déterministe, au plus 50 000 points et 5 millions de couples voisins ; au-delà, erreur lisible.

## 5. Lot 2 — sources réactives

- `DataSource.type` accepte `analysis`, avec `analysis: { inputSourceId, tool, params, otherCollectionId? }`.
  L'entrée est une source `features` du cœur de la même app ; une source d'analyse ne peut pas en alimenter une
  autre. Le cœur valide cette forme à l'enregistrement.
- `DataContext` calcule la requête effective de la source d'entrée (filtres, variables, contexte global, sélection)
  et la passe à `POST /collections/{id}/analysis`. La clé de cache contient outil, paramètres et requête ; délai de
  400 ms avant recalcul ; dernière réponse affichée pendant le rechargement, comme les autres sources.
- Carte (couche locale), tableau et graphique consomment les enregistrements. Agrégation des graphiques dans le
  navigateur, sur 5 000 entités au plus, avec la mention existante d'échantillon si le résultat est tronqué.
- Éditeur : « Analyse » dans le type de source, choix de l'entrée, de l'outil et formulaire de paramètres partagé
  avec le widget Analyse.
- Anonyme : aucune requête envoyée ; les widgets affichent « Connectez-vous pour voir cette analyse ». L'éditeur
  avertit l'auteur si l'app est publique. Exports statique, autoporté et connecté : refus motivé par source.
- `cluster` et `density` en direct (`live`) : même invalidation que la source d'entrée.

## 6. Hors périmètre

Turf ; chaînage d'analyses ; accès anonyme ; temps de trajet pour `nearest` ; sélection au lasso libre ;
persistance de la sélection.

## 7. Vérification

- **Cœur** : filtre (égalité, `__in`, emprise, champ masqué, champ inconnu, 1 001 valeurs), pipeline inchangé sans
  filtre, chaque op contre un résultat calculé à la main, CRS projeté, dépassement des plafonds, validation de la
  source `analysis`, refus des exports. `test_feature_inventory`, contrats d'op et déterminisme.
- **Shell** : sélection (clic, Maj+clic, rectangle, clavier), délai et annulation, symbologie par outil, source
  réactive, message anonyme. Bundle sous le seuil.
- **E2E** : sélectionner deux points, régler 500 m, voir le tampon sur la carte ; isochrone à trois bandes et sa
  légende ; source « Tampon de… » qui suit un filtre ; visiteur anonyme.
- OpenAPI, types TS, inventaire, guide `limites-et-validation.md`, CHANGELOG et `livre.md` à jour.
