// SPDX-License-Identifier: Apache-2.0
import { apiErrorMessage } from "../api/apiErrorMessage";
import { t } from "../i18n";
import "../i18n/domains/admin";
import "../i18n/domains/misc";

const LAT_NAMES = ["lat", "latitude", "y"];
const LON_NAMES = ["lon", "lng", "longitude", "x"];

// P28.02 : même heuristique que le cœur (sniff_delimiter, parsers.py) —
// séparateur le plus fréquent de la ligne d'en-tête parmi , ; tabulation |.
export function sniffDelimiter(line: string): string {
  const firstLine = line.replace(/"[^"]*"/g, ""); // séparateurs entre guillemets ignorés
  const count = (c: string) => firstLine.split(c).length - 1;
  const best = [",", ";", "\t", "|"].reduce((a, b) => (count(b) > count(a) ? b : a));
  return count(best) > 0 ? best : ",";
}

// P28.09/10 : au-delà de SLOW_AFTER_MS le tiroir offre une sortie (le job
// continue côté serveur, la cloche notifie) ; MAX_POLL_MS borne le sondage ;
// MAX_POLL_FAILURES erreurs consécutives du sondage = échec (P28.10).
export const SLOW_AFTER_MS = 30_000;
export const MAX_POLL_MS = 10 * 60_000;
export const MAX_POLL_FAILURES = 3;

type Stage =
  | "importFile.uploadError"
  | "importFile.inspectError"
  | "importFile.jobError"
  | "importFile.pollError"
  | "importFile.cancelFailed";

// P28.08 : l'étape en échec + le detail RFC 7807 du cœur quand il existe.
export function stageMessage(stage: Stage, err: unknown): string {
  // P26.09 : un quota atteint a son message traduit et actionnable (apiErrorMessage).
  return apiErrorMessage(err, t(stage), { context: true });
}

class StageError extends Error {
  constructor(
    readonly stage: Stage,
    readonly cause: unknown,
  ) {
    super(stage);
  }
}

export async function at<T>(stage: Stage, p: Promise<T>): Promise<T> {
  try {
    return await p;
  } catch (err) {
    throw new StageError(stage, err);
  }
}

export function failureMessage(err: unknown): string {
  return err instanceof StageError
    ? stageMessage(err.stage, err.cause)
    : t("importFile.genericError");
}

export function detectLatLon(headers: string[]): boolean {
  const byLower = new Set(headers.map((h) => h.trim().toLowerCase()));
  const hasLat = LAT_NAMES.some((n) => byLower.has(n));
  const hasLon = LON_NAMES.some((n) => byLower.has(n));
  return hasLat && hasLon;
}

// Formats "couches natives" : la géométrie est déjà portée par le format
// lui-même (GDAL/pyogrio) — un choix de couche (s'il y en a plusieurs)
// suffit, jamais de second appel d'inspection après ce choix.
export function isLayeredFormat(filename: string): boolean {
  const lower = filename.toLowerCase();
  return (
    lower.endsWith(".gpkg") ||
    lower.endsWith(".zip") ||
    lower.endsWith(".kml") ||
    lower.endsWith(".kmz") ||
    lower.endsWith(".gml") ||
    lower.endsWith(".dxf") ||
    lower.endsWith(".dgn")
  );
}

// XLSX est le seul format "à feuilles" qui n'est PAS géométrie-natif : une
// feuille est une table quelconque, pas une couche GDAL. Un classeur
// mono-feuille renvoie déjà layers=[]/fields=[...] en un seul appel
// (core/app/ingestion/routes.py::inspect_upload) ; un classeur
// multi-feuilles renvoie d'abord layers=[...]/fields=null (choix de
// feuille), PUIS exige un second appel POST /uploads/inspect avec
// layerName pour obtenir les champs de la feuille choisie.
export function isTabularSheetFormat(filename: string): boolean {
  return filename.toLowerCase().endsWith(".xlsx");
}

// Ces formats sont binaires (parquet) ou n'ont pas d'en-tête sniffable côté
// navigateur comme le CSV (FileReader.readAsText) — l'inspection passe par
// POST /uploads/inspect (InspectResponse.fields), après upload. GeoParquet
// déjà géo-référencé renvoie fields=null (sentinelle) : voir
// inspectFieldsThenProceed().
export function needsFieldInspection(filename: string): boolean {
  const lower = filename.toLowerCase();
  return lower.endsWith(".jsonl") || lower.endsWith(".xml") || lower.endsWith(".parquet");
}
