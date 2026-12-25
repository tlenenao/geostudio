// SPDX-License-Identifier: Apache-2.0
//
// Le noyau du catalogue de messages français (clés du chemin de démarrage ;
// les clés des domaines chargés à la demande sont sous ./domains/). Seule langue livrée (arbitrage A12) : la
// couche existe pour que SP-30 extraie les libellés au moment où il réécrit
// les écrans, pas pour livrer une seconde langue aujourd'hui.
//
// Convention de clé : <domaine>.<intention>, en camelCase. Les paramètres
// s'écrivent {nom}.

export const fr = {
  // Traitement « verrouillé et expliqué » — la raison ET le recours
  "locked.needWrite": "Modification réservée aux éditeurs de cet élément.",
  "locked.needPublish": "Publication réservée aux porteurs du droit de publier.",
  "locked.needShare": "Partage réservé au propriétaire et aux éditeurs.",
  "locked.capabilityOff": "Désactivé sur cette instance — voir un administrateur.",

  // Chrome de page (AppLayout)
  "layout.skipToContent": "Aller au contenu principal",
  "layout.readOnlyBanner": "Mode démo — lecture seule, les modifications ne sont pas enregistrées.",

  "docTitle.format": "{view} — GeoStudio",
  "docTitle.appName": "GeoStudio",
  "docTitle.catalog": "Catalogue",
  "docTitle.item": "Fiche de l'élément",
  "docTitle.bookmarks": "Signets",
  "docTitle.map": "Éditeur de carte",
  "docTitle.appEdit": "Éditeur d'application",
  "docTitle.datasetEdit": "Éditeur de jeu de données",
  "docTitle.pipelineNew": "Nouveau pipeline",
  "docTitle.pipelineEdit": "Éditeur de pipeline",
  "docTitle.visualQueryNew": "Nouvelle requête visuelle",
  "docTitle.visualQueryEdit": "Requête visuelle",
  "docTitle.reports": "Rapports",
  "docTitle.reportNew": "Nouveau rapport",
  "docTitle.reportEdit": "Édition du rapport",
  "docTitle.sqlLab": "SQL Lab",
  "docTitle.notebook": "Carnet de données",
  "docTitle.adminExtensions": "Extensions",
  "docTitle.adminCollections": "Collections",
  "docTitle.adminHarvest": "Moissonnage",
  "docTitle.adminWebhooks": "Webhooks sortants",
  "docTitle.adminRoles": "Rôles",
  "docTitle.adminUsers": "Utilisateurs",
  "docTitle.adminCompliance": "Conformité",
  "docTitle.adminInfrastructure": "Infrastructure",
  "docTitle.adminCopilot": "IA et consommation",
  "docTitle.adminBrand": "Marque de l'organisation",
  "docTitle.kitGallery": "Galerie du kit",
  "docTitle.activity": "Activité",
  "docTitle.data": "Données",
  "docTitle.create": "Créer",
  "docTitle.settings": "Paramètres",
  "docTitle.app": "Application",
  "docTitle.embed": "Contenu intégré",
  "docTitle.collect": "Collecte",
  "docTitle.site": "Portail",
  "docTitle.publicItem": "Élément public",
  "docTitle.publicDataset": "Jeu de données public",

  // Domaines
  "domain.catalog": "Catalogue",
  "domain.home": "Accueil",
  "domain.create": "Créer",
  "domain.admin": "Administration",
  "domain.data": "Données",
  "domain.tasks": "Tâches",
  "domain.settings": "Paramètres",
  "domainBar.label": "Domaines",
  "bottomNav.label": "Navigation",
  "bottomNav.more": "Plus",

  // Palette de commandes ⌘K (D07, SP-C4/Task 21)
  "commandPalette.title": "Palette de commandes",
  "commandPalette.empty": "Aucun résultat",
  "commandPalette.searchAria": "Rechercher une action",
  "commandPalette.newItemAction": "Nouvel élément",
  "commandPalette.triggerLabel": "Rechercher",
  "commandPalette.filterLabel": "Filtrer les résultats",
  "commandPalette.kindAll": "Tout",
  "commandPalette.kindItems": "Éléments",
  "commandPalette.kindCollections": "Collections",
  "commandPalette.kindUsers": "Utilisateurs",
  "commandPalette.kindDocs": "Documentation",
  "commandPalette.groupActions": "Actions",
  "guides.20260713EcrireUnWidgetWebComponent": "Écrire un widget Web Component pour GeoStudio",
  "guides.administrationEtRoles": "Administration, rôles et partage",
  "guides.applicationsNoCode": "Construire une app, un dashboard ou un site sans code",
  "guides.copiloteReponsesInteractives": "Réponses interactives du copilote",
  "guides.demarrage": "Démarrer avec GeoStudio",
  "guides.deploiement": "Déployer GeoStudio",
  "guides.ecrireUnTraducteurGenui": "Écrire un traducteur GenUI",
  "guides.importerEtCartographier": "Importer des données et en faire une carte",
  "guides.mcpOutils": "Catalogue des outils MCP",
  "guides.mcp": "Piloter GeoStudio avec un agent IA (MCP)",
  "guides.monteeDeVersion": "Monter de version",
  "guides.notesDeVersion10": "Notes de version GeoStudio 1.0",
  "guides.pipelines": "Automatiser avec les pipelines",
  "guides.webhooksSignature": "Vérifier la signature des webhooks sortants",
  "guides.limitesEtValidation": "Limites et validation des entrées",
  "guides.televersements": "Téléversements : types, tailles, fichiers refusés",
  "topbar.actions": "Actions",
  "topbar.help": "Aide",

  // Motif partagé : bouton générique d'effacement d'un filtre/champ.
  "common.clear": "Effacer",

  // Motif partagé : bouton de nouvelle tentative après une erreur de chargement.
  "common.retry": "Réessayer",
  // RequireAuth : états d'attente et d'échec de la connexion.
  "auth.connecting": "Connexion…",
  "auth.connectionFailed": "Échec de la connexion : {error}",
  // Motif partagé : lecture en échec (hors 404/403) et accès refusé.
  "common.loadError": "Erreur de chargement.",
  "common.accessDenied": "Accès refusé.",
  // Motif partagé : écran de repli d'une erreur de rendu non rattrapée (AppErrorBoundary).
  "common.errorTitle": "Une erreur est survenue.",
  "common.errorHint":
    "Rechargez la page ; si le problème persiste, contactez votre administrateur.",
  "common.reload": "Recharger",

  // Toast
  "toast.close": "Fermer la notification",
  "toast.providerMissing": "useToast doit être utilisé sous ToastProvider",
  "toast.mapSaved": "Carte enregistrée",
  "toast.datasetSaved": "Données enregistrées",
  "toast.appSaved": "Application enregistrée",
  "toast.pipelineCreated": "Pipeline créé",
  "toast.pipelineSaved": "Pipeline enregistré",
  "toast.webhookTokenCreated": "Jeton de webhook créé",
  "toast.webhookTokenRevoked": "Jeton de webhook révoqué",
  "toast.reportScheduleCreated": "Rapport planifié créé",
  "toast.reportScheduleSaved": "Rapport planifié enregistré",

  // AccountMenu
  "account.installApp": "Installer l'application",
  "account.menu": "Compte",
  "account.roleAdmin": "Administrateur",
  "account.roleAnalyst": "Analyste",
  "account.roleCreator": "Créateur",
  "account.roleReader": "Lecteur",
  "account.signOut": "Déconnexion",
  "account.signOutUnsentTitle": "Se déconnecter avec des saisies non envoyées ?",
  "account.signOutUnsentMessage":
    "Vos saisies hors ligne non envoyées restent sur cet appareil, en clair, jusqu'à votre prochaine connexion ici ou leur expiration à 30 jours. Sur un appareil partagé, synchronisez-les ou effacez-les avant de partir.",
  "account.signOutUnsentConfirm": "Se déconnecter",

  // Notifications (SP-39, chantier 4.19)
  "notifications.bell": "Notifications",
  "notifications.bellUnread": "Notifications, non lues : {count}",
  "notifications.empty": "Aucune notification.",
  "notifications.markAllRead": "Tout marquer comme lu",
  "notifications.preferenceAll": "Tous",
  "notifications.preferenceFailuresOnly": "Échecs seulement",
  "notifications.preferenceNone": "Aucune",
  "notifications.statusSuccess": "Succès",
  "notifications.statusFailure": "Échec",
  "notifications.kindIngestion": "Import",
  "notifications.kindPipeline": "Pipeline",
  "notifications.kindExport": "Export",
  "notifications.kindAppexport": "Export d'app",
  "notifications.kindReport": "Rapport",
  "notifications.kindAlert": "Alerte",
  "notifications.kindHarvest": "Moissonnage",
  "notifications.kindTileset3d": "Tileset 3D",
  "notifications.kindTerrain3d": "Terrain 3D",
  "notifications.kindRaster": "Raster",
  "notifications.kindDataExport": "Export de données",
  "notifications.kindSubmission": "Soumission à modérer",
  "notifications.kindWebhookDisabled": "Webhook désactivé",
  "notifications.panel": "Centre de notifications",
  "notifications.preference": "Préférence de notification",
  "notifications.unread": "Non lue",
  "notifications.loadMore": "Charger plus",
  "notifications.deletedItem": "Élément supprimé",
  "notifications.loadError": "Échec du chargement des notifications.",
  "notifications.actionError": "Échec de l'action. Réessayez.",

  // SettingsPage (pages/SettingsPage.tsx) — espace personnel : profil en
  // lecture seule (identité gérée par Keycloak), préférence de notifications
  // (déjà servie par le cœur, GET/PATCH /notifications/preference), lien
  // vers la console de compte Keycloak (masqué en mode mock).
  "settings.heading": "Paramètres",
  "settings.detail": "Aide",
  "settings.helpText":
    "Ces réglages sont personnels : ils ne sont visibles que par vous, pas partagés avec les autres utilisateurs.",
  "settings.profileTitle": "Profil",
  "settings.profileId": "Identifiant",
  "settings.profileUsername": "Nom d'utilisateur",
  "settings.profileEmail": "Email",
  "settings.profileName": "Nom complet",
  "settings.profileRole": "Rôle",
  "settings.profileTenant": "Tenant",
  "settings.notificationsTitle": "Notifications",
  "settings.notificationsAll": "Toutes",
  "settings.notificationsFailuresOnly": "Échecs seulement",
  "settings.notificationsNone": "Aucune",
  "settings.notificationsSaveError": "Échec de l'enregistrement de la préférence.",
  "settings.appearanceTitle": "Apparence",
  "settings.appearanceAuto": "Automatique (suit le système)",
  "settings.appearanceLight": "Clair",
  "settings.appearanceDark": "Sombre",
  "settings.colorSchemeTitle": "Ambiance",
  "settings.lookTitle": "Look",
  "settings.lookBento": "Bento (par défaut)",
  "settings.lookNordique": "Nordique",
  "settings.lookTerroir": "Terroir",
  "settings.lookGeostudio": "GeoStudio classique",
  "settings.lookTenant": "Marque de l'organisation",
  "settings.densityTitle": "Densité",
  "settings.densityStandard": "Standard",
  "settings.densityCompact": "Compacte",
  "settings.densitySpacious": "Aérée",
  "settings.motionTitle": "Animations",
  "settings.motionAuto": "Automatiques (suivent le système)",
  "settings.motionReduced": "Réduites",
  "settings.motionFull": "Complètes",
  "settings.languageTitle": "Langue",
  "settings.languageFr": "Français",
  "settings.languageEn": "English",
  "settings.apiKeysTitle": "Clés d'API",
  "settings.apiKeysHelp":
    "Une clé d'API permet à un script ou à une intégration d'agir avec vos droits, ni plus ni moins. Elle expire au plus tard dans un an et se révoque à tout moment.",
  "settings.apiKeyName": "Nom de la clé",
  "settings.apiKeyExpiry": "Durée de validité (jours, 365 max)",
  "settings.apiKeyReadOnly": "Lecture seule",
  "settings.apiKeyCreate": "Créer la clé",
  "settings.apiKeyCreateError": "Échec de la création de la clé.",
  "settings.apiKeyRevokeError": "Échec de la révocation de la clé.",
  "settings.apiKeyCreatedNotice":
    "Copiez cette clé maintenant : elle ne sera plus jamais affichée.",
  "settings.apiKeyCopy": "Copier",
  "settings.apiKeyDismiss": "J'ai copié la clé",
  "settings.apiKeyEmpty": "Aucune clé d'API.",
  "settings.apiKeyExpires": "Expire le {date}",
  "settings.apiKeyLastUsed": "Dernier usage : {date}",
  "settings.apiKeyNeverUsed": "Jamais utilisée",
  "settings.apiKeyRevoked": "Révoquée",
  "settings.apiKeyRevoke": "Révoquer",
  "settings.apiKeyRevokeTitle": "Révoquer la clé ?",
  "settings.apiKeyRevokeMessage":
    "La clé {prefix} cessera immédiatement de fonctionner. Cette action est irréversible.",
  "settings.accountTitle": "Compte",
  "settings.accountKeycloakLink":
    "Gérer mon compte (mot de passe, authentification à deux facteurs) →",

  // Motif partagé : indicateur de chargement générique (role="status").
  "common.loading": "Chargement…",
  "common.extensionUnavailable": "Extension indisponible",

  // Motifs partagés supplémentaires (SP-57a, lot builder/widgets) : états
  // génériques de données répétés à l'identique par presque tous les widgets.
  "common.dataError": "Erreur de données",
  "common.analysisNeedsLogin": "Connectez-vous pour voir cette analyse.",
  "common.dataErrorNoAccess":
    "Ces données ne vous sont pas partagées : demandez au propriétaire de l'élément de vous y donner accès.",
  "common.noData": "Aucune donnée",
  "common.sourceMissing": "Source de données introuvable",

  // Motif partagé : bouton d'enregistrement générique.
  "common.save": "Enregistrer",
  "common.saveConflict":
    "Cet objet a été modifié ailleurs depuis votre ouverture : votre enregistrement a été refusé pour ne pas écraser ces changements.",
  "common.saveConflictReload": "Recharger la dernière version",

  // ComplianceAdminPage
  "compliance.title": "Conformité",
  "compliance.heading": "Conformité (RGPD)",
  "compliance.detail": "Détail",
  "compliance.helpText":
    "Deux actions distinctes : anonymiser un compte (effet limité, réversible dans ses conséquences pratiques) et purger tout le tenant (irréversible). Ne jamais confondre l'une avec l'autre.",
  "compliance.eraseSectionTitle": "Anonymiser un compte",
  "compliance.eraseDescription":
    "Écrase le nom d'utilisateur, l'email et l'identité de connexion d'un compte. Les objets qu'il possède (cartes, collections, pièces jointes) restent intacts, attribués au compte anonymisé. Effet limité — le tenant continue de fonctionner normalement.",
  "compliance.userIdLabel": "Identifiant de l'utilisateur (ou « me » pour votre propre compte)",
  "compliance.eraseButton": "Anonymiser ce compte",
  "compliance.eraseConfirmTitle": "Anonymiser ce compte ?",
  "compliance.eraseConfirmMessage":
    "Le compte « {userId} » sera anonymisé : nom, e-mail et identité de connexion écrasés. Cette action est définitive.",
  "compliance.eraseSuccess": "Compte anonymisé.",
  "compliance.eraseError": "Échec de l'anonymisation.",
  "compliance.eraseNotFound": "Utilisateur introuvable dans ce tenant.",
  "compliance.eraseAlreadyErased": "Ce compte est déjà anonymisé.",
  "compliance.eraseConfirmMismatch":
    "Le nom d'utilisateur saisi ne correspond pas au compte à anonymiser.",
  "compliance.confirmUsernameLabel": "Nom d'utilisateur du compte (confirmation)",
  "compliance.eraseLastHolder":
    "Impossible : ce compte est le dernier titulaire d'un privilège de gestion des utilisateurs ou des rôles.",
  "compliance.eraseForbidden": "Droits insuffisants pour anonymiser ce compte.",
  "compliance.purgeRequestError": "Échec du déclenchement de la purge.",
  "compliance.purgeSectionTitle": "Purger toutes les données du tenant",
  "compliance.purgeWarningBefore": "Supprime",
  "compliance.purgeWarningEmphasis": "irréversiblement",
  "compliance.purgeWarningAfter":
    "toutes les données de ce tenant : items, collections (y compris leurs tables), utilisateurs, rôles, pièces jointes, journal d'audit — puis le tenant lui-même. Aucune restauration possible après confirmation.",
  "compliance.confirmSlugBefore": "Retapez le slug du tenant (",
  "compliance.confirmSlugAfter": ") pour confirmer",
  "compliance.purgeButton": "Purger définitivement ce tenant",
  "compliance.purgeInProgress": "Purge en cours…",
  "compliance.purgeCompleted": "Purge terminée à {completedAt}.",
  "compliance.purgeFailed":
    "La purge a échoué : {error}. Les données du tenant sont intactes ; vous pouvez relancer.",
  // SP-B5 : {seconds} interpolé depuis ApiError.retryAfter (429, Retry-After).
  "errors.retryAfter": "Réessayez dans {seconds} s.",

  // routes.tsx — messages d'accès refusé (RequirePrivilege) et d'échec
  // d'ouverture d'item (distinct de locked.* : garde de route entière, pas
  // une action sur un item déjà ouvert)
  "routes.dataOnly": "Réservé aux comptes qui consultent les données.",
  "routes.createOnly": "Réservé aux comptes qui créent des cartes ou des apps.",
  "routes.analystOnly": "Accès réservé aux analystes.",
  "routes.automationOnly": "Accès réservé à l'automatisation (privilège automation.manage requis).",
  "routes.visualQueryOnly":
    "La requête visuelle produit un jeu de données : elle exige les privilèges automation.manage et data.manage.",
  "routes.adminOnly": "Accès réservé aux administrateurs.",
  "routes.rolesOnly": "Accès réservé à la gestion des rôles.",
  "routes.usersOnly": "Accès réservé à la gestion des utilisateurs.",
  "routes.complianceOnly": "Accès réservé à la conformité (RGPD).",
  "routes.tasksOnly": "Accès réservé — privilège tasks.view requis.",
  "routes.openItemError": "Échec de l'ouverture de l'élément.",
  "routes.openBookmarkError": "Échec de l'ouverture du signet.",
  "routes.openReportError": "Échec de l'ouverture du rapport.",
  "aggregate.count": "Nombre",
  "aggregate.countDistinct": "Nombre de valeurs distinctes",
  "aggregate.sum": "Somme",
  "aggregate.avg": "Moyenne",
  "aggregate.median": "Médiane",
  "aggregate.percentile": "Centile",
  "aggregate.stddev": "Écart-type",
  "aggregate.min": "Min",
  "aggregate.max": "Max",
  "errors.coreUnreachable": "Le cœur GeoStudio est injoignable",
  "errors.invalidSql": "Requête SQL invalide.",
  "errors.groupMemberForbidden":
    "Ce groupe n'existe pas, ou vous n'en êtes pas le créateur — seul le créateur d'un groupe peut y ajouter un membre.",
  "template.two": "Deux colonnes",
  "template.basicDashboard": "Tableau de bord basique",
  "template.incidentApp": "Application de saisie",
  "template.story": "Story cartographique",
  "template.portal": "Portail de données",
  "template.territorialDashboard": "Tableau de bord territorial",
  "template.worksite": "Suivi de chantier",
  "template.survey": "Enquête citoyenne",
  "template.openDataObservatory": "Observatoire de données ouvertes",
  "template.mapCompare": "Comparateur de cartes",
  "template.basemapGallery": "Galerie de fonds de carte",
  "template.entitySheet": "Fiches d'entités",
  "template.atlas": "Atlas (une page par entité)",
  "template.mapAnalysis": "Analyse sur carte",

  // ConnectivityBanner (SP-B7) — bannière globale sur injoignabilité du cœur
  "connectivity.unreachable": "Connexion au serveur perdue — nouvelle tentative en cours…",
  "common.workerStalled":
    "Le traitement en arrière-plan est peut-être ralenti ou indisponible : votre tâche reste en attente et reprendra dès son retour.",
  "session.expired":
    "Votre session a expiré ou n'est plus valide. Reconnectez-vous pour continuer.",
  "session.signIn": "Se reconnecter",
  "connectivity.offline": "Vous êtes hors ligne — les données ne sont pas rechargées.",

  // jobStatusLabel (SP-B10a) — vocabulaire d'état de job partagé entre
  // PipelineRunPanel et ReportRunPanel (deux énumérations réelles distinctes,
  // cf. commentaire de shell/src/lib/jobStatusLabel.ts) : "queued"/"pending",
  // "succeeded"/"done" et "failed"/"error" sont des synonymes qui reçoivent le
  // même libellé. "cancelled" n'est émis par aucune API à ce jour.
  "jobStatus.pending": "En attente",
  "jobStatus.queued": "En attente",
  "jobStatus.running": "En cours",
  "jobStatus.succeeded": "Terminé",
  "jobStatus.succeededWithRejects": "Terminé avec rejets",
  "jobStatus.done": "Terminé",
  "jobStatus.failed": "Échoué",
  "jobStatus.error": "Échoué",
  "jobStatus.cancelled": "Annulé",
  "jobStatus.cancelRequested": "Annulation demandée",
  "jobStatus.retrying": "Nouvelle tentative planifiée",
  "jobStatus.unknown": "Inconnu",
  "docTitle.publicCatalog": "Catalogue public",
  "docTitle.accessibility": "Accessibilité",
  "statusBar.accessibility": "Accessibilité : {status}",
  "a11yStatus.nonConforme": "non conforme",
  "a11yStatus.partiellementConforme": "partiellement conforme",
  "a11yStatus.totalementConforme": "totalement conforme",
  "outboxPill.resume": "Reprendre",
  "outboxPill.offlineBanner": "Mode hors-ligne : vos saisies seront envoyées au retour du réseau.",
  "sw.updateReady":
    "Une nouvelle version de GeoStudio est disponible. Terminez votre saisie en cours avant de l'appliquer.",
  "sw.updateAction": "Mettre à jour",
  "outboxPill.one": "{count} saisie à envoyer",
  "outboxPill.many": "{count} saisies à envoyer",
  "outboxPill.conflictOne": "{count} saisie à corriger",
  "outboxPill.conflictMany": "{count} saisies à corriger",
  // Onglets du catalogue (chargés avec la page d'accueil : hors du domaine misc).
  "catalogTabs.label": "Sections du catalogue",
  "catalogTabs.all": "Tout",
  "catalogTabs.views": "Vues",
  "catalogTabs.reports": "Rapports",
} as const;
