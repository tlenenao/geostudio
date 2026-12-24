// SPDX-License-Identifier: Apache-2.0
// Domaine « widgetForm » du catalogue, scindé de « widgets » (REV-582) : chargé avec les modules qui en
// consomment les clés (chaque consommateur importe ce fichier, garde : domains.test.ts).
import { registerMessages } from "../index";

export const widgetForm = {
  // Widget Formulaire (form.tsx)
  "widgetForm.paletteLabel": "Formulaire",
  "widgetForm.useMyPosition": "Utiliser ma position",
  "widgetForm.positionError":
    "Position indisponible : autorisez la localisation ou saisissez les coordonnées.",
  "widgetForm.photoReady": "Photo prête : {filename}",
  "widgetForm.myEntries": "Mes saisies",
  "widgetForm.myEntriesEmpty": "Aucune saisie pour le moment.",
  "widgetForm.myEntriesError": "Échec du chargement de vos saisies.",
  "widgetForm.dataSourceConfig": "Source de données",
  "widgetForm.submitLabelConfig": "Libellé du bouton",
  "widgetForm.hiddenToggle": "Masqué",
  "widgetForm.requiredToggle": "Requis",
  "widgetForm.minPlaceholder": "min",
  "widgetForm.maxPlaceholder": "max",
  "widgetForm.patternPlaceholder": "motif (regex, optionnel)",
  "widgetForm.fieldLabelAria": "Label du champ {name}",
  "widgetForm.hideFieldAria": "Masquer {name}",
  "widgetForm.requireFieldAria": "Requis {name}",
  "widgetForm.moveFieldUpAria": "Monter {name}",
  "widgetForm.moveFieldDownAria": "Descendre {name}",
  "widgetForm.minFieldAria": "Min {name}",
  "widgetForm.maxFieldAria": "Max {name}",
  "widgetForm.patternFieldAria": "Motif {name}",
  "widgetForm.loadingSchema": "Chargement du schéma…",
  "widgetForm.schemaNotFound": "Schéma introuvable pour « {collectionId} ».",
  "widgetForm.loadSchemaButton": "Charger les champs du schéma",
  "widgetForm.attachmentsSaveFirst": "Enregistrer l'entité avant d'ajouter des pièces jointes.",
  "widgetForm.delete": "Supprimer",
  "widgetForm.deleteAttachmentAria": "Supprimer {filename}",
  "widgetForm.addFilesAria": "Ajouter des fichiers",
  "widgetForm.requiredError": "Champ requis",
  "widgetForm.errorSummaryOne": "1 champ à corriger",
  "widgetForm.errorSummaryMany": "{count} champs à corriger",
  "widgetForm.invalidNumber": "Nombre invalide",
  "widgetForm.minError": "Doit être ≥ {min}",
  "widgetForm.maxError": "Doit être ≤ {max}",
  "widgetForm.maxLengthError": "{maxLength} caractères maximum",
  "widgetForm.invalidFormat": "Format invalide",
  "widgetForm.invalidValue": "Valeur invalide",
  "widgetForm.confirmDeleteTitle": "Supprimer l'enregistrement",
  "widgetForm.confirmDelete": "Supprimer cet enregistrement ?",
  "widgetForm.confirmDeleteAttachmentTitle": "Supprimer la pièce jointe",
  "widgetForm.confirmDeleteAttachment": "Supprimer la pièce jointe « {filename} » ?",
  "widgetForm.attachmentUploading": "Envoi de {filename}…",
  "widgetForm.attachmentError": "Échec de l'envoi de {filename}",
  "widgetForm.longitude": "Longitude",
  "widgetForm.latitude": "Latitude",
  "widgetForm.editingRecord": "Modification de l'enregistrement #{id}",
  "widgetForm.conflict":
    "Cet enregistrement a été modifié par quelqu'un d'autre. Les valeurs à jour ont été rechargées : vérifiez-les puis enregistrez de nouveau.",
  "widgetForm.cancel": "Annuler",
  "widgetForm.reset": "Réinitialiser",
  "widgetForm.saveFailed": "Échec de l'enregistrement.",
  "widgetForm.attachmentRetry":
    "Saisie enregistrée, mais l'envoi de la photo a échoué. Cliquez sur Envoyer pour réessayer.",
  // Idem : valeur initiale du libellé de bouton (defaultProps/
  // configSchema.default/repli d'affichage), détectée par le vérificateur.
  "widgetForm.submitDefault": "Enregistrer",
  "widgetForm.geometryPoints": "{count} point(s) saisi(s)",
  "widgetForm.geometryAddMyPosition": "Ajouter ma position",
  "widgetForm.geometryAddPoint": "Ajouter ce point",
  "widgetForm.geometryUndo": "Retirer le dernier point",
  "widgetForm.geometryClear": "Effacer la géométrie",
  "widgetForm.geometryTraceStart": "Démarrer la trace GPS",
  "widgetForm.geometryTraceStop": "Arrêter la trace GPS",
  "widgetForm.geometryTracing": "Trace en cours : un point tous les {step} m",
  "widgetForm.geometryIncompleteLine": "Une ligne demande au moins 2 points.",
  "widgetForm.geometryIncompletePolygon": "Un polygone demande au moins 3 points.",
  "widgetForm.geometryRequired": "La géométrie est obligatoire.",
  "widgetForm.geometryMultiPart":
    "Géométrie à plusieurs parties : conservée telle quelle (non modifiable ici).",
  "widgetForm.accuracyWarning":
    "Précision faible : environ {meters} m. Attendez un meilleur signal.",
  "widgetForm.accuracyOk": "Précision : environ {meters} m",
  "widgetForm.geometryGroup": "Géométrie",
} as const;

registerMessages(widgetForm);
