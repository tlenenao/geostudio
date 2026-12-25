// SPDX-License-Identifier: Apache-2.0
// Ressemblance de deux couleurs, en vision normale et dichromate : le contraste WCAG ne dit rien de
// la confusion entre « Créer » (accent) et « Supprimer » (danger). Mesuré en OKLab (Ottosson) ;
// dichromaties simulées (Machado 2009, sévérité 1, en RGB linéaire).

// ponytail: seuils calibrés sur les looks livrés et le cas d'école Aurore (prototype, ΔH 20°
// « se ressemblent ») ; à revoir si un look légitime les rate (revue humaine, pas baisse aveugle).
export const MIN_HUE_DEG = 60;
export const MIN_DICHROMAT_DE = 0.06; // ~3 seuils de perception ; geostudio hérité : 0,069 en sombre
const GREY_CHROMA = 0.04; // en deçà, la teinte n'est que du bruit

const toLinear = (hex: string) =>
  [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
const mul = (m: number[][], v: number[]) =>
  m.map((row) => row.reduce((s, x, j) => s + x * v[j], 0));
function oklab(rgb: number[]): number[] {
  const [r, g, b] = rgb.map((c) => Math.min(Math.max(c, 0), 1));
  const lms = mul(
    [
      [0.4122214708, 0.5363325363, 0.0514459929],
      [0.2119034982, 0.6806995451, 0.1073969566],
      [0.0883024619, 0.2817188376, 0.6299787005],
    ],
    [r, g, b],
  ).map(Math.cbrt);
  return mul(
    [
      [0.2104542553, 0.793617785, -0.0040720468],
      [1.9779984951, -2.428592205, 0.4505937099],
      [0.0259040371, 0.7827717662, -0.808675766],
    ],
    lms,
  );
}
const DICHROMACY: number[][][] = [
  // deutéranopie
  [
    [0.367322, 0.860646, -0.227968],
    [0.280085, 0.672501, 0.047413],
    [-0.01182, 0.04294, 0.968881],
  ],
  // protanopie
  [
    [0.152286, 1.052583, -0.204868],
    [0.114503, 0.786281, 0.099216],
    [-0.003882, -0.048116, 1.051998],
  ],
];
const deltaE = (a: number[], b: number[]) => Math.hypot(...a.map((x, i) => x - b[i]));
const hueAngle = ([, a, b]: number[]) => (Math.atan2(b, a) * 180) / Math.PI;

/** Écart de teinte (degrés) et pire ΔE dichromate ; null hors `#rrggbb`. */
export function colorDistance(a: string, b: string) {
  const hex = /^#[0-9a-f]{6}$/i;
  if (!hex.test(a) || !hex.test(b)) return null;
  const [la, lb] = [toLinear(a), toLinear(b)];
  const [oa, ob] = [oklab(la), oklab(lb)];
  const dh = Math.abs(hueAngle(oa) - hueAngle(ob)) % 360;
  const grey = [oa, ob].some(([, x, y]) => Math.hypot(x, y) < GREY_CHROMA);
  return {
    hue: grey ? 180 : Math.min(dh, 360 - dh),
    dichromat: Math.min(...DICHROMACY.map((m) => deltaE(oklab(mul(m, la)), oklab(mul(m, lb))))),
  };
}

/** L'accent peut-il passer pour la couleur des actions destructrices ? */
export function looksLikeDanger(accent: string, danger: string): boolean {
  const d = colorDistance(accent, danger);
  return d !== null && (d.hue < MIN_HUE_DEG || d.dichromat < MIN_DICHROMAT_DE);
}
