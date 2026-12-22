# ADR 0043 — UI générative éphémère (voie C1) : sous-ensemble d'AppConfig rendu dans le chat

- Statut : **proposée** (2026-12-22).
- Source : ADR 0040 (option C acceptée ; critère d'entrée n° 4 : rendu par `AppRenderer`, actions et données par
  les opérations existantes) ; issue #281 ; ADR 0042 (manifeste v2, capacité `effects`) ; règles 2 et 3 de
  `CLAUDE.md`.
- Décision déjà prise (rappelée, non rediscutée) : **format maison = sous-ensemble d'`AppConfig`**. Aucune
  dépendance OpenUI ni A2UI ; un adaptateur pourra traduire l'un d'eux *vers* ce format plus tard.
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

## Décision proposée

### 1. Le document éphémère `EphemeralUi`

Un `AppConfig` (`BuilderConfig`) **restreint**, validé par le même modèle Pydantic plus des contraintes :

- `kind: "dashboard"`, **une seule page**, pas de `pages[].onEnter`, pas d'`itemId` ;
- au plus **12 widgets**, **4 sources de données** et 8 variables, sur 32 000 caractères JSON au plus (moitié de
  `MAX_CONFIG_CHARS`) ;
- les widgets autorisés sont les natifs dont le manifeste v2 déclare `effects: []` (ADR 0042). Tant que l'ADR 0042
  n'est pas livrée, c'est une liste fermée dans le cœur, **sans** `form`, `analysis`, `map` ni extension ;
- chaque source de données référence une collection ou un dataset **existant et lisible** par l'utilisateur
  (`require_collection_read`) ; aucune URL externe ;
- `messages` (bus d'actions entre widgets du document) est admis : il reste local au rendu ;
- props validées par `widget_props_errors()`. Les liaisons CEL `$expr` sont admises, comme dans une app
  (évaluation côté shell, sans effet).

### 2. L'outil `compose_ui`

- Outil **MCP en lecture** (sans `@write_tool`), enregistré par `instrument()` : il est donc audité
  (`mcp.tool_call`), soumis au débit `llm` et exécuté sous l'identité de l'utilisateur. Il est ajouté à
  `ALLOWED_MCP_TOOL_NAMES` pour les surfaces `reader`, `app_builder` et `create`.
- Il ne fait que **valider et normaliser** : il renvoie le document accepté ou les erreurs. Les erreurs sont
  réinjectées au LLM, qui peut corriger dans la limite des 6 itérations du tour.
- Le cœur transforme le résultat accepté en opération client réservée `renderEphemeralUi`. **Ce nom est
  interdit au LLM** : un appel d'outil du modèle portant ce nom est écarté, jamais relayé. Le shell n'affiche
  donc que des documents validés par le cœur. Il les revalide (types de widget) par défense en profondeur.
- Une seule surface éphémère par tour.
- L'audit `copilot.turn` gagne `uiSha256` (empreinte du document rendu), un ajout au payload.

### 3. Rendu dans le chat (pas de second moteur)

`CopilotChat` rend le document par `<AppRenderer config={doc} mode="preview" />`, dans une carte de message
bornée en hauteur. Le runtime, les widgets et le chemin de données sont ceux d'une app. Le contenu n'est ni
éditable ni enregistré tant que l'utilisateur n'agit pas.

### 4. Actions et données

- Données : uniquement par les sources du document, lues par `ItemClient` avec le jeton de l'utilisateur. Un
  refus de `can()` s'affiche comme dans une app (widget en erreur), sans repli.
- Aucune action à effet dans le document (§ 1). Toute écriture passe par un outil d'écriture existant, donc par
  `confirmWrite` et son jeton signé : il n'y a pas de bouton « exécuter » dans une UI générée.

### 5. « Enregistrer comme application »

- Dans le builder (`app_builder`) : **« Insérer dans l'app »** applique le document par `setDraft`, en une seule
  étape annulable (SP-19). Rien n'est écrit en base avant l'enregistrement habituel.
- Partout ailleurs : **« Enregistrer comme application »** prépare un appel `create_item(kind="dashboard",
  config=…)`. La confirmation humaine et le jeton signé du chemin `confirmWrite` existant s'appliquent, et la
  validation complète d'`AppConfig` se fait à l'écriture.

### 6. Modèle d'abus

| Menace | Parade |
|---|---|
| XSS par une prop | Mêmes widgets que les apps : Markdown assaini, liens validés, aucun HTML brut ; validation des props par le cœur |
| Action non autorisée | Aucun widget à effet ; écriture uniquement par `confirmWrite` (HMAC et clic humain) ; lectures par `can()` |
| Opération client forgée | Nom réservé refusé au LLM ; le shell ne rend que ce que le cœur a émis, et revalide |
| Boucle ou coût | 6 itérations par tour, une surface par tour, débit `llm`, quota quotidien de jetons (`governance.py`) |
| Charge énorme | 32 000 caractères et 12 widgets ; refus avant rendu |
| Injection de prompt par le contenu d'un dataset | Les données rendues sont lues par le shell et ne retournent pas au LLM ; les résultats d'outil restent sous clôture à nonce ; le pire cas est un document mal composé, sans effet |
| Exfiltration par URL | Aucune source externe, pas d'image distante hors des widgets déjà bornés par la CSP du shell |

### 7. Cycle de vie et rétention

Le document vit dans l'état mémoire du chat. Il n'est **pas** persisté côté cœur (seule l'empreinte va dans
l'audit) ni dans l'historique local. Il disparaît à la fermeture du panneau. Le rejouer suppose de reposer la
question.

### 8. Accessibilité

La carte éphémère est une `region` étiquetée, annoncée par la zone `aria-live` du chat existant. Le focus reste
dans le fil du chat ; la carte est atteignable au clavier, et chaque widget garde son comportement a11y d'app.
Une spec E2E ajoute la carte à `a11y-audit.spec.ts`.

## Conséquences

- Aucun nouveau modèle de document ni moteur : un validateur restreint, un outil MCP, une opération client
  réservée et un rendu `preview` de plus dans le chat.
- Contrat : un outil MCP ajouté. `/v1/copilot/*` est déjà monté `experimental()` (`core/app/bootstrap/wiring.py:163`, ADR 0030).
- Dépendance à l'ADR 0042 pour la liste des widgets autorisés ; une liste fermée sert de repli.
- Preuves attendues : test cœur (document refusé au-delà des bornes, widget à effet refusé, collection illisible
  refusée, nom réservé écarté) et E2E (question → carte rendue → « Enregistrer » → confirmation → app créée).

## Questions à trancher (QCM)

1. **Où vit `compose_ui`.** (a) ★ Outil MCP en lecture, transformé par le cœur en opération client réservée.
   (b) Opération client pure, validée par le shell seul. (c) Validation en dur dans la boucle du copilote, hors MCP.
   *(a) : audit, `can()` et débit sont gratuits par `instrument()` ; (b) laisse le LLM émettre un document non validé.*
2. **Widgets autorisés.** (a) ★ Natifs sans effet seulement, sans extension tierce. (b) Avec les extensions dont le
   manifeste déclare `effects: []`. (c) Tous, les effets restant soumis à confirmation.
   *(a) : un effet déclaré par un tiers n'est pas vérifiable (ADR 0042, QCM 7) ; on élargit plus tard si besoin.*
3. **Bornes du document.** (a) ★ 12 widgets, 4 sources, 32 000 caractères, une page. (b) 24 widgets, 8 sources,
   64 000 caractères. (c) Aucune borne propre, seulement `MAX_CONFIG_CHARS`.
   *(a) : une réponse de chat n'est pas une app ; une borne serrée limite le coût et la surface de rendu.*
4. **Surfaces concernées au départ.** (a) ★ `reader` et `app_builder`. (b) Toutes les surfaces de chat.
   (c) `reader` seule.
   *(a) : ce sont les deux cas de #281 (répondre à une question ; proposer une composition à insérer).*
5. **Conversion hors builder.** (a) ★ `create_item` via `confirmWrite` existant. (b) Ouvrir le builder avec le
   document en brouillon non enregistré. (c) Pas de conversion en C1.
   *(a) : il réutilise le chemin d'écriture déjà signé et audité, sans nouvelle route.*
6. **Persistance du document.** (a) ★ Aucune, seulement l'empreinte dans l'audit. (b) Dans l'historique local du
   chat (20 entrées). (c) En base, avec rétention de 30 jours.
   *(a) : pas de nouvelle donnée à purger ni à cloisonner ; rejouer coûte une question.*
7. **Adaptateur OpenUI/A2UI.** (a) ★ Pas avant un besoin d'interopérabilité exprimé. (b) Adaptateur A2UI → `EphemeralUi`
   dès C1.
   *(a) : sans consommateur, c'est une dépendance sans usage.*
