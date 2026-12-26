// SPDX-License-Identifier: Apache-2.0
import type { ActionMessage } from "../api/types";
import type { ExprContext } from "./expr";
import { evaluateExpression } from "./exprEvaluator";
import { validatePayload, type PayloadSchema } from "./payloadSchema";

export type BusHandler = (payload?: unknown) => void;

// B07 (spec C0 § 6) : événements et actions déclarés par le manifeste d'un widget.
export type BusMessageDecl = { name: string; payload?: PayloadSchema | null };
export type BusCapabilities = { events: BusMessageDecl[]; actions: BusMessageDecl[] };

// Journal de développement, pas de l'UI : anglais, sans clé i18n.
function devWarn(message: string): void {
  if (import.meta.env.DEV) console.warn(`Action bus: ${message}`);
}

// Per-app event bus. Widgets emit events and register actions; the renderer
// wires config.messages so emitting an event invokes the target action(s).
// Keys join id + name with a space; ids are UUIDs / fixed literals (no spaces), so keys don't collide in practice.
export class ActionBus {
  private actions = new Map<string, BusHandler>();
  private wiring = new Map<string, ActionMessage[]>();
  private context: ExprContext = { vars: {}, user: { name: "" } };
  // Widget sans manifeste (variables `var:*`, exemples SDK en mock) : absent, donc non filtré.
  private capabilities = new Map<string, BusCapabilities>();

  declare(widgetId: string, caps: BusCapabilities): () => void {
    this.capabilities.set(widgetId, caps);
    return () => {
      if (this.capabilities.get(widgetId) === caps) this.capabilities.delete(widgetId);
    };
  }

  // `undefined` : rien de déclaré pour ce widget (pas de filtrage) ; `null` : nom non déclaré.
  private declared(
    widgetId: string,
    kind: keyof BusCapabilities,
    name: string,
  ): BusMessageDecl | null | undefined {
    const caps = this.capabilities.get(widgetId);
    if (!caps) return undefined;
    return caps[kind].find((d) => d.name === name) ?? null;
  }

  // Vrai si `name` peut passer : déclaré (ou widget sans manifeste) et payload conforme.
  private admits(widgetId: string, kind: keyof BusCapabilities, name: string, payload: unknown) {
    const decl = this.declared(widgetId, kind, name);
    if (decl === null) {
      devWarn(`"${widgetId} ${name}" is not declared in the widget manifest ${kind}`);
      return false;
    }
    if (!validatePayload(decl?.payload, payload)) {
      devWarn(`invalid payload for "${widgetId} ${name}", ignored`);
      return false;
    }
    return true;
  }

  private deliver(m: ActionMessage, payload: unknown, label: string): void {
    if (!this.admits(m.to, "actions", m.action, payload)) return;
    try {
      this.actions.get(`${m.to} ${m.action}`)?.(payload);
    } catch (err) {
      console.error(`Action bus: ${label}handler for "${m.to} ${m.action}" threw`, err);
    }
  }

  configure(messages: ActionMessage[]): void {
    this.wiring.clear();
    for (const m of messages) {
      const key = `${m.from} ${m.event}`;
      const list = this.wiring.get(key) ?? [];
      list.push(m);
      this.wiring.set(key, list);
    }
  }

  /** Un message part-il de cet événement ? Un widget peut taire une interface que rien n'écoute. */
  isWired(widgetId: string, event: string): boolean {
    return this.wiring.has(`${widgetId} ${event}`);
  }

  // Keeps the vars/user available to a message's `when` condition current.
  // Called by AppRenderer (Task 3) whenever live variables or the
  // authenticated user change.
  setContext(context: ExprContext): void {
    this.context = context;
  }

  register(widgetId: string, action: string, handler: BusHandler): () => void {
    if (this.declared(widgetId, "actions", action) === null) {
      devWarn(`action "${widgetId} ${action}" is not declared in the widget manifest, refused`);
      return () => {};
    }
    const key = `${widgetId} ${action}`;
    this.actions.set(key, handler);
    return () => {
      if (this.actions.get(key) === handler) this.actions.delete(key);
    };
  }

  emit(widgetId: string, event: string, payload?: unknown): void {
    if (!this.admits(widgetId, "events", event, payload)) return;
    const list = this.wiring.get(`${widgetId} ${event}`) ?? [];
    const record =
      payload && typeof payload === "object" ? (payload as Record<string, unknown>) : undefined;
    for (const m of list) {
      if (m.when && !evaluateExpression(m.when, { ...this.context, record })) continue;
      this.deliver(m, payload, "");
    }
  }

  // Dispatch a fixed list of messages (a page's onEnter) directly, bypassing the
  // wiring map. Each message carries its own static payload. Same when-evaluation
  // (no emitter record) and per-handler isolation as emit.
  dispatch(messages: ActionMessage[]): void {
    for (const m of messages) {
      if (m.when && !evaluateExpression(m.when, { ...this.context })) continue;
      this.deliver(m, m.payload, "onEnter ");
    }
  }
}
