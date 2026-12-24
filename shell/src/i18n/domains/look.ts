// SPDX-License-Identifier: Apache-2.0
// Domaine « look » du catalogue (sélecteur de look par app, extrait de « widgets » : SHELL-16) ;
// chargé avec les modules qui en consomment les clés (garde : domains.test.ts).
import { registerMessages } from "../index";

export const look = {
  "appLook.label": "Look de l'app",
  "appLook.custom": "Thème personnalisé",
  "appLook.hint":
    "Le look s'applique à cette app seulement, pour tous ceux qui l'ouvrent ; l'interface autour garde le look de chacun.",
} as const;

registerMessages(look);
