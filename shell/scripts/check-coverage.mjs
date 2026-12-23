#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
//
// Porte de couverture (REV-078) : vérifie les quatre métriques d'Istanbul
// (lines, branches, functions, statements) contre quatre seuils indépendants,
// au lieu de ne lire que `lines.pct` — une régression réelle sur les trois
// autres métriques ne déclenchait jamais cette porte auparavant.
import { readFileSync } from "node:fs";

export const METRICS = ["lines", "branches", "functions", "statements"];

/**
 * Seuils au format historique (un nombre nu, ex. "88") : rétrocompatible,
 * appliqué identiquement aux quatre métriques. Format étendu (REV-078) :
 * un objet JSON `{lines, branches, functions, statements}`, un seuil propre
 * par métrique.
 */
export function parseThresholds(raw) {
  const parsed = JSON.parse(raw.trim());
  if (typeof parsed === "number") {
    return Object.fromEntries(METRICS.map((metric) => [metric, parsed]));
  }
  return parsed;
}

/**
 * Compare les quatre métriques mesurées (coverage-summary.json `total`) aux
 * seuils fournis. Retourne la liste des métriques en échec (vide si tout
 * passe) — fonction pure, sans I/O, pour être testée directement.
 */
export function checkCoverage(summary, thresholds) {
  return METRICS.filter((metric) => {
    const measured = summary.total[metric].pct;
    const threshold = thresholds[metric];
    return measured < threshold;
  }).map((metric) => ({
    metric,
    measured: summary.total[metric].pct,
    threshold: thresholds[metric],
  }));
}

/**
 * Q09 : planchers par module sensible. `floors` = `{"src/auth/": {"branches": 90}}` ;
 * pour chaque module, somme des `covered`/`total` des fichiers dont le chemin
 * contient `/<module>` (coverage-summary.json indexe par chemin absolu). Un
 * module sans fichier mesuré échoue (`measured: null`) : un préfixe faux ou un
 * module renommé ne doit pas rendre le plancher silencieusement inopérant.
 */
export function checkModuleFloors(summary, floors) {
  const failures = [];
  for (const [module, metrics] of Object.entries(floors ?? {})) {
    const files = Object.entries(summary).filter(([path]) => path.includes(`/${module}`));
    for (const [metric, threshold] of Object.entries(metrics)) {
      let covered = 0;
      let total = 0;
      for (const [, file] of files) {
        covered += file[metric].covered;
        total += file[metric].total;
      }
      const measured = files.length === 0 ? null : total === 0 ? 100 : (100 * covered) / total;
      if (measured === null || measured < threshold) {
        failures.push({ module, metric, measured, threshold });
      }
    }
  }
  return failures;
}

function main(summaryPath, thresholdPath) {
  const summary = JSON.parse(readFileSync(summaryPath, "utf-8"));
  const thresholds = parseThresholds(readFileSync(thresholdPath, "utf-8"));
  const failures = checkCoverage(summary, thresholds);

  for (const metric of METRICS) {
    const measured = summary.total[metric].pct;
    const threshold = thresholds[metric];
    console.log(
      `Couverture ${metric} : ${measured.toFixed(2)}% (seuil : ${threshold.toFixed(2)}%)`,
    );
  }

  const moduleFailures = checkModuleFloors(summary, thresholds.modules);
  for (const f of moduleFailures) {
    console.error(
      f.measured === null
        ? `ÉCHEC : module ${f.module} : aucun fichier mesuré (plancher ${f.metric} ${f.threshold}%)`
        : `ÉCHEC : module ${f.module} : ${f.metric} ${f.measured.toFixed(2)}% < plancher ${f.threshold.toFixed(2)}%`,
    );
  }

  if (failures.length > 0 || moduleFailures.length > 0) {
    for (const f of failures) {
      console.error(
        `ÉCHEC : couverture ${f.metric} ${f.measured.toFixed(2)}% < seuil ${f.threshold.toFixed(2)}%`,
      );
    }
    process.exit(1);
  }
}

const isMain = process.argv[1] && import.meta.url === `file://${process.argv[1]}`;
if (isMain) {
  main(process.argv[2], process.argv[3]);
}
