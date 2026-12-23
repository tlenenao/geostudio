// SPDX-License-Identifier: Apache-2.0
// F08 : installation de la PWA. Le navigateur émet `beforeinstallprompt` (Chromium) tôt, avant
// que le menu ne soit monté : l'événement est capturé dès le chargement du module, puis rejoué
// sur un geste de l'utilisateur. Safari/Firefox ne l'émettent pas : l'action n'est pas proposée.
import { useSyncExternalStore } from "react";

interface InstallPromptEvent extends Event {
  prompt(): Promise<void>;
}

let deferred: InstallPromptEvent | null = null;
const listeners = new Set<() => void>();
const notify = () => listeners.forEach((l) => l());

if (typeof window !== "undefined") {
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault(); // pas de mini-barre imposée : l'utilisateur choisit depuis son menu
    deferred = e as InstallPromptEvent;
    notify();
  });
  window.addEventListener("appinstalled", () => {
    deferred = null;
    notify();
  });
}

function subscribe(l: () => void) {
  listeners.add(l);
  return () => void listeners.delete(l);
}

/** `null` si l'installation n'est pas proposée ; sinon une fonction qui ouvre la boîte native. */
export function useInstallPrompt(): (() => void) | null {
  const event = useSyncExternalStore(subscribe, () => deferred);
  if (!event) return null;
  return () => {
    // Un événement ne se rejoue qu'une fois : consommé, l'action disparaît jusqu'au prochain.
    deferred = null;
    notify();
    void event.prompt().catch(() => undefined);
  };
}
