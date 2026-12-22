#!/usr/bin/env node
// Filtre `npm audit --json` : bloque sur toute vulnérabilité High/Critical
// non couverte par ALLOWLIST (#300). Fail-closed :
//  - un rapport absent, invalide, en erreur (`error`) ou de forme inattendue
//    ÉCHOUE (code 2) — jamais « aucune vulnérabilité » ;
//  - l'accepted-risk est épinglé par IDENTIFIANT D'AVIS (GHSA), pas par nom de
//    paquet : un nouvel avis sur un paquet alloué reste bloquant ;
//  - chaque entrée expire (`expires`) : passé la date, elle bloque à nouveau.
// Les entrées « chaîne » (deck.gl/loaders.gl/luma.gl…) n'ont que des `via`
// textuels : elles ne passent que si chaque `via` est un paquet lui-même alloué.
// Codes de sortie : 0 ok, 1 vulnérabilité bloquante, 2 usage / rapport inexploitable.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const IMAGE_SIZE_DOS =
  "Transitif via @deck.gl/geo-layers (3D Tiles, rendu 3D) -> " +
  "@loaders.gl/3d-tiles/@loaders.gl/gltf/@luma.gl/gltf -> " +
  "@loaders.gl/textures -> texture-compressor@1.0.2 (non maintenu, pas de " +
  "version corrigée) -> image-size@0.7.5 (GHSA-w3rx-r6r6-pgpr, " +
  "GHSA-5p2g-fcmc-qvqq — déni de service via parseurs ICNS/JXL/HEIF). " +
  "Risque jugé nul : texture-compressor n'est utilisé par " +
  "@loaders.gl/textures que dans encodeImageURLToCompressedTextureURL, un " +
  "encodeur qui spawn `npx texture-compressor` en CLI Node — jamais appelé " +
  "par notre code (on ne fait que lire/afficher des tilesets 3D Tiles, pas " +
  "en écrire), et de toute façon inatteignable depuis le bundle navigateur " +
  "shipé au client. Revu 2026-08-14 — à retirer si loaders.gl publie un " +
  "correctif upstream (aucun disponible : `npm audit fix` ne propose qu'un " +
  "downgrade majeur vers @loaders.gl/3d-tiles@3.0.14, une régression).";

const EXPIRES = "2027-03-01"; // revue trimestrielle : à re-juger (ou retirer) avant cette date

const ALLOWLIST = {
  "lodash-es": {
    advisories: ["GHSA-r5fr-rjxr-66jc"],
    expires: EXPIRES,
    reason:
      "Transitif via cel-js@0.8.2 -> chevrotain@11.0.3. Aucun correctif upstream : " +
      "chevrotain 11.0.3 est la dernière version publiée. Risque jugé faible : " +
      "lodash-es n'est utilisé qu'en interne par le parseur CEL (tokenisation), " +
      "jamais avec un template contrôlé par un utilisateur non fiable. Revu 2026-07-16.",
  },
  "image-size": {
    advisories: ["GHSA-w3rx-r6r6-pgpr", "GHSA-5p2g-fcmc-qvqq"],
    expires: EXPIRES,
    reason: IMAGE_SIZE_DOS,
  },
  // Paquets « chaîne » : aucun avis propre, uniquement des `via` textuels.
  ...Object.fromEntries(
    [
      "@deck.gl/geo-layers",
      "@deck.gl/mesh-layers",
      "@loaders.gl/3d-tiles",
      "@loaders.gl/gltf",
      "@loaders.gl/textures",
      "@luma.gl/gltf",
      "texture-compressor",
    ].map((n) => [n, { advisories: [], expires: EXPIRES, reason: IMAGE_SIZE_DOS }]),
  ),
};

const advisoryId = (via) =>
  String(via.url ?? "")
    .split("/")
    .pop() || String(via.source ?? "");

export function evaluate(report, now = new Date()) {
  if (report === null || typeof report !== "object" || Array.isArray(report)) {
    throw new Error("rapport npm audit : JSON non-objet");
  }
  if (report.error) {
    throw new Error(`rapport npm audit en erreur : ${JSON.stringify(report.error)}`);
  }
  if (report.auditReportVersion !== 2) {
    throw new Error(`auditReportVersion inattendu : ${report.auditReportVersion}`);
  }
  const vulns = report.vulnerabilities;
  const counts = report.metadata?.vulnerabilities;
  if (vulns === null || typeof vulns !== "object" || !counts || typeof counts !== "object") {
    throw new Error("rapport npm audit sans `vulnerabilities`/`metadata.vulnerabilities`");
  }

  const severe = Object.entries(vulns).filter(([, v]) => ["high", "critical"].includes(v.severity));
  const expected = (counts.high ?? 0) + (counts.critical ?? 0);
  if (severe.length !== expected) {
    throw new Error(
      `incohérence : ${severe.length} entrées High/Critical pour ${expected} annoncées`,
    );
  }

  const blocking = [];
  const ignored = [];
  for (const [pkg, info] of severe) {
    const entry = Object.prototype.hasOwnProperty.call(ALLOWLIST, pkg) ? ALLOWLIST[pkg] : null;
    const label = `${pkg} (${info.severity})`;
    if (!entry) {
      blocking.push(label);
      continue;
    }
    if (now > new Date(`${entry.expires}T23:59:59Z`)) {
      blocking.push(`${label} — exception expirée le ${entry.expires}`);
      continue;
    }
    const bad = [];
    for (const via of info.via ?? []) {
      if (typeof via === "string") {
        if (!Object.prototype.hasOwnProperty.call(ALLOWLIST, via)) bad.push(`via ${via}`);
      } else if (!entry.advisories.includes(advisoryId(via))) {
        bad.push(`avis ${advisoryId(via)}`);
      }
    }
    if (bad.length > 0) blocking.push(`${label} — non accepté : ${bad.join(", ")}`);
    else ignored.push(label);
  }
  return { blocking, ignored };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const path = process.argv[2];
  if (!path) {
    console.error("usage: check-npm-audit.mjs <npm-audit.json>");
    process.exit(2);
  }
  let result;
  try {
    result = evaluate(JSON.parse(readFileSync(path, "utf-8")));
  } catch (e) {
    console.error(`npm audit inexploitable (fail-closed) : ${e.message}`);
    process.exit(2);
  }
  for (const i of result.ignored) console.log(`ignoré (accepted-risk épinglé par avis) : ${i}`);
  if (result.blocking.length > 0) {
    console.error("Vulnérabilités High/Critical non couvertes par l'allowlist :");
    for (const b of result.blocking) console.error(`  - ${b}`);
    process.exit(1);
  }
  console.log("Aucune vulnérabilité High/Critical bloquante (hors accepted-risk épinglé).");
}
