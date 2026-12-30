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

Les autres manifestes (`aihorde`, `mistral`, `kilo`, `openrouter`, `ovh`, `github-models`) sont `enabled = false` : jamais routés.
Une porte non confirmée, une clé absente ou un consentement manquant ferment la route ; `status` dit laquelle.
Confirmer une porte (« je suis bien sur l'offre gratuite ») est une affirmation de Tanguy, pas de Claude.

Étiquettes (une fois, par le propriétaire, **avant** `GSLLM_PUBLISH=true`) : `gh issue create --label` ne crée jamais
une étiquette absente, il échoue — et `publish` n'a aucun moyen d'en créer (liste blanche `gh issue create` seule) :

```bash
gh label create llm-finding --color D93F0B --description "Constat automatique gsllm (hypothèse à reproduire)"
gh label create needs-claude-triage --color FBCA04 --description "À trier par Claude avant toute action"
```

Variables orphelines : `ENABLE_AI_HORDE_FREE` et `ENABLE_OVH_FREE` ne sont lues par aucun manifeste (`aihorde` et `ovh`
sont `enabled = false`) ; à supprimer (`gh variable delete ENABLE_AI_HORDE_FREE`, idem `ENABLE_OVH_FREE`).

Checklist de mise en service :

- [ ] secrets des fournisseurs actifs et portes économiques confirmées par Tanguy ;
- [ ] `GSLLM_DATA_USE_ACCEPTED` décidé par Tanguy ;
- [ ] étiquettes `llm-finding` et `needs-claude-triage` créées (`gh label list | grep -E 'llm-finding|needs-claude-triage'`) ;
- [ ] variables orphelines `ENABLE_*` supprimées ;
- [ ] `GSLLM_ENABLED=true`, sept jours en dry-run, puis `GSLLM_PUBLISH=true`.

Ordre conseillé : secrets, portes, `GSLLM_DATA_USE_ACCEPTED`, étiquettes, `GSLLM_ENABLED=true`, **sept jours en
dry-run** (`GSLLM_PUBLISH` absent), jugement de la précision, puis `GSLLM_PUBLISH=true`.

Fin du dry-run (G01, puis G02) : depuis le worktree d'état (cf. « Lecture quotidienne »),
`python3 -m gsllm --state "$state" report`. Il donne les jours observés (depuis le premier constat), les appels
ok/échec par fournisseur, les constats acceptés sur jugés (triage exclu) et la décision : `GSLLM_PUBLISH=true`
seulement après **7 jours**, **≥ 20 constats jugés** et **≥ 50 % acceptés**, sinon ajuster le panel ou continuer à
juger. Le contrôle « coût zéro » est structurel (code 1 si un fournisseur appelé est inconnu, désactivé ou sans porte
économique) : la preuve reste la console de facturation de chaque fournisseur appelé, à relever par Tanguy (montant
dû = 0) le même jour.

Remise à zéro de Gemini : `reset_hour_utc = 8` vaut minuit heure du Pacifique en hiver (PST) ; en été (PDT) Google
remet le quota à 07:00 UTC. Le registre local remet alors à zéro une heure **après** Google : la route reste fermée
une heure de trop, jamais ouverte trop tôt (écart sûr, pas à corriger).

## Arrêt d'urgence

`gh variable set GSLLM_ENABLED --body false` (`python3 -m gsllm pause` affiche la commande sans l'exécuter). Effet à
la prochaine évaluation des jobs ; annuler un run en cours : `gh run cancel <id>`. Pour ne couper que la publication :
`gh variable set GSLLM_PUBLISH --body false`.

## Lecture quotidienne

Le worktree se crée depuis la racine du dépôt, les commandes se lancent depuis `tools/gsllm` : un chemin relatif ne
désigne pas le même dossier des deux côtés, d'où la variable `state` absolue.

```bash
# depuis la racine du dépôt
git fetch origin automation/state
git worktree add ../gsllm-state origin/automation/state   # worktree détaché (HEAD sans branche)
state="$(cd ../gsllm-state && pwd)"
cd tools/gsllm
python3 -m gsllm --state "$state" status                  # routes, budgets, file, constats non jugés
python3 -m gsllm --state "$state" findings list --status confirmed
```

`status` lu en local affiche « clé absente » pour toute route dont la clé n'est pas dans l'environnement du shell :
c'est l'état vu depuis ce poste, pas celui du workflow (les budgets et blocages, eux, viennent de l'état). Les noms
de fichiers d'état sont ceux de la branche (`ledger.json`, `queue.json`, `perf.json`, `coverage.json`,
`findings.json`). `findings list` masque les issues triées (`kind = triage`, jamais publiables) ; `--all` les montre.

Tableau de bord (G03) : `python3 -m gsllm --state "$state" dashboard --out ../../docs/revue/gsllm-tableau-de-bord.md`
régénère la page des quotas (utilisé/limite, remise, appels, précision, blocage), du bilan du dry-run et des constats
publiables (`confirmed`, `single-family`) ou jugés ; les `unverified` et le triage sont comptés, jamais listés
(la page est un canal de publication, ADR 0041). Elle ne lit que l'état (aucune variable d'environnement, aucun réseau) : à régénérer et committer sur `dev`
au fil des jugements, jamais à éditer à la main.

## Lire un passage

Ouvrir le run `gsllm-tick` dans GitHub Actions : le résumé du job `think` donne la branche et le commit relus, la version
de l'outil, les fichiers et le modèle de chaque lot, les constats, les pannes et leur raison, l'état de chaque modèle,
l'examen, la contre-expertise et les changements de catalogue. « Rien : aucun nouveau changement à relire » est un
passage normal. « Aucun modèle disponible » dit que la file attend : la section « Modèles » donne la cause.

Un modèle « refusé » à l'examen continue de relire les commits (ses constats restent des hypothèses) mais ne
contre-expertise rien. Pour le faire repasser : corriger ou ajouter un cas dans `tools/gsllm/bench/cases.json`.

## Que faire d'un constat

Un constat est une hypothèse. Reproduire sur `dev` (le SHA est dans l'issue). Si le défaut est réel : corriger, puis
`python3 -m gsllm --state <état> findings accept <FP> --reason "<corrigé en …>"`. Sinon :
`findings reject <FP> --reason "<pourquoi c'est faux>"` (raison obligatoire ; nourrit la précision des modèles).
`findings show <FP>` donne l'entrée complète ; `findings accept` refuse un constat non publiable (réfuté, non
vérifié). Travailler sur un worktree frais de `automation/state` et pousser avant le prochain `collect`. Le
worktree est détaché : `cd "$state" && git add -- findings.json perf.json && git commit -m "chore(gsllm): jugement"
&& git push origin HEAD:automation/state`.

Triage manuel : `enqueue triage_issue --param number=N` ne trie que les issues présentes dans `inputs.json` (les 50
dernières collectées). Une issue plus ancienne est abandonnée « introuvable ».
Aucun triage ni audit n'est lancé tout seul depuis le 2026-12-30.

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

## Revue trimestrielle des clés

Chaque trimestre (avant le 31 mars, 30 juin, 30 septembre, 31 décembre), Tanguy, par clé de fournisseur actif :

1. tourne la clé (procédure « Rotation » ci-dessus : nouvelle clé sur le même compte, `gh secret set`, révocation de
   l'ancienne, route `prête` dans `status`) ;
2. vérifie dans la console du fournisseur qu'aucune autre clé active ne traîne et que le montant dû est 0 ;
3. revérifie l'offre gratuite (porte économique) et la politique `data_use` du manifeste : si l'une a changé,
   `enabled = false` dans le manifeste jusqu'à décision ;
4. met à jour la ligne ci-dessous (date ISO, jamais la valeur de la clé) et la commit sur `dev`.

Journal (un test, `tools/gsllm/tests/test_runbook.py`, exige une ligne par fournisseur `enabled = true`, et aucune
autre) :

| Clé | Fournisseur | Dernière rotation | Prochaine revue |
|---|---|---|---|
| `GROQ_API_KEY` | `groq` | aucune consignée | 2027-03-31 |
| `GEMINI_API_KEY` | `gemini` | aucune consignée | 2027-03-31 |
| `NVIDIA_API_KEY` | `nvidia` | aucune consignée | 2027-03-31 |
| `CLOUDFLARE_API_KEY` | `cloudflare` | aucune consignée | 2027-03-31 |

`CLOUDFLARE_ACCOUNT_ID` n'est pas un secret de connexion : il ne tourne pas, seule `CLOUDFLARE_API_KEY` tourne.

## Premier vrai run : à vérifier (Task 16)

- Login de l'auteur des issues du bot : `gh issue list --json author` doit donner `{"login":"app/github-actions","is_bot":true}`
  (marqueur de confiance de `publish` et du triage, option `--bot-login app/github-actions`).
- Sauvegarde de l'état au timeout de l'étape Tick : le runner envoie SIGINT, l'état doit être écrit (`finally`) et
  l'artefact `outputs` envoyé même si l'étape échoue.
- Outputs d'un job en échec : `persist` ne s'appuie plus dessus (il lit `needs.think.result`), à confirmer.
- Création de la branche orpheline `automation/state` au premier passage (`persist` : `git switch --orphan`).
- Restauration anonyme de l'état dans `collect` (dépôt public).
- Exécution `dry-run` de `publish` : résumé de job lisible, aucune issue créée.
- Découpe du contexte : `Panel._fit` taille le contexte sur la plus grande fenêtre disponible, ce qui peut écarter
  les routes à petite fenêtre (et fausser « dépenser avant la remise à zéro ») : réglage à mesurer sur les vrais runs.
- Durée réelle d'un job (`--max-seconds` 840 pour le tick, 600 pour le challenge, marge de 480 s avant le délai de
  l'étape) : ajuster si un job dépasse ~8 min.
