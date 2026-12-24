// SPDX-License-Identifier: Apache-2.0
// G4 (refonte UI, T16) : un `style={{ … }}` ne code jamais en dur une couleur, un rayon, une ombre
// ou une police : ces valeurs viennent des jetons --gs-* (classes Tailwind générées ou
// `var(--gs-*)`), sinon elles ignorent le look, l'ambiance, la marque du tenant et le thème d'app.
// Une valeur CALCULÉE (identifiant, appel, gabarit avec expression) n'est pas visée : géométrie,
// couleur de donnée, valeur d'auteur relèvent du code, pas d'un littéral. Les branches d'un ternaire
// ou d'un `??`/`||` sont examinées une à une. Exception motivée : `// eslint-disable-next-line
// geostudio/no-literal-style -- <raison>` sur la ligne (description obligatoire, cf. message).
// Limite connue : un objet de style nommé hors du JSX (`style={S}`) n'est pas suivi.
const WATCHED =
  /^(color|background(Color|Image)?|border(Top|Right|Bottom|Left|Block|Inline)?(Start|End)?(Color)?|borderRadius|border(Top|Bottom)(Left|Right)Radius|border(Start|End)(Start|End)Radius|outline(Color)?|boxShadow|textShadow|fontFamily|font|fill|stroke|caretColor|accentColor|textDecorationColor|columnRuleColor|transition(Duration|TimingFunction)?|animation(Duration|TimingFunction)?)$/;
// Mots-clés neutres : ne codent ni une couleur, ni une forme de look.
const NEUTRAL = /^(inherit|initial|unset|revert|transparent|currentcolor|none|0|0px)$/i;
const COLORISH = /#[0-9a-f]{3,8}\b|\b(rgba?|hsla?|oklch|oklab|lab|lch|color-mix)\(/i;

function literalStrings(node) {
  if (!node) return [];
  switch (node.type) {
    case "Literal":
      return typeof node.value === "string" || typeof node.value === "number"
        ? [{ node, text: String(node.value) }]
        : [];
    case "TemplateLiteral":
      return node.expressions.length === 0
        ? [{ node, text: node.quasis.map((q) => q.value.cooked).join("") }]
        : node.quasis
            .filter((q) => COLORISH.test(q.value.cooked))
            .map((q) => ({ node, text: q.value.cooked, partial: true }));
    case "ConditionalExpression":
      return [...literalStrings(node.consequent), ...literalStrings(node.alternate)];
    case "LogicalExpression":
      return [...literalStrings(node.left), ...literalStrings(node.right)];
    case "TSAsExpression":
    case "TSSatisfiesExpression":
      return literalStrings(node.expression);
    default:
      return [];
  }
}

function keyName(prop) {
  if (prop.computed) return null;
  if (prop.key.type === "Identifier") return prop.key.name;
  if (prop.key.type === "Literal") return String(prop.key.value);
  return null;
}

// Valeur sûre : un jeton (`var(--gs-…)`) seul ou dans une composition (`1px solid var(--gs-rule)`)
// qui ne contient aucune couleur littérale.
const isTokenised = (text) => /var\(--gs-/.test(text) && !COLORISH.test(text);

export default {
  meta: {
    type: "problem",
    schema: [],
    messages: {
      literal:
        "Style en ligne « {{key}}: {{value}} » codé en dur : utiliser un jeton --gs-* (classe " +
        "Tailwind générée ou var(--gs-*)), ou motiver l'exception par " +
        "`// eslint-disable-next-line geostudio/no-literal-style -- <raison>` (G4, T16).",
    },
  },
  create(context) {
    return {
      JSXAttribute(attr) {
        if (attr.name.type !== "JSXIdentifier" || attr.name.name !== "style") return;
        const expr = attr.value?.type === "JSXExpressionContainer" ? attr.value.expression : null;
        if (!expr || expr.type !== "ObjectExpression") return;
        for (const prop of expr.properties) {
          if (prop.type !== "Property") continue;
          const key = keyName(prop);
          if (key === null) continue;
          const watched = WATCHED.test(key);
          for (const { node, text, partial } of literalStrings(prop.value)) {
            const bad = watched
              ? partial || (!NEUTRAL.test(text.trim()) && !isTokenised(text))
              : COLORISH.test(text);
            if (bad) context.report({ node, messageId: "literal", data: { key, value: text } });
          }
        }
      },
    };
  },
};
