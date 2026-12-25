// SPDX-License-Identifier: Apache-2.0
// REV-602 : le socle du rendu (WidgetHost, ActionBus, exprBindings) n'importe pas `cel-js` (42 Ko
// gzip), dont une app sans expression n'a pas besoin. `expr.ts` s'inscrit ici à son chargement ;
// `widgetsOnDemand.ts` garantit qu'il l'est avant le rendu d'une config qui porte une expression.
import type { ExprContext } from "./expr";

type Evaluate = (expr: string, ctx: ExprContext) => unknown;
let evaluator: Evaluate | undefined;

export function installEvaluator(evaluate: Evaluate): void {
  evaluator = evaluate;
}

export function evaluateExpression(expr: string, ctx: ExprContext): unknown {
  // Jamais `undefined` en silence : une condition ignorée afficherait ce qu'elle devait cacher.
  if (!evaluator) throw new Error(`expression engine not loaded, cannot evaluate "${expr}"`);
  return evaluator(expr, ctx);
}
