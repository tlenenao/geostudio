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
/** Choix « marque de mon organisation » (T14) : look `tenant-<id>` servi par le cœur. Disponible
 *  seulement quand la feuille du tenant est chargée ; c'est alors le défaut. */
export const TENANT_LOOK = "tenant";
export type LookChoice = Look | typeof TENANT_LOOK;

export type ThemePreference = "auto" | "light" | "dark";
export type DensityPreference = "standard" | "compact" | "spacious";
export type MotionPreference = "auto" | "reduced" | "full";

interface Preferences {
  look: LookChoice;
  theme: ThemePreference;
  density: DensityPreference;
  motion: MotionPreference;
}
export type PreferenceKind = keyof Preferences;

const SPECS: {
  [K in PreferenceKind]: { values: readonly Preferences[K][]; fallback: Preferences[K] };
} = {
  look: { values: [...LOOKS, TENANT_LOOK], fallback: DEFAULT_LOOK },
  theme: { values: ["auto", "light", "dark"], fallback: "auto" },
  density: { values: ["standard", "compact", "spacious"], fallback: "standard" },
  motion: { values: ["auto", "reduced", "full"], fallback: "auto" },
};
const KINDS = Object.keys(SPECS) as PreferenceKind[];
// Clé historique « gs-theme » conservée : les réglages déjà enregistrés survivent.
const storageKey = (kind: PreferenceKind) => `gs-${kind}`;
const isValid = (kind: PreferenceKind, v: unknown) =>
  (SPECS[kind].values as readonly unknown[]).includes(v);
// Le défaut du look est la marque du tenant quand elle est chargée, sinon DEFAULT_LOOK.
const fallbackOf = <K extends PreferenceKind>(kind: K): Preferences[K] =>
  (kind === "look" && tenantId ? TENANT_LOOK : SPECS[kind].fallback) as Preferences[K];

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
    if (kind === "look" && v === TENANT_LOOK && !tenantId) return fallbackOf(kind);
    return isValid(kind, v) ? (v as Preferences[K]) : fallbackOf(kind);
  } catch {
    return fallbackOf(kind); // stockage indisponible (navigation privée, politique)
  }
}

// --- Feuilles des looks -----------------------------------------------------------------------
// Seul le look par défaut est dans la feuille initiale (styles/tokens.css) ; les autres sont des
// chunks CSS séparés, chargés à la demande (filet de taille du bundle initial). Comme la marque du
// tenant, un look n'est posé sur <html> qu'une fois sa feuille (et ses polices, fonts/<look>.css)
// CHARGÉE : data-look ne désigne jamais un look sans jetons, un lecteur de getComputedStyle
// (carte, pont d'extensions) lit toujours des valeurs résolues ; un échec de chargement ne
// bascule rien. Chaque look non défaut doit figurer ici : build-tokens.mjs --check le vérifie.
const LOOK_SHEETS: Record<Exclude<Look, "bento">, () => Promise<unknown>> = {
  geostudio: () => import("../styles/tokens/build/geostudio.css"),
  nordique: () =>
    Promise.all([
      import("../styles/tokens/build/nordique.css"),
      import("../styles/fonts/nordique.css"),
    ]),
  terroir: () =>
    Promise.all([
      import("../styles/tokens/build/terroir.css"),
      import("../styles/fonts/terroir.css"),
    ]),
};
const lookLoads = new Map<string, Promise<boolean>>();
const readyLooks = new Set<string>();
const sheetOf = (look: string) =>
  (LOOK_SHEETS as Record<string, (() => Promise<unknown>) | undefined>)[look];

/** Feuille du look disponible (toujours vrai pour le défaut et la marque du tenant). */
export function isLookReady(look: string): boolean {
  return !sheetOf(look) || readyLooks.has(look);
}

/** Charge la feuille d'un look ; résout à true quand ses jetons sont disponibles, false sur échec
 *  (une nouvelle tentative reste possible). */
export function loadLook(look: string): Promise<boolean> {
  const load = sheetOf(look);
  if (!load) return Promise.resolve(true);
  let p = lookLoads.get(look);
  if (!p) {
    p = load().then(
      () => (readyLooks.add(look), true),
      () => (lookLoads.delete(look), false),
    );
    lookLoads.set(look, p);
  }
  return p;
}

// Dernier look demandé : un chargement plus lent qu'un choix suivant ne l'écrase pas.
let wantedLook: unknown = null;

export function applyPreference<K extends PreferenceKind>(kind: K, value: Preferences[K]): void {
  if (kind === "look") {
    wantedLook = value;
    if (!isLookReady(value)) {
      void loadLook(value).then((ok) => {
        if (ok && wantedLook === value) applyPreference(kind, value);
      });
      return;
    }
  }
  const attr = `data-${kind}`;
  const shown = value === TENANT_LOOK ? (tenantId ? `tenant-${tenantId}` : null) : value;
  if (shown === null || value === SPECS[kind].fallback || !isValid(kind, value))
    document.documentElement.removeAttribute(attr);
  else document.documentElement.setAttribute(attr, shown);
}

export function savePreference<K extends PreferenceKind>(kind: K, value: Preferences[K]): void {
  try {
    if (value === fallbackOf(kind)) localStorage.removeItem(storageKey(kind));
    else localStorage.setItem(storageKey(kind), value);
  } catch {
    /* le réglage reste appliqué pour la session */
  }
  applyPreference(kind, value);
}

/** Pose tous les réglages enregistrés — avant le premier rendu React (main.tsx). La feuille du
 *  tenant vue à la session précédente est redemandée aussitôt (sans attendre /me).
 *  Résout quand la feuille du look enregistré est chargée (immédiat pour le look par défaut) :
 *  main.tsx l'attend avant le premier rendu, donc pas de flash du look par défaut ; compromis :
 *  un aller-retour réseau (une petite feuille) de plus avant ce rendu, pour ces utilisateurs-là
 *  seulement. Échec : repli silencieux sur le défaut, le réglage enregistré est conservé. */
export function applyStoredPreferences(): Promise<void> {
  for (const kind of KINDS) applyPreference(kind, readPreference(kind));
  try {
    const m = TENANT_HREF.exec(localStorage.getItem(TENANT_STORAGE) ?? "");
    if (m) loadTenantLook(m[1], m[2]);
  } catch {
    /* stockage indisponible : la marque arrivera avec /me */
  }
  return loadLook(readPreference("look")).then(() => undefined);
}

// --- Marque du tenant (T14) ---------------------------------------------------------------------
// Feuille statique servie par le cœur (`GET /v1/looks/tenant-<id>.css`, style-src 'self' derrière
// Traefik). Le look n'est posé qu'une fois la feuille CHARGÉE : un 404 (pas de marque) ou une
// erreur réseau laisse le look courant, sans attribut orphelin qui viderait tous les jetons.
const TENANT_STORAGE = "gs-tenant-look";
const SAFE_TENANT = /^[A-Za-z0-9_-]{1,64}$/; // même motif que le cœur (is_safe_tenant_id)
const TENANT_HREF = /^(https?:\/\/[^\s"'<>]+?)\/v1\/looks\/tenant-([A-Za-z0-9_-]{1,64})\.css$/;
let tenantId: string | null = null;
const tenantListeners = new Set<() => void>();

/** Identifiant du tenant dont la marque est chargée (null : aucune). */
export function tenantLookId(): string | null {
  return tenantId;
}

/** Abonnement aux changements de disponibilité de la marque du tenant (useSyncExternalStore). */
export function subscribeTenantLook(cb: () => void): () => void {
  tenantListeners.add(cb);
  return () => tenantListeners.delete(cb);
}

function setTenant(id: string | null, href: string | null): void {
  tenantId = id;
  try {
    if (href) localStorage.setItem(TENANT_STORAGE, href);
    else localStorage.removeItem(TENANT_STORAGE);
  } catch {
    /* sans persistance : la marque arrivera avec /me au prochain chargement */
  }
  applyPreference("look", readPreference("look"));
  tenantListeners.forEach((cb) => cb());
}

// Marque demandée par une page hors AppLayout (publique, intégrée, /apps/:pk) : elle ne vaut que pour
// la toile de l'app, jamais pour <html>, et n'est pas mémorisée.
let canvasTenantId: string | null = null;

/** Tenant dont la feuille est disponible pour la toile d'une app. */
export function canvasTenantLookId(): string | null {
  return canvasTenantId ?? tenantId;
}

/** Charge la feuille de la marque pour la toile ; l'appelant la retire au démontage.
 *  `settled` : feuille chargée ou en échec. */
export function loadCanvasTenantLook(coreUrl: string, id: string, settled: () => void): () => void {
  if (!SAFE_TENANT.test(id) || !/^https?:\/\//.test(coreUrl)) {
    settled();
    return () => {};
  }
  // i18n-ok: chemin de module, pas du français
  void import("../styles/fonts/plex-sans.css").catch(() => {});
  let live = true;
  const link = document.createElement("link");
  link.rel = "stylesheet";
  link.dataset.gsCanvasTenantLook = id;
  link.href = `${coreUrl.replace(/\/+$/, "")}/v1/looks/tenant-${id}.css`;
  const set = (value: string | null) => {
    canvasTenantId = value;
    tenantListeners.forEach((cb) => cb());
  };
  link.addEventListener("load", () => {
    if (live) set(id);
    settled();
  });
  link.addEventListener("error", settled);
  document.head.append(link);
  return () => {
    live = false;
    link.remove();
    if (canvasTenantId === id) set(null);
  };
}

/**
 * Charge (ou recharge, `refresh` après un enregistrement) la marque du tenant `id`, servie par le
 * cœur à `coreUrl` (sans /v1). `id` null ou invalide : retire la marque.
 */
export function loadTenantLook(coreUrl: string, id: string | null, refresh = false): void {
  const links = () => [...document.querySelectorAll<HTMLLinkElement>("link[data-gs-tenant-look]")];
  if (!id || !SAFE_TENANT.test(id) || !/^https?:\/\//.test(coreUrl)) {
    links().forEach((l) => l.remove());
    if (tenantId) setTenant(null, null);
    return;
  }
  const href = `${coreUrl.replace(/\/+$/, "")}/v1/looks/tenant-${id}.css`;
  if (!refresh && links().some((l) => l.dataset.gsTenantLook === href)) return;
  // Police de la liste blanche des marques hors feuille initiale (styles/fonts.css) ; un
  // @font-face ne télécharge rien tant que la marque ne l'utilise pas.
  // i18n-ok: chemin de module, pas du français
  void import("../styles/fonts/plex-sans.css").catch(() => {});
  const link = document.createElement("link");
  link.rel = "stylesheet";
  link.dataset.gsTenantLook = href;
  // Rechargement : URL distincte, sinon le navigateur réutilise la feuille déjà analysée.
  link.href = refresh ? `${href}?v=${Date.now()}` : href;
  link.addEventListener("load", () => {
    links().forEach((l) => l !== link && l.remove());
    setTenant(id, href);
  });
  link.addEventListener("error", () => {
    links().forEach((l) => l.remove());
    setTenant(null, null);
  });
  document.head.append(link);
}
