# ADR 0041 — Pile LLM gsllm : automatisation à quotas gratuits, adverse et cloisonnée

- Statut : **acceptée** (2026-12-22, premier tick réel vert en dry-run)
- Source : plan `docs/superpowers/plans/2026-12-22-gsllm-stack-automatisation-llm.md` ; piège n°12 de `CLAUDE.md`
  (un constat est une hypothèse).

## Contexte

La branche `origin/agent/runtime-reliability-p0-p1` (archivée par tag, jamais fusionnée) a produit une
automatisation LLM de ~3 500 lignes de passerelle et d'orchestrateur, avec la politique par fournisseur
écrite en dur (`kilo`, `nvidia`, `cloudflare` dans le code), des modules spéculatifs et un « registre P2 »
imposé dans `CLAUDE.md`. Elle a généré beaucoup de bruit (issues et PR peu vérifiées). Surtout, elle
présente une **faille d'injection** : le texte d'une issue, d'une PR ou d'un commentaire entre tel quel
dans le prompt, et le job qui appelle le modèle détient aussi des droits d'écriture GitHub. Un texte
hostile peut donc piloter une écriture.

## Décision

Une pile `tools/gsllm/`, Python stdlib seule, en quatre couches :

1. **Fournisseurs = données** : un manifeste TOML par fournisseur ; aucune logique par fournisseur dans le
   code ; protocoles = adaptateurs enregistrés (`openai-chat` d'abord).
2. **Registre de quotas + routeur**, politique « use it or lose it » (dépenser avant la remise à zéro).
   Gratuit seulement, fermé par défaut : modèle hors manifeste, fournisseur sans clé ou `data_use` non
   accepté = jamais routé. Aucun repli payant ; un 429/402 bloque la route.
3. **Pipeline adverse** : proposer, contester (autre famille de modèle), vérifier mécaniquement (les
   citations existent dans le code au SHA donné), juger. Seul le survivant est publiable.
4. **Jobs séparés** : `collect` (lecture) → `think` (clés fournisseurs, aucun jeton d'écriture) → `publish`
   (écriture d'issues, aucun LLM, aucune clé fournisseur) → `persist` (une seule branche d'état, liste
   blanche de chemins). Garde par test.

Toute donnée non fiable n'entre dans un prompt qu'encadrée par `sanitize.wrap_untrusted`. Une sortie LLM
n'est jamais appliquée : constat publiable (issue `llm-finding`) ou état seulement.

## Règles de consentement

- Chaque manifeste déclare `data_use` explicitement (entraînement sur les prompts, rétention).
- Un fournisseur n'est routable que si son `data_use` est accepté via la variable de dépôt
  `GSLLM_DATA_USE_ACCEPTED` (liste de fournisseurs). Par défaut vide : rien ne part.
- Une clé = un compte par fournisseur ; pas de rotation de comptes pour contourner un quota.

## Conséquences

- Ajouter ou retirer un fournisseur = un fichier TOML, sans code.
- Plafonds gratuits faibles : la pile priorise la valeur, elle ne « brûle » pas à vide.
- Qualité des modèles gratuits non garantie, d'où la vérification mécanique et la contestation croisée.
- Le constat reste une hypothèse : Claude le reproduit avant d'agir.
- Les 9 variables/secrets existants sont réutilisés.

## Alternatives rejetées

- **Fusionner la branche archivée** : politique en dur, 3 500 lignes non revues, faille d'injection
  structurelle, doc imposée dans `CLAUDE.md`.
- **GitHub Models seul** : un seul fournisseur, plafond unique, aucune contestation par une autre famille
  de modèle.
- **Supprimer toute automatisation** : perd la revue adverse des changements de Claude et l'audit tournant,
  pour un coût nul tant que les quotas sont gratuits.

## Limites assumées

Quotas gratuits susceptibles de changer sans préavis (valeurs à revérifier, Task 6) ; précision des
modèles gratuits inégale ; pas de garantie de disponibilité.

## Mise en œuvre

Livré sur `dev` (statut inchangé tant que la Task 16 n'est pas close) : manifestes et routeur (Tasks 1-6),
pipeline adverse et état (7-12), CLI de pilotage (13), workflows `gsllm-tick`/`gsllm-challenge`/`gsllm-tests` et garde
de la frontière d'écriture dans `core/tests/test_supply_chain_guards.py` (14), documentation, `AGENTS.md`, gabarit
`agent-finding.yml` et section « Automatisation LLM » de `SECURITY.md` (15). Runbook : `docs/runbooks/gsllm.md`.

Risques résiduels explicites :

- le job `challenge` lit le ledger partagé au départ mais n'y écrit pas : le tick ne voit sa dépense que par un 429 ;
- l'examen et la contre-expertise laissent la moitié du quota quotidien aux revues, sauf dans les deux dernières heures avant la
  remise à zéro ; un appel en échec est compté, sauf refus (clé, 429, modèle retiré) ; trois échecs d'affilée d'une
  route la limitent à un essai par jour ; les constats d'un même job sont contestés en un seul appel ;
- `gsllm-tick` relit les commits de `dev` au fil de l'eau (`review.py`), avant l'examen, une plage à la fois ; le job
  `challenge` d'une PR ne relit que les versions de fichiers qui manquent et affiche les constats déjà relevés ;
- la relecture d'une PR peut rester partielle (un appel par minute et par modèle gratuit) : le résumé du job donne la part
  relue et les fichiers non relus, ou « REVUE NON FAITE » si aucun modèle n'a répondu ;
- le consentement `data_use` est décidé par Tanguy, pas par l'implémentation ; les fournisseurs gratuits peuvent
  conserver ou entraîner sur les prompts d'un dépôt public ;
- non vérifié avant le premier vrai run : login `app/github-actions`, sauvegarde de l'état au timeout de l'étape,
  création de la branche orpheline `automation/state`, restauration anonyme de l'état ;
- plafond `--limit 1000` de `publish` (échec bruyant au-delà) ; course au push de `persist` (l'humain gagne).

## Critère de clôture

7 jours en mode `dry-run`, précision des constats ≥ 50 % jugée par Claude (reproduction), puis
`GSLLM_PUBLISH=true` et passage du statut à « acceptée ».

## Amendement du 2026-12-30 — relire, examiner, contre-expertiser

Décision de Tanguy (« option B »), spec `docs/superpowers/specs/2026-12-30-gsllm-relecture-examen-design.md`.

- **Plus d'audit de module ni de triage automatique** : les agents d'audit externes les font mieux. Les types de job
  restent, à la demande seulement (`enqueue`).
- **Examen** : un modèle n'est cru qu'après 24 bonnes réponses sur 30 cas annotés, dont 12 sur 15 de chaque côté.
- **Tout le temps du passage sert** : examen et contre-expertise se répètent jusqu'à `--max-seconds` ou l'épuisement des quotas.
- **Contre-expertise** : un modèle admis tente de réfuter les issues d'audit sur `main` ; aucun avis n'est publié.
- **Catalogues** : les modèles gratuits apparus ou disparus sont signalés, jamais activés tout seuls.
- **Jamais** de lecture du dépôt privé des journaux d'agents : il contient des alertes de sécurité privées, et les
  fournisseurs gratuits peuvent conserver les prompts.
