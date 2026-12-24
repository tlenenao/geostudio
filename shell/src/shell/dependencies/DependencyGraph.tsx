// SPDX-License-Identifier: Apache-2.0
// DEPS : graphe des dépendances en colonnes de profondeur (amont à gauche, item au centre, aval à
// droite). Nœuds = contrôles natifs : liens (items) ou boutons (collections, item courant ; un
// bouton épingle le surlignage de ses arêtes, aria-pressed) — jamais d'élément non interactif rendu
// focalisable (jsx-a11y/no-noninteractive-tabindex, ruleset recommandé actif). Tab les parcourt
// colonne par colonne, Entrée ouvre un item ; au focus, les arêtes du nœud sont surlignées et
// aria-describedby énonce ses voisins. Arêtes en SVG décoratif (aria-hidden) : la
// vue liste reste l'alternative textuelle complète. Pas de bibliothèque de graphe (spec § 10 Q11).
import { useId, useLayoutEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import type { DependencyReport } from "../../api/types";
import { Badge } from "../../ui/kit/Badge";
import { cn } from "../../lib/utils";
import { t } from "../../i18n";
import { nodeKey } from "./issueText";
import "../../i18n/domains/automation";

type Line = { from: string; to: string; x1: number; y1: number; x2: number; y2: number };

/** Colonnes triées par profondeur signée : amont < 0, item = 0, aval > 0 (plus court chemin sur
 *  les arêtes visibles ; un nœud sans arête visible — atteint via un objet masqué — va à ±1). */
export function columnsOf(report: DependencyReport): { depth: number; keys: string[] }[] {
  const uses = new Map<string, string[]>();
  const usedBy = new Map<string, string[]>();
  for (const e of report.edges) {
    const a = nodeKey(e.from);
    const b = nodeKey(e.to);
    uses.set(a, [...(uses.get(a) ?? []), b]);
    usedBy.set(b, [...(usedBy.get(b) ?? []), a]);
  }
  const root = nodeKey(report.target);
  const depth = new Map<string, number>([[root, 0]]);
  for (const [adj, sign] of [
    [uses, -1],
    [usedBy, 1],
  ] as const) {
    let frontier = [root];
    for (let d = 1; frontier.length > 0; d++) {
      const next: string[] = [];
      for (const k of frontier) {
        for (const n of adj.get(k) ?? []) {
          if (!depth.has(n)) {
            depth.set(n, sign * d);
            next.push(n);
          }
        }
      }
      frontier = next;
    }
  }
  for (const n of report.nodes) {
    if (!depth.has(nodeKey(n))) depth.set(nodeKey(n), n.direction === "upstream" ? -1 : 1);
  }
  const byDepth = new Map<number, string[]>();
  for (const [k, d] of depth) byDepth.set(d, [...(byDepth.get(d) ?? []), k]);
  return [...byDepth.entries()]
    .sort(([a], [b]) => a - b)
    .map(([d, keys]) => ({ depth: d, keys: keys.sort() }));
}

function columnLabel(depth: number): string {
  if (depth === 0) return t("deps.colTarget");
  return depth < 0 ? t("deps.colUpstream", { n: -depth }) : t("deps.colDownstream", { n: depth });
}

export function DependencyGraph({
  report,
  flagged,
}: {
  report: DependencyReport;
  flagged: Set<string>;
}) {
  const uid = useId();
  const box = useRef<HTMLDivElement>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [focused, setFocused] = useState<string | null>(null);
  const [pinned, setPinned] = useState<string | null>(null);
  const titles = new Map<string, string>([[nodeKey(report.target), report.target.title]]);
  for (const n of report.nodes) titles.set(nodeKey(n), n.title);
  const types = new Map<string, string>([[nodeKey(report.target), report.target.type]]);
  for (const n of report.nodes) types.set(nodeKey(n), n.type);
  const rootKey = nodeKey(report.target);

  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const measure = () => {
      const origin = el.getBoundingClientRect();
      const pos = new Map<string, DOMRect>();
      el.querySelectorAll<HTMLElement>("[data-node]").forEach((n) =>
        pos.set(n.dataset.node ?? "", n.getBoundingClientRect()),
      );
      setLines(
        report.edges.flatMap((e) => {
          const a = pos.get(nodeKey(e.from)); // consommateur, à droite
          const b = pos.get(nodeKey(e.to)); // dépendance, à gauche
          if (!a || !b) return [];
          return [
            {
              from: nodeKey(e.from),
              to: nodeKey(e.to),
              x1: a.left - origin.left,
              y1: a.top + a.height / 2 - origin.top,
              x2: b.right - origin.left,
              y2: b.top + b.height / 2 - origin.top,
            },
          ];
        }),
      );
    };
    measure();
    if (typeof ResizeObserver === "undefined") return; // jsdom (même garde qu'AppRenderer)
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, [report]);

  function description(k: string): string {
    const uses = report.edges
      .filter((e) => nodeKey(e.from) === k)
      .map((e) => titles.get(nodeKey(e.to)));
    const usedBy = report.edges
      .filter((e) => nodeKey(e.to) === k)
      .map((e) => titles.get(nodeKey(e.from)));
    return [
      uses.length ? t("deps.descUses", { list: uses.join(", ") }) : "",
      usedBy.length ? t("deps.descUsedBy", { list: usedBy.join(", ") }) : "",
      flagged.has(k) ? t("deps.flagged") : "",
    ]
      .filter(Boolean)
      .join(" ");
  }

  const chip = (k: string) =>
    cn(
      "inline-block rounded border px-2 py-1 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus",
      k === rootKey ? "border-accent font-semibold text-ink" : "border-rule text-accent",
    );

  return (
    <div ref={box} className="relative overflow-x-auto py-2">
      <svg aria-hidden="true" className="pointer-events-none absolute inset-0 h-full w-full">
        {lines.map((l) => {
          const hot = [focused, pinned].some((k) => k !== null && (l.from === k || l.to === k));
          return (
            <line
              key={`${l.from}>${l.to}`}
              x1={l.x1}
              y1={l.y1}
              x2={l.x2}
              y2={l.y2}
              className={hot ? "stroke-accent" : "stroke-rule"}
              strokeWidth={hot ? 2 : 1}
            />
          );
        })}
      </svg>
      <div className="relative flex gap-10">
        {columnsOf(report).map((col) => (
          <section
            key={col.depth}
            aria-labelledby={`${uid}deps-col-${col.depth}`}
            className="flex min-w-40 flex-col gap-2"
          >
            <h3 id={`${uid}deps-col-${col.depth}`} className="text-xs font-medium text-ink-2">
              {columnLabel(col.depth)}
            </h3>
            <ol className="flex flex-col gap-2">
              {col.keys.map((k) => {
                const descId = `${uid}deps-desc-${k.replace(/[^a-zA-Z0-9_-]/g, "_")}`;
                const [, id] = k.split(/:(.*)/s);
                return (
                  <li key={k} className="flex items-center gap-1">
                    {types.get(k) === "item" && k !== rootKey ? (
                      <Link
                        to={`/items/${id}`}
                        data-node={k}
                        aria-describedby={descId}
                        onFocus={() => setFocused(k)}
                        onBlur={() => setFocused(null)}
                        className={chip(k)}
                      >
                        {titles.get(k)}
                      </Link>
                    ) : (
                      <button
                        type="button"
                        data-node={k}
                        aria-describedby={descId}
                        aria-pressed={pinned === k}
                        onClick={() => setPinned((p) => (p === k ? null : k))}
                        onFocus={() => setFocused(k)}
                        onBlur={() => setFocused(null)}
                        className={chip(k)}
                      >
                        {titles.get(k)}
                      </button>
                    )}
                    <span id={descId} className="sr-only">
                      {description(k)}
                    </span>
                    {flagged.has(k) && (
                      <span aria-hidden="true">
                        <Badge variant="warn">!</Badge>
                      </span>
                    )}
                  </li>
                );
              })}
            </ol>
          </section>
        ))}
      </div>
    </div>
  );
}
