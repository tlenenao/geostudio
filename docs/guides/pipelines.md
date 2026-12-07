# Automatiser avec les pipelines

Un pipeline est un **graphe d'opérations** (lecteurs, transformations, écritures)
exécuté par le moteur DuckDB du cœur, en tâche de fond. Il est activé par
`CORE_ETL_ENABLED=true` (déjà vrai dans la stack packagée) et requiert le privilège
`automation.manage`.

## Construire

1. **Automatisation → Pipelines → Nouveau**, ou l'assistant (wizard) qui génère un
   premier graphe.
2. Glisser des nœuds depuis la **palette** (recherche, récents) et relier les
   ports au clic ou au clavier.
3. **Lecteurs** : collection, fichier S3, REST, Postgres, entrepôts et bases
   externes. Les identifiants vivent dans le **coffre de secrets** (AES-GCM,
   jamais en clair dans la configuration) ; un secret est lié à une URL/portée.
4. **Transformations** : filtrer, joindre, regrouper, reprojeter, géométrie,
   texte, dates, appel HTTP par ligne, géocodage… Le catalogue réel de votre
   instance est `GET /v1/pipelines/ops` — c'est la référence, pas une liste figée.
5. **Écritures** : `writer.collection` (insertion, mise à jour, *upsert*,
   suppression ; les lignes rejetées vont dans une table `<cible>__rejected`).

> Toutes les opérations du catalogue sont testées ; celles qui parlent à un service
> tiers sont rejouées contre le vrai service en CI. La palette du builder s'ouvre sur
> les « Essentiels » (18 opérations) ; un bouton déplie tout le catalogue.

## Unités des distances

Toute distance d'une opération (tampon, simplification, accrochage, jointure à distance,
plus proches voisins, densification, découpe, fusion, nettoyage de couverture, arrondi)
porte un paramètre `unit` :

- `meters` (**défaut**) : mètres — et m² pour les surfaces — **au sol**, quel que soit le
  CRS des données. Le calcul se fait dans une projection azimutale équidistante locale.
- `native` : unités du CRS d'entrée (degrés pour EPSG:4326, mètres pour Lambert-93).

`meters` exige un SRID connu (sinon : déclarer le SRID avec `transform.setSrid`).
Les opérations de surface (`cleanAreaGapsOverlaps`, `amalgamateAreas`) en `meters`
travaillent dans un repère unique centré sur l'emprise de l'entrée : elles refusent une
emprise de plus de 1 000 km de rayon (la France
métropolitaine, Corse comprise, en fait environ 800 ; un `groupBy` n'y change rien : c'est
l'emprise de toute l'entrée qui compte) ou traversant l'antiméridien (découper l'entrée ou
passer `unit='native'`). `chop` sans `maxLength` (découpe au nombre de sommets) n'a pas
de distance et s'exécute en natif.
Les pipelines enregistrés avant la v0.3 ont été figés en `native` par la migration 0200 :
leur résultat ne change pas. `roundCoordinates` convertit la grille de façon conservatrice
(grille au moins aussi fine que demandée).

## Exécuter

- **Aperçu** d'un nœud (échantillon, tri, pagination) avant d'exécuter ; l'aperçu
  est limité aux lectures sans effet de bord.
- **Exécuter** à la demande, avec des **paramètres de run** ; le détail de chaque
  run (nœuds, durées, rejets, tentatives) est consultable.
- **Planifier** (cron) ou déclencher par **webhook entrant** (jeton dédié) ou par
  dépôt de fichier S3. Un run peut être annulé ; les échecs sont repris par nœud.

## Fraîcheur du lac

`reader.collection` (et la seconde collection d'une jointure, intersection ou comptage par
`withCollectionId`) lit le **lac** analytique, alimenté en continu depuis la base par
réplication (CDC) : il peut avoir quelques secondes de retard sur la base.

- Le détail d'un run indique, par lecteur, **de quand datent ses données**
  (`lakeAsOf`, `joinLakeAsOf`) ; les exploitants (`settings.instance.manage`) voient
  aussi le retard en octets de WAL (`lakeLagBytes`).
- **Lire un lac à jour** : `waitForLake: true` sur `reader.collection` fait attendre le
  run, avant la lecture, que le lac ait rattrapé toutes les écritures faites en base
  jusqu'à cet instant. `maxWaitSeconds` borne l'attente (1 à 900, défaut 120) : à
  l'échéance, le run **échoue** explicitement (réplication en retard ou arrêtée) au lieu de
  lire des données périmées. L'attente a lieu **une fois par run** : les lecteurs suivants
  du même run profitent de la première. Jamais d'attente en **aperçu** ; option
  indisponible sans base du cœur (exécution desktop).

## Brancher le reste

- **Alertes** : une règle de seuil notifie (email/webhook) au changement d'état.
- **Rapports** : une vue enregistrée (bookmark) rendue en PDF/PNG sur cron.
- **Lineage** : *Impact* montre ce qui dépend d'un jeu de données avant de le
  modifier (aussi via l'outil MCP `get_item_impact`).
