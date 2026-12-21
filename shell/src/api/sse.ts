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
