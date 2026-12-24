// SPDX-License-Identifier: Apache-2.0
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./index.css";
import { applyStoredPreferences } from "./lib/theme";

// P33.20 : les réglages d'affichage (look, ambiance, densité, mouvement) sont posés avant le
// premier rendu React : aucun flash du look par défaut.
applyStoredPreferences();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
