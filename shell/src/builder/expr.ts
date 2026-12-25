// SPDX-License-Identifier: Apache-2.0
import { evaluate, parse } from "cel-js";
import type { AnalyticsContextState } from "./AnalyticsContext";
import { installEvaluator } from "./exprEvaluator";

export type ExprContext = {
  vars: Record<string, unknown>;
  record?: Record<string, unknown>;
  user: { name: string };
  ctx?: AnalyticsContextState;
};

export function evaluateExpression(expr: string, ctx: ExprContext): unknown {
  try {
    return evaluate(expr, ctx);
  } catch (err) {
    // i18n-ok: journal développeur, jamais affiché
    console.warn(`evaluateExpression: "${expr}" a échoué`, err);
    return undefined;
  }
}

export function validateExpression(expr: string): string | null {
  const result = parse(expr);
  if (result.isSuccess) return null;
  return result.errors.join("; ");
}

installEvaluator(evaluateExpression);
