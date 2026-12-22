# Runbook — pile LLM gsllm

Référence : `docs/adr/0041-pile-llm-gsllm.md`, `tools/gsllm/README.md`. Workflows : `.github/workflows/gsllm-*.yml`.
Les workflows `schedule`/`workflow_dispatch` ne tournent que depuis la branche par défaut : rien ne démarre avant la
fusion `dev` → `main` **et** `GSLLM_ENABLED=true`. Les commandes `python3 -m gsllm` se lancent depuis `tools/gsllm`.

## Mise en service

Variables de dépôt (`gh variable set NOM --body VALEUR`) :

| Variable | Valeur | Effet |
|---|---|---|
| `GSLLM_ENABLED` | `true` | seule la chaîne `true` active le tick ; toute autre valeur ou absence = tous les jobs sautés |
| `GSLLM_PUBLISH` | `true` | seule la chaîne `true` publie (`--mode on`) ; toute autre valeur ou absence = `dry-run` (résumé de job seulement) |
| `GSLLM_DATA_USE_ACCEPTED` | ids séparés par des virgules, ex. `groq,gemini` | fournisseurs `data_use = may_train` consentis ; vide = aucun n'est routé |

**C'est Tanguy qui décide** quels fournisseurs dont les prompts peuvent servir à l'entraînement sont acceptés (le
dépôt est public, les prompts contiennent du code public). Ne jamais renseigner cette variable sans sa décision.

Fournisseurs actifs (dérivé des manifestes `tools/gsllm/providers/*.toml`) :

| Fournisseur | Secret(s) | Porte économique (variable, `true`) | `data_use` : consentement requis |
|---|---|---|---|
| `groq` | `GROQ_API_KEY` | `GROQ_FREE_PLAN_CONFIRMED` | `may_train` : oui |
| `gemini` | `GEMINI_API_KEY` | `GEMINI_FREE_TIER_CONFIRMED` | `may_train` : oui |
| `nvidia` | `NVIDIA_API_KEY` | `NVIDIA_NIM_ENDPOINT_ENABLED` | `may_train` : oui |
| `cloudflare` | `CLOUDFLARE_API_KEY`, `CLOUDFLARE_ACCOUNT_ID` | `CLOUDFLARE_WORKERS_FREE_PLAN_CONFIRMED` | `none` : non |

Les autres manifestes (`aihorde`, `kilo`, `openrouter`, `ovh`, `github-models`) sont `enabled = false` : jamais routés.
Une porte non confirmée, une clé absente ou un consentement manquant ferment la route ; `status` dit laquelle.
Confirmer une porte (« je suis bien sur l'offre gratuite ») est une affirmation de Tanguy, pas de Claude.

Ordre conseillé : secrets, portes, `GSLLM_DATA_USE_ACCEPTED`, `GSLLM_ENABLED=true`, **sept jours en dry-run**
(`GSLLM_PUBLISH` absent), jugement de la précision, puis `GSLLM_PUBLISH=true`.

## Arrêt d'urgence

`gh variable set GSLLM_ENABLED --body false` (`python3 -m gsllm pause` affiche la commande sans l'exécuter). Effet à
la prochaine évaluation des jobs ; annuler un run en cours : `gh run cancel <id>`. Pour ne couper que la publication :
`gh variable set GSLLM_PUBLISH --body false`.

## Lecture quotidienne

Depuis un checkout frais de la branche d'état :
`git fetch origin automation/state && git worktree add ../gsllm-state origin/automation/state` puis
`python3 -m gsllm --state ../gsllm-state status` (routes, budgets, file, constats non jugés) et
`python3 -m gsllm --state ../gsllm-state findings list --status confirmed`. Les noms de fichiers d'état sont ceux
de la branche (`ledger.json`, `queue.json`, `perf.json`, `coverage.json`, `findings.json`).

## Que faire d'un constat

Un constat est une hypothèse. Reproduire sur `dev` (le SHA est dans l'issue). Si le défaut est réel : corriger, puis
`python3 -m gsllm --state <état> findings accept <FP> --reason "<corrigé en …>"`. Sinon :
`findings reject <FP> --reason "<pourquoi c'est faux>"` (raison obligatoire ; nourrit la précision des modèles).
`findings show <FP>` donne l'entrée complète. Travailler sur un checkout frais de `automation/state` et pousser
avant le prochain `collect`.

## Course au push de `persist`

`persist` pousse sans force sur `automation/state`. Si un humain pousse sur cette branche pendant un run, **l'humain
gagne** : le push du bot est refusé (job rouge). Réappliquer alors `ledger.json` (quota dépensé) depuis l'artefact
`outputs` du run, conservé 3 jours (`gh run download <id> -n outputs`), puis pousser.

## Plafond `--limit 1000` de publish

`publish` liste les issues `llm-finding` avec `--limit 1000`. Si la liste atteint le plafond, elle peut être
tronquée : `publish` sort en code 1 et ne publie rien. Vérifier à l'approche de 1000 issues `llm-finding`
(`gh issue list --label llm-finding --state all --limit 1000 | wc -l`) ; prévoir un filtre `created:>=` ou archiver.

## Rotation d'une clé, clé exposée

Rotation : créer la nouvelle clé **sur le même compte** (une clé = un compte), `gh secret set <KEY_ENV>`, révoquer
l'ancienne chez le fournisseur, puis `python3 -m gsllm status` (la route doit être `prête`). Clé exposée (log, issue,
commit) : 1) `gh variable set GSLLM_ENABLED --body false` ; 2) révoquer la clé chez le fournisseur sans attendre ;
3) chercher l'exposition (`gh run list`, issues, résumés de job) et la supprimer ; 4) nouvelle clé, `gh secret set` ;
5) `GSLLM_ENABLED=true`. Une clé dans l'historique git est considérée compromise à jamais (cf. SEC-01).

## Premier vrai run : à vérifier (Task 16)

- Login de l'auteur des issues du bot : `gh issue list --json author` doit donner `{"login":"app/github-actions","is_bot":true}`
  (marqueur de confiance de `publish` et du triage, option `--bot-login app/github-actions`).
- Sauvegarde de l'état au timeout de l'étape Tick : le runner envoie SIGINT, l'état doit être écrit (`finally`) et
  l'artefact `outputs` envoyé même si l'étape échoue.
- Outputs d'un job en échec : `persist` ne s'appuie plus dessus (il lit `needs.think.result`), à confirmer.
- Création de la branche orpheline `automation/state` au premier passage (`persist` : `git switch --orphan`).
- Restauration anonyme de l'état dans `collect` (dépôt public).
- Exécution `dry-run` de `publish` : résumé de job lisible, aucune issue créée.
