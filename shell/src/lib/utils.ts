// SPDX-License-Identifier: Apache-2.0
import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

// G7 (refonte UI) : tailwind-merge 2.x ne connaît que l'échelle d'espacement par défaut. Les
// échelles nommées générées par scripts/build-tokens.mjs (--spacing-control, -control-x, -panel,
// -stack) lui sont déclarées, sinon `h-control h-control` gardait les deux classes en silence.
const twMerge = extendTailwindMerge({
  extend: {
    theme: {
      spacing: ["control", "control-x", "panel", "stack"],
      // Couche composant (T9) : rounded-button/-field/-card/-dialog, shadow-card/-dialog.
      borderRadius: ["button", "field", "card", "dialog"],
    },
    classGroups: {
      shadow: [{ shadow: ["card", "dialog"] }],
      "font-weight": [{ font: ["heading"] }],
      tracking: [{ tracking: ["heading"] }],
    },
  },
});

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}
