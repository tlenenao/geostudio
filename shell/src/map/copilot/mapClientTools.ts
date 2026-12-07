// SPDX-License-Identifier: Apache-2.0
// i18n-ok-file: descriptions de schémas d'outils envoyées au LLM (invite), pas de l'interface.
// GEO-17 : outils client du copilote de l'éditeur de carte (exécutés dans le navigateur,
// sur le brouillon ; rien n'est enregistré sans clic « Enregistrer »).
import type { CopilotToolSchema } from "../../api/types";

export const MAP_CLIENT_TOOLS: CopilotToolSchema[] = [
  {
    name: "addCollectionLayer",
    description: "Ajoute à la carte une couche affichant une collection du cœur.",
    inputSchema: {
      type: "object",
      properties: { collectionId: { type: "string" } },
      required: ["collectionId"],
    },
  },
  {
    name: "setMapView",
    description: "Centre la carte (longitude, latitude) et règle le zoom (0 à 22).",
    inputSchema: {
      type: "object",
      properties: {
        center: { type: "array", items: { type: "number" }, minItems: 2, maxItems: 2 },
        zoom: { type: "number" },
      },
      required: ["center", "zoom"],
    },
  },
  {
    name: "setLayerCategoricalStyle",
    description: "Colore une couche existante selon les valeurs d'un champ.",
    inputSchema: {
      type: "object",
      properties: { layerId: { type: "string" }, field: { type: "string" } },
      required: ["layerId", "field"],
    },
  },
];
