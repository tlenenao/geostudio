# Brainstorming : réorganisation du dépôt (2026-12-22)

Lecture seule. Aucun fichier existant modifié, rien de commité, rien écrit sur GitHub. Toutes les valeurs
ci-dessous ont été relevées le 2026-12-22 vers 11 h UTC avec `git`, `gh` et `scripts/release/check_gates.py`,
sur `dev` @ `213a167d` et `origin/main` @ `450a2872`. Elles ne viennent pas des récits.
Destinataire : Tanguy, qui arbitre au § (e).

---

## (a) État des lieux, chiffré et vérifié

### a.1 Release et portes de la 1.0

| Constat | Valeur vérifiée | Commande / preuve |
|---|---|---|
| Tag `v0.6.0` | poussé le 2026-12-22, **aucune release GitHub, aucune image publiée** | `gh release view v0.6.0` : not found ; `docker manifest inspect ghcr.io/…/geostudio-core:v0.6.0` : absent |
| Cause | `release.yml` / `verify-tag` : « aucune exécution ci.yml verte sur 450a2872 ». Le tag a été poussé alors que la CI de `main` tournait encore (course), et rien n'a été relancé ensuite | run 51040035573 |
| `upgrade-test` en échec sur `main` | **conséquence directe** : `FROM=v0.6.0`, `docker run … geostudio-backup:v0.6.0` sort en 125 parce que l'image n'existe pas (`scripts/ci/upgrade-test.sh:32`) | run 51041465217 |
| `nightly-journeys` en échec (#311) | `docker.io/minio/mc:latest: not found`, utilisé non épinglé par `scripts/audit/stack-reset.sh:27` et `stack-reset-selftest.sh:19`. C'est une jumelle oubliée de REV-194 (MinIO retiré de Docker Hub) | run 51020041664 |
| `repo-reviewer.yml` en échec à **chaque push** | fichier YAML invalide : clés `env` dupliquées (`CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `KILO_API_KEY`, l. 23 et 89). En plus, `needs.audit.outputs.artifact_id` n'est jamais déclaré et les 4 scripts appelés sont absents de `dev`/`main` | parseur YAML ; `ls scripts/analyze.py` |
| Portes 1.0 (`check_gates.py --tag v1.0.0`) | **NO-GO, 12/12 rouges**. Une partie tient à « CI pas encore terminée sur ce commit ». Les rouges de fond : V2 (version, `release-freeze.json` absent, 14 ruptures acceptées), V3 (versions à 0.6.0, normal), V4 (`cold-install` jamais exécuté), V5 (drill 3/4, upgrade KO), V7 (5 CodeQL, 8 Dependabot, 1 secret-scanning ouverts), V9 (`tiles-bench` jamais exécuté, mesure 10^6 absente), V10 (nocturne KO), V11 (notation personas absente), V12 (`contributor-cold-start` jamais exécuté) | sortie du script |
| Workflows jamais exécutés | `cold-install`, `tiles-bench`, `agentic-bench`, `contributor-cold-start` (cron sur `main` seulement, fusionnés récemment) | `gh run list --workflow …` |
| `connectors-real` (ADR 0039) | seulement des runs `pull_request`, dont 3 rouges sur 5. Pas de run `all` sur `main` | idem |

### a.2 Sécurité et gouvernance GitHub

| Constat | Valeur | Remarque |
|---|---|---|
| **Pushs directs sur `main`** | 6 commits `ci:` du 2026-12-18 (`e26ccbe`→`81471c9`) en first-parent, sans PR | c'est par là que le workflow cassé est entré |
| Protection `main` | 12 contrôles requis, **`enforce_admins: false`**, aucune revue requise | le compte propriétaire, utilisé aussi par les agents tiers, contourne tout |
| Protection `dev` | **aucune** | |
| Permissions de workflow par défaut | `read` (déjà fait) | l'action A de `actions-proprietaire.md` est donc **périmée** |
| Signalement privé (PVR) | `false` | #280 reste à faire par le propriétaire |
| Alertes ouvertes | CodeQL 5 (dont 2 `error` : `path-injection` `starter/samples.py`, `clear-text-logging` `db_roles.py`) ; Dependabot 8 ; secret-scanning 1 (ouverte depuis 2026-07-24) | porte V7 |
| Dependabot (8) | `orjson` (critique + haute + moyenne, exception pip-audit datée, sans correctif amont), `pillow` (moyenne), `parse5` haute + `css-what` ×3 dans **`desktop-etl/e2e/package-lock.json`** (gelé hors 1.0) | les 4 de desktop-etl se règlent par un bump ou un rejet écrit |
| PR Dependabot ouvertes | **26**, la plus ancienne du 2026-10-31. Elles mélangent des majeures non arbitrées (Python 3.15, Node 25/26, Keycloak 24→26) et des correctifs | le run « Dependabot Updates » est lui aussi en échec |

### a.3 Issues ouvertes (20) : triage vérifié

L'auteur est toujours `tlenenao`. La distinction agent tiers / humain se fait **par le style**, non vérifiable
(« Mission pour Claude » = ChatGPT probable ; « [Audit] Sévérité / Commit audité » = reviewer automatique probable ;
« [Reviewer] » = branche `agent/*`).

| # | Sujet | Verdict vérifié | Dépend de |
|---|---|---|---|
| 290 | `ui/button|input|card` orphelins | **Périmée** : les fichiers n'existent plus | — |
| 294 | Versions à 0.1.0, Node « de la CI » | **Périmée** : tout est en 0.6.0 ; CONTRIBUTING dit Node 26 = `ci.yml:327` | — |
| 298 | Jeton Docker Hub sans logout | **Partiellement périmée** : `docker-mirror/logout` est appelé 6 fois dans `ci.yml`. Reste une action propriétaire (jeton en lecture seule) | propriétaire |
| 271 | Qualifier les workflows jamais joués (v0.6.0) | **Partiellement périmée** : `stac-conformance` a déjà été remplacé par `ogc-conformance` dans les contrôles requis. Le reste recouvre #272/#273 | 272, 273 |
| 285 | Reviewer : scripts absents | **Valide**, aggravée par le YAML invalide | décision Q2 |
| 289 | Provider AI Horde | **Décision** (architecture du reviewer) | 285 |
| 311 | Nocturne en échec | **Actionnable** : épingler ou remplacer `minio/mc` | — |
| 312 | OpenAPI : auth optionnelle partout | **Valide** : `bootstrap/openapi.py:65` pose `security=[{bearerAuth},{}]` en global | V2 |
| 310 | OpenAPI : aucune erreur RFC 7807 | **Valide** : sur 294 opérations, 3 déclarent une 4xx autre que 422 | V2 |
| 272 | V4, installation vierge | **Actionnable** : `cold-install` jamais exécuté | release 0.6.0 publiée |
| 273 | V5, sauvegarde et restauration | **Actionnable** : drill 3/4 verts, upgrade KO faute d'images | release 0.6.0 publiée |
| 274 | V6, privilèges PG, RLS, Keycloak | **Actionnable** (audit avec preuve) | — |
| 275 | V1/V9, tableaux et performance | **Actionnable** : `tiles-bench` jamais exécuté, mesure 10^6 absente | 311 |
| 276 | Audit CI | **Livré** (`2026-12-22-audit-leviers-ci.md`), reste à décider le MVP | Q10 |
| 277 | Multi-tenant | **ADR 0037 A**. README corrigé (l. 42). Le bilan ne cite pas encore l'ADR. Clôturable après un commit | — |
| 278 | Collecte hors ligne | **ADR 0038**. `purgeExpired` et `SECURITY.md` existent ; **aucun drapeau `offline` côté cœur** (`grep` dans `core/app/collections` vide), bouton de purge non vérifié | — |
| 279 | Ops expérimentales | **ADR 0039 B** : il faut une preuve de run `connectors-real all` sur `main` | `connectors-real` |
| 280 | Signalement privé | **Propriétaire** (PVR=false vérifié) | — |
| 281, 283 | GenUI / plateforme de composants | **ADR 0040 C**, phasage à décider ici | 1.0 (§ d) |

Bilan : 2 périmées, 2 partiellement périmées, 9 actionnables, 4 décisions déjà prises à exécuter, 2 à cadrer,
1 propriétaire.

### a.4 Automatisation LLM « free tier »

| Élément | État vérifié |
|---|---|
| `repo-reviewer.yml`, `provider-check.yml` sur `main`/`dev` | Morts : scripts absents et YAML invalide. Ils référencent **9 secrets de fournisseurs** (Gemini, NVIDIA, Cerebras, Groq, Cloudflare, Kilo, OpenRouter…) |
| `origin/agent/repo-reviewer-mvp` | 175 commits propres, 787 derrière `dev`, environ 5 300 lignes de `scripts/` |
| `origin/agent/runtime-reliability-p0-p1` | 706 commits propres, environ **13 950 lignes** (`free_only_gateway.py` 1 763 l., `repo_orchestrator.py` 1 763 l., quotas, « mission state »), 7 workflows. **Ajoute à `CLAUDE.md` un « registre P2 obligatoire »** |
| `origin/agent/fix-thumbnail-upload-bounds` | **Déjà intégré** sur `dev` (`items/routes.py:196`, lecture bornée). Branche à supprimer |
| `origin/automation/{reviewer-state,reviewer-memory,engineering-state}` | Branches orphelines (sans base commune) écrites par le bot les 17-18/12 |
| Risques constatés dans le code de la branche | `repo_reviewer/reviewer.py:70-79` lit les **corps et commentaires d'issues** d'un dépôt public pour les mettre dans le prompt (injection) ; fournisseur Kilo en mode `any_data_policy` ; état persisté par `contents: write` alors que `dev` n'est pas protégé |
| Points positifs à garder | Séparation en deux jobs : modèle sans droit d'écriture, puis publication `issues: write` à partir d'un artefact ; empreinte (fingerprint) de dédoublonnage ; extrait de code et permalien au commit dans le corps |

### a.5 Organisation du dépôt

| Élément | Mesure |
|---|---|
| `CLAUDE.md` | **434 lignes = seuil exact** (`.claude-md-size-threshold` = 434), 28 Ko, chargé à chaque session ; contient des pièges SP-4x et des recettes datées |
| `docs/` | 946 fichiers suivis. `revue/` 29 Mo (dont `audit-2026-10-16` 16 Mo et `historique-sante.jsonl` 7,7 Mo), `archive/` 19 Mo, `superpowers/` 3,9 Mo (historique de 9 014 lignes) |
| `docs/vision/` | 11 fichiers, **3 feuilles de route** (07-04, 09-04 révisée, 12-06 v1.0) ; CLAUDE.md désigne encore la 07-04 comme « LA référence » |
| Backlog REV | 576 entrées : 409 fermées, 20 partielles, **144 ouvertes**, 2 observations (`count-backlog-etat.sh`) ; 660 Ko en un seul fichier |
| `.superpowers/sdd/` | 1 771 fichiers non suivis (ledgers), aucun nettoyage |
| Workflows | 22 sur `dev` (+7 si la branche agent était fusionnée) ; 2 morts (reviewer, provider-check) ; 2 desktop-etl manuels (gelé) ; actionlint **seulement en pre-commit**, contourné par les pushs web/API |
| Gabarits d'issue | `bug_report.md`, `feature_request.md` ; **pas d'`AGENTS.md`**, pas de gabarit `agent-finding`, étiquettes génériques seulement |
| Scripts | `scripts/` mélange produit (`install.sh`, `upgrade.sh`), CI (`ci/`), audit, revue, release ; `__pycache__` non ignorés dans `scripts/ci` et `scripts/replay` |

---

## (b) Graphe de dépendances entre chantiers

```mermaid
graph TD
  P0[Protéger main/dev : enforce_admins, PR obligatoire] --> R1
  R1[Relancer la release v0.6.0 : CI verte puis re-tag ou relance] --> UP[upgrade-test vert]
  R1 --> CI4[cold-install V4]
  MC[Remplacer minio/mc dans stack-reset.sh #311] --> NJ[Nocturne verte 7 nuits V10/V13]
  NJ --> TB[tiles-bench + 10^6 V9 #275]
  UP --> V5[Drill 4/4 + upgrade V5 #273]
  OAS[OpenAPI auth + erreurs #310 #312] --> V2[Contrat gelé V2]
  ADR37[Exécuter ADR 0037 bilan] --> C277[clore #277]
  ADR38[ADR 0038 : drapeau offline, purge UI, OpenAPI] --> V2
  ADR39[connectors-real all sur main] --> C279[clore #279 ; ops gradées ou experimental]
  SEC[CodeQL 5, Dependabot 8, secret 1, PVR] --> V7
  V6[Audit privilèges #274] --> GATES
  V2 --> FRZ[release-freeze.json + gel 2 sem.]
  V5 --> GATES{13 portes vertes}
  V7 --> GATES
  NJ --> GATES
  TB --> GATES
  CI4 --> GATES
  PERS[Notation personas Tanguy V11] --> GATES
  FRZ --> GATES
  GATES --> V10[v1.0.0]
  AG[AGENTS.md + gabarit + garde CI] --> REV[Reviewer minimal]
  P0 --> AG
  ADR40a[C0 : ADR remplaçant 0031 + manifeste v2 sur papier] -.peut avancer en parallèle.-> ADR40b
  V10 --> ADR40b[C1-C3 : plateforme de composants 1.1+]
  V2 -.le contrat v1 gelé contraint.-> ADR40a
```

Chemin critique vers la 1.0 : **P0 → R1 → (upgrade, cold-install) → drill 4 semaines** en parallèle de
**#311 → 7 nuits vertes → tiles-bench**, puis le gel de 2 semaines. Rien dans ce chemin ne dépend de l'ADR 0040.

---

## (c) Axes de réorganisation

### Axe 1 : ordre de bataille vers la 1.0 (débloquer avant de construire)

- **A. « Réparer le chemin réel d'abord »** : protéger `main`, refaire la release v0.6.0, corriger #311, lancer
  les 4 workflows jamais joués, puis attaquer V2 (#310/#312), V6 et V7. Coût : environ 1 semaine agent plus des actions
  propriétaire. Risque faible. Il démarre au plus tôt les horloges incompressibles (drill 4 semaines, 7 nuits,
  gel 2 semaines).
- **B. Couloirs parallèles** (cœur/contrat, ops, sécurité) dès maintenant, réparations comprises. Plus rapide sur
  le papier. Risque de collisions sur `dev` non protégé et de sessions concurrentes (piège n°9).
- **C. Ajouter tout de suite la tranche 0040 C** à côté. Voir axe 4 : elle détourne la capacité de la 1.0.

**Recommandation : A.** Les horloges (21 jours de drill, 7 nuits, 14 jours de gel) bornent la 1.0 à **mi-janvier
2027 au mieux**, et elles ne démarrent qu'une fois la release et la nocturne réparées. Chaque jour de retard sur
R1 ou #311 se reporte directement sur la date de 1.0.

### Axe 2 : automatisation LLM en GitHub Actions

- **A. Tout supprimer** : les 2 workflows, les 3 branches `agent/*`, les 3 `automation/*`, puis révoquer
  les 9 secrets. Coût : une heure. Aucun risque, mais on perd toute revue automatique.
- **B. Repartir minimal et sûr** (≤ 300 lignes, un seul fichier de workflow), en récupérant seulement les idées
  validées de la branche : deux jobs séparés, fingerprint, permalien au commit. Architecture :
  1. Déclencheurs `workflow_dispatch` et une fois par semaine. Jamais `issues`, `issue_comment` ni `pull_request_target`.
  2. Job `analyse` : `contents: read` et `models: read` seulement. Fournisseur unique **GitHub Models**
     (jeton `GITHUB_TOKEN`, aucun secret externe). Entrée = **code de `dev` à un SHA figé, jamais de texte
     d'issue ni de commentaire**. Sortie = artefact JSON validé par un schéma strict (fichier, lignes,
     extrait, catégorie, fingerprint, commande de reproduction).
  3. Job `publier` : sans clé LLM, `issues: write` seulement. Il vérifie que l'extrait existe vraiment au SHA
     (re-grep déterministe), dédoublonne par fingerprint (cherché dans les corps d'issues existants, sans état
     persistant), publie **au plus 2 issues par run** avec `agent-finding` et `needs-triage`.
  4. Pas de `contents: write`, pas de branche d'état, pas d'orchestrateur multi-fournisseurs ni de
     planificateur de quotas.
  Coût : environ 1 jour. Risque faible. Les quotas de GitHub Models sur dépôt public n'ont pas été vérifiés ici.
- **C. Fusionner la branche `runtime-reliability-p0-p1`** et la réparer. Elle apporte 14 000 lignes, 7 workflows,
  une passerelle à 7 fournisseurs gratuits instables (modèles retirés, cartes de paiement exigées : cf. #289),
  l'injection par issues, et une règle ajoutée dans CLAUDE.md. Coût de maintenance élevé, surface
  d'attaque large, et cela contredit « pas d'outil pour empiler ».

**Recommandation : A tout de suite, puis B plus tard si le besoin est confirmé.** Les vrais défauts trouvés cette
nuit (#286-#302 fermées, #310/#312) prouvent que la revue externe a de la valeur. Mais la valeur venait du
**modèle**, pas de la plomberie free tier. Avant la 1.0, chaque minute de maintenance du reviewer est prise
sur les portes.

### Axe 3 : méthodologie imposée aux agents tiers

- **A. Document seul** (`AGENTS.md`). Coût nul. Les agents tiers ne le lisent pas toujours.
- **B. Document, gabarit d'issue et garde CI légère** (recommandé, contenu ci-dessous). Environ une demi-journée.
- **C. B, plus un compte ou une GitHub App dédiés aux agents**, avec un jeton fin limité à `issues: write`
  et `pull-requests: write`, sans admin. Il faut aussi la protection P0. C'est la seule option qui empêche
  vraiment un agent de pousser sur `main`.

**Recommandation : B maintenant, C dès que P0 est fait.** Le point dur est que les agents tiers agissent sous le
compte propriétaire, administrateur, et sans `enforce_admins`. Aucun document ne compense ça.

Contenu proposé pour **`AGENTS.md`** (racine, en français, environ 40 lignes) :

1. Référence = **`dev`** (jamais `main`, qui est en retard). Chaque constat cite le SHA de `dev` vérifié et un
   permalien `blob/<sha>/chemin#Lx-Ly`.
2. **Une issue = un défaut.** Pas d'« audit » multi-points, pas de « Mission pour Claude » qui mélange
   constat et plan.
3. Une **preuve reproductible** est obligatoire : commande exacte (`grep`, test, `curl`) et sortie observée. Une
   affirmation tirée d'un document (`CLAUDE.md`, spec, backlog) n'est pas une preuve (piège n°12).
4. **Pas de doublon** : chercher dans les issues ouvertes et fermées, dans `docs/revue/2026-09-04-backlog.md`
  (REV) et dans les ADR. Citer les recherches faites.
5. Interdits : pousser sur `main` ou `dev`, modifier `.github/workflows/`, `CLAUDE.md`, les ADR acceptés ; ouvrir
   des branches `automation/*` ; ajouter des secrets ; fermer ou étiqueter une issue.
6. Les correctifs se proposent **par PR depuis un fork ou une branche `agent/<sujet>`** basée sur `dev`, avec
   commits conventionnels en anglais, doc en français et DCO.
7. Les décisions produit (ADR, feuille de route § 6) ne se rediscutent pas dans une issue ; on cite l'ADR.
8. Sévérité selon l'échelle du backlog (`critical` / `important` / `minor`), justifiée par un impact concret.

Gabarit **`.github/ISSUE_TEMPLATE/agent-finding.yml`** (formulaire avec champs requis) : agent/modèle, SHA de `dev`,
permalien(s), sévérité (liste), catégorie (liste : sécurité, justesse, contrat, ops, UX, doc, CI),
commande de reproduction, sortie observée, recherche de doublons (textes/IDs), porte 1.0 concernée
(V1-V13/aucune). Étiquettes automatiques : `agent-finding`, `needs-triage`.

**Garde CI** (job `agent-finding-lint`, sur `issues: opened/edited` **avec étiquette `agent-finding`**, sans
LLM, `issues: write`). Script stdlib d'environ 80 lignes qui :
- vérifie que le SHA cité est un ancêtre de `origin/dev` et date de moins de 7 jours ;
- vérifie que chaque permalien résout au SHA indiqué (fichier et plage de lignes existants) ;
- exige des champs requis non vides et **un seul** bloc « défaut » ;
- compare le titre et les chemins aux issues ouvertes (similarité simple) et signale un doublon probable ;
- en cas d'échec, ajoute `needs-evidence` et un commentaire fixe (gabarit statique, jamais de texte repris de
  l'issue, pour éviter l'injection).

**Étiquettes** : `agent-finding`, `needs-triage`, `needs-evidence`, `confirmed`, `stale` (périmée sur `dev`),
`decision` (relève de Tanguy), `gate:V1`…`gate:V13`, `post-1.0`, `owner-action`.

**Circuit de triage** (une session Claude par semaine, ou à la demande) : `needs-triage` → re-vérification sur
`dev` → `confirmed` (un REV créé dans le backlog, ou un correctif direct) / `stale` (fermée, raison
`not_planned` + SHA) / `decision` (renvoi vers un ADR) / `post-1.0`. Une issue confirmée qui touche une porte
reçoit `gate:Vn`.

### Axe 4 : ADR 0040 option C (plateforme universelle de composants)

Faits qui contraignent le choix : le SDK d'extensions et `/v1/extensions*` sont **en préversion** (ADR 0030
l. 36, ADR 0031 l. 79). Seuls le **contrat DOM v1 et le protocole v1 sont gelés**. Après la 1.0, toute rupture
exige une majeure ou une dépréciation d'au moins 6 mois (ADR 0030 l. 67).

- **A. C complète avant la 1.0** (manifeste v2, capacités, adaptateurs, GenUI). **Incompatible** avec la feuille
  de route : c'est plusieurs SP et un nouveau contrat public juste avant un gel. Cela décale la 1.0 d'au moins 1 à 2 mois et
  rouvre V2 (contrat), V7 (nouvelle surface : UI générée par LLM qui déclenche des actions) et V10.
- **B. C phasée : C0 avant la 1.0 sur papier seulement, C1+ en 1.1.** C0 contient un nouvel ADR qui remplace 0031,
  le schéma du manifeste v2 et l'**adaptateur v1→v2** (une extension v1 reste valide sans changement), la
  traduction vers `AppConfig` (règle 2), et le passage obligatoire par `can()`. Aucun code de production. C1 (1.1) :
  manifeste v2 en `x-experimental`, registre interne migré derrière l'adaptateur. C2 : rendu éphémère GenUI par
  `AppRenderer` en mode `preview` (pas de second moteur, règle 3). C3 : second renderer ou auteur tiers.
  Coût avant 1.0 : environ 2 jours de spec. Ne touche aucune porte.
- **C. C entièrement après la 1.0** : rien avant la sortie. Pas de risque, mais le cadrage arrive à froid.

**Recommandation : B.** C'est la seule manière d'honorer la décision C sans casser les portes. Elle reste
compatible avec le gel parce que v2 entre en préversion et que v1 reste servi par l'adaptateur, donc sans
rupture au sens de l'ADR 0030. Franchement : **construire C (même partiellement en code) avant la 1.0 est
incompatible** avec « la 1.0 est un programme de consolidation » (feuille de route § 1) et avec le calendrier des
horloges. Il faudrait alors amender explicitement ce § 1.

### Axe 5 : organisation du dépôt (docs, CLAUDE.md, workflows, ledgers)

- **A. Statu quo** plus quelques corrections ponctuelles.
- **B. Nettoyage ciblé, sans changer la structure** :
  1. CLAUDE.md : passer de 434 à environ 200 lignes. Garder règles, commandes et pièges en une ligne chacun. Déplacer les recettes
     datées et les « suivis non bloquants » dans `docs/superpowers/` ou le backlog. Désigner la feuille de route
     **2026-12-06 v1.0** comme référence n°1 et archiver les deux précédentes (vision 07-04 conservée pour les
     arbitrages § 8). Baisser le seuil en conséquence.
  2. `docs/revue/` : déplacer `audit-2026-09-29/`, `audit-2026-10-16/` (19 Mo) et les mesures datées dans `docs/archive/`
     avec `scripts/release/archive_docs.py` (qui existe déjà). Laisser `historique-sante.jsonl` (7,7 Mo) tel quel ou le rendre
     rotatif.
  3. `docs/revue/README.md` : un index de ce qui est vivant (backlog, gaps, inventaire, bilan, actions
     propriétaire) et de ce qui est daté et figé.
  4. Workflows : supprimer `repo-reviewer.yml` et `provider-check.yml`, ajouter un job `actionlint` dans `ci.yml`
     (déjà en pre-commit, contourné par les pushs web), et regrouper les deux desktop-etl dans un seul
     `desktop-etl.yml` manuel.
  5. Branches distantes : supprimer `agent/*` (3) et `automation/*` (3) ; trier les 26 PR Dependabot (fusionner
     les correctifs, `ignore` les majeures non arbitrées dans `dependabot.yml`).
  6. `.superpowers/sdd/` : archiver localement ce qui a plus de 30 jours (1 771 fichiers) ; `.gitignore` des
     `__pycache__` de `scripts/`.
  Coût : 1 à 2 jours. Risque faible, si on vérifie les liens avec `mkdocs --strict`.
- **C. Restructuration complète** (`docs/` par audience, `scripts/` par domaine, backlog éclaté par thème). Gain
  modeste. Elle casse des centaines de liens, les ancres REV citées partout et l'outillage (`count-backlog-etat.sh`,
  `feature_health_cli.py`, `test_feature_inventory.py`). Ce coût n'est pas justifié avant la 1.0.

**Recommandation : B**, en deux temps. Les points 4 et 5 se font tout de suite (ils réparent la CI). Les points 1, 2 et 3
se font pendant le gel de la 1.0, qui sert justement aux « correctifs seulement » et à la doc. C est post-1.0 au plus tôt, et
seulement si un contributeur externe s'y perd vraiment (porte V12).

---

## (d) Découpage proposé en vagues et jalons

| Vague | Contenu | Sortie mesurable | Horloge |
|---|---|---|---|
| **W0 Déblocage** (J+0 à J+3) | P0 protection (propriétaire) ; supprimer les workflows reviewer et provider-check, les branches `agent/*` et `automation/*`, révoquer les 9 secrets ; `actionlint` en CI ; corriger #311 (`minio/mc`) ; relancer la release v0.6.0 une fois `ci.yml` vert ; lancer `cold-install`, `tiles-bench`, `contributor-cold-start`, `connectors-real all` ; fermer #290, #294, #271, #298 (après l'action propriétaire) | release v0.6.0 et images publiées ; `upgrade-test` vert ; nocturne verte J1 | démarre drill et nuits |
| **W1 Portes contractuelles** (S1-S2) | #312 et #310 (OpenAPI : sécurité par opération, réponses 401/403/404/409/429 en problem+json) ; ADR 0038 (drapeau `offline`, purge UI, OpenAPI et types) ; ADR 0037 (bilan) ; ADR 0039 (preuves, ops repassées en `experimental` si rouges) ; V7 (2 CodeQL `error`, Dependabot desktop-etl, secret-scanning, PVR) ; `AGENTS.md`, gabarit et garde (axe 3) ; **C0 de l'ADR 0040 (spec seulement)** | V2, V7 et V12 verts au script | nuits en cours |
| **W2 Preuves réelles** (S2-S4) | #274 (V6) ; #275 (V1/V9, mesure 10^6) ; personas notés par Tanguy (V11) ; corrections des rouges nocturnes | 13 portes vertes sauf les horloges | drill 4/4, 7 nuits |
| **W3 RC et gel** (S4-S6) | `release-freeze.json`, tag `1.0.0-rc` ; gel de 2 semaines ; nettoyage doc (axe 5, points 1-3) ; `oasdiff` contre la rc à 0 | `check_gates.py` GO | 14 jours |
| **1.0.0** | Tag et notes de version (le SDK v1 reste en préversion ; la plateforme de composants est annoncée pour 1.1) | release | — |
| **1.1** | ADR 0040 **C1** (manifeste v2 `x-experimental` et adaptateur v1), reviewer minimal (axe 2 B) si utile | | |
| **1.2+** | C2 (GenUI éphémère par `AppRenderer`), C3 (second renderer ou tiers), puis le reste du post-1.0 de la feuille de route (multi-tenant réel, DuckLake, HA, desktop-etl) | | |

Où placer l'ADR 0040 C : **C0 (papier) en W1, C1 en 1.1.** La placer en code avant la 1.0 est incompatible
avec les portes et le calendrier, sauf à amender la feuille de route § 1 et à accepter de décaler la 1.0.

---

## (e) Questions fermées pour Tanguy (QCM)

Le ★ marque la recommandation.

1. **Protection des branches** : (a) ★ `enforce_admins` activé sur `main` et PR obligatoire pour tous, y compris
   le propriétaire ; (b) `dev` protégé aussi (push direct interdit, CI requise) ; (c) les deux ; (d) statu quo.
   *Note : (c) est plus sûr, mais il impose des PR à Claude sur `dev`, ce qui change le flux actuel.*
2. **Automatisation LLM existante** : (a) ★ tout supprimer maintenant (workflows, 6 branches, 9 secrets révoqués) ;
   (b) supprimer, puis reconstruire le reviewer minimal (axe 2 B) en 1.1 ; (c) supprimer et le reconstruire tout
   de suite ; (d) fusionner et réparer la branche `runtime-reliability`.
3. **Si un reviewer est reconstruit, le fournisseur** : (a) ★ GitHub Models seul (aucun secret externe) ; (b) un seul
   fournisseur avec clé (à choisir) ; (c) multi-fournisseurs gratuits avec repli.
4. **Identité des agents tiers** : (a) ★ compte ou GitHub App dédiés, avec jeton fin issues et PR sans admin ; (b) ils restent
   sous `tlenenao`, mais avec `AGENTS.md` et la garde CI ; (c) les agents tiers n'écrivent plus sur GitHub, ils remettent un fichier à Claude.
5. **Méthodologie des agents** : (a) ★ `AGENTS.md`, gabarit `agent-finding` et garde CI déterministe ; (b) `AGENTS.md` seul ;
   (c) gabarit seul.
6. **Release v0.6.0 ratée** : (a) ★ relancer `release.yml` sur le même tag dès que `ci.yml` est vert sur `450a2872` ;
   (b) supprimer le tag et retaguer un commit plus récent ; (c) sauter à `v0.6.1`.
7. **Phasage de l'ADR 0040 C** : (a) ★ C0 spec en W1, C1 en 1.1 (préversion, adaptateur v1) ; (b) C0 et C1 avant la
   1.0, en acceptant un décalage d'environ un mois et un amendement du § 1 ; (c) rien avant la 1.0 ; (d) C complète
   avant la 1.0.
8. **ADR 0031** : (a) ★ remplacée par un nouvel ADR en C0, qui garde le contrat DOM v1 servi par un adaptateur
   jusqu'en 2.0 ; (b) remplacée, avec dépréciation de v1 et sunset à 6 mois après la 1.1 ; (c) inchangée jusqu'en 2.0.
9. **Issues périmées (#290, #294, #271 et #298 après l'action propriétaire)** : (a) ★ Claude les ferme avec un
   commentaire de preuve (SHA de `dev`) ; (b) Tanguy les ferme ; (c) on les garde ouvertes.
10. **MVP CI de #276** : (a) ★ seulement `actionlint` en CI et des planchers de mutation relevés après le premier run ;
    (b) le MVP complet du document d'audit ; (c) rien avant la 1.0.
11. **PR Dependabot (26)** : (a) ★ fusionner les correctifs, `ignore` dans `dependabot.yml` les majeures non arbitrées
    (Python 3.15, Node 25/26, Keycloak 26) jusqu'après la 1.0 ; (b) tout fusionner avec CI verte ; (c) fermer
    tout et attendre la prochaine vague.
12. **Alertes Dependabot desktop-etl (parse5, css-what)** : (a) ★ bump du lockfile `desktop-etl/e2e` ; (b) rejet
    écrit « hors périmètre 1.0, gelé » ; (c) retirer `desktop-etl/e2e`.
13. **Réorganisation de la doc** : (a) ★ nettoyage ciblé (axe 5 B) pendant le gel de la 1.0 ; (b) tout de suite ;
    (c) restructuration complète après la 1.0.
14. **CLAUDE.md** : (a) ★ ramené à environ 200 lignes, référence n°1 = feuille de route v1.0, seuil abaissé ; (b) seulement
    retirer les sections périmées ; (c) statu quo.
15. **Modération (REV-410, test retiré de la quarantaine)** : (a) ★ un Administrateur peut dépublier l'item d'un autre ;
    (b) seul le propriétaire ; (c) l'Administrateur peut retirer du public sans dépublier.

---

## (f) Ce que je n'ai pas pu vérifier

- **L'auteur réel** des issues (ChatGPT, Muse/Meta, reviewer) : tout est publié sous `tlenenao`. L'attribution
  ci-dessus est déduite du style.
- **Les jetons utilisés par les agents tiers** et leur portée, ni la portée réelle du jeton Docker Hub.
- **Le contenu** de l'alerte secret-scanning ouverte (non lu volontairement) : je ne sais pas si elle est révoquée.
- **Les quotas actuels de GitHub Models** et des fournisseurs gratuits ; la politique de rétention des données de Kilo.
- **La cause racine de la nocturne** au-delà de `minio/mc` : d'autres étapes peuvent échouer une fois celle-ci
  réparée. J'ignore aussi si l'image `geostudio-minio` contient `mc`.
- **L'issue de la CI** en cours sur `450a2872` (`main`) et `213a167d` (`dev`) : elle était encore en cours à
  la rédaction.
- **ADR 0038 côté shell** : présence d'un bouton de purge et d'un avertissement dans l'UI (j'ai seulement constaté
  `purgeExpired` et l'absence du drapeau `offline` côté cœur).
- **Le contenu exact** des 144 REV ouverts : non triés ici, seulement comptés. Certains recouvrent sans doute des
  issues (#274/#275).
- **Les durées** (« environ 1 semaine », « mi-janvier ») : ce sont des ordres de grandeur fondés sur les horloges des
  portes, pas des mesures.
