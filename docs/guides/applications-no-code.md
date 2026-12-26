# Construire une app, un dashboard ou un site sans code

Apps et dashboards partagent **un seul moteur** : une configuration déclarative
(JSON schématisé) rendue en mode édition, aperçu ou exécution. Rien n'est caché
hors de cette configuration — c'est ce qui permet aussi de la générer par un
agent ([MCP](mcp.md)) ou le copilote du builder, qui peut aussi répondre par une
[carte interactive](copilote-reponses-interactives.md) à insérer dans l'app.

## Créer

**Nouveau → App** (ou Dashboard, Site). Le builder s'ouvre sur un canevas en
grille responsive (réglage par point de rupture).

## Les briques

- **Sources de données** : collection, jeu de données partagé (*dataset*),
  GeoJSON statique, enregistrements saisis à la main. Un dataset est un objet du
  catalogue réutilisable : **Promouvoir en jeu de données partagé** depuis une
  source, avec colonnes calculées et métriques nommées.
- **Filtre du dataset** : une condition `champ=valeur` par ligne (aussi
  `champ__in=a,b`, `champ__gte=…`, `champ__lte=…` ; 20 au plus). Il définit ce que
  le dataset « compte » (les dossiers ouverts, l'année en cours…) et s'applique
  partout où ses métriques s'appliquent : widgets, export, alertes, outils MCP,
  sources ArcGIS. Pour une même clé, il l'emporte sur le filtre du widget.
  **C'est un filtre de présentation, pas une frontière d'accès** : quiconque lit
  la collection source peut lire les lignes hors filtre (par exemple par
  `/collections/{id}/items`). Pour restreindre l'accès, utilisez les droits de
  partage, les limites géographiques et le masquage de champs sensibles.
- **Widgets** : carte, tableau, graphique, indicateur (KPI), filtre, formulaire
  généré depuis le schéma de la collection, fiche d'entité, texte, image, onglets,
  lecteur temporel… Chaque widget se lie à une source.
- **Variables typées** et **bus d'actions** : cliquer une ligne du tableau peut
  filtrer le graphique (`setFilter`), ouvrir un formulaire, naviguer.
- **Expressions (CEL)** : conditions d'affichage (`visibleWhen`), colonnes
  calculées, liaisons dynamiques. Le copilote peut proposer l'expression à partir
  d'une phrase.
- **Filtre croisé** : un clic sur un widget filtre les autres, y compris entre
  datasets liés (lien spatial ou clé).
- **Thèmes**, annuler/rétablir (50 niveaux), historique de versions.

## Analyser depuis la carte

Le modèle « Analyse sur carte » relie une carte et un widget Analyse. Choisissez une ou plusieurs entités (clic,
Maj+clic, « Sélectionner une zone », ou les cases de « Entités de la vue » au clavier), puis un outil : l'aperçu se
calcule sur le serveur et s'affiche sur la carte avec sa légende. « Enregistrer en collection » le conserve.

Outils ajoutés pour la carte : plus proche équipement, densité par hexagones et regroupement de points.

Une collection qui vient d'être créée ou remplie n'est analysable qu'après une trentaine de secondes : le widget invite
alors à réessayer.

Une source de données de type « Analyse » applique un outil à une autre source `features` de l'app et se recalcule
quand les filtres de celle-ci changent. Une carte, un tableau ou un graphique s'y branche comme à toute source.

- **Filtre** : visez un widget relié à la source d'entrée ; un filtre posé sur l'analyse elle-même est sans effet.
- **Connexion requise** : un visiteur anonyme voit une invitation à se connecter. Une app exportée ne calcule pas
  l'analyse.
- **Limites** : 1 000 entités sélectionnées ; 5 000 entités affichées ; l'aperçu d'isochrones traite les 5 premières
  entités ; le regroupement refuse une emprise de plus de 1 000 km de rayon.

## Prévisualiser, publier, exporter

- **Aperçu** : même rendu que l'exécution, sans enregistrer.
- **Enregistrer** puis partager/publier depuis le catalogue (garde anti-écrasement
  `If-Match` : un conflit de versions est signalé, jamais écrasé).
- **Intégrer** dans un autre site : lien d'intégration `/embed/<jeton>` (les droits
  du lien sont recoupés avec ceux de son créateur).
- **Exporter** un bundle : Statique, Connecté ou Autoporté (conteneur + snapshot).

## Sites

Un **Site** assemble des pages (widgets de contenu, fiches de jeux de données,
téléchargement) servies sous `/sites/<slug>`.
