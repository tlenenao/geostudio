# Runbook — UI générative éphémère du copilote (GenUI)

Pour l'exploitation et le support : comment la fonction s'active, ce qu'un administrateur
règle, où la tracer et comment diagnostiquer une carte absente. Décision :
[ADR 0043](../adr/0043-ui-generative-ephemere.md). Guide utilisateur :
[Réponses interactives du copilote](../guides/copilote-reponses-interactives.md).

## Chaîne de traitement

1. Le LLM du copilote appelle l'outil MCP **`compose_ui`** (lecture, `core/app/mcp/tools/ui.py`)
   avec un `document` (format maison) ou `format: "openui" | "a2ui" | "jsonforms"` + `source` (traduit par
   `core/app/genui/`, puis revalidé).
2. `compose_ui` valide (`core/app/configs/ephemeral_ui.py`) et vérifie la lecture de chaque
   source par `can()`. Un refus est renvoyé au LLM, qui peut corriger dans la limite de
   6 itérations du tour (`MAX_TOOL_ITERATIONS`).
3. Le cœur (`core/app/copilot/routes.py`) transforme le résultat accepté en opération client
   réservée `renderEphemeralUi` (document, `uiSha256`, `extensionIds`, `mounts`, `saveAs`). Le
   LLM ne peut jamais émettre ce nom ni `mountExtension` lui-même. Une seule carte par tour.
4. Le shell revalide les types de widget (`shell/src/builder/copilot/ephemeralUi.ts`) et rend
   le document par `AppRenderer` en mode `preview` dans le chat.

## Activation

- **Instance** : le copilote est actif dès que `CORE_LLM_PROVIDER` est non vide (et hors mode
  démo lecture seule), cf. [variables d'environnement](../reference/variables-environnement.md).
  Aucune variable propre à la GenUI.
- **Surfaces** : table du cœur `core/app/copilot/surfaces.py`, figée dans le code (pas de
  réglage à chaud). Changer une valeur exige un commit et son test
  (`core/tests/test_copilot_surfaces.py`).

| Surface | `compose_ui` |
| --- | --- |
| `app_builder` | oui |
| `reader` | oui |
| `sql_lab` | non |
| `visual_query` | non |
| `visible_when` | non |
| `computed_column` | non |
| `action_condition` | non |
| `binding` | non |
| `create` | non |
| `map_editor` | non |

## Bornes (refus avant rendu)

12 widgets (imbriqués compris), 4 sources, 8 variables, 32 000 caractères JSON, profondeur
JSON 64 ; `kind: "dashboard"`, un seul `layout`, ni `pages` ni `itemId`. Sources de type
`features` ou `statistics`, service `core`, `layer` = collection ou `datasetId` = dataset
lisible. Entrée étrangère (OpenUI/A2UI) : 32 000 caractères, profondeur 8, 12 nœuds, fermée
par défaut ([guide traducteur](../guides/ecrire-un-traducteur-genui.md)).

## Liste blanche d'extensions

Une extension activée **n'est pas** composable par défaut. Un administrateur
(`admin.extensions.manage`) l'ajoute à la liste blanche du tenant :

```bash
curl -X PATCH "$CORE/v1/extensions/<id>" -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" -d '{"composable": true}'
```

`GET /v1/extensions` expose le champ `composable`. Aucun écran d'administration ne le règle
encore. Conditions supplémentaires vérifiées à chaque `compose_ui` : extension activée,
manifeste v2 `webComponent` avec SRI, props valides, et **toutes** les sources du document
dans son `permissions.collections` (sinon refus). Rendu toujours en sandbox (iframe opaque,
ADR 0031), jamais `trusted`. Si le manifeste déclare `connectHosts` ou des `effects`, le
montage attend un clic confirmé par un jeton signé (600 s, lié à l'utilisateur, à l'extension
et à `uiSha256`).

## Traçabilité

Le document n'est jamais persisté ; seules ses empreintes vont dans `audit_log` :

- `mcp.tool_call`, `object_id = 'compose_ui'` : `argsSha256`, `outcome`, `turnId` ;
- `copilot.turn` : `uiSha256`, `extensionIds`, et pour une confirmation `confirmedWrite`
  (`create_item` = « Enregistrer », `mountExtension` = montage confirmé) avec `argsSha256`.

```sql
SELECT created_at, actor_id, payload->>'surface' AS surface,
       payload->>'uiSha256' AS ui, payload->>'confirmedWrite' AS confirmed
FROM audit_log
WHERE action = 'copilot.turn'
  AND (payload->>'uiSha256' IS NOT NULL OR payload->>'confirmedWrite' IS NOT NULL)
ORDER BY created_at DESC LIMIT 50;
```

Coût : débit `llm` (120 req/min sur `/mcp` et `/v1/copilot/turn`) et quota quotidien
`CORE_LLM_DAILY_TOKENS`.

## Diagnostic

| Symptôme | Cause probable | Vérifier |
| --- | --- | --- |
| Pas de bouton « Poser une question » | `CORE_LLM_PROVIDER` vide ou mode démo | `GET /instance` → `copilotEnabled` |
| Réponse texte sans carte | `compose_ui` refusé 6 fois, ou non appelé | `mcp.tool_call` du `turnId` : `outcome` |
| « Proposition ignorée (invalide) : renderEphemeralUi » | Revalidation shell refusée (type de widget hors liste, `mounts` mal formé) : écart cœur/shell | parité `ephemeralUi.test.ts` contre `builtin_widget_capabilities.json` |
| Widget en erreur dans la carte | Source devenue illisible pour l'utilisateur | droits de la collection/du dataset |
| Extension jamais proposée | `composable` faux, extension désactivée, SRI absent ou sources hors `permissions.collections` | `GET /v1/extensions`, manifeste |
| « Enregistrer » échoue après confirmation | Jeton expiré (600 s) ou `config` refusée par `create_item` | `copilot.turn` `outcome`, reposer la question |
