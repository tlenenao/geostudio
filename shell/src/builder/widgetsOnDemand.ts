// SPDX-License-Identifier: Apache-2.0
// REV-602 : une page publique ne télécharge les widgets et le moteur d'expressions (≈ 110 Ko gzip)
// que si la config s'en sert. Deux paliers seulement : un morceau par widget multiplierait les
// requêtes (cf. `codeSplitting` dans vite.config.ts).
import { useEffect, useState } from "react";
import type { AppConfig } from "../api/types";
import { registerBasicWidgets } from "./widgets/basic";

const BASIC_WIDGETS = new Set(["text", "image", "button"]);
const EXPRESSION_KEYS = new Set(["$expr", "visibleWhen", "when"]);

/** Vrai si la config porte un widget hors du palier de base ou une expression, à toute profondeur. */
export function needsAllWidgets(node: unknown): boolean {
  if (typeof node !== "object" || node === null) return false;
  return Object.entries(node).some(
    ([key, value]) =>
      (key === "widget" && typeof value === "string" && !BASIC_WIDGETS.has(value)) ||
      (EXPRESSION_KEYS.has(key) && Boolean(value)) ||
      needsAllWidgets(value),
  );
}

registerBasicWidgets();
let allLoaded = false;
async function loadAllWidgets(): Promise<void> {
  (await import("./widgets")).registerBuiltinWidgets();
  allLoaded = true;
}

/** Enregistre ce que la config demande ; faux tant que ce n'est pas chargé. */
export function useWidgetsFor(config: AppConfig | null | undefined): boolean {
  const [loaded, setLoaded] = useState(allLoaded);
  const [error, setError] = useState<unknown>();
  const missing = !loaded && needsAllWidgets(config);
  useEffect(() => {
    if (missing) loadAllWidgets().then(() => setLoaded(true), setError);
  }, [missing]);
  if (error) throw error; // même issue qu'un échec de chargement de page : la limite d'erreur
  return !missing;
}
