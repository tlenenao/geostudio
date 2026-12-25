import js from "@eslint/js";
import tseslint from "typescript-eslint";
import reactHooks from "eslint-plugin-react-hooks";
import jsxA11y from "eslint-plugin-jsx-a11y";
import eslintConfigPrettier from "eslint-config-prettier";
import globals from "globals";
import panelTriggerAria from "./eslint-rules/panel-trigger-aria.mjs";
import labelNoAriaLabel from "./eslint-rules/label-no-aria-label.mjs";
import noHardcodedFrench from "./eslint-rules/no-hardcoded-french.mjs";
import noLiteralStyle from "./eslint-rules/no-literal-style.mjs";

// NOTE (SP-22 Task 3, continuation — Option A, décision Tanguy 2026-08-20) :
// le brief d'origine prescrivait `...tseslint.configs.recommendedTypeChecked`,
// qui active 26 règles de sûreté de type au-delà des deux que cette tâche
// vise (`no-floating-promises`/`no-misused-promises`) — 845 violations dont
// 89% hors périmètre. Resserré ici à `tseslint.configs.recommended` (base non
// type-checkée) + les deux règles de promesses ajoutées explicitement, qui
// nécessitent quand même `parserOptions.project` — d'où le bloc dédié
// ci-dessous, scopé à `src/**` + `vite.config.ts` (= exactement le
// `include` de tsconfig.json) pour ne pas produire de parse-errors sur les
// fichiers hors du projet TS (e2e/, scripts/, playwright.config.ts, etc. —
// ceux-là restent couverts par le bloc `tseslint.configs.recommended` global
// ci-dessus, non type-checké, donc sans avoir besoin d'un second bloc dédié).
// Détail complet : .superpowers/sdd/task-3-report.md, section « Continuation
// — narrowed config (Option A) ».
// Règles locales (shell/eslint-rules/*.mjs) : un seul objet plugin, ESLint refuse
// qu'un même nom de plugin soit redéfini par deux blocs.
const geostudio = {
  rules: {
    "panel-trigger-aria": panelTriggerAria,
    "label-no-aria-label": labelNoAriaLabel,
    "no-hardcoded-french": noHardcodedFrench,
    "no-literal-style": noLiteralStyle,
  },
};

// Q08 (CLAUDE.md règle 4) : frontières de couches du shell. `pages` est la couche haute
// (seuls shell/ et desktop/ la montent) ; `api` est le sas (ItemClient, règle 1) et
// n'importe aucune couche d'interface. builder ⇄ map reste mutuel (symbologie, MapView) :
// non gardé, découpage à faire avant de l'interdire. Les imports de type seuls restent
// permis (aucun couplage à l'exécution) ; les `import()` dynamiques ne sont pas vus.
function layerBoundary(layer, forbidden, exempt = []) {
  return {
    files: [`src/${layer}/**/*.{ts,tsx}`],
    // Les tests câblent plusieurs couches (intégration) : hors frontière, comme renderers/dom.
    ignores: ["**/*.test.{ts,tsx}", ...exempt],
    rules: {
      "@typescript-eslint/no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              regex: `^(?:(?:\\.\\./)+|@/)(?:${forbidden.join("|")})/`,
              allowTypeImports: true,
              message: `Frontière de couches : src/${layer}/ n'importe pas ${forbidden.join(", ")}.`,
            },
          ],
        },
      ],
    },
  };
}

export default tseslint.config(
  {
    ignores: [
      "dist",
      "dist-export",
      "dist-desktop",
      // Modèle du service worker (globals de SW + marqueurs d'injection) : testé par
      // src/offline/sw.test.ts, qui l'évalue tel qu'émis.
      "sw",
      "coverage",
      "src/api/generated",
      "test-results",
      "playwright-report",
    ],
  },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    // `_`-prefixé = convention déjà en usage dans le dépôt pour signaler un
    // paramètre délibérément inutilisé (ex. StaticItemClient.ts, ~83 méthodes
    // "unsupported" avec `(..._args: unknown[])`). `no-unused-vars` (activé
    // par `tseslint.configs.recommended`, pas seulement TypeChecked) ne
    // reconnaît pas cette convention sans configuration explicite — pur
    // ajustement de config, aucun changement de comportement.
    rules: {
      "@typescript-eslint/no-unused-vars": [
        "error",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_" },
      ],
    },
  },
  {
    // Fichiers Node hors du `tsconfig.json` (scripts CLI, serveur e2e
    // utilitaire) : `no-undef` (actif via `js.configs.recommended`) ne
    // connaît pas les globals Node (`process`/`console`/`URL`/...) sans
    // déclaration explicite.
    files: ["scripts/**/*.mjs", "e2e/external-widget-server.mjs"],
    languageOptions: { globals: globals.node },
  },
  {
    // Fixtures de widgets tiers servies telles quelles au navigateur (E2E),
    // et `env-config.template.js` (injecté tel quel dans `index.html`,
    // exécuté côté navigateur — `window.__GEOSTUDIO_ENV__ = ...`) : même
    // lacune que ci-dessus, mais côté globals navigateur
    // (`window`/`HTMLElement`/`document`/`customElements`/...). Idem pour le
    // pont de la sandbox des extensions (`public/sandbox/bridge.js`, D6).
    files: ["public/fixtures/**/*.js", "public/sandbox/**/*.js", "env-config.template.js"],
    languageOptions: { globals: globals.browser },
  },
  {
    files: ["src/**/*.{ts,tsx}", "vite.config.ts"],
    languageOptions: {
      parserOptions: {
        project: ["./tsconfig.json"],
        tsconfigRootDir: import.meta.dirname,
      },
    },
    plugins: { "react-hooks": reactHooks },
    rules: {
      // react-hooks 7 : `recommended` active aussi les règles du compilateur React
      // (set-state-in-effect, refs, purity, immutability — ~50 sites à réécrire).
      // On garde le périmètre de la v5 ; les règles du compilateur sont un chantier à part.
      "react-hooks/rules-of-hooks": "error",
      "react-hooks/exhaustive-deps": "warn",
      "@typescript-eslint/no-floating-promises": "error",
      "@typescript-eslint/no-misused-promises": "error",
      "no-restricted-syntax": [
        "error",
        {
          selector: "JSXAttribute[name.name='dangerouslySetInnerHTML']",
          message:
            "dangerouslySetInnerHTML interdit hors MarkdownView.tsx — passer par sanitizeMarkdown() d'abord.",
        },
        {
          // AUD-115 : locale et fuseau ne se nomment que dans lib/format.ts.
          selector: "Literal[value=/^(fr-FR|en-GB|en-US|Europe\\/Paris)$/]",
          message:
            "Locale/fuseau en dur interdit : passer par lib/format.ts (formatNumber, formatDateTime, numberFormat, dateFormat).",
        },
      ],
    },
  },
  {
    // P22.01 : tout appel au cœur passe par base.ts (fetchWithTimeout/authFetch :
    // timeout 15 s, CoreUnreachableError, ApiError RFC 7807). Exceptions
    // explicites : base.ts lui-même, PUT présignés S3 (hôte externe, sans jeton),
    // sidecar desktop, export statique (fichiers locaux), lien de partage public.
    files: ["src/**/*.{ts,tsx}"],
    ignores: [
      "**/*.test.{ts,tsx}",
      "src/api/base.ts",
      "src/api/domains/exportsIngestion.ts",
      "src/builder/widgets/form/fieldInputs.tsx",
      "src/shell/Tileset3DUploadButton.tsx",
      "src/desktop/DesktopItemClient.ts",
      "src/staticExport/entry.tsx",
      "src/pages/embed/resolveShareLink.ts",
    ],
    rules: {
      "no-restricted-globals": [
        "error",
        { name: "fetch", message: "Passer par base.request/authFetch (src/api/base.ts)." },
      ],
    },
  },
  {
    // lib/format.ts est le seul endroit autorisé à nommer locale et fuseau ; les tests aussi.
    files: ["src/lib/format.ts", "**/*.test.{ts,tsx}"],
    rules: {
      "no-restricted-syntax": [
        "error",
        {
          selector: "JSXAttribute[name.name='dangerouslySetInnerHTML']",
          message:
            "dangerouslySetInnerHTML interdit hors MarkdownView.tsx — passer par sanitizeMarkdown() d'abord.",
        },
      ],
    },
  },
  {
    // Deux consommateurs légitimes de sanitizeMarkdown() : le widget
    // RichSection et le popup de carte (SP-24). Tout autre fichier reste
    // interdit par la règle no-restricted-syntax ci-dessus.
    files: ["src/builder/widgets/MarkdownView.tsx", "src/map/MapPopup.tsx"],
    rules: { "no-restricted-syntax": "off" },
  },
  {
    // eslint-plugin-jsx-a11y (REV-178) — complément statique de l'audit
    // runtime axe-core (e2e/a11y-audit.spec.ts, échantillon de pages) :
    // ruleset recommandé du plugin, qui attrape des défauts structurels
    // (attributs ARIA invalides, `<img>` sans alt, gestionnaire de clic sans
    // équivalent clavier, …) sur TOUT fichier JSX du shell, pas seulement
    // les pages échantillonnées par la suite E2E. Scopé à `src/**/*.tsx`
    // (jamais `*.ts` sans JSX, ni `e2e/`/`scripts/`) — un `.tsx` sans aucun
    // élément concerné par une règle ne déclenche simplement rien.
    files: ["src/**/*.tsx"],
    ...jsxA11y.flatConfigs.recommended,
    rules: {
      ...jsxA11y.flatConfigs.recommended.rules,
      // `Input`/`Select` (shell/src/ui/kit/) sont des composants maison —
      // `Input` relaie ses props tel quel sur un `<input>` natif, `Select`
      // pose `aria-label` directement sur son déclencheur Radix
      // (`SelectPrimitive.Trigger`, un `<button>`) : les deux sont déjà
      // correctement nommés indépendamment du `<label>` qui les enveloppe
      // visuellement (ex. MetadataForm.tsx). Sans cette option, la règle ne
      // reconnaît que les éléments natifs et signale ces deux composants
      // comme des `<label>` orphelins alors qu'ils ne le sont pas.
      "jsx-a11y/label-has-associated-control": [
        "error",
        { assert: "either", controlComponents: ["Input", "Select"] },
      ],
    },
  },
  {
    // `no-explicit-any` (activé par `tseslint.configs.recommended`, hors
    // périmètre de cette tâche — cf. task-3-report.md, section
    // « Continuation ») déclenche 28 fois sur 4 fichiers `*.test.ts(x)`,
    // toujours sur le même idiome de mock (corps de requête MSW capturé en
    // `any` avant assertion, ou test-double `DataTransfer` indexé
    // dynamiquement). Corriger "pour de vrai" demanderait d'inventer un
    // type par forme de payload observée dans ~25 sites, dans un fichier de
    // test de 2000+ lignes pour la majorité d'entre eux — du travail de
    // typage réel plutôt que void/await/.catch(), donc hors périmètre au
    // même titre que les 26 règles déjà écartées avec `recommendedTypeChecked`.
    // Zéro risque de comportement (les annotations de type sont effacées à
    // la compilation) : carve-out documenté plutôt que remédiation.
    files: ["**/*.test.{ts,tsx}"],
    rules: { "@typescript-eslint/no-explicit-any": "off" },
  },
  {
    // Règles locales (shell/eslint-rules/*.mjs), testées par RuleTester.
    files: ["src/**/*.tsx"],
    ignores: ["**/*.test.tsx"],
    plugins: { geostudio },
    rules: {
      "geostudio/panel-trigger-aria": "error",
      "geostudio/label-no-aria-label": "error",
      "geostudio/no-literal-style": "error",
    },
  },
  {
    // C09 (ADR 0042 §7) : français codé en dur interdit dans tout src/ (ex-`lint:i18n`,
    // qui ne couvrait qu'une liste de dossiers : lib/, offline/, fichiers racine et
    // tout nouveau dossier échappaient). Catalogues, doublures de test et tests exclus.
    files: ["src/**/*.{ts,tsx}"],
    ignores: ["src/i18n/**", "src/test/**", "**/*.test.{ts,tsx}", "**/*.d.ts"],
    plugins: { geostudio },
    rules: { "geostudio/no-hardcoded-french": "error" },
  },
  {
    // ADR 0042 § 6 : frontière du renderer DOM sans framework. Ni React, ni React Query, ni
    // widgets/AppRenderer du builder ; aucun HTML interprété (le texte passe par textContent).
    files: ["src/renderers/dom/**/*.{ts,tsx}"],
    ignores: ["**/*.test.{ts,tsx}"],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            { group: ["react", "react-dom", "react/*", "react-dom/*", "@tanstack/*"] },
            {
              group: [
                "**/builder/widgets/*",
                "!**/builder/widgets/sanitizeMarkdown",
                "!**/builder/widgets/chartOption",
                "!**/builder/widgets/form",
                "**/builder/widgets/form/*",
                "!**/builder/widgets/form/formLogic",
              ],
              message:
                "Seuls sanitizeMarkdown, chartOption et form/formLogic (sans React) sont importables de builder/widgets.",
            },
            {
              // Le répertoire `form` lui-même (index React) reste interdit.
              regex: "builder/widgets/form(/index)?$",
              message: "form/index enregistre le widget React : importer form/formLogic.",
            },
            { group: ["**/builder/AppRenderer*"] },
          ],
        },
      ],
      "no-restricted-syntax": [
        "error",
        {
          selector: "MemberExpression[property.name=/^(innerHTML|outerHTML|insertAdjacentHTML)$/]",
          message: "HTML interprété interdit dans le renderer DOM : textContent seulement.",
        },
        {
          selector: "Literal[value=/^(fr-FR|en-GB|en-US|Europe\\/Paris)$/]",
          message: "Locale/fuseau en dur interdit : passer par lib/format.ts.",
        },
      ],
    },
  },
  // Dette connue : layers.ts nomme le fond de carte par défaut d'une MapConfig neuve.
  layerBoundary("api", ["builder", "map", "pages", "shell"], ["src/api/domains/layers.ts"]),
  layerBoundary("builder", ["pages"]),
  layerBoundary("map", ["pages", "shell"]),
  eslintConfigPrettier,
);
