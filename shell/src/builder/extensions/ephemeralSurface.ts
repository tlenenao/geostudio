// SPDX-License-Identifier: Apache-2.0
import { createContext, type ReactNode } from "react";

/** ADR 0043 § 3/§ 4 : présent = rendu dans une surface éphémère du copilote. Un widget
 * d'extension y est toujours sandboxé (jamais `trusted`) ; `gate(type)` renvoie l'emplacement à
 * afficher tant que son montage n'est pas confirmé, ou `null` pour le monter. */
export type EphemeralSurface = { gate: (type: string) => ReactNode | null };

export const EphemeralSurfaceContext = createContext<EphemeralSurface | null>(null);
