// SPDX-License-Identifier: Apache-2.0
import type { DomainId } from "../../auth/capabilities";

// UX-01 : un chemin par espace, sans ?type= (chaque entrée ouvre un écran distinct).
export const DOMAIN_PATHS: Record<DomainId, string> = {
  home: "/",
  create: "/create",
  data: "/data",
  settings: "/settings",
};

// Les pages /admin/* et /activity appartiennent à l'espace Paramètres/Administration.
const EXTRA_PREFIXES: Partial<Record<string, string[]>> = { "/settings": ["/admin/", "/activity"] };

// Utiliser avec `Link`, jamais `NavLink` (son « actif » ignore ces préfixes supplémentaires).
export function isDomainActive(path: string, location: { pathname: string; search: string }) {
  if (path === "/") return location.pathname === "/";
  return (
    location.pathname === path ||
    location.pathname.startsWith(`${path}/`) ||
    (EXTRA_PREFIXES[path] ?? []).some((p) => location.pathname.startsWith(p))
  );
}
