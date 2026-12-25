// SPDX-License-Identifier: Apache-2.0
import { useEffect, useRef } from "react";
import type * as maplibregl from "maplibre-gl";
import { t } from "../i18n";
import "../i18n/domains/map";
import { idsInBox, type MapSelection } from "./mapSelection";

/** En deçà, le geste est un clic (traité par le handler de couche), pas un rectangle. */
const MIN_DRAG_PX = 4;

type PointerEvent = {
  point: { x: number; y: number };
  points?: unknown[];
  originalEvent?: { button?: number; shiftKey?: boolean };
};

export function MapSelectionTool({
  map,
  selection,
  active,
  onActiveChange,
}: {
  map: maplibregl.Map;
  selection: MapSelection;
  active: boolean;
  onActiveChange: (active: boolean) => void;
}) {
  const rootRef = useRef<HTMLDivElement>(null);
  const selectionRef = useRef(selection);
  useEffect(() => {
    selectionRef.current = selection;
  });

  // Le zoom par boîte de MapLibre (Maj+glisser) supprime le clic qui suit un Maj+appui : il
  // rendrait Maj+clic muet.
  useEffect(() => {
    const boxZoom = map.boxZoom;
    if (!boxZoom?.isEnabled()) return;
    boxZoom.disable();
    return () => boxZoom.enable();
  }, [map]);

  // Échap vide la sélection, seulement depuis cette carte (plusieurs cartes par page).
  const clearable = active || selection.ids.length > 0;
  useEffect(() => {
    if (!clearable) return;
    const root = rootRef.current?.closest<HTMLElement>("[data-map-view]");
    if (!root) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key !== "Escape") return;
      onActiveChange(false);
      if (selectionRef.current.ids.length > 0) selectionRef.current.onChange([]);
    }
    root.addEventListener("keydown", onKeyDown);
    return () => root.removeEventListener("keydown", onKeyDown);
  }, [clearable, onActiveChange]);

  useEffect(() => {
    if (!active) return;
    const dragPan = map.dragPan;
    const wasEnabled = dragPan.isEnabled();
    dragPan.disable();
    const container = map.getCanvasContainer();
    const previousTouchAction = container.style.touchAction;
    container.style.touchAction = "none";
    const canvas = map.getCanvas();
    const previousCursor = canvas.style.cursor;
    canvas.style.cursor = "crosshair";

    let start: { x: number; y: number; additive: boolean } | null = null;
    let last = { x: 0, y: 0 };
    let box: HTMLDivElement | null = null;
    const corners = (): [[number, number], [number, number]] => [
      [Math.min(start!.x, last.x), Math.min(start!.y, last.y)],
      [Math.max(start!.x, last.x), Math.max(start!.y, last.y)],
    ];
    function cancel() {
      start = null;
      box?.remove();
      box = null;
    }
    function onDown(e: PointerEvent) {
      cancel();
      // Deux doigts = zoom ; bouton droit = rotation.
      if ((e.points?.length ?? 1) > 1 || (e.originalEvent?.button ?? 0) !== 0) return;
      start = { ...pointOf(e), additive: Boolean(e.originalEvent?.shiftKey) };
      last = pointOf(e);
    }
    function onMove(e: PointerEvent) {
      if (!start) return;
      if ((e.points?.length ?? 1) > 1) return cancel();
      last = pointOf(e);
      const [[x0, y0], [x1, y1]] = corners();
      if (!box) {
        if (Math.max(x1 - x0, y1 - y0) < MIN_DRAG_PX) return;
        box = document.createElement("div");
        box.className = "maplibregl-boxzoom"; // style livré avec MapLibre
        map.getContainer().appendChild(box);
      }
      box.style.transform = `translate(${x0}px,${y0}px)`;
      box.style.width = `${x1 - x0}px`;
      box.style.height = `${y1 - y0}px`;
    }
    // Sur `window` : le relâchement hors du canvas termine aussi le geste.
    function onUp() {
      if (!start || !box) return cancel();
      const { additive } = start;
      const area = corners();
      cancel();
      const { layerId, pkColumn, ids, onChange } = selectionRef.current;
      const found = idsInBox(map, layerId, pkColumn, area);
      onChange(additive ? [...new Set([...ids, ...found])] : found);
    }
    const events = [
      ["mousedown", onDown],
      ["touchstart", onDown],
      ["mousemove", onMove],
      ["touchmove", onMove],
    ] as const;
    for (const [name, handler] of events) map.on(name, handler as never);
    window.addEventListener("mouseup", onUp);
    window.addEventListener("touchend", onUp);
    window.addEventListener("touchcancel", cancel);
    return () => {
      cancel();
      for (const [name, handler] of events) map.off(name, handler as never);
      window.removeEventListener("mouseup", onUp);
      window.removeEventListener("touchend", onUp);
      window.removeEventListener("touchcancel", cancel);
      if (wasEnabled) dragPan.enable();
      container.style.touchAction = previousTouchAction;
      canvas.style.cursor = previousCursor;
    };
  }, [map, active]);

  const buttonCls =
    "min-h-6 min-w-6 rounded border border-rule px-2 py-1 pointer-coarse:min-h-11 pointer-coarse:min-w-11";
  return (
    <div
      ref={rootRef}
      className="flex flex-wrap items-center gap-1 rounded-md bg-surface/90 p-2 text-xs text-ink shadow"
    >
      <button
        type="button"
        className={buttonCls}
        aria-pressed={active}
        onClick={() => onActiveChange(!active)}
      >
        {t("mapSelection.boxButton")}
      </button>
      {selection.ids.length > 0 && (
        <button type="button" className={buttonCls} onClick={() => selection.onChange([])}>
          {t("mapSelection.clearButton")}
        </button>
      )}
      <span role="status">
        {selection.ids.length > 0 && t("mapSelection.count", { count: selection.ids.length })}
      </span>
    </div>
  );
}

function pointOf(e: PointerEvent): { x: number; y: number } {
  return { x: e.point.x, y: e.point.y };
}
