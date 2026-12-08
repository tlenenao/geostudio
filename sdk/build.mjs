// SPDX-License-Identifier: Apache-2.0
// GEO-21 : une seule source de vérité, le contrat du SDK (ADR 0031) ; le paquet en est une copie.
import { copyFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

export function build() {
  copyFileSync(
    fileURLToPath(new URL("../examples/external-widget/sdk.d.ts", import.meta.url)),
    fileURLToPath(new URL("./index.d.ts", import.meta.url)),
  );
}

if (process.argv[1] === fileURLToPath(import.meta.url)) build();
