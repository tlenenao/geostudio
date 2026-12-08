// SPDX-License-Identifier: Apache-2.0
//
// L'état des quatre espaces du produit, dérivé d'une source unique : le profil
// servi par `GET /me` (privilèges du rôle + capacités du déploiement).
//
// Doctrine (spec §6.2) : un privilège manquant MASQUE, une capacité coupée
// VERROUILLE. Un privilège est une propriété de la personne (via son rôle) ;
// une capacité est une propriété du déploiement, qu'un administrateur doit
// pouvoir comprendre.
//
// La barre de domaines, la palette ⌘K et les onglets du volet gauche se
// calculent tous d'ici : retirer un privilège d'un rôle fait disparaître le
// domaine ET ses commandes, sans code supplémentaire.

import type { MessageKey } from "../i18n";

export type InstanceCapabilities = {
  readOnly: boolean;
  etlEnabled: boolean;
  exportEnabled: boolean;
  appExportEnabled: boolean;
  tileset3dEnabled: boolean;
  terrain3dEnabled: boolean;
  copilotEnabled: boolean;
  quotasEnabled: boolean;
  /** Lot 9 : op de pipeline expérimentales activées (le badge de palette lit le catalogue). */
  experimentalOpsEnabled?: boolean;
};

export type Profile = {
  privileges: Set<string>;
  capabilities: InstanceCapabilities;
};

export type DomainId = "home" | "create" | "data" | "settings";

export type DomainState = "visible" | "locked" | "hidden";

export type DomainDef = {
  id: DomainId;
  labelKey: MessageKey;
  /** Absent = ouvert à tous. Un tableau = « au moins un » suffit. Présent et
   * non satisfait = domaine MASQUÉ. */
  requiresPrivilege?: string | string[];
  /** Absent = pas de dépendance. Présent et coupé = domaine VERROUILLÉ. */
  requiresCapability?: keyof InstanceCapabilities;
};

// UX-01 (v0.5) : 4 espaces, chacun un écran distinct. Les anciens domaines « Cartes »,
// « Apps & sites », « Automatisation » et « Analytique » n'étaient que le catalogue
// filtré par ?type= : leurs contenus vivent désormais dans Créer (cartes, apps) et
// Données (jeux de données, pipelines, alertes, SQL Lab).
// L'ordre de ce tableau est l'ordre d'affichage de la barre de domaines.
export const DOMAINS: readonly DomainDef[] = [
  { id: "home", labelKey: "domain.home" },
  { id: "create", labelKey: "domain.create", requiresPrivilege: ["maps.manage", "apps.manage"] },
  { id: "data", labelKey: "domain.data", requiresPrivilege: "data.view" },
  // Toujours visible : la visibilité par privilège des pages admin reste dans SettingsNav,
  // qui porte aussi l'entrée « Activité » (/activity, privilège tasks.view).
  { id: "settings", labelKey: "domain.settings" },
] as const;

const ADMIN_PRIVILEGE_PREFIXES = ["admin.", "settings.instance.", "compliance."];

/** « Administration » pour qui détient un privilège d'administration, « Paramètres » sinon. */
export function domainLabelKey(domain: DomainDef, profile: Profile): MessageKey {
  if (domain.id !== "settings") return domain.labelKey;
  const isAdmin = [...profile.privileges].some((p) =>
    ADMIN_PRIVILEGE_PREFIXES.some((prefix) => p.startsWith(prefix)),
  );
  return isAdmin ? "domain.admin" : "domain.settings";
}

function hasRequiredPrivilege(domain: DomainDef, profile: Profile): boolean {
  if (domain.requiresPrivilege === undefined) return true;
  const required = Array.isArray(domain.requiresPrivilege)
    ? domain.requiresPrivilege
    : [domain.requiresPrivilege];
  return required.some((p) => profile.privileges.has(p));
}

export function domainState(domain: DomainDef, profile: Profile): DomainState {
  // Le privilège est évalué EN PREMIER : sinon quelqu'un qui ne l'a pas
  // apprendrait l'existence d'un domaine par le verrou qu'on lui montrerait.
  if (!hasRequiredPrivilege(domain, profile)) return "hidden";
  if (domain.requiresCapability && !profile.capabilities[domain.requiresCapability]) {
    return "locked";
  }
  return "visible";
}

export function navigableDomains(
  profile: Profile,
): { domain: DomainDef; state: Exclude<DomainState, "hidden"> }[] {
  const out: { domain: DomainDef; state: Exclude<DomainState, "hidden"> }[] = [];
  for (const domain of DOMAINS) {
    const state = domainState(domain, profile);
    if (state !== "hidden") out.push({ domain, state });
  }
  return out;
}
