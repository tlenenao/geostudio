# Bilan de fonctionnalités — GeoStudio

**Généré le 2026-12-08** par `uv run python scripts/feature_health_cli.py --repo .. --write`. **Ne pas éditer à la main** : ce fichier est regénéré à chaque clôture de SP.

355 fonctionnalités — santé médiane 98.6 sur 355 mesurables.

La **santé** est calculée (quatre sous-scores, spec §3) ; la **priorité** est déclarée (spec §4). Les deux ne sont jamais moyennées. Le tri est `priorité × (100 − santé)`.

## Par domaine

| Fonctionnalités | Domaine | Santé médiane |
|---|---|---|
| 1 | **Accessibilité** | 97.1 |
| 6 | **Administration** | 98.9 |
| 7 | **Analytique** | 95.4 |
| 3 | **Apps & sites** | 98.7 |
| 34 | **Automatisation** | 98.1 |
| 3 | **Builder** | 98.3 |
| 3 | **Builder — Actions composees** | 100.0 |
| 3 | **Builder — Analytique globale** | 97.6 |
| 5 | **Builder — Automatisation (pipelines)** | 97.4 |
| 5 | **Builder — CEL & expressions** | 100.0 |
| 2 | **Builder — Copilote IA** | 100.0 |
| 1 | **Builder — Cross-filter** | 100.0 |
| 3 | **Builder — Donnees** | 99.1 |
| 2 | **Builder — Export d'app** | 99.5 |
| 1 | **Builder — Modeles** | 100.0 |
| 1 | **Builder — Pages** | 97.6 |
| 3 | **Builder — Requete visuelle** | 100.0 |
| 9 | **Builder — Runtime** | 100.0 |
| 4 | **Builder — SDK & extensions** | 100.0 |
| 1 | **Builder — Theme** | 100.0 |
| 2 | **Builder — Variables** | 96.2 |
| 33 | **Builder — Widgets** | 94.8 |
| 12 | **CI/Qualité** | 100.0 |
| 28 | **Carte** | 98.1 |
| 4 | **Cartes** | 97.2 |
| 8 | **Cartographie** | 98.3 |
| 7 | **Catalogue** | 97.6 |
| 12 | **Catalogue/Items** | 97.6 |
| 1 | **Catalogue/Métadonnées** | 100.0 |
| 6 | **Catalogue/Portails publics** | 96.6 |
| 1 | **Collecte** | 94.3 |
| 14 | **Collections** | 98.4 |
| 2 | **Configs/Alerte** | 98.8 |
| 2 | **Configs/AppConfig** | 98.2 |
| 2 | **Configs/Bookmark** | 99.9 |
| 3 | **Configs/Dataset** | 100.0 |
| 1 | **Configs/Impression** | 96.2 |
| 2 | **Configs/MapConfig** | 97.8 |
| 1 | **Configs/Pipeline** | 100.0 |
| 1 | **Configs/Rapport** | 100.0 |
| 1 | **Configs/Schéma** | 96.9 |
| 4 | **Conformité** | 98.2 |
| 12 | **Données** | 98.5 |
| 2 | **Démarrage** | 98.3 |
| 7 | **Déploiement** | 100.0 |
| 3 | **Export statique** | 100.0 |
| 3 | **Extensibilité** | 99.6 |
| 11 | **Features (OGC API)** | 98.5 |
| 11 | **Fédération des données** | 96.6 |
| 1 | **Gouvernance/Licences** | 100.0 |
| 1 | **IA** | 99.2 |
| 1 | **Interne** | 74.2 |
| 4 | **Navigation** | 100.0 |
| 2 | **Paramètres** | 99.1 |
| 10 | **Plateforme IA** | 98.3 |
| 1 | **Provisioning** | 100.0 |
| 1 | **Recherche** | 100.0 |
| 3 | **Release** | 100.0 |
| 4 | **Réseau/Sécurité** | 100.0 |
| 5 | **Sauvegarde** | 100.0 |
| 3 | **Supervision** | 100.0 |
| 1 | **Sécurité** | 99.7 |
| 1 | **Tâches** | 91.2 |
| 1 | **audit** | 100.0 |
| 8 | **auth** | 99.3 |
| 1 | **i18n** | 98.2 |
| 1 | **instance** | 98.2 |
| 5 | **roles** | 98.0 |
| 3 | **sharing** | 96.4 |
| 1 | **tenants** | 85.7 |
| 4 | **users** | 95.6 |

## Toutes les fonctionnalités

| Domaine | Fonctionnalité | id | Santé | Δ | Priorité | couverture | atteignabilité | garde | dette | oracle |
|---|---|---|---|---|---|---|---|---|---|---|
| Automatisation | Redirections des anciennes URLs de la requête visuelle vers le mode visuel du pipeline | `automatisation-redirections-des-anciennes-urls-de-requete-visuelle` | 40.8 | = | basse (amorcée) | 35.4 | 0.0 | — | 100.0 | — |
| Interne | Galerie interne de composants du kit UI | `interne-galerie-interne-de-composants-du-kit-ui` | 74.2 | = | basse (amorcée) | 35.4 | 100.0 | — | 100.0 | — |
| Builder — Widgets | Widget Carte (symbologie, popup, cross-filter, actions flyTo/highlight) | `builder-widgets-widget-carte-symbologie-popup-cross-filter-actions-flyto-highlig` | 91.6 | = | haute (amorcée) | 86.0 | — | — | 100.0 | — |
| Builder — Widgets | Widget Table (tri, pagination, cross-filter, action setFilter) | `builder-widgets-widget-table-tri-pagination-cross-filter-action-setfilter` | 92.5 | = | haute (amorcée) | 87.5 | — | — | 100.0 | — |
| Builder — Widgets | Widget Indicateur (KPI) avec comparaison de periode et sparkline | `builder-widgets-widget-indicateur-kpi-avec-comparaison-de-periode-et-sparkline` | 93.6 | = | haute (amorcée) | 89.3 | — | — | 100.0 | — |
| Builder — Runtime | Runtime d'app a trois modes (edition/apercu/execution) | `builder-runtime-runtime-d-app-a-trois-modes-edition-apercu-execution` | 93.8 | = | haute (amorcée) | 89.7 | — | — | 100.0 | — |
| Cartes | Export SLD 1.1 d'une symbologie et import/export de style MapLibre | `cartes-export-sld-1-1-d-une-symbologie-et-import-export-de-style-maplibre` | 90.8 | -6.2 | moyenne (amorcée) | 90.3 | 100.0 | 75.0 | 100.0 | — |
| Fédération des données | Garde d'egress SSRF sur toute requête sortante du moteur de moissonnage | `federation-des-donnees-garde-d-egress-ssrf-sur-toute-requete-sortante-du-moteur-` | 94.0 | = | haute (amorcée) | 90.0 | — | — | 100.0 | — |
| Administration | Administration des collections | `administration-administration-des-collections` | 94.2 | = | haute (amorcée) | 85.4 | 100.0 | — | 100.0 | — |
| Automatisation | Catalogue des rapports planifiés (/reports) | `automatisation-catalogue-des-rapports-planifies-reports` | 82.5 | = | basse (amorcée) | 70.8 | — | — | 100.0 | — |
| Tâches | Centre de tâches | `taches-centre-de-taches` | 91.2 | = | moyenne (amorcée) | 91.7 | 75.0 | 100.0 | 100.0 | — |
| Catalogue/Portails publics | Catalogue public consultable sans connexion (/public) | `catalogue-portails-publics-catalogue-public-anonyme-public` | 94.3 | = | haute (amorcée) | 85.7 | 100.0 | — | 100.0 | — |
| Builder — Widgets | Outils de mesure/croquis sur le widget Carte, actifs seulement hors edition | `builder-widgets-outils-de-mesure-croquis-sur-le-widget-carte-actifs-seulement-ho` | 91.6 | = | moyenne (amorcée) | 86.0 | — | — | 100.0 | — |
| Carte | Légende de symbologie (couleurs par classe/catégorie) affichée sur la carte | `carte-legende-de-symbologie-couleurs-par-classe-categorie-affichee-sur-la-carte` | 91.6 | = | moyenne (amorcée) | 86.0 | — | — | 100.0 | — |
| Builder — Automatisation (pipelines) | Canevas DAG de pipeline avec branchements et fusion | `builder-automatisation-pipelines-canevas-dag-de-pipeline-avec-branchements-et-fu` | 92.1 | = | moyenne (amorcée) | 86.9 | — | — | 100.0 | — |
| Builder — Widgets | Formulaire en lecture seule si permission insuffisante ou instance en mode demo | `builder-widgets-formulaire-en-lecture-seule-si-permission-insuffisante-ou-instan` | 94.8 | = | haute (amorcée) | 91.3 | — | — | 100.0 | — |
| Builder — Widgets | Widget Formulaire genere depuis le schema de collection | `builder-widgets-widget-formulaire-genere-depuis-le-schema-de-collection` | 94.8 | = | haute (amorcée) | 91.3 | — | — | 100.0 | — |
| Builder — Widgets | Widget Curseur (plage numerique -> cross-filter) | `builder-widgets-widget-curseur-plage-numerique-cross-filter` | 92.3 | = | moyenne (amorcée) | 87.1 | — | — | 100.0 | — |
| Builder — CEL & expressions | Colonne calculee CEL sur le widget Table | `builder-cel-expressions-colonne-calculee-cel-sur-le-widget-table` | 92.5 | = | moyenne (amorcée) | 87.5 | — | — | 100.0 | — |
| Builder — Widgets | Widget Filtre (texte libre, evenement changed) | `builder-widgets-widget-filtre-texte-libre-evenement-changed` | 92.5 | = | moyenne (amorcée) | 87.5 | — | — | 100.0 | — |
| Builder — Widgets | Widget Liste (selection -> cross-filter) | `builder-widgets-widget-liste-selection-cross-filter` | 92.5 | = | moyenne (amorcée) | 87.5 | — | — | 100.0 | — |
| Builder — Widgets | Widget Tiroir (conteneur lateral, ouverture/fermeture par action) | `builder-widgets-widget-tiroir-conteneur-lateral-ouverture-fermeture-par-action` | 92.5 | = | moyenne (amorcée) | 87.5 | — | — | 100.0 | — |
| Plateforme IA | Décrire les champs interrogeables d'un dataset avant une requête analytique (agent MCP) | `plateforme-ia-decrire-les-champs-interrogeables-d-un-dataset-avant-une-requete-a` | 92.7 | = | moyenne (amorcée) | 81.7 | 100.0 | — | 100.0 | — |
| tenants | Provisionnement d'un tenant unique par défaut (multi-tenant non exposé à l'utilisateur) | `tenants-provisionnement-d-un-tenant-unique-par-defaut-multi-tenant-non-expose-a-` | 85.7 | = | basse (amorcée) | 76.2 | — | — | 100.0 | — |
| Carte | Contour de couche (fixe ou par attribut classé), épaisseur, style | `carte-contour-de-couche-fixe-ou-par-attribut-classe-epaisseur-style` | 92.9 | = | moyenne (amorcée) | 88.2 | — | — | 100.0 | — |
| Carte | Opacité globale d'une couche vector/feature (symbologie) | `carte-opacite-globale-d-une-couche-vector-feature-symbologie` | 92.9 | = | moyenne (amorcée) | 88.2 | — | — | 100.0 | — |
| Carte | Symbologie taille (bulles proportionnelles à un champ numérique) | `carte-symbologie-taille-bulles-proportionnelles-a-un-champ-numerique` | 92.9 | = | moyenne (amorcée) | 88.2 | — | — | 100.0 | — |
| Builder — Widgets | Widget Pivot (tableau croise dynamique) | `builder-widgets-widget-pivot-tableau-croise-dynamique` | 93.0 | = | moyenne (amorcée) | 88.4 | — | — | 100.0 | — |
| Carte | Popup au clic sur une entité (liste de champs configurable) | `carte-popup-au-clic-sur-une-entite-liste-de-champs-configurable` | 95.6 | = | haute (amorcée) | 92.6 | — | — | 100.0 | — |
| auth | Consultation du profil courant (identité, rôle, privilèges, capacités) | `auth-consultation-du-profil-courant-identite-role-privileges-capacites` | 95.6 | -0.3 | haute (amorcée) | 99.1 | 100.0 | 83.3 | 100.0 | — |
| users | Changer le rôle d'un utilisateur | `users-changer-le-role-d-un-utilisateur` | 95.6 | -0.3 | haute (amorcée) | 99.1 | 100.0 | 83.3 | 100.0 | — |
| users | Garde anti-lockout sur le changement de rôle d'un utilisateur (dernier titulaire admin.users.manage+admin.roles.manage) | `users-garde-anti-lockout-sur-le-changement-de-role-d-un-utilisateur-dernier-titu` | 95.6 | -0.3 | haute (amorcée) | 99.1 | 100.0 | 83.3 | 100.0 | — |
| Carte | Catalogue de sources de couches (collections du cœur, couches raster moissonnées, tuiles 3D hébergées) | `carte-catalogue-de-sources-de-couches-collections-du-cur-couches-raster-moissonn` | 95.7 | -4.3 | haute (amorcée) | 92.8 | — | — | 100.0 | — |
| Carte | Persistance de la configuration de carte (basemap, vue, couches, terrain, mise en page d'impression) | `carte-persistance-de-la-configuration-de-carte-basemap-vue-couches-terrain-mise-` | 95.7 | -4.3 | haute (amorcée) | 92.8 | — | — | 100.0 | — |
| Builder — CEL & expressions | Seuils critique/alerte CEL sur l'indicateur | `builder-cel-expressions-seuils-critique-alerte-cel-sur-l-indicateur` | 93.6 | = | moyenne (amorcée) | 89.3 | — | — | 100.0 | — |
| Carte | Sélection d'un DEM hébergé existant comme source de terrain | `carte-selection-d-un-dem-heberge-existant-comme-source-de-terrain` | 93.8 | = | moyenne (amorcée) | 89.7 | — | — | 100.0 | — |
| Builder — Runtime | Actions declenchees a l'entree d'un chapitre (onEnter) | `builder-runtime-actions-declenchees-a-l-entree-d-un-chapitre-onenter` | 93.8 | = | moyenne (amorcée) | 89.7 | — | — | 100.0 | — |
| Builder — Runtime | Detection automatique du breakpoint courant | `builder-runtime-detection-automatique-du-breakpoint-courant` | 93.8 | = | moyenne (amorcée) | 89.7 | — | — | 100.0 | — |
| Builder — Runtime | Mode narratif (story) avec navigation par chapitres | `builder-runtime-mode-narratif-story-avec-navigation-par-chapitres` | 93.8 | = | moyenne (amorcée) | 89.7 | — | — | 100.0 | — |
| Builder — Variables | Ecriture d'une variable par une action composee (var:id.set) | `builder-variables-ecriture-d-une-variable-par-une-action-composee-var-id-set` | 93.8 | = | moyenne (amorcée) | 89.7 | — | — | 100.0 | — |
| Cartographie | Rasters hébergés (COG) : import, couche carte, statistiques par zone | `cartographie-rasters-heberges-cog-tuiles-et-statistiques-par-zone` | 94.0 | = | moyenne (amorcée) | 85.1 | 100.0 | 93.8 | 100.0 | — |
| Automatisation | Lancer l'exécution d'un pipeline à la demande | `automatisation-lancer-l-execution-d-un-pipeline-a-la-demande` | 96.0 | = | haute (amorcée) | 91.3 | 100.0 | 94.4 | 100.0 | — |
| Fédération des données | Moissonnage : créer/lister/éditer/supprimer une source externe (STAC, ArcGIS FS, WMS, WFS, WMTS, CSW, OGC API - Records, CKAN) | `federation-des-donnees-moissonnage-creer-lister-editer-supprimer-une-source-exte` | 94.2 | = | moyenne (amorcée) | 87.1 | 100.0 | 92.3 | 100.0 | — |
| Builder — Automatisation (pipelines) | Apercu des donnees d'un noeud de pipeline (table/carte) | `builder-automatisation-pipelines-apercu-des-donnees-d-un-noeud-de-pipeline-table` | 94.2 | = | moyenne (amorcée) | 90.4 | — | — | 100.0 | — |
| Carte | Étiquettes de carte multi-champs (gabarit CEL) | `carte-etiquettes-de-carte-multi-champs-gabarit-cel` | 94.2 | = | moyenne (amorcée) | 90.4 | — | — | 100.0 | — |
| Collecte | Collecte terrain hors-ligne : page publique /collect/:token, file IndexedDB, PWA | `collecte-terrain-hors-ligne-page-publique-et-file-de-synchro` | 94.3 | = | moyenne (amorcée) | 85.7 | 100.0 | — | 100.0 | — |
| Automatisation | Définir une règle d'alerte de seuil sur un dataset | `automatisation-definir-une-regle-d-alerte-de-seuil-sur-un-dataset` | 94.4 | = | moyenne (amorcée) | 95.3 | 100.0 | 83.3 | 100.0 | — |
| Conformité | Journal d'audit scellé (vérification) et export RGPD d'un utilisateur | `conformite-audit-scelle-et-export-rgpd` | 94.5 | = | moyenne (amorcée) | 81.7 | 100.0 | 100.0 | 100.0 | — |
| sharing | Créer un groupe de partage et y ajouter des membres | `sharing-creer-un-groupe-de-partage-et-y-ajouter-des-membres` | 94.6 | = | moyenne (amorcée) | 97.7 | 100.0 | 81.2 | 100.0 | — |
| sharing | Partager un item avec des groupes (rôle lecteur/éditeur) et basculer sa visibilité publique | `sharing-partager-un-item-avec-des-groupes-role-lecteur-editeur-et-basculer-sa-vi` | 96.4 | = | haute (amorcée) | 95.0 | 100.0 | 91.7 | 100.0 | — |
| Carte | Gestion des couches (réordonnancement, visibilité, suppression) | `carte-gestion-des-couches-reordonnancement-visibilite-suppression` | 96.5 | = | haute (amorcée) | 94.1 | — | — | 100.0 | — |
| Builder — Widgets | Widget Bouton (action composee + lien externe) | `builder-widgets-widget-bouton-action-composee-lien-externe` | 94.7 | = | moyenne (amorcée) | 91.2 | — | — | 100.0 | — |
| Builder — Widgets | Widget Image | `builder-widgets-widget-image` | 94.7 | = | moyenne (amorcée) | 91.2 | — | — | 100.0 | — |
| Builder — Widgets | Widget Texte avec interpolation {{champ}}/{{var:nom}} | `builder-widgets-widget-texte-avec-interpolation-champ-var-nom` | 94.7 | = | moyenne (amorcée) | 91.2 | — | — | 100.0 | — |
| Builder — Widgets | Actions composees du Formulaire (reset/loadRecord) et evenements (submitted/failed) | `builder-widgets-actions-composees-du-formulaire-reset-loadrecord-et-evenements-s` | 94.8 | = | moyenne (amorcée) | 91.3 | — | — | 100.0 | — |
| Builder — Widgets | Champ pieces jointes dans le widget Formulaire (upload/telechargement/suppression) | `builder-widgets-champ-pieces-jointes-dans-le-widget-formulaire-upload-telecharge` | 94.8 | = | moyenne (amorcée) | 91.3 | — | — | 100.0 | — |
| Builder — Widgets | Edition de geometrie Point dans le widget Formulaire | `builder-widgets-edition-de-geometrie-point-dans-le-widget-formulaire` | 94.8 | = | moyenne (amorcée) | 91.3 | — | — | 100.0 | — |
| Builder — Widgets | Erreurs de validation serveur par champ sur le Formulaire | `builder-widgets-erreurs-de-validation-serveur-par-champ-sur-le-formulaire` | 94.8 | = | moyenne (amorcée) | 91.3 | — | — | 100.0 | — |
| Builder — Widgets | Overrides de champ (ordre par glisser-deposer, masquage, requis, contraintes) | `builder-widgets-overrides-de-champ-ordre-par-glisser-deposer-masquage-requis-con` | 94.8 | = | moyenne (amorcée) | 91.3 | — | — | 100.0 | — |
| Démarrage | Jeux de données d'exemple chargeables depuis l'UI | `demarrage-jeux-d-exemple` | 96.5 | = | haute (amorcée) | 88.5 | 100.0 | 100.0 | 100.0 | — |
| users | Liste des utilisateurs du tenant, avec recherche et pagination | `users-liste-des-utilisateurs-du-tenant-avec-recherche-et-pagination` | 94.8 | -0.1 | moyenne (amorcée) | 96.7 | 100.0 | 83.3 | 100.0 | — |
| users | Désactiver et réactiver un compte (révocation des accès) | `users-desactiver-et-reactiver-un-compte-revocation-des-acces` | 96.6 | = | haute (amorcée) | 88.7 | 100.0 | 100.0 | 100.0 | — |
| Catalogue/Portails publics | Lister/lire les items publiés, anonymement | `catalogue-portails-publics-lister-lire-les-items-publies-anonymement` | 96.6 | = | haute (amorcée) | 99.2 | 100.0 | 87.5 | 100.0 | — |
| Analytique | Requêtes SQL Lab enregistrées | `analytique-requetes-sql-enregistrees` | 95.0 | = | moyenne (amorcée) | 83.3 | 100.0 | 100.0 | 100.0 | — |
| Catalogue | Fiche détail d'un item (panneaux édition/miniature/partage via URL) | `catalogue-fiche-detail-d-un-item-panneaux-edition-miniature-partage-via-url` | 95.0 | = | moyenne (amorcée) | 87.5 | 100.0 | — | 100.0 | — |
| Fédération des données | Fraîcheur quasi temps réel des données pour l'analytique (capture de réplication logique Postgres → GeoParquet) | `federation-des-donnees-fraicheur-quasi-temps-reel-des-donnees-pour-l-analytique-` | 96.7 | = | haute (amorcée) | 94.5 | — | — | 100.0 | — |
| Catalogue | Menu d'actions sur un item (modifier/publier/miniature/partager/supprimer/programmer un rapport) | `catalogue-menu-d-actions-sur-un-item-modifier-publier-miniature-partager-supprim` | 95.3 | = | moyenne (amorcée) | 92.1 | — | — | 100.0 | — |
| Analytique | Export (agrégat CSV/XLSX et entités GeoJSON/CSV/XLSX) d'un dataset ArcGIS Feature Service live | `analytique-export-agregat-csv-xlsx-et-entites-geojson-csv-xlsx-d-un-dataset-arcg` | 95.4 | +0.1 | moyenne (amorcée) | 91.5 | 100.0 | 91.7 | 100.0 | — |
| Analytique | Lecture live paginée/filtrée des entités d'un dataset ArcGIS Feature Service (pour rendu carte) | `analytique-lecture-live-paginee-filtree-des-entites-d-un-dataset-arcgis-feature-` | 95.4 | +0.1 | moyenne (amorcée) | 91.5 | 100.0 | 91.7 | 100.0 | — |
| Fédération des données | Exécution manuelle immédiate d'un moissonnage (bouton « Lancer ») | `federation-des-donnees-execution-manuelle-immediate-d-un-moissonnage-bouton-lanc` | 95.4 | +0.1 | moyenne (amorcée) | 91.5 | 100.0 | 91.7 | 100.0 | — |
| Plateforme IA | Générer une condition d'affichage CEL (visibleWhen) en langage naturel (agent MCP) | `plateforme-ia-generer-une-condition-d-affichage-cel-en-langage-naturel-agent-mcp` | 95.4 | = | moyenne (amorcée) | 88.4 | 100.0 | — | 100.0 | — |
| Cartes | Éditeur de carte (couches, fond de carte, terrain, caméra, impression, historique) | `cartes-editeur-de-carte-couches-fond-de-carte-terrain-camera-impression-historiq` | 97.0 | = | haute (amorcée) | 92.4 | 100.0 | — | 100.0 | — |
| Catalogue/Items | Publier / dépublier un item | `catalogue-items-publier-depublier-un-item` | 97.0 | = | haute (amorcée) | 96.9 | 100.0 | 91.7 | 100.0 | — |
| Accessibilité | Déclaration d'accessibilité RGAA publiée (/accessibilite) | `accessibilite-declaration-rgaa-publique` | 97.1 | = | haute (amorcée) | 92.7 | 100.0 | — | 100.0 | — |
| Automatisation | Recevoir une alerte par email ou webhook uniquement au changement d'état (pas à chaque évaluation) | `automatisation-recevoir-une-alerte-par-email-ou-webhook-uniquement-au-changement` | 95.7 | +0.1 | moyenne (amorcée) | 92.8 | — | — | 100.0 | — |
| Carte | Persistance de collectionId/pkColumn sur une couche 'feature' (URL GeoJSON) | `carte-persistance-de-collectionid-pkcolumn-sur-une-couche-feature-url-geojson` | 95.7 | -4.3 | moyenne (amorcée) | 92.8 | — | — | 100.0 | — |
| Fédération des données | Couches raster externes moissonnées (WMS/WMTS) proposées dans le sélecteur de couches de la carte | `federation-des-donnees-couches-raster-externes-moissonnees-wms-wmts-proposees-da` | 95.7 | -4.3 | moyenne (amorcée) | 92.8 | — | — | 100.0 | — |
| Automatisation | Attacher un fichier (photo, document) à une entité depuis le widget Formulaire | `automatisation-attacher-un-fichier-photo-document-a-une-entite-depuis-le-widget-` | 97.3 | = | haute (amorcée) | 91.0 | 100.0 | 100.0 | 100.0 | — |
| Builder — Widgets | Widget Modale (conteneur, ouverture/fermeture par action) | `builder-widgets-widget-modale-conteneur-ouverture-fermeture-par-action` | 96.0 | = | moyenne (amorcée) | 93.3 | — | — | 100.0 | — |
| Fédération des données | API STAC native (landing, conformance, collections, items, recherche cross-collection) | `federation-des-donnees-api-stac-native-landing-conformance-collections-items-rec` | 96.0 | = | moyenne (amorcée) | 97.1 | 100.0 | 87.5 | 100.0 | — |
| Catalogue/Items | Lire/mettre à jour un config par id ou par item | `catalogue-items-lire-mettre-a-jour-un-config-par-id-ou-par-item` | 97.4 | = | haute (amorcée) | 95.6 | 100.0 | 95.0 | 100.0 | — |
| Features (OGC API) | Landing page et déclaration de conformité OGC API Features | `features-ogc-api-landing-page-et-declaration-de-conformite-ogc-api-features` | 96.1 | = | moyenne (amorcée) | 87.2 | 100.0 | 100.0 | 100.0 | — |
| Données | Filtre CQL2 et services OWS (WFS 2.0, OGC API Tiles) | `donnees-filtre-cql2-et-wfs-ows` | 96.2 | = | moyenne (amorcée) | 87.4 | 100.0 | 100.0 | 100.0 | — |
| Configs/Impression | Mise en page d'impression déclarative (PrintLayout) | `configs-impression-mise-en-page-d-impression-declarative-printlayout` | 96.2 | = | moyenne (amorcée) | 93.7 | — | — | 100.0 | — |
| Automatisation | Être notifié en in-app quand un rapport a été déclenché avec succès ou en échec | `automatisation-etre-notifie-en-in-app-quand-un-rapport-a-ete-declenche-avec-succ` | 96.3 | = | moyenne (amorcée) | 93.8 | — | — | 100.0 | — |
| Catalogue/Items | Créer un objet de plateforme versionné (AppConfig/MapConfig/Dataset/...) | `catalogue-items-creer-un-objet-de-plateforme-versionne-appconfig-mapconfig-datas` | 97.6 | = | haute (amorcée) | 96.0 | 100.0 | 95.0 | 100.0 | — |
| Données | Binning carré/hexagonal des tuiles vectorielles et formats d'import GDAL | `donnees-binning-des-tuiles-vectorielles-et-formats-d-import-gdal` | 96.4 | = | moyenne (amorcée) | 94.0 | — | — | 100.0 | — |
| Données | Soumission publique anonyme avec file de modération | `donnees-soumission-publique-moderee` | 96.4 | = | moyenne (amorcée) | 88.0 | 100.0 | 100.0 | 100.0 | — |
| Catalogue | Catalogue (recherche, filtre type, filtre portée, pagination) | `catalogue-catalogue-recherche-filtre-type-filtre-portee-pagination` | 97.6 | -0.6 | haute (amorcée) | 94.1 | 100.0 | — | 100.0 | — |
| Configs/MapConfig | Terrain 3D raster-dem sur une carte | `configs-mapconfig-terrain-3d-raster-dem-sur-une-carte` | 96.5 | = | moyenne (amorcée) | 94.1 | — | — | 100.0 | — |
| Builder — Widgets | Widget Graphique (15 types ECharts, clic -> cross-filter) | `builder-widgets-widget-graphique-15-types-echarts-clic-cross-filter` | 97.7 | = | haute (amorcée) | 96.2 | — | — | 100.0 | — |
| Plateforme IA | Rendre une carte en PNG pour la vérification visuelle d'un agent MCP | `mcp-rendu-carte` | 96.6 | — | moyenne (amorcée) | 91.5 | 100.0 | — | 100.0 | — |
| Catalogue/Portails publics | Résoudre un site publié par son slug | `catalogue-portails-publics-resoudre-un-site-publie-par-son-slug` | 96.6 | = | moyenne (amorcée) | 99.2 | 100.0 | 87.5 | 100.0 | — |
| Fédération des données | Mode « copie » du moissonnage : matérialise le contenu distant en une collection propre au tenant (RLS, édition, etc.) | `federation-des-donnees-mode-copie-du-moissonnage-materialise-le-contenu-distant-` | 96.6 | = | moyenne (amorcée) | 94.4 | — | — | 100.0 | — |
| Catalogue/Portails publics | Lire la config d'un item publié (anonyme) | `catalogue-portails-publics-lire-la-config-d-un-item-publie-anonyme` | 96.6 | = | moyenne (amorcée) | 99.2 | 100.0 | 87.5 | 100.0 | — |
| Features (OGC API) | Exécution SQL sous rôle non-propriétaire borné au tenant (RLS transactionnelle) | `features-ogc-api-execution-sql-sous-role-non-proprietaire-borne-au-tenant-rls-tr` | 97.8 | = | haute (amorcée) | 96.3 | — | — | 100.0 | — |
| Données | Rendu WMS 1.3.0 et WMTS 1.0.0 par le cœur | `données-rendu-wms-1-3-0-et-wmts-1-0-0-par-le-c-ur` | 96.7 | = | moyenne (amorcée) | 89.1 | 100.0 | 100.0 | 100.0 | — |
| Automatisation | Construire un pipeline ETL no-code (graphe reader/transform/writer) | `automatisation-construire-un-pipeline-etl-no-code-graphe-reader-transform-writer` | 97.9 | = | haute (amorcée) | 97.2 | 100.0 | 95.0 | 100.0 | 100.0 |
| Catalogue/Items | Miniature d'un item (upload/lecture) | `catalogue-items-miniature-d-un-item-upload-lecture` | 97.0 | = | moyenne (amorcée) | 96.9 | 100.0 | 91.7 | 100.0 | — |
| roles | Quatre rôles prédéfinis immuables par tenant (Administrateur, Créateur, Analyste, Lecteur) | `roles-quatre-roles-predefinis-immuables-par-tenant-administrateur-createur-analy` | 98.0 | = | haute (amorcée) | 96.7 | — | — | 100.0 | — |
| Catalogue/Items | Slug d'URL unique pour un site publié (attribution + renommage) | `catalogue-items-slug-d-url-unique-pour-un-site-publie-attribution-renommage` | 97.1 | = | moyenne (amorcée) | 97.2 | 100.0 | 91.7 | 100.0 | — |
| Automatisation | Exporter une App en bundle Statique (données gelées, sans backend) | `automatisation-exporter-une-app-en-bundle-statique-donnees-gelees-sans-backend` | 97.1 | = | moyenne (amorcée) | 90.3 | 100.0 | 100.0 | 100.0 | — |
| Automatisation | Exporter une App en mode Connecté (CORS restreint au domaine cible) | `automatisation-exporter-une-app-en-mode-connecte-cors-restreint-au-domaine-cible` | 97.1 | = | moyenne (amorcée) | 90.3 | 100.0 | 100.0 | 100.0 | — |
| Carte | Visualisations deck.gl agrégées (heatmap/hexbin/column) | `carte-visualisations-deck-gl-agregees-heatmap-hexbin-column` | 97.1 | -2.1 | moyenne (amorcée) | 95.1 | — | — | 100.0 | — |
| Builder — Widgets | Comparaison de periode sur le widget Graphique (lignes/aires) | `builder-widgets-comparaison-de-periode-sur-le-widget-graphique-lignes-aires` | 97.1 | = | moyenne (amorcée) | 95.2 | — | — | 100.0 | — |
| Automatisation | Importer un fichier géospatial (GeoJSON/CSV/GeoPackage/Shapefile zippé) comme nouvelle collection | `automatisation-importer-un-fichier-geospatial-geojson-csv-geopackage-shapefile-z` | 98.1 | = | haute (amorcée) | 93.7 | 100.0 | 100.0 | 100.0 | — |
| instance | Statut des capacités du déploiement, visible sans authentification | `instance-statut-des-capacites-du-deploiement-visible-sans-authentification` | 98.2 | = | haute (amorcée) | 93.9 | 100.0 | 100.0 | 100.0 | — |
| Automatisation | Paramètres de run, retry/reprise par nœud et lecture incrémentale d'un pipeline | `automatisation-parametres-de-run-retry-reprise-et-lecture-incrementale` | 97.3 | = | moyenne (amorcée) | 90.9 | 100.0 | 100.0 | 100.0 | — |
| Builder — Widgets | Widget Plage de dates (pilote le contexte temporel global) | `builder-widgets-widget-plage-de-dates-pilote-le-contexte-temporel-global` | 97.3 | = | moyenne (amorcée) | 95.5 | — | — | 100.0 | — |
| Automatisation | Planifier l'exécution récurrente d'un pipeline (cron) | `automatisation-planifier-l-execution-recurrente-d-un-pipeline-cron` | 97.3 | = | moyenne (amorcée) | 91.0 | 100.0 | 100.0 | 100.0 | — |
| Plateforme IA | Décrire un rapport planifié sans le déclencher (agent MCP) | `plateforme-ia-decrire-un-rapport-planifie-sans-le-declencher-agent-mcp` | 97.3 | = | moyenne (amorcée) | 93.3 | 100.0 | — | 100.0 | — |
| Builder — Automatisation (pipelines) | Inspecteur de noeud genere depuis un schema JSON serveur | `builder-automatisation-pipelines-inspecteur-de-noeud-genere-depuis-un-schema-jso` | 97.4 | +0.1 | moyenne (amorcée) | 95.6 | — | — | 100.0 | — |
| Collections | Déclarer des index d'attribut sur une collection | `collections-index-attribut-declaratifs` | 97.4 | = | moyenne (amorcée) | 91.5 | 100.0 | 100.0 | 100.0 | — |
| auth | Promotion automatique en Administrateur ou Analyste par sub OIDC (CORE_ADMIN_SUBS / CORE_ANALYST_SUBS) | `auth-promotion-automatique-en-administrateur-ou-analyste-par-sub-oidc-core-admin` | 97.5 | = | moyenne (amorcée) | 95.8 | — | — | 100.0 | — |
| Analytique | Métriques nommées d'un dataset (couche sémantique minimale) | `analytique-metriques-nommees-d-un-dataset` | 95.0 | = | basse (amorcée) | 91.6 | — | — | 100.0 | — |
| Builder — Analytique globale | Panneau Explorer (table + mini-carte) sur une source de donnees | `builder-analytique-globale-panneau-explorer-table-mini-carte-sur-une-source-de-d` | 97.5 | = | moyenne (amorcée) | 95.8 | — | — | 100.0 | — |
| Cartes | Rendu export headless (chrome masqué pour capture Playwright) | `cartes-rendu-export-headless-chrome-masque-pour-capture-playwright` | 97.5 | = | moyenne (amorcée) | 95.8 | — | — | 100.0 | — |
| Automatisation | Webhooks sortants signés et déclencheurs de pipeline sur dépôt de fichier S3 | `automatisation-webhooks-sortants-et-declencheurs-fichier-s3` | 97.5 | -0.2 | moyenne (amorcée) | 91.8 | 100.0 | 100.0 | 100.0 | — |
| Catalogue/Items | Supprimer un item (cascade config + révisions + partages) | `catalogue-items-supprimer-un-item-cascade-config-revisions-partages` | 97.6 | = | moyenne (amorcée) | 96.0 | 100.0 | 95.0 | 100.0 | — |
| Collections | Ré-embedding sémantique automatique d'une collection modifiée | `collections-re-embedding-semantique-automatique-d-une-collection-modifiee` | 97.6 | -0.7 | moyenne (amorcée) | 96.0 | — | — | 100.0 | — |
| Données | Domaines, sous-types et règles d'attributs CEL, rapport de qualité | `donnees-domaines-et-regles-d-attributs` | 97.6 | = | moyenne (amorcée) | 92.0 | 100.0 | 100.0 | 100.0 | — |
| Builder — Analytique globale | Bandeau des filtres de contexte actifs avec effacement individuel/global | `builder-analytique-globale-bandeau-des-filtres-de-contexte-actifs-avec-effacemen` | 97.6 | = | moyenne (amorcée) | 96.0 | — | — | 100.0 | — |
| Builder — Pages | Gestion multi-pages d'une app (PageManager) | `builder-pages-gestion-multi-pages-d-une-app-pagemanager` | 97.6 | = | moyenne (amorcée) | 96.0 | — | — | 100.0 | — |
| Automatisation | Créer/expliquer une règle d'alerte via un agent MCP | `automatisation-creer-expliquer-une-regle-d-alerte-via-un-agent-mcp` | 97.6 | = | moyenne (amorcée) | 94.0 | 100.0 | — | 100.0 | — |
| Cartographie | Choisir une icône Lucide curatée pour la symbologie catégorielle d'une couche | `cartographie-choisir-une-icone-lucide-curatee-pour-la-symbologie-categorielle-d-` | 97.6 | = | moyenne (amorcée) | 96.1 | — | — | 100.0 | — |
| Catalogue/Items | Historique de versions et rollback d'une config | `catalogue-items-historique-de-versions-et-rollback-d-une-config` | 97.6 | -0.7 | moyenne (amorcée) | 96.3 | 100.0 | 95.0 | 100.0 | — |
| Configs/AppConfig | Restreindre les widgets d'extension aux collections déclarées | `configs-appconfig-restreindre-les-widgets-d-extension-aux-collections-declarees` | 97.6 | = | moyenne (amorcée) | 96.1 | — | — | 100.0 | — |
| Catalogue | Modifier les métadonnées d'un item par MCP avec garde de concurrence | `catalogue-items-modifier-un-item-par-mcp-avec-garde-de-concurrence` | 97.6 | = | moyenne (amorcée) | 94.1 | 100.0 | — | 100.0 | — |
| Configs/Alerte | Évaluer une expression de condition d'alerte en SQL borné (sandboxé) | `configs-alerte-evaluer-une-expression-de-condition-d-alerte-en-sql-borne-sandbox` | 97.7 | = | moyenne (amorcée) | 96.2 | — | — | 100.0 | — |
| Collections | RLS multi-tenant appliquée automatiquement à toute nouvelle collection | `collections-rls-multi-tenant-appliquee-automatiquement-a-toute-nouvelle-collecti` | 98.5 | = | haute (amorcée) | 97.5 | — | — | 100.0 | — |
| Carte | Recherche d'adresse (BAN) et centrage de la carte | `carte-recherche-d-adresse-ban-et-centrage-de-la-carte` | 97.8 | +0.1 | moyenne (amorcée) | 92.7 | 100.0 | 100.0 | 100.0 | — |
| Features (OGC API) | Lister/lire les entités d'une collection (bbox, filtres d'attribut, pagination) | `features-ogc-api-lister-lire-les-entites-d-une-collection-bbox-filtres-d-attribu` | 98.5 | = | haute (amorcée) | 95.2 | 100.0 | 100.0 | 100.0 | 100.0 |
| Builder | Import XLSForm vers collection et app de collecte, mes saisies | `builder-import-xlsform-vers-collection-et-app-de-collecte-mes-saisies` | 97.8 | = | moyenne (amorcée) | 92.7 | 100.0 | 100.0 | 100.0 | — |
| Cartes | Annulation d'export et gabarits d'impression | `cartes-annulation-d-export-et-gabarits-d-impression` | 97.8 | = | moyenne (amorcée) | 92.8 | 100.0 | 100.0 | 100.0 | — |
| Analytique | Exploration automatique d'une collection en un clic (profil par colonne : nulls, distincts, min/max/quantiles, histogramme, valeurs fréquentes, emprise et types de géométrie) | `analytique-exploration-automatique-d-une-collection-profil-par-colonne-x-rays` | 97.9 | = | moyenne (amorcée) | 92.9 | 100.0 | 100.0 | 100.0 | — |
| Features (OGC API) | Créer/modifier/supprimer une entité (OGC Part 4) | `features-ogc-api-creer-modifier-supprimer-une-entite-ogc-part-4` | 98.6 | = | haute (amorcée) | 95.3 | 100.0 | 100.0 | 100.0 | — |
| Automatisation | Consulter l'historique des exécutions d'un pipeline | `automatisation-consulter-l-historique-des-executions-d-un-pipeline` | 97.9 | = | moyenne (amorcée) | 97.7 | 100.0 | 94.4 | 100.0 | — |
| Automatisation | Recevoir un rapport PDF périodique d'un Bookmark, envoyé par email/webhook | `automatisation-recevoir-un-rapport-pdf-periodique-d-un-bookmark-envoye-par-email` | 97.9 | = | moyenne (amorcée) | 97.2 | 100.0 | 95.0 | 100.0 | — |
| Données | Éditeur de dataset partagé (métadonnées, colonnes, champ temporel, cross-filter) | `donnees-editeur-de-dataset-partage-metadonnees-colonnes-champ-temporel-cross-fil` | 98.6 | -0.2 | haute (amorcée) | 96.6 | 100.0 | — | 100.0 | — |
| roles | Catalogue des privilèges pour construire l'UI de gestion des rôles | `roles-catalogue-des-privileges-pour-construire-l-ui-de-gestion-des-roles` | 98.0 | = | moyenne (amorcée) | 96.7 | — | — | 100.0 | — |
| roles | Garde anti-lockout sur la modification ou suppression d'un rôle | `roles-garde-anti-lockout-sur-la-modification-ou-suppression-d-un-role` | 98.0 | = | moyenne (amorcée) | 96.7 | — | — | 100.0 | — |
| roles | Créer, éditer, supprimer un rôle sur mesure avec privilèges cochés par domaine | `roles-creer-editer-supprimer-un-role-sur-mesure-avec-privileges-coches-par-domai` | 98.0 | = | moyenne (amorcée) | 93.5 | 100.0 | 100.0 | 100.0 | — |
| Plateforme IA | Générer une application de saisie complète sur une collection depuis un agent MCP | `plateforme-ia-generer-une-application-de-saisie-complete-sur-une-collection-depu` | 98.0 | = | moyenne (amorcée) | 95.1 | 100.0 | — | 100.0 | — |
| Automatisation | Prévisualiser un pipeline jusqu'à un nœud donné, avant exécution complète | `automatisation-previsualiser-un-pipeline-jusqu-a-un-nud-donne-avant-execution-co` | 98.1 | = | moyenne (amorcée) | 97.7 | 100.0 | 95.0 | 100.0 | — |
| Collections | Enregistrer une table PostGIS existante comme collection | `collections-enregistrer-une-table-postgis-existante-comme-collection` | 98.1 | = | moyenne (amorcée) | 93.5 | 100.0 | 100.0 | 100.0 | — |
| Collections | Lister les tables PostGIS candidates à l'enregistrement | `collections-lister-les-tables-postgis-candidates-a-l-enregistrement` | 98.1 | = | moyenne (amorcée) | 93.5 | 100.0 | 100.0 | 100.0 | — |
| Collections | Modifier une collection (titre, publication, métadonnées ouvertes, champs pièces jointes) | `collections-modifier-une-collection-titre-publication-metadonnees-ouvertes-champ` | 98.1 | = | moyenne (amorcée) | 93.5 | 100.0 | 100.0 | 100.0 | — |
| Collections | Supprimer une collection | `collections-supprimer-une-collection` | 98.1 | = | moyenne (amorcée) | 93.5 | 100.0 | 100.0 | 100.0 | — |
| Features (OGC API) | Suivre un export asynchrone de collection (statut, lien présigné) | `features-ogc-api-statut-d-un-export-asynchrone-de-collection` | 98.1 | +0.2 | moyenne (amorcée) | 93.6 | 100.0 | 100.0 | 100.0 | — |
| Cartographie | Héberger un tileset 3D (zip, ex. Cesium 3D Tiles) sans jamais l'extraire sur disque | `cartographie-heberger-un-tileset-3d-zip-ex-cesium-3d-tiles-sans-jamais-l-extrair` | 98.1 | = | moyenne (amorcée) | 93.6 | 100.0 | 100.0 | 100.0 | — |
| Apps & sites | Runtime d'une app (navigation par page, contexte analytique dans l'URL, enregistrer une vue) | `apps-sites-runtime-d-une-app-navigation-par-page-contexte-analytique-dans-l-url-` | 98.7 | = | haute (amorcée) | 96.8 | 100.0 | — | 100.0 | — |
| Carte | Options de gabarit d'impression : barre d'échelle et flèche du nord | `carte-options-de-gabarit-d-impression-barre-d-echelle-et-fleche-du-nord` | 96.2 | = | basse (amorcée) | 93.7 | — | — | 100.0 | — |
| Conformité | Purger un tenant (suppression complète et irréversible) | `conformite-purger-un-tenant-suppression-complete-et-irreversible` | 98.1 | = | moyenne | 93.7 | 100.0 | 100.0 | 100.0 | — |
| Catalogue/Portails publics | Intégrer une App/Dashboard dans un site tiers (embed) | `catalogue-integrer-une-app-dashboard-dans-un-site-tiers-embed` | 98.1 | +1.1 | moyenne (amorcée) | 93.8 | 100.0 | 100.0 | 100.0 | — |
| Cartographie | Uploader une icône SVG personnalisée dans une bibliothèque d'icônes du tenant | `cartographie-uploader-une-icone-svg-personnalisee-dans-une-bibliotheque-d-icones` | 98.2 | -0.5 | moyenne (amorcée) | 93.9 | 100.0 | 100.0 | 100.0 | — |
| Configs/AppConfig | Bâtir une app/dashboard/site no-code (pages, layout en grille, messages) | `configs-appconfig-batir-une-app-dashboard-site-no-code-pages-layout-en-grille-me` | 98.8 | = | haute (amorcée) | 97.0 | 100.0 | — | 100.0 | — |
| Collections | Lire le détail d'une collection (avec emprise spatiale) | `collections-lire-le-detail-d-une-collection-avec-emprise-spatiale` | 98.8 | = | haute (amorcée) | 96.0 | 100.0 | 100.0 | 100.0 | — |
| i18n | Catalogue de messages français (t()) | `i18n-catalogue-de-messages-francais-t` | 98.2 | = | moyenne (amorcée) | 97.0 | — | — | 100.0 | — |
| Paramètres | Paramètres d'instance et de tenant | `parametres-parametres-d-instance-et-de-tenant` | 98.3 | = | moyenne (amorcée) | 95.6 | 100.0 | — | 100.0 | — |
| Conformité | Anonymiser un utilisateur (droit à l'effacement RGPD) | `conformite-anonymiser-un-utilisateur-droit-a-l-effacement-rgpd` | 98.3 | = | moyenne | 94.3 | 100.0 | 100.0 | 100.0 | — |
| Builder | Widgets swipe, galerie de fonds de carte et fiche d'entité | `builder-widgets-swipe-galerie-de-fonds-de-carte-et-fiche-d-entit` | 98.3 | = | moyenne (amorcée) | 97.1 | — | — | 100.0 | — |
| Collections | Lister/rechercher les collections (recherche hybride) | `collections-lister-rechercher-les-collections-recherche-hybride` | 98.3 | = | moyenne (amorcée) | 95.8 | 100.0 | — | 100.0 | — |
| Automatisation | Écrire le résultat d'un pipeline dans une collection existante ou en créer une nouvelle | `automatisation-ecrire-le-resultat-d-un-pipeline-dans-une-collection-existante-ou` | 98.9 | = | haute (amorcée) | 98.2 | — | — | 100.0 | — |
| Analytique | Agrégation de données d'une collection (groupBy multi-champs, mesures count/sum/avg/min/max/countDistinct/median/percentile/stddev, filtres, bbox/geomIntersects, bucket temporel, histogramme bins, échantillon) | `analytique-agregation-de-donnees-d-une-collection-groupby-multi-champs-mesures-c` | 98.9 | = | haute (amorcée) | 96.4 | 100.0 | 100.0 | 100.0 | 100.0 |
| Extensibilité | Découvrir les extensions actives et les capacités de l'instance depuis une page d'admin | `extensibilite-decouvrir-les-extensions-actives-et-les-capacites-de-l-instance-de` | 98.4 | = | moyenne (amorcée) | 96.1 | 100.0 | — | 100.0 | — |
| Configs/Schéma | Publier le schéma JSON d'AppConfig en HTTP | `configs-schema-publier-le-schema-json-d-appconfig-en-http` | 96.9 | = | basse (amorcée) | 100.0 | 100.0 | 87.5 | 100.0 | — |
| Features (OGC API) | Filtrer les features par intersection géométrique exacte (ST_Intersects) | `features-ogc-api-filtrer-les-features-par-intersection-geometrique-exacte-st-int` | 98.4 | = | moyenne (amorcée) | 96.1 | 100.0 | — | 100.0 | — |
| Données | Relations 1-1, 1-N et N-N entre collections et enregistrements liés | `données-relations-1-1-1-n-et-n-n-entre-collections-et-enregistrements-li-s` | 98.5 | = | moyenne (amorcée) | 94.8 | 100.0 | 100.0 | 100.0 | — |
| Plateforme IA | Générer un brouillon SQL en langage naturel pour SQL Lab (agent MCP) | `plateforme-ia-generer-un-brouillon-sql-en-langage-naturel-pour-sql-lab-agent-mcp` | 98.5 | = | moyenne (amorcée) | 96.1 | 100.0 | — | 100.0 | — |
| Plateforme IA | Générer des filtres/jointure/résumé en langage naturel pour la requête visuelle (agent MCP) | `plateforme-ia-generer-des-filtres-jointure-resume-en-langage-naturel-pour-la-req` | 98.5 | = | moyenne (amorcée) | 96.1 | 100.0 | — | 100.0 | — |
| Plateforme IA | Modifier le partage d'un item depuis un agent MCP | `plateforme-ia-modifier-le-partage-d-un-item-depuis-un-agent-mcp` | 98.5 | = | moyenne (amorcée) | 96.2 | 100.0 | — | 100.0 | — |
| Carte | Téléchargement d'une pièce jointe depuis le popup de carte | `carte-telechargement-d-une-piece-jointe-depuis-le-popup-de-carte` | 98.5 | = | moyenne (amorcée) | 97.4 | — | — | 100.0 | — |
| Cartographie | Afficher un tileset 3D hébergé directement sur la carte (deck.gl) | `cartographie-afficher-un-tileset-3d-heberge-directement-sur-la-carte-deck-gl` | 98.5 | = | moyenne (amorcée) | 97.4 | — | — | 100.0 | — |
| Catalogue/Items | Lister et rechercher les items du catalogue (recherche hybride) | `catalogue-items-lister-et-rechercher-les-items-du-catalogue-recherche-hybride` | 99.0 | = | haute (amorcée) | 97.4 | 100.0 | — | 100.0 | — |
| Cartographie | Uploader un DEM et le convertir en terrain 3D affichable sur la carte | `cartographie-uploader-un-dem-et-le-convertir-en-terrain-3d-affichable-sur-la-car` | 98.5 | = | moyenne (amorcée) | 95.0 | 100.0 | 100.0 | 100.0 | — |
| Builder — Variables | Variables typees d'app (string/number/bool/date/record/list) | `builder-variables-variables-typees-d-app-string-number-bool-date-record-list` | 98.5 | = | moyenne (amorcée) | 97.5 | — | — | 100.0 | — |
| Builder — Export d'app | Export d'app en trois modes (Statique/Connecte/Autoporte) | `builder-export-d-app-export-d-app-en-trois-modes-statique-connecte-autoporte` | 99.0 | = | haute (amorcée) | 97.5 | 100.0 | — | 100.0 | — |
| Apps & sites | Capturer une miniature depuis le canevas de l'app | `apps-sites-capturer-une-miniature-depuis-le-canevas-de-l-app` | 98.5 | = | moyenne (amorcée) | 96.3 | 100.0 | — | 100.0 | — |
| Administration | Clés d'API de service (jeton machine à expiration) | `administration-cles-d-api-de-service` | 98.5 | = | moyenne (amorcée) | 95.1 | 100.0 | 100.0 | 100.0 | — |
| Carte | Ajout d'une couche par URL GeoJSON externe | `carte-ajout-d-une-couche-par-url-geojson-externe` | 99.0 | +0.1 | haute (amorcée) | 98.4 | — | — | 100.0 | — |
| Automatisation | Exporter une App en conteneur Autoporté (mini-serveur embarqué) | `automatisation-exporter-une-app-en-conteneur-autoporte-mini-serveur-embarque` | 98.5 | = | moyenne (amorcée) | 95.1 | 100.0 | 100.0 | 100.0 | — |
| Features (OGC API) | Cascade de suppression des pièces jointes à la suppression d'une entité | `features-ogc-api-cascade-de-suppression-des-pieces-jointes-a-la-suppression-d-un` | 98.5 | = | moyenne (amorcée) | 95.2 | 100.0 | 100.0 | 100.0 | — |
| Features (OGC API) | Exporter un agrégat en CSV/XLSX | `features-ogc-api-exporter-un-agregat-en-csv-xlsx` | 98.5 | = | moyenne (amorcée) | 95.2 | 100.0 | 100.0 | 100.0 | — |
| Collections | Lire le schéma d'une collection (champs + pièces jointes) | `collections-lire-le-schema-d-une-collection-champs-pieces-jointes` | 99.0 | = | haute (amorcée) | 96.8 | 100.0 | 100.0 | 100.0 | — |
| auth | Jeton d'export à usage interne pour le rendu authentifié du worker Playwright | `auth-jeton-d-export-a-usage-interne-pour-le-rendu-authentifie-du-worker-playwrig` | 98.6 | = | moyenne (amorcée) | 97.6 | — | — | 100.0 | — |
| Catalogue/Items | Moteur de dépendances : incohérences et correctifs confirmés | `catalogue-dependances-incoherences-et-correctifs` | 99.1 | = | haute (amorcée) | 96.9 | 100.0 | 100.0 | 100.0 | — |
| Cartographie | Routage : itinéraires, isochrones, zones de desserte et matrices de temps de trajet | `cartographie-routage-itineraires-isochrones-zones-de-desserte-et-matrices` | 98.6 | = | moyenne (amorcée) | 95.3 | 100.0 | 100.0 | 100.0 | — |
| Automatisation | Voir les pièces jointes d'une entité dans le popup de la carte | `automatisation-voir-les-pieces-jointes-d-une-entite-dans-le-popup-de-la-carte` | 98.6 | = | moyenne (amorcée) | 95.4 | 100.0 | 100.0 | 100.0 | — |
| Automatisation | Inspecter les couches d'un GeoPackage/Shapefile avant de choisir laquelle importer | `automatisation-inspecter-les-couches-d-un-geopackage-shapefile-avant-de-choisir-` | 98.6 | = | moyenne (amorcée) | 95.4 | 100.0 | 100.0 | 100.0 | — |
| sharing | Partager une collection avec des groupes, avec court-circuit admin | `sharing-partager-une-collection-avec-des-groupes-avec-court-circuit-admin` | 98.7 | = | moyenne (amorcée) | 95.5 | 100.0 | 100.0 | 100.0 | — |
| Builder — SDK & extensions | Widgets d'extension charges dynamiquement (modules ES tiers) | `builder-sdk-extensions-widgets-d-extension-charges-dynamiquement-modules-es-tier` | 98.7 | = | moyenne (amorcée) | 97.8 | — | — | 100.0 | — |
| Automatisation | Analyse spatiale du widget Analyse (catalogue d'outils et exécution) | `automatisation-analyse-spatiale-du-widget-analyse-catalogue-d-outils-et-ex-cution` | 98.7 | = | moyenne (amorcée) | 95.6 | 100.0 | 100.0 | 100.0 | 100.0 |
| Builder — Donnees | Panneau des sources de donnees (features/statistics/static) | `builder-donnees-panneau-des-sources-de-donnees-features-statistics-static` | 99.1 | = | haute (amorcée) | 98.5 | — | — | 100.0 | — |
| Configs/MapConfig | Couche de carte liée à une collection (tuiles/symbologie/pk) | `configs-mapconfig-couche-de-carte-liee-a-une-collection-tuiles-symbologie-pk` | 99.1 | = | haute (amorcée) | 98.6 | — | — | 100.0 | — |
| Administration | Copilote IA dans le builder d'app orchestrant des outils MCP réels en loopback | `administration-copilote-ia-dans-le-builder-d-app-orchestrant-des-outils-mcp-reel` | 98.7 | +0.1 | moyenne (amorcée) | 95.7 | 100.0 | 100.0 | 100.0 | — |
| Builder — Widgets | Widget Lecteur temporel (anime le contexte temporel global) | `builder-widgets-widget-lecteur-temporel-anime-le-contexte-temporel-global` | 98.7 | = | moyenne (amorcée) | 97.9 | — | — | 100.0 | — |
| Carte | Outil de croquis éphémère (formes libres, couleur) | `carte-outil-de-croquis-ephemere-formes-libres-couleur` | 98.7 | = | moyenne (amorcée) | 97.9 | — | — | 100.0 | — |
| auth | Capacités de déploiement dupliquées sur GET /me pour éviter deux requêtes par écran | `auth-capacites-de-deploiement-dupliquees-sur-get-me-pour-eviter-deux-requetes-pa` | 97.5 | = | basse (amorcée) | 95.8 | — | — | 100.0 | — |
| Navigation | Bandeau lecture seule (mode démo) | `navigation-bandeau-lecture-seule-mode-demo` | 98.7 | = | moyenne (amorcée) | 97.9 | — | — | 100.0 | — |
| Collections | Permissions calculées par collection, avec bypass admin.collections.manage sur GET/PATCH/DELETE/schema/sharing | `collections-permissions-calculees-par-collection-avec-bypass-admin-collections-m` | 98.8 | = | moyenne (amorcée) | 97.9 | — | — | 100.0 | — |
| Automatisation | Exporter une carte enregistrée (Bookmark) en image PNG ou PDF | `automatisation-exporter-une-carte-enregistree-bookmark-en-image-png-ou-pdf` | 98.8 | = | moyenne (amorcée) | 95.9 | 100.0 | 100.0 | 100.0 | — |
| Catalogue/Items | Permissions calculées par item (une seule porte, read/write/delete/share) | `catalogue-items-permissions-calculees-par-item-une-seule-porte-read-write-delete` | 99.2 | = | haute (amorcée) | 98.7 | — | — | 100.0 | — |
| Features (OGC API) | Exporter les entités brutes d'une collection (CSV/XLSX/GeoJSON/GPKG) | `features-ogc-api-exporter-les-entites-brutes-d-une-collection-csv-xlsx-geojson-g` | 98.9 | -0.1 | moyenne (amorcée) | 96.2 | 100.0 | 100.0 | 100.0 | — |
| Automatisation | Marquer une ou toutes les notifications comme lues | `automatisation-marquer-une-ou-toutes-les-notifications-comme-lues` | 98.9 | = | moyenne (amorcée) | 96.2 | 100.0 | 100.0 | 100.0 | — |
| Builder — Automatisation (pipelines) | Planification cron partagee (pipelines, rapports, alertes) | `builder-automatisation-pipelines-planification-cron-partagee-pipelines-rapports-` | 98.9 | = | moyenne (amorcée) | 98.2 | — | — | 100.0 | — |
| Automatisation | Consulter l'historique des évaluations d'une règle d'alerte | `automatisation-consulter-l-historique-des-evaluations-d-une-regle-d-alerte` | 99.0 | = | moyenne (amorcée) | 96.6 | 100.0 | 100.0 | 100.0 | — |
| Automatisation | Assistant de requête visuelle (Filtrer/Joindre/Résumer) | `automatisation-assistant-de-requete-visuelle-filtrer-joindre-resumer` | 99.0 | = | moyenne (amorcée) | 97.5 | 100.0 | — | 100.0 | — |
| Collections | Créer une collection vide à schéma explicite | `collections-creer-une-collection-vide-a-schema-explicite` | 99.0 | = | moyenne (amorcée) | 96.8 | 100.0 | 100.0 | 100.0 | — |
| Builder — Analytique globale | Contexte analytique global (periode x emprise x cross-filter) | `builder-analytique-globale-contexte-analytique-global-periode-x-emprise-x-cross-` | 99.1 | = | moyenne (amorcée) | 98.4 | — | — | 100.0 | 100.0 |
| Plateforme IA | Créer et modifier des entités depuis un agent MCP | `mcp-ecriture-donnees` | 99.1 | — | moyenne (amorcée) | 97.8 | 100.0 | — | 100.0 | — |
| Builder — Donnees | Six grains temporels pour une source statistics | `builder-donnees-six-grains-temporels-pour-une-source-statistics` | 99.1 | = | moyenne (amorcée) | 98.5 | — | — | 100.0 | — |
| Administration | Mapping claims OIDC vers groupes de partage | `administration-mapping-claims-oidc-vers-groupes-de-partage` | 99.2 | = | moyenne (amorcée) | 97.2 | 100.0 | 100.0 | 100.0 | — |
| IA | Copilote gouverné : quota LLM, fournisseur par tenant, outils MCP de lecture | `copilote-quota-et-fournisseur-par-tenant` | 99.2 | = | moyenne (amorcée) | 97.3 | 100.0 | 100.0 | 100.0 | — |
| Carte | Légende simple des couches visibles | `carte-legende-simple-des-couches-visibles` | 99.2 | = | moyenne (amorcée) | 98.7 | — | — | 100.0 | — |
| Carte | Peinture MapLibre brute personnalisée sur une couche (paint), en repli sans symbologie déclarative | `carte-peinture-maplibre-brute-personnalisee-sur-une-couche-paint-en-repli-sans-s` | 98.5 | = | basse (amorcée) | 97.4 | — | — | 100.0 | — |
| Carte | Réglage de l'opacité d'une couche raster | `carte-reglage-de-l-opacite-d-une-couche-raster` | 98.5 | = | basse (amorcée) | 97.4 | — | — | 100.0 | — |
| Catalogue | Créer un nouvel élément (App/Dashboard/Map/Site/Dataset/Pipeline/Requête visuelle) | `catalogue-creer-un-nouvel-element-app-dashboard-map-site-dataset-pipeline-requet` | 99.5 | = | haute (amorcée) | 99.2 | — | — | 100.0 | — |
| Catalogue | OGC API Records et fiche ISO 19139 | `catalogue-ogc-api-records-et-iso-19139` | 99.2 | = | moyenne (amorcée) | 97.5 | 100.0 | 100.0 | 100.0 | — |
| Apps & sites | Annuler/Rétablir dans le builder d'app | `apps-sites-annuler-retablir-dans-le-builder-d-app` | 99.3 | = | moyenne (amorcée) | 98.1 | 100.0 | — | 100.0 | — |
| Fédération des données | Compaction périodique des petits fichiers GeoParquet du lakehouse | `federation-des-donnees-compaction-periodique-des-petits-fichiers-geoparquet-du-l` | 99.3 | = | moyenne (amorcée) | 98.8 | — | — | 100.0 | — |
| Features (OGC API) | Tuiles vectorielles MVT servies par le cœur (avec RLS) | `features-ogc-api-tuiles-vectorielles-mvt-servies-par-le-cur-avec-rls` | 99.5 | = | haute (amorcée) | 98.5 | 100.0 | 100.0 | 100.0 | 100.0 |
| Features (OGC API) | SQL Lab : requête SQL en lecture seule sandboxée sur les collections visibles | `features-ogc-api-sql-lab-requete-sql-en-lecture-seule-sandboxee-sur-les-collecti` | 99.3 | = | moyenne (amorcée) | 97.8 | 100.0 | 100.0 | 100.0 | — |
| Builder | Gabarits d'apps déclaratifs et atlas d'impression | `builder-gabarits-d-apps-declaratifs-et-atlas-d-impression` | 99.3 | = | moyenne (amorcée) | 98.9 | — | — | 100.0 | — |
| Collections | Limiter géographiquement la lecture d'une collection par rôle ou groupe | `collections-limite-geographique-de-lecture-par-role-ou-groupe` | 99.4 | = | moyenne (amorcée) | 97.9 | 100.0 | 100.0 | 100.0 | — |
| Automatisation | Créer et lancer un pipeline par l'IA (agent MCP) | `automatisation-creer-et-lancer-un-pipeline-par-l-ia-agent-mcp` | 99.4 | = | moyenne (amorcée) | 98.5 | 100.0 | — | 100.0 | — |
| Automatisation | Choisir sa préférence de notification (toutes / échecs seulement / aucune) | `automatisation-choisir-sa-preference-de-notification-toutes-echecs-seulement-auc` | 99.4 | = | moyenne (amorcée) | 98.1 | 100.0 | 100.0 | 100.0 | — |
| Automatisation | Être notifié dans une cloche persistante du shell des jobs en échec/succès (ingestion, pipeline, export, export d'app, rapport) | `automatisation-etre-notifie-dans-une-cloche-persistante-du-shell-des-jobs-en-ech` | 99.4 | = | moyenne (amorcée) | 98.1 | 100.0 | 100.0 | 100.0 | — |
| Fédération des données | Créer un Dataset de plateforme à partir d'un Feature Service ArcGIS déjà moissonné (source live, sans copie) | `federation-des-donnees-creer-un-dataset-de-plateforme-a-partir-d-un-feature-serv` | 99.5 | = | moyenne (amorcée) | 99.2 | — | — | 100.0 | — |
| Catalogue/Portails publics | Aperçu social des items et datasets publics, vignette anonyme, sitemap complet | `catalogue-portails-publics-apercu-social-items-datasets-et-vignette-publique` | 99.7 | = | haute (amorcée) | 98.9 | 100.0 | 100.0 | 100.0 | — |
| Extensibilité | Activer/désactiver ou supprimer une extension enregistrée | `extensibilite-activer-desactiver-une-extension-enregistree-sans-la-supprimer` | 99.6 | = | moyenne (amorcée) | 98.6 | 100.0 | 100.0 | 100.0 | — |
| Extensibilité | Enregistrer un widget externe (Web Component) dans le registre d'extensions du tenant | `extensibilite-enregistrer-un-widget-externe-web-component-dans-le-registre-d-ext` | 99.6 | = | moyenne (amorcée) | 98.6 | 100.0 | 100.0 | 100.0 | — |
| Configs/Dataset | Définir un dataset comme objet de plateforme (source collection ou ArcGIS) | `configs-dataset-definir-un-dataset-comme-objet-de-plateforme-source-collection-o` | 99.7 | = | haute (amorcée) | 99.3 | 100.0 | — | 100.0 | — |
| Données | Historique d'entité avant/après et restauration | `donnees-historique-d-entite` | 99.7 | = | moyenne (amorcée) | 98.8 | 100.0 | 100.0 | 100.0 | — |
| Carte | Outil de mesure de distance et de surface | `carte-outil-de-mesure-de-distance-et-de-surface` | 99.7 | = | moyenne (amorcée) | 99.5 | — | — | 100.0 | — |
| Automatisation | Consulter l'historique des exécutions d'un rapport planifié | `automatisation-consulter-l-historique-des-executions-d-un-rapport-planifie` | 99.7 | = | moyenne (amorcée) | 98.9 | 100.0 | 100.0 | 100.0 | — |
| Conformité | Mesurer l'usage de stockage et de ressources d'un tenant | `conformite-mesurer-l-usage-de-stockage-et-de-ressources-d-un-tenant` | 99.4 | = | basse | 97.9 | 100.0 | 100.0 | 100.0 | — |
| Configs/Bookmark | Enregistrer un signet d'état analytique (temps, emprise, cross-filter) | `configs-bookmark-enregistrer-un-signet-d-etat-analytique-temps-emprise-cross-fil` | 99.7 | = | moyenne (amorcée) | 99.3 | 100.0 | — | 100.0 | — |
| Sécurité | Limiter le débit des routes sensibles (SQL Lab, LLM/copilote, jobs d'export/appexport, écritures harvest) par jeton appelant | `securite-limiter-le-debit-des-routes-sensibles-sql-lab-llm-copilote-jobs-d-expor` | 99.7 | +0.3 | moyenne (amorcée) | 99.5 | — | — | 100.0 | — |
| Automatisation | Lire une source REST ou Postgres externe dans un pipeline (connecteurs) | `automatisation-lire-une-source-rest-ou-postgres-externe-dans-un-pipeline-connect` | 99.7 | = | moyenne (amorcée) | 99.3 | 100.0 | — | 100.0 | — |
| Cartographie | Fonds de carte partagés par tenant | `cartographie-fonds-de-carte-partages-par-tenant` | 99.8 | = | moyenne (amorcée) | 99.3 | 100.0 | 100.0 | 100.0 | — |
| Catalogue/Items | Lineage et vue d'impact d'un item ou d'une collection avant suppression | `catalogue-lineage-et-vue-d-impact-avant-suppression` | 99.8 | = | moyenne (amorcée) | 99.3 | 100.0 | 100.0 | 100.0 | — |
| Déploiement | Haute disponibilité réelle : cœur multi-réplicas sans état local | `deploiement-haute-disponibilite-reelle-multi-replicas` | 99.9 | +0.2 | moyenne (amorcée) | 99.8 | — | — | 100.0 | — |
| Administration | Accéder à la console MinIO depuis la page d'infrastructure admin | `administration-acceder-a-la-console-minio-depuis-la-page-d-infrastructure-admin` | 100.0 | = | basse (amorcée) | 100.0 | — | — | 100.0 | — |
| Administration | Lancer TiTiler/Grafana depuis le shell derrière un gate cookie de courte durée | `administration-lancer-martin-titiler-grafana-depuis-le-shell-derriere-un-gate-co` | 100.0 | = | moyenne (amorcée) | 100.0 | 100.0 | 100.0 | 100.0 | — |
| Analytique | Agrégation live sur un dataset ArcGIS Feature Service moissonné, sans copie locale | `analytique-agregation-live-sur-un-dataset-arcgis-feature-service-moissonne-sans-` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| audit | Consulter le journal d'audit des actions sensibles | `audit-consulter-le-journal-d-audit-des-actions-sensibles` | 100.0 | = | haute (amorcée) | 100.0 | — | — | 100.0 | — |
| auth | Accès anonyme en lecture aux items/collections publics | `auth-acces-anonyme-en-lecture-aux-items-collections-publics` | 100.0 | = | haute (amorcée) | 100.0 | — | — | 100.0 | — |
| auth | Authentification OIDC (Keycloak) avec provisioning JIT du compte, et mode mock réservé au développement | `auth-authentification-oidc-keycloak-avec-provisioning-jit-du-compte-et-mode-mock` | 100.0 | = | haute (amorcée) | 100.0 | — | — | 100.0 | — |
| auth | Déconnexion | `auth-deconnexion` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| auth | Garde : refus de démarrer en mode mock d'authentification hors développement | `auth-garde-refus-de-demarrer-en-mode-mock-d-authentification-hors-developpement` | 100.0 | = | haute (amorcée) | 100.0 | — | — | 100.0 | — |
| Automatisation | Lister les pièces jointes d'une entité via un agent MCP | `automatisation-lister-les-pieces-jointes-d-une-entite-via-un-agent-mcp` | 100.0 | = | moyenne (amorcée) | 100.0 | 100.0 | — | 100.0 | — |
| Automatisation | Stocker un secret chiffré (clé API, DSN Postgres) pour un connecteur de pipeline | `automatisation-stocker-un-secret-chiffre-cle-api-dsn-postgres-pour-un-connecteur` | 100.0 | = | moyenne (amorcée) | 100.0 | 100.0 | 100.0 | 100.0 | — |
| Builder — Actions composees | Bus d'evenements/actions par app (ActionBus) | `builder-actions-composees-bus-d-evenements-actions-par-app-actionbus` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Actions composees | Compositeur d'actions widget-a-widget (ActionsPanel) | `builder-actions-composees-compositeur-d-actions-widget-a-widget-actionspanel` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Actions composees | Liste des actions filtree par page (mais config globale) | `builder-actions-composees-liste-des-actions-filtree-par-page-mais-config-globale` | 100.0 | = | basse (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Automatisation (pipelines) | Validation locale du graphe de pipeline (miroir du serveur) | `builder-automatisation-pipelines-validation-locale-du-graphe-de-pipeline-miroir-` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — CEL & expressions | Bindings CEL generalises sur n'importe quelle prop de widget | `builder-cel-expressions-bindings-cel-generalises-sur-n-importe-quelle-prop-de-wi` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — CEL & expressions | Diagnostic centralise des erreurs d'expression CEL avant sauvegarde | `builder-cel-expressions-diagnostic-centralise-des-erreurs-d-expression-cel-avant` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — CEL & expressions | Visibilite conditionnelle d'un widget (visibleWhen, CEL) | `builder-cel-expressions-visibilite-conditionnelle-d-un-widget-visiblewhen-cel` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Copilote IA | Cinq operations client allowlistees pour le copilote | `builder-copilote-ia-cinq-operations-client-allowlistees-pour-le-copilote` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Copilote IA | Jeton MCP scope obtenu par signinSilent iframe pour le copilote | `builder-copilote-ia-jeton-mcp-scope-obtenu-par-signinsilent-iframe-pour-le-copil` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Cross-filter | Lien de cross-filter entre deux datasets (attribut ou spatial) | `builder-cross-filter-lien-de-cross-filter-entre-deux-datasets-attribut-ou-spatia` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Donnees | Neuf agregats analytiques dont countDistinct/median/percentile/stddev | `builder-donnees-neuf-agregats-analytiques-dont-countdistinct-median-percentile-s` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Export d'app | Detection des widgets consommateurs d'ecriture pour l'avertissement d'export | `builder-export-d-app-detection-des-widgets-consommateurs-d-ecriture-pour-l-avert` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Modeles | Cinq modeles de demarrage (app/tableau de bord/site) | `builder-modeles-cinq-modeles-de-demarrage-app-tableau-de-bord-site` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Requete visuelle | Constructeur de filtres visuel compile en SQL parametrable | `builder-requete-visuelle-constructeur-de-filtres-visuel-compile-en-sql-parametra` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Requete visuelle | Inference du schema de sortie d'une requete visuelle (colonnes/types) | `builder-requete-visuelle-inference-du-schema-de-sortie-d-une-requete-visuelle-co` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Requete visuelle | Jointure entre collections dans l'assistant de requete visuelle | `builder-requete-visuelle-jointure-entre-collections-dans-l-assistant-de-requete-` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Runtime | Deplacement d'un widget par boutons flechés (canevas) | `builder-runtime-deplacement-d-un-widget-par-boutons-fleches-canevas` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Runtime | Editeur d'actions a l'entree de chapitre limite a un payload de centrage carte | `builder-runtime-editeur-d-actions-a-l-entree-de-chapitre-limite-a-un-payload-de-` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Runtime | Grille responsive multi-breakpoints (sm/md/lg) | `builder-runtime-grille-responsive-multi-breakpoints-sm-md-lg` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Runtime | Isolation des crashs de widget (error boundary) | `builder-runtime-isolation-des-crashs-de-widget-error-boundary` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Runtime | Redimensionnement d'un widget sur le canevas | `builder-runtime-redimensionnement-d-un-widget-sur-le-canevas` | 100.0 | = | haute (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — SDK & extensions | Pont Web Components pour widgets tiers (props/evenements/actions) | `builder-sdk-extensions-pont-web-components-pour-widgets-tiers-props-evenements-a` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — SDK & extensions | SDK public re-exporte pour les auteurs de widgets tiers | `builder-sdk-extensions-sdk-public-re-exporte-pour-les-auteurs-de-widgets-tiers` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — SDK & extensions | Widget de demonstration 'Compteur (WC)' toujours present dans la palette de production | `builder-sdk-extensions-widget-de-demonstration-compteur-wc-toujours-present-dans` | 100.0 | = | basse (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Theme | Theme d'app (couleurs/police/arrondi/espacement) | `builder-theme-theme-d-app-couleurs-police-arrondi-espacement` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Widgets | Rattachement direct a un dataset partage depuis le PropsPanel d'un widget | `builder-widgets-rattachement-direct-a-un-dataset-partage-depuis-le-propspanel-d-` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Widgets | Telechargement direct GeoJSON/CSV d'un jeu de donnees | `builder-widgets-telechargement-direct-geojson-csv-d-un-jeu-de-donnees` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Widgets | Widget Fiche jeu de donnees (datasetCard) | `builder-widgets-widget-fiche-jeu-de-donnees-datasetcard` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Widgets | Widget Galerie (catalogue public filtrable) | `builder-widgets-widget-galerie-catalogue-public-filtrable` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Widgets | Widget Hero (bandeau) avec validation de schema d'URL anti-injection | `builder-widgets-widget-hero-bandeau-avec-validation-de-schema-d-url-anti-injecti` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Widgets | Widget Navigation (menu de pages automatique) | `builder-widgets-widget-navigation-menu-de-pages-automatique` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Widgets | Widget Onglets (conteneur, layout imbrique par onglet) | `builder-widgets-widget-onglets-conteneur-layout-imbrique-par-onglet` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Widgets | Widget Section riche (markdown assaini) | `builder-widgets-widget-section-riche-markdown-assaini` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Builder — Widgets | Widget Selecteur (valeurs distinctes -> cross-filter multi-valeur) | `builder-widgets-widget-selecteur-valeurs-distinctes-cross-filter-multi-valeur` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Carte | Classification par seuils naturels (Jenks) | `carte-classification-par-seuils-naturels-jenks` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Carte | Contrôle de la caméra 3D (inclinaison/orientation) | `carte-controle-de-la-camera-3d-inclinaison-orientation` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Carte | Introspection d'une couche GeoJSON externe (champs, statistiques calculés côté client) | `carte-introspection-d-une-couche-geojson-externe-champs-statistiques-calcules-co` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Carte | Palette de couleur reprenant le thème du site (theme-primary) | `carte-palette-de-couleur-reprenant-le-theme-du-site-theme-primary` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Carte | Popup avancé : gabarit Markdown avec expressions CEL | `carte-popup-avance-gabarit-markdown-avec-expressions-cel` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Carte | Symbologie couleur catégorielle/continue/classée | `carte-symbologie-couleur-categorielle-continue-classee` | 100.0 | = | haute (amorcée) | 100.0 | — | — | 100.0 | — |
| Carte | Sélection du fond de carte (basemap) | `carte-selection-du-fond-de-carte-basemap` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Catalogue | Mes vues (signets) | `catalogue-mes-vues-signets` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Catalogue/Items | Métadonnées ouvertes d'un item (licence, langue) | `catalogue-items-metadonnees-ouvertes-d-un-item-licence-langue` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Catalogue/Métadonnées | Catalogue curaté de licences/fréquences/langues | `catalogue-metadonnees-catalogue-curate-de-licences-frequences-langues` | 100.0 | = | moyenne (amorcée) | 100.0 | 100.0 | 100.0 | 100.0 | — |
| CI/Qualité | Analyser statiquement le code à la recherche de vulnérabilités (CodeQL) | `ci-qualite-analyser-statiquement-le-code-a-la-recherche-de-vulnerabilites-codeql` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| CI/Qualité | Auditer les dépendances npm à la recherche de vulnérabilités connues, avec allowlist | `ci-qualite-auditer-les-dependances-npm-a-la-recherche-de-vulnerabilites-connues-` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| CI/Qualité | Auditer les dépendances Python à la recherche de vulnérabilités connues | `ci-qualite-auditer-les-dependances-python-a-la-recherche-de-vulnerabilites-connu` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| CI/Qualité | Bloquer un push/PR contenant un secret détecté dans l'arbre de travail | `ci-qualite-bloquer-un-push-pr-contenant-un-secret-detecte-dans-l-arbre-de-travai` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| CI/Qualité | Empêcher qu'un nom documenté dans .env.example comme réglable ne soit en réalité substitué nulle part | `ci-qualite-empecher-qu-un-nom-documente-dans-env-example-comme-reglable-ne-soit-` | 100.0 | = | moyenne (amorcée) | — | — | — | 100.0 | — |
| CI/Qualité | Empêcher qu'une variable d'environnement lue par le cœur reste non câblée dans la stack packagée | `ci-qualite-empecher-qu-une-variable-d-environnement-lue-par-le-cur-reste-non-cab` | 100.0 | = | haute (amorcée) | — | — | — | 100.0 | — |
| CI/Qualité | Empêcher toute dérive entre le schéma OpenAPI du cœur et les types TS générés côté shell | `ci-qualite-empecher-toute-derive-entre-le-schema-openapi-du-cur-et-les-types-ts-` | 100.0 | = | haute (amorcée) | 100.0 | — | — | 100.0 | — |
| CI/Qualité | Exécuter la suite E2E shell contre un vrai serveur Keycloak (OIDC réel, pas le mode mock) | `ci-qualite-executer-la-suite-e2e-shell-contre-un-vrai-serveur-keycloak-oidc-reel` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| CI/Qualité | Garantir qu'aucune image (propre ou tierce) n'utilise un tag flottant (latest, mineur/majeur nu, mot-clé mouvant) | `ci-qualite-garantir-qu-aucune-image-propre-ou-tierce-n-utilise-un-tag-flottant-l` | 100.0 | = | moyenne (amorcée) | — | — | — | 100.0 | — |
| CI/Qualité | Garantir que la porte de release démarre Postgres avec les mêmes réglages que la CI | `ci-qualite-garantir-que-la-porte-de-release-demarre-postgres-avec-les-memes-regl` | 100.0 | = | moyenne (amorcée) | — | — | — | 100.0 | — |
| CI/Qualité | Vérifier automatiquement lint/format/tests/couverture/E2E/build du shell à chaque push/PR | `ci-qualite-verifier-automatiquement-lint-format-tests-couverture-e2e-build-du-sh` | 100.0 | = | haute (amorcée) | 100.0 | — | — | 100.0 | — |
| CI/Qualité | Vérifier automatiquement lint/format/types/tests/couverture du cœur à chaque push/PR | `ci-qualite-verifier-automatiquement-lint-format-types-tests-couverture-du-cur-a-` | 100.0 | = | haute (amorcée) | 100.0 | — | — | 100.0 | — |
| Collections | Inscrire/retirer une table de la publication logique CDC | `collections-inscrire-retirer-une-table-de-la-publication-logique-cdc` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Configs/Alerte | Valider qu'une règle d'alerte référence un dataset lisible | `configs-alerte-valider-qu-une-regle-d-alerte-reference-un-dataset-lisible` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Configs/Bookmark | Valider qu'un bookmark référence une app/dashboard lisible | `configs-bookmark-valider-qu-un-bookmark-reference-une-app-dashboard-lisible` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Configs/Dataset | Rattacher un dataset à son pipeline source (créé via la requête visuelle) | `configs-dataset-rattacher-un-dataset-a-son-pipeline-source-cree-via-la-requete-v` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Configs/Dataset | Valider qu'un dataset référence une collection lisible du même tenant | `configs-dataset-valider-qu-un-dataset-reference-une-collection-lisible-du-meme-t` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Configs/Pipeline | Valider la topologie et les opérations d'un pipeline (acyclique, un seul reader/writer par nœud, ops connus) | `configs-pipeline-valider-la-topologie-et-les-operations-d-un-pipeline-acyclique-` | 100.0 | = | haute (amorcée) | 100.0 | — | — | 100.0 | — |
| Configs/Rapport | Valider qu'un rapport référence un bookmark lisible | `configs-rapport-valider-qu-un-rapport-reference-un-bookmark-lisible` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Données | Configuration des champs de pièces jointes d'une collection | `donnees-configuration-des-champs-de-pieces-jointes-d-une-collection` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Données | Fiche dataset publique (/public/datasets/:collectionId) | `donnees-fiche-dataset-publique-public-datasets-collectionid` | 100.0 | = | haute (amorcée) | 100.0 | 100.0 | — | 100.0 | — |
| Données | Édition des métadonnées ouvertes (DCAT) d'une collection | `donnees-edition-des-metadonnees-ouvertes-dcat-d-une-collection` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Déploiement | Créer le premier compte administrateur pendant l'installation | `deploiement-creer-le-premier-compte-administrateur-pendant-l-installation` | 100.0 | = | haute (amorcée) | 100.0 | — | — | 100.0 | — |
| Déploiement | Démarrer une stack de développement complète en une commande | `deploiement-demarrer-une-stack-de-developpement-complete-en-une-commande` | 100.0 | = | haute (amorcée) | 100.0 | — | — | 100.0 | — |
| Déploiement | Déployer en production avec des images pré-construites publiées (aucun build sur l'hôte), hôte public piloté par une seule variable | `deploiement-deployer-en-production-avec-des-images-pre-construites-publiees-aucu` | 100.0 | = | haute (amorcée) | 100.0 | — | — | 100.0 | — |
| Déploiement | Générer automatiquement un .env avec des secrets forts au premier démarrage | `deploiement-generer-automatiquement-un-env-avec-des-secrets-forts-au-premier-dem` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Déploiement | Installeur guidé interactif (Docker, jq, profils, .env, Tailscale, sauvegarde, premier admin) | `deploiement-installeur-guide-interactif-docker-jq-profils-env-tailscale-sauvegar` | 100.0 | = | haute (amorcée) | 100.0 | — | — | 100.0 | — |
| Déploiement | Publier l'instance sur Internet sans ouvrir de port (tunnel Tailscale Funnel) | `deploiement-publier-l-instance-sur-internet-sans-ouvrir-de-port-tunnel-tailscale` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Export statique | Chargement des extensions tierces en mode Connecte uniquement | `export-statique-chargement-des-extensions-tierces-en-mode-connecte-uniquement` | 100.0 | = | moyenne (amorcée) | — | — | — | 100.0 | — |
| Export statique | Client zero-backend pour le mode Statique (donnees gelees) | `export-statique-client-zero-backend-pour-le-mode-statique-donnees-gelees` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Export statique | Runtime autonome pour bundle d'app exporte (Statique + Connecte) | `export-statique-runtime-autonome-pour-bundle-d-app-exporte-statique-connecte` | 100.0 | = | haute (amorcée) | — | — | — | 100.0 | — |
| Fédération des données | Export DCAT-AP du catalogue (catalogue complet + fiche dataset, JSON-LD) | `federation-des-donnees-export-dcat-ap-du-catalogue-catalogue-complet-fiche-datas` | 100.0 | = | moyenne (amorcée) | 100.0 | 100.0 | 100.0 | 100.0 | — |
| Fédération des données | Planification périodique du moissonnage d'une source (intervalle en minutes) | `federation-des-donnees-planification-periodique-du-moissonnage-d-une-source-inte` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Gouvernance/Licences | Distribuer les notices de licences tierces (GPL/AGPL) avec les images qui embarquent du code sous ces licences | `gouvernance-licences-distribuer-les-notices-de-licences-tierces-gpl-agpl-avec-le` | 100.0 | = | basse (amorcée) | 100.0 | — | — | 100.0 | — |
| Navigation | Barre de statut (version + tenant) | `navigation-barre-de-statut-version-tenant` | 100.0 | = | basse (amorcée) | 100.0 | — | — | 100.0 | — |
| Navigation | Layout triptyque adaptatif (3 colonnes desktop / onglets mobile) | `navigation-layout-triptyque-adaptatif-3-colonnes-desktop-onglets-mobile` | 100.0 | = | haute (amorcée) | 100.0 | — | — | 100.0 | — |
| Navigation | Menu compte (rôle affiché + déconnexion) | `navigation-menu-compte-role-affiche-deconnexion` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Plateforme IA | Serveur MCP authentifié (OAuth 2.1 + PKCE) exposant des outils au catalogue/aux items/au partage | `plateforme-ia-serveur-mcp-authentifie-oauth-2-1-pkce-exposant-des-outils-au-cata` | 100.0 | = | haute (amorcée) | 100.0 | 100.0 | — | 100.0 | — |
| Provisioning | Provisionner automatiquement une VM et y déployer GeoStudio sur un hyperviseur Proxmox | `provisioning-provisionner-automatiquement-une-vm-et-y-deployer-geostudio-sur-un-` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Recherche | Recherche hybride des collections (même mécanisme RRF que les items) | `recherche-recherche-hybride-des-collections-meme-mecanisme-rrf-que-les-items` | 100.0 | = | moyenne (amorcée) | 100.0 | 100.0 | — | 100.0 | — |
| Release | Générer et publier un SBOM par image de release | `release-generer-et-publier-un-sbom-par-image-de-release` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Release | Publier une release taguée : porte de tests puis construction/publication de 8 images sur un registre public | `release-publier-une-release-taguee-porte-de-tests-puis-construction-publication-` | 100.0 | = | haute (amorcée) | 100.0 | — | — | 100.0 | — |
| Release | Scanner les images publiées à la recherche de vulnérabilités (Trivy, report-only) | `release-scanner-les-images-publiees-a-la-recherche-de-vulnerabilites-trivy-repor` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| roles | Navigation dérivée du profil : un domaine sans privilège est masqué, un domaine sans capacité est verrouillé et expliqué | `roles-navigation-derivee-du-profil-un-domaine-sans-privilege-est-masque-un-domai` | 100.0 | = | haute (amorcée) | 100.0 | — | — | 100.0 | — |
| Réseau/Sécurité | Ajouter des en-têtes de sécurité HTTP (HSTS, nosniff, frame-deny, referrer-policy) sur les routes exposées | `reseau-securite-ajouter-des-en-tetes-de-securite-http-hsts-nosniff-frame-deny-re` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Réseau/Sécurité | Bloquer les scripts/ressources non autorisés via une Content-Security-Policy | `reseau-securite-bloquer-les-scripts-ressources-non-autorises-via-une-content-sec` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Réseau/Sécurité | Exécuter les conteneurs applicatifs en utilisateur non-root | `reseau-securite-executer-les-conteneurs-applicatifs-en-utilisateur-non-root` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Réseau/Sécurité | Limiter le débit de requêtes contre le cœur et le shell exposés | `reseau-securite-limiter-le-debit-de-requetes-contre-le-cur-et-le-shell-exposes` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Sauvegarde | Garantir que chaque bucket S3 utilisé par le cœur est couvert par la sauvegarde | `sauvegarde-garantir-que-chaque-bucket-s3-utilise-par-le-cur-est-couvert-par-la-s` | 100.0 | = | moyenne (amorcée) | — | — | — | 100.0 | — |
| Sauvegarde | Restaurer une sauvegarde | `sauvegarde-restaurer-une-sauvegarde` | 100.0 | = | haute (amorcée) | 100.0 | — | — | 100.0 | — |
| Sauvegarde | Rotation automatique des sauvegardes (7 quotidiennes + 4 hebdomadaires, locale et hors-site) | `sauvegarde-rotation-automatique-des-sauvegardes-7-quotidiennes-4-hebdomadaires-l` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Sauvegarde | Répliquer les sauvegardes vers une cible hors-site S3-compatible | `sauvegarde-repliquer-les-sauvegardes-vers-une-cible-hors-site-s3-compatible` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Sauvegarde | Sauvegarde quotidienne chiffrée de Postgres, des buckets MinIO et du realm Keycloak | `sauvegarde-sauvegarde-quotidienne-chiffree-de-postgres-des-buckets-minio-et-du-r` | 100.0 | = | haute (amorcée) | 100.0 | — | — | 100.0 | — |
| Supervision | Détecter automatiquement un service en panne avant de router du trafic vers lui | `supervision-detecter-automatiquement-un-service-en-panne-avant-de-router-du-traf` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Supervision | Observabilité packagée (Grafana + Prometheus + Loki + Tempo, dashboards pré-provisionnés) | `supervision-observabilite-packagee-grafana-prometheus-loki-tempo-dashboards-pre-` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Supervision | Recevoir une alerte SLO par webhook (latence API/tuiles, backlog de jobs, taux de 5xx) | `supervision-recevoir-une-alerte-slo-par-webhook-latence-api-tuiles-backlog-de-jo` | 100.0 | = | moyenne (amorcée) | 100.0 | — | — | 100.0 | — |
| Paramètres | Préférences utilisateur : langue et fuseau | `parametres-preferences-de-langue-et-fuseau` | 100.0 | = | moyenne (amorcée) | — | 100.0 | 100.0 | 100.0 | — |
| Démarrage | Tableau de bord dérivé d'une carte en un clic | `demarrage-tableau-de-bord-derive` | 100.0 | = | haute (amorcée) | — | 100.0 | 100.0 | 100.0 | — |
| Données | Référentiel communes ADMIN EXPRESS chargeable | `donnees-referentiels-communes-admin-express` | 100.0 | — | moyenne (amorcée) | — | 100.0 | 100.0 | 100.0 | — |
