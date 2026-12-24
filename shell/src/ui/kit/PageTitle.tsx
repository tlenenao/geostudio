// SPDX-License-Identifier: Apache-2.0
import type { ReactNode } from "react";

// Titre de page de premier niveau : un seul niveau (h1), une seule taille et
// une seule graisse pour toutes les pages (P34.08). Police, graisse et approche : celles du
// look (--gs-font-display, --gs-heading-*) — Fraunces sous Terroir, Outfit léger sous Nordique.
export function PageTitle({ children }: { children: ReactNode }) {
  return (
    <h1 className="font-display text-lg font-heading tracking-heading text-ink">{children}</h1>
  );
}
