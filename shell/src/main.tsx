// SPDX-License-Identifier: Apache-2.0
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./index.css";
import { applyStoredPreferences } from "./lib/theme";
import { preloadPath } from "./shell/routePreload";

// Première visite : les chunks de la route partent avant le rendu, pas un par un après lui.
preloadPath(window.location.pathname);

// P33.20 : les réglages d'affichage (look, ambiance, densité, mouvement) sont posés avant le
// premier rendu React : aucun flash du look par défaut (la feuille d'un look non défaut enregistré
// est attendue, cf. applyStoredPreferences).
await applyStoredPreferences();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
