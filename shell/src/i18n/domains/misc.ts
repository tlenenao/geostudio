// SPDX-License-Identifier: Apache-2.0
// Domaine « misc » du catalogue : chargé avec les modules qui en consomment les clés
// (chaque consommateur importe ce fichier, garde : domains.test.ts).
import { registerMessages } from "../index";

export const misc = {
  // Actions sur un item
  "actions.menu": "Actions",
  "actions.menuFor": "Actions de {title}",
  "actions.edit": "Modifier",
  "actions.publish": "Publier",
  "actions.unpublish": "Dépublier",
  "actions.thumbnail": "Miniature",
  "actions.share": "Partager",
  "actions.delete": "Supprimer",
  "actions.scheduleReport": "Programmer un rapport",
  "actions.deleteTitle": "Supprimer l'élément",
  "actions.deleteMessage": "Supprimer « {title} » ? Cette action est irréversible.",
  "actions.saveFailed": "Échec de l'enregistrement.",
  "actions.uploadFailed": "Échec de l'envoi.",
  "actions.deleteFailed": "Échec de la suppression.",

  // Vue d'impact avant suppression (ARC4-F15)
  "impact.loading": "Analyse des dépendances…",
  "impact.failed": "Dépendances non vérifiées : la vue d'impact est indisponible.",
  "impact.none": "Aucun autre objet ne dépend de celui-ci.",
  "impact.headingOne": "{n} objet dépend de celui-ci et sera affecté :",
  "impact.headingMany": "{n} objets dépendent de celui-ci et seront affectés :",
  "impact.indirect": "indirect",
  "impact.hiddenOne": "+ {n} autre objet que vous n'avez pas le droit de voir.",
  "impact.hiddenMany": "+ {n} autres objets que vous n'avez pas le droit de voir.",
  "actions.publishFailed": "Échec de la publication.",

  // Titres de document par vue (WCAG 2.4.2)
  "itemCard.open": "Ouvrir",
  "itemCard.openFor": "Ouvrir {title}",

  // Catalogue
  "dataPage.tabDatasets": "Jeux de données",
  "dataPage.tabPipelines": "Pipelines",
  "dataPage.tabAlerts": "Alertes",
  "dataPage.tabsLabel": "Sections des données",
  "dataPage.import": "Importer",
  "dataPage.newPipeline": "Nouveau pipeline",
  "dataPage.sqlLab": "SQL Lab",
  "createPage.startHeading": "Commencer",
  "createPage.newMap": "Nouvelle carte",
  "createPage.newMapTitle": "Nouvelle carte",
  "createPage.import": "Importer un fichier",
  "createPage.describe": "Décrire ce que je veux",
  "createPage.templatesHeading": "Modèles d'App",
  "createPage.withSample": "Avec des données d'exemple",
  "createPage.fromScratch": "Partir de zéro…",
  "createPage.samplesHeading": "Données d'exemple",
  "createPage.loadSample": "Charger",
  "createPage.openSample": "Ouvrir la carte",
  "createPage.failed": "La création a échoué.",
  "dataPage.samples": "Données d'exemple",
  "dataPage.etlUnavailable":
    "Les pipelines sont indisponibles sur cette instance, contactez votre administrateur.",
  "catalog.countOne": "{n} élément",
  "catalog.countMany": "{n} éléments",
  "catalog.allOption": "Tous",
  "catalog.scopeMine": "Mes éléments",
  "catalog.scopeShared": "Partagés avec moi",
  "catalog.scopePublic": "Publics",
  "catalog.sortRelevance": "Pertinence",
  "catalog.sortDateDesc": "Date de création (récent d'abord)",
  "catalog.sortDateAsc": "Date de création (ancien d'abord)",
  "catalog.sortUpdatedDesc": "Date de modification (récent d'abord)",
  "catalog.sortTitleAsc": "Titre (A→Z)",
  "catalog.sortTitleDesc": "Titre (Z→A)",
  "catalog.filterLabel": "Filtrer",
  "catalog.searchLabel": "Rechercher",
  "catalog.typeLabel": "Type",
  "catalog.scopeLabel": "Portée",
  "catalog.sortByLabel": "Trier par",
  "catalog.ownerLabel": "Propriétaire",
  "catalog.keywordsLabel": "Mots-clés",
  "catalog.statusLabel": "Statut",
  "catalog.statusNone": "Standard",
  "catalog.statusAuthoritative": "Référence",
  "catalog.statusDeprecated": "Déprécié",
  "catalog.spatialSearchLabel": "Recherche spatiale",
  "catalog.spatialShow": "Afficher la carte",
  "catalog.spatialHide": "Masquer la carte",
  "catalog.loadError": "Erreur de chargement.",
  "catalog.emptyFilteredDescription": "Aucun élément ne correspond à ces filtres.",
  "catalog.emptyFilteredTitle": "Aucun résultat",
  "catalog.resultsHeading": "Résultats",
  "catalog.emptyNoFilterDescription":
    "Créez votre première carte, application ou jeu de données pour commencer.",
  "catalog.emptyBookmarksTitle": "Aucune vue enregistrée pour l'instant",
  "catalog.emptyBookmarksDescription":
    "Enregistrez une vue depuis une application pour la retrouver ici.",
  "catalog.emptyReportsTitle": "Aucun rapport pour l'instant",
  "catalog.emptyReportsDescription":
    "Programmez un rapport pour recevoir une vue enregistrée en PDF à intervalle régulier.",
  "catalog.emptyReportsAction": "Programmer un rapport",
  "start.title": "Démarrer",
  "start.lead": "Trois façons d'obtenir une première app utile en quelques minutes.",
  "start.import": "Importer un fichier",
  "start.explore": "Explorer un exemple",
  "start.describe": "Décrire ce que je veux",
  "start.browseTemplates": "Partir d'un gabarit",
  "start.exampleTitle": "Exemple — tableau de bord territorial",
  "start.readerEmpty": "Rien n'a encore été partagé avec vous.",
  "tour.start": "Visite guidée",
  "tour.welcomeTitle": "Bienvenue dans GeoStudio",
  "tour.welcomeBody":
    "L'accueil rassemble vos cartes, apps et tableaux de bord, ainsi que ce que l'on partage avec vous.",
  "tour.createTitle": "Créer",
  "tour.createBody":
    "Créez une carte, ou une app à partir d'un gabarit prêt à l'emploi, avec des données d'exemple si besoin.",
  "tour.dataTitle": "Données",
  "tour.dataBody":
    "Importez vos fichiers (GeoPackage, CSV, Shapefile…) : ils deviennent des collections réutilisables dans vos cartes et apps.",
  "tour.searchTitle": "Recherche rapide",
  "tour.searchBody":
    "Ctrl+K (⌘K sur Mac) ouvre la palette : naviguez et retrouvez un élément sans quitter le clavier.",
  "tour.progress": "Étape {n} sur {total}",
  "tour.previous": "Précédent",
  "tour.next": "Suivant",
  "tour.finish": "Terminer",
  "tour.browseTemplates": "Parcourir les gabarits",
  "catalog.emptyNoFilterTitle": "Aucun élément pour l'instant",
  "catalog.resetFilters": "Réinitialiser les filtres",
  "catalog.summaryLabel": "Résumé",
  "catalog.searchResultLabel": "Recherche",
  "catalog.spatialExtentLabel": "Emprise spatiale",
  "catalog.spatialMapTitle": "Carte de sélection de l'emprise",
  "catalog.spatialFieldsLegend": "Ou saisir l'emprise en degrés",
  "catalog.spatialWest": "Ouest (longitude min.)",
  "catalog.spatialSouth": "Sud (latitude min.)",
  "catalog.spatialEast": "Est (longitude max.)",
  "catalog.spatialNorth": "Nord (latitude max.)",
  "catalog.spatialApply": "Appliquer l'emprise",
  "catalog.spatialInvalid":
    "Emprise invalide : renseignez les quatre valeurs (ouest < est, sud < nord, longitude entre -180 et 180, latitude entre -90 et 90).",
  "catalog.spatialDrawAria": "Dessiner un rectangle de recherche spatiale",

  // Breadcrumb
  "breadcrumb.label": "Fil d'Ariane",

  // ConfirmDialog
  "confirmDialog.cancel": "Annuler",
  "metadataForm.licenseLabel": "Licence",
  "metadataForm.languageLabel": "Langue",

  // Combobox
  "combobox.noResults": "Aucun résultat",

  // Chip
  "chip.remove": "Retirer {item}",
  "chip.removeGeneric": "Retirer",

  // DataTable
  "dataTable.selectRow": "Sélectionner {item}",
  "dataTable.selectRowGeneric": "Sélectionner la ligne",

  // Motif de navigation partagé (lien de retour au catalogue depuis un écran
  // d'administration/édition en triptyque) — réutilisé par plusieurs pages.
  "nav.backToCatalog": "← Retour au catalogue",

  // SettingsNav (shell/chrome/SettingsNav.tsx) — panneau de gauche partagé
  // par la page Paramètres et les sept pages d'administration (fusion des
  // anciens domaines "admin"/"settings", capabilities.ts) : "Général" est
  // toujours visible, les sept liens admin restent filtrés par privilège
  // comme la barre de domaines — un privilège manquant masque le lien.
  "settingsNav.label": "Navigation des paramètres",
  "settingsNav.linkGeneral": "Général →",
  "quota.itemsExceeded":
    "Quota d'éléments atteint ({current}/{limit}) : supprimez des éléments inutiles ou demandez à un administrateur d'augmenter la limite (Administration > Infrastructure).",
  "quota.collectionsExceeded":
    "Quota de collections atteint ({current}/{limit}) : supprimez des collections inutiles ou demandez à un administrateur d'augmenter la limite (Administration > Infrastructure).",
  "quota.storageExceeded":
    "Quota de stockage atteint ({current}/{limit}) : le fichier a été refusé. Supprimez des fichiers ou demandez à un administrateur d'augmenter la limite (Administration > Infrastructure).",

  // ItemDetailPage
  "itemDetail.notFound": "Élément introuvable.",
  "itemDetail.elementLabel": "Élément",
  "itemDetail.ownerLabel": "Propriétaire : {owner}",
  "itemDetail.openEditor": "Ouvrir dans l'éditeur",
  "itemDetail.editorUnavailableTitle": "Éditeur indisponible pour ce type",
  "publish.title": "Publier",
  "publish.privateCollections":
    "Cet élément lit des collections qui ne sont pas publiques : un visiteur anonyme verrait l'élément sans ses données.",
  "publish.privateMaps":
    "Cet élément affiche des cartes ni publiées ni publiques : un visiteur anonyme ne les verrait pas.",
  "publish.itemOnly": "Publier sans les dépendances",
  "publish.withDependencies": "Publier aussi les dépendances",
  "publish.blockedDependencies":
    "Dépendances que vous ne pouvez pas publier (à faire publier par leur propriétaire) :",
  "publish.otherDependencies":
    "Autres dépendances qu'un visiteur anonyme ne lirait pas (à publier depuis leur page ou par leur propriétaire) :",
  "publish.dependenciesFailed":
    "L'élément n'a pas été publié : échec de la publication de {names}.",

  // ConfigHistoryPanel (builder)
  "configHistory.heading": "Historique",
  "configHistory.loadError": "Impossible de charger l'historique des versions.",
  "configHistory.restoreError": "Impossible de restaurer cette version.",
  "configHistory.empty": "Aucune version enregistrée.",
  "configHistory.versionLabel": "Version {version} — {date}",
  "configHistory.currentLabel": "(courante)",
  "configHistory.compareButton": "Comparer",
  "configHistory.compareHeading": "Version {version} → version courante ({current})",
  "configHistory.compareEmpty": "Aucune différence avec la version courante.",
  "configHistory.compareError": "Impossible de comparer cette version.",
  "configHistory.compareClose": "Fermer la comparaison",
  "configHistory.restoreButton": "Restaurer",
  "configHistory.confirmTitle": "Restaurer cette version ?",
  "configHistory.confirmMessage":
    "Restaurer la version {version} ? Les modifications non enregistrées seront perdues.",
  "resourceType.app": "App",
  "resourceType.dashboard": "Tableau de bord",
  "resourceType.map": "Carte",
  "resourceType.site": "Site",
  "resourceType.dataset": "Jeu de données",
  "resourceType.bookmark": "Vue enregistrée",
  "resourceType.pipeline": "Pipeline",
  "resourceType.alert": "Alerte",
  "resourceType.report": "Rapport",
  "resourceType.tileset3d": "Tuiles 3D",
  "resourceType.terrain3d": "Terrain 3D",
  "resourceType.raster": "Raster",
  "resourceType.external": "Externe",
  "desktop.startupError": "Erreur de démarrage : {message}",
  "desktop.unsupported": "Non disponible en mode desktop.",
  "icon.unknown": "Icône Lucide inconnue : {name}",

  // Catalogue public, SEO et parcours lecteur (P35)
  "publicPage.notFound": "Page introuvable.",
  "publicPage.notFoundHeading": "Page publique",
  "publicCatalog.title": "Catalogue public",
  "publicCatalog.description": "Cartes, applications, sites et jeux de données publiés.",
  "publicCatalog.typeLabel": "Type",
  "publicCatalog.allTypes": "Tous les types",
  "publicCatalog.tagLabel": "Mot-clé",
  "publicCatalog.empty": "Aucun contenu public pour le moment.",
  "publicCatalog.loadError": "Impossible de charger le catalogue public.",
  "publicCatalog.previous": "Page précédente",
  "publicCatalog.next": "Page suivante",
  "publicCatalog.pageOf": "Page {page} sur {pages}",
  "itemDetail.openView": "Ouvrir",
  "itemDetail.licenseLabel": "Licence",
  "itemDetail.keywordsLabel": "Mots-clés",
  "itemDetail.languageLabel": "Langue",
  "itemDetail.columnsLabel": "Colonnes",
  "itemDetail.featureCountLabel": "Volume",
  "itemDetail.publicUrlLabel": "URL publique",
  "itemDetail.copyUrl": "Copier l'URL",
  "itemDetail.urlCopied": "URL copiée.",
  "itemDetail.slugInvalid": "Slug invalide : minuscules, chiffres et tirets uniquement.",
  // Exploration automatique d'un jeu de données (REV-117)
  "datasetProfile.toggle": "Explorer",
  "datasetProfile.title": "Profil des données",
  "datasetProfile.pending": "Les données ne sont pas encore disponibles pour l'exploration.",
  "datasetProfile.empty": "Aucune donnée à explorer.",
  "datasetProfile.rows": "{n} lignes",
  "datasetProfile.sampled": "Statistiques calculées sur un échantillon.",
  "datasetProfile.truncatedColumns": "Seules les premières colonnes sont profilées.",
  "datasetProfile.asOf": "À jour au {date}",
  "datasetProfile.colName": "Colonne",
  "datasetProfile.colType": "Type",
  "datasetProfile.colFill": "Renseigné",
  "datasetProfile.colDistinct": "Valeurs distinctes",
  "datasetProfile.colSummary": "Résumé",
  "datasetProfile.range": "{min} à {max}",
  "datasetProfile.median": "médiane {n}",
  "datasetProfile.histogram": "Répartition de {name}",
  "datasetProfile.geometry": "Géométrie ({column})",
  "datasetProfile.extent": "Emprise : {bbox}",
  "outbox.title": "Saisies hors-ligne",
  "outbox.stateQueued": "En attente d'envoi",
  "outbox.stateSending": "Envoi en cours",
  "outbox.stateNeedsPhotos": "Photos à envoyer",
  "outbox.stateSent": "Envoyée",
  "outbox.stateConflict": "À corriger",
  "outbox.stateFailedPermanent": "Échec définitif",
  "outbox.reasonNetwork": "réseau indisponible",
  "outbox.reasonServer": "serveur indisponible",
  "outbox.reasonRateLimited": "trop de requêtes, nouvel essai programmé",
  "outbox.reasonPow": "vérification anti-robot à refaire",
  "outbox.reasonBusy": "envoi déjà en cours côté serveur",
  "outbox.reasonForbidden": "droits insuffisants",
  "outbox.reasonGone": "cible disparue ou lien expiré",
  "outbox.reasonInvalid": "saisie refusée par le serveur",
  "outbox.reasonUnique": "valeur déjà utilisée",
  "outbox.reasonQuota": "quota épuisé",
  "outbox.details": "Détails de l'erreur",
  "outbox.edit": "Modifier",
  "outbox.export": "Exporter en JSON",
  "outbox.abandon": "Abandonner",
  "outbox.abandonTitle": "Abandonner cette saisie ?",
  "outbox.abandonMessage":
    "Elle ne sera jamais envoyée et ses fichiers seront supprimés de cet appareil.",
  "outbox.syncNow": "Synchroniser maintenant",
  "outbox.pausedAuth":
    "Votre session a expiré : l'envoi est suspendu, vos saisies sont conservées.",
  "outbox.queuedNotice":
    "Hors-ligne : saisie enregistrée sur cet appareil, elle sera envoyée au retour du réseau.",
  "outbox.limitEntries":
    "Trop de saisies en attente sur cet appareil (100 au plus) : synchronisez-les avant d'en ajouter.",
  "outbox.limitBytes":
    "Espace de stockage des fichiers épuisé sur cet appareil : synchronisez avant d'ajouter des photos.",
  "outbox.limitPhotos": "Trop de fichiers pour une saisie (5 au plus).",
  "outbox.storageError":
    "Impossible d'enregistrer sur cet appareil (stockage plein ou refusé). Votre saisie reste ouverte.",
  "outbox.clearLocal": "Effacer les données locales",
  "outbox.clearLocalTitle": "Effacer les saisies de cet appareil ?",
  "outbox.clearLocalMessage":
    "Les saisies listées ici et leurs fichiers seront supprimés de ce navigateur ; celles qui n'étaient pas encore parties ne seront jamais envoyées.",
  "outbox.clearLocalConfirm": "Effacer",
  "outbox.consentTitle": "Saisies conservées sur cet appareil",
  "outbox.consentMessage":
    "Hors connexion, vos saisies (champs, position, photos et fichiers) sont enregistrées en clair dans ce navigateur jusqu'à leur envoi, puis effacées 7 jours après l'envoi, 30 jours après leur création si elles ne partent pas, et à la déconnexion si rien n'attend d'envoi. Pour les effacer vous-même : « Effacer les données locales » ou « Abandonner » dans la liste des saisies hors-ligne, ou effacez les données de ce site dans le navigateur. Révoquer votre session ne vide pas l'appareil : en cas de perte, signalez-la.",
  "outbox.consentMessagePublic":
    "Hors connexion, vos saisies (champs, position, photos et fichiers) sont enregistrées en clair dans ce navigateur jusqu'à leur envoi, puis effacées 7 jours après l'envoi, ou 30 jours après leur création si elles ne partent pas. Pour les effacer vous-même : « Effacer les données locales » ou « Abandonner » dans la liste des saisies hors-ligne, ou effacez les données de ce site dans le navigateur. Sur un appareil partagé, ne laissez pas de saisie en attente.",
  "outbox.consentAccept": "J'ai compris, continuer",
  "a11yStatement.title": "Déclaration d'accessibilité",
  "a11yStatement.description":
    "Déclaration d'accessibilité RGAA de l'interface GeoStudio : état de conformité, contenus non accessibles, contact et voies de recours.",
  "a11yStatement.scope":
    "Le projet GeoStudio s'engage à rendre son logiciel accessible conformément à l'article 47 de la loi n° 2005-102 du 11 février 2005. Cette déclaration porte sur l'interface de GeoStudio, évaluée selon le référentiel {referential}.",
  "a11yStatement.statusHeading": "État de conformité",
  "a11yStatement.statusText": "GeoStudio est {status} avec le RGAA.",
  "a11yStatement.resultsHeading": "Résultats des tests",
  "a11yStatement.noAudit":
    "Aucun audit manuel complet n'a encore été réalisé : la conformité ne peut pas être déclarée et aucun taux n'est publié. Des contrôles automatisés (axe-core) sont joués sur les pages listées ci-dessous ; ils ne couvrent qu'une partie des critères du RGAA.",
  "a11yStatement.rate":
    "L'audit réalisé le {date} par {auditor} révèle que {rate} % des critères du RGAA sont respectés.",
  "a11yStatement.inaccessibleHeading": "Contenus non accessibles",
  "a11yStatement.nonConformitiesHeading": "Non-conformités",
  "a11yStatement.derogationsHeading": "Dérogations pour charge disproportionnée",
  "a11yStatement.pendingAudit": "Liste établie à l'issue de l'audit manuel.",
  "a11yStatement.none": "Aucune.",
  "a11yStatement.establishedHeading": "Établissement de cette déclaration",
  "a11yStatement.environmentIntro": "Environnements de test réellement utilisés :",
  "a11yStatement.envAutomated":
    "Chromium piloté par Playwright (automatisé), y compris l'arbre d'accessibilité (e2e/a11y-screen-reader.spec.ts)",
  "a11yStatement.envNoManual":
    "Aucun test manuel avec un lecteur d'écran réel (NVDA, VoiceOver, TalkBack) n'a été réalisé",
  "a11yStatement.toolsIntro": "Outils utilisés pour l'évaluation :",
  "a11yStatement.sampleIntro": "Pages auditées par les contrôles automatisés :",
  "a11yStatement.contactHeading": "Retour d'information et contact",
  "a11yStatement.contactText":
    "Si vous n'arrivez pas à accéder à un contenu ou à un service, signalez-le pour être orienté vers une alternative accessible :",
  "a11yStatement.contactLink": "ouvrir un signalement d'accessibilité",
  "a11yStatement.contactPlaceholder":
    "le moyen de contact est à renseigner par l'exploitant de cette instance (champ contactUrl de la déclaration).",
  "a11yStatement.operatorNote":
    "L'organisation qui exploite cette instance de GeoStudio établit sa propre déclaration pour ses contenus et peut être contactée directement.",
  "a11yStatement.recourseHeading": "Voies de recours",
  "a11yStatement.recourseText":
    "Si vous constatez un défaut d'accessibilité vous empêchant d'accéder à un contenu ou une fonctionnalité, que vous nous l'avez signalé et que vous n'avez pas obtenu de réponse satisfaisante, vous pouvez :",
  "a11yStatement.recourseForm": "écrire au Défenseur des droits (formulaire en ligne)",
  "a11yStatement.recourseDelegate":
    "contacter le délégué du Défenseur des droits dans votre région ;",
  "a11yStatement.recourseMail":
    "envoyer un courrier (gratuit, sans timbre) : Défenseur des droits, Libre réponse 71120, 75342 Paris CEDEX 07.",
  "derive.failed": "Impossible de créer le tableau de bord.",
  "derive.button": "Créer un tableau de bord à partir de cette carte",
  "referentiels.title": "Référentiels français",
  "referentiels.communesHelp":
    "Communes ADMIN EXPRESS (IGN, licence Etalab 2.0) d'un département, importées comme une collection.",
  "referentiels.departementLabel": "Code du département",
  "referentiels.loadCommunes": "Charger les communes",
  "referentiels.loaded": "Communes chargées : la collection et sa carte sont dans le catalogue.",
  "referentiels.failed": "Chargement impossible (code invalide ou Géoplateforme injoignable).",
  "notebook.heading": "Carnet de données",
  "notebook.intro":
    "Une suite de cellules SQL exécutées dans le bac à sable de SQL Lab, chacune affichée en tableau ou en graphique. Le carnet est conservé dans ce navigateur.",
  "notebook.cellLabel": "Cellule {n}",
  "notebook.runCell": "Exécuter la cellule {n}",
  "notebook.removeCell": "Supprimer la cellule {n}",
  "notebook.addCell": "Ajouter une cellule",
  "notebook.vizLabel": "Visualisation de la cellule {n}",
  "notebook.vizTable": "Tableau",
  "notebook.vizBar": "Barres",
  "notebook.vizLine": "Courbe",
  "notebook.xLabel": "Axe X de la cellule {n}",
  "notebook.yLabel": "Valeur de la cellule {n}",
  "notebook.auto": "Automatique",
  "notebook.noNumericColumn": "Aucune colonne numérique à tracer.",
  // E07 : export GeoPackage d'une carte
  "mapGpkg.export": "Exporter en GeoPackage",
  "mapGpkg.savedOnly": "L'export porte sur la version enregistrée de la carte.",
  "mapGpkg.failed": "Échec de l'export GeoPackage.",
  // DATA-13 : métrique dérivée (ratio) d'un dataset
  "datasetRatio.agg": "Ratio (métrique ÷ métrique)",
  "datasetRatio.numeratorAria": "Numérateur de la métrique {key}",
  "datasetRatio.denominatorAria": "Dénominateur de la métrique {key}",
  "datasetRatio.termPlaceholder": "— métrique —",
} as const;

registerMessages(misc);
