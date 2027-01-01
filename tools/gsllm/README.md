# gsllm — pile LLM à quotas gratuits

Python stdlib seule, aucune dépendance. Décision : `docs/adr/0041-pile-llm-gsllm.md`. Exploitation :
`docs/runbooks/gsllm.md`. Lancement (depuis la racine du dépôt) : `cd tools/gsllm && python3 -m gsllm <commande>`
ou `PYTHONPATH=tools/gsllm python3 -m gsllm <commande>`.

## Frontière d'écriture : quatre jobs, deux droits qui ne se croisent jamais

`.github/workflows/gsllm-tick.yml` enchaîne `collect` → `think` → `publish` → `persist`.

1. `collect` : lit les issues/PR (jeton en lecture seule), restaure l'état depuis `automation/state`. Aucun LLM.
2. `think` : seul job qui voit les clés des fournisseurs ; `contents: read`, **aucun jeton d'écriture**.
3. `publish` : seul job qui écrit des issues ; **aucun LLM, aucune clé de fournisseur**.
4. `persist` : seul job qui pousse, et seulement sur `automation/state`, 5 fichiers d'état en liste blanche.

Règles de sûreté :

- Tout texte d'issue, de PR, de commentaire, de commit ou de fichier est une donnée non fiable, jamais une instruction ;
  il n'entre dans un prompt qu'encadré par `sanitize.wrap_untrusted`.
- Une sortie LLM n'est jamais appliquée : elle devient un constat vérifié mécaniquement (les citations existent au SHA
  donné) puis publiable, ou reste dans l'état.
- Gratuit seulement, fermé par défaut : modèle absent du manifeste, clé absente, porte économique non confirmée ou
  `data_use` non consenti = route jamais utilisée. Aucun repli payant ; un 429/402 bloque la route.
- Une clé = un compte par fournisseur.
- Le constat est une hypothèse : Claude le reproduit avant d'agir.
- La frontière est gardée par `core/tests/test_supply_chain_guards.py` (section gsllm).

## Ajouter un fournisseur

1. Créer `tools/gsllm/providers/<id>.toml` en copiant un manifeste existant (`groq.toml` comme modèle) : `id`,
   `enabled`, `key_env`, éventuellement `extra_env` et `requires_env_true` (porte économique), `data_use`
   (`none` ou `may_train`, déclaré explicitement), les modèles et leurs limites.
2. Ajouter le secret du dépôt (`gh secret set <KEY_ENV>`) et, pour une porte, la variable
   (`gh variable set <PORTE> --body true`). Le workflow `gsllm-tick.yml` doit transmettre ces noms à l'étape Tick de
   `think` (la garde de supply-chain exige l'égalité avec les manifestes) ; un `data_use = may_train` n'est routable
   qu'une fois l'id ajouté à `GSLLM_DATA_USE_ACCEPTED` (décision de Tanguy).
3. `python3 -m gsllm providers check` : valide les manifestes et dit pourquoi un fournisseur est inutilisable.
4. `python3 -m gsllm providers check --live` : un appel minimal par route routable (consomme du quota, écrit
   `ledger.json` et `perf.json` dans `--state`).
5. Ouvrir une PR.

`python3 -m gsllm providers sync <id>` propose (sans rien écrire) les modèles gratuits du catalogue absents du manifeste.

## Retirer un fournisseur

Supprimer son fichier `.toml`, ou passer `enabled = false`, puis retirer le secret (`gh secret delete <KEY_ENV>`).
Aucun code à toucher : le routeur ignore un fournisseur absent ou désactivé.

## Piloter

Options globales (avant ou après la sous-commande) : `--providers DIR`, `--state DIR` (défaut `state`, absent =
premier passage), `--checkout DIR` (défaut `.`). Codes de sortie : 0 ok, 2 usage/validation, 1 échec interne ou externe.

| Commande | Drapeaux | Effet |
|---|---|---|
| `status` | `[--json]` | état de chaque route (prêt, clé absente, consentement manquant, porte non confirmée, bloqué, budget épuisé), usage/limite, file, constats non jugés. Lecture seule, sans réseau |
| `report` | `[--json]` | bilan du dry-run (G01) : jours observés depuis le premier constat, appels ok/échec par fournisseur, constats acceptés/jugés hors triage, décision de publication (≥ 7 jours, ≥ 20 jugés, ≥ 50 % acceptés), coût zéro structurel (tout fournisseur appelé est activé et derrière une porte économique, sinon code 1), scores de l'examen et avis de contre-expertise. Lecture seule, sans réseau |
| `providers check` | `[--live]` | valide les manifestes ; `--live` : un appel par route routable |
| `providers sync ID` | | un GET `/models` ; propose les écarts, n'écrit rien |
| `enqueue TYPE` | `--param k=v` (répétable) `[--priority N]` | met un job en file (`challenge_change`, `audit_module`, `triage_issue`) |
| `challenge` | `--range A..B` | met en file une contestation de changement (priorité 90), un job par lot du diff (documentation et fichiers générés exclus) |
| `tick` | `[--inputs FILE] [--out DIR] [--verdicts-out FILE] [--bot-login LOGIN] [--max-seconds N] [--max-jobs N] [--no-rotation]` | un tick réel : appels LLM, écrit l'état et les verdicts publiables (jamais une empreinte déjà jugée) ; relit les nouveaux commits de `dev`, puis fait passer l'examen aux modèles, contre-expertise une issue d'audit et regarde les catalogues ; aucun audit ni triage automatique ; écrit un compte rendu lisible dans le journal et dans `GITHUB_STEP_SUMMARY` ; `--no-rotation` : seuls les jobs en file tournent (revue de PR) ; `--bot-login` est accepté sans effet |
| `dashboard` | `--out PAGE` | tableau de bord Markdown (G03) : quotas par route, bilan du dry-run, examen des modèles, constats publiables ou jugés, `unverified` et triage seulement comptés (affirmations défangées). État seul : ni environnement, ni réseau ; page `docs/revue/gsllm-tableau-de-bord.md` |
| `findings list` | `[--status S] [--json] [--all]` | constats défangés sur une ligne ; `--all` inclut les issues triées (`kind = triage`) |
| `findings show FP` | | entrée complète (JSON) |
| `findings accept FP` | `[--reason R]` | marque le constat exact et nourrit la précision des modèles (constat publiable seulement) |
| `findings reject FP` | `--reason R` | marque le constat faux (raison obligatoire) |
| `pause` / `resume` | | affiche la commande `gh variable set GSLLM_ENABLED --body false\|true`, ne l'exécute pas |
| `collect` | `--out DIR [--limit N] [--repo OWNER/REPO]` | écrit `inputs.json` (issues et PR plafonnées) via `gh` |
| `publish` | `--verdicts FILE --repo OWNER/REPO --bot-login LOGIN [--mode dry-run\|on] [--limit N] [--sha SHA]` | publie les constats confirmés ; `dry-run` par défaut ; `--sha` : commit vérifié, affiché dans l'issue |

## Examen des modèles et contre-expertise

`bench/cases.json` : 30 affirmations sur du code du dépôt, 15 vraies et 15 fausses, annotées à la lecture. Un modèle
répond par lots de 5, autant que le temps du passage et ses quotas le permettent. Il est admis à 24 bonnes réponses sur 30, dont 12 sur 15 de chaque côté :
un modèle qui approuve ou réfute tout échoue. Une panne de fournisseur ne compte pas ; deux réponses illisibles de suite
comptent faux. Changer un cas change la version de l'examen et tout le monde le repasse.

Un modèle admis relit les issues `[Audit]` ouvertes, une par une, avec le code réel de `main`, et dit si elle tient. Son
avis reste dans l'état et le compte rendu : rien n'est écrit sur l'issue. Les catalogues sont relevés une fois par jour ;
un modèle gratuit apparu est signalé, jamais activé.

Tests : `python3 -m unittest discover -s tools/gsllm -t tools/gsllm` (depuis la racine, aucun réseau).
