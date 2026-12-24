# ADR 0043 — UI générative éphémère (voie C1) : sous-ensemble d'AppConfig rendu dans le chat

> **Amendement du 2026-12-24 (décision de Tanguy) : le traducteur A2UI est retiré.** `core/app/genui/a2ui.py`
> et le format `"a2ui"` de `compose_ui` n'existent plus (refus typé `unsupported_format`) ; OpenUI et JSON Forms
> sont conservés. Le texte ci-dessous reste le récit de la décision d'origine et n'est pas réécrit.

- Statut : **acceptée** (2026-12-22, Tanguy).
- Source : ADR 0040 (option C acceptée ; critère d'entrée n° 4 : rendu par `AppRenderer`, actions et données par
  les opérations existantes) ; issue #281 ; ADR 0042 (manifeste v2, capacité `effects`) ; règles 2 et 3 de
  `CLAUDE.md`.
- Décision déjà prise (rappelée, non rediscutée) : **format maison = sous-ensemble d'`AppConfig`**. Aucune
  dépendance OpenUI ni A2UI ; des traducteurs écrits par nous les convertissent *vers* ce format (§ 7).
- Références : `Refs #281`.

## Contexte

L'issue #281 distingue l'UI **persistante** (une app du builder) et l'UI **éphémère** : une réponse interactive
du copilote, non enregistrée par défaut, par exemple des KPI, un graphique et un tableau pour répondre à une
question. Le copilote sait déjà modifier une app par des opérations client. Il ne sait pas répondre par une
surface interactive. Cet ADR fixe le format, l'outil, le rendu, la conversion en application et le modèle
d'abus.

## Constat vérifié dans le code

- **Boucle du copilote.** `_run_turn` (`core/app/copilot/routes.py:349`) fait au plus `MAX_TOOL_ITERATIONS = 6`
  appels au fournisseur (l. 39). Un appel d'outil absent de l'allowlist serveur devient une **opération client**
  `ClientOp(op=tc.name, args=tc.arguments)` (l. 445-452), renvoyée telle quelle au shell : le cœur ne la valide
  pas, et un nom halluciné passe aussi. Les créations (`create_item`, `create_form_app`) reviennent en
  `confirmWrite`, signées par `sign_confirmation` (l. 453-464). Le jeton HMAC lie l'utilisateur, l'outil et
  `sha256(arguments)`, avec une échéance de 600 s (`core/app/copilot/confirm_token.py:20-51`).
- **Allowlist par surface.** `ALLOWED_MCP_TOOL_NAMES` (`core/app/copilot/tools_allowlist.py:14-26`). La surface
  `reader` n'expose que 4 outils de lecture (`routes.py:259-266`) ; `create` y ajoute les deux créations.
- **Outils MCP audités.** Tout outil enregistré par `instrument()` (`core/app/mcp/tools/harness.py:172`) laisse
  une ligne `audit_log` `mcp.tool_call` (acteur, outil, issue, origine copilote ou agent). L'identité est celle
  du jeton MCP de l'utilisateur (`resolve_actor`). `require_collection_read` (`core/app/mcp/tools/identity.py:103`)
  refuse une collection illisible ; `create_item` s'en sert déjà pour ses `bindings` (AUD-022,
  `core/app/mcp/tools/configs.py:271-272`).
- **Audit et bornes du tour.** `copilot.turn` est audité avec l'empreinte du message et la liste des outils serveur
  (`routes.py:529-546`) ; les opérations client n'y figurent pas. Bornes en place : `MAX_CONFIG_CHARS = 64_000`
  (l. 75), `MAX_TOOL_RESULT_CHARS` et une clôture à nonce des résultats d'outil (`_fence_tool_result`, l. 302).
  Débit : groupe `llm` à 120 requêtes/min sur `/mcp` et `/v1/copilot/turn` (`core/app/ratelimit/limiter.py:30,108`).
- **Rendu.** `AppRenderer({config, mode})` (`shell/src/builder/AppRenderer.tsx:88`) a trois modes ; `preview` n'est
  pas éditable (l. 111). Les données passent par `DataProvider` puis `ItemClient`, avec le jeton de l'utilisateur :
  chaque lecture traverse `can()` côté cœur.
- **Surfaces de chat.** `CopilotChat` est monté par six panneaux. Celui du lecteur (`ReaderCopilotDrawer.tsx:27-34`)
  passe `clientTools={[]}` et ignore les opérations. Celui du builder applique les opérations par `setDraft`
  (`CopilotPanel.tsx:70-78`, annulation SP-19). L'historique local ne garde que le message et le nombre
  d'opérations (`shell/src/lib/copilotHistory.ts:7,13`, 20 entrées).
- **Widgets à effet** (cf. ADR 0042) : `form` écrit des entités (`FormComponent.tsx:155-183`), `analysis` lance un
  traitement (`analysis.tsx:79`), `map` crée un item carte en édition (`mapWidget.tsx:85`). `richSection` assainit
  le Markdown (`richSection.tsx:45`) ; `hero` valide ses liens (`isSafeHref`, `hero.tsx:16`).

## Décision

### 1. Le document éphémère `EphemeralUi`

Un `AppConfig` (`BuilderConfig`) **restreint**, validé par le même modèle Pydantic plus des contraintes :

- `kind: "dashboard"`, **une seule page**, pas de `pages[].onEnter`, pas d'`itemId` ;
- au plus **12 widgets**, **4 sources de données** et 8 variables, sur 32 000 caractères JSON au plus (moitié de
  `MAX_CONFIG_CHARS`). Les mêmes bornes s'appliquent à une description étrangère **avant** traduction (§ 7) ;
- widgets admis : les natifs dont le manifeste v2 déclare `effects: []` (ADR 0042), plus les **extensions activées**
  du tenant qui figurent dans la liste blanche `compose_ui` (§ 2). Les natifs à effet (`form`, `analysis`, `map`)
  restent exclus ;
- chaque source de données référence une collection ou un dataset **existant et lisible** par l'utilisateur
  (`require_collection_read`) ; aucune URL externe ;
- `messages` (bus d'actions entre widgets du document) est admis : il reste local au rendu ;
- props validées par `widget_props_errors()` pour un natif, et par le modèle dérivé du manifeste pour une
  extension (`extension_props_model`, `core/app/configs/widget_props.py:352`). Les liaisons CEL `$expr` sont
  admises, comme dans une app (évaluation côté shell, sans effet).

### 2. L'outil `compose_ui`

- Outil **MCP en lecture** (sans `@write_tool`), enregistré par `instrument()` : il est donc audité
  (`mcp.tool_call`), soumis au débit `llm` et exécuté sous l'identité de l'utilisateur. Il est ajouté à
  `ALLOWED_MCP_TOOL_NAMES` ; les surfaces qui le reçoivent sont fixées par la table du § 2 bis.
- Entrée : `document` (format maison), ou `format: "openui" | "a2ui"` avec `source` (description étrangère,
  traduite au § 7).
- Il ne fait que **valider et normaliser** : il renvoie le document accepté ou les erreurs. Les erreurs sont
  réinjectées au LLM, qui peut corriger dans la limite des 6 itérations du tour.
- Le cœur transforme le résultat accepté en opération client réservée `renderEphemeralUi`. **Ce nom est
  interdit au LLM** : un appel d'outil du modèle portant ce nom est écarté, jamais relayé. Le shell n'affiche
  donc que des documents validés par le cœur. Il les revalide (types de widget) par défense en profondeur.
- **Liste blanche d'extensions** : un réglage du tenant (admin, `catalog.manage` ou privilège équivalent) liste les
  ids d'extension utilisables par `compose_ui`. Elle est vide par défaut : une extension activée n'est pas pour
  autant composable par le LLM.
- Une seule surface éphémère par tour.
- L'audit `copilot.turn` gagne `uiSha256` (empreinte du document rendu) et `extensionIds` (extensions présentes) :
  ce sont des ajouts au payload.

### 2 bis. Table d'autorisation par surface

Une table **dans le cœur** (`core/app/copilot/surfaces.py`, données seulement) liste **toutes** les surfaces du
`Literal` `surface` de `CopilotTurnRequest` (`core/app/copilot/routes.py:119-130` : `app_builder`, `sql_lab`,
`visual_query`, `visible_when`, `computed_column`, `action_condition`, `binding`, `create`, `map_editor`, `reader`) avec,
pour chacune, `compose_ui: bool`. Valeur par défaut : **activé** pour `reader` et `app_builder`, **désactivé** pour
les huit autres. Activer une surface revient à changer une valeur de la table et à ajouter son test (paramétré sur
la table), **sans nouveau code**. Un test vérifie que la table couvre exactement le `Literal` : une surface ajoutée
sans entrée fait échouer la CI. La même table pourra porter d'autres capacités par surface (lecture seule,
écritures confirmables), à la place de `_SURFACE_SERVER_TOOLS` (`routes.py:262`).

### 3. Rendu dans le chat (pas de second moteur)

`CopilotChat` rend le document par `<AppRenderer config={doc} mode="preview" />`, dans une carte de message
bornée en hauteur. Le runtime, les widgets et le chemin de données sont ceux d'une app. Une extension y est rendue
comme dans une app : par `SandboxHost`, dans l'iframe d'origine opaque de l'ADR 0031, sans exception ; le mode
`trusted` n'est **jamais** utilisé dans une surface éphémère. Le contenu n'est ni éditable ni enregistré tant que
l'utilisateur n'agit pas.

### 4. Actions et données

- Données : uniquement par les sources du document, lues par `ItemClient` avec le jeton de l'utilisateur. Un
  refus de `can()` s'affiche comme dans une app (widget en erreur), sans repli. Une extension ne reçoit que les
  sources incluses dans son `permissions.collections` ; sinon, le document est refusé à la validation.
- Aucun natif à effet. Une extension qui déclare un effet (`effects` non vide) ou des `connectHosts` n'est **pas
  montée d'office** : la carte affiche un emplacement « composant tiers : contacte <hôtes>, peut <effets> ». Le
  montage exige un clic, confirmé par un jeton signé du même type que `confirmWrite` (utilisateur, id
  d'extension, `uiSha256`, échéance de 600 s). Toute écriture dans GeoStudio passe, elle, par un outil d'écriture
  existant, donc par `confirmWrite`.

### 5. « Enregistrer comme application »

- Dans le builder (`app_builder`) : **« Insérer dans l'app »** applique le document par `setDraft`, en une seule
  étape annulable (SP-19). Rien n'est écrit en base avant l'enregistrement habituel.
- Dans le lecteur : **« Enregistrer comme application »** prépare un appel `create_item(kind="dashboard",
  config=…)`, avec la confirmation humaine et le jeton signé du chemin `confirmWrite` existant. La validation
  complète d'`AppConfig` se fait à l'écriture. La surface `reader` n'admet aujourd'hui que 4 outils de lecture
  (`routes.py:259-266`) : `create_item` lui est ajouté **pour la seule confirmation**, jamais comme outil proposé
  au LLM.

### 6. Modèle d'abus

| Menace | Parade |
|---|---|
| XSS par une prop | Mêmes widgets que les apps : Markdown assaini, liens validés, aucun HTML brut ; validation des props par le cœur |
| Texte du LLM injecté dans une extension | Une extension ne reçoit que des props **typées par le schéma de son manifeste** (JSON, jamais du HTML), via le protocole v1 ; elle s'exécute dans l'iframe opaque, sans jeton ni DOM du shell |
| Extension choisie par le LLM pour exfiltrer | Liste blanche du tenant (vide par défaut) ; données bornées par `permissions.collections` ; montage confirmé par un jeton signé si `connectHosts` ou `effects` sont déclarés ; CSP de la frame limitée aux `connectHosts` |
| Action non autorisée | Aucun natif à effet ; écriture uniquement par `confirmWrite` (HMAC et clic humain) ; lectures par `can()` |
| Opération client forgée | Nom réservé refusé au LLM ; le shell ne rend que ce que le cœur a émis, et revalide |
| Boucle ou coût | 6 itérations par tour, une surface par tour, débit `llm`, quota quotidien de jetons (`governance.py`) ; une extension sandboxée reste limitée à 10 écritures/s (`FRAME_WRITES_MAX_PER_SECOND`) |
| Charge énorme | 32 000 caractères, 12 widgets et profondeur bornée, appliqués avant toute traduction ; refus avant rendu |
| Description étrangère hostile | Traducteurs fermés par défaut : type de nœud inconnu = refus typé ; aucune URL, aucun script, aucun gestionnaire d'événement traduit ; tests fuzz |
| Injection de prompt par le contenu d'un dataset | Les données rendues sont lues par le shell et ne retournent pas au LLM ; les résultats d'outil restent sous clôture à nonce ; le pire cas est un document mal composé, sans effet |
| Traçabilité | Audit `mcp.tool_call` de `compose_ui`, `uiSha256` et `extensionIds` dans `copilot.turn`, audit de la confirmation de montage |

### 7. Interopérabilité : traducteurs OpenUI et A2UI

- **Interface** (cœur, `core/app/genui/`) : `translate(format, source) -> EphemeralUi | Refusal`. `Refusal` liste les
  nœuds non pris en charge (chemin, type, motif). La sortie est **toujours** revalidée par le validateur
  `EphemeralUi` du § 1 : un traducteur ne décide jamais seul de ce qui est admis.
- **Traducteurs écrits par nous** à partir des spécifications **publiques** d'OpenUI et d'A2UI : aucun SDK embarqué,
  aucune dépendance de production.
- **Spike préalable** (une tâche, consignée dans `docs/superpowers/specs/`) : licence de chaque spécification,
  maturité (version, date, stabilité annoncée), et **table exacte** des nœuds pris en charge → widget natif cible.
  Rien n'est présumé avant ce spike (piège 3 : le texte d'un plan sur une interface tierce est souvent faux).
- **Fermé par défaut** : un type de nœud absent de la table, une propriété inconnue, une liaison de données vers
  une URL, un gestionnaire d'événement ou de script = refus typé. Pas de traduction partielle silencieuse.
- **Limites** : taille d'entrée ≤ 32 000 caractères, profondeur ≤ 8, ≤ 12 nœuds de composant après traduction.
- **Tests** : table de cas par nœud, aller simple vers `EphemeralUi`, et fuzz (génération de propriétés
  aléatoires : aucune exception non typée, aucune sortie hors bornes, refus déterministe).

### 8. Cycle de vie et rétention

Le document vit dans l'état mémoire du chat. Il n'est **pas** persisté côté cœur (seules les empreintes vont dans
l'audit) ni dans l'historique local. Il disparaît à la fermeture du panneau. Le rejouer suppose de reposer la
question.

### 9. Accessibilité

La carte éphémère est une `region` étiquetée, annoncée par la zone `aria-live` du chat existant
(`CopilotChat.tsx:261`). Le focus reste dans le fil du chat ; la carte est atteignable au clavier, et chaque widget
garde son comportement a11y d'app. L'emplacement « composant tiers à confirmer » est un bouton nommé. Une spec E2E
ajoute la carte à `a11y-audit.spec.ts`.

## Conséquences

- Aucun nouveau modèle de document ni moteur : un validateur restreint, un outil MCP, une opération client
  réservée, deux traducteurs purs et un rendu `preview` de plus dans le chat.
- Contrat : un outil MCP ajouté. `/v1/copilot/*` est déjà monté `experimental()` (`core/app/bootstrap/wiring.py:163`,
  ADR 0030). Le réglage de liste blanche du tenant est une surface nouvelle, à inventorier.
- Dépendance à l'ADR 0042 pour la liste des widgets sans effet ; une liste fermée sert de repli.
- Preuves attendues : tests cœur (bornes, natif à effet refusé, collection illisible refusée, extension hors liste
  blanche refusée, nom réservé écarté, refus typé des traducteurs, fuzz) et E2E (question → carte → « Enregistrer »
  → confirmation → app créée ; extension à `connectHosts` montée seulement après confirmation).

## Décisions du 2026-12-22 (Tanguy)

- **Widgets composables : natifs sans effet et extensions activées**, seulement par la sandbox de l'ADR 0031, avec
  effets déclarés, montage confirmé par jeton signé et liste blanche du tenant (§ 2, 4 et 6).
- **Interopérabilité maintenant** : interface d'adaptation côté cœur et traducteurs OpenUI et A2UI écrits par nous
  depuis les spécifications publiques, précédés d'un spike (§ 7).
- **`compose_ui`** est un outil MCP en lecture, transformé par le cœur en opération client réservée (§ 2).
- **Bornes** : 12 widgets, 4 sources, 32 000 caractères et une page, aussi pour l'entrée étrangère (§ 1, 7).
- **Surfaces** : table d'autorisation par surface dans le cœur, `reader` et `app_builder` activées, les autres
  listées et désactivées (§ 2 bis).
- **Conversion** hors builder par `create_item` via `confirmWrite` (§ 5).
- **Aucune persistance** du document, seulement ses empreintes dans l'audit (§ 8).
- **Liste blanche d'extensions** vide par défaut, gérée par un administrateur du tenant (§ 2).


## Plan d'implémentation par couloirs

Trois couloirs en parallèle, communs aux ADR 0042, 0043 et 0044. Un fichier n'a qu'un couloir propriétaire ; un
autre couloir peut l'**importer**, jamais l'éditer.

- **A — release, CI, ops, API, sécurité (dont l'ADR 0044).** Possède `core/app/bootstrap/`,
  `core/app/api_contract.py`, `core/app/auth/`, `core/app/admin_tools/`, `core/app/pipelines/routes.py`
  (en-tête du déclencheur), `core/tests/test_openapi_contract.py`, `core/tests/fixtures/anonymous_operations.txt`,
  `core/api-breaking-accepted.txt`, `core/app/roles/guards.py` (`RequirePrivilege`), `core/tests/fixtures/route_privileges.txt`,
  `shell/src/api/ApiError.ts`, `shell/src/api/apiErrorMessage.ts` (parseur RFC 7807 typé), `scripts/`, `.github/`, `deploy/`. **Seul régénérateur** de `core/openapi.json`
  et `shell/src/api/generated/core-schema.d.ts` : un autre couloir qui change une route ou un modèle le signale à A.
- **B — manifeste v2, runtime des capacités, `compose_ui`, rendu éphémère.** Possède `core/app/extensions/`,
  `core/app/configs/` (`widget_registry.py`, `widget_props.py`, `builtin_widget_*.json`), `core/app/schemas_routes.py`,
  `core/app/copilot/`, `core/app/mcp/tools/` (dont `ui.py` de `compose_ui` et l'enregistrement dans `__init__.py`),
  `shell/src/builder/**` (registre, `AppRenderer`, `wc/`, `sandbox/`, `copilot/`), `shell/src/api/` hors `generated/`,
  et les tests vitest et pytest de ces zones.
- **C — interopérabilité, second renderer DOM, a11y, i18n, E2E et docs.** Possède `core/app/genui/` (traducteurs
  OpenUI et A2UI, interface d'adaptation, tests fuzz), `shell/src/renderers/dom/`, le bloc ESLint qui garde ce
  dossier dans `shell/eslint.config.js`, `shell/e2e/**` (dont `a11y-audit.spec.ts` et `mocks.ts`), `shell/src/i18n/**`,
  `shell/src/shell/routes.tsx` (route de dev de la parité), `docs/guides/`,
  `docs/revue/inventaire-fonctionnalites.jsonl` et le bilan régénéré.

Dépendances d'ordre :

1. B commite le schéma `ComponentManifest` et les 30 manifestes natifs ; C démarre alors le renderer DOM contre ce
   schéma.
2. B commite le validateur `EphemeralUi` ; C écrit ses traducteurs contre lui (la sortie est validée par B, jamais
   dupliquée).
3. C commite `core/app/genui/` ; B branche alors `compose_ui(format=…)` sur les traducteurs.
4. B commite le rendu éphémère ; C écrit les E2E et l'audit a11y de la carte.
5. A régénère le contrat après chaque changement de route ou de modèle de B (signal explicite), puis livre l'ADR 0044.

**Exception assumée, la seule** : la migration `RequirePrivilege` (ADR 0044, phase 3) et le branchement du parseur
d'erreurs (phase 4) éditent des `routes.py` et des points d'affichage d'erreur détenus par B ou C. A les traite **par
lots d'un module**, chaque lot dans un commit isolé, après avoir vérifié que le couloir propriétaire n'a pas de
changement en cours sur ce fichier (`git log`/`git status` du lot) ; en cas de conflit, le propriétaire passe en
premier et A rejoue son codemod, qui est mécanique.

Chaque couloir ajoute ses propres clés i18n en les transmettant à C, qui reste seul à éditer les catalogues.
`CHANGELOG.md` n'a qu'une entrée par couloir, à la clôture, écrite par A.
