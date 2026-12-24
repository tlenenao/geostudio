# ADR 0031 : SDK d'extensions ouvert aux tiers, sandbox iframe

- Statut : acceptée (v0.6), **remplacée en partie par l'ADR 0042** (2026-12-22) : le contrat DOM v1 et le protocole v1 restent gelés et servis jusqu'en 2.0, le manifeste de composant v2 coexiste — remplace la « frontière documentée » d'AUD-108 ; complète l'ADR 0013
- Décision produit : D6 (feuille de route 1.0, § 6) ; constats GEO-20, SEC-09, SHELL-10

## Contexte

Jusqu'à la 0.5, une extension était un custom element inséré dans le DOM du shell : même realm JS que le
jeton OIDC (mémoire), capable de détourner `fetch`. La 1.0 ouvre le SDK aux tiers (D6) : un auteur
inconnu ne doit rien obtenir de plus que ce que son widget affiche.

## Décision

1. **Sandbox par défaut.** Le widget tourne dans `<iframe sandbox="allow-scripts">`
   (`shell/public/sandbox/frame.html`), d'origine opaque : pas d'accès au DOM, au stockage, aux cookies
   ni au jeton du shell. Un pont (`shell/public/sandbox/bridge.js`) sert le **contrat DOM v1 inchangé**
   au-dessus de `postMessage` (protocole v1, `shell/src/builder/sandbox/protocol.ts`, hôte parent
   `shell/src/builder/sandbox/SandboxHost.tsx`) : une extension v1 existante fonctionne sans
   modification. Le pont refuse de s'exécuter si `window.origin !== "null"` (frame cadrée sans
   attribut `sandbox`).
2. **Réseau.** Le pont pose, avant le module, une CSP `meta` : `connect-src` limité aux `connectHosts`
   du manifeste (`'none'` par défaut), `img-src` à `data: blob:` + `imgHosts`, `script-src` limité à
   l'origine du module. Les données arrivent par le canal, déjà bornées par `permissions.collections`.
3. **Mode de confiance.** `isolation: "trusted"` (in-DOM) n'est accordé que si l'origine du module figure
   dans `CORE_EXTENSIONS_TRUSTED_ORIGINS`, réglage de l'**opérateur** ; l'admin d'un tenant ne peut pas
   l'élargir (422 `EXTENSION_TRUSTED_ORIGIN_NOT_ALLOWED`, `core/app/extensions/routes.py`). Confiance
   retirée = sandbox immédiate (isolation effective calculée à la lecture, `effective_isolation`).
   Une ligne sans `isolation` est lue comme sandbox. Le `script-src` de la CSP **du shell** n'admet que
   les origines des extensions trusted (`core/app/security/service.py`) ; les extensions isolées
   n'élargissent que la CSP de `/sandbox/` (ADR 0013 renvoie ici).
4. **Intégrité.** SRI obligatoire à la création et non effaçable à la modification (SEC-09, v0.4),
   dans les deux modes. Exception de lecture : les lignes historiques sans `integrity` restent lisibles ;
   le manifeste de frame accepte donc `FrameManifest.integrity: string | null`, et le pont ne pose
   l'attribut `integrity` que s'il est présent. Aucune garantie d'intégrité pour ces lignes.
5. **Gel.** Contrat DOM v1 et protocole v1 gelés (`shell/src/builder/wc/domContract.ts`, test de parité
   `domContract.test.tsx` : hôte in-DOM, pont, `examples/external-widget/sdk.d.ts`) ; props
   schématisées (descripteurs du manifeste → JSON Schema, validées à l'écriture).
6. **Hors périmètre 1.0.** Isolation de processus garantie (dépend du navigateur), quotas CPU/mémoire
   d'une extension, popups et formulaires dans la sandbox (`allow-popups`/`allow-forms` non accordés).

## Modèle de menace et déviations assumées

- **Hôte du module.** La frame a une origine opaque : le module est chargé avec `Origin: null`. L'hôte de
  l'auteur doit répondre `Access-Control-Allow-Origin: *` (recommandé) ou `null` ; une origine précise
  (celle du shell) ne convient pas. `*` est recommandé : `null` est aussi l'origine de toute autre page
  opaque, il n'apporte aucune restriction réelle et dépend d'un comportement moins documenté.
- **Aucun jeton, aucune URL authentifiée.** L'API du cœur n'est jamais exposée à la frame. Le message
  parent → frame est envoyé à la cible `"*"` (origine opaque) ; il ne porte que l'état du widget.
- **Liste blanche de `data`.** `SandboxHost.frameData` n'envoie que `loading`, `error`, `records`,
  `total`, `stale`, sans `lake` ni `hasGeometry` : **divergence** avec le mode trusted, qui reçoit l'état
  complet. À valider par Tanguy (ajout additif possible si un widget en a besoin).
- **Exfiltration par navigation.** La CSP de la frame (`connect-src`, `form-action 'none'`) n'empêche pas
  un module hostile de naviguer la frame vers une URL portant les données qu'il a reçues. Une frame
  renavigée recevrait de nouveau l'état à son prochain `hello`. La frontière protège le jeton, le DOM et
  l'API du shell ; elle ne protège pas la confidentialité des données **servies au widget**, bornées par
  `permissions.collections` et les droits de l'utilisateur.
- **Débit.** Côté parent, par instance : `setVariable`, `setFilter` et `event` sont limités à 10 par
  seconde (`FRAME_WRITES_MAX_PER_SECOND`), le surplus est ignoré ; un `setVariable`/`setFilter` à valeur
  égale à l'état courant est un court-circuit sans effet (coupe la boucle état → variable → état).
  `setVariable` exige une variable déclarée et un type compatible ; écritures inertes en mode `edit`.
- **`/sandbox/` sans `frame-ancestors 'self'`** (déviation de la tâche 15, à valider par Tanguy) : la frame
  est aussi cadrée par `/embed/` chez un tiers, et `frame-ancestors` vérifie tous les ancêtres.
  Compensation : en-tête CSP `sandbox allow-scripts` (origine opaque forcée même hors iframe,
  **ignorée en `report-only`**), refus d'exécution du pont hors origine opaque, et jamais de cookie ni
  de jeton servi sur ce chemin. Voir `core/app/security/traefik_render.py` (`_build_sandbox_csp`).
- **Helm : CSP de `/sandbox/` large.** Sans allowlist dynamique (pas de Traefik ni de volume
  `csp-dynamic-conf`), le snippet nginx (`deploy/helm/geostudio/templates/shell-headers.yaml`,
  `security-headers-sandbox.conf`) autorise `https:` en `script-src`, `connect-src` et `img-src` : seule
  la CSP `meta` posée par le pont borne chaque extension à ses hôtes déclarés. Le chart est par défaut en
  `report-only` (`config.CORE_CSP_MODE`), ce qui neutralise aussi l'en-tête `sandbox allow-scripts`.
  L'origine du shell y est dérivée d'`ingress.host` (défaut `localhost`) : sans `ingress.host` et avec un
  shell servi en **http** hors `localhost`, `bridge.js` est refusé en `enforce` (le pont ne démarre pas,
  placeholder « Extension indisponible ») ; servi en https, `https:` le couvre.

- **Thème et look (T11, 2026-12-24).** Les variables CSS ne traversent pas une iframe : l'hôte lit les
  valeurs résolues des variables `--gs-*` de la liste blanche `SANDBOX_CSS_VARS`
  (`shell/src/builder/sandbox/protocol.ts`) sur l'élément de l'iframe (thème de l'app, look, mode
  clair/sombre hérités) et les envoie dans `state.cssVars` (champ additif, protocole v1) ; le pont les pose
  sur `:root` par CSSOM (`style.setProperty`, que la CSP `style-src` ne filtre pas). Valeurs refusées si
  elles contiennent `; { } < > \ @`, `url(`, `/*` ou `expression`, ou dépassent 200 caractères. Un
  `MutationObserver` sur la racine du shell renvoie un `state` quand `data-theme`, `data-look`,
  `data-density`, `data-motion`, `class` ou `style` changent. Origine : seul le message dont
  `event.source` est le parent est accepté (l'origine opaque rend `event.origin` inutilisable).
  La liste est dupliquée dans `bridge.js` (comme la CSP) ; `bridge.test.ts` vérifie la parité.

- **Contrat CSS public du SDK (T12, 2026-12-24).** `SANDBOX_CSS_VARS` est **le** contrat des variables
  `--gs-*` garanties aux extensions, de confiance (héritées à travers le shadow DOM) comme isolées
  (relayées par le pont) : couleurs sémantiques (dont `--gs-on-accent`, `--gs-on-danger`, `--gs-focus`),
  rayons, ombres, polices, forme du thème d'app (`--gs-font`, `--gs-radius`, `--gs-space`) et, en alias
  dépréciés, les six `--gs-color-*` (la toile d'app pose désormais les noms sémantiques, T15). Versionné
  avec le contrat DOM (`sdkVersion` 1) : ajout seulement ; tout retrait ou changement de sens ouvre une v2.
  Tout autre `--gs-*` (typographie, mouvement, densité, couche composant, carte) est hors contrat. Liste,
  garanties et exemple : guide `docs/guides/2026-07-13-ecrire-un-widget-web-component.md`.
  `cssContract.test.ts` vérifie la parité avec `bridge.js` (ordre compris), que tout jeton de
  `resolved.json` est classé (contrat ou exclusion motivée) et que le guide cite chaque variable.

## Conséquences

- Rupture : les extensions existantes passent en sandbox (migration 0282) ; un widget qui lisait le DOM
  du shell doit être déclaré de confiance par l'opérateur.
- Le SDK reste en **préversion** (D5) ; seul le contrat DOM v1 et le protocole v1 sont gelés.
- Preuve : `shell/e2e/extension-sandbox.spec.ts` (falsification : la même sonde in-DOM atteint le shell).
