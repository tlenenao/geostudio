// SPDX-License-Identifier: Apache-2.0
// Contrat CSS public du SDK (T12) : SANDBOX_CSS_VARS, sa copie dans bridge.js, les jetons générés
// et le guide d'extension ne divergent jamais en silence.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test } from "vitest";
import resolved from "../../styles/tokens/build/resolved.json";
import { SANDBOX_CSS_VARS } from "./protocol";

const read = (p: string) => readFileSync(resolve(process.cwd(), p), "utf-8");
const LEGACY = /^--gs-(color-[a-z]+|font|radius|space)$/;

// Jetons générés volontairement HORS contrat (pas de garantie de stabilité aux extensions) :
// chrome du shell (voile, carte), échelles typographiques et mouvement (réglages de l'utilisateur
// et du look), densité, couche composant (étude §8.3 : instable par construction).
const EXCLUDED = new Set([
  "--gs-scrim",
  ...["land", "alt", "water", "road"].map((n) => `--gs-map-${n}`),
  "--gs-font-prose",
  ...["2xs", "xs", "sm", "base", "lg", "xl", "2xl"].map((n) => `--gs-text-${n}`),
  ...["--gs-heading-weight", "--gs-heading-tracking", "--gs-label-case"],
  ...["fast", "base", "slow"].map((n) => `--gs-duration-${n}`),
  ...["--gs-ease-standard", "--gs-ease-emphasized"],
  ...["--gs-control-h", "--gs-control-px", "--gs-gap", "--gs-panel-pad", "--gs-border-width"],
  ...["radius", "weight", "case", "tracking"].map((n) => `--gs-button-${n}`),
  ...["--gs-field-radius", "--gs-field-bg"],
  ...["--gs-card-radius", "--gs-card-shadow", "--gs-card-border-width"],
  ...["--gs-dialog-radius", "--gs-dialog-shadow"],
  ...["--gs-focus-ring-width", "--gs-focus-ring-offset"],
]);

test("bridge.js relaie exactement la liste du protocole, dans le même ordre", () => {
  const block = /var CSS_VARS = \[([\s\S]*?)\];/.exec(read("public/sandbox/bridge.js"))![1];
  expect([...block.matchAll(/"(--gs-[\w-]+)"/g)].map((m) => m[1])).toEqual([...SANDBOX_CSS_VARS]);
});

test("tout jeton généré est classé : dans le contrat ou exclu explicitement", () => {
  const contract = new Set<string>(SANDBOX_CSS_VARS);
  const generated = new Set(
    Object.values(resolved).flatMap((look) => [
      ...Object.keys(look.light),
      ...Object.keys(look.dark),
    ]),
  );
  const unclassified = [...generated].filter((n) => !contract.has(n) && !EXCLUDED.has(n));
  expect(unclassified).toEqual([]);
  // Pas de faute de frappe : un nom du contrat (hors thème d'app historique) existe vraiment.
  const unknown = SANDBOX_CSS_VARS.filter((n) => !LEGACY.test(n) && !generated.has(n));
  expect(unknown).toEqual([]);
  expect([...EXCLUDED].filter((n) => contract.has(n) || !generated.has(n))).toEqual([]);
});

test("le guide d'extension documente chaque variable du contrat", () => {
  const guide = read("../docs/guides/2026-07-13-ecrire-un-widget-web-component.md");
  expect(SANDBOX_CSS_VARS.filter((n) => !guide.includes(`\`${n}\``))).toEqual([]);
});
