// SPDX-License-Identifier: Apache-2.0
// Réglages d'affichage de l'utilisateur, posés en attributs sur <html> et lus par les feuilles
// générées (styles/tokens/build/*.css) :
//   data-look     le look (palette ET forme), absent = look par défaut ;
//   data-theme    clair/sombre, absent = « auto » (media query prefers-color-scheme) — P33.20,
//                 WCAG 1.4.x : l'utilisateur doit pouvoir contrarier son OS ;
//   data-density  absent = standard, sinon compact/spacious (multiplicateur, cf. modes.css) ;
//   data-motion   absent = suit prefers-reduced-motion, sinon reduced/full.
// La valeur par défaut de chaque réglage = pas d'attribut et rien dans le stockage.

/** Looks générés par scripts/build-tokens.mjs (clés de build/resolved.json, vérifié par test). */
export const LOOKS = ["bento", "nordique", "terroir", "geostudio"] as const;
export type Look = (typeof LOOKS)[number];
export const DEFAULT_LOOK: Look = "bento";

export type ThemePreference = "auto" | "light" | "dark";
export type DensityPreference = "standard" | "compact" | "spacious";
export type MotionPreference = "auto" | "reduced" | "full";

interface Preferences {
  look: Look;
  theme: ThemePreference;
  density: DensityPreference;
  motion: MotionPreference;
}
export type PreferenceKind = keyof Preferences;

const SPECS: {
  [K in PreferenceKind]: { values: readonly Preferences[K][]; fallback: Preferences[K] };
} = {
  look: { values: LOOKS, fallback: DEFAULT_LOOK },
  theme: { values: ["auto", "light", "dark"], fallback: "auto" },
  density: { values: ["standard", "compact", "spacious"], fallback: "standard" },
  motion: { values: ["auto", "reduced", "full"], fallback: "auto" },
};
const KINDS = Object.keys(SPECS) as PreferenceKind[];
// Clé historique « gs-theme » conservée : les réglages déjà enregistrés survivent.
const storageKey = (kind: PreferenceKind) => `gs-${kind}`;
const isValid = (kind: PreferenceKind, v: unknown) =>
  (SPECS[kind].values as readonly unknown[]).includes(v);

/**
 * Valeur courante d'un jeton `--gs-*` (MapLibre/canvas ne savent pas lire
 * `var(--…)`) : à appeler au montage de la carte pour suivre le thème actif.
 * `fallback` sert hors navigateur réel (jsdom ne résout pas les variables).
 */
export function readToken(name: string, fallback: string): string {
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return v || fallback;
}

/**
 * REV-285(e) : notifie un changement d'affichage — l'un des attributs ci-dessus (look,
 * ambiance, densité, mouvement) OU `prefers-color-scheme` en « auto ». Retourne le
 * désabonnement. MapLibre, graphiques et extensions ne lisent pas `var()` : sans cela un
 * changement de look laisserait une carte de l'ancien look.
 */
export function onThemeChange(cb: () => void): () => void {
  const observer = new MutationObserver(cb);
  observer.observe(document.documentElement, {
    attributes: true,
    attributeFilter: KINDS.map((k) => `data-${k}`),
  });
  const mql = window.matchMedia?.("(prefers-color-scheme: dark)"); // absent de jsdom
  mql?.addEventListener("change", cb);
  return () => {
    observer.disconnect();
    mql?.removeEventListener("change", cb);
  };
}

/** Réglage enregistré ; toute valeur inconnue (look retiré, stockage altéré) retombe au défaut. */
export function readPreference<K extends PreferenceKind>(kind: K): Preferences[K] {
  try {
    const v = localStorage.getItem(storageKey(kind));
    return isValid(kind, v) ? (v as Preferences[K]) : SPECS[kind].fallback;
  } catch {
    return SPECS[kind].fallback; // stockage indisponible (navigation privée, politique)
  }
}

export function applyPreference<K extends PreferenceKind>(kind: K, value: Preferences[K]): void {
  const attr = `data-${kind}`;
  if (value === SPECS[kind].fallback || !isValid(kind, value))
    document.documentElement.removeAttribute(attr);
  else document.documentElement.setAttribute(attr, value);
}

export function savePreference<K extends PreferenceKind>(kind: K, value: Preferences[K]): void {
  try {
    if (value === SPECS[kind].fallback) localStorage.removeItem(storageKey(kind));
    else localStorage.setItem(storageKey(kind), value);
  } catch {
    /* le réglage reste appliqué pour la session */
  }
  applyPreference(kind, value);
}

/** Pose tous les réglages enregistrés — avant le premier rendu React (main.tsx). */
export function applyStoredPreferences(): void {
  for (const kind of KINDS) applyPreference(kind, readPreference(kind));
}
