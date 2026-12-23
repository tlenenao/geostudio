// SPDX-License-Identifier: Apache-2.0
// Découpe d'un flux text/event-stream (copilote, notifications). Sous-ensemble WHATWG utile :
// fins de ligne `\r\n` ou `\n`, `champ:` avec ou sans espace, `data` sur plusieurs lignes
// (jointes par `\n`), commentaires `:` ignorés. Pas de `\r` seul ni de `id`/`retry`.

export type SseEvent = { event: string; data: string };

/** Événements complets du tampon, et le reste (événement pas encore terminé). Un `\r` final
 * reste dans le reste : le `\n` du morceau suivant complète la fin de ligne `\r\n`. */
export function takeSseEvents(buffer: string): { events: SseEvent[]; rest: string } {
  const blocks = buffer.replace(/\r\n/g, "\n").split("\n\n");
  const rest = blocks.pop() ?? "";
  const events: SseEvent[] = [];
  for (const block of blocks) {
    let event = "message";
    const data: string[] = [];
    for (const line of block.split("\n")) {
      if (line === "" || line.startsWith(":")) continue;
      const i = line.indexOf(":");
      const field = i < 0 ? line : line.slice(0, i);
      const raw = i < 0 ? "" : line.slice(i + 1);
      const value = raw.startsWith(" ") ? raw.slice(1) : raw;
      if (field === "event") event = value;
      else if (field === "data") data.push(value);
    }
    if (data.length > 0) events.push({ event, data: data.join("\n") });
  }
  return { events, rest };
}

/** Lit un corps `text/event-stream` jusqu'à sa fermeture (voie unique du temps réel, ADR 0026). */
export async function readSse(res: Response, onEvent: (e: SseEvent) => void): Promise<void> {
  if (!res.body) return;
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    const { events, rest } = takeSseEvents(buffer + value);
    buffer = rest;
    events.forEach(onEvent);
  }
}

const sleep = (ms: number) =>
  new Promise<void>((resolve) => {
    setTimeout(resolve, ms);
  });

/** Garde un flux ouvert : le cœur le ferme après ~55 s, on se reconnecte (1 s), avec attente
 * croissante après une erreur ; `alive()` (appelé à chaque événement) remet le compteur à zéro. */
export async function keepStreaming(
  open: (alive: () => void) => Promise<void>,
  signal: AbortSignal,
  wait: (ms: number) => Promise<void> = sleep,
): Promise<void> {
  let failures = 0;
  while (!signal.aborted) {
    try {
      await open(() => {
        failures = 0;
      });
      await wait(1_000);
    } catch {
      if (signal.aborted) return;
      failures += 1;
      await wait(Math.min(5_000 * 2 ** failures, 60_000));
    }
  }
}
