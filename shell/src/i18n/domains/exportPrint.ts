// SPDX-License-Identifier: Apache-2.0
// Domaine « exportPrint » du catalogue, scindé de « widgets » (REV-582) : chargé avec les modules qui en
// consomment les clés (chaque consommateur importe ce fichier, garde : domains.test.ts).
import { registerMessages } from "../index";

export const exportPrint = {
  "exportJob.timeout": "L'export est toujours en cours : vous serez notifié dès qu'il sera prêt.",
  "exportJob.failed": "Échec de l'export de données (statut : {status}).",
  "exportJob.cancelled": "L'export a été annulé.",
  "atlas.exportPdf": "Exporter l'atlas (PDF)",
  "atlas.truncated": "Atlas tronqué : {shown} pages sur {total} entités (plafond maxPages).",
  "atlas.sourceError": "Source de données de l'atlas introuvable ou illisible.",

  // AppExportPanel (builder/appexport)
  "appExport.stillRunning": "Export toujours en cours, réessayer plus tard.",
  "appExport.exportFailed": "Échec de l'export.",
  "appExport.exportButton": "Exporter",
  "appExport.running": "Export en cours…",
  "appExport.statusLine": "État de l'export : {status}",
  "exportPanel.statusLine": "État de l'export : {status}",
  "appExport.chooseModeHeading": "Choisir le mode d'export",
  "appExport.close": "Fermer",
  "appExport.modeStatic": "Statique",
  "appExport.modeConnected": "Connecté",
  "appExport.modeStandalone": "Autoporté",
  "appExport.writeWidgetWarning":
    "Cette app contient un widget Formulaire — toute écriture sera désactivée dans l'export faute de session authentifiée.",
  "appExport.exportAnyway": "Exporter quand même",
  "appExport.doNotExport": "Ne pas exporter",
  "appExport.downloadBundle": "Télécharger le bundle",

  // ExportPanel (builder/print)
  "exportPanel.stillRunning": "Export toujours en cours, réessayer plus tard.",
  "exportPanel.exportFailed": "Échec de l'export.",
  "exportPanel.contextTooLarge":
    "Les filtres actifs sont trop volumineux pour être transmis à l'export : réduisez-les puis réessayez.",
  "exportPanel.exportButton": "Exporter",
  "exportPanel.chooseFormatHeading": "Choisir le format d'export",
  "exportPanel.cancel": "Annuler",
  "exportPanel.downloadExport": "Télécharger l'export",

  // PrintLayoutPanel (builder/print)
  "printLayout.heading": "Mise en page d'impression",
  "printLayout.formatLabel": "Format",
  "printLayout.formatAria": "Format",
  "printLayout.orientationLabel": "Orientation",
  "printLayout.orientationAria": "Orientation",
  "printLayout.orientationPortrait": "Portrait",
  "printLayout.orientationLandscape": "Paysage",
  "printLayout.dpiLabel": "Résolution d'export",
  "printLayout.titleLabel": "Titre",
  "printLayout.legendLabel": "Légende",
  "printLayout.cartoucheLabel": "Cartouche",
  "printLayout.scaleBarLabel": "Échelle graphique",
  "printLayout.northArrowLabel": "Flèche du nord",
  "printLayout.freeTextLabel": "Texte libre",
  "printLayout.logoLabel": "Logo (PNG, JPEG, SVG ou WebP, 200 Ko max)",
  "printLayout.logoRemove": "Retirer le logo",
  "printLayout.logoTooLarge": "Logo trop volumineux (200 Ko maximum).",
  "printOverlay.logoAlt": "Logo",
  "printOverlay.northArrowAria": "Nord",
  "exportPanel.cancelExport": "Annuler l'export",
  "exportPanel.cancelRequested": "Annulation demandée…",
} as const;

registerMessages(exportPrint);
