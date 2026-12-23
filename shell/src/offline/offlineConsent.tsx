// SPDX-License-Identifier: Apache-2.0
// ADR 0038 option 4 (#278) : avertissement unique avant la première saisie hors ligne (ce qui est
// stocké, où, combien de temps, comment l'effacer), rejoué si l'empreinte des données collectées
// change. Les empreintes acceptées sont mémorisées par propriétaire (condensat) dans ce
// navigateur ; un refus ne mémorise rien.
import { useState, type ReactNode } from "react";
import { t } from "../i18n";
import { ConfirmDialog } from "../ui/kit/ConfirmDialog";
import { OutboxLimitError } from "./outbox";
import "../i18n/domains/misc";

const CONSENT_KEY = "gs-collect-consent";

/** Ce que la collecte peut stocker : noms et types des champs (médias compris), géométrie. */
export function consentFingerprint(
  fields: { name: string; type: string }[],
  geometry: boolean,
): string {
  return [...fields.map((f) => `${f.name}:${f.type}`).sort(), geometry ? "@geometry" : ""].join(
    "|",
  );
}

/** Condensat du propriétaire : `public:<jeton>` est un secret, `<tenant>:<sub>` un identifiant que
 * la déconnexion veut oublier ; ni l'un ni l'autre n'est stocké en clair. `null` hors contexte
 * sécurisé (pas de `crypto.subtle`) : l'avertissement est alors redemandé à chaque saisie. */
async function ownerHash(ownerKey: string): Promise<string | null> {
  try {
    const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(ownerKey));
    return [...new Uint8Array(d).slice(0, 12)].map((b) => b.toString(16).padStart(2, "0")).join("");
  } catch {
    return null;
  }
}

function stored(): Record<string, string[]> {
  try {
    return JSON.parse(localStorage.getItem(CONSENT_KEY) ?? "{}") as Record<string, string[]>;
  } catch {
    return {};
  }
}

// Repli quand localStorage refuse l'écriture : l'accord tient le temps de la session.
const inMemory = new Set<string>();

function known(hash: string, fp: string): boolean {
  return inMemory.has(`${hash}|${fp}`) || (stored()[hash] ?? []).includes(fp);
}

function remember(hash: string, fp: string): void {
  const all = stored();
  try {
    localStorage.setItem(
      CONSENT_KEY,
      JSON.stringify({ ...all, [hash]: [...new Set([...(all[hash] ?? []), fp])] }),
    );
  } catch {
    inMemory.add(`${hash}|${fp}`);
  }
}

/** `ask()` résout `true` sans rien afficher si une empreinte acceptée par ce propriétaire couvre
 * déjà ce formulaire ; sinon ouvre le dialogue (à rendre : `dialog`) et résout la réponse. */
export function useOfflineConsent(
  ownerKey: string | null | undefined,
  fields: { name: string; type: string }[],
  geometry: boolean,
): { ask: () => Promise<boolean>; dialog: ReactNode } {
  const fingerprint = consentFingerprint(fields, geometry);
  const [pending, setPending] = useState<{
    resolve: (ok: boolean) => void;
    hash: string | null;
  } | null>(null);
  const answer = (ok: boolean) => {
    if (ok && pending?.hash) remember(pending.hash, fingerprint);
    pending?.resolve(ok);
    setPending(null);
  };
  return {
    async ask() {
      const hash = ownerKey ? await ownerHash(ownerKey) : null;
      if (hash && known(hash, fingerprint)) return true;
      return new Promise<boolean>((resolve) => setPending({ resolve, hash }));
    },
    dialog: (
      <ConfirmDialog
        open={pending !== null}
        title={t("outbox.consentTitle")}
        message={
          ownerKey?.startsWith("public:")
            ? t("outbox.consentMessagePublic")
            : t("outbox.consentMessage")
        }
        confirmLabel={t("outbox.consentAccept")}
        confirmVariant="default"
        onConfirm={() => answer(true)}
        onCancel={() => answer(false)}
      />
    ),
  };
}

/** Message d'un refus de mise en file (formulaire d'app et page publique). */
export function outboxErrorMessage(err: unknown): string {
  if (!(err instanceof OutboxLimitError)) return t("outbox.storageError");
  if (err.code === "entries") return t("outbox.limitEntries");
  return err.code === "bytes" ? t("outbox.limitBytes") : t("outbox.limitPhotos");
}
