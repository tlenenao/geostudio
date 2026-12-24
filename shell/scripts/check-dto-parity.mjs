// SHELL-09 : chaque type exporté par src/api/types/ (modules par domaine, REV-464) est vérifié contre l'OpenAPI du cœur
// (importé par un src/api/*Parity.types.ts, contrôlé par tsc), local (raison) ou en attente
// (liste nominative de scripts/dto-parity.json qui ne peut que diminuer). Lancé par npm run lint.
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

export function dtoParityViolations({ typeNames, verified, shellOnly, pending, maxPending }) {
  const names = new Set(typeNames);
  const pend = new Set(pending);
  const out = [];
  if (maxPending !== undefined && pending.length > maxPending)
    out.push(
      `pending : ${pending.length} types > maxPending ${maxPending} (le cliquet ne peut que baisser)`,
    );
  for (const n of typeNames) {
    if (verified.has(n)) {
      if (pend.has(n)) out.push(`${n} : vérifié, à retirer de pending`);
    } else if (!(n in shellOnly) && !pend.has(n)) {
      out.push(
        `${n} : type exporté sans parité (src/api/*Parity.types.ts) ni classement (scripts/dto-parity.json)`,
      );
    }
  }
  for (const [n, reason] of Object.entries(shellOnly)) {
    if (!reason.trim()) out.push(`${n} : raison manquante dans shellOnly`);
    if (!names.has(n)) out.push(`${n} : absent de api/types/ (entrée obsolète)`);
  }
  for (const n of pend)
    if (!names.has(n)) out.push(`${n} : absent de api/types/ (entrée obsolète)`);
  return out;
}

export function exportedTypeNames(srcs) {
  return srcs.flatMap((s) =>
    [...s.matchAll(/^export (?:type|interface) (\w+)/gm)].map((m) => m[1]),
  );
}

// « Vérifié » = importé de ./types ET utilisé comme premier argument d'une assertion générique (Received<X,…>, Sent<X,…>, Equal<X,…>, AssertAssignable<X,…>) dans le même fichier.
export function verifiedTypes(src) {
  // Seuls les alias d'assertion comptent (un `Record<X,` ou `Array<X,` n'est pas une preuve) ; `Omit<X,` est
  // transparent (champ d'en-tête retiré du corps).
  const asserted = new Set(
    [
      ...src.matchAll(
        /\b(?:Received|Sent|SentValue|SentKeys|Equal|AssertAssignable)<\s*(?:Omit<\s*)?(\w+)\s*,/g,
      ),
    ].map((m) => m[1]),
  );
  const out = [];
  for (const m of src.matchAll(/import type \{([^}]+)\} from "\.\/types"/g))
    for (const n of m[1].split(",")) if (n.trim() && asserted.has(n.trim())) out.push(n.trim());
  return out;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const root = join(fileURLToPath(new URL(".", import.meta.url)), "..");
  const dir = join(root, "src/api/types");
  const typeNames = exportedTypeNames(
    readdirSync(dir).map((f) => readFileSync(join(dir, f), "utf8")),
  );
  const verified = new Set();
  for (const f of readdirSync(join(root, "src/api")).filter((f) => f.endsWith("Parity.types.ts"))) {
    const src = readFileSync(join(root, "src/api", f), "utf8");
    for (const n of verifiedTypes(src)) verified.add(n);
  }
  const cfg = JSON.parse(readFileSync(join(root, "scripts/dto-parity.json"), "utf8"));
  const v = dtoParityViolations({
    typeNames,
    verified,
    shellOnly: cfg.shellOnly,
    pending: cfg.pending,
    maxPending: cfg.maxPending,
  });
  if (v.length) {
    console.error(v.join("\n"));
    process.exit(1);
  }
  console.log(
    `parité DTO : ${verified.size} vérifiés, ${Object.keys(cfg.shellOnly).length} locaux, ${cfg.pending.length} en attente`,
  );
}
