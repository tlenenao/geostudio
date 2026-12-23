// SPDX-License-Identifier: Apache-2.0
// C09 (ADR 0042 §7) : pas de français codé en dur dans src/ hors catalogues i18n.
// Enveloppe ESLint du détecteur heuristique de SP-57a (scripts/check-i18n-coverage.mjs) :
// une seule source de détection, mais le périmètre suit désormais les globs ESLint
// (tout src/, y compris un dossier créé demain, ex. src/renderers/dom/) au lieu
// d'une liste de dossiers écrite à la main. Exemptions : `i18n-ok: raison` sur la
// ligne ou la précédente, `i18n-ok-file: raison` pour un fichier entier.
import { detectViolations } from "../scripts/check-i18n-coverage.mjs";

export default {
  meta: {
    type: "problem",
    schema: [],
    messages: {
      french:
        "Chaîne française codée en dur ({{snippet}}) : passer par t() et les catalogues shell/src/i18n/, ou justifier par `i18n-ok: raison`.",
    },
  },
  create(context) {
    return {
      Program() {
        for (const v of detectViolations(context.sourceCode.text)) {
          context.report({
            loc: { line: v.line, column: 0 },
            messageId: "french",
            data: { snippet: v.snippet },
          });
        }
      },
    };
  },
};
