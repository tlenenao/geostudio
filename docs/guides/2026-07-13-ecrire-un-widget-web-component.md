# Écrire un widget Web Component pour GeoStudio

Un widget GeoStudio peut être écrit sans toucher au dépôt du shell : un
custom element standard (Web Component) + un manifeste JSON, hébergés où
vous voulez, activés par un administrateur de la plateforme depuis
`/admin/extensions`. Cette page prend pour exemple
[`examples/external-widget/`](https://github.com/tlenenao/geostudio/blob/main/examples/external-widget/), le widget de
référence utilisé par les tests de bout en bout du projet — copiez-le comme
point de départ.

## Partir du gabarit

[`examples/extension-template/`](https://github.com/tlenenao/geostudio/blob/main/examples/extension-template/)
est un gabarit minimal : une prop texte, une source de données, un événement `selected` et une action
`refresh`. Copiez-le, renommez l'id et le tag, puis suivez son `README.md`.

Vous écrivez un manifeste **v1** (voir plus bas). Le cœur le lit comme un **manifeste de composant v2**
(ADR 0042) par une fonction pure, sans migration. Voici ce que v2 en retient :

| v1 | v2 |
|---|---|
| `label` | `label.fr` et `label.en` (même texte) |
| `props` | `props` en JSON Schema (`additionalProperties: false`) |
| `events`, `actions` | `capabilities.events`/`actions`, sans payload typé |
| prop `dataSource` | `capabilities.data.sources: "one"` |
| `tag`, `moduleUrl`, `integrity`, `isolation`, `connectHosts`, `imgHosts`, `permissions` | `runtime` (`kind: "webComponent"`) |
| `sdkVersion` | `runtime.domContract` |

En v1, un composant tiers ne déclare ni effets, ni sélection, ni accessibilité. Le cœur lui attribue
donc `capabilities.effects: []`, une sélection désactivée et le rôle a11y `region`.

**Test de conformité.** Placez votre dossier sous `examples/` dans une copie du dépôt, puis lancez
`cd core && uv run pytest tests/test_extension_template_conformance.py`. Pour chaque
`examples/*/manifest.json`, le test vérifie six points :

- le manifeste est accepté par `POST /v1/extensions` ;
- il s'adapte en un manifeste v2 valide (par exemple, un nom d'événement en double est refusé) ;
- `integrity` est égal au condensat de `widget.js` ;
- le tag figure dans `customElements.define` ;
- chaque événement déclaré a un `CustomEvent` ;
- chaque action déclarée a une méthode.

Les quatre derniers points sont des contrôles textuels. Ils détectent un oubli, mais ne prouvent pas le
comportement du widget.

## Le manifeste

```json
{
  "id": "example.external-counter",
  "tag": "external-example-widget",
  "label": "Compteur externe (exemple)",
  "moduleUrl": "https://widgets.example.com/external-counter/widget.js",
  "props": [
    { "name": "initial", "type": "number", "label": "Valeur initiale", "default": 0 }
  ],
  "events": ["changed"],
  "actions": ["reset"],
  "defaultSize": { "w": 2, "h": 2 },
  "permissions": { "collections": "all" },
  "sdkVersion": 1,
  "integrity": "sha384-…",
  "connectHosts": ["https://api.example.org"],
  "imgHosts": ["https://cdn.example.org"]
}
```

> **Préversion (SDK v1).** Le SDK reste en préversion, mais le contrat DOM v1 ci-dessous
> (`sdkVersion: 1`) est **gelé** : il n'évolue plus que par ajouts (ADR 0031, voir
> « Sandbox et mode de confiance »). Un manifeste qui demande une `sdkVersion` que
> l'instance ne connaît pas est refusé (422). Types TypeScript du contrat : le paquet
> `@geostudio/sdk` (`sdk/` du dépôt), **non publié sur npm** (`"private": true`, décision du
> 2026-12-22) : installez-le depuis le dépôt (`npm pack` dans `sdk/`, puis
> `npm i -D ./geostudio-sdk-<version>.tgz`), ou copiez
> [`examples/external-widget/sdk.d.ts`](https://github.com/tlenenao/geostudio/blob/main/examples/external-widget/sdk.d.ts).

- `id` : identifiant unique de votre widget côté tenant (ex. `acme.gauge`) —
  c'est aussi le `widget` référencé dans les configs qui l'utilisent.
- `tag` : le nom du custom element (`customElements.define(tag, …)`).
- `props` : chaque entrée décrit un champ édité dans le panneau de props du
  builder. Quatre types supportés :
  - `string`, `number`, `boolean` : champ simple.
  - `dataSource` : un sélecteur de source de données du builder — la valeur
    transmise à votre widget est l'id d'une `DataSource`, pas directement un
    nom de collection.
- `events` : les noms de `CustomEvent` que votre widget peut émettre ;
  utilisables comme déclencheurs d'actions composées dans le builder.
- `actions` : les noms de méthodes publiques que votre widget expose ;
  utilisables comme cibles d'actions composées.
- `permissions.collections` : `"all"` ou une liste explicite de collections
  — limite les sources de données proposées dans le panneau de props
  (confort d'autorat) **et** est vérifiée côté serveur à l'enregistrement
  d'une config (une config qui route une prop `dataSource` de votre widget
  vers une collection hors de cette liste est rejetée, HTTP 400). Ce n'est
  **pas** une sandbox, voir « Le contrat de confiance ».
- `sdkVersion` : version du contrat DOM (`1` par défaut, gelé ; `2` ouvre le contrat v2, voir
  « Contrat DOM v2 : sélection et payloads typés »).
- `integrity` (**obligatoire** depuis la v0.4, SEC-09) : condensat SRI de votre module
  (`sha256-`, `sha384-` ou `sha512-` + base64 ; le condensat décodé doit faire 32, 48 ou
  64 octets selon l'algorithme, sinon l'enregistrement est refusé). Une extension
  enregistrée sans `integrity` avant la v0.4 continue de se charger mais ne peut plus
  être réactivée ni modifiée sans en recevoir un (voir le `CHANGELOG`). Le navigateur refuse
  d'exécuter un fichier dont le condensat diffère : un fichier remplacé chez
  votre hébergeur ne s'exécute plus. Calcul :
  `openssl dgst -sha384 -binary widget.js | openssl base64 -A`. Le serveur doit
  alors envoyer `Access-Control-Allow-Origin` (le module est chargé en
  `crossorigin="anonymous"`). **Re-calculez-le à chaque publication** : un
  `integrity` périmé rend le widget indisponible.
- `connectHosts` / `imgHosts` (facultatifs) : origines `https://hôte[:port]`
  (sans chemin ni joker) ajoutées à `connect-src` / `img-src` de la CSP de
  l'instance pour les extensions **activées**. Sans déclaration, la CSP
  bloque vos `fetch` et vos images vers un autre domaine ; l'origine du
  module, elle, n'est autorisée que pour le script.

## Le contrat DOM

GeoStudio monte votre élément puis lui assigne, comme **propriétés DOM**
(jamais comme attributs sérialisés en chaîne) :

- `props` : l'objet de props tel que configuré dans le builder.
- `data` : l'état de la source de données référencée par `props.dataSourceId`
  (`{ loading, error, records, total, stale }` en sandbox) ; `undefined` sans source. Ce n'est
  **pas** le contexte de l'app.
- `user` : l'utilisateur courant (`{ name }`).
- `navigate` : une fonction de navigation entre pages de l'app.
- `variables` (v1) : les variables d'app courantes (`{ nom: valeur }`), en lecture.
- `theme` (v1) : le thème de l'app ; `mode` (v1) : `"edit"`, `"preview"` ou
  `"runtime"` ; `breakpoint` (v1) : `"sm"`, `"md"`… ; `sdkVersion` (v1) : `1`.

Deux méthodes d'écriture (v1) sont aussi posées sur l'élément :

- `setVariable(name, value)` : écrit une variable d'app **existante** (un nom
  inconnu est ignoré, avec un avertissement console).
- `setFilter(sourceId, query)` : pose le filtre d'une source de données de
  l'app (déclenche le recalcul des widgets liés).

Les deux sont **inertes en mode `edit`** (le builder n'est pas un runtime).

L'événement `gs:ready` (`CustomEvent`, `detail.sdkVersion`) est émis une seule
fois sur votre élément quand toutes ces propriétés sont posées ; écoutez-le
dans `connectedCallback` si votre rendu dépend d'elles.

```js
set props(value) {
  this._props = value || {};
  // ré-affiche votre widget avec les nouvelles props
  this._render();
}
```

Pour émettre un événement déclaré dans `events` :

```js
this.dispatchEvent(new CustomEvent("changed", { detail: { count: this._count } }));
```

Pour exposer une action déclarée dans `actions`, définissez simplement une
méthode publique du même nom sur votre élément — GeoStudio l'invoque
directement quand un message composé la cible :

```js
reset() {
  this._count = Number(this._props?.initial ?? 0);
  this._render();
}
```

## Contrat DOM v2 : sélection et payloads typés

Préversion (P08, ADR 0042 § 8). Le contrat v1 reste gelé et servi tel quel ; un manifeste
`"sdkVersion": 2` reçoit le contrat v2, qui ajoute à v1 (types : `GeoStudioWidgetElementV2` de
`examples/external-widget/sdk.d.ts`) :

- `crossFilter` : le filtrage croisé courant de l'app, `{ jeuDeDonnées: { émetteur: { field, value,
  originSourceId } } }` (`{}` si le widget ne le consomme pas) ;
- `setSelection(datasetId, field, value)` : pose la sélection de **votre** widget sur un jeu de
  données (`value` = chaîne, liste de chaînes ou `{ from, to }`) ; `clearSelection(datasetId)` la retire.
  Inertes en mode `edit` ; une valeur d'une autre forme est ignorée.

Ces capacités se déclarent dans `capabilities` (refusé avec `sdkVersion: 1`, HTTP 422) :

```json
"sdkVersion": 2,
"capabilities": {
  "selection": { "emits": true, "consumes": true },
  "eventPayloads": {
    "changed": {
      "type": "object",
      "properties": { "count": { "type": "integer" } },
      "required": ["count"],
      "additionalProperties": false
    }
  },
  "actionPayloads": {}
}
```

- `selection` absente = `{ "emits": false, "consumes": false }` (fermé par défaut).
- `eventPayloads`/`actionPayloads` : schéma du payload d'un événement ou d'une action **déclarés**
  (sous-ensemble plat : objet, propriétés `string`/`number`/`integer`/`boolean`,
  `additionalProperties: false`). L'hôte ignore un payload non conforme ; un nom sans schéma reste libre.
- En sandbox, le pont négocie le protocole `postMessage` v2 (enveloppe `gs: 2`) ; rien à faire de votre
  côté.

## Le thème : le contrat `--gs-*`

GeoStudio pose des variables CSS `--gs-*` sur un ancêtre de votre widget : le look choisi par
l'utilisateur (ou la marque de son tenant), l'ambiance claire/sombre, puis le thème de l'app sur la
toile. Elles s'héritent à travers un shadow DOM (les propriétés personnalisées traversent la
frontière) ; en sandbox, le pont les repose sur le `:root` de l'iframe. Un fond explicite reste à
votre charge. Consommez-les directement, rien à initialiser, **sans valeur de repli codée en dur** :
une couleur de repli ne suivrait ni le look, ni le mode sombre, ni la marque du tenant.

```js
span.style.color = "var(--gs-text)";
button.style.cssText =
  "background:var(--gs-accent);color:var(--gs-on-accent);border-radius:var(--gs-radius-md)";
```

**Variables stables** (contrat versionné avec le contrat DOM, `sdkVersion` 1). La liste fait foi
dans `SANDBOX_CSS_VARS` (`shell/src/builder/sandbox/protocol.ts`) ; un test vérifie que ce guide la
reprend en entier.

| Famille | Variables |
|---|---|
| Surfaces | `--gs-background`, `--gs-surface`, `--gs-raised`, `--gs-sunken` |
| Texte | `--gs-ink`, `--gs-ink-2`, `--gs-ink-3` |
| Filets et contrôles | `--gs-rule`, `--gs-rule-2`, `--gs-control` |
| Accent | `--gs-accent`, `--gs-accent-soft`, `--gs-accent-ink`, `--gs-on-accent`, `--gs-focus` |
| États | `--gs-ok`, `--gs-ok-soft`, `--gs-warn`, `--gs-warn-soft`, `--gs-danger`, `--gs-danger-soft`, `--gs-on-danger`, `--gs-ai`, `--gs-ai-soft` |
| Thème d'app (alias) | `--gs-primary`, `--gs-text`, `--gs-muted`, `--gs-border` |
| Rayons | `--gs-radius-sm`, `--gs-radius-md`, `--gs-radius-lg`, `--gs-radius-pill` |
| Ombres | `--gs-shadow-sm`, `--gs-shadow-md`, `--gs-shadow-lg` |
| Polices | `--gs-font-ui`, `--gs-font-display`, `--gs-font-mono` |
| Forme du thème d'app | `--gs-font`, `--gs-radius`, `--gs-space` |
| Dépréciés | `--gs-color-primary`, `--gs-color-background`, `--gs-color-surface`, `--gs-color-text`, `--gs-color-muted`, `--gs-color-border` |

Sur la toile d'une app, `--gs-primary`, `--gs-background`, `--gs-surface`, `--gs-text`,
`--gs-muted` et `--gs-border` portent les couleurs choisies par l'auteur de l'app ; ailleurs, celles
du look. Les `--gs-color-*` sont des alias dépréciés de ces six noms : toujours posés (aucune rupture
en v1), à remplacer par les noms sémantiques.

**Garanties.** Dans le contrat v1, une variable de la liste est toujours définie, garde son sens
(une couleur reste une couleur, une ombre une ombre) et n'est jamais retirée ; seules ses valeurs
changent avec le look, l'ambiance et la marque. Une couleur de premier plan (`--gs-ink*`,
`--gs-accent`, `--gs-danger`…) respecte un contraste AA de 4,5:1 sur les quatre surfaces, et
`--gs-on-accent`/`--gs-on-danger` sur leur fond. Tout ajout est additif ; un retrait ou un
changement de sens ouvre un contrat v2 (`sdkVersion: 2`). **Hors contrat** : tout autre `--gs-*`
(échelles typographiques, durées, densité, couche composant comme `--gs-button-radius`, couleurs de
carte), qui peut changer sans préavis, et les primitives de palette, qui n'existent pas côté
navigateur.

## Hébergement et CORS

Votre module JS est chargé par une balise `<script type="module" crossorigin>` munie de son
`integrity`, toujours **cross-origin** (votre domaine, pas celui du shell). En sandbox, le chargement
se fait depuis une origine opaque (`Origin: null`) : votre serveur doit répondre
`Access-Control-Allow-Origin: *` (recommandé ; `Access-Control-Allow-Origin: null` fonctionne aussi, mais
une origine précise comme celle du shell ne convient pas). Sans cet en-tête, le chargement
échoue et GeoStudio affiche un placeholder « Extension indisponible ».

## Sandbox et mode de confiance

Votre widget s'exécute par défaut dans une iframe isolée (`<iframe sandbox="allow-scripts">`, origine
opaque) : il reçoit exactement le contrat DOM v1 (`props`, `data`, `user`, `navigate`, `variables`,
`theme`, `mode`, `breakpoint`, `sdkVersion`, `setVariable`, `setFilter`, événement `gs:ready`), mais n'a
accès ni au DOM de la page, ni au stockage, ni aux cookies, ni à l'API GeoStudio (aucun jeton ne lui est
transmis). Ce contrat est **gelé** : il ne perdra aucune propriété avant une v2 annoncée, et un test
vérifie que l'hôte in-DOM, le pont de sandbox et `examples/external-widget/sdk.d.ts` restent identiques
(ADR 0031).

Ce qui change pour vous en sandbox :

- **Réseau.** Pour appeler un service externe, déclarez son origine dans `connectHosts` ; pour une image
  distante, dans `imgHosts` (sinon `connect-src 'none'`, images `data:`/`blob:` seulement).
- **Données.** `data` ne contient que `loading`, `error`, `records`, `total` et `stale` (pas `lake` ni
  `hasGeometry`, qui existent seulement en mode de confiance).
- **Canal.** Vos événements (`events`) et actions (`actions`) passent par `postMessage` : leur charge
  utile doit être sérialisable en JSON. `setVariable` est refusé pour une variable non déclarée ou d'un
  type incompatible ; `setVariable`, `setFilter` et vos événements sont limités à 10 par seconde (le
  surplus est ignoré) et un appel à valeur égale à l'état courant est sans effet.
- **Intégrité.** Le SRI (`integrity`) est obligatoire à l'enregistrement. Seules les extensions
  enregistrées avant cette règle peuvent encore ne pas en avoir ; elles sont chargées sans vérification.
- **Hébergement.** `Access-Control-Allow-Origin: *` (voir ci-dessus).
- **Pas de popups ni de formulaires** dans la frame.

La sandbox protège le jeton, le DOM et l'API du shell. Elle n'empêche pas un module hostile
de faire fuir les données qu'il reçoit (par exemple en naviguant sa propre frame) : ces données sont
bornées par vos droits et par `permissions.collections`, qui reste **un garde-fou de configuration** (il
empêche d'*enregistrer* une config qui route vers votre widget une source hors de la liste ; une valeur
liée par expression est refusée) et non une frontière de sécurité. Seules l'intégrité et la confiance
accordée à l'hébergeur protègent contre un code substitué.

Le mode in-DOM (`"isolation": "trusted"`) n'est accordé que pour une origine que l'**opérateur** de
l'instance a inscrite dans `CORE_EXTENSIONS_TRUSTED_ORIGINS` (sinon 422 à l'enregistrement, et retour
immédiat en sandbox si la confiance est retirée). Une extension de confiance s'exécute avec la session de
l'utilisateur et appelle l'API en son nom : réservez ce mode à du code que vous maîtrisez. Une extension
sans champ `isolation` est traitée comme isolée.

## Activation

> Tester en local : le cœur n'accepte qu'une `moduleUrl` HTTPS. Servez
> `widget.js` derrière un certificat de confiance (mkcert, tunnel HTTPS) ou
> enregistrez-le sur une instance de test publiée ; le module doit aussi
> autoriser l'origine du shell (CORS) puisqu'il est chargé cross-origin.

Un administrateur enregistre votre extension depuis `/admin/extensions`
(« Importer un manifeste (JSON) » : collez le manifeste complet ; le bouton
« Modifier » d'une extension existante rouvre le même éditeur) ou via l'API du
cœur (`POST /v1/extensions`, `PATCH /v1/extensions/{id}`, payload = votre manifeste ; `moduleUrl` absolue en
**`https://`** obligatoirement — le cœur refuse toute autre URL en 422) puis
l'active/désactive depuis `/admin/extensions` dans le shell. Les extensions
s'affichent aussi sur les surfaces publiques (`/embed/:token`, `/sites/:slug`,
`/public/items/:pk`), dans le catalogue de l'instance par défaut. Une extension
désactivée disparaît de la palette et affiche un placeholder propre dans les
apps qui l'utilisaient déjà — pas de crash, pas de redéploiement du shell.
